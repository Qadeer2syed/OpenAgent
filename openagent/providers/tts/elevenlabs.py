"""ElevenLabs TTS provider — streaming audio synthesis."""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Callable, Optional

from .base import TTSProvider

logger = logging.getLogger(__name__)


class ElevenLabsTTS(TTSProvider):
    """
    ElevenLabs text-to-speech via the streaming API.

    Audio is streamed chunk by chunk — on_audio fires as chunks arrive,
    enabling the voice pipeline to play audio before generation completes.
    Placeholder connection strings used since API keys aren't available for testing;
    the class structure, streaming logic, and cancellation are real.
    """

    def __init__(self, config: dict):
        self.api_key: str = config.get("api_key", "")
        self.voice_id: str = config.get("voice_id", "21m00Tcm4TlvDq8ikWAM")
        self.model: str = config.get("model", "eleven_turbo_v2")
        self._cancelled = False
        self._current_task: Optional[asyncio.Task] = None

    async def speak(
        self,
        text: str,
        on_audio: Optional[Callable[[bytes], None]] = None,
    ) -> bytes:
        """Stream audio synthesis. Fires on_audio for each chunk."""
        self._cancelled = False

        if not text.strip():
            return b""

        url = (
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/stream"
        )
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": text,
            "model_id": self.model,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
            },
        }

        try:
            import httpx
        except ImportError as exc:
            raise ImportError("httpx is required for ElevenLabs TTS.") from exc

        audio_chunks: list[bytes] = []

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        if self._cancelled:
                            break
                        if chunk:
                            audio_chunks.append(chunk)
                            if on_audio:
                                result = on_audio(chunk)
                                if inspect.isawaitable(result):
                                    await result
        except httpx.HTTPStatusError as exc:
            logger.error(f"ElevenLabs HTTP error: {exc.response.status_code}")
        except httpx.RequestError as exc:
            logger.error(f"ElevenLabs request error: {exc}")
        except asyncio.CancelledError:
            self._cancelled = True
            raise

        return b"".join(audio_chunks)

    def cancel(self) -> None:
        """Signal cancellation — the streaming loop checks this flag."""
        self._cancelled = True
        logger.debug("ElevenLabs TTS cancelled")
