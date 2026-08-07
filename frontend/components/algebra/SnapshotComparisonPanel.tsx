import React, { useState, useEffect } from 'react';
import { api } from '../../lib/api';

const SnapshotComparisonPanel: React.FC = () => {
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [snapA, setSnapA] = useState('current');
  const [snapB, setSnapB] = useState('current');
  const [distance, setDistance] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api('/api/v1/lineage/tree')
      .then(r => r.json())
      .then(data => {
        const nodes = data.nodes || data.tree?.nodes || [];
        setSnapshots(nodes);
        setLoaded(true);
      })
      .catch(() => setLoaded(true));
  }, []);

  const compare = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api(`/api/v1/algebra/distance/${snapA}/${snapB}`);
      if (!res.ok) throw new Error('Compare failed');
      const data = await res.json();
      setDistance(data.distance);
    } catch (e: any) {
      setError(e.message);
    }
    setLoading(false);
  };

  const MetricCard = ({ label, value, color }: { label: string; value: number; color: string }) => (
    <div className="glass rounded-xl p-4 border border-white/5 text-center">
      <div className="text-[10px] text-gray-500 uppercase tracking-wider mb-1">{label}</div>
      <div className={`text-lg font-bold ${color}`}>{(value * 100).toFixed(1)}%</div>
    </div>
  );

  return (
    <div className="max-w-3xl mx-auto">
      <h3 className="text-sm font-medium text-white mb-4">Snapshot Comparison</h3>

      <div className="flex flex-wrap gap-3 mb-4 items-end">
        <div>
          <label className="text-[10px] text-gray-500 block mb-1">State A</label>
          <select value={snapA} onChange={e => setSnapA(e.target.value)}
            className="bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white">
            <option value="current">Current State</option>
            {snapshots.map((s: any) => (
              <option key={s.snapshot_id || s.id} value={s.snapshot_id || s.id}>{s.name || s.snapshot_id || s.id}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-[10px] text-gray-500 block mb-1">State B</label>
          <select value={snapB} onChange={e => setSnapB(e.target.value)}
            className="bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white">
            <option value="current">Current State</option>
            {snapshots.map((s: any) => (
              <option key={s.snapshot_id || s.id} value={s.snapshot_id || s.id}>{s.name || s.snapshot_id || s.id}</option>
            ))}
          </select>
        </div>
        <button onClick={compare} disabled={loading || !loaded}
          className="px-4 py-2 bg-purple-600 hover:bg-purple-500 disabled:opacity-40 rounded-lg text-xs text-white transition-colors">
          {loading ? 'Comparing...' : 'Compare'}
        </button>
      </div>

      {loaded && snapshots.length === 0 && (
        <div className="text-center py-6 text-gray-500 text-xs">
          No snapshots available. Compare Current State with itself or create snapshots first.
        </div>
      )}

      {error && <div className="text-red-400 text-xs mb-4">{error}</div>}

      {distance && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          <MetricCard label="Overall Distance" value={distance.distance} color="text-purple-400" />
          <MetricCard label="Knowledge" value={distance.knowledge_distance} color="text-blue-400" />
          <MetricCard label="Belief" value={distance.belief_distance} color="text-emerald-400" />
          <MetricCard label="Understanding" value={distance.understanding_distance} color="text-amber-400" />
          <MetricCard label="Identity" value={distance.identity_distance} color="text-pink-400" />
          <MetricCard label="Fitness" value={distance.fitness_distance} color="text-cyan-400" />
        </div>
      )}
    </div>
  );
};

export default SnapshotComparisonPanel;
