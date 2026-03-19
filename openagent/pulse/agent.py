"""Pulse — the AI agent that manages your AI agent.

ReAct loop: Reason → Act (tool call) → Observe (tool result) → Repeat until done.

Supports two calling modes:
  chat()   — awaitable, returns final text (used by CLI and non-streaming API)
  stream() — async generator, yields typed events for SSE streaming (used by dashboard)
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List

from .file_ops import FileOps
from .diff_reviewer import DiffReviewer
from .insights import InsightsEngine
from .call_analyzer import CallAnalyzer

logger = logging.getLogger(__name__)

MAX_STEPS = 15  # max tool-call rounds before giving up

_PULSE_SYSTEM_PROMPT = """You are Pulse, an AI assistant that manages an OpenAgent deployment.

You have access to tools to:
- Read and analyze call logs and metrics
- List, read, and edit configuration files (agent.yaml, tools.yaml, policies/, scenarios/, rules/)
- Propose changes to configuration and show diffs before applying
- Run eval scenarios to validate proposed changes

Your goals:
1. Help the ops team understand what's happening with their AI agent
2. Identify root causes of failures and escalations
3. Propose specific, concrete improvements to policies and configuration
4. ALWAYS show diffs before applying changes — never change files without explicit approval

When proposing a config change:
1. Explain what problem it solves (cite specific failure data)
2. Show the exact diff
3. Ask for approval before applying
4. Offer to run eval to validate the change

