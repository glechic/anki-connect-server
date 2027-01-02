import atexit
import hashlib
import hmac
import json
import secrets
import signal
import sys
import threading
from collections.abc import Callable
from functools import wraps
from typing import Any, Literal, cast

from fastmcp import FastMCP

from anki_connect_server.anki_wrapper import AnkiWrapper
from anki_connect_server.config import get_config
from anki_connect_server.sync import MediaSyncResult, SyncResult
from anki_connect_server.tool_metadata import (
    ADDITIVE_WRITE,
    DESTRUCTIVE_IDEMPOTENT_WRITE,
    DESTRUCTIVE_OPEN_WORLD_WRITE,
    DESTRUCTIVE_WRITE,
    IDEMPOTENT_WRITE,
    READ_ONLY,
    SERVER_INSTRUCTIONS,
)
from anki_connect_server.tutor import check_eligible, grade_selected
from anki_connect_server.types import JsonObject, JsonValue, NoteInput

_anki_wrapper: AnkiWrapper | None = None


_review_lock = threading.RLock()
_queue_key = secrets.token_bytes(32)


def _serialized[**P, T](func: Callable[P, T]) -> Callable[P, T]:
    @wraps(func)
    def locked(*args: P.args, **kwargs: P.kwargs) -> T:
        with _review_lock:
            return func(*args, **kwargs)

    return locked


def get_anki_wrapper() -> AnkiWrapper:
    global _anki_wrapper
    if _anki_wrapper is None:
        _anki_wrapper = AnkiWrapper(get_config().COLLECTION_PATH)
    return _anki_wrapper


def init_wrapper() -> None:
    get_anki_wrapper()
    atexit.register(close_wrapper)
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)


def _signal_handler(signum: int, frame: Any) -> None:
    close_wrapper()
    sys.exit(0 if signum == signal.SIGINT else 143 if signum == signal.SIGTERM else 1)


def close_wrapper() -> None:
    global _anki_wrapper
    if _anki_wrapper is not None:
        _anki_wrapper.close()
        _anki_wrapper = None


def set_wrapper_for_test(wrapper: AnkiWrapper | None) -> AnkiWrapper | None:
    """Test-only hook to swap the internal wrapper. Returns the previous value
    so the caller can restore it on teardown."""
    global _anki_wrapper
    previous = _anki_wrapper
    _anki_wrapper = wrapper
    return previous


mcp = FastMCP(name="Anki Connect MCP Server", instructions=SERVER_INSTRUCTIONS)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_deck_names() -> list[str]:
    """Get all deck names in the collection."""
    return get_anki_wrapper().deck_names()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_deck_names_and_ids() -> dict[str, int]:
    """Get all deck names with their IDs."""
    return get_anki_wrapper().deck_names_and_ids()


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def create_deck(deck: str) -> int:
    """Create a new deck with the given name."""
    return get_anki_wrapper().create_deck(deck)


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def delete_decks(decks: list[str], cards_too: bool = False) -> bool:
    """Delete one or more decks. Set cardsToo to True to also delete cards."""
    get_anki_wrapper().delete_decks(decks, cards_too)
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_model_names() -> list[str]:
    """Get all note model names."""
    return get_anki_wrapper().model_names()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_model_field_names(model_name: str) -> list[str]:
    """Get all field names for a specific model."""
    return get_anki_wrapper().model_field_names(model_name)


@mcp.tool(annotations=ADDITIVE_WRITE)
@_serialized
def create_model(
    model_name: str,
    fields: list[str],
    templates: dict[str, dict[str, str]],
    css: str = "",
    is_cloze: bool = False,
) -> bool:
    """Create a new note model (note type).

    fields is the ordered list of field names. templates maps template names
    to {"Front": ..., "Back": ...} HTML with {{field}} placeholders (one
    template per generated card; add multiple for multiple cards per note).
    Set is_cloze=True for cloze models (requires a {{cloze:...}} template).
    """
    get_anki_wrapper().create_model(
        model_name,
        fields,
        [{"Name": name, **tmpl} for name, tmpl in templates.items()],
        css,
        is_cloze,
    )
    return True


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def model_add_field(model_name: str, field_name: str, index: int | None = None) -> bool:
    """Add a field to a model, optionally at a zero-based position."""
    get_anki_wrapper().model_add_field(model_name, field_name, index)
    return True


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def model_remove_field(model_name: str, field_name: str) -> bool:
    """Remove a field from a model. Data in the field is lost from all notes."""
    get_anki_wrapper().model_remove_field(model_name, field_name)
    return True


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def model_rename_field(model_name: str, old_field_name: str, new_field_name: str) -> bool:
    """Rename a field, preserving its content in all notes."""
    get_anki_wrapper().model_rename_field(model_name, old_field_name, new_field_name)
    return True


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def model_reposition_field(model_name: str, field_name: str, index: int) -> bool:
    """Move a field to a zero-based position in the model's field order."""
    get_anki_wrapper().model_reposition_field(model_name, field_name, index)
    return True


