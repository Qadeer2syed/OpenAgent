"use client"

import * as React from "react"
import { Card } from "@/components/ui/Card"
import { Badge } from "@/components/ui/Badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { Recommendation } from "@/lib/types"

interface HistoryTableProps {
  recommendations: Recommendation[]
}

const STATUS_VARIANTS: Record<
  string,
  "success" | "destructive" | "info" | "secondary"
> = {
  validated: "success",
  underperformed: "destructive",
  measuring: "info",
  deployed: "info",
  staged: "secondary",
}

export function HistoryTable({ recommendations }: HistoryTableProps) {
  const history = recommendations.filter(
    (r) => r.type !== "model_failure" && r.status !== "generated"
  )

  if (history.length === 0) {
    return (
      <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
        <p className="text-sm text-muted-foreground">
          No recommendations have been applied yet.
        </p>
      </div>
    )
  }

  return (
    <Card>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Description</TableHead>
            <TableHead>Type</TableHead>
            <TableHead className="text-right">Projected</TableHead>
            <TableHead className="text-right">Actual</TableHead>
            <TableHead className="text-right">Accuracy</TableHead>
            <TableHead>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {history.map((rec) => (
            <TableRow key={rec.cluster_id}>
              <TableCell className="max-w-[200px] truncate font-medium text-sm">
                {rec.cluster_label}
              </TableCell>
              <TableCell className="text-xs text-muted-foreground">
                {rec.type.replace(/_/g, " ")}
              </TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">
                {rec.projected_impact.delta_pct}
              </TableCell>
              <TableCell className="text-right text-xs">
                {rec.actual_delta != null ? (
                  <span
                    className={
                      rec.actual_delta > 0
                        ? "text-emerald-600"
                        : "text-destructive"
                    }
                  >
                    {rec.actual_delta > 0 ? "+" : ""}
                    {(rec.actual_delta * 100).toFixed(1)}%
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">
                {rec.accuracy != null
                  ? `${(rec.accuracy * 100).toFixed(0)}%`
                  : "—"}
              </TableCell>
              <TableCell>
                <Badge variant={STATUS_VARIANTS[rec.status] ?? "secondary"}>
                  {rec.status}
                </Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  )
}
