"""Pydantic models for all OpenAgent config types."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field, field_validator


# ── Personality ──────────────────────────────────────────────────────────────

class PersonalityConfig(BaseModel):
    tone: str = "professional, warm, concise"
    greeting: str = "Hi, thanks for calling. How can I help you today?"
    max_response_sentences: int = 2


# ── LLM ─────────────────────────────────────────────────────────────────────

class LLMConfig(BaseModel):
    provider: Literal["anthropic", "openai", "local"] = "anthropic"
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 512
    temperature: float = 0.3


# ── Voice ────────────────────────────────────────────────────────────────────

class STTConfig(BaseModel):
    provider: Literal["deepgram", "whisper"] = "deepgram"
    model: str = "nova-2"
    language: str = "en-US"
    api_key: Optional[str] = None


class TTSConfig(BaseModel):
    provider: Literal["elevenlabs", "cartesia", "deepgram"] = "elevenlabs"
    voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    model: str = "eleven_turbo_v2"
    api_key: Optional[str] = None


class VoiceConfig(BaseModel):
    stt: STTConfig = Field(default_factory=STTConfig)
    tts: TTSConfig = Field(default_factory=TTSConfig)


# ── Behavior ─────────────────────────────────────────────────────────────────

class BehaviorConfig(BaseModel):
    max_agentic_steps: int = 10
    escalation_triggers: List[str] = Field(default_factory=list)
    confirmation_required: List[str] = Field(default_factory=list)
    always_do: List[str] = Field(default_factory=list)


# ── Policies ─────────────────────────────────────────────────────────────────

class PoliciesConfig(BaseModel):
    source: str = "config/policies/"
    embedding_model: str = "text-embedding-3-small"
    retrieval_top_k: int = 5


# ── Supporting Docs ───────────────────────────────────────────────────────────

class SupportingDocsConfig(BaseModel):
    source: str = "config/supporting_docs/"
    embedding_model: str = "text-embedding-3-small"


# ── Scenarios ────────────────────────────────────────────────────────────────

class ScenariosConfig(BaseModel):
    source: str = "config/scenarios/"
    fallback_behavior: Literal["freeform", "escalate"] = "freeform"


# ── Rules ────────────────────────────────────────────────────────────────────

class RulesConfig(BaseModel):
    source: str = "config/rules/"


# ── Context ──────────────────────────────────────────────────────────────────

class ContextConfig(BaseModel):
    max_tokens: int = 128000
    warning_threshold: float = 0.75
    critical_threshold: float = 0.90
    strategy: Literal["rolling_summary"] = "rolling_summary"


# ── Training/Improvement ─────────────────────────────────────────────────────

class TrainingConfig(BaseModel):
    method: Literal["qlora"] = "qlora"
    rank: int = 16
    alpha: int = 16
    learning_rate: float = 2e-4
    epochs: int = 2
    batch_size: int = 2


class ImprovementConfig(BaseModel):
    enabled: bool = True
    min_calls_before_training: int = 200
    score_threshold: float = 0.8
    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct"
    training: TrainingConfig = Field(default_factory=TrainingConfig)
    auto_promote: bool = False
    llm_judge_enabled: bool = True


# ── Insights ──────────────────────────────────────────────────────────────────

class InsightsConfig(BaseModel):
    enabled: bool = True
    interval_minutes: int = 30
    window_days: int = 7
    target_kpi: Literal[
        "deflection_rate", "resolution_rate", "escalation_rate", "csat"
    ] = "deflection_rate"
    min_cluster_size: int = 5
    num_clusters: int = 20
    fingerprint_model: str = "claude-haiku-4-5-20251001"


# ── Channels ─────────────────────────────────────────────────────────────────

class PhoneConfig(BaseModel):
    enabled: bool = False
    provider: Literal["twilio"] = "twilio"


class ChannelsConfig(BaseModel):
    voice: bool = True
    chat: bool = True
    websocket_port: int = 8080
    phone: PhoneConfig = Field(default_factory=PhoneConfig)


# ── Top-level AgentConfig ────────────────────────────────────────────────────

class AgentConfig(BaseModel):
    name: str
    description: str = ""
    personality: PersonalityConfig = Field(default_factory=PersonalityConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    behavior: BehaviorConfig = Field(default_factory=BehaviorConfig)
    policies: PoliciesConfig = Field(default_factory=PoliciesConfig)
    supporting_docs: SupportingDocsConfig = Field(default_factory=SupportingDocsConfig)
    scenarios: ScenariosConfig = Field(default_factory=ScenariosConfig)
    rules: RulesConfig = Field(default_factory=RulesConfig)
    context: ContextConfig = Field(default_factory=ContextConfig)
    improvement: ImprovementConfig = Field(default_factory=ImprovementConfig)
    insights: InsightsConfig = Field(default_factory=InsightsConfig)
    channels: ChannelsConfig = Field(default_factory=ChannelsConfig)


# ── Tools config ─────────────────────────────────────────────────────────────

class ToolParameterSchema(BaseModel):
    type: str
    required: bool = False
    description: Optional[str] = None
    enum: Optional[List[str]] = None


class ToolConfig(BaseModel):
    name: str
    description: str
    trigger: Literal["on_call_start", "on_demand", "builtin", "mock"] = "on_demand"
    type: Optional[str] = None
    endpoint: Optional[str] = None
    method: Optional[Literal["GET", "POST", "PUT", "PATCH", "DELETE"]] = None
    auth: Optional[str] = None
    auth_token: Optional[str] = None
    injects_context: bool = False
    depends_on: Optional[str] = None
    requires_confirmation: bool = False
    cache_ttl: Optional[int] = None
    mock_data_file: Optional[str] = None
    parameters: Dict[str, ToolParameterSchema] = Field(default_factory=dict)
    response_mapping: Dict[str, str] = Field(default_factory=dict)

    @field_validator("trigger", mode="before")
    @classmethod
    def normalize_trigger(cls, v: Any) -> str:
        if v is None:
            return "on_demand"
        return v


class ToolsConfig(BaseModel):
    tools: List[ToolConfig] = Field(default_factory=list)


# ── Scenario YAML models ──────────────────────────────────────────────────────

class ScenarioTransition(BaseModel):
    condition: str
    goto: Optional[str] = None
    action: Optional[str] = None
    retry: Optional[int] = None
    fallback: Optional[str] = None


class ScenarioStep(BaseModel):
    id: str
    say: Optional[str] = None
    type: Optional[str] = None
    tool: Optional[str] = None
    tools: List[str] = Field(default_factory=list)
    supporting_docs: List[str] = Field(default_factory=list)
    transitions: List[ScenarioTransition] = Field(default_factory=list)


class ScenarioConfig(BaseModel):
    name: str
    description: str = ""
    trigger: str
    steps: List[ScenarioStep] = Field(default_factory=list)


# ── Rule JSON models ──────────────────────────────────────────────────────────

class RuleCondition(BaseModel):
    model_config = {"extra": "allow"}


class RuleEntry(BaseModel):
    condition: Dict[str, Any]
    result: Dict[str, Any]


class RuleFile(BaseModel):
    name: str
    description: str = ""
    rules: List[RuleEntry] = Field(default_factory=list)
    default: Dict[str, Any] = Field(default_factory=dict)
