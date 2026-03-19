"use client"

import * as React from "react"
import useSWR from "swr"
import {
  AlertCircle,
  CheckCircle2,
  TrendingUp,
  Phone,
  Clock,
  ArrowUpRight,
  ArrowDownRight,
  Minus,
} from "lucide-react"
import { fetchMetrics, fetchCalls, SWR_KEYS } from "@/lib/api"
import { Badge } from "@/components/ui/Badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card"
import { Skeleton } from "@/components/ui/Skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"
import type { CallRecord, MetricsResponse } from "@/lib/types"

function MetricCard({
  title,
  value,
  subtitle,
  icon,
  trend,
  trendValue,
}: {
  title: string
  value: string | number
  subtitle?: string
  icon: React.ReactNode
  trend?: "up" | "down" | "neutral"
  trendValue?: string
}) {
  const TrendIcon =
    trend === "up"
      ? ArrowUpRight
      : trend === "down"
      ? ArrowDownRight
      : Minus

  const trendColor =
    trend === "up"
      ? "text-emerald-600"
      : trend === "down"
      ? "text-red-500"
      : "text-muted-foreground"

  return (
    <Card className="transition-shadow duration-150 hover:shadow-md">
      <CardContent className="p-5">
        <div className="flex items-start justify-between mb-3">
          <div className="p-2 bg-secondary rounded-lg">{icon}</div>
          {trend && trendValue && (
            <div className={cn("flex items-center gap-0.5 text-xs font-medium", trendColor)}>
              <TrendIcon className="h-3.5 w-3.5" />
              <span>{trendValue}</span>
            </div>
          )}
        </div>
        <p className="text-2xl font-bold text-foreground tracking-tight">
          {value}
        </p>
        <p className="text-xs font-medium text-muted-foreground mt-0.5">
          {title}
        </p>
        {subtitle && (
          <p className="text-xs text-muted-foreground/60 mt-0.5">{subtitle}</p>
        )}
      </CardContent>
    </Card>
  )
}