Be concise and action-oriented. Prefer showing data over explaining methodology.
"""

_PULSE_TOOLS = [
    {
        "name": "get_metrics",
        "description": "Get current performance metrics (resolution rate, escalation rate, latency)",
        "input_schema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": "Time period: 'today', 'week', 'month', or 'all'",
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_failure_patterns",
        "description": "Get the top failure patterns from recent calls",
        "input_schema": {
            "type": "object",
            "properties": {
                "top_n": {"type": "integer", "description": "Number of patterns to return"},
            },
            "required": [],
        },
    },
    {
        "name": "get_escalation_analysis",
        "description": "Analyze what's driving escalations",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_config_files",
        "description": "List files in the config directory",
        "input_schema": {
            "type": "object",
            "properties": {
                "subdir": {
                    "type": "string",
                    "description": "Subdirectory to list (e.g. 'policies', 'scenarios')",
                },
            },
            "required": [],
        },
    },
    {
        "name": "read_config_file",
        "description": "Read a config file",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path within config/"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "propose_edit",
        "description": "Propose an edit to a config file. Shows a diff before applying.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path within config/"},
                "new_content": {"type": "string", "description": "Full new content of the file"},
            },
            "required": ["path", "new_content"],
        },
    },
    {
        "name": "apply_proposed_change",
        "description": "Apply a previously proposed change (after user approval)",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path of the change to apply"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "analyze_call",
        "description": "Deep analysis of a specific call",
        "input_schema": {
            "type": "object",
            "properties": {
                "call_id": {"type": "string", "description": "The call ID to analyze"},
            },
            "required": ["call_id"],
        },
    },
]


class PulseAgent:
    """
    Pulse — the AI that manages your AI agent.

    Uses a ReAct loop: the LLM reasons, calls tools, observes results,
    and repeats until it produces a final response with no tool calls.

    Two calling modes:
      chat()   — returns final text (CLI / simple API)
      stream() — async generator of typed events (dashboard SSE)
    """

    def __init__(
        self,
        llm_provider,
        config_dir: Path,
        calls_dir: str = "data/calls",
    ):
        self._llm = llm_provider
        self._file_ops = FileOps(config_dir)
        self._diff_reviewer = DiffReviewer(self._file_ops)
        self._insights = InsightsEngine(calls_dir)
        self._analyzer = CallAnalyzer(llm_provider, calls_dir)
        self._messages: List[Dict[str, Any]] = []

    # ── Public API ─────────────────────────────────────────────────────────────

    async def chat(self, user_message: str) -> str:
        """
        ReAct loop — loops until the LLM stops calling tools.
        Returns the final text response.
        """
        self._messages.append({"role": "user", "content": user_message})

        for _ in range(MAX_STEPS):
            final_text, tool_calls, full_response = await self._llm.call(
                system=_PULSE_SYSTEM_PROMPT,
                messages=self._messages,
                tools=_PULSE_TOOLS,
                on_token=None,
            )

            if not tool_calls:
                self._messages.append({"role": "assistant", "content": final_text})
                return final_text

            # Act: execute tools, feed results back, loop
            self._messages.append({"role": "assistant", "content": full_response})
            tool_results = await self._execute_tool_calls(tool_calls)
            self._messages.append({"role": "user", "content": tool_results})

        return "Reached maximum reasoning steps."

    async def stream(self, user_message: str) -> AsyncGenerator[dict, None]:
        """
        ReAct loop that yields typed events as it works.

        Event shapes:
          {"type": "tool_call",   "tool": str, "args": dict}
          {"type": "tool_result", "tool": str, "result": any}
          {"type": "text",        "content": str}
          {"type": "error",       "content": str}
        """
        self._messages.append({"role": "user", "content": user_message})

        for _ in range(MAX_STEPS):
            final_text, tool_calls, full_response = await self._llm.call(
                system=_PULSE_SYSTEM_PROMPT,
                messages=self._messages,
                tools=_PULSE_TOOLS,
                on_token=None,
            )

            if not tool_calls:
                self._messages.append({"role": "assistant", "content": final_text})
                yield {"type": "text", "content": final_text}
                return

            self._messages.append({"role": "assistant", "content": full_response})
            tool_results = []

            for tc in tool_calls:
                name = tc["name"]
                args = tc.get("args", {})

                yield {"type": "tool_call", "tool": name, "args": args}

                result = await self._handle_tool(name, args)

                yield {"type": "tool_result", "tool": name, "result": result}

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tc.get("id", name),
                    "content": json.dumps(result),
                })

            self._messages.append({"role": "user", "content": tool_results})

        yield {"type": "error", "content": "Reached maximum reasoning steps."}

    def reset_conversation(self) -> None:
        self._messages = []

    # ── Tool execution ─────────────────────────────────────────────────────────

    async def _execute_tool_calls(
        self, tool_calls: list
    ) -> List[Dict[str, Any]]:
        """Execute a batch of tool calls and return tool_result blocks."""
        results = []
        for tc in tool_calls:
            result = await self._handle_tool(tc["name"], tc.get("args", {}))
            results.append({
                "type": "tool_result",
                "tool_use_id": tc.get("id", tc["name"]),
                "content": json.dumps(result),
            })
        return results

    async def _handle_tool(self, name: str, args: Dict[str, Any]) -> Any:
        try:
            if name == "get_metrics":
                from ..observability.metrics import compute_metrics
                calls = self._insights.load_recent_calls()
                return compute_metrics(calls)

            if name == "get_failure_patterns":
                return self._insights.top_failure_patterns(
                    top_n=args.get("top_n", 5)
                )

            if name == "get_escalation_analysis":
                return self._insights.escalation_analysis()

            if name == "list_config_files":
                return self._file_ops.list_files(args.get("subdir", ""))

            if name == "read_config_file":
                return {"content": self._file_ops.read_file(args["path"])}

            if name == "propose_edit":
                diff = self._diff_reviewer.propose_change(
                    args["path"], args["new_content"]
                )
                return {
                    "diff": diff,
                    "message": "Change staged. Call apply_proposed_change to apply after approval.",
                }

            if name == "apply_proposed_change":
                applied = self._diff_reviewer.apply_change(args["path"])
                return {"applied": applied, "path": args["path"]}

            if name == "analyze_call":
                return await self._analyzer.analyze_call(args["call_id"])

            return {"error": f"Unknown tool: {name}"}

        except Exception as exc:
            logger.error(f"Pulse tool {name} failed: {exc}")
            return {"error": str(exc)}
