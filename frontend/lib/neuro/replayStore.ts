import { create } from "zustand";
import { useNeuralStore, type ActivityEvent } from "../../stores/neuralStore";
import { COGNITIVE_MODULES, mapEventToModule, getModule, type ModuleId } from "./modules";

export interface RecordingItem {
  ts: number;
  module: ModuleId;
  intensity: number;
  flowTo: ModuleId | null;
}

export interface ReplayStore {
  items: RecordingItem[];
  recording: boolean;
  playing: boolean;
  speed: number;
  t0: number;
  t1: number;
  playhead: number;
  connected: boolean;

  connect: () => void;
  disconnect: () => void;
  setRecording: (on: boolean) => void;
  togglePlay: () => void;
  setSpeed: (s: number) => void;
  seek: (ts: number) => void;
  clear: () => void;
  resetWindow: () => void;
}

const MAX_ITEMS = 6000;
const WINDOW_MS = 120000; // default replay window (2 min of recorded activity)

let sources: { unsub: () => void } | null = null;
let ticker: ReturnType<typeof setInterval> | null = null;
let lastSeenId = "";

function makeItem(e: ActivityEvent, flows: Map<string, { target: ModuleId }>): RecordingItem | null {
  const module = mapEventToModule(e);
  if (!module) return null;
  const ts = (e.timestamp || Date.now() / 1000) * 1000;
  let flowTo: ModuleId | null = null;
  for (const [k, f] of flows) {
    if (k.startsWith(module + "|")) { flowTo = f.target; break; }
  }
  return { ts, module, intensity: e.intensity ?? 0.5, flowTo };
}

export const useReplayStore = create<ReplayStore>((set, get) => ({
  items: [],
  recording: true,
  playing: false,
  speed: 1,
  t0: Date.now() - WINDOW_MS,
  t1: Date.now(),
  playhead: Date.now() - WINDOW_MS,
  connected: false,

  connect: () => {
    if (sources) return;
    const flows: Map<string, { target: ModuleId }> = new Map();

    const sync = () => {
      const s = useNeuralStore.getState();
      const now = Date.now();

      // Refresh flow map from live metrics.
      flows.clear();
      for (const f of s.metrics.activation.module_flows || []) {
        const src = mapEventToModule({ module_name: f.source });
        const tgt = mapEventToModule({ module_name: f.target });
        if (src && tgt) flows.set(src + "|", { target: tgt });
      }

      const st = get();
      if (!st.recording) return;

      // Diff new events by last-seen id (persists across store updates).
      const ev = s.events;
      let added: ActivityEvent[] = [];
      for (let i = ev.length - 1; i >= 0; i--) {
        if (ev[i].id === lastSeenId) break;
        added.push(ev[i]);
        if (added.length > 80) break;
      }
      if (ev.length) lastSeenId = ev[ev.length - 1].id;
      if (!added.length) return;

      const items = [...get().items];
      for (const e of added) {
        const it = makeItem(e, flows);
        if (it) items.push(it);
      }
      if (items.length > MAX_ITEMS) items.splice(0, items.length - MAX_ITEMS);
      const t1 = items.length ? items[items.length - 1].ts : now;
      const t0 = Math.max(st.t0, t1 - WINDOW_MS);
      set({
        items,
        t1,
        t0,
        // While recording (not scrubbing/playing) keep the playhead at the live
        // edge so "Now" shows the latest event instead of a stale empty window.
        playhead: st.recording && !st.playing && st.playhead < t0 ? t1 : st.playhead,
        connected: true,
      });
    };

    sync();
    sources = { unsub: useNeuralStore.subscribe(sync) };
  },

  disconnect: () => {
    if (ticker) { clearInterval(ticker); ticker = null; }
    sources?.unsub();
    sources = null;
    lastSeenId = "";
    set({ playing: false, connected: false });
  },

  setRecording: (on) => {
    const st = get();
    set({ recording: on });
    if (on && st.playhead >= st.t1) set({ playhead: st.t0 });
  },

  togglePlay: () => {
    const playing = !get().playing;
    set({ playing });
    if (playing) {
      if (get().playhead >= get().t1) set({ playhead: get().t0 });
      if (!ticker) {
        ticker = setInterval(() => {
          const s = get();
          if (!s.playing) return;
          let p = s.playhead + s.speed * 50;
          if (p >= s.t1) p = s.t0; // loop
          set({ playhead: p });
        }, 50);
      }
    } else if (ticker) {
      clearInterval(ticker);
      ticker = null;
    }
  },

  setSpeed: (speed) => set({ speed }),

  seek: (ts) => {
    const { t0, t1 } = get();
    set({ playhead: Math.max(t0, Math.min(t1, ts)) });
  },

  clear: () => {
    const now = Date.now();
    lastSeenId = "";
    set({ items: [], t0: now - WINDOW_MS, t1: now, playhead: 0, playing: false });
    if (ticker) { clearInterval(ticker); ticker = null; }
  },

  resetWindow: () => {
    const { items, t0, t1 } = get();
    set({ t0, t1, playhead: t0 });
  },
}));

export function currentEventAt(items: RecordingItem[], ts: number): RecordingItem | null {
  if (!items.length) return null;
  let best: RecordingItem | null = null;
  for (const it of items) {
    if (it.ts <= ts) {
      if (!best || it.ts > best.ts) best = it;
    }
  }
  return best;
}

export { COGNITIVE_MODULES, getModule };
export type { ModuleId };