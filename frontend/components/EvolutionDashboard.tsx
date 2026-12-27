import { useState, useEffect, useRef } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend, Area, AreaChart,
} from "recharts";
import NetworkGraph from "./NetworkGraph";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

interface SystemState {
  alive: boolean;
  total_questions: number;
  total_answers: number;
  average_confidence: number;
  average_doubt: number;
  change_rate: number;
  neuron_count: number;
  connection_count: number;
  identity_stability: number;
  uptime_seconds: number;
}

interface HistoryPoint {
  timestamp: number;
  neuron_count: number;
  connection_count: number;
  avg_confidence: number;
  avg_weight: number;
  avg_connections_per_neuron: number;
  reason: string;
}

interface AutonomyData {
  phase: string;
  autonomy_level: number;
  maturity: number;
  reliability: number;
  allowed_modules: string[];
}

interface ProgressionData {
  current: {
    knowledge_growth: number;
    problem_solving: number;
    adaptation_rate: number;
    efficiency: number;
    strategy_creation: number;
    composite: number;
  };
  growth_rate: number;
}

interface ExplorationData {
  exploration_level: number;
  discovered_topics_count: number;
}

interface EvolutionData {
  meta_network: Record<string, unknown>;
  budget: Record<string, unknown>;
  identity: Record<string, unknown>;
  learning: Record<string, unknown>;
  system_state: SystemState & { autonomy_phase?: string; autonomy_level?: number; exploration_level?: number };
  error_evaluator: Record<string, unknown>;
  cognitive: Record<string, unknown>;
  evolution_history: HistoryPoint[];
  autonomy?: AutonomyData;
  progression?: ProgressionData;
  exploration?: ExplorationData;
}

const epoch = Date.now() / 1000;

interface SelfTrainResult {
  question: string;
  answer: string;
  confidence: number;
  doubt: number;
  verdict: string;
  neuron_count: number;
  connection_count: number;
  avg_confidence: number;
  identity_stability: number;
}

const CustomTooltip = ({ active, payload, label }: { active?: boolean; payload?: Array<Record<string, unknown>>; label?: number }) => {
  if (!active || !payload || !payload.length) return null;
  const p = payload;
  return (
    <div className="glass rounded-lg p-3 text-xs space-y-1">
      <div className="text-gray-400">t + {((label as number) - epoch).toFixed(0)}s</div>
      {p.map((entry: Record<string, unknown>, i: number) => (
        <div key={i} style={{ color: entry.color as string }}>
          {entry.name as string}: {(entry.value as number).toFixed(1)}
        </div>
      ))}
    </div>
  );
};

const CHART_COLORS = {
  neurons: "#00d4aa",
  connections: "#7c3aed",
  confidence: "#f59e0b",
  connectionsPerNeuron: "#ef4444",
};

