import React, { memo, useState, useEffect, useCallback } from "react";
import { readable } from "../lib/color";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

interface TransparencyReport {
  interaction_id: string;
  timestamp: number;
  what_was_learned: string[];
  what_was_updated: string[];
  what_changed: string[];
  what_remains_uncertain: string[];
  hypotheses_formed: string[];
  hypotheses_discarded: string[];
  confidence_delta: number;
  memory_consolidated: number;
  new_concepts_emerged: string[];
  goals_updated: string[];
  knowledge_gaps_identified: string[];
  exploration_triggered: boolean;
  processing_path: string;
  cognitive_cost: number;
  latency_ms: number;
}

interface TransparencyResponse {
  reports: TransparencyReport[];
  total: number;
}

interface StatsResponse {
  stats: {
    total_interactions: number;
    modes: Record<string, number>;
    source_types: Record<string, number>;
    avg_novelty: number;
    avg_learning_value: number;
  };
  recent_experiences: Array<{
    id: string;
    raw_input: string;
    intent: string;
    mode: string;
    source_type: string;
    epistemic_status: string;
    novelty: number;
    learning_value: number;
    was_consolidated: boolean;
  }>;
}

function Pill({ label, color }: { label: string; color: string }) {
  return (
    <span className="inline-block text-2xs font-mono px-2 py-[2px] rounded-full border bg-white/[0.03]" style={{ borderColor: color + "44", color: readable(color) }}>
      {label}
    </span>
  );
}

function MiniSection({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-2 border border-gray-700/50 relative overflow-hidden ${className}`}>
      <div className="grid-bg opacity-10 absolute inset-0 pointer-events-none" />
      <div className="relative">
        <div className="flex items-center gap-1 mb-1.5">
          <div className="h-[1px] flex-1 bg-gradient-to-r from-primary/40 to-transparent" />
          <span className="text-2xs font-semibold text-primary uppercase tracking-[0.2em]">{title}</span>
          <div className="h-[1px] flex-1 bg-gradient-to-l from-primary/40 to-transparent" />
        </div>
        {children}
      </div>
    </div>
  );
}

function StatCard({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg px-2 py-1.5 border border-gray-700/50">
      <div className="text-2xs text-gray-600 uppercase tracking-wider font-mono">{label}</div>
      <div className="text-sm font-bold font-mono tabular-nums" style={{ color: readable(color) }}>{value}</div>
    </div>
  );
}

function ExpandableList({ items, limit = 3, emptyText = "Nessun dato" }: { items: string[]; limit?: number; emptyText?: string }) {
  const [expanded, setExpanded] = useState(false);
  if (!items || items.length === 0) {
    return <div className="text-2xs text-gray-600 font-mono italic">{emptyText}</div>;
  }
  const displayed = expanded ? items : items.slice(0, limit);
  return (
    <div>
      <div className="space-y-[2px]">
        {displayed.map((item, i) => (
          <div key={i} className="text-2xs text-gray-300 font-mono flex items-start gap-1.5">
            <span className="text-gray-600 mt-[1px] shrink-0">•</span>
            <span>{item}</span>
          </div>
        ))}
      </div>
      {items.length > limit && (
        <button onClick={() => setExpanded(!expanded)} className="text-2xs text-gray-600 font-mono hover:text-gray-400 mt-0.5 transition-colors">
          {expanded ? "mostra meno" : `mostra tutti (${items.length})`}
        </button>
      )}
    </div>
  );
}

function ReportCard({ report }: { report: TransparencyReport }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-2 border border-gray-700/50 hover:border-cyan-500/30 transition-colors">
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-2xs text-gray-500 font-mono">#{report.interaction_id?.slice(0, 8)}</span>
        <span className="text-2xs text-gray-600 font-mono">{report.latency_ms.toFixed(0)}ms</span>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div>
          <div className="text-2xs text-green-400 font-mono uppercase tracking-wider mb-0.5">Appreso</div>
          <ExpandableList items={report.what_was_learned} limit={2} emptyText="—" />
        </div>
        <div>
          <div className="text-2xs text-blue-400 font-mono uppercase tracking-wider mb-0.5">Cambiato</div>
          <ExpandableList items={report.what_changed} limit={2} emptyText="—" />
        </div>
        <div>
          <div className="text-2xs text-yellow-400 font-mono uppercase tracking-wider mb-0.5">Incertezze</div>
          <ExpandableList items={report.what_remains_uncertain} limit={2} emptyText="—" />
        </div>
        <div>
          <div className="text-2xs text-purple-400 font-mono uppercase tracking-wider mb-0.5">Gap conoscenza</div>
          <ExpandableList items={report.knowledge_gaps_identified} limit={2} emptyText="—" />
        </div>
      </div>
      <div className="flex flex-wrap gap-1 mt-1.5">
        {report.confidence_delta !== 0 && (
          <Pill label={`Conf ${report.confidence_delta > 0 ? "+" : ""}${(report.confidence_delta * 100).toFixed(0)}%`}
            color={report.confidence_delta > 0 ? "#22c55e" : "#ef4444"} />
        )}
        {report.memory_consolidated > 0 && <Pill label={`+${report.memory_consolidated} mem`} color="#3b82f6" />}
        {report.new_concepts_emerged.length > 0 && <Pill label={`+${report.new_concepts_emerged.length} conc`} color="#a855f7" />}
        {report.exploration_triggered && <Pill label="exploring" color="#14b8a6" />}
        {report.hypotheses_formed.length > 0 && <Pill label={`${report.hypotheses_formed.length} ipotesi`} color="#f59e0b" />}
      </div>
    </div>
  );
}

function ExperienceRow({ exp }: { exp: StatsResponse["recent_experiences"][0] }) {
  return (
    <div className="flex items-center gap-2 text-2xs font-mono bg-gray-800/40 rounded px-1.5 py-1 border border-gray-700/50">
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${exp.was_consolidated ? "bg-green-400" : "bg-yellow-400"}`} />
      <span className="text-gray-500 w-12 truncate">{exp.mode}</span>
      <span className="text-gray-300 flex-1 truncate">{exp.raw_input.slice(0, 60)}</span>
      <span className="text-gray-500 tabular-nums">N:{exp.novelty.toFixed(2)}</span>
      <span className="text-gray-500 tabular-nums">V:{exp.learning_value.toFixed(2)}</span>
    </div>
  );
}

