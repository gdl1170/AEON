import React from 'react';
import { useLanguage } from '../../contexts/LanguageContext';

interface CognitiveEvolutionTimelineProps {
  events: any[];
  fitness: Record<string, number> | null;
}

const CognitiveEvolutionTimeline: React.FC<CognitiveEvolutionTimelineProps> = ({ events, fitness }) => {
  const { t } = useLanguage();

  const operatorColors: Record<string, string> = {
    knowledge_integration: 'border-purple-500 bg-purple-500/10',
    belief_revision: 'border-blue-500 bg-blue-500/10',
    understanding_mapping: 'border-emerald-500 bg-emerald-500/10',
    simulation: 'border-cyan-500 bg-cyan-500/10',
    evolution: 'border-amber-500 bg-amber-500/10',
    metacognition: 'border-pink-500 bg-pink-500/10',
  };

  const timelineData = events.length > 0 ? events : null;

  return (
    <div className="max-w-3xl mx-auto">
      {fitness && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-6">
          <div className="glass rounded-xl p-4 border border-white/5 text-center">
            <div className="text-[10px] text-gray-500">Knowledge</div>
            <div className="text-lg font-bold text-purple-400">{((fitness.knowledge ?? 0) * 100).toFixed(0)}%</div>
          </div>
          <div className="glass rounded-xl p-4 border border-white/5 text-center">
            <div className="text-[10px] text-gray-500">Understanding</div>
            <div className="text-lg font-bold text-emerald-400">{((fitness.understanding ?? 0) * 100).toFixed(0)}%</div>
          </div>
          <div className="glass rounded-xl p-4 border border-white/5 text-center">
            <div className="text-[10px] text-gray-500">Growth</div>
            <div className="text-lg font-bold text-amber-400">{((fitness.overall ?? 0) * 100).toFixed(0)}%</div>
          </div>
        </div>
      )}

      <h3 className="text-sm font-medium mb-4">{t.algebra?.evolutionTimeline ?? 'Cognitive Evolution Timeline'}</h3>

      {!timelineData && (
        <div className="text-center py-12 text-gray-500">{t.algebra?.noData ?? 'No evolution events yet. Use Integrate, Revise, or Evolve to create them.'}</div>
      )}

      {timelineData && (
        <div className="space-y-1 relative">
          <div className="absolute left-[17px] top-0 bottom-0 w-0.5 bg-gray-700" />
          {timelineData.map((evt: any, i: number) => {
            const op = evt.operator || 'unknown';
            const colors = operatorColors[op] || 'border-gray-500 bg-gray-500/10';
            return (
              <div key={evt.event_id || i} className="flex items-start gap-4 relative">
                <div className={`w-9 h-9 rounded-full border-2 flex items-center justify-center text-[10px] font-bold ${colors} z-10 shrink-0`}>
                  {op.charAt(0).toUpperCase()}
                </div>
                <div className="flex-1 pb-4">
                  <div className="glass rounded-lg p-3 border border-white/5">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xs font-medium capitalize">{op.replace(/_/g, ' ')}</span>
                      <span className="text-[10px] text-gray-500">{new Date(evt.timestamp * 1000).toLocaleString()}</span>
                    </div>
                    {evt.delta && Object.keys(evt.delta).length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-1">
                        {Object.entries(evt.delta).filter(([_, v]) => typeof v === 'number' && v !== 0).slice(0, 4).map(([k, v]) => (
                          <span key={k} className="px-1.5 py-0.5 rounded bg-white/10 text-[10px] text-gray-400">
                            {k}: {(v as number).toFixed(3)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default CognitiveEvolutionTimeline;
