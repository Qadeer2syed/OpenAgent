"use client"

import * as React from "react"
import { History, Settings, ChevronDown } from "lucide-react"
import useSWR from "swr"
import { fetchStatus, SWR_KEYS } from "@/lib/api"
import { useAgentStore } from "@/store/useAgentStore"
import { DeployButton } from "@/components/shared/DeployButton"
import { StatusBadge } from "@/components/shared/StatusBadge"
import { Button } from "@/components/ui/Button"
import { Separator } from "@/components/ui/separator"
import { cn } from "@/lib/utils"
import type { StatusResponse } from "@/lib/types"

const MODES = ["Multi-modal", "Voice only", "Chat only"]

export function TopBar() {
  const { agentMode, setAgentMode, setStatus, lastDeployedAt } =
    useAgentStore()
  const [modeOpen, setModeOpen] = React.useState(false)

  const { data: status } = useSWR<StatusResponse>(
    SWR_KEYS.status,
    fetchStatus,
    {
      refreshInterval: 5000,
      onSuccess: (data) => setStatus(data),
    }
  )

  const draftCount = status?.draft_changes?.length ?? 0
  const agentName = status?.agent ?? "Agent"
  const deployedAt =
    lastDeployedAt ?? (status?.live_version ? null : null)

  return (
    <header className="h-14 flex items-center justify-between px-5 bg-background border-b border-border shrink-0">
      {/* Left: agent name */}
      <div className="flex items-center gap-3 min-w-0">
        <div className="min-w-0">
          <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider leading-none mb-0.5">
            Agent
          </p>
          <h1 className="text-sm font-semibold text-foreground truncate leading-none">
            {agentName}
          </h1>
        </div>
        {status?.live_version && (
          <>
            <Separator orientation="vertical" className="h-6" />
            <span className="text-xs text-muted-foreground hidden md:block font-mono">
              v{status.live_version}
            </span>
          </>
        )}
      </div>

      {/* Center: mode selector */}
      <div className="relative">
        <button
          onClick={() => setModeOpen(!modeOpen)}
          className={cn(
            "flex items-center gap-1.5 text-sm text-foreground bg-secondary border border-border rounded-lg px-3 py-1.5 transition-all duration-150",
            "hover:bg-accent hover:border-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          )}
        >
          <span className="text-sm font-medium">{agentMode}</span>
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
        </button>

        {modeOpen && (
          <>
            <div
              className="fixed inset-0 z-10"
              onClick={() => setModeOpen(false)}
            />
            <div className="absolute top-full left-1/2 -translate-x-1/2 mt-1.5 bg-popover border border-border rounded-lg shadow-lg shadow-black/10 z-20 min-w-[160px] py-1 animate-fade-in">
              {MODES.map((mode) => (
                <button
                  key={mode}
                  onClick={() => {
                    setAgentMode(mode)
                    setModeOpen(false)
                  }}
                  className={cn(
                    "w-full text-left px-3 py-2 text-sm transition-colors hover:bg-accent",
                    mode === agentMode
                      ? "text-primary font-medium"
                      : "text-foreground"
                  )}
                >
                  {mode}
                </button>
              ))}
            </div>
          </>
        )}
      </div>

      {/* Right: status + controls */}
      <div className="flex items-center gap-2">
        <StatusBadge
          draftChanges={draftCount}
          lastDeployedAt={deployedAt}
        />

        <Separator orientation="vertical" className="h-5 mx-1" />

        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 text-muted-foreground hover:text-foreground"
          title="History"
        >
          <History className="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 text-muted-foreground hover:text-foreground"
          title="Settings"
        >
          <Settings className="h-4 w-4" />
        </Button>

        <Separator orientation="vertical" className="h-5 mx-1" />

        <DeployButton />
      </div>
    </header>
  )
}
