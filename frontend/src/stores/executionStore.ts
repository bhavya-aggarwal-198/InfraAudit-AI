import { create } from "zustand";
import type { AuditExecutionEvent, SystemTelemetry } from "../types/api";

export interface GraphFilters {
  documentId: string;
  modelId: string;
  agentId: string;
  pipelineId: string;
  search: string;
  showInactive: boolean;
}

interface ExecutionState {
  selectedProjectId: string;
  selectedAuditId: string;
  sseStatus: "connected" | "reconnecting" | "disconnected";
  eventsByAudit: Record<string, AuditExecutionEvent[]>;
  telemetryHistory: SystemTelemetry[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  highlightedDocumentId: string | null;
  collapsedGroups: Record<string, boolean>;
  filters: GraphFilters;
  replayIndex: number | null; // null = live / latest; number = 0..events.length
  isPlayingReplay: boolean;

  setSelectedProjectId: (pid: string) => void;
  setSelectedAuditId: (aid: string) => void;
  setSseStatus: (st: "connected" | "reconnecting" | "disconnected") => void;
  ingestEvents: (auditId: string, incoming: AuditExecutionEvent[]) => void;
  pushTelemetry: (sample: SystemTelemetry) => void;
  setSelectedNodeId: (id: string | null) => void;
  setSelectedEdgeId: (id: string | null) => void;
  setHighlightedDocumentId: (id: string | null) => void;
  toggleGroupCollapsed: (groupKey: string) => void;
  setFilter: <K extends keyof GraphFilters>(key: K, val: GraphFilters[K]) => void;
  resetGraphFilters: () => void;
  setReplayIndex: (idx: number | null) => void;
  setIsPlayingReplay: (playing: boolean) => void;
}

const DEFAULT_FILTERS: GraphFilters = {
  documentId: "ALL",
  modelId: "ALL",
  agentId: "ALL",
  pipelineId: "ALL",
  search: "",
  showInactive: false,
};

function readStored(key: string): string {
  try {
    return typeof localStorage !== "undefined" ? localStorage.getItem(key) || "" : "";
  } catch {
    return "";
  }
}

function writeStored(key: string, val: string): void {
  try {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(key, val);
    }
  } catch {
    // ignore storage errors
  }
}

export const useExecutionStore = create<ExecutionState>((set) => ({
  selectedProjectId: readStored("infraaudit_selected_project"),
  selectedAuditId: readStored("infraaudit_selected_audit"),
  sseStatus: "disconnected",
  eventsByAudit: {},
  telemetryHistory: [],
  selectedNodeId: null,
  selectedEdgeId: null,
  highlightedDocumentId: null,
  collapsedGroups: {},
  filters: { ...DEFAULT_FILTERS },
  replayIndex: null,
  isPlayingReplay: false,

  setSelectedProjectId: (pid) => {
    writeStored("infraaudit_selected_project", pid);
    set({ selectedProjectId: pid });
  },

  setSelectedAuditId: (aid) => {
    writeStored("infraaudit_selected_audit", aid);
    set({ selectedAuditId: aid, replayIndex: null, isPlayingReplay: false });
  },

  setSseStatus: (sseStatus) => set({ sseStatus }),

  ingestEvents: (auditId, incoming) =>
    set((state) => {
      if (!incoming.length) return state;
      const existing = state.eventsByAudit[auditId] || [];
      const seenIds = new Set(existing.map((e) => e.id));
      const seenSeq = new Set(existing.map((e) => e.sequence_number));
      const merged = [...existing];
      for (const ev of incoming) {
        if (seenIds.has(ev.id) || seenSeq.has(ev.sequence_number)) continue;
        seenIds.add(ev.id);
        seenSeq.add(ev.sequence_number);
        merged.push(ev);
      }
      // Strictly monotonic ordering even when SSE messages arrive out-of-order
      merged.sort((a, b) => a.sequence_number - b.sequence_number);
      const bounded = merged.length > 1000 ? merged.slice(-1000) : merged;
      return {
        eventsByAudit: {
          ...state.eventsByAudit,
          [auditId]: bounded,
        },
      };
    }),

  pushTelemetry: (sample) =>
    set((state) => {
      const next = [...state.telemetryHistory, sample];
      return {
        telemetryHistory: next.length > 40 ? next.slice(-40) : next,
      };
    }),

  setSelectedNodeId: (selectedNodeId) => set({ selectedNodeId, selectedEdgeId: null }),
  setSelectedEdgeId: (selectedEdgeId) => set({ selectedEdgeId, selectedNodeId: null }),
  setHighlightedDocumentId: (highlightedDocumentId) => set({ highlightedDocumentId }),
  toggleGroupCollapsed: (groupKey) =>
    set((state) => ({
      collapsedGroups: {
        ...state.collapsedGroups,
        [groupKey]: !state.collapsedGroups[groupKey],
      },
    })),

  setFilter: (key, val) =>
    set((state) => ({
      filters: { ...state.filters, [key]: val },
    })),

  resetGraphFilters: () =>
    set({
      filters: { ...DEFAULT_FILTERS },
      selectedNodeId: null,
      selectedEdgeId: null,
      highlightedDocumentId: null,
    }),

  setReplayIndex: (replayIndex) => set({ replayIndex }),
  setIsPlayingReplay: (isPlayingReplay) => set({ isPlayingReplay }),
}));
