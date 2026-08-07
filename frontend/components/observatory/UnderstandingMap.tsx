import React from 'react';

interface UnderstandingData {
  recognition: number;
  description: number;
  structure: number;
  explanation: number;
  prediction: number;
  transfer: number;
}

interface Props {
  data: UnderstandingData | null;
  baseUrl: string;
}

const UnderstandingBar: React.FC<{ label: string; value: number; color: string; icon: string }> = ({ label, value, color, icon }) => (
  <div className="mb-4">
    <div className="flex items-center justify-between mb-1">
      <span className="flex items-center gap-2 text-sm text-gray-300">
        <span className="text-base">{icon}</span> {label}
      </span>
      <span className="text-xs text-gray-400">{(value * 100).toFixed(0)}%</span>
    </div>
    <div className="h-3 bg-gray-700/80 rounded-full overflow-hidden">
      <div className={`h-full rounded-full transition-all duration-700 ${color}`} style={{ width: `${Math.min(100, value * 100)}%` }} />
    </div>
  </div>
);

const UnderstandingMap: React.FC<Props> = ({ data, baseUrl }) => {
  const levels = data || { recognition: 0, description: 0, structure: 0, explanation: 0, prediction: 0, transfer: 0 };

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-bold text-white">Understanding Map</h3>
      <p className="text-xs text-gray-500">
        Bloom-inspired cognitive levels showing how deeply AEON understands concepts.
      </p>
      <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50">
        <UnderstandingBar label="Recognition" value={levels.recognition} color="bg-emerald-500" icon="🔍" />
        <UnderstandingBar label="Description" value={levels.description} color="bg-blue-500" icon="📝" />
        <UnderstandingBar label="Structure" value={levels.structure} color="bg-violet-500" icon="🏗️" />
        <UnderstandingBar label="Explanation" value={levels.explanation} color="bg-amber-500" icon="💡" />
        <UnderstandingBar label="Prediction" value={levels.prediction} color="bg-rose-500" icon="🔮" />
        <UnderstandingBar label="Transfer" value={levels.transfer} color="bg-cyan-500" icon="🔄" />
      </div>
      <div className="bg-gray-800/30 rounded-xl p-4 border border-gray-700/50">
        <div className="text-xs text-gray-400 space-y-1">
          <p><span className="text-emerald-400">Recognition</span>: AEON riconosce il concetto</p>
          <p><span className="text-blue-400">Description</span>: Può descriverne le proprietà</p>
          <p><span className="text-violet-400">Structure</span>: Comprende relazioni interne</p>
          <p><span className="text-amber-400">Explanation</span>: Può spiegare cause ed effetti</p>
          <p><span className="text-rose-400">Prediction</span>: Può prevedere comportamenti</p>
          <p><span className="text-cyan-400">Transfer</span>: Applica in contesti diversi</p>
        </div>
      </div>
    </div>
  );
};

export default UnderstandingMap;
