import React, { memo, useMemo, useState, useEffect, useCallback } from "react";
import { readable } from "../lib/color";
import { useCognitiveStore } from "../stores/cognitiveStore";
import { api } from "../lib/api";
import NetworkGraph from "./NetworkGraph";
import TransparencyPanel from "./TransparencyPanel";
import { visibleInterval } from "../lib/polling";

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
  const labels = ["Fiducia", "Curiosità", "Autonomia", "Stabilità", "Conoscenza", "Cambiamento"];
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
const pct = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? "—" : `${Math.round(v * 100)}%`);

function Card({ title, right, children, className = "" }: { title: string; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-gray-700/50 bg-gray-800/40 p-3 min-w-0 ${className}`}>
      <header className="mb-2.5 flex items-center gap-2">
        <h2 className="text-2xs font-semibold uppercase tracking-wider text-gray-400">{title}</h2>
        {right != null && <span className="ml-auto text-2xs font-mono text-gray-500 tabular-nums">{right}</span>}
      </header>
      {children}
    </section>
  );
}

function Stat({ label, value, color, sub }: { label: string; value: React.ReactNode; color?: string; sub?: string }) {
  return (
    <div className="rounded-lg bg-white/[0.03] border border-white/5 px-2.5 py-2 min-w-0">
      <div className="text-2xs text-gray-500 truncate">{label}</div>
      <div className="text-lg font-semibold font-mono tabular-nums leading-tight truncate" style={color ? { color: readable(color) } : undefined}>{value}</div>
      {sub && <div className="text-2xs text-gray-500 truncate">{sub}</div>}
    </div>
  );
}

function ArcGauge({ value, color, label, size = 56 }: { value: number | null; color: string; label: string; size?: number }) {
  const r = 15;
  const circ = 2 * Math.PI * r;
  const v = value == null ? 0 : Math.max(0, Math.min(100, value));
  return (
    <div className="flex flex-col items-center gap-1">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox="0 0 38 38">
          <circle cx={19} cy={19} r={r} fill="none" stroke="currentColor" className="text-gray-700/60" strokeWidth="3" />
          <circle cx={19} cy={19} r={r} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round"
            strokeDasharray={circ} strokeDashoffset={circ - (v / 100) * circ}
            transform="rotate(-90 19 19)" className="transition-all duration-700 ease-out" />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="text-xs font-semibold font-mono tabular-nums" style={{ color: readable(color) }}>{value == null ? "—" : `${Math.round(v)}%`}</span>
        </div>
      </div>
      <span className="text-2xs text-gray-500">{label}</span>
    </div>
  );
}

function ResourceTile({ label, value, pct: p, color }: { label: string; value: string; pct: number; color: string }) {
  const barColor = p > 80 ? "#ef4444" : p > 50 ? "#f59e0b" : color;
  return (
    <div className="rounded-lg bg-white/[0.03] border border-white/5 px-2.5 py-2">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-2xs text-gray-500">{label}</span>
        <span className="text-sm font-semibold font-mono tabular-nums" style={{ color: readable(barColor) }}>{value}</span>
      </div>
      <div className="mt-1.5 h-1 rounded-full bg-white/5 overflow-hidden">
        <div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, p)}%`, backgroundColor: barColor }} />
      </div>
    </div>
  );
}

