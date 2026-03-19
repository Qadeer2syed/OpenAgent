import type {
  AgentConfig,
  CallRecord,
  DeployResponse,
  EvalScenario,
  HealthResponse,
  InsightsStatus,
  MetricsResponse,
  PolicyContent,
  PolicyFile,
  Recommendation,
  RollbackResponse,
  RuleContent,
  RuleFile,
  Scenario,
  ScenarioSummary,
  StatusResponse,
  SupportingDoc,
  ToolConfig,
} from "./types";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

async function apiFetch<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const url = `${BASE_URL}${path}`;
  const res = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body?.detail ?? detail;
    } catch {
      // ignore parse errors
    }
    throw new Error(`API error ${res.status}: ${detail}`);
  }

  // 204 No Content
  if (res.status === 204) return undefined as T;

  return res.json() as Promise<T>;
}

// ── Health / Status ───────────────────────────────────────────────────────────

export const fetchHealth = (): Promise<HealthResponse> =>
  apiFetch("/api/health");

export const fetchStatus = (): Promise<StatusResponse> =>
  apiFetch("/api/status");

// ── Metrics ───────────────────────────────────────────────────────────────────

export const fetchMetrics = (): Promise<MetricsResponse> =>
  apiFetch("/api/metrics");

export const fetchCalls = (limit = 100): Promise<CallRecord[]> =>
  apiFetch(`/api/metrics/calls?limit=${limit}`);

// ── Agent Config ──────────────────────────────────────────────────────────────

export const fetchAgentConfig = (): Promise<AgentConfig> =>
  apiFetch("/api/config/agent");

export const updateAgentConfig = (
  data: Partial<AgentConfig>,
): Promise<AgentConfig> =>
  apiFetch("/api/config/agent", {
    method: "PUT",
    body: JSON.stringify({ data }),
  });

// ── Tools ─────────────────────────────────────────────────────────────────────

export const fetchTools = (): Promise<ToolConfig[]> =>
  apiFetch("/api/config/tools");

// ── Scenarios ─────────────────────────────────────────────────────────────────

export const fetchScenarios = (): Promise<ScenarioSummary[]> =>
  apiFetch("/api/config/scenarios");

export const fetchScenario = (slug: string): Promise<Scenario> =>
  apiFetch(`/api/config/scenarios/${encodeURIComponent(slug)}`);

export const updateScenario = (
  slug: string,
  data: Partial<Scenario>,
): Promise<Scenario> =>
  apiFetch(`/api/config/scenarios/${encodeURIComponent(slug)}`, {
    method: "PUT",
    body: JSON.stringify({ data }),
  });

// ── Policies ──────────────────────────────────────────────────────────────────

export const fetchPolicies = (): Promise<PolicyFile[]> =>
  apiFetch("/api/config/policies");

export const fetchPolicyContent = (filename: string): Promise<PolicyContent> =>
  apiFetch(`/api/config/policies/${encodeURIComponent(filename)}`);

// ── Rules ─────────────────────────────────────────────────────────────────────

export const fetchRules = (): Promise<RuleFile[]> =>
  apiFetch("/api/config/rules");

export const fetchRuleContent = (name: string): Promise<RuleContent> =>
  apiFetch(`/api/config/rules/${encodeURIComponent(name)}`);

// ── Supporting Docs ───────────────────────────────────────────────────────────

export const fetchSupportingDocs = (): Promise<SupportingDoc[]> =>
  apiFetch("/api/config/supporting-docs");

// ── Deploy / Rollback ─────────────────────────────────────────────────────────

export const deployAgent = (): Promise<DeployResponse> =>
  apiFetch("/api/config/deploy", { method: "POST" });

export const rollbackAgent = (): Promise<RollbackResponse> =>
  apiFetch("/api/config/rollback", { method: "POST" });

// ── Pulse ─────────────────────────────────────────────────────────────────────

export interface PulseChatResponse {
  reply: string
  session_id: string
}

export type PulseEvent =
  | { type: "tool_call";   tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; tool: string; result: unknown }
  | { type: "text";        content: string }
  | { type: "error";       content: string }

export async function pulseChat(message: string, sessionId = "default"): Promise<PulseChatResponse> {
  return apiFetch<PulseChatResponse>("/api/pulse/chat", {
    method: "POST",
    body: JSON.stringify({ message, session_id: sessionId }),
  })
}

/**
 * Stream Pulse events via SSE. Calls onEvent for each event until [DONE].
 * Uses the /api/pulse/stream endpoint (POST + text/event-stream response).
 */
export async function pulseStream(
  message: string,
  onEvent: (event: PulseEvent) => void,
  sessionId = "default",
): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/pulse/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
  })

  if (!res.ok) {
    let detail = res.statusText
    try { detail = (await res.json())?.detail ?? detail } catch { /* ignore */ }
    throw new Error(`API error ${res.status}: ${detail}`)
  }

  const reader = res.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ""

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split("\n")
    buffer = lines.pop() ?? ""
    for (const line of lines) {
      if (!line.startsWith("data: ")) continue
      const data = line.slice(6).trim()
      if (data === "[DONE]") return
      try { onEvent(JSON.parse(data) as PulseEvent) } catch { /* ignore malformed */ }
    }
  }
}

export async function pulseReset(sessionId = "default"): Promise<void> {
  await apiFetch("/api/pulse/reset", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId }),
  })
}

// ── Insights ──────────────────────────────────────────────────────────────────

export const fetchInsightsRecommendations = (): Promise<Recommendation[]> =>
  apiFetch("/api/insights/recommendations")

export const fetchInsightsStatus = (): Promise<InsightsStatus> =>
  apiFetch("/api/insights/status")

export const applyInsightsRecommendation = (cluster_id: string): Promise<Recommendation> =>
  apiFetch("/api/insights/apply", {
    method: "POST",
    body: JSON.stringify({ cluster_id }),
  })

export const runInsightsPipeline = (kpi?: string): Promise<void> =>
  apiFetch("/api/insights/run", {
    method: "POST",
    body: JSON.stringify({ kpi }),
  })

// ── SWR Keys (for cache invalidation) ────────────────────────────────────────

export const SWR_KEYS = {
  health: "/api/health",
  status: "/api/status",
  metrics: "/api/metrics",
  calls: "/api/metrics/calls",
  agent: "/api/config/agent",
  tools: "/api/config/tools",
  scenarios: "/api/config/scenarios",
  scenario: (slug: string) => `/api/config/scenarios/${slug}`,
  policies: "/api/config/policies",
  policy: (filename: string) => `/api/config/policies/${filename}`,
  rules: "/api/config/rules",
  rule: (name: string) => `/api/config/rules/${name}`,
  supportingDocs: "/api/config/supporting-docs",
  insightsRecommendations: "/api/insights/recommendations",
  insightsStatus: "/api/insights/status",
} as const;
