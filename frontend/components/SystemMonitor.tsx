import React, { memo, useMemo, useState, useEffect, useCallback } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";
import { api } from "../lib/api";
import NetworkGraph from "./NetworkGraph";
import TransparencyPanel from "./TransparencyPanel";

interface CogData {
  reasoning: { total_operations: number; recent_reasoning: Array<{ type: string; conclusion: string; confidence: number }>; reasoning_count_by_type: Record<string, number> };
  simulation: { total_simulations: number; recent_simulations: Array<{ hypothesis: string; confidence: number; estimated_impact: number; risk_score: number }> };
  autonomy: { phase: string; autonomy_level: number; maturity: number; reliability: number; meta_awareness?: number; allowed_modules: string[]; phase_transitions: Array<{ timestamp: number; from_phase: string; to_phase: string }>; reflective_insights?: string[]; self_modification_count?: number };
  exploration: { exploration_level: number; curiosity_factor: number; discovered_topics_count: number; recent_discoveries: string[] };
  progression: { current: { knowledge_growth: number; problem_solving: number; adaptation_rate: number; efficiency: number; strategy_creation: number; identity_development: number; creativity: number; composite: number }; growth_rate: number };
  self_model: { capabilities: Record<string, number>; self_summary: string; transformation_count: number };
  goal_manager: { active_goals: Array<{ id: string; type: string; description: string; priority: number; progress: number }>; completed_count: number; highest_priority: { description: string; priority: number } | null };
  world_model: { entity_count: number; hypotheses_count: number; confirmed_hypotheses: number; event_count: number; recent_entities: Array<{ name: string; type: string; reliability: number }> };
  curiosity_engine: { curiosity_score: number; total_questions_generated: number; active_gaps: number; recent_questions: string[] };
  motivation: { drives: Record<string, number>; dominant_drive: string; dominant_value: number; recent_decisions: Array<{ selected: string; score: number }> };
  reflection: { total_reflections: number; insights: string[]; last_reflection: Record<string, unknown> | null };
  knowledge_validation: { total_nodes: number; status_distribution: Record<string, number>; contradictions_total: number; contradictions_unresolved: number };
  time_engine: { total_tracked: number; active_count: number; average_frequency: number };
  experience_engine: { total_experiences: number; average_evaluation: number };
  stability_engine: { stability: number; recent_changes: number };
  maturity_engine: { maturity_score: number; factors: Record<string, number>; can_transition: Record<string, boolean> };
  truth_engine: { total_statements: number; average_probability?: number };
  coherence_engine: { coherence: number; contradictions_unresolved: number };
  system_state: {
    alive: boolean;
    total_questions: number;
    total_answers: number;
    average_confidence: number;
    average_doubt: number;
    change_rate: number;
    neuron_count: number;
    connection_count: number;
    identity_stability: number;
    last_evolution: number;
    uptime_seconds: number;
    autonomy_phase: string;
    autonomy_level: number;
    exploration_level: number;
  };
  reality_alignment: {
    state: {
      total_observations: number;
      active_hypotheses: number;
      alignment_score: number;
      world_model_confidence: number;
      epistemic_index: number;
      concept_revisions: number;
      predictive_errors: number;
      stability_plasticity: number;
    };
    active_hypotheses: Array<unknown>;
    recent_revisions: Array<unknown>;
    alternative_groups: Record<string, unknown>;
  };
}

const COLORS: Record<string, string> = {
  learning: "#22c55e", consolidating: "#3b82f6", evolving: "#a855f7",
  reflection: "#eab308", idle: "#6b7280",
};
const fmt = (n: number) => {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return String(n);
};

/* ─── Radar Chart ─── */
function NeuralViz({ metrics }: { metrics: Record<string, number> }) {
  const cx = 180, cy = 180, r = 110;
  const labels = ["Fitness", "Curiosity", "Autonomy", "Stability", "Knowledge", "Change"];
  const keys = ["confidence", "curiosity", "autonomy_level", "identity_stability", "knowledge_growth", "change_rate"];
  const colors = ["#22c55e", "#a855f7", "#3b82f6", "#14b8a6", "#f59e0b", "#ec4899"];
  const angles = useMemo(() => [0, 60, 120, 180, 240, 300].map(d => (d * Math.PI) / 180), []);
  const nodes = useMemo(() => angles.map((a, i) => {
    const v = Math.min(1, Math.max(0, metrics[keys[i]] ?? 0));
    const dist = r * (0.15 + v * 0.85);
    const x = cx + Math.cos(a) * dist;
    const y = cy + Math.sin(a) * dist;
    const lx = cx + Math.cos(a) * (r + 20);
    const ly = cy + Math.sin(a) * (r + 20);
    const anchor = (Math.abs(a) < 0.1 ? "start" : Math.abs(a - Math.PI) < 0.1 ? "end" : "middle") as "start" | "end" | "middle";
    return { x, y, lx, ly, label: labels[i], value: v, color: colors[i], key: keys[i], anchor };
  }), [metrics, angles]);
  const polygon = nodes.map(n => `${n.x},${n.y}`).join(" ");
  const grid = [0.25, 0.5, 0.75, 1].map(level => nodes.map((_, i) => {
    const a = angles[i];
    return `${cx + Math.cos(a) * r * level},${cy + Math.sin(a) * r * level}`;
  }).join(" "));
  return (
    <svg viewBox="0 0 360 360" className="w-full h-full">
      <circle cx={cx} cy={cy} r={r * 0.7} fill="rgba(0,212,170,0.04)" />
      {grid.map((pts, i) => <polygon key={i} points={pts} fill="none" stroke="rgba(255,255,255,0.04)" strokeWidth="0.5" strokeDasharray="3 3" />)}
      {angles.map((a, i) => (
        <line key={`ax-${i}`} x1={cx} y1={cy} x2={cx + Math.cos(a) * r} y2={cy + Math.sin(a) * r}
          stroke="rgba(255,255,255,0.06)" strokeWidth="0.5" />
      ))}
      <polygon points={polygon} fill="rgba(0,212,170,0.12)" stroke="rgba(0,212,170,0.35)" strokeWidth="1.2" />
      {nodes.map((n, i) => (
        <g key={n.key}>
          <circle cx={n.x} cy={n.y} r={5} fill={n.color} opacity={0.9} />
          <circle cx={n.x} cy={n.y} r={8} fill={n.color} opacity={0.2} className="animate-pulse" style={{ animationDuration: `${1.5 + i * 0.3}s` }} />
          <text x={n.lx} y={n.ly} textAnchor={n.anchor} fill={n.color} fontSize="9" fontFamily="monospace" fontWeight="600" dominantBaseline="middle">{n.label}</text>
          <text x={n.x} y={n.y - 8} textAnchor="middle" fill="white" fontSize="9" fontFamily="monospace" fontWeight="bold">{(n.value * 100).toFixed(0)}%</text>
        </g>
      ))}
      <circle cx={cx} cy={cy} r="4" fill="#00d4aa" opacity="0.6"><animate attributeName="r" values="3;8;3" dur="2s" repeatCount="indefinite" /></circle>
      <circle cx={cx} cy={cy} r="2.5" fill="#00d4aa" />
    </svg>
  );
}

