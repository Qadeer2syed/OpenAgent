"""Run the insights pipeline against data/calls/ and print results.

Usage:
    set ANTHROPIC_API_KEY=sk-ant-...
    python scripts/run_insights.py

Optional flags:
    --kpi deflection_rate|resolution_rate|escalation_rate|csat  (default: deflection_rate)
    --min-cluster  int   min calls per cluster (default: 3)
    --window-days  int   how many days of calls to include (default: 7)
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Make sure the package is importable from the project root
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
# Quiet noisy libraries
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("anthropic").setLevel(logging.WARNING)

parser = argparse.ArgumentParser()
parser.add_argument("--kpi", default="deflection_rate",
                    choices=["deflection_rate", "resolution_rate", "escalation_rate", "csat"])
parser.add_argument("--min-cluster", type=int, default=3)
parser.add_argument("--window-days", type=int, default=7)
args = parser.parse_args()


async def main():
    import os
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("\n[ERROR] ANTHROPIC_API_KEY not set.")
        print("  Windows:  set ANTHROPIC_API_KEY=sk-ant-...")
        print("  Mac/Linux: export ANTHROPIC_API_KEY=sk-ant-...\n")
        sys.exit(1)

    from openagent.providers.llm.anthropic import AnthropicLLM
    from openagent.insights.store import InsightsStore
    from openagent.insights.pipeline import InsightsPipeline

    llm = AnthropicLLM({
        "provider": "anthropic",
        "model": "claude-haiku-4-5-20251001",   # cheapest/fastest for fingerprinting
        "max_tokens": 1024,
        "temperature": 0.2,
        "api_key": api_key,
    })

    store = InsightsStore(data_dir=str(ROOT / "data" / "insights"))

    pipeline = InsightsPipeline(
        llm_provider=llm,
        store=store,
        calls_dir=str(ROOT / "data" / "calls"),
        config_dir=str(ROOT / "config"),
        target_kpi=args.kpi,
        min_cluster_size=args.min_cluster,
        num_clusters=20,
        window_days=args.window_days,
    )

    print(f"\nRunning insights pipeline  kpi={args.kpi}  window={args.window_days}d  min_cluster={args.min_cluster}")
    print("Fingerprinting calls with claude-haiku... (first run takes ~1–2 min)\n")

    run_id = await pipeline.run(target_kpi=args.kpi)
    print(f"\nRun complete: {run_id}")

    # Print results
    recs = store.load_recommendations()
    state = store.load_watcher_state()
    baselines = state.get("kpi_baselines", {})

    print(f"\n{'─'*60}")
    print(f"  KPI baselines")
    print(f"{'─'*60}")
    for kpi, val in baselines.items():
        marker = " ◀ target" if kpi == args.kpi else ""
        val_str = f"{val:.1%}" if val is not None else "no data"
        print(f"  {kpi:<25} {val_str}{marker}")

    generated = [r for r in recs if r.get("status") == "generated"]
    print(f"\n{'─'*60}")
    print(f"  {len(generated)} recommendations generated")
    print(f"{'─'*60}")
    for i, r in enumerate(generated, 1):
        delta = r["projected_impact"].get("delta_pct", "?")
        cluster_sz = r.get("cluster_size", 0)
        rtype = r.get("type", "?")
        label = r.get("cluster_label", "")[:60]
        print(f"  #{i:>2}  [{delta}]  {rtype:<22}  {cluster_sz} calls  {label}")
        print(f"        {r.get('problem_description','')[:80]}")
        if r.get("file_path"):
            print(f"        → {r['action']} {r['file_path']}")
        print()

    print(f"Full data: {ROOT / 'data' / 'insights'}\n")


asyncio.run(main())
