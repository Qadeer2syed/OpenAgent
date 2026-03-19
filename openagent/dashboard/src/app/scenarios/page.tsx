"use client"

import * as React from "react"
import Link from "next/link"
import useSWR from "swr"
import { AlertCircle, ChevronRight, Plus, Zap, Layers } from "lucide-react"
import { fetchScenarios, SWR_KEYS } from "@/lib/api"
import { Badge } from "@/components/ui/Badge"
import { Skeleton } from "@/components/ui/Skeleton"
import { Button } from "@/components/ui/Button"
import { Card } from "@/components/ui/Card"
import { cn } from "@/lib/utils"
import type { ScenarioSummary } from "@/lib/types"

const ACCENT_COLORS = [
  "bg-orange-400",
  "bg-emerald-400",
  "bg-blue-400",
  "bg-violet-400",
  "bg-pink-400",
  "bg-amber-400",
]

const BORDER_HOVER_COLORS = [
  "hover:border-orange-200",
  "hover:border-emerald-200",
  "hover:border-blue-200",
  "hover:border-violet-200",
  "hover:border-pink-200",
  "hover:border-amber-200",
]

export default function ScenariosPage() {
  const {
    data: scenarios,
    error,
    isLoading,
  } = useSWR<ScenarioSummary[]>(SWR_KEYS.scenarios, fetchScenarios, {
    revalidateOnFocus: false,
  })

  return (
    <div className="p-6">
      <div className="max-w-4xl">
        {/* Page header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Scenarios
            </h1>
            <p className="text-muted-foreground mt-1 text-sm">
              Configure how your agent handles different conversation flows
            </p>
          </div>
          <Button variant="outline" size="sm" className="gap-1.5">
            <Plus className="h-4 w-4" />
            New Scenario
          </Button>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Loading */}
        {isLoading && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Skeleton key={i} className="h-36 w-full rounded-lg" />
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-4 flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-foreground">
                Failed to load scenarios
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {error.message}
              </p>
            </div>
          </div>
        )}

        {/* Empty state */}
        {scenarios && scenarios.length === 0 && (
          <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
            <Layers className="h-8 w-8 text-muted-foreground/40 mx-auto mb-3" />
            <p className="text-sm font-medium text-muted-foreground">
              No scenarios configured yet
            </p>
            <p className="text-xs text-muted-foreground/70 mt-1">
              Add scenario YAML files to your config/scenarios/ directory
            </p>
          </div>
        )}

        {/* Scenario grid */}
        {scenarios && scenarios.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {scenarios.map((scenario, idx) => (
              <Link
                key={scenario.slug}
                href={`/scenarios/${encodeURIComponent(scenario.slug)}`}
                className="block group"
              >
                <Card
                  className={cn(
                    "h-full transition-all duration-200 cursor-pointer hover:shadow-md",
                    BORDER_HOVER_COLORS[idx % BORDER_HOVER_COLORS.length]
                  )}
                >
                  <div className="p-5">
                    {/* Top row */}
                    <div className="flex items-start justify-between mb-3">
                      <span
                        className={cn(
                          "h-2.5 w-2.5 rounded-full mt-1 shrink-0",
                          ACCENT_COLORS[idx % ACCENT_COLORS.length]
                        )}
                      />
                      <ChevronRight className="h-4 w-4 text-muted-foreground group-hover:text-foreground group-hover:translate-x-0.5 transition-all duration-150" />
                    </div>

                    {/* Title */}
                    <h3 className="font-semibold text-foreground text-sm mb-1 leading-snug">
                      {scenario.name}
                    </h3>

                    {/* Description */}
                    {scenario.description && (
                      <p className="text-xs text-muted-foreground mb-3 line-clamp-2 leading-relaxed">
                        {scenario.description}
                      </p>
                    )}

                    {/* Footer */}
                    <div className="flex items-center justify-between mt-auto pt-2 border-t border-border">
                      <div className="flex items-center gap-1.5 text-muted-foreground">
                        <Zap className="h-3 w-3" />
                        <span className="text-xs truncate max-w-[100px]">
                          {scenario.trigger}
                        </span>
                      </div>
                      <Badge variant="secondary" className="text-xs shrink-0">
                        {scenario.step_count} steps
                      </Badge>
                    </div>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
