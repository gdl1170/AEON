import { useEffect, useState, useCallback, useMemo } from "react";
import { useACCFStore } from "../../stores/accfStore";
import type { ThinkingEventDTO, ExperimentDTO, ReflectionDTO, ThinkingStateDTO } from "../../services/accfService";

function TypeBar({ events }: { events: ThinkingEventDTO[] }) {
  const counts = useMemo(() => {
    const m: Record<string, number> = {};
    for (const e of events) { m[e.type] = (m[e.type] || 0) + 1; }
    return m;
  }, [events]);
  const colors: Record<string, string> = {
    reflection: "#a855f7", curiosity: "#eab308", hypothesis: "#3b82f6",
    experiment: "#22c55e", conflict: "#ef4444", planning: "#06b6d4", self_evaluation: "#f97316",
  };
  const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="flex h-1.5 rounded-full overflow-hidden">
      {Object.entries(counts).sort(([, a], [, b]) => b - a).map(([type, count]) => (
        <div key={type} style={{ width: `${(count / total) * 100}%`, backgroundColor: colors[type] || "#6b7280" }}
          className="transition-all duration-500 first:rounded-l-full last:rounded-r-full" title={`${type}: ${count}`} />
      ))}
    </div>
  );
}

function LiveThinkingFeed({ events = [] }: { events?: ThinkingEventDTO[] }) {
  const typeColors: Record<string, string> = {
    reflection: "border-purple-500/30 bg-purple-500/[0.04]",
    curiosity: "border-yellow-500/30 bg-yellow-500/[0.04]",
    hypothesis: "border-blue-500/30 bg-blue-500/[0.04]",
    experiment: "border-green-500/30 bg-green-500/[0.04]",
    conflict: "border-red-500/30 bg-red-500/[0.04]",
    planning: "border-cyan-500/30 bg-cyan-500/[0.04]",
    self_evaluation: "border-orange-500/30 bg-orange-500/[0.04]",
  };
  const typeDots: Record<string, string> = {
    reflection: "#a855f7", curiosity: "#eab308", hypothesis: "#3b82f6",
    experiment: "#22c55e", conflict: "#ef4444", planning: "#06b6d4", self_evaluation: "#f97316",
  };
  const priorityBadge: Record<string, string> = {
    high: "bg-red-500/20 text-red-300", critical: "bg-red-600/30 text-red-200",
    medium: "bg-yellow-500/20 text-yellow-300", low: "bg-gray-500/20 text-gray-400",
  };

  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em]">Live Thinking Feed</h3>
        <span className="text-[9px] text-gray-600 font-mono">{events.length} events</span>
      </div>
      <TypeBar events={events} />
      <div className="space-y-[2px] mt-2 max-h-[420px] overflow-y-auto scrollbar-thin">
        {events.length === 0 && <p className="text-[10px] text-gray-600 italic text-center py-4">No thinking events yet</p>}
        {events.slice(0, 60).map((e) => (
          <div key={e.id} className={`rounded border ${typeColors[e.type] || "border-white/5"} px-2 py-1.5 hover:bg-white/[0.02] transition-colors`}>
            <div className="flex items-center gap-2 mb-0.5">
              <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: typeDots[e.type] || "#6b7280" }} />
              <span className="text-[9px] font-mono text-gray-600 tabular-nums">{new Date(e.timestamp * 1000).toLocaleTimeString()}</span>
              <span className="text-[9px] font-mono text-gray-500">{e.type}</span>
              {e.priority !== "low" && (
                <span className={`text-[8px] px-1 py-[1px] rounded ${priorityBadge[e.priority] || ""}`}>{e.priority}</span>
              )}
              <span className="ml-auto text-[9px] font-mono text-gray-600 tabular-nums">{e.confidence > 0 ? `${(e.confidence * 100).toFixed(0)}%` : ""}</span>
            </div>
            <p className="text-[10px] text-gray-300 ml-[10px]">{e.title}</p>
            {e.description && <p className="text-[9px] text-gray-600 ml-[10px] leading-tight mt-[1px]">{e.description}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}

function HypothesisPanel({ events = [] }: { events?: ThinkingEventDTO[] }) {
  const hypotheses = events.filter(e => e.type === "hypothesis");
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Hypotheses · {hypotheses.length}</h3>
      <div className="space-y-[2px] max-h-[200px] overflow-y-auto">
        {hypotheses.length === 0 && <p className="text-[10px] text-gray-600 italic">No hypotheses</p>}
        {hypotheses.slice(0, 15).map((h) => (
          <div key={h.id} className="border border-blue-500/10 rounded px-2 py-1">
            <p className="text-[10px] text-gray-300">{h.title || h.description}</p>
            <span className="text-[8px] text-gray-600 font-mono">{h.confidence > 0 ? `${(h.confidence * 100).toFixed(0)}% conf · ` : ""}{h.status}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function CuriosityPanel({ events = [] }: { events?: ThinkingEventDTO[] }) {
  const curiosities = events.filter(e => e.type === "curiosity");
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Curiosity · {curiosities.length}</h3>
      <div className="space-y-[2px] max-h-[180px] overflow-y-auto">
        {curiosities.length === 0 && <p className="text-[10px] text-gray-600 italic">No curiosities yet</p>}
        {curiosities.slice(0, 10).map((c) => (
          <div key={c.id} className="border border-yellow-500/10 rounded px-2 py-1">
            <p className="text-[10px] text-gray-300">{c.title || c.description}</p>
            <span className="text-[8px] text-gray-600 font-mono">priority: {c.priority}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ActiveExperiments({ experiments = [] }: { experiments?: ExperimentDTO[] }) {
  const active = experiments.filter(e => e.status === "active" || e.status === "pending");
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Experiments · {active.length}</h3>
      <div className="space-y-1 max-h-[260px] overflow-y-auto">
        {active.length === 0 && <p className="text-[10px] text-gray-600 italic">No active experiments</p>}
        {active.map((e) => (
          <div key={e.id} className="border border-white/5 rounded px-2 py-1.5">
            <div className="flex items-center justify-between mb-0.5">
              <span className="text-[10px] text-gray-200 font-medium truncate flex-1">{e.name}</span>
              <span className={`text-[8px] px-1 py-[1px] rounded ml-1 shrink-0 ${
                e.status === "active" ? "bg-green-500/20 text-green-300" : "bg-yellow-500/20 text-yellow-300"
              }`}>{e.status}</span>
            </div>
            <div className="w-full h-1 bg-white/5 rounded-full overflow-hidden">
              <div className="h-full bg-primary rounded-full transition-all" style={{ width: `${e.progress * 100}%` }} />
            </div>
            <div className="flex justify-between mt-0.5">
              <span className="text-[8px] text-gray-600">{(e.progress * 100).toFixed(0)}%</span>
              <span className="text-[8px] text-gray-600">{e.datasets_analyzed} datasets</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ReflectionPanel({ reflections = [] }: { reflections?: ReflectionDTO[] }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Reflections · {reflections.length}</h3>
      <div className="space-y-[2px] max-h-[260px] overflow-y-auto">
        {reflections.length === 0 && <p className="text-[10px] text-gray-600 italic">No reflections recorded</p>}
        {reflections.slice(0, 20).map((r) => (
          <div key={r.id} className="border border-purple-500/10 rounded px-2 py-1.5">
            <p className="text-[10px] text-gray-300 leading-snug">{r.content}</p>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-[8px] text-gray-600 font-mono">conf {r.confidence > 0 ? (r.confidence * 100).toFixed(0) + "%" : "—"}</span>
              <span className="text-[8px] text-gray-600 font-mono">impact {r.impact > 0 ? (r.impact * 100).toFixed(0) + "%" : "—"}</span>
              <span className={`text-[8px] px-1 py-[1px] rounded ${
                r.priority === "high" ? "bg-red-500/20 text-red-300" :
                r.priority === "medium" ? "bg-yellow-500/20 text-yellow-300" : "bg-gray-500/20 text-gray-400"
              }`}>{r.priority}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function StatusPanel({ state = null }: { state?: ThinkingStateDTO | null }) {
  const items = state ? [
    { label: "Active Processes", value: String(state.active_processes ?? 0), color: "#3b82f6" },
    { label: "Cognitive Load", value: state.cognitive_load != null ? `${(state.cognitive_load * 100).toFixed(0)}%` : "—", color: "#a855f7" },
    { label: "Memory Usage", value: String(state.memory_usage ?? 0), color: "#f59e0b" },
    { label: "Reasoning Active", value: String(state.reasoning_active ?? 0), color: "#22c55e" },
    { label: "Avg Confidence", value: state.avg_confidence != null ? `${(state.avg_confidence * 100).toFixed(1)}%` : "—", color: "#14b8a6" },
    { label: "Total Reflections", value: String(state.total_reflections ?? 0), color: "#a855f7" },
    { label: "Total Hypotheses", value: String(state.total_hypotheses ?? 0), color: "#3b82f6" },
    { label: "Active Curiosities", value: String(state.active_curiosities ?? 0), color: "#eab308" },
  ] : [];

  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Cognitive Status</h3>
      <div className="grid grid-cols-2 gap-1">
        {items.map(({ label, value, color }) => (
          <div key={label} className="bg-white/[0.02] rounded px-1.5 py-1">
            <div className="text-[7px] text-gray-600 uppercase tracking-wider font-mono">{label}</div>
            <div className="text-[11px] font-bold font-mono tabular-nums" style={{ color }}>{value}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function WorkspacePanel({ workspaces = [] }: { workspaces?: { id: string; name: string; description: string; active: boolean }[] }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Workspaces · {workspaces.length}</h3>
      <div className="space-y-1 max-h-[180px] overflow-y-auto">
        {workspaces.length === 0 && <p className="text-[10px] text-gray-600 italic">No workspaces</p>}
        {workspaces.map((w) => (
          <div key={w.id} className="flex items-center gap-2 rounded px-1.5 py-1 border border-white/5">
            <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${w.active ? "bg-green-500 shadow-[0_0_4px_rgba(34,197,94,0.5)]" : "bg-gray-600"}`} />
            <div className="min-w-0">
              <p className="text-[10px] text-gray-200 truncate">{w.name}</p>
              {w.description && <p className="text-[8px] text-gray-600 truncate">{w.description}</p>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ThinkingFilters({ onFilter, active }: { onFilter: (f: Record<string, string>) => void; active: boolean }) {
  const [type, setType] = useState("");
  const [priority, setPriority] = useState("");
  const [status, setStatus] = useState("");

  const apply = useCallback(() => {
    const f: Record<string, string> = {};
    if (type) f.event_type = type;
    if (priority) f.priority = priority;
    if (status) f.status = status;
    onFilter(f);
  }, [type, priority, status, onFilter]);

  return (
    <div className="bg-gray-800/40 rounded-lg p-2 border border-gray-700/50">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[8px] text-gray-500 uppercase tracking-wider font-mono mr-1">Filters</span>
        {active && <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />}
        <select value={type} onChange={(e) => setType(e.target.value)} className="bg-gray-800/50 border border-white/10 rounded px-1.5 py-1 text-[10px] text-gray-300">
          <option value="">All Types</option>
          <option value="reflection">Reflection</option>
          <option value="curiosity">Curiosity</option>
          <option value="hypothesis">Hypothesis</option>
          <option value="experiment">Experiment</option>
          <option value="conflict">Conflict</option>
          <option value="planning">Planning</option>
          <option value="self_evaluation">Self Eval</option>
        </select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="bg-gray-800/50 border border-white/10 rounded px-1.5 py-1 text-[10px] text-gray-300">
          <option value="">All Priority</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-gray-800/50 border border-white/10 rounded px-1.5 py-1 text-[10px] text-gray-300">
          <option value="">All Status</option>
          <option value="active">Active</option>
          <option value="completed">Completed</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
        </select>
        <button onClick={apply} className="px-2 py-1 rounded text-[10px] bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors">Apply</button>
        {active && <button onClick={() => { setType(""); setPriority(""); setStatus(""); onFilter({}); }} className="text-[9px] text-gray-600 hover:text-gray-400 ml-1">clear</button>}
      </div>
    </div>
  );
}

export default function ThinkingDashboard() {
  const store = useACCFStore();
  const thinkingEvents = store.thinkingEvents ?? [];
  const experiments = store.experiments ?? [];
  const reflections = store.reflections ?? [];
  const workspaces = store.workspaces ?? [];
  const thinkingState = store.thinkingState;
  const fetchThinkingLive = store.fetchThinkingLive;
  const fetchExperiments = store.fetchExperiments;
  const fetchReflections = store.fetchReflections;
  const fetchWorkspaces = store.fetchWorkspaces;
  const [filter, setFilter] = useState<Record<string, string>>({});

  useEffect(() => {
    fetchThinkingLive();
    fetchExperiments();
    fetchReflections();
    fetchWorkspaces();
    const iv = setInterval(() => { fetchThinkingLive(); fetchExperiments(); }, 5000);
    return () => clearInterval(iv);
  }, [fetchThinkingLive, fetchExperiments, fetchReflections, fetchWorkspaces]);

  useEffect(() => {
    if (Object.keys(filter).length > 0) fetchThinkingLive({ ...filter, limit: 100 });
  }, [filter, fetchThinkingLive]);

  const mergedState: ThinkingStateDTO = thinkingState || {
    active_processes: experiments.filter(e => e.status === "active" || e.status === "pending").length,
    cognitive_load: 0, memory_usage: 0, reasoning_active: 0,
    total_reflections: reflections.length,
    total_hypotheses: thinkingEvents.filter(e => e.type === "hypothesis").length,
    total_experiments: experiments.length,
    active_curiosities: thinkingEvents.filter(e => e.type === "curiosity").length,
    avg_confidence: thinkingEvents.reduce((s, e) => s + (e.confidence || 0), 0) / Math.max(thinkingEvents.length, 1),
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-sm font-bold">T</div>
          <div>
            <h1 className="text-xl font-bold">Thinking</h1>
            <p className="text-xs text-gray-400">Consciousness &mdash; Inner Thoughts</p>
          </div>
          <span className="ml-auto text-[10px] font-semibold text-violet-400 font-mono uppercase tracking-[0.2em]">{thinkingEvents.length} events</span>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${thinkingEvents.length > 0 ? "bg-emerald-400" : "bg-rose-400"}`} />
        <span className="text-gray-400">{thinkingEvents.length > 0 ? "Feed active" : "Awaiting data"}</span>
        <button onClick={() => { fetchThinkingLive(); fetchExperiments(); fetchReflections(); fetchWorkspaces(); }} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <ThinkingFilters onFilter={setFilter} active={Object.keys(filter).length > 0} />

      <div className="grid grid-cols-12 gap-2">
        <div className="col-span-7 space-y-2">
          <LiveThinkingFeed events={thinkingEvents} />
        </div>
        <div className="col-span-5 space-y-2">
          <StatusPanel state={mergedState} />
          <WorkspacePanel workspaces={workspaces} />
          <CuriosityPanel events={thinkingEvents} />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-2">
        <div className="col-span-4"><ActiveExperiments experiments={experiments} /></div>
        <div className="col-span-4"><ReflectionPanel reflections={reflections} /></div>
        <div className="col-span-4"><HypothesisPanel events={thinkingEvents} /></div>
      </div>
    </div>
  );
}
