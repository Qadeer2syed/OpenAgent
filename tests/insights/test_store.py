"""Tests for InsightsStore: file I/O, dedup, caches."""
import json
import math
from pathlib import Path

import pytest
from openagent.insights.store import InsightsStore


def make_store(tmp_path):
    return InsightsStore(data_dir=str(tmp_path / "insights"))


def _make_rec(cluster_id="c-001", status="generated", rec_type="knowledge_gap"):
    return {
        "cluster_id": cluster_id,
        "run_id": "insights-20260318-140000",
        "type": rec_type,
        "target_kpi": "deflection_rate",
        "cluster_label": "Partial refund failures",
        "problem_description": "Customers requesting partial item refunds get full-order refund instead.",
        "what_went_wrong": "Agent has no item-level refund path.",
        "missing_element": "Item-level refund policy",
        "cluster_size": 30,
        "friction_share": 0.10,
        "example_call_ids": ["call-001"],
        "action": "create",
        "file_path": "config/policies/partial-item-refund.md",
        "draft": {"content": "# Partial Refund\n\n...", "is_new_file": True, "original_content": None},
        "projected_impact": {"kpi": "deflection_rate", "delta": 0.042, "delta_pct": "+4.2%",
                              "confidence": 0.80, "historically_calibrated": False},
        "status": status,
        "generated_at": "2026-03-18T14:00:00Z",
        "staged_at": None,
        "deployed_at": None,
        "baseline_kpi_rate": None,
        "actual_delta": None,
        "accuracy": None,
    }


# ── recommendations.json ──────────────────────────────────────────────────────

def test_save_and_load_recommendations(tmp_path):
    store = make_store(tmp_path)
    recs = [_make_rec("c-001"), _make_rec("c-002")]
    store.save_recommendations(recs)
    loaded = store.load_recommendations()
    assert len(loaded) == 2
    assert loaded[0]["cluster_id"] == "c-001"


def test_load_recommendations_returns_empty_when_file_missing(tmp_path):
    store = make_store(tmp_path)
    assert store.load_recommendations() == []


def test_update_recommendation_by_cluster_id(tmp_path):
    store = make_store(tmp_path)
    recs = [_make_rec("c-001")]
    store.save_recommendations(recs)
    store.update_recommendation("c-001", {"status": "staged", "staged_at": "2026-03-18T15:00:00Z"})
    loaded = store.load_recommendations()
    assert loaded[0]["status"] == "staged"
    assert loaded[0]["staged_at"] == "2026-03-18T15:00:00Z"


def test_update_recommendation_raises_if_not_found(tmp_path):
    store = make_store(tmp_path)
    store.save_recommendations([_make_rec("c-001")])
    with pytest.raises(KeyError):
        store.update_recommendation("c-999", {"status": "staged"})


# ── watcher_state.json ────────────────────────────────────────────────────────

def test_save_and_load_watcher_state(tmp_path):
    store = make_store(tmp_path)
    state = {
        "status": "idle",
        "enabled": True,
        "target_kpi": "deflection_rate",
        "last_run_at": "2026-03-18T14:00:00Z",
        "next_run_at": "2026-03-18T14:30:00Z",
        "last_error": None,
        "kpi_baselines": {"deflection_rate": 0.72, "resolution_rate": 0.81,
                           "escalation_rate": 0.14, "csat": 0.83},
        "baselines_computed_at": "2026-03-18T14:00:00Z",
    }
    store.save_watcher_state(state)
    loaded = store.load_watcher_state()
    assert loaded["status"] == "idle"
    assert loaded["kpi_baselines"]["deflection_rate"] == 0.72


def test_load_watcher_state_returns_defaults_when_missing(tmp_path):
    store = make_store(tmp_path)
    state = store.load_watcher_state()
    assert state["status"] == "idle"
    assert state["enabled"] is True
    assert state["kpi_baselines"]["deflection_rate"] is None


# ── fingerprint cache ─────────────────────────────────────────────────────────

def test_fingerprint_cache_miss_returns_none(tmp_path):
    store = make_store(tmp_path)
    assert store.get_fingerprint("call-001") is None


def test_fingerprint_cache_hit(tmp_path):
    store = make_store(tmp_path)
    fp = {"intent": "refund", "agent_approach": "full order", "friction_point": "no partial path",
          "embedding": [0.1, 0.2, 0.3]}
    store.set_fingerprint("call-001", fp)
    store.flush_fingerprint_cache()
    loaded = store.get_fingerprint("call-001")
    assert loaded["intent"] == "refund"


def test_fingerprint_cache_persists_to_disk(tmp_path):
    store = make_store(tmp_path)
    store.set_fingerprint("call-001", {"intent": "x", "agent_approach": "y",
                                        "friction_point": "z", "embedding": [0.1]})
    store.flush_fingerprint_cache()
    store2 = InsightsStore(data_dir=str(tmp_path / "insights"))
    assert store2.get_fingerprint("call-001") is not None


# ── deduplication ─────────────────────────────────────────────────────────────

def test_dedup_suppresses_staged_recommendation(tmp_path):
    store = make_store(tmp_path)
    existing = [_make_rec("c-001", status="staged")]
    store.save_recommendations(existing)
    # same cluster_id → should be suppressed
    new_recs = [_make_rec("c-001", status="generated")]
    result = store.deduplicate(new_recs, existing)
    assert len(result) == 0


def test_dedup_keeps_novel_recommendations(tmp_path):
    store = make_store(tmp_path)
    existing = [_make_rec("c-001", status="validated")]
    new_recs = [_make_rec("c-002", status="generated")]
    # Different cluster_id and different description → keep
    result = store.deduplicate(new_recs, existing)
    assert len(result) == 1


def test_dedup_suppresses_model_failure_recs(tmp_path):
    store = make_store(tmp_path)
    existing = [_make_rec("c-001", status="generated", rec_type="model_failure")]
    new_recs = [_make_rec("c-001", status="generated", rec_type="model_failure")]
    result = store.deduplicate(new_recs, existing)
    assert len(result) == 0
