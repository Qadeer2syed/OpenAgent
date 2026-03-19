"""OpenAI Whisper STT provider (file-based, not streaming)."""

from __future__ import annotations

import asyncio
import io
import logging
import tempfile
from typing import Callable, Optional

from .base import STTProvider

logger = logging.getLogger(__name__)


class WhisperSTT(STTProvider):
    """
    OpenAI Whisper STT.

    Whisper is not a streaming API — audio is buffered then transcribed
    in one shot when stop() is called. Partial callbacks fire with an
    in-progress indicator; final fires with the completed transcript.
    """

    def __init__(self, config: dict):
        self.api_key: Optional[str] = config.get("api_key")
        self.model: str = config.get("model", "whisper-1")
        self.language: Optional[str] = config.get("language")
        self._on_partial: Optional[Callable[[str], None]] = None
        self._on_final: Optional[Callable[[str], None]] = None
        self._audio_buffer: list[bytes] = []
        self._running = False

    async def start(
        self,
        on_partial: Callable[[str], None],
        on_final: Callable[[str], None],
    ) -> None:
        self._on_partial = on_partial
        self._on_final = on_final
        self._audio_buffer = []
        self._running = True
        logger.debug("WhisperSTT recording started")

    async def send_audio(self, chunk: bytes) -> None:
        if self._running:
            self._audio_buffer.append(chunk)
            # Signal that we're receiving audio
            if self._on_partial:
                self._on_partial("[listening...]")

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False

        if not self._audio_buffer:
            logger.debug("WhisperSTT: no audio buffered")
            return

        audio_data = b"".join(self._audio_buffer)
        self._audio_buffer = []

        try:
            transcript = await self._transcribe(audio_data)
            if transcript and self._on_final:
                self._on_final(transcript)
        except Exception as exc:
            logger.error(f"WhisperSTT transcription failed: {exc}")

    async def _transcribe(self, audio_data: bytes) -> str:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=self.api_key) if self.api_key else AsyncOpenAI()

        # Whisper expects a file-like object with a name attribute
        audio_file = io.BytesIO(audio_data)
        audio_file.name = "audio.webm"

        kwargs = {"model": self.model, "file": audio_file}
        if self.language:
            lang = self.language.split("-")[0]  # "en-US" → "en"
            kwargs["language"] = lang

        response = await client.audio.transcriptions.create(**kwargs)
        return response.text.strip()
