import { useEffect, useState, useCallback, useRef } from "react";
import { api } from "../lib/api";

interface ConceptState {
  total_concepts: number; total_formations: number; emergent_concepts: number;
  contradictions_resolved: number; active_concepts: number; decayed_concepts: number;
  categories: number;
  abstractions: {
    total_abstractions: number; active_abstractions: number; max_depth: number;
    hierarchy: Array<{ id: string; label: string; members: string[]; depth: number; confidence: number; parent: string | null; children: string[]; age: number }>;
  } | null;
  patterns: {
    total_patterns: number; total_events_analyzed: number; recurring_patterns: number;
    thresholds: { similarity: number; min_occurrences: number };
    recent_patterns: Array<{
      id: string; features: string[]; frequency: number; stability: number;
      anomaly: boolean; anomaly_score: number; source_count: number; first_seen: number; last_seen: number;
    }>;
  } | null;
  recent_history: Array<Record<string, unknown>>;
}

interface ConceptNode {
  id: string; label: string; confidence: number; stability: number;
  is_emergent: boolean; experience_count: number;
}
interface ConceptLink {
  source: string; target: string; type: string; strength: number;
}
interface GraphData { nodes: ConceptNode[]; links: ConceptLink[]; }

interface EmergentConcept {
  id: string; label: string; confidence: number; stability: number; age: number;
  experience_count: number; linguistic_name: string;
  category_id: string | null; parent_concept_id: string | null;
  relations: Array<{ target: string; type: string; strength: number }>;
  historical_versions_count: number;
}

