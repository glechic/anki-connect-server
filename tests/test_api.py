"""Integration tests for the FastAPI server."""

import pytest
from httpx import ASGITransport, AsyncClient

from anki_connect_server.api import app


@pytest.fixture
def app_with_wrapper(anki_wrapper):
    """Attach a real AnkiWrapper to app.state for the duration of the test."""
    app.state.anki_wrapper = anki_wrapper
    yield anki_wrapper
    app.state.anki_wrapper = None


@pytest.mark.asyncio
async def test_root_endpoint(app_with_wrapper):
    """Test root endpoint returns health message."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "version", "version": 6})
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_health_endpoint(app_with_wrapper):
    """Test health check endpoint."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_root_get_serves_banner(app_with_wrapper):
    """GET / and /api serve a version banner instead of 405 (E2E P3-6:
    upstream answers empty-body requests with "AnkiConnect v.<version>")."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/", "/api"):
            response = await client.get(path)
            assert response.status_code == 200
            assert "AnkiConnect v.6" in response.text


@pytest.mark.asyncio
async def test_version_action(app_with_wrapper):
    """Test version action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "version", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == 6
        assert data["error"] is None


@pytest.mark.asyncio
async def test_api_reflect_action(app_with_wrapper):
    """Test apiReflect action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "apiReflect", "version": 6, "params": {"scopes": ["actions"]}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is None
        assert data["result"]["scopes"] == ["actions"]
        assert "version" in data["result"]["actions"]


@pytest.mark.asyncio
async def test_request_permission_action(app_with_wrapper):
    """Test requestPermission action: always granted headless."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "requestPermission", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data == {
            "result": {"permission": "granted", "requireApikey": False, "version": 6},
            "error": None,
        }


@pytest.mark.asyncio
async def test_deck_names_action(app_with_wrapper):
    """Test deckNames action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "deckNames", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert "Default" in data["result"]
        assert data["error"] is None


@pytest.mark.asyncio
async def test_deck_names_and_ids_action(app_with_wrapper):
    """Test deckNamesAndIds action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "deckNamesAndIds", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert "Default" in data["result"]


@pytest.mark.asyncio
async def test_create_deck_action(app_with_wrapper):
    """Test createDeck action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "createDeck", "version": 6, "params": {"deck": "NewDeck"}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] > 0


@pytest.mark.asyncio
async def test_model_names_action(app_with_wrapper):
    """Test modelNames action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "modelNames", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert "Basic" in data["result"]


