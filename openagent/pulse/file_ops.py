"""Generic file operations on config/ — used by Pulse agent.

All writes go to draft state (working directory), not live.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional


class FileOps:
    """
    Generic file operations on the config directory.
    Pulse uses these to read and modify agent configuration.

    Changes write to draft state only — the enterprise decides
    when to run 'openagent deploy' to go live.
    """

    def __init__(self, config_dir: Path):
        self._config_dir = config_dir

    def list_files(self, subdir: str = "") -> List[Dict[str, Any]]:
        """List files in config_dir (or a subdirectory)."""
        target = self._config_dir / subdir if subdir else self._config_dir
        if not target.exists():
            return []

        results = []
        for path in sorted(target.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                rel = str(path.relative_to(self._config_dir))
                results.append({
                    "path": rel,
                    "name": path.name,
                    "size_bytes": path.stat().st_size,
                    "extension": path.suffix,
                })
        return results

    def read_file(self, relative_path: str) -> str:
        """Read a file from config_dir. Returns content as string."""
        full_path = self._config_dir / relative_path
        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")
        # Security: prevent path traversal outside config_dir
        try:
            full_path.resolve().relative_to(self._config_dir.resolve())
        except ValueError:
            raise PermissionError(f"Access denied: {relative_path}")
        return full_path.read_text(encoding="utf-8")

    def write_file(self, relative_path: str, content: str) -> None:
        """Write content to a file in config_dir (draft state)."""
        full_path = self._config_dir / relative_path
        try:
            full_path.resolve().relative_to(self._config_dir.resolve())
        except ValueError:
            raise PermissionError(f"Access denied: {relative_path}")
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

    def edit_file(self, relative_path: str, old_text: str, new_text: str) -> str:
        """Replace old_text with new_text in a file. Returns new content."""
        content = self.read_file(relative_path)
        if old_text not in content:
            raise ValueError(
                f"Text not found in {relative_path}: {old_text[:100]!r}"
            )
        new_content = content.replace(old_text, new_text, 1)
        self.write_file(relative_path, new_content)
        return new_content

    def create_file(self, relative_path: str, content: str) -> None:
        """Create a new file. Raises if file already exists."""
        full_path = self._config_dir / relative_path
        if full_path.exists():
            raise FileExistsError(f"File already exists: {relative_path}")
        self.write_file(relative_path, content)

    def delete_file(self, relative_path: str) -> None:
        """Delete a file from config_dir."""
        full_path = self._config_dir / relative_path
        try:
            full_path.resolve().relative_to(self._config_dir.resolve())
        except ValueError:
            raise PermissionError(f"Access denied: {relative_path}")
        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")
        full_path.unlink()

    def diff_text(self, original: str, modified: str) -> str:
        """Generate a simple unified diff between two text strings."""
        import difflib
        original_lines = original.splitlines(keepends=True)
        modified_lines = modified.splitlines(keepends=True)
        diff = difflib.unified_diff(
            original_lines,
            modified_lines,
            lineterm="",
        )
        return "".join(diff)
