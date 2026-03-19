"""Twilio Media Streams adapter for OpenAgent voice pipeline.

Bridges Twilio's WebSocket protocol to the existing AudioStreamAdapter.

Twilio sends/expects: JSON frames, base64-encoded µ-law audio at 8kHz mono.
OpenAgent pipeline uses: raw PCM 16-bit at 16kHz mono.

Audio conversion uses Python stdlib `audioop` — no extra dependencies.
"""

from __future__ import annotations

import asyncio
import audioop
import base64
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class TwilioStreamAdapter:
    """
    Adapts a Twilio Media Streams WebSocket connection into OpenAgent's
    AudioStreamAdapter protocol.

    Usage:
        adapter = TwilioStreamAdapter(websocket)
        async for pcm_chunk in adapter.audio_stream():
            ...  # feed to Deepgram STT
        await adapter.send_audio(tts_pcm_bytes, sample_rate=22050)
    """

    def __init__(self, websocket):
        self._ws = websocket
        self._stream_sid: Optional[str] = None
        self._audio_queue: asyncio.Queue = asyncio.Queue()
        self._closed = False
        self._ratecv_state_in = None
        self._ratecv_state_out = None

    @property
    def stream_sid(self) -> Optional[str]:
        return self._stream_sid

    async def run_receive_loop(self) -> None:
        """
        Receive loop — reads Twilio WebSocket frames, converts audio to PCM
        16kHz, and queues it for the STT pipeline.
        Call this as a background task.
        """
        try:
            async for raw in self._ws.iter_text():
                msg = json.loads(raw)
                event = msg.get("event")

                if event == "start":
                    self._stream_sid = msg.get("start", {}).get("streamSid")
                    logger.info("Twilio stream started: %s", self._stream_sid)

                elif event == "media":
                    payload = msg.get("media", {}).get("payload", "")
                    pcm = self._mulaw8k_to_pcm16k(payload)
                    if pcm:
                        await self._audio_queue.put(pcm)

                elif event == "stop":
                    logger.info("Twilio stream stopped: %s", self._stream_sid)
                    break

        except Exception as exc:
            logger.debug("Twilio receive loop ended: %s", exc)
        finally:
            self._closed = True
            await self._audio_queue.put(None)  # sentinel

    def audio_stream(self):
        """Async iterator of PCM 16kHz chunks for the STT pipeline."""
        return _QueueIterator(self._audio_queue)

    async def send_audio(self, pcm_bytes: bytes, sample_rate: int = 22050) -> None:
        """
        Send TTS audio back to Twilio.
        pcm_bytes: raw PCM 16-bit mono at any sample rate.
        Converts to µ-law 8kHz before sending.
        """
        if not self._stream_sid or self._closed:
            return
        try:
            mulaw = self._pcm_to_mulaw8k(pcm_bytes, sample_rate)
            payload = base64.b64encode(mulaw).decode("ascii")
            await self._ws.send_text(json.dumps({
                "event": "media",
                "streamSid": self._stream_sid,
                "media": {"payload": payload},
            }))
        except Exception as exc:
            logger.debug("Twilio send_audio error: %s", exc)

    async def send_clear(self) -> None:
        """Tell Twilio to stop playing buffered audio (agent was interrupted)."""
        if not self._stream_sid:
            logger.warning("Twilio send_clear: no stream_sid yet — cannot clear")
            return
        if self._closed:
            logger.warning("Twilio send_clear: stream already closed — cannot clear")
            return
        try:
            await self._ws.send_text(json.dumps({
                "event": "clear",
                "streamSid": self._stream_sid,
            }))
            logger.info("Twilio send_clear sent (streamSid=%s)", self._stream_sid)
        except Exception as exc:
            logger.warning("Twilio send_clear failed: %s", exc)

    # ── Audio conversion ──────────────────────────────────────────────────────

    def _mulaw8k_to_pcm16k(self, b64_payload: str) -> Optional[bytes]:
        """base64 µ-law 8kHz → PCM 16-bit 16kHz."""
        try:
            mulaw = base64.b64decode(b64_payload)
            pcm_8k = audioop.ulaw2lin(mulaw, 2)
            pcm_16k, self._ratecv_state_in = audioop.ratecv(
                pcm_8k, 2, 1, 8000, 16000, self._ratecv_state_in
            )
            return pcm_16k
        except Exception as exc:
            logger.debug("mulaw→pcm conversion error: %s", exc)
            return None

    def _pcm_to_mulaw8k(self, pcm_bytes: bytes, src_rate: int) -> bytes:
        """PCM 16-bit (any rate) → µ-law 8kHz."""
        if src_rate != 8000:
            pcm_bytes, self._ratecv_state_out = audioop.ratecv(
                pcm_bytes, 2, 1, src_rate, 8000, self._ratecv_state_out
            )
        return audioop.lin2ulaw(pcm_bytes, 2)


class _QueueIterator:
    """Async iterator over an asyncio.Queue. Stops on None sentinel."""

    def __init__(self, queue: asyncio.Queue):
        self._queue = queue

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        item = await self._queue.get()
        if item is None:
            raise StopAsyncIteration
        return item


# ── TwiML response builder ────────────────────────────────────────────────────

def build_twiml_stream_response(websocket_url: str) -> str:
    """
    Returns a TwiML response that opens a Media Stream to websocket_url.
    Uses raw XML — no twilio SDK dependency required.
    """
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Connect>"
        f'<Stream url="{websocket_url}"/>'
        "</Connect>"
        "</Response>"
    )


def build_twiml_error_response(message: str = "This agent is not configured for phone calls.") -> str:
    """Returns a TwiML <Say> response for misconfiguration errors."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f"<Say>{message}</Say>"
        "</Response>"
    )
