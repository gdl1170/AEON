import { useCognitiveGraphStore, type GraphEvent } from "../../stores/cognitiveGraphStore";
import { clearApiCache } from "../../lib/api";

const mockFetch = jest.fn();

function mockResponse(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), { status }));
}

const STATE = {
  nodes: [
    { id: "source:src_a", type: "SOURCE", label: "a.pdf", sourceId: "src_a", entityId: "src_a", lifecycleState: "processed", confidence: 0.9, timestamp: 1, provenance: {}, metadata: {} },
    { id: "concept:abc1", type: "CONCEPT", label: "Test Concept", sourceId: "src_a", entityId: "abc1", lifecycleState: "concept", confidence: 0.6, timestamp: 1, provenance: {}, metadata: {} },
  ],
  edges: [],
  summary: { total_nodes: 2, total_edges: 0 },
};

function event(partial: Partial<GraphEvent>): GraphEvent {
  return {
    id: "evt1",
    event_type: "candidate.validated",
    timestamp: 1700000000,
    source_id: "src_a",
    entity_id: "cand1",
    entity_type: "candidate",
    previous_state: "pending",
    new_state: "validated",
    confidence: 0.57,
    provenance: [],
    extra: {},
    ...partial,
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  useCognitiveGraphStore.setState({
    nodes: [], edges: [], summary: null, history: [], connected: false,
    live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
    loading: false, error: null, lastUpdated: null,
    selectedNodeId: null, lineage: null, lineageLoading: false,
  });
  clearApiCache();
  global.fetch = mockFetch as any;
});

describe("cognitiveGraphStore — real backend data only", () => {
  it("loads the authoritative graph state from /cognitive-graph/state", async () => {
    mockFetch.mockResolvedValue(mockResponse(STATE));
    await useCognitiveGraphStore.getState().fetchState();
    const s = useCognitiveGraphStore.getState();
    expect(s.nodes).toHaveLength(2);
    expect(s.nodes[0].type).toBe("SOURCE");
    expect(s.edges).toHaveLength(0);
    expect(s.loading).toBe(false);
  });

  it("applies a candidate.validated event as a real CANDIDATE node + YIELDS edge", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({ event_type: "candidate.validated", new_state: "validated", extra: { subject: "X", predicate: "is_a", object: "Y" } }),
    );
    const s = useCognitiveGraphStore.getState();
    const cand = s.nodes.find((n) => n.type === "CANDIDATE");
    expect(cand).toBeDefined();
    expect(cand?.lifecycleState).toBe("validated");
    expect(cand?.confidence).toBe(0.57);
    expect(s.edges.some((e) => e.type === "YIELDS")).toBe(true);
    expect(s.history[0].event_type).toBe("candidate.validated");
  });

  it("maps knowledge.consolidated to a RELATION node + GROUNDS edge", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        event_type: "knowledge.consolidated",
        entity_id: "edge9",
        entity_type: "knowledge",
        extra: { candidate_id: "cand1", subject: "Test Concept", predicate: "is_a", object: "Other" },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    const rel = s.nodes.find((n) => n.type === "RELATION");
    expect(rel).toBeDefined();
    expect(rel?.entityId).toBe("edge9");
    expect(s.edges.some((e) => e.type === "GROUNDS" && e.source === "candidate:cand1")).toBe(true);
  });

  it("links a relation to concepts matched by label only (no fabricated ids)", () => {
    useCognitiveGraphStore.setState({ nodes: STATE.nodes as any });
    useCognitiveGraphStore.getState().applyEvent(
      event({
        event_type: "relation.created",
        entity_id: "edge9",
        entity_type: "relation",
        extra: { candidate_id: "cand1", subject: "Test Concept", predicate: "is_a", object: "Unknown Concept" },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    const relEdges = s.edges.filter((e) => e.type === "RELATION");
    expect(relEdges.some((e) => e.target === "concept:abc1")).toBe(true);
    expect(relEdges.some((e) => e.target.includes("concept:Unknown"))).toBe(false);
  });

  it("deduplicates nodes by id and bounds history", () => {
    const store = useCognitiveGraphStore;
    for (let i = 0; i < 100; i++) {
      store.getState().applyEvent(
        event({ id: `evt${i}`, event_type: "candidate.created", new_state: "pending" }),
      );
    }
    const s = store.getState();
    expect(s.history.length).toBeLessThanOrEqual(80);
    const candNodes = s.nodes.filter((n) => n.type === "CANDIDATE");
    expect(new Set(candNodes.map((n) => n.id)).size).toBe(candNodes.length);
  });

  it("does not mutate the graph while paused (history still bounded)", () => {
    useCognitiveGraphStore.getState().setLive(false);
    useCognitiveGraphStore.getState().applyEvent(event({}));
    const s = useCognitiveGraphStore.getState();
    expect(s.nodes).toHaveLength(0);
    expect(s.history).toHaveLength(0);
  });

  it("applies reprocessing.started to a SOURCE node", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({ event_type: "reprocessing.started", entity_id: "src_a", new_state: "reprocessing" }),
    );
    const s = useCognitiveGraphStore.getState();
    const src = s.nodes.find((n) => n.type === "SOURCE" && n.entityId === "src_a");
    expect(src).toBeDefined();
    expect(src?.lifecycleState).toBe("reprocessing");
  });

  it("fetches lineage for a selected entity", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        found: true,
        entity_id: "cand1",
        path: [{ type: "CANDIDATE", label: "X", entity_id: "cand1" }, { type: "SOURCE", label: "a.pdf", entity_id: "src_a" }],
        graph: { nodes: [], edges: [] },
      }),
    );
    await useCognitiveGraphStore.getState().fetchLineage("cand1");
    const s = useCognitiveGraphStore.getState();
    expect(s.lineage?.found).toBe(true);
    expect(s.lineage?.path[1].type).toBe("SOURCE");
  });
});