@mcp.tool(annotations=ADDITIVE_WRITE)
@_serialized
def add_note(
    deck_name: str, model_name: str, fields: dict[str, str], tags: list[str] | None = None
) -> int | None:
    """Add a new note to the collection."""
    note: NoteInput = {
        "deckName": deck_name,
        "modelName": model_name,
        "fields": fields,
    }
    if tags:
        note["tags"] = tags
    return get_anki_wrapper().add_note(cast(JsonObject, note))


@mcp.tool(annotations=READ_ONLY)
@_serialized
def find_notes(query: str) -> list[int]:
    """Find notes matching the given search query."""
    return get_anki_wrapper().find_notes(query)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_notes_info(notes: list[int]) -> list[JsonObject]:
    """Get detailed information about specific notes."""
    return get_anki_wrapper().notes_info(notes)


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def delete_notes(notes: list[int]) -> bool:
    """Delete notes by their IDs."""
    get_anki_wrapper().delete_notes(notes)
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def find_cards(query: str) -> list[int]:
    """Find cards matching the given search query."""
    return get_anki_wrapper().find_cards(query)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_cards_info(cards: list[int]) -> list[JsonObject]:
    """Get detailed information about specific cards."""
    wrapper = get_anki_wrapper()
    result = wrapper.cards_info(cards)
    for card in result:
        card["review_token"] = _review_token(wrapper, card, int(cast(int, card["cardId"])))
    return result


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def update_note_fields(note_id: int, fields: dict[str, str]) -> bool:
    """Update fields of an existing note (get the note ID via find_notes /
    get_notes_info). Only the given fields are changed; text and HTML are
    stored verbatim. Edits affect all sibling cards of the note."""
    get_anki_wrapper().update_note_fields(cast(JsonObject, {"id": note_id, "fields": fields}))
    return True


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def update_note(
    note_id: int, fields: dict[str, str] | None = None, tags: list[str] | None = None
) -> bool:
    """Update the fields and/or tags of an existing note.

    fields are patched onto the note; tags replace the existing set (an
    empty list clears it). Pass at least one of the two. Get the note ID
    via find_notes / get_notes_info.
    """
    get_anki_wrapper().update_note(
        cast(JsonObject, {"id": note_id, "fields": fields or {}, "tags": tags})
    )
    return True


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def suspend_cards(cards: list[int]) -> bool:
    """Suspend one or more cards."""
    return get_anki_wrapper().suspend(cards)


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def unsuspend_cards(cards: list[int]) -> bool:
    """Unsuspend one or more cards."""
    return get_anki_wrapper().unsuspend(cards)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def are_suspended(cards: list[int]) -> list[bool]:
    """Check if cards are suspended."""
    return get_anki_wrapper().are_suspended(cards)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def are_due(cards: list[int]) -> list[bool]:
    """Check if cards are due for review."""
    return get_anki_wrapper().are_due(cards)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_card_intervals(cards: list[int], complete: bool = False) -> list[Any]:
    """Get intervals for cards."""
    return get_anki_wrapper().get_intervals(cards, complete)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_all_tags() -> list[str]:
    """Get all tags in the collection."""
    return get_anki_wrapper().get_tags()


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def add_tags(notes: list[int], tags: str) -> bool:
    """Add tags to notes."""
    get_anki_wrapper().add_tags(notes, tags)
    return True


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def remove_tags(notes: list[int], tags: str) -> bool:
    """Remove tags from notes."""
    get_anki_wrapper().remove_tags(notes, tags)
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_media_dir_path() -> str:
    """Get the path to the media directory."""
    return get_anki_wrapper().get_media_dir_path()


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def change_deck(cards: list[int], deck: str) -> bool:
    """Move cards to a different deck."""
    get_anki_wrapper().change_deck(cards, deck)
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def cards_to_notes(cards: list[int]) -> list[int]:
    """Convert card IDs to note IDs."""
    return get_anki_wrapper().cards_to_notes(cards)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_deck_config(deck: str) -> JsonObject:
    """Get deck configuration."""
    return get_anki_wrapper().get_deck_config(deck)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_model_templates(model_name: str) -> dict[str, dict[str, str]]:
    """Get card templates for a model."""
    return get_anki_wrapper().model_templates(model_name)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_model_styling(model_name: str) -> JsonObject:
    """Get CSS styling for a model."""
    return get_anki_wrapper().model_styling(model_name)


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def update_model_templates(model_name: str, templates: dict[str, dict[str, str]]) -> bool:
    """Update card templates of an existing model.

    templates maps a template name (as returned by get_model_templates) to a
    dict with optional "Front" and "Back" HTML; only supplied sides change.
    """
    get_anki_wrapper().update_model_templates(
        cast(JsonObject, {"name": model_name, "templates": templates})
    )
    return True


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def update_model_styling(model_name: str, css: str) -> bool:
    """Replace the CSS styling of a model."""
    get_anki_wrapper().update_model_styling({"name": model_name, "css": css})
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_api_version() -> int:
    """Get the AnkiConnect API version."""
    return 6


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def store_media_file(filename: str, data: str = "", url: str = "", path: str = "") -> bool:
    """Store a media file from base64 data, a URL, or a server-side path."""
    get_anki_wrapper().store_media_file(filename, data, url, path)
    return True


