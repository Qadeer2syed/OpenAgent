"""InsightsPipeline — orchestrates all 10 steps."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .store import InsightsStore
from .fingerprinter import Fingerprinter
from .analyzer import Analyzer
from .classifier import Classifier
from .recommender import Recommender
from .impact_projector import project
from .tracker import RecommendationTracker, _compute_kpi_rate

logger = logging.getLogger(__name__)

_FRICTION_FILTERS = {
    "deflection_rate": lambda c: c.get("escalated") or (c.get("score") or 1.0) < 0.75,
    "resolution_rate": lambda c: (c.get("score") or 1.0) < 0.75,
    "escalation_rate": lambda c: c.get("escalated"),
    "csat": lambda c: (c.get("llm_judge_score") is None) or (c.get("llm_judge_score") or 1.0) < 0.75,
}


class InsightsPipeline:
    def __init__(
        self,
        llm_provider: Any,
        store: InsightsStore,
        calls_dir: str = "data/calls",
        config_dir: str = "config",
        target_kpi: str = "deflection_rate",
        min_cluster_size: int = 5,
        num_clusters: int = 20,
        window_days: int = 7,
    ):
        self._llm = llm_provider
        self._store = store
        self._calls_dir = Path(calls_dir)
        self._config_dir = Path(config_dir)
        self._target_kpi = target_kpi
        self._min_cluster_size = min_cluster_size
        self._num_clusters = num_clusters
        self._window_days = window_days

    async def run(self, target_kpi: Optional[str] = None) -> str:
        """Run all 10 pipeline steps. Returns run_id."""
        target_kpi = target_kpi or self._target_kpi
        run_id = _make_run_id()
        logger.info("Starting insights pipeline run %s (kpi=%s)", run_id, target_kpi)

        # STEP 1: COLLECT
        all_calls, friction_calls, baseline_kpi_rate = self._collect(target_kpi)
        logger.info("Collected %d friction calls / %d total (baseline %s=%.2f)",
                    len(friction_calls), len(all_calls), target_kpi, baseline_kpi_rate)

        if not friction_calls:
            logger.info("No friction calls found; skipping pipeline.")
            await self._publish_baselines(target_kpi, baseline_kpi_rate, all_calls)
            return run_id

        # STEP 2: FINGERPRINT
        fingerprinter = Fingerprinter(store=self._store, llm_provider=self._llm)
        fingerprints = await fingerprinter.fingerprint_calls(friction_calls)

        # STEP 3: CLUSTER
        clusters = await self._cluster(friction_calls, fingerprints)
        logger.info("Formed %d clusters (min_size=%d)", len(clusters), self._min_cluster_size)

        # STEPS 4–7: ANALYZE → CLASSIFY → RECOMMEND → PROJECT
        analyzer = Analyzer(llm_provider=self._llm)
        classifier = Classifier(llm_provider=self._llm)
        recommender = Recommender(llm_provider=self._llm, config_root=self._config_dir.parent)
        current_config = self._load_config()

        recommendations = []
        for cluster_id, cluster_calls in clusters.items():
            cluster_label = _derive_label(cluster_calls, fingerprints)
            try:
                insight = await analyzer.analyze_cluster(
                    cluster_label=cluster_label,
                    sampled_calls=cluster_calls,
                    current_config=current_config,
                    target_kpi=target_kpi,
                )
                classification = await classifier.classify(insight, current_config)
                draft_info = await recommender.draft(insight, classification, current_config)
                impact = project(
                    cluster_size=len(cluster_calls),
                    total_friction_calls=len(friction_calls),
                    baseline_kpi_rate=baseline_kpi_rate,
                    classification_type=classification["type"],
                    target_kpi=target_kpi,
                    historical_calibration=self._store.get_historical_calibration(),
                )
            except Exception as exc:
                logger.error("Error processing cluster %s: %s", cluster_id, exc)
                continue

            rec = _build_recommendation(
                cluster_id=cluster_id,
                run_id=run_id,
                target_kpi=target_kpi,
                cluster_label=cluster_label,
                cluster_calls=cluster_calls,
                insight=insight,
                classification=classification,
                draft_info=draft_info,
                impact=impact,
            )
            recommendations.append(rec)

        # STEP 8: RANK
        recommendations.sort(key=lambda r: abs(r["projected_impact"]["delta"]), reverse=True)

        # Deduplicate against prior runs
        existing = self._store.load_recommendations()
        recommendations = self._store.deduplicate(recommendations, existing)

        # STEP 9: TRACK
        tracker = RecommendationTracker(store=self._store)
        tracker.check_measuring_recommendations(all_calls, existing, target_kpi)

        # STEP 10: PUBLISH
        final_recs = self._store.load_recommendations()
        # Keep: non-generated (staged/deployed, all KPIs) + generated from OTHER KPIs + new generated for this KPI
        non_generated = [r for r in final_recs if r.get("status") != "generated"]
        other_kpi_generated = [
            r for r in final_recs
            if r.get("status") == "generated" and r.get("target_kpi") != target_kpi
        ]
        merged = non_generated + other_kpi_generated + recommendations
        self._store.save_recommendations(merged)

        await self._publish_baselines(target_kpi, baseline_kpi_rate, all_calls)
        logger.info("Pipeline complete: %d new recommendations", len(recommendations))
        return run_id

    def _collect(self, target_kpi: str) -> Tuple[List, List, float]:
        """Load calls from window; split into all_calls and friction_calls."""
        all_calls = self._load_calls_in_window()
        scored = [c for c in all_calls if not c.get("score_pending")]
        friction_filter = _FRICTION_FILTERS.get(target_kpi, _FRICTION_FILTERS["deflection_rate"])
        friction_calls = [c for c in scored if friction_filter(c)]

        pending_count = len(all_calls) - len(scored)
        if all_calls and pending_count / len(all_calls) > 0.20:
            logger.warning(
                "%.0f%% of window calls have score_pending=True — results may be skewed",
                100 * pending_count / len(all_calls),
            )

        baseline = _compute_kpi_rate(scored, target_kpi)
        return all_calls, friction_calls, baseline

    def _load_calls_in_window(self) -> List[Dict[str, Any]]:
        if not self._calls_dir.exists():
            return []
        cutoff = datetime.now(timezone.utc) - timedelta(days=self._window_days)
        calls = []
        for f in self._calls_dir.glob("*.json"):
            try:
                call = json.loads(f.read_text(encoding="utf-8"))
                started = call.get("started_at", "")
                if started:
                    dt = datetime.fromisoformat(started.replace("Z", "+00:00"))
                    if dt >= cutoff:
                        calls.append(call)
            except Exception:
                pass
        return calls

    async def _cluster(
        self,
        calls: List[Dict[str, Any]],
        fingerprints: Dict[str, Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        """K-means cluster calls by their fingerprint embeddings."""
        from sklearn.cluster import KMeans
        import numpy as np

        fp_calls = [(c, fingerprints[c["id"]]) for c in calls if c["id"] in fingerprints]
        if not fp_calls:
            return {}

        # Embed fingerprint texts
        texts = [fp["text"] for _, fp in fp_calls]
        embeddings = await self._embed_texts(texts)
        X = np.array(embeddings)

        n = len(fp_calls)
        k = max(3, min(self._num_clusters, int(math.sqrt(n))))

        loop = asyncio.get_event_loop()
        km = await loop.run_in_executor(
            None, lambda: KMeans(n_clusters=k, random_state=42, n_init=10).fit(X)
        )
        labels = km.labels_

        clusters: Dict[str, List] = {}
        for i, (call, _) in enumerate(fp_calls):
            cluster_id = f"cluster-{labels[i]:03d}"
            clusters.setdefault(cluster_id, []).append(call)

        # Filter small clusters
        return {
            cid: calls
            for cid, calls in clusters.items()
            if len(calls) >= self._min_cluster_size
        }

    async def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of texts using the LLM provider's embed method."""
        if hasattr(self._llm, "embed"):
            return await self._llm.embed(texts)
        # Fallback: random vectors (for testing without real embeddings)
        import numpy as np
        return [list(np.random.randn(512)) for _ in texts]

    def _load_config(self) -> Dict[str, Any]:
        """Load current policy, scenario, and rule file contents."""
        config: Dict[str, Any] = {"policies": {}, "scenarios": {}, "rules": {}}
        for key, subdir, glob in [
            ("policies", "policies", "*.md"),
            ("scenarios", "scenarios", "*.yaml"),
            ("rules", "rules", "*.json"),
        ]:
            path = self._config_dir / subdir
            if path.exists():
                for f in path.glob(glob):
                    try:
                        config[key][f.name] = f.read_text(encoding="utf-8")
                    except Exception:
                        pass
        return config

    async def _publish_baselines(
        self, target_kpi: str, baseline_kpi_rate: float, all_calls: List
    ) -> None:
        """Write kpi_baselines to watcher_state.json."""
        state = self._store.load_watcher_state()
        baselines = state.get("kpi_baselines", {})
        baselines[target_kpi] = baseline_kpi_rate
        state["kpi_baselines"] = baselines
        state["baselines_computed_at"] = _utcnow_iso()
        state["target_kpi"] = target_kpi
        self._store.save_watcher_state(state)


