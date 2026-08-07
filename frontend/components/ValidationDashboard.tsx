import { useState, useEffect, useCallback } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend, BarChart, Bar,
} from "recharts";
import { api } from "../lib/api";

interface ValidationState {
  active: boolean;
  current_session: string | null;
  snapshots_count: number;
  reports_count: number;
  last_snapshot_time: number;
}

interface DeltaEntry {
  previous: number;
  current: number;
  delta: number;
  delta_pct: number;
  improved: boolean;
  regression: boolean;
}

interface RegressionData {
  has_regression: boolean;
  lost_concepts: string[];
  lost_memory_items: string[];
  reasoning_decline: number | null;
  autonomy_decline: number | null;
  identity_instability: number | null;
  language_inconsistencies: string[];
  details: string;
}

interface Report {
  snapshot_id_t0: string;
  snapshot_id_t1: string;
  timestamp: number;
  cognitive_health_score: number;
  evolution_index: number;
  neural: Record<string, DeltaEntry>;
  memory: Record<string, DeltaEntry>;
  concepts: Record<string, DeltaEntry>;
  language: Record<string, DeltaEntry>;
  reasoning: Record<string, DeltaEntry>;
  identity: Record<string, DeltaEntry>;
  autonomy: Record<string, DeltaEntry>;
  curiosity: Record<string, DeltaEntry>;
  simulation?: Record<string, DeltaEntry>;
  reflection?: Record<string, DeltaEntry>;
  reality_alignment: Record<string, DeltaEntry>;
  regressions: RegressionData;
  strengths: string[];
  suggestions: string[];
  most_active_modules: string[];
  least_active_modules: string[];
  observed_interactions: string[];
}

