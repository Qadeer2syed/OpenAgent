"""Rule-based + LLM-as-judge scoring for eval scenarios."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class EvalScorer:
    """
    Scores agent responses against expected outcomes.

    Two-mode scoring:
    1. Rule-based (fast, free): checks expected_actions were called,
       correct_outcome is present in the response.
    2. LLM-as-judge (accurate, ~1 cent): asks a judge model to rate resolution.

    In production: rule-based for all, LLM-as-judge for 10% sample.
    """

    def __init__(self, llm_provider, use_llm_judge: bool = True):
        self._llm = llm_provider
        self._use_llm_judge = use_llm_judge

    async def score_scenario_result(
        self,
        scenario: Dict[str, Any],
        agent_response: str,
        tools_used: List[str],
        action_trace: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Score the result of running a scenario against the agent.

        Returns dict with: score (0-1), passed (bool), details.
        """
        expected_actions = scenario.get("expected_actions", [])
        correct_outcome = scenario.get("correct_outcome", "")

        # Rule-based checks
        tool_score = self._score_tool_usage(expected_actions, tools_used)
        outcome_score = self._score_outcome(correct_outcome, agent_response)

        rule_score = (tool_score + outcome_score) / 2

        # LLM-as-judge for ambiguous cases
        llm_score = None
        if self._use_llm_judge and rule_score < 0.9:
            llm_score = await self._llm_judge(scenario, agent_response)

        final_score = llm_score if llm_score is not None else rule_score

        return {
            "score": final_score,
            "passed": final_score >= 0.7,
            "tool_score": tool_score,
            "outcome_score": outcome_score,
            "llm_score": llm_score,
            "missing_tools": [t for t in expected_actions if t not in tools_used],
            "extra_tools": [t for t in tools_used if t not in expected_actions],
        }

    @staticmethod
    def _score_tool_usage(expected: List[str], actual: List[str]) -> float:
        """Score based on which expected tools were called."""
        if not expected:
            return 1.0
        called = sum(1 for t in expected if t in actual)
        return called / len(expected)

    @staticmethod
    def _score_outcome(expected_outcome: str, agent_response: str) -> float:
        """Check if the expected outcome keyword/phrase appears in the response."""
        if not expected_outcome:
            return 1.0
        response_lower = agent_response.lower()
        outcome_lower = expected_outcome.lower()
        # Split compound outcomes like "full_refund" → check "refund" and "full"
        parts = outcome_lower.replace("_", " ").split()
        matches = sum(1 for part in parts if part in response_lower)
        return matches / len(parts) if parts else 1.0

    async def _llm_judge(
        self, scenario: Dict[str, Any], agent_response: str
    ) -> Optional[float]:
        """Use LLM to judge if the scenario was resolved correctly."""
        conversation = scenario.get("conversation", [])
        expected = scenario.get("correct_outcome", "")

        judge_prompt = (
            f"Evaluate this customer support interaction.\n\n"
            f"Customer conversation:\n"
            f"{json.dumps(conversation, indent=2)}\n\n"
            f"Expected outcome: {expected}\n\n"
            f"Agent's final response:\n{agent_response}\n\n"
            f"Did the agent achieve the expected outcome?\n"
            f"Rate from 0.0 (completely failed) to 1.0 (perfectly achieved).\n"
            f"Respond with ONLY a number between 0.0 and 1.0."
        )

        try:
            response = await self._llm.generate(judge_prompt, max_tokens=10, temperature=0.0)
            return float(response.strip().split()[0])
        except (ValueError, IndexError, Exception) as exc:
            logger.warning(f"LLM judge failed: {exc}")
            return None