describe("cognitiveGraphStore — longitudinal source evolution", () => {
  const LONG = {
    source_id: "src_a",
    snapshot: {
      source_id: "src_a", origin: "a.pdf", source_type: "document", content_hash: "abc123",
      source_size: 100, chunks: 100, lifecycle: "partially_processed", timestamp: 1,
      acquisition_timestamp: 1, units: { unseen: 40, validated: 30, consolidated: 20 },
      extracted: 10, candidate: 0, validated: 30, rejected: 0, pending: 0, conflicting: 0,
      consolidated: 20, unprocessed: 50, candidates_total: 42, concepts: 18, relations: 24,
      inferences: 5, processing_coverage: 0.5, knowledge_coverage: 0.4, semantic_coverage: 0.45,
      recovery_rate: 0.8, knowledge_yield: 60, reprocessing_count: 1, processing_version: 2,
      revisit_count: 1, utilization: 0.8, confidence: 0.7, unresolved_units: 50,
    },
    metrics: {
      source_id: "src_a", knowledge: 47, concepts: 18, relations: 24, inferences: 5,
      consolidated: 20, unprocessed: 50, coverage: 0.5, utilization: 0.8,
      reprocessing_count: 1, KnowledgeGrowth: 0, ConceptGrowth: 0, RelationGrowth: 0,
      InferenceGrowth: 0, ConsolidationGrowth: 0, CoverageGrowth: 0, UnprocessedDelta: 0,
      SourceUtilization: 0.8, SourceCoverage: 0.5,
    },
    timeline: {
      source_id: "src_a", found: true,
      events: [{ stage: "T0", label: "SOURCE ACQUIRED", event: "source.acquired", timestamp: 1 }],
    },
  };
  const SOURCES = [
    { source_id: "src_a", origin: "a.pdf", source_type: "document", lifecycle: "partially_processed", processing_coverage: 0.5, knowledge_coverage: 0.4, total_units: 100, unresolved_units: 50, reprocess_count: 1, utility: 0.8 },
  ];

  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: [], edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      sources: [], selectedSourceId: null, longitudinal: null, sourceMode: false, longitudinalLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("loads the real source list from /source-evolution/sources", async () => {
    mockFetch.mockResolvedValue(mockResponse(SOURCES));
    await useCognitiveGraphStore.getState().fetchSources();
    const s = useCognitiveGraphStore.getState();
    expect(s.sources).toHaveLength(1);
    expect(s.sources[0].source_id).toBe("src_a");
  });

  it("fetches the longitudinal snapshot/metrics/timeline for a source", async () => {
    mockFetch.mockResolvedValue(mockResponse(LONG));
    await useCognitiveGraphStore.getState().fetchLongitudinal("src_a");
    const s = useCognitiveGraphStore.getState();
    expect(s.longitudinal?.snapshot.concepts).toBe(18);
    expect(s.longitudinal?.snapshot.unprocessed).toBe(50);
    expect(s.longitudinal?.timeline.events[0].stage).toBe("T0");
  });

  it("selecting a source triggers longitudinal + per-source state fetch", async () => {
    mockFetch.mockResolvedValue(mockResponse({ nodes: [], edges: [], summary: null }));
    await useCognitiveGraphStore.getState().setSelectedSource("src_a");
    const s = useCognitiveGraphStore.getState();
    expect(s.selectedSourceId).toBe("src_a");
    expect(mockFetch).toHaveBeenCalled();
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/source-evolution/sources/src_a/longitudinal"))).toBe(true);
  });

  it("source mode toggles the longitudinal UI and loads sources", async () => {
    mockFetch.mockResolvedValue(mockResponse(SOURCES));
    useCognitiveGraphStore.getState().setSourceMode(true);
    await useCognitiveGraphStore.getState().fetchSources();
    const s = useCognitiveGraphStore.getState();
    expect(s.sourceMode).toBe(true);
    expect(s.sources).toHaveLength(1);
  });
});

describe("cognitiveGraphStore — longitudinal knowledge reuse / adaptation", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: STATE.nodes as any, edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      sources: [], selectedSourceId: null, longitudinal: null, sourceMode: false, longitudinalLoading: false,
      reusePath: null, reuseTicker: [], highlightedIds: [], whyChanged: null, whyChangedLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("knowledge.used builds the QUESTION→RESPONSE reuse path and highlights real nodes", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "reuse1",
        event_type: "knowledge.used",
        source_id: "src_a",
        entity_type: "knowledge",
        extra: {
          event_id: "reuse1",
          concept_id: "abc1",
          concept_label: "Test Concept",
          query: "Cos'è Test Concept?",
          stage: "used_in_response",
          retrieval_score: 0.8,
          confidence_after: 0.9,
          error_after: 0.1,
          context: { knowledge_status: "domain_knowledge", reasoning_path: ["KG"] },
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    const steps = s.reusePath?.map((p) => p.step);
    expect(steps).toEqual(["QUESTION", "RETRIEVAL", "CONCEPT", "SOURCE", "REASONING", "RESPONSE"]);
    expect(s.reuseTicker[0].concept_label).toBe("Test Concept");
    expect(s.reuseTicker[0].stage).toBe("used_in_response");
    expect(s.highlightedIds).toContain("concept:abc1");
    expect(s.highlightedIds).toContain("source:src_a");
  });

  it("knowledge.used highlights an existing concept matched by label when id differs", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "reuse2",
        event_type: "knowledge.used",
        source_id: "src_a",
        entity_type: "knowledge",
        extra: {
          concept_label: "Test Concept",
          query: "?",
          stage: "activated",
          retrieval_score: 0.6,
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.highlightedIds).toContain("concept:abc1");
  });

  it("contradiction.detected surfaces a real conflict without inventing overwrites", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "contra1",
        event_type: "contradiction.detected",
        source_id: "src_b",
        entity_type: "concept",
        extra: { concept_label: "Test Concept", evidence_a: "A", evidence_b: "B" },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.reuseTicker[0].stage).toBe("contradiction");
    expect(s.reuseTicker[0].query).toContain("evidenze differenti");
    expect(s.highlightedIds).toContain("concept:abc1");
  });

  it("decay / reconstruction are recorded as adaptation events", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({ id: "dec1", event_type: "knowledge.decayed", entity_type: "concept", extra: { concept_label: "Test Concept" } }),
    );
    useCognitiveGraphStore.getState().applyEvent(
      event({ id: "rec1", event_type: "knowledge.reconstructed", entity_type: "concept", extra: { concept_label: "Test Concept" } }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.reuseTicker[0].stage).toBe("reconstructed");
    expect(s.reuseTicker[1].stage).toBe("decayed");
  });

  it("fetchWhyChanged loads the real Before/Trigger/After ledger view", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        event_id: "reuse1",
        concept_label: "Test Concept",
        trigger: { type: "knowledge_reuse" },
        before: { confidence: 0.3, error: 0.6 },
        after: { confidence: 0.9, error: 0.1 },
        effective: { confidence_delta: 0.6, error_delta: -0.5 },
      }),
    );
    await useCognitiveGraphStore.getState().fetchWhyChanged("reuse1");
    const s = useCognitiveGraphStore.getState();
    expect(s.whyChanged?.trigger.type).toBe("knowledge_reuse");
    expect(s.whyChanged?.effective.confidence_delta).toBe(0.6);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/knowledge-reuse/why-changed/reuse1"))).toBe(true);
  });

  it("clearReusePath resets the path and the highlight ring", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({ id: "reuse3", event_type: "knowledge.used", entity_type: "knowledge", extra: { concept_label: "Test Concept" } }),
    );
    useCognitiveGraphStore.getState().clearReusePath();
    const s = useCognitiveGraphStore.getState();
    expect(s.reusePath).toBeNull();
    expect(s.highlightedIds).toHaveLength(0);
  });
});

