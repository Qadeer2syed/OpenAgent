"""Insights API — /api/insights/* FastAPI router."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

insights_router = APIRouter()
logger = logging.getLogger(__name__)


class ApplyRequest(BaseModel):
    cluster_id: str


class RunRequest(BaseModel):
    kpi: Optional[str] = None


def _get_store(request: Request):
    from ..insights.store import InsightsStore
    root = _get_root(request)
    return InsightsStore(data_dir=str(root / "data" / "insights"))


def _get_root(request: Request) -> Path:
    vm = getattr(request.app.state, "version_manager", None)
    if vm:
        return vm.config_dir.parent
    return Path.cwd()


# ── GET /api/insights/recommendations ────────────────────────────────────────

@insights_router.get("/recommendations")
async def get_recommendations(request: Request) -> List[Dict[str, Any]]:
    """Return all recommendations sorted by projected KPI impact descending."""
    store = _get_store(request)
    recs = store.load_recommendations()
    recs.sort(key=lambda r: abs(r.get("projected_impact", {}).get("delta", 0)), reverse=True)
    return recs


# ── GET /api/insights/status ──────────────────────────────────────────────────

@insights_router.get("/status")
async def get_status(request: Request) -> Dict[str, Any]:
    """Return watcher state + cached KPI baselines, reshaped into InsightsStatus."""
    store = _get_store(request)
    raw = store.load_watcher_state()

    # Read target_kpi from agent config if missing from state
    target_kpi = raw.get("target_kpi") or _get_agent_config_kpi(request)

    return {
        "watcher": {
            "status": raw.get("status", "idle"),
            "enabled": raw.get("enabled", True),
            "last_run_at": raw.get("last_run_at"),
            "next_run_at": raw.get("next_run_at"),
            "last_error": raw.get("last_error"),
        },
        "target_kpi": target_kpi,
        "kpi_baselines": raw.get("kpi_baselines", {
            "deflection_rate": None,
            "resolution_rate": None,
            "escalation_rate": None,
            "csat": None,
        }),
        "baselines_computed_at": raw.get("baselines_computed_at"),
    }


# ── POST /api/insights/apply ──────────────────────────────────────────────────

@insights_router.post("/apply")
async def apply_recommendation(body: ApplyRequest, request: Request) -> Dict[str, Any]:
    """Stage a recommendation: write draft to config/, set status=staged."""
    store = _get_store(request)
    recs = store.load_recommendations()

    rec = next((r for r in recs if r["cluster_id"] == body.cluster_id), None)
    if rec is None:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    if rec.get("type") == "model_failure":
        raise HTTPException(status_code=409, detail="model_failure recommendations are not actionable")
    if rec.get("status") != "generated":
        raise HTTPException(status_code=409, detail="Recommendation already staged or applied")

    # Write draft content to config/
    root = _get_root(request)
    file_path = root / rec["file_path"]
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(rec["draft"]["content"], encoding="utf-8")

    # Update status
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    store.update_recommendation(body.cluster_id, {"status": "staged", "staged_at": now})

    return next(r for r in store.load_recommendations() if r["cluster_id"] == body.cluster_id)


# ── POST /api/insights/run ────────────────────────────────────────────────────

@insights_router.post("/run", status_code=202)
async def run_pipeline(body: RunRequest, request: Request) -> Dict[str, str]:
    """Trigger a one-off pipeline run. 409 if already running."""
    if getattr(request.app.state, "_pipeline_running", False):
        raise HTTPException(status_code=409, detail="Pipeline already running")

    request.app.state._pipeline_running = True

    async def _run():
        try:
            pipeline = _make_pipeline(request, body.kpi)
            await pipeline.run(target_kpi=body.kpi)
        except Exception as exc:
            logger.error("On-demand pipeline run failed: %s", exc)
        finally:
            request.app.state._pipeline_running = False

    asyncio.create_task(_run())
    return {"status": "accepted"}


def _make_pipeline(request: Request, target_kpi: Optional[str] = None):
    from ..insights.pipeline import InsightsPipeline
    from ..insights.store import InsightsStore

    root = _get_root(request)
    agent_config = getattr(request.app.state, "agent_config", None)
    insights_cfg = getattr(agent_config, "insights", None)
    store = InsightsStore(data_dir=str(root / "data" / "insights"))

    return InsightsPipeline(
        llm_provider=request.app.state.llm_provider,
        store=store,
        calls_dir=str(root / "data" / "calls"),
        config_dir=str(root / "config"),
        target_kpi=target_kpi or (insights_cfg.target_kpi if insights_cfg else "deflection_rate"),
        min_cluster_size=insights_cfg.min_cluster_size if insights_cfg else 5,
        num_clusters=insights_cfg.num_clusters if insights_cfg else 20,
        window_days=insights_cfg.window_days if insights_cfg else 7,
    )


def _get_agent_config_kpi(request: Request) -> str:
    agent_config = getattr(request.app.state, "agent_config", None)
    insights_cfg = getattr(agent_config, "insights", None)
    return getattr(insights_cfg, "target_kpi", "deflection_rate")
