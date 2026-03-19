"""openagent deploy — promote draft config to live."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--skip-eval", is_flag=True, help="Skip eval validation before deploy")
def deploy_cmd(config_dir: str, skip_eval: bool):
    """Promote draft config to live. Re-ingests changed documents."""
    asyncio.run(_deploy(config_dir, skip_eval))


async def _deploy(config_dir_str: str, skip_eval: bool) -> None:
    from ..config.version_manager import VersionManager
    from ..config.loader import load_full_config

    root = Path.cwd()
    cfg_dir = Path(config_dir_str) if config_dir_str else root / "config"

    version_mgr = VersionManager(cfg_dir)
    current_live = version_mgr.get_live_version()

    # Show pending changes
    diff = version_mgr.diff_summary()
    changes = diff.get("changes", [])

    if not changes and current_live is not None:
        console.print("[yellow]No changes to deploy.[/yellow]")
        return

    if changes:
        console.print(f"\nPending changes ({len(changes)}):")
        for change in changes:
            status = change["status"]
            color = "yellow" if status == "modified" else ("green" if status == "added" else "red")
            console.print(f"  [{color}]{status}[/{color}] {change['file']}")

    # Optionally run eval first
    if not skip_eval:
        console.print("\n[dim]Running eval against draft config...[/dim]")
        try:
            eval_result = await _run_quick_eval(cfg_dir, root)
            if eval_result:
                rate = eval_result.get("resolution_rate", 0)
                total = eval_result.get("total", 0)
                passed = eval_result.get("passed", 0)
                console.print(f"  Eval: [bold]{passed}/{total}[/bold] scenarios passed ({rate:.0%})")
        except Exception as exc:
            console.print(f"  [yellow]Eval skipped: {exc}[/yellow]")

    # Snapshot and promote
    console.print("\n[dim]Promoting draft → live...[/dim]")
    new_version = version_mgr.deploy(label="manual deploy")
    console.print(f"[green]✓[/green] v{new_version} deployed")

    # Notify insights tracker of deployed files
    # `changes` is already bound from earlier in the function
    deployed_relative_paths = [c["file"] for c in changes]
    try:
        from ..insights.tracker import RecommendationTracker
        from ..insights.store import InsightsStore
        insights_store = InsightsStore(data_dir=str(root / "data" / "insights"))
        tracker = RecommendationTracker(store=insights_store)
        tracker.mark_deployed_from_config(
            relative_paths=deployed_relative_paths,
            all_calls=[],  # no live calls at CLI deploy time; baseline set from empty
            target_kpi="deflection_rate",  # uses configured default
        )
    except Exception as exc:
        console.print(f"[dim]Insights tracker update skipped: {exc}[/dim]")

    # Re-ingest changed documents
    changed_docs = [c for c in changes if c["file"].startswith(("policies/", "supporting_docs/"))]
    if changed_docs:
        console.print(f"\n[dim]Re-ingesting {len(changed_docs)} changed document(s)...[/dim]")
        try:
            await _reingest_changed(cfg_dir, root, changed_docs)
            console.print(f"[green]✓[/green] Re-ingested {len(changed_docs)} document(s)")
        except Exception as exc:
            console.print(f"[yellow]Re-ingestion warning: {exc}[/yellow]")

    if current_live:
        console.print(f"\n[dim]Previous version v{current_live} saved (rollback available)[/dim]")


async def _run_quick_eval(cfg_dir: Path, root: Path) -> dict:
    """Run a quick eval against current config."""
    from ..eval.scenario_runner import load_eval_scenarios
    eval_path = root / "eval" / "scenarios.json"
    scenarios = load_eval_scenarios(str(eval_path))
    if not scenarios:
        return {}

    from ..config.loader import load_full_config
    from ..providers.registry import get_llm_provider
    from ..ingestion.policy_store import PolicyStore
    from ..runtime.tool_executor import ToolExecutor
    from ..runtime.rule_engine import RuleEngine
    from ..runtime.agent_loop import AgentLoop
    from ..runtime.tool_schema_gen import generate_tool_schemas
    from ..config.prompt_compiler import compile_system_prompt
    from ..observability.logger import CallLogger
    from ..eval.scorer import EvalScorer
    from ..eval.scenario_runner import ScenarioRunner

    full_config = load_full_config(cfg_dir, root)
    agent_config = full_config["agent"]
    tools_config = full_config["tools"]
    rules = full_config["rules"]

    llm = get_llm_provider(agent_config.llm.model_dump())
    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    rule_engine = RuleEngine(rules)
    tool_schemas = generate_tool_schemas(tools_config.tools)
    system_prompt = compile_system_prompt(agent_config)
    tool_executor = ToolExecutor(tools_config.tools, policy_store, rule_engine)
    agent_loop = AgentLoop(llm, tool_executor, system_prompt, tool_schemas, agent_config)
    scorer = EvalScorer(llm, use_llm_judge=False)
    call_logger = CallLogger(config=agent_config)

    runner = ScenarioRunner(agent_loop, scorer, call_logger)
    results = await runner.run_all(scenarios[:10])  # quick: first 10 scenarios

    from ..eval.report import generate_report
    return generate_report(results)


async def _reingest_changed(cfg_dir: Path, root: Path, changed_docs: list) -> None:
    """Re-ingest only changed documents."""
    from ..config.loader import load_full_config
    from ..ingestion.parser import parse_file
    from ..ingestion.chunker import chunk_text
    from ..ingestion.embedder import embed_chunks
    from ..ingestion.policy_store import PolicyStore
    from ..ingestion.registry import DocumentRegistry

    full_config = load_full_config(cfg_dir, root)
    agent_config = full_config["agent"]
    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    registry = DocumentRegistry(registry_path=str(root / "data" / "registry.json"))

    for change_info in changed_docs:
        rel_path = change_info["file"]
        full_path = cfg_dir / rel_path
        if not full_path.exists():
            continue

        namespace = "policies" if rel_path.startswith("policies/") else "supporting_docs"
        old_ids = registry.get_chunk_ids(rel_path)
        if old_ids:
            policy_store.delete_chunks(old_ids, namespace)

        text = parse_file(full_path)
        if not text.strip():
            continue

        chunks = chunk_text(text, source=rel_path)
        embedded = await embed_chunks(chunks)
        policy_store.upsert_chunks(embedded, namespace=namespace)

        new_ids = [f"{rel_path}::{c['chunk_index']}" for c in chunks]
        new_hash = registry.file_hash(full_path)
        registry.update(rel_path, new_hash, new_ids, namespace)

    policy_store.clear_cache()
