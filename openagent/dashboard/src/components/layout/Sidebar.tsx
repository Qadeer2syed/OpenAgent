"use client"

import * as React from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import {
  ChevronDown,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  FileText,
  FolderOpen,
  MoreHorizontal,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Star,
  BarChart3,
  Zap,
  BookOpen,
  Tag,
  TrendingUp,
} from "lucide-react"
import useSWR from "swr"
import { fetchScenarios, fetchSupportingDocs, SWR_KEYS } from "@/lib/api"
import { useAgentStore } from "@/store/useAgentStore"
import { MemoryIndicator } from "@/components/shared/MemoryIndicator"
import { cn } from "@/lib/utils"
import type { ScenarioSummary, SupportingDoc } from "@/lib/types"

const DOT_COLORS = [
  "bg-orange-400",
  "bg-emerald-400",
  "bg-blue-400",
  "bg-violet-400",
  "bg-pink-400",
  "bg-amber-400",
]

function getDotColor(index: number): string {
  return DOT_COLORS[index % DOT_COLORS.length]
}

interface NavItemProps {
  href: string
  icon: React.ReactNode
  label: string
  collapsed: boolean
}

function NavItem({ href, icon, label, collapsed }: NavItemProps) {
  const pathname = usePathname()
  const isActive =
    pathname === href || (href !== "/" && pathname.startsWith(href))

  return (
    <Link
      href={href}
      title={collapsed ? label : undefined}
      className={cn(
        "flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-all duration-150 cursor-pointer",
        isActive
          ? "bg-white/10 text-white font-medium"
          : "text-white/60 hover:text-white hover:bg-white/5"
      )}
    >
      <span className="shrink-0 w-4 h-4 flex items-center justify-center">
        {icon}
      </span>
      {!collapsed && <span className="truncate">{label}</span>}
    </Link>
  )
}

interface CollapsibleSectionProps {
  sectionKey: string
  label: string
  children: React.ReactNode
  collapsed: boolean
}

function CollapsibleSection({
  sectionKey,
  label,
  children,
  collapsed,
}: CollapsibleSectionProps) {
  const { collapsedSections, toggleSection } = useAgentStore()
  const isOpen = !collapsedSections[sectionKey]

  if (collapsed) {
    return <div className="mt-2">{children}</div>
  }

  return (
    <div className="mt-4">
      <button
        onClick={() => toggleSection(sectionKey)}
        className="w-full flex items-center justify-between px-3 py-1 text-[10px] font-semibold uppercase tracking-widest text-white/30 hover:text-white/50 transition-colors"
      >
        <span>{label}</span>
        {isOpen ? (
          <ChevronDown className="h-3 w-3" />
        ) : (
          <ChevronRight className="h-3 w-3" />
        )}
      </button>
      {isOpen && <div className="mt-1">{children}</div>}
    </div>
  )
}

