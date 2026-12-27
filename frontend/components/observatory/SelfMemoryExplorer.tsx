import React, { useCallback, useEffect, useState } from "react";
import { visibleInterval } from "../../lib/polling";
import { authedFetch } from "../../lib/api";

interface SelfMemoryRow {
  name: string;
  type: string;
  definition: string;
  tier: "candidate" | "short_term" | "long_term";
  consolidation: number;
  connections: number;
  uses: number;
  verified: boolean;
  first_learned: number;
  last_updated: number;
}

interface ConceptDetail {
  name: string;
  exists: boolean;
  knowledge_level: number;
  tier: string;
  definition: string;
  category: string;
  connected_concepts: string[];
  relations: { target: string; relation_type: string; confidence: number }[];
  code_examples: string[];
  examples: string[];
  documents: string[];
  conversations: number;
  experiences: number;
  reasonings: string[];
  procedures: string[];
  first_learned: number;
  last_updated: number;
  consolidation: number;
  connections: number;
  uses: number;
  verified: boolean;
}

const TIER_COLOR: Record<string, string> = {
  candidate: "bg-amber-900/60 text-amber-300",
  short_term: "bg-sky-900/60 text-sky-300",
  long_term: "bg-emerald-900/60 text-emerald-300",
};

const TIER_LABEL: Record<string, string> = {
  candidate: "Candidata",
  short_term: "Breve termine",
  long_term: "Lungo termine",
};

function fmtDate(ts: number): string {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString("it-IT", {
    day: "2-digit", month: "2-digit", year: "numeric",
  });
}

