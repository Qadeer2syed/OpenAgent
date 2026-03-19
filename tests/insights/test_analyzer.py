"""Tests for Analyzer: cluster analysis with sampled transcripts + config."""
import asyncio
import json
import pytest
from openagent.insights.analyzer import Analyzer


def make_call(call_id, transcript_text="USER: help\nASSISTANT: ok"):
    return {
        "id": call_id,
        "transcript": [
            {"role": "user", "content": transcript_text.split("\n")[0].replace("USER: ", "")},
            {"role": "assistant", "content": "ok"},
        ],
        "tools_used": [],
        "escalated": False,
        "score": 0.4,
    }


FAKE_CONFIG = {
    "policies": {"refund-policy.md": "# Refund Policy\nFull refunds only."},
    "scenarios": {"checkout.yaml": "name: checkout\ntrigger: purchase"},
    "rules": {},
}

FAKE_ANALYSIS = {
    "problem_description": "Customers need partial refunds but agent only offers full order refunds.",
    "what_went_wrong": "Agent defaulted to full-order refund in all cases.",
    "missing_element": "Item-level refund policy",
    "recommended_fix": "Add a policy for partial item refunds.",
}


class FakeLLM:
    async def call(self, system, messages, tools):
        return (json.dumps(FAKE_ANALYSIS), [], None)


# ── Basic analysis ────────────────────────────────────────────────────────────

def test_analyze_returns_structured_insight():
    analyzer = Analyzer(llm_provider=FakeLLM())
    calls = [make_call(f"c-{i:03d}") for i in range(3)]
    result = asyncio.get_event_loop().run_until_complete(
        analyzer.analyze_cluster(
            cluster_label="Partial refund failures",
            sampled_calls=calls,
            current_config=FAKE_CONFIG,
            target_kpi="deflection_rate",
        )
    )
    assert result["problem_description"] == FAKE_ANALYSIS["problem_description"]
    assert result["what_went_wrong"] == FAKE_ANALYSIS["what_went_wrong"]
    assert result["missing_element"] == FAKE_ANALYSIS["missing_element"]
    assert result["recommended_fix"] == FAKE_ANALYSIS["recommended_fix"]


def test_analyze_caps_samples_at_5():
    call_count_in_prompt = []

    class CountingLLM:
        async def call(self, system, messages, tools):
            # Count how many "Call #" markers appear in the prompt
            content = messages[0]["content"]
            count = content.count("Call #")
            call_count_in_prompt.append(count)
            return (json.dumps(FAKE_ANALYSIS), [], None)

    analyzer = Analyzer(llm_provider=CountingLLM())
    calls = [make_call(f"c-{i:03d}") for i in range(10)]
    asyncio.get_event_loop().run_until_complete(
        analyzer.analyze_cluster(
            cluster_label="test",
            sampled_calls=calls,
            current_config=FAKE_CONFIG,
            target_kpi="deflection_rate",
        )
    )
    assert call_count_in_prompt[0] <= 5


def test_analyze_includes_cluster_label_in_prompt():
    prompts_seen = []

    class CapturingLLM:
        async def call(self, system, messages, tools):
            prompts_seen.append(messages[0]["content"])
            return (json.dumps(FAKE_ANALYSIS), [], None)

    analyzer = Analyzer(llm_provider=CapturingLLM())
    asyncio.get_event_loop().run_until_complete(
        analyzer.analyze_cluster(
            cluster_label="Upload verification failures",
            sampled_calls=[make_call("c-001")],
            current_config=FAKE_CONFIG,
            target_kpi="deflection_rate",
        )
    )
    assert "Upload verification failures" in prompts_seen[0]
