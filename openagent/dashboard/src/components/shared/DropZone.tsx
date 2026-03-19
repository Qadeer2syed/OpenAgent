"use client"
import React, { useCallback, useState, useRef } from "react"
import { Upload, File, X, CheckCircle2, AlertCircle, Loader2 } from "lucide-react"
import { cn } from "@/lib/utils"

interface UploadFile {
  file: File
  status: "pending" | "uploading" | "done" | "error"
  error?: string
}

interface DropZoneProps {
  accept: string[]         // e.g. [".pdf", ".md", ".txt"]
  uploadUrl: string        // e.g. "/api/config/policies/upload"
  onUploadComplete?: () => void
  label?: string
  sublabel?: string
}

export function DropZone({ accept, uploadUrl, onUploadComplete, label, sublabel }: DropZoneProps) {
  const [isDragging, setIsDragging] = useState(false)
  const [files, setFiles] = useState<UploadFile[]>([])
  const inputRef = useRef<HTMLInputElement>(null)
  const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080"

  const handleFiles = useCallback((incoming: FileList | File[]) => {
    const arr = Array.from(incoming)
    setFiles(prev => {
      const startIdx = prev.length
      const newFiles: UploadFile[] = arr.map(f => ({ file: f, status: "pending" as const }))
      // Kick off uploads referencing the new absolute indices
      arr.forEach((f, i) => {
        uploadFile(f, startIdx + i)
      })
      return [...prev, ...newFiles]
    })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiBase, uploadUrl, onUploadComplete])

  async function uploadFile(file: File, idx: number) {
    setFiles(prev => prev.map((f, i) => i === idx ? { ...f, status: "uploading" } : f))
    try {
      const form = new FormData()
      form.append("file", file)
      const res = await fetch(`${apiBase}${uploadUrl}`, { method: "POST", body: form })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Upload failed" }))
        throw new Error(err.detail ?? "Upload failed")
      }
      setFiles(prev => prev.map((f, i) => i === idx ? { ...f, status: "done" } : f))
      onUploadComplete?.()
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Upload failed"
      setFiles(prev => prev.map((f, i) => i === idx ? { ...f, status: "error", error: message } : f))
    }
  }

  const onDragOver = (e: React.DragEvent) => { e.preventDefault(); setIsDragging(true) }
  const onDragLeave = () => setIsDragging(false)
  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    handleFiles(e.dataTransfer.files)
  }

  return (
    <div className="space-y-3">
      {/* Drop target */}
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        className={cn(
          "relative flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-10 cursor-pointer transition-all duration-200",
          isDragging
            ? "border-violet-400 bg-violet-50 scale-[1.01]"
            : "border-border hover:border-violet-300 hover:bg-violet-50/30"
        )}
      >
        <div className={cn(
          "flex h-12 w-12 items-center justify-center rounded-full transition-colors",
          isDragging ? "bg-violet-100" : "bg-muted"
        )}>
          <Upload className={cn("h-5 w-5", isDragging ? "text-violet-600" : "text-muted-foreground")} />
        </div>
        <div className="text-center">
          <p className="text-sm font-medium text-foreground">
            {label ?? "Drop files here or click to upload"}
          </p>
          <p className="text-xs text-muted-foreground mt-1">
            {sublabel ?? `Supports ${accept.join(", ")}`}
          </p>
        </div>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={accept.join(",")}
          className="hidden"
          onChange={e => e.target.files && handleFiles(e.target.files)}
        />
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="space-y-2">
          {files.map((uf, i) => (
            <div key={i} className="flex items-center gap-3 rounded-lg border bg-card px-4 py-2.5">
              <File className="h-4 w-4 text-muted-foreground shrink-0" />
              <span className="text-sm font-medium flex-1 truncate">{uf.file.name}</span>
              <span className="text-xs text-muted-foreground">{(uf.file.size / 1024).toFixed(0)} KB</span>
              {uf.status === "uploading" && <Loader2 className="h-4 w-4 animate-spin text-violet-500" />}
              {uf.status === "done" && <CheckCircle2 className="h-4 w-4 text-emerald-500" />}
              {uf.status === "error" && (
                <div className="flex items-center gap-1 text-destructive">
                  <AlertCircle className="h-4 w-4" />
                  <span className="text-xs">{uf.error}</span>
                </div>
              )}
              {(uf.status === "done" || uf.status === "error") && (
                <button
                  onClick={(e) => { e.stopPropagation(); setFiles(prev => prev.filter((_, j) => j !== i)) }}
                  className="text-muted-foreground hover:text-foreground ml-1"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
