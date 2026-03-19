"""Twilio Media Streams WebSocket handler.

Mirrors ws_handler.py but uses TwilioStreamAdapter to bridge
Twilio's JSON/base64/mulaw protocol into the existing CallManager pipeline.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, Optional

from ..providers.telephony.twilio import TwilioStreamAdapter

logger = logging.getLogger(__name__)


async def handle_twilio_websocket(websocket, call_manager) -> None:
    """
    Handle a Twilio Media Streams WebSocket connection.

    Twilio opens this connection after the /api/calls/incoming TwiML
    response tells it to stream audio here.

    Flow:
    1. TwilioStreamAdapter receives JSON frames from Twilio
    2. Converts µ-law 8kHz → PCM 16kHz for the STT pipeline
    3. CallManager runs the full VoiceOrchestrator (STT → LLM → TTS)
    4. TTS audio is converted back PCM → µ-law 8kHz and sent to Twilio
    """
    adapter = TwilioStreamAdapter(websocket)
    session_id: Optional[str] = None

    async def send_audio(audio_bytes: bytes) -> None:
        """Called by VoiceOrchestrator with TTS PCM audio."""
        await adapter.send_audio(audio_bytes, sample_rate=24000)

    async def clear_audio() -> None:
        """Called by VoiceOrchestrator when user interrupts — flushes Twilio buffer."""
        await adapter.send_clear()

    # Start receiving Twilio frames in the background
    receive_task = asyncio.create_task(adapter.run_receive_loop())

    caller_context: Dict[str, Any] = {"channel": "phone", "provider": "twilio"}

    try:
        session_id = await call_manager.start_session(
            audio_stream=adapter.audio_stream(),
            send_audio=send_audio,
            clear_audio=clear_audio,
            caller_context=caller_context,
        )
        logger.info("Twilio voice session started: %s", session_id)

        # Wait until Twilio closes the stream
        await receive_task

    except Exception as exc:
        logger.error("Twilio handler error: %s", exc)
        receive_task.cancel()
    finally:
        if session_id:
            logger.info("Twilio voice session ended: %s", session_id)
