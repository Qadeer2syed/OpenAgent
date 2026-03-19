"""openagent rollback — revert to the previous live version."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--version", "target_version", default=None, type=int, help="Specific version to rollback to")
def rollback_cmd(config_dir: str, target_version: int):
    """Revert to the previous live version."""
    asyncio.run(_rollback(config_dir, target_version))


async def _rollback(config_dir_str: str, target_version: int) -> None:
    from ..config.version_manager import VersionManager

    root = Path.cwd()
    cfg_dir = Path(config_dir_str) if config_dir_str else root / "config"

    version_mgr = VersionManager(cfg_dir)
    current_live = version_mgr.get_live_version()

    if current_live is None:
        console.print("[yellow]No live version to roll back from.[/yellow]")
        return

    if current_live <= 1 and target_version is None:
        console.print(f"[yellow]Already at version v{current_live} — no previous version available.[/yellow]")
        return

    console.print(f"\nCurrent live version: [bold]v{current_live}[/bold]")

    if target_version:
        versions = version_mgr.list_versions()
        version_nums = [v["version"] for v in versions]
        if target_version not in version_nums:
            console.print(f"[red]Version v{target_version} not found. Available: {version_nums}[/red]")
            raise SystemExit(1)
        console.print(f"Rolling back to: [bold]v{target_version}[/bold]")
        # Restore specific version
        version_mgr._restore_version(target_version)
        import json
        from datetime import datetime
        ptr = {
            "version": target_version,
            "deployed_at": datetime.utcnow().isoformat() + "Z",
            "rolled_back_from": current_live,
        }
        version_mgr._live_pointer_path().write_text(json.dumps(ptr, indent=2))
        restored = target_version
    else:
        restored = version_mgr.rollback()

    if restored is None:
        console.print("[red]Rollback failed — previous version not found.[/red]")
        raise SystemExit(1)

    console.print(f"[green]✓[/green] Rolled back to [bold]v{restored}[/bold]")

    # Re-ingest to match restored document state
    console.print("[dim]Re-ingesting documents to match v{restored}...[/dim]")
    try:
        await _reingest_all(cfg_dir, root)
        console.print("[green]✓[/green] Documents re-ingested")
    except Exception as exc:
        console.print(f"[yellow]Re-ingestion warning: {exc}[/yellow]")
        console.print("  Run [bold]openagent ingest --force[/bold] to manually re-sync")


async def _reingest_all(cfg_dir: Path, root: Path) -> None:
    """Force re-ingest all documents after rollback."""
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

    for source_dir, namespace, embed_model in [
        (cfg_dir / "policies", "policies", agent_config.policies.embedding_model),
        (cfg_dir / "supporting_docs", "supporting_docs", agent_config.supporting_docs.embedding_model),
    ]:
        if not source_dir.exists():
            continue

        files = registry.scan_directory(source_dir, namespace)
        for file_info in files:
            file_path = file_info["path"]
            rel_path = file_info["relative_path"]

            old_ids = file_info["old_chunk_ids"]
            if old_ids:
                policy_store.delete_chunks(old_ids, namespace)

            try:
                text = parse_file(file_path)
                chunks = chunk_text(text, source=rel_path)
                embedded = await embed_chunks(chunks, model=embed_model)
                policy_store.upsert_chunks(embedded, namespace=namespace)

                new_ids = [f"{rel_path}::{c['chunk_index']}" for c in chunks]
                registry.update(rel_path, file_info["hash"], new_ids, namespace)
            except Exception:
                continue

    policy_store.clear_cache()
