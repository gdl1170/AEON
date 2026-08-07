import { useEffect, useState, useCallback, useMemo } from "react";
import { useACCFStore } from "../../stores/accfStore";
import { accfService } from "../../services/accfService";
import type { TellingEventDTO, DiscoveryDTO, NarrativeDTO } from "../../services/accfService";

function TypeBreakdown({ events = [] }: { events?: TellingEventDTO[] }) {
  const counts = useMemo(() => {
    const m: Record<string, number> = {};
    for (const e of events) { m[e.type] = (m[e.type] || 0) + 1; }
    return m;
  }, [events]);
  const colors: Record<string, string> = {
    learning: "#22c55e", discovery: "#3b82f6", knowledge_update: "#06b6d4",
    evolution: "#a855f7", goal_completed: "#eab308", security: "#ef4444",
  };
  const labels: Record<string, string> = {
    learning: "Learning", discovery: "Discovery", knowledge_update: "K Update",
    evolution: "Evolution", goal_completed: "Goal", security: "Security",
  };
  const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Learning by Type</h3>
      <div className="flex h-1.5 rounded-full overflow-hidden mb-2">
        {Object.entries(counts).sort(([, a], [, b]) => b - a).map(([type, count]) => (
          <div key={type} style={{ width: `${(count / total) * 100}%`, backgroundColor: colors[type] || "#6b7280" }}
            className="first:rounded-l-full last:rounded-r-full transition-all duration-500" title={`${type}: ${count}`} />
        ))}
      </div>
      <div className="grid grid-cols-2 gap-x-2 gap-y-0.5">
        {Object.entries(counts).sort(([, a], [, b]) => b - a).map(([type, count]) => (
          <div key={type} className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: colors[type] || "#6b7280" }} />
            <span className="text-[9px] text-gray-500 flex-1">{labels[type] || type}</span>
            <span className="text-[9px] text-gray-400 font-mono tabular-nums">{count}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ConfidenceByType({ events = [] }: { events?: TellingEventDTO[] }) {
  const stats = useMemo(() => {
    const byType: Record<string, number[]> = {};
    for (const e of events) {
      if (e.confidence > 0) {
        (byType[e.type] || (byType[e.type] = [])).push(e.confidence);
      }
    }
    return Object.fromEntries(
      Object.entries(byType).map(([t, vals]) => [t, {
        avg: vals.reduce((s, v) => s + v, 0) / vals.length,
        count: vals.length,
        max: Math.max(...vals),
        min: Math.min(...vals),
      }])
    );
  }, [events]);
  const colors: Record<string, string> = {
    learning: "#22c55e", discovery: "#3b82f6", knowledge_update: "#06b6d4",
    evolution: "#a855f7", goal_completed: "#eab308", security: "#ef4444",
  };
  const entries = Object.entries(stats);
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Confidence by Type</h3>
      {entries.length === 0 && <p className="text-[10px] text-gray-600 italic">No confidence data</p>}
      <div className="space-y-1">
        {entries.map(([type, s]) => (
          <div key={type}>
            <div className="flex items-center justify-between mb-[1px]">
              <div className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: colors[type] || "#6b7280" }} />
                <span className="text-[9px] text-gray-500">{type}</span>
              </div>
              <span className="text-[9px] font-mono text-gray-400 tabular-nums">{(s.avg * 100).toFixed(0)}% · {s.count}</span>
            </div>
            <div className="w-full h-1 bg-white/5 rounded-full overflow-hidden">
              <div className="h-full rounded-full transition-all" style={{ width: `${s.avg * 100}%`, backgroundColor: colors[type] || "#6b7280" }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function LearningFeed({ events = [] }: { events?: TellingEventDTO[] }) {
  const typeColors: Record<string, string> = {
    learning: "border-green-500/20 bg-green-500/[0.03]",
    discovery: "border-blue-500/30 bg-blue-500/[0.04]",
    knowledge_update: "border-cyan-500/20 bg-cyan-500/[0.03]",
    evolution: "border-purple-500/20 bg-purple-500/[0.03]",
    goal_completed: "border-yellow-500/20 bg-yellow-500/[0.03]",
    security: "border-red-500/20 bg-red-500/[0.03]",
  };
  const typeDots: Record<string, string> = {
    learning: "#22c55e", discovery: "#3b82f6", knowledge_update: "#06b6d4",
    evolution: "#a855f7", goal_completed: "#eab308", security: "#ef4444",
  };

  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em]">Learning Feed</h3>
        <span className="text-[9px] text-gray-600 font-mono">{events.length} events</span>
      </div>
      <div className="space-y-[2px] max-h-[480px] overflow-y-auto scrollbar-thin">
        {events.length === 0 && <p className="text-[10px] text-gray-600 italic text-center py-4">No knowledge events yet</p>}
        {events.slice(0, 60).map((e) => (
          <div key={e.id} className={`rounded border ${typeColors[e.type] || "border-white/5"} px-2 py-1.5 hover:bg-white/[0.02] transition-colors`}>
            <div className="flex items-center gap-2 mb-0.5">
              <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: typeDots[e.type] || "#6b7280" }} />
              <span className="text-[9px] font-mono text-gray-600 tabular-nums">{new Date(e.timestamp * 1000).toLocaleTimeString()}</span>
              <span className="text-[9px] font-mono text-gray-500">{e.type}</span>
              {e.confidence > 0 && <span className="ml-auto text-[9px] font-mono text-gray-600 tabular-nums">{(e.confidence * 100).toFixed(0)}%</span>}
            </div>
            <p className="text-[10px] text-gray-300 ml-[10px]">{e.narrative_text || e.title || e.description}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function Discoveries({ discoveries = [] }: { discoveries?: DiscoveryDTO[] }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Discoveries · {discoveries.length}</h3>
      <div className="space-y-[2px] max-h-[260px] overflow-y-auto">
        {discoveries.length === 0 && <p className="text-[10px] text-gray-600 italic">No discoveries yet</p>}
        {discoveries.slice(0, 20).map((d) => (
          <div key={d.id} className="border border-blue-500/10 rounded px-2 py-1.5">
            <p className="text-[10px] text-gray-300 leading-snug">{d.content}</p>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-[8px] text-gray-600 font-mono">{(d.confidence * 100).toFixed(0)}% conf</span>
              <span className="text-[8px] text-gray-600 font-mono">{d.source_module}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function KnowledgeTrends({ tellingState = null }: { tellingState?: Record<string, number | string> | null }) {
  const items = tellingState ? [
    { label: "Learning Events", value: String(tellingState.total_learnings ?? 0), color: "#22c55e" },
    { label: "Discoveries", value: String(tellingState.total_discoveries ?? 0), color: "#3b82f6" },
    { label: "KB Size", value: (tellingState.knowledge_base_size ?? 0).toLocaleString(), color: "#06b6d4" },
    { label: "Relations", value: (tellingState.relations_count ?? 0).toLocaleString(), color: "#a855f7" },
    { label: "Avg Confidence", value: tellingState.avg_confidence != null ? `${(Number(tellingState.avg_confidence) * 100).toFixed(1)}%` : "—", color: "#14b8a6" },
    { label: "Narratives", value: String(tellingState.total_narratives ?? 0), color: "#f97316" },
  ] : [];

  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Knowledge Trends</h3>
      <div className="grid grid-cols-3 gap-1">
        {items.map(({ label, value, color }) => (
          <div key={label} className="bg-white/[0.02] rounded px-1.5 py-1">
            <div className="text-[7px] text-gray-600 uppercase tracking-wider font-mono">{label}</div>
            <div className="text-[10px] font-bold font-mono tabular-nums" style={{ color }}>{value}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function EvolutionStory({ narratives = [] }: { narratives?: NarrativeDTO[] }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Evolution Story · {narratives.length}</h3>
      <div className="space-y-2 max-h-[260px] overflow-y-auto">
        {narratives.length === 0 && <p className="text-[10px] text-gray-600 italic">No narratives yet</p>}
        {narratives.slice(-10).reverse().map((n) => (
          <div key={n.id} className="p-2 rounded-lg border border-purple-500/10 bg-purple-500/[0.03]">
            <p className="text-[10px] text-gray-300 leading-relaxed">{n.narrative_text}</p>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-[8px] text-gray-600 font-mono">{new Date(n.timestamp * 1000).toLocaleDateString()} · {n.events_summarized} events</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function AccfSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<unknown[]>([]);

  const search = useCallback(async () => {
    if (!query.trim()) return;
    try {
      const data = await accfService.searchTelling(query);
      setResults(data.results);
    } catch { /* ignore */ }
  }, [query]);

  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-[10px] font-semibold text-gray-400 uppercase tracking-[0.15em] mb-2">Search</h3>
      <div className="flex gap-1.5">
        <input type="text" value={query} onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && search()}
          placeholder="Search knowledge..."
          className="flex-1 bg-gray-800/50 border border-white/10 rounded px-2 py-1 text-[10px] text-gray-200 placeholder-gray-600" />
        <button onClick={search} className="px-2 py-1 rounded text-[10px] bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors shrink-0">Go</button>
      </div>
      {results.length > 0 && (
        <div className="mt-2 space-y-[2px] max-h-[180px] overflow-y-auto">
          {results.map((r: any, i) => (
            <div key={i} className="text-[10px] text-gray-300 px-1.5 py-1 rounded border border-white/5 hover:bg-white/[0.02]">
              {r.content || r.narrative_text || r.title || r.description}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function TellingFilters({ onFilter, active }: { onFilter: (f: Record<string, string>) => void; active: boolean }) {
  const [type, setType] = useState("");
  const [priority, setPriority] = useState("");

  const apply = useCallback(() => {
    const f: Record<string, string> = {};
    if (type) f.event_type = type;
    if (priority) f.priority = priority;
    onFilter(f);
  }, [type, priority, onFilter]);

  return (
    <div className="glass rounded-lg p-2 border border-white/5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[8px] text-gray-500 uppercase tracking-wider font-mono mr-1">Filters</span>
        {active && <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />}
        <select value={type} onChange={(e) => setType(e.target.value)} className="bg-gray-800/50 border border-white/10 rounded px-1.5 py-1 text-[10px] text-gray-300">
          <option value="">All Types</option>
          <option value="learning">Learning</option>
          <option value="discovery">Discovery</option>
          <option value="knowledge_update">K Update</option>
          <option value="evolution">Evolution</option>
          <option value="goal_completed">Goal</option>
          <option value="security">Security</option>
        </select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="bg-gray-800/50 border border-white/10 rounded px-1.5 py-1 text-[10px] text-gray-300">
          <option value="">All Priority</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
        <button onClick={apply} className="px-2 py-1 rounded text-[10px] bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors">Apply</button>
        {active && <button onClick={() => { setType(""); setPriority(""); onFilter({}); }} className="text-[9px] text-gray-600 hover:text-gray-400 ml-1">clear</button>}
      </div>
    </div>
  );
}

export default function TellingDashboard() {
  const store = useACCFStore();
  const tellingEvents = store.tellingEvents ?? [];
  const discoveries = store.discoveries ?? [];
  const narratives = store.narratives ?? [];
  const tellingState = store.tellingState;
  const fetchTellingFeed = store.fetchTellingFeed;
  const fetchDiscoveries = store.fetchDiscoveries;
  const fetchEvolution = store.fetchEvolution;
  const fetchStory = store.fetchStory;
  const [filter, setFilter] = useState<Record<string, string>>({});

  useEffect(() => {
    fetchTellingFeed();
    fetchDiscoveries();
    fetchEvolution();
    fetchStory();
    const interval = setInterval(() => {
      fetchTellingFeed();
      fetchEvolution();
    }, 10000);
    return () => clearInterval(interval);
  }, [fetchTellingFeed, fetchDiscoveries, fetchEvolution, fetchStory]);

  useEffect(() => {
    if (Object.keys(filter).length > 0) fetchTellingFeed({ ...filter, limit: 100 });
  }, [filter, fetchTellingFeed]);

  const mergedState: Record<string, number | string> = tellingState ? { ...tellingState } : {
    total_learnings: tellingEvents.filter(e => e.type === "learning").length,
    total_discoveries: discoveries.length,
    knowledge_base_size: 0,
    relations_count: 0,
    total_narratives: narratives.length,
    avg_confidence: tellingEvents.reduce((s, e) => s + (e.confidence || 0), 0) / Math.max(tellingEvents.length, 1),
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-fuchsia-500 to-pink-600 flex items-center justify-center text-sm font-bold">T</div>
          <div>
            <h1 className="text-xl font-bold">Telling</h1>
            <p className="text-xs text-gray-400">Consciousness &mdash; Narrative &amp; Telling</p>
          </div>
          <span className="ml-auto text-[10px] font-semibold text-fuchsia-400 font-mono uppercase tracking-[0.2em]">{tellingEvents.length} events</span>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${tellingEvents.length > 0 ? "bg-emerald-400" : "bg-rose-400"}`} />
        <span className="text-gray-400">{tellingEvents.length > 0 ? "Feed active" : "Awaiting data"}</span>
        <button onClick={() => { fetchTellingFeed(); fetchDiscoveries(); fetchEvolution(); fetchStory(); }} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <TellingFilters onFilter={setFilter} active={Object.keys(filter).length > 0} />

      <div className="grid grid-cols-12 gap-2">
        <div className="col-span-7 space-y-2">
          <LearningFeed events={tellingEvents} />
        </div>
        <div className="col-span-5 space-y-2">
          <KnowledgeTrends tellingState={mergedState} />
          <TypeBreakdown events={tellingEvents} />
          <ConfidenceByType events={tellingEvents} />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-2">
        <div className="col-span-5"><EvolutionStory narratives={narratives} /></div>
        <div className="col-span-4"><Discoveries discoveries={discoveries} /></div>
        <div className="col-span-3"><AccfSearch /></div>
      </div>
    </div>
  );
}
