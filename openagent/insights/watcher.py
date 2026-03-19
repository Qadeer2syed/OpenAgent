"""InsightsWatcher — background asyncio task, runs pipeline every N minutes."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .store import InsightsStore

logger = logging.getLogger(__name__)


class InsightsWatcher:
    def __init__(
        self,
        pipeline: Any,
        store: InsightsStore,
        interval_seconds: int = 1800,  # 30 minutes
        enabled: bool = True,
    ):
        self._pipeline = pipeline
        self._store = store
        self._interval = interval_seconds
        self._enabled = enabled
        self._running = False   # in-process non-reentrant guard
        self._stop = False

    async def _loop(self) -> None:
        """Main watcher loop. Runs pipeline every interval_seconds."""
        while not self._stop:
            if self._enabled and not self._running:
                self._running = True
                await self._run_once()
                self._running = False

            if self._stop:
                break
            await asyncio.sleep(self._interval)

    async def _run_once(self) -> None:
        """Execute one pipeline run, updating watcher state before and after."""
        now = _utcnow_iso()
        next_run = _utcnow_plus(self._interval)
        self._update_state("running", now, next_run, None)
        try:
            run_id = await self._pipeline.run()
            self._update_state("idle", now, next_run, None)
            logger.info("Insights watcher run complete: %s", run_id)
        except Exception as exc:
            logger.error("Insights watcher run failed: %s", exc)
            self._update_state("error", now, next_run, str(exc))

    def _update_state(self, status: str, last_run_at: str, next_run_at: str, error) -> None:
        try:
            state = self._store.load_watcher_state()
            state["status"] = status
            state["last_run_at"] = last_run_at
            state["next_run_at"] = next_run_at
            state["last_error"] = error
            self._store.save_watcher_state(state)
        except Exception as exc:
            logger.warning("Failed to update watcher state: %s", exc)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _utcnow_plus(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")
