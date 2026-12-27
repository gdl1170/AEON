import React, { useEffect, useState, useCallback } from 'react';
import { api } from '../../lib/api';

interface SnapshotSummary {
  snapshot_id: string;
  name: string;
  snap_type: string;
  version: string;
  creation_date: number;
  fitness: number;
}

interface SnapshotDiff {
  knowledge_delta: number;
  understanding_delta: number;
  prediction_accuracy_delta: number;
  simulation_accuracy_delta: number;
  fitness_delta: number;
  new_domains: string[];
  lost_domains: string[];
  new_capabilities: string[];
  lost_capabilities: string[];
  identity_changes: string[];
  goal_changes: string[];
  value_changes: string[];
  learning_events: string[];
  age_delta_hours: number;
}

interface CompareResult {
  diff: SnapshotDiff;
  status: string;
}

const DeltaCard: React.FC<{ label: string; value: number }> = ({ label, value }) => (
  <div className="glass rounded-xl p-3 border border-white/5">
    <p className="text-2xs text-gray-500 uppercase tracking-wider">{label}</p>
    <p className={`text-lg font-bold ${value >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
      {value >= 0 ? '+' : ''}{(value * 100).toFixed(2)}%
    </p>
  </div>
);

const SnapshotComparison: React.FC = () => {
  const [snapshots, setSnapshots] = useState<SnapshotSummary[]>([]);
  const [snapshotA, setSnapshotA] = useState('');
  const [snapshotB, setSnapshotB] = useState('');
  const [result, setResult] = useState<CompareResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api('/api/v1/lineage/snapshots')
      .then(r => r.json())
      .then(d => setSnapshots(d.snapshots || []))
      .catch(() => {});
  }, []);

  const handleCompare = useCallback(async () => {
    if (!snapshotA || !snapshotB) return;
    setLoading(true);
    setError('');
    try {
      const a = snapshotA === '__current__' ? snapshots[0]?.snapshot_id : snapshotA;
      const b = snapshotB === '__current__' ? snapshots[0]?.snapshot_id : snapshotB;
      if (!a || !b) { setError('Current state comparison requires at least one snapshot'); setLoading(false); return; }
      const res = await api(`/api/v1/lineage/compare/${a}/${b}`);
      if (!res.ok) throw new Error('Comparison failed');
      const data = await res.json();
      setResult(data);
    } catch (e: any) {
      setError(e.message);
    }
    setLoading(false);
  }, [snapshotA, snapshotB, snapshots]);

  const snapA = snapshotA === '__current__' ? null : snapshots.find(s => s.snapshot_id === snapshotA);
  const snapB = snapshotB === '__current__' ? null : snapshots.find(s => s.snapshot_id === snapshotB);

  return (
    <div className="space-y-4 max-w-4xl mx-auto">
      <h2 className="text-lg font-semibold tracking-tight text-white">Snapshot Comparison</h2>

      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="text-xs text-gray-500 block mb-1">Snapshot A (older)</label>
          <select value={snapshotA} onChange={e => setSnapshotA(e.target.value)}
            className="w-full glass border border-white/10 rounded-lg p-2 text-sm text-gray-200">
            <option value="">Select...</option>
            <option value="__current__">Current State</option>
            {snapshots.map(s => (
              <option key={s.snapshot_id} value={s.snapshot_id}>
                {s.name} (v{s.version}) - {(s.fitness * 100).toFixed(0)}%
              </option>
            ))}
          </select>
          {snapA && (
            <div className="mt-2 text-xs text-gray-500 space-y-0.5">
              <div>Type: {snapA.snap_type}</div>
              <div>Date: {new Date(snapA.creation_date * 1000).toLocaleString()}</div>
              <div>Fitness: <span className="text-amber-400">{(snapA.fitness * 100).toFixed(1)}%</span></div>
            </div>
          )}
          {snapshotA === '__current__' && (
            <div className="mt-2 text-xs text-gray-500 space-y-0.5">
              <div>Type: <span className="text-cyan-400">current runtime state</span></div>
            </div>
          )}
        </div>
        <div>
          <label className="text-xs text-gray-500 block mb-1">Snapshot B (newer)</label>
          <select value={snapshotB} onChange={e => setSnapshotB(e.target.value)}
            className="w-full glass border border-white/10 rounded-lg p-2 text-sm text-gray-200">
            <option value="">Select...</option>
            <option value="__current__">Current State</option>
            {snapshots.map(s => (
              <option key={s.snapshot_id} value={s.snapshot_id}>
                {s.name} (v{s.version}) - {(s.fitness * 100).toFixed(0)}%
              </option>
            ))}
          </select>
          {snapB && (
            <div className="mt-2 text-xs text-gray-500 space-y-0.5">
              <div>Type: {snapB.snap_type}</div>
              <div>Date: {new Date(snapB.creation_date * 1000).toLocaleString()}</div>
              <div>Fitness: <span className="text-amber-400">{(snapB.fitness * 100).toFixed(1)}%</span></div>
            </div>
          )}
          {snapshotB === '__current__' && (
            <div className="mt-2 text-xs text-gray-500 space-y-0.5">
              <div>Type: <span className="text-cyan-400">current runtime state</span></div>
            </div>
          )}
        </div>
      </div>

      <div className="flex justify-center">
        <button onClick={handleCompare} disabled={!snapshotA || !snapshotB || loading}
          className="px-6 py-2 rounded-lg text-sm font-medium bg-purple-600 hover:bg-purple-500 text-white disabled:opacity-30 transition-colors">
          {loading ? 'Comparing...' : 'Compare Snapshots'}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg glass border border-red-500/30 text-sm text-red-300">{error}</div>
      )}

      {result && (
        <div className="glass rounded-xl p-4 border border-white/5">
          <h3 className="text-sm font-semibold text-white mb-3">Differences (B - A)</h3>

          <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-4">
            <DeltaCard label="Knowledge" value={result.diff.knowledge_delta} />
            <DeltaCard label="Understanding" value={result.diff.understanding_delta} />
            <DeltaCard label="Prediction Accuracy" value={result.diff.prediction_accuracy_delta} />
            <DeltaCard label="Simulation Accuracy" value={result.diff.simulation_accuracy_delta} />
            <DeltaCard label="Fitness" value={result.diff.fitness_delta} />
            <div className="glass rounded-xl p-3 border border-white/5">
              <p className="text-2xs text-gray-500 uppercase tracking-wider">Age Difference</p>
              <p className="text-lg font-bold text-gray-300">{result.diff.age_delta_hours.toFixed(1)}h</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div>
              <h4 className="text-emerald-400 font-semibold mb-1">New Domains ({result.diff.new_domains.length})</h4>
              {result.diff.new_domains.length > 0 ? (
                <ul className="space-y-0.5">
                  {result.diff.new_domains.map(d => <li key={d} className="text-gray-300">+ {d}</li>)}
                </ul>
              ) : <p className="text-gray-500">None</p>}
            </div>
            <div>
              <h4 className="text-red-400 font-semibold mb-1">Lost Domains ({result.diff.lost_domains.length})</h4>
              {result.diff.lost_domains.length > 0 ? (
                <ul className="space-y-0.5">
                  {result.diff.lost_domains.map(d => <li key={d} className="text-gray-300">- {d}</li>)}
                </ul>
              ) : <p className="text-gray-500">None</p>}
            </div>
          </div>

          {result.diff.new_capabilities.length > 0 && (
            <div className="mt-4">
              <h4 className="text-sm font-semibold text-blue-400 mb-1">New Capabilities ({result.diff.new_capabilities.length})</h4>
              <ul className="space-y-0.5 text-xs">
                {result.diff.new_capabilities.map((c, i) => (
                  <li key={i} className="text-gray-400">+ {c}</li>
                ))}
              </ul>
            </div>
          )}

          {result.diff.learning_events.length > 0 && (
            <div className="mt-4">
              <h4 className="text-sm font-semibold text-cyan-400 mb-1">Learning Events ({result.diff.learning_events.length})</h4>
              <ul className="space-y-0.5 text-xs">
                {result.diff.learning_events.slice(0, 5).map((e, i) => (
                  <li key={i} className="text-gray-400">{e}</li>
                ))}
              </ul>
            </div>
          )}

          {result.diff.identity_changes.length > 0 && (
            <div className="mt-4">
              <h4 className="text-sm font-semibold text-violet-400 mb-1">Identity Changes</h4>
              <ul className="space-y-0.5 text-xs">
                {result.diff.identity_changes.slice(0, 5).map((c, i) => (
                  <li key={i} className="text-gray-400">{c}</li>
                ))}
              </ul>
            </div>
          )}

          {result.diff.goal_changes.length > 0 && (
            <div className="mt-4">
              <h4 className="text-sm font-semibold text-amber-400 mb-1">Goal Changes</h4>
              <ul className="space-y-0.5 text-xs">
                {result.diff.goal_changes.map((g, i) => (
                  <li key={i} className="text-gray-400">{g}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default SnapshotComparison;
