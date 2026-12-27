import { create } from "zustand";
import { authedFetch } from "../lib/api";

const API = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1`;

export interface CoverageReport {
  source_id: string;
  origin: string;
  lifecycle: string;
  total_segments: number;
  processed_segments: number;
  unprocessed_segments: number;
  pending_segments: number;
  rejected_segments: number;
  conflicting_segments: number;
  validated_segments: number;
  consolidated_segments: number;
  obsolete_segments: number;
  coverage_ratio: number;
  knowledge_coverage: number;
  semantic_coverage: number;
  knowledge_yield: number;
  recovery_rate: number;
  unprocessed_backlog: number;
  reprocessing_rate: number;
}

export interface SourceMetrics {
  sources_count: number;
  units_total: number;
  source_coverage: number;
  semantic_coverage: number;
  knowledge_coverage: number;
  revisit_rate: number;
  revisit_yield: number;
  knowledge_refinement_rate: number;
  source_utilization: number;
  unresolved_source_mass: number;
  knowledge_yield: number;
  recovery_rate: number;
  reprocessing_rate: number;
  unprocessed_backlog: number;
  reprocess_count: number;
  coverage_ratio: number;
  lifecycle_distribution: Record<string, number>;
}

export interface SourceSummary {
  source_id: string;
  origin: string;
  source_type: string;
  lifecycle: string;
  status: string;
  processing_coverage: number;
  semantic_coverage: number;
  knowledge_coverage: number;
  processed_units: number;
  unresolved_units: number;
  total_units: number;
  utility: number;
  novelty: number;
  uncertainty: number;
  reprocess_count: number;
  [key: string]: unknown;
}

export interface SourceSegment {
  segment_id: string;
  index: number;
  position: number;
  text: string;
  state: string;
  processed: boolean;
  content_hash: string;
  relevance: number;
  confidence: number;
  knowledge_extracted: number;
  candidates: string[];
  first_processed_at?: number;
  last_processed_at?: number;
  revisit_count?: number;
  [key: string]: unknown;
}

export interface LiveEvent {
  id: string;
  timestamp: number;
  event_type: string;
  source: string;
  explanation: string;
  confidence: number;
  after_state: Record<string, unknown>;
  [key: string]: unknown;
}

export interface LedgerTransition {
  transition_id: string;
  event_type: string;
  previous_version: string;
  resulting_version: string;
  timestamp: number;
  action: string;
  [key: string]: unknown;
}

interface SourceEvolutionState {
  overview: { coverage_report: CoverageReport; metrics: SourceMetrics; cei_contribution: Record<string, number> } | null;
  sources: SourceSummary[];
  segments: Record<string, SourceSegment[]>;
  ledger: LedgerTransition[];
  liveEvents: LiveEvent[];
  selectedSource: string | null;
  selectedSegment: string | null;
  loading: boolean;
  error: string | null;

  fetchOverview: () => Promise<void>;
  fetchSources: () => Promise<void>;
  fetchSegments: (sourceId: string) => Promise<void>;
  fetchLedger: () => Promise<void>;
  reprocessSegment: (sourceId: string, segmentId: string) => Promise<void>;
  reprocessSource: (sourceId: string) => Promise<void>;
  evaluateTriggers: (body?: Record<string, unknown>) => Promise<void>;
  archiveSource: (sourceId: string) => Promise<void>;
  restoreSource: (sourceId: string) => Promise<void>;
  refreshAll: () => Promise<void>;
}

export const useSourceEvolutionStore = create<SourceEvolutionState>((set, get) => ({
  overview: null,
  sources: [],
  segments: {},
  ledger: [],
  liveEvents: [],
  selectedSource: null,
  selectedSegment: null,
  loading: false,
  error: null,

  fetchOverview: async () => {
    try {
      const res = await authedFetch(`${API}/source-evolution/overview`);
      if (!res.ok) return;
      const data = await res.json();
      set({ overview: data });
    } catch {
      /* offline */
    }
  },

  fetchSources: async () => {
    try {
      const res = await authedFetch(`${API}/source-evolution/sources`);
      if (!res.ok) return;
      const data = (await res.json()) as SourceSummary[];
      set({ sources: data });
      const sel = get().selectedSource;
      if (sel && !data.some((s) => s.source_id === sel)) {
        set({ selectedSource: null, selectedSegment: null });
      }
    } catch {
      /* offline */
    }
  },

  fetchSegments: async (sourceId: string) => {
    try {
      const res = await authedFetch(`${API}/source-evolution/sources/${encodeURIComponent(sourceId)}/segments`);
      if (!res.ok) return;
      const data = (await res.json()) as SourceSegment[];
      set((s) => ({ segments: { ...s.segments, [sourceId]: data } }));
    } catch {
      /* offline */
    }
  },

  fetchLedger: async () => {
    try {
      const res = await authedFetch(`${API}/source-evolution/ledger?limit=50`);
      if (!res.ok) return;
      const data = (await res.json()) as LedgerTransition[];
      set({ ledger: data.slice(-30).reverse() });
    } catch {
      /* offline */
    }
  },

  reprocessSegment: async (sourceId: string, segmentId: string) => {
    const res = await authedFetch(
      `${API}/source-evolution/segments/${encodeURIComponent(sourceId)}/${encodeURIComponent(segmentId)}/reprocess`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" },
    );
    if (!res.ok) return;
    await get().refreshAll();
  },

  reprocessSource: async (sourceId: string) => {
    const res = await authedFetch(
      `${API}/source-evolution/sources/${encodeURIComponent(sourceId)}/reprocess`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ max_units: 8 }) },
    );
    if (!res.ok) return;
    await get().refreshAll();
  },

  evaluateTriggers: async (body = {}) => {
    const res = await authedFetch(`${API}/source-evolution/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) return;
    await get().refreshAll();
  },

  archiveSource: async (sourceId: string) => {
    const res = await authedFetch(`${API}/source-evolution/archive/${encodeURIComponent(sourceId)}`);
    if (!res.ok) return;
    await get().refreshAll();
  },

  restoreSource: async (sourceId: string) => {
    const res = await authedFetch(`${API}/source-evolution/restore/${encodeURIComponent(sourceId)}`);
    if (!res.ok) return;
    await get().refreshAll();
  },

  refreshAll: async () => {
    set({ loading: true, error: null });
    try {
      await Promise.allSettled([
        get().fetchOverview(),
        get().fetchSources(),
        get().fetchLedger(),
      ]);
      const sel = get().selectedSource;
      if (sel) {
        await get().fetchSegments(sel);
      }
    } finally {
      set({ loading: false });
    }
  },
}));