@mcp.tool(annotations=READ_ONLY)
@_serialized
def retrieve_media_file(filename: str) -> str | None:
    """Retrieve a media file."""
    return get_anki_wrapper().retrieve_media_file(filename)


@mcp.tool(annotations=DESTRUCTIVE_IDEMPOTENT_WRITE)
@_serialized
def delete_media_file(filename: str) -> bool:
    """Delete a media file."""
    get_anki_wrapper().delete_media_file(filename)
    return True


@mcp.tool(annotations=DESTRUCTIVE_OPEN_WORLD_WRITE)
@_serialized
def import_package(path: str) -> JsonObject:
    """Import an .apkg file."""
    return get_anki_wrapper().import_package(path)


@mcp.tool(annotations=DESTRUCTIVE_OPEN_WORLD_WRITE)
@_serialized
def export_package(deck: str, path: str, include_sched: bool = False) -> bool:
    """Export a deck to an .apkg file."""
    get_anki_wrapper().export_package(deck, path, include_sched)
    return True


@mcp.tool(annotations=DESTRUCTIVE_OPEN_WORLD_WRITE)
@_serialized
def sync() -> SyncResult:
    """Sync collection with AnkiWeb.

    Returns a structured SyncResult describing the collection outcome —
    "no_changes" means both sides were already in step, "merged" means
    the sync actually transferred/reconciled changes locally and/or on
    AnkiWeb, and "uploaded"/"downloaded" are full one-way syncs — plus
    the download reason if any, the media sync counters, and any server
    message. A full upload is only performed when the remote collection
    is empty (anki's FULL_UPLOAD requirement, which by protocol
    construction never has remote data to lose) — this seeds a fresh
    sync account with the local collection.
    """
    return get_anki_wrapper().sync_to_ankiweb()


@mcp.tool(annotations=DESTRUCTIVE_OPEN_WORLD_WRITE)
@_serialized
def sync_media() -> MediaSyncResult:
    """Sync only media files with AnkiWeb (not the collection)."""
    return get_anki_wrapper().sync_media_only()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_sync_status() -> JsonObject:
    """Get sync status from AnkiWeb."""
    return get_anki_wrapper().sync_status()


def _review_token(wrapper: AnkiWrapper, card: JsonObject, card_id: int) -> str:
    history = wrapper.get_reviews_of_cards([card_id])[card_id]
    latest = max((int(cast(int, row["id"])) for row in history), default=0)
    state = [
        card_id,
        latest,
        *(card.get(k) for k in ("reps", "due", "queue", "interval", "deckName", "type")),
    ]
    return hashlib.sha256(json.dumps(state).encode()).hexdigest()


def _queue_token(state_token: str, deck_id: int) -> str:
    """Only the native queue head receives a deck-bound scheduled token."""
    return hmac.digest(_queue_key, f"{deck_id}:{state_token}".encode(), "sha256").hex()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_tutor_card(card_id: int) -> JsonObject:
    """Fetch a tutor-selected card with original reps and review_token.

    Ineligible cards raise an error. Recheck at submission. Do not retry
    a rejected answer or submit a contextual exercise as a scheduled review.
    """
    from anki.cards import CardId

    wrapper = get_anki_wrapper()
    check_eligible(wrapper.col, wrapper.col.get_card(CardId(card_id)))
    return get_cards_info([card_id])[0]


