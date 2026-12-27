import { useCognitiveStore } from "../../stores/cognitiveStore";

const ev = (type: string, data: Record<string, unknown>) =>
  ({ id: type, type, source: "test", timestamp: 0, target: null, data }) as any;

describe("store metrics", () => {
  beforeEach(() => useCognitiveStore.getState().setMetrics({ connections: 1350, confidence: 0.47, neurons: 256 }));

  it("an event's own fields do not overwrite the system totals", () => {
    useCognitiveStore.getState().addEvent(ev("neuron.born", { connections: 4, neuron_id: "n1" }));
    useCognitiveStore.getState().addEvent(ev("answer.completed", { confidence: 0.12 }));
    const m = useCognitiveStore.getState().metrics;
    expect(m.connections).toBe(1350);
    expect(m.confidence).toBe(0.47);
  });

  it("a state event updates them", () => {
    useCognitiveStore.getState().addEvent(ev("state.metrics", { connections: 1400 }));
    expect(useCognitiveStore.getState().metrics.connections).toBe(1400);
  });
});
