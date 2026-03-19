"""Before/after comparison of model performance on eval scenarios."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class ModelEvaluator:
    """
    Evaluates a model checkpoint against eval scenarios.
    Used to compare before/after training iterations.
    """

    def __init__(self, agent_loop_factory, scenarios: List[Dict[str, Any]]):
        self._agent_loop_factory = agent_loop_factory
        self._scenarios = scenarios

    async def evaluate_model(
        self,
        model_path: Optional[str] = None,
        label: str = "current",
    ) -> Dict[str, Any]:
        """
        Run eval scenarios with the specified model.
        Returns: {resolution_rate, passed, total, scenario_results}
        """
        from ..eval.scorer import EvalScorer
        from ..eval.scenario_runner import ScenarioRunner
        from ..observability.logger import CallLogger

        agent_loop = self._agent_loop_factory(model_path)
        scorer = EvalScorer(agent_loop._llm, use_llm_judge=False)
        call_logger = CallLogger(config=None)

        runner = ScenarioRunner(agent_loop, scorer, call_logger)
        results = await runner.run_all(self._scenarios, concurrency=2)

        passed = sum(1 for r in results if r.get("passed", False))
        total = len(results)
        resolution_rate = passed / total if total else 0.0

        logger.info(
            "ModelEvaluator [%s]: %d/%d = %.1%%", label, passed, total, resolution_rate * 100
        )

        return {
            "label": label,
            "model_path": model_path,
            "resolution_rate": resolution_rate,
            "passed": passed,
            "total": total,
            "scenario_results": results,
        }

    async def compare(
        self,
        baseline_result: Dict[str, Any],
        improved_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Compare two evaluation results and compute delta."""
        delta = improved_result["resolution_rate"] - baseline_result["resolution_rate"]
        return {
            "baseline_rate": baseline_result["resolution_rate"],
            "improved_rate": improved_result["resolution_rate"],
            "delta": delta,
            "improved": delta > 0,
            "delta_pct": f"{'+' if delta >= 0 else ''}{delta:.1%}",
        }
