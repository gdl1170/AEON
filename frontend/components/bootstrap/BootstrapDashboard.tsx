import React, { useEffect, useState, useCallback } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || '';

interface FoundationDomain {
  domain: string;
  concept_count: number;
  avg_understanding: number;
  coverage: number;
}

interface PackInfo {
  pack_id: string;
  name: string;
  version: string;
  domain?: string;
  organization?: string;
  description: string;
  concept_count: number;
  active: boolean;
  installed_at: number;
}

interface CognitiveFitness {
  knowledge: number;
  belief_calibration: number;
  understanding: number;
  self_knowledge: number;
  prediction_accuracy: number;
  simulation_quality: number;
  overall: number;
}

interface BootstrapState {
  genome: any;
  foundation: {
    total_domains: number;
    total_concepts: number;
    domains: FoundationDomain[];
    domain_packs_installed: number;
    organization_packs_installed: number;
  };
  domain_packs: PackInfo[];
  organization_packs: PackInfo[];
  current_maturity: string;
  bootstrap_complete: boolean;
  bootstrap_time_seconds: number;
  fitness: CognitiveFitness | null;
  fitness_trend: { trend: string; overall_start: number; overall_end: number; delta: number };
}

const BootstrapDashboard: React.FC = () => {
  const [state, setState] = useState<BootstrapState | null>(null);
  const [activeTab, setActiveTab] = useState<'overview' | 'domains' | 'packs' | 'fitness' | 'snapshots'>('overview');
  const [loading, setLoading] = useState(false);
  const [bootstrapRunning, setBootstrapRunning] = useState(false);

  const fetchState = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/bootstrap/status`);
      if (res.ok) setState(await res.json());
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => { fetchState(); }, [fetchState]);

  const runBootstrap = async (level: string) => {
    setBootstrapRunning(true);
    try {
      await fetch(`${API_BASE}/api/v1/bootstrap/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ level }),
      });
      await fetchState();
    } catch {}
    setBootstrapRunning(false);
  };

  const tabs = [
    { id: 'overview' as const, label: 'Overview' },
    { id: 'domains' as const, label: 'Foundation' },
    { id: 'packs' as const, label: 'Packs' },
    { id: 'fitness' as const, label: 'Fitness' },
    { id: 'snapshots' as const, label: 'Snapshots' },
  ];

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center text-sm font-bold">B</div>
          <div>
            <h1 className="text-xl font-bold">AEON Cognitive Bootstrap</h1>
            <p className="text-xs text-gray-400">Cognitive Genome &bull; Foundation Knowledge &bull; Domain Packs</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{state ? `Maturity: ${state.current_maturity}` : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={fetchState} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              activeTab === tab.id ? 'bg-amber-600 text-white' : 'bg-gray-800/60 text-gray-400 hover:bg-gray-700/60'
            }`}>{tab.label}</button>
        ))}
      </div>

      {activeTab === 'overview' && (
        <div className="space-y-6">
          {state && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <MetricCard label="Maturity Level" value={state.current_maturity} color="text-amber-400" />
                <MetricCard label="Foundation Domains" value={String(state.foundation.total_domains)} color="text-blue-400" />
                <MetricCard label="Foundation Concepts" value={String(state.foundation.total_concepts)} color="text-cyan-400" />
                <MetricCard label="Bootstrap Time" value={`${state.bootstrap_time_seconds.toFixed(2)}s`} color="text-gray-400" />
                <MetricCard label="Domain Packs" value={String(state.foundation.domain_packs_installed)} color="text-violet-400" />
                <MetricCard label="Org Packs" value={String(state.foundation.organization_packs_installed)} color="text-green-400" />
                <MetricCard label="Bootstrap Complete" value={state.bootstrap_complete ? 'Yes' : 'No'} color={state.bootstrap_complete ? 'text-emerald-400' : 'text-rose-400'} />
                {state.fitness && <MetricCard label="Fitness Overall" value={`${(state.fitness.overall * 100).toFixed(0)}%`} color="text-amber-400" />}
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
                <h3 className="text-sm font-semibold text-gray-300 mb-3">Cognitive Genome</h3>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
                  {state.genome && Object.entries(state.genome.protocols || {}).map(([k, v]) => (
                    <div key={k} className="bg-gray-800/60 rounded p-2">
                      <span className="text-amber-400 capitalize">{k.replace(/_/g, ' ')}</span>
                      <div className="text-gray-500 mt-0.5">{Array.isArray(v) ? v.join(', ') : String(v).slice(0, 60)}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="flex gap-3">
                <button onClick={() => runBootstrap('seed')} disabled={bootstrapRunning}
                  className="px-4 py-2 rounded-lg text-sm bg-gray-800 hover:bg-gray-700 text-gray-300 border border-gray-700 disabled:opacity-40">Bootstrap SEED</button>
                <button onClick={() => runBootstrap('scholar')} disabled={bootstrapRunning}
                  className="px-4 py-2 rounded-lg text-sm bg-blue-800 hover:bg-blue-700 text-blue-200 border border-blue-700 disabled:opacity-40">Bootstrap SCHOLAR</button>
                <button onClick={() => runBootstrap('professional')} disabled={bootstrapRunning}
                  className="px-4 py-2 rounded-lg text-sm bg-violet-800 hover:bg-violet-700 text-violet-200 border border-violet-700 disabled:opacity-40">Bootstrap PROFESSIONAL</button>
              </div>
              {bootstrapRunning && <p className="text-xs text-gray-500 mt-2">Running bootstrap...</p>}
            </>
          )}
        </div>
      )}

      {activeTab === 'domains' && state && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {state.foundation.domains.map(d => (
              <div key={d.domain} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
                <h3 className="text-sm font-semibold text-gray-200 capitalize mb-2">{d.domain.replace(/_/g, ' ')}</h3>
                <div className="space-y-2 text-xs">
                  <div className="flex justify-between"><span className="text-gray-500">Concepts:</span><span className="text-gray-300">{d.concept_count}</span></div>
                  <div className="flex justify-between"><span className="text-gray-500">Understanding:</span><span className="text-gray-300">{(d.avg_understanding * 100).toFixed(0)}%</span></div>
                  <div className="flex justify-between"><span className="text-gray-500">Coverage:</span><span className="text-gray-300">{(d.coverage * 100).toFixed(0)}%</span></div>
                </div>
                <div className="mt-2 w-full h-1.5 bg-gray-700 rounded-full overflow-hidden">
                  <div className="h-full bg-gradient-to-r from-amber-500 to-orange-500 rounded-full" style={{width: `${d.coverage * 100}%`}} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === 'packs' && (
        <div className="space-y-6">
          <div>
            <h3 className="text-sm font-semibold text-gray-300 mb-2">Domain Packs ({state?.foundation.domain_packs_installed || 0})</h3>
            {state && state.domain_packs.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {state.domain_packs.map(p => (
                  <div key={p.pack_id} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
                    <div className="flex items-center justify-between mb-2">
                      <h4 className="text-sm font-semibold text-gray-200">{p.name}</h4>
                      <span className={`px-2 py-0.5 rounded text-xs ${p.active ? 'bg-emerald-900/50 text-emerald-300' : 'bg-gray-700/50 text-gray-500'}`}>{p.active ? 'active' : 'inactive'}</span>
                    </div>
                    <p className="text-xs text-gray-500 mb-1">{p.description}</p>
                    <div className="text-xs text-gray-500">Domain: {p.domain} | v{p.version} | {p.concept_count} concepts</div>
                  </div>
                ))}
              </div>
            ) : <p className="text-sm text-gray-500">No domain packs installed. Use the API to install them.</p>}
          </div>
          <div>
            <h3 className="text-sm font-semibold text-gray-300 mb-2">Organization Packs ({state?.foundation.organization_packs_installed || 0})</h3>
            {state && state.organization_packs.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {state.organization_packs.map(p => (
                  <div key={p.pack_id} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
                    <h4 className="text-sm font-semibold text-gray-200 mb-1">{p.name}</h4>
                    <p className="text-xs text-gray-500">{p.description}</p>
                    <div className="text-xs text-gray-500 mt-1">{p.organization} | {p.concept_count} concepts</div>
                  </div>
                ))}
              </div>
            ) : <p className="text-sm text-gray-500">No organization packs installed.</p>}
          </div>
        </div>
      )}

      {activeTab === 'fitness' && state && (
        <div className="space-y-6">
          {state.fitness && (
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
              <MetricCard label="Knowledge" value={`${(state.fitness.knowledge * 100).toFixed(0)}%`} color="text-blue-400" />
              <MetricCard label="Understanding" value={`${(state.fitness.understanding * 100).toFixed(0)}%`} color="text-cyan-400" />
              <MetricCard label="Belief Calibration" value={`${(state.fitness.belief_calibration * 100).toFixed(0)}%`} color="text-violet-400" />
              <MetricCard label="Self Knowledge" value={`${(state.fitness.self_knowledge * 100).toFixed(0)}%`} color="text-green-400" />
              <MetricCard label="Prediction Accuracy" value={`${(state.fitness.prediction_accuracy * 100).toFixed(0)}%`} color="text-amber-400" />
              <MetricCard label="Overall Fitness" value={`${(state.fitness.overall * 100).toFixed(0)}%`} color="text-rose-400" />
            </div>
          )}
          <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
            <h3 className="text-sm font-semibold text-gray-300 mb-2">Fitness Trend</h3>
            <div className="text-xs space-y-1">
              <div><span className="text-gray-500">Trend:</span> <span className={state.fitness_trend.trend === 'improving' ? 'text-emerald-400' : state.fitness_trend.trend === 'declining' ? 'text-rose-400' : 'text-gray-300'}>{state.fitness_trend.trend}</span></div>
              <div><span className="text-gray-500">Overall Delta:</span> <span className={state.fitness_trend.delta >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{(state.fitness_trend.delta * 100).toFixed(2)}%</span></div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'snapshots' && (
        <SnapshotView apiBase={API_BASE} />
      )}
    </div>
  );
};

const MetricCard: React.FC<{ label: string; value: string; color: string }> = ({ label, value, color }) => (
  <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
    <p className="text-xs text-gray-500 mb-1">{label}</p>
    <p className={`text-2xl font-bold ${color}`}>{value}</p>
  </div>
);

const SnapshotView: React.FC<{ apiBase: string }> = ({ apiBase }) => {
  const [snapshots, setSnapshots] = useState<any[]>([]);

  useEffect(() => {
    fetch(`${apiBase}/api/v1/bootstrap/snapshots`)
      .then(r => r.json())
      .then(d => setSnapshots(d.snapshots || []))
      .catch(() => {});
  }, [apiBase]);

  return (
    <div>
      {snapshots.length === 0 ? (
        <p className="text-sm text-gray-500">No snapshots created yet.</p>
      ) : (
        <div className="space-y-2">
          {snapshots.map(s => (
            <div key={s.snapshot_id} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-mono text-gray-400">{s.snapshot_id}</span>
                  <span className="ml-3 text-sm text-gray-200 capitalize">{s.maturity_level}</span>
                  <span className="ml-3 text-xs text-gray-500">{new Date(s.timestamp * 1000).toLocaleString()}</span>
                </div>
                <span className="text-sm font-semibold text-amber-400">{(s.fitness_overall * 100).toFixed(0)}%</span>
              </div>
            </div>
          ))}
        </div>
      )}
      <button onClick={async () => {
        await fetch(`${apiBase}/api/v1/bootstrap/create-snapshot`, { method: 'POST' });
        const r = await fetch(`${apiBase}/api/v1/bootstrap/snapshots`);
        const d = await r.json();
        setSnapshots(d.snapshots || []);
      }} className="mt-4 px-4 py-2 rounded-lg text-sm bg-amber-800 hover:bg-amber-700 text-amber-200 border border-amber-700">
        Create Snapshot
      </button>
    </div>
  );
};

export default BootstrapDashboard;
