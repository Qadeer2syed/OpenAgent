import * as React from "react"
import { Wrench, FileText, Volume2 } from "lucide-react"
import { Badge } from "@/components/ui/Badge"
import { TransitionRow } from "./TransitionRow"
import { cn } from "@/lib/utils"
import type { Step } from "@/lib/types"

function formatStepName(id: string): string {
  return id
    .split(/[-_]/)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

interface StepCardProps {
  step: Step
  index: number
}

export function StepCard({ step, index }: StepCardProps) {
  const isBuiltin = step.type === "builtin"
  const toolCount =
    (step.tools?.length ?? 0) + (isBuiltin && step.tool ? 1 : 0)
  const docCount = step.supporting_docs?.length ?? 0

  return (
    <div className="bg-card rounded-xl border border-border shadow-sm hover:shadow-md transition-shadow duration-200 overflow-hidden">
      {/* Step header */}
      <div className="flex items-center gap-3 p-5 pb-4">
        <div className="w-8 h-8 rounded-full bg-violet-50 border-2 border-violet-200 flex items-center justify-center shrink-0">
          <span className="text-sm font-bold text-violet-600">{index + 1}</span>
        </div>
        <div className="min-w-0 flex-1">
          <span className="text-base font-semibold text-foreground">
            {formatStepName(step.id)}
          </span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {isBuiltin && (
            <Badge variant="secondary" className="text-xs">
              builtin
            </Badge>
          )}
          {toolCount > 0 && (
            <Badge variant="info" className="text-xs">
              {toolCount} tool{toolCount !== 1 ? "s" : ""}
            </Badge>
          )}
          {docCount > 0 && (
            <Badge variant="muted" className="text-xs">
              {docCount} doc{docCount !== 1 ? "s" : ""}
            </Badge>
          )}
        </div>
      </div>

      {/* Divider */}
      <div className="border-t border-border mx-5" />

      {/* Say block */}
      {step.say && (
        <div className="mx-5 my-4 p-4 rounded-lg bg-slate-50 border border-slate-100">
          <div className="flex items-center gap-2 mb-2">
            <Volume2 className="h-3.5 w-3.5 text-slate-400 shrink-0" />
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
              Say
            </span>
          </div>
          <p className="text-sm text-slate-700 italic leading-relaxed">
            &ldquo;{step.say}&rdquo;
          </p>
        </div>
      )}

      {/* Tool call (builtin single tool) */}
      {isBuiltin && step.tool && (
        <div className="mx-5 mb-3 px-4 py-2.5 bg-blue-50 rounded-lg">
          <div className="flex items-center gap-2 flex-wrap">
            <Wrench className="h-3.5 w-3.5 text-blue-500 shrink-0" />
            <span className="text-xs text-blue-600 font-medium">Calls</span>
            <code className="text-xs font-mono text-blue-700 bg-blue-100 px-1.5 py-0.5 rounded">
              {step.tool}
            </code>
          </div>
        </div>
      )}

      {/* Tools list */}
      {step.tools && step.tools.length > 0 && (
        <div className="mx-5 mb-3 px-4 py-2.5 bg-blue-50 rounded-lg">
          <div className="flex items-center gap-2 flex-wrap">
            <Wrench className="h-3.5 w-3.5 text-blue-500 shrink-0" />
            <span className="text-xs text-blue-600 font-medium">Tools:</span>
            {step.tools.map((tool) => (
              <code
                key={tool}
                className="text-xs font-mono text-blue-700 bg-blue-100 px-1.5 py-0.5 rounded"
              >
                {tool}
              </code>
            ))}
          </div>
        </div>
      )}

      {/* Supporting docs */}
      {step.supporting_docs && step.supporting_docs.length > 0 && (
        <div className="mx-5 mb-3 px-4 py-2.5 bg-secondary rounded-lg">
          <div className="flex items-center gap-2 flex-wrap">
            <FileText className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
            <span className="text-xs text-muted-foreground font-medium">
              Docs:
            </span>
            {step.supporting_docs.map((doc) => (
              <code
                key={doc}
                className="text-xs font-mono text-foreground/70 bg-muted px-1.5 py-0.5 rounded"
              >
                {doc}
              </code>
            ))}
          </div>
        </div>
      )}

      {/* Transitions */}
      {step.transitions && step.transitions.length > 0 && (
        <div className="px-5 pb-4">
          <div className="space-y-0">
            {step.transitions.map((transition, tIdx) => (
              <TransitionRow key={tIdx} transition={transition} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
