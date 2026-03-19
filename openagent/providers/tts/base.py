"""Abstract base class for all Text-to-Speech providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import AsyncIterator, Callable, Optional


class TTSProvider(ABC):
    """Interface for all Text-to-Speech providers."""

    @abstractmethod
    async def speak(
        self,
        text: str,
        on_audio: Optional[Callable[[bytes], None]] = None,
    ) -> bytes:
        """
        Synthesize text to speech.

        Args:
            text: The text to speak.
            on_audio: Optional callback fired with each audio chunk as it arrives.
                      Enables streaming playback — TTS speaks while generating.

        Returns:
            The complete audio bytes (PCM or encoded, depending on provider).
        """
        ...

    @abstractmethod
    def cancel(self) -> None:
        """
        Cancel any in-progress synthesis immediately.
        Called when the user interrupts the agent mid-sentence.
        """
        ...
