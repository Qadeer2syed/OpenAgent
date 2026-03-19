"""Deep analysis of individual or grouped calls."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class CallAnalyzer:
    """
    Deep analysis of individual or grouped calls.
    Used by Pulse to explain why specific calls failed.
    """

    def __init__(self, llm_provider, calls_dir: str = "data/calls"):
        self._llm = llm_provider
        self._calls_dir = Path(calls_dir)

    def load_call(self, call_id: str) -> Optional[Dict[str, Any]]:
        """Load a specific call record by ID."""
        path = self._calls_dir / f"{call_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    async def analyze_call(self, call_id: str) -> Dict[str, Any]:
        """
        Deep analysis of a single call.
        Returns: what happened, why it succeeded/failed, recommendations.
        """
        call = self.load_call(call_id)
        if call is None:
            return {"error": f"Call {call_id} not found"}

        transcript_text = "\n".join(
            f"{t['role'].upper()}: {t.get('content', '')}"
            for t in call.get("transcript", [])
            if isinstance(t.get("content"), str)
        )

        tools_summary = json.dumps(call.get("action_trace", []), indent=2)
        score = call.get("score", 0)
        escalated = call.get("escalated", False)

        analysis_prompt = (
            f"Analyze this customer support call:\n\n"
            f"TRANSCRIPT:\n{transcript_text}\n\n"
            f"TOOL CALLS:\n{tools_summary}\n\n"
            f"OUTCOME: score={score:.2f}, escalated={escalated}\n\n"
            f"Provide:\n"
            f"1. What the customer wanted\n"
            f"2. What the agent did well\n"
            f"3. What went wrong (if anything)\n"
            f"4. Specific recommendation to improve\n\n"
            f"Be concise — 3-4 sentences total."
        )

        try:
            analysis = await self._llm.generate(analysis_prompt, max_tokens=300)
        except Exception as exc:
            logger.error(f"CallAnalyzer: LLM analysis failed: {exc}")
            analysis = "Analysis unavailable."

        return {
            "call_id": call_id,
            "score": score,
            "escalated": escalated,
            "duration_ms": call.get("duration_ms"),
            "tools_used": call.get("tools_used", []),
            "analysis": analysis,
        }

    async def analyze_failure_group(
        self,
        calls: List[Dict[str, Any]],
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Analyze a group of failed calls to find a common root cause.
        Returns actionable insights.
        """
        failed = [c for c in calls if c.get("score", 0) < 0.5]
        if not failed:
            return {"insight": "No failures found in this group."}

        # Sample up to 5 calls for the prompt
        sample = failed[:5]
        sample_text = ""
        for i, call in enumerate(sample, 1):
            transcript = " | ".join(
                f"{t['role']}: {t.get('content', '')[:100]}"
                for t in call.get("transcript", [])
                if isinstance(t.get("content"), str)
            )
            sample_text += f"\nCall {i}: {transcript}\n"

        prompt = (
            f"These {len(failed)} customer support calls all failed (score < 0.5).\n"
            + (f"Category: {category}\n" if category else "")
            + f"\nSample transcripts:\n{sample_text}\n\n"
            f"What is the common root cause of these failures?\n"
            f"What ONE change to the agent's policy or configuration would fix most of them?\n"
            f"Be specific and actionable. 2-3 sentences."
        )

        try:
            insight = await self._llm.generate(prompt, max_tokens=200)
        except Exception as exc:
            logger.error(f"CallAnalyzer: group analysis failed: {exc}")
            insight = "Analysis unavailable."

        return {
            "failed_call_count": len(failed),
            "total_calls": len(calls),
            "failure_rate": len(failed) / len(calls) if calls else 0,
            "category": category,
            "insight": insight,
        }