describe("cognitiveGraphStore — LONGITUDINAL COGNITIVE ADAPTATION (REUSE → LEARNING DELTA)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: STATE.nodes as any, edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      reusePath: null, reuseTicker: [], highlightedIds: [], whyChanged: null, whyChangedLoading: false,
      learningTicker: [], learningOverview: null, learningOverviewLoading: false,
      whyAdaptation: null, whyAdaptationLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("knowledge.adapted (learned) records a real LearningDelta entry + ticker", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "adapt1",
        event_type: "knowledge.adapted",
        source_id: "src_a",
        entity_type: "concept",
        extra: {
          event_id: "adapt1",
          concept_label: "Test Concept",
          learning: "positive_learning",
          learned: true,
          confidence_before: 0.3,
          confidence_after: 0.42,
          utility_before: 0.2,
          utility_after: 0.35,
          learning_delta: 0.0132,
          reuse_count: 2,
          status: "active",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.learningTicker[0].learned).toBe(true);
    expect(s.learningTicker[0].learning_delta).toBe(0.0132);
    expect(s.learningTicker[0].concept_label).toBe("Test Concept");
    expect(s.learningTicker[0].confidence_after).toBe(0.42);
    // real read-path ticker shows the delta, not a fabricated statement
    expect(s.reuseTicker[0].stage).toBe("learning");
    expect(s.reuseTicker[0].query).toContain("learning_delta");
    expect(s.highlightedIds).toContain("concept:abc1");
  });

  it("knowledge.adapted (not learned) surfaces the honest AEON DID NOT LEARN state", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "adapt0",
        event_type: "knowledge.adapted",
        source_id: "src_a",
        entity_type: "concept",
        extra: {
          event_id: "adapt0",
          concept_label: "Test Concept",
          learning: "insufficient_evidence",
          learned: false,
          confidence_before: null,
          confidence_after: null,
          learning_delta: null,
          reuse_count: 1,
          status: "active",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.learningTicker[0].learned).toBe(false);
    expect(s.learningTicker[0].learning_delta).toBeNull();
    expect(s.reuseTicker[0].stage).toBe("no-learning");
    expect(s.reuseTicker[0].query).toContain("AEON DID NOT LEARN");
  });

  it("fetches the real adaptation overview from /cognitive-adaptation/overview", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        adapted_concepts: 3,
        learned_concepts: 2,
        negative_learning_concepts: 1,
        learning_deltas: 5,
        adaptation_events: 6,
        concepts: [
          { concept: "Ultimate Raspberry", reuse_count: 3, status: "active", confidence: 0.8, utility: 0.6, retrieval_priority: 0.7, revalidation_required: false, last_learning: 0.0132 },
        ],
      }),
    );
    await useCognitiveGraphStore.getState().fetchAdaptationOverview();
    const s = useCognitiveGraphStore.getState();
    expect(s.learningOverview?.learned_concepts).toBe(2);
    expect(s.learningOverview?.concepts[0].concept).toBe("Ultimate Raspberry");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/cognitive-adaptation/overview"))).toBe(true);
  });

  it("fetchWhyAdaptation loads the WHY DID AEON CHANGE? view (learned)", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        learned: true,
        statement: "AEON changed because measured reuse evidence justified a small cognitive update.",
        trigger: { type: "knowledge_reuse", source: "src_a" },
        previous_confidence: 0.3,
        new_confidence: 0.42,
        previous_utility: 0.2,
        new_utility: 0.35,
        learning_delta: 0.0132,
        reuse_count: 3,
        successful_uses: 3,
        failed_uses: 0,
        contradictions: 0,
        source: "src_a",
        affected_concepts: ["Ultimate Raspberry"],
        affected_neural_structures: ["cognitive_engine"],
      }),
    );
    await useCognitiveGraphStore.getState().fetchWhyAdaptation("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.whyAdaptation?.learned).toBe(true);
    expect(s.whyAdaptation?.learning_delta).toBe(0.0132);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/cognitive-adaptation/why-changed/Ultimate"))).toBe(true);
  });

  it("fetchWhyAdaptation handles the honest AEON DID NOT LEARN case", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Test Concept",
        learned: false,
        reason: "insufficient evidence",
        statement: "AEON DID NOT LEARN — knowledge was reused but no measured before/after outcome justified a cognitive change.",
        reuse_count: 1,
      }),
    );
    await useCognitiveGraphStore.getState().fetchWhyAdaptation("Test Concept");
    const s = useCognitiveGraphStore.getState();
    expect(s.whyAdaptation?.learned).toBe(false);
    expect(s.whyAdaptation?.statement).toContain("AEON DID NOT LEARN");
  });

  it("clearWhyAdaptation resets the WHY view", () => {
    useCognitiveGraphStore.setState({ whyAdaptation: { concept: "X", learned: false, statement: "s" } });
    useCognitiveGraphStore.getState().clearWhyAdaptation();
    expect(useCognitiveGraphStore.getState().whyAdaptation).toBeNull();
  });
});

