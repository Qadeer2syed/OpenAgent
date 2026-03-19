"use client"

import * as React from "react"
import {
  Sparkles,
  RotateCcw,
  Send,
  ChevronDown,
  ChevronRight,
  Wrench,
  CheckCircle2,
  Loader2,
} from "lucide-react"
import { pulseStream, pulseReset, type PulseEvent } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/Button"

// ── Types ─────────────────────────────────────────────────────────────────────

interface ToolStep {
  tool: string
  args: Record<string, unknown>
  result?: unknown
  status: "running" | "done" | "error"
}

interface Message {
  role: "user" | "pulse" | "system"
  content?: string       // final text from pulse, or user input, or error text
  steps?: ToolStep[]     // tool call trace (pulse messages only)
  timestamp: Date
  isLoading?: boolean    // true while stream is in flight
}

// ── Suggestions ───────────────────────────────────────────────────────────────

const SUGGESTIONS = [
  "What's causing the most escalations this week?",
  "Show me the top 5 failure patterns",
  "Draft a policy update for voice channel refunds",
  "Why did we escalate calls yesterday?",
]

// ── Markdown renderer ─────────────────────────────────────────────────────────

function renderMarkdown(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**"))
      return <strong key={i}>{part.slice(2, -2)}</strong>
    if (part.startsWith("`") && part.endsWith("`"))
      return (
        <code key={i} className="bg-muted px-1 py-0.5 rounded text-xs font-mono">
          {part.slice(1, -1)}
        </code>
      )
    return part.split("\n").map((line, j, arr) => (
      <React.Fragment key={`${i}-${j}`}>
        {line}
        {j < arr.length - 1 && <br />}
      </React.Fragment>
    ))
  })
}

// ── Diff block ────────────────────────────────────────────────────────────────

function hasDiff(content: string): boolean {
  return content.split("\n").some(
    (l) => l.startsWith("+++") || l.startsWith("---") || l.startsWith("@@")
  )
}

function DiffBlock({ content, onDismiss }: { content: string; onDismiss: () => void }) {
  const [accepted, setAccepted] = React.useState(false)

  function lineColor(line: string): string {
    if (line.startsWith("+")) return "text-emerald-400"
    if (line.startsWith("-")) return "text-red-400"
    if (line.startsWith("@@")) return "text-blue-400"
    return "text-slate-300"
  }

  return (
    <div className="mt-2 rounded-xl overflow-hidden border border-slate-700">
      <pre className="bg-slate-900 p-4 font-mono text-xs overflow-x-auto">
        {content.split("\n").map((line, i) => (
          <div key={i} className={lineColor(line)}>{line}</div>
        ))}
      </pre>
      {!accepted ? (
        <div className="flex items-center gap-2 bg-slate-800 px-4 py-2.5 border-t border-slate-700">
          <Button
            size="sm"
            className="h-7 px-3 text-xs bg-emerald-600 hover:bg-emerald-700 text-white"
            onClick={() => setAccepted(true)}
          >
            Accept change
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-3 text-xs text-slate-300 hover:text-white hover:bg-slate-700"
            onClick={onDismiss}
          >
            Dismiss
          </Button>
        </div>
      ) : (
        <div className="bg-slate-800 px-4 py-2.5 border-t border-slate-700">
          <span className="text-xs text-emerald-400 font-medium">Change accepted</span>
        </div>
      )}
    </div>
  )
}

// ── Tool step card ─────────────────────────────────────────────────────────────

const TOOL_LABELS: Record<string, string> = {
  get_metrics:          "Loading metrics",
  get_failure_patterns: "Analyzing failure patterns",
  get_escalation_analysis: "Analyzing escalations",
  list_config_files:    "Listing config files",
  read_config_file:     "Reading config file",
  propose_edit:         "Drafting edit",
  apply_proposed_change:"Applying change",
  analyze_call:         "Analyzing call",
}

function toolLabel(tool: string, args: Record<string, unknown>): string {
  const base = TOOL_LABELS[tool] ?? tool
  if (args.path) return `${base} — ${args.path}`
  if (args.call_id) return `${base} — ${args.call_id}`
  if (args.subdir) return `${base} — ${args.subdir}`
  return base
}

