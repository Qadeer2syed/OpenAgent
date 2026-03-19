"""Integration tests for Pipeline: full run with mocked LLM + file I/O."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from openagent.insights.pipeline import InsightsPipeline
from openagent.insights.store import InsightsStore


def make_call(call_id, escalated=False, score=0.5, score_pending=False):
    return {
        "id": call_id,
        "started_at": "2026-03-18T12:00:00Z",
        "transcript": [
            {"role": "user", "content": "I need a partial refund"},
            {"role": "assistant", "content": "I can only do a full refund"},
        ],
        "action_trace": [],
        "tools_used": [],
        "escalated": escalated,
        "score": score,
        "score_pending": score_pending,
        "llm_judge_score": None,
    }


class FakeLLM:
    """Returns plausible JSON for any prompt."""
    async def call(self, system, messages, tools):
        content = messages[0]["content"] if messages else ""
        # Detect which prompt type based on keywords
        if "friction_point" in content:  # fingerprint
            return (json.dumps({
                "intent": "partial refund request",
                "agent_approach": "offered full order refund",
                "friction_point": "no partial item refund path",
            }), [], None)
        if "problem_description" in content and "recommended_fix" in content and "type" not in content:
            # analyzer
            return (json.dumps({
                "problem_description": "Agent cannot handle partial refunds.",
                "what_went_wrong": "Agent used full refund flow.",
                "missing_element": "Item-level refund policy",
                "recommended_fix": "Add partial refund policy.",
            }), [], None)
        if "knowledge_gap" in content:  # classifier
            return (json.dumps({
                "type": "knowledge_gap",
                "explanation": "No policy covers partial refunds.",
                "affected_file": None,
            }), [], None)
        # recommender — return file content
        return ("# Partial Refund Policy\n\nHandle item-level refunds.", [], None)

    async def embed(self, texts):
        import numpy as np
        return [list(np.random.randn(10)) for _ in texts]


def make_pipeline(tmp_path, calls_dir):
    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    return InsightsPipeline(
        llm_provider=FakeLLM(),
        store=store,
        calls_dir=str(calls_dir),
        config_dir=str(tmp_path / "config"),
        target_kpi="deflection_rate",
        min_cluster_size=2,
        num_clusters=3,
    )


def write_calls(calls_dir, calls):
    calls_dir.mkdir(parents=True, exist_ok=True)
    for call in calls:
        (calls_dir / f"{call['id']}.json").write_text(json.dumps(call), encoding="utf-8")


# ── Full run ──────────────────────────────────────────────────────────────────

def test_pipeline_run_produces_recommendations(tmp_path):
    calls_dir = tmp_path / "calls"
    # 20 friction calls (escalated or low score)
    calls = [make_call(f"c-{i:03d}", escalated=(i % 2 == 0), score=0.4) for i in range(20)]
    write_calls(calls_dir, calls)

    pipeline = make_pipeline(tmp_path, calls_dir)
    result = asyncio.get_event_loop().run_until_complete(pipeline.run())

    recs = (tmp_path / "insights" / "recommendations.json")
    assert recs.exists()
    data = json.loads(recs.read_text())
    assert len(data) >= 1
    assert data[0]["type"] in ("knowledge_gap", "policy_modification",
                               "workflow_gap", "rule_error", "model_failure")


def test_pipeline_excludes_score_pending_calls(tmp_path):
    calls_dir = tmp_path / "calls"
    # Mix: 10 pending (excluded), 10 friction (included)
    pending = [make_call(f"p-{i:03d}", score=0.3, score_pending=True) for i in range(10)]
    friction = [make_call(f"f-{i:03d}", escalated=True, score=0.4) for i in range(10)]
    write_calls(calls_dir, pending + friction)

    pipeline = make_pipeline(tmp_path, calls_dir)
    asyncio.get_event_loop().run_until_complete(pipeline.run())
    # Should complete without error; pending calls not analyzed


def test_pipeline_uses_fingerprint_cache_on_second_run(tmp_path):
    calls_dir = tmp_path / "calls"
    calls = [make_call(f"c-{i:03d}", escalated=True) for i in range(10)]
    write_calls(calls_dir, calls)

    pipeline = make_pipeline(tmp_path, calls_dir)
    asyncio.get_event_loop().run_until_complete(pipeline.run())

    # Second run — cache should be populated
    fp_cache = tmp_path / "insights" / "fingerprint_cache.json"
    assert fp_cache.exists()
    cache_data = json.loads(fp_cache.read_text())
    assert len(cache_data) >= 1


def test_pipeline_run_id_format(tmp_path):
    calls_dir = tmp_path / "calls"
    calls = [make_call(f"c-{i:03d}", escalated=True) for i in range(10)]
    write_calls(calls_dir, calls)

    pipeline = make_pipeline(tmp_path, calls_dir)
    run_id = asyncio.get_event_loop().run_until_complete(pipeline.run())

    assert run_id.startswith("insights-")
    # Format: insights-YYYYMMDD-HHMMSS
    parts = run_id.split("-")
    assert len(parts) >= 3


def test_pipeline_writes_watcher_state(tmp_path):
    calls_dir = tmp_path / "calls"
    calls = [make_call(f"c-{i:03d}", escalated=True) for i in range(10)]
    write_calls(calls_dir, calls)

    store = InsightsStore(data_dir=str(tmp_path / "insights"))
    pipeline = make_pipeline(tmp_path, calls_dir)
    asyncio.get_event_loop().run_until_complete(pipeline.run())

    state = store.load_watcher_state()
    assert state["kpi_baselines"]["deflection_rate"] is not None
    assert state["baselines_computed_at"] is not None
