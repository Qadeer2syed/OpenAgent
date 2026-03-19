"""Cartesia TTS provider — streaming audio synthesis."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional

from .base import TTSProvider

logger = logging.getLogger(__name__)


class CartesiaTTS(TTSProvider):
    """
    Cartesia Sonic text-to-speech via the streaming API.

    Audio is streamed chunk by chunk for low-latency voice output.
    The class structure, buffering, and cancellation logic are real;
    placeholder connection strings since API keys aren't available for testing.
    """

    def __init__(self, config: dict):
        self.api_key: str = config.get("api_key", "")
        self.voice_id: str = config.get("voice_id", "")
        self.model: str = config.get("model", "sonic-english")
        self._cancelled = False

    async def speak(
        self,
        text: str,
        on_audio: Optional[Callable[[bytes], None]] = None,
    ) -> bytes:
        """Stream audio synthesis from Cartesia. Fires on_audio for each chunk."""
        self._cancelled = False

        if not text.strip():
            return b""

        url = "https://api.cartesia.ai/tts/bytes"
        headers = {
            "X-API-Key": self.api_key,
            "Cartesia-Version": "2024-06-10",
            "Content-Type": "application/json",
        }
        payload = {
            "model_id": self.model,
            "transcript": text,
            "voice": {
                "mode": "id",
                "id": self.voice_id,
            },
            "output_format": {
                "container": "raw",
                "encoding": "pcm_f32le",
                "sample_rate": 44100,
            },
        }

        try:
            import httpx
        except ImportError as exc:
            raise ImportError("httpx is required for Cartesia TTS.") from exc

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
                                on_audio(chunk)
        except httpx.HTTPStatusError as exc:
            logger.error(f"Cartesia HTTP error: {exc.response.status_code}")
        except httpx.RequestError as exc:
            logger.error(f"Cartesia request error: {exc}")
        except asyncio.CancelledError:
            self._cancelled = True
            raise

        return b"".join(audio_chunks)

    def cancel(self) -> None:
        """Signal cancellation — the streaming loop checks this flag."""
        self._cancelled = True
        logger.debug("Cartesia TTS cancelled")
