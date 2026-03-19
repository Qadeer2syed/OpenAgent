"""Generate eval report — terminal output + JSON."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def generate_report(
    results: List[Dict[str, Any]],
    output_json: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compile eval results into a report dict.
    Optionally writes to JSON file.
    """
    total = len(results)
    if total == 0:
        return {"total": 0, "passed": 0, "resolution_rate": 0.0}

    passed = sum(1 for r in results if r.get("passed", False))
    failed = total - passed
    avg_score = sum(r.get("score", 0.0) for r in results) / total

    # Category breakdown
    by_category: Dict[str, Dict[str, int]] = {}
    for r in results:
        cat = r.get("category", "uncategorized")
        if cat not in by_category:
            by_category[cat] = {"total": 0, "passed": 0}
        by_category[cat]["total"] += 1
        if r.get("passed"):
            by_category[cat]["passed"] += 1

    # Difficulty breakdown
    by_difficulty: Dict[str, Dict[str, int]] = {}
    for r in results:
        diff = r.get("difficulty", "unknown")
        if diff not in by_difficulty:
            by_difficulty[diff] = {"total": 0, "passed": 0}
        by_difficulty[diff]["total"] += 1
        if r.get("passed"):
            by_difficulty[diff]["passed"] += 1

    # Failures list
    failures = [
        {
            "scenario_id": r.get("scenario_id", ""),
            "category": r.get("category", ""),
            "score": r.get("score", 0.0),
            "error": r.get("error", ""),
            "missing_tools": r.get("missing_tools", []),
        }
        for r in results
        if not r.get("passed")
    ]

    report = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "total": total,
        "passed": passed,
        "failed": failed,
        "resolution_rate": passed / total,
        "avg_score": round(avg_score, 3),
        "by_category": by_category,
        "by_difficulty": by_difficulty,
        "failures": failures,
    }

    if output_json:
        path = Path(output_json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def print_report(report: Dict[str, Any]) -> None:
    """Print a clean terminal eval report."""
    total = report.get("total", 0)
    passed = report.get("passed", 0)
    rate = report.get("resolution_rate", 0.0)

    print("\n" + "=" * 52)
    print("  OPENAGENT EVAL REPORT")
    print("=" * 52)
    print(f"\n  Scenarios:   {passed}/{total} resolved ({rate:.1%})")
    print(f"  Avg score:   {report.get('avg_score', 0):.2f}")

    by_cat = report.get("by_category", {})
    if by_cat:
        print("\n  By category:")
        for cat, counts in sorted(by_cat.items()):
            cat_rate = counts["passed"] / counts["total"] if counts["total"] else 0
            print(f"    {cat:<20} {counts['passed']}/{counts['total']} ({cat_rate:.0%})")

    by_diff = report.get("by_difficulty", {})
    if by_diff:
        print("\n  By difficulty:")
        for diff, counts in sorted(by_diff.items()):
            diff_rate = counts["passed"] / counts["total"] if counts["total"] else 0
            print(f"    {diff:<20} {counts['passed']}/{counts['total']} ({diff_rate:.0%})")

    failures = report.get("failures", [])
    if failures:
        print(f"\n  Failures ({len(failures)}):")
        for f in failures[:10]:
            sid = f.get("scenario_id", "?")
            cat = f.get("category", "")
            score = f.get("score", 0.0)
            missing = f.get("missing_tools", [])
            print(f"    [{sid}] {cat} — score: {score:.2f}", end="")
            if missing:
                print(f" — missing: {missing}", end="")
            print()
        if len(failures) > 10:
            print(f"    ... and {len(failures) - 10} more")

    print("=" * 52 + "\n")
