"""Optional, single-process MCP synchronization. Never replay a local write."""

import logging
import threading
import time
from collections.abc import Callable

from anki_connect_server.sync import FullSyncRequiredError, SyncResult
from anki_connect_server.types import JsonObject

logger = logging.getLogger(__name__)


class AutoSync:
    def __init__(
        self,
        lock: threading.RLock,
        transfer: Callable[[], SyncResult],
        *,
        interval: float = 900,
        quiet: float = 60,
    ) -> None:
        self.condition = threading.Condition(lock)
        self.transfer = transfer
        self.interval = interval
        self.quiet = quiet
        self.periodic = time.monotonic()
        self.pending: float | None = None
        self.stopped = False
        self.worker = threading.Thread(target=self.run, name="anki-auto-sync", daemon=True)
        self.status: JsonObject = {"outcome": "starting"}

    def changed(self) -> None:
        with self.condition:
            self.pending = time.monotonic() + self.quiet
            self.condition.notify_all()

    def stop(self) -> None:
        with self.condition:
            self.stopped = True
            self.condition.notify_all()
        self.worker.join()

    def run(self) -> None:
        # The condition uses the same reentrant lock as all MCP reads and writes.
        with self.condition:
            while not self.stopped:
                due = self.periodic if self.pending is None else min(self.periodic, self.pending)
                delay = due - time.monotonic()
                if delay > 0:
                    self.condition.wait(delay)
                    continue
                self.pending = None
                self.status["attempt_unix"] = int(time.time())
                try:
                    result = self.transfer()
                except FullSyncRequiredError:
                    self.status["outcome"] = "full_sync_required"
                    logger.warning(
                        "Automatic sync paused until restart. One-way transfer required."
                    )
                    return
                except Exception as exc:
                    self.status["outcome"] = "error"
                    logger.warning(
                        "Automatic sync failed (%s). No write replay.", type(exc).__name__
                    )
                else:
                    self.status["outcome"] = result.collection.outcome.value
                    self.status["success_unix"] = int(time.time())
                    logger.info("Automatic sync completed (%s)", result.collection.outcome)
                self.periodic = time.monotonic() + self.interval
