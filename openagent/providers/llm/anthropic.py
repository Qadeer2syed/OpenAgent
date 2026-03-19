"""Anthropic Claude LLM provider — fully implemented with streaming and tool use."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from .base import LLMProvider

logger = logging.getLogger(__name__)


class AnthropicLLM(LLMProvider):
    """
    Anthropic Claude provider using the official SDK.

    Supports:
    - Streaming tokens via on_token callback (feeds sentence boundary detector → TTS)
    - Tool use blocks (accumulates multiple tool calls per response)
    - Accumulating the full streamed response for appending to message history
    - Returns (final_text, tool_calls, full_response) triple
    """

    def __init__(self, config: dict):
        self.model: str = config.get("model", "claude-sonnet-4-6")
        self.max_tokens: int = config.get("max_tokens", 512)
        self.temperature: float = config.get("temperature", 0.3)
        self._api_key: Optional[str] = config.get("api_key")

        try:
            import anthropic as _anthropic
            self._anthropic = _anthropic
            kwargs = {}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = _anthropic.AsyncAnthropic(**kwargs)
        except ImportError as exc:
            raise ImportError(
                "anthropic package is required. Install with: pip install anthropic"
            ) from exc

    def _convert_tools_to_anthropic(
        self, tools: Optional[List[Dict[str, Any]]]
    ) -> Optional[List[Dict[str, Any]]]:
        """Convert generic tool schemas to Anthropic format."""
        if not tools:
            return None
        anthropic_tools = []
        for tool in tools:
            anthropic_tools.append({
                "name": tool["name"],
                "description": tool.get("description", ""),
                "input_schema": tool.get("input_schema", {"type": "object", "properties": {}}),
            })
        return anthropic_tools

    async def call(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        on_token: Optional[Callable[[str], None]] = None,
        tool_choice: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, List[Dict[str, Any]], Any]:
        """
        Stream a response from Claude. Fires on_token for each text delta.
        Returns (final_text, tool_calls, full_response).

        full_response is a list of content blocks suitable for insertion into
        the messages list as {"role": "assistant", "content": <list>}.
        """
        anthropic_tools = self._convert_tools_to_anthropic(tools)

        kwargs: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": system,
            "messages": messages,
        }
        if anthropic_tools:
            kwargs["tools"] = anthropic_tools
            # Prefer explicit tool_choice; fall back to "auto" so Claude always
            # considers tools rather than silently ignoring them.
            kwargs["tool_choice"] = tool_choice or {"type": "auto"}

        accumulated_text = ""
        tool_calls: List[Dict[str, Any]] = []
        content_blocks: List[Any] = []

        # Streaming via context manager.
        # Use event.type (stable string attribute) instead of type(event).__name__
        # (internal class name that can change across SDK versions).
        async with self._client.messages.stream(**kwargs) as stream:
            current_tool_id: Optional[str] = None
            current_tool_name: Optional[str] = None
            current_tool_input_str: str = ""

            async for event in stream:
                event_type = getattr(event, "type", None)

                if event_type == "content_block_start":
                    block = event.content_block
                    if block.type == "tool_use":
                        current_tool_id = block.id
                        current_tool_name = block.name
                        current_tool_input_str = ""

                elif event_type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        text = delta.text
                        accumulated_text += text
                        if on_token:
                            on_token(text)
                    elif delta.type == "input_json_delta":
                        current_tool_input_str += delta.partial_json

                elif event_type == "content_block_stop":
                    if current_tool_name is not None:
                        # Parse accumulated tool input JSON
                        import json
                        try:
                            tool_args = json.loads(current_tool_input_str) if current_tool_input_str else {}
                        except json.JSONDecodeError:
                            logger.warning(
                                "Failed to parse tool input JSON for %r: %r",
                                current_tool_name,
                                current_tool_input_str,
                            )
                            tool_args = {}

                        tool_calls.append({
                            "id": current_tool_id,
                            "name": current_tool_name,
                            "args": tool_args,
                        })
                        current_tool_id = None
                        current_tool_name = None
                        current_tool_input_str = ""

        # Build the full_response content list for message history
        final_message = await stream.get_final_message()
        full_response = final_message.content

        return accumulated_text, tool_calls, full_response

    async def generate(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.3,
    ) -> str:
        """Simple single-turn generation without streaming."""
        response = await self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        texts = [
            block.text for block in response.content
            if hasattr(block, "text")
        ]
        return "".join(texts)
