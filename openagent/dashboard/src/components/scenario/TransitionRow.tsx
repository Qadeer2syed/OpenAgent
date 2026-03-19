import * as React from "react"
import { CornerDownRight } from "lucide-react"
import { Badge } from "@/components/ui/Badge"
import { cn } from "@/lib/utils"
import type { Transition } from "@/lib/types"

type BadgeVariant = "success" | "muted" | "warning" | "info" | "destructive"

function getConditionVariant(condition: string): BadgeVariant {
  const lower = condition.toLowerCase()
  if (
    lower.includes("success") ||
    lower.includes("confirmed") ||
    lower.includes("pass") ||
    lower.includes("eligible") ||
    lower.includes("provided") ||
    lower.includes("accept") ||
    lower.includes("done") ||
    lower.includes("complete") ||
    lower.includes("nothing_else")
  ) {
    return "success"
  }
  if (
    lower.includes("fail") ||
    lower.includes("error") ||
    lower.includes("not_provided") ||
    lower.includes("not_eligible") ||
    lower.includes("not_available") ||
    lower.includes("decline") ||
    lower.includes("refuse")
  ) {
    return "destructive"
  }
  if (
    lower.includes("flag") ||
    lower.includes("trigger") ||
    lower.includes("escalat") ||
    lower.includes("human") ||
    lower.includes("urgent")
  ) {
    return "warning"
  }
  if (
    lower.includes("tool") ||
    lower.includes("lookup") ||
    lower.includes("check") ||
    lower.includes("process") ||
    lower.includes("more_help")
  ) {
    return "info"
  }
  return "muted"
}

function formatCondition(condition: string): string {
  return condition.replace(/_/g, " ")
}

interface TransitionRowProps {
  transition: Transition
}

export function TransitionRow({ transition }: TransitionRowProps) {
  const variant = getConditionVariant(transition.condition)
  const formattedCondition = formatCondition(transition.condition)
  const target =
    transition.goto ??
    transition.action ??
    transition.fallback ??
    "end"

  return (
    <div className="flex items-center gap-2 py-1 text-xs flex-wrap">
      <CornerDownRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
      <Badge variant={variant} className="text-xs font-medium">
        {formattedCondition}
      </Badge>
      {(transition.goto || transition.action || transition.fallback) && (
        <>
          <span className="text-muted-foreground text-xs">proceed to</span>
          <span className="text-violet-600 font-medium font-mono hover:underline cursor-pointer">
            {formatCondition(target)}
          </span>
        </>
      )}
      {transition.retry !== undefined && (
        <span className="text-muted-foreground text-xs">
          · retry {transition.retry}x
        </span>
      )}
    </div>
  )
}
