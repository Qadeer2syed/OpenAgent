"""Tests for orchestrator mid-turn handling utilities."""
import pytest
from openagent.runtime.orchestrator import _strip_tool_turns_from_messages


class FakeToolUseBlock:
    """Mimics an Anthropic SDK tool_use content block (object with .type)."""
    def __init__(self):
        self.type = "tool_use"


class FakeTextBlock:
    def __init__(self):
        self.type = "text"


def _make_tool_use_assistant():
    return {"role": "assistant", "content": [FakeToolUseBlock()]}


def _make_tool_result_user():
    return {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}


def _make_text_assistant(text="hello"):
    return {"role": "assistant", "content": text}


def _make_text_user(text="hi"):
    return {"role": "user", "content": text}


# ── Basic strip ───────────────────────────────────────────────────────────────

def test_strips_single_tool_pair():
    messages = [
        _make_text_user("check order"),
        _make_tool_use_assistant(),
        _make_tool_result_user(),
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 1
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "check order"


def test_strips_multi_step_tool_chain():
    messages = [
        _make_text_user("check order"),
        _make_tool_use_assistant(),   # step 1
        _make_tool_result_user(),
        _make_tool_use_assistant(),   # step 2
        _make_tool_result_user(),
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 1
    assert messages[0]["content"] == "check order"


def test_noop_when_no_tool_pairs():
    messages = [
        _make_text_user("hello"),
        _make_text_assistant("hi there"),
    ]
    original = list(messages)
    _strip_tool_turns_from_messages(messages)
    assert messages == original


def test_preserves_text_turns_around_tool_pair():
    messages = [
        _make_text_user("check order"),
        _make_tool_use_assistant(),
        _make_tool_result_user(),
        _make_text_assistant("Your order is BC-10042."),
    ]
    _strip_tool_turns_from_messages(messages)
    # tool pair removed, text turns preserved
    assert len(messages) == 2
    assert messages[0]["content"] == "check order"
    assert messages[1]["content"] == "Your order is BC-10042."


def test_handles_dict_style_tool_use_block():
    """agent_loop may produce dict-style blocks instead of SDK objects."""
    messages = [
        _make_text_user("check"),
        {"role": "assistant", "content": [{"type": "tool_use", "id": "x", "name": "t", "input": {}}]},
        _make_tool_result_user(),
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 1


def test_tool_use_block_without_following_turn_is_still_stripped():
    """Malformed history: tool_use turn with no matching tool_result."""
    messages = [
        _make_text_user("check"),
        _make_tool_use_assistant(),
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 1
    assert messages[0]["content"] == "check"


def test_does_not_strip_user_text_turn_after_tool_use():
    """Malformed history: tool_use followed by a plain user text turn (not tool_result).
    Only the assistant tool_use turn should be removed; the user text turn must be preserved.
    """
    messages = [
        _make_text_user("check order"),
        _make_tool_use_assistant(),
        _make_text_user("actually never mind"),  # plain user text, not tool_result
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 2
    assert messages[0]["content"] == "check order"
    assert messages[1]["content"] == "actually never mind"


def test_handles_mixed_text_and_tool_use_in_same_assistant_turn():
    """Assistant turn with both text and tool_use blocks in content list."""
    messages = [
        _make_text_user("check order"),
        {"role": "assistant", "content": [FakeTextBlock(), FakeToolUseBlock()]},
        _make_tool_result_user(),
    ]
    _strip_tool_turns_from_messages(messages)
    assert len(messages) == 1
    assert messages[0]["content"] == "check order"


import asyncio
from unittest.mock import AsyncMock, MagicMock


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _drain_queue(q: asyncio.Queue) -> list:
    items = []
    while not q.empty():
        items.append(q.get_nowait())
    return items


def make_orchestrator(agent_loop_response=("Great!", []), llm_response=None):
    from openagent.runtime.orchestrator import VoiceOrchestrator

    stt = MagicMock()
    stt.start = AsyncMock()
    stt.send_audio = AsyncMock()
    stt.stop = AsyncMock()
    stt.cancel = MagicMock()

    tts = MagicMock()
    tts.speak = AsyncMock(return_value=b"")
    tts.cancel = MagicMock()

    llm = MagicMock()
    if llm_response is not None:
        llm.call = AsyncMock(return_value=llm_response)
    else:
        llm.call = AsyncMock(return_value=('{"action": "hold", "text": ""}', [], None))

    agent_loop = MagicMock()
    agent_loop.run = AsyncMock(return_value=agent_loop_response)

    obs_logger = MagicMock()
    obs_logger.start_call = MagicMock()
    obs_logger.end_call = MagicMock()
    obs_logger.log_stt_final = MagicMock()
    obs_logger.log_agent_response = MagicMock()
    obs_logger.log_first_word = MagicMock()

    config = MagicMock()
    config.personality.greeting = None

    orch = VoiceOrchestrator(
        stt_provider=stt,
        llm_provider=llm,
        tts_provider=tts,
        agent_loop=agent_loop,
        logger_instance=obs_logger,
        config=config,
    )
    return orch, agent_loop, llm


# ── Task 5: hold and respond paths ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_mid_turn_hold_is_silent():
    """When classifier returns hold, no canned phrase is added — agent silently continues."""
    orch, agent_loop, llm = make_orchestrator()
    llm.call = AsyncMock(return_value=('{"action": "hold", "text": ""}', [], None))

    async def slow_agent(messages, **kwargs):
        await asyncio.sleep(0.15)
        return "Your order details are ready.", []

    agent_loop.run = slow_agent
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-hold"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before mid-turn arrives
        await orch.stt_queue.put("you there?")
        await asyncio.sleep(0.3)    # wait for agent to finish + classifier to resolve
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=3.0)
    await feeder

    tts_items = await _drain_queue(orch.tts_queue)
    # hold = silent: no canned phrase, just the agent's actual response + turn end
    assert "Just a moment, still on it!" not in tts_items
    assert "Your order details are ready." in tts_items or "__END_TURN__" in tts_items


@pytest.mark.asyncio
async def test_mid_turn_respond_queues_generated_text():
    """When classifier returns respond, the generated text appears in tts_queue."""
    orch, agent_loop, llm = make_orchestrator()
    llm.call = AsyncMock(
        return_value=('{"action": "respond", "text": "I\'ll have that shortly!"}', [], None)
    )

    async def slow_agent(messages, **kwargs):
        await asyncio.sleep(0.15)
        return "Done.", []

    agent_loop.run = slow_agent
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-respond"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before mid-turn arrives
        await orch.stt_queue.put("what's my total?")
        await asyncio.sleep(0.3)    # wait for agent to finish + classifier to resolve
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=3.0)
    await feeder

    tts_items = await _drain_queue(orch.tts_queue)
    assert "I'll have that shortly!" in tts_items


@pytest.mark.asyncio
async def test_mid_turn_text_becomes_pending_turn():
    """Mid-turn text is processed as a full pending turn after the tool completes."""
    orch, agent_loop, llm = make_orchestrator()
    llm.call = AsyncMock(return_value=('{"action": "hold", "text": ""}', [], None))

    call_count = 0

    async def counting_agent(messages, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            await asyncio.sleep(0.15)
            return "Order details: BC-10042.", []
        else:
            return "Your total was $85.50.", []

    agent_loop.run = counting_agent
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-pending"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before mid-turn arrives
        await orch.stt_queue.put("what was my total?")
        await asyncio.sleep(0.5)    # wait for both agent calls to complete
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=3.0)
    await feeder

    assert call_count == 2


@pytest.mark.asyncio
async def test_stream_end_during_tool_call_discards_pending():
    """If stream ends while tool is running, pipeline shuts down cleanly."""
    orch, agent_loop, llm = make_orchestrator()

    async def very_slow_agent(messages, **kwargs):
        await asyncio.sleep(10.0)
        return "never", []

    agent_loop.run = very_slow_agent
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-stream-end"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before stream ends
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=2.0)
    await feeder

    tts_items = await _drain_queue(orch.tts_queue)
    assert None in tts_items


# ── Task 6: cancel + relevance check paths ───────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_irrelevant_strips_tool_turns():
    """Cancel + relevant=false → tool turns stripped from messages."""
    orch, agent_loop, llm = make_orchestrator()

    responses = iter([
        ('{"action": "cancel", "text": ""}', [], None),
        ('{"relevant": false}', [], None),
    ])
    llm.call = AsyncMock(side_effect=lambda **kw: next(responses))

    class FakeToolUseBlock:
        type = "tool_use"

    async def agent_with_tool_trace(messages, **kwargs):
        await asyncio.sleep(0.15)
        messages.append({"role": "assistant", "content": [FakeToolUseBlock()]})
        messages.append({"role": "user", "content": [{"type": "tool_result", "content": "data"}]})
        return "Your order details.", [{"tool": "get_account_details", "result": {"orders": []}}]

    agent_loop.run = agent_with_tool_trace
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-cancel-irrelevant"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before mid-turn arrives
        await orch.stt_queue.put("forget it, do you have blue trainers?")
        await asyncio.sleep(0.4)    # wait for agent + relevance check to complete
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=3.0)
    await feeder

    for msg in orch.messages:
        content = msg.get("content")
        if isinstance(content, list):
            for block in content:
                assert not (
                    getattr(block, "type", None) == "tool_use"
                    or (isinstance(block, dict) and block.get("type") == "tool_use")
                ), f"Tool use block found in messages after cancel+irrelevant: {msg}"


@pytest.mark.asyncio
async def test_cancel_relevant_keeps_tool_turns():
    """Cancel + relevant=true → tool turns kept in messages."""
    orch, agent_loop, llm = make_orchestrator()

    responses = iter([
        ('{"action": "cancel", "text": ""}', [], None),
        ('{"relevant": true}', [], None),
    ])
    llm.call = AsyncMock(side_effect=lambda **kw: next(responses))

    class FakeToolUseBlock:
        type = "tool_use"

    async def agent_with_tool(messages, **kwargs):
        await asyncio.sleep(0.15)
        messages.append({"role": "assistant", "content": [FakeToolUseBlock()]})
        messages.append({"role": "user", "content": [{"type": "tool_result", "content": "data"}]})
        return "Details here.", [{"tool": "get_account_details", "result": {"total": 85.50}}]

    agent_loop.run = agent_with_tool
    orch._shutdown.clear()
    orch.messages = []
    orch.call_id = "test-cancel-relevant"

    async def feed_stt():
        await orch.stt_queue.put("check my order")
        await asyncio.sleep(0.05)   # let the agent start before mid-turn arrives
        await orch.stt_queue.put("actually what was the total?")
        await asyncio.sleep(0.4)    # wait for agent + relevance check to complete
        await orch.stt_queue.put(None)

    feeder = asyncio.create_task(feed_stt())
    await asyncio.wait_for(orch._llm_stage(), timeout=3.0)
    await feeder

    content_types = [
        b.type if hasattr(b, "type") else b.get("type")
        for msg in orch.messages
        if isinstance(msg.get("content"), list)
        for b in msg["content"]
    ]
    assert "tool_use" in content_types
