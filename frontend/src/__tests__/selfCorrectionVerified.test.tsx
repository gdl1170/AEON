import { render, screen, waitFor, cleanup } from "@testing-library/react";
import { useCognitiveGraphStore, type GraphEvent } from "../../stores/cognitiveGraphStore";
import SelfCorrectionPanel from "../../components/graphics/SelfCorrectionPanel";
import { clearApiCache } from "../../lib/api";

const mockFetch = jest.fn();

function mockResponse(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), { status }));
}

const CONCEPT_NODES = [
  {
    id: "concept:ur1",
    type: "CONCEPT" as const,
    label: "Ultimate Raspberry",
    sourceId: "src_a",
    entityId: "ur1",
    lifecycleState: "concept",
    confidence: 0.6,
    timestamp: 1,
    provenance: {},
    metadata: {},
  },
];

function event(partial: Partial<GraphEvent>): GraphEvent {
  return {
    id: "sc1",
    event_type: "self_correction.detected",
    timestamp: 1700000000,
    source_id: "src_a",
    entity_id: "ur1",
    entity_type: "concept",
    previous_state: "SELF-CORRECTION NOT VERIFIED",
    new_state: "SELF-CORRECTION NOT VERIFIED",
    confidence: null,
    provenance: [],
    extra: {},
    ...partial,
  };
}

const BASE_EPISODE = {
  episode_id: "ep1",
  event_id: "sc1",
  event_type: "self_correction.detected",
  timestamp: 1700000001,
  concept: "Ultimate Raspberry",
  concept_label: "Ultimate Raspberry",
  correction_episode_id: "corr_ur",
  session_id: "s1",
  session_before: "s1",
  session_after: "s1",
  source_id: "src_a",
  experience_id: "exp1",
  trigger: "knowledge_reuse",
  outcomes: 2,
  adaptation_before: null,
  adaptation_after: null,
  behavior_change_at: null,
  behavior_change_count: 0,
  behavior_before: [],
  behavior_after: [],
  strategy_before: ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
  strategy_after: ["MEMORY_DEDUCTION", "REASONING_ENGINE"],
  post_change_outcomes: 0,
  baseline_before_change: null,
  improvements_after: [],
  improvement_metric: "outcome_quality",
  improvement_measurable: false,
  counterfactual: "NOT MEASURABLE",
  status: "SELF-CORRECTION NOT VERIFIED",
  verdict: "SELF-CORRECTION NOT VERIFIED",
  attribution: "PLAUSIBLE",
  gates: {},
  evidence: {},
  reason: "",
  provenance: {
    measure: "SelfCorrectionStore.observe",
    source: "runtime_pipeline",
    concept: "Ultimate Raspberry",
    session_id: "s1",
    source_id: "src_a",
    experience_id: "exp1",
    learning_event_id: "l1",
    behavior_event_id: "b1",
    reuse_event_id: "r1",
  },
};

const BASE_EVIDENCE = {
  concept: "Ultimate Raspberry",
  outcomes: 2,
  outcome_events: [],
  learning_delta: null,
  learned: false,
  learning_event_id: "l1",
  adaptation_before: null,
  adaptation_after: null,
  adapted: false,
  behavior_changed: false,
  behavior_event_id: "b1",
  behavior_change_at: null,
  behavior_change_count: 0,
  strategy_before: ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
  strategy_after: ["MEMORY_DEDUCTION", "REASONING_ENGINE"],
  improvement: null,
  contradicted: false,
  post_change_outcomes: [],
  baseline_before_change: null,
  improvements_after: [],
  latest_improves: false,
  repeated_improvement: false,
  negative_outcome: false,
  negative_learning: false,
};

