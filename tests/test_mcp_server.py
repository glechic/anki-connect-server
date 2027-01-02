"""Tests for MCP server functionality."""

import os
import tempfile
from typing import cast

import pytest

from anki_connect_server.types import JsonObject


@pytest.fixture
def api_wrapper():
    """Create an AnkiWrapper for API testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        collection_path = os.path.join(tmpdir, "test.anki2")
        media_path = collection_path + "-media"
        os.makedirs(media_path, exist_ok=True)

        from anki_connect_server.anki_wrapper import AnkiWrapper

        wrapper = AnkiWrapper(collection_path)

        yield wrapper

        wrapper.close()


@pytest.fixture(autouse=True)
def patch_api_wrapper(api_wrapper):
    """Patch the MCP server's internal wrapper for each test."""
    from anki_connect_server import mcp_server

    original = mcp_server.set_wrapper_for_test(api_wrapper)
    yield api_wrapper
    mcp_server.set_wrapper_for_test(original)


class TestMCPWrapper:
    """Test MCP wrapper functions using AnkiWrapper directly."""

    def test_get_deck_names(self):
        """Test get_deck_names MCP tool."""
        from anki_connect_server.mcp_server import get_deck_names

        result = get_deck_names()
        assert "Default" in result

    def test_get_deck_names_and_ids(self):
        """Test get_deck_names_and_ids MCP tool."""
        from anki_connect_server.mcp_server import get_deck_names_and_ids

        result = get_deck_names_and_ids()
        assert "Default" in result

    def test_create_deck(self):
        """Test create_deck MCP tool."""
        from anki_connect_server.mcp_server import create_deck

        deck_id = create_deck("MCPTestDeck")
        assert deck_id > 0

    def test_delete_decks(self):
        """Test delete_decks MCP tool."""
        from anki_connect_server.mcp_server import create_deck, delete_decks

        create_deck("ToDeleteMCP")
        result = delete_decks(["ToDeleteMCP"])
        assert result is True

    def test_get_model_names(self):
        """Test get_model_names MCP tool."""
        from anki_connect_server.mcp_server import get_model_names

        result = get_model_names()
        assert "Basic" in result

    def test_get_model_field_names(self):
        """Test get_model_field_names MCP tool."""
        from anki_connect_server.mcp_server import get_model_field_names

        result = get_model_field_names("Basic")
        assert "Front" in result
        assert "Back" in result

    def test_add_note(self):
        """Test add_note MCP tool."""
        from anki_connect_server.mcp_server import add_note

        note_id = add_note("Default", "Basic", {"Front": "Test", "Back": "Answer"})
        assert note_id is not None

    def test_find_notes(self):
        """Test find_notes MCP tool."""
        from anki_connect_server.mcp_server import add_note, find_notes

        add_note("Default", "Basic", {"Front": "FindMe", "Back": "Test"})
        result = find_notes("FindMe")
        assert len(result) > 0

    def test_get_notes_info(self):
        """Test get_notes_info MCP tool."""
        from anki_connect_server.mcp_server import add_note, get_notes_info

        note_id = add_note("Default", "Basic", {"Front": "Test", "Back": "Test"})
        assert note_id is not None
        result = get_notes_info([note_id])
        assert len(result) == 1
        assert result[0]["noteId"] == note_id
        # Upstream parity: card ids belonging to the note (issue #21).
        cards = cast(list[int], result[0]["cards"])
        assert len(cards) == 1
        assert isinstance(cards[0], int)

    def test_delete_notes(self):
        """Test delete_notes MCP tool."""
        from anki_connect_server.mcp_server import add_note, delete_notes

        note_id = add_note("Default", "Basic", {"Front": "ToDelete", "Back": "Test"})
        assert note_id is not None
        result = delete_notes([note_id])
        assert result is True

    def test_find_cards(self):
        """Test find_cards MCP tool."""
        from anki_connect_server.mcp_server import add_note, find_cards

        add_note("Default", "Basic", {"Front": "CardTest", "Back": "Test"})
        result = find_cards("CardTest")
        assert len(result) > 0

    def test_get_cards_info(self):
        """Test get_cards_info MCP tool."""
        from anki_connect_server.mcp_server import add_note, find_cards, get_cards_info

        add_note("Default", "Basic", {"Front": "Test", "Back": "Test"})
        card_ids = find_cards("Test")
        result = get_cards_info(card_ids)
        assert len(result) > 0

    def test_suspend_cards(self):
        """Test suspend_cards MCP tool."""
        from anki_connect_server.mcp_server import add_note, find_cards, suspend_cards

        add_note("Default", "Basic", {"Front": "SuspendMe", "Back": "Test"})
        card_ids = find_cards("SuspendMe")
        result = suspend_cards(card_ids)
        assert result is True

    def test_unsuspend_cards(self):
        """Test unsuspend_cards MCP tool."""
        from anki_connect_server.mcp_server import (
            add_note,
            find_cards,
            suspend_cards,
            unsuspend_cards,
        )

        add_note("Default", "Basic", {"Front": "UnsuspendMe", "Back": "Test"})
        card_ids = find_cards("UnsuspendMe")
        suspend_cards(card_ids)
        result = unsuspend_cards(card_ids)
        assert result is True

    def test_are_suspended(self):
        """Test are_suspended MCP tool."""
        from anki_connect_server.mcp_server import (
            add_note,
            are_suspended,
            find_cards,
            suspend_cards,
        )

        add_note("Default", "Basic", {"Front": "SuspendedCheck", "Back": "Test"})
        card_ids = find_cards("SuspendedCheck")
        suspend_cards(card_ids)
        result = are_suspended(card_ids)
        assert result[0] is True

    def test_are_due(self):
        """Test are_due MCP tool."""
        from anki_connect_server.mcp_server import add_note, are_due, find_cards

        add_note("Default", "Basic", {"Front": "DueCheck", "Back": "Test"})
        card_ids = find_cards("DueCheck")
        result = are_due(card_ids)
        assert len(result) == 1

    def test_get_card_intervals(self):
        """Test get_card_intervals MCP tool."""
        from anki_connect_server.mcp_server import add_note, find_cards, get_card_intervals

        add_note("Default", "Basic", {"Front": "IntervalTest", "Back": "Test"})
        card_ids = find_cards("IntervalTest")
        result = get_card_intervals(card_ids)
        assert len(result) == 1

    def test_get_all_tags(self):
        """Test get_all_tags MCP tool."""
        from anki_connect_server.mcp_server import get_all_tags

        result = get_all_tags()
        assert isinstance(result, list)

    def test_get_media_dir_path(self):
        """Test get_media_dir_path MCP tool."""
        from anki_connect_server.mcp_server import get_media_dir_path

        result = get_media_dir_path()
        assert result is not None

    def test_cards_to_notes(self):
        """Test cards_to_notes MCP tool."""
        from anki_connect_server.mcp_server import add_note, cards_to_notes, find_cards

        note_id = add_note("Default", "Basic", {"Front": "CardsToNotes", "Back": "Test"})
        card_ids = find_cards("CardsToNotes")
        result = cards_to_notes(card_ids)
        assert note_id in result

    def test_change_deck(self):
        """Test change_deck MCP tool."""
        from anki_connect_server.mcp_server import add_note, change_deck, create_deck, find_cards

        create_deck("MCPNewDeck")
        add_note("Default", "Basic", {"Front": "MoveMe", "Back": "Test"})
        card_ids = find_cards("MoveMe")
        result = change_deck(card_ids, "MCPNewDeck")
        assert result is True

    def test_get_deck_config(self):
        """Test get_deck_config MCP tool."""
        from anki_connect_server.mcp_server import get_deck_config

        result = get_deck_config("Default")
        assert isinstance(result, dict)

    def test_get_model_templates(self):
        """Test get_model_templates MCP tool."""
        from anki_connect_server.mcp_server import get_model_templates

        result = get_model_templates("Basic")
        assert "Card 1" in result

    def test_get_model_styling(self):
        """Test get_model_styling MCP tool."""
        from anki_connect_server.mcp_server import get_model_styling

        result = get_model_styling("Basic")
        assert "css" in result

    def test_create_model(self):
        """Test create_model MCP tool."""
        from anki_connect_server.mcp_server import (
            create_model,
            get_model_field_names,
            get_model_templates,
        )

        result = create_model(
            "MCPTestModel",
            ["Front", "Back", "Extra"],
            {"Card 1": {"Front": "{{Front}}", "Back": "{{Back}}"}},
            css=".card { color: blue; }",
        )
        assert result is True
        assert get_model_field_names("MCPTestModel") == ["Front", "Back", "Extra"]
        templates = get_model_templates("MCPTestModel")
        assert templates["Card 1"]["Front"] == "{{Front}}"

    def test_create_model_cloze(self):
        """Test create_model MCP tool with a cloze model."""
        from anki_connect_server.mcp_server import create_model

        result = create_model(
            "MCPClozeModel",
            ["Text"],
            {"Cloze": {"Front": "{{cloze:Text}}", "Back": "{{cloze:Text}}"}},
            is_cloze=True,
        )
        assert result is True

    def test_model_field_management(self):
        """Test model_add_field / model_rename_field / model_reposition_field /
        model_remove_field MCP tools."""
        from anki_connect_server.mcp_server import (
            get_model_field_names,
            model_add_field,
            model_remove_field,
            model_rename_field,
            model_reposition_field,
        )

        assert model_add_field("Basic", "MCPExtra") is True
        names = get_model_field_names("Basic")
        assert names[-1] == "MCPExtra"

        assert model_reposition_field("Basic", "MCPExtra", 0) is True
        assert get_model_field_names("Basic")[0] == "MCPExtra"

        assert model_rename_field("Basic", "MCPExtra", "MCPRenamed") is True
        names = get_model_field_names("Basic")
        assert "MCPRenamed" in names and "MCPExtra" not in names

        assert model_remove_field("Basic", "MCPRenamed") is True
        assert "MCPRenamed" not in get_model_field_names("Basic")

    def test_model_field_errors(self):
        """Field operations raise for unknown model/field or duplicate field."""
        from anki_connect_server.mcp_server import (
            model_add_field,
            model_remove_field,
        )

        with pytest.raises(ValueError, match="Model not found"):
            model_add_field("NoSuchModelMCP", "F")
        with pytest.raises(ValueError, match="Field already exists"):
            model_add_field("Basic", "Front")
        with pytest.raises(ValueError, match="Field not found"):
            model_remove_field("Basic", "NoSuchFieldMCP")

    def test_update_note_fields(self):
        """Test update_note_fields MCP tool."""
        from anki_connect_server.mcp_server import (
            add_note,
            get_notes_info,
            update_note_fields,
        )

        note_id = add_note("Default", "Basic", {"Front": "Old", "Back": "B"})
        assert note_id is not None
        assert update_note_fields(note_id, {"Front": "New"}) is True
        info = get_notes_info([note_id])[0]
        fields = cast(dict[str, JsonObject], info["fields"])
        front = fields["Front"]
        back = fields["Back"]
        assert front["value"] == "New"
        assert back["value"] == "B"

    def test_update_note(self):
        """Test update_note MCP tool (fields and/or tags)."""
        from anki_connect_server.mcp_server import (
            add_note,
            get_notes_info,
            update_note,
        )

        note_id = add_note("Default", "Basic", {"Front": "Old", "Back": "B"})
        assert note_id is not None
        assert update_note(note_id, fields={"Front": "F2"}, tags=["t1", "t2"]) is True
        info = get_notes_info([note_id])[0]
        fields = cast(dict[str, JsonObject], info["fields"])
        assert fields["Front"]["value"] == "F2"
        assert cast(list[str], info["tags"]) == ["t1", "t2"]

        # Tags-only update must leave fields untouched.
        assert update_note(note_id, tags=["only"]) is True
        info = get_notes_info([note_id])[0]
        assert cast(list[str], info["tags"]) == ["only"]
        fields = cast(dict[str, JsonObject], info["fields"])
        assert fields["Front"]["value"] == "F2"

        # Fields-only update must leave tags untouched.
        assert update_note(note_id, fields={"Back": "B2"}) is True
        info = get_notes_info([note_id])[0]
        assert cast(list[str], info["tags"]) == ["only"]
        fields = cast(dict[str, JsonObject], info["fields"])
        assert fields["Back"]["value"] == "B2"

    def test_update_model_templates_and_styling(self):
        """Test update_model_templates / update_model_styling MCP tools."""
        from anki_connect_server.mcp_server import (
            get_model_styling,
            get_model_templates,
            update_model_styling,
            update_model_templates,
        )

        assert update_model_templates("Basic", {"Card 1": {"Front": "Q: {{Front}}"}}) is True
        assert get_model_templates("Basic")["Card 1"]["Front"] == "Q: {{Front}}"

        css = ".card { font-family: mono; }"
        assert update_model_styling("Basic", css) is True
        assert get_model_styling("Basic")["css"] == css

    def test_get_api_version(self):
        """Test get_api_version MCP tool."""
        from anki_connect_server.mcp_server import get_api_version

        result = get_api_version()
        assert result == 6

    def test_retrieve_media_file_not_found(self):
        """Test retrieve_media_file returns None for missing file."""
        from anki_connect_server.mcp_server import retrieve_media_file

        result = retrieve_media_file("nonexistent_mcp.txt")
        assert result is None