function ToolStepCard({ step }: { step: ToolStep }) {
  const [open, setOpen] = React.useState(false)
  const hasResult = step.result !== undefined && step.status !== "running"
  const resultStr = hasResult
    ? typeof step.result === "string"
      ? step.result
      : JSON.stringify(step.result, null, 2)
    : ""

  return (
    <div className="flex items-start gap-2 py-1">
      {/* Status icon */}
      <div className="mt-0.5 shrink-0">
        {step.status === "running" ? (
          <Loader2 className="h-3.5 w-3.5 text-violet-400 animate-spin" />
        ) : step.status === "error" ? (
          <Wrench className="h-3.5 w-3.5 text-red-400" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
        )}
      </div>

      <div className="flex-1 min-w-0">
        {/* Tool label + expand toggle */}
        <button
          onClick={() => hasResult && setOpen((o) => !o)}
          className={cn(
            "flex items-center gap-1 text-xs font-mono text-left w-full",
            hasResult ? "cursor-pointer hover:text-foreground" : "cursor-default",
            step.status === "running" ? "text-violet-500" : "text-muted-foreground"
          )}
        >
          <Wrench className="h-3 w-3 shrink-0" />
          <span className="truncate">{toolLabel(step.tool, step.args)}</span>
          {hasResult && (
            open
              ? <ChevronDown className="h-3 w-3 shrink-0 ml-auto" />
              : <ChevronRight className="h-3 w-3 shrink-0 ml-auto" />
          )}
        </button>

        {/* Expanded result */}
        {open && hasResult && (
          <pre className="mt-1.5 bg-muted/60 rounded-lg p-2.5 text-xs font-mono overflow-x-auto text-muted-foreground max-h-48 overflow-y-auto">
            {resultStr}
          </pre>
        )}
      </div>
    </div>
  )
}

// ── Message bubble ─────────────────────────────────────────────────────────────

function MessageBubble({
  message,
  onDismissDiff,
}: {
  message: Message
  onDismissDiff?: () => void
}) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end mb-4">
        <div className="bg-violet-600 text-white rounded-2xl rounded-tr-sm px-4 py-3 max-w-[75%] text-sm leading-relaxed">
          {message.content}
        </div>
      </div>
    )
  }

  if (message.role === "system") {
    return (
      <div className="flex justify-center mb-4">
        <div className="bg-destructive/10 text-destructive rounded-xl px-4 py-2 text-xs max-w-[80%]">
          {message.content}
        </div>
      </div>
    )
  }

  // Pulse message
  const steps = message.steps ?? []
  const hasSteps = steps.length > 0
  const isDiff = message.content ? hasDiff(message.content) : false

  return (
    <div className="flex items-start gap-3 mb-4">
      {/* Avatar */}
      <div className="h-7 w-7 rounded-full bg-violet-600 flex items-center justify-center shrink-0 mt-0.5 shadow-sm shadow-violet-600/30">
        <Sparkles className="h-3.5 w-3.5 text-white" />
      </div>

      <div className="flex-1 min-w-0 space-y-1.5">
        {/* Loading state */}
        {message.isLoading && !hasSteps && (
          <div className="inline-flex items-center gap-2 bg-violet-100 text-violet-700 text-xs px-3 py-1.5 rounded-full animate-pulse">
            <Sparkles className="h-3 w-3" />
            Pulse is thinking...
          </div>
        )}

        {/* Tool trace — shown as steps build up */}
        {hasSteps && (
          <div className="bg-white border border-border rounded-2xl rounded-tl-sm px-4 py-3 max-w-[80%] shadow-sm">
            <p className="text-xs text-muted-foreground font-medium mb-2 flex items-center gap-1.5">
              <Wrench className="h-3 w-3" />
              Working…
            </p>
            <div className="space-y-0.5">
              {steps.map((step, i) => (
                <ToolStepCard key={i} step={step} />
              ))}
            </div>
          </div>
        )}

        {/* Final text response */}
        {message.content && !isDiff && (
          <div className="bg-white border border-border rounded-2xl rounded-tl-sm px-4 py-3 max-w-[80%] shadow-sm text-sm text-foreground/90 leading-relaxed">
            {renderMarkdown(message.content)}
          </div>
        )}

        {/* Diff response */}
        {message.content && isDiff && (
          <div className="bg-white border border-border rounded-2xl rounded-tl-sm px-4 py-3 max-w-[80%] shadow-sm text-sm">
            <p className="text-foreground/80 text-xs mb-2 font-medium">Proposed change:</p>
            <DiffBlock content={message.content} onDismiss={onDismissDiff ?? (() => {})} />
          </div>
        )}
      </div>
    </div>
  )
}

// ── Suggestion cards ───────────────────────────────────────────────────────────