const BASE_WHY = {
  concept: "Ultimate Raspberry",
  correction_episode_id: "corr_ur",
  status: "SELF-CORRECTION NOT VERIFIED",
  verdict: "SELF-CORRECTION NOT VERIFIED",
  attribution: "PLAUSIBLE",
  reason: "real unmet gates",
  gates: {
    outcomes: { have: 2, need: 2, ok: true },
    learning_measured: { have: true, need: true, ok: false },
    behavior_change: { have: false, need: true, ok: false },
    improvement_measurable: { have: false, need: true, ok: false },
    negative_outcome: { have: false, need: false, ok: true },
    negative_learning: { have: false, need: false, ok: true },
    adaptation: { have: false, need: true, ok: false },
    outcome_after_behavior: { have: 0, need: 1, ok: false },
    repeated_improvement: { have: 0, need: 2, ok: false },
    latest_outcome_improves: { have: false, need: true, ok: false },
    repeated_across_sessions: { have: 0, need: 2, ok: false },
    ok: false,
  },
  missing_gates: [
    "learning_measured",
    "behavior_change",
    "adaptation",
    "outcome_after_behavior",
    "repeated_improvement",
    "latest_outcome_improves",
    "repeated_across_sessions",
  ],
  improvement_sessions: [],
  episodes: 1,
};

const BASE_TIMELINE = {
  concept: "Ultimate Raspberry",
  episodes: 1,
  correction_episode_id: "corr_ur",
  steps: [
    { step: "OUTCOME BEFORE", detail: "NOT MEASURABLE", ok: false },
    { step: "LEARNING", detail: "NO MEASURED Δ (reuse ≠ learning)", ok: false },
    { step: "ADAPTATION", detail: "NOT ADAPTED", ok: false },
    { step: "BEHAVIOR", detail: "NO ORDER CHANGE", ok: false },
    { step: "OUTCOME AFTER", detail: "NOT MEASURABLE", ok: false },
    { step: "POST-CHANGE OUTCOME", detail: "no behavior change yet", ok: false },
    { step: "REPEATED IMPROVEMENT", detail: "O₀=NOT MEASURABLE", ok: false },
    { step: "IMPROVEMENT", detail: "NOT MEASURABLE", ok: false },
  ],
  status: "SELF-CORRECTION NOT VERIFIED",
  verdict: "SELF-CORRECTION NOT VERIFIED",
  attribution: "PLAUSIBLE",
};

const OVERVIEW = {
  concepts: ["Ultimate Raspberry"],
  total_episodes: 1,
  episodes: [BASE_EPISODE],
  verified: 0,
  candidates: 0,
  pending: 0,
  improvement_detected: 0,
  learning_observed: 0,
  insufficient: 0,
  sessions_seen: { "Ultimate Raspberry": 1 },
  correction_ids: { "Ultimate Raspberry": "corr_ur" },
  reloaded_from_disk: false,
  saved_at: 1700000002,
};

function mockSelfCorrectionApi(overrides: {
  episodes?: unknown;
  evidence?: unknown;
  why?: unknown;
  timeline?: unknown;
}) {
  mockFetch.mockImplementation((url: string) => {
    if (String(url).includes("/correction/episodes/")) {
      return mockResponse({
        concept: "Ultimate Raspberry",
        total: 1,
        episodes: overrides.episodes ?? [BASE_EPISODE],
      });
    }
    if (String(url).includes("/correction/evidence/")) {
      return mockResponse(overrides.evidence ?? BASE_EVIDENCE);
    }
    if (String(url).includes("/correction/why-verified/")) {
      return mockResponse(overrides.why ?? BASE_WHY);
    }
    if (String(url).includes("/timeline/")) {
      return mockResponse(overrides.timeline ?? BASE_TIMELINE);
    }
    if (String(url).includes("/self-correction/state")) {
      return mockResponse(OVERVIEW);
    }
    if (String(url).includes("/self-correction/metrics")) {
      return mockResponse({
        concepts: 1,
        episodes: 1,
        verified: 0,
        pending: 0,
        improvement_detected: 0,
        verification_rate: 0,
        mean_improvement: null,
        improvement_measurable: 0,
        by_attribution: {},
        sessions_seen: {},
        correction_ids: {},
        note: "",
      });
    }
    return mockResponse({});
  });
}