describe("cognitiveGraphStore — BEHAVIORAL ADAPTATION (WHAT CHANGED?)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: STATE.nodes as any, edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      reusePath: null, reuseTicker: [], highlightedIds: [], whyChanged: null, whyChangedLoading: false,
      learningTicker: [], learningOverview: null, learningOverviewLoading: false,
      whyAdaptation: null, whyAdaptationLoading: false,
      behaviorTicker: [], behaviorOverview: null, behaviorOverviewLoading: false,
      whatChanged: null, whatChangedLoading: false,
      behaviorLevels: null, behaviorLevelsLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("behavior.changed records a real decision difference (never synthesized)", () => {
    // a plain knowledge.adapted event alone NEVER produces a behavioral claim
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "adapt_only",
        event_type: "knowledge.adapted",
        entity_type: "concept",
        extra: { event_id: "adapt_only", concept_label: "Ultimate Raspberry", learned: true, learning_delta: 0.01 },
      }),
    );
    expect(useCognitiveGraphStore.getState().behaviorTicker).toHaveLength(0);

    // only a REAL behavior.changed event from the backend enters the ticker
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "beh1",
        event_type: "behavior.changed",
        source_id: "src_a",
        entity_type: "concept",
        extra: {
          event_id: "beh1",
          concept: "Test Concept",
          strategy: "MEMORY_DEDUCTION",
          default_order: ["REASONING_ENGINE", "MEMORY_DEDUCTION", "GRAPH_CONCEPT"],
          chosen_order: ["MEMORY_DEDUCTION", "REASONING_ENGINE", "GRAPH_CONCEPT"],
          why: "learned reasoning-strategy preference reordered the real execution order",
          evidence: [{ context: "Test Concept", strategy: "MEMORY_DEDUCTION", preference: 0.87 }],
          timestamp: 1700000001,
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.behaviorTicker).toHaveLength(1);
    expect(s.behaviorTicker[0].concept).toBe("Test Concept");
    expect(s.behaviorTicker[0].strategy).toBe("MEMORY_DEDUCTION");
    expect(s.behaviorTicker[0].chosen_order[0]).toBe("MEMORY_DEDUCTION");
    expect(s.reuseTicker[0].stage).toBe("behavior.changed");
    expect(s.highlightedIds).toContain("concept:abc1");
  });

  it("fetches the real behavioral overview from /behavioral-adaptation/overview", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        engine: {
          behavior_changed_concepts: 1,
          meta_decisions: 4,
          events: 9,
          levels: { 0: ["A"], 4: ["Ultimate Raspberry"] },
        },
        policy: { contexts: ["Ultimate Raspberry"], strategies: ["REASONING_ENGINE"], decisions: 2, events: 5, policies: {} },
      }),
    );
    await useCognitiveGraphStore.getState().fetchBehaviorOverview();
    const s = useCognitiveGraphStore.getState();
    expect(s.behaviorOverview?.engine.meta_decisions).toBe(4);
    expect(s.behaviorOverview?.engine.levels[4]).toContain("Ultimate Raspberry");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/behavioral-adaptation/overview"))).toBe(true);
  });

  it("fetches WHAT CHANGED with the honest retrieval-only statement", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        changed_dimensions: ["retrieval"],
        dimensions: {
          retrieval: { before: 0.3, after: 0.42, changed: true },
          reasoning_preference: { before: ["REASONING_ENGINE", "MEMORY_DEDUCTION"], after: ["REASONING_ENGINE", "MEMORY_DEDUCTION"], changed: false },
          neural: { before: null, after: null, changed: false },
          identity: "stable",
        },
        statement: "Retrieval policy only. No evidence of deeper cognitive adaptation.",
        why: { reason: "" },
      }),
    );
    await useCognitiveGraphStore.getState().fetchWhatChanged("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.whatChanged?.statement).toContain("Retrieval policy only");
    expect(s.whatChanged?.dimensions.reasoning_preference).toBeTruthy();
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/behavioral-adaptation/what-changed/Ultimate"))).toBe(true);
  });

  it("fetches LEVEL 0..4 classification per knowledge", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({ levels: { 4: ["Ultimate Raspberry"], 0: ["Gamma"] } }),
    );
    await useCognitiveGraphStore.getState().fetchBehaviorLevels();
    const s = useCognitiveGraphStore.getState();
    expect(s.behaviorLevels?.[4]).toContain("Ultimate Raspberry");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/behavioral-adaptation/levels"))).toBe(true);
  });
});

