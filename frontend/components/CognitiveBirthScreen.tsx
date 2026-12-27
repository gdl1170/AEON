import React, { useState, useEffect } from 'react';
import { api } from '../lib/api';

interface SnapshotEntry {
  snapshot_id: string;
  name: string;
  description: string;
  category: string;
  cognitive_age: string;
  knowledge_level: number;
  understanding_level: number;
  autonomy_level: number;
  curiosity_level: number;
  simulation_level: number;
  prediction_accuracy: number;
  cognitive_fitness: number;
  domains: string[];
  capabilities: string[];
}

interface CapabilityProfileItem {
  name: string;
  value: number;
}

interface PreviewData {
  knowledge_level_pct: number | null;
  understanding_level_pct: number | null;
  autonomy_level_pct: number | null;
  curiosity_level_pct: number | null;
  fitness_pct: number | null;
  calibrated_at_load?: boolean;
  domain_count: number;
  capability_count: number;
  capability_profile?: CapabilityProfileItem[];
  capability_state?: Record<string, number>;
}

const CATEGORY_ICONS: Record<string, string> = {
  'New Birth': '✨',
  'Learning': '📚',
  'Expert': '🎓',
  'Enterprise': '🏢',
  'Continue': '🔄',
};

const CATEGORY_COLORS: Record<string, string> = {
  'New Birth': '#7c3aed',
  'Learning': '#2563eb',
  'Expert': '#b45309',
  'Enterprise': '#047857',
  'Continue': '#e11d48',
};

const CATEGORY_BG_CLASSES: Record<string, string> = {
  'New Birth': 'bg-violet-600',
  'Learning': 'bg-blue-600',
  'Expert': 'bg-amber-600',
  'Enterprise': 'bg-emerald-600',
  'Continue': 'bg-rose-600',
};

export interface SnapshotInfo {
  category: string;
  color: string;
  fitness: number;
}