@pytest.mark.parametrize("ease", [1, 2, 3, 4])
def test_native_mcp_review(ease):
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_cards_info,
        get_num_cards_reviewed_by_day,
        get_num_cards_reviewed_today,
        get_reviews_of_cards,
    )

    add_note("Default", "Basic", {"Front": "Review", "Back": "Answer"})
    card_id = find_cards("Review")[0]
    from anki_connect_server.mcp_server import get_cards_info as card_info

    token = cast(str, card_info([card_id])[0]["review_token"])
    before = get_cards_info([card_id])[0]
    assert get_reviews_of_cards([card_id])[card_id] == []
    assert answer_card(card_id, ease, 0, token) is True
    after = get_cards_info([card_id])[0]
    assert after["reps"] != before["reps"]
    history = get_reviews_of_cards([card_id])[card_id]
    assert len(history) == 1
    assert history[0]["ease"] == ease
    assert get_num_cards_reviewed_today() == 1
    assert get_num_cards_reviewed_by_day()


def test_mcp_deck_stats_unknown_deck():
    from anki_connect_server.mcp_server import get_deck_names, get_deck_stats

    assert get_deck_stats(["Default"])
    before = get_deck_names()
    with pytest.raises(ValueError, match="Unknown deck"):
        get_deck_stats(["MissingDeck"])
    assert get_deck_names() == before


