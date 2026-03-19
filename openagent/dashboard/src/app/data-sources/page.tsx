"use client"

import * as React from "react"
import useSWR from "swr"
import {
  AlertCircle,
  Zap,
  Globe,
  Cpu,
  TestTube,
  ChevronDown,
  ChevronRight,
} from "lucide-react"
import { fetchTools, SWR_KEYS } from "@/lib/api"
import { Badge } from "@/components/ui/Badge"
import { Skeleton } from "@/components/ui/Skeleton"
import { Card } from "@/components/ui/Card"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs"
import { cn } from "@/lib/utils"
import type { ToolConfig } from "@/lib/types"

type TriggerType = ToolConfig["trigger"]

const TRIGGER_META: Record<
  TriggerType,
  {
    label: string
    badgeVariant: "success" | "info" | "secondary" | "muted"
    icon: React.ReactNode
  }
> = {
  on_call_start: {
    label: "On call start",
    badgeVariant: "success",
    icon: <Zap className="h-3.5 w-3.5" />,
  },
  on_demand: {
    label: "On demand",
    badgeVariant: "info",
    icon: <Globe className="h-3.5 w-3.5" />,
  },
  builtin: {
    label: "Built-in",
    badgeVariant: "secondary",
    icon: <Cpu className="h-3.5 w-3.5" />,
  },
  mock: {
    label: "Mock",
    badgeVariant: "muted",
    icon: <TestTube className="h-3.5 w-3.5" />,
  },
}

const METHOD_STYLES: Record<string, string> = {
  GET: "text-emerald-700 bg-emerald-50 border-emerald-200",
  POST: "text-blue-700 bg-blue-50 border-blue-200",
  PUT: "text-amber-700 bg-amber-50 border-amber-200",
  PATCH: "text-orange-700 bg-orange-50 border-orange-200",
  DELETE: "text-red-700 bg-red-50 border-red-200",
}

