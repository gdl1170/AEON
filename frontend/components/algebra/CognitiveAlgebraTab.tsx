import React, { useEffect, useState, useCallback, useRef } from 'react';
import { useLanguage } from '../../contexts/LanguageContext';
import { api } from '../../lib/api';
import AlgebraStateGraph from './AlgebraStateGraph';
import CognitiveFitnessPanel from './CognitiveFitnessPanel';
import CognitiveEvolutionTimeline from './CognitiveEvolutionTimeline';
import SnapshotComparisonPanel from './SnapshotComparisonPanel';
import AlgebraActions from './AlgebraActions';

interface AlgebraState {
  algebra_state: {
    knowledge_space: Record<string, number | string>;
    belief_space: Record<string, unknown>;
    understanding_space: Record<string, number>;
    identity_space: Record<string, unknown>;
    goal_space: Record<string, unknown>;
    memory_space: Record<string, unknown>;
    world_model: Record<string, unknown>;
    metacognition_space: Record<string, unknown>;
    cognitive_fitness: Record<string, number>;
    timestamp: number;
  };
  fitness: Record<string, number> | null;
}

type TabId = 'state' | 'fitness' | 'evolution' | 'comparison' | 'operators' | 'history' | 'actions';

function SectionCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

const operatorColors: Record<string, string> = {
  knowledge_integration: 'text-purple-400 bg-purple-400/10',
  belief_revision: 'text-blue-400 bg-blue-400/10',
  understanding_mapping: 'text-emerald-400 bg-emerald-400/10',
  simulation: 'text-cyan-400 bg-cyan-400/10',
  evolution: 'text-amber-400 bg-amber-400/10',
  metacognition: 'text-pink-400 bg-pink-400/10',
};