describe("cognitiveGraphStore — EVOLUTIONARY CONTINUITY (EVIDENCE → LEVEL)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: STATE.nodes as any, edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      reusePath: null, reuseTicker: [], highlightedIds: [], whyChanged: null, whyChangedLoading: false,
      learningTicker: [], learningOverview: null, learningOverviewLoading: false,
      whyAdaptation: null, whyAdaptationLoading: false,
      behaviorTicker: [], behaviorOverview: null, behaviorOverviewLoading: false,
      whatChanged: null, whatChangedLoading: false,
      behaviorLevels: null, behaviorLevelsLoading: false,
      evolutionTicker: [], evolutionMarkers: [], evolutionOverview: null, evolutionOverviewLoading: false,
      evolutionLevelView: null, evolutionLevelViewLoading: false,
      evolutionLineage: null, evolutionLineageLoading: false,
      whyNotConsolidated: null, whyNotConsolidatedLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("evolution.consolidated records a real LEVEL 4 entry + concept highlight", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "evo1",
        event_type: "evolution.consolidated",
        entity_type: "concept",
        extra: {
          event_id: "evo1",
          concept: "Test Concept",
          level: 4,
          label: "CONSOLIDATED_LEARNING",
          uses: 4, successes: 4, failures: 0, success_rate: 1.0,
          contexts_seen: 3, sessions_seen: 1,
          identity_delta: 0.0, structural_delta: 0.0,
          cause: "knowledge_reuse",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.evolutionTicker).toHaveLength(1);
    expect(s.evolutionTicker[0].event_type).toBe("evolution.consolidated");
    expect(s.evolutionTicker[0].level).toBe(4);
    expect(s.evolutionTicker[0].label).toBe("CONSOLIDATED_LEARNING");
    expect(s.evolutionTicker[0].success_rate).toBe(1.0);
    expect(s.highlightedIds).toContain("concept:abc1");
  });

  it("evolution.evolved is recorded but never synthesized from weaker events", () => {
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "evo0",
        event_type: "evolution.observed",
        entity_type: "concept",
        extra: { event_id: "evo0", concept: "Test Concept", level: 0, label: "NO_CHANGE", uses: 0, successes: 0, failures: 0, cause: "knowledge_reuse" },
      }),
    );
    expect(useCognitiveGraphStore.getState().evolutionTicker[0].level).toBe(0);

    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "evo5",
        event_type: "evolution.evolved",
        entity_type: "concept",
        extra: {
          event_id: "evo5",
          concept: "Test Concept",
          level: 5,
          label: "EVOLUTION",
          uses: 4, successes: 4, failures: 0, success_rate: 1.0,
          contexts_seen: 3, sessions_seen: 2,
          identity_delta: 0.0, structural_delta: 1.0,
          cause: "knowledge_reuse",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    const evolved = s.evolutionTicker.find((e) => e.event_id === "evo5");
    expect(evolved?.level).toBe(5);
    expect(evolved?.label).toBe("EVOLUTION");
    expect(evolved?.structural_delta).toBe(1.0);
  });

  it("deduplicates evolution events by real backend event_id", () => {
    const mk = (id: string): GraphEvent =>
      event({
        id,
        event_type: "evolution.consolidated",
        entity_type: "concept",
        extra: { event_id: "dup1", concept: "Test Concept", level: 4, label: "CONSOLIDATED_LEARNING", uses: 4, successes: 4, failures: 0, cause: "knowledge_reuse" },
      });
    useCognitiveGraphStore.getState().applyEvent(mk("a"));
    useCognitiveGraphStore.getState().applyEvent(mk("b"));
    const s = useCognitiveGraphStore.getState();
    expect(s.evolutionTicker).toHaveLength(1);
  });

  it("fetches the real evolution overview from /evolution/continuity/state", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        levels: { 4: ["Test Concept"], 0: ["Gamma"] },
        metrics: { ER: 1.0, LP: 1.0, BG: 0.5, SC: 1, IC: 1.0, concepts: 2, consolidated: 1, evolved: 0, note: "collected only" },
        ledger_concepts: 2, ledger_events: 6, structural_changes: 1,
        sessions_seen: { "Test Concept": 2 }, reloaded_from_disk: false,
      }),
    );
    await useCognitiveGraphStore.getState().fetchEvolutionOverview();
    const s = useCognitiveGraphStore.getState();
    expect(s.evolutionOverview?.metrics.ER).toBe(1.0);
    expect(s.evolutionOverview?.levels[4]).toContain("Test Concept");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/state"))).toBe(true);
  });

  it("fetches the evidence-backed level view for a concept", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Test Concept",
        evolution: {
          level: {
            concept: "Test Concept",
            level: 2,
            label: "ADAPTATION",
            structural_change: false,
            structural_persisted: false,
            identity_delta: 0.0,
            identity_ok: true,
            why_not: { evolved: "longitudinal evidence incomplete" },
          },
        },
      }),
    );
    await useCognitiveGraphStore.getState().fetchEvolutionLevelView("Test Concept");
    const s = useCognitiveGraphStore.getState();
    expect(s.evolutionLevelView?.level).toBe(2);
    expect(s.evolutionLevelView?.label).toBe("ADAPTATION");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/evidence/Test"))).toBe(true);
  });

  it("fetchWhyNotConsolidated loads the numeric gate evidence (EVOLUTION NOT VERIFIED)", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Test Concept",
        consolidated: false,
        level: 2,
        label: "ADAPTATION",
        verdict: "WHY WAS THIS NOT CONSOLIDATED?",
        gate_evidence: {
          uses: { have: 1, need: 3, ok: false },
          success_rate: { have: 1.0, need: 0.6, ok: true },
          contexts_seen: { have: 1, ok: false },
          sessions_seen: { have: 1, ok: false },
          ok: false,
        },
        required: { uses: 3, success_rate: 0.6, contexts_or_sessions: 2 },
        reason: "WHY WAS THE CHANGE NOT CONSOLIDATED? — uses=1 < 3",
      }),
    );
    await useCognitiveGraphStore.getState().fetchWhyNotConsolidated("Test Concept");
    const s = useCognitiveGraphStore.getState();
    expect(s.whyNotConsolidated?.consolidated).toBe(false);
    expect(s.whyNotConsolidated?.gate_evidence.uses.have).toBe(1);
    expect(s.whyNotConsolidated?.gate_evidence.uses.need).toBe(3);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/why-not-consolidated/Test"))).toBe(true);
  });

  it("adds an EVOLUTION marker ONLY on a real evolution.evolved backend event", () => {
    // a CONSOLIDATED event must NOT produce an EVOLUTION marker
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "e1",
        event_type: "evolution.consolidated",
        entity_type: "concept",
        extra: { event_id: "e1", concept: "Test Concept", level: 4, label: "CONSOLIDATED_LEARNING", uses: 4, successes: 4, failures: 0, cause: "knowledge_reuse" },
      }),
    );
    expect(useCognitiveGraphStore.getState().evolutionMarkers).toHaveLength(0);

    // a REAL evolution.evolved event produces exactly one marker
    useCognitiveGraphStore.getState().applyEvent(
      event({
        id: "e2",
        event_type: "evolution.evolved",
        entity_type: "concept",
        extra: { event_id: "e2", concept: "Test Concept", level: 5, label: "EVOLUTION", uses: 4, successes: 4, failures: 0, contexts_seen: 3, sessions_seen: 2, structural_delta: 1.0, cause: "knowledge_reuse" },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.evolutionMarkers).toHaveLength(1);
    expect(s.evolutionMarkers[0].event_type).toBe("evolution.evolved");
    expect(s.evolutionMarkers[0].level).toBe(5);
  });

  it("level view carries historical_level + active (3-state distinction)", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Test Concept",
        evolution: {
          level: {
            concept: "Test Concept",
            level: 4,
            label: "CONSOLIDATED_LEARNING",
            historical_level: 5,
            active: false,
            structural_change: true,
            structural_persisted: true,
            identity_delta: 0.0,
            identity_ok: true,
            why_not: {},
          },
        },
      }),
    );
    await useCognitiveGraphStore.getState().fetchEvolutionLevelView("Test Concept");
    const s = useCognitiveGraphStore.getState();
    // VERIFIED IN HISTORY: reached 5 but not currently active
    expect(s.evolutionLevelView?.historical_level).toBe(5);
    expect(s.evolutionLevelView?.active).toBe(false);
  });

  it("fetchEvolutionLineage loads the SOURCE→…→EVOLUTION causal chain with restart steps", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Test Concept",
        chain: [
          { step: "SOURCE", detail: "src" },
          { step: "KNOWLEDGE", detail: "Test Concept" },
          { step: "EXPERIENCE", detail: "3 reuse outcome(s)" },
          { step: "REUSE", detail: "uses=3" },
          { step: "ADAPTATION", detail: "retrieval_priority=0.7" },
          { step: "BEHAVIOR", detail: "order_changed=True" },
          { step: "EVIDENCE", detail: "measured=True" },
          { step: "CONSOLIDATION", detail: "sessions=2" },
          { step: "EVOLUTION", detail: "level=5" },
          { step: "RESTART", detail: "sessions_seen=2" },
          { step: "REUSE AFTER RESTART", detail: "behavior_active=True" },
        ],
      }),
    );
    await useCognitiveGraphStore.getState().fetchEvolutionLineage("Test Concept");
    const s = useCognitiveGraphStore.getState();
    const steps = (s.evolutionLineage?.chain || []).map((x) => x.step);
    expect(steps).toContain("SOURCE");
    expect(steps).toContain("EVOLUTION");
    expect(steps).toContain("RESTART");
    expect(steps).toContain("REUSE AFTER RESTART");
  });
});