def _build_recommendation(
    cluster_id, run_id, target_kpi, cluster_label,
    cluster_calls, insight, classification, draft_info, impact
) -> Dict[str, Any]:
    return {
        "cluster_id": cluster_id,
        "run_id": run_id,
        "type": classification["type"],
        "target_kpi": target_kpi,
        "cluster_label": cluster_label,
        "problem_description": insight.get("problem_description", ""),
        "what_went_wrong": insight.get("what_went_wrong", ""),
        "missing_element": insight.get("missing_element", ""),
        "cluster_size": len(cluster_calls),
        "friction_share": impact.get("friction_share", 0),
        "example_call_ids": [c["id"] for c in cluster_calls[:3]],
        "action": draft_info.get("action"),
        "file_path": draft_info.get("file_path"),
        "draft": draft_info.get("draft"),
        "projected_impact": impact,
        "status": "generated",
        "generated_at": _utcnow_iso(),
        "staged_at": None,
        "deployed_at": None,
        "baseline_kpi_rate": None,
        "actual_delta": None,
        "accuracy": None,
    }


def _derive_label(cluster_calls: List, fingerprints: Dict) -> str:
    from collections import Counter
    points = []
    for call in cluster_calls:
        fp = fingerprints.get(call["id"], {})
        fp_text = fp.get("friction_point", "")
        if fp_text:
            points.append(fp_text)
    if not points:
        return "Unknown friction pattern"
    most_common = [text for text, _ in Counter(points).most_common(3)]
    combined = " / ".join(most_common)
    return combined[:100]


def _make_run_id() -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"insights-{ts}"


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