function SectionCard({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function MetricCard({ label, value, color = "text-primary" }: { label: string; value: string | number; color?: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
      <div className="text-[10px] text-gray-500 mt-1">{label}</div>
    </div>
  );
}

function Trend({ curr, prev }: { curr: number; prev: number | undefined }) {
  if (prev === undefined || prev === curr) return null;
  return curr > prev
    ? <span className="text-green-400 ml-1 text-sm">↑</span>
    : <span className="text-red-400 ml-1 text-sm">↓</span>;
}

function Badge({ children, className }: { children: React.ReactNode; className?: string }) {
  return <span className={`text-[9px] px-1.5 py-0.5 rounded ${className || "text-gray-400 bg-gray-400/10"}`}>{children}</span>;
}

export default function ConceptEvolutionDashboard() {
  const [state, setState] = useState<ConceptState | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [emergent, setEmergent] = useState<EmergentConcept[]>([]);
  const [history, setHistory] = useState<Record<string, unknown>[]>([]);
  const [input, setInput] = useState("");
  const [createdId, setCreatedId] = useState("");
  const [errors, setErrors] = useState<Record<string, boolean>>({});
  const [graphFilter, setGraphFilter] = useState("");
  const [selectedNode, setSelectedNode] = useState<ConceptNode | null>(null);
  const prevTotal = useRef<number | undefined>();
  const prevActive = useRef<number | undefined>();
  const prevEmergent = useRef<number | undefined>();

  const fetchAll = useCallback(async () => {
    const keys = ["state", "graph", "emergent", "history"];
    const results = await Promise.allSettled([
      api("/api/v1/concept/state"),
      api("/api/v1/concept/graph"),
      api("/api/v1/concept/emergent"),
      api("/api/v1/concept/history"),
    ]);
    results.forEach((r, i) => {
      const key = keys[i];
      if (r.status === "fulfilled" && r.value.ok) {
        r.value.json().then(data => {
          setErrors(e => ({ ...e, [key]: false }));
          if (key === "state") {
            prevTotal.current = state?.total_concepts;
            prevActive.current = state?.active_concepts;
            prevEmergent.current = state?.emergent_concepts;
            setState(data);
          } else if (key === "graph") setGraph(data);
          else if (key === "emergent") setEmergent(data.emergent ?? []);
          else if (key === "history") setHistory(data.history ?? []);
        }).catch(() => setErrors(e => ({ ...e, [key]: true })));
      } else {
        setErrors(e => ({ ...e, [key]: true }));
      }
    });
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  const handleCreate = async () => {
    if (!input.trim()) return;
    try {
      const res = await api("/api/v1/concept/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label: input, features: [] }),
      });
      if (res.ok) {
        const data = await res.json();
        setCreatedId(data.concept_id ?? "");
        setInput("");
        fetchAll();
      }
    } catch {}
  };

  const st = state;
  const emergentCount = emergent.length;

  const filteredNodes = graph?.nodes.filter(n =>
    !graphFilter || n.label.toLowerCase().includes(graphFilter.toLowerCase())
  ) ?? [];

  const linkTypes = graph?.links.reduce<Record<string, number>>((acc, l) => {
    acc[l.type] = (acc[l.type] || 0) + 1;
    return acc;
  }, {}) ?? {};

  const nodeLinks = selectedNode
    ? graph?.links.filter(l => l.source === selectedNode.id || l.target === selectedNode.id) ?? []
    : [];

  const histColors: Record<string, string> = {
    formation: "text-green-400",
    categorization: "text-blue-400",
    language_label_assigned: "text-purple-400",
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500 to-teal-600 flex items-center justify-center text-sm font-bold">K</div>
          <div>
            <h1 className="text-xl font-bold">Concept Evolution</h1>
            <p className="text-xs text-gray-400">Concept Space — Hierarchies — Emergence</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{state ? `Concepts: ${st?.total_concepts ?? 0}` : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-4 gap-4">
        <MetricCard label="Total Concepts" value={st?.total_concepts ?? "---"}
          color={st?.total_concepts ? "text-white" : "text-gray-500"} />
        <MetricCard label="Active" value={st?.active_concepts ?? "---"} color="text-green-400" />
        <MetricCard label="Emergent" value={st?.emergent_concepts ?? "---"} color="text-yellow-400" />
        <MetricCard label="Categories" value={st?.categories ?? "---"} />
        <MetricCard label="Decayed" value={st?.decayed_concepts ?? "---"} color="text-red-400" />
        <MetricCard label="Formations" value={st?.total_formations ?? "---"} />
        <MetricCard label="Contradictions Resolved" value={st?.contradictions_resolved ?? "---"} color="text-cyan-400" />
        <MetricCard label="Abstractions" value={st?.abstractions?.active_abstractions ?? "---"} color="text-purple-400" />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <SectionCard title="Create Concept">
          <div className="flex gap-2 mb-2">
            <input className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-xs"
              placeholder="Concept label..." value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => e.key === "Enter" && handleCreate()} />
            <button onClick={handleCreate}
              className="px-3 py-2 rounded-lg bg-primary/20 text-primary text-xs border border-primary/30 hover:bg-primary/30">
              Create
            </button>
          </div>
          {createdId && <div className="text-[10px] text-green-400">Created: {createdId}</div>}
        </SectionCard>

        <SectionCard title={`Emergent Concepts (${emergentCount})`}>
          {emergent.length === 0 ? <div className="text-xs text-gray-500">No emergent concepts yet</div>
          : <div className="space-y-1.5 max-h-48 overflow-auto">
            {emergent.map(c => (
              <div key={c.id} className="bg-yellow-500/5 rounded-lg p-2 border border-yellow-500/10">
                <div className="flex justify-between items-center">
                  <span className="text-xs text-yellow-300 font-semibold">{c.label}</span>
                  <div className="flex gap-2 text-[9px]">
                    <span className="text-green-400">c:{(c.confidence * 100).toFixed(0)}%</span>
                    <span className="text-blue-400">s:{(c.stability * 100).toFixed(0)}%</span>
                  </div>
                </div>
                <div className="flex gap-2 text-[9px] text-gray-500 mt-0.5">
                  <span>age: {c.age.toFixed(0)}s</span>
                  <span>exp: {c.experience_count}</span>
                  <span>versions: {c.historical_versions_count}</span>
                  {c.category_id && <Badge className="text-cyan-400 bg-cyan-400/10">{c.category_id}</Badge>}
                  {c.parent_concept_id && <Badge className="text-purple-400 bg-purple-400/10">parent</Badge>}
                </div>
                {c.relations.length > 0 && (
                  <div className="flex gap-1 mt-0.5">
                    {c.relations.slice(0, 3).map((r, i) => (
                      <Badge key={i} className="text-gray-400 bg-white/5">{r.type}:{r.target.substring(0, 6)}</Badge>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>}
        </SectionCard>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <SectionCard title="Concept Graph">
          <input value={graphFilter} onChange={e => setGraphFilter(e.target.value)}
            placeholder="Filter concepts by label..."
            className="mb-2 w-full bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white placeholder-gray-500" />
          <div className="flex gap-2 text-[10px] text-gray-500 mb-2">
            <span>{filteredNodes.length} / {graph?.nodes.length ?? 0} nodes</span>
            <span>{graph?.links.length ?? 0} links</span>
          </div>
          <div className="grid grid-cols-[1fr_auto] gap-2 max-h-64 overflow-auto">
            <div className="space-y-0.5">
              {filteredNodes.map(n => (
                <div key={n.id}
                  onClick={() => setSelectedNode(selectedNode?.id === n.id ? null : n)}
                  className={`flex items-center justify-between text-[11px] px-2 py-1 rounded cursor-pointer ${
                    selectedNode?.id === n.id ? "bg-primary/20" : "hover:bg-white/5"
                  }`}>
                  <div className="flex items-center gap-1.5 min-w-0">
                    <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${n.is_emergent ? "bg-yellow-400" : "bg-green-400"}`} />
                    <span className="text-gray-300 truncate max-w-[120px]">{n.label}</span>
                  </div>
                  <div className="flex gap-2 text-[9px] shrink-0">
                    <span className="text-gray-500">e:{n.experience_count}</span>
                    <span className="text-gray-500">c:{n.confidence.toFixed(2)}</span>
                  </div>
                </div>
              ))}
            </div>
            {selectedNode && (
              <div className="bg-white/5 rounded p-2 text-[10px] min-w-[140px]">
                <div className="text-white font-semibold mb-1">{selectedNode.label}</div>
                <div className="text-gray-400 space-y-0.5">
                  <div>ID: {selectedNode.id}</div>
                  <div>Confidence: {(selectedNode.confidence * 100).toFixed(0)}%</div>
                  <div>Stability: {(selectedNode.stability * 100).toFixed(0)}%</div>
                  <div>Experience: {selectedNode.experience_count}</div>
                  <div>Status: {selectedNode.is_emergent ? "emergent" : "stable"}</div>
                  {nodeLinks.length > 0 && (
                    <div className="pt-1 border-t border-white/10 mt-1">
                      <div className="text-gray-500 mb-0.5">Links ({nodeLinks.length}):</div>
                      {nodeLinks.slice(0, 6).map((l, i) => (
                        <div key={i} className="text-[8px]">
                          <span className="text-blue-400">{l.type}</span>
                          <span className="text-gray-600"> {l.source.substring(0, 5)}→{l.target.substring(0, 5)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
          {Object.keys(linkTypes).length > 0 && (
            <div className="flex flex-wrap gap-1 mt-2 pt-2 border-t border-white/5">
              {Object.entries(linkTypes).map(([type, count]) => (
                <Badge key={type} className="text-blue-400 bg-blue-400/10">{type}: {count}</Badge>
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard title="Recent History">
          <div className="space-y-1 max-h-80 overflow-auto">
            {history.length === 0 && <div className="text-xs text-gray-500">No history yet</div>}
            {history.map((h, i) => {
              const event = h.event as string;
              const label = (h.label || h.concept_id || "") as string;
              const time = h.time as number;
              const members = h.members as string[] | undefined;
              return (
                <div key={i} className="bg-white/5 rounded-lg p-2 text-[10px]">
                  <div className="flex items-center gap-1.5">
                    <Badge className={histColors[event] || "text-gray-400"}>{event}</Badge>
                    <span className="text-gray-300 truncate flex-1">{label}</span>
                    {time && <span className="text-gray-600 shrink-0">{new Date(time * 1000).toLocaleTimeString()}</span>}
                  </div>
                  {members && <div className="text-[9px] text-gray-500 mt-0.5">members: {members.join(", ")}</div>}
                </div>
              );
            })}
          </div>
        </SectionCard>
      </div>

      {st?.abstractions && st.abstractions.hierarchy.length > 0 && (
        <SectionCard title={`Abstraction Hierarchy (depth: ${st.abstractions.max_depth}, total: ${st.abstractions.total_abstractions})`}>
          <div className="max-h-48 overflow-auto text-xs space-y-1">
            {st.abstractions.hierarchy.map(a => (
              <div key={a.id} className="bg-white/5 rounded p-2" style={{ marginLeft: `${a.depth * 12}px` }}>
                <div className="flex justify-between items-center">
                  <span className="text-purple-300 font-mono">{a.label}</span>
                  <div className="flex gap-2 text-[9px]">
                    <span className="text-gray-500">d:{a.depth}</span>
                    <span className="text-green-400">c:{(a.confidence * 100).toFixed(0)}%</span>
                    <span className="text-gray-500">members:{a.members.length}</span>
                    <span className="text-gray-500">age:{a.age.toFixed(0)}s</span>
                  </div>
                </div>
                {a.members.length > 0 && (
                  <div className="text-[9px] text-gray-500 mt-0.5 truncate">{a.members.join(", ")}</div>
                )}
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      {st?.patterns && st.patterns.total_patterns > 0 && (
        <div className="grid grid-cols-2 gap-4">
          <SectionCard title={`Pattern Detection (${st.patterns.total_patterns} patterns, ${st.patterns.total_events_analyzed} events)`}>
            <div className="flex gap-3 text-[10px] text-gray-500 mb-2">
              <span>Recurring: {st.patterns.recurring_patterns}</span>
              <span>Threshold sim: {st.patterns.thresholds.similarity}</span>
              <span>Min occur: {st.patterns.thresholds.min_occurrences}</span>
            </div>
            <div className="max-h-48 overflow-auto space-y-1">
              {st.patterns.recent_patterns.slice(0, 10).map(p => (
                <div key={p.id} className="bg-white/5 rounded p-2 text-[10px]">
                  <div className="flex justify-between items-center">
                    <div className="flex gap-1 items-center min-w-0">
                      {p.features.slice(0, 3).map((f, i) => (
                        <Badge key={i} className="text-gray-300 bg-white/5">{f}</Badge>
                      ))}
                      {p.anomaly && <Badge className="text-red-400 bg-red-400/10">anomaly</Badge>}
                    </div>
                    <div className="flex gap-2 text-[9px] shrink-0">
                      <span className="text-gray-500">freq:{p.frequency}</span>
                      <span className={p.stability > 0.5 ? "text-green-400" : "text-yellow-400"}>
                        s:{(p.stability * 100).toFixed(0)}%
                      </span>
                      {p.anomaly && <span className="text-red-400">a:{(p.anomaly_score * 100).toFixed(0)}%</span>}
                    </div>
                  </div>
                  <div className="text-[9px] text-gray-600 mt-0.5">
                    sources:{p.source_count} | last:{new Date(p.last_seen * 1000).toLocaleTimeString()}
                  </div>
                </div>
              ))}
            </div>
          </SectionCard>

          <SectionCard title="Emergent Concept Relations">
            {emergent.length === 0 ? <div className="text-xs text-gray-500">No emergent concepts with relations</div>
            : <div className="max-h-48 overflow-auto space-y-1">
              {emergent.filter(c => c.relations.length > 0).slice(0, 8).map(c => (
                <div key={c.id} className="bg-white/5 rounded p-2 text-[10px]">
                  <div className="text-yellow-300 font-semibold mb-0.5">{c.label}</div>
                  <div className="flex flex-wrap gap-1">
                    {c.relations.map((r, i) => (
                      <Badge key={i} className={`${
                        r.type === "member_of" ? "text-blue-400 bg-blue-400/10" :
                        r.type === "related" ? "text-gray-400 bg-gray-400/10" :
                        "text-green-400 bg-green-400/10"
                      }`}>
                        {r.type}→{r.target.substring(0, 6)} ({(r.strength * 100).toFixed(0)}%)
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
            </div>}
          </SectionCard>
        </div>
      )}
    </div>
  );
}
