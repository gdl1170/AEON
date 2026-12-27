import { create } from "zustand";
import { api } from "../lib/api";

export interface CognitiveEvent {
  id: string;
  type: string;
  source: string;
  priority: string;
  timestamp: number;
  target: string | null;
  correlation_id: string | null;
  data: Record<string, unknown>;
}

export interface ProcessState {
  active: boolean;
  progress: number;
}

export interface CognitiveMetrics {
  events: number;
  concepts: number;
  neurons: number;
  connections: number;
  interactions: number;
  confidence: number;
  doubt: number;
  change_rate: number;
  identity_stability: number;
  autonomy_level: number;
  curiosity: number;
  knowledge_growth: number;
  memory_size: number;
  goals: number;
  completed_goals: number;
}

export interface TimelineEntry {
  id: string;
  type: string;
  source: string;
  timestamp: number;
  summary: string;
}

export interface EventBusSubscriber {
  id: string;
  last_sync: number;
  latency: number;
  updates: number;
}

export interface EventBusState {
  total_events: number;
  subscribers: number;
  sources: Record<string, number>;
  event_types: Record<string, number>;
  has_fabric_bridge?: boolean;
  has_evolution_bridge?: boolean;
  has_neural_bridge?: boolean;
}

export interface CognitiveStateData {
  autonomy_level?: number;
  autonomy_phase?: string;
  knowledge_growth?: number;
  curiosity_score?: number;
  identity_stability?: number;
  total_concepts?: number;
  total_neurons?: number;
  total_connections?: number;
  total_interactions?: number;
  user_mode?: string;
  language_evolution?: Record<string, unknown>;
}

interface PollEntry {
  path: string;
  interval: number;
  lastFetch: number;
  data: unknown;
}

interface CognitiveStore {
  connected: boolean;
  events: CognitiveEvent[];
  timeline: TimelineEntry[];
  metrics: CognitiveMetrics;
  processes: Record<string, ProcessState>;
  status: string;
  activity: string;
  eventBus: EventBusState | null;
  debugMode: boolean;
  cognitiveState: CognitiveStateData | null;
  polls: Record<string, PollEntry>;

  setConnected: (v: boolean) => void;
  addEvent: (e: CognitiveEvent) => void;
  setMetrics: (m: Partial<CognitiveMetrics>) => void;
  setProcesses: (p: Record<string, ProcessState>) => void;
  setStatus: (s: string) => void;
  setActivity: (a: string) => void;
  setEventBus: (eb: EventBusState) => void;
  toggleDebug: () => void;
  reset: () => void;
  setCognitiveState: (cs: CognitiveStateData) => void;
  startPoll: (path: string, interval?: number) => void;
  stopPoll: (path: string) => void;
  pollAll: () => Promise<void>;
}

const DEFAULT_METRICS: CognitiveMetrics = {
  events: 0, concepts: 0, neurons: 0, connections: 0,
  interactions: 0, confidence: 0, doubt: 0, change_rate: 0,
  identity_stability: 0, autonomy_level: 0, curiosity: 0,
  knowledge_growth: 0, memory_size: 0, goals: 0, completed_goals: 0,
};

export const useCognitiveStore = create<CognitiveStore>((set, get) => ({
  connected: false,
  events: [],
  timeline: [],
  metrics: DEFAULT_METRICS,
  processes: {},
  status: "idle",
  activity: "idle",
  eventBus: null,
  debugMode: false,
  cognitiveState: null,
  polls: {},

  setConnected: (v) => set({ connected: v }),

  addEvent: (e) => {
    const state = get();
    const events = [...state.events.slice(-499), e];
    const timeline = [
      ...state.timeline.slice(-199),
      { id: e.id, type: e.type, source: e.source, timestamp: e.timestamp, summary: e.type.split(".").pop() || e.type },
    ];
    const updates: Partial<CognitiveStore> = { events, timeline };
    // Only state events carry whole-system counters. Other events reuse the
    // same field names for their own scope (neuron.born has the newborn's
    // "connections", an answer has its own "confidence"), so they must not
    // overwrite the totals polled from /stream/state.
    if (e.data && typeof e.type === "string" && e.type.startsWith("state.")) {
      const m = { ...state.metrics };
      if (typeof e.data.concepts === "number") m.concepts = e.data.concepts;
      if (typeof e.data.neurons === "number") m.neurons = e.data.neurons;
      if (typeof e.data.connections === "number") m.connections = e.data.connections;
      if (typeof e.data.confidence === "number") m.confidence = e.data.confidence;
      if (typeof e.data.memory_size === "number") m.memory_size = e.data.memory_size;
      if (typeof e.data.goals === "number") m.goals = e.data.goals;
      if (typeof e.data.completed_goals === "number") m.completed_goals = e.data.completed_goals;
      updates.metrics = m;
    }
    if (e.type === "concept.created") {
      updates.status = "learning";
      updates.activity = e.data?.concept ? `Learning "${e.data.concept}"` : "Learning patterns";
    } else if (e.type === "memory.consolidated") {
      updates.status = "consolidating";
      updates.activity = "Consolidating semantic memory";
    } else if (e.type?.startsWith("identity.")) {
      updates.status = "evolving";
      updates.activity = "Optimizing ontology";
    } else if (e.type === "reasoning.completed" || e.type === "reasoning.deduced") {
      updates.status = "reflection";
      updates.activity = "Testing evolution";
    } else if (e.type === "cognitive.thought") {
      updates.status = "learning";
      const n = e.data?.neurons_activated;
      updates.activity = typeof n === "number" ? `Processing thought — ${n} neurons activated` : "Processing thought";
    } else if (e.type === "cognitive.learned") {
      updates.status = "learning";
      updates.activity = e.data?.concept ? `Learned "${e.data.concept}"` : "Learning from interaction";
    } else if (e.type === "cognitive.evaluated") {
      updates.status = "reflection";
      updates.activity = "Evaluating cognitive state";
    } else if (e.type === "state.changed") {
      updates.activity = e.data?.mode ? `Mode: ${e.data.mode}` : updates.activity || "active";
    }
    set(updates);
  },

  setMetrics: (m) => set((s) => ({ metrics: { ...s.metrics, ...m } })),
  setProcesses: (p) => set({ processes: p }),
  setStatus: (s) => set({ status: s }),
  setActivity: (a) => set({ activity: a }),
  setEventBus: (eb) => set({ eventBus: eb }),
  toggleDebug: () => set((s) => ({ debugMode: !s.debugMode })),
  setCognitiveState: (cs) => set({ cognitiveState: cs }),

  startPoll: (path, interval = 5000) => {
    const polls = { ...get().polls };
    if (polls[path]) return;
    polls[path] = { path, interval, lastFetch: 0, data: null };
    set({ polls });
  },

  stopPoll: (path) => {
    const polls = { ...get().polls };
    delete polls[path];
    set({ polls });
  },

  pollAll: async () => {
    const { polls } = get();
    const now = Date.now();
    for (const [path, entry] of Object.entries(polls)) {
      if (now - entry.lastFetch < entry.interval) continue;
      try {
        const res = await api(path);
        if (res.ok) {
          const data = await res.json();
          polls[path] = { ...entry, data, lastFetch: now };
        }
      } catch {
        // skip failed polls
      }
    }
    set({ polls });
  },

  reset: () =>
    set({
      events: [], timeline: [], metrics: DEFAULT_METRICS,
      processes: {}, status: "idle", activity: "idle",
      cognitiveState: null, polls: {},
    }),
}));
