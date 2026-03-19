"""OpenAgent CLI entry point."""

from __future__ import annotations

import click
from rich.console import Console

console = Console()


@click.group()
@click.version_option(package_name="openagent-voice")
def cli():
    """OpenAgent — deploy enterprise voice agents from config."""
    pass


# Import and register all subcommands
from .init import init_cmd
from .ingest import ingest_cmd
from .serve import serve_cmd
from .deploy import deploy_cmd
from .rollback import rollback_cmd
from .status import status_cmd
from .test import test_cmd
from .insights import insights_cmd

cli.add_command(init_cmd, name="init")
cli.add_command(ingest_cmd, name="ingest")
cli.add_command(serve_cmd, name="serve")
cli.add_command(deploy_cmd, name="deploy")
cli.add_command(rollback_cmd, name="rollback")
cli.add_command(status_cmd, name="status")
cli.add_command(test_cmd, name="test")
cli.add_command(insights_cmd, name="insights")


@cli.command()
@click.option("--summary", is_flag=True, help="Print metrics summary instead of opening browser")
def dashboard(summary: bool):
    """Open the observability dashboard or print a metrics summary."""
    if summary:
        from ..observability.metrics import load_calls, compute_metrics, print_metrics_report
        calls = load_calls()
        if not calls:
            console.print("[yellow]No call data found in data/calls/[/yellow]")
            return
        metrics = compute_metrics(calls)
        print_metrics_report(metrics)
    else:
        console.print("[bold]Dashboard:[/bold] Serve the agent first, then open [link]http://localhost:8080/api/metrics[/link]")
        console.print("Or run: [bold]openagent dashboard --summary[/bold] for a terminal report")


@cli.command()
def pulse():
    """Launch Pulse — the AI that manages your AI agent."""
    from pathlib import Path
    import asyncio

    from ..config.loader import load_full_config
    from ..providers.registry import get_llm_provider
    from ..pulse.agent import PulseAgent

    root = Path.cwd()
    cfg_dir = root / "config"

    try:
        full_config = load_full_config(cfg_dir, root)
    except Exception as exc:
        console.print(f"[red]Error loading config: {exc}[/red]")
        raise SystemExit(1)

    agent_config = full_config["agent"]
    llm_provider = get_llm_provider(agent_config.llm.model_dump())
    pulse_agent = PulseAgent(
        llm_provider=llm_provider,
        config_dir=cfg_dir,
        calls_dir=str(root / "data" / "calls"),
    )

    console.print(f"[bold green]Pulse[/bold green] — AI Configurator for {agent_config.name}")
    console.print("Type your question or request. Type 'quit' to exit.\n")

    async def chat_loop():
        while True:
            try:
                user_input = click.prompt("You", prompt_suffix=" > ")
            except (click.Abort, EOFError):
                break

            if user_input.strip().lower() in ("quit", "exit", "q"):
                break

            with console.status("[dim]Pulse is thinking...[/dim]"):
                response = await pulse_agent.chat(user_input)

            console.print(f"\n[bold cyan]Pulse:[/bold cyan] {response}\n")

    asyncio.run(chat_loop())
    console.print("\n[dim]Pulse session ended.[/dim]")


@cli.command()
@click.option("--min-calls", default=200, help="Minimum scored calls before training")
@click.option("--iterations", default=3, help="Number of fine-tuning iterations")
def improve(min_calls: int, iterations: int):
    """Run the self-improvement loop: score calls → fine-tune → eval → deploy."""
    import asyncio
    from pathlib import Path
    from ..config.loader import load_full_config
    from ..eval.scenario_runner import load_eval_scenarios

    root = Path.cwd()
    cfg_dir = root / "config"

    try:
        full_config = load_full_config(cfg_dir, root)
    except Exception as exc:
        console.print(f"[red]Error loading config: {exc}[/red]")
        raise SystemExit(1)

    eval_scenarios = load_eval_scenarios(str(root / "eval" / "scenarios.json"))
    if not eval_scenarios:
        console.print("[yellow]No eval scenarios found. Run 'openagent test' first to generate them.[/yellow]")
        raise SystemExit(1)

    console.print(f"[bold]Starting improvement cycle[/bold] ({iterations} iterations, min {min_calls} calls)")

    from ..training.pipeline import run_improvement_cycle
    from ..providers.registry import get_llm_provider
    from ..runtime.tool_executor import ToolExecutor
    from ..runtime.rule_engine import RuleEngine
    from ..ingestion.policy_store import PolicyStore
    from ..config.prompt_compiler import compile_system_prompt
    from ..runtime.tool_schema_gen import generate_tool_schemas
    from ..runtime.agent_loop import AgentLoop
    from ..runtime.context_manager import ContextManager

    agent_config = full_config["agent"]
    tools_config = full_config["tools"]
    rules = full_config["rules"]

    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    rule_engine = RuleEngine(rules)
    tool_schemas = generate_tool_schemas(tools_config.tools)
    system_prompt = compile_system_prompt(agent_config)

    def agent_loop_factory(model_path):
        cfg = agent_config.llm.model_dump()
        if model_path:
            cfg["model"] = model_path
        from ..observability.logger import CallLogger
        llm = get_llm_provider(cfg)
        tool_exec = ToolExecutor(
            tools=tools_config.tools,
            policy_store=policy_store,
            rule_engine=rule_engine,
        )
        ctx_mgr = ContextManager(llm)
        return AgentLoop(llm, tool_exec, system_prompt, tool_schemas, agent_config, ctx_mgr)

    result = asyncio.run(run_improvement_cycle(
        config=agent_config,
        agent_loop_factory=agent_loop_factory,
        eval_scenarios=eval_scenarios,
        iterations=iterations,
        min_calls=min_calls,
        calls_dir=str(root / "data" / "calls"),
        output_dir=str(root / "checkpoints"),
        config_dir=cfg_dir,
    ))

    if result.get("status") == "complete":
        console.print(f"\n[green]Improvement complete.[/green] Best: {result.get('best_rate', 0):.1%}")
    else:
        console.print(f"\n[yellow]{result.get('status', 'unknown')}[/yellow]")
