import { useState, useEffect, useCallback } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, BarChart, Bar, RadarChart, Radar,
  PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from "recharts";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

interface FabricStatus {
  running: boolean;
  uptime_seconds: number;
  modules_count: number;
  state_size: number;
  cycle: number;
  events_total: number;
  snapshots_total: number;
  conflicts_total: number;
}

interface ModuleInfo {
  module_id: string;
  status: string;
  execution_count: number;
  total_time_ms: number;
  error_count: number;
  avg_confidence: number;
  quality_score: number;
  contribution_score: number;
}

interface EventInfo {
  event_id: string;
  timestamp: number;
  source_module: string;
  target_module: string | null;
  event_type: string;
  priority: number;
  confidence: number;
  age: number;
}

interface SchedulerInfo {
  pending: number;
  active: number;
  max_workers: number;
}

interface SnapshotInfo {
  snapshot_id: string;
  timestamp: number;
  cycle: number;
  parent_id: string | null;
  age: number;
  state_keys: string[];
}

interface ConflictInfo {
  conflict_id: string;
  timestamp: number;
  state_key: string;
  resolution: string;
  resolved: boolean;
  proposals: any[];
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

const TAB_STYLE = (active: boolean) =>
  `px-3 py-1.5 text-xs font-medium rounded transition-colors ${
    active
      ? "bg-blue-600 text-white"
      : "bg-gray-700 text-gray-300 hover:bg-gray-600"
  }`;

export default function FabricDashboard() {
  const [tab, setTab] = useState<string>("status");
  const [status, setStatus] = useState<FabricStatus | null>(null);
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [events, setEvents] = useState<EventInfo[]>([]);
  const [scheduler, setScheduler] = useState<SchedulerInfo | null>(null);
  const [snapshots, setSnapshots] = useState<SnapshotInfo[]>([]);
  const [conflicts, setConflicts] = useState<ConflictInfo[]>([]);
  const [fabricState, setFabricState] = useState<Record<string, any>>({});
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const [sRes, mRes, eRes, schRes, snapRes, confRes, stRes] = await Promise.all([
        api("/api/v1/fabric/status"),
        api("/api/v1/fabric/modules"),
        api("/api/v1/fabric/events?limit=50"),
        api("/api/v1/fabric/scheduler"),
        api("/api/v1/fabric/snapshots?limit=20"),
        api("/api/v1/fabric/conflicts?limit=20"),
        api("/api/v1/fabric/state"),
      ]);
      if (sRes.ok) setStatus(await sRes.json());
      if (mRes.ok) setModules(await mRes.json());
      if (eRes.ok) setEvents(await eRes.json());
      if (schRes.ok) setScheduler(await schRes.json());
      if (snapRes.ok) setSnapshots(await snapRes.json());
      if (confRes.ok) setConflicts(await confRes.json());
      if (stRes.ok) setFabricState(await stRes.json());
      setError(null);
    } catch {
      setError("Cannot reach backend");
    }
  }, []);

  useEffect(() => {
    fetchData();
    const id = visibleInterval(fetchData, 3000);
    return () => clearInterval(id);
  }, [fetchData]);

  const moduleAction = async (mid: string, action: string) => {
    try {
      await api(`/api/v1/fabric/module/${mid}/${action}`, { method: "POST" });
      fetchData();
    } catch {}
  };

  const TABS = ["status", "modules", "events", "snapshots", "conflicts", "state"];

  return (
    <div className="p-4 text-gray-200 bg-gray-900 min-h-full">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-bold text-blue-400">
          Cognitive Execution Fabric
        </h2>
        <div className="flex gap-1">
          {TABS.map((t) => (
            <button key={t} onClick={() => setTab(t)} className={TAB_STYLE(tab === t)}>
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="text-red-400 mb-4 text-sm">{error}</div>}

      {tab === "status" && status && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Running</div>
            <div className="text-xl font-bold">{status.running ? "YES" : "NO"}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Uptime</div>
            <div className="text-xl font-bold">{Math.floor(status.uptime_seconds)}s</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Modules</div>
            <div className="text-xl font-bold">{status.modules_count}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Cycle</div>
            <div className="text-xl font-bold">{status.cycle}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Events</div>
            <div className="text-xl font-bold">{status.events_total}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Snapshots</div>
            <div className="text-xl font-bold">{status.snapshots_total}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">Conflicts</div>
            <div className="text-xl font-bold">{status.conflicts_total}</div>
          </div>
          <div className="bg-gray-800 rounded p-3">
            <div className="text-xs text-gray-400">State Keys</div>
            <div className="text-xl font-bold">{status.state_size}</div>
          </div>
        </div>
      )}

      {tab === "modules" && (
        <div className="space-y-2">
          {modules.length === 0 && (
            <div className="text-gray-400 text-sm">No modules registered</div>
          )}
          {modules.map((m) => (
            <div key={m.module_id} className="bg-gray-800 rounded p-3 flex items-center justify-between">
              <div className="flex-1">
                <div className="text-sm font-medium text-blue-300">{m.module_id}</div>
                <div className="text-xs text-gray-400 mt-1 flex gap-3">
                  <span>Status: {m.status}</span>
                  <span>Exec: {m.execution_count}</span>
                  <span>Time: {(m.total_time_ms / 1000).toFixed(1)}s</span>
                  <span>Errors: {m.error_count}</span>
                  <span>Conf: {(m.avg_confidence * 100).toFixed(0)}%</span>
                  <span>Quality: {(m.quality_score * 100).toFixed(0)}%</span>
                </div>
              </div>
              <div className="flex gap-1">
                <button onClick={() => moduleAction(m.module_id, "pause")}
                        className="px-2 py-1 text-xs bg-yellow-700 rounded hover:bg-yellow-600">Pause</button>
                <button onClick={() => moduleAction(m.module_id, "resume")}
                        className="px-2 py-1 text-xs bg-green-700 rounded hover:bg-green-600">Resume</button>
                <button onClick={() => moduleAction(m.module_id, "restart")}
                        className="px-2 py-1 text-xs bg-red-700 rounded hover:bg-red-600">Restart</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "events" && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-gray-400 border-b border-gray-700">
                <th className="text-left p-2">Time</th>
                <th className="text-left p-2">Source</th>
                <th className="text-left p-2">Target</th>
                <th className="text-left p-2">Type</th>
                <th className="text-left p-2">Confidence</th>
                <th className="text-left p-2">Priority</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.event_id} className="border-b border-gray-800 hover:bg-gray-800">
                  <td className="p-2">{(e.age).toFixed(0)}s</td>
                  <td className="p-2 text-blue-300">{e.source_module}</td>
                  <td className="p-2">{e.target_module || "-"}</td>
                  <td className="p-2 text-purple-300">{e.event_type}</td>
                  <td className="p-2">{(e.confidence * 100).toFixed(0)}%</td>
                  <td className="p-2">{e.priority}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "snapshots" && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-gray-400 border-b border-gray-700">
                <th className="text-left p-2">Cycle</th>
                <th className="text-left p-2">Age</th>
                <th className="text-left p-2">Parent</th>
                <th className="text-left p-2">State Keys</th>
              </tr>
            </thead>
            <tbody>
              {snapshots.map((s) => (
                <tr key={s.snapshot_id} className="border-b border-gray-800 hover:bg-gray-800">
                  <td className="p-2 font-mono">#{s.cycle}</td>
                  <td className="p-2">{(s.age).toFixed(0)}s</td>
                  <td className="p-2 text-yellow-300">{s.parent_id || "root"}</td>
                  <td className="p-2">{s.state_keys.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "conflicts" && (
        <div className="space-y-2">
          {conflicts.map((c) => (
            <div key={c.conflict_id} className="bg-gray-800 rounded p-3">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium text-red-300">{c.state_key}</div>
                <div className="text-xs text-gray-400">
                  {c.resolution} • {(Math.floor((Date.now()/1000 - c.timestamp) / 60))}m ago
                </div>
              </div>
              <div className="text-xs text-gray-500 mt-1">
                {c.proposals.length} proposals • Resolved: {c.resolved ? "YES" : "NO"}
              </div>
              <div className="flex gap-2 mt-2">
                {c.proposals.map((p, i) => (
                  <div key={i} className="text-xs bg-gray-900 rounded px-2 py-1">
                    {p.module_id}: {(p.confidence * 100).toFixed(0)}%
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "state" && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2">
          {Object.entries(fabricState).map(([key, value]) => (
            <div key={key} className="bg-gray-800 rounded p-2">
              <div className="text-xs text-gray-400 truncate">{key}</div>
              <div className="text-sm font-mono truncate">
                {typeof value === "number" ? value.toFixed(2) : String(value)}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