@pytest.mark.asyncio
async def test_model_field_names_action(app_with_wrapper):
    """Test modelFieldNames action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "modelFieldNames", "version": 6, "params": {"modelName": "Basic"}}
        )
        assert response.status_code == 200
        data = response.json()
        assert "Front" in data["result"]
        assert "Back" in data["result"]


@pytest.mark.asyncio
async def test_model_field_rename_action(app_with_wrapper):
    """Test modelFieldRename action."""
    app_with_wrapper.create_model(
        "M5RenameModel",
        ["Front", "Back"],
        [{"Name": "Card 1", "Front": "{{Front}}", "Back": "{{Back}}"}],
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "modelFieldRename",
                "version": 6,
                "params": {
                    "modelName": "M5RenameModel",
                    "oldFieldName": "Back",
                    "newFieldName": "Reverse",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is None
        assert data["error"] is None
    assert "Reverse" in app_with_wrapper.model_field_names("M5RenameModel")


@pytest.mark.asyncio
async def test_find_and_replace_in_models_action(app_with_wrapper):
    """Test findAndReplaceInModels action."""
    app_with_wrapper.create_model(
        "M5ReplaceModel",
        ["Front", "Back"],
        [{"Name": "Card 1", "Front": "MARKER {{Front}}", "Back": "{{Back}}"}],
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "findAndReplaceInModels",
                "version": 6,
                "params": {
                    "modelName": "M5ReplaceModel",
                    "findText": "MARKER",
                    "replaceText": "CHANGED",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == 1
        assert data["error"] is None


@pytest.mark.asyncio
async def test_model_template_add_invalid_action_error_envelope(app_with_wrapper):
    """Invalid template data is reported in the error envelope, not as a 500.

    anki's CardTypeError for a front with no field replacement is caused by
    client-supplied data, so it must surface as {"result": null, "error": ...}
    with HTTP 200 like any other AnkiConnect action error.
    """
    app_with_wrapper.create_model(
        "M5InvalidModel",
        ["Front", "Back"],
        [{"Name": "Card 1", "Front": "{{Front}}", "Back": "{{Back}}"}],
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "modelTemplateAdd",
                "version": 6,
                "params": {
                    "modelName": "M5InvalidModel",
                    "template": {"Name": "Broken", "Front": "no fields here", "Back": "{{Front}}"},
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is None
        assert isinstance(data["error"], str)
        assert "field replacement" in data["error"]


@pytest.mark.asyncio
async def test_add_note_action(app_with_wrapper):
    """Test addNote action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "addNote",
                "version": 6,
                "params": {
                    "note": {
                        "deckName": "Default",
                        "modelName": "Basic",
                        "fields": {"Front": "Hello", "Back": "World"},
                    }
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is not None


@pytest.mark.asyncio
async def test_can_add_notes_with_error_detail_action(app_with_wrapper):
    """Test canAddNotesWithErrorDetail action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "canAddNotesWithErrorDetail",
                "version": 6,
                "params": {
                    "notes": [
                        {
                            "deckName": "Default",
                            "modelName": "Basic",
                            "fields": {"Front": "ApiCanAddDetail", "Back": "World"},
                        }
                    ]
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == [{"canAdd": True}]
        assert data["error"] is None


@pytest.mark.asyncio
async def test_can_add_note_action(app_with_wrapper):
    """Test canAddNote action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "canAddNote",
                "version": 6,
                "params": {
                    "note": {
                        "deckName": "Default",
                        "modelName": "Basic",
                        "fields": {"Front": "CanAddApi", "Back": "World"},
                    }
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data == {"result": True, "error": None}


@pytest.mark.asyncio
async def test_find_notes_action(app_with_wrapper):
    """Test findNotes action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "findNotes", "version": 6, "params": {"query": "deck:Default"}}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["result"], list)


@pytest.mark.asyncio
async def test_notes_info_action(app_with_wrapper):
    """Test notesInfo action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "notesInfo", "version": 6, "params": {"notes": [note_id]}}
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["result"]) == 1
        assert data["result"][0]["noteId"] == note_id
        # Upstream parity: card ids belonging to the note (issue #21).
        expected_cards = [int(c) for c in anki_wrapper.col.card_ids_of_note(note_id)]
        assert data["result"][0]["cards"] == expected_cards


@pytest.mark.asyncio
async def test_delete_notes_action(app_with_wrapper):
    """Test deleteNotes action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "deleteNotes", "version": 6, "params": {"notes": [note_id]}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is None


@pytest.mark.asyncio
async def test_find_cards_action(app_with_wrapper):
    """Test findCards action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "findCards", "version": 6, "params": {"query": "deck:Default"}}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["result"], list)


@pytest.mark.asyncio
async def test_cards_info_action(app_with_wrapper):
    """Test cardsInfo action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "cardsInfo", "version": 6, "params": {"cards": card_ids}}
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["result"]) > 0


@pytest.mark.asyncio
async def test_suspend_action(app_with_wrapper):
    """Test suspend action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "suspend", "version": 6, "params": {"cards": card_ids}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is True


@pytest.mark.asyncio
async def test_unsuspend_action(app_with_wrapper):
    """Test unsuspend action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    anki_wrapper.suspend(card_ids)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "unsuspend", "version": 6, "params": {"cards": card_ids}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is True


@pytest.mark.asyncio
async def test_suspended_action(app_with_wrapper):
    """Test suspended action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    anki_wrapper.suspend(card_ids)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "suspended", "version": 6, "params": {"card": card_ids[0]}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data == {"result": True, "error": None}


@pytest.mark.asyncio
async def test_answer_cards_action(app_with_wrapper):
    """Test answerCards action over HTTP."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "answerCards",
                "version": 6,
                "params": {"answers": [{"cardId": card_ids[0], "ease": 3}]},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data == {"result": [True], "error": None}

        response = await client.post(
            "/",
            json={
                "action": "answerCards",
                "version": 6,
                "params": {"answers": [{"cardId": 999999999, "ease": 3}]},
            },
        )
        assert response.status_code == 200
        assert response.json()["result"] == [False]


@pytest.mark.asyncio
async def test_set_ease_factors_action(app_with_wrapper):
    """Test setEaseFactors action over HTTP."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "setEaseFactors",
                "version": 6,
                "params": {"cards": card_ids, "easeFactors": [3000]},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == [True]
        assert data["error"] is None
        assert anki_wrapper.cards_info(card_ids)[0]["ease"] == 3000