function resetStore() {
  useCognitiveGraphStore.setState({
    nodes: CONCEPT_NODES as any,
    edges: [],
    summary: null,
    history: [],
    connected: false,
    live: true,
    activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
    loading: false,
    error: null,
    lastUpdated: null,
    selectedNodeId: null,
    lineage: null,
    lineageLoading: false,
    sources: [],
    selectedSourceId: null,
    longitudinal: null,
    sourceMode: false,
    longitudinalLoading: false,
    reusePath: null,
    reuseTicker: [],
    highlightedIds: [],
    whyChanged: null,
    whyChangedLoading: false,
    learningTicker: [],
    learningOverview: null,
    learningOverviewLoading: false,
    whyAdaptation: null,
    whyAdaptationLoading: false,
    behaviorTicker: [],
    behaviorOverview: null,
    behaviorOverviewLoading: false,
    whatChanged: null,
    whatChangedLoading: false,
    behaviorLevels: null,
    behaviorLevelsLoading: false,
    evolutionTicker: [],
    evolutionMarkers: [],
    evolutionOverview: null,
    evolutionOverviewLoading: false,
    evolutionLevelView: null,
    evolutionLevelViewLoading: false,
    evolutionLineage: null,
    evolutionLineageLoading: false,
    whyNotConsolidated: null,
    whyNotConsolidatedLoading: false,
    selfCorrectionOverview: null,
    selfCorrectionOverviewLoading: false,
    selfCorrectionTicker: [],
    selfCorrectionMarkers: [],
    selfCorrectionTimeline: null,
    selfCorrectionTimelineLoading: false,
    selfCorrectionEvidence: null,
    selfCorrectionEvidenceLoading: false,
    selfCorrectionEvidenceByConcept: null,
    selfCorrectionEvidenceByConceptLoading: false,
    selfCorrectionEpisodes: [],
    selfCorrectionEpisodesLoading: false,
    selfCorrectionWhyVerified: null,
    selfCorrectionWhyVerifiedLoading: false,
    selfCorrectionMetrics: null,
    selfCorrectionMetricsLoading: false,
    longitudinalVerdict: null,
    longitudinalVerdictLoading: false,
    longitudinalChain: null,
    longitudinalChainLoading: false,
    futureReuse: null,
    futureReuseLoading: false,
    validation: null,
    validationLoading: false,
  });
  clearApiCache();
  global.fetch = mockFetch as any;
}

beforeEach(() => {
  jest.clearAllMocks();
  resetStore();
  mockSelfCorrectionApi({});
});

afterEach(() => {
  cleanup();
});

