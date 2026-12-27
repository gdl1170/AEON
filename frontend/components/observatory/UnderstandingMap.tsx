import React from 'react';

// AEON measures ONE understanding quantity: 1 - the mean doubt of its answers.
// The six Bloom-style levels are not measured by any store. This panel used to
// draw them as that single number minus 0.1, 0.2, ... 0.5: six invented values.
interface Props {
  average: number | null;
  gaps: number | null;
  baseUrl: string;
}

const LEVELS: { label: string; icon: string; meaning: string }[] = [
  { label: "Recognition", icon: "🔍", meaning: "AEON riconosce il concetto" },
  { label: "Description", icon: "📝", meaning: "Può descriverne le proprietà" },
  { label: "Structure", icon: "🏗️", meaning: "Comprende relazioni interne" },
  { label: "Explanation", icon: "💡", meaning: "Può spiegare cause ed effetti" },
  { label: "Prediction", icon: "🔮", meaning: "Può prevedere comportamenti" },
  { label: "Transfer", icon: "🔄", meaning: "Applica in contesti diversi" },
];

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

const UnderstandingMap: React.FC<Props> = ({ average, gaps }) => {
  const measured = typeof average === "number" && Number.isFinite(average);

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-bold text-white">Understanding Map</h3>
      <p className="text-xs text-gray-500">
        Livello medio misurato: 1 − dubbio medio delle risposte.
      </p>
      <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50">
        {measured ? (
          <UnderstandingBar label="Livello medio" value={average as number} color="bg-violet-500" icon="🧭" />
        ) : (
          <div className="text-sm text-gray-400" data-testid="understanding-not-measured">— non misurato (nessuna risposta valutata)</div>
        )}
        <div className="text-xs text-gray-500 mt-2" data-testid="understanding-gaps">
          Lacune aperte: {gaps == null ? "—" : gaps}
        </div>
      </div>
      <div className="bg-gray-800/30 rounded-xl p-4 border border-gray-700/50">
        <div className="text-xs text-gray-400 mb-2">
          Livelli di comprensione (non misurati singolarmente):
        </div>
        <div className="text-xs text-gray-400 space-y-1">
          {LEVELS.map((level) => (
            <p key={level.label} data-testid="understanding-level">
              <span className="mr-1">{level.icon}</span>
              <span className="text-gray-300">{level.label}</span>: {level.meaning} — <span className="text-gray-500">non misurato</span>
            </p>
          ))}
        </div>
      </div>
    </div>
  );
};

export default UnderstandingMap;