export default function EvolutionDashboard() {
  const [data, setData] = useState<EvolutionData | null>(null);
  const [chartMetric, setChartMetric] = useState<string>("neurons");
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      const res = await api("/api/v1/evolution");
      const d = await res.json();
      setData(d);
    } catch {
      console.error("Failed to fetch evolution data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = visibleInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, []);

  const [selfTrainActive, setSelfTrainActive] = useState(false);
  const [selfTrainResults, setSelfTrainResults] = useState<SelfTrainResult[]>([]);
  const [currentResult, setCurrentResult] = useState<SelfTrainResult | null>(null);
  const selfTrainRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const startSelfTrain = () => {
    setSelfTrainActive(true);
    selfTrainRef.current = setInterval(async () => {
      try {
        const res = await api("/api/v1/evolution/self-train", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ iterations: 1 }),
        });
        const data: SelfTrainResult[] = await res.json();
        if (data.length > 0) {
          setCurrentResult(data[0]);
          setSelfTrainResults(prev => [...prev.slice(-19), data[0]]);
        }
        fetchData();
      } catch {
        console.error("Self-train failed");
      }
    }, 3000);
  };

  const stopSelfTrain = () => {
    if (selfTrainRef.current) {
      clearInterval(selfTrainRef.current);
      selfTrainRef.current = null;
    }
    setSelfTrainActive(false);
  };

  useEffect(() => {
    return () => {
      if (selfTrainRef.current) clearInterval(selfTrainRef.current);
    };
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <div className="text-primary animate-pulse">Loading system state...</div>
      </div>
    );
  }

  if (!data || !data.system_state) {
    return <div className="text-red-400">Failed to load evolution data. Ensure the backend is running.</div>;
  }

  const s = data.system_state;
  const history = data.evolution_history || [];

  const chartData = history.map((h) => ({
    t: h.timestamp,
    neurons: h.neuron_count,
    connections: h.connection_count,
    confidence: +(h.avg_confidence * 100).toFixed(1),
    connPerNeuron: +h.avg_connections_per_neuron.toFixed(2),
  }));

  const MetricCard = ({
    label,
    value,
    color = "text-primary",
  }: {
    label: string;
    value: string | number;
    color?: string;
  }) => (
    <div className="glass rounded-xl p-4">
      <div className="text-xs text-gray-400 mb-1">{label}</div>
      <div className={`text-lg font-mono font-bold ${color}`}>{value}</div>
    </div>
  );

  type ChartKeys = "t" | "neurons" | "connections" | "confidence" | "connPerNeuron";
  const chartLines: Record<string, { key: ChartKeys; color: string }[]> = {
    neurons: [
      { key: "neurons", color: CHART_COLORS.neurons },
      { key: "connections", color: CHART_COLORS.connections },
    ],
    confidence: [
      { key: "confidence", color: CHART_COLORS.confidence },
    ],
    connPerNeuron: [
      { key: "connPerNeuron", color: CHART_COLORS.connectionsPerNeuron },
    ],
  };

  const activeLines = chartLines[chartMetric] || chartLines.neurons;

  return (
    <div className="p-4 sm:p-6 space-y-6 overflow-y-auto h-full scrollbar-thin">
      <h2 className="text-lg font-semibold tracking-tight text-white">System Evolution</h2>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <MetricCard label="Neurons" value={s.neuron_count} />
        <MetricCard label="Connections" value={s.connection_count} />
        <MetricCard
          label="Confidence"
          value={`${(s.average_confidence * 100).toFixed(1)}%`}
        />
        <MetricCard
          label="Exploratory Ability"
          value={`${((1 - s.average_doubt) * 100).toFixed(1)}%`}
          color="text-purple-400"
        />
        <MetricCard
          label="Change Rate"
          value={(s.change_rate * 100).toFixed(1) + "%"}
          color="text-secondary"
        />
        <MetricCard
          label="Identity Stability"
          value={`${(s.identity_stability * 100).toFixed(1)}%`}
        />
        <MetricCard label="Questions" value={s.total_questions} />
        <MetricCard
          label="Uptime"
          value={`${Math.floor(s.uptime_seconds / 60)}m ${Math.floor(s.uptime_seconds % 60)}s`}
        />
        <MetricCard
          label="Autonomy Phase"
          value={s.autonomy_phase === "evolutionary" ? "Evolutive" : s.autonomy_phase === "assisted" ? "Assisted" : "Formation"}
          color={s.autonomy_phase === "evolutionary" ? "text-green-400" : s.autonomy_phase === "assisted" ? "text-yellow-400" : "text-blue-400"}
        />
        <MetricCard
          label="Autonomy Level"
          value={`${((data?.system_state?.autonomy_level ?? 0) * 100)}%`}
          color="text-secondary"
        />
      </div>

      {data?.progression && (
        <div className="glass rounded-xl p-4">
          <h3 className="text-sm font-semibold mb-3">Progression Vector</h3>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[
              { label: "Knowledge", key: "knowledge_growth" as const, color: "text-primary" },
              { label: "Problem Solving", key: "problem_solving" as const, color: "text-secondary" },
              { label: "Adaptation", key: "adaptation_rate" as const, color: "text-yellow-400" },
              { label: "Efficiency", key: "efficiency" as const, color: "text-green-400" },
              { label: "Creativity", key: "strategy_creation" as const, color: "text-purple-400" },
            ].map((metric) => {
              const val = (data.progression!.current as Record<string, number>)[metric.key] ?? 0;
              return (
                <div key={metric.key} className="bg-white/5 rounded-lg p-3">
                  <div className="text-2xs text-gray-500 mb-1">{metric.label}</div>
                  <div className={`text-base font-mono font-bold ${metric.color}`}>
                    {(val * 100).toFixed(1)}%
                  </div>
                  <div className="mt-2 h-1.5 bg-white/5 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${metric.color.replace("text-", "bg-")}`}
                      style={{ width: `${Math.min(100, val * 100)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-2 text-xs text-gray-500">
            Composite: <span className="text-primary font-mono">{(data.progression.current.composite * 100).toFixed(1)}%</span>
            {" | "}Exploration: <span className="text-yellow-400 font-mono">{((s.exploration_level ?? 0) * 100)}%</span>
          </div>
        </div>
      )}

      <div className="glass rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold">Neural Network Graph</h3>
          <span className="text-2xs text-gray-500">Live · Force-directed layout</span>
        </div>
        <NetworkGraph />
      </div>

      <div className="glass rounded-xl p-4">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold">Neural Evolution Over Time</h3>
          <div className="flex gap-1">
            {[
              { key: "neurons", label: "Neurons / Connections" },
              { key: "confidence", label: "Confidence" },
              { key: "connPerNeuron", label: "Avg Connections/Neuron" },
            ].map((m) => (
              <button
                key={m.key}
                onClick={() => setChartMetric(m.key)}
                className={`px-2.5 py-1 rounded text-2xs font-medium transition-colors ${
                  chartMetric === m.key
                    ? "bg-primary/20 text-primary border border-primary/30"
                    : "text-gray-500 border border-transparent hover:border-white/10"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        {chartData.length > 1 ? (
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
              <XAxis
                dataKey="t"
                tickFormatter={(v) => `${Math.floor((v - epoch) / 60)}m`}
                stroke="rgba(255,255,255,0.2)"
                tick={{ fontSize: 10 }}
              />
              <YAxis stroke="rgba(255,255,255,0.2)" tick={{ fontSize: 10 }} />
              <Tooltip content={<CustomTooltip />} />
              <Legend
                wrapperStyle={{ fontSize: 10 }}
                formatter={(value: string) => (
                  <span className="text-gray-400 capitalize">{value.replace(/([A-Z])/g, " $1")}</span>
                )}
              />
              {activeLines.map((line) => (
                <Line
                  key={line.key}
                  type="monotone"
                  dataKey={line.key}
                  stroke={line.color}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex items-center justify-center h-[280px] text-xs text-gray-500">
            Not enough data yet. Ask questions to see neural evolution.
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass rounded-xl p-4">
          <h3 className="text-sm font-semibold mb-3">Confidence & Exploratory Ability Trend</h3>
          {chartData.length > 1 ? (
            <ResponsiveContainer width="100%" height={180}>
              <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                <XAxis
                  dataKey="t"
                  tickFormatter={(v) => `${Math.floor((v - epoch) / 60)}m`}
                  stroke="rgba(255,255,255,0.2)"
                  tick={{ fontSize: 10 }}
                />
                <YAxis domain={[0, 100]} stroke="rgba(255,255,255,0.2)" tick={{ fontSize: 10 }} />
                <Tooltip content={<CustomTooltip />} />
                <Area
                  type="monotone"
                  dataKey="confidence"
                  stroke={CHART_COLORS.confidence}
                  fill={CHART_COLORS.confidence}
                  fillOpacity={0.1}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center h-[180px] text-xs text-gray-500">
              Waiting for data...
            </div>
          )}
        </div>

        <div className="glass rounded-xl p-4">
          <h3 className="text-sm font-semibold mb-3">Recent Learning Events</h3>
          {data.learning && Array.isArray((data.learning as Record<string, unknown>).recent_events) ? (
            <div className="space-y-2 max-h-48 overflow-y-auto scrollbar-thin">
              {((data.learning as Record<string, unknown>).recent_events as Array<Record<string, unknown>>)
                .slice()
                .reverse()
                .slice(0, 20)
                .map((event: Record<string, unknown>, i: number) => (
                  <div key={i} className="flex items-start gap-2 text-xs">
                    <span className={`shrink-0 px-1.5 py-0.5 rounded ${
                      event.type === "structural_change"
                        ? "bg-red-400/20 text-red-400"
                        : event.type === "knowledge_acquisition"
                        ? "bg-green-400/20 text-green-400"
                        : "bg-blue-400/20 text-blue-400"
                    }`}>
                      {event.type as string}
                    </span>
                    <span className="text-gray-300 flex-1 truncate">{event.description as string}</span>
                    <span className="text-gray-500 shrink-0">{(event.impact as number).toFixed(2)}</span>
                  </div>
                ))}
            </div>
          ) : (
            <div className="text-xs text-gray-500">No learning events yet</div>
          )}
        </div>
      </div>

      <div className="glass rounded-xl p-4">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold flex items-center gap-2">
            Self-Training Mode
            <span className={`text-2xs px-2 py-0.5 rounded-full ${
              selfTrainActive ? "bg-green-500/20 text-green-400" : "bg-gray-500/20 text-gray-400"
            }`}>
              {selfTrainActive ? "ACTIVE" : "OFF"}
            </span>
          </h3>
          <button
            onClick={selfTrainActive ? stopSelfTrain : startSelfTrain}
            className={`px-3 py-1.5 rounded text-xs font-medium transition-all ${
              selfTrainActive
                ? "bg-red-500/20 text-red-400 border border-red-500/30 hover:bg-red-500/30"
                : "bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30"
            }`}
          >
            {selfTrainActive ? "Stop Training" : "Start Training"}
          </button>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 space-y-3">
            {currentResult ? (
              <>
                <div className="bg-white/5 rounded-lg p-3">
                  <div className="text-2xs text-gray-500 mb-1 uppercase tracking-wide">Input Question</div>
                  <div className="text-sm text-gray-200">{currentResult.question}</div>
                </div>
                <div className="bg-white/5 rounded-lg p-3">
                  <div className="text-2xs text-gray-500 mb-1 uppercase tracking-wide">Output Answer</div>
                  <div className="text-sm text-gray-300 leading-relaxed">{currentResult.answer}</div>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-500">
                  <span className={`px-1.5 py-0.5 rounded ${
                    currentResult.verdict === "certain" ? "bg-green-400/20 text-green-400" :
                    currentResult.verdict === "probable" ? "bg-blue-400/20 text-blue-400" :
                    currentResult.verdict === "doubtful" ? "bg-yellow-400/20 text-yellow-400" :
                    "bg-red-400/20 text-red-400"
                  }`}>
                    {currentResult.verdict}
                  </span>
                  <span>confidence: {(currentResult.confidence * 100).toFixed(1)}%</span>
                  <span>explore: {((1 - currentResult.doubt) * 100).toFixed(1)}%</span>
                </div>
              </>
            ) : (
              <div className="flex items-center justify-center h-24 text-xs text-gray-500">
                {selfTrainActive ? "Waiting for first iteration..." : "Press Start to begin autonomous training"}
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="text-2xs text-gray-500 uppercase tracking-wide mb-2">Dynamic Parameters</div>
            <div className="grid grid-cols-2 gap-2">
              <div className="bg-white/5 rounded-lg p-2.5">
                <div className="text-2xs text-gray-500">Neurons</div>
                <div className="text-sm font-mono font-bold text-primary">
                  {currentResult?.neuron_count ?? s.neuron_count}
                </div>
              </div>
              <div className="bg-white/5 rounded-lg p-2.5">
                <div className="text-2xs text-gray-500">Connections</div>
                <div className="text-sm font-mono font-bold text-secondary">
                  {currentResult?.connection_count ?? s.connection_count}
                </div>
              </div>
              <div className="bg-white/5 rounded-lg p-2.5">
                <div className="text-2xs text-gray-500">Avg Confidence</div>
                <div className="text-sm font-mono font-bold text-yellow-400">
                  {((currentResult?.avg_confidence ?? s.average_confidence) * 100).toFixed(1)}%
                </div>
              </div>
              <div className="bg-white/5 rounded-lg p-2.5">
                <div className="text-2xs text-gray-500">Stability</div>
                <div className="text-sm font-mono font-bold text-blue-400">
                  {((currentResult?.identity_stability ?? s.identity_stability) * 100).toFixed(1)}%
                </div>
              </div>
            </div>

            {selfTrainResults.length > 1 && (
              <div className="mt-3">
                <div className="text-2xs text-gray-500 uppercase tracking-wide mb-1">Confidence Trend</div>
                <ResponsiveContainer width="100%" height={80}>
                  <AreaChart data={selfTrainResults.map((r, i) => ({ i, c: +(r.confidence * 100).toFixed(1) }))}>
                    <Area type="monotone" dataKey="c" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.1} strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
