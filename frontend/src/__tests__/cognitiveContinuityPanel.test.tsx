import { render, screen, waitFor, cleanup } from "@testing-library/react";
import { useCognitiveGraphStore } from "../../stores/cognitiveGraphStore";
import CognitiveContinuityPanel from "../../components/graphics/CognitiveContinuityPanel";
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

const BASE_WHY = {
  concept: "Ultimate Raspberry",
  verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
  all_gates_ok: false,
  missing_gates: [
    "self_correction",
    "persistence",
    "restart_survival",
    "autonomous_reuse",
    "improved_outcome",
    "repeated_outcome",
  ],
  reason: "AUTONOMOUS CONTINUITY NOT VERIFIED: the chain breaks before verified self-correction",
  gates: {
    experience: { have: 2, need: 2, ok: true, evidence: "real before/after outcome pairs" },
    learning: { have: true, need: true, ok: true, evidence: "measured LearningDelta" },
    behavior_change: { have: true, need: true, ok: true, evidence: "recorded reasoning-order decision difference" },
    self_correction: { have: 0, need: 1, ok: false, evidence: "self-correction ledger status" },
    persistence: { have: 0, need: 1, ok: false, evidence: "6/6 data files" },
    restart_survival: { have: 1, need: 2, ok: false, evidence: "sessions_seen=1" },
    autonomous_reuse: { have: 0, need: 1, ok: false, evidence: "preferred_order != default" },
    improved_outcome: { have: 0, need: 1, ok: false, evidence: "NOT MEASURABLE" },
    repeated_outcome: { have: 0, need: 2, ok: false, evidence: "improvements=0" },
  },
  sc_status: "INSUFFICIENT EVIDENCE",
  sc_verified: false,
};

const BASE_TIMELINE = {
  concept: "Ultimate Raspberry",
  steps: [
    { step: "SOURCE → KNOWLEDGE", detail: "concept in KG: True", ok: true },
    { step: "EXPERIENCE", detail: "measured outcomes: 2 (≥2 needed)", ok: true },
    { step: "REUSE", detail: "knowledge.used events: 2", ok: true },
    { step: "LEARNING", detail: "Δ 0.04", ok: true },
    { step: "ADAPTATION", detail: "overlay adapted", ok: true },
    { step: "BEHAVIOR", detail: "ORDER CHANGED → MEMORY_DEDUCTION > REASONING_ENGINE", ok: true },
    { step: "OUTCOME", detail: "O₁=0.6 (after)", ok: true },
    { step: "SELF-CORRECTION", detail: "INSUFFICIENT EVIDENCE", ok: false },
    { step: "VERIFIED SELF-CORRECTION", detail: "not verified", ok: false },
    { step: "PERSISTENCE", detail: "0/6 data files", ok: false },
    { step: "REUSE AFTER RESTART", detail: "sessions_seen=1", ok: false },
    { step: "IMPROVED OUTCOME", detail: "NOT MEASURABLE", ok: false },
    { step: "AUTONOMOUS CONTINUITY", detail: "AUTONOMOUS CONTINUITY NOT VERIFIED", ok: false },
  ],
  verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
  missing_gates: ["self_correction"],
  correction_episode_id: "corr_ur",
  sc_status: "INSUFFICIENT EVIDENCE",
};

const OVERVIEW = {
  concepts: ["Ultimate Raspberry"],
  total_observations: 2,
  verified: 0,
  partial: 0,
  not_verified: 1,
  verdicts: [
    {
      concept: "Ultimate Raspberry",
      verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      missing_gates: ["self_correction"],
      sc_status: "INSUFFICIENT EVIDENCE",
    },
  ],
  reloaded_from_disk: false,
  saved_at: 1700000100,
};

const OUTCOMES = {
  concept: "Ultimate Raspberry",
  measured: 2,
  outcomes: [
    { event_id: "o1", query_id: "q1", source_id: "src_a", stage: "used_in_response", before: 0.5, after: 0.42, delta: -0.08, success: false, failure: true, timestamp: 2 },
    { event_id: "o2", query_id: "q2", source_id: "src_a", stage: "used_in_response", before: 0.4, after: 0.6, delta: 0.2, success: true, failure: false, timestamp: 3 },
  ],
  strategy_a_outcome: null,
  strategy_b_outcome: null,
  counterfactual: "NOT MEASURABLE",
};

