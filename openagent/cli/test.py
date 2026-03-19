"""openagent test — run eval scenarios against the agent."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--draft", is_flag=True, help="Test against draft config (working directory)")
@click.option("--generate", is_flag=True, help="Auto-generate scenarios from policies")
@click.option("--scenarios", "scenarios_file", default=None, help="Path to scenarios JSON file")
@click.option("--output", default=None, help="Save report to JSON file")
@click.option("--no-llm-judge", is_flag=True, help="Skip LLM-as-judge scoring (faster)")
def test_cmd(
    config_dir: str,
    draft: bool,
    generate: bool,
    scenarios_file: str,
    output: str,
    no_llm_judge: bool,
):
    """Run eval scenarios against your agent."""
    asyncio.run(_test(config_dir, draft, generate, scenarios_file, output, no_llm_judge))


async def _test(
    config_dir_str: str,
    draft: bool,
    generate: bool,
    scenarios_file: str,
    output: str,
    no_llm_judge: bool,
) -> None:
    from ..config.loader import load_full_config
    from ..config.version_manager import VersionManager
    from ..config.prompt_compiler import compile_system_prompt
    from ..providers.registry import get_llm_provider
    from ..ingestion.policy_store import PolicyStore
    from ..runtime.tool_executor import ToolExecutor
    from ..runtime.rule_engine import RuleEngine
    from ..runtime.agent_loop import AgentLoop
    from ..runtime.tool_schema_gen import generate_tool_schemas
    from ..runtime.context_manager import ContextManager
    from ..observability.logger import CallLogger
    from ..eval.scorer import EvalScorer
    from ..eval.scenario_runner import ScenarioRunner, load_eval_scenarios
    from ..eval.report import generate_report, print_report

    root = Path.cwd()
    cfg_dir = Path(config_dir_str) if config_dir_str else root / "config"

    # Use live or draft config
    if not draft:
        version_mgr = VersionManager(cfg_dir)
        active_config_dir = version_mgr.get_live_config_dir()
    else:
        active_config_dir = cfg_dir
        console.print("[dim]Testing against draft config (working directory)[/dim]")

    try:
        full_config = load_full_config(active_config_dir, root)
    except Exception as exc:
        console.print(f"[red]Error loading config: {exc}[/red]")
        raise SystemExit(1)

    agent_config = full_config["agent"]
    tools_config = full_config["tools"]
    rules = full_config["rules"]

    # Initialize components
    llm_provider = get_llm_provider(agent_config.llm.model_dump())
    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    rule_engine = RuleEngine(rules)
    tool_schemas = generate_tool_schemas(tools_config.tools)
    system_prompt = compile_system_prompt(agent_config)
    tool_executor = ToolExecutor(
        tools=tools_config.tools,
        policy_store=policy_store,
        rule_engine=rule_engine,
    )
    ctx_mgr = ContextManager(llm_provider)
    agent_loop = AgentLoop(
        llm_provider=llm_provider,
        tool_executor=tool_executor,
        system_prompt=system_prompt,
        tool_schemas=tool_schemas,
        config=agent_config,
        context_manager=ctx_mgr,
    )

    # Load or generate scenarios
    if generate:
        console.print("[dim]Generating scenarios from policy documents...[/dim]")
        from ..eval.scenario_generator import generate_scenarios, save_scenarios
        scenarios = await generate_scenarios(policy_store, llm_provider, num_scenarios=50)
        if scenarios:
            out_path = root / "eval" / "scenarios.json"
            save_scenarios(scenarios, str(out_path))
            console.print(f"[green]✓[/green] Generated {len(scenarios)} scenarios → {out_path}")
    else:
        eval_path = scenarios_file or str(root / "eval" / "scenarios.json")
        scenarios = load_eval_scenarios(eval_path)

    if not scenarios:
        console.print("[yellow]No eval scenarios found.[/yellow]")
        console.print("  Run [bold]openagent test --generate[/bold] to auto-generate from policies,")
        console.print("  or add scenarios to [bold]eval/scenarios.json[/bold]")
        raise SystemExit(1)

    console.print(f"\nRunning [bold]{len(scenarios)}[/bold] eval scenarios against [bold]{agent_config.name}[/bold]...\n")

    scorer = EvalScorer(llm_provider, use_llm_judge=not no_llm_judge)
    call_logger = CallLogger(config=agent_config)
    runner = ScenarioRunner(agent_loop, scorer, call_logger)

    results = await runner.run_all(scenarios, concurrency=3)

    report = generate_report(results, output_json=output)
    print_report(report)

    if output:
        console.print(f"[dim]Report saved to {output}[/dim]")

    # Exit with error code if resolution rate is too low
    rate = report.get("resolution_rate", 0)
    if rate < 0.5:
        raise SystemExit(1)
