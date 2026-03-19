"use client"

import * as React from "react"
import { Rocket } from "lucide-react"
import { Button } from "@/components/ui/Button"
import { deployAgent } from "@/lib/api"
import { useAgentStore } from "@/store/useAgentStore"

export function DeployButton() {
  const { isDeploying, setIsDeploying, setLastDeployedAt, showToast } =
    useAgentStore()

  async function handleDeploy() {
    setIsDeploying(true)
    try {
      const result = await deployAgent()
      setLastDeployedAt(result.deployed_at)
      showToast(`v${result.version} deployed successfully`, "success")
    } catch (err) {
      const message = err instanceof Error ? err.message : "Deploy failed"
      showToast(message, "error")
    } finally {
      setIsDeploying(false)
    }
  }

  return (
    <Button
      variant="default"
      size="sm"
      loading={isDeploying}
      onClick={handleDeploy}
      className="bg-violet-600 hover:bg-violet-700 text-white text-sm font-medium px-4 h-8 rounded-md shadow-sm gap-1.5 transition-colors duration-150"
    >
      <Rocket className="h-3.5 w-3.5 shrink-0" />
      Deploy
    </Button>
  )
}