@mcp.tool(annotations=DESTRUCTIVE_WRITE)
@_serialized
def answer_card(
    card_id: int, ease: Literal[1, 2, 3, 4], expected_reps: int, review_token: str
) -> bool:
    """Record a native Anki review: 1=Again, 2=Hard, 3=Good, 4=Easy.

    For free selection, use get_tutor_card before testing. Anki determines limits.
    Pass the original reps and review_token from the card. Stale reviews are rejected.
    Only call after the learner answers. This changes scheduling and review
    history. Do not retry blindly; sync separately to publish the review.
    """
    if ease not in (1, 2, 3, 4):
        raise ValueError("ease must be between 1 and 4")
    wrapper = get_anki_wrapper()
    cards = wrapper.cards_info([card_id])
    if not cards or cards[0].get("reps") != expected_reps:
        raise ValueError("Stale review state; refresh card before answering")
    state = _review_token(wrapper, cards[0], card_id)
    scheduled = review_token == _queue_token(state, wrapper.col.decks.get_current_id())
    if not scheduled and state != review_token:
        raise ValueError("Stale review token; refresh card before answering")
    from anki.cards import CardId
    from anki.scheduler.v3 import Scheduler  # pyright: ignore[reportMissingTypeStubs]

    scheduler = wrapper.col.sched
    if not isinstance(scheduler, Scheduler):
        raise RuntimeError("Native scheduler unavailable")
    head = scheduler.get_queued_cards(fetch_limit=1).cards
    selected = wrapper.col.get_card(CardId(card_id))
    at_head = bool(head) and head[0].card.id == card_id
    # Anki applies the active deck's own parent-limit policy for scheduled
    # study. A free selection never inherits that policy by reaching the head.
    if scheduled:
        if not at_head:
            raise ValueError("Stale review queue; fetch the next card again")
    else:
        check_eligible(wrapper.col, selected)
    if at_head:
        saved = wrapper.answer_cards([{"cardId": card_id, "ease": ease}])[0]
    else:
        grade_selected(wrapper.col, selected, ease)
        saved = True
    return saved


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_reviews_of_cards(cards: list[int]) -> dict[int, list[JsonObject]]:
    """Get native review history keyed by card ID."""
    return get_anki_wrapper().get_reviews_of_cards(cards)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_deck_stats(decks: list[str]) -> dict[int, JsonObject]:
    """Get native deck due counts for existing decks."""
    wrapper = get_anki_wrapper()
    existing = set(wrapper.deck_names())
    if any(deck not in existing for deck in decks):
        raise ValueError("Unknown deck name")
    return wrapper.get_deck_stats(decks)


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_num_cards_reviewed_today() -> int:
    """Count reviews made during the current Anki review day."""
    return get_anki_wrapper().get_num_cards_reviewed_today()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_num_cards_reviewed_by_day() -> list[JsonValue]:
    """Get collection review counts grouped by day."""
    return get_anki_wrapper().get_num_cards_reviewed_by_day()


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def get_review_queue(deck_id: int, limit: int = 1) -> JsonObject:
    """Select an existing deck and fetch its native scheduler queue.

    Respects Anki daily limits and ordering. Changes the active deck for
    the shared collection. Fetch again after each answer.
    """
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    wrapper = get_anki_wrapper()
    if deck_id not in wrapper.deck_names_and_ids().values():
        raise ValueError("Unknown deck ID")
    from anki.decks import DeckId

    wrapper.col.decks.select(DeckId(deck_id))
    from anki.scheduler.v3 import Scheduler  # pyright: ignore[reportMissingTypeStubs]

    scheduler = wrapper.col.sched
    if not isinstance(scheduler, Scheduler):
        raise RuntimeError("Native scheduler unavailable")
    queue = scheduler.get_queued_cards(fetch_limit=limit)
    cards = get_cards_info([entry.card.id for entry in queue.cards])
    if cards:
        cards[0]["review_token"] = _queue_token(cast(str, cards[0]["review_token"]), deck_id)
    return cast(
        JsonObject,
        {
            "cards": cards,
            "new_count": queue.new_count,
            "learning_count": queue.learning_count,
            "review_count": queue.review_count,
        },
    )


@mcp.tool(annotations=IDEMPOTENT_WRITE)
@_serialized
def get_next_card(deck_id: int) -> JsonObject | None:
    """Select a deck and return its next native scheduled card, if any."""
    result = get_review_queue(deck_id, 1)
    cards = cast(list[JsonObject], result["cards"])
    return cards[0] if cards else None


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_next_intervals(card_id: int) -> dict[str, str]:
    """Get native interval labels for each answer rating."""
    from anki.cards import CardId

    wrapper = get_anki_wrapper()
    card = wrapper.col.get_card(CardId(card_id))
    from anki.scheduler.v3 import Scheduler  # pyright: ignore[reportMissingTypeStubs]

    scheduler = wrapper.col.sched
    if not isinstance(scheduler, Scheduler):
        raise RuntimeError("Native scheduler unavailable")
    return {
        "again": scheduler.nextIvlStr(card, 1),
        "hard": scheduler.nextIvlStr(card, 2),
        "good": scheduler.nextIvlStr(card, 3),
        "easy": scheduler.nextIvlStr(card, 4),
    }


mcp_app = mcp.http_app()


def run(transport: str = "stdio") -> None:
    init_wrapper()
    try:
        if transport == "http":
            settings = get_config()
            mcp.run(transport="http", host=settings.BIND, port=settings.PORT)
        else:
            mcp.run(transport="stdio")
    finally:
        close_wrapper()


if __name__ == "__main__":
    run()
