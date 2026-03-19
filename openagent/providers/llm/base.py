"""Abstract base class for all LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Tuple


class LLMProvider(ABC):
    """Interface for all LLM providers."""

    @abstractmethod
    async def call(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, List[Dict[str, Any]], Any]:
        """
        Execute an LLM call with optional streaming and tool use.

        Args:
            system: System prompt text.
            messages: Conversation history [{role, content}, ...].
            tools: Tool schemas in provider format.
            on_token: Callback fired for each text token (enables streaming to TTS).

        Returns:
            (final_text, tool_calls, full_response)
            - final_text: The accumulated text of the assistant's response.
            - tool_calls: List of tool call dicts [{id, name, args}, ...].
            - full_response: The raw provider response (for appending to messages).
        """
        ...

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.3,
    ) -> str:
        """Simple single-turn text generation (used by eval scenario generator, Pulse)."""
        ...
