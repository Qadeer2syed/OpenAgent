"use client"

import * as React from "react"
import useSWR from "swr"
import {
  AlertCircle,
  FileText,
  FileImage,
  FileCode,
  File,
  Trash2,
} from "lucide-react"
import { fetchSupportingDocs, SWR_KEYS } from "@/lib/api"
import { Badge } from "@/components/ui/Badge"
import { Skeleton } from "@/components/ui/Skeleton"
import { Button } from "@/components/ui/Button"
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card"
import { DropZone } from "@/components/shared/DropZone"
import { cn } from "@/lib/utils"
import type { SupportingDoc } from "@/lib/types"

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080"

function FileIcon({
  extension,
  className,
}: {
  extension: string
  className?: string
}) {
  switch (extension.toLowerCase()) {
    case "pdf":
    case "txt":
    case "md":
      return <FileText className={cn("h-5 w-5", className)} />
    case "png":
    case "jpg":
    case "jpeg":
    case "gif":
    case "svg":
      return <FileImage className={cn("h-5 w-5", className)} />
    case "json":
    case "yaml":
    case "yml":
    case "csv":
      return <FileCode className={cn("h-5 w-5", className)} />
    default:
      return <File className={cn("h-5 w-5", className)} />
  }
}

function getFileStyle(extension: string): {
  bg: string
  iconColor: string
  badgeVariant: "destructive" | "info" | "success" | "muted"
} {
  switch (extension.toLowerCase()) {
    case "pdf":
      return {
        bg: "bg-red-50",
        iconColor: "text-red-500",
        badgeVariant: "destructive",
      }
    case "md":
      return {
        bg: "bg-blue-50",
        iconColor: "text-blue-500",
        badgeVariant: "info",
      }
    case "txt":
      return {
        bg: "bg-secondary",
        iconColor: "text-muted-foreground",
        badgeVariant: "muted",
      }
    case "json":
    case "yaml":
    case "yml":
    case "csv":
      return {
        bg: "bg-emerald-50",
        iconColor: "text-emerald-600",
        badgeVariant: "success",
      }
    case "png":
    case "jpg":
    case "jpeg":
    case "gif":
    case "svg":
      return {
        bg: "bg-violet-50",
        iconColor: "text-violet-600",
        badgeVariant: "muted",
      }
    default:
      return {
        bg: "bg-secondary",
        iconColor: "text-muted-foreground",
        badgeVariant: "muted",
      }
  }
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  })
}

export default function SupportingDocsPage() {
  const [deleting, setDeleting] = React.useState<string | null>(null)

  const {
    data: docs,
    error,
    isLoading,
    mutate,
  } = useSWR<SupportingDoc[]>(SWR_KEYS.supportingDocs, fetchSupportingDocs, {
    revalidateOnFocus: false,
  })

  async function handleDelete(filename: string) {
    setDeleting(filename)
    try {
      const res = await fetch(
        `${BASE_URL}/api/config/supporting-docs/${encodeURIComponent(filename)}`,
        { method: "DELETE" }
      )
      if (!res.ok) {
        const body = await res.json().catch(() => ({ detail: "Delete failed" }))
        throw new Error(body.detail ?? "Delete failed")
      }
      await mutate()
    } catch (e) {
      console.error("Delete supporting doc error:", e)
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
              Supporting Docs
            </h1>
            <p className="text-muted-foreground mt-1 text-sm">
              Documents available to the agent during conversations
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
              accept={[".pdf", ".csv", ".png", ".jpg", ".md", ".txt"]}
              uploadUrl="/api/config/supporting-docs/upload"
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
                Failed to load supporting docs
              </p>
              <p className="text-xs text-muted-foreground mt-1">
                {error.message}
              </p>
            </div>
          </div>
        )}

        {/* Empty */}
        {docs && docs.length === 0 && (
          <div className="rounded-xl border border-border bg-muted/20 p-8 text-center">
            <FileText className="h-7 w-7 text-muted-foreground/30 mx-auto mb-2" />
            <p className="text-sm text-muted-foreground">
              No supporting documents uploaded
            </p>
            <p className="text-xs text-muted-foreground/60 mt-1">
              Upload files above or place them in config/supporting_docs/
            </p>
          </div>
        )}

        {/* File list */}
        {docs && docs.length > 0 && (
          <div className="space-y-2">
            {docs.map((doc) => {
              const style = getFileStyle(doc.extension)
              return (
                <div
                  key={doc.filename}
                  className="bg-card rounded-lg border border-border p-4 flex items-center gap-4 hover:shadow-sm transition-all duration-150 group"
                >
                  {/* Icon */}
                  <div
                    className={cn(
                      "h-10 w-10 rounded-lg flex items-center justify-center shrink-0",
                      style.bg
                    )}
                  >
                    <FileIcon
                      extension={doc.extension}
                      className={style.iconColor}
                    />
                  </div>

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-0.5">
                      <p className="text-sm font-medium text-foreground truncate">
                        {doc.filename}
                      </p>
                      <Badge
                        variant={style.badgeVariant}
                        className="text-xs uppercase shrink-0"
                      >
                        {doc.extension || "file"}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-muted-foreground">
                        {doc.size_kb} KB
                      </span>
                      <span className="text-muted-foreground/40 text-xs">·</span>
                      <span className="text-xs text-muted-foreground">
                        {formatDate(doc.last_modified)}
                      </span>
                    </div>
                  </div>

                  {/* Delete button */}
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => handleDelete(doc.filename)}
                    disabled={deleting === doc.filename}
                    className="h-7 w-7 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
