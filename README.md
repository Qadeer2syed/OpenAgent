# OpenAgent

An open-source framework for building enterprise voice AI agents that get better over time.

OpenAgent handles the full stack: real-time voice pipeline (STT → LLM → TTS), tool execution, policy-grounded responses, and a self-improvement loop that fine-tunes a local model on your call data — reducing cloud inference costs while improving resolution rates.

```
Customer call → STT → Agent (tools + policies) → TTS → Response
                              ↓
                      Call recorded + scored
                    ┌─────────┴──────────┐
                    ↓                    ↓
           Insights Pipeline      Self-improvement Loop
         (cluster → analyze       (fine-tune local model
          → recommend config       on best calls → lower
          changes → track KPI)     cloud cost over time)
```

---

## Features

- **Real-time voice pipeline** — Deepgram STT, Anthropic/OpenAI LLM, ElevenLabs/Cartesia TTS running in parallel with sentence-boundary streaming
- **Tool execution** — HTTP tools configured in YAML, with confirmation gates, context injection, and retry logic
- **Policy retrieval** — Markdown policies embedded and retrieved via ChromaDB at query time
- **Scenario routing** — Structured conversation flows with conditional transitions
- **Config versioning** — Draft → deploy → rollback with immutable snapshots
- **Insights pipeline** — Automatically fingerprints and K-means clusters friction calls, then uses an LLM to analyze each cluster, classify the fix type, draft a concrete config change (policy/scenario/rule), project its impact on your target KPI, and rank recommendations by estimated improvement — all on a configurable schedule
- **Self-improvement loop** — Composite call scoring (escalation + LLM judge), cloud distillation, QLoRA fine-tuning on all qualifying calls
- **Chat mode** — Full REST + WebSocket API for text-based deployments
- **Dashboard** — Next.js UI for managing scenarios, policies, rules, and monitoring
- **Pulse** — AI assistant for iterating on agent config from call insights

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         RUNTIME                                  │
│                                                                  │
│  WebSocket/REST → Orchestrator → AgentLoop ──────► LLM Provider │
│                        │              │        ┌── Cloud (Claude)│
│                        │         ToolExecutor  └── Local (QLoRA) │
│                        │              │                          │
│                   CallLogger      PolicyStore                    │
│                   (records +      (ChromaDB)                     │
│                    scoring)                                      │
└────────────────────────┬────────────────────────────────────────┘
                         │
              data/calls/{id}.json
              data/logs/calls.jsonl
                         │
           ┌─────────────┴──────────────┐
           ↓                            ↓
┌──────────────────────────┐  ┌─────────────────────────────────────────┐
│    INSIGHTS PIPELINE     │  │          SELF-IMPROVEMENT LOOP          │
│  (runs on a schedule)    │  │          openagent improve              │
│                          │  │                                         │
│  1. Collect friction     │  │  1. Filter: score_pending=false,        │
│     calls from window    │  │     score >= 0.8                        │
│  2. Fingerprint each     │  │  2. Include high-scored cloud calls     │
│     call with LLM        │  │     as distillation signal              │
│  3. K-means cluster by   │  │  3. QLoRA fine-tune (Qwen2.5-1.5B)    │
│     embedding similarity │  │     via unsloth                        │
│  4. Analyze each cluster │  │  4. Eval before/after → auto-promote   │
│     (root cause, pattern)│  │     if resolution rate improves        │
│  5. Classify fix type    │  └─────────────────────────────────────────┘
│     (policy/scenario/    │
│      rule/behavior)      │
│  6. Draft config change  │
│  7. Project KPI impact   │
│  8. Rank by delta        │
│  9. Track accuracy of    │
│     past recommendations │
│ 10. Publish to dashboard │
└──────────────────────────┘
```

### Call scoring

Every call gets a composite quality score after it ends:

| Component | Weight | How |
|---|---|---|
| Escalation score | 30% | Synchronous: 1.0 (no escalation), 0.85 (correct escalation), 0.0 (incorrect) |
| LLM judge score | 70% | Async: LLM reviews transcript, returns 0.0–1.0 |

While the judge is pending, `score_pending: true` is set on the record and the call is excluded from training data.

---

## Quickstart

### Prerequisites

- Python 3.11+
- `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`
- (Optional) `DEEPGRAM_API_KEY`, `ELEVENLABS_API_KEY` for voice

### Install

```bash
git clone https://github.com/your-org/openagent
cd openagent
pip install -e .
```

For fine-tuning (requires GPU):

```bash
pip install -e ".[training]"
```

### Set up environment

```bash
cp .env.example .env
# Edit .env — add at minimum ANTHROPIC_API_KEY
```

### Create a project

```bash
openagent init my-support-agent
cd my-support-agent
```

This scaffolds:
```
my-support-agent/
  config/
    agent.yaml       # agent name, LLM, voice, behavior settings
    tools.yaml       # HTTP tools the agent can call
    policies/        # markdown policy files
    scenarios/       # YAML conversation flows
    rules/           # JSON business rules
  data/
    calls/           # call records written here at runtime
    logs/            # calls.jsonl append-only log
