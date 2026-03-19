"""Fingerprinter — lightweight LLM per call → structured fingerprint."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

from .store import InsightsStore

logger = logging.getLogger(__name__)

BATCH_SIZE = 20
# Max concurrent LLM requests — keeps us within free-tier connection limits
_MAX_CONCURRENT = 3
# Seconds to wait between batches to avoid bursting the rate limit
_INTER_BATCH_DELAY = 1.0

_PROMPT_TEMPLATE = """\
You are summarizing a support call to identify what problem the agent faced.

Transcript: {transcript_text}
Tools used: {tools_used}
Escalated: {escalated}
Score: {score}

Extract a structured summary in JSON:
{{
  "intent": "<what the customer needed, 1 sentence>",
  "agent_approach": "<how the agent handled it, 1-2 sentences>",
  "friction_point": "<exactly where and why it broke down or struggled, 1-2 sentences>"
}}

Focus on the friction_point — be specific about what failed or was missing.
Output ONLY the JSON."""


class Fingerprinter:
    def __init__(
        self,
        store: InsightsStore,
        llm_provider: Any,
        batch_size: int = BATCH_SIZE,
    ):
        self._store = store
        self._llm = llm_provider
        self._batch_size = batch_size

    async def fingerprint_calls(
        self, calls: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Fingerprint a list of call records. Returns dict keyed by call_id.
        Skips calls with empty transcripts. Uses cached fingerprints when available.
        Saves cache to disk after each batch.
        """
        result: Dict[str, Dict[str, Any]] = {}
        to_fingerprint: List[Dict[str, Any]] = []

        for call in calls:
            call_id = call["id"]
            if not call.get("transcript"):
                logger.debug("Skipping call %s: empty transcript", call_id)
                continue
            cached = self._store.get_fingerprint(call_id)
            if cached is not None:
                result[call_id] = cached
            else:
                to_fingerprint.append(call)

        if not to_fingerprint:
            return result

        logger.info("Fingerprinting %d calls (concurrency=%d)", len(to_fingerprint), _MAX_CONCURRENT)

        # Semaphore caps concurrent LLM requests regardless of batch size
        sem = asyncio.Semaphore(_MAX_CONCURRENT)

        async def _guarded(call: Dict[str, Any]) -> tuple[str, Any]:
            async with sem:
                fp = await self._fingerprint_one(call)
                return call["id"], fp

        # Process in batches; flush cache + brief pause between batches
        for i in range(0, len(to_fingerprint), self._batch_size):
            batch = to_fingerprint[i : i + self._batch_size]
            batch_results = await asyncio.gather(
                *[_guarded(call) for call in batch],
                return_exceptions=True,
            )
            for call, outcome in zip(batch, batch_results):
                if isinstance(outcome, Exception):
                    logger.warning("Fingerprint failed for %s: %s", call["id"], outcome)
                    continue
                call_id, fp = outcome
                result[call_id] = fp
                self._store.set_fingerprint(call_id, fp)
            self._store.flush_fingerprint_cache()

            # Pause between batches if more remain
            if i + self._batch_size < len(to_fingerprint):
                await asyncio.sleep(_INTER_BATCH_DELAY)

        return result

    async def _fingerprint_one(self, call: Dict[str, Any]) -> Dict[str, Any]:
        transcript_text = "\n".join(
            f"{t['role'].upper()}: {t.get('content', '')}"
            for t in call.get("transcript", [])
            if isinstance(t.get("content"), str)
        )
        prompt = _PROMPT_TEMPLATE.format(
            transcript_text=transcript_text,
            tools_used=", ".join(call.get("tools_used", [])) or "none",
            escalated=call.get("escalated", False),
            score=call.get("score"),
        )
        messages = [{"role": "user", "content": prompt}]
        response = await self._llm.call(
            system="You are a support call summarizer.",
            messages=messages,
            tools=[],
        )
        text = response[0] if isinstance(response, tuple) else str(response)
        text = text.strip()
        if not text:
            raise ValueError("LLM returned empty response")
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        parsed = json.loads(text)
        parsed["text"] = (
            f"{parsed['intent']}. {parsed['agent_approach']}. {parsed['friction_point']}"
        )
        return parsed
