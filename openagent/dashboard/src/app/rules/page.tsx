"use client"

import * as React from "react"
import useSWR from "swr"
import { AlertCircle, BookOpen, ChevronRight, Tag } from "lucide-react"
import { fetchRules, fetchRuleContent, SWR_KEYS } from "@/lib/api"
import { Badge } from "@/components/ui/Badge"
import { Skeleton } from "@/components/ui/Skeleton"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { cn } from "@/lib/utils"
import type { RuleContent, RuleFile } from "@/lib/types"

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  })
}

function RuleViewer({
  name,
  open,
  onClose,
}: {
  name: string
  open: boolean
  onClose: () => void
}) {
  const { data, isLoading, error } = useSWR<RuleContent>(
    open ? SWR_KEYS.rule(name) : null,
    () => fetchRuleContent(name),
    { revalidateOnFocus: false }
  )

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col p-0 gap-0">
        <DialogHeader className="px-5 py-4 border-b border-border">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-muted-foreground" />
            <DialogTitle className="text-sm font-semibold font-mono">
              {name}
            </DialogTitle>
          </div>
        </DialogHeader>
        <div className="flex-1 overflow-y-auto p-5 scrollbar-thin">
          {isLoading && (
            <div className="space-y-3">
              {[1, 2, 3, 4].map((i) => (
                <Skeleton key={i} className="h-20 w-full rounded-lg" />
              ))}
            </div>
          )}
          {error && (
            <p className="text-sm text-destructive">
              Failed to load: {error.message}
            </p>
          )}
          {data && (
            <div className="space-y-4">
              {data.description && (
                <p className="text-sm text-muted-foreground">
                  {data.description}
                </p>
              )}

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground mb-3">
                  Rules ({data.rules?.length ?? 0})
                </h3>
                <div className="space-y-2">
                  {(data.rules ?? []).map((rule, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-border overflow-hidden text-xs"
                    >
                      <div className="px-3 py-2.5 bg-secondary border-b border-border">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                          Condition
                        </span>
                        <pre className="text-foreground font-mono text-xs whitespace-pre-wrap mt-1">
                          {JSON.stringify(rule.condition, null, 2)}
                        </pre>
                      </div>
                      <div className="px-3 py-2.5 bg-emerald-50/50">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                          Result
                        </span>
                        <pre className="text-emerald-800 font-mono text-xs whitespace-pre-wrap mt-1">
                          {JSON.stringify(rule.result, null, 2)}
                        </pre>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {data.default && Object.keys(data.default).length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-widest text-muted-foreground mb-3">
                    Default
                  </h3>
                  <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5">
                    <pre className="text-amber-800 font-mono text-xs whitespace-pre-wrap">
                      {JSON.stringify(data.default, null, 2)}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

export default function RulesPage() {
  const [selected, setSelected] = React.useState<string | null>(null)

  const {
    data: rules,
    error,
    isLoading,
  } = useSWR<RuleFile[]>(SWR_KEYS.rules, fetchRules, {
    revalidateOnFocus: false,
  })

  return (
    <div className="p-6">
      <div className="max-w-3xl">
        {/* Header */}
        <div className="mb-6">
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Rules
          </h1>
          <p className="text-muted-foreground mt-1 text-sm">
            Decision rules that constrain and guide agent behavior
          </p>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Loading */}
        {isLoading && (
          <div className="space-y-3">
            {[1, 2].map((i) => (
              <Skeleton key={i} className="h-16 w-full rounded-lg" />
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="rounded-lg border border-destructive/20 bg-destructive/5 p-4 flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-foreground">
                Failed to load rules
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {error.message}
              </p>
            </div>
          </div>
        )}

        {/* Empty */}
        {rules && rules.length === 0 && (
          <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
            <BookOpen className="h-8 w-8 text-muted-foreground/30 mx-auto mb-3" />
            <p className="text-sm font-medium text-muted-foreground">
              No rule files found
            </p>
            <p className="text-xs text-muted-foreground/60 mt-1">
              Add JSON files to config/rules/
            </p>
          </div>
        )}

        {/* Rule cards */}
        {rules && rules.length > 0 && (
          <div className="space-y-2">
            {rules.map((rule) => (
              <button
                key={rule.filename}
                onClick={() => setSelected(rule.name)}
                className="w-full bg-card rounded-lg border border-border p-4 hover:border-violet-200 hover:shadow-md transition-all duration-150 text-left group"
              >
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 rounded-lg bg-orange-50 flex items-center justify-center shrink-0">
                    <BookOpen className="h-5 w-5 text-orange-500" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-0.5">
                      <p className="text-sm font-medium text-foreground font-mono truncate">
                        {rule.name}
                      </p>
                      <Badge variant="muted" className="text-xs shrink-0">
                        .json
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-muted-foreground">
                        {rule.size_kb} KB
                      </span>
                      <span className="text-muted-foreground/40 text-xs">·</span>
                      <span className="text-xs text-muted-foreground">
                        Modified {formatDate(rule.last_modified)}
                      </span>
                    </div>
                  </div>
                  <ChevronRight className="h-4 w-4 text-muted-foreground shrink-0 group-hover:text-foreground group-hover:translate-x-0.5 transition-all duration-150" />
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {selected && (
        <RuleViewer
          name={selected}
          open={!!selected}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  )
}
