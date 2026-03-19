"""Provider factory — resolves provider names from config to provider instances."""

from __future__ import annotations

from typing import Any, Dict

from .stt.deepgram import DeepgramSTT
from .stt.whisper import WhisperSTT
from .llm.anthropic import AnthropicLLM
from .llm.openai import OpenAILLM
from .tts.elevenlabs import ElevenLabsTTS
from .tts.cartesia import CartesiaTTS
from .tts.deepgram import DeepgramTTS

_STT_PROVIDERS = {
    "deepgram": DeepgramSTT,
    "whisper": WhisperSTT,
}

_LLM_PROVIDERS = {
    "anthropic": AnthropicLLM,
    "openai": OpenAILLM,
}

_TTS_PROVIDERS = {
    "elevenlabs": ElevenLabsTTS,
    "cartesia": CartesiaTTS,
    "deepgram": DeepgramTTS,
}


def get_stt_provider(config: Dict[str, Any]):
    name = config.get("provider", "deepgram")
    cls = _STT_PROVIDERS.get(name)
    if cls is None:
        raise ValueError(f"Unknown STT provider: {name!r}. Available: {list(_STT_PROVIDERS)}")
    return cls(config)


def get_llm_provider(config: Dict[str, Any]):
    name = config.get("provider", "anthropic")
    cls = _LLM_PROVIDERS.get(name)
    if cls is None:
        raise ValueError(f"Unknown LLM provider: {name!r}. Available: {list(_LLM_PROVIDERS)}")
    return cls(config)


def get_tts_provider(config: Dict[str, Any]):
    name = config.get("provider", "elevenlabs")
    cls = _TTS_PROVIDERS.get(name)
    if cls is None:
        raise ValueError(f"Unknown TTS provider: {name!r}. Available: {list(_TTS_PROVIDERS)}")
    return cls(config)
