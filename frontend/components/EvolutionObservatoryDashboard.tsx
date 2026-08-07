import { useState, useEffect } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, BarChart, Bar, RadarChart, Radar,
  PolarGrid, PolarAngleAxis, PolarRadiusAxis, AreaChart, Area,
} from "recharts";
import { api } from "../lib/api";

interface CEIResponse {
  value: number;
  dimensions: Record<string, { raw: number; weighted: number; weight: number }>;
  trend: string;
  timestamp: number;
}

interface HealthItem {
  name: string;
  value: number;
  threshold: number;
  status: string;
  suggestion: string;
}

interface HeatMap {
  heatmap: Record<string, number>;
}

interface TimelineEvent {
  id: string;
  timestamp: number;
  component: string;
  event_type: string;
  impact_score: number;
  age: number;
  summary: string;
}

interface Trajectories {
  trajectories: Record<string, string>;
}

interface ObservatoryState {
  cei: CEIResponse;
  health: HealthItem[];
  suggestions: string[];
  trajectories: Record<string, string>;
  heat_map: Record<string, number>;
  events_summary: { total_events: number; event_types: Record<string, number>; components: Record<string, number> };
  snapshot_count?: number;
  timestamp?: number;
}

interface CEIHistoryPoint {
  value: number;
  timestamp: number;
}

interface MetricsResponse {
  total_events: number;
  event_types: Record<string, number>;
  components: Record<string, number>;
  timespan: { earliest: number; latest: number; duration: number };
  event_rate: number;
}

