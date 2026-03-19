"""Config API — read/write agent configuration files through the REST API.

Endpoints mount under /api/config/* and handle:
- agent.yaml  (GET/PUT)
- tools.yaml  (GET)
- scenarios/  (list, get, put)
- policies/   (list, get content)
- rules/      (list, get content)
- supporting_docs/ (list)
- deploy / rollback
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

config_router = APIRouter()


# ── Dependency ────────────────────────────────────────────────────────────────

def get_app_state(request: Request):
    return request.app.state


def _get_config_dir(state) -> Path:
    """Return the working (draft) config directory."""
    version_manager = getattr(state, "version_manager", None)
    if version_manager:
        return version_manager.config_dir
    return Path.cwd() / "config"


# ── Request / Response models ─────────────────────────────────────────────────

class AgentUpdateRequest(BaseModel):
    data: Dict[str, Any]


class ScenarioUpdateRequest(BaseModel):
    data: Dict[str, Any]


# ── Agent config ──────────────────────────────────────────────────────────────

@config_router.get("/agent")
async def get_agent_config(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Return agent.yaml as JSON."""
    cfg_dir = _get_config_dir(state)
    agent_yaml = cfg_dir / "agent.yaml"
    if not agent_yaml.exists():
        raise HTTPException(status_code=404, detail="agent.yaml not found")
    data = yaml.safe_load(agent_yaml.read_text(encoding="utf-8"))
    return data or {}


@config_router.put("/agent")
async def update_agent_config(
    body: AgentUpdateRequest,
    state=Depends(get_app_state),
) -> Dict[str, Any]:
    """Merge updates into agent.yaml and persist."""
    cfg_dir = _get_config_dir(state)
    agent_yaml = cfg_dir / "agent.yaml"

    existing: Dict[str, Any] = {}
    if agent_yaml.exists():
        existing = yaml.safe_load(agent_yaml.read_text(encoding="utf-8")) or {}

    _deep_merge(existing, body.data)
    with open(agent_yaml, "w", encoding="utf-8") as fh:
        yaml.safe_dump(existing, fh, allow_unicode=True, sort_keys=False)

    return existing


# ── Tools ─────────────────────────────────────────────────────────────────────

@config_router.get("/tools")
async def get_tools(state=Depends(get_app_state)) -> List[Dict[str, Any]]:
    """Return tools.yaml tools list as JSON."""
    cfg_dir = _get_config_dir(state)
    tools_yaml = cfg_dir / "tools.yaml"
    if not tools_yaml.exists():
        return []
    data = yaml.safe_load(tools_yaml.read_text(encoding="utf-8")) or {}
    return data.get("tools", [])


# ── Scenarios ─────────────────────────────────────────────────────────────────

@config_router.get("/scenarios")
async def list_scenarios(state=Depends(get_app_state)) -> List[Dict[str, Any]]:
    """List all scenario YAML files with summary info."""
    cfg_dir = _get_config_dir(state)
    scenarios_dir = cfg_dir / "scenarios"
    if not scenarios_dir.exists():
        return []

    results = []
    for yaml_file in sorted(scenarios_dir.glob("*.yaml")):
        try:
            data = yaml.safe_load(yaml_file.read_text(encoding="utf-8")) or {}
            steps = data.get("steps", [])
            results.append(
                {
                    "name": data.get("name", yaml_file.stem),
                    "filename": yaml_file.name,
                    "slug": yaml_file.stem,
                    "trigger": data.get("trigger", ""),
                    "description": data.get("description", ""),
                    "step_count": len(steps),
                }
            )
        except Exception:
            results.append(
                {
                    "name": yaml_file.stem,
                    "filename": yaml_file.name,
                    "slug": yaml_file.stem,
                    "trigger": "",
                    "description": "",
                    "step_count": 0,
                }
            )
    return results


