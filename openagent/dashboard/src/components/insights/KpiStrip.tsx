"use client"

import * as React from "react"
import { cn } from "@/lib/utils"
import { Card, CardContent } from "@/components/ui/Card"
import type { InsightsStatus } from "@/lib/types"

const KPI_LABELS: Record<string, string> = {
  deflection_rate: "Deflection Rate",
  resolution_rate: "Resolution Rate",
  escalation_rate: "Escalation Rate",
  csat: "CSAT",
}

interface KpiStripProps {
  status: InsightsStatus
  activeKpi: string
  topProjectedDelta?: number | null
  onSelect?: (kpi: string) => void
}

export function KpiStrip({ status, activeKpi, topProjectedDelta, onSelect }: KpiStripProps) {
  const { kpi_baselines } = status

  return (
    <div className="grid grid-cols-4 gap-3">
      {(
        ["deflection_rate", "resolution_rate", "escalation_rate", "csat"] as const
      ).map((kpi) => {
        const isActive = kpi === activeKpi
        const value = kpi_baselines[kpi]
        const label = KPI_LABELS[kpi]

        return (
          <Card
            key={kpi}
            onClick={() => onSelect?.(kpi)}
            className={cn(
              "transition-all",
              onSelect && "cursor-pointer hover:border-violet-400",
              isActive && "border-violet-500 ring-1 ring-violet-500/30"
            )}
          >
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground mb-1">{label}</p>
              <p className="text-2xl font-bold text-foreground">
                {value !== null && value !== undefined ? (
                  `${(value * 100).toFixed(1)}%`
                ) : (
                  <span className="text-muted-foreground text-base">
                    No data
                  </span>
                )}
              </p>
              {isActive && topProjectedDelta != null && (
                <p className="text-xs text-violet-600 dark:text-violet-400 mt-1 font-medium">
                  {topProjectedDelta > 0 ? "+" : ""}
                  {(topProjectedDelta * 100).toFixed(1)}% projected
                </p>
              )}
            </CardContent>
          </Card>
        )
      })}
    </div>
  )
}
