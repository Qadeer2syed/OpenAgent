"use client"

import * as React from "react"
import { CheckCircle, XCircle, Info, X } from "lucide-react"
import { useAgentStore } from "@/store/useAgentStore"
import { cn } from "@/lib/utils"

export function ToastProvider() {
  const { toast, clearToast } = useAgentStore()

  if (!toast) return null

  const config = {
    success: {
      icon: <CheckCircle className="h-4 w-4 text-white shrink-0" />,
      iconBg: "bg-emerald-500",
      title: "Success",
    },
    error: {
      icon: <XCircle className="h-4 w-4 text-white shrink-0" />,
      iconBg: "bg-destructive",
      title: "Error",
    },
    info: {
      icon: <Info className="h-4 w-4 text-white shrink-0" />,
      iconBg: "bg-blue-500",
      title: "Info",
    },
  }

  const { icon, iconBg } = config[toast.type]

  return (
    <div className="fixed bottom-6 right-6 z-50">
      <div className="animate-fade-in flex items-start gap-3 bg-card rounded-xl shadow-lg shadow-black/10 border border-border p-4 min-w-[300px] max-w-[400px]">
        <div
          className={cn(
            "h-8 w-8 rounded-full flex items-center justify-center shrink-0",
            iconBg
          )}
        >
          {icon}
        </div>
        <div className="flex-1 min-w-0 pt-0.5">
          <p className="text-sm font-medium text-foreground leading-snug">
            {toast.message}
          </p>
        </div>
        <button
          onClick={clearToast}
          className="shrink-0 text-muted-foreground hover:text-foreground transition-colors mt-0.5"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}
