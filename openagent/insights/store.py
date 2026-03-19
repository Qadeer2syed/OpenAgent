"""InsightsStore — reads/writes all insights data files."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_SUPPRESSED_STATUSES = {"staged", "deployed", "measuring", "validated", "underperformed", "model_failure"}


class InsightsStore:
    def __init__(self, data_dir: str = "data/insights"):
        self._dir = Path(data_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._recs_path = self._dir / "recommendations.json"
        self._state_path = self._dir / "watcher_state.json"
        self._fp_cache_path = self._dir / "fingerprint_cache.json"
        self._desc_cache_path = self._dir / "desc_embedding_cache.json"
        # In-memory fingerprint cache (flushed to disk explicitly)
        self._fp_cache: Dict[str, Any] = self._load_json(self._fp_cache_path, default={})

    # ── recommendations.json ─────────────────────────────────────────────────

    def load_recommendations(self) -> List[Dict[str, Any]]:
        return self._load_json(self._recs_path, default=[])

    def save_recommendations(self, recs: List[Dict[str, Any]]) -> None:
        self._recs_path.write_text(json.dumps(recs, indent=2), encoding="utf-8")

    def update_recommendation(self, cluster_id: str, updates: Dict[str, Any]) -> None:
        recs = self.load_recommendations()
        for rec in recs:
            if rec["cluster_id"] == cluster_id:
                rec.update(updates)
                self.save_recommendations(recs)
                return
        raise KeyError(f"Recommendation {cluster_id!r} not found")

    # ── watcher_state.json ───────────────────────────────────────────────────

    def load_watcher_state(self) -> Dict[str, Any]:
        if not self._state_path.exists():
            return {
                "status": "idle",
                "enabled": True,
                "target_kpi": "deflection_rate",
                "last_run_at": None,
                "next_run_at": None,
                "last_error": None,
                "kpi_baselines": {
                    "deflection_rate": None,
                    "resolution_rate": None,
                    "escalation_rate": None,
                    "csat": None,
                },
                "baselines_computed_at": None,
            }
        return self._load_json(self._state_path, default={})

    def save_watcher_state(self, state: Dict[str, Any]) -> None:
        self._state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    # ── fingerprint cache ────────────────────────────────────────────────────

    def get_fingerprint(self, call_id: str) -> Optional[Dict[str, Any]]:
        return self._fp_cache.get(call_id)

    def set_fingerprint(self, call_id: str, fingerprint: Dict[str, Any]) -> None:
        self._fp_cache[call_id] = fingerprint

    def flush_fingerprint_cache(self) -> None:
        self._fp_cache_path.write_text(json.dumps(self._fp_cache), encoding="utf-8")

    # ── desc embedding cache ─────────────────────────────────────────────────

    def get_desc_embedding(self, cluster_id: str) -> Optional[List[float]]:
        cache = self._load_json(self._desc_cache_path, default={})
        return cache.get(cluster_id)

    def set_desc_embedding(self, cluster_id: str, embedding: List[float]) -> None:
        cache = self._load_json(self._desc_cache_path, default={})
        cache[cluster_id] = embedding
        self._desc_cache_path.write_text(json.dumps(cache), encoding="utf-8")

    # ── deduplication ────────────────────────────────────────────────────────

    def deduplicate(
        self,
        new_recs: List[Dict[str, Any]],
        existing_recs: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Remove new_recs that duplicate an existing recommendation.
        Suppressed if:
        - Same cluster_id exists with a suppressed status (or model_failure in any status)
        - Cosine similarity >= 0.85 on problem_description embeddings (if embeddings available)
        """
        suppressed_ids = {
            r["cluster_id"]
            for r in existing_recs
            if r.get("status") in _SUPPRESSED_STATUSES or r.get("type") == "model_failure"
        }
        result = []
        for rec in new_recs:
            if rec["cluster_id"] in suppressed_ids:
                continue
            if self._is_duplicate_by_description(rec, existing_recs):
                continue
            result.append(rec)
        return result

    def _is_duplicate_by_description(
        self,
        rec: Dict[str, Any],
        existing_recs: List[Dict[str, Any]],
    ) -> bool:
        """Check cosine similarity >= 0.85 against existing non-generated recs."""
        import numpy as np

        rec_emb = self.get_desc_embedding(rec["cluster_id"])
        if rec_emb is None:
            return False

        for existing in existing_recs:
            if existing.get("status") not in _SUPPRESSED_STATUSES:
                continue
            ex_emb = self.get_desc_embedding(existing["cluster_id"])
            if ex_emb is None:
                continue
            similarity = _cosine_similarity(np.array(rec_emb), np.array(ex_emb))
            if similarity >= 0.85:
                return True
        return False

    # ── historical calibration ────────────────────────────────────────────────

    def get_historical_calibration(self) -> Optional[float]:
        """
        Compute mean(actual_delta / projected_delta) across validated/underperformed recs.
        Returns None if fewer than 3 records have data.
        """
        recs = self.load_recommendations()
        ratios = []
        for rec in recs:
            if rec.get("status") not in ("validated", "underperformed"):
                continue
            actual = rec.get("actual_delta")
            projected = rec.get("projected_impact", {}).get("delta")
            if actual is not None and projected and projected != 0:
                ratios.append(actual / projected)
        if len(ratios) < 3:
            return None
        return sum(ratios) / len(ratios)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to read %s: %s", path, exc)
            return default


def _cosine_similarity(a, b) -> float:
    import numpy as np
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))
