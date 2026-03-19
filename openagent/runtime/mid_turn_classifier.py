"""Mid-turn classifier and relevance check for tool-call overlaps.

MidTurnClassifier: lightweight LLM call that classifies customer input
arriving while a tool call is in progress.

RelevanceCheck: determines if a completed tool result is still useful
after the customer has requested a pivot.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

_CLASSIFIER_SYSTEM = """\
You are a voice agent mid-turn router. A tool call is in progress.
The customer just said something. Decide what to do:
- "hold": ambient/impatient input ("you there?", "hello?") — no real question
- "respond": customer said something that needs brief acknowledgment while the tool runs.
  For "respond", set "text" to a SHORT 3-6 word spoken acknowledgment ONLY (e.g. "Sure, one moment!", "Got it, almost done!", "On it!").
  Do NOT attempt to answer the question — the tool result will arrive shortly.
  Do NOT ask for information. Just acknowledge briefly.
- "cancel": customer explicitly wants to abandon the current task ("forget it", "never mind", "actually...")

Respond ONLY with valid JSON: {"action": "...", "text": "..."}\
"""

_RELEVANCE_SYSTEM = """\
A voice agent was fetching data for a customer when the customer pivoted to a different topic.
Decide if the fetched data is still relevant to what the customer now wants.
Respond ONLY with valid JSON: {"relevant": true} or {"relevant": false}\
"""

_FALLBACK_CLASSIFY = {"action": "hold", "text": ""}
_FALLBACK_RELEVANCE = {"relevant": True}


class MidTurnClassifier:
    """
    Classifies mid-turn customer input during a tool call.

    Uses the existing AnthropicLLM provider with no tools and low max_tokens.
    All failures default to safe fallbacks — never raises.
    """

    def __init__(self, llm_provider) -> None:
        self._llm = llm_provider

    async def classify(
        self,
        mid_turn_text: str,
        ctx_snapshot: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Classify mid-turn input. Returns dict with keys 'action' and 'text'.

        ctx_snapshot: last ≤2 messages from conversation history at the moment
                      the mid-turn input arrived (before any tool blocks).
        """
        messages = list(ctx_snapshot) + [
            {"role": "user", "content": f"[Customer said mid-turn]: {mid_turn_text}"}
        ]
        try:
            text, _, _ = await self._llm.call(
                system=_CLASSIFIER_SYSTEM,
                messages=messages,
                tools=None,
                on_token=None,
            )
            result = json.loads(text.strip())
            if "action" not in result:
                raise ValueError("missing 'action' key")
            return result
        except Exception as exc:
            logger.warning("[MidTurnClassifier] classify failed (%s) — defaulting to hold", exc)
            return dict(_FALLBACK_CLASSIFY)

    async def check_relevance(
        self,
        original_request: str,
        cancel_text: str,
        result_summary: str,
    ) -> bool:
        """
        Returns True if the tool result is still relevant after a cancel signal.
        Defaults to True on any failure (safe: keeps data, no history corruption).
        """
        messages = [
            {
                "role": "user",
                "content": (
                    f"Original request: {original_request}\n"
                    f"Customer pivot: {cancel_text}\n"
                    f"Tool result summary: {result_summary}"
                ),
            }
        ]
        try:
            text, _, _ = await self._llm.call(
                system=_RELEVANCE_SYSTEM,
                messages=messages,
                tools=None,
                on_token=None,
            )
            result = json.loads(text.strip())
            return bool(result.get("relevant", True))
        except Exception as exc:
            logger.warning("[MidTurnClassifier] relevance check failed (%s) — defaulting to relevant=True", exc)
            return True


def summarise_action_trace(action_trace: List[Dict[str, Any]]) -> str:
    """
    Produce a size-capped summary of tool results for the relevance check prompt.
    Each tool contributes: 'tool_name: <first 200 chars of str(result)>'.
    """
    parts = []
    for entry in action_trace:
        tool_name = entry.get("tool", "unknown")
        result = entry.get("result", {})
        summary = str(result)[:200]
        parts.append(f"{tool_name}: {summary}")
    return "\n".join(parts)
