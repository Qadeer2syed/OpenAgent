"""OpenAI LLM provider — fully implemented with streaming and tool use."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from .base import LLMProvider

logger = logging.getLogger(__name__)


class OpenAILLM(LLMProvider):
    """
    OpenAI GPT provider using the official SDK.

    Supports:
    - Streaming tokens via on_token callback
    - Tool use (function calling) with parallel tool call accumulation
    - Returns (final_text, tool_calls, full_response) triple
    """

    def __init__(self, config: dict):
        self.model: str = config.get("model", "gpt-4o")
        self.max_tokens: int = config.get("max_tokens", 512)
        self.temperature: float = config.get("temperature", 0.3)
        self._api_key: Optional[str] = config.get("api_key")

        try:
            from openai import AsyncOpenAI
            kwargs = {}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = AsyncOpenAI(**kwargs)
        except ImportError as exc:
            raise ImportError(
                "openai package is required. Install with: pip install openai"
            ) from exc

    def _convert_tools_to_openai(
        self, tools: Optional[List[Dict[str, Any]]]
    ) -> Optional[List[Dict[str, Any]]]:
        """Convert generic tool schemas to OpenAI function calling format."""
        if not tools:
            return None
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get(
                        "input_schema",
                        {"type": "object", "properties": {}},
                    ),
                },
            }
            for tool in tools
        ]

    async def call(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, List[Dict[str, Any]], Any]:
        """
        Stream a response from OpenAI. Fires on_token for each text delta.
        Returns (final_text, tool_calls, full_response).

        full_response is the reconstructed ChatCompletion message dict
        suitable for inserting into the messages list.
        """
        openai_tools = self._convert_tools_to_openai(tools)

        oai_messages = [{"role": "system", "content": system}] + messages

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": oai_messages,
            "stream": True,
        }
        if openai_tools:
            kwargs["tools"] = openai_tools
            kwargs["tool_choice"] = "auto"

        accumulated_text = ""
        # tool_call_acc: {index: {id, name, arguments_str}}
        tool_call_acc: Dict[int, Dict[str, Any]] = {}

        stream = await self._client.chat.completions.create(**kwargs)

        async for chunk in stream:
            choice = chunk.choices[0] if chunk.choices else None
            if choice is None:
                continue

            delta = choice.delta

            # Text token
            if delta.content:
                accumulated_text += delta.content
                if on_token:
                    on_token(delta.content)

            # Tool call fragments
            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_call_acc:
                        tool_call_acc[idx] = {
                            "id": tc.id or "",
                            "name": tc.function.name if tc.function else "",
                            "arguments_str": "",
                        }
                    if tc.id:
                        tool_call_acc[idx]["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            tool_call_acc[idx]["name"] = tc.function.name
                        if tc.function.arguments:
                            tool_call_acc[idx]["arguments_str"] += tc.function.arguments

        # Build unified tool_calls list
        tool_calls: List[Dict[str, Any]] = []
        for idx in sorted(tool_call_acc.keys()):
            acc = tool_call_acc[idx]
            try:
                args = json.loads(acc["arguments_str"]) if acc["arguments_str"] else {}
            except json.JSONDecodeError:
                args = {}
            tool_calls.append({
                "id": acc["id"],
                "name": acc["name"],
                "args": args,
            })

        # Reconstruct message dict for history
        full_response: Dict[str, Any] = {"role": "assistant", "content": accumulated_text}
        if tool_calls:
            full_response["tool_calls"] = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["args"]),
                    },
                }
                for tc in tool_calls
            ]

        return accumulated_text, tool_calls, full_response

    async def generate(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.3,
    ) -> str:
        """Simple single-turn generation without streaming."""
        response = await self._client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""
