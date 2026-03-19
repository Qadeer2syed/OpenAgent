"use client"

import * as React from "react"
import useSWR, { mutate } from "swr"
import { TrendingUp, Play, Loader2, AlertCircle } from "lucide-react"
import {
  fetchInsightsRecommendations,
  fetchInsightsStatus,
  runInsightsPipeline,
  SWR_KEYS,
} from "@/lib/api"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs"
import { KpiStrip } from "@/components/insights/KpiStrip"
import { RecommendationCard } from "@/components/insights/RecommendationCard"
import { HistoryTable } from "@/components/insights/HistoryTable"
import type { InsightsStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

const KPI_OPTIONS = [
  { value: "deflection_rate", label: "Deflection Rate" },
  { value: "resolution_rate", label: "Resolution Rate" },
  { value: "escalation_rate", label: "Escalation Rate" },
  { value: "csat", label: "CSAT" },
]

export default function InsightsPage() {
  const [selectedKpi, setSelectedKpi] = React.useState<string | null>(null)
  const [isRunning, setIsRunning] = React.useState(false)

  const { data: status } = useSWR<InsightsStatus>(
    SWR_KEYS.insightsStatus,
    fetchInsightsStatus,
    {
      refreshInterval: (data) =>
        data?.watcher.status === "running" ? 5_000 : 30_000,
      revalidateOnFocus: false,
    }
  )

  const { data: recs } = useSWR(
    SWR_KEYS.insightsRecommendations,
    fetchInsightsRecommendations,
    { revalidateOnFocus: true }
  )

  React.useEffect(() => {
    if (status?.target_kpi && !selectedKpi) {
      setSelectedKpi(status.target_kpi)
    }
  }, [status?.target_kpi])

  const activeKpi = selectedKpi ?? status?.target_kpi ?? "deflection_rate"
  const generated = (recs ?? []).filter(
    (r) => r.status === "generated" && r.target_kpi === activeKpi
  )
  const topDelta = generated[0]?.projected_impact?.delta ?? null
  const watcherRunning = status?.watcher.status === "running"
  const watcherDisabled = status?.watcher.enabled === false

  async function handleRun() {
    setIsRunning(true)
    try {
      await runInsightsPipeline(selectedKpi ?? undefined)
      await mutate(SWR_KEYS.insightsStatus)
    } catch {
      // 409 = already running; status reflects this on next poll
    } finally {
      setIsRunning(false)
    }
  }

  function handleKpiChange(kpi: string) {
    setSelectedKpi(kpi)
  }

  function handleApplied() {
    mutate(SWR_KEYS.insightsRecommendations)
  }

  return (
    <div className="p-6">
      <div className="max-w-5xl">
        {/* Header */}
        <div className="mb-6">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-violet-500" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Insights
            </h1>
          </div>
          <p className="text-muted-foreground mt-1 text-sm">
            AI-generated config recommendations ranked by projected KPI impact
            {status && (
              <>
                {" · Watcher "}
                <span
                  className={cn(
                    "font-medium",
                    status.watcher.status === "running"
                      ? "text-violet-500"
                      : status.watcher.status === "error"
                      ? "text-destructive"
                      : "text-muted-foreground"
                  )}
                >
                  {status.watcher.status}
                </span>
                {status.watcher.last_run_at &&
                  ` · last ran ${_ago(status.watcher.last_run_at)}`}
              </>
            )}
          </p>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Disabled banner */}
        {watcherDisabled && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 dark:border-amber-800/40 dark:bg-amber-900/20 px-4 py-3 text-sm text-amber-800 dark:text-amber-300 mb-6">
            Automatic analysis is disabled. Set{" "}
            <code className="font-mono text-xs">insights.enabled: true</code>{" "}
            in <code className="font-mono text-xs">agent.yaml</code> to enable
            the watcher.
          </div>
        )}

        {/* Controls */}
        <div className="flex items-center gap-3 mb-6">
          <Select
            value={activeKpi}
            onValueChange={handleKpiChange}
          >
            <SelectTrigger className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {KPI_OPTIONS.map((opt) => (
                <SelectItem key={opt.value} value={opt.value}>
                  {opt.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <button
            onClick={handleRun}
            disabled={watcherRunning || isRunning}
            className={cn(
              "inline-flex items-center gap-1.5 text-sm px-3 py-2 rounded-md font-medium transition-colors",
              watcherRunning || isRunning
                ? "bg-secondary text-muted-foreground cursor-not-allowed"
                : status?.watcher.status === "error"
                ? "bg-amber-100 hover:bg-amber-200 text-amber-800 dark:bg-amber-900/40 dark:hover:bg-amber-900/60 dark:text-amber-300"
                : "bg-violet-600 hover:bg-violet-700 text-white"
            )}
          >
            {watcherRunning || isRunning ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Analyzing…
              </>
            ) : status?.watcher.status === "error" ? (
              <>
                <AlertCircle className="h-4 w-4" />
                Retry Analysis
              </>
            ) : (
              <>
                <Play className="h-4 w-4" />
                Run Analysis
              </>
            )}
          </button>
        </div>

        {/* KPI Strip */}
        {status && (
          <div className="mb-6">
            <KpiStrip
              status={status}
              activeKpi={activeKpi}
              topProjectedDelta={topDelta}
              onSelect={handleKpiChange}
            />
          </div>
        )}

        {/* Tabs */}
        <Tabs defaultValue="recommendations">
          <TabsList className="mb-4">
            {(["recommendations", "history"] as const).map((tab) => {
              const count =
                tab === "recommendations"
                  ? generated.length
                  : (recs ?? []).filter(
                      (r) =>
                        r.type !== "model_failure" && r.status !== "generated"
                    ).length
              return (
                <TabsTrigger key={tab} value={tab} className="capitalize">
                  {tab}
                  {count > 0 && ` (${count})`}
                </TabsTrigger>
              )
            })}
          </TabsList>

          <TabsContent value="recommendations">
            {generated.length === 0 ? (
              <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
                <p className="text-sm text-muted-foreground mb-2">
                  No recommendations yet.
                </p>
                <button
                  onClick={handleRun}
                  className="text-sm text-violet-600 hover:text-violet-700 font-medium transition-colors"
                >
                  Run Analysis to generate insights
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                {generated.map((rec, i) => (
                  <RecommendationCard
                    key={rec.cluster_id}
                    rec={rec}
                    index={i + 1}
                    onApplied={handleApplied}
                  />
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value="history">
            <HistoryTable recommendations={recs ?? []} />
          </TabsContent>
        </Tabs>
      </div>
    </div>
  )
}

function _ago(iso: string): string {
  const diff = Math.abs(Date.now() - new Date(iso).getTime())
  const mins = Math.round(diff / 60000)
  if (mins < 1) return "just now"
  if (mins < 60) return `${mins} min ago`
  return `${Math.round(mins / 60)} hr ago`
}
