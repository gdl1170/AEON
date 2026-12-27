import React, { useEffect, useState } from 'react';
import { authedFetch } from "../../lib/api";
import { useLiveRefresh } from "../../lib/polling";

interface TimelineEvent {
  id: string;
  timestamp: number;
  event_type: string;
  component?: string;
  source?: string;
  confidence?: number;
  status?: string;
  impact_score?: number | null;  // opzionale: l'endpoint non lo emette sempre
}

interface Props {
  baseUrl: string;
}

const EventIcon: Record<string, string> = {
  KNOWLEDGE_CREATED: '📖', KNOWLEDGE_UPDATED: '📝', BELIEF_FORMED: '🎯',
  BELIEF_UPDATED: '🔄', SIMULATION_CREATED: '🔮', PREDICTION_MADE: '📊',
  LEARNING_OCCURRED: '🧠', MEMORY_CONSOLIDATED: '💾', IDENTITY_CHANGED: '🦋',
  EVOLUTION_EVENT: '🌱', ERROR_RECORDED: '⚠️', TICK_COMPLETED: '⏱️',
  EXPERIENCE_PROCESSED: '📥',
};

const EventColor: Record<string, string> = {
  KNOWLEDGE_CREATED: 'border-emerald-500/50', KNOWLEDGE_UPDATED: 'border-blue-500/50',
  BELIEF_FORMED: 'border-amber-500/50', BELIEF_UPDATED: 'border-violet-500/50',
  SIMULATION_CREATED: 'border-cyan-500/50', PREDICTION_MADE: 'border-rose-500/50',
  LEARNING_OCCURRED: 'border-green-500/50', ERROR_RECORDED: 'border-red-500/50',
};

const CognitiveTimeline: React.FC<Props> = ({ baseUrl }) => {
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchTimeline = async () => {
    setLoading(true);
    try {
      const res = await authedFetch(`${baseUrl}/observatory/v2/timeline?limit=30`);
      const json = await res.json();
      setEvents(json.events || []);
    } catch { /* ignore */ }
    setLoading(false);
  };

  useLiveRefresh(fetchTimeline, 5000, [baseUrl]);

  const formatTime = (ts: number) => {
    const d = new Date(ts * 1000);
    return d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-bold text-white">Cognitive Timeline</h3>
        <button onClick={fetchTimeline} className="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-700">
          {loading ? '...' : 'Refresh'}
        </button>
      </div>

      {events.length === 0 ? (
        <div className="text-center text-gray-500 py-8">
          <p>Nessun evento cognitivo registrato.</p>
          <p className="text-xs mt-2">Gli eventi appaiono qui in tempo reale.</p>
        </div>
      ) : (
        <div className="space-y-2 max-h-96 overflow-y-auto pr-2">
          {events.map((evt) => (
            <div
              key={evt.id}
              className={`flex items-start gap-3 bg-gray-800/30 rounded-xl p-3 border-l-4 ${EventColor[evt.event_type] || 'border-gray-600/50'} hover:bg-gray-800/50 transition-colors`}
            >
              <span className="text-lg mt-0.5">{EventIcon[evt.event_type] || '📌'}</span>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-white truncate">{evt.event_type.replace(/_/g, ' ')}</span>
                  <span className="text-2xs text-gray-500 ml-2">{formatTime(evt.timestamp)}</span>
                </div>
                <div className="flex items-center gap-3 mt-1 text-2xs text-gray-500">
                  <span>{evt.source || evt.component || '—'}</span>
                  {typeof evt.impact_score === 'number' && evt.impact_score !== 0 && (
                    <span className={evt.impact_score > 0 ? 'text-emerald-400' : 'text-rose-400'}>
                      impact: {evt.impact_score > 0 ? '+' : ''}{evt.impact_score.toFixed(2)}
                    </span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default CognitiveTimeline;
