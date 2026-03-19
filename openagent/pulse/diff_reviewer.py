"""Diff reviewer — show proposed changes, require approval before applying."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class DiffReviewer:
    """
    Shows proposed changes as diffs and requires user approval before applying.

    Pulse proposes changes → DiffReviewer shows the diff → user approves → changes written.
    """

    def __init__(self, file_ops):
        self._file_ops = file_ops
        self._pending: Dict[str, Tuple[str, str]] = {}  # path → (original, proposed)

    def propose_change(
        self, relative_path: str, new_content: str
    ) -> str:
        """
        Stage a proposed change without applying it.
        Returns the diff text for display.
        """
        try:
            original = self._file_ops.read_file(relative_path)
        except FileNotFoundError:
            original = ""

        self._pending[relative_path] = (original, new_content)
        diff = self._generate_diff(original, new_content, relative_path)
        return diff

    def get_pending_changes(self) -> List[Dict[str, str]]:
        """Return list of pending proposed changes."""
        changes = []
        for path, (original, proposed) in self._pending.items():
            changes.append({
                "path": path,
                "diff": self._generate_diff(original, proposed, path),
                "original_lines": len(original.splitlines()),
                "proposed_lines": len(proposed.splitlines()),
            })
        return changes

    def apply_change(self, relative_path: str) -> bool:
        """Apply a specific pending change. Returns True if applied."""
        if relative_path not in self._pending:
            return False
        _, proposed = self._pending.pop(relative_path)
        self._file_ops.write_file(relative_path, proposed)
        return True

    def apply_all(self) -> List[str]:
        """Apply all pending changes. Returns list of applied paths."""
        applied = []
        for path in list(self._pending.keys()):
            if self.apply_change(path):
                applied.append(path)
        return applied

    def discard_change(self, relative_path: str) -> bool:
        """Discard a specific pending change."""
        if relative_path in self._pending:
            del self._pending[relative_path]
            return True
        return False

    def discard_all(self) -> None:
        self._pending.clear()

    @staticmethod
    def _generate_diff(original: str, proposed: str, label: str = "") -> str:
        original_lines = original.splitlines(keepends=True)
        proposed_lines = proposed.splitlines(keepends=True)
        diff = difflib.unified_diff(
            original_lines,
            proposed_lines,
            fromfile=f"{label} (current)" if label else "current",
            tofile=f"{label} (proposed)" if label else "proposed",
            lineterm="",
        )
        return "".join(diff) or "(no changes)"