describe("cognitiveGraphStore — Phase 4 AUTONOMOUS LONGITUDINAL EVOLUTION", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    useCognitiveGraphStore.setState({
      nodes: STATE.nodes as any, edges: [], summary: null, history: [], connected: false,
      live: true, activeTypes: new Set(["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"]),
      loading: false, error: null, lastUpdated: null,
      selectedNodeId: null, lineage: null, lineageLoading: false,
      reusePath: null, reuseTicker: [], highlightedIds: [], whyChanged: null, whyChangedLoading: false,
      learningTicker: [], learningOverview: null, learningOverviewLoading: false,
      whyAdaptation: null, whyAdaptationLoading: false,
      behaviorTicker: [], behaviorOverview: null, behaviorOverviewLoading: false,
      whatChanged: null, whatChangedLoading: false,
      behaviorLevels: null, behaviorLevelsLoading: false,
      evolutionTicker: [], evolutionMarkers: [], evolutionOverview: null, evolutionOverviewLoading: false,
      evolutionLevelView: null, evolutionLevelViewLoading: false,
      evolutionLineage: null, evolutionLineageLoading: false,
      whyNotConsolidated: null, whyNotConsolidatedLoading: false,
      selfCorrectionOverview: null, selfCorrectionOverviewLoading: false,
      selfCorrectionTicker: [], selfCorrectionTimeline: null, selfCorrectionTimelineLoading: false,
      selfCorrectionEvidence: null, selfCorrectionEvidenceLoading: false,
      selfCorrectionMetrics: null, selfCorrectionMetricsLoading: false,
      longitudinalVerdict: null, longitudinalVerdictLoading: false,
      longitudinalChain: null, longitudinalChainLoading: false,
      futureReuse: null, futureReuseLoading: false,
      validation: null, validationLoading: false,
    });
    clearApiCache();
    global.fetch = mockFetch as any;
  });

  it("fetchLongitudinalVerdict loads the honest verdict + real gate numbers", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        verdict: "EVOLUTION NOT VERIFIED",
        all_gates_ok: false,
        negative: false,
        weakened: false,
        contradictions: 0,
        level: 2,
        sessions_seen: 2,
        verified_episode_id: "",
        gates: {
          correction_verified: { ok: true, have: 1, detail: "episode VERIFIED" },
          persisted: { ok: true, sessions_seen: 2, structural_persisted: true },
          future_reuse: { ok: false, have: 0, detail: "no reuse observed in a NEW session" },
          new_outcome: { ok: false, have: 0, detail: "no NEW measured outcome O₂" },
          validation: { ok: false, measurable: false },
          consolidated: { ok: false, level: 2 },
          structural: { ok: false },
          identity_ok: { ok: true, identity_delta: 0.0 },
        },
      }),
    );
    await useCognitiveGraphStore.getState().fetchLongitudinalVerdict("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.longitudinalVerdict?.verdict).toBe("EVOLUTION NOT VERIFIED");
    expect(s.longitudinalVerdict?.all_gates_ok).toBe(false);
    expect(s.longitudinalVerdict?.level).toBe(2);
    expect(s.longitudinalVerdict?.sessions_seen).toBe(2);
    expect(s.longitudinalVerdict?.gates.future_reuse.ok).toBe(false);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/verdict/Ultimate"))).toBe(true);
  });

  it("fetchFutureReuse loads the real post-restart reuse view", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        reused: true,
        measurable: true,
        o1_session: "session-1",
        o2_session: "session-2",
        o2_event_id: "ep2",
        o2_before: 0.6,
        o2_after: 0.63,
        behavior_active: true,
        detail: "automatic reuse after restart with a NEW measured outcome O₂",
      }),
    );
    await useCognitiveGraphStore.getState().fetchFutureReuse("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.futureReuse?.reused).toBe(true);
    expect(s.futureReuse?.measurable).toBe(true);
    expect(s.futureReuse?.o2_session).toBe("session-2");
    expect(s.futureReuse?.behavior_active).toBe(true);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/future-reuse/Ultimate"))).toBe(true);
  });

  it("fetchValidation loads the real O₁ vs O₂ validation comparison", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        validated: true,
        measurable: true,
        o1: 0.5,
        o2: 0.63,
        delta_o2_minus_o1: 0.13,
        tolerance: 0.05,
        reason: "O₂ ≥ O₁ − tolerance: the correction outcome was confirmed after restart",
      }),
    );
    await useCognitiveGraphStore.getState().fetchValidation("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.validation?.validated).toBe(true);
    expect(s.validation?.delta_o2_minus_o1).toBe(0.13);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/validation/Ultimate"))).toBe(true);
  });

  it("fetchSelfCorrectionEvidence loads the raw evidence of a verified episode", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        episode: { episode_id: "ep1" },
        evidence: { outcome_before: 0.3, outcome_after: 0.5, learning_signal: 0.2 },
      }),
    );
    await useCognitiveGraphStore.getState().fetchSelfCorrectionEvidence("ep1");
    const s = useCognitiveGraphStore.getState();
    expect(s.selfCorrectionEvidence?.episode.episode_id).toBe("ep1");
    expect(s.selfCorrectionEvidence?.evidence.outcome_after).toBe(0.5);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/self-correction/evidence/ep1"))).toBe(true);
  });

  it("fetchLongitudinalChain loads the real temporal chain with session/episode provenance", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        verdict: "EVOLUTION NOT VERIFIED",
        steps: [
          { step: "CORRECTION VERIFIED", episode: "ep1", detail: "verified in session 1" },
          { step: "RESTART", session: "session-2", detail: "evolution layer reloaded" },
          { step: "VERDICT", detail: "EVOLUTION NOT VERIFIED" },
        ],
        gates: {},
      }),
    );
    await useCognitiveGraphStore.getState().fetchLongitudinalChain("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    const steps = (s.longitudinalChain?.steps || []).map((x) => x.step);
    expect(steps).toContain("CORRECTION VERIFIED");
    expect(steps).toContain("RESTART");
    expect(s.longitudinalChain?.verdict).toBe("EVOLUTION NOT VERIFIED");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/evolution/continuity/longitudinal/Ultimate"))).toBe(true);
  });
});

