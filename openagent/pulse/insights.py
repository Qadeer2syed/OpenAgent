"""Analyze call logs → failure patterns, trending issues, anomalies."""

from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class InsightsEngine:
    """
    Analyzes call logs to surface failure patterns, trending issues,
    and actionable insights for the ops team via Pulse.
    """

    def __init__(self, calls_dir: str = "data/calls"):
        self._calls_dir = Path(calls_dir)

    def load_recent_calls(self, limit: int = 500) -> List[Dict[str, Any]]:
        """Load the most recent N call records."""
        if not self._calls_dir.exists():
            return []
        files = sorted(self._calls_dir.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        calls = []
        for f in files[:limit]:
            try:
                calls.append(json.loads(f.read_text(encoding="utf-8")))
            except Exception:
                continue
        return calls

    def top_failure_patterns(
        self, calls: Optional[List[Dict[str, Any]]] = None, top_n: int = 5
    ) -> List[Dict[str, Any]]:
        """Find the most common failure patterns across calls."""
        if calls is None:
            calls = self.load_recent_calls()

        failed = [c for c in calls if c.get("score", 0) < 0.5]
        if not failed:
            return []

        # Count failure reasons heuristically
        failure_patterns: Counter = Counter()
        for call in failed:
            tools = call.get("tools_used", [])
            if not tools:
                failure_patterns["no_tool_use"] += 1
            if "escalate_to_human" in tools:
                failure_patterns["unnecessary_escalation"] += 1
            transcript = call.get("transcript", [])
            for turn in transcript:
                content = str(turn.get("content", "")).lower()
                if "refund" in content:
                    failure_patterns["refund_issue"] += 1
                if "order" in content and "not found" in content:
                    failure_patterns["order_lookup_failure"] += 1
                if "sorry" in content and "cannot" in content:
                    failure_patterns["policy_gap"] += 1

        return [
            {"pattern": pattern, "count": count, "rate": count / len(failed)}
            for pattern, count in failure_patterns.most_common(top_n)
        ]

    def trending_topics(
        self, calls: Optional[List[Dict[str, Any]]] = None, top_n: int = 10
    ) -> List[Dict[str, Any]]:
        """Extract trending topics from recent call transcripts."""
        if calls is None:
            calls = self.load_recent_calls()

        # Simple keyword frequency analysis
        keyword_counts: Counter = Counter()
        stop_words = {
            "the", "a", "an", "is", "it", "to", "i", "you", "we",
            "my", "me", "your", "this", "that", "and", "or", "for",
            "in", "on", "with", "can", "would", "could", "please",
        }

        for call in calls:
            for turn in call.get("transcript", []):
                if turn.get("role") == "user":
                    words = str(turn.get("content", "")).lower().split()
                    for word in words:
                        word = word.strip(".,!?\"'")
                        if len(word) > 3 and word not in stop_words:
                            keyword_counts[word] += 1

        return [
            {"topic": topic, "count": count}
            for topic, count in keyword_counts.most_common(top_n)
        ]

    def escalation_analysis(
        self, calls: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Analyze what's driving escalations."""
        if calls is None:
            calls = self.load_recent_calls()

        escalated = [
            c for c in calls
            if "escalate_to_human" in c.get("tools_used", [])
        ]

        if not escalated:
            return {"total_escalations": 0, "escalation_rate": 0.0, "top_reasons": []}

        reason_counts: Counter = Counter()
        for call in escalated:
            trace = call.get("action_trace", [])
            for action in trace:
                if action.get("tool") == "escalate_to_human":
                    reason = action.get("args", {}).get("reason", "unknown")
                    reason_counts[reason] += 1

        return {
            "total_escalations": len(escalated),
            "escalation_rate": len(escalated) / len(calls) if calls else 0.0,
            "top_reasons": [
                {"reason": reason, "count": count}
                for reason, count in reason_counts.most_common(5)
            ],
        }

    def weekly_summary(self) -> Dict[str, Any]:
        """Generate a weekly performance summary."""
        from datetime import datetime, timedelta
        from ..observability.metrics import compute_metrics

        calls = self.load_recent_calls(limit=10000)

        # Filter to last 7 days
        cutoff = datetime.utcnow() - timedelta(days=7)
        recent = []
        for c in calls:
            try:
                started = datetime.fromisoformat(c["started_at"].rstrip("Z"))
                if started >= cutoff:
                    recent.append(c)
            except Exception:
                continue

        if not recent:
            return {"period": "last_7_days", "total_calls": 0}

        metrics = compute_metrics(recent)
        failure_patterns = self.top_failure_patterns(recent)
        escalation_info = self.escalation_analysis(recent)

        return {
            "period": "last_7_days",
            "call_count": len(recent),
            "metrics": metrics,
            "top_failure_patterns": failure_patterns,
            "escalation_analysis": escalation_info,
        }