const CognitiveAlgebraTab: React.FC = () => {
  const { t } = useLanguage();
  const [activeTab, setActiveTab] = useState<TabId>('state');
  const [algebraState, setAlgebraState] = useState<AlgebraState | null>(null);
  const [operators, setOperators] = useState<Record<string, boolean> | null>(null);
  const [events, setEvents] = useState<unknown[]>([]);
  const [filterOp, setFilterOp] = useState('');
  const [error, setError] = useState<string | null>(null);
  const prevFitness = useRef<Record<string, number> | null>(null);

  const fetchState = useCallback(async () => {
    setError(null);
    try {
      const [stateRes, opRes, evtRes] = await Promise.all([
        api('/api/v1/algebra/state'),
        api('/api/v1/algebra/operators'),
        api('/api/v1/algebra/events?limit=50'),
      ]);
      if (stateRes.ok) {
        const d = await stateRes.json();
        prevFitness.current = algebraState?.fitness ?? null;
        setAlgebraState(d);
      }
      if (opRes.ok) {
        const opData = await opRes.json();
        setOperators(opData.operators);
      }
      if (evtRes.ok) {
        const evtData = await evtRes.json();
        setEvents(evtData.events);
      }
    } catch {
      setError('Failed to fetch algebra state');
    }
  }, []);

  useEffect(() => { fetchState(); const interval = setInterval(fetchState, 5000); return () => clearInterval(interval); }, [fetchState]);

  const tabs: { id: TabId; label: string; icon: string }[] = [
    { id: 'state', label: t.algebra?.state ?? 'State', icon: '⊞' },
    { id: 'fitness', label: t.algebra?.fitness ?? 'Fitness', icon: '📈' },
    { id: 'evolution', label: t.algebra?.evolutionTimeline ?? 'Timeline', icon: '⏳' },
    { id: 'comparison', label: t.algebra?.snapshotComparison ?? 'Compare', icon: '⇄' },
    { id: 'operators', label: t.algebra?.operators ?? 'Ops', icon: '⚙' },
    { id: 'actions', label: 'Actions', icon: '🎮' },
    { id: 'history', label: t.algebra?.history ?? 'History', icon: '📋' },
  ];

  const ak = algebraState?.algebra_state;
  const fitness = algebraState?.fitness ?? ak?.cognitive_fitness;
  const filteredEvents = (events as any[]).filter(e => !filterOp || e.operator === filterOp);
  const opTypes = Array.from(new Set((events as any[]).map(e => e.operator).filter(Boolean))) as string[];

  function Trend({ curr, prev }: { curr: number; prev: number | undefined }) {
    if (prev === undefined || Math.abs(curr - prev) < 0.001) return null;
    return curr > prev ? <span className="text-green-400 ml-1">↑</span> : <span className="text-red-400 ml-1">↓</span>;
  }

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center text-sm font-bold">A</div>
          <div>
            <h1 className="text-xl font-bold">Cognitive Algebra</h1>
            <p className="text-xs text-gray-400">Algebraic Model of Cognition</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${algebraState ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{algebraState ? 'Active' : 'Idle'}</span>
        {error && <span className="text-red-400 ml-2">{error}</span>}
        <button onClick={fetchState} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              activeTab === tab.id
                ? 'bg-indigo-600 text-white'
                : 'bg-gray-800/60 text-gray-400 hover:bg-gray-700/60'
            }`}>
            <span>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      <div className="min-h-[400px]">
        {activeTab === 'state' && ak && <AlgebraStateGraph algebraState={ak} />}
        {activeTab === 'state' && !ak && !error && (
          <div className="text-center py-12 text-gray-500">No algebra state available. Use Actions to create one.</div>
        )}

        {activeTab === 'fitness' && (
          <CognitiveFitnessPanel
            fitness={fitness as Record<string, number> | null}
            onRecalculate={async () => {
              await api('/api/v1/algebra/fitness', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
              fetchState();
            }}
          />
        )}

        {activeTab === 'evolution' && (
          <CognitiveEvolutionTimeline events={events} fitness={fitness as Record<string, number> | null} />
        )}

        {activeTab === 'comparison' && <SnapshotComparisonPanel />}

        {activeTab === 'operators' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {operators && Object.entries(operators).map(([name, active]) => (
              <div key={name} className={`bg-gray-800/40 rounded-lg p-4 border ${active ? 'border-gray-700/50' : 'border-gray-700/30 opacity-50'}`}>
                <div className="flex items-center gap-2 mb-2">
                  <div className={`w-2 h-2 rounded-full ${active ? 'bg-green-400' : 'bg-gray-600'}`} />
                  <span className="text-sm font-medium text-white capitalize">{name.replace(/_/g, ' ')}</span>
                </div>
                <span className={`text-[10px] ${active ? 'text-green-400' : 'text-gray-500'}`}>{active ? 'Active' : 'Inactive'}</span>
              </div>
            ))}
            {!operators && <div className="col-span-full text-center py-8 text-gray-500">Loading operators...</div>}
          </div>
        )}

        {activeTab === 'actions' && <AlgebraActions onActionComplete={fetchState} />}

        {activeTab === 'history' && (
          <SectionCard title={`Event History (${filteredEvents.length})`}>
            {opTypes.length > 0 && (
              <div className="flex gap-1 mb-3 flex-wrap">
                <button onClick={() => setFilterOp('')}
                  className={`text-[10px] px-2 py-0.5 rounded ${!filterOp ? 'bg-indigo-600 text-white' : 'text-gray-500 hover:text-white'}`}>
                  All
                </button>
                {opTypes.map(op => (
                  <button key={op} onClick={() => setFilterOp(op)}
                    className={`text-[10px] px-2 py-0.5 rounded ${filterOp === op ? 'bg-indigo-600 text-white' : 'text-gray-500 hover:text-white'}`}>
                    {op.replace(/_/g, ' ')}
                  </button>
                ))}
              </div>
            )}
            <div className="space-y-1 max-h-96 overflow-auto">
              {filteredEvents.length === 0 && <div className="text-center py-8 text-gray-500">No events recorded yet</div>}
              {filteredEvents.map((evt: any, i: number) => (
                <div key={evt.event_id || i} className="flex items-start gap-3 p-3 rounded-lg bg-gray-800/40 border border-gray-700/50">
                  <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-mono shrink-0 ${operatorColors[evt.operator] || 'text-gray-400 bg-white/5'}`}>
                    {evt.operator ? evt.operator.charAt(0).toUpperCase() : '?'}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium text-white capitalize">{evt.operator?.replace(/_/g, ' ') || 'Unknown'}</span>
                      <span className="text-[10px] text-gray-500">{new Date(evt.timestamp * 1000).toLocaleTimeString()}</span>
                    </div>
                    {evt.delta && (
                      <div className="text-[10px] text-gray-400 mt-0.5 truncate">
                        {Object.entries(evt.delta).filter(([_, v]) => typeof v === 'number').map(([k, v]) => `${k}: ${(v as number).toFixed(3)}`).join(' | ')}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </SectionCard>
        )}
      </div>

      <div className="text-[10px] text-gray-600 flex items-center justify-between pt-4 border-t border-gray-700/50">
        <span>AEON Cognitive Algebra Layer v1.0</span>
        <span>S ⊗ Ω ⊕ ρ τ σ μ</span>
      </div>
    </div>
  );
};

export default CognitiveAlgebraTab;