def test_native_mcp_queue():
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        create_deck,
        find_cards,
        get_next_card,
        get_next_intervals,
        get_review_queue,
        get_reviews_of_cards,
    )

    deck_id = create_deck("ReviewQueue")
    add_note("ReviewQueue", "Basic", {"Front": "QueueTest", "Back": "Answer"})
    add_note("Default", "Basic", {"Front": "OtherDeck", "Back": "Answer"})
    card_id = find_cards("QueueTest")[0]
    from anki_connect_server.mcp_server import get_cards_info as card_info

    token = cast(str, card_info([card_id])[0]["review_token"])
    queue = get_review_queue(deck_id)
    assert queue["new_count"] == 1
    card = get_next_card(deck_id)
    assert card is not None
    assert card["cardId"] == card_id
    intervals = get_next_intervals(card_id)
    assert set(intervals) == {"again", "hard", "good", "easy"}
    assert all(intervals.values())
    assert get_reviews_of_cards([card_id])[card_id] == []
    assert answer_card(card_id, 4, 0, token)
    assert get_next_card(deck_id) is None


def test_native_mcp_queue_validation():
    from anki_connect_server.mcp_server import get_review_queue

    with pytest.raises(ValueError, match="Unknown deck"):
        get_review_queue(-1)
    with pytest.raises(ValueError, match="limit"):
        get_review_queue(1, 0)


