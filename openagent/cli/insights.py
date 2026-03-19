"""openagent insights — one-off pipeline run + recommendation management."""
from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--kpi", default=None,
              type=click.Choice(["deflection_rate", "resolution_rate",
                                 "escalation_rate", "csat"]),
              help="Override target KPI for this run")
@click.option("--apply", "apply_ids", default=None,
              help="Comma-separated recommendation numbers to stage (e.g. 1,2,3)")
@click.option("--status", "show_status", is_flag=True,
              help="Show recommendation lifecycle status")
def insights_cmd(config_dir: str, kpi: str, apply_ids: str, show_status: bool):
    """Analyze call data and generate config improvement recommendations."""
    asyncio.run(_insights(config_dir, kpi, apply_ids, show_status))


async def _insights(config_dir_str, kpi, apply_ids, show_status):
    from ..config.loader import load_full_config
    from ..providers.registry import get_llm_provider
    from ..insights.store import InsightsStore
    from ..insights.pipeline import InsightsPipeline

    root = Path.cwd()
    cfg_dir = Path(config_dir_str) if config_dir_str else root / "config"

    try:
        full_config = load_full_config(cfg_dir, root)
        agent_config = full_config["agent"]
    except Exception as exc:
        console.print(f"[red]Error loading config: {exc}[/red]")
        raise SystemExit(1)

    insights_cfg = agent_config.insights
    store = InsightsStore(data_dir=str(root / "data" / "insights"))

    if show_status:
        _print_status(store)
        return

    if apply_ids:
        _apply_recommendations(store, apply_ids, cfg_dir)
        return

    # One-off pipeline run
    llm_provider = get_llm_provider(agent_config.llm.model_dump())
    target_kpi = kpi or insights_cfg.target_kpi

    pipeline = InsightsPipeline(
        llm_provider=llm_provider,
        store=store,
        calls_dir=str(root / "data" / "calls"),
        config_dir=str(cfg_dir),
        target_kpi=target_kpi,
        min_cluster_size=insights_cfg.min_cluster_size,
        num_clusters=insights_cfg.num_clusters,
        window_days=insights_cfg.window_days,
    )

    with console.status(f"[dim]Analyzing calls (target: {target_kpi})...[/dim]"):
        run_id = await pipeline.run(target_kpi=target_kpi)

    recs = store.load_recommendations()
    generated = [r for r in recs if r.get("status") == "generated"]
    state = store.load_watcher_state()
    baselines = state.get("kpi_baselines", {})
    baseline = baselines.get(target_kpi)

    if baseline is not None:
        console.print(f"\nBaseline {target_kpi.replace('_', ' ')}: [bold]{baseline:.1%}[/bold]")

    if not generated:
        console.print("[dim]No new recommendations generated.[/dim]")
        return

    console.print(f"\n[bold]RECOMMENDATIONS[/bold] — ranked by projected {target_kpi} impact\n")
    for i, rec in enumerate(generated, 1):
        delta_pct = rec.get("projected_impact", {}).get("delta_pct", "?")
        rec_type = rec.get("type", "?").replace("_", " ").title()
        label = rec.get("cluster_label", "")
        size = rec.get("cluster_size", 0)
        desc = rec.get("problem_description", "")
        console.print(
            f"  [bold]#{i}[/bold]  [{_type_color(rec['type'])}]{rec_type}[/{_type_color(rec['type'])}]  "
            f"{label}  [green]{delta_pct}[/green]"
        )
        console.print(f"       {size} calls: {desc[:120]}")
        console.print(f"       → [dim]openagent insights --apply {i}[/dim]\n")

    total = sum(r.get("projected_impact", {}).get("delta", 0) for r in generated)
    console.print(f"  Total projected impact if all applied: [bold]{total*100:+.1f}%[/bold] {target_kpi}\n")


def _apply_recommendations(store, apply_ids_str, cfg_dir):
    """Stage recommendations by 1-based index."""
    import difflib
    recs = store.load_recommendations()
    generated = [r for r in recs if r.get("status") == "generated"]

    indices = []
    for part in apply_ids_str.split(","):
        try:
            indices.append(int(part.strip()) - 1)
        except ValueError:
            console.print(f"[red]Invalid index: {part}[/red]")
            return

    for idx in indices:
        if idx < 0 or idx >= len(generated):
            console.print(f"[red]No recommendation #{idx+1}[/red]")
            continue
        rec = generated[idx]
        if rec.get("type") == "model_failure":
            console.print(f"[yellow]#{idx+1} is a model_failure — not actionable, skipping[/yellow]")
            continue

        file_path = cfg_dir.parent / rec["file_path"]
        file_path.parent.mkdir(parents=True, exist_ok=True)

        original = rec.get("draft", {}).get("original_content")
        new_content = rec["draft"]["content"]

        # Show diff
        if original:
            diff = difflib.unified_diff(
                original.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=f"original/{rec['file_path']}",
                tofile=f"staged/{rec['file_path']}",
            )
            console.print("".join(diff))
        else:
            console.print(f"[green]New file:[/green] {rec['file_path']}")

        file_path.write_text(new_content, encoding="utf-8")

        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        store.update_recommendation(rec["cluster_id"], {"status": "staged", "staged_at": now})
        console.print(f"[green]✓[/green] Staged #{idx+1}: {rec['file_path']}")

    console.print("\nRun [bold]openagent deploy[/bold] to promote staged changes to live.")


def _print_status(store):
    """Print recommendation lifecycle grouped by status."""
    recs = store.load_recommendations()
    if not recs:
        console.print("[dim]No recommendations found.[/dim]")
        return

    from collections import defaultdict
    by_status = defaultdict(list)
    for r in recs:
        by_status[r.get("status", "unknown")].append(r)

    for status, group in by_status.items():
        console.print(f"\n[bold]{status.upper()}[/bold] ({len(group)})")
        for rec in group:
            label = rec.get("cluster_label", "")
            delta_pct = rec.get("projected_impact", {}).get("delta_pct", "?")
            actual = rec.get("actual_delta")
            actual_str = f"  actual: {actual*100:+.1f}%" if actual is not None else ""
            console.print(f"  · {label}  projected: {delta_pct}{actual_str}")


def _type_color(rec_type: str) -> str:
    return {
        "knowledge_gap": "blue",
        "policy_modification": "yellow",
        "workflow_gap": "violet",
        "rule_error": "red",
        "model_failure": "dim",
    }.get(rec_type, "white")
