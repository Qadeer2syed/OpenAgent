"""Pulse API — REST + SSE endpoints for the Pulse AI agent."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, AsyncGenerator, Dict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

pulse_router = APIRouter()
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


class ChatResponse(BaseModel):
    reply: str
    session_id: str


class ResetRequest(BaseModel):
    session_id: str = "default"


def _get_or_create_agent(request: Request, session_id: str):
    """Get or lazily create a PulseAgent for this session."""
    state = request.app.state
    if not hasattr(state, "pulse_agents"):
        state.pulse_agents = {}

    if session_id not in state.pulse_agents:
        from ..pulse.agent import PulseAgent
        version_mgr = getattr(state, "version_manager", None)
        config_dir = version_mgr.config_dir if version_mgr else Path.cwd() / "config"

        state.pulse_agents[session_id] = PulseAgent(
            llm_provider=state.llm_provider,
            config_dir=config_dir,
            calls_dir="data/calls",
        )

    return state.pulse_agents[session_id]


# ── Chat (non-streaming) ───────────────────────────────────────────────────────

@pulse_router.post("/chat")
async def pulse_chat(body: ChatRequest, request: Request) -> ChatResponse:
    """Send a message to Pulse and get a response (full ReAct loop, blocking)."""
    agent = _get_or_create_agent(request, body.session_id)
    try:
        reply = await agent.chat(body.message)
        return ChatResponse(reply=reply, session_id=body.session_id)
    except Exception as e:
        logger.error(f"Pulse chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Stream (SSE) ───────────────────────────────────────────────────────────────

@pulse_router.post("/stream")
async def pulse_stream(body: ChatRequest, request: Request) -> StreamingResponse:
    """
    Stream Pulse events as Server-Sent Events.

    Each event is a JSON-encoded dict on a `data:` line:
      data: {"type": "tool_call",   "tool": "get_metrics", "args": {}}
      data: {"type": "tool_result", "tool": "get_metrics", "result": {...}}
      data: {"type": "text",        "content": "Here is what I found..."}
      data: {"type": "error",       "content": "..."}
      data: [DONE]
    """
    agent = _get_or_create_agent(request, body.session_id)

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            async for event in agent.stream(body.message):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            logger.error(f"Pulse stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )


# ── Reset / History ────────────────────────────────────────────────────────────

@pulse_router.post("/reset")
async def pulse_reset(body: ResetRequest, request: Request) -> Dict[str, str]:
    """Reset the Pulse conversation history."""
    agents = getattr(request.app.state, "pulse_agents", {})
    if body.session_id in agents:
        agents[body.session_id].reset_conversation()
    return {"status": "reset", "session_id": body.session_id}


@pulse_router.get("/history/{session_id}")
async def pulse_history(session_id: str, request: Request) -> Dict[str, Any]:
    """Get conversation history for a Pulse session."""
    agents = getattr(request.app.state, "pulse_agents", {})
    if session_id not in agents:
        return {"messages": [], "session_id": session_id}
    return {"messages": agents[session_id]._messages, "session_id": session_id}
