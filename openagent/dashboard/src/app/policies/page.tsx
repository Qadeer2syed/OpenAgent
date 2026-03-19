"use client"

import * as React from "react"
import useSWR from "swr"
import { AlertCircle, FileText, Trash2, Eye } from "lucide-react"
import { fetchPolicies, fetchPolicyContent, SWR_KEYS } from "@/lib/api"
import { Skeleton } from "@/components/ui/Skeleton"
import { Button } from "@/components/ui/Button"
import { Badge } from "@/components/ui/Badge"
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DropZone } from "@/components/shared/DropZone"
import { cn } from "@/lib/utils"
import type { PolicyContent, PolicyFile } from "@/lib/types"

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080"

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  })
}

function getFileAccent(filename: string): {
  bg: string
  iconColor: string
  badgeVariant: "destructive" | "info" | "muted"
} {
  const ext = filename.split(".").pop()?.toLowerCase() ?? ""
  if (ext === "pdf") {
    return {
      bg: "bg-red-50",
      iconColor: "text-red-500",
      badgeVariant: "destructive",
    }
  }
  if (ext === "md") {
    return {
      bg: "bg-blue-50",
      iconColor: "text-blue-500",
      badgeVariant: "info",
    }
  }
  return {
    bg: "bg-secondary",
    iconColor: "text-muted-foreground",
    badgeVariant: "muted",
  }
}

function PolicyViewer({
  filename,
  open,
  onClose,
}: {
  filename: string
  open: boolean
  onClose: () => void
}) {
  const { data, isLoading, error } = useSWR<PolicyContent>(
    open ? SWR_KEYS.policy(filename) : null,
    () => fetchPolicyContent(filename),
    { revalidateOnFocus: false }
  )

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col p-0 gap-0">
        <DialogHeader className="px-5 py-4 border-b border-border">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-muted-foreground" />
            <DialogTitle className="text-sm font-semibold">
              {filename}
            </DialogTitle>
          </div>
        </DialogHeader>
        <div className="flex-1 overflow-y-auto p-5 scrollbar-thin">
          {isLoading && (
            <div className="space-y-2">
              {[1, 2, 3, 4, 5].map((i) => (
                <Skeleton key={i} className="h-4 w-full" />
              ))}
            </div>
          )}
          {error && (
            <p className="text-sm text-destructive">
              Failed to load: {error.message}
            </p>
          )}
          {data && (
            <pre className="text-xs text-foreground/80 whitespace-pre-wrap font-mono leading-relaxed bg-muted/50 rounded-lg p-4 overflow-auto">
              {data.content}
            </pre>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

export default function PoliciesPage() {
  const [selected, setSelected] = React.useState<string | null>(null)
  const [deleting, setDeleting] = React.useState<string | null>(null)

  const {
    data: policies,
    error,
    isLoading,
    mutate,
  } = useSWR<PolicyFile[]>(SWR_KEYS.policies, fetchPolicies, {
    revalidateOnFocus: false,
  })

  async function handleDelete(filename: string) {
    setDeleting(filename)
    try {
      const res = await fetch(
        `${BASE_URL}/api/config/policies/${encodeURIComponent(filename)}`,
        { method: "DELETE" }
      )
      if (!res.ok) {
        const body = await res.json().catch(() => ({ detail: "Delete failed" }))
        throw new Error(body.detail ?? "Delete failed")
      }
      await mutate()
    } catch (e) {
      console.error("Delete policy error:", e)
    } finally {
      setDeleting(null)
    }
  }

  return (
    <div className="p-6">
      <div className="max-w-3xl">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Policies
            </h1>
            <p className="text-muted-foreground mt-1 text-sm">
              Policy documents indexed for RAG retrieval during agent conversations
            </p>
          </div>
        </div>

        <div className="border-t border-border mb-6" />

        {/* Upload section */}
        <Card className="mb-6">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-semibold">Upload Documents</CardTitle>
          </CardHeader>
          <CardContent>
            <DropZone
              accept={[".pdf", ".md", ".txt"]}
              uploadUrl="/api/config/policies/upload"
              onUploadComplete={() => mutate()}
            />
          </CardContent>
        </Card>

        {/* Loading */}
        {isLoading && (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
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
                Failed to load policies
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {error.message}
              </p>
            </div>
          </div>
        )}

        {/* Empty */}
        {policies && policies.length === 0 && (
          <div className="rounded-xl border-2 border-dashed border-border p-12 text-center">
            <FileText className="h-8 w-8 text-muted-foreground/30 mx-auto mb-3" />
            <p className="text-sm font-medium text-muted-foreground">
              No policy files found
            </p>
            <p className="text-xs text-muted-foreground/60 mt-1">
              Upload files above or add them to config/policies/
            </p>
          </div>
        )}

        {/* File list */}
        {policies && policies.length > 0 && (
          <div className="space-y-2">
            {policies.map((policy) => {
              const accent = getFileAccent(policy.filename)
              const ext =
                policy.filename.split(".").pop()?.toLowerCase() ?? "file"
              return (
                <div
                  key={policy.filename}
                  className="bg-card rounded-lg border border-border p-4 flex items-center gap-4 hover:shadow-sm transition-all duration-150"
                >
                  {/* Icon */}
                  <div
                    className={cn(
                      "h-10 w-10 rounded-lg flex items-center justify-center shrink-0",
                      accent.bg
                    )}
                  >
                    <FileText className={cn("h-5 w-5", accent.iconColor)} />
                  </div>

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-foreground truncate">
                      {policy.filename}
                    </p>
                    <div className="flex items-center gap-2 mt-0.5">
                      <Badge
                        variant={accent.badgeVariant}
                        className="text-xs uppercase"
                      >
                        {ext}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        {policy.size_kb} KB
                      </span>
                      <span className="text-xs text-muted-foreground/50">·</span>
                      <span className="text-xs text-muted-foreground">
                        {formatDate(policy.last_modified)}
                      </span>
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="flex items-center gap-1 shrink-0">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setSelected(policy.filename)}
                      className="h-8 px-3 text-xs gap-1.5"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      View
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleDelete(policy.filename)}
                      disabled={deleting === policy.filename}
                      className="h-8 px-3 text-xs gap-1.5 text-destructive hover:text-destructive hover:bg-destructive/10"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {selected && (
        <PolicyViewer
          filename={selected}
          open={!!selected}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  )
}
