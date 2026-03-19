"""Run eval scenarios against the agent — text mode (no audio needed)."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .scorer import EvalScorer

logger = logging.getLogger(__name__)


class ScenarioRunner:
    """
    Runs test scenarios against the agent in text mode.
    No voice pipeline needed — directly calls AgentLoop with text messages.
    """

    def __init__(
        self,
        agent_loop,
        scorer: EvalScorer,
        call_logger,
    ):
        self._agent_loop = agent_loop
        self._scorer = scorer
        self._call_logger = call_logger

    async def run_scenario(
        self, scenario: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Run a single scenario. Returns result dict with score and details."""
        scenario_id = scenario.get("id", "unknown")
        conversation = scenario.get("conversation", [])

        if not conversation:
            return {
                "scenario_id": scenario_id,
                "passed": False,
                "score": 0.0,
                "error": "No conversation turns defined",
            }

        self._call_logger.start_call(f"eval-{scenario_id}", channel="eval")

        messages: List[Dict[str, Any]] = []
        final_response = ""
        all_tools_used: List[str] = []
        all_action_trace: List[Dict[str, Any]] = []

        try:
            for turn in conversation:
                role = turn.get("role", "user")
                content = turn.get("content", "")

                if role == "user":
                    self._call_logger.log_stt_final(content)
                    messages.append({"role": "user", "content": content})

                    response, action_trace = await self._agent_loop.run(
                        messages=messages,
                        on_token=None,
                        on_filler=None,
                    )
                    final_response = response
                    all_action_trace.extend(action_trace)
                    all_tools_used.extend(a["tool"] for a in action_trace)

                    messages.append({"role": "assistant", "content": response})
                    self._call_logger.log_agent_response(response)

            result = await self._scorer.score_scenario_result(
                scenario=scenario,
                agent_response=final_response,
                tools_used=all_tools_used,
                action_trace=all_action_trace,
            )

            return {
                "scenario_id": scenario_id,
                "category": scenario.get("category", ""),
                "difficulty": scenario.get("difficulty", ""),
                "passed": result["passed"],
                "score": result["score"],
                "final_response": final_response,
                "tools_used": all_tools_used,
                "missing_tools": result.get("missing_tools", []),
                "details": result,
            }

        except Exception as exc:
            logger.error(f"ScenarioRunner: error in scenario {scenario_id}: {exc}")
            return {
                "scenario_id": scenario_id,
                "passed": False,
                "score": 0.0,
                "error": str(exc),
            }
        finally:
            self._call_logger.end_call()

    async def run_all(
        self,
        scenarios: List[Dict[str, Any]],
        concurrency: int = 3,
    ) -> List[Dict[str, Any]]:
        """Run all scenarios with limited concurrency. Returns list of results."""
        semaphore = asyncio.Semaphore(concurrency)

        async def run_one(scenario):
            async with semaphore:
                return await self.run_scenario(scenario)

        results = await asyncio.gather(
            *[run_one(s) for s in scenarios],
            return_exceptions=True,
        )

        processed = []
        for r in results:
            if isinstance(r, Exception):
                processed.append({"passed": False, "score": 0.0, "error": str(r)})
            else:
                processed.append(r)

        return processed


def load_eval_scenarios(eval_file: str = "eval/scenarios.json") -> List[Dict[str, Any]]:
    """Load scenarios from the eval JSON file."""
    path = Path(eval_file)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as exc:
        logger.error(f"Failed to load eval scenarios from {eval_file}: {exc}")
        return []


async def run_eval(
    agent_loop,
    scorer: EvalScorer,
    call_logger,
    scenarios: List[Dict[str, Any]],
    iteration: int = 0,
) -> float:
    """Run eval and return resolution rate (fraction of scenarios passed)."""
    runner = ScenarioRunner(agent_loop, scorer, call_logger)
    results = await runner.run_all(scenarios)

    if not results:
        return 0.0

    passed = sum(1 for r in results if r.get("passed", False))
    return passed / len(results)
