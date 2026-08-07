import { useState, useEffect, useCallback, useRef } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, RadarChart, Radar,
  PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from "recharts";
import { api } from "../lib/api";

interface CEIResponse {
  cei: number;
  components: Record<string, number>;
}

interface MetaLearningStrategy {
  id: string; name: string; success_rate: number; confidence: number;
  total_uses: number; avg_response_time_ms: number;
}
interface MetaLearningState {
  learning_rate: number; exploration_rate: number; total_cycles: number;
  total_strategies: number; total_results: number;
  strategies: MetaLearningStrategy[];
  recent_results: Array<{ strategy: string; outcome: number; context: string }>;
}

interface EvolutionProposal {
  id: string; module: string; description: string; status: string; risk: number;
}
interface EvolutionControllerState {
  total_proposals: number; total_applied: number; total_reverted: number;
  pending_count: number; last_evolution_time: number;
  applied_change_ids: string[]; reverted_change_ids: string[];
  recent_proposals: EvolutionProposal[];
}

interface ConceptEmergenceState {
  clusters_count: number; total_patterns_detected: number;
  total_clusters_formed: number; total_categories: number;
  hierarchies_count: number; stable_clusters: number;
  avg_stability: number; experience_log_size: number; last_emergence: number;
}

interface DynamicConceptSpaceState {
  total_concepts: number; active_concepts: number; total_relations: number;
  abstraction_avg: number; confidence_avg: number; stability_avg: number;
  usages_avg: number; total_created: number; total_merged: number;
  total_relations_formed: number; evolution_events: number;
}

interface KnowledgeGenHypothesis {
  time: number; hypothesis_id: string; method: string;
  confidence: number; novelty: number;
}
interface KnowledgeGenerationState {
  total_hypotheses_generated: number; total_validated: number;
  total_confirmed: number; active_hypotheses: number;
  total_hypotheses: number; avg_confidence: number; avg_novelty: number;
  methods_used: string[];
  recent_generations: KnowledgeGenHypothesis[];
}

function Trend({ curr, prev }: { curr: number; prev: number | undefined }) {
  if (prev === undefined) return null;
  const diff = curr - prev;
  if (Math.abs(diff) < 0.001) return <span className="text-gray-500 ml-1">→</span>;
  return diff > 0
    ? <span className="text-green-400 ml-1">↑</span>
    : <span className="text-red-400 ml-1">↓</span>;
}

function Toast({ msg, type, onClose }: { msg: string; type: "success" | "error"; onClose: () => void }) {
  useEffect(() => { const t = setTimeout(onClose, 3000); return () => clearTimeout(t); }, [onClose]);
  return (
    <div className={`fixed bottom-4 right-4 z-50 px-4 py-2 rounded-lg text-xs font-semibold shadow-lg transition-all ${
      type === "success" ? "bg-green-600 text-white" : "bg-red-600 text-white"
    }`}>
      {msg}
    </div>
  );
}

const CustomTooltip = ({ active, payload }: { active?: boolean; payload?: Array<Record<string, unknown>> }) => {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 text-xs space-y-1 border border-gray-700/50">
      {payload.map((entry: Record<string, unknown>, i: number) => (
        <div key={i} style={{ color: entry.color as string }}>
          {entry.name as string}: {(entry.value as number).toFixed(1)}
        </div>
      ))}
    </div>
  );
};

