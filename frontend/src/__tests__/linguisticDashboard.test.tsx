import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import LinguisticDashboard from "../../components/LinguisticDashboard";

const score = (right: number, expected: number) => ({ right, expected, precision: right / expected, recall: right / expected, f1: right / expected });
const OVERVIEW = {
  version: "alie/2", gate_enabled: true, study: { running: false, done: 0, total: 0, error: "" },
  documents: { "file:a.pdf": { words: 1000, since: 1 } },
  totals: {
    analyses: { words: 1000, words_known: 900, sentences: 50, sentences_read: 40, relations: 12, relations_ready: 7 },
    languages: { it: 40, en: 10 }, segments: { sentence: 50, code: 2 }, statuses: { FACT: 30, NEGATED: 4 }, predicates: { USES: 5 },
    meanings: { unico: 20, ambiguo: 3 }, references: { irrisolto: 2 }, entities: { CREATE_NEW_ENTITY: 9, REVIEW_ENTITY_MATCH: 1 }, problems: { INCOMPLETE_TITLE: 6 },
  },
  error_names: { INCOMPLETE_TITLE: "un titolo o un testo senza verbo" }, status_names: { FACT: "affermato come fatto", NEGATED: "negato" },
  evaluation: {
    sentences: 90, date: "2026-12-25", version: "alie/1",
    results: { relazioni: { tutto: score(50, 61), "lingua: it": score(33, 35), "lingua: en": score(17, 26), "dominio: scienze": score(5, 6) } },
    books: { date: "2026-12-26", sentences: 5100, what: "relazioni giudicate a mano", note: "una persona sola",
      with_engine: { relations: 150, right: 113, incomplete: 31, wrong: 6 }, without_engine: { relations: 60, right: 37, incomplete: 19, wrong: 4 } },
  },
  performance: { analyses: 3, cache_share: 0.25, average_ms: { grammar: 1.2, total: 4 }, words_per_second: 9000 },
  dictionary: { lemmas: { it: 9000, en: 4000 }, senses: 395, terms: 1567, predicates: 48, learned: { LEXICAL_CANDIDATE: 1 } },
  versions: [{ number: 1, at: 1_798_000_000, by: "Anna", change: "CMS: verificato", verified: 1 }, { number: 2, at: 1_798_000_100, by: "Anna", change: "zorbo: ritirato", verified: 1 }],
  unknown_words: [{ word: "zorbo", language: "it", times: 4, documents: 2 }], problems: [],
};
const ENTRY = {
  id: "lx_1", type: "SYNONYM_RELATION", term: "CMS", language: "it", state: "LEXICAL_CANDIDATE", times: 3, source: "file:a.pdf",
  data: { other: "Content Management System", relation: "ACRONYM" }, examples: [{ source: "file:a.pdf", sentence: "Il CMS gestisce i contenuti." }],
};
const VERB = { ...ENTRY, id: "lx_2", type: "PREDICATE_DEFINITION", term: "sfruttare", data: { predicate: "" }, examples: [] };
const PREDICATES = { items: [{ id: "USES", label: "usa", definition: "una cosa ne usa un'altra" }] };
const STEP = {
  original: "Il router usa la rete.", span: [0, 22], normalized: "Il router usa la rete.",
  grammar: [{ i: 0, text: "Il", norm: "Il", pos: "DET", lemma: "il" }, { i: 2, text: "usa", norm: "usa", pos: "VERB", lemma: "usare" }],
  terms: [], meanings: [{ term: "rete", label: "", state: "AMBIGUOUS_MEANING", reason: "la frase non basta", alternatives: [] }],
  propositions: [{ id: "p0.1", subject: { label: "router" }, verb: "usare", object: { label: "rete" }, status: "FACT", condition: "", attributed_to: "" }],
  relations: [{ subject: "router", predicate: "USES", object: "rete", status: "FACT", confidence: 0.79, reason: "", span: [3, 21] }],
  validation: [{ relation: 0, decision: "REVIEW", reasons: ["«rete» può voler dire: rete, rete da pesca"] }],
};
const REPORT = { nodes: 10, relations_read: 5, groups: { says_other: { meaning: "da rivedere", total: 1, items: [{ id: "e1", relation: "A is_a B", reading: "A USES B", sentence: "A usa B.", why: "la frase dice USES" }] } } };

