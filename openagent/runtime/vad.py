"""Voice Activity Detection — detects when a user starts/stops speaking."""

from __future__ import annotations

import asyncio
import logging
import struct
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# RMS energy threshold for speech detection (tune per environment)
_DEFAULT_ENERGY_THRESHOLD = 0.01
_SILENCE_FRAMES_TO_END = 30  # ~600ms at 50fps
_MIN_SPEECH_FRAMES = 5        # require at least 5 frames before triggering speech start


class VAD:
    """
    Energy-based Voice Activity Detection.

    Detects when the user starts speaking (fires on_speech_start)
    and when they've been silent long enough to indicate turn-end
    (fires on_speech_end).

    Used by the orchestrator to detect interruptions and manage turn-taking.
    For production, replace with a proper VAD model (Silero VAD, WebRTC VAD).
    """

    def __init__(
        self,
        on_speech_start: Optional[Callable[[], None]] = None,
        on_speech_end: Optional[Callable[[], None]] = None,
        energy_threshold: float = _DEFAULT_ENERGY_THRESHOLD,
        sample_rate: int = 16000,
        frame_size: int = 320,  # 20ms at 16kHz
    ):
        self._on_speech_start = on_speech_start
        self._on_speech_end = on_speech_end
        self._energy_threshold = energy_threshold
        self._sample_rate = sample_rate
        self._frame_size = frame_size

        self._is_speaking = False
        self._silence_frames = 0
        self._speech_frames = 0

    def process_chunk(self, audio_bytes: bytes) -> bool:
        """
        Process an audio chunk and update speech state.
        Returns True if speech is currently active.
        """
        energy = self._compute_energy(audio_bytes)
        is_voice = energy > self._energy_threshold

        if is_voice:
            self._silence_frames = 0
            self._speech_frames += 1

            if not self._is_speaking and self._speech_frames >= _MIN_SPEECH_FRAMES:
                self._is_speaking = True
                if self._on_speech_start:
                    self._on_speech_start()
                logger.debug(f"VAD: speech start (energy={energy:.4f})")
        else:
            self._speech_frames = 0
            if self._is_speaking:
                self._silence_frames += 1
                if self._silence_frames >= _SILENCE_FRAMES_TO_END:
                    self._is_speaking = False
                    self._silence_frames = 0
                    if self._on_speech_end:
                        self._on_speech_end()
                    logger.debug("VAD: speech end (silence threshold reached)")

        return self._is_speaking

    @staticmethod
    def _compute_energy(audio_bytes: bytes) -> float:
        """Compute RMS energy of a PCM16 audio chunk."""
        if len(audio_bytes) < 2:
            return 0.0
        # Interpret as 16-bit signed PCM
        num_samples = len(audio_bytes) // 2
        try:
            samples = struct.unpack(f"<{num_samples}h", audio_bytes[:num_samples * 2])
        except struct.error:
            return 0.0
        if not samples:
            return 0.0
        # Normalize to [-1, 1] and compute RMS
        max_val = 32768.0
        rms = (sum((s / max_val) ** 2 for s in samples) / num_samples) ** 0.5
        return rms

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    def reset(self) -> None:
        self._is_speaking = False
        self._silence_frames = 0
        self._speech_frames = 0
