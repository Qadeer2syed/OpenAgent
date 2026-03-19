"""Chat channel handler — same agentic engine, no voice layer."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

logger = logging.getLogger(__name__)


class ChatHandler:
    """
    Handles text-based chat interactions using the same AgentLoop as voice.
    No STT/TTS — text in, text out.

    Manages per-session conversation history.
    Supports both single-turn and streaming responses.
    """

    def __init__(self, agent_loop, call_logger, config, llm_provider=None):
        self._agent_loop = agent_loop
        self._logger = call_logger
        self._config = config
        self._llm = llm_provider
        self._sessions: Dict[str, Dict[str, Any]] = {}

    def create_session(
        self,
        session_id: Optional[str] = None,
        initial_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Create a new chat session. Returns session_id."""
        sid = session_id or str(uuid.uuid4())
        self._sessions[sid] = {
            "messages": [],
            "context": initial_context or {},
            "started_at": None,
        }
        self._logger.start_call(sid, channel="chat")
        logger.info(f"ChatHandler: created session {sid}")
        return sid

    async def send_message(
        self,
        session_id: str,
        user_message: str,
    ) -> str:
        """
        Send a user message and get the agent's response.
        Returns the full response text.
        """
        session = self._sessions.get(session_id)
        if session is None:
            raise ValueError(f"Session {session_id} not found")

        session["messages"].append({"role": "user", "content": user_message})
        self._logger.log_stt_final(user_message)  # reuses STT log for chat

        response_text, action_trace = await self._agent_loop.run(
            messages=session["messages"],
            on_token=None,
            on_filler=None,
        )

        session["messages"].append({"role": "assistant", "content": response_text})
        self._logger.log_agent_response(response_text)

        return response_text

    async def stream_message(
        self,
        session_id: str,
        user_message: str,
    ) -> AsyncIterator[str]:
        """
        Send a user message and stream the agent's response token by token.
        Yields text tokens as they arrive from the LLM.
        """
        session = self._sessions.get(session_id)
        if session is None:
            raise ValueError(f"Session {session_id} not found")

        session["messages"].append({"role": "user", "content": user_message})
        self._logger.log_stt_final(user_message)

        token_queue: asyncio.Queue = asyncio.Queue()
        full_tokens: List[str] = []

        def on_token(token: str) -> None:
            full_tokens.append(token)
            token_queue.put_nowait(token)

        async def run_loop():
            response_text, _ = await self._agent_loop.run(
                messages=session["messages"],
                on_token=on_token,
                on_filler=None,
            )
            token_queue.put_nowait(None)  # signal done
            return response_text

        loop_task = asyncio.create_task(run_loop())

        while True:
            try:
                token = await asyncio.wait_for(token_queue.get(), timeout=30.0)
            except asyncio.TimeoutError:
                break
            if token is None:
                break
            yield token

        try:
            response_text = await loop_task
        except Exception as exc:
            logger.error(f"ChatHandler stream error: {exc}")
            response_text = "".join(full_tokens)

        session["messages"].append({"role": "assistant", "content": response_text})
        self._logger.log_agent_response(response_text)

    def end_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """End a chat session and flush the call log."""
        session = self._sessions.pop(session_id, None)
        if session is None:
            return None
        call_record = self._logger.end_call()
        logger.info(f"ChatHandler: ended session {session_id}")
        if call_record.get("score_pending") and self._logger.llm_judge_enabled and self._llm:
            async def _delayed_judge(rec=call_record):
                await asyncio.sleep(30)
                await self._logger.dispatch_llm_judge(
                    call_id=rec["id"],
                    transcript=rec.get("transcript", []),
                    escalation_score=rec.get("escalation_score", 1.0),
                    llm_provider=self._llm,
                )
            asyncio.create_task(_delayed_judge())
        return call_record

    def get_history(self, session_id: str) -> List[Dict[str, Any]]:
        session = self._sessions.get(session_id)
        if session is None:
            return []
        return list(session["messages"])
