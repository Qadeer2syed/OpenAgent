"""openagent status — show live version, pending drafts."""

from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--diff", "show_diff", is_flag=True, help="Show full diff of pending changes")
def status_cmd(config_dir: str, show_diff: bool):
    """Show current agent status: live version, pending drafts."""
    from ..config.version_manager import VersionManager
    from ..config.loader import load_agent_config

    root = Path.cwd()
    cfg_dir = Path(config_dir) if config_dir else root / "config"

    if not cfg_dir.exists():
        console.print(f"[red]Config directory not found: {cfg_dir}[/red]")
        console.print("Run [bold]openagent init[/bold] to create a new project.")
        raise SystemExit(1)

    try:
        agent_config = load_agent_config(cfg_dir, root)
        agent_name = agent_config.name
    except Exception as exc:
        console.print(f"[yellow]Warning: could not load agent config: {exc}[/yellow]")
        agent_name = "Unknown"

    version_mgr = VersionManager(cfg_dir)
    live_version = version_mgr.get_live_version()
    diff = version_mgr.diff_summary()
    changes = diff.get("changes", [])

    # Header
    console.print(f"\n[bold]Agent:[/bold] {agent_name}")

    if live_version:
        versions = version_mgr.list_versions()
        live_meta = next((v for v in versions if v["version"] == live_version), None)
        deployed_at = live_meta.get("created_at", "unknown") if live_meta else "unknown"
        console.print(f"[bold]Live version:[/bold] v{live_version} (deployed {deployed_at})")
    else:
        console.print("[bold]Live version:[/bold] [yellow]Not deployed yet[/yellow]")

    # Draft changes
    if not changes:
        console.print("[bold]Draft changes:[/bold] [dim]None[/dim]")
    else:
        console.print(f"\n[bold]Draft changes:[/bold] {len(changes)} pending")
        for change in changes:
            status = change["status"]
            symbol = "~" if status == "modified" else ("+" if status == "added" else "-")
            color = "yellow" if status == "modified" else ("green" if status == "added" else "red")
            console.print(f"  [{color}]{symbol}[/{color}] {change['file']} ({status})")

        console.print(
            f"\n  Run [bold]openagent deploy[/bold] to promote draft to live"
        )

    # Version history
    versions = version_mgr.list_versions()
    if len(versions) > 1:
        console.print(f"\n[bold]Version history:[/bold] ({len(versions)} versions)")
        for v in reversed(versions[-5:]):
            marker = " [green]← live[/green]" if v["version"] == live_version else ""
            console.print(f"  v{v['version']} — {v.get('created_at', '')} {v.get('label', '')}{marker}")

    # Show full diff if requested
    if show_diff and changes:
        console.print("\n[bold]Full diff:[/bold]")
        for change in changes:
            if change["status"] == "modified":
                live_dir = version_mgr._version_dir(live_version) if live_version else None
                work_file = cfg_dir / change["file"]
                snap_file = (live_dir / change["file"]) if live_dir else None

                if work_file.exists() and snap_file and snap_file.exists():
                    import difflib
                    old_lines = snap_file.read_text(encoding="utf-8").splitlines(keepends=True)
                    new_lines = work_file.read_text(encoding="utf-8").splitlines(keepends=True)
                    diff_text = "".join(difflib.unified_diff(
                        old_lines, new_lines,
                        fromfile=f"v{live_version}/{change['file']}",
                        tofile=f"draft/{change['file']}",
                    ))
                    if diff_text:
                        console.print(f"\n[dim]--- {change['file']} ---[/dim]")
                        console.print(diff_text)

    # Insights watcher status
    try:
        from ..insights.store import InsightsStore
        import json
        insights_store = InsightsStore(data_dir=str(root / "data" / "insights"))
        watcher_state = insights_store.load_watcher_state()
        watcher_status = watcher_state.get("status", "idle")
        last_run = watcher_state.get("last_run_at", "never")
        next_run = watcher_state.get("next_run_at", "unknown")
        baselines = watcher_state.get("kpi_baselines", {})
        target_kpi = watcher_state.get("target_kpi", "deflection_rate")
        baseline_val = baselines.get(target_kpi)
        baseline_str = f"{baseline_val:.1%}" if baseline_val is not None else "no data"

        recs = insights_store.load_recommendations()
        from collections import Counter
        counts = Counter(r.get("status") for r in recs)

        console.print(f"\n[bold]Insights watcher:[/bold]  {watcher_status} "
                      f"(last run: {last_run}, next: {next_run})")
        console.print(f"[bold]Active KPI:[/bold]         {target_kpi} (baseline: {baseline_str})")
        pending = counts.get("generated", 0)
        staged = counts.get("staged", 0)
        validated = counts.get("validated", 0)
        console.print(f"[bold]Recommendations:[/bold]   {pending} pending, "
                      f"{staged} staged, {validated} validated")
    except Exception:
        pass  # insights not yet initialized — skip silently
