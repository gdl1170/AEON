import { useState, useEffect, useCallback } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from "recharts";
import { api } from "../lib/api";

interface CognitiveState {
  autonomy_level: number;
  autonomy_phase: string;
  knowledge_growth: number;
  curiosity_score: number;
  identity_stability: number;
  total_concepts: number;
  total_neurons: number;
  total_connections: number;
  total_interactions: number;
  user_mode: string;
}

interface EvolutionState {
  total_questions: number;
  total_answers: number;
  average_confidence: number;
  average_doubt: number;
  identity_stability: number;
  autonomy_level: number;
  curiosity: number;
  knowledge_level: number;
  new_concepts_formed: number;
}

const CustomTooltip = ({ active, payload }: { active?: boolean; payload?: Array<Record<string, unknown>> }) => {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="glass rounded-lg p-3 text-xs space-y-1">
      {payload.map((entry: Record<string, unknown>, i: number) => (
        <div key={i} style={{ color: entry.color as string }}>
          {entry.name as string}: {(entry.value as number).toFixed(3)}
        </div>
      ))}
    </div>
  );
};

function MetricCard({ label, value, sub, color = "text-white" }: { label: string; value: string | number; sub?: string; color?: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
      <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">{label}</div>
      <div className={`text-2xl font-bold font-mono ${color}`}>{value}</div>
      {sub && <div className="text-[10px] text-gray-600 mt-0.5">{sub}</div>}
    </div>
  );
}

function ProgressBar({ label, value, color = "bg-blue-500" }: { label: string; value: number; color?: string }) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-gray-400">{label}</span>
        <span className="text-gray-500 font-mono">{(value * 100).toFixed(1)}%</span>
      </div>
      <div className="h-2 bg-white/5 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-700 ${color}`}
          style={{ width: `${Math.min(100, value * 100)}%` }} />
      </div>
    </div>
  );
}

export default function CognitiveStateDashboard() {
  const [state, setState] = useState<CognitiveState | null>(null);
  const [evolution, setEvolution] = useState<EvolutionState | null>(null);
  const [history, setHistory] = useState<Record<string, unknown>[]>([]);

  const fetchAll = useCallback(async () => {
    try {
      const [sRes, eRes] = await Promise.all([
        api("/api/v1/aeon/cognitive_state"),
        api("/api/v1/aeon/evolution"),
      ]);
      if (sRes.ok) setState(await sRes.json());
      if (eRes.ok) setEvolution(await eRes.json());
    } catch {}
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  useEffect(() => {
    if (state) {
      setHistory((prev) => {
        const next = [...prev, { ...state, timestamp: Date.now() }];
        return next.slice(-30);
      });
    }
  }, [state]);

  const chartData = history.map((h: Record<string, unknown>) => ({
    time: new Date(h.timestamp as number).toLocaleTimeString(),
    autonomy: ((h.autonomy_level as number) || 0) * 100,
    curiosity: ((h.curiosity_score as number) || 0) * 100,
    knowledge: ((h.knowledge_growth as number) || 0) * 100,
    identity: ((h.identity_stability as number) || 0) * 100,
  }));

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-sm font-bold">S</div>
          <div>
            <h1 className="text-xl font-bold">Cognitive State</h1>
            <p className="text-xs text-gray-400">State Monitoring — Activation</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{state ? 'Connected — sampling every 5s' : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-4 gap-4">
        <MetricCard label="Autonomy" value={state ? (state.autonomy_level * 100).toFixed(1) + "%" : "---"}
          sub={state?.autonomy_phase} color="text-green-400" />
        <MetricCard label="Curiosity" value={state ? (state.curiosity_score * 100).toFixed(1) + "%" : "---"}
          color="text-cyan-400" />
        <MetricCard label="Identity" value={state ? (state.identity_stability * 100).toFixed(1) + "%" : "---"}
          color="text-purple-400" />
        <MetricCard label="Knowledge" value={evolution ? (evolution.knowledge_level * 100).toFixed(1) + "%" : "---"}
          color="text-amber-400" />
      </div>

      <div className="grid grid-cols-3 gap-4">
        <MetricCard label="Neurons" value={state?.total_neurons ?? "---"} color="text-blue-400" />
        <MetricCard label="Connections" value={state?.total_connections ?? "---"} color="text-blue-400" />
        <MetricCard label="Concepts" value={state?.total_concepts ?? "---"} color="text-blue-400" />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Cognitive Metrics</h3>
          <div className="space-y-3">
            <ProgressBar label="Autonomy Level" value={state?.autonomy_level ?? 0} color="bg-green-500" />
            <ProgressBar label="Curiosity Score" value={state?.curiosity_score ?? 0} color="bg-cyan-500" />
            <ProgressBar label="Identity Stability" value={state?.identity_stability ?? 0} color="bg-purple-500" />
            <ProgressBar label="Knowledge Growth" value={evolution?.knowledge_level ?? 0} color="bg-amber-500" />
          </div>
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Interaction Stats</h3>
          <div className="space-y-3 text-xs">
            <div className="flex justify-between py-1 border-b border-white/5">
              <span className="text-gray-400">Interaction Mode</span>
              <span className="text-white font-mono">{state?.user_mode || "unknown"}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-white/5">
              <span className="text-gray-400">Total Interactions</span>
              <span className="text-white font-mono">{state?.total_interactions ?? 0}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-white/5">
              <span className="text-gray-400">Questions Asked</span>
              <span className="text-white font-mono">{evolution?.total_questions ?? 0}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-white/5">
              <span className="text-gray-400">Avg Confidence</span>
              <span className="text-white font-mono">{evolution ? (evolution.average_confidence * 100).toFixed(1) + "%" : "---"}</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-gray-400">Avg Doubt</span>
              <span className="text-white font-mono">{evolution ? (evolution.average_doubt * 100).toFixed(1) + "%" : "---"}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
        <h3 className="text-sm font-semibold text-gray-300 mb-3">Cognitive Evolution (last 30 samples)</h3>
        {chartData.length > 1 ? (
          <ResponsiveContainer width="100%" height={250}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
              <XAxis dataKey="time" tick={{ fontSize: 9, fill: "#6b7280" }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#6b7280" }} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: "10px", color: "#9ca3af" }} />
              <Line type="monotone" dataKey="autonomy" stroke="#22c55e" strokeWidth={2} dot={false} name="Autonomy" />
              <Line type="monotone" dataKey="curiosity" stroke="#06b6d4" strokeWidth={2} dot={false} name="Curiosity" />
              <Line type="monotone" dataKey="knowledge" stroke="#f59e0b" strokeWidth={2} dot={false} name="Knowledge" />
              <Line type="monotone" dataKey="identity" stroke="#a855f7" strokeWidth={2} dot={false} name="Identity" />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="text-xs text-gray-500">Collecting data...</div>
        )}
      </div>
    </div>
  );
}