describe("cognitiveGraphStore — AUTONOMOUS COGNITIVE CONTINUITY (I-FE-CC)", () => {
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

  function cEvent(partial: Partial<GraphEvent>): GraphEvent {
    return {
      id: "cc1",
      event_type: "continuity.observed",
      timestamp: 1700000100,
      source_id: "src_a",
      entity_id: "",
      entity_type: "",
      previous_state: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      new_state: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      confidence: null,
      provenance: [],
      extra: {},
      ...partial,
    };
  }

  beforeEach(() => {
    jest.clearAllMocks();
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
  });

  it("I-FE-CC-1 initial continuity state is empty and honest", () => {
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityOverview).toBeNull();
    expect(s.continuityTicker).toHaveLength(0);
    expect(s.continuityMarkers).toHaveLength(0);
    expect(s.continuityVerdict).toBeNull();
    expect(s.continuityMetrics).toBeNull();
  });

  it("I-FE-CC-2 continuity.observed event feeds the ticker and highlights the concept", () => {
    useCognitiveGraphStore.getState().applyEvent(
      cEvent({
        id: "cc_obs",
        event_type: "continuity.observed",
        extra: {
          event_id: "cc_obs",
          event_type: "continuity.observed",
          concept: "Ultimate Raspberry",
          concept_label: "Ultimate Raspberry",
          verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
          missing_gates: ["self_correction", "persistence", "autonomous_reuse"],
          learning_delta: null,
          behavior_change: false,
          improvements_after: [],
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityTicker).toHaveLength(1);
    expect(s.continuityTicker[0].event_id).toBe("cc_obs");
    expect(s.continuityTicker[0].concept).toBe("Ultimate Raspberry");
    expect(s.continuityTicker[0].verdict).toBe("AUTONOMOUS CONTINUITY NOT VERIFIED");
    expect(s.continuityTicker[0].missing_gates).toEqual([
      "self_correction",
      "persistence",
      "autonomous_reuse",
    ]);
    expect(s.highlightedIds).toContain("concept:ur1");
  });

  it("I-FE-CC-3 continuity.observed never creates a CONTINUITY marker", () => {
    useCognitiveGraphStore.getState().applyEvent(
      cEvent({
        id: "cc_nm",
        event_type: "continuity.observed",
        extra: {
          event_id: "cc_nm",
          event_type: "continuity.observed",
          concept: "Ultimate Raspberry",
          verdict: "PARTIAL",
          missing_gates: ["improved_outcome", "repeated_outcome"],
        },
      }),
    );
    // PARTIAL / observed is NOT continuity — no marker
    expect(useCognitiveGraphStore.getState().continuityMarkers).toHaveLength(0);
  });

  it("I-FE-CC-4 marker appears ONLY on a real continuity.verified event", () => {
    useCognitiveGraphStore.getState().applyEvent(
      cEvent({
        id: "cc_ok",
        event_type: "continuity.verified",
        extra: {
          event_id: "cc_ok",
          event_type: "continuity.verified",
          concept: "Ultimate Raspberry",
          concept_label: "Ultimate Raspberry",
          verdict: "AUTONOMOUS CONTINUITY VERIFIED",
          missing_gates: [],
          learning_delta: 0.12,
          behavior_change: true,
          improvements_after: [0.91, 0.93],
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityMarkers).toHaveLength(1);
    expect(s.continuityMarkers[0].event_type).toBe("continuity.verified");
    expect(s.continuityMarkers[0].verdict).toBe("AUTONOMOUS CONTINUITY VERIFIED");
    expect(s.continuityMarkers[0].improvements_after).toEqual([0.91, 0.93]);
    expect(s.highlightedIds).toContain("concept:ur1");
  });

  it("I-FE-CC-5 duplicate event_id does not duplicate the ticker", () => {
    const ev = cEvent({
      id: "cc_dup",
      event_type: "continuity.not_verified",
      extra: {
        event_id: "cc_dup",
        event_type: "continuity.not_verified",
        concept: "Ultimate Raspberry",
        verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      },
    });
    useCognitiveGraphStore.getState().applyEvent(ev);
    useCognitiveGraphStore.getState().applyEvent(ev);
    expect(useCognitiveGraphStore.getState().continuityTicker).toHaveLength(1);
  });

  it("I-FE-CC-6 null values stay null (NOT MEASURABLE, never 0)", () => {
    useCognitiveGraphStore.getState().applyEvent(
      cEvent({
        id: "cc_null",
        event_type: "continuity.observed",
        extra: {
          event_id: "cc_null",
          event_type: "continuity.observed",
          concept: "Ultimate Raspberry",
          verdict: "AUTONOMOUS CONTINUITY NOT VERIFIED",
          learning_delta: null,
          outcome_before: null,
          outcome_after: null,
          improvements_after: [],
        },
      }),
    );
    const e = useCognitiveGraphStore.getState().continuityTicker[0];
    expect(e.learning_delta).toBeNull();
    expect(e.outcome_before).toBeNull();
    expect(e.outcome_after).toBeNull();
    expect(e.improvements_after).toEqual([]);
  });

  it("I-FE-CC-7 verified continuity does NOT fabricate EVOLUTION or SELF-CORRECTION markers", () => {
    useCognitiveGraphStore.getState().applyEvent(
      cEvent({
        id: "cc_iso",
        event_type: "continuity.verified",
        extra: {
          event_id: "cc_iso",
          event_type: "continuity.verified",
          concept: "Ultimate Raspberry",
          verdict: "AUTONOMOUS CONTINUITY VERIFIED",
        },
      }),
    );
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityMarkers).toHaveLength(1);
    // a stronger claim is not a licence to claim weaker/other ones
    expect(s.evolutionMarkers).toHaveLength(0);
    expect(s.selfCorrectionMarkers).toHaveLength(0);
  });

  it("I-FE-CC-8 fetchContinuityOverview hits /cognitive-continuity/state", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concepts: ["Ultimate Raspberry"],
        total_observations: 3,
        verified: 0,
        partial: 1,
        not_verified: 1,
        verdicts: [
          { concept: "Ultimate Raspberry", verdict: "PARTIAL", missing_gates: ["improved_outcome"], sc_status: "SELF-CORRECTION VERIFIED" },
        ],
        reloaded_from_disk: true,
        saved_at: 1700000100,
      }),
    );
    await useCognitiveGraphStore.getState().fetchContinuityOverview();
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityOverview?.concepts).toContain("Ultimate Raspberry");
    expect(s.continuityOverview?.partial).toBe(1);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/cognitive-continuity/state"))).toBe(true);
  });

  it("I-FE-CC-9 fetchContinuityWhy loads gate-by-gate HAVE/NEED/GAP", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        verdict: "PARTIAL",
        all_gates_ok: false,
        missing_gates: ["improved_outcome", "repeated_outcome"],
        reason: "self-correction verified but the chain is incomplete",
        gates: {
          experience: { have: 4, need: 2, ok: true },
          learning: { have: true, need: true, ok: true },
          behavior_change: { have: true, need: true, ok: true },
          self_correction: { have: 1, need: 1, ok: true },
          persistence: { have: 1, need: 1, ok: true },
          restart_survival: { have: 2, need: 2, ok: true },
          autonomous_reuse: { have: 1, need: 1, ok: true },
          improved_outcome: { have: 0, need: 1, ok: false },
          repeated_outcome: { have: 0, need: 2, ok: false },
        },
        sc_status: "SELF-CORRECTION VERIFIED",
        sc_verified: true,
      }),
    );
    await useCognitiveGraphStore.getState().fetchContinuityWhy("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityWhy?.verdict).toBe("PARTIAL");
    expect(s.continuityWhy?.gates.experience?.ok).toBe(true);
    expect(s.continuityWhy?.missing_gates).toEqual(["improved_outcome", "repeated_outcome"]);
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/cognitive-continuity/why/Ultimate"))).toBe(true);
  });

  it("I-FE-CC-10 fetchContinuityTimeline loads the real SOURCE → … → CONTINUITY history", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        steps: [
          { step: "SOURCE → KNOWLEDGE", detail: "concept in KG: True", ok: true },
          { step: "EXPERIENCE", detail: "measured outcomes: 4", ok: true },
          { step: "LEARNING", detail: "Δ 0.12", ok: true },
          { step: "VERIFIED SELF-CORRECTION", detail: "SELF-CORRECTION VERIFIED", ok: true },
          { step: "PERSISTENCE", detail: "6/6 data files", ok: true },
          { step: "REUSE AFTER RESTART", detail: "sessions_seen=2", ok: true },
          { step: "AUTONOMOUS CONTINUITY", detail: "AUTONOMOUS CONTINUITY VERIFIED", ok: true },
        ],
        verdict: "AUTONOMOUS CONTINUITY VERIFIED",
        missing_gates: [],
        correction_episode_id: "corr_ur",
        sc_status: "SELF-CORRECTION VERIFIED",
      }),
    );
    await useCognitiveGraphStore.getState().fetchContinuityTimeline("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    const steps = (s.continuityTimeline?.steps || []).map((x) => x.step);
    expect(steps).toContain("SOURCE → KNOWLEDGE");
    expect(steps).toContain("VERIFIED SELF-CORRECTION");
    expect(steps).toContain("AUTONOMOUS CONTINUITY");
    expect(s.continuityTimeline?.verdict).toBe("AUTONOMOUS CONTINUITY VERIFIED");
    expect(s.continuityTimeline?.correction_episode_id).toBe("corr_ur");
  });

  it("I-FE-CC-11 fetchContinuityOutcomes preserves NOT MEASURABLE when unmeasurable", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concept: "Ultimate Raspberry",
        measured: 0,
        outcomes: [],
        strategy_a_outcome: null,
        strategy_b_outcome: null,
        counterfactual: "NOT MEASURABLE",
      }),
    );
    await useCognitiveGraphStore.getState().fetchContinuityOutcomes("Ultimate Raspberry");
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityOutcomes?.strategy_a_outcome).toBeNull();
    expect(s.continuityOutcomes?.strategy_b_outcome).toBeNull();
    expect(s.continuityOutcomes?.counterfactual).toBe("NOT MEASURABLE");
    expect(s.continuityOutcomes?.measured).toBe(0);
  });

  it("I-FE-CC-12 fetchContinuityMetrics keeps None values (NOT MEASURABLE)", async () => {
    mockFetch.mockResolvedValue(
      mockResponse({
        concepts: 0,
        EC: { name: "EC", label: "Evidence Continuity", value: null, source: "x", calculation: "y", evidence: "z", reason: "no concept observed" },
        PS: { name: "PS", label: "Persistence Survival", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
        AR: { name: "AR", label: "Autonomous Reuse", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
        OI: { name: "OI", label: "Outcome Improvement", value: null, source: "x", calculation: "y", evidence: "z", reason: "no post-change improvement" },
        RS: { name: "RS", label: "Repeated Stability", value: null, source: "x", calculation: "y", evidence: "z", reason: "no verified corrections" },
        CC: { name: "CC", label: "Cognitive Continuity", value: null, source: "x", calculation: "y", evidence: "z", reason: "no concept observed" },
        note: "All continuity metrics derive from real recorded observations; unmeasurable = None, never 0.",
      }),
    );
    await useCognitiveGraphStore.getState().fetchContinuityMetrics();
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityMetrics?.CC?.value).toBeNull();
    expect(s.continuityMetrics?.note).toContain("never 0");
  });

  it("I-FE-CC-13 SSE projection resolves concept from the real payload (no entity_id)", () => {
    const projected: GraphEvent = {
      id: "cc_sse",
      event_type: "continuity.verified",
      timestamp: 1700000105,
      source_id: "src_a",
      entity_id: "",
      entity_type: "",
      previous_state: "AUTONOMOUS CONTINUITY NOT VERIFIED",
      new_state: "AUTONOMOUS CONTINUITY VERIFIED",
      confidence: null,
      provenance: null,
      extra: {
        event_id: "cc_sse",
        event_type: "continuity.verified",
        concept: "Ultimate Raspberry",
        concept_label: "Ultimate Raspberry",
        verdict: "AUTONOMOUS CONTINUITY VERIFIED",
        missing_gates: [],
        learning_delta: 0.12,
        behavior_change: true,
        improvements_after: [0.91, 0.93],
      },
    };
    useCognitiveGraphStore.getState().applyEvent(projected);
    const s = useCognitiveGraphStore.getState();
    expect(s.continuityTicker).toHaveLength(1);
    expect(s.continuityTicker[0].concept).toBe("Ultimate Raspberry");
    expect(s.continuityMarkers).toHaveLength(1);
    expect(s.history.some((h) => h.id === "cc_sse")).toBe(true);
  });

  it("I-FE-CC-14 fetchState with a source uses the correct /api/v1 path", async () => {
    mockFetch.mockResolvedValue(mockResponse(STATE));
    await useCognitiveGraphStore.getState().fetchState("src_a");
    const urls = mockFetch.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/api/v1/cognitive-graph/state/src_a"))).toBe(true);
  });
});
