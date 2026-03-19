"use client"

import * as React from "react"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog"
import { createPatch } from "diff"
import type { ActionableRecommendation } from "@/lib/types"

interface ApplyConfirmDialogProps {
  rec: ActionableRecommendation
  open: boolean
  onOpenChange: (open: boolean) => void
  onConfirm: () => Promise<void>
}

export function ApplyConfirmDialog({
  rec,
  open,
  onOpenChange,
  onConfirm,
}: ApplyConfirmDialogProps) {
  const [loading, setLoading] = React.useState(false)

  const diff = React.useMemo(() => {
    if (rec.draft.is_new_file || rec.draft.original_content == null) {
      return rec.draft.content
        .split("\n")
        .map((line) => `+${line}`)
        .join("\n")
    }
    return createPatch(
      rec.file_path,
      rec.draft.original_content,
      rec.draft.content
    )
  }, [rec])

  const handleConfirm = async () => {
    setLoading(true)
    try {
      await onConfirm()
      onOpenChange(false)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl flex flex-col p-0 gap-0 max-h-[80vh] overflow-hidden">
        <DialogHeader className="p-4 border-b border-border shrink-0">
          <DialogTitle className="text-sm font-semibold">
            Stage for Deploy
          </DialogTitle>
          <p className="text-xs text-muted-foreground">{rec.file_path}</p>
        </DialogHeader>

        {!rec.draft.is_new_file && rec.draft.original_content == null && (
          <div className="px-4 py-2 bg-amber-50 dark:bg-amber-900/20 border-b border-amber-200 dark:border-amber-800/40 text-xs text-amber-800 dark:text-amber-300 shrink-0">
            Original content unavailable — showing full file.
          </div>
        )}

        <pre className="flex-1 overflow-auto p-4 text-[11px] font-mono bg-muted/30 whitespace-pre">
          {diff.split("\n").map((line, i) => (
            <span
              key={i}
              className={
                line.startsWith("+")
                  ? "block text-emerald-600"
                  : line.startsWith("-")
                  ? "block text-destructive"
                  : "block text-muted-foreground"
              }
            >
              {line}
            </span>
          ))}
        </pre>

        <DialogFooter className="p-4 border-t border-border shrink-0 flex-row items-center gap-2">
          <p className="text-xs text-muted-foreground mr-auto">
            Will be written to{" "}
            <code className="font-mono text-violet-600">{rec.file_path}</code>{" "}
            and staged for your next deploy.
          </p>
          <DialogClose asChild>
            <button className="px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground transition-colors">
              Cancel
            </button>
          </DialogClose>
          <button
            onClick={handleConfirm}
            disabled={loading}
            className="px-4 py-1.5 text-sm bg-violet-600 hover:bg-violet-700 disabled:opacity-50 text-white rounded-md font-medium transition-colors"
          >
            {loading ? "Staging…" : "Stage for Deploy"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
