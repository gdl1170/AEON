import { projectFrame } from "../../services/cognitiveGraphStream";

describe("projectFrame — real SSE frames only", () => {
  it("projects a canonical trace frame (after_state payload)", () => {
    const ev = projectFrame({
      id: "trace1",
      timestamp: 1700000001,
      event_type: "candidate.validated",
      confidence: 0.7,
      after_state: {
        event_id: "e1",
        timestamp: 1700000000,
        source_id: "src_abc",
        entity_id: "cand42",
        entity_type: "candidate",
        previous_state: "pending",
        new_state: "validated",
        confidence: 0.573,
        provenance: [],
        subject: "Ultimate Raspberry",
      },
    });

    expect(ev.id).toBe("e1");
    expect(ev.event_type).toBe("candidate.validated");
    expect(ev.source_id).toBe("src_abc");
    expect(ev.entity_id).toBe("cand42");
    expect(ev.entity_type).toBe("candidate");
    expect(ev.previous_state).toBe("pending");
    expect(ev.new_state).toBe("validated");
    expect(ev.confidence).toBe(0.573);
    expect(ev.extra.subject).toBe("Ultimate Raspberry");
  });

  it("falls back to trace-level confidence when payload has none", () => {
    const ev = projectFrame({
      event_type: "source.acquired",
      confidence: 0.9,
      after_state: { event_type: "source.acquired" },
    });
    expect(ev.confidence).toBe(0.9);
  });

  it("keeps null confidence when absent everywhere", () => {
    const ev = projectFrame({ event_type: "reprocessing.started", after_state: {} });
    expect(ev.confidence).toBeNull();
  });
});
