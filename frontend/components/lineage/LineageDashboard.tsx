import React, { useEffect, useState, useCallback } from 'react';
import CognitiveBirth from './CognitiveBirth';
import LineageExplorer from './LineageExplorer';
import SnapshotComparison from './SnapshotComparison';
import { api } from '../../lib/api';

const LineageDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'birth' | 'explorer' | 'snapshots' | 'compare'>('explorer');
  const [hasLineage, setHasLineage] = useState(false);
  const [lineageId, setLineageId] = useState('');
  const [rootSnapshot, setRootSnapshot] = useState<any>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [loading, setLoading] = useState(true);

  const check = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/v1/lineage/tree');
      if (res.ok) {
        const data = await res.json();
        if (data.nodes && data.nodes.length > 0) {
          setHasLineage(true);
          setLineageId(data.lineage_id || '');
          const root = data.nodes.find((n: any) => !n.parent);
          if (root) setRootSnapshot(root);
        } else {
          setHasLineage(false);
          setActiveTab('birth');
        }
      }
    } catch {} finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { check(); }, [refreshKey]);

  const handleBirthComplete = () => {
    setRefreshKey(k => k + 1);
    setActiveTab('explorer');
  };

  const tabs = [
    { id: 'birth' as const, label: hasLineage ? 'Current Birth' : 'Cognitive Birth', icon: hasLineage ? '✦' : '✦' },
    { id: 'explorer' as const, label: 'Lineage Explorer', icon: '◈' },
    { id: 'snapshots' as const, label: 'Snapshots', icon: '◇' },
    { id: 'compare' as const, label: 'Comparison', icon: '⇔' },
  ];

  const typeColor = (t: string) => {
    const map: Record<string, string> = {
      empty: 'bg-gray-700 text-gray-300',
      foundation: 'bg-blue-900/50 text-blue-300',
      scholar: 'bg-violet-900/50 text-violet-300',
      domain_expert: 'bg-amber-900/50 text-amber-300',
      enterprise: 'bg-emerald-900/50 text-emerald-300',
      personal: 'bg-cyan-900/50 text-cyan-300',
    };
    return map[t] || 'bg-gray-700 text-gray-400';
  };

  return (
    <div className="p-4 md:p-6 space-y-4">
      <div className="flex items-center gap-3 mb-2">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-sm font-bold">L</div>
        <div>
          <h1 className="text-lg font-bold text-white">Cognitive Snapshot & Lineage System</h1>
          <p className="text-xs text-gray-400">Birth · Evolution · Branching · Continuity</p>
        </div>
      </div>

      {lineageId && (
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <div className="w-2 h-2 rounded-full bg-emerald-400" />
          <span>Lineage: <span className="font-mono">{lineageId}</span></span>
        </div>
      )}

      <div className="flex gap-1 overflow-x-auto pb-2">
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
              activeTab === tab.id
                ? 'bg-primary/20 text-primary border border-primary/30'
                : 'text-gray-400 border border-transparent hover:border-white/10'
            }`}>
            <span>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      <div className="min-h-[300px]">
        {activeTab === 'birth' && !hasLineage && (
          <CognitiveBirth onBirthComplete={handleBirthComplete} />
        )}

        {activeTab === 'birth' && hasLineage && (
          <div className="max-w-3xl mx-auto space-y-4">
            <div className="glass rounded-xl p-6 border border-white/5">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center text-lg">✦</div>
                  <div>
                    <h2 className="text-base font-semibold text-white">Active Cognitive State</h2>
                    <p className="text-xs text-gray-500">AEON has been initialized and is running</p>
                  </div>
                </div>
                <span className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
              </div>

              {rootSnapshot && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                  <div className="glass rounded-xl p-3 border border-white/5 text-center">
                    <div className="text-[10px] text-gray-500 uppercase">Type</div>
                    <div className={`mt-1 inline-block px-2 py-0.5 rounded text-xs font-medium ${typeColor(rootSnapshot.snap_type)}`}>
                      {rootSnapshot.snap_type}
                    </div>
                  </div>
                  <div className="glass rounded-xl p-3 border border-white/5 text-center">
                    <div className="text-[10px] text-gray-500 uppercase">Name</div>
                    <div className="text-sm font-semibold text-white mt-1">{rootSnapshot.name}</div>
                  </div>
                  <div className="glass rounded-xl p-3 border border-white/5 text-center">
                    <div className="text-[10px] text-gray-500 uppercase">Fitness</div>
                    <div className="text-sm font-bold text-amber-400 mt-1">{(rootSnapshot.fitness * 100).toFixed(1)}%</div>
                  </div>
                  <div className="glass rounded-xl p-3 border border-white/5 text-center">
                    <div className="text-[10px] text-gray-500 uppercase">Created</div>
                    <div className="text-xs text-gray-300 mt-1">{new Date(rootSnapshot.timestamp * 1000).toLocaleDateString()}</div>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap gap-3 pt-2">
                <button onClick={() => setActiveTab('explorer')}
                  className="px-4 py-2 rounded-lg text-xs font-medium bg-purple-600 hover:bg-purple-500 text-white transition-colors">
                  Explore Lineage
                </button>
                <button onClick={() => setActiveTab('snapshots')}
                  className="px-4 py-2 rounded-lg text-xs font-medium bg-white/10 hover:bg-white/15 text-white transition-colors">
                  Manage Snapshots
                </button>
                <button onClick={() => setActiveTab('compare')}
                  className="px-4 py-2 rounded-lg text-xs font-medium bg-white/10 hover:bg-white/15 text-white transition-colors">
                  Compare Snapshots
                </button>
              </div>
            </div>

            <details className="glass rounded-xl border border-white/5">
              <summary className="px-4 py-3 text-xs text-gray-400 cursor-pointer hover:text-white transition-colors select-none">
                Create new birth (re-initialize)
              </summary>
              <div className="px-4 pb-4">
                <p className="text-[10px] text-gray-500 mb-3">
                  This will create a new lineage branch. The current cognitive state will be preserved as the root of the existing lineage.
                </p>
                <CognitiveBirth onBirthComplete={handleBirthComplete} />
              </div>
            </details>
          </div>
        )}

        {activeTab === 'explorer' && (
          hasLineage ? <LineageExplorer /> : (
            <div className="text-center py-12 text-gray-500">
              <p className="text-sm mb-2">No lineage found</p>
              <p className="text-xs">Perform Cognitive Birth to start your AEON lineage</p>
            </div>
          )
        )}

        {activeTab === 'snapshots' && (
          hasLineage ? <SnapshotList /> : (
            <div className="text-center py-12 text-gray-500">
              <p className="text-sm mb-2">No snapshots found</p>
              <p className="text-xs">Create snapshots after Cognitive Birth</p>
            </div>
          )
        )}

        {activeTab === 'compare' && (
          hasLineage ? <SnapshotComparison /> : (
            <div className="text-center py-12 text-gray-500">
              <p className="text-sm mb-2">No data to compare</p>
              <p className="text-xs">Perform Cognitive Birth and create snapshots first</p>
            </div>
          )
        )}
      </div>
    </div>
  );
};

const SnapshotList: React.FC = () => {
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [creating, setCreating] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);

  useEffect(() => {
    api('/api/v1/lineage/snapshots')
      .then(r => r.json())
      .then(d => setSnapshots(d.snapshots || []))
      .catch(() => {});
  }, []);

  const handleCreate = async () => {
    setCreating(true);
    try {
      const res = await api('/api/v1/lineage/snapshots/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: `Snapshot ${snapshots.length + 1}`, reason: 'manual' }),
      });
      if (res.ok) {
        const data = await res.json();
        setSnapshots(prev => [...prev, data.snapshot]);
      }
    } catch {}
    setCreating(false);
  };

  const handleExport = async (id: string) => {
    setExporting(id);
    try {
      const res = await api(`/api/v1/lineage/export/${id}`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        const blob = new Blob([JSON.stringify(data.export, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `aeon-snapshot-${id}.json`;
        a.click();
        URL.revokeObjectURL(url);
      }
    } catch {}
    setExporting(null);
  };

  return (
    <div className="space-y-3 max-w-4xl mx-auto">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">All Snapshots ({snapshots.length})</h3>
        <button onClick={handleCreate} disabled={creating}
          className="px-4 py-1.5 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 disabled:opacity-40 transition-colors">
          {creating ? 'Creating...' : '+ Create Snapshot'}
        </button>
      </div>

      {snapshots.length === 0 ? (
        <p className="text-sm text-gray-500 text-center py-8">No snapshots yet</p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {snapshots.map(s => (
            <div key={s.snapshot_id} className="glass rounded-xl p-4 border border-white/5">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-white">{s.name}</span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] bg-white/10 text-gray-400">{s.snap_type}</span>
                </div>
                <span className="text-xs text-amber-400 font-mono">v{s.version}</span>
              </div>
              <div className="text-xs text-gray-500 space-y-0.5">
                <div>Created: {new Date(s.creation_date * 1000).toLocaleString()}</div>
                <div>Fitness: <span className="text-amber-400">{(s.cognitive_fitness?.overall || 0) * 100}%</span></div>
                <div>ID: <span className="font-mono text-gray-400">{s.snapshot_id}</span></div>
              </div>
              <button onClick={() => handleExport(s.snapshot_id)} disabled={exporting === s.snapshot_id}
                className="mt-2 px-2 py-1 rounded text-[10px] bg-white/10 hover:bg-white/15 text-gray-400 disabled:opacity-40 transition-colors">
                {exporting === s.snapshot_id ? 'Exporting...' : 'Export'}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default LineageDashboard;
