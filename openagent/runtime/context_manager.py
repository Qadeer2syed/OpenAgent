"""Context window management — token tracking, rolling summary at thresholds."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class ContextManager:
    """
    Tracks token consumption per conversation.

    At 75% (warning) → summarize older turns to reclaim space.
    At 90% (critical) → aggressive trimming, drop retrieved docs.

    Status exposed as metadata: low / medium / high / critical.
    """

    def __init__(
        self,
        llm_provider,
        max_tokens: int = 128000,
        warning_threshold: float = 0.75,
        critical_threshold: float = 0.90,
    ):
        self._llm = llm_provider
        self._max_tokens = max_tokens
        self._warning_threshold = warning_threshold
        self._critical_threshold = critical_threshold
        self._turns_summarized = 0

    def count_tokens(self, messages: List[Dict[str, Any]], system: str = "") -> int:
        """Estimate token count for a message list."""
        try:
            import tiktoken
            enc = tiktoken.get_encoding("cl100k_base")
        except ImportError:
            # Rough approximation: 1 token ≈ 4 chars
            total_chars = len(system)
            for msg in messages:
                content = msg.get("content", "")
                if isinstance(content, str):
                    total_chars += len(content)
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict):
                            total_chars += len(str(block.get("content", "")))
            return total_chars // 4

        total = len(enc.encode(system))
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += len(enc.encode(content))
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        total += len(enc.encode(str(block.get("content", ""))))
            # Per-message overhead
            total += 4
        return total

    def get_status(self, usage: float) -> str:
        if usage >= self._critical_threshold:
            return "critical"
        if usage >= self._warning_threshold:
            return "high"
        if usage >= 0.5:
            return "medium"
        return "low"

    def get_metadata(
        self,
        messages: List[Dict[str, Any]],
        system: str = "",
        active_scenario: Optional[str] = None,
        current_step: Optional[str] = None,
    ) -> Dict[str, Any]:
        tokens_used = self.count_tokens(messages, system)
        usage_ratio = tokens_used / self._max_tokens
        return {
            "context_usage": round(usage_ratio, 3),
            "context_status": self.get_status(usage_ratio),
            "tokens_used": tokens_used,
            "tokens_max": self._max_tokens,
            "turns_summarized": self._turns_summarized,
            "active_scenario": active_scenario,
            "current_step": current_step,
        }

    async def maybe_compress(
        self,
        messages: List[Dict[str, Any]],
        system: str = "",
    ) -> List[Dict[str, Any]]:
        """
        Check usage and compress if needed.
        Modifies and returns the (potentially compressed) messages list.
        """
        tokens_used = self.count_tokens(messages, system)
        usage_ratio = tokens_used / self._max_tokens

        if usage_ratio >= self._critical_threshold:
            messages = await self._aggressive_trim(messages, system)
        elif usage_ratio >= self._warning_threshold:
            messages = await self._rolling_summary(messages, system)

        return messages

    async def _rolling_summary(
        self,
        messages: List[Dict[str, Any]],
        system: str,
    ) -> List[Dict[str, Any]]:
        """Summarize earlier conversation turns to reclaim context space."""
        if len(messages) < 4:
            return messages

        # Keep the last 4 messages untouched; summarize everything before
        keep_recent = 4
        to_summarize = messages[:-keep_recent]
        recent = messages[-keep_recent:]

        if not to_summarize:
            return messages

        conversation_text = "\n".join(
            f"{m['role'].upper()}: {m['content'] if isinstance(m['content'], str) else str(m['content'])}"
            for m in to_summarize
            if isinstance(m.get("content"), (str, list))
        )

        summary_prompt = (
            f"Summarize this customer support conversation in 2-3 sentences, "
            f"preserving all important facts (order numbers, decisions made, customer name):\n\n"
            f"{conversation_text}"
        )

        try:
            summary = await self._llm.generate(summary_prompt, max_tokens=200)
            summary_msg = {
                "role": "user",
                "content": f"[Previous conversation summary: {summary}]",
            }
            self._turns_summarized += len(to_summarize)
            logger.info(
                f"Context: summarized {len(to_summarize)} messages. "
                f"Total summarized: {self._turns_summarized}"
            )
            return [summary_msg] + recent
        except Exception as exc:
            logger.warning(f"Context summarization failed: {exc}")
            return messages

    async def _aggressive_trim(
        self,
        messages: List[Dict[str, Any]],
        system: str,
    ) -> List[Dict[str, Any]]:
        """At critical threshold: keep only last 2 turns. Drop retrieved doc content."""
        logger.warning("Context at critical threshold — aggressive trimming")
        keep = 2
        recent = messages[-keep:] if len(messages) > keep else messages

        # Strip out large tool result blocks from recent messages
        trimmed = []
        for msg in recent:
            if msg.get("role") == "user" and isinstance(msg.get("content"), list):
                # Keep tool results but truncate large ones
                content = msg["content"]
                slim_content = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        block_text = str(block.get("content", ""))
                        if len(block_text) > 500:
                            slim_block = dict(block)
                            slim_block["content"] = block_text[:500] + "...[truncated]"
                            slim_content.append(slim_block)
                        else:
                            slim_content.append(block)
                    else:
                        slim_content.append(block)
                trimmed.append({**msg, "content": slim_content})
            else:
                trimmed.append(msg)

        self._turns_summarized += max(0, len(messages) - keep)
        return trimmed
