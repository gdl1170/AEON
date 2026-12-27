import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import IntegrityDashboard from "../../components/IntegrityDashboard";

const share = (count: number, over: number) => ({ count, over, population: "x" });
const OVERVIEW = {
  version: "answer-gate/1", gate_enabled: true, answers: 5, not_applicable: 1, failed: 0,
  outcomes: { VERIFIED_RESPONSE: share(2, 4), QUALIFIED_RESPONSE: share(1, 4), RESPONSE_BLOCKED: share(1, 4) },
  claims: { supported: share(6, 8), removed: share(2, 8) },
  checks: { EVIDENCE_SUPPORT: { passed: share(3, 4), failed: 1, warnings: 0, critical: true }, REASONING_JUSTIFICATION: { passed: share(0, 0), failed: 0, warnings: 0, critical: true } },
  last: [{ id: "r1", question: "cos'è il Brisk?", outcome: "QUALIFIED_RESPONSE", claims: 1, supported: 1, removed: 1, at: 1_798_000_000 }],
};
const claim = { id: "c1", text: "Il Brisk è un linguaggio.", kind: "CONTEXTUAL_FACT", supported: true, reason: "la frase è nel documento", evidence_ids: ["ev1"] };
const REPORT = {
  query: "cos'è il Brisk?", outcome: "QUALIFIED_RESPONSE", answer: "", claims: [claim], removed: [{ ...claim, id: "c2", text: "Il Brisk vola.", supported: false, reason: "nessuna frase", evidence_ids: [] }],
  evidence: [{ id: "ev1", source: "a.pdf", sentence: "Il Brisk è una via di mezzo tra i due.", position: 1200, in_document: true, references: [{ expression: "tra i due", stands_for: ["A", "B"] }] }],
  checks: [{ check_id: "EVIDENCE_SUPPORT", result: "PASS", reason: "1 su 1" }], trace: [{ n: 1, type: "OBSERVATION", premise: "cos'è il Brisk?", operation: "ho letto la domanda", result: "è sul Brisk", status: "PASS" }],
  dimensions: { source_reliability: { value: null, over: 0, note: "non misurata" }, knowledge: { operativa: { known: false, count: 0, examples: [], missing: "non dimostrata" } } },
};
const CENSUS = { relations_checked: 10, relations_with_sentence: 8, total: 1, by_category: { NOISE_EVIDENCE: 1 }, noise: {}, documents: [1, 2],
  anomalies: [{ id: "an1", severity: "alta", relation: "A è B", problem: "caratteri ripetuti", proposal: "rileggere", evidence: "QQQQ", source: "a.pdf" }] };

describe("IntegrityDashboard", () => {
  const mockFetch = jest.fn();
  const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));
  beforeEach(() => {
    mockFetch.mockImplementation((url: string) => url.includes("/overview") ? json(OVERVIEW) : url.includes("/answers/r1") ? json(REPORT) : url.includes("/census") ? json(CENSUS) : json({}, 404));
    global.fetch = mockFetch as unknown as typeof fetch;
  });
  afterEach(() => { cleanup(); mockFetch.mockReset(); });
  const open = async () => { await act(async () => { render(<IntegrityDashboard />); }); };

  it("shows every share with its total and says when a check was never made", async () => {
    await open();
    expect(screen.getByText("6 su 8")).toBeInTheDocument();
    expect(screen.getByText("2 · 50,0%")).toBeInTheDocument();
    expect(screen.getByText("mai fatto")).toBeInTheDocument();
  });

  it("opens an answer with claims, evidence, context and what is missing", async () => {
    await open();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /cos'è il Brisk/ })); });
    expect(screen.getByText(/«tra i due»: A e B/)).toBeInTheDocument();
    expect(screen.getByText(/Il Brisk vola/)).toBeInTheDocument();
    expect(screen.getByText("tolta")).toBeInTheDocument();
    expect(screen.getByText("non misurabile qui")).toBeInTheDocument();
    expect(screen.getByText(/Conoscenza operativa: assente/)).toBeInTheDocument();
  });

  it("examines the kept knowledge only when asked", async () => {
    await open();
    expect(mockFetch.mock.calls.some(([u]) => String(u).includes("/census"))).toBe(false);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Esamina ora" })); });
    expect(screen.getByText(/1 da rivedere su 8 relazioni/)).toBeInTheDocument();
  });

  it("says why the data are missing", async () => {
    mockFetch.mockImplementation(() => json({}, 403));
    await open();
    expect(screen.getByText("Serve un accesso da poweruser.")).toBeInTheDocument();
  });
});
