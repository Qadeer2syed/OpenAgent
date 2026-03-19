"""Classifier — determines root cause type from analyzer insight."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

_PROMPT_TEMPLATE = """\
You are classifying the root cause of a support agent problem cluster.

Problem: {problem_description}
What went wrong: {what_went_wrong}
Missing element: {missing_element}
Recommended fix: {recommended_fix}

Current agent configuration:
  Policies: {policies_summary}
  Scenarios: {scenarios_summary}
  Rules: {rules_summary}

Choose exactly ONE root cause type:

1. knowledge_gap — no policy file covers this situation at all
2. policy_modification — a policy exists but is wrong, incomplete, or too restrictive
3. workflow_gap — the scenario flow is missing a step or edge case
4. rule_error — a business rule produces the wrong result for these inputs
5. model_failure — the agent had the right config but executed it incorrectly

Respond in JSON:
{{
  "type": "<one of the five types>",
  "explanation": "<2-3 sentences>",
  "affected_file": "<filename if applicable, null otherwise>"
}}"""


class Classifier:
    def __init__(self, llm_provider: Any):
        self._llm = llm_provider

    async def classify(
        self,
        insight: Dict[str, Any],
        current_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        policies = current_config.get("policies", {})
        scenarios = current_config.get("scenarios", {})
        rules = current_config.get("rules", {})

        prompt = _PROMPT_TEMPLATE.format(
            problem_description=insight.get("problem_description", ""),
            what_went_wrong=insight.get("what_went_wrong", ""),
            missing_element=insight.get("missing_element", ""),
            recommended_fix=insight.get("recommended_fix", ""),
            policies_summary=_list_files(policies),
            scenarios_summary=_list_files(scenarios),
            rules_summary=_list_files(rules),
        )
        messages = [{"role": "user", "content": prompt}]
        response = await self._llm.call(
            system="You are a root cause classifier for support agent failures.",
            messages=messages,
            tools=[],
        )
        text = response[0] if isinstance(response, tuple) else str(response)
        text = text.strip()
        if not text:
            raise ValueError("LLM returned empty response")
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        return json.loads(text)


def _list_files(files: Dict[str, str]) -> str:
    if not files:
        return "(none)"
    return "\n".join(f"  - {name}" for name in files)
