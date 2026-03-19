"""CallLogger — merged with CallCollector.

Single writer for all call data. Composite scoring happens in end_call() (escalation
score synchronous) with optional async LLM-as-judge dispatched as a background task.

Writes two outputs:
1. data/calls/{call_id}.json  — full structured call record (updated in-place by judge)
2. data/logs/calls.jsonl      — append-only log; judge appends {"_update": true} delta
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import logging
logger = logging.getLogger(__name__)


class CallLogger:
    """
    Logs every call in real time. Attached to the orchestrator/chat handler.
    Captures everything needed for metrics, training data, and debugging.

    Composite scoring:
    - escalation_score (synchronous, 30% weight): 1.0 / 0.85 / 0.0
    - llm_judge_score (async, 70% weight): dispatched after end_call if enabled
    - score = 0.30 * escalation_score + 0.70 * llm_judge_score (final)
    - While judge is pending: score = 0.30 * escalation_score, score_pending=True
    """

    def __init__(
        self,
        config,
        calls_dir: str = "data/calls",
        logs_dir: str = "data/logs",
        llm_judge_enabled: bool = True,
    ):
        self.config = config  # AgentConfig — injected at startup for scoring
        self.calls_dir = Path(calls_dir)
        self.logs_dir = Path(logs_dir)
        self.llm_judge_enabled = llm_judge_enabled
        self.calls_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

        self._current_call: Optional[Dict[str, Any]] = None

    def start_call(
        self,
        call_id: str,
        channel: str = "voice",
        model_used: Optional[str] = None,
    ) -> None:
        self._current_call = {
            "id": call_id,
            "channel": channel,
            "started_at": datetime.utcnow().isoformat() + "Z",
            "transcript": [],
            "action_trace": [],
            "tools_used": [],
            "latency_first_word_ms": None,
            "duration_ms": None,
            "escalated": False,
            "model_used": model_used,
            # Scoring state (async)
            "score": None,
            "score_pending": True,
            "escalation_score": None,
            "llm_judge_score": None,
            # Internal timing (stripped before save)
            "_start_time": time.perf_counter(),
            "_first_word_time": None,
            "_last_stt_time": None,
        }

    def log_stt_final(self, text: str) -> None:
        if self._current_call is None:
            return
        now = time.perf_counter()
        self._current_call["_last_stt_time"] = now
        self._current_call["transcript"].append({
            "role": "user",
            "content": text,
            "timestamp_ms": self._elapsed_ms(),
        })

    def log_first_word(self) -> None:
        """Called when TTS plays the first audio chunk."""
        if self._current_call is None:
            return
        if self._current_call["_first_word_time"] is None:
            self._current_call["_first_word_time"] = time.perf_counter()

    def log_agent_response(self, text: str) -> None:
        if self._current_call is None:
            return

        # Calculate first-word latency relative to last STT final
        if self._current_call["_first_word_time"] is not None:
            last_stt = self._current_call.get("_last_stt_time") or self._current_call["_start_time"]
            self._current_call["latency_first_word_ms"] = round(
                (self._current_call["_first_word_time"] - last_stt) * 1000
            )

        self._current_call["transcript"].append({
            "role": "assistant",
            "content": text,
            "timestamp_ms": self._elapsed_ms(),
        })

    def log_tool_call(
        self,
        tool: str,
        args: Dict[str, Any],
        result: Dict[str, Any],
        latency_ms: int,
    ) -> None:
        if self._current_call is None:
            return
        self._current_call["action_trace"].append({
            "tool": tool,
            "args": args,
            "result": result,
            "latency_ms": latency_ms,
            "step_time": self._elapsed_ms(),
        })
        if tool not in self._current_call["tools_used"]:
            self._current_call["tools_used"].append(tool)
        if tool == "escalate_to_human":
            self._current_call["escalated"] = True

    def end_call(self) -> Dict[str, Any]:
        """
        Called when the call ends. Computes escalation score synchronously,
        writes partial score, saves record. Async LLM judge is dispatched separately.
        """
        if self._current_call is None:
            return {}

        call = self._current_call
        call["duration_ms"] = round((time.perf_counter() - call["_start_time"]) * 1000)
        call["num_steps"] = len(call["action_trace"])

        # Strip internal timing keys before saving
        for key in ("_start_time", "_first_word_time", "_last_stt_time"):
            call.pop(key, None)

        # Synchronous escalation score (30% weight)
        esc_score = self._compute_escalation_score(call)
        call["escalation_score"] = esc_score

        if not self.llm_judge_enabled:
            # Judge disabled: score = escalation only, mark complete immediately
            call["score"] = esc_score
            call["score_pending"] = False
        else:
            # Partial score while judge runs async
            call["score"] = round(0.30 * esc_score, 4)
            call["score_pending"] = True

        # Save full call record
        filepath = self.calls_dir / f"{call['id']}.json"
        filepath.write_text(json.dumps(call, indent=2), encoding="utf-8")

        # Append to JSONL log for streaming analytics
        with open(self.logs_dir / "calls.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(call) + "\n")

        self._current_call = None
        return call

    async def dispatch_llm_judge(
        self,
        call_id: str,
        transcript: List[Dict[str, Any]],
        escalation_score: float,
        llm_provider,
    ) -> None:
        """
        Async LLM judge. Dispatched as background task after end_call().
        On success: writes llm_judge_score, final score, score_pending=False.
        On failure after 3 retries: uses escalation_score as fallback.
        """
        import asyncio

        transcript_text = "\n".join(
            f"{t['role'].upper()}: {t.get('content', '')}"
            for t in transcript
            if isinstance(t.get("content"), str)
        )
        prompt = (
            "Review this call transcript and respond with JSON only.\n\n"
            "1. score: a number 0.0–1.0 for how well the agent resolved the customer's request "
            "(0.0 = unresolved/poor, 1.0 = fully resolved without unnecessary escalation).\n"
            "2. scenario: classify the primary customer intent into exactly one of: "
            "order_tracking, refund_request, loyalty_inquiry, damaged_item, account_management, "
            "product_inquiry, complaint, policy_question, other.\n\n"
            'Respond with ONLY valid JSON, e.g.: {"score": 0.9, "scenario": "order_tracking"}\n\n'
            f"TRANSCRIPT:\n{transcript_text}"
        )

        judge_score: Optional[float] = None
        scenario: Optional[str] = None
        last_exc: Optional[Exception] = None
        delays = [1, 2, 4]  # exponential backoff

        for attempt, delay in enumerate(delays):
            try:
                messages = [{"role": "user", "content": prompt}]
                response = await asyncio.wait_for(
                    llm_provider.call(system="You are a call quality evaluator.", messages=messages, tools=[]),
                    timeout=30.0,
                )
                text = response[0] if isinstance(response, tuple) else str(response)
                text = text.strip()
                # Strip markdown fences if present
                if text.startswith("```"):
                    text = text.split("```")[1]
                    if text.startswith("json"):
                        text = text[4:]
                    text = text.strip()
                parsed = json.loads(text)
                judge_score = max(0.0, min(1.0, float(parsed["score"])))
                scenario = parsed.get("scenario") or None
                break
            except asyncio.TimeoutError:
                last_exc = asyncio.TimeoutError("LLM judge timed out")
            except Exception as exc:
                last_exc = exc
            if attempt < len(delays) - 1:
                await asyncio.sleep(delay)

        if judge_score is None:
            logger.warning("LLM judge failed for call %s after retries: %s", call_id, last_exc)
            # Fallback: score = escalation_score only
            final_score = escalation_score
            llm_judge_score_val = None
        else:
            final_score = round(0.30 * escalation_score + 0.70 * judge_score, 4)
            llm_judge_score_val = judge_score

        # Update call record in-place
        filepath = self.calls_dir / f"{call_id}.json"
        if filepath.exists():
            try:
                record = json.loads(filepath.read_text(encoding="utf-8"))
                record["llm_judge_score"] = llm_judge_score_val
                record["score"] = final_score
                record["score_pending"] = False
                if scenario:
                    record["scenario"] = scenario
                filepath.write_text(json.dumps(record, indent=2), encoding="utf-8")
            except Exception as exc:
                logger.error("Failed to update call record %s: %s", call_id, exc)

        # Append delta to calls.jsonl
        delta = {
            "id": call_id,
            "_update": True,
            "score": final_score,
            "llm_judge_score": llm_judge_score_val,
            "score_pending": False,
        }
        if scenario:
            delta["scenario"] = scenario
        try:
            with open(self.logs_dir / "calls.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(delta) + "\n")
        except Exception as exc:
            logger.error("Failed to append delta to calls.jsonl: %s", exc)


    def _elapsed_ms(self) -> int:
        if self._current_call is None:
            return 0
        return round((time.perf_counter() - self._current_call["_start_time"]) * 1000)

    def _compute_escalation_score(self, call: Dict[str, Any]) -> float:
        """
        Synchronous escalation component of the composite score.
        1.0 = no escalation, 0.85 = correct escalation, 0.0 = incorrect escalation.
        """
        tools_used = [a["tool"] for a in call.get("action_trace", [])]
        was_escalated = "escalate_to_human" in tools_used
        if not was_escalated:
            return 1.0
        config_dict = None
        if self.config is not None:
            try:
                config_dict = self.config.model_dump()
            except Exception:
                pass
        if self._was_correct_escalation(call, config_dict):
            return 0.85
        return 0.0

    def _was_correct_escalation(
        self, call: Dict[str, Any], config: Optional[Dict[str, Any]]
    ) -> bool:
        """Check if an escalation matched a configured escalation trigger."""
        escalation_actions = [
            a for a in call.get("action_trace", [])
            if a["tool"] == "escalate_to_human"
        ]
        if not escalation_actions:
            return False

        reason = escalation_actions[-1].get("args", {}).get("reason", "").lower()
        correct_patterns = [
            "customer requested",
            "customer asked for human",
            "customer insisted",
            "profanity",
            "threat",
            "legal",
            "safety",
            "unable to verify identity",
        ]
        if any(p in reason for p in correct_patterns):
            return True

        if config:
            triggers = config.get("behavior", {}).get("escalation_triggers", [])
            transcript_text = " ".join(
                t.get("content", "") for t in call.get("transcript", [])
                if isinstance(t.get("content"), str)
            ).lower()
            num_tool_calls = len(call.get("action_trace", []))

            for trigger in triggers:
                trigger_lower = trigger.lower()
                if "requests human" in trigger_lower and "human" in transcript_text:
                    return True
                if "profanity" in trigger_lower:
                    return True
                if "fails to resolve" in trigger_lower and "tool calls" in trigger_lower:
                    match = re.search(r"(\d+)", trigger)
                    if match and num_tool_calls >= int(match.group(1)):
                        return True

        return False
