"use client"

import * as React from "react"
import { ApplyConfirmDialog } from "./ApplyConfirmDialog"
import { Card, CardContent } from "@/components/ui/Card"
import { Badge } from "@/components/ui/Badge"
import type { Recommendation, ActionableRecommendation } from "@/lib/types"

const TYPE_BADGE_VARIANTS: Record<
  string,
  "info" | "warning" | "purple" | "destructive" | "muted"
> = {
  knowledge_gap: "info",
  policy_modification: "warning",
  workflow_gap: "purple",
  rule_error: "destructive",
  model_failure: "muted",
}

const TYPE_LABELS: Record<string, string> = {
  knowledge_gap: "Knowledge Gap",
  policy_modification: "Policy Modification",
  workflow_gap: "Workflow Gap",
  rule_error: "Rule Error",
  model_failure: "Model Failure",
}

const STATUS_VARIANTS: Record<
  string,
  "secondary" | "warning" | "info" | "success" | "destructive" | "muted"
> = {
  generated: "secondary",
  staged: "warning",
  deployed: "info",
  measuring: "info",
  validated: "success",
  underperformed: "destructive",
  model_failure: "muted",
}

interface RecommendationCardProps {
  rec: Recommendation
  index: number
  onApplied: () => void
}

export function RecommendationCard({
  rec,
  index,
  onApplied,
}: RecommendationCardProps) {
  const [dialogOpen, setDialogOpen] = React.useState(false)

  const isActionable = rec.type !== "model_failure" && rec.status === "generated"
  const isStaged = rec.status !== "generated"

  return (
    <Card className="transition-shadow hover:shadow-md">
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-3 min-w-0">
            <span className="text-muted-foreground text-xs mt-0.5 shrink-0">
              #{index}
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap mb-1">
                <Badge variant={TYPE_BADGE_VARIANTS[rec.type]}>
                  {TYPE_LABELS[rec.type]}
                </Badge>
                <Badge variant={STATUS_VARIANTS[rec.status] ?? "secondary"}>
                  {rec.status}
                </Badge>
              </div>
              <p className="text-sm font-medium text-foreground truncate">
                {rec.cluster_label}
              </p>
              <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                {rec.problem_description}
              </p>
              {rec.type !== "model_failure" && (
                <p className="text-xs text-muted-foreground/60 mt-1.5">
                  {rec.cluster_size} calls · {rec.file_path}
                </p>
              )}
              {rec.type === "model_failure" && (
                <p className="text-xs text-muted-foreground/60 mt-1.5">
                  Best addressed by model fine-tuning — no config change
                  available.
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-col items-end gap-2 shrink-0">
            <span className="text-sm font-semibold text-emerald-600">
              {rec.projected_impact.delta_pct}
            </span>
            <span className="text-xs text-muted-foreground">
              {rec.target_kpi.replace(/_/g, " ")}
            </span>
            {isActionable && (
              <button
                onClick={() => setDialogOpen(true)}
                className="text-xs px-3 py-1.5 bg-violet-600 hover:bg-violet-700 text-white rounded-md font-medium transition-colors"
              >
                Stage for Deploy →
              </button>
            )}
            {isStaged && (
              <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">
                Staged ✓
              </span>
            )}
          </div>
        </div>

        {isActionable && dialogOpen && (
          <ApplyConfirmDialog
            rec={rec as ActionableRecommendation}
            open={dialogOpen}
            onOpenChange={setDialogOpen}
            onConfirm={async () => {
              const { applyInsightsRecommendation } = await import("@/lib/api")
              await applyInsightsRecommendation(rec.cluster_id)
              onApplied()
            }}
          />
        )}
      </CardContent>
    </Card>
  )
}
