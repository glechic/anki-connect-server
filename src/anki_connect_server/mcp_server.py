import atexit
import signal
import sys
import threading
from collections.abc import Callable
from functools import wraps
from typing import Any, Literal, cast

from fastmcp import FastMCP

from anki_connect_server.anki_wrapper import AnkiWrapper
from anki_connect_server.auto_sync import AutoSync
from anki_connect_server.config import get_config
from anki_connect_server.sync import MediaSyncResult, SyncResult
from anki_connect_server.tool_metadata import (
    ADDITIVE_WRITE,
    DESTRUCTIVE_IDEMPOTENT_WRITE,
    DESTRUCTIVE_OPEN_WORLD_WRITE,
    IDEMPOTENT_WRITE,
    READ_ONLY,
    SERVER_INSTRUCTIONS,
)
from anki_connect_server.types import JsonObject, NoteInput

_anki_wrapper: AnkiWrapper | None = None
_auto: AutoSync | None = None


_review_lock = threading.RLock()


def _serialized[**P, T](func: Callable[P, T]) -> Callable[P, T]:
    @wraps(func)
    def locked(*args: P.args, **kwargs: P.kwargs) -> T:
        with _review_lock:
            result = func(*args, **kwargs)
            # Review tools are optional. Notify only after a successful local write.
            if _auto is not None and func.__name__ in ("add_note", "answer_card") and result:
                _auto.changed()
            return result

    return locked


def get_anki_wrapper() -> AnkiWrapper:
    global _anki_wrapper
    if _anki_wrapper is None:
        _anki_wrapper = AnkiWrapper(get_config().COLLECTION_PATH)
    return _anki_wrapper


def init_wrapper() -> None:
    global _auto
    wrapper = get_anki_wrapper()
    cfg = get_config()
    if cfg.MCP_AUTO_SYNC and _auto is None:
        if not cfg.ANKIWEB_USER or not cfg.ANKIWEB_PASS:
            wrapper.close()
            raise ValueError("MCP_AUTO_SYNC requires AnkiWeb credentials")
        _auto = AutoSync(_review_lock, lambda: wrapper.sync_to_ankiweb(full_sync_direction=None))
        _auto.worker.start()
    atexit.register(close_wrapper)
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)


def _signal_handler(signum: int, frame: Any) -> None:
    close_wrapper()
    sys.exit(0 if signum == signal.SIGINT else 143 if signum == signal.SIGTERM else 1)


def close_wrapper() -> None:
    global _anki_wrapper, _auto
    if _auto is not None:
        _auto.stop()
        _auto = None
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
    return get_anki_wrapper().cards_info(cards)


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
def sync(full_sync_direction: Literal["upload", "download"] | None = None) -> SyncResult:
    """Sync collection with AnkiWeb. Normal sync only by default.

    Only after explicit direction-specific approval and verified backups:
    FULL_UPLOAD takes full_sync_direction="upload". FULL_DOWNLOAD and
    FULL_SYNC (conflict) require "download" and can erase unsynced reviews.
    Strict conflict policy still applies. Never infer approval from an error.
    On error inspect history
    before retrying any write.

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
    if full_sync_direction not in (None, "upload", "download"):
        raise ValueError("Expected explicit upload or download direction")
    return get_anki_wrapper().sync_to_ankiweb(full_sync_direction=full_sync_direction)


@mcp.tool(annotations=DESTRUCTIVE_OPEN_WORLD_WRITE)
@_serialized
def sync_media() -> MediaSyncResult:
    """Sync only media files with AnkiWeb (not the collection)."""
    return get_anki_wrapper().sync_media_only()


@mcp.tool(annotations=READ_ONLY)
@_serialized
def get_sync_status() -> JsonObject:
    """Get sync status from AnkiWeb."""
    status = get_anki_wrapper().sync_status()
    if _auto is not None:
        status["auto_sync"] = dict(_auto.status)
    return status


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
