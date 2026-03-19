"use client"

import * as React from "react"
import { Cpu } from "lucide-react"
import { cn } from "@/lib/utils"

function getMemoryLevel(contextUsage: number): {
  label: string
  color: string
  barColor: string
  pct: number
} {
  const pct = Math.min(100, Math.round(contextUsage * 100))
  if (pct < 50) {
    return {
      label: "High",
      color: "text-emerald-400",
      barColor: "bg-emerald-400",
      pct,
    }
  }
  if (pct < 80) {
    return {
      label: "Medium",
      color: "text-amber-400",
      barColor: "bg-amber-400",
      pct,
    }
  }
  return { label: "Low", color: "text-red-400", barColor: "bg-red-400", pct }
}

interface MemoryIndicatorProps {
  contextUsage?: number
}

export function MemoryIndicator({ contextUsage = 0 }: MemoryIndicatorProps) {
  const { label, color, barColor, pct } = getMemoryLevel(contextUsage)
  const remaining = 100 - pct

  return (
    <div className="px-3 py-3 border-t border-white/5">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-1.5">
          <Cpu className="h-3 w-3 text-white/30" />
          <span className="text-[10px] font-semibold uppercase tracking-widest text-white/40">
            Memory
          </span>
        </div>
        <span className={cn("text-[10px] font-semibold", color)}>{label}</span>
      </div>
      <div className="h-1 rounded-full bg-white/10 overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all duration-500", barColor)}
          style={{ width: `${remaining}%` }}
        />
      </div>
    </div>
  )
}
