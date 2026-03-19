"""openagent ingest — process policy and supporting documents."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()


@click.command()
@click.option("--config-dir", default=None, help="Path to config directory")
@click.option("--force", is_flag=True, help="Re-ingest all files even if unchanged")
def ingest_cmd(config_dir: str, force: bool):
    """Process policy and supporting documents into the vector store."""
    asyncio.run(_ingest(config_dir, force))


async def _ingest(config_dir_str: str, force: bool) -> None:
    from ..config.loader import load_full_config
    from ..ingestion.parser import parse_file
    from ..ingestion.chunker import chunk_text
    from ..ingestion.embedder import embed_chunks
    from ..ingestion.policy_store import PolicyStore
    from ..ingestion.registry import DocumentRegistry
    from ..config.version_manager import VersionManager
    from ..config.loader import load_scenarios, load_rules

    root = Path.cwd()
    cfg_dir = Path(config_dir_str) if config_dir_str else root / "config"

    if not cfg_dir.exists():
        console.print(f"[red]Config directory not found: {cfg_dir}[/red]")
        raise SystemExit(1)

    full_config = load_full_config(cfg_dir, root)
    agent_config = full_config["agent"]

    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    registry = DocumentRegistry(registry_path=str(root / "data" / "registry.json"))

    # Process policies and supporting_docs
    ingest_tasks = [
        (cfg_dir / "policies", "policies", agent_config.policies.embedding_model),
        (cfg_dir / "supporting_docs", "supporting_docs", agent_config.supporting_docs.embedding_model),
    ]

    total_changed = 0
    total_unchanged = 0
    total_chunks = 0

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        for source_dir, namespace, embed_model in ingest_tasks:
            if not source_dir.exists():
                continue

            files = registry.scan_directory(source_dir, namespace)
            if not files:
                continue

            for file_info in files:
                file_path = file_info["path"]
                rel_path = file_info["relative_path"]
                changed = force or file_info["changed"]
                old_chunk_ids = file_info["old_chunk_ids"]

                if not changed:
                    total_unchanged += 1
                    continue

                task = progress.add_task(f"Processing {file_path.name}...", total=None)

                try:
                    # Delete old chunks
                    if old_chunk_ids:
                        policy_store.delete_chunks(old_chunk_ids, namespace)

                    # Parse
                    text = parse_file(file_path)
                    if not text.strip():
                        progress.remove_task(task)
                        continue

                    # Chunk
                    chunks = chunk_text(
                        text,
                        chunk_size=500,
                        overlap=50,
                        source=rel_path,
                    )

                    # Embed
                    embedded = await embed_chunks(chunks, model=embed_model)

                    # Store
                    policy_store.upsert_chunks(embedded, namespace=namespace)

                    # Get new chunk IDs
                    new_chunk_ids = [
                        _make_chunk_id(c["source"], c["chunk_index"])
                        for c in chunks
                    ]

                    # Update registry
                    registry.update(
                        relative_path=rel_path,
                        file_hash=file_info["hash"],
                        chunk_ids=new_chunk_ids,
                        namespace=namespace,
                    )

                    total_changed += 1
                    total_chunks += len(chunks)
                    progress.remove_task(task)

                except Exception as exc:
                    progress.remove_task(task)
                    console.print(f"[red]Error processing {rel_path}: {exc}[/red]")

    # Validate scenarios and rules
    try:
        scenarios = load_scenarios(cfg_dir)
        rules = load_rules(cfg_dir)
        scenario_count = len(scenarios)
        rule_count = len(rules)
    except Exception as exc:
        console.print(f"[red]Config validation error: {exc}[/red]")
        raise SystemExit(1)

    # Clear policy store cache after ingestion
    policy_store.clear_cache()

    console.print(f"\n[green]✓[/green] Ingested [bold]{total_changed}[/bold] documents ([dim]{total_unchanged} unchanged[/dim]) → [bold]{total_chunks}[/bold] chunks")
    console.print(f"[green]✓[/green] Validated [bold]{scenario_count}[/bold] scenarios, [bold]{rule_count}[/bold] rule files. Ready.")


def _make_chunk_id(source: str, chunk_index: int) -> str:
    import hashlib
    raw = f"{source}::{chunk_index}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
