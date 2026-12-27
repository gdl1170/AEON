import { useCallback, useState } from "react";
import { authedFetch } from "../lib/api";
import { useLiveRefresh } from "../lib/polling";
import { Bars, button, field, n, rowsOf, Section, share, Tile, when, type Counts } from "./PanelParts";

const API = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1/quality`;
const REFRESH_MS = 15000;
const PAGE = 10;

interface Metric {
  id: string; name: string; numerator: number | null; denominator: number | null; percent: number | null;
  unit: string; rule: string; excluded: string; limits: string; period: string; kind_label: string;
}
interface Ability {
  id: string; name: string; measured: boolean; right: number | null; total: number | null; percent: number | null;
  range: [number, number] | null; kind_label: string; how: string; limits: string; measured_on: string | null;
}
interface Anomaly {
  id: string; category: string; name: string; severity: string; item: string; text: string; reason: string;
  evidence: string; source: string; module: string; status: string;
  proposal: { text: string } | null;
}
interface Conflict {
  id: string; kind_label: string; subject: string; reason: string; claims: string[]; sources: string[]; state: string;
}
interface Overview {
  taken_at: number; gate_enabled: boolean; ledger_error: string | null; durable?: boolean;
  general: { concepts: number; relations: number; active_relations: number; documents: number; copied_documents: number };
  concepts: {
    total: number; by_state: Counts; own_evidence: number; relation_evidence_only: number; no_evidence: number;
    by_type: Counts; by_certainty: Counts; by_admission: Counts;
  };
  relations: {
    total: number; active: number; checked: number; valid: number; by_state: Counts; by_verdict: Counts; evidence: Counts;
    checks: Record<string, Counts>; by_source: Counts; by_predicate: Counts;
  };
  conflicts: { open: number; by_state: Counts; by_kind: Counts };
  observations: {
    by_class: Counts; candidates_met_again: number; without_a_recorded_source: number; copied_documents: string[]; rule: string;
  };
  metrics: Metric[]; abilities: Ability[];
  components: { name: string; holds: string; counts_as_knowledge: string }[];
  review: { open: number; by_severity: Counts; by_category: { category: string; name: string; severity: string; count: number }[] };
  trend: { at: number; metrics: Record<string, [number, number]>; concepts: Counts; relations: Counts }[];
  states: Record<string, string>;
  types: Record<string, string>;
}
interface Card {
  label: string; state_meaning: string; definition: { text: string; source: string } | null;
  category: { type: string; certainty: string; domain: string }; function: { text: string }[];
  relations: { id: string; text: string; evidence: string }[];
  to_review: { id: string }[]; ambiguity: string[]; missing: string[]; problems: string[];
}

const STATE: Record<string, string> = {
  OBSERVED: "Osservate", EXTRACTED: "Estratte", CONTEXTUALIZED: "Con contesto chiaro", EVIDENCE_VERIFIED: "Evidenza verificata",
  SEMANTICALLY_VALIDATED: "Significato controllato", INDEPENDENTLY_CORROBORATED: "Confermate da altri",
  ACQUIRED: "Acquisite", CONSOLIDATED: "Consolidate", DISPUTED: "Contestate", DEPRECATED: "Superate",
};
const CONCEPT_STATE: Record<string, string> = {
  ...STATE, OBSERVED: "Osservati", EXTRACTED: "Estratti", INDEPENDENTLY_CORROBORATED: "Confermati da altri",
  ACQUIRED: "Acquisiti", CONSOLIDATED: "Consolidati", DISPUTED: "Contestati", DEPRECATED: "Superati",
};
const EVIDENCE: Record<string, string> = {
  exact: "Frase identica nel documento", normalized: "Frase nel documento, a meno di a capo e maiuscole",
  not_found: "Frase non trovata nel documento", unverifiable: "Testo della fonte non conservato",
  generated: "Solo una descrizione scritta da AEON", missing: "Nessuna frase registrata",
};
const CHECK: Record<string, string> = {
  subject: "Soggetto", object: "Oggetto", predicate: "Relazione", direction: "Verso", types: "Tipi dei due termini",
  context: "Contesto della frase", evidence: "Presenza di una frase", source: "Frase nel documento", coherence: "Legame tra i termini",
  contradictions: "Assenza di conflitti",
};
const OBSERVED_AGAIN: Record<string, string> = {
  SAME_SOURCE_REOBSERVATION: "Stessa fonte riletta", INDEPENDENT_SOURCE_CORROBORATION: "Conferma da una fonte indipendente",
  DERIVED_SOURCE: "Stesse parole copiate", DUPLICATE_CONTENT: "Stesso libro con un altro nome", CONFLICTING_EVIDENCE: "Dice il contrario",
};
const SOURCE: Record<string, string> = {
  file: "File", document: "Documento", web: "Web", database: "Database", experiment: "Esperimento", system: "Sistema",
  technical: "Un produttore interno di AEON", none: "Nessuna",
};
const SEVERITY: Record<string, { label: string; dot: string }> = {
  CRITICAL: { label: "Grave", dot: "bg-red-500" }, HIGH: { label: "Importante", dot: "bg-orange-500" },
  MEDIUM: { label: "Media", dot: "bg-amber-400" }, LOW: { label: "Lieve", dot: "bg-gray-500" },
};
const CONFLICT_STATE: Record<string, string> = {
  DETECTED: "Rilevato", UNDER_REVIEW: "In revisione", RESOLVED: "Risolto", UNRESOLVED: "Non risolto", SUPERSEDED: "Superato",
};
const STATUS: Record<string, string> = {
  to_review: "da rivedere", in_review: "in revisione", confirmed: "confermata", rejected: "respinta", reopened: "riaperta",
  corrected: "corretta",
};

function Abilities({ items }: { items: Ability[] }) {
  return (
    <ul className="grid gap-x-6 gap-y-3 md:grid-cols-2">
      {items.map((a) => (
        <li key={a.id}>
          <div className="flex items-baseline justify-between gap-3 text-xs">
            <span className="text-gray-300">{a.name}</span>
            <span className={`shrink-0 tabular-nums ${a.measured ? "text-gray-200" : "italic text-gray-500"}`}>
              {a.measured ? `${n(a.right!)} su ${n(a.total!)} · ${share(a.right!, a.total!)}` : "non misurato"}
            </span>
          </div>
          <div className="relative mt-2 h-2" title={a.range ? `valore vero tra ${a.range[0]}% e ${a.range[1]}%` : undefined}>
            <div className="absolute inset-x-0 top-1/2 h-px bg-white/10" />
            {a.range && (
              <div className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded bg-primary/50"
                style={{ left: `${a.range[0]}%`, width: `${Math.max(0.5, a.range[1] - a.range[0])}%` }} />
            )}
            {a.measured && (
              <div className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary" style={{ left: `${a.percent}%` }} />
            )}
          </div>
          <div className="mt-1 text-2xs text-gray-500">
            {a.measured ? `${a.kind_label}${a.measured_on ? `, ${a.measured_on}` : ""}: ${a.how}` : "nessun caso di prova"}
          </div>
        </li>
      ))}
    </ul>
  );
}

function Trend({ points }: { points: Overview["trend"] }) {
  if (points.length < 2) return <p className="text-xs text-gray-400">Serve almeno un secondo controllo per vedere un andamento.</p>;
  const last = points.slice(-12);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[36rem] text-left text-xs">
        <thead className="text-2xs text-gray-500">
          <tr><th className="py-1 pr-3 font-normal">Controllo</th><th className="pr-3 font-normal">Relazioni che reggono</th>
            <th className="pr-3 font-normal">Relazioni consolidate</th><th className="font-normal">Concetti consolidati</th></tr>
        </thead>
        <tbody className="tabular-nums text-gray-300">
          {last.map((p) => (
            <tr key={p.at} className="border-t border-white/5">
              <td className="py-1 pr-3">{when(p.at)}</td>
              <td className="pr-3">{n(p.metrics.E[0])} su {n(p.metrics.E[1])} · {share(p.metrics.E[0], p.metrics.E[1])}</td>
              <td className="pr-3">{n(p.relations.CONSOLIDATED ?? 0)}</td>
              <td>{n(p.concepts.CONSOLIDATED ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function QualityDashboard() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState({ status: "open", severity: "", category: "", page: 0 });
  const [found, setFound] = useState<{ total: number; items: Anomaly[] } | null>(null);
  const [conflicts, setConflicts] = useState<Conflict[]>([]);
  const [wanted, setWanted] = useState("");
  const [card, setCard] = useState<Card | null | "missing">(null);

  const load = useCallback(async () => {
    try {
      const res = await authedFetch(`${API}/overview`);
      if (res.status === 404) {
        setError("L'AEON in esecuzione è più vecchio di questo pannello: riavvialo per vedere i controlli.");
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      setData(await res.json());
      setError("");
      const query = new URLSearchParams({
        status: filter.status, severity: filter.severity, category: filter.category, limit: String(PAGE), offset: String(filter.page * PAGE),
      });
      const [list, clashes] = await Promise.all([authedFetch(`${API}/anomalies?${query}`), authedFetch(`${API}/conflicts`)]);
      if (list.ok) setFound(await list.json());
      if (clashes.ok) setConflicts((await clashes.json()).items);
    } catch {
      setError("I controlli non sono raggiungibili adesso. I valori mostrati, se ci sono, sono gli ultimi ricevuti.");
    }
  }, [filter]);
  useLiveRefresh(load, REFRESH_MS, [filter]);

  const send = async (path: string, body: Record<string, string>, done: string) => {
    setBusy(true);
    try {
      const res = await authedFetch(`${API}/${path}`, {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
      });
      const out = await res.json().catch(() => ({}));
      if (res.status === 401) setNotice("Per decidere devi prima accedere ad AEON.");
      else if (!res.ok) setNotice(out.detail || `Non riuscito (${res.status}).`);
      else if (out.written === false && out.reason !== "unchanged") setNotice("Registrato solo in memoria: AEON è in sola lettura e non salva.");
      else if (body.decision === "confirmed" && out.state) setNotice(out.state === "validated"
        ? "Confermata: ora è nel grafo." : "Segnata come giusta, ma un altro controllo la tiene ancora fuori dal grafo.");
      else setNotice(out.corrected === false ? "La correzione non è stata accettata dal controllo: resta da rivedere." : done);
      await load();
    } catch {
      setNotice("Non riuscito: AEON non risponde.");
    }
    setBusy(false);
  };
  const decide = (a: Anomaly, decision: string, done: string) =>
    send(`items/${encodeURIComponent(a.item)}/review`, { decision }, done);
  const search = async () => {
    if (!wanted.trim()) return;
    const res = await authedFetch(`${API}/concepts/${encodeURIComponent(wanted.trim())}`);
    setCard(res.ok ? await res.json() : "missing");
  };

  if (!data) {
    return <div className="p-6 text-sm text-gray-400" role="status">{error || "Controllo la conoscenza… la prima volta può richiedere una decina di secondi."}</div>;
  }
  const { general: g, concepts: c, relations: r, observations: o } = data;
  const pages = found ? Math.max(1, Math.ceil(found.total / PAGE)) : 1;
  return (
    <div className="space-y-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">Cognitive Quality &amp; Knowledge Integrity</h2>
          <p className="text-xs text-gray-400">
            Quanto vale la conoscenza di AEON, e perché. Essere nel grafo non vuol dire essere vero. Controllo del {when(data.taken_at)}.
          </p>
        </div>
        <button type="button" className={button} disabled={busy} onClick={() => send("census", {}, "Controllo registrato.")}>Registra il controllo</button>
      </header>
      {(error || data.ledger_error || notice) && (
        <p role="status" className="sticky top-2 z-10 rounded-lg border border-amber-500/40 bg-dark-card px-3 py-2 text-xs text-gray-200 shadow-lg">
          {error || data.ledger_error || notice}
        </p>
      )}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile label="A. Concetti nel grafo" value={n(g.concepts)} note="non si sommano alle relazioni" />
        <Tile label="A. Relazioni nel grafo" value={n(g.relations)} note={`${n(r.valid)} reggono ai controlli`} />
        <Tile label="A. Documenti diversi" value={n(g.documents)} note={g.copied_documents ? `copie in più, non contate: ${n(g.copied_documents)}` : "nessuna copia in più"} />
        <Tile label="A. Voci da rivedere" value={n(data.review.open)} note={data.gate_enabled
          ? "le relazioni dubbie nuove attendono una persona" : "controllo in ingresso spento"} />
      </div>

      <Section title="Misure" note="Ogni percentuale dice su che cosa è calcolata.">
        <ul className="divide-y divide-white/5">
          {data.metrics.map((m) => (
            <li key={m.id} className="py-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
                <span className="text-gray-200">{m.name}</span>
                <span className="tabular-nums text-white">
                  {m.denominator && m.numerator !== null ? `${n(m.numerator)} su ${n(m.denominator)} · ${share(m.numerator, m.denominator)}` : "non misurabile"}
                </span>
              </div>
              <div className="text-2xs text-gray-500">
                {m.rule}. Escluse: {m.excluded}. {m.kind_label}, {m.period}.{m.limits && ` Limite: ${m.limits}.`}
              </div>
            </li>
          ))}
        </ul>
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section letter="B" title="Concetti per stato" note={`Su ${n(c.total)} concetti`}>
          <Bars total={c.total} rows={rowsOf(c.by_state, CONCEPT_STATE, data.states)} />
        </Section>
        <Section letter="C" title="Relazioni per stato" note={`Su ${n(r.total)} relazioni`}>
          <Bars total={r.total} rows={rowsOf(r.by_state, STATE, data.states)} />
        </Section>
        <Section letter="D" title="Qualità dell'evidenza" note={`Su ${n(r.active)} relazioni attive. Non verificabile non vuol dire falsa.`}>
          <Bars total={r.active} rows={rowsOf(r.evidence, EVIDENCE)} />
        </Section>
        <Section letter="E" title="Provenienza" note="Chi ha ammesso un concetto non è una prova del concetto.">
          <div className="space-y-4">
            <Bars total={r.active} rows={rowsOf(r.by_source, SOURCE).map((x) => ({ ...x, label: `Relazioni da: ${x.label}` }))} />
            <Bars total={c.total} rows={[
              { key: "own", label: "Concetti con una frase propria", value: c.own_evidence },
              { key: "only", label: "Concetti citati solo in relazioni", value: c.relation_evidence_only },
              { key: "none", label: "Concetti senza alcuna frase", value: c.no_evidence }]} />
          </div>
        </Section>
        <Section letter="F" title="Qualità semantica" note={`I dieci controlli, uno per uno, su ${n(r.checked)} relazioni lette in una frase. La barra mostra quante si fermano lì.`}>
          <Bars total={r.checked} rows={Object.keys(CHECK).map((k) => ({
            key: k, label: CHECK[k], value: r.checks[k]?.failed ?? 0,
            hint: r.checks[k]?.not_checked ? `${n(r.checks[k].not_checked)} non controllabili` : undefined }))} />
        </Section>
        <Section title="Tipi dei concetti" note={`${n(c.by_certainty.provisional ?? 0)} sono provvisori, ${n(c.by_certainty.unknown ?? 0)} non detti da alcuna fonte.`}>
          <ul className="flex flex-wrap gap-2 text-2xs">
            {Object.entries(c.by_type).map(([k, v]) => (
              <li key={k} className="rounded-md border border-white/10 px-2 py-1 text-gray-300">{data.types[k] ?? k} <span className="tabular-nums text-gray-400">{n(v)}</span></li>
            ))}
          </ul>
        </Section>
        <Section letter="G · I" title="Conferme e duplicati" note={o.rule}>
          <ul className="space-y-1 text-xs text-gray-300">
            {Object.keys(OBSERVED_AGAIN).map((k) => (
              <li key={k} className="flex justify-between gap-3"><span>{OBSERVED_AGAIN[k]}</span><span className="tabular-nums">{n(o.by_class[k] ?? 0)}</span></li>
            ))}
            <li className="flex justify-between gap-3 text-gray-400"><span>Riletture più vecchie, senza la fonte registrata</span><span className="tabular-nums">{n(o.without_a_recorded_source)}</span></li>
            <li className="flex justify-between gap-3"><span>Concetti forse doppi, da unire solo a mano</span><span className="tabular-nums">{n(data.review.by_category.find((k) => k.category === "duplicate_concept")?.count ?? 0)}</span></li>
          </ul>
        </Section>
        <Section letter="H" title="Contraddizioni" note={`${n(data.conflicts.open)} aperte. Nessuna versione viene cancellata.`}>
          {conflicts.length === 0 && <p className="text-xs text-gray-400">Nessuna contraddizione dimostrabile con le regole attuali.</p>}
          <ul className="space-y-3">
            {conflicts.slice(0, 8).map((x) => (
              <li key={x.id} className="text-xs">
                <div className="text-gray-200">{x.kind_label}: {x.claims.join(" / ")}</div>
                <div className="text-2xs text-gray-400">{x.reason}. {CONFLICT_STATE[x.state] ?? x.state}.</div>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {["UNDER_REVIEW", "RESOLVED", "UNRESOLVED"].filter((s) => s !== x.state).map((s) => (
                    <button key={s} type="button" className={button} disabled={busy}
                      onClick={() => send(`conflicts/${x.id}`, { state: s }, `Conflitto: ${CONFLICT_STATE[s].toLowerCase()}.`)}>{CONFLICT_STATE[s]}</button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <Section letter="J" title="Da rivedere" note="Nulla viene corretto o cancellato da solo. La vecchia versione resta sempre.">
        <div className="mb-3 flex flex-wrap gap-2">
          <select aria-label="Stato" className={field} value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value, page: 0 })}>
            <option value="open">Ancora da decidere</option>
            <option value="decided">Già decise</option>
          </select>
          <select aria-label="Gravità" className={field} value={filter.severity} onChange={(e) => setFilter({ ...filter, severity: e.target.value, page: 0 })}>
            <option value="">Tutte le gravità</option>
            {Object.entries(SEVERITY).map(([k, s]) => <option key={k} value={k}>{s.label} ({n(data.review.by_severity[k] ?? 0)})</option>)}
          </select>
          <select aria-label="Problema" className={field} value={filter.category} onChange={(e) => setFilter({ ...filter, category: e.target.value, page: 0 })}>
            <option value="">Tutti i problemi</option>
            {data.review.by_category.map((k) => <option key={k.category} value={k.category}>{k.name} ({n(k.count)})</option>)}
          </select>
        </div>
        <ul className="divide-y divide-white/5">
          {found?.items.map((a) => (
            <li key={a.id} className="py-3 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${SEVERITY[a.severity]?.dot}`} aria-hidden="true" />
                <span className="text-2xs text-gray-400">{SEVERITY[a.severity]?.label}</span>
                <span className="font-medium text-gray-100">{a.text}</span>
                <span className="text-2xs text-gray-500">{STATUS[a.status] ?? a.status}</span>
              </div>
              <div className="mt-1 text-gray-300">{a.reason}</div>
              {a.evidence && <blockquote className="mt-1 border-l-2 border-white/10 pl-2 text-gray-400">«{a.evidence}»</blockquote>}
              {a.source && <div className="mt-0.5 break-words text-2xs text-gray-500">{a.source}</div>}
              {a.proposal && <div className="mt-1 text-gray-300">Correzione proposta dalla frase: {a.proposal.text}</div>}
              <div className="mt-2 flex flex-wrap gap-1.5">
                <button type="button" className={button} disabled={busy} onClick={() => decide(a, "confirmed", "Segnata come giusta.")}>È giusta</button>
                <button type="button" className={button} disabled={busy} onClick={() => decide(a, "rejected", "Segnata come sbagliata: resta nella cronologia.")}>È sbagliata</button>
                <button type="button" className={button} disabled={busy} onClick={() => decide(a, "in_review", "Messa in revisione.")}>In revisione</button>
                {a.proposal && (
                  <button type="button" className={button} disabled={busy}
                    onClick={() => send(`items/${encodeURIComponent(a.item)}/correct`, {}, "Correzione inviata: la vecchia versione è segnata come superata.")}>Applica la correzione</button>
                )}
              </div>
            </li>
          ))}
        </ul>
        {found && found.total === 0 && <p className="text-xs text-gray-400">Nessuna voce con questi filtri.</p>}
        {found && found.total > PAGE && (
          <div className="mt-3 flex items-center gap-3 text-xs text-gray-400">
            <button type="button" className={button} disabled={filter.page === 0} onClick={() => setFilter({ ...filter, page: filter.page - 1 })}>Indietro</button>
            <span className="tabular-nums">Pagina {filter.page + 1} di {pages}</span>
            <button type="button" className={button} disabled={filter.page + 1 >= pages} onClick={() => setFilter({ ...filter, page: filter.page + 1 })}>Avanti</button>
          </div>
        )}
      </Section>

      <Section letter="K" title="Capacità misurate" note="Ognuna per conto suo. Il punto è la misura, la linea l'intervallo in cui cade il valore vero. Nessuna dice quanto AEON è intelligente.">
        <Abilities items={data.abilities} />
      </Section>
      <Section letter="L" title="Andamento nel tempo"><Trend points={data.trend} /></Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Scheda di un concetto">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void search(); }}>
            <input aria-label="Nome del concetto" className={`${field} flex-1`} value={wanted} onChange={(e) => setWanted(e.target.value)} placeholder="per esempio Python" />
            <button type="submit" className={button}>Cerca</button>
          </form>
          {card === "missing" && <p className="mt-3 text-xs text-gray-400">Questo concetto non è nel grafo.</p>}
          {card && card !== "missing" && (
            <div className="mt-3 space-y-2 text-xs text-gray-300">
              <div className="font-medium text-gray-100">{card.label} <span className="text-2xs font-normal text-gray-400">{card.category.type} ({card.category.certainty === "unknown" ? "nessuna fonte lo dice" : card.category.certainty === "provisional" ? "provvisorio" : "detto dalle fonti"}) · {card.category.domain} (provvisorio)</span></div>
              <div>{card.definition ? <>«{card.definition.text}» <span className="text-2xs text-gray-500">{card.definition.source}</span></> : "Nessuna frase controllata lo definisce."}</div>
              <div className="text-gray-400">{card.state_meaning}. {n(card.relations.length)} relazioni controllate, {n(card.to_review.length)} da rivedere.</div>
              <ul className="list-disc space-y-1 pl-4">{card.relations.slice(0, 6).map((x) => <li key={x.id} title={x.evidence}>{x.text}</li>)}</ul>
              {card.ambiguity.map((x) => <div key={x} className="text-gray-300">Ambiguo: {x}</div>)}
              {card.missing.length > 0 && <div className="text-2xs text-gray-500">Manca: {card.missing.join(", ")}.</div>}
            </div>
          )}
        </Section>
        <Section title="Che cosa conta come conoscenza">
          <ul className="space-y-2 text-xs">
            {data.components.map((x) => (
              <li key={x.name}><span className="text-gray-200">{x.name}</span> <span className="text-gray-400">{x.holds}. Conoscenza: {x.counts_as_knowledge}.</span></li>
            ))}
          </ul>
        </Section>
      </div>
    </div>
  );
}
