import fs from "fs";
import path from "path";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { LanguageProvider } from "../../contexts/LanguageContext";
import { useCognitiveStore } from "../../stores/cognitiveStore";
import CognitiveResponse, {
  AnswerStages,
  beginStageRun,
  evidenceApplies,
  panelDefaults,
  questionQid,
  STAGE_MIN_MS,
  starsFor,
  stageEntries,
  StageStrip,
  waitForStages,
  type CognitiveResponseData,
} from "../../components/CognitiveResponse";
import AeonInterface from "../../components/AeonInterface";

jest.mock("react-markdown", () => ({ __esModule: true, default: ({ children }: { children: string }) => <div>{children}</div> }));

const ROOT = path.resolve(__dirname, "../..");

const RECORD: CognitiveResponseData = {
  response_id: "a3f9c210deadbeef",
  question: "Perché le foglie sono verdi?",
  answer: "x",
  executive_summary: "",
  confidence_score: 0.8,
  confidence_level: "",
  confidence_motivation: "",
  knowledge_state: { status: "confirmed", label: "Conoscenza confermata", description: "2 relazioni con evidenza estratta" },
  sources: [{ name: "file:bio.pdf", source_type: "extracted", reliability: 0.8, relevance: 0.8, excerpt: "La foglia contiene la clorofilla.", selection_reason: "" }],
  evidence_details: [],
  reasoning_steps: [
    { step: 1, rule: "relazione", input: "evidenza estratta", inference: "foglia → contiene → clorofilla", confidence: 0.8 },
    { step: 2, rule: "verifica", input: "grafo", inference: "1 relazioni con evidenza estratta", confidence: 1 },
  ],
  missing_information: [],
  contradictions: [],
};

function card(props: Partial<React.ComponentProps<typeof CognitiveResponse>> = {}) {
  return render(<LanguageProvider><CognitiveResponse data={RECORD} mode="conversation" meta={{ responseMode: "domain_knowledge" }} {...props} /></LanguageProvider>);
}

function stageEvent(id: string, qid: string, stage: string, status: string) {
  return { id, type: "answer.stage", source: "router", priority: "normal", timestamp: 1, target: null, correlation_id: null, data: { qid, stage, status, order: 1, detail: "" } };
}

beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem("aeon_locale", "it");
  useCognitiveStore.setState({ events: [], connected: true });
});

describe("question id", () => {
  it("matches published FNV-1a vectors", () => {
    expect(questionQid("")).toBe("811c9dc5");
    expect(questionQid("a")).toBe("e40c292c");
    expect(questionQid("foobar")).toBe("bf9cf968");
  });
  it("hashes the stripped question as UTF-8", () => {
    expect(questionQid("  a \n")).toBe("e40c292c");
    expect(questionQid("è")).not.toBe(questionQid("e"));
  });
});