function SectionCard({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

export default function CognitiveEvolutionDashboard() {
  const [cei, setCei] = useState<CEIResponse | null>(null);
  const [metaLearning, setMetaLearning] = useState<MetaLearningState | null>(null);
  const [evolutionCtrl, setEvolutionCtrl] = useState<EvolutionControllerState | null>(null);
  const [emergence, setEmergence] = useState<ConceptEmergenceState | null>(null);
  const [conceptSpace, setConceptSpace] = useState<DynamicConceptSpaceState | null>(null);
  const [knowledgeGen, setKnowledgeGen] = useState<KnowledgeGenerationState | null>(null);
  const [loadingButtons, setLoadingButtons] = useState<Record<string, boolean>>({});
  const [toast, setToast] = useState<{ msg: string; type: "success" | "error" } | null>(null);
  const [genMethod, setGenMethod] = useState("speculation");
  const [genConceptA, setGenConceptA] = useState("");
  const [genConceptB, setGenConceptB] = useState("");
  const [errors, setErrors] = useState<Record<string, boolean>>({});

  const prevCei = useRef<number | undefined>();
  const prevEmergence = useRef<ConceptEmergenceState | null>(null);
  const prevConceptSpace = useRef<DynamicConceptSpaceState | null>(null);
  const prevKnowledgeGen = useRef<KnowledgeGenerationState | null>(null);
  const ceiHistory = useRef<Array<{ time: string; cei: number }>>([]);

  const showToast = (msg: string, type: "success" | "error") => setToast({ msg, type });

  const setLoading = (key: string, val: boolean) =>
    setLoadingButtons(p => ({ ...p, [key]: val }));

  const fetchAll = useCallback(async () => {
    const results = await Promise.allSettled([
      api("/api/v1/evolution/cei"),
      api("/api/v1/evolution/meta-learning"),
      api("/api/v1/evolution/controller"),
      api("/api/v1/evolution/concept-emergence"),
      api("/api/v1/evolution/concept-space"),
      api("/api/v1/evolution/knowledge-generation"),
    ]);
    const keys = ["cei", "metaLearning", "controller", "emergence", "conceptSpace", "knowledgeGen"];

    results.forEach((r, i) => {
      const key = keys[i];
      if (r.status === "fulfilled" && r.value.ok) {
        r.value.json().then(data => {
          setErrors(e => ({ ...e, [key]: false }));
          if (key === "cei") {
            prevCei.current = cei?.cei;
            setCei(data);
            ceiHistory.current = [
              ...ceiHistory.current.slice(-99),
              { time: new Date().toLocaleTimeString(), cei: data.cei * 100 },
            ];
          } else if (key === "metaLearning") {
            setMetaLearning(data);
          } else if (key === "controller") {
            setEvolutionCtrl(data);
          } else if (key === "emergence") {
            prevEmergence.current = emergence;
            setEmergence(data);
          } else if (key === "conceptSpace") {
            prevConceptSpace.current = conceptSpace;
            setConceptSpace(data);
          } else if (key === "knowledgeGen") {
            prevKnowledgeGen.current = knowledgeGen;
            setKnowledgeGen(data);
          }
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

  const postAction = async (url: string, key: string, successMsg: string) => {
    setLoading(key, true);
    try {
      const res = await api(url, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        fetchAll();
        showToast(successMsg, "success");
        return data;
      } else {
        showToast(`Action failed: ${res.status}`, "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setLoading(key, false);
    }
  };

  const runEmergenceCycle = () => postAction(
    "/api/v1/evolution/concept-emergence/cycle", "emergenceCycle", "Emergence cycle complete!"
  );

  const runConceptEvolve = () => postAction(
    "/api/v1/evolution/concept-space/evolve", "conceptEvolve", "Concepts evolved!"
  );

  const controllerAction = async (proposalId: string, action: string) => {
    setLoading(`ctrl-${action}-${proposalId}`, true);
    try {
      const res = await api(`/api/v1/evolution/controller/${action}?proposal_id=${proposalId}`, { method: "POST" });
      if (res.ok) {
        fetchAll();
        showToast(`Proposal ${action}d`, "success");
      } else {
        showToast(`${action} failed`, "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setLoading(`ctrl-${action}-${proposalId}`, false);
    }
  };

  const generateHypothesis = async () => {
    setLoading("genHypothesis", true);
    try {
      let url = `/api/v1/evolution/knowledge-generation/generate?method=${genMethod}`;
      if (genConceptA) url += `&concept_a=${encodeURIComponent(genConceptA)}`;
      if (genConceptB) url += `&concept_b=${encodeURIComponent(genConceptB)}`;
      const res = await api(url, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        fetchAll();
        showToast(`Hypothesis ${data.hypothesis_id} generated!`, "success");
      } else {
        showToast("Generation failed", "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setLoading("genHypothesis", false);
    }
  };

  const radarData = cei ? Object.entries(cei.components).map(([key, val]) => ({
    category: key.charAt(0).toUpperCase() + key.slice(1),
    value: val * 100,
    fullMark: 100,
  })) : [];

  const stablePct = emergence && emergence.total_clusters_formed > 0
    ? (emergence.stable_clusters / emergence.total_clusters_formed * 100).toFixed(0)
    : null;

  const statusColor = (s: string) =>
    s === "applied" ? "text-green-400" : s === "reverted" ? "text-red-400" : "text-yellow-400";

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      {toast && <Toast msg={toast.msg} type={toast.type} onClose={() => setToast(null)} />}

      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-sm font-bold">E</div>
          <div className="flex-1">
            <h1 className="text-xl font-bold">Cognitive Evolution</h1>
            <p className="text-xs text-gray-400">Level 9 Architecture — Emergent Cognitive System</p>
          </div>
          <div className="flex gap-2 shrink-0">
            <button onClick={runEmergenceCycle} disabled={loadingButtons["emergenceCycle"]}
              className="px-3 py-1.5 rounded text-xs font-semibold bg-blue-600 hover:bg-blue-500 text-white transition-all disabled:opacity-40">
              {loadingButtons["emergenceCycle"] ? "Processing..." : "Run Emergence Cycle"}
            </button>
            <button onClick={runConceptEvolve} disabled={loadingButtons["conceptEvolve"]}
              className="px-3 py-1.5 rounded text-xs font-semibold bg-purple-600 hover:bg-purple-500 text-white transition-all disabled:opacity-40">
              {loadingButtons["conceptEvolve"] ? "Processing..." : "Evolve Concepts"}
            </button>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${cei ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{cei ? 'Live' : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-4 gap-4">
        <SectionCard title={`CEI Score${prevCei.current !== undefined ? " (prev: " + prevCei.current.toFixed(1) + "%)" : ""}`}>
          <div className="text-center">
            <div className={`text-3xl font-bold font-mono ${(cei?.cei ?? 0) >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
              {cei ? ((cei.cei * 100).toFixed(1) + "%") : errors["cei"] ? "Error" : "---"}
              {cei && <Trend curr={cei.cei} prev={prevCei.current} />}
            </div>
            <div className="text-[10px] text-gray-500 mt-1">Cognitive Evolution Index</div>
          </div>
        </SectionCard>

        <SectionCard title="Emergence">
          {emergence ? (
            <div className="text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-gray-400">Clusters</span>
                <span className="text-white">{emergence.clusters_count}<Trend curr={emergence.clusters_count} prev={prevEmergence.current?.clusters_count} /></span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Patterns</span>
                <span className="text-white">{emergence.total_patterns_detected}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Stable</span>
                <span className="text-green-400">{emergence.stable_clusters}{stablePct !== null && <span className="text-gray-500 ml-1">({stablePct}%)</span>}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Avg Stability</span>
                <span className="text-white">{(emergence.avg_stability * 100).toFixed(1)}%<Trend curr={emergence.avg_stability} prev={prevEmergence.current?.avg_stability} /></span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Hierarchies</span>
                <span className="text-white">{emergence.hierarchies_count}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Experience Log</span>
                <span className="text-white">{emergence.experience_log_size}</span>
              </div>
              {emergence.total_clusters_formed > 0 && (
                <div className="mt-2">
                  <div className="flex justify-between text-[10px] text-gray-500 mb-0.5">
                    <span>Stable ratio</span><span>{stablePct}%</span>
                  </div>
                  <div className="w-full h-1.5 bg-white/10 rounded-full overflow-hidden">
                    <div className="h-full bg-green-500 rounded-full transition-all"
                      style={{ width: `${stablePct}%` }} />
                  </div>
                </div>
              )}
            </div>
          ) : <div className="text-xs text-gray-500">{errors["emergence"] ? "Error" : "Loading..."}</div>}
        </SectionCard>

        <SectionCard title="Concept Space">
          {conceptSpace ? (
            <div className="text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-gray-400">Active</span>
                <span className="text-white">{conceptSpace.active_concepts}<Trend curr={conceptSpace.active_concepts} prev={prevConceptSpace.current?.active_concepts} /></span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Confidence μ</span>
                <span className="text-white">{(conceptSpace.confidence_avg * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Stability μ</span>
                <span className="text-white">{(conceptSpace.stability_avg * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Abstraction μ</span>
                <span className="text-white">{(conceptSpace.abstraction_avg * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Relations</span>
                <span className="text-white">{conceptSpace.total_relations}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Created</span>
                <span className="text-green-400">{conceptSpace.total_created}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Merged</span>
                <span className="text-yellow-400">{conceptSpace.total_merged}<Trend curr={conceptSpace.total_merged} prev={prevConceptSpace.current?.total_merged} /></span>
              </div>
            </div>
          ) : <div className="text-xs text-gray-500">{errors["conceptSpace"] ? "Error" : "Loading..."}</div>}
        </SectionCard>

        <SectionCard title="Knowledge Generation">
          {knowledgeGen ? (
            <div className="text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-gray-400">Hypotheses</span>
                <span className="text-white">{knowledgeGen.total_hypotheses_generated}<Trend curr={knowledgeGen.total_hypotheses_generated} prev={prevKnowledgeGen.current?.total_hypotheses_generated} /></span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Validated</span>
                <span className="text-green-400">{knowledgeGen.total_validated}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Confirmed</span>
                <span className="text-green-400">{knowledgeGen.total_confirmed}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Active</span>
                <span className="text-white">{knowledgeGen.active_hypotheses}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Avg Confidence</span>
                <span className="text-white">{(knowledgeGen.avg_confidence * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Avg Novelty</span>
                <span className="text-white">{(knowledgeGen.avg_novelty * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Methods</span>
                <span className="text-white">{knowledgeGen.methods_used.join(", ")}</span>
              </div>
            </div>
          ) : <div className="text-xs text-gray-500">{errors["knowledgeGen"] ? "Error" : "Loading..."}</div>}
        </SectionCard>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <SectionCard title="CEI Radar">
          {radarData.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <RadarChart data={radarData}>
                <PolarGrid stroke="#ffffff20" />
                <PolarAngleAxis dataKey="category" tick={{ fontSize: 10, fill: "#6b7280" }} />
                <PolarRadiusAxis domain={[0, 100]} tick={{ fontSize: 9, fill: "#6b7280" }} />
                <Radar dataKey="value" stroke="#22c55e" fill="#22c55e" fillOpacity={0.2} strokeWidth={2} />
              </RadarChart>
            </ResponsiveContainer>
          ) : <div className="text-xs text-gray-500">No CEI data yet</div>}
        </SectionCard>

        <SectionCard title="CEI History (last 100 samples)">
          {ceiHistory.current.length > 1 ? (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={ceiHistory.current}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                <XAxis dataKey="time" tick={{ fontSize: 9, fill: "#6b7280" }} interval="preserveStartEnd" />
                <YAxis domain={[0, 100]} tick={{ fontSize: 9, fill: "#6b7280" }} />
                <Tooltip content={<CustomTooltip />} />
                <Line type="monotone" dataKey="cei" stroke="#22c55e" strokeWidth={2} dot={false} name="CEI %" />
              </LineChart>
            </ResponsiveContainer>
          ) : <div className="text-xs text-gray-500">Collecting data...</div>}
        </SectionCard>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <SectionCard title="Meta-Learning Strategies">
          {metaLearning ? (
            <div className="text-xs space-y-2 max-h-[320px] overflow-y-auto">
              <div className="flex justify-between text-gray-500 pb-1 border-b border-white/5">
                <span>Strategy</span><span>Rate</span><span>Avg ms</span><span>Uses</span>
              </div>
              {metaLearning.strategies.map((s) => (
                <div key={s.id} className="flex justify-between items-center py-1 border-b border-white/5 last:border-0">
                  <span className="text-gray-300">{s.name}</span>
                  <div className="flex gap-3">
                    <span className={`font-mono ${s.success_rate >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                      {(s.success_rate * 100).toFixed(0)}%
                    </span>
                    <span className="text-gray-500 font-mono">{s.avg_response_time_ms.toFixed(0)}</span>
                    <span className="text-gray-500 font-mono">{s.total_uses}</span>
                  </div>
                </div>
              ))}
              <div className="pt-2 text-gray-500 flex justify-between">
                <span>LR: {metaLearning.learning_rate.toFixed(4)}</span>
                <span>Explore: {(metaLearning.exploration_rate * 100).toFixed(1)}%</span>
                <span>Total cycles: {metaLearning.total_cycles}</span>
              </div>
              {metaLearning.recent_results.length > 0 && (
                <div className="pt-2 border-t border-white/5">
                  <div className="text-gray-400 mb-1">Recent results:</div>
                  {metaLearning.recent_results.slice(-5).reverse().map((r, i) => (
                    <div key={i} className="flex justify-between text-[10px] py-0.5">
                      <span className="text-gray-500">{r.strategy}</span>
                      <span className={r.outcome >= 0.5 ? "text-green-400" : "text-red-400"}>
                        {(r.outcome * 100).toFixed(0)}%
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : <div className="text-xs text-gray-500">{errors["metaLearning"] ? "Error" : "Loading..."}</div>}
        </SectionCard>

        <SectionCard title="Evolution Controller">
          {evolutionCtrl ? (
            <div className="text-xs space-y-2">
              <div className="grid grid-cols-3 gap-2 mb-3">
                <div className="text-center bg-white/5 rounded p-2">
                  <div className="text-lg font-bold text-green-400">{evolutionCtrl.total_applied}</div>
                  <div className="text-[10px] text-gray-500">Applied</div>
                </div>
                <div className="text-center bg-white/5 rounded p-2">
                  <div className="text-lg font-bold text-yellow-400">{evolutionCtrl.pending_count}</div>
                  <div className="text-[10px] text-gray-500">Pending</div>
                </div>
                <div className="text-center bg-white/5 rounded p-2">
                  <div className="text-lg font-bold text-red-400">{evolutionCtrl.total_reverted}</div>
                  <div className="text-[10px] text-gray-500">Reverted</div>
                </div>
              </div>
              {evolutionCtrl.last_evolution_time > 0 && (
                <div className="text-[10px] text-gray-500 mb-2">
                  Last evolution: {new Date(evolutionCtrl.last_evolution_time * 1000).toLocaleTimeString()}
                </div>
              )}
              {evolutionCtrl.recent_proposals.length > 0 && (
                <div>
                  <div className="text-gray-400 mb-1">Proposals:</div>
                  <div className="max-h-[180px] overflow-y-auto space-y-1">
                    {evolutionCtrl.recent_proposals.slice().reverse().map((p) => (
                      <div key={p.id} className="flex items-center gap-1 py-0.5 border-b border-white/5 last:border-0">
                        <span className={`text-[10px] px-1 rounded ${statusColor(p.status)} bg-white/5`}>{p.status}</span>
                        <span className="text-gray-300 truncate flex-1 text-[11px]">{p.description.substring(0, 28)}</span>
                        <span className="text-gray-500 text-[10px]">{p.module}</span>
                        {(p.status === "proposed" || p.status === "simulated") && (
                          <div className="flex gap-0.5 ml-1">
                            <button onClick={() => controllerAction(p.id, "simulate")}
                              disabled={loadingButtons[`ctrl-simulate-${p.id}`]}
                              className="px-1.5 py-0.5 rounded text-[9px] bg-blue-600/60 hover:bg-blue-500 text-white disabled:opacity-40">
                              Sim
                            </button>
                            <button onClick={() => controllerAction(p.id, "evaluate")}
                              disabled={loadingButtons[`ctrl-evaluate-${p.id}`]}
                              className="px-1.5 py-0.5 rounded text-[9px] bg-yellow-600/60 hover:bg-yellow-500 text-white disabled:opacity-40">
                              Eval
                            </button>
                          </div>
                        )}
                        {p.status === "approved" && (
                          <div className="flex gap-0.5 ml-1">
                            <button onClick={() => controllerAction(p.id, "apply")}
                              disabled={loadingButtons[`ctrl-apply-${p.id}`]}
                              className="px-1.5 py-0.5 rounded text-[9px] bg-green-600/60 hover:bg-green-500 text-white disabled:opacity-40">
                              Apply
                            </button>
                            <button onClick={() => controllerAction(p.id, "revert")}
                              disabled={loadingButtons[`ctrl-revert-${p.id}`]}
                              className="px-1.5 py-0.5 rounded text-[9px] bg-red-600/60 hover:bg-red-500 text-white disabled:opacity-40">
                              Rev
                            </button>
                          </div>
                        )}
                        {p.status === "applied" && (
                          <button onClick={() => controllerAction(p.id, "revert")}
                            disabled={loadingButtons[`ctrl-revert-${p.id}`]}
                            className="px-1.5 py-0.5 rounded text-[9px] bg-red-600/60 hover:bg-red-500 text-white disabled:opacity-40 ml-1">
                            Revert
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : <div className="text-xs text-gray-500">{errors["controller"] ? "Error" : "Loading..."}</div>}
        </SectionCard>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <SectionCard title="Generate Hypothesis">
          <div className="text-xs space-y-2">
            <div className="flex gap-2 items-center">
              <label className="text-gray-400">Method:</label>
              <select value={genMethod} onChange={e => setGenMethod(e.target.value)}
                className="bg-white/5 border border-white/10 rounded px-2 py-1 text-white text-xs">
                <option value="speculation">Speculation</option>
                <option value="combination">Combination</option>
                <option value="analogy">Analogy</option>
              </select>
            </div>
            <div className="flex gap-2 items-center">
              <label className="text-gray-400">Concept A:</label>
              <input value={genConceptA} onChange={e => setGenConceptA(e.target.value)}
                placeholder="e.g. intelligence"
                className="bg-white/5 border border-white/10 rounded px-2 py-1 text-white text-xs flex-1" />
            </div>
            {(genMethod === "combination" || genMethod === "analogy") && (
              <div className="flex gap-2 items-center">
                <label className="text-gray-400">Concept B:</label>
                <input value={genConceptB} onChange={e => setGenConceptB(e.target.value)}
                  placeholder="e.g. creativity"
                  className="bg-white/5 border border-white/10 rounded px-2 py-1 text-white text-xs flex-1" />
              </div>
            )}
            <button onClick={generateHypothesis} disabled={loadingButtons["genHypothesis"]}
              className="px-3 py-1.5 rounded text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition-all disabled:opacity-40">
              {loadingButtons["genHypothesis"] ? "Generating..." : "Generate Hypothesis"}
            </button>
            {knowledgeGen && knowledgeGen.recent_generations.length > 0 && (
              <div className="pt-2 border-t border-white/5">
                <div className="text-gray-400 mb-1">Recent generations:</div>
                {knowledgeGen.recent_generations.slice(-5).reverse().map((g, i) => (
                  <div key={i} className="flex justify-between text-[10px] py-0.5">
                    <span className="text-gray-500">{g.method}</span>
                    <span className="text-gray-300">{(g.confidence * 100).toFixed(0)}%</span>
                    <span className="text-gray-500">novelty: {(g.novelty * 100).toFixed(0)}%</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </SectionCard>

        <SectionCard title="Concept Space Details">
          {conceptSpace ? (
            <div className="text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-gray-400">Total Concepts</span>
                <span className="text-white">{conceptSpace.total_concepts}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Active / Total</span>
                <span className="text-white">{conceptSpace.active_concepts} / {conceptSpace.total_concepts}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Usages μ</span>
                <span className="text-white">{conceptSpace.usages_avg.toFixed(1)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Relations Formed</span>
                <span className="text-white">{conceptSpace.total_relations_formed}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-400">Evolution Events</span>
                <span className="text-white">{conceptSpace.evolution_events}</span>
              </div>
              {conceptSpace.evolution_events > 0 && (
                <div className="mt-3">
                  <div className="flex justify-between text-gray-400 mb-1">Health Metrics</div>
                  <div className="grid grid-cols-3 gap-1">
                    <div className="bg-white/5 rounded p-1.5 text-center">
                      <div className="text-green-400 font-mono text-sm">{(conceptSpace.confidence_avg * 100).toFixed(0)}%</div>
                      <div className="text-[9px] text-gray-500">Confidence</div>
                    </div>
                    <div className="bg-white/5 rounded p-1.5 text-center">
                      <div className="text-blue-400 font-mono text-sm">{(conceptSpace.stability_avg * 100).toFixed(0)}%</div>
                      <div className="text-[9px] text-gray-500">Stability</div>
                    </div>
                    <div className="bg-white/5 rounded p-1.5 text-center">
                      <div className="text-purple-400 font-mono text-sm">{(conceptSpace.abstraction_avg * 100).toFixed(0)}%</div>
                      <div className="text-[9px] text-gray-500">Abstraction</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ) : <div className="text-xs text-gray-500">Loading...</div>}
        </SectionCard>
      </div>
    </div>
  );
}