```

### Ingest your knowledge base

```bash
openagent ingest
```

Embeds and indexes all policies and supporting docs into ChromaDB.

### Run in chat mode (no voice API keys needed)

```bash
openagent serve --mode chat
```

Then test via REST:

```bash
curl -X POST http://localhost:8080/api/chat/session
# → {"session_id": "abc123"}

curl -X POST http://localhost:8080/api/chat/message \
  -H "Content-Type: application/json" \
  -d '{"session_id": "abc123", "message": "I need a refund"}'
```

### Run in voice mode

```bash
openagent serve --mode voice
# WebSocket at ws://localhost:8080/ws/voice
# Twilio Media Streams at ws://localhost:8080/ws/twilio
```

### Deploy config changes

```bash
# Make changes to config/*.yaml
openagent deploy --label "add refund policy"

# Roll back if needed
openagent rollback
```

### Check status

```bash
openagent status
```

---

## Docker

The fastest way to run the full stack (API + dashboard) is with Docker Compose:

```bash
cp .env.example .env
# Edit .env with your API keys

docker compose up --build
```

- API:       http://localhost:8080
- Dashboard: http://localhost:3000

**Run API only:**

```bash
docker compose up api
```

**Custom API URL for the dashboard** (e.g. deployed behind a domain):

```bash
NEXT_PUBLIC_API_URL=https://api.yourdomain.com docker compose up --build
```

**Volume mounts** — the API container mounts three directories from your host:

| Host path | Container path | Purpose |
|---|---|---|
| `./config` | `/app/config` | Agent configuration (YAML files) |
| `./data` | `/app/data` | Call records, logs, ChromaDB |
| `./eval` | `/app/eval` | Eval scenarios |

Edit config files on the host and run `openagent deploy` inside the container (or via `docker compose exec api openagent deploy`) to go live without rebuilding the image.

---

## Dashboard

```bash
cd openagent/dashboard
npm install
npm run dev
# → http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL=http://localhost:8080` in `openagent/dashboard/.env.local`.

---

## Self-Improvement

After accumulating call data (default: 200 calls), run the improvement cycle:

```bash
openagent improve
```

This will:
1. Filter calls where `score_pending: false` and `score >= 0.8`
2. Include high-scored cloud calls as distillation signal
3. Fine-tune the local model (Qwen2.5-1.5B) via QLoRA on all qualifying calls
4. Evaluate before/after — auto-promote if resolution rate improves

To run training on a cloud GPU and serve locally:

```bash
# Upload call data
gsutil -m rsync -r data/calls/ gs://my-bucket/calls/

# On cloud instance
openagent improve

# Download checkpoint
gsutil -m rsync -r gs://my-bucket/checkpoints/ ./checkpoints/

# Update agent.yaml → llm.model: "checkpoints/iter-3" and deploy
openagent deploy
```

---

## Insights Pipeline

The insights pipeline runs automatically in the background while the agent is serving calls. It identifies what's causing failures and generates ranked, actionable config changes — without you having to dig through call logs manually.

**How it works:**

1. **Collect** — Loads all calls from a configurable time window (default: 7 days) and filters to "friction calls" — those that were escalated or scored below 0.75
2. **Fingerprint** — Sends each friction call to the LLM to extract a structured fingerprint: what the customer wanted, where the agent failed, and what was missing
3. **Cluster** — Embeds the fingerprints and runs K-means to group calls with similar failure patterns
4. **Analyze** — For each cluster, the LLM identifies the root cause, what went wrong, and what config element is missing or incorrect
5. **Classify** — Determines the fix type: `policy_gap`, `scenario_gap`, `rule_gap`, or `behavior_tuning`
6. **Draft** — Generates a concrete, ready-to-apply config change (a new policy snippet, scenario branch, rule condition, etc.)
7. **Project** — Estimates the KPI improvement if the recommendation is applied, calibrated against historical accuracy
8. **Rank** — Sorts recommendations by projected impact delta
9. **Track** — Monitors previously deployed recommendations and measures their actual KPI effect
10. **Publish** — Saves recommendations to the dashboard with status: `generated → staged → deployed`

