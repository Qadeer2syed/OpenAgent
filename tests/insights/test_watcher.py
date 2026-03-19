"""Tests for InsightsWatcher: interval, non-reentrant, error handling."""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from openagent.insights.watcher import InsightsWatcher


def make_watcher(enabled=True, interval_seconds=1):
    store = MagicMock()
    store.load_watcher_state.return_value = {
        "status": "idle", "enabled": enabled,
        "target_kpi": "deflection_rate", "last_run_at": None,
        "next_run_at": None, "last_error": None,
        "kpi_baselines": {}, "baselines_computed_at": None,
    }
    store.save_watcher_state = MagicMock()
    pipeline = AsyncMock()
    pipeline.run = AsyncMock(return_value="insights-20260318-140000")
    return InsightsWatcher(
        pipeline=pipeline,
        store=store,
        interval_seconds=interval_seconds,
        enabled=enabled,
    )


def test_watcher_runs_pipeline_on_tick():
    watcher = make_watcher(interval_seconds=0)
    run_count = []
    original_run = watcher._pipeline.run

    async def counting_run(*a, **kw):
        run_count.append(1)
        if len(run_count) >= 2:
            watcher._stop = True
        return "insights-test"

    watcher._pipeline.run = counting_run

    asyncio.get_event_loop().run_until_complete(
        asyncio.wait_for(watcher._loop(), timeout=5.0)
    )
    assert len(run_count) >= 1


def test_watcher_skips_run_if_already_running():
    watcher = make_watcher(interval_seconds=0)
    watcher._running = True  # simulate already running
    run_count = []

    async def counting_run(*a, **kw):
        run_count.append(1)
        return "insights-test"

    watcher._pipeline.run = counting_run
    watcher._stop = True  # stop after one tick check

    asyncio.get_event_loop().run_until_complete(
        asyncio.wait_for(watcher._loop(), timeout=5.0)
    )
    assert len(run_count) == 0  # no run while _running=True


def test_watcher_disabled_skips_run():
    watcher = make_watcher(enabled=False, interval_seconds=0)
    run_count = []

    async def counting_run(*a, **kw):
        run_count.append(1)
        return "insights-test"

    watcher._pipeline.run = counting_run
    watcher._stop = True

    asyncio.get_event_loop().run_until_complete(
        asyncio.wait_for(watcher._loop(), timeout=5.0)
    )
    assert len(run_count) == 0


def test_watcher_continues_after_pipeline_error():
    watcher = make_watcher(interval_seconds=0)
    run_count = []

    async def failing_run(*a, **kw):
        run_count.append(1)
        if len(run_count) == 1:
            raise RuntimeError("pipeline exploded")
        watcher._stop = True
        return "insights-test"

    watcher._pipeline.run = failing_run

    asyncio.get_event_loop().run_until_complete(
        asyncio.wait_for(watcher._loop(), timeout=5.0)
    )
    assert len(run_count) >= 2  # recovered and tried again