describe("card", () => {
  it("shows state, stars from confidence, short id and numbered steps", () => {
    card({ mode: "collaboration" });
    expect(screen.getByTestId("knowledge-state").textContent).toMatch(/confirmed|confermata/i);
    expect(screen.getByRole("img").textContent).toBe("★★★★☆");
    expect(screen.getByTestId("response-id").textContent).toBe("#a3f9c210");
    expect(screen.getByText("foglia → contiene → clorofilla")).toBeInTheDocument();
    expect(screen.getByText(/· 2 /)).toBeInTheDocument();
  });

  it("stars follow the backend thresholds", () => {
    expect([0.95, 0.8, 0.5, 0.411, 0.1].map(starsFor)).toEqual([5, 4, 3, 2, 1]);
  });

  it("renders no raw escapes", () => {
    const { container } = card({ mode: "supervision" });
    expect(container.textContent).not.toMatch(/\\u[0-9A-F]{4}/);
    const source = fs.readFileSync(path.join(ROOT, "components/CognitiveResponse.tsx"), "utf8");
    expect(source).not.toMatch(/>\s*\\u[0-9A-Fa-f]{4}/);
  });

  it.each(["no_knowledge", "low_confidence", "conversational", "self_reflection"])("shows no sources on %s", (responseMode) => {
    card({ mode: "research", meta: { responseMode } });
    expect(evidenceApplies(responseMode)).toBe(false);
    expect(screen.queryByText("La foglia contiene la clorofilla.")).toBeNull();
    expect(screen.queryByText(/file:bio\.pdf/)).toBeNull();
  });

  it("does not present an abstention as confirmed", () => {
    card({ meta: { responseMode: "no_knowledge" } });
    expect(screen.getByTestId("knowledge-state").textContent).toMatch(/incomplet/i);
  });

  it("does not rate a greeting", () => {
    card({ data: { ...RECORD, confidence_score: 1, knowledge_state: { status: "conversational", label: "", description: "" }, reasoning_steps: [] }, meta: { responseMode: "conversational" } });
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("declares a conflict in every mode", () => {
    card({ data: { ...RECORD, contradictions: [{ statement_a: "A è B", statement_b: "A è C", severity: "high" }] } });
    expect(screen.getByText("A è C")).toBeInTheDocument();
  });

  it("without a record it says so and invents nothing", () => {
    card({ data: null, meta: { responseMode: "domain_knowledge", confidence: 0.4 } });
    expect(screen.queryByTestId("knowledge-state")).toBeNull();
    expect(screen.queryByTestId("response-id")).toBeNull();
    expect(screen.getByRole("img").textContent).toBe("★★☆☆☆");
  });
});

describe("modes", () => {
  const steps = () => screen.queryByText("foglia → contiene → clorofilla");
  const sources = () => screen.queryByText("La foglia contiene la clorofilla.");

  it("conversation keeps panels collapsed", () => {
    card({ mode: "conversation" });
    expect(steps()).toBeNull();
    expect(sources()).toBeNull();
    expect(screen.queryByTestId("supervision-details")).toBeNull();
  });

  it("collaboration opens steps and invites a correction", () => {
    const onTeach = jest.fn();
    card({ mode: "collaboration", onTeach });
    expect(steps()).not.toBeNull();
    expect(sources()).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "/teach" }));
    expect(onTeach).toHaveBeenCalled();
  });

  it("research opens sources", () => {
    card({ mode: "research" });
    expect(sources()).not.toBeNull();
    expect(steps()).toBeNull();
    expect(screen.queryByRole("button", { name: "/teach" })).toBeNull();
  });

  it("supervision opens everything with breakdown, state, path and full id", () => {
    card({ mode: "supervision", meta: { responseMode: "domain_knowledge", processingPath: ["knowledge_graph"], confidenceBreakdown: { evidence: 0.411, note: "x" } } });
    expect(steps()).not.toBeNull();
    expect(sources()).not.toBeNull();
    const details = within(screen.getByTestId("supervision-details"));
    expect(details.getByText("a3f9c210deadbeef")).toBeInTheDocument();
    expect(details.getByText("confirmed")).toBeInTheDocument();
    expect(details.getByText("knowledge_graph")).toBeInTheDocument();
    expect(details.getByText("evidence")).toBeInTheDocument();
    expect(details.getByText("0.411")).toBeInTheDocument();
    expect(details.queryByText("note")).toBeNull();
  });

  it("panel defaults are what the modes promise", () => {
    expect(panelDefaults("conversation")).toEqual({ reasoning: false, sources: false, supervision: false });
    expect(panelDefaults("supervision")).toEqual({ reasoning: true, sources: true, supervision: true });
  });
});

describe("stages", () => {
  const qid = questionQid("q");
  const status = (stage: string) => document.querySelector(`[data-stage="${stage}"]`)?.getAttribute("data-status");

  it("a skipped stage never lights", () => {
    render(<LanguageProvider><StageStrip entries={[{ stage: "comprensione", status: "done" }, { stage: "multihop", status: "skipped" }]} /></LanguageProvider>);
    const lit = document.querySelector('[data-stage="comprensione"]')!;
    const skipped = document.querySelector('[data-stage="multihop"]')!;
    expect(lit.getAttribute("data-status")).toBe("done");
    expect(skipped.getAttribute("data-status")).toBe("skipped");
    expect(lit.className).toContain("bg-primary");
    expect(skipped.className).not.toContain("bg-primary");
    expect(skipped.className).toContain("line-through");
  });

  it("shows six stages, none lit by an event that has not happened", () => {
    render(<LanguageProvider><StageStrip entries={[]} /></LanguageProvider>);
    expect(document.querySelectorAll("[data-stage]")).toHaveLength(6);
    expect(document.querySelectorAll('[data-status="done"]')).toHaveLength(0);
  });

  it("filters by qid, drops malformed events and keeps received order", () => {
    const run = { qid, ignore: new Set<string>() };
    const entries = stageEntries([
      stageEvent("1", qid, "retrieval", "done"),
      stageEvent("2", "deadbeef", "verifica", "done"),
      stageEvent("3", qid, "invented", "done"),
      stageEvent("4", qid, "verifica", "lit"),
      stageEvent("5", qid, "comprensione", "skipped"),
      { ...stageEvent("6", qid, "confidenza", "done"), type: "other.event" },
    ], run);
    expect(entries.map((e) => e.stage)).toEqual(["retrieval", "comprensione"]);
  });

  it("a repeated question ignores the events of the earlier ask", () => {
    useCognitiveStore.setState({ events: [stageEvent("old", qid, "retrieval", "done")] });
    const run = beginStageRun(qid);
    expect(stageEntries(useCognitiveStore.getState().events, run)).toEqual([]);
  });

  it("renders nothing with the stream down, and nothing before a real event", () => {
    const run = { qid, ignore: new Set<string>() };
    useCognitiveStore.setState({ connected: true, events: [] });
    const { rerender } = render(<LanguageProvider><AnswerStages run={run} /></LanguageProvider>);
    expect(screen.queryByTestId("answer-stages")).toBeNull();
    act(() => useCognitiveStore.setState({ connected: false, events: [stageEvent("1", qid, "retrieval", "done")] }));
    rerender(<LanguageProvider><AnswerStages run={run} /></LanguageProvider>);
    expect(screen.queryByTestId("answer-stages")).toBeNull();
  });

  it("reveals stages one at a time with a minimum duration", () => {
    jest.useFakeTimers();
    try {
      const run = { qid, ignore: new Set<string>() };
      render(<LanguageProvider><AnswerStages run={run} /></LanguageProvider>);
      act(() => useCognitiveStore.setState({ events: [stageEvent("1", qid, "comprensione", "done"), stageEvent("2", qid, "retrieval", "skipped")] }));
      expect(status("comprensione")).toBe("pending");
      act(() => { jest.advanceTimersByTime(STAGE_MIN_MS); });
      expect(status("comprensione")).toBe("done");
      expect(status("retrieval")).toBe("pending");
      act(() => { jest.advanceTimersByTime(STAGE_MIN_MS); });
      expect(status("retrieval")).toBe("skipped");
    } finally {
      jest.useRealTimers();
    }
  });

  it("waiting for stages is bounded", async () => {
    const start = Date.now();
    await waitForStages(() => ({ received: 3, shown: 0, entries: [] }), 10, 60);
    expect(Date.now() - start).toBeLessThan(500);
  });
});

