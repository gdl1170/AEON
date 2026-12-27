import { useCallback, useState } from "react";
import { authedFetch } from "../lib/api";
import { useLiveRefresh } from "../lib/polling";
import { Bars, button, n, Section, Tile, when, type Counts } from "./PanelParts";

const API = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1/integrity`;
const REFRESH_MS = 10000;

interface Share { count: number; over: number; population: string }
interface CheckCount { passed: Share; failed: number; warnings: number; critical: boolean }
interface Overview {
  version: string; gate_enabled: boolean; answers: number; not_applicable: number; failed: number;
  outcomes: Record<string, Share>; claims: { supported: Share; removed: Share }; checks: Record<string, CheckCount>;
  last: { id: string; question: string; outcome: string; claims: number; supported: number; removed: number; at: number }[];
}
interface Claim { id: string; text: string; kind: string; supported: boolean; reason: string; evidence_ids: string[] }
interface Evidence { id: string; source: string; sentence: string; position: number | null; in_document: boolean; references: { expression: string; stands_for: string[] }[] }
interface Kind { known: boolean; count: number; examples: string[]; missing: string }
interface Measure { value: number | null; over: number | null; note?: string }
interface Report {
  query: string; outcome: string; answer: string; claims: Claim[]; removed: Claim[]; evidence: Evidence[];
  checks: { check_id: string; result: string; reason: string }[];
  trace: { n: number; type: string; premise: string; operation: string; result: string; status: string }[];
  dimensions: Record<string, Measure> & { knowledge?: Record<string, Kind> };
}
interface Census {
  relations_checked: number; relations_with_sentence: number; total: number; by_category: Counts; noise: Counts; documents: unknown[];
  anomalies: { id: string; severity: string; relation: string; problem: string; proposal: string; evidence: string; source: string }[];
}

const OUTCOME: Record<string, string> = {
  VERIFIED_RESPONSE: "Verificata", QUALIFIED_RESPONSE: "Con limiti dichiarati", RESPONSE_BLOCKED: "Non sostenuta: AEON dice che non lo sa", NOT_APPLICABLE: "Non afferma conoscenza",
};
export const CHECK: Record<string, string> = {
  QUERY_ALIGNMENT: "Risponde alla domanda", CONCEPT_RELEVANCE: "Usa i concetti giusti", EVIDENCE_SUPPORT: "Ogni affermazione ha una prova", RELATION_CORRECTNESS: "Relazioni corrette",
  REASONING_JUSTIFICATION: "Le conclusioni seguono", SOURCE_CONSISTENCY: "Fonti pertinenti", CONFIDENCE_COHERENCE: "Confidenza coerente", NOISE_CONTAMINATION: "Senza frammenti estranei",
  CONTRADICTION_CHECK: "Senza contraddizioni", COMPLETENESS: "Completa",
};
const RESULT: Record<string, string> = { PASS: "superato", FAIL: "non superato", WARNING: "con riserva", NOT_EVALUATED: "non valutato", INSUFFICIENT_EVIDENCE: "prove insufficienti" };
const CLAIM: Record<string, string> = {
  EXPLICIT_FACT: "detto dalla fonte", CONTEXTUAL_FACT: "detto dalla fonte, con il contesto", DEDUCED_FACT: "dedotto", INFERRED_INFORMATION: "solo ipotizzato", GENERAL_KNOWLEDGE: "conoscenza generale",
  UNKNOWN: "senza prova", DISPUTED: "contestato",
};
const STEP: Record<string, string> = {
  OBSERVATION: "Osservazione", RETRIEVAL: "Ricerca", EXTRACTION: "Estrazione", INTERPRETATION: "Interpretazione", DEDUCTION: "Deduzione", INDUCTION: "Induzione", ABDUCTION: "Ipotesi",
  VERIFICATION: "Verifica", CONTRADICTION_CHECK: "Ricerca di contraddizioni",
};
const MEASURE: Record<string, string> = {
  source_reliability: "Affidabilità delle fonti", extraction_quality: "Frasi ritrovate nel documento", linguistic: "Lettura della frase", disambiguation: "Scelta dei significati", relation: "Relazioni",
  evidence_quality: "Qualità delle prove", inference: "Deduzioni", context_completeness: "Contesto chiarito", answer: "Risposta",
};
const CATEGORY: Record<string, string> = {
  NOISE_EVIDENCE: "Prova che è solo un frammento di pagina", EXERCISE_EVIDENCE: "Prova che è un esercizio", UNRESOLVED_REFERENCE: "Frase che rimanda a qualcosa di non detto",
  CONTEXT_AVAILABLE: "Contesto che si può mostrare",
};
const tone = (r: string) => (r === "PASS" ? "text-green-400" : r === "FAIL" ? "text-red-400" : r === "NOT_EVALUATED" ? "text-gray-500" : "text-amber-300");
const of = (s: Share) => `${n(s.count)} su ${n(s.over)}`;

function Answer({ report }: { report: Report }) {
  const sources = Object.fromEntries(report.evidence.map((e) => [e.id, e]));
  const { knowledge, ...measures } = report.dimensions;
  return (
    <div className="mt-2 space-y-4 rounded-lg border border-white/10 p-3 text-xs text-gray-200">
      <div>
        <div className="mb-1 text-2xs uppercase tracking-wide text-gray-500">Affermazioni</div>
        {report.claims.length + report.removed.length === 0 && <p className="text-gray-500">Nessuna affermazione.</p>}
        <ul className="space-y-2">
          {[...report.claims, ...report.removed].map((c, i) => (
            <li key={i}>
              <span className={c.supported ? "text-green-400" : "text-red-400"}>{c.supported ? "sostenuta" : "tolta"}</span> · {c.text}
              <span className="text-2xs text-gray-500"> {CLAIM[c.kind] ?? c.kind}; {c.reason}</span>
              {c.evidence_ids.map((id) => sources[id]).filter(Boolean).map((e) => (
                <div key={e.id} className="mt-0.5 border-l border-white/15 pl-2 text-2xs text-gray-400">
                  «{e.sentence}» — {e.source}{e.position !== null && `, carattere ${n(e.position)}`}
                  {e.references.map((r, j) => <div key={j}>«{r.expression}»: {r.stands_for.length > 0 ? r.stands_for.join(" e ") : "non si riesce a stabilire"}</div>)}
                </div>
              ))}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <div className="mb-1 text-2xs uppercase tracking-wide text-gray-500">Controlli</div>
        <ul className="grid gap-1 sm:grid-cols-2">
          {report.checks.map((c) => <li key={c.check_id}><span className={tone(c.result)}>{RESULT[c.result] ?? c.result}</span> · {CHECK[c.check_id] ?? c.check_id}<div className="text-2xs text-gray-500">{c.reason}</div></li>)}
        </ul>
      </div>
      <div>
        <div className="mb-1 text-2xs uppercase tracking-wide text-gray-500">Passaggi</div>
        <ol className="space-y-1">
          {report.trace.map((s) => <li key={s.n}>{s.n}. {STEP[s.type] ?? s.type}: {s.operation} → {s.result}<div className="text-2xs text-gray-500">da: {s.premise}</div></li>)}
        </ol>
      </div>
      <div>
        <div className="mb-1 text-2xs uppercase tracking-wide text-gray-500">Misure, una per aspetto: non si sommano</div>
        <ul className="grid gap-1 sm:grid-cols-2">
          {Object.entries(measures).map(([k, m]) => (
            <li key={k}>{MEASURE[k] ?? k}: <span className="tabular-nums">{m.value === null ? "non misurabile qui" : m.value.toFixed(2).replace(".", ",")}</span>
              {m.over ? <span className="text-gray-500"> su {n(m.over)} casi</span> : null}<div className="text-2xs text-gray-500">{m.note}</div></li>
          ))}
        </ul>
      </div>
      {knowledge && (
        <div>
          <div className="mb-1 text-2xs uppercase tracking-wide text-gray-500">Che cosa AEON sa di questo argomento</div>
          <ul className="grid gap-1 sm:grid-cols-2">
            {Object.entries(knowledge).map(([k, d]) => <li key={k}>Conoscenza {k}: {d.known ? n(d.count) : "assente"}<div className="text-2xs text-gray-500">{d.known ? d.examples.join("; ") : d.missing}</div></li>)}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function IntegrityDashboard() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<{ id: string; report: Report | null; error: string } | null>(null);
  const [census, setCensus] = useState<Census | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await authedFetch(`${API}/overview`);
      if (!res.ok) throw new Error(res.status === 403 || res.status === 401 ? "Serve un accesso da poweruser." : `Errore ${res.status}`);
      setData(await res.json());
      setError("");
    } catch (e) { setError(e instanceof Error ? e.message : "Dati non disponibili"); }
  }, []);
  useLiveRefresh(load, REFRESH_MS);

  const show = async (id: string) => {
    if (open?.id === id) { setOpen(null); return; }
    setOpen({ id, report: null, error: "" });
    const res = await authedFetch(`${API}/answers/${encodeURIComponent(id)}`).catch(() => null);
    const report = res?.ok ? await res.json() : null;
    setOpen({ id, report, error: report ? "" : "Dettagli non più disponibili." });
  };
  const inspect = async () => {
    setBusy(true);
    const res = await authedFetch(`${API}/census`).catch(() => null);
    if (res?.ok) setCensus(await res.json()); else setError("L'esame non è riuscito.");
    setBusy(false);
  };

  if (!data) return <div className="p-6 text-sm text-gray-400">{error || "Caricamento…"}</div>;
  const judged = Object.values(data.outcomes)[0]?.over ?? 0;
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-4 sm:p-6">
      <header>
        <h2 className="text-lg font-semibold text-white">AEON Reasoning &amp; Evidence Quality</h2>
        <p className="text-xs text-gray-400">Ogni risposta viene divisa in affermazioni e ogni affermazione confrontata con la frase da cui viene. I numeri partono dall&apos;ultimo avvio di AEON.</p>
        {!data.gate_enabled && <p className="mt-1 text-xs text-amber-300">Il controllo è spento: si accende con AEON_ANSWER_GATE=1.</p>}
        {error && <p role="alert" className="mt-1 text-xs text-red-400">{error}</p>}
      </header>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile label="Risposte controllate" value={n(judged)} note={`${n(data.not_applicable)} altre non affermano conoscenza (saluti, dati su AEON)`} />
        <Tile label="Affermazioni sostenute" value={of(data.claims.supported)} note="hanno una frase letta che le dice" />
        <Tile label="Affermazioni tolte" value={of(data.claims.removed)} note="nessuna fonte le sosteneva" />
      </div>
      {data.failed > 0 && <p className="text-xs text-red-400">In {n(data.failed)} risposte il controllo non è riuscito: la chat lo dice.</p>}
      <Section title="Esito delle risposte">
        <Bars total={judged} rows={Object.entries(data.outcomes).map(([k, s]) => ({ key: k, label: OUTCOME[k] ?? k, value: s.count }))} />
      </Section>
      <Section title="I dieci controlli" note="Prima delle correzioni: quante volte ciascuno è superato, sulle risposte in cui si può fare.">
        <ul className="grid gap-2 text-xs sm:grid-cols-2">
          {Object.entries(data.checks).map(([k, c]) => (
            <li key={k} className="flex items-baseline justify-between gap-3">
              <span className="text-gray-300">{CHECK[k] ?? k}{c.critical && <span className="text-2xs text-gray-500"> · blocca la risposta</span>}</span>
              <span className="shrink-0 tabular-nums text-gray-200">{c.passed.over > 0 ? of(c.passed) : "mai fatto"}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Ultime risposte">
        {data.last.length === 0 && <p className="text-xs text-gray-400">Nessuna risposta da quando AEON è acceso.</p>}
        <ul className="space-y-2">
          {data.last.map((a) => (
            <li key={a.id}>
              <button type="button" className="w-full text-left text-xs text-gray-200 hover:text-white" aria-expanded={open?.id === a.id} onClick={() => show(a.id)}>
                {a.question} <span className="text-2xs text-gray-500">{OUTCOME[a.outcome] ?? a.outcome} · {n(a.supported)} su {n(a.claims)} sostenute{a.removed > 0 && ` · ${n(a.removed)} tolte`} · {when(a.at)}</span>
              </button>
              {open?.id === a.id && (open.report ? <Answer report={open.report} /> : <p className="mt-1 text-2xs text-gray-400">{open.error || "Caricamento…"}</p>)}
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Conoscenza già acquisita" note="Cerca prove che sono frammenti o esercizi e frasi che rimandano ad altro. Legge soltanto: non cambia nulla.">
        <button type="button" className={button} disabled={busy} onClick={inspect}>{busy ? "Esame in corso…" : "Esamina ora"}</button>
        {census && (
          <div className="mt-3 space-y-3">
            <p className="text-xs text-gray-300">{n(census.total)} da rivedere su {n(census.relations_with_sentence)} relazioni con una frase ({n(census.relations_checked)} in tutto), in {n(census.documents.length)} documenti.</p>
            <Bars total={census.relations_with_sentence} rows={Object.entries(census.by_category).map(([k, v]) => ({ key: k, label: CATEGORY[k] ?? k, value: v }))} />
            <ul className="max-h-96 space-y-2 overflow-y-auto text-xs text-gray-300">
              {census.anomalies.slice(0, 100).map((a) => <li key={a.id}>{a.relation} <span className="text-2xs text-gray-500">gravità {a.severity}: {a.problem}. Proposta: {a.proposal}.</span><div className="text-2xs text-gray-500">«{a.evidence}» — {a.source}</div></li>)}
            </ul>
            {census.anomalies.length > 100 && <p className="text-2xs text-gray-500">Mostrate le prime 100 di {n(census.total)}.</p>}
          </div>
        )}
      </Section>
    </div>
  );
}
