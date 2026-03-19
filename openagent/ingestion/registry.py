"""Document registry — tracks file hashes, chunk IDs, and versions.

registry.json lives at data/registry.json.
On ingest: only re-embeds files whose hash changed.
Old chunks deleted by chunk_id before reinsertion.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


_DEFAULT_REGISTRY_PATH = "data/registry.json"


class DocumentRegistry:
    def __init__(self, registry_path: str = _DEFAULT_REGISTRY_PATH):
        self._path = Path(registry_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._data: Dict[str, dict] = self._load()

    def _load(self) -> Dict[str, dict]:
        if self._path.exists():
            try:
                return json.loads(self._path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def _save(self) -> None:
        self._path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    def file_hash(self, path: Path) -> str:
        """Compute SHA-256 of a file."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(65536), b""):
                h.update(block)
        return h.hexdigest()

    def get_entry(self, relative_path: str) -> Optional[dict]:
        """Get registry entry for a relative file path (e.g. 'policies/refund.pdf')."""
        return self._data.get(relative_path)

    def is_changed(self, relative_path: str, current_hash: str) -> bool:
        """Return True if the file is new or its hash differs from the registry."""
        entry = self.get_entry(relative_path)
        if entry is None:
            return True
        return entry.get("file_hash") != current_hash

    def update(
        self,
        relative_path: str,
        file_hash: str,
        chunk_ids: List[str],
        namespace: str,
        version: Optional[str] = None,
    ) -> None:
        """Update registry after successful ingestion."""
        self._data[relative_path] = {
            "file_hash": file_hash,
            "last_ingested": datetime.utcnow().isoformat() + "Z",
            "chunk_ids": chunk_ids,
            "namespace": namespace,
            "version": version or "draft",
        }
        self._save()

    def get_chunk_ids(self, relative_path: str) -> List[str]:
        """Return chunk IDs for a previously-ingested file."""
        entry = self.get_entry(relative_path)
        if entry is None:
            return []
        return entry.get("chunk_ids", [])

    def remove(self, relative_path: str) -> None:
        """Remove a file from the registry (called when a file is deleted)."""
        if relative_path in self._data:
            del self._data[relative_path]
            self._save()

    def all_entries(self) -> Dict[str, dict]:
        return dict(self._data)

    def scan_directory(
        self,
        directory: Path,
        namespace: str,
        extensions: tuple = (".pdf", ".md", ".txt", ".csv"),
    ) -> List[dict]:
        """
        Scan a directory for files and return change analysis.

        Returns list of dicts:
          {
            "path": Path,
            "relative_path": str,
            "hash": str,
            "changed": bool,
            "old_chunk_ids": List[str],
            "namespace": str,
          }
        """
        results = []
        if not directory.exists():
            return results

        for file_path in sorted(directory.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in extensions:
                continue

            rel = str(file_path.relative_to(directory.parent))
            current_hash = self.file_hash(file_path)
            changed = self.is_changed(rel, current_hash)
            old_ids = self.get_chunk_ids(rel) if not changed else []

            results.append({
                "path": file_path,
                "relative_path": rel,
                "hash": current_hash,
                "changed": changed,
                "old_chunk_ids": self.get_chunk_ids(rel),
                "namespace": namespace,
            })

        return results