def test_native_mcp_review_persists_after_reopen(api_wrapper):
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_cards_info,
        get_reviews_of_cards,
    )

    add_note("Default", "Basic", {"Front": "PersistReview", "Back": "Answer"})
    card_id = find_cards("PersistReview")[0]
    from anki_connect_server.mcp_server import get_cards_info as card_info

    token = cast(str, card_info([card_id])[0]["review_token"])
    assert answer_card(card_id, 4, 0, token)
    history = get_reviews_of_cards([card_id])[card_id]
    card = get_cards_info([card_id])[0]
    api_wrapper._reopen_collection()  # pyright: ignore[reportPrivateUsage]
    assert get_reviews_of_cards([card_id])[card_id] == history
    reopened = get_cards_info([card_id])[0]
    assert reopened["interval"] == card["interval"]
    assert reopened["reps"] == card["reps"]


def test_duplicate_mcp_review_rejected():
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_reviews_of_cards,
    )

    add_note("Default", "Basic", {"Front": "DuplicateReview", "Back": "Answer"})
    card_id = find_cards("DuplicateReview")[0]
    from anki_connect_server.mcp_server import get_cards_info as card_info

    token = cast(str, card_info([card_id])[0]["review_token"])
    assert answer_card(card_id, 4, 0, token)
    with pytest.raises(ValueError, match="Stale review"):
        answer_card(card_id, 4, 0, token)
    assert len(get_reviews_of_cards([card_id])[card_id]) == 1