function ProgressRow({ label, value, color }: { label: string; value: number | null; color: string }) {
  return (
    <div className="flex items-center gap-2 text-2xs">
      <span className="w-28 shrink-0 text-gray-400 truncate">{label}</span>
      <div className="flex-1 h-1.5 rounded-full bg-white/5 overflow-hidden">
        <div className="h-full rounded-full transition-all duration-700" style={{ width: `${Math.min(100, (value ?? 0) * 100)}%`, backgroundColor: color }} />
      </div>
      <span className="w-10 text-right font-mono text-gray-400 tabular-nums">{pct(value)}</span>
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <div className="py-2 text-center text-2xs text-gray-500">{children}</div>;
}

function Ticker({ events }: { events: Array<{ source: string; type: string; target: string | null }> }) {
  const items = useMemo(() => events.slice(-8).map((e) => ({
    text: `[${e.source}] ${e.type}${e.target ? " → " + e.target : ""}`,
    color: COLORS[e.source] || "#6b7280",
  })), [events]);
  return (
    <div className="flex items-center gap-3 overflow-hidden whitespace-nowrap rounded-lg border border-gray-700/50 bg-gray-800/30 px-3 py-1.5">
      {items.length > 0 ? items.map((item, i) => (
        <span key={i} className="inline-flex items-center gap-1.5 text-2xs font-mono text-gray-500">
          <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: item.color }} />
          {item.text}
        </span>
      )) : <span className="text-2xs text-gray-500">In attesa di eventi…</span>}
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
  useEffect(() => { fetchCog(); const iv = visibleInterval(fetchCog, 8000); return () => clearInterval(iv); }, [fetchCog]);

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
  useEffect(() => { fetchSysInfo(); const iv = visibleInterval(fetchSysInfo, 5000); return () => clearInterval(iv); }, [fetchSysInfo]);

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

  // Only measured values: a missing one is shown as "—", never estimated here.
  const num = (...vals: Array<number | null | undefined>) => {
    for (const v of vals) if (typeof v === "number" && !Number.isNaN(v) && v !== 0) return v;
    return null;
  };
  const dm = useMemo(() => ({
    confidence: num(storeMetrics.confidence, ss?.average_confidence),
    curiosity: num(storeMetrics.curiosity, ce?.curiosity_score, cognitiveState?.curiosity_score),
    autonomy_level: num(storeMetrics.autonomy_level, a?.autonomy_level, cognitiveState?.autonomy_level),
    identity_stability: num(storeMetrics.identity_stability, se?.stability, cognitiveState?.identity_stability),
    knowledge_growth: num(storeMetrics.knowledge_growth, p?.knowledge_growth, cognitiveState?.knowledge_growth),
    change_rate: num(storeMetrics.change_rate, ss?.change_rate),
    doubt: num(storeMetrics.doubt, ss?.average_doubt),
  }), [storeMetrics, ce, a, se, p, ss, cognitiveState]);
  const radar = useMemo(() => Object.fromEntries(Object.entries(dm).map(([k, v]) => [k, v ?? 0])), [dm]);

  const neurons = storeMetrics.neurons || ss?.neuron_count || 0;
  const connections = storeMetrics.connections || ss?.connection_count || 0;
  const activeProcs = processes ? Object.values(processes).filter((x) => x.active).length : 0;

  const gauges = [
    { key: "confidence", label: "Fiducia", color: "#22c55e" },
    { key: "curiosity", label: "Curiosità", color: "#a855f7" },
    { key: "autonomy_level", label: "Autonomia", color: "#3b82f6" },
    { key: "identity_stability", label: "Stabilità", color: "#14b8a6" },
    { key: "knowledge_growth", label: "Conoscenza", color: "#f59e0b" },
    { key: "change_rate", label: "Cambiamento", color: "#ec4899" },
  ] as const;

  return (
    <div className="h-full overflow-y-auto scrollbar-thin bg-gray-900 text-white">
      <div className="mx-auto max-w-[1600px] space-y-4 p-4 md:p-6">
        {/* ── Header ── */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-rose-500 to-red-600 text-sm font-bold text-white">S</div>
          <div className="min-w-0">
            <h1 className="text-xl font-bold leading-tight">System Monitor</h1>
            <p className="text-xs text-gray-400">Salute del runtime, risorse e attività cognitiva</p>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1" style={{ color: readable(statusColor), borderColor: `${statusColor}55` }}>
              <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: statusColor }} />
              {status}
            </span>
            <span className="rounded-full border px-2.5 py-1" style={{ color: readable(phaseColor), borderColor: `${phaseColor}55` }}>{phase}</span>
            <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${connected ? "border-emerald-500/40 text-emerald-400" : "border-rose-500/40 text-rose-400"}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"}`} />
              {connected ? "Live" : "Offline"}
            </span>
            <span title="Tempo dalla nascita dello stato cognitivo (non da quanto gira il processo)" className="rounded-full border border-gray-700 px-2.5 py-1 font-mono text-gray-400 tabular-nums">età dello stato {uptime}</span>
            <button onClick={() => { fetchCog(); fetchSysInfo(); }} className="rounded-lg border border-gray-700 bg-gray-800 px-3 py-1 text-gray-300 hover:bg-gray-700">Aggiorna</button>
          </div>
        </div>
        {activity !== "idle" && <div className="text-xs text-gray-500 truncate">{activity}</div>}

        {/* ── KPI strip ── */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label="Neuroni" value={fmt(neurons)} color="#22c55e" sub={`${evps} eventi/s`} />
          <Stat label="Connessioni" value={fmt(connections)} color="#3b82f6" sub={neurons ? `${(connections / neurons).toFixed(1)} per neurone` : undefined} />
          <Stat label="Concetti" value={fmt(storeMetrics.concepts)} color="#a855f7" />
          <Stat label="Memoria" value={fmt(storeMetrics.memory_size)} color="#14b8a6" />
          <Stat label="Domande / risposte" value={`${ss?.total_questions ?? 0} / ${ss?.total_answers ?? 0}`} color="#eab308" />
          <Stat label="Dubbio medio" value={pct(dm.doubt)} color="#ef4444" sub={`obiettivi ${storeMetrics.goals} · fatti ${storeMetrics.completed_goals}`} />
        </div>

        {/* ── Network + core ── */}
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <Card title="Rete neurale" right={`${fmt(neurons)} neuroni · ${fmt(connections)} connessioni`} className="xl:col-span-8">
            <div className="h-[420px] overflow-hidden rounded-lg"><NetworkGraph /></div>
          </Card>
          <div className="grid gap-4 xl:col-span-4">
            <Card title="Profilo cognitivo">
              <div className="mx-auto h-[220px] max-w-[260px]"><NeuralViz metrics={radar} /></div>
            </Card>
            <Card title="Metriche principali">
              <div className="grid grid-cols-3 gap-y-3">
                {gauges.map((g) => (
                  <ArcGauge key={g.key} label={g.label} color={g.color} value={dm[g.key] == null ? null : (dm[g.key] as number) * 100} />
                ))}
              </div>
            </Card>
          </div>
        </div>

        {/* ── Resources / cognition / stability ── */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
          <div className="grid content-start gap-4">
            <Card title="Risorse di sistema">
              {procInfo ? (
                <div className="grid grid-cols-2 gap-2">
                  <ResourceTile label="CPU" value={procInfo.cpu_percent != null ? `${procInfo.cpu_percent.toFixed(1)}%` : "—"} pct={procInfo.cpu_percent ?? 0} color="#22c55e" />
                  <ResourceTile label="RAM sistema" value={procInfo.system_used_ram_pct != null ? `${procInfo.system_used_ram_pct.toFixed(0)}%` : "—"} pct={procInfo.system_used_ram_pct ?? 0} color="#a855f7" />
                  <ResourceTile label="RAM processo" value={procInfo.rss_mb != null ? `${procInfo.rss_mb} MB` : "—"} pct={procInfo.rss_mb != null && procInfo.system_total_ram_mb ? (procInfo.rss_mb / procInfo.system_total_ram_mb) * 100 : 0} color="#3b82f6" />
                  <ResourceTile label="Disco" value={procInfo.disk_percent != null ? `${procInfo.disk_percent}%` : "—"} pct={procInfo.disk_percent ?? 0} color="#14b8a6" />
                </div>
              ) : <Empty>Caricamento…</Empty>}
            </Card>
            <Card title="Prestazioni API">
              {apiMetrics ? (
                <div className="space-y-2">
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    <Stat label="Richieste" value={fmt(apiMetrics.total_requests ?? 0)} color="#60a5fa" />
                    <Stat label="Latenza media" value={apiMetrics.avg_duration_ms != null ? `${apiMetrics.avg_duration_ms.toFixed(0)} ms` : "—"} color={(apiMetrics.avg_duration_ms ?? 0) > 500 ? "#ef4444" : "#22c55e"} />
                    <Stat label="P95" value={apiMetrics.p95_duration_ms != null ? `${apiMetrics.p95_duration_ms.toFixed(0)} ms` : "—"} color={(apiMetrics.p95_duration_ms ?? 0) > 1000 ? "#ef4444" : "#f59e0b"} />
                    <Stat label="Cache hit" value={apiMetrics.cache?.hit_rate != null ? `${(apiMetrics.cache.hit_rate * 100).toFixed(0)}%` : "—"} color="#22c55e" />
                  </div>
                  {apiMetrics.embedding && (
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-2xs text-gray-400">
                      <span>Embedding <b className="font-mono text-cyan-400">{fmt(apiMetrics.embedding.count ?? 0)}</b></span>
                      <span>Media <b className="font-mono text-cyan-400">{apiMetrics.embedding.avg_ms != null ? `${apiMetrics.embedding.avg_ms.toFixed(0)} ms` : "—"}</b></span>
                      <span>Cache H/M <b className="font-mono text-cyan-400">{apiMetrics.cache?.hits ?? 0}/{apiMetrics.cache?.misses ?? 0}</b></span>
                    </div>
                  )}
                  {apiMetrics.slowest_paths && apiMetrics.slowest_paths.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-2xs text-gray-500">Percorsi più lenti</div>
                      {apiMetrics.slowest_paths.slice(0, 3).map(([path, avgMs, count]: [string, number, number], i: number) => (
                        <div key={i} className="flex items-center gap-2 rounded bg-white/[0.02] px-2 py-1 text-2xs font-mono">
                          <span className="flex-1 truncate text-gray-400">{path}</span>
                          <span className="text-yellow-400 tabular-nums">{avgMs.toFixed(0)} ms</span>
                          <span className="text-gray-500 tabular-nums">×{count}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {apiMetrics.status_codes && (
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(apiMetrics.status_codes).sort(([x], [y]) => x.localeCompare(y)).map(([code, count]) => (
                        <span key={code} className={`rounded px-1.5 py-0.5 text-2xs font-mono ${code.startsWith("2") ? "bg-green-500/10 text-green-400" : code.startsWith("4") ? "bg-yellow-500/10 text-yellow-400" : "bg-red-500/10 text-red-400"}`}>
                          {code}: {count as number}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ) : <Empty>Caricamento…</Empty>}
            </Card>
            <Card title="Processi" right={`${activeProcs} attivi`}>
              {processes && Object.keys(processes).length > 0 ? (
                <div className="space-y-1.5">
                  {Object.entries(processes).map(([name, proc]) => (
                    <div key={name} className="flex items-center gap-2 text-2xs">
                      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${proc.active ? "bg-green-400" : "bg-gray-600"}`} />
                      <span className={`flex-1 truncate ${proc.active ? "text-gray-300" : "text-gray-500"}`}>{name}</span>
                      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-white/5">
                        <div className={`h-full rounded-full ${proc.active ? "bg-green-400" : "bg-gray-600"}`} style={{ width: `${(proc.progress ?? 0) * 100}%` }} />
                      </div>
                      <span className="w-9 text-right font-mono text-gray-500 tabular-nums">{((proc.progress ?? 0) * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              ) : <Empty>Nessun processo attivo</Empty>}
            </Card>
          </div>

          <div className="grid content-start gap-4">
            <Card title="Ragionamento" right={`${re?.total_operations ?? 0} operazioni`}>
              <div className="mb-2 grid grid-cols-3 gap-2">
                <Stat label="Simulazioni" value={si?.total_simulations ?? 0} />
                <Stat label="Riflessioni" value={rf?.total_reflections ?? 0} />
                <Stat label="Auto-modifiche" value={a?.self_modification_count ?? 0} />
              </div>
              {re?.recent_reasoning && re.recent_reasoning.length > 0 ? (
                <div className="space-y-1">
                  {re.recent_reasoning.slice(-4).reverse().map((r, i) => (
                    <div key={i} className="flex items-start gap-2 rounded bg-white/[0.02] px-2 py-1 text-2xs">
                      <span className={`shrink-0 font-mono ${r.type === "deduction" ? "text-blue-400" : r.type === "induction" ? "text-green-400" : "text-yellow-400"}`}>{r.type}</span>
                      <span className="line-clamp-2 text-gray-400">{r.conclusion}</span>
                    </div>
                  ))}
                </div>
              ) : <Empty>Nessun ragionamento recente</Empty>}
            </Card>
            <Card title="Progressione" right={p ? `composito ${pct(p.composite)}` : undefined}>
              {p ? (
                <div className="space-y-1.5">
                  <ProgressRow label="Conoscenza" value={dm.knowledge_growth} color="#22c55e" />
                  <ProgressRow label="Problem solving" value={p.problem_solving} color="#3b82f6" />
                  <ProgressRow label="Adattamento" value={p.adaptation_rate} color="#a855f7" />
                  <ProgressRow label="Efficienza" value={p.efficiency} color="#14b8a6" />
                  <ProgressRow label="Strategia" value={p.strategy_creation} color="#f59e0b" />
                  <ProgressRow label="Identità" value={p.identity_development} color="#ec4899" />
                  <ProgressRow label="Creatività" value={p.creativity} color="#eab308" />
                </div>
              ) : <Empty>—</Empty>}
            </Card>
            <Card title={`Modello di sé`} right={`${sm?.transformation_count ?? 0} trasformazioni`}>
              {sm?.self_summary ? <p className="mb-2 text-xs leading-relaxed text-gray-400">{sm.self_summary}</p> : <Empty>—</Empty>}
              {sm?.capabilities && Object.keys(sm.capabilities).length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(sm.capabilities).map(([cap, val]) => (
                    <span key={cap} className="rounded bg-white/[0.04] px-1.5 py-0.5 text-2xs text-gray-400">{cap} <b className="font-mono">{pct(val)}</b></span>
                  ))}
                </div>
              )}
            </Card>
            <Card title="Curiosità ed esplorazione">
              <div className="mb-2 grid grid-cols-3 gap-2">
                <Stat label="Curiosità" value={pct(dm.curiosity)} color="#a855f7" />
                <Stat label="Lacune attive" value={ce?.active_gaps ?? 0} />
                <Stat label="Domande generate" value={ce?.total_questions_generated ?? 0} />
              </div>
              {(ex?.recent_discoveries?.length || ce?.recent_questions?.length) ? (
                <div className="space-y-1 text-2xs">
                  {(ex?.recent_discoveries || []).slice(-3).map((d, i) => <div key={`d${i}`} className="truncate text-gray-400">△ {d}</div>)}
                  {(ce?.recent_questions || []).slice(-3).map((q, i) => <div key={`q${i}`} className="truncate text-gray-500">? {q}</div>)}
                </div>
              ) : null}
            </Card>
          </div>

          <div className="grid content-start gap-4 lg:col-span-2 lg:grid-cols-2 2xl:col-span-1 2xl:grid-cols-1">
            <Card title="Stabilità e coerenza">
              <div className="grid grid-cols-2 gap-2">
                <Stat label="Stabilità" value={pct(se?.stability)} color={(se?.stability ?? 1) > 0.6 ? "#4ade80" : "#facc15"} />
                <Stat label="Cambiamenti recenti" value={se?.recent_changes ?? 0} />
                <Stat label="Coerenza" value={pct(coe?.coherence)} color={(coe?.coherence ?? 1) > 0.6 ? "#4ade80" : "#facc15"} />
                <Stat label="Contraddizioni aperte" value={coe?.contradictions_unresolved ?? 0} color="#f87171" />
              </div>
            </Card>
            <Card title="Maturità" right={me ? pct(me.maturity_score) : "—"}>
              {me?.factors && Object.keys(me.factors).length > 0 ? (
                <div className="space-y-1.5">
                  {Object.entries(me.factors).map(([k, v]) => <ProgressRow key={k} label={k.replace(/_/g, " ")} value={v} color="#f59e0b" />)}
                </div>
              ) : <Empty>—</Empty>}
            </Card>
            <Card title="Obiettivi e mondo">
              <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-4 2xl:grid-cols-2">
                <Stat label="Obiettivi" value={gm?.active_goals?.length ?? 0} />
                <Stat label="Completati" value={gm?.completed_count ?? 0} color="#4ade80" />
                <Stat label="Entità" value={wm?.entity_count ?? 0} />
                <Stat label="Ipotesi" value={wm?.hypotheses_count ?? 0} color="#facc15" />
              </div>
              {gm?.active_goals && gm.active_goals.length > 0 && (
                <div className="space-y-1">
                  {gm.active_goals.slice(0, 4).map((g) => (
                    <div key={g.id} className="flex items-center gap-2 text-2xs">
                      <span className="flex-1 truncate text-gray-400">{g.description}</span>
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-white/5"><div className="h-full rounded-full bg-primary" style={{ width: `${g.progress * 100}%` }} /></div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
            <Card title="Motivazioni" right={mot?.dominant_drive ? mot.dominant_drive.replace(/_/g, " ") : undefined}>
              {mot?.drives && Object.keys(mot.drives).length > 0 ? (
                <div className="space-y-1.5">
                  {Object.entries(mot.drives).map(([drive, val]) => (
                    <ProgressRow key={drive} label={drive.replace(/_/g, " ")} value={val}
                      color={drive === "knowledge_acquisition" ? "#3b82f6" : drive === "error_reduction" ? "#ef4444" : drive === "exploration" ? "#eab308" : drive === "coherence" ? "#a855f7" : "#6b7280"} />
                  ))}
                </div>
              ) : <Empty>Nessuna motivazione attiva</Empty>}
            </Card>
          </div>
        </div>

        {/* ── Events & telemetry ── */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-4">
          <Card title="Event bus" right={`${eventBus?.subscribers ?? 0} sottoscrittori`}>
            {eventBus?.sources && Object.keys(eventBus.sources).length > 0 ? (
              <div className="space-y-1.5">
                {Object.entries(eventBus.sources).sort(([, x], [, y]) => y - x).slice(0, 8).map(([src, count]) => {
                  const maxC = Math.max(...Object.values(eventBus.sources));
                  const c = COLORS[src] || "#6b7280";
                  return (
                    <div key={src} className="flex items-center gap-2 text-2xs">
                      <span className="w-24 shrink-0 truncate text-gray-400">{src}</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/5"><div className="h-full rounded-full" style={{ width: `${Math.max(2, (count / maxC) * 100)}%`, backgroundColor: c }} /></div>
                      <span className="w-8 text-right font-mono text-gray-500 tabular-nums">{count}</span>
                    </div>
                  );
                })}
              </div>
            ) : <Empty>Bus non disponibile</Empty>}
          </Card>
          <Card title="Eventi recenti" right={`${events.length} eventi`}>
            {events.length > 0 ? (
              <div className="space-y-1">
                {events.slice(-8).reverse().map((e, i) => (
                  <div key={i} className="flex items-center gap-2 text-2xs">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: COLORS[e.source] || "#6b7280" }} />
                    <span className="w-10 shrink-0 font-mono text-gray-500 tabular-nums">{(Date.now() / 1000 - e.timestamp).toFixed(0)}s</span>
                    <span className="w-20 shrink-0 truncate text-gray-500">{e.source}</span>
                    <span className="truncate text-gray-300">{e.type}{e.target ? " → " + e.target : ""}</span>
                  </div>
                ))}
              </div>
            ) : <Empty>Nessun evento</Empty>}
          </Card>
          <Card title="Telemetria" className="lg:col-span-2">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {([
                ["Maturità", me ? pct(me.maturity_score) : "—", "#f59e0b"],
                ["Allineamento", ral?.state ? pct(ral.state.alignment_score) : "—", "#22d3ee"],
                ["Esperienze", String(ee?.total_experiences ?? 0), "#ec4899"],
                ["Nodi conoscenza", String(kv?.total_nodes ?? 0), "#06b6d4"],
                ["Fiducia media", ss?.average_confidence ? pct(ss.average_confidence) : "—", "#f59e0b"],
                ["Scoperte", String(ex?.discovered_topics_count ?? 0), "#14b8a6"],
                ["Affermazioni vere", String(tr?.total_statements ?? 0), "#eab308"],
                ["Tempo tracciato", `${te?.total_tracked ?? 0} · ${te?.active_count ?? 0} attivi`, "#84cc16"],
              ] as const).map(([l, v, c]) => <Stat key={l} label={l} value={v} color={c} />)}
            </div>
          </Card>
        </div>

        <Card title="Trasparenza">
          <div className="max-h-[220px] overflow-y-auto scrollbar-thin"><TransparencyPanel /></div>
        </Card>

        <Ticker events={events as Array<{ source: string; type: string; target: string | null }>} />
      </div>
    </div>
  );
});

export default SystemMonitor;
