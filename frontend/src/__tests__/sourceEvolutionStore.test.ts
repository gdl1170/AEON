import { useSourceEvolutionStore } from "../../stores/sourceEvolutionStore";
import { buildAssimilationTimeline } from "../../lib/sourceEvolutionVisuals";
import { clearApiCache } from "../../lib/api";

const mockFetch = jest.fn();

function mockResponse(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), { status }));
}

const OVERVIEW = {
  coverage_report: {
    source_id: "*", origin: "", lifecycle: "partially_processed",
    total_segments: 100, processed_segments: 10, unprocessed_segments: 90,
    pending_segments: 0, rejected_segments: 0, conflicting_segments: 0,
    validated_segments: 10, consolidated_segments: 0, obsolete_segments: 0,
    coverage_ratio: 0.1, knowledge_coverage: 0.1, semantic_coverage: 0.3,
    knowledge_yield: 100, recovery_rate: 1.0, unprocessed_backlog: 90,
    reprocessing_rate: 0.0,
  },
  metrics: {
    sources_count: 1, units_total: 100, source_coverage: 0.1,
    semantic_coverage: 0.3, knowledge_coverage: 0.1, revisit_rate: 0.0,
    revisit_yield: 0.0, knowledge_refinement_rate: 0.0, source_utilization: 1.0,
    unresolved_source_mass: 90, knowledge_yield: 100, recovery_rate: 1.0,
    reprocessing_rate: 0.0, unprocessed_backlog: 90, reprocess_count: 0,
    coverage_ratio: 0.1, lifecycle_distribution: { partially_processed: 1 },
  },
  cei_contribution: { knowledge_acquisition_quality: 1.0, knowledge_recovery: 1.0, learning_efficiency: 0.0 },
};

const SOURCES = [{
  source_id: "src_test123", origin: "atlante.pdf", source_type: "file",
  lifecycle: "partially_processed", status: "partially_processed",
  processing_coverage: 0.1, semantic_coverage: 0.3, knowledge_coverage: 0.1,
  processed_units: 10, unresolved_units: 90, total_units: 100,
  utility: 0.37, novelty: 0.9, uncertainty: 0.0, reprocess_count: 0,
}];

const SEGMENTS = [{
  segment_id: "seg_0", index: 0, position: 0,
  text: "La Norvegia è una nazione nordica.", state: "validated",
  processed: true, content_hash: "abc123", relevance: 1.0, confidence: 0.9,
  knowledge_extracted: 1, candidates: [],
}];

const LEDGER = [{
  transition_id: "t1", event_type: "SOURCE_LIFECYCLE_CHANGED",
  previous_version: "segmented", resulting_version: "partially_processed",
  timestamp: 1700000000, action: "source_evolution",
}];

beforeEach(() => {
  jest.clearAllMocks();
  useSourceEvolutionStore.setState({
    overview: null, sources: [], segments: {}, ledger: [], liveEvents: [],
    selectedSource: null, selectedSegment: null, loading: false, error: null,
  });
  clearApiCache();
  global.fetch = mockFetch as any;
});

