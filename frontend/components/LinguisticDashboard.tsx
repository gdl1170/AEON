import { useCallback, useState } from "react";
import { authedFetch } from "../lib/api";
import { useLiveRefresh } from "../lib/polling";
import { Bars, button, field, n, rowsOf, Section, share, Tile, when, type Counts } from "./PanelParts";

const API = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1/linguistic`;
const REFRESH_MS = 15000;
const EXAMPLE = "Excel, sviluppato da Microsoft, è un programma per fogli elettronici.";

interface Score { right: number; expected: number; precision: number | null; recall: number | null; f1: number | null }
interface Sample { relations: number; right: number; incomplete: number; wrong: number }
interface Overview {
  version: string; gate_enabled: boolean;
  study: { running: boolean; done: number; total: number; error: string };
  documents: Record<string, { words: number; since: number }>;
  totals: Record<string, Counts | undefined>;
  error_names: Record<string, string>; status_names: Record<string, string>;
  evaluation: { sentences?: number; date?: string; version?: string; results?: Record<string, Record<string, Score>>;
    books?: { date: string; sentences: number; what: string; note: string; with_engine: Sample; without_engine: Sample } };
  performance: { analyses: number; cache_share: number | null; average_ms: Counts; words_per_second: number | null };
  dictionary: { lemmas: Counts; senses: number; terms: number; predicates: number; learned: Counts };
  versions: { number: number; at: number; by: string; change: string; verified: number }[];
  unknown_words: { word: string; language: string; times: number; documents: number }[];
  problems: string[];
}
interface Entry {
  id: string; type: string; term: string; language: string; state: string; times: number; source: string;
  data: { other?: string; relation?: string; definition?: string; predicate?: string; category?: string };
  examples: { source: string; sentence: string }[];
}
interface Reading {
  original: string; span: [number, number]; normalized: string;
  grammar: { i: number; text: string; norm: string; pos: string; lemma: string }[];
  terms: { original: string; canonical: string; reason: string }[];
  meanings: { term: string; label: string; state: string; reason: string; alternatives: { label?: string; definition?: string }[] | string[] }[];
  propositions: { id: string; subject: { label: string } | null; verb: string; object: { label: string } | null; status: string; condition: string; attributed_to: string }[];
  relations: { subject: string; predicate: string; object: string; status: string; confidence: number | null; reason: string; span: [number, number] }[];
  validation: { relation: number; decision: string; reasons: string[] }[];
}
interface Group { meaning: string; total: number; items: { id?: string; relation?: string; reading?: string; sentence?: string; why?: string; nodes?: string[]; node?: string; definition?: string; meanings?: { definition: string }[] }[] }
interface Predicate { id: string; label: string; definition: string }

const LANGUAGE: Record<string, string> = { it: "Italiano", en: "Inglese", fr: "Francese", es: "Spagnolo", de: "Tedesco", und: "Non riconosciuta" };
const SEGMENT: Record<string, string> = {
  sentence: "Frasi", list_item: "Voci di elenco", question: "Domande", heading: "Titoli", fragment: "Frammenti senza verbo", code: "Codice", exercise: "Esercizi",
};
const LEVEL: Record<string, string> = {
  unico: "Un solo significato nel dizionario", frase: "Scelto dalle parole della frase", "frasi vicine": "Scelto dalle frasi vicine", grafo: "Scelto dal grafo",
  documento: "Scelto dal documento", argomento: "Scelto dall'argomento del testo", scrittura: "Scelto da com'è scritto", ambiguo: "Lasciato aperto: il contesto non basta",
};
const LINK: Record<string, string> = {
  MATCH_EXISTING_ENTITY: "Già nel grafo", CREATE_NEW_ENTITY: "Nuove per il grafo", REVIEW_ENTITY_MATCH: "Somigliano a un nodo: decide una persona",
};
const STATE: Record<string, string> = {
  LEXICAL_CANDIDATE: "Da decidere", LEXICAL_VERIFIED: "Nel dizionario", LEXICAL_DISPUTED: "Contestate", LEXICAL_DEPRECATED: "Ritirate",
};
const POS: Record<string, string> = {
  NOUN: "nome", PROPN: "nome proprio", VERB: "verbo", AUX: "ausiliare", ADJ: "aggettivo", ADV: "avverbio", DET: "articolo", PRON: "pronome", ADP: "preposizione",
  CCONJ: "congiunzione", SCONJ: "congiunzione", NUM: "numero", PART: "particella", INTJ: "esclamazione", SYM: "simbolo", X: "altro",
};
const STEP: Record<string, string> = {
  text: "Divisione in frasi e parole", language: "Lingua", grammar: "Grammatica", parsing: "Struttura della frase", meaning: "Significati", references: "Pronomi e richiami",
  predicates: "Relazioni", entities: "Collegamento al grafo", control: "Errori e controllo finale", total: "Totale per testo",
};
const GROUP: Record<string, string> = {
  says_other: "La frase dice altro", cut_terms: "Termini tagliati", better_name: "Relazione più precisa", same_thing: "Stessa cosa, due nomi",
  several_meanings: "Nome con più significati", not_read: "Relazione non ritrovata nella frase",
};
const decimal = (v: number | null | undefined) => (v === null || v === undefined ? "non misurato" : v.toFixed(2).replace(".", ","));
const sum = (c?: Counts) => Object.values(c ?? {}).reduce((a, b) => a + b, 0);

/** The sentence, with the words a relation comes from marked. */
function Original({ step, marked }: { step: Reading; marked: [number, number] | null }) {
  if (!marked) return <>{step.original}</>;
  const [a, b] = [marked[0] - step.span[0], marked[1] - step.span[0]];
  return <>{step.original.slice(0, a)}<mark className="rounded bg-primary/30 text-white">{step.original.slice(a, b)}</mark>{step.original.slice(b)}</>;
}

function Stage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <li className="border-l border-white/15 py-1.5 pl-3">
      <div className="text-2xs uppercase tracking-wide text-gray-500">{title}</div>
      <div className="mt-0.5 text-xs text-gray-200">{children}</div>
    </li>
  );
}

function Steps({ step, statuses, names }: { step: Reading; statuses: Record<string, string>; names: Record<string, Predicate> }) {
  const [marked, setMarked] = useState<number | null>(null);
  const none = <span className="text-gray-500">nulla da segnalare</span>;
  return (
    <ol className="space-y-2 rounded-lg border border-white/10 p-3">
      <Stage title="Testo originale"><Original step={step} marked={marked === null ? null : step.relations[marked].span} /></Stage>
      <Stage title="Analisi grammaticale">
        <span className="flex flex-wrap gap-1">
          {step.grammar.filter((t) => t.pos !== "PUNCT").map((t) => (
            <span key={t.i} title={`forma base: ${t.lemma}`} className="rounded border border-white/10 px-1.5 py-0.5">
              {t.norm} <span className="text-2xs text-gray-500">{POS[t.pos] ?? t.pos}{t.lemma.toLowerCase() !== t.norm.toLowerCase() ? `, ${t.lemma}` : ""}</span>
            </span>
          ))}
        </span>
      </Stage>
      <Stage title="Normalizzazione">
        {step.normalized !== step.original && <div>{step.normalized}</div>}
        {step.terms.map((t, i) => <div key={i}>«{t.original}» → {t.canonical} <span className="text-2xs text-gray-500">{t.reason}</span></div>)}
        {step.normalized === step.original && step.terms.length === 0 && none}
      </Stage>
      <Stage title="Disambiguazione">
        {step.meanings.length === 0 && none}
        {step.meanings.map((m, i) => (
          <div key={i}>«{m.term}»: {m.state === "CLEAR" ? m.label : <span className="text-amber-300">più significati possibili</span>} <span className="text-2xs text-gray-500">{m.reason}</span></div>
        ))}
      </Stage>
      <Stage title="Interpretazione semantica">
        {step.propositions.length === 0 && <span className="text-gray-500">nessuna affermazione: manca un verbo</span>}
        {step.propositions.map((p) => (
          <div key={p.id}>{p.subject?.label ?? "(chi non è detto)"} · {p.verb}{p.object ? ` · ${p.object.label}` : ""}{" "}
            <span className="text-2xs text-gray-500">{statuses[p.status] ?? p.status}{p.condition && `, se: ${p.condition}`}{p.attributed_to && `, secondo: ${p.attributed_to}`}</span></div>
        ))}
      </Stage>
      <Stage title="Relazione proposta">
        {step.relations.length === 0 && <span className="text-gray-500">nessuna relazione del vocabolario</span>}
        {step.relations.map((r, i) => (
          <div key={i} className="mb-1">
            <button type="button" className="text-left underline decoration-white/20 underline-offset-2 hover:decoration-white" aria-pressed={marked === i}
              onClick={() => setMarked(marked === i ? null : i)} title="mostra le parole da cui viene">
              {r.subject} <span className="text-primary">{r.status === "NEGATED" ? "non " : ""}{names[r.predicate]?.label ?? r.predicate}</span> {r.object}
            </button>{" "}
            <span className="text-2xs text-gray-400">{step.validation[i]?.decision === "READY" ? "chiara: può andare ai controlli di qualità" : "non entra da sola nel grafo"}
              {r.confidence !== null && `, giusta ${Math.round(100 * r.confidence)} volte su 100 in casi simili`}</span>
            {step.validation[i]?.reasons.length > 0 && <div className="text-2xs text-amber-300">{step.validation[i].reasons.join("; ")}</div>}
          </div>
        ))}
      </Stage>
    </ol>
  );
}

function Quality({ data }: { data: Overview["evaluation"] }) {
  if (!data.results) return <p className="text-xs text-gray-400">Non ancora misurata.</p>;
  const domains = Object.keys(data.results.relazioni ?? {}).filter((k) => k.startsWith("dominio: "));
  return (
    <div className="space-y-4">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[34rem] text-left text-xs">
          <thead className="text-2xs text-gray-500">
            <tr><th className="py-1 pr-3 font-normal">Che cosa</th><th className="pr-3 font-normal">Precisione</th><th className="pr-3 font-normal">Copertura</th>
              <th className="pr-3 font-normal">F1</th><th className="pr-3 font-normal">F1 italiano</th><th className="pr-3 font-normal">F1 inglese</th><th className="font-normal">Casi</th></tr>
          </thead>
          <tbody className="tabular-nums text-gray-300">
            {Object.entries(data.results).map(([k, v]) => (
              <tr key={k} className="border-t border-white/5">
                <td className="py-1 pr-3">{k}</td><td className="pr-3">{decimal(v.tutto?.precision)}</td><td className="pr-3">{decimal(v.tutto?.recall)}</td>
                <td className="pr-3">{decimal(v.tutto?.f1)}</td><td className="pr-3">{decimal(v["lingua: it"]?.f1)}</td><td className="pr-3">{decimal(v["lingua: en"]?.f1)}</td><td>{v.tutto ? n(v.tutto.expected) : 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {domains.length > 0 && (
        <details className="text-xs text-gray-400">
          <summary className="cursor-pointer">Relazioni, argomento per argomento</summary>
          <ul className="mt-1 space-y-0.5 tabular-nums">
            {domains.map((k) => { const v = data.results!.relazioni[k]; return <li key={k}>{k.replace("dominio: ", "")}: F1 {decimal(v.f1)} su {n(v.expected)}</li>; })}
          </ul>
        </details>
      )}
      {data.books && (
        <div className="overflow-x-auto">
          <p className="text-xs text-gray-300">Sui documenti veri ({data.books.date}): {data.books.what}.</p>
          <table className="mt-1 w-full min-w-[30rem] text-left text-xs">
            <thead className="text-2xs text-gray-500"><tr><th className="py-1 pr-3 font-normal"> </th><th className="pr-3 font-normal">Relazioni</th><th className="pr-3 font-normal">Giuste</th>
              <th className="pr-3 font-normal">Incomplete</th><th className="font-normal">Sbagliate</th></tr></thead>
            <tbody className="tabular-nums text-gray-300">
              {([["Con il motore linguistico", data.books.with_engine], ["Senza", data.books.without_engine]] as [string, Sample][]).map(([name, s]) => (
                <tr key={name} className="border-t border-white/5"><td className="py-1 pr-3">{name}</td><td className="pr-3">{n(s.relations)}</td>
                  {[s.right, s.incomplete, s.wrong].map((v, i) => <td key={i} className="pr-3">{n(v)} · {share(v, s.relations)}</td>)}</tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1 text-2xs text-gray-500">{data.books.note}.</p>
        </div>
      )}
    </div>
  );
}

export default function LinguisticDashboard() {
  const [data, setData] = useState<Overview | null>(null);
  const [predicates, setPredicates] = useState<Record<string, Predicate>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [state, setState] = useState("LEXICAL_CANDIDATE");
  const [kind, setKind] = useState("");
  const [missing, setMissing] = useState<Record<string, string>>({});
  const [entries, setEntries] = useState<{ total: number; items: Entry[]; kinds: Record<string, string>; categories: Record<string, string> } | null>(null);
  const [text, setText] = useState(EXAMPLE);
  const [steps, setSteps] = useState<Reading[] | null>(null);
  const [pair, setPair] = useState({ a: "CPU", b: "computer" });
  const [between, setBetween] = useState("");
  const [existing, setExisting] = useState<{ relations_read: number; nodes: number; groups: Record<string, Group> } | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await authedFetch(`${API}/overview`);
      if (res.status === 404) {
        setError("L'AEON in esecuzione è più vecchio di questo pannello: riavvialo per vedere il motore linguistico.");
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      setData(await res.json());
      setError("");
      const [list, names] = await Promise.all([authedFetch(`${API}/records?state=${state}&kind=${kind}&limit=12`), authedFetch(`${API}/predicates`)]);
      if (list.ok) setEntries(await list.json());
      if (names.ok) setPredicates(Object.fromEntries(((await names.json()).items as Predicate[]).map((p) => [p.id, p])));
    } catch {
      setError("Il motore linguistico non è raggiungibile adesso. I valori mostrati, se ci sono, sono gli ultimi ricevuti.");
    }
  }, [state, kind]);
  useLiveRefresh(load, REFRESH_MS, [state, kind]);

  const post = async (path: string, body: Record<string, unknown>, done: string) => {
    setBusy(true);
    let out = null;
    try {
      const res = await authedFetch(`${API}/${path}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
      out = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) setNotice("Per farlo devi prima accedere ad AEON con un account che può decidere.");
      else if (!res.ok) setNotice(typeof out.detail === "string" ? out.detail : `Non riuscito (${res.status}).`);
      else setNotice(out.written === false && done ? "Registrato solo in memoria: AEON è in sola lettura e non salva." : done);
      if (!res.ok) out = null;
    } catch {
      setNotice("Non riuscito: AEON non risponde.");
    }
    setBusy(false);
    return out;
  };
  /** What a person must add before the entry can enter the dictionary. */
  const lacks = (e: Entry): [string, string, [string, string][]] | null =>
    e.type === "PREDICATE_DEFINITION" && !e.data.predicate ? ["predicate", "Quale relazione esprime?", Object.values(predicates).map((p) => [p.id, p.label])]
      : (e.type === "LEXICAL_ENTRY" || e.type === "LEXICAL_SENSE") && !e.data.category ? ["category", "Che cos'è?", Object.entries(entries?.categories ?? {})] : null;
  const decide = async (e: Entry, wanted: string, done: string) => {
    const need = lacks(e);
    await post(`records/${e.id}/review`, { state: wanted, ...(need && missing[e.id] ? { changes: { [need[0]]: missing[e.id] } } : {}) }, done);
    await load();
  };
  const analyse = async () => { const out = text.trim() ? await post("analyze", { text }, "") : null; if (out) setSteps(out.steps); };
  const compare = async () => {
    if (!pair.a.trim() || !pair.b.trim()) return;
    const res = await authedFetch(`${API}/terms/${encodeURIComponent(pair.a.trim())}?other=${encodeURIComponent(pair.b.trim())}`);
    const r = res.ok ? (await res.json()).relation : null;
    setBetween(r ? `${r.relation_text}: ${r.reason}` : "Non riuscito.");
  };
  const survey = async () => {
    setBusy(true);
    const res = await authedFetch(`${API}/report?limit=5`).catch(() => null);
    if (res?.ok) setExisting(await res.json()); else setNotice("Il rapporto non è disponibile adesso.");
    setBusy(false);
  };

  if (!data) return <div className="p-6 text-sm text-gray-400" role="status">{error || "Carico il motore linguistico…"}</div>;
  const t = data.totals, a = t.analyses ?? {}, d = data.dictionary, waiting = d.learned.LEXICAL_CANDIDATE ?? 0;
  const older = data.evaluation.version && data.evaluation.version !== data.version;
  return (
    <div className="space-y-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">AEON Linguistic Intelligence</h2>
          <p className="text-xs text-gray-400">
            Come AEON legge una frase prima di imparare. Leggere bene non vuol dire che la frase sia vera: quello lo controlla la Qualità della conoscenza.
            {!data.gate_enabled && " Il motore è spento: le nuove relazioni entrano senza questa lettura."}
          </p>
        </div>
        <button type="button" className={button} disabled={busy || data.study.running} onClick={async () => { const o = await post("study", {}, ""); if (o) setNotice(o.started ? "Leggo i documenti in sottofondo: imparo le parole, il grafo non cambia." : "Nessun documento nuovo da leggere."); await load(); }}>
          {data.study.running ? `Leggo i documenti: ${n(data.study.done)} su ${n(data.study.total)}` : "Studia le parole dei documenti"}
        </button>
      </header>
      {(error || data.study.error || notice) && (
        <div role="status" className="sticky top-2 z-10 flex items-start justify-between gap-3 rounded-lg border border-amber-500/40 bg-dark-card px-3 py-2 text-xs text-gray-200 shadow-lg">
          <span>{error || data.study.error || notice}</span>
          {!error && !data.study.error && <button type="button" className="shrink-0 text-gray-400 underline underline-offset-2 hover:text-white" onClick={() => setNotice("")}>Chiudi</button>}
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="Parole lette" value={n(a.words ?? 0)} note={`${n(a.sentences ?? 0)} frasi, con questa versione del motore`} />
        <Tile label="Frasi con un'affermazione" value={share(a.sentences_read ?? 0, a.sentences ?? 0)} note={`${n(a.sentences_read ?? 0)} su ${n(a.sentences ?? 0)}`} />
        <Tile label="Relazioni lette" value={n(a.relations ?? 0)} note={`${n(a.relations_ready ?? 0)} chiare, le altre con un dubbio`} />
        <Tile label="Voci da decidere" value={n(waiting)} note="parole e sinonimi trovati nei testi" />
      </div>

      <Section title="Leggi una frase" note="I passaggi dal testo alla relazione. Premi una relazione per vedere le parole da cui viene. Provare non insegna nulla ad AEON.">
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void analyse(); }}>
          <textarea aria-label="Testo da leggere" rows={2} maxLength={20000} className={`${field} min-w-0 flex-1 basis-64`} value={text} onChange={(e) => setText(e.target.value)} />
          <button type="submit" className={button} disabled={busy}>Leggi</button>
        </form>
        {steps && <div className="mt-3 space-y-3">{steps.length === 0 ? <p className="text-xs text-gray-400">Nessuna frase.</p> : steps.map((s, i) => <Steps key={`${i}-${s.original}`} step={s} statuses={data.status_names} names={predicates} />)}</div>}
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section letter="A" title="Lingue riconosciute" note="Frasi per lingua. La grammatica si applica solo a italiano e inglese.">
          <Bars total={sum(t.languages)} rows={rowsOf(t.languages ?? {}, LANGUAGE)} />
        </Section>
        <Section letter="B" title="Analisi grammaticale" note="Che cosa sono i pezzi di testo, e come sono dette le affermazioni. Solo un fatto affermato può diventare conoscenza.">
          <div className="space-y-4">
            <Bars total={sum(t.segments)} rows={rowsOf(t.segments ?? {}, SEGMENT)} />
            <Bars total={sum(t.statuses)} rows={rowsOf(t.statuses ?? {}, data.status_names)} />
          </div>
        </Section>
        <Section letter="C" title="Forme base delle parole" note={`Parole ricondotte a una voce nota (programmi → programma). Il motore conosce ${n(d.lemmas.it ?? 0)} forme base italiane e ${n(d.lemmas.en ?? 0)} inglesi.`}>
          <Bars total={a.words ?? 0} rows={[{ key: "known", label: "Riconosciute", value: a.words_known ?? 0 }, { key: "guess", label: "Mai viste: la forma base è un'ipotesi", value: (a.words ?? 0) - (a.words_known ?? 0) }]} />
        </Section>
        <Section letter="D" title="Sinonimi" note={`${n(d.terms)} termini per ${n(d.senses)} significati. Due parole vicine per argomento non sono sinonimi.`}>
          <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void compare(); }}>
            <input aria-label="Primo termine" className={`${field} min-w-0 flex-1`} value={pair.a} onChange={(e) => setPair({ ...pair, a: e.target.value })} />
            <input aria-label="Secondo termine" className={`${field} min-w-0 flex-1`} value={pair.b} onChange={(e) => setPair({ ...pair, b: e.target.value })} />
            <button type="submit" className={button}>Che legame c&apos;è?</button>
          </form>
          {between && <p className="mt-2 text-xs text-gray-200" role="status">{between}</p>}
        </Section>
        <Section letter="E" title="Termini nuovi" note="Parole che il dizionario non conosce, incontrate almeno tre volte.">
          {data.unknown_words.length === 0 ? <p className="text-xs text-gray-400">Nessuna, per ora.</p> : (
            <ul className="flex flex-wrap gap-2 text-2xs">
              {data.unknown_words.slice(0, 24).map((w) => <li key={`${w.language}-${w.word}`} className="rounded-md border border-white/10 px-2 py-1 text-gray-300">{w.word} <span className="tabular-nums text-gray-400">{n(w.times)} volte, {n(w.documents)} documenti</span></li>)}
            </ul>
          )}
        </Section>
        <Section letter="F" title="Scelta del significato" note="Per ogni termine del dizionario incontrato: come si è capito quale significato avesse.">
          <Bars total={sum(t.meanings)} rows={rowsOf(t.meanings ?? {}, LEVEL)} />
        </Section>
        <Section letter="G" title="Termini collegati al grafo" note="Due nomi che si somigliano non vengono mai uniti da soli.">
          <Bars total={sum(t.entities)} rows={rowsOf(t.entities ?? {}, LINK)} />
        </Section>
        <Section letter="H" title="Relazioni normalizzate" note={`Le più frequenti, su un vocabolario controllato di ${n(d.predicates)}.`}>
          <Bars total={sum(t.predicates)} rows={Object.entries(t.predicates ?? {}).sort((x, y) => y[1] - x[1]).slice(0, 10).map(([k, v]) => ({ key: k, label: predicates[k]?.label ?? k, value: v, hint: predicates[k]?.definition }))} />
        </Section>
        <Section letter="I" title="Ambiguità" note="Quando il testo non basta, AEON lo dice e non sceglie.">
          <ul className="space-y-1 text-xs text-gray-300">
            {([["Significati lasciati aperti", t.meanings?.ambiguo], ["Pronomi e richiami senza un riferimento sicuro", t.references?.irrisolto], ["Nomi da confermare prima di collegarli", t.entities?.REVIEW_ENTITY_MATCH],
              ["Relazioni lette con un dubbio", (a.relations ?? 0) - (a.relations_ready ?? 0)]] as [string, number | undefined][]).map(([k, v]) => (
              <li key={k} className="flex justify-between gap-3"><span>{k}</span><span className="tabular-nums">{n(v ?? 0)}</span></li>
            ))}
          </ul>
        </Section>
        <Section letter="J" title="Errori grammaticali e di significato" note="Problemi trovati leggendo. Un testo con un problema non diventa conoscenza.">
          {sum(t.problems) === 0 ? <p className="text-xs text-gray-400">Nessuno, per ora.</p> : <Bars total={sum(t.problems)} rows={rowsOf(t.problems ?? {}, data.error_names)} />}
        </Section>
      </div>

      <Section letter="K" title="Voci del dizionario" note="AEON propone, una persona decide. Nulla viene cancellato: una voce ritirata resta nella storia.">
        <div className="mb-2 flex flex-wrap gap-2">
          <select aria-label="Stato delle voci" className={field} value={state} onChange={(e) => setState(e.target.value)}>
            {Object.entries(STATE).map(([k, v]) => <option key={k} value={k}>{v} ({n(d.learned[k] ?? 0)})</option>)}
          </select>
          <select aria-label="Tipo delle voci" className={field} value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">Tutti i tipi</option>
            {Object.entries(entries?.kinds ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <ul className="divide-y divide-white/5">
          {entries?.items.map((e) => (
            <li key={e.id} className="py-2.5 text-xs">
              <div className="text-gray-100"><span className="font-medium">{e.term}</span>{e.data.other && ` = ${e.data.other}`}{e.data.definition && `: ${e.data.definition}`}
                <span className="ml-2 text-2xs text-gray-500">{entries.kinds[e.type]}, {LANGUAGE[e.language]?.toLowerCase() ?? e.language}, {n(e.times)} {e.times === 1 ? "volta" : "volte"}</span></div>
              {e.examples[0] && <blockquote className="mt-1 border-l-2 border-white/10 pl-2 text-gray-400">«{e.examples[0].sentence}» <span className="break-words text-2xs text-gray-500">{e.examples[0].source}</span></blockquote>}
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {e.state !== "LEXICAL_VERIFIED" && lacks(e) && (
                  <select aria-label={`${lacks(e)![1]} ${e.term}`} className={field} value={missing[e.id] ?? ""} onChange={(x) => setMissing({ ...missing, [e.id]: x.target.value })}>
                    <option value="">{lacks(e)![1]}</option>
                    {lacks(e)![2].map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                )}
                {e.state !== "LEXICAL_VERIFIED" && <button type="button" className={button} disabled={busy || !!lacks(e) && !missing[e.id]} onClick={() => decide(e, "LEXICAL_VERIFIED", "Ora fa parte del dizionario.")}>È giusta</button>}
                {e.state !== "LEXICAL_DISPUTED" && <button type="button" className={button} disabled={busy} onClick={() => decide(e, "LEXICAL_DISPUTED", "Segnata come contestata.")}>Contesta</button>}
                {e.state !== "LEXICAL_DEPRECATED" && <button type="button" className={button} disabled={busy} onClick={() => decide(e, "LEXICAL_DEPRECATED", "Ritirata: resta nella storia.")}>Ritira</button>}
              </div>
            </li>
          ))}
        </ul>
        {entries && entries.total === 0 && <p className="text-xs text-gray-400">Nessuna voce in questo stato.</p>}
        {entries && entries.total > entries.items.length && <p className="mt-2 text-2xs text-gray-500">Mostrate {n(entries.items.length)} su {n(entries.total)}.</p>}
      </Section>

      <Section letter="L" title="Evoluzione del dizionario" note="Ogni decisione crea una versione. Tornare indietro ne crea una nuova: le altre restano.">
        {data.versions.length === 0 ? <p className="text-xs text-gray-400">Nessuna decisione ancora: vale il dizionario di partenza.</p> : (
          <ul className="space-y-2 text-xs text-gray-300">
            {data.versions.slice(-8).reverse().map((v, i) => (
              <li key={v.number} className="flex flex-wrap items-baseline justify-between gap-2">
                <span>Versione {v.number}, {when(v.at)}: {v.change} <span className="text-2xs text-gray-500">({v.by}, {n(v.verified)} voci verificate)</span></span>
                {i > 0 && <button type="button" className={button} disabled={busy} onClick={async () => { await post("rollback", { number: v.number }, `Dizionario riportato alla versione ${v.number}.`); await load(); }}>Torna a questa</button>}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section letter="M" title="Qualità delle analisi" note={data.evaluation.sentences ? `Su ${n(data.evaluation.sentences)} frasi annotate prima della misura da Claude, che ha scritto anche il motore, e mai usate per correggerlo (${data.evaluation.date}).${older ? " Misurata con la versione precedente del motore." : ""} Precisione: quanto di ciò che legge è giusto. Copertura: quanto trova di ciò che c'è.` : undefined}>
        <Quality data={data.evaluation} />
      </Section>

      <Section letter="N" title="Tempi di lettura" note={data.performance.words_per_second ? `${n(data.performance.words_per_second)} parole al secondo. Testi già letti e ripresi dalla memoria: ${share(data.performance.cache_share ?? 0, 1)}.` : "Nessun testo letto da quando AEON è acceso."}>
        <ul className="gap-x-8 text-xs text-gray-300 sm:columns-2">
          {Object.entries(data.performance.average_ms).map(([k, v]) => (
            <li key={k} className="flex justify-between gap-3 pb-1"><span>{STEP[k] ?? k}</span><span className="tabular-nums">{v.toFixed(1).replace(".", ",")} ms</span></li>
          ))}
        </ul>
      </Section>

      <Section title="La conoscenza che AEON ha già" note="Rilegge con la grammatica le relazioni già nel grafo. Sono solo proposte: non unisce, non corregge e non cancella nulla.">
        {!existing && <button type="button" className={button} disabled={busy} onClick={survey}>Rileggi il grafo</button>}
        {existing && (
          <div className="space-y-3 text-xs">
            <p className="text-gray-300">{n(existing.relations_read)} relazioni con una frase, {n(existing.nodes)} concetti.</p>
            {Object.entries(GROUP).filter(([k]) => existing.groups[k]?.total).map(([k, name]) => (
              <details key={k}>
                <summary className="cursor-pointer text-gray-200">{name}: {n(existing.groups[k].total)} <span className="text-2xs text-gray-500">{existing.groups[k].meaning}</span></summary>
                <ul className="mt-1 space-y-1.5 pl-3 text-gray-400">
                  {existing.groups[k].items.map((x, i) => (
                    <li key={i}>
                      {x.nodes ? `${x.nodes.join(" = ")}: ${x.definition}` : x.meanings ? `${x.node}: ${x.meanings.map((m) => m.definition).join(" / ")}` : <>
                        <span className="text-gray-200">{x.relation}</span>{x.reading && <> → {x.reading}</>}{x.why && <span className="text-2xs"> ({x.why})</span>}
                        <blockquote className="border-l-2 border-white/10 pl-2">«{x.sentence}»</blockquote></>}
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}