describe("LinguisticDashboard", () => {
  const mockFetch = jest.fn();
  const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));
  const answer = (url: string) => url.includes("/overview") ? json(OVERVIEW) : url.includes("/records") ? json({ total: 2, items: [ENTRY, VERB], kinds: { SYNONYM_RELATION: "due termini con lo stesso significato", PREDICATE_DEFINITION: "una relazione" }, categories: { SOFTWARE: "software" } })
    : url.includes("/predicates") ? json(PREDICATES) : url.includes("/report") ? json(REPORT)
    : url.includes("/terms/") ? json({ relation: { relation_text: "parte, non sinonimo", reason: "sono due significati diversi" } }) : json({ detail: "no" }, 404);
  const posting = (reply: () => Promise<Response>) => mockFetch.mockImplementation((url: string, init?: RequestInit) => init?.method === "POST" ? reply() : answer(url));

  beforeEach(() => {
    mockFetch.mockReset();
    global.fetch = mockFetch as unknown as typeof fetch;
    mockFetch.mockImplementation((url: string) => answer(url));
  });
  afterEach(cleanup);

  it("shows the fourteen sections, each with what it counts", async () => {
    const { container } = render(<LinguisticDashboard />);
    await screen.findByText("Lingue riconosciute");
    for (const title of ["Lingue riconosciute", "Analisi grammaticale", "Forme base delle parole", "Sinonimi", "Termini nuovi", "Scelta del significato", "Termini collegati al grafo",
      "Relazioni normalizzate", "Ambiguità", "Errori grammaticali e di significato", "Voci del dizionario", "Evoluzione del dizionario", "Qualità delle analisi", "Tempi di lettura"]) {
      const section = container.querySelector(`section[aria-label="${title}"]`);
      expect(section).not.toBeNull();
    }
    expect(screen.getByText("40 · 80,0%")).toBeTruthy();
    expect(container.textContent).not.toMatch(/NaN|undefined|Infinity/);
  });

  it("says when the quality was measured on an older engine", async () => {
    render(<LinguisticDashboard />);
    await screen.findByText(/Misurata con la versione precedente del motore/);
    expect(screen.getByText("6 · 4,0%")).toBeTruthy();
    expect(screen.getByRole("cell", { name: "relazioni" }).closest("tr")!.textContent).toBe("relazioni0,820,820,820,940,6561");
  });

  it("walks from the sentence to the relation and back to its words", async () => {
    render(<LinguisticDashboard />);
    const read = await screen.findByText("Leggi");
    posting(() => json({ steps: [STEP] }));
    await act(async () => { fireEvent.click(read); });
    for (const stage of ["Testo originale", "Analisi grammaticale", "Normalizzazione", "Disambiguazione", "Interpretazione semantica", "Relazione proposta"]) {
      expect(screen.getAllByText(stage).length).toBeGreaterThan(0);
    }
    expect(screen.getByText("più significati possibili")).toBeTruthy();
    expect(screen.getByText("«rete» può voler dire: rete, rete da pesca")).toBeTruthy();
    fireEvent.click(screen.getByTitle("mostra le parole da cui viene"));
    expect(document.querySelector("mark")!.textContent).toBe("router usa la rete");
    posting(() => json({ steps: [{ ...STEP, relations: [{ ...STEP.relations[0], status: "NEGATED" }] }] }));
    await act(async () => { fireEvent.click(read); });
    expect(screen.getByTitle("mostra le parole da cui viene").textContent).toBe("router non usa rete");
  });

  it("sends a decision on a word and says when it was not saved", async () => {
    render(<LinguisticDashboard />);
    const right = (await screen.findAllByText("È giusta"))[0];
    posting(() => json({ state: "LEXICAL_VERIFIED", written: false }));
    await act(async () => { fireEvent.click(right); });
    const post = mockFetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(post[0]).toContain("/api/v1/linguistic/records/lx_1/review");
    expect(JSON.parse(post[1].body)).toEqual({ state: "LEXICAL_VERIFIED" });
    await screen.findByText(/AEON è in sola lettura e non salva/);
  });

  it("asks which relation a verb expresses before it enters the dictionary", async () => {
    render(<LinguisticDashboard />);
    const which = await screen.findByLabelText("Quale relazione esprime? sfruttare");
    const right = screen.getAllByText("È giusta")[1] as HTMLButtonElement;
    expect(right.disabled).toBe(true);
    fireEvent.change(which, { target: { value: "USES" } });
    posting(() => json({ state: "LEXICAL_VERIFIED", written: true }));
    await act(async () => { fireEvent.click(right); });
    const post = mockFetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(post[1].body)).toEqual({ state: "LEXICAL_VERIFIED", changes: { predicate: "USES" } });
    await act(async () => { fireEvent.change(screen.getByLabelText("Tipo delle voci"), { target: { value: "SYNONYM_RELATION" } }); });
    expect(mockFetch.mock.calls.some(([url]) => String(url).includes("kind=SYNONYM_RELATION"))).toBe(true);
  });

  it("goes back to an earlier dictionary", async () => {
    render(<LinguisticDashboard />);
    const back = await screen.findByText("Torna a questa");
    posting(() => json({ moved: 1, written: true }));
    await act(async () => { fireEvent.click(back); });
    const post = mockFetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(post[1].body)).toEqual({ number: 1 });
    await screen.findByText("Dizionario riportato alla versione 1.");
  });

  it("tells how two words stand to each other, and reads the graph only when asked", async () => {
    render(<LinguisticDashboard />);
    const ask = await screen.findByText("Che legame c'è?");
    expect(mockFetch.mock.calls.some(([url]) => String(url).includes("/report"))).toBe(false);
    await act(async () => { fireEvent.click(ask); });
    expect(screen.getByText(/parte, non sinonimo/)).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByText("Rileggi il grafo")); });
    expect(screen.getByText("A is_a B")).toBeTruthy();
  });

  it("asks for a restart when the running AEON is older than the panel, and for a sign-in when needed", async () => {
    mockFetch.mockImplementation(() => json({ detail: "Not Found" }, 404));
    const { unmount } = render(<LinguisticDashboard />);
    await screen.findByText(/riavvialo per vedere il motore linguistico/);
    unmount();
    mockFetch.mockImplementation((url: string) => answer(url));
    render(<LinguisticDashboard />);
    const read = await screen.findByText("Leggi");
    posting(() => json({ detail: "no" }, 403));
    await act(async () => { fireEvent.click(read); });
    await screen.findByText(/devi prima accedere ad AEON/);
  });
});
