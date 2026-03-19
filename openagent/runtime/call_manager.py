"""Call manager — manages concurrent call sessions and context bridging.

Sits above individual sessions. Handles:
- Multiple concurrent calls
- Secondary (outbound) calls spun up mid-conversation
- Context bridging: inject Session B result into Session A
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)


class CallSession:
    def __init__(
        self,
        session_id: str,
        orchestrator,
        parent_session_id: Optional[str] = None,
    ):
        self.session_id = session_id
        self.orchestrator = orchestrator
        self.parent_session_id = parent_session_id
        self.result: Optional[Dict[str, Any]] = None
        self._done_event = asyncio.Event()

    def set_result(self, result: Dict[str, Any]) -> None:
        self.result = result
        self._done_event.set()

    async def wait_for_result(self, timeout: float = 60.0) -> Optional[Dict[str, Any]]:
        try:
            await asyncio.wait_for(self._done_event.wait(), timeout=timeout)
            return self.result
        except asyncio.TimeoutError:
            return None


class CallManager:
    """
    Manages multiple concurrent call sessions.

    Primary sessions: inbound customer calls.
    Secondary sessions: outbound calls to internal reps/departments,
    launched via the initiate_secondary_call builtin tool.

    When a secondary session ends, its result is injected into the
    parent session's agent context so it can continue the conversation.
    """

    def __init__(self, orchestrator_factory: Callable):
        self._orchestrator_factory = orchestrator_factory
        self._sessions: Dict[str, CallSession] = {}

    async def start_session(
        self,
        audio_stream,
        send_audio: Callable[[bytes], None],
        caller_context: Optional[Dict[str, Any]] = None,
        clear_audio: Optional[Callable] = None,
    ) -> str:
        """Start a new primary call session. Returns session_id."""
        session_id = str(uuid.uuid4())
        orchestrator = self._orchestrator_factory(caller_context or {})
        session = CallSession(session_id=session_id, orchestrator=orchestrator)
        self._sessions[session_id] = session

        asyncio.create_task(
            self._run_session(session, audio_stream, send_audio, clear_audio)
        )
        logger.info(f"CallManager: started primary session {session_id}")
        return session_id

    async def initiate_secondary_call(
        self,
        parent_session_id: str,
        target: str,
        query: str,
        audio_stream,
        send_audio: Callable[[bytes], None],
    ) -> str:
        """
        Spin up a secondary outbound call session.
        Returns secondary session_id.
        When secondary session ends, result is injected into parent session context.
        """
        secondary_id = str(uuid.uuid4())
        orchestrator = self._orchestrator_factory({
            "secondary_call": True,
            "target": target,
            "query": query,
            "parent_session_id": parent_session_id,
        })
        session = CallSession(
            session_id=secondary_id,
            orchestrator=orchestrator,
            parent_session_id=parent_session_id,
        )
        self._sessions[secondary_id] = session

        asyncio.create_task(
            self._run_secondary_session(session, audio_stream, send_audio, parent_session_id)
        )
        logger.info(
            f"CallManager: started secondary session {secondary_id} "
            f"for parent {parent_session_id} (target: {target})"
        )
        return secondary_id

    async def _run_session(
        self,
        session: CallSession,
        audio_stream,
        send_audio: Callable[[bytes], None],
        clear_audio: Optional[Callable] = None,
    ) -> None:
        try:
            await session.orchestrator.handle_call(audio_stream, send_audio, clear_audio=clear_audio)
        except Exception as exc:
            logger.error(f"CallManager: session {session.session_id} error: {exc}")
        finally:
            self._sessions.pop(session.session_id, None)
            logger.info(f"CallManager: session {session.session_id} ended")

    async def _run_secondary_session(
        self,
        session: CallSession,
        audio_stream,
        send_audio: Callable[[bytes], None],
        parent_session_id: str,
    ) -> None:
        try:
            await session.orchestrator.handle_call(audio_stream, send_audio)
            # Extract result from the orchestrator's message history
            messages = getattr(session.orchestrator, "messages", [])
            result = {"transcript": messages}
            session.set_result(result)

            # Inject result into parent session context
            await self._bridge_context(parent_session_id, result)

        except Exception as exc:
            logger.error(f"CallManager: secondary session {session.session_id} error: {exc}")
            session.set_result({"error": str(exc)})
        finally:
            self._sessions.pop(session.session_id, None)
            logger.info(f"CallManager: secondary session {session.session_id} ended")

    async def _bridge_context(
        self,
        parent_session_id: str,
        result: Dict[str, Any],
    ) -> None:
        """Inject secondary call result into parent session's message history."""
        parent = self._sessions.get(parent_session_id)
        if parent is None:
            logger.warning(
                f"CallManager: parent session {parent_session_id} not found for context bridge"
            )
            return

        orchestrator = parent.orchestrator
        if hasattr(orchestrator, "messages"):
            result_text = self._format_secondary_result(result)
            orchestrator.messages.append({
                "role": "user",
                "content": f"[Secondary call result: {result_text}]",
            })
            logger.info(f"CallManager: injected secondary result into session {parent_session_id}")

    @staticmethod
    def _format_secondary_result(result: Dict[str, Any]) -> str:
        transcript = result.get("transcript", [])
        lines = []
        for msg in transcript:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if isinstance(content, str):
                lines.append(f"{role}: {content}")
        return " | ".join(lines) if lines else str(result)

    def get_active_session_count(self) -> int:
        return len(self._sessions)

    def get_session(self, session_id: str) -> Optional[CallSession]:
        return self._sessions.get(session_id)