@pytest.mark.asyncio
async def test_get_deck_stats_action(app_with_wrapper):
    """Test getDeckStats action."""
    anki_wrapper = app_with_wrapper
    anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "getDeckStats", "version": 6, "params": {"decks": ["Default"]}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is None
        result = data["result"]
        assert isinstance(result, dict)
        assert len(result) == 1
        entry = next(iter(result.values()))
        assert "new_count" in entry


@pytest.mark.asyncio
async def test_get_num_cards_reviewed_today_action(app_with_wrapper):
    """Test getNumCardsReviewedToday action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    card_ids = anki_wrapper.find_cards(f"nid:{note_id}")
    anki_wrapper.answer_cards([{"cardId": card_ids[0], "ease": 3}])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "getNumCardsReviewedToday", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["result"] >= 1
        assert data["error"] is None


@pytest.mark.asyncio
async def test_get_tags_action(app_with_wrapper):
    """Test getTags action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "getTags", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["result"], list)


@pytest.mark.asyncio
async def test_add_and_remove_tags_action(app_with_wrapper):
    """Test addTags and removeTags actions end-to-end."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "addTags",
                "version": 6,
                "params": {"notes": [note_id], "tags": "foo bar"},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is None
        assert sorted(anki_wrapper.col.get_note(note_id).tags) == ["bar", "foo"]

        response = await client.post(
            "/",
            json={
                "action": "removeTags",
                "version": 6,
                "params": {"notes": [note_id], "tags": "bar"},
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is None
        assert anki_wrapper.col.get_note(note_id).tags == ["foo"]


@pytest.mark.asyncio
async def test_replace_tags_action(app_with_wrapper):
    """Test replaceTags action end-to-end."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    anki_wrapper.add_tags([note_id], "old")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "replaceTags",
                "version": 6,
                "params": {
                    "notes": [note_id],
                    "tag_to_replace": "old",
                    "replace_with_tag": "fresh",
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data == {"result": None, "error": None}

        response = await client.post(
            "/", json={"action": "getNoteTags", "version": 6, "params": {"note": note_id}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == ["fresh"]
        assert data["error"] is None


@pytest.mark.asyncio
async def test_get_note_tags_action(app_with_wrapper):
    """Test getNoteTags action."""
    anki_wrapper = app_with_wrapper
    note_id = anki_wrapper.add_note(
        {"deckName": "Default", "modelName": "Basic", "fields": {"Front": "Test", "Back": "Test"}}
    )
    anki_wrapper.add_tags([note_id], "tag-one tag-two")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", json={"action": "getNoteTags", "version": 6, "params": {"note": note_id}}
        )
        assert response.status_code == 200
        data = response.json()
        assert data == {"result": ["tag-one", "tag-two"], "error": None}


@pytest.mark.asyncio
async def test_get_media_dir_path_action(app_with_wrapper):
    """Test getMediaDirPath action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "getMediaDirPath", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is not None


@pytest.mark.asyncio
async def test_multi_action(app_with_wrapper):
    """Test multi action."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/",
            json={
                "action": "multi",
                "version": 6,
                "params": {
                    "actions": [
                        {"action": "deckNames", "params": {}},
                        {"action": "modelNames", "params": {}},
                    ]
                },
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["result"]) == 2


@pytest.mark.asyncio
async def test_legacy_version_bare_result(app_with_wrapper):
    """Version ≤4 requests receive the bare result with no envelope, per the
    AnkiConnect spec (Yomitan probes at version 2 and relies on this)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for version in (2, 4):
            response = await client.post("/", json={"action": "deckNames", "version": version})
            assert response.status_code == 200
            assert "Default" in response.json()

        response = await client.post("/", json={"action": "version", "version": 2})
        assert response.json() == 6


@pytest.mark.asyncio
async def test_missing_version_defaults_to_legacy_envelope_free_response(app_with_wrapper):
    """A missing version field defaults to 4, so the bare result is returned."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "deckNames"})
        assert response.status_code == 200
        assert "Default" in response.json()


@pytest.mark.asyncio
async def test_legacy_version_error_envelope(app_with_wrapper):
    """Version ≤4 failures still return the {result, error} envelope, matching
    upstream format_exception_reply."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "unknownAction", "version": 2})
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is None
        assert "Unsupported action" in data["error"]


@pytest.mark.asyncio
async def test_version_6_envelope(app_with_wrapper):
    """Version >4 requests keep the standard {result, error} envelope."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "deckNames", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert "Default" in data["result"]
        assert data["error"] is None


@pytest.mark.asyncio
async def test_unknown_action(app_with_wrapper):
    """Test unknown action returns error."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/", json={"action": "unknownAction", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is not None
        assert "Unsupported action" in data["error"]


@pytest.mark.asyncio
async def test_server_error_returns_500(app_with_wrapper, monkeypatch):
    """Unexpected (non-ValueError) exceptions must surface as HTTP 500, not be
    swallowed into a 200 with an error field. A corrupted-collection crash is
    a server fault, not a client error."""
    from anki_connect_server import handlers

    async def boom(wrapper, params):
        raise RuntimeError("collection is corrupted")

    monkeypatch.setitem(handlers.ACTION_HANDLERS, "boom", boom)
    # raise_server_exceptions=False lets the app's exception handler turn the
    # RuntimeError into a 500 response instead of the test transport re-raising.
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.post("/", json={"action": "boom", "version": 6})
        assert response.status_code == 500


@pytest.mark.asyncio
async def test_sync_error_returns_200_with_error(app_with_wrapper, monkeypatch):
    """SyncError (client-caused sync failure) is reported in-body with HTTP 200
    like upstream AnkiConnect's error envelope, not as a server 500 (E2E P2-3:
    wrong credentials / unreachable endpoint / concurrent-lock were 500s)."""
    from anki_connect_server import handlers
    from anki_connect_server.sync import SyncError

    async def bad_sync(wrapper, params):
        raise SyncError("AnkiWeb authentication failed for http://sync.example:8270/: nope")

    monkeypatch.setitem(handlers.ACTION_HANDLERS, "boom", (handlers.EmptyParams, bad_sync))
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.post("/", json={"action": "boom", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["result"] is None
        assert "authentication failed for http://sync.example:8270/" in data["error"]


@pytest.mark.asyncio
async def test_validation_error_returns_200_with_error(app_with_wrapper):
    """Client errors (ValueError subclass) are reported in-body with HTTP 200
    per the AnkiConnect convention so existing clients keep working."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # findNotes requires a 'query' param; missing it raises ValidationError.
        response = await client.post("/", json={"action": "findNotes", "version": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["error"] is not None
        assert "query" in data["error"]


@pytest.mark.asyncio
async def test_invalid_json(app_with_wrapper):
    """Test invalid JSON request."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/", content="invalid json", headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422


@pytest.mark.asyncio
async def test_app_lifespan_creates_and_closes_wrapper(monkeypatch):
    """app_lifespan constructs an AnkiWrapper on startup and closes it on shutdown.

    The ASGITransport-based tests bypass the lifespan (they set
    app.state.anki_wrapper directly), so this exercises the lifespan context
    manager in isolation to cover the create/close path.
    """
    from anki_connect_server.api import app, app_lifespan

    class FakeWrapper:
        def __init__(self, path: str) -> None:
            self.path = path
            self.closed = False

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(
        "anki_connect_server.api.create_anki_wrapper",
        lambda config=None: FakeWrapper("/fake.anki2"),
    )

    # Drive the lifespan async context manager directly.
    async with app_lifespan(app):
        wrapper = getattr(app.state, "anki_wrapper", None)
        assert wrapper is not None
        assert isinstance(wrapper, FakeWrapper)
        assert wrapper.closed is False

    # After exiting the lifespan, the wrapper is closed and state cleared.
    assert wrapper.closed is True
    assert getattr(app.state, "anki_wrapper", None) is None


@pytest.mark.asyncio
async def test_app_lifespan_handles_shutdown_when_wrapper_missing(monkeypatch):
    """app_lifespan's finally tolerates a missing wrapper (e.g. startup failed)."""
    from anki_connect_server.api import app, app_lifespan

    # Make create_anki_wrapper raise so app.state.anki_wrapper is never set.
    def boom(config=None):
        raise RuntimeError("startup failed")

    monkeypatch.setattr("anki_connect_server.api.create_anki_wrapper", boom)

    with pytest.raises(RuntimeError, match="startup failed"):
        async with app_lifespan(app):
            pass

    # State was never set; the finally does not raise.
    assert getattr(app.state, "anki_wrapper", None) is None
