"""Analyzer — holistic LLM cluster analysis: full transcripts + config → insight."""
from __future__ import annotations

import json
import logging
import random
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

MAX_SAMPLES = 5

_PROMPT_TEMPLATE = """\
You are analyzing a cluster of {n} support calls that all experienced similar friction.

Cluster theme: {cluster_label}

Call samples:
{call_samples}

Current agent configuration:
  Policies: {policies_summary}
  Scenarios: {scenarios_summary}
  Rules: {rules_summary}

These calls are grouped because they share a common problem pattern.
Analyze what is consistently happening and what the agent lacked to handle it better.

Respond in JSON:
{{
  "problem_description": "<what problem pattern this cluster represents, 2-3 sentences>",
  "what_went_wrong": "<what specifically the agent did or failed to do, citing call evidence>",
  "missing_element": "<the specific policy, scenario step, rule, or knowledge that is absent or wrong>",
  "recommended_fix": "<what config change would prevent this problem>"
}}"""


class Analyzer:
    def __init__(self, llm_provider: Any):
        self._llm = llm_provider

    async def analyze_cluster(
        self,
        cluster_label: str,
        sampled_calls: List[Dict[str, Any]],
        current_config: Dict[str, Any],
        target_kpi: str,
    ) -> Dict[str, Any]:
        """Analyze a cluster of calls and return a structured insight."""
        samples = sampled_calls[:MAX_SAMPLES]
        call_samples_text = _format_call_samples(samples)

        policies = current_config.get("policies", {})
        scenarios = current_config.get("scenarios", {})
        rules = current_config.get("rules", {})

        prompt = _PROMPT_TEMPLATE.format(
            n=len(sampled_calls),
            cluster_label=cluster_label,
            call_samples=call_samples_text,
            policies_summary=_summarize_files(policies),
            scenarios_summary=_summarize_files(scenarios),
            rules_summary=_summarize_files(rules),
        )
        messages = [{"role": "user", "content": prompt}]
        response = await self._llm.call(
            system="You are a support agent configuration analyst.",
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


def _format_call_samples(calls: List[Dict[str, Any]]) -> str:
    parts = []
    for i, call in enumerate(calls, 1):
        transcript = "\n".join(
            f"  {t['role'].upper()}: {t.get('content', '')}"
            for t in call.get("transcript", [])
            if isinstance(t.get("content"), str)
        )
        parts.append(
            f"Call #{i} (id={call['id']}, score={call.get('score')}, "
            f"escalated={call.get('escalated')}):\n{transcript}"
        )
    return "\n\n".join(parts)


def _summarize_files(files: Dict[str, str]) -> str:
    if not files:
        return "(none)"
    lines = []
    for name, content in files.items():
        preview = str(content)[:200].replace("\n", " ")
        lines.append(f"  - {name}: {preview}")
    return "\n".join(lines)
