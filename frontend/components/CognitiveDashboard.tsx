import { useState, useEffect } from "react";
import { api } from "../lib/api";

interface ReasoningState {
  total_operations: number;
  recent_reasoning: Array<{ type: string; conclusion: string; confidence: number }>;
  reasoning_count_by_type: Record<string, number>;
}

interface SimulationState {
  total_simulations: number;
  recent_simulations: Array<{ hypothesis: string; confidence: number; estimated_impact: number; risk_score: number }>;
}

interface AutonomyState {
  phase: string;
  autonomy_level: number;
  maturity: number;
  reliability: number;
  meta_awareness?: number;
  allowed_modules: string[];
  phase_transitions: Array<{ timestamp: number; from_phase: string; to_phase: string }>;
  reflective_insights?: string[];
  self_modification_count?: number;
}

interface ExplorationState {
  exploration_level: number;
  curiosity_factor: number;
  discovered_topics_count: number;
  recent_discoveries: string[];
}

interface ProgressionState {
  current: {
    knowledge_growth: number;
    problem_solving: number;
    adaptation_rate: number;
    efficiency: number;
    strategy_creation: number;
    identity_development: number;
    creativity: number;
    composite: number;
  };
  growth_rate: number;
}

interface SelfModelState {
  capabilities: Record<string, number>;
  self_summary: string;
  transformation_count: number;
}

interface GoalManagerState {
  active_goals: Array<{ id: string; type: string; description: string; priority: number; progress: number }>;
  completed_count: number;
  highest_priority: { description: string; priority: number } | null;
}

interface WorldModelState {
  entity_count: number;
  hypotheses_count: number;
  confirmed_hypotheses: number;
  event_count: number;
  recent_entities: Array<{ name: string; type: string; reliability: number }>;
}

interface CuriosityEngineState {
  curiosity_score: number;
  total_questions_generated: number;
  active_gaps: number;
  recent_questions: string[];
}

interface MotivationState {
  drives: Record<string, number>;
  dominant_drive: string;
  dominant_value: number;
  recent_decisions: Array<{ selected: string; score: number }>;
}

interface ReflectionState {
  total_reflections: number;
  insights: string[];
  last_reflection: Record<string, unknown> | null;
}

interface KnowledgeValidationState {
  total_nodes: number;
  status_distribution: Record<string, number>;
  contradictions_total: number;
  contradictions_unresolved: number;
}

interface TimeEngineState {
  total_tracked: number;
  active_count: number;
  average_frequency: number;
}

interface ExperienceEngineState {
  total_experiences: number;
  average_evaluation: number;
}

interface StabilityState {
  stability: number;
  recent_changes: number;
}

interface MaturityState {
  maturity_score: number;
  factors: Record<string, number>;
  can_transition: Record<string, boolean>;
}

interface TruthState {
  total_statements: number;
  average_probability?: number;
}

interface CoherenceState {
  coherence: number;
  contradictions_unresolved: number;
}

interface CognitiveData {
  reasoning: ReasoningState;
  simulation: SimulationState;
  autonomy: AutonomyState;
  exploration: ExplorationState;
  progression: ProgressionState;
  self_model: SelfModelState;
  goal_manager: GoalManagerState;
  world_model: WorldModelState;
  curiosity_engine: CuriosityEngineState;
  motivation: MotivationState;
  reflection: ReflectionState;
  knowledge_validation: KnowledgeValidationState;
  time_engine: TimeEngineState;
  experience_engine: ExperienceEngineState;
  stability_engine: StabilityState;
  maturity_engine: MaturityState;
  truth_engine: TruthState;
  coherence_engine: CoherenceState;
}