@config_router.get("/scenarios/{slug}")
async def get_scenario(slug: str, state=Depends(get_app_state)) -> Dict[str, Any]:
    """Return a scenario YAML file parsed as JSON."""
    cfg_dir = _get_config_dir(state)
    scenarios_dir = cfg_dir / "scenarios"

    # Try exact filename match, then stem match
    yaml_path = scenarios_dir / f"{slug}.yaml"
    if not yaml_path.exists():
        # search by name field
        for f in sorted(scenarios_dir.glob("*.yaml")):
            data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            if data.get("name", "").lower().replace(" ", "-") == slug.lower():
                yaml_path = f
                break
        else:
            raise HTTPException(status_code=404, detail=f"Scenario '{slug}' not found")

    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    data["_slug"] = yaml_path.stem
    return data


@config_router.put("/scenarios/{slug}")
async def update_scenario(
    slug: str,
    body: ScenarioUpdateRequest,
    state=Depends(get_app_state),
) -> Dict[str, Any]:
    """Overwrite a scenario YAML file with updated data."""
    cfg_dir = _get_config_dir(state)
    scenarios_dir = cfg_dir / "scenarios"
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    yaml_path = scenarios_dir / f"{slug}.yaml"

    with open(yaml_path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(body.data, fh, allow_unicode=True, sort_keys=False)

    saved = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    saved["_slug"] = slug
    return saved


# ── Policies ──────────────────────────────────────────────────────────────────

@config_router.get("/policies")
async def list_policies(state=Depends(get_app_state)) -> List[Dict[str, Any]]:
    """List policy files with size and modification date."""
    cfg_dir = _get_config_dir(state)
    policies_dir = cfg_dir / "policies"
    if not policies_dir.exists():
        return []

    results = []
    for f in sorted(policies_dir.iterdir()):
        if f.is_file():
            stat = f.stat()
            results.append(
                {
                    "filename": f.name,
                    "size_kb": round(stat.st_size / 1024, 2),
                    "last_modified": datetime.utcfromtimestamp(stat.st_mtime).isoformat() + "Z",
                }
            )
    return results


@config_router.get("/policies/{filename}")
async def get_policy(filename: str, state=Depends(get_app_state)) -> Dict[str, Any]:
    """Return the raw text content of a policy file."""
    cfg_dir = _get_config_dir(state)
    policy_path = cfg_dir / "policies" / filename
    if not policy_path.exists():
        raise HTTPException(status_code=404, detail=f"Policy '{filename}' not found")
    return {"filename": filename, "content": policy_path.read_text(encoding="utf-8")}


@config_router.post("/policies/upload")
async def upload_policy(
    file: UploadFile = File(...),
    state=Depends(get_app_state),
) -> Dict[str, Any]:
    """Upload a policy document (PDF, MD, TXT)."""
    cfg_dir = _get_config_dir(state)
    allowed = {".pdf", ".md", ".txt", ".markdown"}
    suffix = Path(file.filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, f"File type {suffix} not allowed. Use: {', '.join(allowed)}")

    dest = cfg_dir / "policies" / file.filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    dest.write_bytes(content)
    return {"filename": file.filename, "size": len(content), "status": "uploaded"}


@config_router.delete("/policies/{filename}")
async def delete_policy(filename: str, state=Depends(get_app_state)) -> Dict[str, Any]:
    cfg_dir = _get_config_dir(state)
    target = cfg_dir / "policies" / filename
    if not target.exists():
        raise HTTPException(404, "File not found")
    target.unlink()
    return {"deleted": filename}


# ── Rules ─────────────────────────────────────────────────────────────────────

@config_router.get("/rules")
async def list_rules(state=Depends(get_app_state)) -> List[Dict[str, Any]]:
    """List rule JSON files."""
    cfg_dir = _get_config_dir(state)
    rules_dir = cfg_dir / "rules"
    if not rules_dir.exists():
        return []

    results = []
    for f in sorted(rules_dir.glob("*.json")):
        stat = f.stat()
        results.append(
            {
                "filename": f.name,
                "name": f.stem,
                "size_kb": round(stat.st_size / 1024, 2),
                "last_modified": datetime.utcfromtimestamp(stat.st_mtime).isoformat() + "Z",
            }
        )
    return results


@config_router.get("/rules/{name}")
async def get_rule(name: str, state=Depends(get_app_state)) -> Dict[str, Any]:
    """Return a rule JSON file's content."""
    cfg_dir = _get_config_dir(state)
    rules_dir = cfg_dir / "rules"

    rule_path = rules_dir / f"{name}.json"
    if not rule_path.exists():
        rule_path = rules_dir / name
    if not rule_path.exists():
        raise HTTPException(status_code=404, detail=f"Rule '{name}' not found")

    data = json.loads(rule_path.read_text(encoding="utf-8"))
    return data


# ── Supporting docs ───────────────────────────────────────────────────────────

@config_router.get("/supporting-docs")
async def list_supporting_docs(state=Depends(get_app_state)) -> List[Dict[str, Any]]:
    """List supporting document files."""
    cfg_dir = _get_config_dir(state)
    docs_dir = cfg_dir / "supporting_docs"
    if not docs_dir.exists():
        return []

    results = []
    for f in sorted(docs_dir.iterdir()):
        if f.is_file():
            stat = f.stat()
            results.append(
                {
                    "filename": f.name,
                    "size_kb": round(stat.st_size / 1024, 2),
                    "last_modified": datetime.utcfromtimestamp(stat.st_mtime).isoformat() + "Z",
                    "extension": f.suffix.lstrip(".").lower(),
                }
            )
    return results


@config_router.post("/supporting-docs/upload")
async def upload_supporting_doc(
    file: UploadFile = File(...),
    state=Depends(get_app_state),
) -> Dict[str, Any]:
    """Upload a supporting document (PDF, CSV, PNG, MD, TXT)."""
    cfg_dir = _get_config_dir(state)
    allowed = {".pdf", ".csv", ".png", ".jpg", ".md", ".txt"}
    suffix = Path(file.filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, f"File type {suffix} not allowed.")

    dest = cfg_dir / "supporting_docs" / file.filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    dest.write_bytes(content)
    return {"filename": file.filename, "size": len(content), "status": "uploaded"}


@config_router.delete("/supporting-docs/{filename}")
async def delete_supporting_doc(filename: str, state=Depends(get_app_state)) -> Dict[str, Any]:
    cfg_dir = _get_config_dir(state)
    target = cfg_dir / "supporting_docs" / filename
    if not target.exists():
        raise HTTPException(404, "File not found")
    target.unlink()
    return {"deleted": filename}


# ── Deploy / Rollback ─────────────────────────────────────────────────────────

@config_router.post("/deploy", tags=["deploy"])
async def deploy(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Snapshot current draft and promote to live version."""
    version_manager = getattr(state, "version_manager", None)
    if not version_manager:
        raise HTTPException(status_code=503, detail="Version manager not available")

    try:
        new_version = version_manager.deploy(label="dashboard deploy")
        state.live_version = new_version
        return {
            "status": "deployed",
            "version": new_version,
            "deployed_at": datetime.utcnow().isoformat() + "Z",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@config_router.post("/rollback", tags=["deploy"])
async def rollback(state=Depends(get_app_state)) -> Dict[str, Any]:
    """Rollback to the previous live version."""
    version_manager = getattr(state, "version_manager", None)
    if not version_manager:
        raise HTTPException(status_code=503, detail="Version manager not available")

    prev = version_manager.rollback()
    if prev is None:
        raise HTTPException(status_code=400, detail="No previous version to roll back to")

    state.live_version = prev
    return {
        "status": "rolled_back",
        "version": prev,
        "rolled_back_at": datetime.utcnow().isoformat() + "Z",
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _deep_merge(base: dict, updates: dict) -> None:
    for key, value in updates.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