function SuggestionCards({ onSelect }: { onSelect: (text: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center h-full px-8 py-12">
      <div className="h-14 w-14 rounded-full bg-violet-100 flex items-center justify-center mb-4 shadow-sm">
        <Sparkles className="h-7 w-7 text-violet-600" />
      </div>
      <h2 className="text-lg font-semibold text-foreground mb-1">Ask Pulse</h2>
      <p className="text-sm text-muted-foreground mb-8 text-center max-w-sm">
        Pulse understands your agent config, call data, and policies. Ask it anything.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-xl">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            onClick={() => onSelect(s)}
            className="border rounded-xl p-4 text-left text-sm text-foreground/80 hover:border-violet-300 hover:bg-violet-50 cursor-pointer transition-all duration-150 hover:text-foreground"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  )
}

// ── Main page ──────────────────────────────────────────────────────────────────

export default function PulsePage() {
  const [messages, setMessages] = React.useState<Message[]>([])
  const [input, setInput] = React.useState("")
  const [isLoading, setIsLoading] = React.useState(false)
  const [dismissedDiffs, setDismissedDiffs] = React.useState<Set<number>>(new Set())
  const messagesEndRef = React.useRef<HTMLDivElement>(null)
  const textareaRef = React.useRef<HTMLTextAreaElement>(null)

  React.useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  React.useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = "48px"
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [input])

  async function sendMessage(text: string) {
    if (!text.trim() || isLoading) return

    const userMsg: Message = { role: "user", content: text.trim(), timestamp: new Date() }
    // Pulse placeholder — steps and content fill in as SSE events arrive
    const pulseMsg: Message = { role: "pulse", steps: [], timestamp: new Date(), isLoading: true }

    setMessages((prev) => [...prev, userMsg, pulseMsg])
    setInput("")
    setIsLoading(true)

    const pulseMsgIndex = messages.length + 1 // index in the array after we set it

    try {
      await pulseStream(text.trim(), (event: PulseEvent) => {
        setMessages((prev) => {
          const updated = [...prev]
          // The pulse message is always the last item
          const idx = updated.length - 1
          const msg = { ...updated[idx] }

          if (event.type === "tool_call") {
            const newStep: ToolStep = {
              tool: event.tool,
              args: event.args,
              status: "running",
            }
            msg.steps = [...(msg.steps ?? []), newStep]
          } else if (event.type === "tool_result") {
            // Find the matching running step and mark it done
            msg.steps = (msg.steps ?? []).map((s) =>
              s.tool === event.tool && s.status === "running"
                ? { ...s, result: event.result, status: "done" as const }
                : s
            )
          } else if (event.type === "text") {
            msg.content = event.content
            msg.isLoading = false
          } else if (event.type === "error") {
            msg.content = `Error: ${event.content}`
            msg.isLoading = false
          }

          updated[idx] = msg
          return updated
        })
      })
    } catch (e: unknown) {
      const errMsg = e instanceof Error ? e.message : "Something went wrong"
      setMessages((prev) => {
        const updated = [...prev]
        const idx = updated.length - 1
        updated[idx] = { role: "system", content: `Error: ${errMsg}`, timestamp: new Date() }
        return updated
      })
    } finally {
      // Ensure isLoading is cleared even if no text event arrived
      setMessages((prev) => {
        const updated = [...prev]
        const idx = updated.length - 1
        if (updated[idx]?.isLoading) {
          updated[idx] = { ...updated[idx], isLoading: false }
        }
        return updated
      })
      setIsLoading(false)
    }
  }

  async function handleClear() {
    try { await pulseReset() } catch { /* ignore */ }
    setMessages([])
    setDismissedDiffs(new Set())
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 bg-gradient-to-r from-violet-950 to-slate-900 h-20 shrink-0">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-violet-500/20 border border-violet-400/30 flex items-center justify-center shadow-lg shadow-violet-900/40">
            <Sparkles className="h-5 w-5 text-violet-300" />
          </div>
          <div>
            <h1 className="text-white font-semibold text-base leading-tight">Pulse</h1>
            <p className="text-violet-300/70 text-xs">AI agent configurator · ReAct</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-white/30 hidden sm:block">Session: default</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleClear}
            className="text-white/70 hover:text-white hover:bg-white/10 gap-1.5 text-xs h-8"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Clear
          </Button>
        </div>
      </div>

      {/* Chat area */}
      <div className="flex-1 overflow-y-auto bg-gradient-to-b from-slate-50 to-white scrollbar-thin">
        {messages.length === 0 ? (
          <SuggestionCards onSelect={(s) => sendMessage(s)} />
        ) : (
          <div className="max-w-3xl mx-auto px-6 py-6">
            {messages.map((msg, i) =>
              !dismissedDiffs.has(i) ? (
                <MessageBubble
                  key={i}
                  message={msg}
                  onDismissDiff={() =>
                    setDismissedDiffs((prev) => new Set([...prev, i]))
                  }
                />
              ) : null
            )}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Input area */}
      <div className="shrink-0 bg-white border-t border-border px-6 py-4">
        <div className="max-w-3xl mx-auto">
          <div className="flex items-end gap-3">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isLoading}
              placeholder="Ask Pulse anything about your agent config..."
              rows={1}
              className={cn(
                "flex-1 min-h-[48px] max-h-[160px] resize-none rounded-xl border border-input bg-muted/40 px-4 py-3 text-sm",
                "focus:outline-none focus:ring-2 focus:ring-violet-500/20 focus:border-violet-400",
                "placeholder:text-muted-foreground/60 transition-all duration-150",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            />
            <Button
              onClick={() => sendMessage(input)}
              disabled={!input.trim() || isLoading}
              className="h-12 px-4 bg-violet-600 hover:bg-violet-700 text-white shrink-0 gap-2"
            >
              {isLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              <span className="hidden sm:inline">{isLoading ? "Working…" : "Send"}</span>
            </Button>
          </div>
          <p className="text-xs text-muted-foreground/50 mt-2">
            Pulse can modify config files. Changes go to draft — run Deploy to go live.
          </p>
        </div>
      </div>
    </div>
  )
}
