"""Tests for MidTurnClassifier and RelevanceCheck."""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from openagent.runtime.mid_turn_classifier import MidTurnClassifier, summarise_action_trace


def make_classifier(response_text: str) -> MidTurnClassifier:
    """Build a MidTurnClassifier with a mocked LLM that returns response_text."""
    llm = MagicMock()
    llm.call = AsyncMock(return_value=(response_text, [], None))
    return MidTurnClassifier(llm)


# ── classify() — happy paths ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_classify_hold():
    clf = make_classifier('{"action": "hold", "text": ""}')
    result = await clf.classify("you there?", [])
    assert result == {"action": "hold", "text": ""}


@pytest.mark.asyncio
async def test_classify_respond():
    clf = make_classifier('{"action": "respond", "text": "One moment!"}')
    result = await clf.classify("what\'s my total?", [])
    assert result["action"] == "respond"
    assert result["text"] == "One moment!"


@pytest.mark.asyncio
async def test_classify_cancel():
    clf = make_classifier('{"action": "cancel", "text": ""}')
    result = await clf.classify("forget it", [])
    assert result["action"] == "cancel"


# ── classify() — error / fallback paths ──────────────────────────────────────

@pytest.mark.asyncio
async def test_classify_llm_exception_defaults_to_hold():
    llm = MagicMock()
    llm.call = AsyncMock(side_effect=Exception("network error"))
    clf = MidTurnClassifier(llm)
    result = await clf.classify("hello?", [])
    assert result["action"] == "hold"


@pytest.mark.asyncio
async def test_classify_invalid_json_defaults_to_hold():
    clf = make_classifier("not valid json at all")
    result = await clf.classify("hello?", [])
    assert result["action"] == "hold"


@pytest.mark.asyncio
async def test_classify_missing_action_key_defaults_to_hold():
    clf = make_classifier('{"text": "something"}')
    result = await clf.classify("hello?", [])
    assert result["action"] == "hold"


@pytest.mark.asyncio
async def test_classify_passes_ctx_snapshot_and_mid_turn_text_to_llm():
    """Verify classify builds the messages correctly for the LLM call."""
    llm = MagicMock()
    llm.call = AsyncMock(return_value=('{"action": "hold", "text": ""}', [], None))
    clf = MidTurnClassifier(llm)

    ctx = [
        {"role": "user", "content": "check my order"},
        {"role": "assistant", "content": "Sure!"},
    ]
    await clf.classify("you there?", ctx)

    call_kwargs = llm.call.call_args
    messages_sent = call_kwargs[1]["messages"] if call_kwargs[1] else call_kwargs[0][1]
    assert any("you there?" in str(m) for m in messages_sent)


@pytest.mark.asyncio
async def test_classify_empty_ctx_snapshot_does_not_crash():
    clf = make_classifier('{"action": "hold", "text": ""}')
    result = await clf.classify("hello?", [])
    assert result["action"] == "hold"


# ── check_relevance() ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_check_relevance_true():
    clf = make_classifier('{"relevant": true}')
    result = await clf.check_relevance("check order", "what was my total?", "order: BC-10042 total=85.50")
    assert result is True


@pytest.mark.asyncio
async def test_check_relevance_false():
    clf = make_classifier('{"relevant": false}')
    result = await clf.check_relevance("check order", "do you have blue trainers?", "order: BC-10042")
    assert result is False


@pytest.mark.asyncio
async def test_check_relevance_llm_exception_defaults_to_true():
    llm = MagicMock()
    llm.call = AsyncMock(side_effect=Exception("timeout"))
    clf = MidTurnClassifier(llm)
    result = await clf.check_relevance("check order", "forget it", "...")
    assert result is True


@pytest.mark.asyncio
async def test_check_relevance_invalid_json_defaults_to_true():
    clf = make_classifier("not json")
    result = await clf.check_relevance("check order", "forget it", "...")
    assert result is True


# ── summarise_action_trace() ──────────────────────────────────────────────────

def test_summarise_single_tool():
    trace = [{"tool": "get_account_details", "result": {"orders": [1, 2, 3], "tier": "gold"}}]
    summary = summarise_action_trace(trace)
    assert "get_account_details" in summary
    assert len(summary) <= 220


def test_summarise_caps_at_200_chars():
    big_result = "x" * 500
    trace = [{"tool": "my_tool", "result": big_result}]
    summary = summarise_action_trace(trace)
    assert len(summary) <= 210


def test_summarise_multiple_tools():
    trace = [
        {"tool": "tool_a", "result": "result_a"},
        {"tool": "tool_b", "result": "result_b"},
    ]
    summary = summarise_action_trace(trace)
    assert "tool_a" in summary
    assert "tool_b" in summary


def test_summarise_empty_trace():
    assert summarise_action_trace([]) == ""
