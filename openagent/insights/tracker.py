"""RecommendationTracker — lifecycle tracking + actual impact measurement."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .store import InsightsStore

logger = logging.getLogger(__name__)

MEASUREMENT_WINDOW_DAYS = 7
MEASUREMENT_MIN_CALLS = 200

_LOWER_IS_BETTER = {"escalation_rate"}


class RecommendationTracker:
    def __init__(self, store: Optional[InsightsStore] = None, data_dir: str = "data/insights"):
        self._store = store or InsightsStore(data_dir=data_dir)

    def mark_deployed_from_config(
        self,
        relative_paths: List[str],
        all_calls: List[Dict[str, Any]],
        target_kpi: str,
    ) -> None:
        """
        Called from cli/deploy.py after version_mgr.deploy().
        Transitions matching staged recommendations → measuring.
        relative_paths: e.g. ["policies/refund.md"] (without "config/" prefix)
        """
        recs = self._store.load_recommendations()
        now = _utcnow_iso()
        baseline = _compute_kpi_rate(all_calls, target_kpi)
        changed = False

        for rec in recs:
            if rec.get("status") != "staged":
                continue
            file_path = rec.get("file_path", "")
            # Strip "config/" prefix to match relative_paths format
            rel = file_path.removeprefix("config/")
            if rel in relative_paths:
                rec["status"] = "measuring"
                rec["deployed_at"] = now
                rec["baseline_kpi_rate"] = baseline
                changed = True

        if changed:
            self._store.save_recommendations(recs)

    def check_measuring_recommendations(
        self,
        all_calls: List[Dict[str, Any]],
        recommendations: List[Dict[str, Any]],
        target_kpi: str,
    ) -> None:
        """
        Called from pipeline.py (step 9). Checks all measuring recs and
        finalizes those past their measurement window.
        """
        recs = self._store.load_recommendations()
        changed = False

        for rec in recs:
            if rec.get("status") != "measuring":
                continue
            deployed_at = rec.get("deployed_at")
            if not deployed_at:
                continue

            deployed_dt = _parse_iso(deployed_at)
            post_calls = [
                c for c in all_calls
                if _parse_iso(c.get("started_at", "")) > deployed_dt
            ]

            window_elapsed = (
                datetime.now(timezone.utc) - deployed_dt
            ).days >= MEASUREMENT_WINDOW_DAYS
            enough_calls = len(post_calls) >= MEASUREMENT_MIN_CALLS

            if not (window_elapsed or enough_calls):
                continue  # too soon

            baseline = rec.get("baseline_kpi_rate", 0.0) or 0.0
            post_rate = _compute_kpi_rate(post_calls, target_kpi)
            actual_delta = round(post_rate - baseline, 5)
            projected_delta = rec.get("projected_impact", {}).get("delta", 0)

            accuracy = None
            if projected_delta and projected_delta != 0:
                accuracy = round(actual_delta / projected_delta, 4)

            rec["actual_delta"] = actual_delta
            rec["accuracy"] = accuracy
            rec["status"] = "validated" if actual_delta > 0 else "underperformed"
            changed = True

        if changed:
            self._store.save_recommendations(recs)


def _compute_kpi_rate(calls: List[Dict[str, Any]], target_kpi: str) -> float:
    scored = [c for c in calls if not c.get("score_pending")]
    if not scored:
        return 0.0

    if target_kpi == "deflection_rate":
        return sum(1 for c in scored if not c.get("escalated")) / len(scored)
    elif target_kpi == "resolution_rate":
        return sum(1 for c in scored if (c.get("score") or 0) >= 0.8) / len(scored)
    elif target_kpi == "escalation_rate":
        return sum(1 for c in scored if c.get("escalated")) / len(scored)
    elif target_kpi == "csat":
        return sum(1 for c in scored if (c.get("llm_judge_score") or 0) >= 0.8) / len(scored)
    return 0.0


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_iso(s: str) -> datetime:
    if not s:
        return datetime.min.replace(tzinfo=timezone.utc)
    s = s.replace("Z", "+00:00")
    return datetime.fromisoformat(s)