const SelfMemoryExplorer: React.FC = () => {
  const [rows, setRows] = useState<SelfMemoryRow[]>([]);
  const [total, setTotal] = useState(0);
  const [tierStats, setTierStats] = useState<Record<string, number>>({});
  const [query, setQuery] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<ConceptDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const fetchMemory = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (tierFilter) params.set("tier", tierFilter);
      if (query.trim()) params.set("q", query.trim());
      const res = await authedFetch(`/api/v1/knowledge/self-memory?${params.toString()}`);
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      setRows(data.self_memory || []);
      setTotal(data.total || 0);
      setTierStats(data.tiers?.tiers || {});
    } catch {
      // Keep the last rows: a failed refresh is not an empty memory.
    }
    setLoading(false);
  }, [tierFilter, query]);

  useEffect(() => {
    const timer = setTimeout(fetchMemory, 250);
    return () => clearTimeout(timer);
  }, [fetchMemory]);

  // Memory tiers keep changing while the panel is open (consolidation,
  // new episodes): follow them without waiting for a filter change.
  useEffect(() => {
    const id = visibleInterval(fetchMemory, 8000);
    return () => clearInterval(id);
  }, [fetchMemory]);

  const openConcept = async (name: string) => {
    setSelected(null);
    setDetailLoading(true);
    try {
      const res = await authedFetch(`/api/v1/knowledge/concepts/${encodeURIComponent(name)}`);
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      setSelected(data.concept || null);
    } catch {
      setSelected(null);
    }
    setDetailLoading(false);
  };

  return (
    <div className="p-4 sm:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-fuchsia-600 flex items-center justify-center text-sm font-bold">S</div>
          <div>
            <h1 className="text-xl font-bold">Self Memory</h1>
            <p className="text-xs text-gray-400">Self-Model — Autobiography — Identity</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-2">
          <span className="text-xs text-gray-400">{total} concetti appresi</span>
          {["candidate", "short_term", "long_term"].map((t) => (
            <button
              key={t}
              onClick={() => setTierFilter(tierFilter === t ? "" : t)}
              className={`text-xs px-2 py-1 rounded-full transition-colors ${
                tierFilter === t ? TIER_COLOR[t] + " ring-1 ring-white/20"
                : "bg-gray-800 text-gray-400 hover:bg-gray-700"
              }`}
            >
              {TIER_LABEL[t]}: {tierStats[t] ?? 0}
            </button>
          ))}
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${rows.length > 0 ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{rows.length > 0 ? `${rows.length} concetti` : 'Nessun concetto'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchMemory} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="space-y-4">
      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Cerca un concetto… (es. Python)"
        className="w-full max-w-md px-3 py-2 rounded-lg bg-gray-800/60 border border-gray-700/60 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500/50"
      />

      {loading && rows.length === 0 ? (
        <p className="text-sm text-gray-500">Caricamento…</p>
      ) : rows.length === 0 ? (
        <div className="text-center text-gray-500 py-10">
          <p>Nessun concetto in memoria.</p>
          <p className="text-xs mt-2">
            Carica documenti nella scheda File: AEON estrae concetti, relazioni e definizioni
            nel Knowledge Graph.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {rows.map((row) => (
            <button
              key={row.name}
              onClick={() => openConcept(row.name)}
              className="text-left bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 hover:border-blue-500/50 hover:bg-gray-800/70 transition-colors"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium text-white truncate">{row.name}</span>
                <span className={`text-2xs px-2 py-0.5 rounded-full ${TIER_COLOR[row.tier]}`}>
                  {TIER_LABEL[row.tier]}
                </span>
              </div>
              <div className="flex items-center gap-3 text-xs text-gray-400">
                <div className="flex-1 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full ${
                      row.tier === "long_term" ? "bg-emerald-500"
                      : row.tier === "short_term" ? "bg-sky-500" : "bg-amber-500"
                    }`}
                    style={{ width: `${Math.min(100, row.consolidation)}%` }}
                  />
                </div>
                <span className="text-white">{row.consolidation.toFixed(0)}%</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-2xs text-gray-500">
                <span>{row.connections} connessioni</span>
                <span>{row.uses} usi</span>
                {row.verified && <span className="text-emerald-400">✓ verificato</span>}
                <span>appreso: {fmtDate(row.first_learned)}</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {(selected || detailLoading) && (
        <div
          className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4"
          onClick={() => setSelected(null)}
        >
          <div
            className="bg-gray-800 rounded-2xl p-6 max-w-2xl w-full max-h-[85vh] overflow-y-auto border border-gray-700"
            onClick={(e) => e.stopPropagation()}
          >
            {detailLoading ? (
              <p className="text-sm text-gray-400">Caricamento concetto…</p>
            ) : selected ? (
              <ConceptDetailView detail={selected} />
            ) : (
              <p className="text-sm text-gray-400">Concetto non trovato.</p>
            )}
            <button
              onClick={() => setSelected(null)}
              className="mt-5 w-full py-2 bg-gray-700 rounded-lg text-sm hover:bg-gray-600"
            >
              Chiudi
            </button>
          </div>
        </div>
      )}
      </div>
    </div>
  );
};

const ConceptDetailView: React.FC<{ detail: ConceptDetail }> = ({ detail }) => {
  const row = (label: string, value: React.ReactNode) => (
    <div className="flex justify-between gap-4 text-sm py-1.5 border-b border-gray-700/40">
      <span className="text-gray-400 shrink-0">{label}</span>
      <span className="text-white text-right">{value}</span>
    </div>
  );
  const section = (title: string, children: React.ReactNode) => (
    <div className="mt-4">
      <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">{title}</h4>
      {children}
    </div>
  );

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-lg font-bold text-white">{detail.name}</h3>
        <span className={`text-xs px-2 py-0.5 rounded-full ${TIER_COLOR[detail.tier] || TIER_COLOR.candidate}`}>
          {TIER_LABEL[detail.tier] || detail.tier}
        </span>
      </div>
      <p className="text-xs text-gray-500 mb-4">Categoria: {detail.category}</p>

      <section title="Definizione" className="mt-4">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Definizione</h4>
        <p className="text-sm text-gray-200">{detail.definition || "Nessuna definizione memorizzata."}</p>
      </section>

      {detail.relations.length > 0 && (
        <section title="Relazioni" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">
            Relazioni ({detail.relations.length})
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {detail.relations.map((r, i) => (
              <span key={i} className="text-xs bg-gray-700/60 rounded px-2 py-1 text-gray-200">
                {r.relation_type} → {r.target}
              </span>
            ))}
          </div>
        </section>
      )}

      {detail.connected_concepts.length > 0 && (
        <section title="Concetti collegati" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Concetti collegati</h4>
          <div className="flex flex-wrap gap-1.5">
            {detail.connected_concepts.map((c, i) => (
              <span key={i} className="text-xs bg-gray-700/60 rounded px-2 py-1 text-gray-200">{c}</span>
            ))}
          </div>
        </section>
      )}

      {detail.examples.length > 0 && (
        <section title="Esempi" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Esempi</h4>
          <ul className="space-y-1">
            {detail.examples.map((e, i) => (
              <li key={i} className="text-xs text-gray-300 bg-gray-700/40 rounded px-2 py-1">{e}</li>
            ))}
          </ul>
        </section>
      )}

      {detail.code_examples.length > 0 && (
        <section title="Codice" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Codice</h4>
          {detail.code_examples.map((c, i) => (
            <pre key={i} className="text-xs text-emerald-300 bg-gray-900 rounded p-2 mb-1 overflow-x-auto whitespace-pre-wrap">{c}</pre>
          ))}
        </section>
      )}

      {detail.documents.length > 0 && (
        <section title="Documenti" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Sorgenti</h4>
          <ul className="space-y-1">
            {detail.documents.map((d, i) => (
              <li key={i} className="text-xs text-gray-400">• {d}</li>
            ))}
          </ul>
        </section>
      )}

      {detail.reasonings.length > 0 && (
        <section title="Ragionamenti" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Ragionamenti</h4>
          <ul className="space-y-1">
            {detail.reasonings.map((r, i) => (
              <li key={i} className="text-xs text-violet-300 bg-violet-900/20 rounded px-2 py-1">{r}</li>
            ))}
          </ul>
        </section>
      )}

      {detail.procedures.length > 0 && (
        <section title="Procedure" className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300 mb-2">Procedure</h4>
          <ul className="space-y-1">
            {detail.procedures.map((p, i) => (
              <li key={i} className="text-xs text-gray-300 bg-gray-700/40 rounded px-2 py-1">{p}</li>
            ))}
          </ul>
        </section>
      )}

      <div className="mt-4 grid grid-cols-2 gap-x-4">
        {row("Livello conoscenza", `${detail.knowledge_level.toFixed(0)}%`)}
        {row("Consolidamento", `${detail.consolidation.toFixed(0)}%`)}
        {row("Connessioni", String(detail.connections))}
        {row("Usi in conversazioni", String(detail.conversations))}
        {row("Esperienze", String(detail.experiences))}
        {row("Verificato", detail.verified ? "sì" : "no")}
        {row("Appreso il", fmtDate(detail.first_learned))}
        {row("Ultimo aggiornamento", fmtDate(detail.last_updated))}
      </div>
    </div>
  );
};

export default SelfMemoryExplorer;
