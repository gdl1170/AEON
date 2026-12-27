import React from 'react';
import { useLanguage } from '../../contexts/LanguageContext';

interface CognitiveFitnessPanelProps {
  fitness: Record<string, number> | null;
  onRecalculate: () => void;
}

const FitnessBar: React.FC<{ label: string; value: number; color: string }> = ({ label, value, color }) => (
  <div className="mb-3">
    <div className="flex justify-between text-xs mb-1">
      <span className="text-gray-400">{label}</span>
      <span className="text-white font-mono">{(value * 100).toFixed(0)}%</span>
    </div>
    <div className="h-3 bg-white/10 rounded-full overflow-hidden">
      <div className={`h-full rounded-full transition-all duration-500 ${color}`}
        style={{ width: `${Math.min(100, value * 100)}%` }} />
    </div>
  </div>
);

const CognitiveFitnessPanel: React.FC<CognitiveFitnessPanelProps> = ({ fitness, onRecalculate }) => {
  const { t } = useLanguage();

  if (!fitness) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500 mb-4">{t.algebra?.noData ?? 'No fitness data. Calculate to see results.'}</p>
        <button onClick={onRecalculate}
          className="px-4 py-2 bg-purple-600 hover:bg-purple-500 rounded-lg text-sm text-white transition-colors">
          {t.algebra?.fitness ?? 'Calculate Fitness'}
        </button>
      </div>
    );
  }

  const dims: { key: string; label: string; color: string }[] = [
    { key: 'knowledge', label: t.algebra?.knowledge ?? 'Knowledge', color: 'bg-purple-500' },
    { key: 'belief', label: t.algebra?.belief ?? 'Belief', color: 'bg-blue-500' },
    { key: 'understanding', label: t.algebra?.understanding ?? 'Understanding', color: 'bg-emerald-500' },
    { key: 'self_knowledge', label: t.algebra?.metacognition ?? 'Self Knowledge', color: 'bg-pink-500' },
    { key: 'prediction', label: 'Prediction', color: 'bg-amber-500' },
    { key: 'simulation', label: 'Simulation', color: 'bg-cyan-500' },
  ];

  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-lg font-semibold tracking-tight text-white">{t.algebra?.fitnessDashboard ?? 'Cognitive Fitness Dashboard'}</h2>
        <button onClick={onRecalculate}
          className="px-3 py-1.5 bg-purple-600 hover:bg-purple-500 rounded-lg text-xs text-white transition-colors">
          {t.algebra?.fitness ?? 'Recalculate'}
        </button>
      </div>

      <div className="glass rounded-xl p-6 border border-white/5 mb-6">
        {dims.map(d => <FitnessBar key={d.key} label={d.label} value={fitness[d.key] ?? 0} color={d.color} />)}
      </div>

      <div className="glass rounded-xl p-6 border border-white/5 text-center">
        <div className="text-2xs text-gray-500 uppercase tracking-wider mb-1">{t.algebra?.totalFitness ?? 'Total Fitness'}</div>
        <div className="text-4xl font-bold text-white">{((fitness.overall ?? 0) * 100).toFixed(1)}%</div>
        <div className="mt-2 h-2 bg-white/10 rounded-full overflow-hidden">
          <div className="h-full rounded-full bg-gradient-to-r from-purple-500 to-cyan-400 transition-all duration-700"
            style={{ width: `${Math.min(100, (fitness.overall ?? 0) * 100)}%` }} />
        </div>
      </div>
    </div>
  );
};

export default CognitiveFitnessPanel;