const CognitiveBirthScreen: React.FC<{
  onEnter: (info?: { category: string; snapshotName: string }) => void;
  onSnapshotSelected?: (info: SnapshotInfo) => void;
}> = ({ onEnter, onSnapshotSelected }) => {
  const [categories, setCategories] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>('');
  const [snapshots, setSnapshots] = useState<SnapshotEntry[]>([]);
  const [selectedSnapshot, setSelectedSnapshot] = useState<SnapshotEntry | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingLib, setLoadingLib] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api('/api/v1/snapshots/categories')
      .then(r => r.json())
      .then(data => {
        const cats = Object.keys(data.categories || {});
        setCategories(cats);
        if (cats.length > 0) setSelectedCategory(cats[0]);
      })
      .catch(() => setError('Backend non raggiungibile'))
      .finally(() => setLoadingLib(false));
  }, []);

  useEffect(() => {
    if (!selectedCategory) return;
    setSelectedSnapshot(null);
    setPreview(null);
    api(`/api/v1/snapshots?group=${encodeURIComponent(selectedCategory)}`)
      .then(r => r.json())
      .then(data => {
        const sorted = (data.snapshots || []).sort((a: SnapshotEntry, b: SnapshotEntry) => a.cognitive_fitness - b.cognitive_fitness);
        setSnapshots(sorted);
      })
      .catch(() => {});
  }, [selectedCategory]);

  const handleSelect = async (snap: SnapshotEntry) => {
    setSelectedSnapshot(snap);
    try {
      const res = await api(`/api/v1/snapshots/${snap.snapshot_id}/preview`);
      if (res.ok) {
        const data = await res.json();
        setPreview(data.preview || null);
      }
    } catch {}
  };

  const handleBirth = async () => {
    if (!selectedSnapshot) return;
    setLoading(true);
    setError('');
    try {
      const res = await api('/api/v1/snapshots/load', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ snapshot_id: selectedSnapshot.snapshot_id, user_choice: selectedSnapshot.name }),
      });
      if (res.status === 403) {
        // Only a poweruser may change the shared state: enter on the current one.
        onEnter();
        return;
      }
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Birth failed');
      }
      onSnapshotSelected?.({
        category: selectedSnapshot.category,
        color: CATEGORY_COLORS[selectedSnapshot.category] || '#4b5563',
        fitness: selectedSnapshot.cognitive_fitness,
      });
      onEnter({
        category: selectedSnapshot.category,
        snapshotName: selectedSnapshot.name,
      });
    } catch (e: any) {
      setError(e.message || 'Birth failed');
    }
    setLoading(false);
  };

  return (
    <div className="aeon-backdrop h-screen flex flex-col overflow-hidden">

      {/* Header with official logo */}
      <div className="shrink-0 px-6 pt-6 pb-3 text-center">
        <svg width="56" height="56" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" className="mx-auto mb-3">
          <defs>
            <linearGradient id="lg-picker" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#c084fc" />
              <stop offset="100%" stopColor="#fb7185" />
            </linearGradient>
            <filter id="gs-picker" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="0.5" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          <path d="M14 26 L20 10 L26 26" stroke="url(#lg-picker)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" fill="none" opacity="0.8" filter="url(#gs-picker)" />
        </svg>
        <h1 className="text-xl font-bold text-white tracking-tight">Scegli il tuo stato cognitivo di partenza <span className="text-purple-400">(Snapshot)</span></h1>
      </div>

      {error && <p className="text-xs text-red-400 text-center mb-2">{error}</p>}
      {loadingLib && <p className="text-xs text-gray-600 text-center mb-2">Caricamento libreria snapshot...</p>}

      {/* Horizontal category tabs */}
      <div className="shrink-0 flex gap-1.5 overflow-x-auto px-4 pb-3 justify-center">
        {categories.map(cat => (
          <button key={cat} onClick={() => setSelectedCategory(cat)}
            className={`tab-pill ${selectedCategory === cat ? 'is-active' : ''}`} aria-pressed={selectedCategory === cat}>
            <span aria-hidden="true" className={`w-2 h-2 rounded-full ${CATEGORY_BG_CLASSES[cat] || 'bg-gray-600'}`} />
            {cat}
          </button>
        ))}
      </div>

      {/* Snapshot grid + Preview */}
      <div className="flex-1 flex gap-3 min-h-0 px-4 pb-4">
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 auto-rows-min gap-3 overflow-y-auto">
          {snapshots.map(snap => {
            const isSelected = selectedSnapshot?.snapshot_id === snap.snapshot_id;
            return (
              <button key={snap.snapshot_id} onClick={() => handleSelect(snap)}
                className={`text-left p-4 rounded-xl border transition-all ${
                  isSelected
                    ? 'bg-purple-900/20 border-purple-500/50 shadow-lg shadow-purple-900/20'
                    : 'bg-gray-800/40 border-gray-700/50 hover:border-gray-600 hover:bg-gray-800/60'
                }`}>
                <div className="flex items-start justify-between mb-1.5">
                  <h3 className="text-sm font-semibold text-gray-200">{snap.name}</h3>
                  <span className="px-2 py-0.5 rounded text-2xs bg-gray-700/80 text-gray-400 font-mono">
                    {snap.category === 'continuation' ? '—' : `${(snap.cognitive_fitness * 100).toFixed(0)}%`}
                  </span>
                </div>
                <p className="text-2xs text-gray-500 line-clamp-2 mb-2">{snap.description}</p>
                <div className="flex flex-wrap gap-1.5">
                  {snap.domains.slice(0, 3).map(d => (
                    <span key={d} className="px-1.5 py-0.5 rounded bg-gray-700/50 text-2xs text-gray-400">{d.replace(/_/g, ' ')}</span>
                  ))}
                  {snap.domains.length > 3 && (
                    <span className="text-2xs text-gray-600">+{snap.domains.length - 3}</span>
                  )}
                </div>
              </button>
            );
          })}
          {snapshots.length === 0 && !loadingLib && (
            <div className="col-span-full text-center py-12 text-gray-600 text-sm">Nessuno snapshot in questa categoria</div>
          )}
        </div>

        {/* Preview panel */}
        <div className="w-72 shrink-0">
          {selectedSnapshot && preview ? (
            <div className="bg-gray-800/60 rounded-xl border border-gray-700/50 p-4 h-full overflow-y-auto">
              <h3 className="text-sm font-semibold text-gray-200 mb-1">{selectedSnapshot.name}</h3>
              <p className="text-2xs text-gray-500 mb-3">{selectedSnapshot.description}</p>

              {/* Knowledge Coverage */}
              <div className="mb-3">
                <div className="text-2xs text-gray-500 uppercase tracking-wider mb-2">Knowledge Coverage</div>
                <MiniBar label="Conoscenza" value={preview.knowledge_level_pct} color="bg-purple-500" />
                <MiniBar label="Comprensione" value={preview.understanding_level_pct} color="bg-blue-500" />
              </div>

              {/* Cognitive Capabilities */}
              {preview.capability_profile && preview.capability_profile.length > 0 && (
                <div className="mb-3">
                  <div className="text-2xs text-gray-500 uppercase tracking-wider mb-2">Cognitive Capabilities</div>
                  {preview.capability_profile.slice(0, 5).map((cap: CapabilityProfileItem) => (
                    <MiniBar key={cap.name} label={cap.name} value={Math.round(cap.value * 100)} color="bg-emerald-500" />
                  ))}
                </div>
              )}

              <div className="text-center mb-3">
                <div className="text-2xs text-gray-500 uppercase tracking-wider">Cognitive Fitness</div>
                <div className="text-2xl font-bold text-white">{preview.fitness_pct == null ? '—' : `${preview.fitness_pct}%`}</div>
                {preview.calibrated_at_load && (
                  <div className="text-2xs text-gray-500 mt-1">Calibrato sullo stato effettivo al caricamento</div>
                )}
              </div>

              <div className="text-xs text-gray-500 space-y-1 mb-3">
                <div>Domini: <span className="text-gray-300">{preview.domain_count}</span></div>
                <div>Età cognitiva: <span className="text-gray-300 capitalize">{selectedSnapshot.cognitive_age}</span></div>
                {selectedSnapshot.domains.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2">
                    {selectedSnapshot.domains.map(d => (
                      <span key={d} className="px-1.5 py-0.5 rounded bg-gray-700/50 text-2xs text-gray-400">{d.replace(/_/g, ' ')}</span>
                    ))}
                  </div>
                )}
              </div>

              <button onClick={handleBirth} disabled={loading}
                className="w-full py-2.5 rounded-lg text-sm font-semibold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white disabled:opacity-40 transition-all">
                {loading ? 'Creazione in corso...' : `Crea come ${selectedSnapshot.name}`}
              </button>

              <p className="text-2xs text-gray-600 text-center mt-2">
                Dopo la creazione potrai esplorare e far evolvere il tuo AEON
              </p>
            </div>
          ) : (
            <div className="h-full flex items-center justify-center">
              <p className="text-xs text-gray-600 text-center px-4">
                Seleziona uno snapshot per vedere l'anteprima
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const MiniBar: React.FC<{ label: string; value: number | null; color: string }> = ({ label, value, color }) => (
  <div>
    <div className="flex justify-between text-2xs mb-0.5">
      <span className="text-gray-500">{label}</span>
      <span className="text-gray-400">{value == null ? 'non misurato' : `${value}%`}</span>
    </div>
    <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
      <div className={`h-full rounded-full ${color} transition-all duration-500`} style={{ width: `${value ?? 0}%` }} />
    </div>
  </div>
);

export default CognitiveBirthScreen;