/* ─── sub-components ─── */
function HudMetric({ label, value, color, sub }: { label: string; value: string | number; color: string; sub?: string }) {
  return (
    <div className="corner-brackets bg-white/[0.03] rounded-lg px-1.5 py-1 border border-white/5 group relative overflow-hidden">
      <div className="absolute inset-0 bg-gradient-to-br from-white/[0.02] to-transparent" />
      <div className="relative">
        <div className="text-[9px] text-gray-600 font-mono uppercase tracking-[0.15em] mb-0">{label}</div>
        <div className="text-base font-bold font-mono tabular-nums" style={{ color }}>{value}</div>
        {sub && <div className="text-[7px] text-gray-600 mt-0">{sub}</div>}
      </div>
    </div>
  );
}

function ArcGauge({ value, color, label, size = 38 }: { value: number; color: string; label: string; size?: number }) {
  const r = 15;
  const cx = 19;
  const cy = 19;
  const circ = 2 * Math.PI * r;
  const offset = circ - (Math.min(100, value) / 100) * circ;
  return (
    <div className="flex flex-col items-center gap-0">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox="0 0 38 38">
          <circle cx={cx} cy={cy} r={r} fill="none" stroke="rgba(255,255,255,0.04)" strokeWidth="2.5" />
          <circle cx={cx} cy={cy} r={r} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round"
            strokeDasharray={circ} strokeDashoffset={offset}
            className="transition-all duration-1000 ease-out"
            style={{ filter: `drop-shadow(0 0 3px ${color}44)` }}
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="font-bold font-mono tabular-nums" style={{ color, fontSize: Math.round(size * 0.24) }}>{Math.round(value)}%</span>
        </div>
      </div>
      <span className="text-[6px] font-mono tracking-[0.2em] text-gray-600 uppercase">{label}</span>
    </div>
  );
}

function ResourceTile({ label, value, pct, color }: { label: string; value: string; pct: number; color: string }) {
  const barColor = pct > 80 ? "#ef4444" : pct > 50 ? "#f59e0b" : color;
  return (
    <div className="bg-white/[0.03] rounded px-1.5 py-1">
      <div className="text-[7px] text-gray-600 uppercase tracking-wider">{label}</div>
      <div className="text-[11px] font-bold tabular-nums" style={{ color: barColor }}>{value}</div>
      <div className="h-0.5 bg-white/5 rounded-full overflow-hidden mt-0.5">
        <div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, pct)}%`, backgroundColor: barColor }} />
      </div>
    </div>
  );
}

function ProgressRow({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="flex items-center gap-1.5 text-[10px] font-mono">
      <span className="w-14 shrink-0 text-gray-500 truncate">{label}</span>
      <div className="flex-1 h-1 bg-white/5 rounded-full overflow-hidden">
        <div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, value * 100)}%`, backgroundColor: color, boxShadow: `0 0 3px ${color}44` }} />
      </div>
      <span className="w-6 text-right text-gray-500 tabular-nums">{(value * 100).toFixed(0)}%</span>
    </div>
  );
}

