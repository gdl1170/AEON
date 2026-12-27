import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import QualityDashboard from "../../components/QualityDashboard";

const STATES = Object.fromEntries(["OBSERVED", "ACQUIRED", "CONSOLIDATED", "DISPUTED"].map((s) => [s, `spiegazione ${s}`]));
const metric = (id: string, name: string, numerator: number | null, denominator: number | null) => ({
  id, name, numerator, denominator, percent: null, unit: "concetti", rule: `regola ${id}`, excluded: "nessuna", limits: "",
  period: "stato attuale", kind_label: "misura automatica",
});
const ANOMALY = {
  id: "an1", category: "incomplete_relation", name: "incompleta", severity: "MEDIUM", item: "e1", text: "rete usa parte di",
  reason: "«parte di» si interrompe a metà", evidence: "La rete usa parte di quel cavo.", source: "file:libro.pdf", module: "relation checks",
  status: "to_review", proposal: { text: "rete usa parte di quel cavo" },
};
const OVERVIEW = {
  taken_at: 1_798_000_000, gate_enabled: true, ledger_error: null,
  general: { concepts: 3452, relations: 2081, active_relations: 2079, documents: 16, copied_documents: 1 },
  concepts: { total: 3452, by_state: { OBSERVED: 3443, CONSOLIDATED: 9 }, own_evidence: 479, relation_evidence_only: 2796, no_evidence: 177,
    by_type: { OTHER: 2281, SOFTWARE: 176 }, by_certainty: { provisional: 1036 }, by_admission: { file: 3423 } },
  relations: { total: 2081, active: 2079, checked: 1928, valid: 549, by_state: { ACQUIRED: 539, DISPUTED: 819 }, by_verdict: { valid: 549 },
    evidence: { exact: 351, generated: 145 }, checks: { subject: { passed: 1331, failed: 597 } }, by_source: { file: 2073 }, by_predicate: {} },
  conflicts: { open: 0, by_state: {}, by_kind: {} },
  observations: { by_class: { INDEPENDENT_SOURCE_CORROBORATION: 3 }, candidates_met_again: 145, without_a_recorded_source: 1048, copied_documents: [], rule: "solo un altro documento conferma" },
  metrics: [metric("E", "Relazioni che reggono", 549, 1928), metric("F", "Mai misurata", 0, 0)],
  abilities: [
    { id: "inference", name: "Capacità inferenziale", measured: true, right: 14, total: 16, percent: 87.5, range: [64, 96.5], kind_label: "misura automatica", how: "sillogismi", limits: "", measured_on: "2026-12-25" },
    { id: "recall", name: "Recupero", measured: false, right: null, total: null, percent: null, range: null, kind_label: "non misurato", how: "", limits: "", measured_on: null },
  ],
  components: [{ name: "EvolutionaryMemory", holds: "705 passaggi letti", counts_as_knowledge: "no: è memoria" }],
  review: { open: 2430, by_severity: { MEDIUM: 1031 }, by_category: [{ category: "incomplete_relation", name: "incompleta", severity: "MEDIUM", count: 376 }] },
  trend: [], states: STATES, types: { OTHER: "altro", SOFTWARE: "software" },
};

describe("QualityDashboard", () => {
  const mockFetch = jest.fn();
  const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));
  const answer = (url: string) => url.includes("/overview") ? json(OVERVIEW)
    : url.includes("/anomalies") ? json({ total: 25, items: [ANOMALY] })
    : url.includes("/conflicts") ? json({ total: 0, items: [] }) : json({ detail: "no" }, 404);

  beforeEach(() => {
    mockFetch.mockReset();
    global.fetch = mockFetch as unknown as typeof fetch;
    mockFetch.mockImplementation((url: string) => answer(url));
  });
  afterEach(cleanup);

  it("never shows a percentage without what it is counted on", async () => {
    const { container } = render(<QualityDashboard />);
    await screen.findByText("Relazioni che reggono");
    expect(screen.getAllByText("549 su 1928 · 28,5%").length).toBeGreaterThan(0);
    expect(screen.getByText("non misurabile")).toBeTruthy();
    expect(container.textContent).not.toMatch(/NaN|undefined|Infinity/);
  });

  it("tells apart what is not measured, and shows the ten letters of the panel", async () => {
    const { container } = render(<QualityDashboard />);
    await screen.findByText("Capacità inferenziale");
    expect(screen.getByText("non misurato")).toBeTruthy();
    for (const title of ["Concetti per stato", "Relazioni per stato", "Qualità dell'evidenza", "Provenienza", "Qualità semantica",
      "Conferme e duplicati", "Contraddizioni", "Da rivedere", "Capacità misurate", "Andamento nel tempo"]) {
      expect(container.querySelector(`section[aria-label="${title}"]`)).not.toBeNull();
    }
  });

  it("sends a decision and says what happened", async () => {
    render(<QualityDashboard />);
    const wrong = await screen.findByText("È sbagliata");
    mockFetch.mockImplementation((url: string, init?: RequestInit) =>
      init?.method === "POST" ? json({ decision: "rejected", written: false, reason: "launch_read_only" }) : answer(url));
    await act(async () => { fireEvent.click(wrong); });
    const post = mockFetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(post[0]).toContain("/api/v1/quality/items/e1/review");
    expect(JSON.parse(post[1].body)).toEqual({ decision: "rejected" });
    await screen.findByText(/AEON è in sola lettura e non salva/);
  });

  it("says whether a waiting relation really entered the graph", async () => {
    render(<QualityDashboard />);
    const right = await screen.findByText("È giusta");
    let state = "validated";
    mockFetch.mockImplementation((url: string, init?: RequestInit) =>
      init?.method === "POST" ? json({ decision: "confirmed", written: true, reason: "ok", state }) : answer(url));
    await act(async () => { fireEvent.click(right); });
    await screen.findByText("Confermata: ora è nel grafo.");
    state = "rejected";
    await act(async () => { fireEvent.click(right); });
    await screen.findByText(/un altro controllo la tiene ancora fuori/);
  });

  it("asks for a restart when the running AEON is older than the panel", async () => {
    mockFetch.mockImplementation(() => json({ detail: "Not Found" }, 404));
    render(<QualityDashboard />);
    await screen.findByText(/riavvialo per vedere i controlli/);
  });

  it("goes to the next page of the list", async () => {
    render(<QualityDashboard />);
    await screen.findByText("Pagina 1 di 3");
    await act(async () => { fireEvent.click(screen.getByText("Avanti")); });
    expect(mockFetch.mock.calls.some(([url]) => String(url).includes("offset=10"))).toBe(true);
    await act(async () => { fireEvent.change(screen.getByLabelText("Stato"), { target: { value: "decided" } }); });
    expect(mockFetch.mock.calls.some(([url]) => /status=decided.*offset=0/.test(String(url)))).toBe(true);
  });
});
