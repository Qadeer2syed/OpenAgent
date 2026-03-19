"""WebSocket audio stream handler for voice pipeline."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncIterator, Dict, Optional

logger = logging.getLogger(__name__)


class AudioStreamAdapter:
    """
    Adapts a WebSocket connection into an async iterator of audio bytes.
    Used to feed audio chunks from the WebSocket client into the STT pipeline.
    """

    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue()
        self._closed = False

    async def push(self, data: bytes) -> None:
        if not self._closed:
            await self._queue.put(data)

    def close(self) -> None:
        self._closed = True
        self._queue.put_nowait(None)

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        item = await self._queue.get()
        if item is None:
            raise StopAsyncIteration
        return item


async def handle_voice_websocket(websocket, call_manager) -> None:
    """
    Handle a WebSocket voice connection.

    Expects:
    - Binary audio frames → fed into the audio stream adapter
    - JSON text frames → control messages (e.g., {"type": "call_end"})

    Sends:
    - Binary audio frames → synthesized TTS audio
    - JSON text frames → metadata (state changes, transcripts, etc.)
    """
    audio_stream = AudioStreamAdapter()
    session_id: Optional[str] = None

    async def send_audio(audio_bytes: bytes) -> None:
        try:
            await websocket.send_bytes(audio_bytes)
        except Exception as exc:
            logger.debug(f"WS send_audio error: {exc}")

    async def receive_messages():
        nonlocal session_id
        try:
            async for message in websocket.iter_bytes():
                if isinstance(message, bytes):
                    await audio_stream.push(message)
                elif isinstance(message, str):
                    try:
                        msg = json.loads(message)
                        await _handle_control_message(
                            msg, websocket, audio_stream, session_id
                        )
                    except json.JSONDecodeError:
                        pass
        except Exception as exc:
            logger.info(f"WebSocket connection closed: {exc}")
        finally:
            audio_stream.close()

    # Get caller context from initial connection headers
    caller_context: Dict[str, Any] = {}
    try:
        caller_id = websocket.headers.get("X-Caller-ID", "unknown")
        caller_context["caller_id"] = caller_id
    except Exception:
        pass

    # Start the session
    try:
        session_id = await call_manager.start_session(
            audio_stream=audio_stream,
            send_audio=send_audio,
            caller_context=caller_context,
        )
        logger.info(f"WS: voice session started: {session_id}")

        # Notify client that session started
        try:
            await websocket.send_json({
                "type": "session_started",
                "session_id": session_id,
            })
        except Exception:
            pass

        # Receive messages until disconnect
        await receive_messages()

    except Exception as exc:
        logger.error(f"WS voice handler error: {exc}")
    finally:
        if session_id:
            logger.info(f"WS: voice session ended: {session_id}")


async def _handle_control_message(
    msg: Dict[str, Any],
    websocket,
    audio_stream: AudioStreamAdapter,
    session_id: Optional[str],
) -> None:
    """Handle control messages from the WebSocket client."""
    msg_type = msg.get("type", "")

    if msg_type == "call_end":
        audio_stream.close()
        logger.info(f"WS: received call_end for session {session_id}")

    elif msg_type == "mute":
        logger.debug(f"WS: client muted session {session_id}")

    elif msg_type == "ping":
        try:
            await websocket.send_json({"type": "pong"})
        except Exception:
            pass
