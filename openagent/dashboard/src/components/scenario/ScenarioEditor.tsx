"use client"

import * as React from "react"
import useSWR from "swr"
import { AlertCircle, RefreshCw, Zap, Layers } from "lucide-react"
import { fetchScenario, SWR_KEYS } from "@/lib/api"
import { StepCard } from "./StepCard"
import { Skeleton } from "@/components/ui/Skeleton"
import { Badge } from "@/components/ui/Badge"
import { Button } from "@/components/ui/Button"
import { cn } from "@/lib/utils"
import type { Scenario } from "@/lib/types"

interface ScenarioEditorProps {
  slug: string
}

export function ScenarioEditor({ slug }: ScenarioEditorProps) {
  const {
    data: scenario,
    error,
    isLoading,
    mutate,
  } = useSWR<Scenario>(
    slug ? SWR_KEYS.scenario(slug) : null,
    () => fetchScenario(slug),
    { revalidateOnFocus: false }
  )

  if (isLoading) {
    return (
      <div className="p-6 space-y-4 max-w-3xl animate-fade-in">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96" />
        <div className="flex gap-2">
          <Skeleton className="h-6 w-24 rounded-full" />
          <Skeleton className="h-6 w-20 rounded-full" />
        </div>
        <div className="mt-6 space-y-4">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-48 w-full rounded-xl" />
          ))}
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="p-6 max-w-xl">
        <div className="rounded-xl border border-destructive/20 bg-destructive/5 p-5 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-foreground">
              Failed to load scenario
            </p>
            <p className="text-xs text-muted-foreground mt-1">
              {error.message}
            </p>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => mutate()}
              className="mt-2 h-7 px-2 text-xs text-destructive hover:text-destructive hover:bg-destructive/10"
            >
              <RefreshCw className="h-3 w-3" />
              Retry
            </Button>
          </div>
        </div>
      </div>
    )
  }

  if (!scenario) return null

  return (
    <div className="p-6 max-w-3xl animate-fade-in">
      {/* Scenario header */}
      <div className="mb-6">
        <h2 className="text-2xl font-bold tracking-tight text-foreground">
          {scenario.name}
        </h2>
        {scenario.description && (
          <p className="text-muted-foreground mt-1 text-sm">
            {scenario.description}
          </p>
        )}
        <div className="flex items-center gap-2 flex-wrap mt-3">
          <div className="flex items-center gap-1.5">
            <Zap className="h-3.5 w-3.5 text-muted-foreground" />
          </div>
          <Badge variant="info" className="text-xs">
            {scenario.trigger}
          </Badge>
          <Badge variant="secondary" className="text-xs">
            <Layers className="h-3 w-3 mr-1" />
            {scenario.steps?.length ?? 0} steps
          </Badge>
        </div>
      </div>

      {/* Divider */}
      <div className="border-t border-border mb-6" />

      {/* Steps */}
      {scenario.steps && scenario.steps.length > 0 ? (
        <div className="space-y-2">
          {scenario.steps.map((step, idx) => (
            <React.Fragment key={step.id}>
              <StepCard step={step} index={idx} />
              {idx < scenario.steps.length - 1 && (
                <div className="flex justify-start ml-9">
                  <div className="w-px h-4 border-l-2 border-dashed border-border" />
                </div>
              )}
            </React.Fragment>
          ))}
        </div>
      ) : (
        <div className="rounded-xl border-2 border-dashed border-border p-10 text-center">
          <p className="text-sm text-muted-foreground">No steps defined yet</p>
          <p className="text-xs text-muted-foreground/70 mt-1">
            Add steps to this scenario&apos;s YAML file
          </p>
        </div>
      )}
    </div>
  )
}
