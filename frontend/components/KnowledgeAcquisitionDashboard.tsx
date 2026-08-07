import { useState, useEffect, useCallback } from "react";
import { api } from "../lib/api";

const API = process.env.NEXT_PUBLIC_API_URL || "";

interface MemoryItem {
  id: string; content: string; confidence: number; verified?: boolean;
  creation_time?: number; source?: string; access_count?: number;
}

interface KGConcept {
  id: string; label: string; confidence: number;
}

interface HistoricalRecord {
  timestamp: number; event_type: string; description: string;
  module: string; impact: number;
}

interface LearningEvent {
  timestamp: number; type: string; description: string;
  module?: string; impact?: number;
}

interface Procedure {
  id: string; name: string; category: string;
  steps: number; confidence: number; execution_count: number;
}

interface Adaptation {
  id: string; target_name: string; reason: string;
  outcome: number | null; timestamp: number;
}

interface VocabularyWord {
  word: string;
  freq?: number;
}

interface SystemLearningData {
  vocabulary: VocabularyWord[];
  vocab_size: number;
  consolidated: MemoryItem[];
  ephemeral: MemoryItem[];
  knowledge_graph: { concept_count: number; edge_count: number; recent_concepts: KGConcept[] };
  historical: { recent_events: HistoricalRecord[]; total_events: number };
  learning_events: LearningEvent[];
  learning_stats: Record<string, unknown>;
  procedures: Procedure[];
  adaptations: Adaptation[];
  ontology_summary: Record<string, unknown>;
  kg_summary: Record<string, unknown>;
}

interface Fase5Summary {
  candidates?: { total: number; validated: number; rejected: number };
  kg_verified_nodes?: number;
  knowledge_state?: {
    acquisition: number; validation: number; consolidation: number; familiarity: number;
    competence?: Record<string, boolean>;
  };
}

function Badge({ children, color = "gray" }: { children: React.ReactNode; color?: string }) {
  const colors: Record<string, string> = {
    gray: "text-gray-400 bg-gray-400/10",
    green: "text-green-400 bg-green-400/10",
    blue: "text-blue-400 bg-blue-400/10",
    purple: "text-purple-400 bg-purple-400/10",
    yellow: "text-yellow-400 bg-yellow-400/10",
    red: "text-red-400 bg-red-400/10",
    cyan: "text-cyan-400 bg-cyan-400/10",
    pink: "text-pink-400 bg-pink-400/10",
  };
  return <span className={`text-[9px] px-1.5 py-0.5 rounded ${colors[color] || colors.gray}`}>{children}</span>;
}

function MetricCard({ label, value, color = "text-white", sub }: {
  label: string; value: string | number; color?: string; sub?: string;
}) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50 text-center">
      <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
      <div className="text-[9px] text-gray-500 mt-0.5">{label}</div>
      {sub && <div className="text-[8px] text-gray-600 mt-0.5">{sub}</div>}
    </div>
  );
}

function Section({ title, children, className = "" }: {
  title: string; children: React.ReactNode; className?: string;
}) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3 flex items-center gap-2">{title}</h3>
      {children}
    </div>
  );
}

function TimeAgo({ ts }: { ts: number }) {
  const diff = Date.now() / 1000 - ts;
  if (diff < 60) return <span>{Math.floor(diff)}s ago</span>;
  if (diff < 3600) return <span>{Math.floor(diff / 60)}m ago</span>;
  if (diff < 86400) return <span>{Math.floor(diff / 3600)}h ago</span>;
  return <span>{Math.floor(diff / 86400)}d ago</span>;
}

