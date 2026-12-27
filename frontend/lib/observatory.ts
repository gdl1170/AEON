/** Pure readings behind the Neural Observatory. Nothing here invents a value. */

export const NEURON_TYPES = [
  "general", "self", "memory", "concept", "language",
  "attention", "motor", "reasoning", "simulation",
] as const;

export interface TypeCount {
  type: string;
  count: number;
}

/** All nine declared types, zero included; any other type the engine reports follows. */
export function countByType(nodes: { specialization?: string }[]): TypeCount[] {
  const counts = new Map<string, number>(NEURON_TYPES.map((type) => [type, 0]));
  for (const node of nodes) {
    const type = node.specialization || "general";
    counts.set(type, (counts.get(type) || 0) + 1);
  }
  return Array.from(counts, ([type, count]) => ({ type, count }));
}

/**
 * The engine answers with its first five neurons when nothing has activated yet
 * (`get_activation_data`), and exposes no flag for it. An answer identical to
 * that fallback is treated as "no activation": a real path that happened to be
 * exactly those neurons in that order loses its highlight, never the reverse.
 */
export function realActivationPath(activationIds: string[], networkIds: string[]): string[] {
  const fallback = networkIds.slice(0, 5);
  const isFallback =
    activationIds.length === fallback.length &&
    activationIds.every((id, index) => id === fallback[index]);
  return isFallback ? [] : activationIds;
}

export interface NeuronDiff {
  born: string[];
  pruned: number;
}

/** The first observation is a baseline: neurons already there were not born now. */
export function diffNeurons(previous: ReadonlySet<string> | null, ids: string[]): NeuronDiff {
  if (previous === null) return { born: [], pruned: 0 };
  const current = new Set(ids);
  return {
    born: ids.filter((id) => !previous.has(id)),
    pruned: Array.from(previous).filter((id) => !current.has(id)).length,
  };
}

function finite(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export interface ChangeReading {
  value: number | null;
  threshold: number | null;
  above: boolean | null;
  cooldownSeconds: number | null;
  /** Inputs of the last change the meta network recorded; only recorded above threshold. */
  lastRecorded: {
    timestamp: number;
    changeRate: number;
    error: number;
    doubt: number;
    stress: number;
    performance: number;
    budget: number;
  } | null;
}

/** Reads `/api/v1/evolution`. A missing field stays `null`, it never becomes 0. */
export function readChange(evolution: unknown): ChangeReading {
  const root = (evolution ?? {}) as {
    system_state?: { change_rate?: unknown };
    meta_network?: {
      current_threshold?: unknown;
      cooldown_period?: unknown;
      recent_history?: Record<string, unknown>[];
    };
  };
  const value = finite(root.system_state?.change_rate);
  const threshold = finite(root.meta_network?.current_threshold);
  const history = root.meta_network?.recent_history;
  const last = Array.isArray(history) && history.length ? history[history.length - 1] : null;
  let lastRecorded: ChangeReading["lastRecorded"] = null;
  if (last) {
    const fields = [
      last.timestamp, last.change_rate, last.error, last.doubt,
      last.stress, last.performance, last.budget,
    ].map(finite);
    if (fields.every((field) => field !== null)) {
      const [timestamp, changeRate, error, doubt, stress, performance, budget] = fields as number[];
      lastRecorded = { timestamp, changeRate, error, doubt, stress, performance, budget };
    }
  }
  return {
    value,
    threshold,
    above: value !== null && threshold !== null ? value > threshold : null,
    cooldownSeconds: finite(root.meta_network?.cooldown_period),
    lastRecorded,
  };
}
