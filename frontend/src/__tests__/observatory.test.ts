import { NEURON_TYPES, countByType, diffNeurons, readChange, realActivationPath } from "../../lib/observatory";

describe("countByType", () => {
  it("lists all nine types, zero included, without inventing neurons", () => {
    const counts = countByType([{ specialization: "memory" }, { specialization: "memory" }, {}]);
    expect(counts.map((c) => c.type)).toEqual([...NEURON_TYPES]);
    expect(counts.reduce((sum, c) => sum + c.count, 0)).toBe(3);
    expect(counts.find((c) => c.type === "memory")?.count).toBe(2);
    expect(counts.find((c) => c.type === "general")?.count).toBe(1);
    expect(counts.find((c) => c.type === "motor")?.count).toBe(0);
  });

  it("keeps a type outside the nine visible", () => {
    expect(countByType([{ specialization: "other" }]).pop()).toEqual({ type: "other", count: 1 });
  });
});

describe("realActivationPath", () => {
  const network = ["a", "b", "c", "d", "e", "f", "g"];

  it("treats the engine's first-five fallback as no activation", () => {
    expect(realActivationPath(["a", "b", "c", "d", "e"], network)).toEqual([]);
    expect(realActivationPath(["a", "b"], ["a", "b"])).toEqual([]);
  });

  it("keeps a real activation", () => {
    expect(realActivationPath(["c", "a"], network)).toEqual(["c", "a"]);
    expect(realActivationPath(["a", "b", "c", "d", "e", "f"], network)).toHaveLength(6);
    expect(realActivationPath(["a", "b", "c", "d", "f"], network)).toHaveLength(5);
  });
});

describe("diffNeurons", () => {
  it("does not call the first observation a birth", () => {
    expect(diffNeurons(null, ["a", "b"])).toEqual({ born: [], pruned: 0 });
  });

  it("reports only real changes", () => {
    expect(diffNeurons(new Set(["a", "b"]), ["a", "b"])).toEqual({ born: [], pruned: 0 });
    expect(diffNeurons(new Set(["a", "b"]), ["b", "c"])).toEqual({ born: ["c"], pruned: 1 });
  });
});

describe("readChange", () => {
  const entry = { timestamp: 10, change_rate: 0.33, error: 0.4, doubt: 0.5, stress: 0.1, performance: 0.7, budget: 0.9 };

  it("reads the real values and compares them", () => {
    const reading = readChange({
      system_state: { change_rate: 0.2 },
      meta_network: { current_threshold: 0.15, cooldown_period: 60, recent_history: [{ ...entry, change_rate: 0.9 }, entry] },
    });
    expect(reading.value).toBe(0.2);
    expect(reading.threshold).toBe(0.15);
    expect(reading.above).toBe(true);
    expect(reading.lastRecorded?.changeRate).toBe(0.33);
    expect(reading.cooldownSeconds).toBe(60);
  });

  it("leaves a missing value null rather than zero", () => {
    expect(readChange(null)).toEqual({ value: null, threshold: null, above: null, cooldownSeconds: null, lastRecorded: null });
    const partial = readChange({ system_state: { change_rate: "x" }, meta_network: { recent_history: [{ timestamp: 1 }] } });
    expect(partial.value).toBeNull();
    expect(partial.lastRecorded).toBeNull();
  });
});