export default function CognitiveDashboard() {
  const [data, setData] = useState<CognitiveData | null>(null);
  const [loading, setLoading] = useState(true);
  const [reasoningInput, setReasoningInput] = useState("");
  const [reasoningType, setReasoningType] = useState("deduction");
  const [reasoningResult, setReasoningResult] = useState<Record<string, unknown> | null>(null);
  const [simulationInput, setSimulationInput] = useState("");
  const [simulationResult, setSimulationResult] = useState<Record<string, unknown> | null>(null);

  const fetchData = async () => {
    try {
      const res = await api("/api/v1/evolution");
      const d = await res.json();
      setData({
        reasoning: d.reasoning || { total_operations: 0, recent_reasoning: [], reasoning_count_by_type: {} },
        simulation: d.simulation || { total_simulations: 0, recent_simulations: [] },
        autonomy: d.autonomy || { phase: "formation", autonomy_level: 0, maturity: 0, reliability: 0, meta_awareness: 0, allowed_modules: [], phase_transitions: [], reflective_insights: [], self_modification_count: 0 },
        exploration: d.exploration || { exploration_level: 0.3, curiosity_factor: 0.3, discovered_topics_count: 0, recent_discoveries: [] },
        progression: d.progression || { current: { knowledge_growth: 0, problem_solving: 0, adaptation_rate: 0, efficiency: 0, strategy_creation: 0, identity_development: 0, creativity: 0, composite: 0 }, growth_rate: 0 },
        self_model: d.self_model || { capabilities: {}, self_summary: "", transformation_count: 0 },
        goal_manager: d.goal_manager || { active_goals: [], completed_count: 0, highest_priority: null },
        world_model: d.world_model || { entity_count: 0, hypotheses_count: 0, confirmed_hypotheses: 0, event_count: 0, recent_entities: [] },
        curiosity_engine: d.curiosity_engine || { curiosity_score: 0.3, total_questions_generated: 0, active_gaps: 0, recent_questions: [] },
        motivation: d.motivation || { drives: {}, dominant_drive: "", dominant_value: 0, recent_decisions: [] },
        reflection: d.reflection || { total_reflections: 0, insights: [], last_reflection: null },
        knowledge_validation: d.knowledge_validation || { total_nodes: 0, status_distribution: {}, contradictions_total: 0, contradictions_unresolved: 0 },
        time_engine: d.time_engine || { total_tracked: 0, active_count: 0, average_frequency: 0 },
        experience_engine: d.experience_engine || { total_experiences: 0, average_evaluation: 0 },
        stability_engine: d.stability_engine || { stability: 1, recent_changes: 0 },
        maturity_engine: d.maturity_engine || { maturity_score: 0, factors: {}, can_transition: {} },
        truth_engine: d.truth_engine || { total_statements: 0, average_probability: 0 },
        coherence_engine: d.coherence_engine || { coherence: 1, contradictions_unresolved: 0 },
      });
    } catch {
      console.error("Failed to fetch cognitive data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000);
    return () => clearInterval(interval);
  }, []);

  const executeReasoning = async () => {
    if (!reasoningInput.trim()) return;
    try {
      const res = await api("/api/v1/reasoning/execute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: reasoningType,
          premises: [reasoningInput],
          query: reasoningInput,
        }),
      });
      const result = await res.json();
      setReasoningResult(result);
    } catch {
      console.error("Reasoning failed");
    }
  };

  const executeSimulation = async () => {
    if (!simulationInput.trim()) return;
    try {
      const res = await api("/api/v1/simulation/execute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ hypothesis: simulationInput }),
      });
      const result = await res.json();
      setSimulationResult(result);
    } catch {
      console.error("Simulation failed");
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <div className="text-primary animate-pulse">Loading cognitive modules...</div>
      </div>
    );
  }

  const MetricCard = ({ label, value, color = "text-primary" }: { label: string; value: string | number; color?: string }) => (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <div className="text-xs text-gray-400 mb-1">{label}</div>
      <div className={`text-lg font-mono font-bold ${color}`}>{value}</div>
    </div>
  );

  const p = data?.progression?.current;
  const a = data?.autonomy;
  const e = data?.exploration;
  const r = data?.reasoning;
  const s = data?.simulation;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-purple-500 to-violet-600 flex items-center justify-center text-sm font-bold">C</div>
          <div>
            <h1 className="text-xl font-bold">Cognitive Dashboard</h1>
            <p className="text-xs text-gray-400">Cognitive Architecture — Neurons & Attention</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? `Phase: ${a?.phase ?? "---"}` : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchData} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <MetricCard
          label="Phase"
          value={a?.phase === "reflective" ? "Reflective" : a?.phase === "evolutionary" ? "Evolutive" : a?.phase === "assisted" ? "Assisted" : "Formation"}
          color={a?.phase === "reflective" ? "text-purple-400" : a?.phase === "evolutionary" ? "text-green-400" : a?.phase === "assisted" ? "text-yellow-400" : "text-blue-400"}
        />
        <MetricCard label="Autonomy" value={`${((a?.autonomy_level ?? 0) * 100).toFixed(1)}%`} color="text-primary" />
        <MetricCard label="Maturity" value={`${((a?.maturity ?? 0) * 100).toFixed(1)}%`} />
        <MetricCard label="Reliability" value={`${((a?.reliability ?? 0) * 100).toFixed(1)}%`} color="text-secondary" />
        <MetricCard label="Exploration" value={`${((e?.exploration_level ?? 0) * 100).toFixed(1)}%`} color="text-yellow-400" />
        <MetricCard label="Curiosity" value={`${((data?.curiosity_engine?.curiosity_score ?? 0) * 100).toFixed(1)}%`} color="text-yellow-400" />
        <MetricCard label="Reasoning Ops" value={r?.total_operations ?? 0} color="text-secondary" />
        <MetricCard label="Simulations" value={s?.total_simulations ?? 0} />
        <MetricCard label="Discoveries" value={e?.discovered_topics_count ?? 0} />
        <MetricCard label="Goals" value={data?.goal_manager?.active_goals?.length ?? 0} color="text-secondary" />
        <MetricCard label="Entities" value={data?.world_model?.entity_count ?? 0} />
        <MetricCard label="Reflections" value={data?.reflection?.total_reflections ?? 0} />
      </div>

      {p && (
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Progression Vector</h3>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
            {[
              { label: "Knowledge", key: "knowledge_growth" as const, color: "text-primary" },
              { label: "Problem Solving", key: "problem_solving" as const, color: "text-secondary" },
              { label: "Adaptation", key: "adaptation_rate" as const, color: "text-yellow-400" },
              { label: "Efficiency", key: "efficiency" as const, color: "text-green-400" },
              { label: "Strategy", key: "strategy_creation" as const, color: "text-purple-400" },
              { label: "Identity", key: "identity_development" as const, color: "text-pink-400" },
              { label: "Creativity", key: "creativity" as const, color: "text-orange-400" },
            ].map((metric) => (
              <div key={metric.key} className="bg-white/5 rounded-lg p-3">
                <div className="text-[10px] text-gray-500 mb-1">{metric.label}</div>
                <div className={`text-base font-mono font-bold ${metric.color}`}>
                  {(p[metric.key] * 100).toFixed(1)}%
                </div>
                <div className="mt-2 h-1.5 bg-white/5 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${metric.color.replace("text-", "bg-")}`}
                    style={{ width: `${Math.min(100, p[metric.key] * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-3 text-xs text-gray-500">
            Composite: <span className="text-primary font-mono font-bold">{(p.composite * 100).toFixed(1)}%</span>
            {" | "}Growth Rate: <span className={(data?.progression?.growth_rate ?? 0) >= 0 ? "text-green-400" : "text-red-400"}>
              {((data?.progression?.growth_rate ?? 0) * 100).toFixed(2)}%
            </span>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Reasoning Engine</h3>
          <div className="flex gap-2 mb-3">
            {["deduction", "induction", "comparison", "analogy"].map((t) => (
              <button
                key={t}
                onClick={() => setReasoningType(t)}
                className={`px-2 py-1 rounded text-[10px] font-medium transition-colors ${
                  reasoningType === t
                    ? "bg-primary/20 text-primary border border-primary/30"
                    : "text-gray-500 border border-transparent hover:border-white/10"
                }`}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="flex gap-2 mb-3">
            <input
              value={reasoningInput}
              onChange={(e) => setReasoningInput(e.target.value)}
              placeholder="Enter premise or question..."
              className="flex-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white placeholder-gray-500 focus:outline-none focus:border-primary/50"
              onKeyDown={(e) => e.key === "Enter" && executeReasoning()}
            />
            <button
              onClick={executeReasoning}
              className="px-3 py-2 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors"
            >
              Execute
            </button>
          </div>
          {reasoningResult && (
            <div className="bg-white/5 rounded-lg p-3 text-xs space-y-1">
              <div className="text-gray-400">Conclusion:</div>
              <div className="text-gray-200">{(reasoningResult.conclusion as string)?.slice(0, 200)}</div>
              <div className="flex gap-2 mt-2">
                <span className="text-primary">confidence: {((reasoningResult.confidence as number) * 100).toFixed(1)}%</span>
              </div>
            </div>
          )}
          {r?.recent_reasoning && r.recent_reasoning.length > 0 && (
            <div className="mt-3 space-y-1 max-h-32 overflow-y-auto scrollbar-thin">
              <div className="text-[10px] text-gray-500 uppercase">Recent Reasoning</div>
              {r.recent_reasoning.slice().reverse().slice(0, 5).map((item, i) => (
                <div key={i} className="flex items-start gap-2 text-[11px]">
                  <span className={`shrink-0 px-1 py-0.5 rounded ${
                    item.type === "deduction" ? "bg-blue-400/20 text-blue-400" :
                    item.type === "induction" ? "bg-green-400/20 text-green-400" :
                    item.type === "comparison" ? "bg-yellow-400/20 text-yellow-400" :
                    "bg-purple-400/20 text-purple-400"
                  }`}>{item.type}</span>
                  <span className="text-gray-400 truncate">{item.conclusion.slice(0, 80)}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Simulation Engine</h3>
          <div className="flex gap-2 mb-3">
            <input
              value={simulationInput}
              onChange={(e) => setSimulationInput(e.target.value)}
              placeholder="Enter hypothesis to simulate..."
              className="flex-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white placeholder-gray-500 focus:outline-none focus:border-primary/50"
              onKeyDown={(e) => e.key === "Enter" && executeSimulation()}
            />
            <button
              onClick={executeSimulation}
              className="px-3 py-2 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors"
            >
              Simulate
            </button>
          </div>
          {simulationResult && (
            <div className="bg-white/5 rounded-lg p-3 text-xs space-y-1.5">
              <div>
                <span className="text-gray-400">Prediction:</span>
                <span className="text-gray-200 ml-1">{(simulationResult.predicted_outcome as string)?.slice(0, 120)}</span>
              </div>
              <div className="flex gap-3">
                <span className="text-primary">confidence: {((simulationResult.confidence as number) * 100).toFixed(1)}%</span>
                <span className="text-yellow-400">impact: {((simulationResult.estimated_impact as number) * 100).toFixed(1)}%</span>
                <span className="text-red-400">risk: {((simulationResult.risk_score as number) * 100).toFixed(1)}%</span>
              </div>
              {(simulationResult.alternative_outcomes as unknown as string[] | undefined)?.length ? (
                <div>
                  <div className="text-gray-400 mt-1">Alternatives:</div>
                  {(simulationResult.alternative_outcomes as unknown as string[]).slice(0, 2).map((alt, i) => (
                    <div key={i} className="text-gray-500 ml-2">- {alt.slice(0, 80)}</div>
                  ))}
                </div>
              ) : null}
            </div>
          )}
          {s?.recent_simulations && s.recent_simulations.length > 0 && (
            <div className="mt-3 space-y-1 max-h-32 overflow-y-auto scrollbar-thin">
              <div className="text-[10px] text-gray-500 uppercase">Recent Simulations</div>
              {s.recent_simulations.slice().reverse().slice(0, 5).map((item, i) => (
                <div key={i} className="flex items-center gap-2 text-[11px]">
                  <span className="text-gray-400 truncate flex-1">{item.hypothesis.slice(0, 60)}</span>
                  <span className={`text-[10px] ${item.confidence > 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                    {((item.confidence ?? 0) * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
        <h3 className="text-sm font-semibold text-gray-300 mb-3">Autonomy Details</h3>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div>
            <div className="text-xs text-gray-400 mb-2">Allowed Modules</div>
            <div className="flex flex-wrap gap-1.5">
              {(a?.allowed_modules ?? []).length > 0 ? (
                a?.allowed_modules.map((mod, i) => (
                  <span key={i} className="px-2 py-0.5 rounded text-[10px] bg-white/5 text-gray-300 border border-white/10">
                    {mod}
                  </span>
                ))
              ) : (
                <span className="text-xs text-gray-500">No modules yet (Formation phase)</span>
              )}
            </div>
            {a?.phase_transitions && a.phase_transitions.length > 0 && (
              <div className="mt-3">
                <div className="text-xs text-gray-400 mb-1">Phase Transitions</div>
                {a.phase_transitions.slice(-3).map((t, i) => (
                  <div key={i} className="text-[11px] text-gray-500">
                    {t.from_phase} → {t.to_phase}
                  </div>
                ))}
              </div>
            )}
          </div>
          <div>
            <div className="text-xs text-gray-400 mb-2">Capabilities by Phase</div>
            <div className="space-y-1.5 text-[11px]">
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${a?.phase === "formation" || a?.phase === "assisted" || a?.phase === "evolutionary" ? "bg-green-500" : "bg-gray-600"}`} />
                <span className={a?.phase === "formation" ? "text-gray-300" : "text-gray-500"}>Phase 1: Formation — passive learning</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${a?.phase === "assisted" || a?.phase === "evolutionary" ? "bg-green-500" : "bg-gray-600"}`} />
                <span className={a?.phase === "assisted" || a?.phase === "evolutionary" ? "text-gray-300" : "text-gray-500"}>Phase 2: Assisted — reasoning + exploration</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${a?.phase === "evolutionary" || a?.phase === "reflective" ? "bg-green-500" : "bg-gray-600"}`} />
                <span className={a?.phase === "evolutionary" || a?.phase === "reflective" ? "text-gray-300" : "text-gray-500"}>Phase 3: Evolutionary — full autonomy</span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${a?.phase === "reflective" ? "bg-purple-500" : "bg-gray-600"}`} />
                <span className={a?.phase === "reflective" ? "text-gray-300" : "text-gray-500"}>Phase 4: Reflective — meta-cognition + curiosity</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Self Model</h3>
          <div className="space-y-2 text-xs">
            <div className="bg-white/5 rounded-lg p-2">
              <div className="text-gray-400 mb-1">Summary</div>
              <div className="text-gray-200">{(data?.self_model?.self_summary ?? "—").slice(0, 120)}</div>
            </div>
            <div className="text-gray-400">Capabilities</div>
            <div className="grid grid-cols-2 gap-1.5">
              {Object.entries(data?.self_model?.capabilities ?? {}).map(([cap, val]) => (
                <div key={cap} className="flex items-center gap-2 bg-white/5 rounded p-1.5">
                  <span className="text-gray-500 capitalize">{cap.replace(/_/g, " ")}</span>
                  <span className={`ml-auto text-xs font-mono ${val > 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                    {(val * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
            <div className="text-gray-400 mt-1">Transformations: {data?.self_model?.transformation_count ?? 0}</div>
          </div>
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Curiosity & Motivation</h3>
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-[10px] text-gray-400 mb-1">Curiosity Score</div>
              <div className={`text-lg font-mono font-bold ${(data?.curiosity_engine?.curiosity_score ?? 0) > 0.5 ? "text-yellow-400" : "text-primary"}`}>
                {((data?.curiosity_engine?.curiosity_score ?? 0) * 100).toFixed(1)}%
              </div>
              <div className="mt-1 text-[10px] text-gray-500">Questions: {data?.curiosity_engine?.total_questions_generated ?? 0}</div>
              <div className="text-[10px] text-gray-500">Gaps: {data?.curiosity_engine?.active_gaps ?? 0}</div>
              {data?.curiosity_engine?.recent_questions && data.curiosity_engine.recent_questions.length > 0 && (
                <div className="mt-2">
                  <div className="text-[10px] text-gray-400 mb-1">Recent Questions</div>
                  {data.curiosity_engine.recent_questions.slice(-2).map((q, i) => (
                    <div key={i} className="text-[10px] text-gray-500 truncate">• {q.slice(0, 50)}</div>
                  ))}
                </div>
              )}
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-[10px] text-gray-400 mb-1">Dominant Drive</div>
              <div className={`text-lg font-mono font-bold ${
                data?.motivation?.dominant_drive === "knowledge_acquisition" ? "text-blue-400" :
                data?.motivation?.dominant_drive === "error_reduction" ? "text-red-400" :
                data?.motivation?.dominant_drive === "exploration" ? "text-yellow-400" :
                "text-green-400"
              }`}>
                {(data?.motivation?.dominant_drive ?? "—").replace(/_/g, " ")}
              </div>
              <div className="mt-2 space-y-1">
                {Object.entries(data?.motivation?.drives ?? {}).map(([drive, val]) => (
                  <div key={drive} className="flex items-center gap-1 text-[10px]">
                    <span className="text-gray-500">{drive.replace(/_/g, " ")}</span>
                    <span className="ml-auto text-gray-400 font-mono">{(val * 100).toFixed(0)}%</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">World Model</h3>
          <div className="grid grid-cols-2 gap-3">
            {[
              { label: "Entities", value: data?.world_model?.entity_count ?? 0, color: "text-primary" },
              { label: "Hypotheses", value: data?.world_model?.hypotheses_count ?? 0, color: "text-yellow-400" },
              { label: "Confirmed", value: data?.world_model?.confirmed_hypotheses ?? 0, color: "text-green-400" },
              { label: "Events", value: data?.world_model?.event_count ?? 0, color: "text-secondary" },
            ].map((m) => (
              <div key={m.label} className="bg-white/5 rounded-lg p-3">
                <div className="text-[10px] text-gray-500 mb-1">{m.label}</div>
                <div className={`text-base font-mono font-bold ${m.color}`}>{m.value}</div>
              </div>
            ))}
          </div>
          {data?.world_model?.recent_entities && data.world_model.recent_entities.length > 0 && (
            <div className="mt-3">
              <div className="text-[10px] text-gray-400 mb-1">Recent Entities</div>
              <div className="flex flex-wrap gap-1.5">
                {data.world_model.recent_entities.slice(-6).map((e, i) => (
                  <span key={i} className="px-2 py-0.5 rounded text-[10px] bg-white/5 text-gray-300 border border-white/10">
                    {e.name.slice(0, 20)}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Goals & Reflection</h3>
          <div className="grid grid-cols-2 gap-3 mb-3">
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-[10px] text-gray-400 mb-1">Active Goals</div>
              <div className="text-lg font-mono font-bold text-primary">{data?.goal_manager?.active_goals?.length ?? 0}</div>
              <div className="text-[10px] text-gray-500">Completed: {data?.goal_manager?.completed_count ?? 0}</div>
              {data?.goal_manager?.highest_priority && (
                <div className="mt-1 text-[10px] text-gray-400 truncate">
                  Top: {(data.goal_manager.highest_priority.description ?? "").slice(0, 40)}
                </div>
              )}
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <div className="text-[10px] text-gray-400 mb-1">Reflections</div>
              <div className="text-lg font-mono font-bold text-secondary">{data?.reflection?.total_reflections ?? 0}</div>
              <div className="text-[10px] text-gray-500">Insights: {data?.reflection?.insights?.length ?? 0}</div>
            </div>
          </div>
          {data?.reflection?.insights && data.reflection.insights.length > 0 && (
            <div>
              <div className="text-[10px] text-gray-400 mb-1">Recent Insights</div>
              {data.reflection.insights.slice(-3).map((insight, i) => (
                <div key={i} className="text-[10px] text-gray-500 truncate">• {insight.slice(0, 80)}</div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Knowledge Validation</h3>
          <div className="grid grid-cols-2 gap-3">
            {[
              { label: "Nodes", value: data?.knowledge_validation?.total_nodes ?? 0, color: "text-primary" },
              { label: "Contradictions", value: data?.knowledge_validation?.contradictions_total ?? 0, color: "text-red-400" },
              { label: "Unresolved", value: data?.knowledge_validation?.contradictions_unresolved ?? 0, color: "text-yellow-400" },
            ].map((m) => (
              <div key={m.label} className="bg-white/5 rounded-lg p-3">
                <div className="text-[10px] text-gray-500 mb-1">{m.label}</div>
                <div className={`text-base font-mono font-bold ${m.color}`}>{m.value}</div>
              </div>
            ))}
          </div>
          {data?.knowledge_validation?.status_distribution && (
            <div className="mt-3">
              <div className="text-[10px] text-gray-400 mb-1">Status Distribution</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(data.knowledge_validation.status_distribution).map(([status, count]) => (
                  <span key={status} className="px-2 py-0.5 rounded text-[10px] bg-white/5 text-gray-300 border border-white/10">
                    {status}: {count}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Cognitive Maturity</h3>
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-white/5 rounded-lg p-3 col-span-2">
              <div className="text-[10px] text-gray-400 mb-1">Maturity Score</div>
              <div className={`text-lg font-mono font-bold ${(data?.maturity_engine?.maturity_score ?? 0) > 0.5 ? "text-green-400" : "text-primary"}`}>
                {((data?.maturity_engine?.maturity_score ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
            {Object.entries(data?.maturity_engine?.factors ?? {}).map(([factor, val]) => (
              <div key={factor} className="bg-white/5 rounded p-2">
                <div className="text-[9px] text-gray-500 capitalize">{factor.replace(/_/g, " ")}</div>
                <div className="text-xs font-mono text-gray-300">{(val * 100).toFixed(0)}%</div>
              </div>
            ))}
          </div>
          {data?.maturity_engine?.can_transition && (
            <div className="mt-2 text-[10px] text-gray-500">
              Can transition: {Object.entries(data.maturity_engine.can_transition)
                .filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Time & Experience</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-gray-500">Tracked Items</span>
              <span className="text-gray-300 font-mono">{data?.time_engine?.total_tracked ?? 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Active</span>
              <span className="text-gray-300 font-mono">{data?.time_engine?.active_count ?? 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Avg Frequency</span>
              <span className="text-gray-300 font-mono">{((data?.time_engine?.average_frequency ?? 0) * 100).toFixed(1)}%</span>
            </div>
            <div className="border-t border-white/5 my-2" />
            <div className="flex justify-between">
              <span className="text-gray-500">Experiences</span>
              <span className="text-gray-300 font-mono">{data?.experience_engine?.total_experiences ?? 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Avg Evaluation</span>
              <span className="text-gray-300 font-mono">{((data?.experience_engine?.average_evaluation ?? 0) * 100).toFixed(1)}%</span>
            </div>
          </div>
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Stability & Coherence</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-gray-500">Stability</span>
              <span className={`font-mono ${(data?.stability_engine?.stability ?? 1) > 0.7 ? "text-green-400" : "text-yellow-400"}`}>
                {((data?.stability_engine?.stability ?? 1) * 100).toFixed(1)}%
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Recent Changes</span>
              <span className="text-gray-300 font-mono">{data?.stability_engine?.recent_changes ?? 0}</span>
            </div>
            <div className="border-t border-white/5 my-2" />
            <div className="flex justify-between">
              <span className="text-gray-500">Coherence</span>
              <span className={`font-mono ${(data?.coherence_engine?.coherence ?? 1) > 0.7 ? "text-green-400" : "text-yellow-400"}`}>
                {((data?.coherence_engine?.coherence ?? 1) * 100).toFixed(1)}%
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Unresolved Contradictions</span>
              <span className="text-gray-300 font-mono">{data?.coherence_engine?.contradictions_unresolved ?? 0}</span>
            </div>
          </div>
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Truth</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-gray-500">Statements</span>
              <span className="text-gray-300 font-mono">{data?.truth_engine?.total_statements ?? 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">Avg Probability</span>
              <span className="text-gray-300 font-mono">{((data?.truth_engine?.average_probability ?? 0) * 100).toFixed(1)}%</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
