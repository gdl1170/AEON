import React, { useEffect, useState } from 'react';

// A value the backend did not measure arrives as null. It is shown as "—"
// (non misurato), never as 0: a zero would be an invented measurement.
type Measured = number | null | undefined;

interface ObservableState {
  knowledge: { objects: number; validated: number; relations?: number; domains: string[] };
  belief: { total: number; supported: number; uncertain: number; rejected?: number };
  understanding: { average_level: Measured; gaps: number };
  answers?: { total: number; questions: number; accuracy: Measured };
  simulation: { total: number; accuracy: Measured };
  metacognition: { known_unknowns: number; confidence_calibration: Measured };
  evolution: { learning_events: number; growth_index: number };
}

interface Props {
  state: ObservableState | null;
  fitness: Record<string, Measured | Record<string, string>> | null;
  onRefresh: () => void;
}

export const NOT_MEASURED = "—";

export function percent(value: Measured, digits = 0): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(value * 100).toFixed(digits)}%`
    : NOT_MEASURED;
}

function rate(fitness: Props["fitness"], key: string): Measured {
  const value = fitness ? fitness[key] : null;
  return typeof value === "number" ? value : null;
}

const MetricCard: React.FC<{ label: string; value: string | number; sub: string; color: string }> = ({ label, value, sub, color }) => (
  <div className="bg-gray-800/60 backdrop-blur rounded-xl p-4 border border-gray-700/50">
    <div className="text-xs text-gray-400 uppercase tracking-wider mb-1">{label}</div>
    <div className={`text-2xl font-bold ${color}`}>{typeof value === 'number' ? value.toLocaleString() : value}</div>
    <div className="text-xs text-gray-500 mt-1">{sub}</div>
  </div>
);

const ProgressBar: React.FC<{ value: Measured; max?: number; label: string; color: string }> = ({ value, max = 1, label, color }) => {
  const measured = typeof value === "number" && Number.isFinite(value);
  const pct = measured ? Math.min(100, Math.max(0, ((value as number) / max) * 100)) : 0;
  return (
    <div className="mb-3">
      <div className="flex justify-between text-xs mb-1">
        <span className="text-gray-400">{label}</span>
        <span className="text-gray-300" title={measured ? undefined : "non misurato"}>
          {measured ? (max === 1 ? `${pct.toFixed(0)}%` : `${value} / ${max}`) : `${NOT_MEASURED} non misurato`}
        </span>
      </div>
      <div className="h-2 bg-gray-700 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
};

const CognitiveDashboard: React.FC<Props> = ({ state, fitness, onRefresh }) => {
  if (!state) {
    return (
      <div className="p-8 text-center text-gray-500">
        <p>Caricamento stato cognitivo...</p>
        <button onClick={onRefresh} className="mt-4 px-4 py-2 bg-blue-600 rounded-lg text-sm hover:bg-blue-700">Aggiorna</button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-white">AEON Cognitive State</h2>
          <p className="text-sm text-gray-400">Cognitive Observatory &bull; Real-time</p>
        </div>
        <button onClick={onRefresh} className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm transition-colors">
          Aggiorna
        </button>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <MetricCard label="Knowledge" value={state.knowledge.objects} sub={`${state.knowledge.validated} verified`} color="text-emerald-400" />
        <MetricCard label="Beliefs" value={state.belief.total} sub={`${state.belief.supported} supported`} color="text-blue-400" />
        <MetricCard label="Understanding" value={percent(state.understanding.average_level)} sub={`${state.understanding.gaps} gaps`} color="text-violet-400" />
        <MetricCard label="Heuristic Answer Score" value={percent(state.answers?.accuracy)} sub={`${state.answers?.total ?? 0} answers · ${state.simulation.total} simulations`} color="text-amber-400" />
        <MetricCard label="Known Unknowns" value={state.metacognition.known_unknowns} sub={`cal: ${percent(state.metacognition.confidence_calibration)}`} color="text-rose-400" />
        <MetricCard label="Growth Index" value={percent(state.evolution.growth_index)} sub={`${state.evolution.learning_events} events`} color="text-cyan-400" />
      </div>

      {/* Fitness Breakdown */}
      {fitness && (
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-6 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider mb-4">Cognitive Fitness</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <ProgressBar value={rate(fitness, "knowledge_quality")} label="Nodes Marked Verified" color="bg-emerald-500" />
            <ProgressBar value={rate(fitness, "belief_accuracy")} label="Candidates Validated" color="bg-blue-500" />
            <ProgressBar value={rate(fitness, "understanding_depth")} label="Understanding Depth" color="bg-violet-500" />
            <ProgressBar value={rate(fitness, "prediction_accuracy")} label="Heuristic Answer Score" color="bg-amber-500" />
            <ProgressBar value={rate(fitness, "adaptation_rate")} label="Adaptation Rate" color="bg-cyan-500" />
            <ProgressBar value={rate(fitness, "identity_stability")} label="Identity Stability" color="bg-rose-500" />
            <div className="md:col-span-2"><ProgressBar value={rate(fitness, "learning_efficiency")} label="Learning Efficiency" color="bg-purple-500" /></div>
          </div>
          <div className="mt-4 pt-4 border-t border-gray-700/50 text-center">
            <span className="text-2xl font-bold text-white" data-testid="overall-fitness">{percent(rate(fitness, "overall"), 1)}</span>
            <span className="text-sm text-gray-400 ml-2">Overall Fitness</span>
          </div>
        </div>
      )}

      {/* Knowledge / Belief / Understanding Rows */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-4 border border-gray-700/50">
          <h4 className="text-xs font-semibold text-emerald-400 uppercase mb-3">Knowledge</h4>
          <ProgressBar value={state.knowledge.validated} max={Math.max(state.knowledge.objects, 1)} label="Validated" color="bg-emerald-500" />
          <div className="text-xs text-gray-500 mt-2">{state.knowledge.domains.length} node types{state.knowledge.relations != null ? ` · ${state.knowledge.relations} relations` : ""}</div>
        </div>
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-4 border border-gray-700/50">
          <h4 className="text-xs font-semibold text-blue-400 uppercase mb-3">Beliefs</h4>
          <ProgressBar value={state.belief.supported} max={Math.max(state.belief.total, 1)} label="Supported" color="bg-blue-500" />
          <ProgressBar value={state.belief.uncertain} max={Math.max(state.belief.total, 1)} label="Uncertain" color="bg-amber-500" />
        </div>
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-4 border border-gray-700/50">
          <h4 className="text-xs font-semibold text-violet-400 uppercase mb-3">Understanding</h4>
          <ProgressBar value={state.understanding.average_level} label="Avg Level" color="bg-violet-500" />
          <div className="text-xs text-gray-500 mt-2">{state.understanding.gaps} gaps identified</div>
        </div>
      </div>
    </div>
  );
};

export default CognitiveDashboard;
