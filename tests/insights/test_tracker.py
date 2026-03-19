"""Tests for Tracker: recommendation lifecycle + actual impact measurement."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from openagent.insights.tracker import RecommendationTracker
from openagent.insights.store import InsightsStore


def make_store(tmp_path):
    return InsightsStore(data_dir=str(tmp_path / "insights"))


def utcnow_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def make_rec(cluster_id="c-001", status="staged", file_path="config/policies/test.md",
             rec_type="knowledge_gap", deployed_at=None, baseline_kpi_rate=None):
    return {
        "cluster_id": cluster_id,
        "type": rec_type,
        "file_path": file_path,
        "status": status,
        "target_kpi": "deflection_rate",
        "deployed_at": deployed_at,
        "baseline_kpi_rate": baseline_kpi_rate,
        "staged_at": utcnow_iso() if status in ("staged", "deployed", "measuring") else None,
        "actual_delta": None,
        "accuracy": None,
        "projected_impact": {"delta": 0.04},
    }


def make_call(call_id, started_at, escalated=False, score=0.8, score_pending=False):
    return {
        "id": call_id,
        "started_at": started_at,
        "escalated": escalated,
        "score": score,
        "score_pending": score_pending,
    }


# ── mark_deployed_from_config ─────────────────────────────────────────────────

def test_mark_deployed_transitions_staged_to_measuring(tmp_path):
    store = make_store(tmp_path)
    recs = [make_rec("c-001", status="staged", file_path="config/policies/test.md")]
    store.save_recommendations(recs)

    tracker = RecommendationTracker(store=store)
    all_calls = [make_call("call-1", "2026-03-18T12:00:00Z")]
    tracker.mark_deployed_from_config(
        relative_paths=["policies/test.md"],
        all_calls=all_calls,
        target_kpi="deflection_rate",
    )

    updated = store.load_recommendations()
    assert updated[0]["status"] == "measuring"
    assert updated[0]["deployed_at"] is not None
    assert updated[0]["baseline_kpi_rate"] is not None


def test_mark_deployed_only_matches_staged(tmp_path):
    store = make_store(tmp_path)
    recs = [
        make_rec("c-001", status="generated", file_path="config/policies/test.md"),
        make_rec("c-002", status="validated", file_path="config/policies/test.md"),
    ]
    store.save_recommendations(recs)

    tracker = RecommendationTracker(store=store)
    tracker.mark_deployed_from_config(["policies/test.md"], [], "deflection_rate")

    updated = store.load_recommendations()
    # Neither generated nor validated should be transitioned
    assert all(r["status"] != "measuring" for r in updated)


def test_mark_deployed_strips_config_prefix_for_matching(tmp_path):
    store = make_store(tmp_path)
    recs = [make_rec("c-001", status="staged", file_path="config/policies/refund.md")]
    store.save_recommendations(recs)

    tracker = RecommendationTracker(store=store)
    # relative_paths come as "policies/refund.md" (without "config/" prefix)
    tracker.mark_deployed_from_config(["policies/refund.md"], [], "deflection_rate")

    updated = store.load_recommendations()
    assert updated[0]["status"] == "measuring"


# ── check_measuring_recommendations ──────────────────────────────────────────

def test_measuring_rec_marked_validated_when_window_elapsed(tmp_path):
    store = make_store(tmp_path)
    deployed_at = "2026-03-01T00:00:00Z"  # 17 days ago (> 7 day window)
    recs = [make_rec("c-001", status="measuring", deployed_at=deployed_at,
                     baseline_kpi_rate=0.70)]
    store.save_recommendations(recs)

    # Calls after deploy — mostly resolved (high deflection rate)
    post_calls = [
        make_call(f"call-{i}", "2026-03-05T00:00:00Z", escalated=False, score=0.9)
        for i in range(50)
    ]
    tracker = RecommendationTracker(store=store)
    tracker.check_measuring_recommendations(
        all_calls=post_calls,
        recommendations=store.load_recommendations(),
        target_kpi="deflection_rate",
    )

    updated = store.load_recommendations()
    assert updated[0]["status"] in ("validated", "underperformed")
    assert updated[0]["actual_delta"] is not None
    assert updated[0]["accuracy"] is not None


def test_measuring_rec_not_finalized_within_window(tmp_path):
    store = make_store(tmp_path)
    deployed_at = utcnow_iso()  # just deployed
    recs = [make_rec("c-001", status="measuring", deployed_at=deployed_at,
                     baseline_kpi_rate=0.70)]
    store.save_recommendations(recs)

    post_calls = [make_call("call-1", utcnow_iso())]
    tracker = RecommendationTracker(store=store)
    tracker.check_measuring_recommendations(
        all_calls=post_calls,
        recommendations=recs,
        target_kpi="deflection_rate",
    )

    updated = store.load_recommendations()
    # Too soon — should still be measuring
    assert updated[0]["status"] == "measuring"