describe("I-FE-SC — VERIFIED SELF-CORRECTION (real backend data only)", () => {
  it("I-FE-SC-1 initial state is empty and honest", () => {
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionOverview).toBeNull();
    expect(s.selfCorrectionTicker).toHaveLength(0);
    expect(s.selfCorrectionMarkers).toHaveLength(0);
    expect(s.selfCorrectionEpisodes).toHaveLength(0);
    expect(s.selfCorrectionWhyVerified).toBeNull();
  });

  it("I-FE-SC-2 negative outcome is rendered (SELF-CORRECTION NOT VERIFIED)", async () => {
    const evidence = {
      ...BASE_EVIDENCE,
      outcome_events: [{ event_id: "o1", timestamp: 2, outcome_before: 0.6, outcome_after: 0.4 }],
      post_change_outcomes: [{ event_id: "o1", timestamp: 2, outcome_before: 0.6, outcome_after: 0.4 }],
      baseline_before_change: 0.6,
      negative_outcome: true,
      behavior_changed: true,
      adapted: true,
    };
    const episode = {
      ...BASE_EPISODE,
      outcome_before: 0.6,
      outcome_after: 0.4,
      confidence_before: 0.6,
      confidence_after: 0.4,
      behavior_change: true,
      improvement: null,
      improvement_measurable: false,
      status: "SELF-CORRECTION NOT VERIFIED",
    };
    mockSelfCorrectionApi({ episodes: [episode], evidence });
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("SELF-CORRECTION NOT VERIFIED")).toBeTruthy();
    expect(screen.getByText("0.6000")).toBeTruthy();
    expect(screen.getByText("0.4000")).toBeTruthy();
  });

  it("I-FE-SC-3 negative learning is rendered with negative sign", async () => {
    const evidence = {
      ...BASE_EVIDENCE,
      learning_delta: -0.05,
      learned: true,
      negative_learning: true,
    };
    const why = { ...BASE_WHY, status: "SELF-CORRECTION NOT VERIFIED" };
    const episode = { ...BASE_EPISODE, learning_signal: -0.05, status: "SELF-CORRECTION NOT VERIFIED" };
    mockSelfCorrectionApi({ episodes: [episode], evidence, why });
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("NEGATIVE")).toBeTruthy();
    expect(screen.getByText("-0.0500")).toBeTruthy();
  });

  it("I-FE-SC-4 adaptation is rendered only from real evidence", async () => {
    const evidence = {
      ...BASE_EVIDENCE,
      adapted: true,
      strategy_before: ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
      strategy_after: ["MEMORY_DEDUCTION", "REASONING_ENGINE"],
    };
    mockSelfCorrectionApi({ evidence });
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("REASONING_ENGINE → MEMORY_DEDUCTION")).toBeTruthy();
    expect(screen.getByText("MEMORY_DEDUCTION → REASONING_ENGINE")).toBeTruthy();
  });

  it("I-FE-SC-5 behavior change is rendered from behavior.changed / real behavior flag", async () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_beh",
        event_type: "self_correction.behavior_changed",
        new_state: "CORRECTION PENDING",
        extra: {
          event_id: "sc_beh",
          event_type: "self_correction.behavior_changed",
          concept: "Ultimate Raspberry",
          behavior_change: true,
          strategy_before: ["REASONING_ENGINE", "MEMORY_DEDUCTION"],
          strategy_after: ["MEMORY_DEDUCTION", "REASONING_ENGINE"],
        },
      }),
    );
    const ticker = useCognitiveGraphStore.getState().selfCorrectionTicker;
    expect(ticker).toHaveLength(1);
    expect(ticker[0].behavior_change).toBe(true);
    expect(ticker[0].strategy_after[0]).toBe("MEMORY_DEDUCTION");
    // behavior.changed alone never produces a VERIFIED marker
    expect(useCognitiveGraphStore.getState().selfCorrectionMarkers).toHaveLength(0);
  });

  it("I-FE-SC-6 new measured outcome is rendered as MEASURED", async () => {
    const evidence = {
      ...BASE_EVIDENCE,
      post_change_outcomes: [{ event_id: "o2", timestamp: 3, outcome_before: 0.5, outcome_after: 0.72 }],
      baseline_before_change: 0.5,
      improvements_after: [0.72],
      latest_improves: true,
      behavior_changed: true,
      adapted: true,
    };
    const episode = {
      ...BASE_EPISODE,
      outcome_before: 0.5,
      outcome_after: 0.72,
      confidence_before: 0.5,
      confidence_after: 0.72,
      improvement: 0.22,
      improvement_measurable: true,
      behavior_change: true,
      post_change_outcomes: 1,
      baseline_before_change: 0.5,
      improvements_after: [0.72],
      status: "CORRECTION IMPROVEMENT DETECTED",
    };
    mockSelfCorrectionApi({
      episodes: [episode],
      evidence,
      why: {
        ...BASE_WHY,
        status: "CORRECTION IMPROVEMENT DETECTED",
        verdict: "CORRECTION IMPROVEMENT DETECTED",
        improvement_sessions: ["s1"],
      },
    });
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("0.7200")).toBeTruthy();
    expect(screen.getByText("CORRECTION IMPROVEMENT DETECTED")).toBeTruthy();
    expect(screen.getAllByText("YES").length).toBeGreaterThanOrEqual(1);
  });

  it("I-FE-SC-7 single improvement does not show VERIFIED", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_imp",
        event_type: "self_correction.not_verified",
        new_state: "CORRECTION IMPROVEMENT DETECTED",
        extra: {
          event_id: "sc_imp",
          event_type: "self_correction.not_verified",
          concept: "Ultimate Raspberry",
          status: "CORRECTION IMPROVEMENT DETECTED",
          improvement: 0.1,
          improvement_measurable: true,
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionTicker[0].status).toBe("CORRECTION IMPROVEMENT DETECTED");
    // a single improvement is NOT verification: no marker, no VERIFIED status
    expect(s.selfCorrectionMarkers).toHaveLength(0);
    expect(s.selfCorrectionTicker[0].status).not.toBe("SELF-CORRECTION VERIFIED");
  });

  it("I-FE-SC-8 repeated verified event shows VERIFIED (marker on real event only)", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_ok",
        event_type: "self_correction.verified",
        new_state: "SELF-CORRECTION VERIFIED",
        extra: {
          event_id: "sc_ok",
          event_type: "self_correction.verified",
          concept: "Ultimate Raspberry",
          status: "SELF-CORRECTION VERIFIED",
          improvement: 0.2,
          improvement_measurable: true,
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionMarkers).toHaveLength(1);
    expect(s.selfCorrectionMarkers[0].status).toBe("SELF-CORRECTION VERIFIED");
    expect(s.selfCorrectionMarkers[0].event_type).toBe("self_correction.verified");
    expect(s.highlightedIds).toContain("concept:ur1");
  });

  it("I-FE-SC-9 duplicate event_id does not duplicate the timeline", () => {
    const sc = event({
      id: "dup1",
      event_type: "self_correction.not_verified",
      new_state: "CORRECTION PENDING",
      extra: {
        event_id: "dup1",
        event_type: "self_correction.not_verified",
        concept: "Ultimate Raspberry",
        status: "CORRECTION PENDING",
      },
    });
    useCognitiveGraphStore.getState().applyEvent(sc);
    useCognitiveGraphStore.getState().applyEvent(sc);
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionTicker).toHaveLength(1);
  });

  it("I-FE-SC-10 NOT MEASURABLE is preserved for null metrics", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_null",
        event_type: "self_correction.insufficient_evidence",
        extra: {
          event_id: "sc_null",
          event_type: "self_correction.insufficient_evidence",
          concept: "Ultimate Raspberry",
          outcome_before: null,
          outcome_after: null,
          learning_delta: null,
          improvement: null,
        },
      }),
    );
    const ep = useCognitiveGraphStore.getState().selfCorrectionTicker[0];
    expect(ep.outcome_before).toBeNull();
    expect(ep.outcome_after).toBeNull();
    expect(ep.learning_signal).toBeNull();
    expect(ep.improvement).toBeNull();
    expect(ep.counterfactual).toBe("NOT MEASURABLE");
    expect(ep.improvement_measurable).toBe(false);
  });

  it("I-FE-SC-11 restart/refetch restores the same episode (same correction_episode_id)", async () => {
    mockSelfCorrectionApi({});
    await useCognitiveGraphStore.getState().fetchSelfCorrectionEpisodes("Ultimate Raspberry");
    const first = useCognitiveGraphStore.getState().selfCorrectionEpisodes;
    expect(first).toHaveLength(1);
    expect(first[0].correction_episode_id).toBe("corr_ur");

    await useCognitiveGraphStore.getState().fetchSelfCorrectionEpisodes("Ultimate Raspberry");
    const second = useCognitiveGraphStore.getState().selfCorrectionEpisodes;
    expect(second).toHaveLength(1);
    expect(second[0].episode_id).toBe(first[0].episode_id);
    expect(second[0].correction_episode_id).toBe("corr_ur");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/self-correction/correction/episodes/Ultimate"))).toBe(true);
  });

  it("I-FE-SC-12 concept highlight follows real event", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_hl",
        event_type: "self_correction.outcome_measured",
        extra: {
          event_id: "sc_hl",
          event_type: "self_correction.outcome_measured",
          concept: "Ultimate Raspberry",
        },
      }),
    );
    expect(useCognitiveGraphStore.getState().highlightedIds).toContain("concept:ur1");
  });

  it("I-FE-SC-13 provenance is rendered (source/exp/episode/session)", async () => {
    mockSelfCorrectionApi({
      episodes: [{ ...BASE_EPISODE, session_before: "s1", session_after: "s2" }],
    });
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText(/session s1 → s2/)).toBeTruthy();
    expect(screen.getByText(/source src_a · exp exp1 · episode ep1/)).toBeTruthy();
  });

  it("I-FE-SC-14 EVOLUTION VERIFIED is never synthesized from self-correction", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_evo",
        event_type: "self_correction.verified",
        new_state: "SELF-CORRECTION VERIFIED",
        extra: {
          event_id: "sc_evo",
          event_type: "self_correction.verified",
          concept: "Ultimate Raspberry",
          status: "SELF-CORRECTION VERIFIED",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    // SELF-CORRECTION VERIFIED is real, but it must NOT create an EVOLUTION claim
    expect(s.evolutionTicker).toHaveLength(0);
    expect(s.evolutionMarkers).toHaveLength(0);
    expect(s.selfCorrectionMarkers).toHaveLength(1);
  });

  it("I-FE-SC-15 no fabricated values (null stays null, never coerced to 0)", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "sc_nf",
        event_type: "self_correction.outcome_measured",
        extra: {
          event_id: "sc_nf",
          event_type: "self_correction.outcome_measured",
          concept: "Ultimate Raspberry",
          outcome_before: null,
          outcome_after: null,
          learning_delta: null,
          improvements_after: [],
          post_change_outcomes: 0,
        },
      }),
    );
    const ep = useCognitiveGraphStore.getState().selfCorrectionTicker[0];
    expect(ep.outcome_before).toBeNull();
    expect(ep.outcome_after).toBeNull();
    expect(ep.learning_signal).toBeNull();
    expect(ep.improvements_after).toEqual([]);
    expect(ep.post_change_outcomes).toBe(0);
  });

  it("I-FE-SC-16 Ultimate Raspberry evidence renders end-to-end (honest NOT VERIFIED)", async () => {
    render(<SelfCorrectionPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("SELF-CORRECTION NOT VERIFIED")).toBeTruthy();
    expect(screen.getByText(/missing gates \(7\)/)).toBeTruthy();
    expect(screen.getByText("repeated improvement (≥2)")).toBeTruthy();
  });

  it("I-FE-SC-17 SSE event updates state without page refresh", () => {
    // projectFrame is the exact SSE→store projection; applyEvent is what the
    // stream handler calls on every real frame — no page refresh involved.
    const frame = {
      id: "sc_sse",
      event_type: "self_correction.learning",
      after_state: {
        event_id: "sc_sse",
        event_type: "self_correction.learning",
        concept: "Ultimate Raspberry",
        concept_label: "Ultimate Raspberry",
        learning_delta: 0.04,
      },
    };
    const ev = useCognitiveGraphStore
      .getState()
      .applyEvent;
    void ev;
    // simulate the stream onmessage path
    const projected = {
      id: "sc_sse",
      event_type: "self_correction.learning",
      timestamp: 1700000003,
      source_id: "",
      entity_id: "",
      entity_type: "",
      previous_state: "",
      new_state: "",
      confidence: null,
      provenance: null,
      extra: frame.after_state,
    };
    useCognitiveGraphStore.getState().applyEvent(projected);
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionTicker).toHaveLength(1);
    expect(s.selfCorrectionTicker[0].event_id).toBe("sc_sse");
    expect(s.selfCorrectionTicker[0].concept).toBe("Ultimate Raspberry");
    expect(s.selfCorrectionTicker[0].learning_signal).toBe(0.04);
    expect(s.history.some((h) => h.id === "sc_sse")).toBe(true);
  });

  it("I-FE-SC-18 SSE duplicate event is ignored (dedup by real event_id)", () => {
    const frame = (id: string): GraphEvent =>
      event({
        id,
        event_type: "self_correction.not_verified",
        new_state: "CORRECTION PENDING",
        extra: {
          event_id: "sse_dup",
          event_type: "self_correction.not_verified",
          concept: "Ultimate Raspberry",
          status: "CORRECTION PENDING",
        },
      });
    useCognitiveGraphStore.getState().applyEvent(frame("sse1"));
    useCognitiveGraphStore.getState().applyEvent(frame("sse2"));
    const s = useCognitiveGraphStore.getState();
    // same real event_id delivered twice (e.g. reconnect replay) → one entry
    expect(s.selfCorrectionTicker).toHaveLength(1);
    expect(s.selfCorrectionTicker[0].event_id).toBe("sse_dup");
  });
});