describe("sourceEvolutionStore — real backend data only", () => {
  it("loads overview, sources and ledger", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/source-evolution/overview")) return mockResponse(OVERVIEW);
      if (url.includes("/source-evolution/sources")) return mockResponse(SOURCES);
      if (url.includes("/source-evolution/ledger")) return mockResponse(LEDGER);
      return mockResponse({});
    });

    await useSourceEvolutionStore.getState().refreshAll();

    const s = useSourceEvolutionStore.getState();
    expect(s.overview?.coverage_report.coverage_ratio).toBe(0.1);
    expect(s.sources).toHaveLength(1);
    expect(s.sources[0].origin).toBe("atlante.pdf");
    expect(s.ledger[0].event_type).toBe("SOURCE_LIFECYCLE_CHANGED");
    expect(s.loading).toBe(false);
  });

  it("loads segments for the selected source", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/source-evolution/sources/src_test123/segments")) return mockResponse(SEGMENTS);
      return mockResponse({});
    });

    await useSourceEvolutionStore.getState().fetchSegments("src_test123");
    const segs = useSourceEvolutionStore.getState().segments["src_test123"];
    expect(segs).toHaveLength(1);
    expect(segs[0].segment_id).toBe("seg_0");
    expect(segs[0].state).toBe("validated");
    expect(segs[0].content_hash).toBe("abc123");
  });

  it("reprocesses a segment through the API and refreshes", async () => {
    mockFetch.mockImplementation((url: string, init?: RequestInit) => {
      if (init?.method === "POST" && url.includes("/segments/src_test123/seg_0/reprocess")) {
        return mockResponse({ source_id: "src_test123", reprocessed: 1 });
      }
      if (url.includes("/source-evolution/overview")) return mockResponse(OVERVIEW);
      if (url.includes("/source-evolution/sources")) return mockResponse(SOURCES);
      if (url.includes("/source-evolution/ledger")) return mockResponse(LEDGER);
      return mockResponse({});
    });

    await useSourceEvolutionStore.getState().reprocessSegment("src_test123", "seg_0");
    const posts = mockFetch.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts.length).toBeGreaterThanOrEqual(1);
    expect(String(posts[0][0])).toContain("/reprocess");
  });

  it("evaluateTriggers POSTs and refreshs", async () => {
    mockFetch.mockImplementation((url: string, init?: RequestInit) => {
      if (init?.method === "POST" && url.includes("/source-evolution/evaluate")) {
        return mockResponse({ triggers_fired: [], plan: [] });
      }
      if (url.includes("/source-evolution/overview")) return mockResponse(OVERVIEW);
      if (url.includes("/source-evolution/sources")) return mockResponse(SOURCES);
      if (url.includes("/source-evolution/ledger")) return mockResponse(LEDGER);
      return mockResponse({});
    });

    await useSourceEvolutionStore.getState().evaluateTriggers({ demand: 0.8 });
    const posts = mockFetch.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts.some(([u]) => String(u).includes("/evaluate"))).toBe(true);
  });

  it("refreshAll refetches segments for the selected source even when cached", async () => {
    let segCalls = 0;
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/source-evolution/sources/src_test123/segments")) {
        segCalls += 1;
        return mockResponse(SEGMENTS);
      }
      if (url.includes("/source-evolution/overview")) return mockResponse(OVERVIEW);
      if (url.includes("/source-evolution/sources")) return mockResponse(SOURCES);
      if (url.includes("/source-evolution/ledger")) return mockResponse(LEDGER);
      return mockResponse({});
    });

    useSourceEvolutionStore.setState({
      selectedSource: "src_test123",
      segments: { src_test123: SEGMENTS },
    });

    await useSourceEvolutionStore.getState().refreshAll();
    await useSourceEvolutionStore.getState().refreshAll();

    expect(segCalls).toBeGreaterThanOrEqual(2);
    expect(useSourceEvolutionStore.getState().segments["src_test123"]).toHaveLength(1);
  });
});

describe("buildAssimilationTimeline — real ledger + segment data only", () => {
  it("matches ledger events via provenance_refs source_id (uppercase SOURCE_* event_types)", () => {
    const buckets = buildAssimilationTimeline("src_x", [
      {
        timestamp: 1000,
        provenance_refs: [{ source_id: "src_x", origin: "a.pdf" }],
      },
      {
        timestamp: 1000,
        provenance_refs: [{ source_id: "src_other" }],
      },
      {
        timestamp: 2000,
        provenance_refs: [{ source_id: "src_x" }],
      },
    ], [
      { first_processed_at: 1000 },
      { first_processed_at: 2000 },
    ]);

    expect(buckets).toHaveLength(10);
    expect(buckets.reduce((acc, b) => acc + b.events, 0)).toBe(4);
  });

  it("returns real cumulative coverage, not a fabricated ramp", () => {
    const buckets = buildAssimilationTimeline("src_x", [
      { timestamp: 1000, provenance_refs: [{ source_id: "src_x" }] },
      { timestamp: 2000, provenance_refs: [{ source_id: "src_x" }] },
    ], [
      { first_processed_at: 1000 },
      { first_processed_at: 2000 },
    ]);

    const last = buckets[buckets.length - 1];
    expect(last.coverage).toBe(100);
    expect(buckets[0].coverage).toBeGreaterThanOrEqual(0);
    for (let i = 1; i < buckets.length; i++) {
      expect(buckets[i].coverage).toBeGreaterThanOrEqual(buckets[i - 1].coverage);
    }
  });

  it("returns empty when no events reference the source", () => {
    expect(buildAssimilationTimeline("src_x", [
      { timestamp: 1000, provenance_refs: [{ source_id: "other" }] },
    ], [])).toEqual([]);
  });
});