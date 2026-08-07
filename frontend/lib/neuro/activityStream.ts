import {
  COGNITIVE_MODULES,
  mapEventToModule,
  getModule,
  type ModuleId,
} from "./modules";
import { useNeuralStore, type ActivityEvent } from "../../stores/neuralStore";

export interface ModuleValue {
  size: number; // normalized 0..1 activity (drives radius)
  pulse: number; // transient scale multiplier on a firing event
  energy: number; // 0..1 emissive intensity
  hot: boolean; // recently fired
  count: number; // events within the observation window
  lastAt: number; // epoch ms
}

export interface FlowValue {
  source: ModuleId;
  target: ModuleId;
  count: number;
}

export interface Burst {
  module: ModuleId;
  at: number;
  intensity: number;
  flowTo: ModuleId | null; // end node for the travelling signal, null = cores
}

const WINDOW_MS = 8000;
const REACT_MS = 700;
const BASE_SIZE = 0.18;
const SIZE_GAIN = 0.42;

interface ModuleState {
  id: ModuleId;
  recent: number[]; // timestamps (ms)
  lastAt: number;
  lastIntensity: number;
}

/**
 * Realtime cognitive-activity stream. Subscribes to the Neural Observatory
 * store (SSE) and keeps an O(modules) in-place state that the 3D scenes read
 * directly inside their render loop. This keeps per-event React re-renders to
 * zero and avoids per-frame allocations.
 */
class CognitiveActivityStream {
  private states = new Map<ModuleId, ModuleState>();
  private history: Burst[] = [];
  private flows = new Map<string, FlowValue>();
  private unsub: (() => void) | null = null;
  private lastId = "";
  private lastFlowsKey = "";

  constructor() {
    const now = Date.now();
    for (const m of COGNITIVE_MODULES) {
      this.states.set(m.id, {
        id: m.id,
        recent: [],
        lastAt: now - 10000,
        lastIntensity: 0.3,
      });
    }
  }

  connect(): void {
    if (this.unsub) return;
    const sync = () => {
      const s = useNeuralStore.getState();
      this.consumeEvents(s.events);
      this.consumeFlows(s.metrics.activation.module_flows || []);
    };
    sync();
    this.unsub = useNeuralStore.subscribe(sync);
  }

  disconnect(): void {
    this.unsub?.();
    this.unsub = null;
    this.lastId = "";
  }

  reset(): void {
    const now = Date.now();
    for (const st of this.states.values()) {
      st.recent.length = 0;
      st.lastAt = now - 10000;
      st.lastIntensity = 0.3;
    }
    this.history.length = 0;
    this.lastId = "";
  }

  private consumeEvents(events: ActivityEvent[]): void {
    let newEvents = 0;
    // Diff by last-seen event id (array is re-sliced once it caps at 500).
    for (let i = events.length - 1; i >= 0; i--) {
      const e = events[i];
      if (e.id === this.lastId) break;
      this.ingest(e);
      newEvents++;
      if (newEvents > 120) break;
    }
    this.lastId = events.length ? events[events.length - 1].id : "";
  }

  private consumeFlows(flows: Array<{ source: string; target: string; count: number }>): void {
    const key = flows.length + ":" + flows.reduce((acc, f) => acc + f.source + ">" + f.target + ":", "");
    if (key === this.lastFlowsKey) return;
    this.lastFlowsKey = key;
    this.flows.clear();
    for (const f of flows) {
      const s = mapEventToModule({ module_name: f.source });
      const t = mapEventToModule({ module_name: f.target });
      if (s && t && s !== t) {
        const k = s + "|" + t;
        const prev = this.flows.get(k);
        this.flows.set(k, {
          source: s,
          target: t,
          count: (prev ? prev.count : 0) + f.count,
        });
      }
    }
  }

  private ingest(e: ActivityEvent): void {
    const at = (e.timestamp || Date.now() / 1000) * 1000;
    const module = mapEventToModule(e);
    if (!module) return;
    const st = this.states.get(module);
    if (!st) return;
    st.recent.push(at);
    st.lastAt = at;
    st.lastIntensity = e.intensity ?? 0.5;
    // Prune window.
    const cutoff = at - WINDOW_MS;
    while (st.recent.length && st.recent[0] < cutoff) st.recent.shift();
    if (st.recent.length > 160) st.recent.splice(0, st.recent.length - 160);

    const flowTo = this.pickFlowTarget(module);
    this.history.push({ module, at, intensity: e.intensity ?? 0.5, flowTo });
    if (this.history.length > 400) this.history.splice(0, this.history.length - 400);
  }

  private pickFlowTarget(module: ModuleId): ModuleId | null {
    const cands: ModuleId[] = [];
    for (const f of this.flows.values()) {
      if (f.source === module) cands.push(f.target);
    }
    if (!cands.length) return null;
    return cands[Math.floor(Math.random() * cands.length)];
  }

  getValue(id: ModuleId, now: number): ModuleValue {
    const st = this.states.get(id);
    if (!st) {
      return { size: 0.2, pulse: 1, energy: 0, hot: false, count: 0, lastAt: now };
    }
    const cutoff = now - WINDOW_MS;
    while (st.recent.length && st.recent[0] < cutoff) st.recent.shift();
    const count = st.recent.length;
    const density = 1 - Math.exp(-count * 0.18);
    const since = Math.max(0, now - st.lastAt);
    const pulse = since < REACT_MS ? 1 + 0.3 * (1 - since / REACT_MS) : 1;
    return {
      size: BASE_SIZE + density * SIZE_GAIN,
      pulse,
      energy: density,
      hot: since < REACT_MS,
      count,
      lastAt: st.lastAt,
    };
  }

  getFlows(): FlowValue[] {
    return Array.from(this.flows.values());
  }

  getFlowsFor(id: ModuleId): FlowValue[] {
    const out: FlowValue[] = [];
    for (const f of this.flows.values()) {
      if (f.source === id) out.push(f);
    }
    return out;
  }

  historySince(t: number): Burst[] {
    const out: Burst[] = [];
    for (let i = this.history.length - 1; i >= 0; i--) {
      const b = this.history[i];
      if (b.at <= t) break;
      out.push(b);
      if (out.length > 40) break;
    }
    return out;
  }
}

export const cognitiveActivity = new CognitiveActivityStream();
export { getModule };
export type { ModuleId };