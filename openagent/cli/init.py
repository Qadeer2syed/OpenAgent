"""openagent init — scaffold a new agent project."""

from __future__ import annotations

import shutil
from pathlib import Path

import click
from rich.console import Console

console = Console()


@click.command()
@click.argument("name")
@click.option("--dir", "target_dir", default=None, help="Target directory (default: ./<name>)")
def init_cmd(name: str, target_dir: str):
    """Scaffold a new agent project."""
    project_dir = Path(target_dir) if target_dir else Path.cwd() / name
    templates_dir = Path(__file__).parent.parent / "templates"

    if project_dir.exists() and any(project_dir.iterdir()):
        console.print(f"[red]Directory {project_dir} already exists and is not empty.[/red]")
        raise SystemExit(1)

    project_dir.mkdir(parents=True, exist_ok=True)

    # Create directory structure
    dirs_to_create = [
        "config/policies",
        "config/supporting_docs",
        "config/scenarios",
        "config/rules",
        "eval",
        "data/calls",
        "data/logs",
        "data/chroma",
    ]
    for d in dirs_to_create:
        (project_dir / d).mkdir(parents=True, exist_ok=True)

    # Copy templates
    _copy_template(templates_dir / "agent.yaml", project_dir / "config" / "agent.yaml", name)
    _copy_template(templates_dir / "tools.yaml", project_dir / "config" / "tools.yaml")

    # Copy example policy
    example_policy = templates_dir / "policies" / "example-refund-policy.md"
    if example_policy.exists():
        shutil.copy2(example_policy, project_dir / "config" / "policies" / "example-refund-policy.md")

    # Copy example scenario
    example_scenario = templates_dir / "scenarios" / "example-refund-request.yaml"
    if example_scenario.exists():
        shutil.copy2(example_scenario, project_dir / "config" / "scenarios" / "example-refund-request.yaml")

    # Copy example rule
    example_rule = templates_dir / "rules" / "example-refund-eligibility.json"
    if example_rule.exists():
        shutil.copy2(example_rule, project_dir / "config" / "rules" / "example-refund-eligibility.json")

    # Copy eval scenarios
    example_eval = templates_dir / "eval" / "scenarios.json"
    if example_eval.exists():
        shutil.copy2(example_eval, project_dir / "eval" / "scenarios.json")

    # Copy docker-compose
    dc = templates_dir / "docker-compose.yaml"
    if dc.exists():
        shutil.copy2(dc, project_dir / "docker-compose.yaml")

    # Create .env.example
    env_example = project_dir / ".env.example"
    env_example.write_text(
        "# Copy to .env and fill in your values\n"
        "ANTHROPIC_API_KEY=your_key_here\n"
        "OPENAI_API_KEY=your_key_here\n"
        "DEEPGRAM_API_KEY=your_key_here\n"
        "ELEVENLABS_API_KEY=your_key_here\n",
        encoding="utf-8",
    )

    # Create .gitignore
    gitignore = project_dir / ".gitignore"
    gitignore.write_text(
        ".env\n.venv/\n__pycache__/\ndata/calls/\ndata/logs/\ndata/chroma/\ncheckpoints/\n",
        encoding="utf-8",
    )

    console.print(f"\n[green]✓[/green] Created project [bold]{name}[/bold] at {project_dir}")
    console.print("\nNext steps:")
    console.print(f"  1. [bold]cd {name}[/bold]")
    console.print(f"  2. Copy [bold].env.example[/bold] → [bold].env[/bold] and add your API keys")
    console.print(f"  3. Edit [bold]config/agent.yaml[/bold] to customize your agent")
    console.print(f"  4. Drop policy docs into [bold]config/policies/[/bold]")
    console.print(f"  5. Run [bold]openagent ingest[/bold] to process your documents")
    console.print(f"  6. Run [bold]openagent test[/bold] to validate")
    console.print(f"  7. Run [bold]openagent serve[/bold] to start")


def _copy_template(src: Path, dst: Path, agent_name: str = "") -> None:
    if not src.exists():
        return
    content = src.read_text(encoding="utf-8")
    if agent_name:
        content = content.replace("{{AGENT_NAME}}", agent_name)
    dst.write_text(content, encoding="utf-8")
