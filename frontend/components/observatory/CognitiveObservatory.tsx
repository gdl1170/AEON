import React, { useEffect, useState, useCallback } from 'react';
import CognitiveDashboard from './CognitiveDashboard';
import KnowledgeExplorer from './KnowledgeExplorer';
import BeliefMonitor from './BeliefMonitor';
import UnderstandingMap from './UnderstandingMap';
import SimulationViewer from './SimulationViewer';
import CognitiveTimeline from './CognitiveTimeline';
import CognitiveCapabilities from './CognitiveCapabilities';

const API_BASE = `${process.env.NEXT_PUBLIC_API_URL || ''}/api/v1`;

interface ObservableState {
  knowledge: { objects: number; validated: number; domains: string[] };
  belief: { total: number; supported: number; uncertain: number };
  understanding: { average_level: number; gaps: number };
  simulation: { total: number; accuracy: number };
  metacognition: { known_unknowns: number; confidence_calibration: number };
  evolution: { learning_events: number; growth_index: number };
}

type TabId = 'dashboard' | 'capabilities' | 'knowledge' | 'beliefs' | 'understanding' | 'simulations' | 'timeline';

const CognitiveObservatory: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabId>('dashboard');
  const [observableState, setObservableState] = useState<ObservableState | null>(null);
  const [fitness, setFitness] = useState<Record<string, number> | null>(null);
  const [loading, setLoading] = useState(false);

  const fetchState = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/observatory/v2/state`);
      const json = await res.json();
      if (json.observable) setObservableState(json.observable);
      if (json.fitness) setFitness(json.fitness);
    } catch {
      // Fallback: show default state
      setObservableState({
        knowledge: { objects: 0, validated: 0, domains: [] },
        belief: { total: 0, supported: 0, uncertain: 0 },
        understanding: { average_level: 0, gaps: 0 },
        simulation: { total: 0, accuracy: 0 },
        metacognition: { known_unknowns: 0, confidence_calibration: 0 },
        evolution: { learning_events: 0, growth_index: 0 },
      });
    }
    setLoading(false);
  }, []);

  useEffect(() => { fetchState(); }, [fetchState]);

  const tabs: { id: TabId; label: string; icon: string }[] = [
    { id: 'dashboard', label: 'Dashboard', icon: '📊' },
    { id: 'capabilities', label: 'Capabilities', icon: '⚡' },
    { id: 'knowledge', label: 'Knowledge', icon: '📖' },
    { id: 'beliefs', label: 'Beliefs', icon: '🎯' },
    { id: 'understanding', label: 'Understanding', icon: '🧠' },
    { id: 'simulations', label: 'Simulations', icon: '🔮' },
    { id: 'timeline', label: 'Timeline', icon: '⏱️' },
  ];

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      {/* Header */}
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-pink-500 to-violet-600 flex items-center justify-center text-sm font-bold">
            C
          </div>
          <div>
            <h1 className="text-xl font-bold">Cognitive Observatory</h1>
            <p className="text-xs text-gray-400">Subjective-Cognitive Metrics</p>
          </div>
        </div>
      </div>

      {/* Connection Status */}
      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${observableState ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{observableState ? 'Connected' : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchState} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      {/* Navigation Tabs */}
      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              activeTab === tab.id
                ? 'bg-pink-600 text-white'
                : 'bg-gray-800/60 text-gray-400 hover:bg-gray-700/60'
            }`}
          >
            <span>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="min-h-[400px]">
        {activeTab === 'dashboard' && (
          <CognitiveDashboard state={observableState} fitness={fitness} onRefresh={fetchState} />
        )}
        {activeTab === 'capabilities' && <CognitiveCapabilities />}
        {activeTab === 'knowledge' && <KnowledgeExplorer baseUrl={API_BASE} />}
        {activeTab === 'beliefs' && <BeliefMonitor baseUrl={API_BASE} />}
        {activeTab === 'understanding' && (
          <UnderstandingMap
            data={observableState ? {
              recognition: observableState.understanding.average_level,
              description: Math.max(0, observableState.understanding.average_level - 0.1),
              structure: Math.max(0, observableState.understanding.average_level - 0.2),
              explanation: Math.max(0, observableState.understanding.average_level - 0.3),
              prediction: Math.max(0, observableState.understanding.average_level - 0.4),
              transfer: Math.max(0, observableState.understanding.average_level - 0.5),
            } : null}
            baseUrl={API_BASE}
          />
        )}
        {activeTab === 'simulations' && <SimulationViewer baseUrl={API_BASE} />}
        {activeTab === 'timeline' && <CognitiveTimeline baseUrl={API_BASE} />}
      </div>

      {/* Footer */}
      <div className="mt-8 pt-4 border-t border-gray-800 text-2xs text-gray-600 flex items-center justify-between">
        <span>AEON Cognitive Observatory Layer v1.0</span>
        <span>Knowledge ≠ Belief &bull; Simulation ≠ Reality &bull; Prediction ≠ Observation</span>
      </div>
    </div>
  );
};

export default CognitiveObservatory;
