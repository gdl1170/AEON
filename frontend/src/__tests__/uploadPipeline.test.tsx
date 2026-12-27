import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import FileUploader from "../../components/FileUploader";
import { LanguageProvider } from "../../contexts/LanguageContext";
import {
  addFileResponse,
  applyRegistryDelta,
  emptyTotals,
  relationsLearned,
  stageStatuses,
  uploadOutcome,
} from "../../lib/uploadStages";

jest.mock("../../components/FilePipelineAnimation3D", () => ({
  __esModule: true,
  default: ({ totals, phase }: { totals: unknown; phase: string }) => (
    <pre data-testid="pipeline-props">{JSON.stringify({ totals, phase })}</pre>
  ),
}));

const SEMANTIC = {
  extracted_relations: 3, extracted_concepts: 2, extracted_entities: 1,
  candidates_submitted: 3, candidates_duplicated: 1, candidates_validated: 2,
};
const OK_FILE = {
  status: "ok", chunks: 4, char_count: 120, semantic: SEMANTIC,
  knowledge_pipeline: { candidates_submitted: 1, candidates_validated: 1, candidates_duplicated: 3, concepts_extracted: 9 },
};
const REGISTRY_BEFORE = { candidati_rifiutati: 5, candidati_conflitti: 1, nodi_kg: 10, archi_kg: 20, archi_consolidati: 7 };

describe("addFileResponse", () => {
  it("adds both channels and does not double count re-seen duplicates", () => {
    const totals = addFileResponse(emptyTotals(), OK_FILE);
    expect(totals).toMatchObject({ files: 1, chunks: 4, chars: 120, submitted: 4, validated: 3, deduplicated: 1, extractedConcepts: 2 });
    expect(totals.rejected).toBeNull();
  });

  it("falls back to the pipeline when the semantic report is empty", () => {
    const totals = addFileResponse(emptyTotals(), { ...OK_FILE, semantic: {} });
    expect(totals).toMatchObject({ submitted: 1, validated: 1, deduplicated: 3, extractedConcepts: 9 });
  });

  it("counts a duplicate without calling it a processed file", () => {
    expect(addFileResponse(emptyTotals(), { status: "duplicate" })).toMatchObject({ files: 0, duplicates: 1 });
  });
});

describe("applyRegistryDelta", () => {
  it("measures the change", () => {
    const after = { candidati_rifiutati: 7, candidati_conflitti: 1, nodi_kg: 12, archi_kg: 23, archi_consolidati: 9 };
    expect(applyRegistryDelta(emptyTotals(), REGISTRY_BEFORE, after)).toMatchObject({
      rejected: 2, conflicting: 0, kgNodes: 2, kgEdges: 3, consolidatedRelations: 2,
    });
  });

  it("stays unmeasured when a reading is missing", () => {
    expect(applyRegistryDelta(emptyTotals(), null, REGISTRY_BEFORE).rejected).toBeNull();
  });
});

describe("stages and outcome", () => {
  it("while in flight only the source is active", () => {
    const statuses = stageStatuses(emptyTotals(), "uploading");
    expect(statuses.fonte).toBe("active");
    for (const id of ["estrazione", "candidato", "validazione", "kae", "grafo"] as const) {
      expect(statuses[id]).toBe("pending");
    }
  });

  it("zero relations is not learned and marks the later stages empty", () => {
    const totals = addFileResponse(emptyTotals(), { status: "ok", chunks: 1, char_count: 9, semantic: {}, knowledge_pipeline: {} });
    const measured = applyRegistryDelta(totals, REGISTRY_BEFORE, REGISTRY_BEFORE);
    expect(uploadOutcome(measured)).toBe("no_relations");
    const statuses = stageStatuses(measured, "finished");
    expect(statuses.fonte).toBe("done");
    expect(statuses.validazione).toBe("empty");
    expect(statuses.kae).toBe("empty");
    expect(statuses.grafo).toBe("empty");
  });

  it("the measured edge count outranks the validated count", () => {
    const totals = { ...addFileResponse(emptyTotals(), OK_FILE), consolidatedRelations: 0 };
    expect(relationsLearned(totals)).toBe(0);
    expect(uploadOutcome(totals)).toBe("no_relations");
  });

  it("nothing processed is a failure", () => {
    expect(uploadOutcome({ ...emptyTotals(), failed: 1 })).toBe("failed");
    expect(stageStatuses({ ...emptyTotals(), failed: 1 }, "finished").fonte).toBe("failed");
  });
});

describe("FileUploader", () => {
  const mockFetch = jest.fn();
  const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));

  function route(answer: Record<string, unknown> | number, after = REGISTRY_BEFORE) {
    let registryCalls = 0;
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/files/upload")) {
        return typeof answer === "number" ? json({ detail: "refused" }, answer) : json(answer);
      }
      if (url.includes("what-i-learned")) {
        registryCalls += 1;
        return json(registryCalls === 1 ? REGISTRY_BEFORE : after);
      }
      if (url.endsWith("/api/v1/files")) return json({ files: [] });
      return json({});
    });
  }

  async function upload() {
    render(<LanguageProvider><FileUploader /></LanguageProvider>);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    await act(async () => {
      fireEvent.change(input, { target: { files: [new File(["hello"], "note.txt")] } });
    });
    // the whole suite runs in parallel: a 1 s default wait flaked under load
    await waitFor(() => expect(screen.getByTestId("pipeline-props").textContent).toContain('"phase":"finished"'), { timeout: 5000 });
    return JSON.parse(screen.getByTestId("pipeline-props").textContent || "{}").totals;
  }

  beforeEach(() => {
    mockFetch.mockReset();
    global.fetch = mockFetch as unknown as typeof fetch;
    sessionStorage.clear();
    localStorage.clear();
  });
  afterEach(cleanup);

  it("warns when a file taught nothing", async () => {
    route({ status: "ok", chunks: 1, char_count: 5, semantic: { candidates_submitted: 0 }, knowledge_pipeline: {} });
    const totals = await upload();
    expect(totals.consolidatedRelations).toBe(0);
    expect(screen.getByText(/0 nuove relazioni apprese/)).toBeTruthy();
    expect(screen.queryByText(/^Apprese/)).toBeNull();
  });

  it("reports what was learned from the real response", async () => {
    route(OK_FILE, { ...REGISTRY_BEFORE, candidati_rifiutati: 6, archi_consolidati: 9 });
    const totals = await upload();
    expect(totals).toMatchObject({ submitted: 4, validated: 3, rejected: 1, consolidatedRelations: 2 });
    expect(screen.getByText("Apprese 2 nuove relazioni.")).toBeTruthy();
  });

  it("reads the graph twice even within the same millisecond", async () => {
    const now = jest.spyOn(Date, "now").mockReturnValue(1_800_000_000_000);
    route(OK_FILE, { ...REGISTRY_BEFORE, archi_consolidati: 9 });
    try {
      expect((await upload()).consolidatedRelations).toBe(2);
    } finally {
      now.mockRestore();
    }
  });

  it("shows a refused upload as a failure", async () => {
    route(403);
    const totals = await upload();
    expect(totals.failed).toBe(1);
    expect(screen.getByText(/Caricamento non riuscito.*refused/)).toBeTruthy();
  });

  it("uploads through the route that reports the semantic channel", async () => {
    route(OK_FILE);
    await upload();
    const urls = mockFetch.mock.calls.map((call) => String(call[0]));
    expect(urls.some((url) => url.includes("/api/v1/files/upload"))).toBe(true);
    expect(urls.some((url) => url.includes("upload-batch"))).toBe(false);
  });
});
