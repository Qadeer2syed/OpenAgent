"""Draft → Deploy → Rollback version management.

Working directory = draft state.
config/.versions/vN/ = snapshots.
config/.versions/live → symlink or pointer to current live version.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional


_VERSIONS_DIR_NAME = ".versions"
_LIVE_POINTER_NAME = "live.json"
_VERSION_META_NAME = "version.json"

# Directories to snapshot (relative to config_dir)
_SNAPSHOT_DIRS = ["policies", "supporting_docs", "scenarios", "rules"]
_SNAPSHOT_FILES = ["agent.yaml", "tools.yaml"]


class VersionManager:
    def __init__(self, config_dir: Path):
        self.config_dir = config_dir
        self.versions_dir = config_dir / _VERSIONS_DIR_NAME
        self.versions_dir.mkdir(parents=True, exist_ok=True)

    def _live_pointer_path(self) -> Path:
        return self.versions_dir / _LIVE_POINTER_NAME

    def get_live_version(self) -> Optional[int]:
        ptr = self._live_pointer_path()
        if not ptr.exists():
            return None
        data = json.loads(ptr.read_text())
        return data.get("version")

    def _version_dir(self, version: int) -> Path:
        return self.versions_dir / f"v{version}"

    def _next_version(self) -> int:
        live = self.get_live_version()
        return (live or 0) + 1

    def snapshot(self, label: str = "") -> int:
        """Snapshot the current working directory as a new draft version. Returns version number."""
        version = self._next_version()
        v_dir = self._version_dir(version)
        v_dir.mkdir(parents=True, exist_ok=True)

        # Copy snapshot dirs
        for dirname in _SNAPSHOT_DIRS:
            src = self.config_dir / dirname
            dst = v_dir / dirname
            if src.exists():
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                dst.mkdir(parents=True, exist_ok=True)

        # Copy snapshot files
        for filename in _SNAPSHOT_FILES:
            src = self.config_dir / filename
            dst = v_dir / filename
            if src.exists():
                shutil.copy2(src, dst)

        # Write version metadata
        meta = {
            "version": version,
            "created_at": datetime.utcnow().isoformat() + "Z",
            "label": label,
        }
        (v_dir / _VERSION_META_NAME).write_text(json.dumps(meta, indent=2))
        return version

    def deploy(self, label: str = "") -> int:
        """Snapshot current draft and promote it to live. Returns new live version."""
        version = self.snapshot(label=label)
        ptr = {
            "version": version,
            "deployed_at": datetime.utcnow().isoformat() + "Z",
        }
        self._live_pointer_path().write_text(json.dumps(ptr, indent=2))
        return version

    def rollback(self) -> Optional[int]:
        """Revert live pointer to the previous version. Returns restored version number, or None."""
        live = self.get_live_version()
        if live is None or live <= 1:
            return None
        prev = live - 1
        v_dir = self._version_dir(prev)
        if not v_dir.exists():
            return None

        # Restore the snapshot files into the working directory
        self._restore_version(prev)

        ptr = {
            "version": prev,
            "deployed_at": datetime.utcnow().isoformat() + "Z",
            "rolled_back_from": live,
        }
        self._live_pointer_path().write_text(json.dumps(ptr, indent=2))
        return prev

    def _restore_version(self, version: int) -> None:
        v_dir = self._version_dir(version)

        for dirname in _SNAPSHOT_DIRS:
            src = v_dir / dirname
            dst = self.config_dir / dirname
            if dst.exists():
                shutil.rmtree(dst)
            if src.exists():
                shutil.copytree(src, dst)
            else:
                dst.mkdir(parents=True, exist_ok=True)

        for filename in _SNAPSHOT_FILES:
            src = v_dir / filename
            dst = self.config_dir / filename
            if src.exists():
                shutil.copy2(src, dst)

    def get_live_config_dir(self) -> Path:
        """Return the path to the live snapshot directory. Falls back to working dir."""
        live = self.get_live_version()
        if live is None:
            return self.config_dir
        v_dir = self._version_dir(live)
        if v_dir.exists():
            return v_dir
        return self.config_dir

    def list_versions(self) -> list:
        versions = []
        for v_dir in sorted(self.versions_dir.glob("v*")):
            meta_path = v_dir / _VERSION_META_NAME
            if meta_path.exists():
                versions.append(json.loads(meta_path.read_text()))
        return versions

    def diff_summary(self) -> dict:
        """Compare working directory against live snapshot. Returns changed files."""
        live = self.get_live_version()
        if live is None:
            return {"status": "no_live_version", "changes": []}

        live_dir = self._version_dir(live)
        changes = []

        for dirname in _SNAPSHOT_DIRS:
            work = self.config_dir / dirname
            snap = live_dir / dirname
            changes.extend(self._diff_dir(work, snap, dirname))

        for filename in _SNAPSHOT_FILES:
            work = self.config_dir / filename
            snap = live_dir / filename
            if work.exists() and snap.exists():
                if work.read_bytes() != snap.read_bytes():
                    changes.append({"file": filename, "status": "modified"})
            elif work.exists():
                changes.append({"file": filename, "status": "added"})
            elif snap.exists():
                changes.append({"file": filename, "status": "deleted"})

        return {"live_version": live, "changes": changes}

    def _diff_dir(self, work_dir: Path, snap_dir: Path, prefix: str) -> list:
        changes = []
        work_files = set()
        if work_dir.exists():
            for f in work_dir.rglob("*"):
                if f.is_file():
                    rel = f.relative_to(work_dir)
                    work_files.add(rel)

        snap_files = set()
        if snap_dir.exists():
            for f in snap_dir.rglob("*"):
                if f.is_file():
                    rel = f.relative_to(snap_dir)
                    snap_files.add(rel)

        for rel in work_files:
            path_label = f"{prefix}/{rel}"
            if rel in snap_files:
                w = (work_dir / rel).read_bytes()
                s = (snap_dir / rel).read_bytes()
                if w != s:
                    changes.append({"file": path_label, "status": "modified"})
            else:
                changes.append({"file": path_label, "status": "added"})

        for rel in snap_files - work_files:
            changes.append({"file": f"{prefix}/{rel}", "status": "deleted"})

        return changes
