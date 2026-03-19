"""Filler response generation during slow tool calls.

When a tool call exceeds 200ms, a filler plays immediately.
If the tool returns before the filler finishes, the filler task is cancelled.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Callable, List, Optional

logger = logging.getLogger(__name__)

_DEFAULT_FILLERS = [
    "Let me check that for you.",
    "One moment please.",
    "I'm looking into that now.",
    "Give me just a second.",
    "Let me pull that up.",
]


class FillerManager:
    """
    Manages filler speech during slow tool calls.

    Usage:
        async with FillerManager(tts_send_fn, delay=0.2) as filler:
            result = await slow_tool_call()
        # Filler auto-cancelled when context exits
    """

    def __init__(
        self,
        send_text: Callable[[str], None],
        delay: float = 0.2,
        fillers: Optional[List[str]] = None,
    ):
        self._send_text = send_text
        self._delay = delay
        self._fillers = fillers or _DEFAULT_FILLERS
        self._filler_index = 0
        self._task: Optional[asyncio.Task] = None

    async def __aenter__(self):
        self._task = asyncio.create_task(self._delayed_filler())
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _delayed_filler(self) -> None:
        """Wait for the delay, then send a filler sentence."""
        await asyncio.sleep(self._delay)
        filler = self._fillers[self._filler_index % len(self._fillers)]
        self._filler_index += 1
        try:
            self._send_text(filler)
            logger.debug(f"Filler sent: {filler!r}")
        except Exception as exc:
            logger.debug(f"Filler send failed: {exc}")

    def cancel(self) -> None:
        """Explicitly cancel the filler if tool returned fast enough."""
        if self._task and not self._task.done():
            self._task.cancel()


async def execute_with_filler(
    tool_coroutine,
    send_text: Callable[[str], None],
    delay: float = 0.2,
) -> any:
    """
    Execute a coroutine; if it takes longer than `delay` seconds,
    fire a filler sentence. Cancel filler if tool returns faster.
    """
    filler_task = asyncio.create_task(_send_after_delay(send_text, delay))
    try:
        result = await tool_coroutine
        return result
    finally:
        if not filler_task.done():
            filler_task.cancel()
            try:
                await filler_task
            except asyncio.CancelledError:
                pass


async def _send_after_delay(send_text: Callable[[str], None], delay: float) -> None:
    await asyncio.sleep(delay)
    filler = _DEFAULT_FILLERS[0]
    try:
        send_text(filler)
    except Exception:
        pass
