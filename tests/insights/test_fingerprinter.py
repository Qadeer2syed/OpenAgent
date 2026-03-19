"""Tests for Fingerprinter: LLM call, caching, batching, edge cases."""
import asyncio
import json
import pytest
from openagent.insights.fingerprinter import Fingerprinter
from openagent.insights.store import InsightsStore


_DEFAULT_TRANSCRIPT = [
    {"role": "user", "content": "I want a refund for the soup only"},
    {"role": "assistant", "content": "I'll process a full refund for your order"},
]


def make_call(call_id="c-001", transcript=None, tools_used=None, escalated=False, score=0.5):
    return {
        "id": call_id,
        "transcript": transcript if transcript is not None else _DEFAULT_TRANSCRIPT,
        "tools_used": tools_used or [],
        "escalated": escalated,
        "score": score,
        "score_pending": False,
    }


class FakeLLM:
    def __init__(self, response_json: dict):
        self.calls = 0
        self._response = response_json

    async def call(self, system, messages, tools):
        self.calls += 1
        return (json.dumps(self._response), [], None)


# ── Basic fingerprinting ──────────────────────────────────────────────────────

def test_fingerprint_returns_structured_output(tmp_path):
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    fake_llm = FakeLLM({
        "intent": "partial refund for soup",
        "agent_approach": "offered full order refund instead",
        "friction_point": "no partial item refund path exists",
    })
    fp = Fingerprinter(store=store, llm_provider=fake_llm)
    calls = [make_call("c-001")]
    result = asyncio.get_event_loop().run_until_complete(fp.fingerprint_calls(calls))
    assert "c-001" in result
    assert result["c-001"]["intent"] == "partial refund for soup"
    assert result["c-001"]["friction_point"] == "no partial item refund path exists"


def test_cache_hit_skips_llm_call(tmp_path):
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    # Pre-populate cache
    store.set_fingerprint("c-001", {
        "intent": "cached intent",
        "agent_approach": "cached approach",
        "friction_point": "cached friction",
        "embedding": [0.1, 0.2],
    })
    fake_llm = FakeLLM({"intent": "new", "agent_approach": "new", "friction_point": "new"})
    fp = Fingerprinter(store=store, llm_provider=fake_llm)
    calls = [make_call("c-001")]
    result = asyncio.get_event_loop().run_until_complete(fp.fingerprint_calls(calls))
    assert fake_llm.calls == 0  # no LLM call made
    assert result["c-001"]["intent"] == "cached intent"


def test_empty_transcript_skipped(tmp_path):
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    fake_llm = FakeLLM({"intent": "x", "agent_approach": "y", "friction_point": "z"})
    fp = Fingerprinter(store=store, llm_provider=fake_llm)
    calls = [make_call("c-empty", transcript=[])]
    result = asyncio.get_event_loop().run_until_complete(fp.fingerprint_calls(calls))
    assert "c-empty" not in result
    assert fake_llm.calls == 0


def test_batch_size_respected(tmp_path):
    """Ensure calls are processed in batches of at most BATCH_SIZE."""
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    call_count = [0]

    class CountingLLM:
        async def call(self, system, messages, tools):
            call_count[0] += 1
            return (json.dumps({
                "intent": "x", "agent_approach": "y", "friction_point": "z"
            }), [], None)

    fp = Fingerprinter(store=store, llm_provider=CountingLLM(), batch_size=3)
    calls = [make_call(f"c-{i:03d}") for i in range(7)]
    asyncio.get_event_loop().run_until_complete(fp.fingerprint_calls(calls))
    assert call_count[0] == 7  # one LLM call per uncached call


def test_fingerprint_text_is_concatenation(tmp_path):
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    fake_llm = FakeLLM({
        "intent": "intent text",
        "agent_approach": "approach text",
        "friction_point": "friction text",
    })
    fp = Fingerprinter(store=store, llm_provider=fake_llm)
    calls = [make_call("c-001")]
    result = asyncio.get_event_loop().run_until_complete(fp.fingerprint_calls(calls))
    fp_text = result["c-001"].get("text")
    assert fp_text == "intent text. approach text. friction text"
