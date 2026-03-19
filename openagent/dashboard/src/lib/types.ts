// ── Agent / Status ────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string;
  agent: string;
  version: string | null;
}

export interface DraftChange {
  file: string;
  status: "added" | "modified" | "deleted";
}

export interface StatusResponse {
  agent: string;
  live_version: number | null;
  draft_changes: DraftChange[];
  active_voice_sessions: number;
}

// ── Metrics ───────────────────────────────────────────────────────────────────

export interface MetricsResponse {
  total_calls: number;
  resolution_rate: number;
  avg_handle_time_s: number;
  escalation_rate: number;
  avg_turns: number;
  tool_usage: Record<string, number>;
  scenario_distribution: Record<string, number>;
  [key: string]: unknown;
}

export interface CallRecord {
  call_id: string;
  session_id?: string;
  started_at: string;
  ended_at?: string;
  duration_s?: number;
  resolved: boolean;
  escalated: boolean;
  score_pending?: boolean;
  scenario?: string;
  turns: number;
  outcome?: string;
  [key: string]: unknown;
}

// ── Agent Config ──────────────────────────────────────────────────────────────

export interface PersonalityConfig {
  tone: string;
  greeting: string;
  max_response_sentences: number;
}

export interface LLMConfig {
  provider: "anthropic" | "openai" | "local";
  model: string;
  max_tokens: number;
  temperature: number;
  local_model?: string;
}

export interface STTConfig {
  provider: "deepgram" | "whisper";
  model: string;
  language: string;
}

export interface TTSConfig {
  provider: "elevenlabs" | "cartesia";
  voice_id: string;
  model: string;
}

export interface VoiceConfig {
  stt: STTConfig;
  tts: TTSConfig;
}

export interface BehaviorConfig {
  max_agentic_steps: number;
  escalation_triggers: string[];
  confirmation_required: string[];
  always_do: string[];
}

export interface AgentConfig {
  name: string;
  description: string;
  personality: PersonalityConfig;
  llm: LLMConfig;
  voice: VoiceConfig;
  behavior: BehaviorConfig;
  [key: string]: unknown;
}

// ── Tools ─────────────────────────────────────────────────────────────────────

export interface ToolParameterSchema {
  type: string;
  required: boolean;
  description?: string;
  enum?: string[];
}

export interface ToolConfig {
  name: string;
  description: string;
  trigger: "on_call_start" | "on_demand" | "builtin" | "mock";
  type?: string;
  endpoint?: string;
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  auth?: string;
  injects_context?: boolean;
  requires_confirmation?: boolean;
  cache_ttl?: number;
  parameters?: Record<string, ToolParameterSchema>;
  response_mapping?: Record<string, string>;
}

// ── Scenarios ─────────────────────────────────────────────────────────────────

export interface ScenarioSummary {
  name: string;
  filename: string;
  slug: string;
  trigger: string;
  description: string;
  step_count: number;
}

export interface Transition {
  condition: string;
  goto?: string;
  action?: string;
  retry?: number;
  fallback?: string;
}

export interface Step {
  id: string;
  say?: string;
  tools?: string[];
  supporting_docs?: string[];
  transitions: Transition[];
  type?: string;
  tool?: string;
}

export interface Scenario {
  name: string;
  description: string;
  trigger: string;
  steps: Step[];
  _slug?: string;
}

// ── Policies ──────────────────────────────────────────────────────────────────

export interface PolicyFile {
  filename: string;
  size_kb: number;
  last_modified: string;
}

export interface PolicyContent {
  filename: string;
  content: string;
}

// ── Rules ─────────────────────────────────────────────────────────────────────

export interface RuleFile {
  filename: string;
  name: string;
  size_kb: number;
  last_modified: string;
}

export interface RuleEntry {
  condition: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface RuleContent {
  name: string;
  description: string;
  rules: RuleEntry[];
  default: Record<string, unknown>;
}

// ── Supporting Docs ───────────────────────────────────────────────────────────

export interface SupportingDoc {
  filename: string;
  size_kb: number;
  last_modified: string;
  extension: string;
}

// ── Deploy ────────────────────────────────────────────────────────────────────

export interface DeployResponse {
  status: string;
  version: number;
  deployed_at: string;
}

export interface RollbackResponse {
  status: string;
  version: number;
  rolled_back_at: string;
}

// ── Eval ──────────────────────────────────────────────────────────────────────

export interface EvalScenario {
  id: string;
  category: string;
  difficulty: "easy" | "medium" | "hard";
  conversation: Array<{ role: string; content: string }>;
  expected_actions: string[];
  correct_outcome: string;
  edge_case: string;
}

// ── Insights ──────────────────────────────────────────────────────────────────

interface RecommendationBase {
  cluster_id: string
  run_id: string
  target_kpi: string
  cluster_label: string
  problem_description: string
  what_went_wrong: string
  missing_element: string
  cluster_size: number
  friction_share: number
  example_call_ids: string[]
  projected_impact: {
    kpi: string
    delta: number
    delta_pct: string
    confidence: number
    historically_calibrated: boolean
  }
  status: "generated" | "staged" | "deployed" | "measuring" | "validated" | "underperformed"
  generated_at: string
  staged_at: string | null
  deployed_at: string | null
  baseline_kpi_rate: number | null
  actual_delta: number | null
  accuracy: number | null
}

export interface ActionableRecommendation extends RecommendationBase {
  type: "knowledge_gap" | "policy_modification" | "workflow_gap" | "rule_error"
  file_path: string
  action: "create" | "edit"
  draft: {
    content: string
    is_new_file: boolean
    original_content: string | null
  }
}

export interface ModelFailureRecommendation extends RecommendationBase {
  type: "model_failure"
  status: "generated"
  file_path: null
  action: null
  draft: null
}

export type Recommendation = ActionableRecommendation | ModelFailureRecommendation

export interface InsightsStatus {
  watcher: {
    status: "running" | "idle" | "error"
    enabled: boolean
    last_run_at: string | null
    next_run_at: string | null
    last_error: string | null
  }
  target_kpi: string
  kpi_baselines: {
    deflection_rate: number | null
    resolution_rate: number | null
    escalation_rate: number | null
    csat: number | null
  }
  baselines_computed_at: string | null
}
