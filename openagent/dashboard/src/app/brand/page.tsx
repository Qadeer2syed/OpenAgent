"use client"

import * as React from "react"
import useSWR from "swr"
import { AlertCircle, Save, RotateCcw } from "lucide-react"
import { fetchAgentConfig, updateAgentConfig, SWR_KEYS } from "@/lib/api"
import { Button } from "@/components/ui/Button"
import { Skeleton } from "@/components/ui/Skeleton"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/Card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useAgentStore } from "@/store/useAgentStore"
import { cn } from "@/lib/utils"
import type { AgentConfig } from "@/lib/types"

function FormField({
  label,
  description,
  htmlFor,
  children,
}: {
  label: string
  description?: string
  htmlFor?: string
  children: React.ReactNode
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={htmlFor} className="text-sm font-medium">
        {label}
      </Label>
      {description && (
        <p className="text-xs text-muted-foreground">{description}</p>
      )}
      {children}
    </div>
  )
}

export default function BrandPage() {
  const { showToast } = useAgentStore()

  const {
    data: config,
    error,
    isLoading,
    mutate,
  } = useSWR<AgentConfig>(SWR_KEYS.agent, fetchAgentConfig, {
    revalidateOnFocus: false,
  })

  const [form, setForm] = React.useState<Partial<AgentConfig>>({})
  const [saving, setSaving] = React.useState(false)
  const [dirty, setDirty] = React.useState(false)

  React.useEffect(() => {
    if (config) {
      setForm(config)
      setDirty(false)
    }
  }, [config])

  function setNestedField(path: string[], value: unknown) {
    setForm((prev) => {
      const next = { ...prev } as Record<string, unknown>
      let cursor = next
      for (let i = 0; i < path.length - 1; i++) {
        cursor[path[i]] = { ...(cursor[path[i]] as Record<string, unknown>) }
        cursor = cursor[path[i]] as Record<string, unknown>
      }
      cursor[path[path.length - 1]] = value
      return next as Partial<AgentConfig>
    })
    setDirty(true)
  }

  async function handleSave() {
    setSaving(true)
    try {
      await updateAgentConfig(form as AgentConfig)
      mutate()
      setDirty(false)
      showToast("Agent settings saved", "success")
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Save failed"
      showToast(msg, "error")
    } finally {
      setSaving(false)
    }
  }

  function handleReset() {
    if (config) {
      setForm(config)
      setDirty(false)
    }
  }

  if (isLoading) {
    return (
      <div className="p-6 max-w-2xl space-y-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-80" />
        {[1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-40 w-full rounded-lg" />
        ))}
      </div>
    )
  }

  if (error) {
    return (
      <div className="p-6 max-w-xl">
        <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-5 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-foreground">
              Failed to load agent config
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {error.message}
            </p>
          </div>
        </div>
      </div>
    )
  }

  const personality = (form as AgentConfig)?.personality ?? {}
  const llm = (form as AgentConfig)?.llm ?? {}
  const behavior = (form as AgentConfig)?.behavior ?? {}

  return (
    <div className="p-6">
      <div className="max-w-2xl">
        {/* Page header */}
        <div className="flex items-start justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Brand & Behavior
            </h1>
            <p className="text-muted-foreground mt-1 text-sm">
              Configure your agent&apos;s personality, tone, and operational settings
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0 ml-4">
            {dirty && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleReset}
                className="gap-1.5"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset
              </Button>
            )}
            <Button
              size="sm"
              loading={saving}
              disabled={!dirty}
              onClick={handleSave}
              className="bg-violet-600 hover:bg-violet-700 text-white gap-1.5"
            >
              <Save className="h-3.5 w-3.5" />
              Save changes
            </Button>
          </div>
        </div>

        <div className="border-t border-border mb-6" />

        <div className="space-y-6">
          {/* Identity */}
          <Card>
            <CardHeader className="pb-4">
              <CardTitle className="text-base">Identity</CardTitle>
              <CardDescription>
                Basic agent identification
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <FormField label="Agent name" htmlFor="agent-name">
                <Input
                  id="agent-name"
                  value={(form as AgentConfig)?.name ?? ""}
                  onChange={(e) => setNestedField(["name"], e.target.value)}
                  placeholder="My Agent"
                />
              </FormField>
              <FormField label="Description" htmlFor="agent-desc">
                <Input
                  id="agent-desc"
                  value={(form as AgentConfig)?.description ?? ""}
                  onChange={(e) =>
                    setNestedField(["description"], e.target.value)
                  }
                  placeholder="What this agent does"
                />
              </FormField>
            </CardContent>
          </Card>

          {/* Personality */}
          <Card>
            <CardHeader className="pb-4">
              <CardTitle className="text-base">Personality</CardTitle>
              <CardDescription>
                How the agent presents itself to callers
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <FormField
                label="Tone"
                description="Words that describe the communication style"
                htmlFor="tone"
              >
                <Input
                  id="tone"
                  value={personality.tone ?? ""}
                  onChange={(e) =>
                    setNestedField(["personality", "tone"], e.target.value)
                  }
                  placeholder="professional, warm, concise"
                />
              </FormField>
              <FormField
                label="Greeting"
                description="How the agent opens every conversation"
                htmlFor="greeting"
              >
                <Textarea
                  id="greeting"
                  rows={2}
                  value={personality.greeting ?? ""}
                  onChange={(e) =>
                    setNestedField(["personality", "greeting"], e.target.value)
                  }
                  placeholder="Hi, thanks for calling. How can I help you today?"
                />
              </FormField>
              <FormField
                label="Max response sentences"
                description="Limits verbosity per agent turn"
                htmlFor="max-sentences"
              >
                <Input
                  id="max-sentences"
                  type="number"
                  min={1}
                  max={10}
                  className="w-24"
                  value={personality.max_response_sentences ?? 2}
                  onChange={(e) =>
                    setNestedField(
                      ["personality", "max_response_sentences"],
                      parseInt(e.target.value, 10)
                    )
                  }
                />
              </FormField>
            </CardContent>
          </Card>

          {/* LLM Settings */}
          <Card>
            <CardHeader className="pb-4">
              <CardTitle className="text-base">LLM Settings</CardTitle>
              <CardDescription>
                Model provider and inference parameters
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 gap-4">
                <FormField label="Provider" htmlFor="provider">
                  <Select
                    value={llm.provider ?? "anthropic"}
                    onValueChange={(v) =>
                      setNestedField(["llm", "provider"], v)
                    }
                  >
                    <SelectTrigger id="provider">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="anthropic">Anthropic</SelectItem>
                      <SelectItem value="openai">OpenAI</SelectItem>
                      <SelectItem value="local">Local</SelectItem>
                    </SelectContent>
                  </Select>
                </FormField>
                <FormField label="Model" htmlFor="model">
                  <Input
                    id="model"
                    value={llm.model ?? ""}
                    onChange={(e) =>
                      setNestedField(["llm", "model"], e.target.value)
                    }
                    placeholder="claude-sonnet-4-6"
                  />
                </FormField>
                <FormField label="Max tokens" htmlFor="max-tokens">
                  <Input
                    id="max-tokens"
                    type="number"
                    min={64}
                    max={8192}
                    value={llm.max_tokens ?? 512}
                    onChange={(e) =>
                      setNestedField(
                        ["llm", "max_tokens"],
                        parseInt(e.target.value, 10)
                      )
                    }
                  />
                </FormField>
                <FormField label="Temperature" htmlFor="temperature">
                  <Input
                    id="temperature"
                    type="number"
                    min={0}
                    max={2}
                    step={0.05}
                    value={llm.temperature ?? 0.3}
                    onChange={(e) =>
                      setNestedField(
                        ["llm", "temperature"],
                        parseFloat(e.target.value)
                      )
                    }
                  />
                </FormField>
              </div>
            </CardContent>
          </Card>

          {/* Behavior Rules */}
          <Card>
            <CardHeader className="pb-4">
              <CardTitle className="text-base">Behavior Rules</CardTitle>
              <CardDescription>
                Guardrails and operational constraints
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <FormField
                label="Max agentic steps"
                description="Max tool calls per conversation turn"
                htmlFor="max-steps"
              >
                <Input
                  id="max-steps"
                  type="number"
                  min={1}
                  max={50}
                  className="w-24"
                  value={behavior.max_agentic_steps ?? 10}
                  onChange={(e) =>
                    setNestedField(
                      ["behavior", "max_agentic_steps"],
                      parseInt(e.target.value, 10)
                    )
                  }
                />
              </FormField>
              <FormField
                label="Always do"
                description="One per line — hard rules the agent must always follow"
                htmlFor="always-do"
              >
                <Textarea
                  id="always-do"
                  rows={4}
                  value={(behavior.always_do ?? []).join("\n")}
                  onChange={(e) =>
                    setNestedField(
                      ["behavior", "always_do"],
                      e.target.value.split("\n").filter(Boolean)
                    )
                  }
                  placeholder="look up the order before making decisions"
                />
              </FormField>
              <FormField
                label="Confirmation required"
                description="Tool names that require explicit user confirmation"
                htmlFor="confirm-required"
              >
                <Textarea
                  id="confirm-required"
                  rows={2}
                  value={(behavior.confirmation_required ?? []).join("\n")}
                  onChange={(e) =>
                    setNestedField(
                      ["behavior", "confirmation_required"],
                      e.target.value.split("\n").filter(Boolean)
                    )
                  }
                  placeholder="process_refund"
                />
              </FormField>
              <FormField
                label="Escalation triggers"
                description="One per line — conditions that force handoff to human"
                htmlFor="escalation"
              >
                <Textarea
                  id="escalation"
                  rows={4}
                  value={(behavior.escalation_triggers ?? []).join("\n")}
                  onChange={(e) =>
                    setNestedField(
                      ["behavior", "escalation_triggers"],
                      e.target.value.split("\n").filter(Boolean)
                    )
                  }
                  placeholder="customer requests human 3 times"
                />
              </FormField>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