const METRICS = {
  concepts: 1,
  EC: { name: "EC", label: "Evidence Continuity", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
  PS: { name: "PS", label: "Persistence Survival", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
  AR: { name: "AR", label: "Autonomous Reuse", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
  OI: { name: "OI", label: "Outcome Improvement", value: 0.2, source: "x", calculation: "mean", evidence: "0.2", reason: "" },
  RS: { name: "RS", label: "Repeated Stability", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
  CC: { name: "CC", label: "Cognitive Continuity", value: null, source: "x", calculation: "y", evidence: "z", reason: "no concept observed" },
  note: "All continuity metrics derive from real recorded observations; unmeasurable = None, never 0.",
};

function mockContinuityApi(overrides: {
  why?: unknown;
  timeline?: unknown;
  outcomes?: unknown;
}) {
  mockFetch.mockImplementation((url: string) => {
    if (String(url).includes("/cognitive-continuity/why/")) {
      return mockResponse(overrides.why ?? BASE_WHY);
    }
    if (String(url).includes("/cognitive-continuity/timeline/")) {
      return mockResponse(overrides.timeline ?? BASE_TIMELINE);
    }
    if (String(url).includes("/cognitive-continuity/outcomes/")) {
      return mockResponse(overrides.outcomes ?? OUTCOMES);
    }
    if (String(url).includes("/cognitive-continuity/verification/")) {
      return mockResponse(overrides.why ?? BASE_WHY);
    }
    if (String(url).includes("/cognitive-continuity/state")) {
      return mockResponse(OVERVIEW);
    }
    if (String(url).includes("/cognitive-continuity/metrics")) {
      return mockResponse(METRICS);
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
    continuityOverview: null,
    continuityOverviewLoading: false,
    continuityVerdict: null,
    continuityVerdictLoading: false,
    continuityWhy: null,
    continuityWhyLoading: false,
    continuityTimeline: null,
    continuityTimelineLoading: false,
    continuityEvidence: null,
    continuityEvidenceLoading: false,
    continuityOutcomes: null,
    continuityOutcomesLoading: false,
    continuityMetrics: null,
    continuityMetricsLoading: false,
    continuityTicker: [],
    continuityMarkers: [],
  });
  clearApiCache();
  global.fetch = mockFetch as any;
}

beforeEach(() => {
  jest.clearAllMocks();
  resetStore();
  mockContinuityApi({});
});

afterEach(() => {
  cleanup();
});

describe("I-FE-CC-UI — AUTONOMOUS COGNITIVE CONTINUITY (real backend data only)", () => {
  it("renders the honest NOT VERIFIED verdict with missing gates", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(
      (await screen.findAllByText("AUTONOMOUS CONTINUITY NOT VERIFIED")).length,
    ).toBeGreaterThanOrEqual(1);
    expect(await waitFor(() => expect(screen.getByText(/missing gates \(6\)/)).toBeTruthy()));
    expect(screen.getByText("experience (≥2 measured outcomes)")).toBeTruthy();
    expect(screen.getByText("verified self-correction")).toBeTruthy();
  });

  it("renders the 13-step SOURCE → … → CONTINUITY timeline from real history", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("SOURCE → KNOWLEDGE")).toBeTruthy();
    expect(screen.getByText("VERIFIED SELF-CORRECTION")).toBeTruthy();
    expect(screen.getByText("AUTONOMOUS CONTINUITY")).toBeTruthy();
    expect(screen.getByText("REUSE AFTER RESTART")).toBeTruthy();
  });

  it("renders WHY DID AEON CONTINUE? — the real 8-link chain with an honest final verdict", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText(/why did aeon continue/i)).toBeTruthy();
    for (const link of [
      "previous experience",
      "previous correction",
      "persisted policy",
      "post-restart reuse",
      "autonomous reuse",
      "new outcome",
      "improvement over O₀",
      "repeated confirmation",
    ]) {
      expect(screen.getByText(link)).toBeTruthy();
    }
    expect(screen.getByText("final verdict")).toBeTruthy();
    expect(
      screen.getByText(/NOT VERIFIED because: self_correction/),
    ).toBeTruthy();
  });

  it("renders counterfactual A/B as NOT MEASURABLE when unmeasurable", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect((await screen.findAllByText("NOT MEASURABLE")).length).toBeGreaterThanOrEqual(2);
  });

  it("renders per-outcome SUCCESS/FAILURE from real measured pairs", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("SUCCESS")).toBeTruthy();
    expect(screen.getByText("FAILURE")).toBeTruthy();
  });

  it("metrics render value OR NOT MEASURABLE (never fabricated)", async () => {
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("CC · Cognitive Continuity")).toBeTruthy();
    expect(screen.getByText("0.2000")).toBeTruthy();
    expect(screen.getAllByText("NOT MEASURABLE").length).toBeGreaterThanOrEqual(1);
  });

  it("shows the verified state only when the backend really says so", async () => {
    const why = {
      ...BASE_WHY,
      verdict: "AUTONOMOUS CONTINUITY VERIFIED",
      all_gates_ok: true,
      missing_gates: [],
      gates: {
        experience: { have: 4, need: 2, ok: true },
        learning: { have: true, need: true, ok: true },
        behavior_change: { have: true, need: true, ok: true },
        self_correction: { have: 1, need: 1, ok: true },
        persistence: { have: 1, need: 1, ok: true },
        restart_survival: { have: 2, need: 2, ok: true },
        autonomous_reuse: { have: 1, need: 1, ok: true },
        improved_outcome: { have: 1, need: 1, ok: true },
        repeated_outcome: { have: 2, need: 2, ok: true },
      },
      sc_status: "SELF-CORRECTION VERIFIED",
      sc_verified: true,
    };
    const timeline = {
      ...BASE_TIMELINE,
      verdict: "AUTONOMOUS CONTINUITY VERIFIED",
      missing_gates: [],
    };
    mockContinuityApi({ why, timeline });
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(
      (await screen.findAllByText("AUTONOMOUS CONTINUITY VERIFIED")).length,
    ).toBeGreaterThanOrEqual(1);
  });

  it("renders per-node status/observed/required/evidence/provenance from the real ledger", async () => {
    const timeline = {
      ...BASE_TIMELINE,
      steps: [
        { step: "SOURCE → KNOWLEDGE", detail: "concept in KG: True", ok: true, status: "VERIFIED", observed: true, required: "concept exists in KG", evidence: "knowledge_graph node present", event_id: "src_ev", timestamp: 1700000001, provenance: "knowledge_acquisition_engine (KAE, sole KG authority)" },
        { step: "EXPERIENCE", detail: "measured outcomes: 2 (≥2 needed)", ok: true, status: "VERIFIED", observed: 2, required: "≥2", evidence: "real before/after outcome pairs", event_id: "", timestamp: null, provenance: "knowledge_reuse.use_events (real before/after pairs)" },
        { step: "LEARNING", detail: "NO MEASURED Δ (reuse ≠ learning)", ok: false, status: "NOT MEASURABLE", observed: "None", required: "measured Δ≠None", evidence: "latest cognitive_adaptation LearningDelta", event_id: "", timestamp: null, provenance: "cognitive_adaptation.learning_deltas" },
        { step: "AUTONOMOUS CONTINUITY", detail: "AUTONOMOUS CONTINUITY NOT VERIFIED", ok: false, status: "NOT VERIFIED", observed: "AUTONOMOUS CONTINUITY NOT VERIFIED", required: "all gates ok", evidence: "self_correction; persistence", event_id: "obs_ev", timestamp: 1700000002, provenance: "CognitiveContinuityStore._gates/_verdict (pure projection)" },
      ],
    };
    mockContinuityApi({ timeline });
    render(<CognitiveContinuityPanel concept="Ultimate Raspberry" />);
    expect(await screen.findByText("SOURCE → KNOWLEDGE")).toBeTruthy();
    expect(screen.getByText("concept exists in KG")).toBeTruthy();
    expect(screen.getByText("knowledge_acquisition_engine (KAE, sole KG authority)")).toBeTruthy();
    expect(screen.getByText("src_ev")).toBeTruthy();
    expect(screen.getAllByText("NOT MEASURABLE").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("required").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("observed").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("provenance").length).toBeGreaterThanOrEqual(1);
  });

  it("continuity.verified SSE event adds a live marker (no page refresh)", async () => {
    useCognitiveGraphStore.getState().applyEvent({
      id: "cc_live",
      event_type: "continuity.verified",
      timestamp: 1700000200,
      source_id: "src_a",
      entity_id: "",
      entity_type: "",
      previous_state: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      new_state: "AUTONOMOUS CONTINUITY VERIFIED",
      confidence: null,
      provenance: null,
      extra: {
        event_id: "cc_live",
        event_type: "continuity.verified",
        concept: "Ultimate Raspberry",
        concept_label: "Ultimate Raspberry",
        verdict: "AUTONOMOUS CONTINUITY VERIFIED",
        missing_gates: [],
        learning_delta: 0.12,
        behavior_change: true,
        improvements_after: [0.91, 0.93],
      },
    });
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityMarkers).toHaveLength(1);
    expect(s.continuityMarkers[0].event_type).toBe("continuity.verified");
    expect(s.highlightedIds).toContain("concept:ur1");
  });

  it("never claims CONTINUITY from weaker events (behavior/learning/self-correction)", async () => {
    useCognitiveGraphStore.getState().applyEvent({
      id: "cc_weak",
      event_type: "self_correction.verified",
      timestamp: 1700000201,
      source_id: "src_a",
      entity_id: "",
      entity_type: "",
      previous_state: "SELF-CORRECTION NOT VERIFIED",
      new_state: "SELF-CORRECTION VERIFIED",
      confidence: null,
      provenance: null,
      extra: {
        event_id: "cc_weak",
        event_type: "self_correction.verified",
        concept: "Ultimate Raspberry",
        status: "SELF-CORRECTION VERIFIED",
      },
    });
    const s = useCognitiveGraphStore.getState();
    // self-correction.verified is real but is NOT continuity.verified
    expect(s.continuityMarkers).toHaveLength(0);
    expect(s.continuityTicker).toHaveLength(0);
  });
});