**Target KPIs:** `deflection_rate` | `resolution_rate` | `escalation_rate` | `csat`

**Configuration in `agent.yaml`:**

```yaml
insights:
  enabled: true
  target_kpi: "deflection_rate"
  interval_minutes: 60     # how often the pipeline runs
  window_days: 7           # how far back to look
  num_clusters: 20         # max clusters to analyze
  min_cluster_size: 5      # ignore clusters smaller than this
```

**Run manually:**

```bash
openagent insights
```

Recommendations appear in the dashboard under the Insights tab, ranked by projected impact. From there you can stage a change, review the draft, and deploy it — all tracked so OpenAgent can measure whether the fix actually moved the KPI.

---

## Configuration reference

`config/agent.yaml`:

```yaml
name: "Acme Support"

llm:
  provider: "anthropic"        # anthropic | openai | local
  model: "claude-sonnet-4-6"   # set to checkpoint path to use fine-tuned local model

behavior:
  max_agentic_steps: 10
  escalation_triggers:
    - "customer requests human 3 times"
    - "agent fails to resolve after 5 tool calls"

improvement:
  enabled: true
  min_calls_before_training: 200
  score_threshold: 0.8
  base_model: "Qwen/Qwen2.5-1.5B-Instruct"
  llm_judge_enabled: true
  auto_promote: false
```

---

## CLI reference

| Command | Description |
|---|---|
| `openagent init <name>` | Scaffold a new agent project |
| `openagent ingest` | Embed and index policies/docs |
| `openagent serve` | Start the agent server |
| `openagent deploy` | Snapshot config and go live |
| `openagent rollback` | Revert to previous version |
| `openagent status` | Show version and pending drafts |
| `openagent test` | Run eval scenarios |
| `openagent insights` | Run the insights pipeline on call data |
| `openagent improve` | Run the fine-tuning pipeline |
| `openagent pulse` | Open the Pulse AI configurator |
| `openagent dashboard --summary` | Print metrics summary in terminal |

---

## API reference

All endpoints are prefixed with `/api`.

| Endpoint | Description |
|---|---|
| `GET /api/health` | Health check |
| `GET /api/status` | Deployment status |
| `POST /api/chat/session` | Create a chat session |
| `POST /api/chat/message` | Send a message, get a response |
| `DELETE /api/chat/session/{id}` | End a chat session |
| `GET /api/metrics` | Overall performance metrics |
| `GET /api/metrics/calls` | Recent call records |

**WebSocket endpoints:**

| Endpoint | Description |
|---|---|
| `ws://localhost:8080/ws/voice` | Raw audio (16kHz PCM) — direct WebSocket integration |
| `ws://localhost:8080/ws/twilio` | Twilio Media Streams — connect via TwiML |

---

## Running tests

```bash
pip install pytest
pytest tests/ -v
```

Tests cover composite scoring, async judge, training dataset filtering, and cloud distillation.

---

## Tech stack

| Layer | Technology |
|---|---|
| Runtime | Python 3.11, FastAPI, uvicorn, asyncio |
| LLM | Anthropic Claude, OpenAI (configurable) |
| STT | Deepgram nova-2, OpenAI Whisper |
| TTS | ElevenLabs, Cartesia |
| Embeddings | OpenAI text-embedding-3-small |
| Vector store | ChromaDB |
| Fine-tuning | QLoRA via unsloth, Qwen2.5-1.5B |
| Dashboard | Next.js 15, Radix UI, Tailwind CSS |
| Config | Pydantic v2, YAML |

---

## Production considerations

This framework is ready for prototyping and internal pilots. Before going to production with customer data:

- **Authentication** — no API key auth on endpoints currently
- **Session persistence** — chat sessions are in-memory (lost on restart)
- **Encryption at rest** — call records are plaintext JSON
- **Multi-tenancy** — all data shares one directory; no tenant isolation

---

## License

MIT
