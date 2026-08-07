import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";

interface TimelineEntry {
  timestamp: number;
  event_type: string;
  source: string;
  concept: string;
  related_concepts?: string[];
  confidence: number;
  explanation: string;
  age: number;
}

interface Snapshot {
  concepts: { total: number; named: number; emergent: number; avg_confidence: number };
  memory: { ephemeral: number; consolidated: number };
  knowledge_graph: { edges: number };
  reasoning: { total_traces: number };
  hypotheses: { open: number };
  vocabulary: { size: number };
  neural: { neurons: number; connections: number; generation?: number; fitness?: number };
  beliefs: { total: number };
  world_model: { has_world_model: boolean };
}

interface EvolutionSummary {
  knowledge_growth: number;
  new_concepts: string[];
  strengthened_concepts: string[];
  forgotten_concepts: string[];
  new_relations: number;
  uncertainties: string[];
  open_questions: string[];
  explanation?: string;
}

interface ConceptEntry {
  name: string;
  confidence: number;
  stability: number;
  is_emergent: boolean;
  formed_at: number;
}

interface ExplainResult {
  concept: string;
  known: boolean;
  confidence: number;
  trace_count: number;
  explanation: string;
  provenance: Array<{ event_type: string; source: string; timestamp: number; explanation: string }>;
}

function fmtTs(ts: number): string {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString();
}

function fmtAge(age: number): string {
  if (age < 60) return `${Math.round(age)}s`;
  if (age < 3600) return `${Math.round(age / 60)}m`;
  if (age < 86400) return `${Math.round(age / 3600)}h`;
  return `${Math.round(age / 86400)}d`;
}