describe("chat", () => {
  const source = () => fs.readFileSync(path.join(ROOT, "components/AeonInterface.tsx"), "utf8");

  function mockBackend(ask: Record<string, unknown>, record: unknown) {
    const calls: string[] = [];
    global.fetch = jest.fn((url: string) => {
      calls.push(String(url));
      if (String(url).includes("/api/v1/ask")) return Promise.resolve(new Response(JSON.stringify(ask)));
      if (String(url).includes("/api/v1/response/")) return Promise.resolve(new Response(JSON.stringify(record), { status: record ? 200 : 404 }));
      return Promise.resolve(new Response("{}"));
    }) as unknown as typeof fetch;
    return calls;
  }

  beforeAll(() => {
    (global as any).EventSource = class { close() {} };
    Element.prototype.scrollIntoView = jest.fn();
  });

  async function askQuestion(text: string) {
    render(<LanguageProvider><AeonInterface /></LanguageProvider>);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("answer-card")).toBeInTheDocument(), { timeout: 3000 });
  }

  it("removed the fake stage timer and labels", () => {
    expect(source()).not.toMatch(/THINKING_STAGES|setInterval|Analyzing query|Searching memory/);
  });

  it("does not hardcode a mode's effect on the question it sends", () => {
    expect(source()).toMatch(/body: JSON\.stringify\(\{ question: text \}\)/);
  });

  it("every answer renders the card from the record of that answer", async () => {
    const calls = mockBackend({ answer: "Le foglie contengono clorofilla.", confidence: 0.8, response_mode: "domain_knowledge", cre_response_id: "a3f9c210deadbeef" }, RECORD);
    await askQuestion("Perché le foglie sono verdi?");
    expect(calls.some((u) => u.endsWith("/api/v1/response/a3f9c210deadbeef"))).toBe(true);
    expect(screen.getByTestId("response-id").textContent).toBe("#a3f9c210");
  });

  it("an abstention shows no evidence", async () => {
    // the message shows the time: at 6:15 it would look like the 15 pieces of evidence
    const clock = jest.spyOn(Date.prototype, "toLocaleTimeString").mockReturnValue("06:00 PM");
    mockBackend({
      answer: "Non lo so.", confidence: 0.14, response_mode: "no_knowledge", cre_response_id: "abc",
      structured_answer: { evidence: Array(15).fill({ content: "estratto a caso" }) },
    }, { ...RECORD, confidence_score: 0.14, knowledge_state: { status: "incomplete", label: "", description: "" } });
    await askQuestion("Chi vincerà il prossimo campionato?");
    expect(screen.queryByText(/15/)).toBeNull();
    expect(screen.queryByText(/file:bio\.pdf/)).toBeNull();
    expect(screen.getByTestId("knowledge-state").textContent).toMatch(/incomplet/i);
    clock.mockRestore();
  });

  it("states that modes change presentation and persists the choice", async () => {
    const calls = mockBackend({}, null);
    render(<LanguageProvider><AeonInterface /></LanguageProvider>);
    expect(screen.getByTestId("mode-note").textContent).toMatch(/ragionamento|reasoning/i);
    fireEvent.click(screen.getAllByRole("radio")[2]);
    await waitFor(() => expect(calls.some((u) => u.includes("/api/v1/user/mode?mode=research"))).toBe(true));
  });
});
