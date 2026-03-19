"""REST API endpoints — chat, health, metrics."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel


router = APIRouter()


# ── Request/Response models ───────────────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    stream: bool = False


class ChatResponse(BaseModel):
    session_id: str
    response: str


class SessionCreateRequest(BaseModel):
    metadata: Dict[str, Any] = {}


# ── Dependency ────────────────────────────────────────────────────────────────

def get_app_state(request: Request):
    return request.app.state


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/health")
async def health(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Health check endpoint."""
    return {
        "status": "ok",
        "agent": getattr(state, "agent_name", "unknown"),
        "version": getattr(state, "live_version", "unknown"),
    }


@router.post("/chat/session")
async def create_chat_session(
    req: SessionCreateRequest,
    state=Depends(get_app_state),
) -> Dict[str, str]:
    """Create a new chat session."""
    chat_handler = state.chat_handler
    session_id = chat_handler.create_session(initial_context=req.metadata)
    return {"session_id": session_id}


@router.post("/chat/message")
async def chat_message(
    req: ChatRequest,
    state=Depends(get_app_state),
) -> ChatResponse:
    """Send a message to the chat agent and get a response."""
    chat_handler = state.chat_handler

    # Create session if not provided
    if req.session_id is None:
        session_id = chat_handler.create_session()
    else:
        session_id = req.session_id

    if req.stream:
        # Return streaming response
        async def generate() -> AsyncIterator[str]:
            async for token in chat_handler.stream_message(session_id, req.message):
                yield f"data: {token}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(generate(), media_type="text/event-stream")

    response = await chat_handler.send_message(session_id, req.message)
    return ChatResponse(session_id=session_id, response=response)


@router.delete("/chat/session/{session_id}")
async def end_chat_session(
    session_id: str,
    state=Depends(get_app_state),
) -> Dict[str, Any]:
    """End a chat session and retrieve the call record."""
    chat_handler = state.chat_handler
    record = chat_handler.end_session(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return {"session_id": session_id, "call_record": record}


@router.get("/metrics")
async def get_metrics(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Get current agent performance metrics."""
    from ..observability.metrics import load_calls, compute_metrics
    calls = load_calls()
    return compute_metrics(calls)



@router.get("/metrics/calls")
async def list_calls(
    limit: int = 100,
    state=Depends(get_app_state),
) -> List[Dict[str, Any]]:
    """List recent call records, normalized to the frontend CallRecord schema."""
    from ..observability.metrics import load_calls
    calls = load_calls()
    return [_normalize_call_record(c) for c in calls[:limit]]


def _normalize_call_record(call: Dict[str, Any]) -> Dict[str, Any]:
    """
    Map on-disk field names to the frontend CallRecord interface.
    Logger writes 'id', 'duration_ms', 'num_steps' — frontend expects
    'call_id', 'duration_s', 'turns'.
    """
    normalized = dict(call)
    # id → call_id
    if "call_id" not in normalized:
        normalized["call_id"] = normalized.get("id", "")
    # duration_ms → duration_s
    if "duration_s" not in normalized and "duration_ms" in normalized:
        ms = normalized["duration_ms"]
        normalized["duration_s"] = round(ms / 1000, 1) if ms is not None else None
    # num_steps → turns
    if "turns" not in normalized:
        normalized["turns"] = normalized.get("num_steps", 0)
    # resolved derived from score
    if "resolved" not in normalized:
        score = normalized.get("score")
        normalized["resolved"] = bool(score is not None and not normalized.get("score_pending") and score >= 0.8)
    # outcome derived from call result if not set
    if not normalized.get("outcome"):
        if normalized.get("escalated"):
            normalized["outcome"] = "escalated"
        elif normalized.get("score_pending"):
            normalized["outcome"] = "pending"
        elif normalized.get("resolved"):
            normalized["outcome"] = "resolved"
        else:
            normalized["outcome"] = "unresolved"
    return normalized


@router.post("/calls/incoming")
async def twilio_incoming_call(request: Request, state=Depends(get_app_state)) -> Any:
    """
    Twilio webhook — called when someone dials your Twilio number.
    Returns TwiML that opens a Media Stream WebSocket back to this server.
    """
    from ..providers.telephony.twilio import build_twiml_stream_response, build_twiml_error_response
    from fastapi.responses import Response

    agent_config = getattr(state, "agent_config", None)
    phone_enabled = (
        agent_config is not None
        and getattr(agent_config.channels, "phone", None) is not None
        and agent_config.channels.phone.enabled
    )

    if not phone_enabled:
        return Response(
            content=build_twiml_error_response(),
            media_type="text/xml",
        )

    # Build WebSocket URL from the incoming request host
    host = request.headers.get("host", "localhost:8080")
    ws_url = f"wss://{host}/ws/twilio"

    return Response(
        content=build_twiml_stream_response(ws_url),
        media_type="text/xml",
    )


@router.get("/status")
async def get_status(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Get agent deployment status."""
    version_manager = getattr(state, "version_manager", None)
    if version_manager:
        diff = version_manager.diff_summary()
        live_version = version_manager.get_live_version()
    else:
        diff = {}
        live_version = None

    return {
        "agent": getattr(state, "agent_name", "unknown"),
        "live_version": live_version,
        "draft_changes": diff.get("changes", []),
        "active_voice_sessions": getattr(state, "active_sessions", 0),
    }
