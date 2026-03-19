"""openagent serve — start the agent server."""

from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console

console = Console()


@click.command()
@click.option("--port", default=8080, help="Port to listen on")
@click.option("--host", default="0.0.0.0", help="Host to bind to")
@click.option("--mode", default="both", type=click.Choice(["voice", "chat", "both"]), help="Channel mode")
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--reload", is_flag=True, help="Enable auto-reload on file changes (dev mode)")
@click.option("--log-level", default="info", type=click.Choice(["debug", "info", "warning", "error"]), help="Log level")
def serve_cmd(port: int, host: str, mode: str, config_dir: str, reload: bool, log_level: str):
    """Start the agent server."""
    import logging
    import uvicorn
    from ..server.app import create_app

    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )

    root = Path.cwd()
    cfg_dir = Path(config_dir) if config_dir else root / "config"

    try:
        from ..config.loader import load_agent_config
        agent_cfg = load_agent_config(cfg_dir, root)
        agent_name = agent_cfg.name
    except Exception:
        agent_name = "Agent"

    console.print(f"\n[bold green]OpenAgent[/bold green] — Starting [bold]{agent_name}[/bold]")
    console.print(f"  Mode:    {mode}")
    if mode in ("voice", "both"):
        console.print(f"  Voice:   ws://{host}:{port}/ws/voice")
    if mode in ("chat", "both"):
        console.print(f"  Chat:    http://{host}:{port}/api/chat/message")
    console.print(f"  Health:  http://{host}:{port}/api/health")
    console.print(f"  Metrics: http://{host}:{port}/api/metrics\n")

    app = create_app(config_dir=cfg_dir, project_root=root, mode=mode)

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )
