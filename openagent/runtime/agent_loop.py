"""Agentic reasoning loop — Reason → Act → Observe → Repeat.

action_trace is a local variable in run(), not instance state.
Parallel tool calls via asyncio.gather() for independent tools.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config.schema import AgentConfig
from .tool_executor import ToolExecutor
from .context_manager import ContextManager

logger = logging.getLogger(__name__)


class AgentLoop:
    """
    Framework-level agentic reasoning loop.

    Runs until the LLM produces a final response with no tool calls,
    or until max_steps is reached.

    Works with any tools defined in tools.yaml — not domain-specific.
    The agent's behavior is driven entirely by:
    - system prompt (compiled from agent.yaml)
    - available tools (from tools.yaml)
    - policy store (from config/policies/)
    """

    def __init__(
        self,
        llm_provider,
        tool_executor: ToolExecutor,
        system_prompt: str,
        tool_schemas: List[Dict[str, Any]],
        config: AgentConfig,
        context_manager: Optional[ContextManager] = None,
    ):
        self._llm = llm_provider
        self._executor = tool_executor
        self._system_prompt = system_prompt
        self._tool_schemas = tool_schemas
        self._max_steps = config.behavior.max_agentic_steps
        self._confirm_tools = set(config.behavior.confirmation_required)
        self._context_manager = context_manager

    async def run(
        self,
        messages: List[Dict[str, Any]],
        on_token: Optional[Callable[[str], None]] = None,
        on_filler: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Run the full agentic loop for one user turn.

        on_token: callback for each text token (feeds TTS sentence boundary detector)
        on_filler: async callback to speak a filler during tool calls

        Returns: (response_text, action_trace)
        action_trace is local to this call — never bleeds across calls.
        """
        steps = 0
        response_text = ""
        action_trace: List[Dict[str, Any]] = []  # local — never instance state

        # Compress context if needed before starting
        if self._context_manager:
            messages = await self._context_manager.maybe_compress(
                messages, self._system_prompt
            )

        while steps < self._max_steps:
            steps += 1

            # LLM call — may produce text, tool calls, or both
            final_text, tool_calls, full_response = await self._llm.call(
                system=self._system_prompt,
                messages=messages,
                tools=self._tool_schemas,
                on_token=on_token,
            )

            # No tool calls → agent has finished, final_text is the response
            if not tool_calls:
                logger.info("[AGENT] Step %d: no tool calls, returning text response", steps)
                response_text = final_text
                break

            logger.info("[AGENT] Step %d: %d tool call(s): %s", steps, len(tool_calls), [tc["name"] for tc in tool_calls])

            # Append assistant's turn (with tool use blocks) to message history
            messages.append({"role": "assistant", "content": full_response})

            # Execute tool calls — parallel where possible
            tool_results = await self._execute_tool_calls(
                tool_calls=tool_calls,
                action_trace=action_trace,
                steps=steps,
                on_filler=on_filler,
            )

            # Append tool results as a user message (Anthropic format)
            messages.append({"role": "user", "content": tool_results})

            # Check for escalation signal
            for result_block in tool_results:
                if isinstance(result_block, dict):
                    content_str = str(result_block.get("content", ""))
                    if "escalated" in content_str and "true" in content_str.lower():
                        # Escalation happened — allow one more LLM turn to say goodbye
                        pass

        else:
            # Exceeded max_steps — get a final response without tools
            logger.warning(f"AgentLoop: max_steps ({self._max_steps}) reached")
            messages_copy = messages + [{
                "role": "user",
                "content": "[You have reached the maximum number of steps. Please give a final response to the customer.]"
            }]
            final_text, _, _ = await self._llm.call(
                system=self._system_prompt,
                messages=messages_copy,
                tools=None,
                on_token=on_token,
            )
            response_text = final_text

        return response_text, action_trace

    async def _execute_tool_calls(
        self,
        tool_calls: List[Dict[str, Any]],
        action_trace: List[Dict[str, Any]],
        steps: int,
        on_filler: Optional[Callable[[str], None]],
    ) -> List[Dict[str, Any]]:
        """Execute tool calls in parallel where possible, sequential for depends_on chains."""
        tool_results = []

        # Group into independent + dependent
        independent, dependent = _partition_by_dependency(tool_calls)

        # Fire filler if we have tool calls that will take time
        if on_filler and tool_calls:
            await on_filler(tool_calls[0]["name"] if tool_calls else "")

        # Execute independent tools in parallel
        if independent:
            for tc in independent:
                logger.info("[TOOL] Calling %r with args: %s", tc["name"], tc.get("args", {}))
            async_tasks = [
                self._executor.execute(tc["name"], tc.get("args", {}))
                for tc in independent
            ]
            results = await asyncio.gather(*async_tasks, return_exceptions=True)

            for tc, result in zip(independent, results):
                if isinstance(result, Exception):
                    result = {"error": True, "status": None, "message": str(result)}
                logger.info("[TOOL] %r result: %s", tc["name"], result)

                action_trace.append({
                    "step": steps,
                    "tool": tc["name"],
                    "args": tc.get("args", {}),
                    "result": result,
                })
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tc.get("id", tc["name"]),
                    "content": _result_to_string(result),
                })

        # Execute dependent tools sequentially
        for tc in dependent:
            logger.info("[TOOL] Calling %r (sequential) with args: %s", tc["name"], tc.get("args", {}))
            result = await self._executor.execute(tc["name"], tc.get("args", {}))
            logger.info("[TOOL] %r result: %s", tc["name"], result)
            action_trace.append({
                "step": steps,
                "tool": tc["name"],
                "args": tc.get("args", {}),
                "result": result,
            })
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tc.get("id", tc["name"]),
                "content": _result_to_string(result),
            })

        return tool_results


def _partition_by_dependency(
    tool_calls: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Split tool calls into independent (no inter-dependencies) and dependent.
    All calls within a single LLM response that don't depend on each other
    can run in parallel.
    """
    # Within a single response, all tool calls are independent of each other
    # (depends_on is for on_call_start tools, not mid-conversation tool calls).
    # We return all as independent here.
    return tool_calls, []


def _result_to_string(result: Any) -> str:
    """Convert tool result to string for message content."""
    import json
    if isinstance(result, str):
        return result
    try:
        return json.dumps(result)
    except Exception:
        return str(result)
