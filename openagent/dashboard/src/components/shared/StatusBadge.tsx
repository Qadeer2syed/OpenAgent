"use client"

import * as React from "react"
import { Badge } from "@/components/ui/Badge"
import { cn } from "@/lib/utils"

interface StatusBadgeProps {
  draftChanges: number
  lastDeployedAt?: string | null
}

function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffSecs = Math.floor(diffMs / 1000)

  if (diffSecs < 60) return "just now"
  if (diffSecs < 120) return "a min ago"
  const diffMins = Math.floor(diffSecs / 60)
  if (diffMins < 60) return `${diffMins}m ago`
  const diffHours = Math.floor(diffMins / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  return `${Math.floor(diffHours / 24)}d ago`
}

export function StatusBadge({ draftChanges, lastDeployedAt }: StatusBadgeProps) {
  const [relativeTime, setRelativeTime] = React.useState<string>(() =>
    lastDeployedAt ? formatRelativeTime(lastDeployedAt) : ""
  )

  React.useEffect(() => {
    if (!lastDeployedAt) return
    const interval = setInterval(() => {
      setRelativeTime(formatRelativeTime(lastDeployedAt))
    }, 30_000)
    setRelativeTime(formatRelativeTime(lastDeployedAt))
    return () => clearInterval(interval)
  }, [lastDeployedAt])

  return (
    <div className="flex items-center gap-2.5">
      {draftChanges > 0 ? (
        <div className="flex items-center gap-1.5 bg-amber-50 border border-amber-200 rounded-full px-2.5 py-1">
          <span className="h-1.5 w-1.5 rounded-full bg-amber-400 animate-pulse" />
          <span className="text-xs font-medium text-amber-700">
            Draft &middot; {draftChanges} change{draftChanges !== 1 ? "s" : ""}
          </span>
        </div>
      ) : (
        <div className="flex items-center gap-1.5 bg-emerald-50 border border-emerald-200 rounded-full px-2.5 py-1">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          <span className="text-xs font-medium text-emerald-700">Live</span>
        </div>
      )}
      {relativeTime && (
        <span className="text-xs text-muted-foreground hidden sm:block">
          Updated {relativeTime}
        </span>
      )}
    </div>
  )
}
