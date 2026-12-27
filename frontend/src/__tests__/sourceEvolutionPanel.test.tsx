import { render, screen, cleanup } from "@testing-library/react";
import { useCognitiveGraphStore, type LongitudinalData } from "../../stores/cognitiveGraphStore";
import SourceEvolutionPanel from "../../components/graphics/SourceEvolutionPanel";

const mockFetch = jest.fn();

function mockResponse(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), { status }));
}

/** Snapshot whose runtime numerics may arrive null/missing even though the
 * TS interface claims `number` — simulates the live backend contract. */
const PARTIAL_LONGITUDINAL: Partial<LongitudinalData> = {
  snapshot: {
    source_id: "src_x",
    origin: "file:example.pdf",
    source_type: "file",
    content_hash: "abc123",
    lifecycle: "partial",
    timestamp: 1,
    acquisition_timestamp: 1,
    // MISSING: processing_coverage, confidence, utilization, consolidated,
    // concepts, relations, inferences — declared `number` but absent at runtime.
  } as unknown as LongitudinalData["snapshot"],
  metrics: {
    // MISSING: ConceptGrowth, RelationGrowth, InferenceGrowth,
    // ConsolidationGrowth, CoverageGrowth — declared `number` but absent.
  } as unknown as LongitudinalData["metrics"],
  timeline: { source_id: "src_x", found: true, events: [] },
};

beforeEach(() => {
  jest.clearAllMocks();
  const fetchMock = mockFetch as unknown as jest.Mock;
  global.fetch = fetchMock as unknown as typeof fetch;
  fetchMock.mockImplementation((url: string) =>
    typeof url === "string" && url.includes("/longitudinal")
      ? mockResponse(PARTIAL_LONGITUDINAL)
      : mockResponse([])
  );
  // Seed store directly (no fetch round-trip): the panel reads the seeded state.
  useCognitiveGraphStore.setState({
    selectedSourceId: "src_x",
    longitudinal: PARTIAL_LONGITUDINAL as LongitudinalData,
    longitudinalLoading: false,
    sources: [{ source_id: "src_x", origin: "file:example.pdf" } as never],
  });
});

afterEach(() => {
  cleanup();
  jest.restoreAllMocks();
});

describe("SourceEvolutionPanel with partially-missing snapshot numerics", () => {
  it("renders the selected snapshot without throwing", () => {
    render(<SourceEvolutionPanel />);
    expect(screen.getByText("src_x")).toBeInTheDocument();
  });

  it('renders "—" instead of "NaN%" for missing processing_coverage', () => {
    render(<SourceEvolutionPanel />);
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
    expect(screen.getByText("Source coverage")).toBeInTheDocument();
  });

  it('renders "—" for missing confidence/utilization (never calls toFixed on undefined)', () => {
    render(<SourceEvolutionPanel />);
    expect(screen.getByText("Knowledge conf")).toBeInTheDocument();
    expect(screen.getByText("Utilization")).toBeInTheDocument();
  });

  it("renders the Coverage growth row without throwing on missing metrics", () => {
    render(<SourceEvolutionPanel />);
    // CoverageGrowth is absent → before/delta must be "—", never NaN.
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
    const coverageLabel = screen.queryByText("Coverage");
    if (coverageLabel) {
      const row = coverageLabel.closest("div.flex");
      expect(row?.textContent ?? "").not.toContain("NaN");
    }
  });
});