const CustomTooltip = ({ active, payload }: { active?: boolean; payload?: Array<Record<string, unknown>> }) => {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 text-xs space-y-1 border border-gray-700/50">
      {payload.map((entry, i) => (
        <div key={i} style={{ color: entry.color as string }}>
          {entry.name as string}: {(entry.value as number).toFixed(4)}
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

function HealthBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    ok: "bg-green-500/20 text-green-400 border-green-500/30",
    warning: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
    critical: "bg-red-500/20 text-red-400 border-red-500/30",
    low: "bg-blue-500/20 text-blue-400 border-blue-500/30",
    inactive: "bg-gray-500/20 text-gray-400 border-gray-500/30",
    nascent: "bg-purple-500/20 text-purple-400 border-purple-500/30",
    high: "bg-orange-500/20 text-orange-400 border-orange-500/30",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] font-medium border ${colors[status] || colors.low}`}>
      {status}
    </span>
  );
}

export default function EvolutionObservatoryDashboard() {
  const [state, setState] = useState<ObservatoryState | null>(null);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [ceiHistory, setCeiHistory] = useState<CEIHistoryPoint[]>([]);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      const [stateRes, eventsRes, historyRes, metricsRes] = await Promise.all([
        api("/api/v1/observatory/state"),
        api("/api/v1/observatory/timeline?limit=50"),
        api("/api/v1/observatory/cei/history?limit=30"),
        api("/api/v1/observatory/metrics"),
      ]);
      if (stateRes.ok) setState(await stateRes.json());
      if (eventsRes.ok) {
        const ed = await eventsRes.json();
        setEvents(ed.events || []);
      }
      if (historyRes.ok) {
        const hd = await historyRes.json();
        setCeiHistory(Array.isArray(hd) ? hd : hd.history || []);
      }
      if (metricsRes.ok) setMetrics(await metricsRes.json());
    } catch (e) {
      console.error("Observatory fetch error", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 4000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-900 text-white flex items-center justify-center p-4 md:p-6">
        <div className="text-xs text-gray-500 animate-pulse">Loading observatory data...</div>
      </div>
    );
  }

  const health = state?.health || [];
  const cei = state?.cei;
  const suggestions = state?.suggestions || [];
  const trajectories = state?.trajectories || {};
  const heatMap = state?.heat_map || {};
  const eventsSummary = state?.events_summary;

  const ceiDimensions = cei ? Object.entries(cei.dimensions).map(([k, v]) => ({
    name: k,
    value: v.raw,
    weighted: v.weighted,
    weight: v.weight,
  })) : [];

  const heatData = Object.entries(heatMap).map(([k, v]) => ({ name: k.slice(0, 12), value: v }));
  const healthData = health.map(h => ({ name: h.name.replace(/_/g, " "), value: h.value }));
  const trajData = Object.entries(trajectories).map(([k, v]) => ({ name: k.slice(0, 12), trend: v }));
  const eventTypes = eventsSummary?.event_types ? Object.entries(eventsSummary.event_types).slice(0, 10).map(([k, v]) => ({ name: k.replace(/_/g, " "), count: v })) : [];
  const componentEvents = eventsSummary?.components ? Object.entries(eventsSummary.components).sort(([, a], [, b]) => b - a).slice(0, 8).map(([k, v]) => ({ name: k.slice(0, 14), count: v })) : [];
  const ceiHistoryData = ceiHistory.map((p, i) => ({ index: i, value: p.value }));

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-4 overflow-y-auto" style={{ maxHeight: "calc(100vh - 120px)" }}>
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-fuchsia-500 to-purple-600 flex items-center justify-center text-sm font-bold">O</div>
          <div>
            <h1 className="text-xl font-bold">Evolution Observatory</h1>
            <p className="text-xs text-gray-400">Cognitive Evolution Index — Multi-Dimension Monitoring</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{state ? 'Connected' : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchData} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      {/* CEI & Health row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <SectionCard title="Cognitive Evolution Index (CEI)" className="lg:col-span-2">
          {cei ? (
            <div className="space-y-3">
              <div className="flex items-center gap-4">
                <div className="text-3xl font-bold text-white">{(cei.value * 100).toFixed(1)}%</div>
                <div className={`px-2 py-0.5 rounded text-xs font-medium ${
                  cei.trend === "growing" ? "bg-green-500/20 text-green-400" :
                  cei.trend === "declining" ? "bg-red-500/20 text-red-400" :
                  "bg-blue-500/20 text-blue-400"
                }`}>
                  {cei.trend}
                </div>
                {state?.timestamp && (
                  <span className="text-[9px] text-gray-600 font-mono ml-auto">
                    updated {Math.floor((Date.now() / 1000 - state.timestamp) / 60)}m ago
                  </span>
                )}
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                <div className="h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart data={ceiDimensions}>
                      <PolarGrid stroke="#ffffff20" />
                      <PolarAngleAxis dataKey="name" tick={{ fontSize: 10, fill: "#9ca3af" }} />
                      <PolarRadiusAxis angle={30} domain={[0, 1]} tick={{ fontSize: 9, fill: "#6b7280" }} />
                      <Radar dataKey="value" stroke="#818cf8" fill="#818cf8" fillOpacity={0.2} />
                      <Radar dataKey="weighted" stroke="#4ade80" fill="#4ade80" fillOpacity={0.1} />
                      <Tooltip content={<CustomTooltip />} />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
                <div className="h-44">
                  {ceiHistoryData.length > 1 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={ceiHistoryData}>
                        <defs>
                          <linearGradient id="ceiGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#818cf8" stopOpacity={0.3} />
                            <stop offset="100%" stopColor="#818cf8" stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke="#ffffff08" />
                        <XAxis dataKey="index" tick={false} />
                        <YAxis domain={[0, 1]} tick={{ fontSize: 9, fill: "#6b7280" }} />
                        <Tooltip content={<CustomTooltip />} />
                        <Area type="monotone" dataKey="value" stroke="#818cf8" fill="url(#ceiGrad)" strokeWidth={2} dot={false} />
                      </AreaChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex items-center justify-center h-full text-xs text-gray-600">Collecting history...</div>
                  )}
                </div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-gray-500">No CEI data available</div>
          )}
        </SectionCard>

        <SectionCard title="Cognitive Health">
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {health.map((h) => (
              <div key={h.name} className="flex items-center justify-between gap-2">
                <div className="flex-1 min-w-0">
                  <div className="text-[11px] text-gray-300 truncate">{h.name.replace(/_/g, " ")}</div>
                  <div className="w-full h-1.5 bg-gray-800 rounded-full mt-1">
                    <div
                      className={`h-full rounded-full transition-all ${
                        h.status === "ok" ? "bg-green-500" :
                        h.status === "warning" ? "bg-yellow-500" :
                        h.status === "critical" ? "bg-red-500" : "bg-blue-500"
                      }`}
                      style={{ width: `${Math.min(100, h.value * 100)}%` }}
                    />
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[10px] text-gray-500 font-mono">{h.value.toFixed(2)}</span>
                  <HealthBadge status={h.status} />
                </div>
              </div>
            ))}
          </div>
        </SectionCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Suggestions */}
        <SectionCard title="Optimization Suggestions">
          {suggestions.length > 0 ? (
            <ul className="space-y-1.5">
              {suggestions.map((s, i) => (
                <li key={i} className="text-[11px] text-gray-400 flex items-start gap-2">
                  <span className="text-yellow-500 mt-0.5 shrink-0">&#9654;</span>
                  {s}
                </li>
              ))}
            </ul>
          ) : (
            <div className="text-xs text-gray-500">No suggestions — system is healthy</div>
          )}
        </SectionCard>

        {/* Event Activity */}
        <SectionCard title="Event Activity">
          {eventTypes.length > 0 ? (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={eventTypes}>
                  <CartesianGrid stroke="#ffffff10" />
                  <XAxis dataKey="name" tick={{ fontSize: 8, fill: "#9ca3af" }} angle={-45} textAnchor="end" height={60} />
                  <YAxis tick={{ fontSize: 9, fill: "#6b7280" }} />
                  <Tooltip content={<CustomTooltip />} />
                  <Bar dataKey="count" fill="#818cf8" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-xs text-gray-500">No events recorded yet</div>
          )}
        </SectionCard>

        {/* Heat Map */}
        <SectionCard title="Component Activity Heat Map">
          {heatData.length > 0 ? (
            <div className="space-y-1.5">
              {heatData.slice(0, 10).map((h) => (
                <div key={h.name} className="flex items-center gap-2">
                  <span className="text-[10px] text-gray-400 w-20 truncate">{h.name}</span>
                  <div className="flex-1 h-4 bg-gray-800 rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${Math.min(100, h.value * 100)}%`,
                        background: `linear-gradient(90deg, #6366f1, #a78bfa, #e879f9)`,
                      }}
                    />
                  </div>
                  <span className="text-[10px] text-gray-500 font-mono w-12 text-right">
                    {(h.value * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-gray-500">No heat map data</div>
          )}
        </SectionCard>
      </div>

      {/* Trajectories & Timeline row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SectionCard title="Component Trajectories">
          {trajData.length > 0 ? (
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {trajData.map((t) => (
                <div key={t.name} className="flex items-center justify-between">
                  <span className="text-[11px] text-gray-300">{t.name}</span>
                  <span className={`text-[10px] font-medium px-2 py-0.5 rounded ${
                    t.trend === "growing" ? "bg-green-500/20 text-green-400" :
                    t.trend === "declining" ? "bg-red-500/20 text-red-400" :
                    "bg-gray-500/20 text-gray-400"
                  }`}>
                    {t.trend}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-gray-500">No trajectory data yet</div>
          )}
        </SectionCard>

        <SectionCard title="Recent Events Timeline">
          {events.length > 0 ? (
            <div className="space-y-1 max-h-48 overflow-y-auto">
              {events.slice(0, 30).map((e) => (
                <div key={e.id} className="flex items-start gap-2 text-[10px] border-b border-white/5 pb-1.5 last:border-0">
                  <div className="w-1.5 h-1.5 rounded-full bg-primary/60 mt-1 shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="text-gray-300 truncate">{e.summary || e.event_type}</div>
                    <div className="text-gray-600">
                      {e.component} &middot; {(e.age / 60).toFixed(0)}m ago
                    </div>
                  </div>
                  <span className={`text-[9px] px-1.5 py-0.5 rounded font-medium ${
                    e.impact_score > 0.5 ? "bg-purple-500/20 text-purple-400" : "bg-gray-700/50 text-gray-500"
                  }`}>
                    {e.impact_score.toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-gray-500">No events recorded</div>
          )}
        </SectionCard>
      </div>

      {/* System Overview + Component Breakdown row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SectionCard title="System Overview">
          <div className="grid grid-cols-3 gap-2">
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">{eventsSummary?.total_events || 0}</div>
              <div className="text-[9px] text-gray-500">Total Events</div>
            </div>
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">{metrics?.event_rate?.toFixed(2) || "—"}</div>
              <div className="text-[9px] text-gray-500">Evt/s</div>
            </div>
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">{state?.snapshot_count || 0}</div>
              <div className="text-[9px] text-gray-500">Snapshots</div>
            </div>
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">{Object.keys(trajectories).length}</div>
              <div className="text-[9px] text-gray-500">Trajectories</div>
            </div>
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">{Object.keys(heatMap).length}</div>
              <div className="text-[9px] text-gray-500">Components</div>
            </div>
            <div className="text-center p-2 bg-gray-800/40 rounded-lg border border-gray-700/50">
              <div className="text-lg font-bold text-white">
                {health.filter(h => h.status === "ok").length}/{health.length}
              </div>
              <div className="text-[9px] text-gray-500">Healthy</div>
            </div>
          </div>
          {metrics?.timespan && (
            <div className="mt-2 text-[9px] text-gray-600 font-mono text-center">
              timespan: {Math.round(metrics.timespan.duration / 3600)}h &middot;
              earliest: {new Date(metrics.timespan.earliest * 1000).toLocaleDateString()}
            </div>
          )}
        </SectionCard>

        <SectionCard title="Component Events">
          {componentEvents.length > 0 ? (
            <div className="space-y-1.5">
              {componentEvents.map((c) => (
                <div key={c.name} className="flex items-center gap-2">
                  <span className="text-[10px] text-gray-400 w-28 truncate">{c.name}</span>
                  <div className="flex-1 h-3 bg-gray-800 rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${(c.count / Math.max(...componentEvents.map(x => x.count))) * 100}%`,
                        background: "linear-gradient(90deg, #6366f1, #a78bfa)",
                      }}
                    />
                  </div>
                  <span className="text-[10px] text-gray-500 font-mono w-10 text-right">{c.count}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-gray-500">No component event data</div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