export function Sidebar() {
  const router = useRouter()
  const pathname = usePathname()
  const {
    sidebarCollapsed,
    toggleSidebar,
    selectedScenario,
    setSelectedScenario,
  } = useAgentStore()

  const { data: scenarios } = useSWR<ScenarioSummary[]>(
    SWR_KEYS.scenarios,
    fetchScenarios,
    { revalidateOnFocus: false }
  )

  const { data: supportingDocs } = useSWR<SupportingDoc[]>(
    SWR_KEYS.supportingDocs,
    fetchSupportingDocs,
    { revalidateOnFocus: false }
  )

  function handleScenarioClick(slug: string) {
    setSelectedScenario(slug)
    router.push(`/scenarios/${encodeURIComponent(slug)}`)
  }

  const scenarioSlugFromPath = pathname.match(/\/scenarios\/([^/]+)/)?.[1]
  const activeSlug = scenarioSlugFromPath
    ? decodeURIComponent(scenarioSlugFromPath)
    : selectedScenario

  return (
    <aside
      className={cn(
        "flex flex-col shrink-0 bg-sidebar-bg border-r border-sidebar-border transition-all duration-200",
        sidebarCollapsed ? "w-14" : "w-60"
      )}
    >
      {/* Logo */}
      <div className="flex items-center justify-between px-3 py-4 border-b border-sidebar-border min-h-[56px]">
        {!sidebarCollapsed && (
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-7 w-7 rounded-lg bg-violet-600 flex items-center justify-center shrink-0 shadow-lg shadow-violet-900/50">
              <Zap className="h-4 w-4 text-white" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-white truncate leading-tight tracking-tight">
                OpenAgent
              </p>
              <p className="text-[10px] text-white/40 truncate leading-tight">
                Dashboard
              </p>
            </div>
          </div>
        )}
        {sidebarCollapsed && (
          <div className="h-7 w-7 rounded-lg bg-violet-600 flex items-center justify-center mx-auto shadow-lg shadow-violet-900/50">
            <Zap className="h-4 w-4 text-white" />
          </div>
        )}
        <button
          onClick={toggleSidebar}
          className="p-1 rounded-md text-white/30 hover:text-white/70 hover:bg-white/5 transition-colors shrink-0"
          title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {sidebarCollapsed ? (
            <ChevronsRight className="h-4 w-4" />
          ) : (
            <ChevronsLeft className="h-4 w-4" />
          )}
        </button>
      </div>

      {/* Search */}
      {!sidebarCollapsed && (
        <div className="px-3 py-2.5">
          <div className="flex items-center gap-2 bg-white/5 border border-white/10 rounded-lg px-2.5 py-1.5 focus-within:border-violet-500/50 transition-colors">
            <Search className="h-3.5 w-3.5 text-white/30 shrink-0" />
            <input
              type="text"
              placeholder="Search..."
              className="bg-transparent text-xs text-white/70 placeholder:text-white/30 outline-none w-full"
            />
          </div>
        </div>
      )}

      {/* Main nav section header */}
      {!sidebarCollapsed && (
        <div className="px-3 mt-1 mb-1">
          <span className="text-[10px] font-semibold uppercase tracking-widest text-white/30">
            Navigation
          </span>
        </div>
      )}

      {/* Main nav */}
      <nav className="px-2 space-y-0.5">
        <NavItem
          href="/policies"
          icon={<ShieldCheck className="h-4 w-4" />}
          label="Policies"
          collapsed={sidebarCollapsed}
        />
        <NavItem
          href="/data-sources"
          icon={<Settings2 className="h-4 w-4" />}
          label="Data Sources"
          collapsed={sidebarCollapsed}
        />
        <NavItem
          href="/brand"
          icon={<Star className="h-4 w-4" />}
          label="Personalization"
          collapsed={sidebarCollapsed}
        />
        <NavItem
          href="/evaluation"
          icon={<BarChart3 className="h-4 w-4" />}
          label="Evaluation"
          collapsed={sidebarCollapsed}
        />
        <NavItem
          href="/insights"
          icon={<TrendingUp className="h-4 w-4" />}
          label="Insights"
          collapsed={sidebarCollapsed}
        />
        <NavItem
          href="/rules"
          icon={<Tag className="h-4 w-4" />}
          label="Advanced"
          collapsed={sidebarCollapsed}
        />
      </nav>

      {/* Pulse nav item */}
      <div className="px-2 mt-1">
        <Link
          href="/pulse"
          title={sidebarCollapsed ? "Pulse" : undefined}
          className={cn(
            "flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-all duration-150 cursor-pointer",
            pathname === "/pulse" || pathname.startsWith("/pulse")
              ? "bg-violet-900/40 text-violet-100 font-medium"
              : "text-violet-300 hover:text-violet-100 hover:bg-violet-900/30"
          )}
        >
          <span className="shrink-0 w-4 h-4 flex items-center justify-center">
            <Sparkles className="h-4 w-4" />
          </span>
          {!sidebarCollapsed && <span className="truncate">Pulse</span>}
        </Link>
      </div>

      {/* Divider */}
      <div className="mx-3 my-2 border-t border-white/5" />

      {/* Scrollable content */}
      <div className="flex-1 overflow-y-auto px-2 pb-2 min-h-0 scrollbar-sidebar">
        {/* Scenarios */}
        <CollapsibleSection
          sectionKey="scenarios"
          label="Scenarios"
          collapsed={sidebarCollapsed}
        >
          <div className="space-y-0.5">
            {(scenarios ?? []).map((scenario, idx) => {
              const isActive = scenario.slug === activeSlug
              return (
                <button
                  key={scenario.slug}
                  onClick={() => handleScenarioClick(scenario.slug)}
                  title={sidebarCollapsed ? scenario.name : undefined}
                  className={cn(
                    "w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left transition-all duration-150 group",
                    isActive
                      ? "bg-white/5 text-white border-l-2 border-violet-400 pl-[10px]"
                      : "text-white/60 hover:bg-white/5 hover:text-white border-l-2 border-transparent pl-[10px]"
                  )}
                >
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full shrink-0",
                      getDotColor(idx)
                    )}
                  />
                  {!sidebarCollapsed && (
                    <>
                      <span className="text-xs truncate flex-1 leading-relaxed">
                        {scenario.name}
                      </span>
                      <MoreHorizontal className="h-3 w-3 shrink-0 opacity-0 group-hover:opacity-60 transition-opacity" />
                    </>
                  )}
                </button>
              )
            })}
            {!scenarios && !sidebarCollapsed && (
              <div className="space-y-1 px-3">
                {[1, 2, 3].map((i) => (
                  <div
                    key={i}
                    className="h-7 bg-white/5 rounded-lg animate-pulse"
                  />
                ))}
              </div>
            )}
            {scenarios?.length === 0 && !sidebarCollapsed && (
              <p className="text-xs text-white/30 px-3 py-1">
                No scenarios yet
              </p>
            )}
          </div>
        </CollapsibleSection>

        {/* Supporting docs */}
        <CollapsibleSection
          sectionKey="supporting_docs"
          label="Supporting Docs"
          collapsed={sidebarCollapsed}
        >
          <div className="space-y-0.5">
            {(supportingDocs ?? []).map((doc) => (
              <Link
                key={doc.filename}
                href="/supporting-docs"
                title={sidebarCollapsed ? doc.filename : undefined}
                className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-white/50 hover:bg-white/5 hover:text-white/80 transition-all duration-150"
              >
                <FileText className="h-3.5 w-3.5 shrink-0 text-white/30" />
                {!sidebarCollapsed && (
                  <span className="text-xs truncate">{doc.filename}</span>
                )}
              </Link>
            ))}
            {!supportingDocs && !sidebarCollapsed && (
              <div className="space-y-1 px-3">
                {[1, 2].map((i) => (
                  <div
                    key={i}
                    className="h-6 bg-white/5 rounded-lg animate-pulse"
                  />
                ))}
              </div>
            )}
            {supportingDocs?.length === 0 && !sidebarCollapsed && (
              <Link
                href="/supporting-docs"
                className="flex items-center gap-2.5 px-3 py-2 text-xs text-white/30 hover:text-white/60 transition-colors"
              >
                <FolderOpen className="h-3.5 w-3.5" />
                <span>No docs uploaded</span>
              </Link>
            )}
          </div>
        </CollapsibleSection>
      </div>

      {/* Memory indicator */}
      <MemoryIndicator contextUsage={0.15} />
    </aside>
  )
}