function MiniSection({ title, children, className = "", style }: { title: string; children: React.ReactNode; className?: string; style?: React.CSSProperties }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-1.5 border border-gray-700/50 relative overflow-hidden ${className}`} style={style}>
      <div className="absolute inset-0 grid-bg opacity-10" />
      <div className="relative z-10">
        <div className="text-[8px] text-gray-600 font-mono uppercase tracking-[0.15em] mb-1 flex items-center gap-2">
          {title}
          <div className="flex-1 h-px bg-gradient-to-r from-white/10 to-transparent" />
        </div>
        {children}
      </div>
    </div>
  );
}

function Ticker({ events }: { events: Array<{ source: string; type: string; target: string | null }> }) {
  const items = useMemo(() => events.slice(-8).map((e) => ({
    text: `[${e.source}] ${e.type}${e.target ? " → " + e.target : ""}`,
    color: COLORS[e.source] || "#6b7280",
  })), [events]);
  return (
    <div className="relative overflow-hidden border-t border-white/5 pt-1.5">
      {items.length > 0 ? (
        <div className="flex items-center gap-2 overflow-hidden whitespace-nowrap">
          {items.map((item, i) => (
            <span key={i} className="inline-flex items-center gap-1 text-[8px] font-mono">
              <span className="w-1 h-1 rounded-full inline-block shrink-0" style={{ backgroundColor: item.color }} />
              <span className="text-gray-600">{item.text}</span>
            </span>
          ))}
        </div>
      ) : (
        <div className="text-[9px] text-gray-600 font-mono text-center py-1">Awaiting signal...</div>
      )}
    </div>
  );
}

/* ─── Main ─── */
const SystemMonitor = memo(function SystemMonitor() {
  const storeMetrics = useCognitiveStore((s) => s.metrics);
  const status = useCognitiveStore((s) => s.status);
  const activity = useCognitiveStore((s) => s.activity);
  const connected = useCognitiveStore((s) => s.connected);
  const events = useCognitiveStore((s) => s.events);
  const cognitiveState = useCognitiveStore((s) => s.cognitiveState);
  const eventBus = useCognitiveStore((s) => s.eventBus);
  const processes = useCognitiveStore((s) => s.processes);

  const [cog, setCog] = useState<CogData | null>(null);
  const [procInfo, setProcInfo] = useState<any>(null);
  const [apiMetrics, setApiMetrics] = useState<any>(null);
  const fetchCog = useCallback(async () => {
    try {
      const res = await api("/api/v1/evolution");
      if (res.ok) {
        const d = await res.json();
        setCog({
          reasoning: d.reasoning || { total_operations: 0, recent_reasoning: [], reasoning_count_by_type: {} },
          simulation: d.simulation || { total_simulations: 0, recent_simulations: [] },
          autonomy: d.autonomy || { phase: "formation", autonomy_level: 0, maturity: 0, reliability: 0, allowed_modules: [], phase_transitions: [], reflective_insights: [], self_modification_count: 0 },
          exploration: d.exploration || { exploration_level: 0, curiosity_factor: 0, discovered_topics_count: 0, recent_discoveries: [] },
          progression: d.progression || { current: { knowledge_growth: 0, problem_solving: 0, adaptation_rate: 0, efficiency: 0, strategy_creation: 0, identity_development: 0, creativity: 0, composite: 0 }, growth_rate: 0 },
          self_model: d.self_model || { capabilities: {}, self_summary: "", transformation_count: 0 },
          goal_manager: d.goal_manager || { active_goals: [], completed_count: 0, highest_priority: null },
          world_model: d.world_model || { entity_count: 0, hypotheses_count: 0, confirmed_hypotheses: 0, event_count: 0, recent_entities: [] },
          curiosity_engine: d.curiosity_engine || { curiosity_score: 0, total_questions_generated: 0, active_gaps: 0, recent_questions: [] },
          motivation: d.motivation || { drives: {}, dominant_drive: "", dominant_value: 0, recent_decisions: [] },
          reflection: d.reflection || { total_reflections: 0, insights: [], last_reflection: null },
          knowledge_validation: d.knowledge_validation || { total_nodes: 0, status_distribution: {}, contradictions_total: 0, contradictions_unresolved: 0 },
          time_engine: d.time_engine || { total_tracked: 0, active_count: 0, average_frequency: 0 },
          experience_engine: d.experience_engine || { total_experiences: 0, average_evaluation: 0 },
          stability_engine: d.stability_engine || { stability: 1, recent_changes: 0 },
          maturity_engine: d.maturity_engine || { maturity_score: 0, factors: {}, can_transition: {} },
          truth_engine: d.truth_engine || { total_statements: 0, average_probability: 0 },
          coherence_engine: d.coherence_engine || { coherence: 1, contradictions_unresolved: 0 },
          system_state: d.system_state || {},
          reality_alignment: d.reality_alignment || {},
        });
      }
    } catch {}
  }, []);
  useEffect(() => { fetchCog(); const iv = setInterval(fetchCog, 8000); return () => clearInterval(iv); }, [fetchCog]);

  const fetchSysInfo = useCallback(async () => {
    try {
      const [piRes, mRes] = await Promise.all([
        api("/api/v1/system/process-info"),
        api("/metrics"),
      ]);
      if (piRes.ok) setProcInfo(await piRes.json());
      if (mRes.ok) setApiMetrics(await mRes.json());
    } catch {}
  }, []);
  useEffect(() => { fetchSysInfo(); const iv = setInterval(fetchSysInfo, 5000); return () => clearInterval(iv); }, [fetchSysInfo]);

  const statusColor = COLORS[status] || COLORS.idle;
  const phase = cognitiveState?.autonomy_phase || "formation";
  const phaseColor = phase === "reflective" ? "#a855f7" : phase === "evolutionary" ? "#22c55e" : phase === "assisted" ? "#eab308" : "#3b82f6";

  const evps = useMemo(() => {
    const recent = events.filter(e => Date.now() / 1000 - e.timestamp < 10);
    return (recent.length / 10).toFixed(1);
  }, [events]);

  const p = cog?.progression?.current;
  const a = cog?.autonomy;
  const wm = cog?.world_model;
  const gm = cog?.goal_manager;
  const ce = cog?.curiosity_engine;
  const mot = cog?.motivation;
  const se = cog?.stability_engine;
  const coe = cog?.coherence_engine;
  const me = cog?.maturity_engine;
  const kv = cog?.knowledge_validation;
  const sm = cog?.self_model;
  const re = cog?.reasoning;
  const si = cog?.simulation;
  const ex = cog?.exploration;
  const te = cog?.time_engine;
  const ee = cog?.experience_engine;
  const tr = cog?.truth_engine;
  const rf = cog?.reflection;
  const ss = cog?.system_state;
  const ral = cog?.reality_alignment;

  const uptime = useMemo(() => {
    const sec = ss?.uptime_seconds;
    if (sec != null && sec > 0) {
      const h = Math.floor(sec / 3600);
      const m = Math.floor((sec % 3600) / 60);
      const s = Math.floor(sec % 60);
      return h > 0 ? `${h}h ${String(m).padStart(2, "0")}m` : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    if (events.length < 2) return "—";
    const evSec = Math.floor(Date.now() / 1000 - (events[0]?.timestamp ?? Date.now() / 1000));
    const evM = Math.floor(evSec / 60);
    const evS = evSec % 60;
    return evM > 0 ? `${evM}m ${evS}s` : `${evS}s`;
  }, [ss, events]);

  const synthKnowledge = useMemo(() => Math.min(1,
    (storeMetrics.concepts / 500) * 0.3 + (storeMetrics.connections / 3000) * 0.3 +
    (storeMetrics.neurons / 200) * 0.2 + storeMetrics.confidence * 0.2
  ), [storeMetrics]);

  const synthDoubt = useMemo(() => {
    const c = storeMetrics.confidence || 0.5;
    const s = se?.stability || coe?.coherence || 0.5;
    return Math.min(1, Math.max(0, 1 - (c * 0.6 + s * 0.4)));
  }, [storeMetrics, se, coe]);

  const synthChange = useMemo(() => {
    if (storeMetrics.change_rate) return storeMetrics.change_rate;
    const rates = [p?.adaptation_rate ?? 0, cog?.progression?.growth_rate ?? 0, p?.composite ? p.composite * 0.3 : 0];
    return rates.reduce((a, b) => a + b, 0) / rates.length;
  }, [storeMetrics, p, cog]);

  const dm = useMemo(() => ({
    confidence: storeMetrics.confidence,
    curiosity: storeMetrics.curiosity || ce?.curiosity_score || cognitiveState?.curiosity_score || 0,
    autonomy_level: storeMetrics.autonomy_level || a?.autonomy_level || cognitiveState?.autonomy_level || 0,
    identity_stability: storeMetrics.identity_stability || se?.stability || cognitiveState?.identity_stability || 0,
    knowledge_growth: storeMetrics.knowledge_growth || p?.knowledge_growth || cognitiveState?.knowledge_growth || synthKnowledge || 0,
    change_rate: synthChange,
    events: storeMetrics.events,
    concepts: storeMetrics.concepts,
    neurons: storeMetrics.neurons,
    connections: storeMetrics.connections,
    interactions: storeMetrics.interactions,
    memory_size: storeMetrics.memory_size,
    goals: storeMetrics.goals,
    completed_goals: storeMetrics.completed_goals,
    doubt: storeMetrics.doubt || synthDoubt,
  }), [storeMetrics, ce, a, se, p, cognitiveState, synthKnowledge, synthDoubt, synthChange]);

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 h-full overflow-y-auto scrollbar-thin" style={{ background: "radial-gradient(ellipse at 50% 0%, rgba(0,212,170,0.03) 0%, transparent 70%)" }}>
      <div className="fixed inset-0 pointer-events-none z-50" style={{ background: "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(0,0,0,0.03) 2px, rgba(0,0,0,0.03) 4px)" }} />
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-rose-500 to-red-600 flex items-center justify-center text-sm font-bold">S</div>
          <div>
            <h1 className="text-xl font-bold">System Monitor</h1>
            <p className="text-xs text-gray-400">Runtime Health &mdash; Resources</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"}`} />
        <span className="text-gray-400">{connected ? "Live" : "Offline"}</span>
        <button onClick={() => { fetchCog(); fetchSysInfo(); }} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>
      <div className="p-1.5 space-y-1 h-full flex flex-col">
        {/* ── HUD ── */}
        <div className="scan-line bg-gray-800/40 rounded-lg px-2 py-0.5 border border-gray-700/50 relative overflow-hidden shrink-0">
          <div className="absolute inset-0" style={{ background: "linear-gradient(90deg, rgba(0,212,170,0.03) 0%, transparent 50%, rgba(124,58,237,0.03) 100%)" }} />
          <div className="absolute inset-0 grid-bg opacity-20" />
          <div className="relative z-10 flex items-center justify-between gap-2 text-[10px] font-mono">
            <div className="flex items-center gap-2">
              <div className="relative w-6 h-6 flex items-center justify-center">
                <svg width="24" height="24" viewBox="0 0 24 24" className="absolute hud-ring" style={{ animationDuration: "6s" }}>
                  <circle cx="12" cy="12" r="9" fill="none" stroke={statusColor} strokeWidth="0.7" strokeDasharray="2 2" opacity="0.35" />
                  <circle cx="12" cy="12" r="7" fill="none" stroke={statusColor} strokeWidth="0.3" opacity="0.2" />
                </svg>
                <span className="relative w-1.5 h-1.5 rounded-full" style={{ backgroundColor: statusColor, boxShadow: `0 0 8px ${statusColor}` }} />
              </div>
              <span className="tracking-[0.2em] text-[11px] font-bold uppercase" style={{ color: statusColor }}>{status}</span>
              <span className="px-1.5 py-0.5 rounded text-[7px] uppercase tracking-wider border" style={{ color: phaseColor, borderColor: `${phaseColor}44`, backgroundColor: `${phaseColor}11` }}>{phase}</span>
            </div>
            <div className="hidden md:flex items-center gap-3">
              <div className="flex items-end gap-[2px] h-3">
                {["confidence","curiosity","autonomy_level","identity_stability","knowledge_growth"].map((k, i) => (
                  <div key={k} className="w-[3px] rounded-full transition-all duration-500" style={{ height: `${Math.max(3, (dm as any)[k] * 18)}px`, backgroundColor: ["#22c55e","#a855f7","#3b82f6","#14b8a6","#f59e0b"][i], opacity: 0.6 }} />
                ))}
              </div>
              <span className="text-gray-600">{fmt(storeMetrics.neurons)}N · {fmt(storeMetrics.connections)}C</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1">
                <span className="relative flex h-1.5 w-1.5">
                  {connected && <span className="absolute inline-flex h-full w-full rounded-full bg-green-500/40 hud-ping" />}
                  <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${connected ? "bg-green-500" : "bg-red-500"}`} />
                </span>
                <span className={connected ? "text-green-500" : "text-red-500"}>{connected ? "LIVE" : "OFF"}</span>
              </div>
              <span className="text-gray-600 tabular-nums">UP {uptime}</span>
              {activity !== "idle" && <span className="text-gray-600 truncate max-w-[140px] hidden lg:inline">{activity}</span>}
            </div>
          </div>
        </div>

        {/* ── body: flex column ── */}
        <div className="flex-1 flex flex-col gap-1.5 min-h-0 overflow-y-auto overflow-x-hidden">
          {/* ── main content grid ── */}
          <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-1.5 min-h-0">
            {/* ── col 1: Neural + Core ── */}
            <div className="lg:col-span-3 flex flex-col gap-1.5 min-h-0">
            <MiniSection title="Neural Core" className="flex-1 flex flex-col min-h-0">
              <div className="flex-1 min-h-0"><NeuralViz metrics={dm as unknown as Record<string, number>} /></div>
            </MiniSection>
            <MiniSection title="Core Metrics">
              <div className="grid grid-cols-6 gap-0.5 place-items-center">
                {[
                  { key: "confidence", label: "Fitness", value: dm.confidence * 100, color: "#22c55e" },
                  { key: "curiosity", label: "Curiosity", value: dm.curiosity * 100, color: "#a855f7" },
                  { key: "autonomy_level", label: "Autonomy", value: dm.autonomy_level * 100, color: "#3b82f6" },
                  { key: "identity_stability", label: "Stability", value: dm.identity_stability * 100, color: "#14b8a6" },
                  { key: "knowledge_growth", label: "Knowledge", value: dm.knowledge_growth * 100, color: "#f59e0b" },
                  { key: "change_rate", label: "Change", value: dm.change_rate * 100, color: "#ec4899" },
                ].map((m) => <ArcGauge key={m.key} value={m.value} color={m.color} label={m.label} size={30} />)}
              </div>
            </MiniSection>
            <MiniSection title="API Performance">
              {apiMetrics ? (
                <div className="space-y-1 max-h-[96px] overflow-y-auto scrollbar-thin">
                  <div className="grid grid-cols-4 gap-1 text-[9px] font-mono">
                    <div className="bg-white/[0.03] rounded px-1.5 py-1">
                      <div className="text-[7px] text-gray-600 uppercase tracking-wider">Requests</div>
                      <div className="text-[11px] font-bold text-blue-400 tabular-nums">{fmt(apiMetrics.total_requests ?? 0)}</div>
                    </div>
                    <div className="bg-white/[0.03] rounded px-1.5 py-1">
                      <div className="text-[7px] text-gray-600 uppercase tracking-wider">Avg Latency</div>
                      <div className="text-[11px] font-bold tabular-nums" style={{ color: (apiMetrics.avg_duration_ms ?? 0) > 500 ? "#ef4444" : "#22c55e" }}>
                        {apiMetrics.avg_duration_ms != null ? `${apiMetrics.avg_duration_ms.toFixed(0)}ms` : "—"}
                      </div>
                    </div>
                    <div className="bg-white/[0.03] rounded px-1.5 py-1">
                      <div className="text-[7px] text-gray-600 uppercase tracking-wider">P95</div>
                      <div className="text-[11px] font-bold tabular-nums" style={{ color: (apiMetrics.p95_duration_ms ?? 0) > 1000 ? "#ef4444" : "#f59e0b" }}>
                        {apiMetrics.p95_duration_ms != null ? `${apiMetrics.p95_duration_ms.toFixed(0)}ms` : "—"}
                      </div>
                    </div>
                    <div className="bg-white/[0.03] rounded px-1.5 py-1">
                      <div className="text-[7px] text-gray-600 uppercase tracking-wider">Cache Hit</div>
                      <div className="text-[11px] font-bold text-green-400 tabular-nums">
                        {apiMetrics.cache?.hit_rate != null ? `${(apiMetrics.cache.hit_rate * 100).toFixed(0)}%` : "—"}
                      </div>
                    </div>
                  </div>
                  {apiMetrics.embedding && (
                    <div className="grid grid-cols-3 gap-1 text-[9px] font-mono">
                      <div className="bg-white/[0.02] rounded px-1 py-0.5">
                        <span className="text-gray-600">Embeddings</span>
                        <div className="text-cyan-400">{fmt(apiMetrics.embedding.count ?? 0)}</div>
                      </div>
                      <div className="bg-white/[0.02] rounded px-1 py-0.5">
                        <span className="text-gray-600">Embed Avg</span>
                        <div className="text-cyan-400">{apiMetrics.embedding.avg_ms != null ? `${apiMetrics.embedding.avg_ms.toFixed(0)}ms` : "—"}</div>
                      </div>
                      <div className="bg-white/[0.02] rounded px-1 py-0.5">
                        <span className="text-gray-600">Cache H/M</span>
                        <div className="text-cyan-400">{apiMetrics.cache?.hits ?? 0}/{apiMetrics.cache?.misses ?? 0}</div>
                      </div>
                    </div>
                  )}
                  {apiMetrics.slowest_paths && apiMetrics.slowest_paths.length > 0 && (
                    <div className="space-y-[1px] max-h-[36px] overflow-y-auto scrollbar-thin">
                      {apiMetrics.slowest_paths.slice(0, 2).map(([path, avgMs, count]: [string, number, number], i: number) => (
                        <div key={i} className="flex items-center gap-1.5 text-[8px] font-mono bg-white/[0.02] rounded px-1.5 py-0.5">
                          <span className="text-gray-500 truncate flex-1">{path}</span>
                          <span className="text-yellow-400 tabular-nums">{avgMs.toFixed(0)}ms</span>
                          <span className="text-gray-600 tabular-nums">×{count}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {apiMetrics.status_codes && (
                    <div className="flex flex-wrap gap-1 text-[8px] font-mono">
                      {Object.entries(apiMetrics.status_codes).sort(([a], [b]) => a.localeCompare(b)).slice(0, 5).map(([code, count]) => (
                        <span key={code} className={`px-1 py-0.5 rounded ${code.startsWith("2") ? "bg-green-500/10 text-green-400" : code.startsWith("4") ? "bg-yellow-500/10 text-yellow-400" : "bg-red-500/10 text-red-400"}`}>
                          {code}: {count as number}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-[9px] text-gray-600 font-mono text-center py-1">Loading...</div>
              )}
            </MiniSection>
          </div>

          {/* ── col 2: Live + Reasoning/Sim ── */}
          <div className="lg:col-span-3 flex flex-col gap-1.5 min-h-0">
            <MiniSection title={`Self Model · ${sm?.transformation_count ?? 0} transforms`}>
              {sm?.self_summary ? (
                <div className="text-[10px] text-gray-500 font-mono leading-relaxed line-clamp-1">"{sm.self_summary.slice(0, 80)}"</div>
              ) : (
                <div className="text-[9px] text-gray-600 font-mono">—</div>
              )}
              {sm?.capabilities && Object.keys(sm.capabilities).length > 0 && (
                <div className="flex flex-wrap gap-1 mt-1">
                  {Object.entries(sm.capabilities).slice(0, 5).map(([cap, val]) => (
                    <span key={cap} className="text-[7px] font-mono px-1 py-0.5 rounded bg-white/[0.03] text-gray-500">{cap}: {(val * 100).toFixed(0)}%</span>
                  ))}
                </div>
              )}
            </MiniSection>
            <MiniSection title={`Live Metrics · ${evps} evt/s`}>
              <div className="grid grid-cols-3 gap-1">
                <HudMetric label="Neurons" value={fmt(storeMetrics.neurons)} color="#22c55e" />
                <HudMetric label="Connections" value={fmt(storeMetrics.connections)} color="#3b82f6" />
                <HudMetric label="Concepts" value={fmt(storeMetrics.concepts)} color="#a855f7" />
                <HudMetric label="Memory" value={fmt(storeMetrics.memory_size)} color="#14b8a6" />
                <HudMetric label="Goals" value={String(storeMetrics.goals)} color="#ec4899" sub={`${storeMetrics.completed_goals} done`} />
                <HudMetric label="Doubt" value={(dm.doubt * 100).toFixed(0) + "%"} color="#ef4444" />
              </div>
            </MiniSection>
            <MiniSection title={`Reasoning · ${re?.total_operations ?? 0} ops`}>
              <div className="flex gap-1 text-[10px] font-mono text-gray-500 mb-0.5">
                <span>Sim: {si?.total_simulations ?? 0}</span>
                <span className="text-gray-600">·</span>
                <span>Refl: {rf?.total_reflections ?? 0}</span>
                <span className="text-gray-600">·</span>
                <span>SelfMod: {a?.self_modification_count ?? 0}</span>
              </div>
              {re?.recent_reasoning && re.recent_reasoning.length > 0 && (
                <div className="space-y-[1px] max-h-[36px] overflow-y-auto scrollbar-thin">
                  {re.recent_reasoning.slice(-3).reverse().map((r, i) => (
                    <div key={i} className="flex items-center gap-1 text-[9px] font-mono bg-white/[0.02] rounded px-1.5 py-0.5">
                      <span className={`shrink-0 px-1 rounded ${r.type === "deduction" ? "text-blue-400" : r.type === "induction" ? "text-green-400" : "text-yellow-400"}`}>{r.type[0]}</span>
                      <span className="text-gray-500 truncate text-[9px]">{r.conclusion.slice(0, 55)}</span>
                    </div>
                  ))}
                </div>
              )}
            </MiniSection>
            <MiniSection title={`Progression · ${(synthChange * 100).toFixed(1)}%/s`}>
              {p ? (
              <div className="space-y-0.5">
                <ProgressRow label="Knowledge" value={dm.knowledge_growth} color="#22c55e" />
                <ProgressRow label="Problem Solving" value={p.problem_solving} color="#3b82f6" />
                <ProgressRow label="Adaptation" value={p.adaptation_rate} color="#a855f7" />
                <ProgressRow label="Efficiency" value={p.efficiency} color="#14b8a6" />
                <ProgressRow label="Strategy" value={p.strategy_creation} color="#f59e0b" />
                <ProgressRow label="Identity" value={p.identity_development} color="#ec4899" />
                <ProgressRow label="Creativity" value={p.creativity} color="#eab308" />
              </div>
              ) : (
              <div className="text-[9px] text-gray-600 font-mono">—</div>
              )}
              <div className="mt-0.5 text-[10px] text-gray-500 font-mono">Composite: <span className="text-primary font-bold">{(p ? p.composite : dm.knowledge_growth) * 100 | 0}%</span></div>
            </MiniSection>
            <MiniSection title="Curiosity & Exploration">
              <div className="grid grid-cols-3 gap-1 text-[9px] font-mono mb-0.5">
                <div className="bg-white/[0.03] rounded px-1 py-1 text-center"><span className="text-gray-500">Curiosity</span><div className="font-bold" style={{ color: "#a855f7", fontSize: 13 }}>{(dm.curiosity * 100).toFixed(0)}%</div></div>
                <div className="bg-white/[0.03] rounded px-1 py-1 text-center"><span className="text-gray-500">Gaps</span><div className="text-white font-bold" style={{ fontSize: 13 }}>{ce?.active_gaps ?? 0}</div></div>
                <div className="bg-white/[0.03] rounded px-1 py-1 text-center"><span className="text-gray-500">Q Asked</span><div className="text-white font-bold" style={{ fontSize: 13 }}>{ce?.total_questions_generated ?? 0}</div></div>
              </div>
              {ex?.recent_discoveries && ex.recent_discoveries.length > 0 && (
                <div className="max-h-[22px] overflow-y-auto scrollbar-thin">
                  {ex.recent_discoveries.slice(-2).map((d, i) => (
                    <div key={i} className="text-[8px] text-gray-500 font-mono truncate">△ {d.slice(0, 60)}</div>
                  ))}
                </div>
              )}
              {ce?.recent_questions && ce.recent_questions.length > 0 && (
                <div className="max-h-[22px] overflow-y-auto scrollbar-thin">
                  {ce.recent_questions.slice(-2).map((q, i) => (
                    <div key={i} className="text-[8px] text-gray-600 font-mono truncate">? {q.slice(0, 60)}</div>
                  ))}
                </div>
              )}
            </MiniSection>
            <MiniSection title={`Processes · ${processes ? Object.values(processes).filter(p => p.active).length : 0} active`} className="flex-1">
              {processes && Object.keys(processes).length > 0 ? (
              <div className="space-y-[1px] max-h-[72px] overflow-y-auto scrollbar-thin">
                {Object.entries(processes).slice(0, 4).map(([name, proc]) => (
                  <div key={name} className="flex items-center gap-1.5 text-[9px] font-mono">
                    <span className={`w-1 h-1 rounded-full shrink-0 ${proc.active ? "bg-green-400" : "bg-gray-600"}`} />
                    <span className={`truncate flex-1 ${proc.active ? "text-gray-400" : "text-gray-600"}`}>{name.slice(0, 20)}</span>
                    <div className="w-12 h-1 bg-white/5 rounded-full overflow-hidden">
                      <div className={`h-full rounded-full transition-all duration-500 ${proc.active ? "bg-green-400" : "bg-gray-600"}`} style={{ width: `${(proc.progress ?? 0) * 100}%` }} />
                    </div>
                    <span className="w-6 text-right text-gray-600 tabular-nums">{((proc.progress ?? 0) * 100).toFixed(0)}%</span>
                  </div>
                ))}
              </div>
              ) : (
              <div className="text-[9px] text-gray-600 font-mono">No active processes</div>
              )}
            </MiniSection>
          </div>

          {/* ── col 3: Goals + Maturity + Stability ── */}
          <div className="lg:col-span-3 flex flex-col gap-1.5 min-h-0">
            <MiniSection title="Goals & World">
              <div className="grid grid-cols-2 gap-1 text-[9px] font-mono mb-0.5">
                <div className="bg-white/[0.03] rounded px-1.5 py-1"><span className="text-gray-600">Goals</span><div className="text-primary font-bold text-xs">{gm?.active_goals?.length ?? 0}</div></div>
                <div className="bg-white/[0.03] rounded px-1.5 py-1"><span className="text-gray-600">Done</span><div className="text-green-400 font-bold text-xs">{gm?.completed_count ?? 0}</div></div>
                <div className="bg-white/[0.03] rounded px-1.5 py-1"><span className="text-gray-600">Entities</span><div className="text-white font-bold text-xs">{wm?.entity_count ?? 0}</div></div>
                <div className="bg-white/[0.03] rounded px-1.5 py-1"><span className="text-gray-600">Hypoth</span><div className="text-yellow-400 font-bold text-xs">{wm?.hypotheses_count ?? 0}</div></div>
              </div>
              {gm?.active_goals && gm.active_goals.length > 0 && (
                <div className="space-y-[1px] max-h-[24px] overflow-y-auto scrollbar-thin">
                  {gm.active_goals.slice(0, 1).map((g) => (
                    <div key={g.id} className="flex items-center gap-1.5 text-[9px] font-mono bg-white/[0.02] rounded px-1.5 py-0.5">
                      <span className="text-gray-500 truncate flex-1">{g.description.slice(0, 30)}</span>
                      <div className="w-10 h-1 bg-white/5 rounded-full overflow-hidden"><div className="h-full rounded-full bg-primary transition-all" style={{ width: `${g.progress * 100}%` }} /></div>
                    </div>
                  ))}
                </div>
              )}
            </MiniSection>
            <MiniSection title={`Maturity · ${me ? (me.maturity_score * 100).toFixed(0) : "—"}%`}>
              <div className="grid grid-cols-3 gap-1 text-[9px] font-mono">
                {me?.factors && Object.entries(me.factors).slice(0, 6).map(([k, v]) => (
                  <div key={k} className="bg-white/[0.02] rounded px-1 py-0.5"><span className="text-gray-600">{k.slice(0, 6)}</span><div className="text-gray-400">{((v ?? 0) * 100).toFixed(0)}%</div></div>
                ))}
              </div>
            </MiniSection>
            <MiniSection title="Stability & Coherence">
              <div className="grid grid-cols-2 gap-1 text-[9px] font-mono">
                <div className="bg-white/[0.03] rounded px-1 py-0.5"><span className="text-gray-600">Stability</span><div className={`font-bold ${(se?.stability ?? 1) > 0.6 ? "text-green-400" : "text-yellow-400"}`}>{((se?.stability ?? 1) * 100).toFixed(0)}%</div></div>
                <div className="bg-white/[0.03] rounded px-1 py-0.5"><span className="text-gray-600">Changes</span><div className="text-white font-bold">{se?.recent_changes ?? 0}</div></div>
                <div className="bg-white/[0.03] rounded px-1 py-0.5"><span className="text-gray-600">Coherence</span><div className={`font-bold ${(coe?.coherence ?? 1) > 0.6 ? "text-green-400" : "text-yellow-400"}`}>{((coe?.coherence ?? 1) * 100).toFixed(0)}%</div></div>
                <div className="bg-white/[0.03] rounded px-1 py-0.5"><span className="text-gray-600">Contradict</span><div className="text-red-400 font-bold">{coe?.contradictions_unresolved ?? 0}</div></div>
              </div>
            </MiniSection>
            <div className="flex gap-1.5">
              <div className="flex-1 min-w-0">
                <div className="max-h-[60px] overflow-y-auto scrollbar-thin">
                  <TransparencyPanel />
                </div>
              </div>
              <MiniSection title={`Event Bus · ${eventBus?.subscribers ?? 0} subs`} className="flex-1">
                {eventBus?.sources ? (
                  <div className="space-y-[1px] max-h-[84px] overflow-y-auto scrollbar-thin">
                    {Object.entries(eventBus.sources).sort(([, a], [, b]) => b - a).slice(0, 7).map(([src, count]) => {
                      const maxC = Math.max(...Object.values(eventBus.sources));
                      const w = Math.max(2, (count / maxC) * 100);
                      const c = COLORS[src] || "#6b7280";
                      return (
                        <div key={src} className="flex items-center gap-1.5 text-[9px] font-mono">
                          <span className="w-12 truncate text-gray-500 shrink-0">{src}</span>
                          <div className="flex-1 h-1 bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full rounded-full transition-all duration-500" style={{ width: `${w}%`, backgroundColor: c, boxShadow: `0 0 3px ${c}44` }} />
                          </div>
                          <span className="w-4 text-right text-gray-500 tabular-nums">{count}</span>
                        </div>
                      );
                    })}
                  </div>
                ) : <div className="text-[9px] text-gray-600 font-mono text-center py-1">Bus offline</div>}
              </MiniSection>
            </div>
            <MiniSection title={`Telemetry · ${events.length} evts`}>
              <div className="grid grid-cols-4 gap-1 text-[9px] font-mono">
                {[
                  ["Events/s", evps, "#3b82f6"],
                  ["N. Density", storeMetrics.neurons > 0 ? (storeMetrics.connections / storeMetrics.neurons).toFixed(1) : "—", "#a855f7"],
                  ["Maturity", me ? ((me.maturity_score ?? 0) * 100).toFixed(0) + "%" : "—", "#f59e0b"],
                  ["Knowledge", (synthKnowledge * 100).toFixed(0) + "%", "#22c55e"],
                  ["Alignment", ral?.state ? ((ral.state.alignment_score ?? 0) * 100).toFixed(0) + "%" : "—", "#22d3ee"],
                  ["Experiences", String(ee?.total_experiences ?? 0), "#ec4899"],
                  ["Questions", String(ss?.total_questions ?? 0), "#eab308"],
                  ["Contradictions", String(coe?.contradictions_unresolved ?? 0), "#ef4444"],
                  ["Coherence", coe ? ((coe.coherence ?? 1) * 100).toFixed(0) + "%" : "—", "#a855f7"],
                  ["Know. Nodes", String(kv?.total_nodes ?? 0), "#06b6d4"],
                  ["Time Tracked", String(te?.total_tracked ?? 0), "#84cc16"],
                  ["Active", String(te?.active_count ?? 0), "#22d3ee"],
                  ["Answers", String(ss?.total_answers ?? 0), "#84cc16"],
                  ["Avg Conf", ss?.average_confidence ? (ss.average_confidence * 100).toFixed(0) + "%" : "—", "#f59e0b"],
                  ["Discoveries", String(ex?.discovered_topics_count ?? 0), "#14b8a6"],
                  ["Truth Stmts", String(tr?.total_statements ?? 0), "#eab308"],
                ].map(([l, v, c]) => (
<div key={l} className="bg-white/[0.02] rounded px-1 py-0.5">
                      <div className="text-[7px] text-gray-600 uppercase tracking-wider">{l}</div>
                      <div className="text-[10px] font-bold tabular-nums" style={{ color: c as any }}>{v}</div>
                    </div>
                ))}
              </div>
            </MiniSection>
            <MiniSection title="Recent Events">
              <div className="space-y-[1px] max-h-[48px] overflow-y-auto scrollbar-thin">
                {events.slice(-6).reverse().map((e, i) => (
                  <div key={i} className="flex items-center gap-1.5 text-[9px] font-mono bg-white/[0.02] rounded px-1.5 py-0.5">
                    <span className="w-1 h-1 rounded-full shrink-0" style={{ backgroundColor: COLORS[e.source] || "#6b7280" }} />
                    <span className="text-gray-600 w-8 shrink-0 tabular-nums">{(Date.now() / 1000 - e.timestamp).toFixed(0)}s</span>
                    <span className="text-gray-500 w-10 shrink-0 truncate">{e.source}</span>
                    <span className="text-gray-400 truncate">{e.type}{e.target ? " → " + e.target : ""}</span>
                  </div>
                ))}
              </div>
            </MiniSection>
            <MiniSection title={`Drives · ${mot?.dominant_drive ? mot.dominant_drive.replace(/_/g, " ") : "idle"}`} className="flex-1">
              {mot?.drives && Object.keys(mot.drives).length > 0 ? (
              <div className="space-y-[1px]">
                {Object.entries(mot.drives).slice(0, 4).map(([drive, val]) => {
                  const driveColor = drive === "knowledge_acquisition" ? "#3b82f6" : drive === "error_reduction" ? "#ef4444" : drive === "exploration" ? "#eab308" : drive === "coherence" ? "#a855f7" : "#6b7280";
                  return (
                    <div key={drive} className="flex items-center gap-1.5 text-[9px] font-mono">
                      <span className="w-14 truncate text-gray-500 shrink-0">{drive.replace(/_/g, " ")}</span>
                      <div className="flex-1 h-1 bg-white/5 rounded-full overflow-hidden">
                        <div className="h-full rounded-full transition-all duration-500" style={{ width: `${val * 100}%`, backgroundColor: driveColor, boxShadow: `0 0 3px ${driveColor}44` }} />
                      </div>
                      <span className="w-6 text-right text-gray-500 tabular-nums">{(val * 100).toFixed(0)}%</span>
                    </div>
                  );
                })}
              </div>
              ) : (
              <div className="text-[9px] text-gray-600 font-mono">No drives active</div>
              )}
            </MiniSection>
            <MiniSection title="System Resources">
              {procInfo ? (
                <div className="grid grid-cols-2 gap-1 text-[9px] font-mono">
                  <ResourceTile label="CPU" value={procInfo.cpu_percent != null ? `${procInfo.cpu_percent.toFixed(1)}%` : "—"} pct={procInfo.cpu_percent ?? 0} color="#22c55e" />
                  <ResourceTile label="RAM Sys" value={procInfo.system_used_ram_pct != null ? `${procInfo.system_used_ram_pct.toFixed(0)}%` : "—"} pct={procInfo.system_used_ram_pct ?? 0} color="#a855f7" />
                  <ResourceTile label="RAM Proc" value={procInfo.rss_mb != null ? `${procInfo.rss_mb} MB` : "—"} pct={procInfo.rss_mb != null && procInfo.system_total_ram_mb ? (procInfo.rss_mb / procInfo.system_total_ram_mb) * 100 : 0} color="#3b82f6" />
                  <ResourceTile label="Disk" value={procInfo.disk_percent != null ? `${procInfo.disk_percent}%` : "—"} pct={procInfo.disk_percent ?? 0} color="#14b8a6" />
                </div>
              ) : (
                <div className="text-[9px] text-gray-600 font-mono text-center py-1">Loading...</div>
              )}
            </MiniSection>
          </div>

          {/* ── col 4: Neural Network ── */}
          <div className="lg:col-span-3 flex flex-col gap-1.5 min-h-0">
            <div className="bg-gray-800/40 rounded-lg p-1.5 border border-gray-700/50 relative overflow-hidden min-h-0 flex-1">
              <div className="flex items-center justify-between px-2 py-1 border-b border-white/5">
                <span className="text-[8px] font-semibold text-primary">Neural Network</span>
                <span className="text-[7px] text-gray-600">D3-force · Live</span>
              </div>
              <div className="h-[calc(100%-26px)]">
                <NetworkGraph />
              </div>
            </div>
          </div>
          </div>{/* end main content grid */}

        <Ticker events={events as Array<{ source: string; type: string; target: string | null }>} />
        </div>{/* end body flex-col */}
      </div>
    </div>
  );
});

export default SystemMonitor;