def test_concurrent_mcp_deck_selection():
    from concurrent.futures import ThreadPoolExecutor

    from anki_connect_server.mcp_server import (
        add_note,
        create_deck,
        find_cards,
        get_next_card,
    )

    decks = [create_deck("ConcurrentA"), create_deck("ConcurrentB")]
    add_note("ConcurrentA", "Basic", {"Front": "ConcurrentAlpha", "Back": "A"})
    add_note("ConcurrentB", "Basic", {"Front": "ConcurrentBeta", "Back": "B"})
    expected = [find_cards("ConcurrentAlpha")[0], find_cards("ConcurrentBeta")[0]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(get_next_card, decks * 5))
    for index, card in enumerate(results):
        assert card is not None
        assert card["cardId"] == expected[index % 2]


def test_mcp_queue_daily_new_limit(api_wrapper):
    from anki_connect_server.mcp_server import add_note, create_deck, get_review_queue

    deck_id = create_deck("LimitedQueue")
    config = api_wrapper.col.decks.get_config(1)
    config["new"]["perDay"] = 1
    api_wrapper.col.decks.update_config(config)
    for index in range(3):
        add_note("LimitedQueue", "Basic", {"Front": f"Limit{index}", "Back": "A"})
    queue = get_review_queue(deck_id, 10)
    assert queue["new_count"] == 1
    assert len(cast(list[JsonObject], queue["cards"])) == 1


def test_mcp_review_with_fsrs_enabled(api_wrapper):
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_next_intervals,
        get_reviews_of_cards,
    )

    api_wrapper.col.set_config("fsrs", True)
    assert api_wrapper.col.get_config("fsrs") is True
    add_note("Default", "Basic", {"Front": "FSRSReview", "Back": "Answer"})
    card_id = find_cards("FSRSReview")[0]
    from anki_connect_server.mcp_server import get_cards_info as card_info

    token = cast(str, card_info([card_id])[0]["review_token"])
    assert get_next_intervals(card_id)["easy"]
    assert answer_card(card_id, 4, 0, token)
    assert get_reviews_of_cards([card_id])[card_id][0]["ease"] == 4


def test_mcp_queue_matches_native_order(api_wrapper):
    from anki.scheduler.v3 import Scheduler  # pyright: ignore[reportMissingTypeStubs]

    from anki_connect_server.mcp_server import add_note, create_deck, get_review_queue

    deck_id = create_deck("OrderedQueue")
    for index in range(3):
        add_note("OrderedQueue", "Basic", {"Front": f"Order{index}", "Back": "A"})
    queue = get_review_queue(deck_id, 3)
    scheduler = api_wrapper.col.sched
    assert isinstance(scheduler, Scheduler)
    native = scheduler.get_queued_cards(fetch_limit=3)
    assert [card["cardId"] for card in cast(list[JsonObject], queue["cards"])] == [
        entry.card.id for entry in native.cards
    ]