function formatDuration(seconds?: number): string {
  if (seconds === undefined || seconds === null) return "—"
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  const secs = Math.round(seconds % 60)
  return `${mins}m ${secs}s`
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

export default function EvaluationPage() {
  const {
    data: metrics,
    error: metricsError,
    isLoading: metricsLoading,
  } = useSWR<MetricsResponse>(SWR_KEYS.metrics, fetchMetrics, {
    refreshInterval: 5000,
  })

  const { data: calls, isLoading: callsLoading } = useSWR<CallRecord[]>(
    SWR_KEYS.calls,
    () => fetchCalls(50),
    { refreshInterval: 5000 }
  )

  const resolutionPct = metrics?.resolution_rate
    ? `${(metrics.resolution_rate * 100).toFixed(1)}%`
    : "—"

  const escalationPct = metrics?.escalation_rate
    ? `${(metrics.escalation_rate * 100).toFixed(1)}%`
    : "—"

  return (
    <div className="p-6">
      <div className="max-w-4xl">
        {/* Header */}
        <div className="mb-6">
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Evaluation
          </h1>
          <p className="text-muted-foreground mt-1 text-sm">
            Agent performance metrics and recent call records
          </p>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Error */}
        {metricsError && (
          <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-4 flex items-start gap-3 mb-6">
            <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-foreground">
                Failed to load metrics
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {metricsError.message}
              </p>
            </div>
          </div>
        )}

        {/* Metric cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          {metricsLoading ? (
            Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-32 rounded-lg" />
            ))
          ) : (
            <>
              <MetricCard
                title="Total calls"
                value={metrics?.total_calls ?? 0}
                icon={<Phone className="h-4 w-4 text-blue-600" />}
              />
              <MetricCard
                title="Resolution rate"
                value={resolutionPct}
                icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
                trend="up"
                trendValue="+2.4%"
              />
              <MetricCard
                title="Avg handle time"
                value={formatDuration(metrics?.avg_handle_time_s)}
                icon={<Clock className="h-4 w-4 text-orange-600" />}
              />
              <MetricCard
                title="Escalation rate"
                value={escalationPct}
                icon={<TrendingUp className="h-4 w-4 text-violet-600" />}
                trend="down"
                trendValue="-1.1%"
              />
            </>
          )}
        </div>

        {/* Scenario distribution */}
        {metrics?.scenario_distribution &&
          Object.keys(metrics.scenario_distribution).length > 0 && (
            <Card className="mb-8">
              <CardHeader className="pb-4">
                <CardTitle className="text-sm font-semibold">
                  Scenario Distribution
                </CardTitle>
              </CardHeader>
              <CardContent className="pt-0">
                <div className="space-y-3">
                  {Object.entries(metrics.scenario_distribution).map(
                    ([name, count]) => {
                      const total = metrics.total_calls || 1
                      const pct = Math.round((count / total) * 100)
                      return (
                        <div key={name} className="flex items-center gap-3">
                          <span className="text-xs text-foreground/70 w-40 truncate shrink-0">
                            {name}
                          </span>
                          <div className="flex-1 bg-secondary rounded-full h-1.5 overflow-hidden">
                            <div
                              className="bg-primary h-full rounded-full transition-all duration-500"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="text-xs text-muted-foreground w-10 text-right shrink-0">
                            {pct}%
                          </span>
                        </div>
                      )
                    }
                  )}
                </div>
              </CardContent>
            </Card>
          )}

        {/* Tool usage */}
        {metrics?.tool_usage &&
          Object.keys(metrics.tool_usage).length > 0 && (
            <Card className="mb-8">
              <CardHeader className="pb-4">
                <CardTitle className="text-sm font-semibold">
                  Tool Usage
                </CardTitle>
              </CardHeader>
              <CardContent className="pt-0">
                <div className="flex flex-wrap gap-2">
                  {Object.entries(metrics.tool_usage)
                    .sort(([, a], [, b]) => b - a)
                    .map(([tool, count]) => (
                      <div
                        key={tool}
                        className="flex items-center gap-1.5 bg-secondary rounded-lg px-2.5 py-1.5 border border-border"
                      >
                        <span className="text-xs font-mono text-foreground font-medium">
                          {tool}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {count}×
                        </span>
                      </div>
                    ))}
                </div>
              </CardContent>
            </Card>
          )}

        {/* Recent calls */}
        <div>
          <h2 className="text-sm font-semibold text-foreground mb-4">
            Recent Calls
          </h2>

          {callsLoading && (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-12 rounded-lg" />
              ))}
            </div>
          )}

          {calls && calls.length === 0 && (
            <div className="rounded-xl border-2 border-dashed border-border p-8 text-center">
              <p className="text-sm text-muted-foreground">
                No call records yet
              </p>
            </div>
          )}

          {calls && calls.length > 0 && (
            <Card>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="text-xs">Call ID</TableHead>
                    <TableHead className="text-xs">Started</TableHead>
                    <TableHead className="text-xs">Duration</TableHead>
                    <TableHead className="text-xs">Scenario</TableHead>
                    <TableHead className="text-xs">Outcome</TableHead>
                    <TableHead className="text-xs">Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {calls.map((call, idx) => {
                    const callId: string = call.call_id ?? (call as Record<string, unknown>)["id"] as string ?? ""
                    return (
                    <TableRow key={callId || idx}>
                      <TableCell className="font-mono text-xs text-muted-foreground">
                        {callId ? `${callId.slice(0, 8)}…` : "—"}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDate(call.started_at)}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDuration(call.duration_s)}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {call.scenario ?? "—"}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {call.outcome ?? "—"}
                      </TableCell>
                      <TableCell>
                        {call.escalated ? (
                          <Badge variant="warning" className="text-xs">
                            escalated
                          </Badge>
                        ) : call.resolved ? (
                          <Badge variant="success" className="text-xs">
                            resolved
                          </Badge>
                        ) : call.score_pending ? (
                          <Badge variant="info" className="text-xs">
                            pending
                          </Badge>
                        ) : (
                          <Badge variant="muted" className="text-xs">
                            unresolved
                          </Badge>
                        )}
                      </TableCell>
                    </TableRow>
                  )})}
                </TableBody>
              </Table>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