const TransparencyDashboard: React.FC = () => {
  const [data, setData] = useState<TransparencyResponse | null>(null);
  const [stats, setStats] = useState<StatsResponse | null>(null);

  const fetchAll = useCallback(async () => {
    try {
      const [trRes, stRes] = await Promise.all([
        api("/api/v1/cognitive/transparency?limit=20"),
        api("/api/v1/cognitive/transparency/stats"),
      ]);
      if (trRes.ok) setData(await trRes.json());
      if (stRes.ok) setStats(await stRes.json());
    } catch {}
  }, []);

  useEffect(() => {
    fetchAll();
    const iv = visibleInterval(fetchAll, 8000);
    return () => clearInterval(iv);
  }, [fetchAll]);

  const reports = data?.reports ?? [];
  const s = stats?.stats;
  const exps = stats?.recent_experiences ?? [];

  return (
    <div className="p-4 sm:p-6">
      {/* Header */}
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-sm font-bold">T</div>
          <div>
            <h1 className="text-xl font-bold">Transparency</h1>
            <p className="text-xs text-gray-400">Reasoning Traceability — Explainability</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? `${data.total} reports` : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="space-y-4">
      {/* Stats grid */}
      <div className="grid grid-cols-6 gap-1.5">
        <StatCard label="Interazioni totali" value={String(s?.total_interactions ?? 0)} color="#3b82f6" />
        <StatCard label="Novità media" value={s?.avg_novelty != null ? (s.avg_novelty * 100).toFixed(0) + "%" : "—"} color="#a855f7" />
        <StatCard label="Valore app. medio" value={s?.avg_learning_value != null ? (s.avg_learning_value * 100).toFixed(0) + "%" : "—"} color="#22c55e" />
        <StatCard label="Mode ANALISI" value={String(s?.modes?.analysis ?? 0)} color="#14b8a6" />
        <StatCard label="Mode LEARNING" value={String(s?.modes?.learning ?? 0)} color="#f59e0b" />
        <StatCard label="Mode RICERCA" value={String(s?.modes?.research ?? 0)} color="#ec4899" />
      </div>

      {/* Source distribution */}
      <div className="grid grid-cols-2 gap-1.5">
        <MiniSection title="Distribuzione sorgenti">
          {s?.source_types ? (
            <div className="space-y-[1px]">
              {Object.entries(s.source_types)
                .filter(([, v]) => v > 0)
                .sort(([, a], [, b]) => b - a)
                .map(([src, count]) => {
                  const colors: Record<string, string> = {
                    user_message: "#3b82f6", file: "#22c55e", web_page: "#f59e0b",
                    system_event: "#a855f7", exploration: "#14b8a6", reasoning: "#ec4899", reflection: "#eab308",
                  };
                  const maxV = Math.max(...Object.values(s.source_types).filter(v => v > 0), 1);
                  return (
                    <div key={src} className="flex items-center gap-1.5 text-2xs font-mono">
                      <span className="w-20 truncate text-gray-500">{src}</span>
                      <div className="flex-1 h-1.5 bg-white/5 rounded-full overflow-hidden">
                        <div className="h-full rounded-full transition-all duration-500" style={{
                          width: `${(count / maxV) * 100}%`,
                          backgroundColor: colors[src] || "#6b7280",
                        }} />
                      </div>
                      <span className="w-4 text-right text-gray-500 tabular-nums">{count}</span>
                    </div>
                  );
                })}
            </div>
          ) : <div className="text-2xs text-gray-600 font-mono">Nessun dato</div>}
        </MiniSection>

        <MiniSection title="Mode distribution">
          {s?.modes ? (
            <div className="space-y-[1px]">
              {Object.entries(s.modes)
                .filter(([, v]) => v > 0)
                .sort(([, a], [, b]) => b - a)
                .map(([mode, count]) => {
                  const colors: Record<string, string> = {
                    analysis: "#14b8a6", temporary: "#6b7280", persistent: "#3b82f6",
                    learning: "#f59e0b", research: "#ec4899",
                  };
                  const maxV = Math.max(...Object.values(s.modes).filter(v => v > 0), 1);
                  return (
                    <div key={mode} className="flex items-center gap-1.5 text-2xs font-mono">
                      <span className="w-16 truncate text-gray-500">{mode}</span>
                      <div className="flex-1 h-1.5 bg-white/5 rounded-full overflow-hidden">
                        <div className="h-full rounded-full transition-all duration-500" style={{
                          width: `${(count / maxV) * 100}%`,
                          backgroundColor: colors[mode] || "#6b7280",
                        }} />
                      </div>
                      <span className="w-4 text-right text-gray-500 tabular-nums">{count}</span>
                    </div>
                  );
                })}
            </div>
          ) : <div className="text-2xs text-gray-600 font-mono">Nessun dato</div>}
        </MiniSection>
      </div>

      {/* Recent Experiences */}
      <MiniSection title={`Esperienze recenti · ${exps.length}`}>
        <div className="space-y-[2px] max-h-[120px] overflow-y-auto">
          {exps.length > 0 ? exps.map((exp, i) => (
            <ExperienceRow key={exp.id || i} exp={exp} />
          )) : <div className="text-2xs text-gray-600 font-mono italic">Nessuna esperienza</div>}
        </div>
      </MiniSection>

      {/* Full report list */}
      <MiniSection title={`Report di trasparenza · ${reports.length}`}>
        {reports.length > 0 ? (
          <div className="space-y-1">
            {reports.map((r, i) => <ReportCard key={r.interaction_id || i} report={r} />)}
          </div>
        ) : (
          <div className="text-2xs text-gray-600 font-mono text-center py-4">
            Nessuna interazione ancora. Fai una domanda per vedere i report di trasparenza.
          </div>
        )}
      </MiniSection>
      </div>
    </div>
  );
};

export default memo(TransparencyDashboard);
