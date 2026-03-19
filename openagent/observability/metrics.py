"""Metrics computation — deflection_rate, resolution_rate, latency, tool frequency."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List


def load_calls(calls_dir: str = "data/calls") -> List[dict]:
    calls = []
    calls_path = Path(calls_dir)
    if not calls_path.exists():
        return calls
    for f in calls_path.glob("*.json"):
        try:
            calls.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            continue
    calls.sort(key=lambda c: c.get("started_at", ""), reverse=True)
    return calls


def load_calls_from_jsonl(jsonl_path: str) -> List[dict]:
    """
    Load calls from a calls.jsonl file, applying _update delta records.
    Full records are written on end_call(); delta records ({"_update": true}) patch them.
    """
    path = Path(jsonl_path)
    if not path.exists():
        return []

    records: Dict[str, dict] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except Exception:
                continue
            call_id = entry.get("id")
            if not call_id:
                continue
            if entry.get("_update"):
                # Apply patch fields to existing record
                if call_id in records:
                    records[call_id].update({k: v for k, v in entry.items() if k != "_update"})
            else:
                records[call_id] = entry

    return list(records.values())


def compute_metrics(calls: List[dict]) -> dict:
    """
    Computes the full metric suite for a set of calls.
    Filters out calls with score_pending=True (judge not yet resolved).

    Key insight: deflection rate and resolution rate are NOT the same.
    High deflection + low resolution = frustrated customers giving up.
    This function surfaces both so you can't fake quality with containment.
    """
    if not calls:
        return {}

    # Filter out calls still pending judge score
    resolved_calls = [c for c in calls if not c.get("score_pending", False)]
    pending_count = len(calls) - len(resolved_calls)

    if not resolved_calls:
        return {"pending_count": pending_count, "total_calls": len(calls)}

    total = len(resolved_calls)
    total_all = len(calls)  # includes pending — used for total_calls display
    escalated = sum(1 for c in resolved_calls if "escalate_to_human" in c.get("tools_used", []))
    resolved = sum(1 for c in resolved_calls if c.get("score", 0) >= 0.8)
    deflected = total - escalated
    contained_unresolved = max(0, deflected - resolved)

    # Model routing breakdown
    local_calls = sum(1 for c in resolved_calls if c.get("model_used") == "local")
    cloud_calls = total - local_calls

    # Latency
    latencies = [
        c["latency_first_word_ms"]
        for c in resolved_calls
        if c.get("latency_first_word_ms") is not None
    ]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    p95_latency = (
        sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0
    )

    # Tool usage frequency
    all_tools = [t for c in resolved_calls for t in c.get("tools_used", [])]
    tool_frequency: Dict[str, int] = {}
    for t in all_tools:
        tool_frequency[t] = tool_frequency.get(t, 0) + 1

    # Average steps
    avg_steps = sum(c.get("num_steps", 0) for c in resolved_calls) / total

    # Category breakdown
    categories: Dict[str, int] = {}
    for c in resolved_calls:
        cat = c.get("category", "uncategorized")
        categories[cat] = categories.get(cat, 0) + 1

    # Channel breakdown
    channels: Dict[str, int] = {}
    for c in resolved_calls:
        ch = c.get("channel", "unknown")
        channels[ch] = channels.get(ch, 0) + 1

    return {
        # Headline metrics
        "deflection_rate": deflected / total,
        "resolution_rate": resolved / total,
        # The metric that exposes bad AI
        "deflection_without_resolution": contained_unresolved / total,
        # Derived
        "escalation_rate": escalated / total,
        "resolution_of_deflected": resolved / deflected if deflected else 0.0,
        # Volume
        "total_calls": total_all,
        "pending_count": pending_count,
        "resolved_calls": resolved,
        "escalated_calls": escalated,
        "deflected_calls": deflected,
        # Routing
        "local_calls": local_calls,
        "cloud_calls": cloud_calls,
        "local_rate": local_calls / total,
        # Latency
        "avg_latency_first_word_ms": round(avg_latency),
        "p95_latency_first_word_ms": round(p95_latency),
        # Efficiency
        "avg_steps_per_call": round(avg_steps, 1),
        "tool_frequency": tool_frequency,
        # Breakdowns
        "categories": categories,
        "channels": channels,
    }



def print_metrics_report(metrics: dict) -> None:
    """Print a clean terminal report."""
    if not metrics:
        print("No call data available.")
        return

    print("\n" + "=" * 52)
    print("  OPENAGENT METRICS REPORT")
    print("=" * 52)
    print(f"\n  Total calls:          {metrics['total_calls']}")
    if metrics.get("pending_count", 0) > 0:
        print(f"  Pending (judge):      {metrics['pending_count']}")
    print(f"\n  {'Metric':<35} {'Value':>10}")
    print(f"  {'-' * 46}")
    print(f"  {'Deflection rate':<35} {metrics['deflection_rate']:>9.1%}")
    print(f"  {'Resolution rate':<35} {metrics['resolution_rate']:>9.1%}")
    print(f"  {'Resolution of deflected calls':<35} {metrics['resolution_of_deflected']:>9.1%}")
    print(f"  {'Escalation rate':<35} {metrics['escalation_rate']:>9.1%}")
    print(f"\n  {'Deflected but NOT resolved':<35} {metrics['deflection_without_resolution']:>9.1%}")
    print(f"  ↑ This should be close to 0. High = customers giving up.")
    if "local_rate" in metrics:
        print(f"\n  {'Local model rate':<35} {metrics['local_rate']:>9.1%}")
    print(f"\n  {'Avg latency (first word)':<35} {metrics['avg_latency_first_word_ms']:>8}ms")
    print(f"  {'P95 latency (first word)':<35} {metrics['p95_latency_first_word_ms']:>8}ms")
    print(f"  {'Avg steps per call':<35} {metrics['avg_steps_per_call']:>10}")

    if metrics.get("tool_frequency"):
        print("\n  Top tools used:")
        for tool, count in sorted(
            metrics["tool_frequency"].items(), key=lambda x: -x[1]
        )[:5]:
            print(f"    {tool:<32} {count:>5} calls")

    print("=" * 52 + "\n")


def compute_improvement_delta(before: dict, after: dict) -> dict:
    """Compute metric changes between two periods (before/after training)."""
    return {
        "deflection_rate_delta": after.get("deflection_rate", 0) - before.get("deflection_rate", 0),
        "resolution_rate_delta": after.get("resolution_rate", 0) - before.get("resolution_rate", 0),
        "escalation_rate_delta": after.get("escalation_rate", 0) - before.get("escalation_rate", 0),
        "latency_delta_ms": (
            after.get("avg_latency_first_word_ms", 0)
            - before.get("avg_latency_first_word_ms", 0)
        ),
    }