export default function KnowledgeAcquisitionDashboard() {
  const [data, setData] = useState<SystemLearningData | null>(null);
  const [subTab, setSubTab] = useState<"overview" | "memory" | "vocabulary" | "concepts" | "events" | "procedures" | "adaptations" | "pipeline">("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const fetchAll = useCallback(async () => {
    try {
      const results = await Promise.allSettled([
        api("/api/v1/memory"),
        api("/api/v1/memory/state"),
        api("/api/v1/learning/events"),
        api("/api/v1/learning/stats"),
        api("/api/v1/ontology/summary"),
        api("/api/v1/knowledge-graph/summary"),
        api("/api/v1/procedures/summary"),
        api("/api/v1/adaptations/summary"),
        api("/api/v1/cognitive/vocabulary"),
      ]);

      const mem = results[0].status === "fulfilled" && results[0].value.ok
        ? await results[0].value.json() : null;
      const learningEvents = results[2].status === "fulfilled" && results[2].value.ok
        ? await results[2].value.json() : null;
      const learningStats = results[3].status === "fulfilled" && results[3].value.ok
        ? await results[3].value.json() : null;
      const ontologySummary = results[4].status === "fulfilled" && results[4].value.ok
        ? await results[4].value.json() : null;
      const kgSummary = results[5].status === "fulfilled" && results[5].value.ok
        ? await results[5].value.json() : null;
      const proceduresSummary = results[6].status === "fulfilled" && results[6].value.ok
        ? await results[6].value.json() : null;
      const adaptationsSummary = results[7].status === "fulfilled" && results[7].value.ok
        ? await results[7].value.json() : null;
      const vocabData = results[8].status === "fulfilled" && results[8].value.ok
        ? await results[8].value.json() : null;

      setData({
        vocabulary: (vocabData?.words || []).map((w: string) => ({ word: w })),
        vocab_size: vocabData?.total || 0,
        consolidated: mem?.consolidated || [],
        ephemeral: mem?.ephemeral || [],
        knowledge_graph: mem?.knowledge_graph || { concept_count: 0, edge_count: 0, recent_concepts: [] },
        historical: mem?.historical || { recent_events: [], total_events: 0 },
        learning_events: learningEvents?.events || learningEvents || [],
        learning_stats: learningStats || {},
        procedures: proceduresSummary?.top_procedures || [],
        adaptations: adaptationsSummary?.recent_adaptations || [],
        ontology_summary: ontologySummary || {},
        kg_summary: kgSummary || {},
      });
      setError(false);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 8000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  if (loading && !data) {
    return (
      <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
        <div className="flex items-center justify-center h-full">
          <div className="text-gray-500 text-sm">Loading knowledge data...</div>
        </div>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
        <div className="flex items-center justify-center h-full">
          <div className="text-red-400 text-sm">Failed to load knowledge data</div>
        </div>
      </div>
    );
  }

  const d = data!;

  const subTabs = [
    { key: "overview" as const, label: "Panoramica" },
    { key: "memory" as const, label: "Memoria" },
    { key: "vocabulary" as const, label: "Vocabolario" },
    { key: "concepts" as const, label: "Concetti" },
    { key: "events" as const, label: "Eventi" },
    { key: "procedures" as const, label: "Procedure" },
    { key: "adaptations" as const, label: "Adattamenti" },
    { key: "pipeline" as const, label: "Pipeline Validazione" },
  ];

  const totalKnowledge = d.consolidated.length + d.ephemeral.length + d.knowledge_graph.concept_count;
  const verifiedCount = d.consolidated.filter(i => i.verified).length;
  const recentEvents = d.historical.recent_events.slice(0, 30);
  const recentConcepts = d.knowledge_graph.recent_concepts.slice(0, 50);

  const fase5 = (d.kg_summary?.fase5 || {}) as Fase5Summary;
  const candidates = fase5.candidates || { total: 0, validated: 0, rejected: 0 };
  const ks = fase5.knowledge_state;
  const validatedPct = candidates.total > 0
    ? Math.round((candidates.validated / candidates.total) * 100)
    : 0;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-500 to-green-600 flex items-center justify-center text-sm font-bold">K</div>
          <div>
            <h1 className="text-xl font-bold">Knowledge Acquisition</h1>
            <p className="text-xs text-gray-400">Learning Pipeline — Acquisition — Integration</p>
            <p className="text-[10px] text-gray-500 mt-1">Cosa sta imparando e evolvendo il sistema in tempo reale</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? 'Connected' : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {subTabs.map(st => (
          <button key={st.key} onClick={() => setSubTab(st.key)}
            className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              subTab === st.key
                ? "bg-emerald-600 text-white"
                : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
            }`}>
            {st.label}
          </button>
        ))}
      </div>

      <div className="space-y-6">
        {subTab === "overview" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
              <MetricCard label="Oggetti Totali" value={totalKnowledge} color="text-purple-400" />
              <MetricCard label="Consolidati" value={d.consolidated.length} color="text-green-400" sub={`${verifiedCount} verificati`} />
              <MetricCard label="Ephemeral" value={d.ephemeral.length} color="text-yellow-400" />
              <MetricCard label="Concetti KG" value={d.knowledge_graph.concept_count} color="text-blue-400" />
              <MetricCard label="Relazioni" value={d.knowledge_graph.edge_count} color="text-cyan-400" />
              <MetricCard label="Eventi Storici" value={d.historical.total_events} color="text-pink-400" />
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Section title="Ultimi Oggetti Appresi">
                {d.consolidated.length === 0 && d.ephemeral.length === 0 ? (
                  <p className="text-xs text-gray-500">Nessun oggetto memorizzato ancora</p>
                ) : (
                  <div className="space-y-2 max-h-[300px] overflow-y-auto">
                    {[...d.consolidated, ...d.ephemeral]
                      .sort((a, b) => (b.creation_time || 0) - (a.creation_time || 0))
                      .slice(0, 20)
                      .map((item, i) => (
                        <div key={item.id || i} className="bg-gray-800/40 rounded-lg p-2.5 border border-gray-700/50">
                          <div className="flex items-start justify-between gap-2">
                            <p className="text-xs text-gray-300 leading-relaxed flex-1">
                              {item.content.length > 200 ? item.content.slice(0, 200) + "..." : item.content}
                            </p>
                            <div className="flex gap-1 shrink-0">
                              {item.verified && <Badge color="green">verificato</Badge>}
                              <Badge color={item.source === "experience" ? "blue" : "gray"}>
                                {item.source || "unknown"}
                              </Badge>
                            </div>
                          </div>
                          <div className="flex items-center gap-3 mt-1.5 text-[9px] text-gray-500">
                            <span>conf: {(item.confidence * 100).toFixed(0)}%</span>
                            {item.creation_time && <TimeAgo ts={item.creation_time} />}
                            {item.access_count !== undefined && <span>accessi: {item.access_count}</span>}
                          </div>
                        </div>
                      ))}
                  </div>
                )}
              </Section>

              <Section title="Concetti Emergenti">
                {recentConcepts.length === 0 ? (
                  <p className="text-xs text-gray-500">Nessun concetto emerso ancora</p>
                ) : (
                  <div className="space-y-1.5 max-h-[300px] overflow-y-auto">
                    {recentConcepts.map((c, i) => (
                      <div key={c.id || i} className="flex items-center justify-between bg-gray-800/40 rounded-lg px-3 py-2 border border-gray-700/50">
                        <div className="flex items-center gap-2">
                          <div className="w-2 h-2 rounded-full bg-blue-400" />
                          <span className="text-xs text-gray-300">{c.label}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-[9px] text-gray-500">{(c.confidence * 100).toFixed(0)}%</span>
                          <Badge color="blue">{c.id.slice(0, 8)}</Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Section>
            </div>

            <Section title="Eventi di Apprendimento Recenti">
              {recentEvents.length === 0 ? (
                <p className="text-xs text-gray-500">Nessun evento registrato</p>
              ) : (
                <div className="space-y-1.5 max-h-[250px] overflow-y-auto">
                  {recentEvents.map((ev, i) => (
                    <div key={i} className="flex items-center gap-3 bg-gray-800/40 rounded-lg px-3 py-2 border border-gray-700/50">
                      <Badge color={
                        ev.event_type === "experience" ? "green" :
                        ev.event_type === "learning_opportunity" ? "yellow" :
                        ev.event_type === "consolidation" ? "blue" : "gray"
                      }>
                        {ev.event_type}
                      </Badge>
                      <span className="text-xs text-gray-300 flex-1 truncate">{ev.description}</span>
                      <span className="text-[9px] text-gray-500 shrink-0">
                        impact: {(ev.impact * 100).toFixed(0)}%
                      </span>
                      <span className="text-[9px] text-gray-600 shrink-0">
                        {ev.module}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>
        )}

        {subTab === "memory" && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Section title={`Memoria Consolidata (${d.consolidated.length})`}>
                {d.consolidated.length === 0 ? (
                  <p className="text-xs text-gray-500">Nessuna memoria consolidata</p>
                ) : (
                  <div className="space-y-2 max-h-[500px] overflow-y-auto">
                    {d.consolidated.map((item, i) => (
                      <div key={item.id || i} className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50">
                        <div className="flex items-start justify-between gap-2 mb-1">
                          <Badge color="green">consolidato</Badge>
                          {item.verified && <Badge color="blue">verificato</Badge>}
                        </div>
                        <p className="text-xs text-gray-300 leading-relaxed">{item.content}</p>
                        <div className="flex items-center gap-3 mt-2 text-[9px] text-gray-500">
                          <span>ID: {item.id}</span>
                          <span>Confidenza: {(item.confidence * 100).toFixed(0)}%</span>
                          {item.source && <span>Fonte: {item.source}</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Section>

              <Section title={`Memoria Ephemeral (${d.ephemeral.length})`}>
                {d.ephemeral.length === 0 ? (
                  <p className="text-xs text-gray-500">Nessuna memoria ephemeral</p>
                ) : (
                  <div className="space-y-2 max-h-[500px] overflow-y-auto">
                    {d.ephemeral.map((item, i) => (
                      <div key={item.id || i} className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50">
                        <div className="flex items-start justify-between gap-2 mb-1">
                          <Badge color="yellow">ephemeral</Badge>
                        </div>
                        <p className="text-xs text-gray-300 leading-relaxed">{item.content}</p>
                        <div className="flex items-center gap-3 mt-2 text-[9px] text-gray-500">
                          <span>ID: {item.id}</span>
                          <span>Confidenza: {(item.confidence * 100).toFixed(0)}%</span>
                          {item.source && <span>Fonte: {item.source}</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Section>
            </div>
          </div>
        )}

        {subTab === "vocabulary" && (
          <Section title="Vocabolario Appreso">
            <p className="text-[10px] text-gray-500 mb-3">
              Parole e bigrammi acquisiti permanentemente dal motore cognitivo.
              Il vocabolario cresce senza limiti: ogni token incontrato viene memorizzato.
            </p>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <MetricCard label="Dimensioni Vocabolario" value={d.vocab_size || "N/A"} color="text-purple-400" />
              <MetricCard label="Parole Uniche" value={d.vocabulary.length || "N/A"} color="text-blue-400" />
            </div>
            {d.vocabulary.length > 0 ? (
              <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-1.5 max-h-[400px] overflow-y-auto">
                {d.vocabulary.map((w, i) => (
                  <div key={i} className="bg-gray-800/40 rounded px-2 py-1.5 border border-gray-700/50 text-center">
                    <span className="text-xs text-gray-300 font-mono">{w.word}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-gray-500">
                Vocabolario non esposto via API. Le parole sono memorizzate internamente nel CognitiveEngine.
                Dimensione attuale: {d.vocab_size || "sconosciuta"} parole.
              </p>
            )}
          </Section>
        )}

        {subTab === "concepts" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <MetricCard label="Concetti Totali" value={d.knowledge_graph.concept_count} color="text-blue-400" />
              <MetricCard label="Relazioni" value={d.knowledge_graph.edge_count} color="text-cyan-400" />
              {d.ontology_summary && typeof d.ontology_summary === "object" && (
                <>
                  <MetricCard label="Entità Ontologia" value={(d.ontology_summary as Record<string, unknown>).total_nodes as number || "N/A"} color="text-purple-400" />
                  <MetricCard label="Relazioni Ontologia" value={(d.ontology_summary as Record<string, unknown>).total_relations as number || "N/A"} color="text-pink-400" />
                </>
              )}
            </div>

            <Section title="Tutti i Concetti Knowledge Graph">
              {recentConcepts.length === 0 ? (
                <p className="text-xs text-gray-500">Nessun concetto</p>
              ) : (
                <div className="space-y-1.5 max-h-[500px] overflow-y-auto">
                  {recentConcepts.map((c, i) => (
                    <div key={c.id || i} className="flex items-center justify-between bg-gray-800/40 rounded-lg px-3 py-2 border border-gray-700/50">
                      <div className="flex items-center gap-3">
                        <div className="w-3 h-3 rounded-full border-2 border-blue-400 bg-blue-400/20" />
                        <div>
                          <span className="text-xs text-gray-200 font-medium">{c.label}</span>
                          <span className="text-[9px] text-gray-500 ml-2">ID: {c.id}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="w-16 h-1.5 rounded-full bg-gray-700 overflow-hidden">
                          <div className="h-full rounded-full bg-blue-400 transition-all"
                            style={{ width: `${c.confidence * 100}%` }} />
                        </div>
                        <span className="text-[9px] text-gray-400 w-8 text-right">{(c.confidence * 100).toFixed(0)}%</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>
        )}

        {subTab === "events" && (
          <div className="space-y-4">
            <Section title="Cronologia Eventi di Apprendimento">
              {recentEvents.length === 0 ? (
                <p className="text-xs text-gray-500">Nessun evento registrato</p>
              ) : (
                <div className="space-y-1.5 max-h-[600px] overflow-y-auto">
                  {recentEvents.map((ev, i) => (
                    <div key={i} className="bg-gray-800/40 rounded-lg px-4 py-3 border border-gray-700/50">
                      <div className="flex items-center gap-2 mb-1.5">
                        <Badge color={
                          ev.event_type === "experience" ? "green" :
                          ev.event_type === "learning_opportunity" ? "yellow" :
                          ev.event_type === "consolidation" ? "blue" :
                          ev.event_type === "pruning" ? "red" : "gray"
                        }>
                          {ev.event_type}
                        </Badge>
                        <span className="text-[9px] text-gray-600">{ev.module}</span>
                        <span className="text-[9px] text-gray-600 ml-auto">
                          {new Date(ev.timestamp * 1000).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-xs text-gray-300">{ev.description}</p>
                      <div className="mt-1.5">
                        <div className="flex items-center gap-2">
                          <span className="text-[9px] text-gray-500">Impatto:</span>
                          <div className="flex-1 h-1 rounded-full bg-gray-700 overflow-hidden max-w-[200px]">
                            <div className="h-full rounded-full transition-all"
                              style={{
                                width: `${ev.impact * 100}%`,
                                backgroundColor: ev.impact > 0.7 ? "#22c55e" : ev.impact > 0.4 ? "#eab308" : "#ef4444"
                              }} />
                          </div>
                          <span className="text-[9px] text-gray-500">{(ev.impact * 100).toFixed(0)}%</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Section>
          </div>
        )}

        {subTab === "procedures" && (
          <Section title="Memoria Procedurale">
            <p className="text-[10px] text-gray-500 mb-3">
              Procedenze e sequenze di azioni apprese dal sistema.
            </p>
            {!d.procedures || (Array.isArray(d.procedures) && d.procedures.length === 0) ? (
              <div className="text-center py-8">
                <p className="text-xs text-gray-500">Nessuna procedura appresa ancora</p>
                <p className="text-[9px] text-gray-600 mt-1">
                  Le procedure vengono acquisite quando il sistema impara sequenze di azioni ripetute.
                </p>
              </div>
            ) : (
              <div className="space-y-2 max-h-[500px] overflow-y-auto">
                {(Array.isArray(d.procedures) ? d.procedures : []).map((proc: Procedure, i: number) => (
                  <div key={proc.id || i} className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs text-gray-200 font-medium">{proc.name}</span>
                      <div className="flex gap-1">
                        <Badge color="purple">{proc.category}</Badge>
                        <Badge color="green">exec: {proc.execution_count}</Badge>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-[9px] text-gray-500">Confidenza:</span>
                      <div className="flex-1 h-1.5 rounded-full bg-gray-700 overflow-hidden max-w-[200px]">
                        <div className="h-full rounded-full bg-purple-400 transition-all"
                          style={{ width: `${proc.confidence * 100}%` }} />
                      </div>
                      <span className="text-[9px] text-gray-400">{(proc.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Section>
        )}

        {subTab === "pipeline" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <MetricCard label="Candidati" value={candidates.total} color="text-purple-400" />
              <MetricCard label="Validati" value={candidates.validated} color="text-green-400" sub={`${validatedPct}% del totale`} />
              <MetricCard label="Rifiutati" value={candidates.rejected} color="text-red-400" />
              <MetricCard label="Nodi KG verificati" value={fase5.kg_verified_nodes ?? 0} color="text-blue-400" />
            </div>

            {ks && (
              <div className="space-y-3">
                <Section title="KnowledgeState (catena candidate → KG verified)">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <MetricCard label="Familiarity" value={ks.familiarity.toFixed(2)} color="text-gray-300" />
                    <MetricCard label="Acquisition" value={ks.acquisition.toFixed(2)} color="text-blue-400" />
                    <MetricCard label="Validation" value={ks.validation.toFixed(2)} color="text-green-400" />
                    <MetricCard label="Consolidation" value={ks.consolidation.toFixed(2)} color="text-cyan-400" />
                  </div>
                  {ks.competence && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      {Object.entries(ks.competence).map(([k, v]) => (
                        <Badge key={k} color={v ? "green" : "gray"}>{k}: {v ? "sì" : "no"}</Badge>
                      ))}
                    </div>
                  )}
                </Section>
                <Section title="Catena di Validazione">
                  <p className="text-[10px] text-gray-500 leading-relaxed">
                    Percorso FASE-5: estrazione → candidato → ValidationPipeline →
                    KAE → Knowledge Graph verified → KnowledgeState. Consolidation
                    &gt; 0 solo se il candidato è stato validato e il nodo/relazione
                    è entrato nel KG verified (mai da memoria/confidenza).
                  </p>
                  <div className="mt-3 space-y-2">
                    <div>
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[10px] text-gray-500">Candidati validati → KG</span>
                        <span className="text-[10px] font-mono text-green-300">{candidates.validated} / {candidates.total}</span>
                      </div>
                      <div className="w-full h-1.5 bg-white/5 rounded-full overflow-hidden">
                        <div className="h-full bg-green-500/60 transition-all"
                          style={{ width: `${validatedPct}%` }} />
                      </div>
                    </div>
                    {ks && (
                      <div>
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-[10px] text-gray-500">Consolidamento (KG verified)</span>
                          <span className="text-[10px] font-mono text-cyan-300">{ks.consolidation.toFixed(2)}</span>
                        </div>
                        <div className="w-full h-1.5 bg-white/5 rounded-full overflow-hidden">
                          <div className="h-full bg-cyan-500/60 transition-all"
                            style={{ width: `${Math.min(100, ks.consolidation * 100)}%` }} />
                        </div>
                      </div>
                    )}
                  </div>
                </Section>
              </div>
            )}

            {!ks && (
              <Section title="KnowledgeState">
                <p className="text-xs text-gray-500">Dati di validazione non disponibili.</p>
              </Section>
            )}
          </div>
        )}

        {subTab === "adaptations" && (
          <Section title="Adattamenti Evolutivi">
            <p className="text-[10px] text-gray-500 mb-3">
              Modifiche applicate alla memoria e alla conoscenza del sistema.
            </p>
            {!d.adaptations || (Array.isArray(d.adaptations) && d.adaptations.length === 0) ? (
              <div className="text-center py-8">
                <p className="text-xs text-gray-500">Nessun adattamento registrato</p>
                <p className="text-[9px] text-gray-600 mt-1">
                  Gli adattamenti vengono registrati quando il sistema modifica la propria ontologia o conoscenza.
                </p>
              </div>
            ) : (
              <div className="space-y-2 max-h-[500px] overflow-y-auto">
                {(Array.isArray(d.adaptations) ? d.adaptations : []).map((adapt: Adaptation, i: number) => (
                  <div key={adapt.id || i} className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs text-gray-200 font-medium">{adapt.target_name}</span>
                      <Badge color={(adapt.outcome ?? 0) > 0.7 ? "green" : (adapt.outcome ?? 0) > 0.4 ? "yellow" : "red"}>
                        fitness: {((adapt.outcome ?? 0) * 100).toFixed(0)}%
                      </Badge>
                    </div>
                    <p className="text-xs text-gray-400">{adapt.reason}</p>
                    <div className="mt-1.5 text-[9px] text-gray-600">
                      {adapt.timestamp && new Date(adapt.timestamp * 1000).toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Section>
        )}
      </div>
    </div>
  );
}
