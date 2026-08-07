import React, { useEffect, useState } from 'react';

interface ObservableState {
  knowledge: { objects: number; validated: number; domains: string[] };
  belief: { total: number; supported: number; uncertain: number };
  understanding: { average_level: number; gaps: number };
  simulation: { total: number; accuracy: number };
  metacognition: { known_unknowns: number; confidence_calibration: number };
  evolution: { learning_events: number; growth_index: number };
}

interface Props {
  state: ObservableState | null;
  fitness: Record<string, number> | null;
  onRefresh: () => void;
}

const MetricCard: React.FC<{ label: string; value: string | number; sub: string; color: string }> = ({ label, value, sub, color }) => (
  <div className="bg-gray-800/60 backdrop-blur rounded-xl p-4 border border-gray-700/50">
    <div className="text-xs text-gray-400 uppercase tracking-wider mb-1">{label}</div>
    <div className={`text-2xl font-bold ${color}`}>{typeof value === 'number' ? value.toLocaleString() : value}</div>
    <div className="text-xs text-gray-500 mt-1">{sub}</div>
  </div>
);

const ProgressBar: React.FC<{ value: number; max?: number; label: string; color: string }> = ({ value, max = 1, label, color }) => {
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className="mb-3">
      <div className="flex justify-between text-xs mb-1">
        <span className="text-gray-400">{label}</span>
        <span className="text-gray-300">{typeof value === 'number' ? value.toFixed(2) : value}</span>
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
          <h2 className="text-xl font-bold text-white">AEON Cognitive State</h2>
          <p className="text-sm text-gray-400">Cognitive Observatory &bull; Real-time</p>
        </div>
        <button onClick={onRefresh} className="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm transition-colors">
          Aggiorna
        </button>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <MetricCard label="Knowledge" value={state.knowledge.objects} sub={`${state.knowledge.validated} validated`} color="text-emerald-400" />
        <MetricCard label="Beliefs" value={state.belief.total} sub={`${state.belief.supported} supported`} color="text-blue-400" />
        <MetricCard label="Understanding" value={`${(state.understanding.average_level * 100).toFixed(0)}%`} sub={`${state.understanding.gaps} gaps`} color="text-violet-400" />
        <MetricCard label="Prediction Accuracy" value={`${(state.simulation.accuracy * 100).toFixed(0)}%`} sub={`${state.simulation.total} simulations`} color="text-amber-400" />
        <MetricCard label="Known Unknowns" value={state.metacognition.known_unknowns} sub={`cal: ${(state.metacognition.confidence_calibration * 100).toFixed(0)}%`} color="text-rose-400" />
        <MetricCard label="Growth Index" value={`${(state.evolution.growth_index * 100).toFixed(0)}%`} sub={`${state.evolution.learning_events} events`} color="text-cyan-400" />
      </div>

      {/* Fitness Breakdown */}
      {fitness && (
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-6 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider mb-4">Cognitive Fitness</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <ProgressBar value={fitness.knowledge_quality || 0} label="Knowledge Quality" color="bg-emerald-500" />
            <ProgressBar value={fitness.belief_accuracy || 0} label="Belief Accuracy" color="bg-blue-500" />
            <ProgressBar value={fitness.understanding_depth || 0} label="Understanding Depth" color="bg-violet-500" />
            <ProgressBar value={fitness.prediction_accuracy || 0} label="Prediction Accuracy" color="bg-amber-500" />
            <ProgressBar value={fitness.adaptation_rate || 0} label="Adaptation Rate" color="bg-cyan-500" />
            <ProgressBar value={fitness.identity_stability || 0} label="Identity Stability" color="bg-rose-500" />
            <div className="md:col-span-2"><ProgressBar value={fitness.learning_efficiency || 0} label="Learning Efficiency" color="bg-purple-500" /></div>
          </div>
          <div className="mt-4 pt-4 border-t border-gray-700/50 text-center">
            <span className="text-2xl font-bold text-white">{((fitness as any).overall || fitness.knowledge_quality || 0) * 100 > 0 ? (((fitness as any).overall || 0) * 100).toFixed(1) : '—'}%</span>
            <span className="text-sm text-gray-400 ml-2">Overall Fitness</span>
          </div>
        </div>
      )}

      {/* Knowledge / Belief / Understanding Rows */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-gray-800/40 backdrop-blur rounded-xl p-4 border border-gray-700/50">
          <h4 className="text-xs font-semibold text-emerald-400 uppercase mb-3">Knowledge</h4>
          <ProgressBar value={state.knowledge.validated} max={Math.max(state.knowledge.objects, 1)} label="Validated" color="bg-emerald-500" />
          <div className="text-xs text-gray-500 mt-2">{state.knowledge.domains.length} domains</div>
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