function SectionCard({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function Badge({ children, color = "purple" }: { children: React.ReactNode; color?: string }) {
  const colors: Record<string, string> = {
    purple: "bg-purple-500/20 text-purple-300 border-purple-500/30",
    green: "bg-green-500/20 text-green-300 border-green-500/30",
    red: "bg-red-500/20 text-red-300 border-red-500/30",
    yellow: "bg-yellow-500/20 text-yellow-300 border-yellow-500/30",
    blue: "bg-blue-500/20 text-blue-300 border-blue-500/30",
    gray: "bg-gray-500/20 text-gray-300 border-gray-500/30",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${colors[color] || colors.gray}`}>
      {children}
    </span>
  );
}

function eventColor(type: string): string {
  if (type.includes("created") || type.includes("learned")) return "green";
  if (type.includes("forgotten") || type.includes("removed")) return "red";
  if (type.includes("consolidated") || type.includes("relation")) return "blue";
  if (type.includes("reasoning")) return "yellow";
  return "purple";
}

export default function EvolutionLensDashboard() {
  const [tab, setTab] = useState<"report" | "timeline" | "concepts" | "explain">("report");
  const [summary, setSummary] = useState<EvolutionSummary | null>(null);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [concepts, setConcepts] = useState<ConceptEntry[]>([]);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [selected, setSelected] = useState("");
  const [explain, setExplain] = useState<ExplainResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [s, t, c] = await Promise.all([
        api("/api/v1/evolution/summary"),
        api("/api/v1/evolution/timeline?limit=60"),
        api("/api/v1/evolution/concepts?limit=40"),
      ]);
      const sData = await s.json();
      const tData = await t.json();
      const cData = await c.json();
      setSummary(sData);
      setTimeline(tData.timeline || []);
      setConcepts(cData.concepts || []);
      const dash = await (await api("/api/v1/cognitive/explorer/self-dashboard")).json();
      setSnapshot(dash.snapshot || null);
    } catch {
      setError("Backend non raggiungibile");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const runExplain = async (name: string) => {
    if (!name) return;
    setSelected(name);
    setExplain(null);
    try {
      const res = await api(`/api/v1/evolution/explain/${encodeURIComponent(name)}`);
      setExplain(await res.json());
    } catch {
      setError("Impossibile spiegare questo concetto");
    }
  };

  const nav = [
    { key: "report" as const, label: "Report evoluzione" },
    { key: "timeline" as const, label: "Timeline" },
    { key: "concepts" as const, label: "Concetti" },
    { key: "explain" as const, label: "Perché conosco…?" },
  ];

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-4">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center text-sm font-bold">L</div>
          <div>
            <h1 className="text-xl font-bold">Evolution Lens</h1>
            <p className="text-xs text-gray-400">Laboratory — Evolution Controls</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${summary || snapshot ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{error ? 'Error' : (summary || snapshot ? 'Connected' : 'Disconnected')}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={load} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {nav.map((n) => (
          <button
            key={n.key}
            onClick={() => setTab(n.key)}
            className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              tab === n.key
                ? "bg-violet-600 text-white"
                : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
            }`}
          >
            {n.label}
          </button>
        ))}
      </div>

      {error && <div className="text-xs text-red-400">{error}</div>}

      {tab === "report" && summary && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          <SectionCard title="Crescita della conoscenza">
            <div className="text-3xl font-bold text-primary">
              {Math.round((summary.knowledge_growth || 0) * 100)}%
            </div>
            <div className="mt-2 text-[11px] text-gray-400">
              <div>Nuove relazioni: <b className="text-white">{summary.new_relations}</b></div>
            </div>
            {summary.explanation && (
              <p className="mt-2 text-[10px] text-gray-500 leading-relaxed">{summary.explanation}</p>
            )}
          </SectionCard>

          <SectionCard title={`Nuovi concetti (${summary.new_concepts.length})`}>
            {summary.new_concepts.length ? (
              <div className="flex flex-wrap gap-1.5">
                {summary.new_concepts.map((c) => <Badge key={c} color="green">{c}</Badge>)}
              </div>
            ) : (
              <div className="text-xs text-gray-500">nessuno</div>
            )}
          </SectionCard>

          <SectionCard title={`Concetti consolidati (${summary.strengthened_concepts.length})`}>
            {summary.strengthened_concepts.length ? (
              <div className="flex flex-wrap gap-1.5">
                {summary.strengthened_concepts.map((c) => <Badge key={c} color="blue">{c}</Badge>)}
              </div>
            ) : (
              <div className="text-xs text-gray-500">nessuno</div>
            )}
          </SectionCard>

          <SectionCard title={`Concetti indeboliti (${summary.forgotten_concepts.length})`}>
            {summary.forgotten_concepts.length ? (
              <div className="flex flex-wrap gap-1.5">
                {summary.forgotten_concepts.map((c) => <Badge key={c} color="red">{c}</Badge>)}
              </div>
            ) : (
              <div className="text-xs text-gray-500">nessuno</div>
            )}
          </SectionCard>

          <SectionCard title={`Incertezze (${summary.uncertainties.length})`}>
            {summary.uncertainties.length ? (
              <ul className="space-y-1 text-[11px] text-yellow-200/80">
                {summary.uncertainties.slice(0, 5).map((u, i) => <li key={i}>• {u}</li>)}
              </ul>
            ) : (
              <div className="text-xs text-gray-500">nessuna</div>
            )}
          </SectionCard>

          <SectionCard title={`Domande aperte (${summary.open_questions.length})`}>
            {summary.open_questions.length ? (
              <ul className="space-y-1 text-[11px] text-gray-300">
                {summary.open_questions.slice(0, 5).map((q, i) => <li key={i}>• {q}</li>)}
              </ul>
            ) : (
              <div className="text-xs text-gray-500">nessuna</div>
            )}
          </SectionCard>

          {snapshot && (
            <SectionCard title="Snapshot sistemi" className="md:col-span-2 xl:col-span-3">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-[11px] text-gray-400">
                <div>Concetti: <b className="text-white">{snapshot.concepts?.total ?? 0}</b>
                  <span className="text-gray-500"> ({snapshot.concepts?.named ?? 0} nominati, {snapshot.concepts?.emergent ?? 0} emergenti)</span>
                </div>
                <div>Memoria: <b className="text-white">{snapshot.memory?.ephemeral ?? 0}</b> episodi · <b className="text-white">{snapshot.memory?.consolidated ?? 0}</b> consolidati</div>
                <div>Relazioni: <b className="text-white">{snapshot.knowledge_graph?.edges ?? 0}</b></div>
                <div>Ragionamenti: <b className="text-white">{snapshot.reasoning?.total_traces ?? 0}</b></div>
                <div>Ipotesi aperte: <b className="text-white">{snapshot.hypotheses?.open ?? 0}</b></div>
                <div>Vocabolario: <b className="text-white">{snapshot.vocabulary?.size ?? 0}</b></div>
                <div>Neuroni: <b className="text-white">{snapshot.neural?.neurons ?? 0}</b> · connessioni <b className="text-white">{snapshot.neural?.connections ?? 0}</b></div>
                <div>Credenze: <b className="text-white">{snapshot.beliefs?.total ?? 0}</b> · mondo: {snapshot.world_model?.has_world_model ? "modellato" : "non ancora"}</div>
              </div>
            </SectionCard>
          )}
        </div>
      )}

      {tab === "timeline" && (
        <SectionCard title={`Timeline evolutiva (${timeline.length} eventi)`}>
          <div className="space-y-1.5 max-h-[70vh] overflow-y-auto pr-1">
            {timeline.map((t, i) => (
              <div key={i} className="flex items-start gap-2 border-b border-white/5 pb-1.5">
                <div className="w-28 shrink-0 text-[10px] text-gray-500 font-mono">{fmtTs(t.timestamp)}</div>
                <Badge color={eventColor(t.event_type)}>{t.event_type}</Badge>
                <div className="text-[11px] text-gray-400 w-28 shrink-0">{t.source}</div>
                <div className="flex-1 min-w-0">
                  <div className="text-[11px] text-white truncate">{t.concept}</div>
                  {t.explanation && <div className="text-[10px] text-gray-500 truncate">{t.explanation}</div>}
                </div>
                <div className="text-[10px] text-gray-500 shrink-0">{fmtAge(t.age)} fa · conf {t.confidence.toFixed(2)}</div>
              </div>
            ))}
            {!timeline.length && <div className="text-xs text-gray-500">Nessun evento registrato ancora</div>}
          </div>
        </SectionCard>
      )}

      {tab === "concepts" && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {concepts.map((c) => (
            <SectionCard key={c.name} title={c.name}>
              <div className="flex flex-wrap gap-1.5 text-[10px]">
                <Badge color={c.is_emergent ? "yellow" : "purple"}>
                  {c.is_emergent ? "emergente" : "CONCEPT"}
                </Badge>
                <Badge>conf {c.confidence.toFixed(2)}</Badge>
                <Badge>stab {c.stability.toFixed(2)}</Badge>
              </div>
              <div className="mt-2 text-[10px] text-gray-500">formato: {fmtTs(c.formed_at)}</div>
              <button
                onClick={() => runExplain(c.name)}
                className="mt-2 text-[10px] text-primary hover:text-primary/80 underline"
              >
                perché lo conosco? →
              </button>
            </SectionCard>
          ))}
          {!concepts.length && <div className="text-xs text-gray-500">Nessun concetto formato</div>}
        </div>
      )}

      {tab === "explain" && (
        <div className="max-w-2xl space-y-4">
          <SectionCard title="Perché conosco…?">
            <div className="flex gap-2">
              <input
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && runExplain(selected)}
                placeholder="nome di un concetto…"
                className="flex-1 bg-gray-900/60 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white placeholder-gray-600 outline-none focus:border-primary/40"
              />
              <button
                onClick={() => runExplain(selected)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30"
              >
                Spiega
              </button>
            </div>
          </SectionCard>
          {explain && (
            <SectionCard title={explain.concept}>
              <div className="flex flex-wrap gap-1.5 mb-2">
                <Badge color={explain.known ? "green" : "red"}>
                  {explain.known ? `noto · conf ${explain.confidence.toFixed(2)}` : "sconosciuto"}
                </Badge>
                {explain.trace_count > 0 && <Badge>{explain.trace_count} tracce</Badge>}
              </div>
              <p className="text-xs text-gray-300 leading-relaxed">{explain.explanation}</p>
              {explain.provenance.length > 0 && (
                <div className="mt-3 space-y-1">
                  <div className="text-[10px] text-gray-500 uppercase tracking-wider">Provenienza</div>
                  {explain.provenance.map((p, i) => (
                    <div key={i} className="flex items-start gap-2 text-[11px] text-gray-400 border-b border-white/5 pb-1">
                      <span className="w-24 shrink-0 text-gray-500 font-mono">{fmtTs(p.timestamp)}</span>
                      <span className="w-32 shrink-0">{p.event_type}</span>
                      <span className="w-32 shrink-0">{p.source}</span>
                      <span className="flex-1 min-w-0">{p.explanation || "—"}</span>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>
          )}
        </div>
      )}
    </div>
  );
}