const CustomTooltip = ({ active, payload, label }: { active?: boolean; payload?: Array<Record<string, unknown>>; label?: number }) => {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50 text-xs space-y-1">
      <div className="text-gray-400">{label}</div>
      {payload.map((entry: Record<string, unknown>, i: number) => (
        <div key={i} style={{ color: entry.color as string }}>
          {entry.name as string}: {(entry.value as number).toFixed(3)}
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

function MetricRow({ label, value, improved, regression }: { label: string; value: number; improved?: boolean; regression?: boolean }) {
  const color = regression ? "text-red-400" : improved ? "text-green-400" : "text-gray-300";
  return (
    <div className="flex justify-between items-center py-1 text-xs border-b border-white/5 last:border-0">
      <span className="text-gray-400">{label}</span>
      <span className={`font-mono ${color} ${regression || improved ? "font-bold" : ""}`}>
        {value >= 0 ? "+" : ""}{value.toFixed(3)}{regression ? " ↓" : improved ? " ↑" : ""}
      </span>
    </div>
  );
}

function DeltaCard({ title, data }: { title: string; data: Record<string, DeltaEntry> }) {
  const entries = Object.entries(data);
  if (entries.length === 0) return null;
  const avgDelta = entries.reduce((s, [, v]) => s + v.delta, 0) / entries.length;
  const hasRegression = entries.some(([, v]) => v.regression);
  const allImproved = entries.every(([, v]) => v.improved);

  return (
    <div className={`rounded-lg p-3 border ${hasRegression ? "border-red-500/30 bg-red-500/5" : allImproved ? "border-green-500/30 bg-green-500/5" : "border-gray-700/50 bg-gray-800/40"}`}>
      <div className="flex justify-between items-center mb-2">
        <span className="text-xs font-semibold text-gray-300">{title}</span>
        <span className={`text-xs font-mono ${avgDelta >= 0 ? "text-green-400" : "text-red-400"}`}>
          Δ {avgDelta >= 0 ? "+" : ""}{avgDelta.toFixed(3)}
        </span>
      </div>
      {entries.map(([key, val]) => (
        <MetricRow key={key} label={key} value={val.delta} improved={val.improved} regression={val.regression} />
      ))}
    </div>
  );
}

export default function ValidationDashboard() {
  const [state, setState] = useState<ValidationState | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [allReports, setAllReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(false);
  const [label, setLabel] = useState("");
  const [tab, setTab] = useState<"overview" | "report" | "history">("overview");

  const fetchState = useCallback(async () => {
    try {
      const res = await api("/api/v1/validation/state");
      if (res.ok) setState(await res.json());
    } catch {}
  }, []);

  const fetchReport = useCallback(async () => {
    try {
      const res = await api("/api/v1/validation/report");
      if (res.ok) {
        const data = await res.json();
        if (data.status === "ok") setReport(data.report);
      }
    } catch {}
  }, []);

  const fetchHistory = useCallback(async () => {
    try {
      const res = await api("/api/v1/validation/history");
      if (res.ok) {
        const data = await res.json();
        setAllReports(data.reports || []);
      }
    } catch {}
  }, []);

  useEffect(() => { fetchState(); fetchReport(); fetchHistory(); }, []);

  const startSession = async () => {
    setLoading(true);
    try {
      const res = await api("/api/v1/validation/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label }),
      });
      if (res.ok) {
        await fetchState();
        setLabel("");
      }
    } finally {
      setLoading(false);
    }
  };

  const stopSession = async () => {
    setLoading(true);
    try {
      const res = await api("/api/v1/validation/stop", { method: "POST" });
      if (res.ok) {
        await fetchState();
        await fetchReport();
        await fetchHistory();
      }
    } finally {
      setLoading(false);
    }
  };

  const chartData = allReports.map((r, i) => ({
    session: `S${i + 1}`,
    health: r.cognitive_health_score,
    evolution: r.evolution_index,
  }));

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center text-sm font-bold">V</div>
          <div>
            <h1 className="text-xl font-bold">Validation</h1>
            <p className="text-xs text-gray-400">Validation Pipeline — Candidates — Approvals</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 items-center mt-3">
          {!state?.active ? (
            <div className="flex gap-2 items-center">
              <input
                type="text"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder="Session label..."
                className="bg-gray-800 border border-gray-700/50 rounded px-2 py-1.5 text-xs text-white w-40 outline-none focus:border-amber-500/50"
              />
              <button
                onClick={startSession}
                disabled={loading}
                className="px-3 py-1.5 rounded text-xs font-semibold bg-green-600 hover:bg-green-500 disabled:opacity-40 text-white transition-all"
              >
                {loading ? "Starting..." : "Start Session"}
              </button>
            </div>
          ) : (
            <button
              onClick={stopSession}
              disabled={loading}
              className="px-3 py-1.5 rounded text-xs font-semibold bg-red-600 hover:bg-red-500 disabled:opacity-40 text-white transition-all"
            >
              {loading ? "Stopping..." : "Stop Session"}
            </button>
          )}
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">
          {state?.active
            ? "Session active — snapshot T0 captured"
            : "Idle — start a validation session"}
          {state && ` · ${state.reports_count} report(s) completed`}
        </span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={() => { fetchState(); fetchReport(); fetchHistory(); }} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {(["overview", "report", "history"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              tab === t ? "bg-amber-600 text-white" : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
            }`}
          >
            {t === "overview" ? "Overview" : t === "report" ? "Latest Report" : "History"}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="grid grid-cols-3 gap-4">
          <SectionCard title="Cognitive Health">
            {report ? (
              <div className="text-center">
                <div className={`text-3xl font-bold font-mono ${report.cognitive_health_score >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                  {(report.cognitive_health_score * 100).toFixed(1)}%
                </div>
                <div className="text-[10px] text-gray-500 mt-1">Composite cognitive health score</div>
              </div>
            ) : (
              <div className="text-xs text-gray-500">No data yet. Run a validation session.</div>
            )}
          </SectionCard>

          <SectionCard title="Evolution Index">
            {report ? (
              <div className="text-center">
                <div className={`text-3xl font-bold font-mono ${report.evolution_index >= 0 ? "text-green-400" : "text-red-400"}`}>
                  {(report.evolution_index * 100).toFixed(1)}%
                </div>
                <div className="text-[10px] text-gray-500 mt-1">Positive = evolving, Negative = regressing</div>
              </div>
            ) : (
              <div className="text-xs text-gray-500">No data yet. Run a validation session.</div>
            )}
          </SectionCard>

          <SectionCard title="Regressions">
            {report ? (
              <div>
                <div className={`text-center mb-2 ${report.regressions.has_regression ? "text-red-400" : "text-green-400"}`}>
                  <span className="text-lg font-bold">{report.regressions.has_regression ? "DETECTED" : "NONE"}</span>
                </div>
                {report.regressions.has_regression && (
                  <div className="text-[10px] text-gray-400 space-y-0.5">
                    {report.regressions.lost_concepts.map((c, i) => <div key={i}>• {c}</div>)}
                    {report.regressions.lost_memory_items.map((m, i) => <div key={i}>• {m}</div>)}
                    {report.regressions.reasoning_decline && <div>• Reasoning: -{report.regressions.reasoning_decline.toFixed(1)} ops</div>}
                    {report.regressions.autonomy_decline && <div>• Autonomy: -{(report.regressions.autonomy_decline * 100).toFixed(1)}%</div>}
                    {report.regressions.identity_instability && <div>• Identity drift: {report.regressions.identity_instability.toFixed(3)}</div>}
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs text-gray-500">No data yet.</div>
            )}
          </SectionCard>

          {report && (
            <>
              <SectionCard title="Strengths" className="col-span-1">
                <ul className="space-y-1">
                  {report.strengths.slice(0, 6).map((s, i) => (
                    <li key={i} className="text-[10px] text-green-400">+ {s}</li>
                  ))}
                  {report.strengths.length === 0 && <li className="text-[10px] text-gray-500">No significant improvements</li>}
                </ul>
              </SectionCard>

              <SectionCard title="Suggestions" className="col-span-1">
                <ul className="space-y-1">
                  {report.suggestions.slice(0, 6).map((s, i) => (
                    <li key={i} className="text-[10px] text-yellow-400">→ {s}</li>
                  ))}
                  {report.suggestions.length === 0 && <li className="text-[10px] text-gray-500">System appears stable</li>}
                </ul>
              </SectionCard>

              <SectionCard title="Module Activity" className="col-span-1">
                <div className="text-[10px] space-y-1">
                  <div className="text-gray-400 mb-1">Most active:</div>
                  {report.most_active_modules.map((m, i) => (
                    <div key={i} className="text-green-400">{i + 1}. {m}</div>
                  ))}
                  <div className="text-gray-400 mb-1 mt-2">Least active:</div>
                  {report.least_active_modules.map((m, i) => (
                    <div key={i} className="text-yellow-500">{i + 1}. {m}</div>
                  ))}
                </div>
              </SectionCard>
            </>
          )}

          {chartData.length > 0 && (
            <SectionCard title="Evolution Timeline" className="col-span-3">
              <ResponsiveContainer width="100%" height={200}>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                  <XAxis dataKey="session" tick={{ fontSize: 10, fill: "#6b7280" }} />
                  <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: "#6b7280" }} />
                  <Tooltip content={<CustomTooltip />} />
                  <Legend wrapperStyle={{ fontSize: "10px" }} />
                  <Line type="monotone" dataKey="health" stroke="#22c55e" name="Cognitive Health" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="evolution" stroke="#3b82f6" name="Evolution Index" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </SectionCard>
          )}

          {report && (
            <SectionCard title="Delta Analysis" className="col-span-3">
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
                <DeltaCard title="Neural Network" data={report.neural} />
                <DeltaCard title="Memory" data={report.memory} />
                <DeltaCard title="Concepts" data={report.concepts} />
                <DeltaCard title="Language" data={report.language} />
                <DeltaCard title="Reasoning" data={report.reasoning} />
                <DeltaCard title="Identity" data={report.identity} />
                <DeltaCard title="Autonomy" data={report.autonomy} />
                <DeltaCard title="Curiosity" data={report.curiosity} />
                <DeltaCard title="Reality Alignment" data={report.reality_alignment} />
              </div>
            </SectionCard>
          )}

          {report && report.observed_interactions.length > 0 && (
            <SectionCard title="Observed Interactions" className="col-span-3">
              <div className="flex flex-wrap gap-2">
                {report.observed_interactions.map((interaction, i) => (
                  <span key={i} className="text-[10px] bg-gray-800/60 text-gray-300 px-2 py-1 rounded-full border border-gray-700/50">
                    {interaction}
                  </span>
                ))}
              </div>
            </SectionCard>
          )}
        </div>
      )}

      {tab === "report" && report && (
        <div className="space-y-4">
          <SectionCard title="Report Summary">
            <div className="grid grid-cols-2 gap-4 text-xs">
              <div>
                <span className="text-gray-500">T0 Snapshot:</span>
                <span className="text-gray-300 ml-2 font-mono">{report.snapshot_id_t0}</span>
              </div>
              <div>
                <span className="text-gray-500">T1 Snapshot:</span>
                <span className="text-gray-300 ml-2 font-mono">{report.snapshot_id_t1}</span>
              </div>
              <div>
                <span className="text-gray-500">Timestamp:</span>
                <span className="text-gray-300 ml-2">{new Date(report.timestamp * 1000).toLocaleString()}</span>
              </div>
              <div className="flex gap-4">
                <div>
                  <span className="text-gray-500">Health:</span>
                  <span className={`ml-2 font-mono ${report.cognitive_health_score >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                    {(report.cognitive_health_score * 100).toFixed(1)}%
                  </span>
                </div>
                <div>
                  <span className="text-gray-500">Evolution:</span>
                  <span className={`ml-2 font-mono ${report.evolution_index >= 0 ? "text-green-400" : "text-red-400"}`}>
                    {(report.evolution_index * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          </SectionCard>

          <SectionCard title="Full Delta Breakdown">
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
              <DeltaCard title="Neural Network" data={report.neural} />
              <DeltaCard title="Memory" data={report.memory} />
              <DeltaCard title="Concepts" data={report.concepts} />
              <DeltaCard title="Language" data={report.language} />
              <DeltaCard title="Reasoning" data={report.reasoning} />
              <DeltaCard title="Simulation" data={report.simulation || {}} />
              <DeltaCard title="Identity" data={report.identity} />
              <DeltaCard title="Curiosity" data={report.curiosity} />
              <DeltaCard title="Autonomy" data={report.autonomy} />
              <DeltaCard title="Reflection" data={report.reflection || {}} />
              <DeltaCard title="Reality Alignment" data={report.reality_alignment} />
            </div>
          </SectionCard>

          {report.regressions.has_regression && (
            <SectionCard title="⚠ Regressions Detected" className="border-red-500/30">
              <p className="text-xs text-red-400 mb-2">{report.regressions.details}</p>
              <div className="grid grid-cols-2 gap-2 text-[10px]">
                {report.regressions.lost_concepts.length > 0 && (
                  <div>
                    <span className="text-gray-500">Lost concepts:</span>
                    <ul className="list-disc list-inside text-red-400">{report.regressions.lost_concepts.map((c, i) => <li key={i}>{c}</li>)}</ul>
                  </div>
                )}
                {report.regressions.lost_memory_items.length > 0 && (
                  <div>
                    <span className="text-gray-500">Lost memory:</span>
                    <ul className="list-disc list-inside text-red-400">{report.regressions.lost_memory_items.map((m, i) => <li key={i}>{m}</li>)}</ul>
                  </div>
                )}
              </div>
            </SectionCard>
          )}
        </div>
      )}

      {tab === "history" && (
        <div className="space-y-4">
          {chartData.length > 0 && (
            <SectionCard title="Evolution Timeline">
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" />
                  <XAxis dataKey="session" tick={{ fontSize: 10, fill: "#6b7280" }} />
                  <YAxis domain={[-1, 1]} tick={{ fontSize: 10, fill: "#6b7280" }} />
                  <Tooltip content={<CustomTooltip />} />
                  <Legend wrapperStyle={{ fontSize: "10px" }} />
                  <Line type="monotone" dataKey="health" stroke="#22c55e" name="Cognitive Health" strokeWidth={2} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="evolution" stroke="#3b82f6" name="Evolution Index" strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </SectionCard>
          )}

          <SectionCard title="Report History">
            {allReports.length === 0 ? (
              <div className="text-xs text-gray-500">No reports yet.</div>
            ) : (
              <div className="space-y-2 max-h-[400px] overflow-y-auto">
                {allReports.slice().reverse().map((r, i) => (
                  <div key={i} className="flex items-center justify-between bg-gray-800/40 border border-gray-700/50 rounded-lg p-3 text-xs">
                    <div className="flex gap-4">
                      <span className="text-gray-400 font-mono">#{allReports.length - i}</span>
                      <span className="text-gray-300">{new Date(r.timestamp * 1000).toLocaleString()}</span>
                      <span className={`font-mono ${r.cognitive_health_score >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                        Health: {(r.cognitive_health_score * 100).toFixed(1)}%
                      </span>
                      <span className={`font-mono ${r.evolution_index >= 0 ? "text-green-400" : "text-red-400"}`}>
                        Evolution: {(r.evolution_index * 100).toFixed(1)}%
                      </span>
                    </div>
                    {r.regressions.has_regression && <span className="text-red-400 font-bold text-[10px]">REGRESSION</span>}
                  </div>
                ))}
              </div>
            )}
          </SectionCard>
        </div>
      )}
    </div>
  );
}
