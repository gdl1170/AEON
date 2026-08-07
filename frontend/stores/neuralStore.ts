import { create } from "zustand";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export interface ActivityEvent {
  id: string;
  timestamp: number;
  module_name: string;
  cognitive_region: string;
  event_type: string;
  intensity: number;
  duration_ms: number;
  confidence: number;
  memory_reads: number;
  memory_writes: number;
  reasoning_depth: number;
}

export interface Flow {
  source: string;
  target: string;
  count: number;
}

export interface Peak {
  timestamp: number;
  module: string;
  intensity: number;
  event_type: string;
}

export interface ActivationMetrics {
  events: number;
  span_seconds: number;
  events_per_second: number;
  avg_intensity: number;
  max_intensity: number;
  avg_duration_ms: number;
  peak_count: number;
  peaks: Peak[];
  module_activation: Record<string, number>;
  region_activation: Record<string, number>;
  module_frequency: Record<string, number>;
  avg_module_time_ms: Record<string, number>;
  most_active_modules: { module: string; count: number; frequency: number }[];
  module_flows: Flow[];
  flow_loop_ratio: number;
}

export type MemoryStoreKey =
  | "working_memory"
  | "episodic_memory"
  | "semantic_memory"
  | "reasoning_memory"
  | "candidate_knowledge";

export interface MemoryStoreMetrics {
  reads: number;
  writes: number;
  hits: number;
  misses: number;
  hit_rate: number;
  miss_rate: number;
  read_events: number;
  write_events: number;
  growth: number;
  net_change: number;
  avg_latency_ms: number;
  events: number;
}

export interface MemoryMetrics {
  stores: Record<MemoryStoreKey, MemoryStoreMetrics>;
  totals: {
    reads: number;
    writes: number;
    hits: number;
    misses: number;
    hit_rate: number;
    growth: number;
  };
}

export interface ReasoningMetrics {
  reasoning_events: number;
  avg_depth: number;
  max_depth: number;
  depth_distribution: Record<string, number>;
  hypotheses: number;
  deductions: number;
  simulations: number;
  validations: number;
  avg_confidence: number;
  min_confidence: number;
  max_confidence: number;
}

export interface MetricsSnapshot {
  activation: ActivationMetrics;
  memory: MemoryMetrics;
  reasoning: ReasoningMetrics;
  lifetime: { total_observed: number; rate_per_second: number };
  timestamp: number;
}

export const MEMORY_STORE_LABELS: Record<MemoryStoreKey, string> = {
  working_memory: "Working",
  episodic_memory: "Episodic",
  semantic_memory: "Semantic",
  reasoning_memory: "Reasoning",
  candidate_knowledge: "Candidates",
};

const EMPTY_ACTIVATION: ActivationMetrics = {
  events: 0,
  span_seconds: 0,
  events_per_second: 0,
  avg_intensity: 0,
  max_intensity: 0,
  avg_duration_ms: 0,
  peak_count: 0,
  peaks: [],
  module_activation: {},
  region_activation: {},
  module_frequency: {},
  avg_module_time_ms: {},
  most_active_modules: [],
  module_flows: [],
  flow_loop_ratio: 0,
};

export const EMPTY_SNAPSHOT: MetricsSnapshot = {
  activation: EMPTY_ACTIVATION,
  memory: {
    stores: {
      working_memory: emptyStore(),
      episodic_memory: emptyStore(),
      semantic_memory: emptyStore(),
      reasoning_memory: emptyStore(),
      candidate_knowledge: emptyStore(),
    },
    totals: { reads: 0, writes: 0, hits: 0, misses: 0, hit_rate: 0, growth: 0 },
  },
  reasoning: {
    reasoning_events: 0,
    avg_depth: 0,
    max_depth: 0,
    depth_distribution: {},
    hypotheses: 0,
    deductions: 0,
    simulations: 0,
    validations: 0,
    avg_confidence: 0,
    min_confidence: 0,
    max_confidence: 0,
  },
  lifetime: { total_observed: 0, rate_per_second: 0 },
  timestamp: 0,
};

function emptyStore(): MemoryStoreMetrics {
  return {
    reads: 0,
    writes: 0,
    hits: 0,
    misses: 0,
    hit_rate: 0,
    miss_rate: 0,
    read_events: 0,
    write_events: 0,
    growth: 0,
    net_change: 0,
    avg_latency_ms: 0,
    events: 0,
  };
}

interface NeuralStore {
  connected: boolean;
  error: string | null;
  events: ActivityEvent[];
  metrics: MetricsSnapshot;
  connect: () => void;
  disconnect: () => void;
  setMetrics: (m: Partial<MetricsSnapshot>) => void;
  addEvent: (e: ActivityEvent) => void;
}

let sources: EventSource[] = [];
let refCount = 0;

export const useNeuralStore = create<NeuralStore>((set, get) => ({
  connected: false,
  error: null,
  events: [],
  metrics: EMPTY_SNAPSHOT,

  connect: () => {
    refCount += 1;
    if (refCount > 1) return;
    const open: EventSource[] = [];

    // Realtime per-event stream.
    let activitySource: EventSource | null = null;
    try {
      activitySource = new EventSource(`${API_BASE}/api/v1/observatory/stream`);
    } catch {
      activitySource = null;
    }
    if (activitySource) {
      activitySource.onopen = () => set({ connected: true, error: null });
      activitySource.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === "connected") return;
          const evt: ActivityEvent = {
            id: data.id || "",
            timestamp: data.timestamp || Date.now() / 1000,
            module_name: data.module_name || "unknown",
            cognitive_region: data.cognitive_region || "system",
            event_type: data.event_type || "custom",
            intensity: data.intensity ?? 0.5,
            duration_ms: data.duration_ms ?? 0,
            confidence: data.confidence ?? 0.5,
            memory_reads: data.memory_reads ?? 0,
            memory_writes: data.memory_writes ?? 0,
            reasoning_depth: data.reasoning_depth ?? 0,
          };
          useNeuralStore.getState().addEvent(evt);
        } catch {
          /* skip malformed */
        }
      };
      activitySource.onerror = () => {
        set({ connected: false, error: "Activity stream disconnected" });
      };
      open.push(activitySource);
    }

    // Realtime metrics snapshot stream.
    let metricsSource: EventSource | null = null;
    try {
      metricsSource = new EventSource(`${API_BASE}/api/v1/observatory/metrics/stream`);
    } catch {
      metricsSource = null;
    }
    if (metricsSource) {
      metricsSource.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.data) {
            set({ metrics: { ...EMPTY_SNAPSHOT, ...data.data }, connected: true, error: null });
          }
        } catch {
          /* skip malformed */
        }
      };
      metricsSource.onerror = () => set({ connected: false });
      open.push(metricsSource);
    }

    sources = open;
  },

  disconnect: () => {
    refCount = Math.max(0, refCount - 1);
    if (refCount > 0) return;
    sources.forEach((s) => s.close());
    sources = [];
    set({ connected: false });
  },

  setMetrics: (m) => set((s) => ({ metrics: { ...s.metrics, ...m } })),

  addEvent: (e) => {
    const events = [...get().events.slice(-499), e];
    set({ events });
  },
}));