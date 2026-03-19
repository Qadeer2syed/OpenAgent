"""Abstract base class for all Speech-to-Text providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Optional


class STTProvider(ABC):
    """Interface for all Speech-to-Text providers."""

    @abstractmethod
    async def start(
        self,
        on_partial: Callable[[str], None],
        on_final: Callable[[str], None],
    ) -> None:
        """Open streaming connection. Registers callbacks for partial/final transcripts."""
        ...

    @abstractmethod
    async def send_audio(self, chunk: bytes) -> None:
        """Send a raw audio chunk for transcription."""
        ...

    @abstractmethod
    async def stop(self) -> None:
        """Close the streaming connection and flush any remaining audio."""
        ...
