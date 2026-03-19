"use client"
import { usePathname, useRouter } from "next/navigation"
import { Sparkles } from "lucide-react"

export function PulseWidget() {
  const pathname = usePathname()
  const router = useRouter()
  if (pathname.startsWith("/pulse")) return null

  return (
    <button
      onClick={() => router.push("/pulse")}
      className="fixed bottom-6 right-6 z-50 flex items-center gap-2 rounded-full bg-violet-600 px-4 py-3 text-sm font-medium text-white shadow-lg shadow-violet-600/25 hover:bg-violet-700 hover:shadow-violet-600/40 transition-all duration-200 hover:scale-105 active:scale-95"
    >
      <Sparkles className="h-4 w-4" />
      <span>Ask Pulse</span>
    </button>
  )
}