def test_review_wrong_token_correct_reps():
    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_reviews_of_cards,
    )

    add_note("Default", "Basic", {"Front": "WrongToken", "Back": "A"})
    card_id = find_cards("WrongToken")[0]
    with pytest.raises(ValueError, match="Stale review token"):
        answer_card(card_id, 4, 0, "wrong")
    assert get_reviews_of_cards([card_id])[card_id] == []


def test_concurrent_same_card_review():
    from concurrent.futures import ThreadPoolExecutor

    from anki_connect_server.mcp_server import (
        add_note,
        answer_card,
        find_cards,
        get_cards_info,
        get_reviews_of_cards,
    )

    add_note("Default", "Basic", {"Front": "ConcurrentReview", "Back": "A"})
    card_id = find_cards("ConcurrentReview")[0]
    token = cast(str, get_cards_info([card_id])[0]["review_token"])

    def submit(_: int) -> bool:
        try:
            return answer_card(card_id, 4, 0, token)
        except ValueError as error:
            if "Stale review" not in str(error):
                raise
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [False, True]
    assert len(get_reviews_of_cards([card_id])[card_id]) == 1


def test_mixed_concurrent_queue_and_note_writes():
    from concurrent.futures import ThreadPoolExecutor

    from anki_connect_server.mcp_server import add_note, create_deck, get_next_card

    deck_id = create_deck("MixedQueue")
    add_note("MixedQueue", "Basic", {"Front": "StableCard", "Back": "A"})

    def write(index: int) -> None:
        assert add_note("Default", "Basic", {"Front": f"Mixed{index}", "Back": "A"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        for index in range(5):
            pending = pool.submit(write, index)
            card = pool.submit(get_next_card, deck_id).result()
            pending.result()
            assert card is not None
            assert card["deckName"] == "MixedQueue"


def _tutor_candidate(name: str = "chosen", deck: str = "Tutor") -> int:
    from anki_connect_server import mcp_server as m

    if not m.find_cards("Front:anchor"):
        m.add_note("Default", "Basic", {"Front": "anchor", "Back": "old"})
    m.create_deck(deck)
    m.add_note(deck, "Basic", {"Front": name, "Back": "example"})
    cid = m.find_cards(f"Front:{name}")[0]
    head = m.get_next_card(1)
    assert head and head["cardId"] != cid
    return cid


@pytest.mark.parametrize("ease", [1, 2, 3, 4])
def test_tutor_native_rating_once(api_wrapper, ease):
    from concurrent.futures import ThreadPoolExecutor

    from anki_connect_server import mcp_server as m

    cid = _tutor_candidate()
    token = cast(str, m.get_tutor_card(cid)["review_token"])

    def submit(_: int) -> bool:
        try:
            return m.answer_card(cid, ease, 0, token)
        except ValueError as exc:
            if "Stale" not in str(exc):
                raise
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [False, True]
    api_wrapper._reopen_collection()
    rows = m.get_reviews_of_cards([cid])[cid]
    assert len(rows) == 1 and rows[0]["ease"] == ease
    assert api_wrapper.col.get_card(cid).reps == 1
    assert api_wrapper.col.decks.current()["id"] == 1
    with pytest.raises(ValueError, match="Stale"):
        m.answer_card(cid, ease, 0, token)


@pytest.mark.parametrize("mode", ["suspended", "manual", "sibling", "learning", "review"])
def test_tutor_ineligible_no_write(api_wrapper, mode):
    from anki_connect_server import mcp_server as m

    cid = _tutor_candidate()
    col = api_wrapper.col
    if mode == "suspended":
        col.sched.suspend_cards([cid])
    elif mode in ("manual", "sibling"):
        col.sched.bury_cards([cid], manual=mode == "manual")
    else:
        token = cast(str, m.get_tutor_card(cid)["review_token"])
        assert m.answer_card(cid, 3 if mode == "learning" else 4, 0, token)
    card = m.get_cards_info([cid])[0]
    history = m.get_reviews_of_cards([cid])
    reason = "suspended|buried|not due"
    with pytest.raises(ValueError, match=reason):
        m.get_tutor_card(cid)
    with pytest.raises(ValueError, match=reason):
        m.answer_card(cid, 2, cast(int, card["reps"]), cast(str, card["review_token"]))
    assert m.get_reviews_of_cards([cid]) == history
    assert m.get_cards_info([cid])[0] == card


@pytest.mark.parametrize("queue", [0, 2, 3])
def test_tutor_last_slot_rechecked(api_wrapper, queue):
    from anki_connect_server import mcp_server as m

    c = api_wrapper.col
    first = _tutor_candidate("first")
    second = _tutor_candidate("second")
    if queue:
        for cid in (first, second):
            card = c.get_card(cid)
            card.type = 2 if queue == 2 else 1
            card.queue = queue
            card.due = c.sched.today
            card.left = 1001
            card.ivl = 10
            c.update_card(card)
    cfg = c.decks.get_config(1)
    cfg["rev" if queue else "new"]["perDay"] = 1
    c.decks.update_config(cfg)
    # Choose the second card despite only one slot. The first token stays
    # current, but Anki must have accounted for the other answer.
    token = cast(str, m.get_tutor_card(first)["review_token"])
    assert m.answer_card(second, 4, 0, cast(str, m.get_tutor_card(second)["review_token"]))
    with pytest.raises(ValueError, match="limit"):
        m.answer_card(first, 4, 0, token)
    assert m.get_reviews_of_cards([first])[first] == []


def test_tutor_parent_limit(api_wrapper):
    from anki_connect_server import mcp_server as m

    c = api_wrapper.col
    cid = _tutor_candidate(deck="Parent::Child")
    parent = c.decks.by_name("Parent")
    parent["newLimit"] = 0
    c.decks.save(parent)
    with pytest.raises(ValueError, match="limit"):
        m.get_tutor_card(cid)


def test_tutor_same_deck_outside_limited_queue(api_wrapper):
    from anki_connect_server import mcp_server as m

    c = api_wrapper.col
    cfg = c.decks.get_config(1)
    cfg["new"]["perDay"] = 1
    c.decks.update_config(cfg)
    cid = _tutor_candidate(deck="Default")
    token = cast(str, m.get_tutor_card(cid)["review_token"])
    assert m.answer_card(cid, 4, 0, token)
    assert m.get_next_card(1) is None
    assert m.get_reviews_of_cards([cid])[cid][0]["ease"] == 4


def test_tutor_review_limit_caps_new(api_wrapper):
    from anki_connect_server import mcp_server as m

    cid = _tutor_candidate()
    c = api_wrapper.col
    cfg = c.decks.get_config(1)
    cfg["rev"]["perDay"] = 0
    c.decks.update_config(cfg)
    with pytest.raises(ValueError, match="limit"):
        m.get_tutor_card(cid)


@pytest.mark.parametrize("apply_parents", [False, True])
def test_subdeck_native_head_vs_tutor(api_wrapper, apply_parents):
    from anki_connect_server import mcp_server as m

    col = api_wrapper.col
    col.set_config("applyAllParentLimits", apply_parents)
    did = m.create_deck("Parent::Child")
    m.add_note("Parent::Child", "Basic", {"Front": "child", "Back": "answer"})
    cid = m.find_cards("Front:child")[0]
    parent = col.decks.by_name("Parent")
    parent["newLimit"] = 0
    col.decks.save(parent)
    head = m.get_next_card(did)
    original = m.get_cards_info([cid])[0]
    with pytest.raises(ValueError, match="limit"):
        m.get_tutor_card(cid)
    with pytest.raises(ValueError, match="limit"):
        m.answer_card(cid, 3, 0, cast(str, original["review_token"]))
    assert m.get_cards_info([cid])[0] == original
    assert m.get_reviews_of_cards([cid])[cid] == []
    if apply_parents:
        assert head is None
        return
    assert head is not None
    assert head["cardId"] == cid
    token = cast(str, head["review_token"])
    assert m.answer_card(cid, 3, 0, token)
    with pytest.raises(ValueError, match="Stale"):
        m.answer_card(cid, 3, 0, token)
    assert [r["ease"] for r in m.get_reviews_of_cards([cid])[cid]] == [3]


@pytest.mark.parametrize("apply_parents", [False, True])
def test_subdeck_tutor_rechecks_last_parent_slot(api_wrapper, apply_parents):
    from anki_connect_server import mcp_server as m

    col = api_wrapper.col
    col.set_config("applyAllParentLimits", apply_parents)
    did = m.create_deck("Parent::Child")
    m.create_deck("Parent::Sibling")
    parent = col.decks.by_name("Parent")
    parent["newLimit"] = 1
    col.decks.save(parent)
    for name in ("Child", "Sibling"):
        m.add_note(f"Parent::{name}", "Basic", {"Front": name, "Back": "answer"})
    cid = m.find_cards("Front:Child")[0]
    sid = m.find_cards("Front:Sibling")[0]
    tutor = m.get_tutor_card(cid)
    assert m.answer_card(sid, 4, 0, cast(str, m.get_tutor_card(sid)["review_token"]))
    assert len(m.get_reviews_of_cards([sid])[sid]) == 1
    head = m.get_next_card(did)
    assert (head is None) == apply_parents
    with pytest.raises(ValueError, match="limit"):
        m.answer_card(cid, 3, 0, cast(str, tutor["review_token"]))
    assert m.get_cards_info([cid])[0] == tutor
    assert m.get_reviews_of_cards([cid])[cid] == []
    if head is not None:
        assert m.answer_card(cid, 3, 0, cast(str, head["review_token"]))
        assert len(m.get_reviews_of_cards([cid])[cid]) == 1


def test_native_token_rejects_changed_study_deck():
    from anki_connect_server import mcp_server as m

    did = m.create_deck("Parent::Child")
    m.add_note("Parent::Child", "Basic", {"Front": "child", "Back": "answer"})
    cid = m.find_cards("Front:child")[0]
    head = m.get_next_card(did)
    assert head is not None
    parent = m.get_next_card(m.get_deck_names_and_ids()["Parent"])
    assert parent is not None
    assert parent["cardId"] == cid
    with pytest.raises(ValueError, match="Stale"):
        m.answer_card(cid, 3, 0, cast(str, head["review_token"]))
    assert m.get_reviews_of_cards([cid])[cid] == []


def test_scheduled_head_loses_last_slot_to_tutor(api_wrapper):
    from anki_connect_server import mcp_server as m

    col = api_wrapper.col
    col.set_config("applyAllParentLimits", True)
    did = m.create_deck("Parent::Child")
    parent = col.decks.by_name("Parent")
    parent["newLimit"] = 1
    col.decks.save(parent)
    for name in ("first", "second"):
        m.add_note("Parent::Child", "Basic", {"Front": name, "Back": "answer"})
    head = m.get_next_card(did)
    assert head is not None
    cid = cast(int, head["cardId"])
    original = m.get_cards_info([cid])[0]
    other = next(card for card in m.find_cards("deck:Parent") if card != cid)
    assert m.answer_card(other, 4, 0, cast(str, m.get_tutor_card(other)["review_token"]))
    with pytest.raises(ValueError, match="Stale review queue"):
        m.answer_card(cid, 3, 0, cast(str, head["review_token"]))
    assert m.get_next_card(did) is None
    assert m.get_cards_info([cid])[0] == original
    assert m.get_reviews_of_cards([cid])[cid] == []
    assert len(m.get_reviews_of_cards([other])[other]) == 1


@pytest.mark.timeout(60)
def test_loopback_tutor_review_sync():
    """Run the isolated two-client regression in both CI Python jobs."""
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "e2e" / "check_review_sync.py"
    subprocess.run([sys.executable, str(script)], check=True, timeout=50)  # noqa: S603
