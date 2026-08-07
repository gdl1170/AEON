import { useState, useEffect, useCallback, useRef } from "react";
import { api } from "../lib/api";

interface MemoryItem {
  id: string; content: string; confidence: number; verified?: boolean;
}

interface IdentHistoryEvent {
  timestamp: number; event: string; detail?: string;
}

interface MemoryIdentity {
  identity_vector: number[];
  principles: string[];
  history: IdentHistoryEvent[];
  strategies: Record<string, number>;
}

interface HistoricalRecord {
  timestamp: number; event_type: string; description: string;
  module: string; impact: number;
}

interface KGConcept {
  id: string; label: string; confidence: number;
}

interface MemoryData {
  ephemeral: MemoryItem[];
  consolidated: MemoryItem[];
  identity: MemoryIdentity;
  historical: { recent_events: HistoricalRecord[]; total_events: number };
  knowledge_graph: { concept_count: number; edge_count: number; recent_concepts: KGConcept[] };
}

interface CMCState {
  metrics: Record<string, unknown>;
  working_slots: number; semantic_entries: number;
  episodic_entries: number; concept_entries: number;
  conflicts: number; unresolved_conflicts: number;
}

function SectionCard({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function Badge({ children, className = "text-gray-400 bg-gray-400/10" }: { children: React.ReactNode; className?: string }) {
  return <span className={`text-[9px] px-1.5 py-0.5 rounded ${className}`}>{children}</span>;
}

function MetricCard({ label, value, color = "text-white" }: { label: string; value: string | number; color?: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50 text-center">
      <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
      <div className="text-[9px] text-gray-500 mt-0.5">{label}</div>
    </div>
  );
}

export default function MemoryView() {
  const [data, setData] = useState<MemoryData | null>(null);
  const [cmcState, setCmcState] = useState<CMCState | null>(null);
  const [tab, setTab] = useState<"ephemeral" | "consolidated" | "identity" | "historical" | "kg">("consolidated");
  const [searchQ, setSearchQ] = useState("");
  const [errors, setErrors] = useState(false);
  const prevConsolidated = useRef(0);
  const prevEphemeral = useRef(0);

  const fetchMemory = useCallback(async () => {
    try {
      const [memRes, cmcRes] = await Promise.allSettled([
        api("/api/v1/memory"),
        api("/api/v1/memory/state"),
      ]);
      if (memRes.status === "fulfilled" && memRes.value.ok) {
        const d = await memRes.value.json();
        prevConsolidated.current = data?.consolidated.length ?? 0;
        prevEphemeral.current = data?.ephemeral.length ?? 0;
        setData(d);
        setErrors(false);
      } else {
        setErrors(true);
      }
      if (cmcRes.status === "fulfilled" && cmcRes.value.ok) {
        setCmcState(await cmcRes.value.json());
      }
    } catch {
      setErrors(true);
    }
  }, []);

  useEffect(() => {
    fetchMemory();
    const interval = setInterval(fetchMemory, 5000);
    return () => clearInterval(interval);
  }, [fetchMemory]);

  const runConsolidation = async () => {
    try {
      await api("/api/v1/memory/consolidate", { method: "POST" });
      fetchMemory();
    } catch {}
  };

  type TabKey = "ephemeral" | "consolidated" | "identity" | "historical" | "kg";
  const tabs: { key: TabKey; label: string; count?: number }[] = [
    { key: "consolidated", label: "Consolidated", count: data?.consolidated?.length ?? 0 },
    { key: "ephemeral", label: "Ephemeral", count: data?.ephemeral?.length ?? 0 },
    { key: "identity", label: "Identity" },
    { key: "historical", label: "History", count: data?.historical?.total_events ?? 0 },
    { key: "kg", label: "Knowledge Graph", count: data?.knowledge_graph?.concept_count ?? 0 },
  ];

  const items = tab === "consolidated" ? data?.consolidated ?? []
    : tab === "ephemeral" ? data?.ephemeral ?? [] : [];
  const filtered = items.filter(i =>
    !searchQ || i.content.toLowerCase().includes(searchQ.toLowerCase())
  );

  const identity = data?.identity;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-sky-500 to-blue-600 flex items-center justify-center text-sm font-bold">M</div>
          <div>
            <h1 className="text-xl font-bold">Memory</h1>
            <p className="text-xs text-gray-400">Episodic Memory — Recall — Persistence</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? 'Connected' : 'Disconnected'}</span>
        <button onClick={fetchMemory} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      {errors && !data && (
        <div className="text-xs text-red-400 bg-red-400/10 rounded-lg p-3">Failed to load memory</div>
      )}

      {data && (
        <>
          {cmcState && (
            <div className="grid grid-cols-4 lg:grid-cols-8 gap-2">
              <MetricCard label="Semantic" value={cmcState.semantic_entries} color="text-blue-400" />
              <MetricCard label="Episodic" value={cmcState.episodic_entries} color="text-green-400" />
              <MetricCard label="Concept" value={cmcState.concept_entries} color="text-purple-400" />
              <MetricCard label="Working" value={cmcState.working_slots} color="text-yellow-400" />
              <MetricCard label="Conflicts" value={cmcState.conflicts} color="text-red-400" />
              <MetricCard label="Unresolved" value={cmcState.unresolved_conflicts} color="text-orange-400" />
              <MetricCard label="Consolidated" value={data.consolidated.length} color="text-green-400" />
              <MetricCard label="Ephemeral" value={data.ephemeral.length} color="text-yellow-400" />
            </div>
          )}

          <div className="flex gap-1 mb-6 overflow-x-auto pb-2 items-center">
            {tabs.map(t => (
              <button key={t.key} onClick={() => { setTab(t.key); setSearchQ(""); }}
                className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
                  tab === t.key
                    ? "bg-sky-600 text-white"
                    : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
                }`}>
                {t.label}
                {t.count !== undefined && <span className="ml-1 text-gray-500">({t.count})</span>}
              </button>
            ))}
            <div className="ml-auto flex gap-2 items-center">
              {(tab === "consolidated" || tab === "ephemeral") && (
                <input value={searchQ} onChange={e => setSearchQ(e.target.value)}
                  placeholder="Search..." readOnly={items.length === 0}
                  className="w-32 bg-gray-800 border border-gray-700/50 rounded px-2 py-1 text-xs text-white placeholder-gray-500" />
              )}
              <button onClick={runConsolidation}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-sky-600 text-white hover:bg-sky-500">
                Consolidate
              </button>
            </div>
          </div>

          <div className="bg-gray-800/40 rounded-lg overflow-hidden border border-gray-700/50">
            {tab === "consolidated" || tab === "ephemeral" ? (
              filtered.length > 0 ? (
                <div className="divide-y divide-white/5 max-h-[500px] overflow-y-auto">
                  {filtered.map(item => (
                    <div key={item.id} className="p-3 hover:bg-white/[0.02] transition-colors">
                      <div className="flex items-start justify-between gap-3">
                        <p className="text-xs text-gray-300 flex-1 leading-relaxed">
                          {item.content.length > 150 ? item.content.slice(0, 150) + "..." : item.content}
                        </p>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <Badge className={item.confidence > 0.6 ? "text-green-400 bg-green-400/10" : "text-yellow-400 bg-yellow-400/10"}>
                            {(item.confidence * 100).toFixed(0)}%
                          </Badge>
                          {item.verified && <Badge className="text-primary bg-primary/10">verified</Badge>}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-8 text-center text-gray-500 text-sm">
                  {searchQ ? "No matching items" : "No memory items yet. Ask questions to build knowledge."}
                </div>
              )
            ) : tab === "identity" && identity ? (
              <div className="p-4 space-y-4">
                <SectionCard title="Identity Vector (32-dim)">
                  <div className="flex flex-wrap gap-1">
                    {identity.identity_vector.slice(0, 32).map((v, i) => (
                      <div key={i} className="w-3 h-3 rounded-sm" style={{
                        background: `rgba(0, 212, 170, ${Math.abs(v)})`,
                        border: "1px solid rgba(255,255,255,0.05)"
                      }} title={`[${i}]: ${v.toFixed(3)}`} />
                    ))}
                  </div>
                  <div className="text-[9px] text-gray-500 mt-1">
                    Mean: {(identity.identity_vector.reduce((a, b) => a + Math.abs(b), 0) / identity.identity_vector.length * 100).toFixed(0)}% activity
                  </div>
                </SectionCard>

                <SectionCard title={`Principles (${identity.principles.length})`}>
                  <div className="flex flex-wrap gap-1">
                    {identity.principles.map((p, i) => (
                      <Badge key={i} className="text-primary bg-primary/10">{p}</Badge>
                    ))}
                  </div>
                </SectionCard>

                {identity.strategies && Object.keys(identity.strategies).length > 0 && (
                  <SectionCard title="Strategies">
                    <div className="space-y-0.5">
                      {Object.entries(identity.strategies).map(([k, v]) => (
                        <div key={k} className="flex justify-between text-[11px]">
                          <span className="text-gray-400">{k}</span>
                          <span className="text-white font-mono">{v.toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                  </SectionCard>
                )}

                {identity.history.length > 0 && (
                  <SectionCard title={`Identity History (last ${identity.history.length})`}>
                    <div className="max-h-40 overflow-auto space-y-0.5">
                      {identity.history.slice(-20).reverse().map((h, i) => (
                        <div key={i} className="flex text-[10px] py-0.5 border-b border-white/5 last:border-0">
                          <span className="text-gray-500 w-16 shrink-0">{new Date(h.timestamp * 1000).toLocaleTimeString()}</span>
                          <Badge className="text-cyan-400 bg-cyan-400/10">{h.event}</Badge>
                          {h.detail && <span className="text-gray-500 ml-1 truncate">{h.detail}</span>}
                        </div>
                      ))}
                    </div>
                  </SectionCard>
                )}
              </div>
            ) : tab === "historical" && data.historical ? (
              <div className="p-4">
                <div className="text-[10px] text-gray-500 mb-2">Total events: {data.historical.total_events}</div>
                {data.historical.recent_events.length > 0 ? (
                  <div className="space-y-1 max-h-[500px] overflow-auto">
                    {data.historical.recent_events.slice().reverse().map((r, i) => (
                      <div key={i} className="bg-gray-800/40 rounded-lg p-2 border border-gray-700/50 text-[10px]">
                        <div className="flex items-center gap-2">
                          <span className="text-gray-500 w-16 shrink-0">{new Date(r.timestamp * 1000).toLocaleTimeString()}</span>
                          <Badge className="text-blue-400 bg-blue-400/10">{r.event_type}</Badge>
                          <span className="text-gray-600">{r.module}</span>
                          {r.impact > 0 && <span className="text-green-400">+{(r.impact * 100).toFixed(0)}%</span>}
                        </div>
                        <div className="text-gray-400 mt-0.5">{r.description}</div>
                      </div>
                    ))}
                  </div>
                ) : <div className="text-xs text-gray-500">No historical events yet</div>}
              </div>
            ) : tab === "kg" && data.knowledge_graph ? (
              <div className="p-4 space-y-3">
                <div className="flex gap-3 text-xs text-gray-500">
                  <span>Concepts: {data.knowledge_graph.concept_count}</span>
                  <span>Edges: {data.knowledge_graph.edge_count}</span>
                </div>
                {data.knowledge_graph.recent_concepts.length > 0 ? (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-1 max-h-[500px] overflow-auto">
                    {data.knowledge_graph.recent_concepts.map(c => (
                      <div key={c.id} className="bg-gray-800/40 rounded-lg p-2 border border-gray-700/50 text-[10px]">
                        <div className="text-gray-300 font-medium truncate">{c.label}</div>
                        <div className="flex justify-between text-[9px] text-gray-500 mt-0.5">
                          <span>{(c.confidence * 100).toFixed(0)}%</span>
                          <span className="text-gray-600">{c.id.substring(0, 8)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : <div className="text-xs text-gray-500">No concepts in knowledge graph yet</div>}
              </div>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
