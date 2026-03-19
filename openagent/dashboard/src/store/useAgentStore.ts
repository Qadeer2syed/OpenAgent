import { create } from "zustand";
import type { StatusResponse } from "@/lib/types";

interface AgentStore {
  // Selected scenario slug
  selectedScenario: string | null;
  setSelectedScenario: (slug: string | null) => void;

  // Sidebar collapsed state
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;

  // Agent mode
  agentMode: string;
  setAgentMode: (mode: string) => void;

  // Status data (shared across layout)
  status: StatusResponse | null;
  setStatus: (status: StatusResponse | null) => void;

  // Deploy state
  isDeploying: boolean;
  setIsDeploying: (v: boolean) => void;
  lastDeployedAt: string | null;
  setLastDeployedAt: (v: string | null) => void;

  // Toast notification
  toast: { message: string; type: "success" | "error" | "info" } | null;
  showToast: (
    message: string,
    type?: "success" | "error" | "info",
  ) => void;
  clearToast: () => void;

  // Sidebar section collapse state
  collapsedSections: Record<string, boolean>;
  toggleSection: (section: string) => void;
}

export const useAgentStore = create<AgentStore>((set) => ({
  selectedScenario: null,
  setSelectedScenario: (slug) => set({ selectedScenario: slug }),

  sidebarCollapsed: false,
  setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
  toggleSidebar: () =>
    set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),

  agentMode: "Multi-modal",
  setAgentMode: (mode) => set({ agentMode: mode }),

  status: null,
  setStatus: (status) => set({ status }),

  isDeploying: false,
  setIsDeploying: (v) => set({ isDeploying: v }),
  lastDeployedAt: null,
  setLastDeployedAt: (v) => set({ lastDeployedAt: v }),

  toast: null,
  showToast: (message, type = "info") => {
    set({ toast: { message, type } });
    // Auto-dismiss after 4 seconds
    setTimeout(() => set({ toast: null }), 4000);
  },
  clearToast: () => set({ toast: null }),

  collapsedSections: {
    scenarios: false,
    supporting_docs: false,
    brand: true,
    rules: true,
  },
  toggleSection: (section) =>
    set((state) => ({
      collapsedSections: {
        ...state.collapsedSections,
        [section]: !state.collapsedSections[section],
      },
    })),
}));
