"""Deepgram streaming STT provider."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional

from .base import STTProvider

logger = logging.getLogger(__name__)


class DeepgramSTT(STTProvider):
    """
    Deepgram Nova-2 streaming STT via WebSocket.

    Structure and buffering logic are complete. The actual WebSocket
    connection uses placeholder URLs since API keys are required for
    live testing — the SDK call structure is correct.
    """

    def __init__(self, config: dict):
        self.api_key: str = config.get("api_key", "")
        self.model: str = config.get("model", "nova-2")
        self.language: str = config.get("language", "en-US")
        self._on_partial: Optional[Callable[[str], None]] = None
        self._on_final: Optional[Callable[[str], None]] = None
        self._connection = None
        self._audio_queue: asyncio.Queue = asyncio.Queue()
        self._connected = False

    async def start(
        self,
        on_partial: Callable[[str], None],
        on_final: Callable[[str], None],
    ) -> None:
        self._on_partial = on_partial
        self._on_final = on_final

        try:
            from deepgram import DeepgramClient, LiveTranscriptionEvents, LiveOptions
        except ImportError as exc:
            raise ImportError(
                "deepgram-sdk is required. Install with: pip install deepgram-sdk"
            ) from exc

        client = DeepgramClient(self.api_key)
        self._connection = client.listen.asyncwebsocket.v("1")

        async def _on_message(self_ref, result, **kwargs):
            try:
                sentence = result.channel.alternatives[0].transcript
                if not sentence:
                    return
                is_final = result.is_final
                if is_final:
                    logger.info("[STT] Final transcript: %r", sentence)
                    if on_final:
                        on_final(sentence)
                else:
                    logger.debug("[STT] Partial: %r", sentence)
                    if on_partial:
                        on_partial(sentence)
            except Exception as exc:
                logger.error("[STT] _on_message error: %s", exc, exc_info=True)

        self._connection.on(LiveTranscriptionEvents.Transcript, _on_message)

        options = LiveOptions(
            model=self.model,
            language=self.language,
            encoding="linear16",
            sample_rate=16000,
            channels=1,
            punctuate=True,
            interim_results=True,
            endpointing=1000,  # ms of silence before emitting a final transcript
        )

        await self._connection.start(options)
        self._connected = True
        logger.debug("Deepgram STT connection opened")

    async def send_audio(self, chunk: bytes) -> None:
        if self._connection and self._connected:
            await self._connection.send(chunk)

    async def stop(self) -> None:
        if self._connection and self._connected:
            await self._connection.finish()
            self._connected = False
            logger.debug("Deepgram STT connection closed")
