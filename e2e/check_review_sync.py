"""Run with python e2e/check_review_sync.py. Uses only disposable loopback data."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from anki_connect_server import mcp_server as m
from anki_connect_server.anki_wrapper import AnkiWrapper
from anki_connect_server.config import get_config


def snapshot(cid):
    c = m.get_cards_info([cid])[0]
    rows = m.get_reviews_of_cards([cid])[cid]
    return [c[key] for key in ("reps", "interval", "due", "queue")], sorted(
        (r["id"], r["ease"], r["ivl"], r["lastIvl"]) for r in rows
    )


def test_pair(a, b):
    use = m.set_wrapper_for_test
    use(a)
    m.add_note("Default", "Basic", {"Front": "baseline", "Back": "old"})
    print("seed", a.sync_to_ankiweb().collection)
    use(b)
    print("clone", b.sync_to_ankiweb().collection)
    assert m.find_cards("Front:baseline")
    use(a)
    m.create_deck("Tutor")
    m.add_note("Tutor", "Basic", {"Front": "probe", "Back": "example"})
    cid = m.find_cards("Front:probe")[0]
    assert m.get_next_card(1)["cardId"] != cid
    card = m.get_tutor_card(cid)
    assert m.answer_card(cid, 4, card["reps"], card["review_token"])
    with pytest.raises(ValueError, match="Stale"):
        m.answer_card(cid, 4, card["reps"], card["review_token"])
    before = snapshot(cid)
    assert len(before[1]) == 1
    assert before[1][0][1] == 4
    print("off-queue", before, "status", m.get_sync_status())
    use(b)
    assert not m.find_cards("Front:probe")
    use(a)
    m.sync()
    assert snapshot(cid) == before
    use(b)
    print("B receives", m.sync().collection)
    assert m.find_cards("Front:probe") == [cid]
    assert snapshot(cid) == before
    assert m.get_reviews_of_cards([cid])[cid][0]["usn"] >= 0
    m.add_note("Tutor", "Basic", {"Front": "reverse", "Back": "other"})
    rid = m.find_cards("Front:reverse")[0]
    assert m.get_next_card(1)["cardId"] != rid
    card = m.get_tutor_card(rid)
    assert m.answer_card(rid, 3, card["reps"], card["review_token"])
    other = snapshot(rid)
    print("B publishes", m.sync().collection)
    use(a)
    print("A receives", m.sync().collection)
    assert m.find_cards("Front:reverse") == [rid]
    assert snapshot(rid) == other
    assert snapshot(cid) == before
    print("reverse", other, "status", m.get_sync_status())
    assert m.sync().collection.outcome == "no_changes"
    # Advance only the disposable fixture's due timestamp, keeping real history.
    learning = a.col.get_card(rid)
    assert learning.queue in (1, 3)  # may cross the scheduler day boundary
    learning.due = int(time.time()) - 1 if learning.queue == 1 else a.col.sched.today
    a.col.update_card(learning)
    assert m.get_next_card(1)["cardId"] != rid
    card = m.get_tutor_card(rid)
    assert m.answer_card(rid, 4, card["reps"], card["review_token"])
    advanced = snapshot(rid)
    assert len(advanced[1]) == 2
    assert advanced[1][:1] == other[1]
    a._reopen_collection()
    assert snapshot(rid) == advanced
    m.sync()
    use(b)
    m.sync()
    b._reopen_collection()
    assert snapshot(rid) == advanced
    review = b.col.get_card(rid)
    assert review.queue == 2
    review.due = b.col.sched.today
    b.col.update_card(review)
    assert m.get_next_card(1)["cardId"] != rid
    card = m.get_tutor_card(rid)
    assert m.answer_card(rid, 2, card["reps"], card["review_token"])
    final = snapshot(rid)
    assert len(final[1]) == 3
    assert final[1][:2] == advanced[1]
    m.sync()
    use(a)
    m.sync()
    a._reopen_collection()
    assert snapshot(rid) == final
    print("PASS: bidirectional off-queue new, learning and review history", final)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cfg = get_config()
        cfg.ANKIWEB_USER = "lab"
        cfg.ANKIWEB_PASS = secrets.token_hex(16)
        cfg.ANKIWEB_URL = f"http://127.0.0.1:{port}/"
        proc = subprocess.Popen(
            [sys.executable, "-m", "anki.syncserver"],
            env=dict(
                os.environ,
                SYNC_BASE=root + "/server",
                SYNC_HOST="127.0.0.1",
                SYNC_PORT=str(port),
                SYNC_USER1=f"lab:{cfg.ANKIWEB_PASS}",
                RUST_LOG="error",
            ),
        )
        clients = []
        try:
            for name in ("a", "b"):
                d = Path(root) / name
                d.mkdir()
                clients.append(AnkiWrapper(str(d / "collection.anki2")))
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("Server startup failed")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise TimeoutError
            test_pair(*clients)
        finally:
            m.set_wrapper_for_test(None)
            for client in clients:
                client.close()
            proc.terminate()
            proc.wait(timeout=5)
