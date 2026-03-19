"""Deepgram TTS provider — streaming audio synthesis via Aura models."""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Callable, Optional

from .base import TTSProvider

logger = logging.getLogger(__name__)


class DeepgramTTS(TTSProvider):
    """
    Deepgram text-to-speech via the Aura streaming API.

    Uses the same API key as the Deepgram STT provider.
    Default model: aura-asteria-en (clear, professional female voice).
    Audio returned as linear16 PCM at 24kHz for the Twilio pipeline.
    """

    def __init__(self, config: dict):
        self.api_key: str = config.get("api_key", "")
        # voice_id maps to Deepgram model name, e.g. "aura-asteria-en"
        self.model: str = config.get("voice_id", "aura-asteria-en")
        self._cancelled = False

    async def speak(
        self,
        text: str,
        on_audio: Optional[Callable[[bytes], None]] = None,
    ) -> bytes:
        """Stream audio synthesis. Fires on_audio for each chunk."""
        self._cancelled = False

        if not text.strip():
            return b""

        url = "https://api.deepgram.com/v1/speak"
        params = {
            "model": self.model,
            "encoding": "linear16",
            "sample_rate": "24000",
        }
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {"text": text}

        try:
            import httpx
        except ImportError as exc:
            raise ImportError("httpx is required for Deepgram TTS.") from exc

        audio_chunks: list[bytes] = []

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                async with client.stream(
                    "POST", url, headers=headers, params=params, json=payload
                ) as response:
                    if response.status_code != 200:
                        body = await response.aread()
                        logger.error(
                            "Deepgram TTS HTTP error: %s — %s",
                            response.status_code,
                            body[:200],
                        )
                        return b""
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        if self._cancelled:
                            break
                        if chunk:
                            if self._cancelled:
                                break
                            audio_chunks.append(chunk)
                            if on_audio:
                                result = on_audio(chunk)
                                if inspect.isawaitable(result):
                                    await result
        except httpx.RequestError as exc:
            logger.error("Deepgram TTS request error: %s", exc)
        except asyncio.CancelledError:
            self._cancelled = True
            raise

        return b"".join(audio_chunks)

    def cancel(self) -> None:
        self._cancelled = True
        logger.debug("Deepgram TTS cancelled")