function ToolCard({ tool }: { tool: ToolConfig }) {
  const [expanded, setExpanded] = React.useState(false)
  const meta = TRIGGER_META[tool.trigger] ?? TRIGGER_META.on_demand
  const paramCount = Object.keys(tool.parameters ?? {}).length

  return (
    <Card className="overflow-hidden transition-shadow duration-150 hover:shadow-md">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full px-5 py-4 text-left hover:bg-muted/30 transition-colors"
      >
        <div className="flex items-start gap-3">
          <div className="h-8 w-8 rounded-lg bg-secondary flex items-center justify-center shrink-0 mt-0.5 text-muted-foreground">
            {meta.icon}
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <span className="text-sm font-semibold text-foreground font-mono">
                {tool.name}
              </span>
              <Badge variant={meta.badgeVariant} className="text-xs">
                {meta.label}
              </Badge>
              {tool.method && (
                <span
                  className={cn(
                    "text-xs font-mono font-bold px-1.5 py-0.5 rounded border",
                    METHOD_STYLES[tool.method] ??
                      "text-foreground bg-secondary border-border"
                  )}
                >
                  {tool.method}
                </span>
              )}
              {tool.requires_confirmation && (
                <Badge variant="warning" className="text-xs">
                  needs confirmation
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground line-clamp-1">
              {tool.description}
            </p>
          </div>
          <span className="shrink-0 text-muted-foreground mt-1">
            {expanded ? (
              <ChevronDown className="h-4 w-4" />
            ) : (
              <ChevronRight className="h-4 w-4" />
            )}
          </span>
        </div>
      </button>

      {expanded && (
        <div className="border-t border-border px-5 py-4 bg-muted/20 space-y-4">
          {tool.endpoint && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">
                Endpoint
              </p>
              <code className="text-xs bg-card border border-border px-3 py-2 rounded-md text-foreground/80 font-mono block">
                {tool.endpoint}
              </code>
            </div>
          )}

          {tool.auth && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-1.5">
                Auth
              </p>
              <code className="text-xs bg-secondary px-2 py-0.5 rounded font-mono text-foreground/70">
                {tool.auth}
              </code>
            </div>
          )}

          {tool.injects_context && (
            <div className="flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              <span className="text-xs text-muted-foreground">
                Injects context into call
              </span>
            </div>
          )}

          {paramCount > 0 && (
            <div>
              <p className="text-xs font-medium text-muted-foreground mb-2">
                Parameters ({paramCount})
              </p>
              <div className="space-y-2">
                {Object.entries(tool.parameters ?? {}).map(([name, schema]) => (
                  <div key={name} className="flex items-start gap-2 text-xs">
                    <code className="font-mono text-violet-700 bg-violet-50 px-1.5 py-0.5 rounded shrink-0">
                      {name}
                    </code>
                    <span className="text-muted-foreground">{schema.type}</span>
                    {schema.required && (
                      <span className="text-destructive text-xs">required</span>
                    )}
                    {schema.description && (
                      <span className="text-muted-foreground/70">
                        — {schema.description}
                      </span>
                    )}
                    {schema.enum && (
                      <span className="text-muted-foreground/70">
                        [{schema.enum.join(", ")}]
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {tool.response_mapping &&
            Object.keys(tool.response_mapping).length > 0 && (
              <div>
                <p className="text-xs font-medium text-muted-foreground mb-2">
                  Response mapping
                </p>
                <div className="space-y-1">
                  {Object.entries(tool.response_mapping).map(([key, path]) => (
                    <div key={key} className="flex items-center gap-2 text-xs">
                      <code className="font-mono text-foreground/70 bg-card border border-border px-1.5 py-0.5 rounded">
                        {key}
                      </code>
                      <span className="text-muted-foreground">←</span>
                      <code className="font-mono text-muted-foreground">
                        {path}
                      </code>
                    </div>
                  ))}
                </div>
              </div>
            )}
        </div>
      )}
    </Card>
  )
}

const triggerOrder: TriggerType[] = [
  "on_call_start",
  "on_demand",
  "builtin",
  "mock",
]

export default function DataSourcesPage() {
  const {
    data: tools,
    error,
    isLoading,
  } = useSWR<ToolConfig[]>(SWR_KEYS.tools, fetchTools, {
    revalidateOnFocus: false,
  })

  const grouped = React.useMemo(() => {
    if (!tools) return {}
    return tools.reduce<Record<string, ToolConfig[]>>((acc, tool) => {
      const key = tool.trigger
      acc[key] = acc[key] ?? []
      acc[key].push(tool)
      return acc
    }, {})
  }, [tools])

  const activeTriggers = triggerOrder.filter(
    (t) => grouped[t]?.length > 0
  )

  return (
    <div className="p-6">
      <div className="max-w-3xl">
        {/* Header */}
        <div className="mb-6">
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Data Sources
          </h1>
          <p className="text-muted-foreground mt-1 text-sm">
            Tools and API integrations available to the agent
          </p>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Loading */}
        {isLoading && (
          <div className="space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-16 w-full rounded-lg" />
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-4 flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-foreground">
                Failed to load tools
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {error.message}
              </p>
            </div>
          </div>
        )}

        {/* Empty */}
        {tools && tools.length === 0 && (
          <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
            <Globe className="h-8 w-8 text-muted-foreground/30 mx-auto mb-3" />
            <p className="text-sm font-medium text-muted-foreground">
              No tools configured
            </p>
            <p className="text-xs text-muted-foreground/60 mt-1">
              Add tools to tools.yaml in your config directory
            </p>
          </div>
        )}

        {/* Tabs layout */}
        {tools && tools.length > 0 && activeTriggers.length > 0 && (
          <Tabs defaultValue={activeTriggers[0]}>
            <TabsList className="mb-6">
              {activeTriggers.map((trigger) => {
                const meta = TRIGGER_META[trigger]
                return (
                  <TabsTrigger
                    key={trigger}
                    value={trigger}
                    className="gap-1.5 text-xs"
                  >
                    {meta.icon}
                    {meta.label}
                    <span className="ml-1 bg-muted text-muted-foreground rounded-full px-1.5 py-0.5 text-[10px] font-semibold">
                      {grouped[trigger].length}
                    </span>
                  </TabsTrigger>
                )
              })}
            </TabsList>

            {activeTriggers.map((trigger) => (
              <TabsContent key={trigger} value={trigger} className="space-y-3">
                {grouped[trigger].map((tool) => (
                  <ToolCard key={tool.name} tool={tool} />
                ))}
              </TabsContent>
            ))}
          </Tabs>
        )}
      </div>
    </div>
  )
}
