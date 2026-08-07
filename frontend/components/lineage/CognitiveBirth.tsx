import React, { useEffect, useState } from 'react';
import { api } from '../../lib/api';

interface BirthOption {
  type: string;
  name: string;
  description: string;
  cognitive_level: number;
  domains: number;
  concepts: number;
  fitness: number;
  size_estimate_kb: number;
  profiles?: ExpertProfile[];
}

interface ExpertProfile {
  domain: string;
  understanding_level: number;
  ontology_depth: number;
  concept_count: number;
  description: string;
}

interface LastSnapshot {
  snapshot_id: string;
  name: string;
  snap_type: string;
  creation_date: number;
  fitness: number;
}

const CognitiveBirth: React.FC<{ onBirthComplete?: () => void }> = ({ onBirthComplete }) => {
  const [options, setOptions] = useState<BirthOption[]>([]);
  const [lastSnapshot, setLastSnapshot] = useState<LastSnapshot | null>(null);
  const [selectedType, setSelectedType] = useState<string>('');
  const [selectedProfile, setSelectedProfile] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [birthResult, setBirthResult] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api('/api/v1/lineage/birth-options')
      .then(r => r.json())
      .then(d => {
        setOptions(d.options || []);
        setLastSnapshot(d.last_snapshot || null);
      })
      .catch(() => setError('Cannot connect to AEON backend'));
  }, []);

  const currentOption = options.find(o => o.type === selectedType);

  const handleBirth = async () => {
    if (!selectedType) return;
    setLoading(true);
    setError('');
    try {
      const body: any = {
        birth_type: selectedType,
        name: currentOption?.name || '',
        description: currentOption?.description || '',
      };
      if (selectedType === 'domain_expert' && selectedProfile) {
        body.domain_expertise = selectedProfile;
      }
      const res = await api('/api/v1/lineage/birth', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        if (err.already_initialized) {
          setBirthResult({ already_initialized: true, ...err });
          return;
        }
        throw new Error(err.detail || 'Birth failed');
      }
      const data = await res.json();
      setBirthResult(data);
      onBirthComplete?.();
    } catch (e: any) {
      setError(e.message);
    }
    setLoading(false);
  };

  if (birthResult) {
    return (
      <div className="glass rounded-xl p-6 border border-white/5 max-w-2xl mx-auto text-center">
        {birthResult.already_initialized ? (
          <>
            <div className="w-12 h-12 rounded-full bg-amber-500/20 flex items-center justify-center text-2xl mx-auto mb-3">!</div>
            <h2 className="text-lg font-semibold text-amber-400 mb-2">Already Initialized</h2>
            <p className="text-sm text-gray-400 mb-3">AEON already has an active cognitive state created via the Snapshot Library.</p>
            <div className="glass rounded-lg p-3 text-xs text-left space-y-1 mb-4 border border-white/5">
              <div><span className="text-gray-500">Active Snapshot:</span> <span className="text-gray-300 font-mono">{birthResult.active_snapshot_id}</span></div>
              <div><span className="text-gray-500">Lineage:</span> <span className="text-gray-300 font-mono">{birthResult.lineage_id}</span></div>
            </div>
            <p className="text-xs text-gray-500 mb-4">
              Note: The initial snapshot was loaded from the Snapshot Library. You can explore the lineage and create new snapshots from the current state in the other tabs.
            </p>
            <p className="text-xs text-gray-600">
              Creating a new birth here would start a branch. The existing lineage will be preserved.
            </p>
          </>
        ) : (
          <>
            <div className="w-12 h-12 rounded-full bg-emerald-500/20 flex items-center justify-center text-2xl mx-auto mb-3">&#10003;</div>
            <h2 className="text-lg font-semibold text-emerald-400 mb-2">Cognitive Birth Complete</h2>
            <p className="text-sm text-gray-300 mb-3">{birthResult.message}</p>
            <div className="glass rounded-lg p-3 text-xs text-left space-y-1 border border-white/5">
              <div><span className="text-gray-500">Snapshot ID:</span> <span className="text-gray-300 font-mono">{birthResult.snapshot_id}</span></div>
              <div><span className="text-gray-500">Lineage ID:</span> <span className="text-gray-300 font-mono">{birthResult.lineage_id}</span></div>
            </div>
          </>
        )}
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-6">
        <h2 className="text-lg font-semibold text-white mb-1">Choose Your Starting Point</h2>
        <p className="text-sm text-gray-400">Select the initial cognitive state for your AEON instance</p>
      </div>

      {error && (
        <div className="mb-4 p-3 rounded-lg glass border border-red-500/30 text-sm text-red-300">{error}</div>
      )}

      {lastSnapshot && (
        <div className="mb-4 p-3 rounded-lg glass border border-amber-500/20 flex items-center justify-between">
          <div className="text-sm">
            <span className="text-amber-400 font-semibold">Last Snapshot Available</span>
            <span className="text-gray-400 ml-2">{lastSnapshot.name}</span>
            <span className="text-gray-500 ml-2 text-xs">({lastSnapshot.snap_type})</span>
          </div>
          <button onClick={() => setSelectedType('resume')}
            className="px-3 py-1 rounded-lg text-xs bg-amber-700 hover:bg-amber-600 text-amber-200 transition-colors">
            Resume
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-6">
        {options.map(opt => (
          <button key={opt.type} onClick={() => { setSelectedType(opt.type); setSelectedProfile(''); }}
            className={`text-left p-4 rounded-xl border transition-all ${
              selectedType === opt.type
                ? 'bg-primary/20 border-primary/30'
                : 'glass border-white/5 hover:border-white/20'
            }`}>
            <div className="flex items-start justify-between mb-2">
              <h3 className="font-semibold text-sm text-white">{opt.name}</h3>
              <span className={`px-2 py-0.5 rounded text-xs font-mono ${
                opt.type === 'empty' ? 'bg-gray-700 text-gray-400' :
                opt.type === 'foundation' ? 'bg-blue-900/50 text-blue-300' :
                opt.type === 'scholar' ? 'bg-violet-900/50 text-violet-300' :
                opt.type === 'domain_expert' ? 'bg-amber-900/50 text-amber-300' :
                'bg-emerald-900/50 text-emerald-300'
              }`}>{(opt.cognitive_level * 100).toFixed(0)}%</span>
            </div>
            <p className="text-xs text-gray-500 mb-2">{opt.description}</p>
            <div className="flex gap-3 text-xs text-gray-500">
              <span>{opt.domains} domains</span>
              <span>{opt.concepts} concepts</span>
              <span>{opt.size_estimate_kb}KB</span>
            </div>
          </button>
        ))}
      </div>

      {selectedType === 'domain_expert' && currentOption?.profiles && (
        <div className="mb-6">
          <h3 className="text-sm font-semibold text-gray-300 mb-2">Choose Domain Expertise</h3>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
            {currentOption.profiles.map(p => (
              <button key={p.domain} onClick={() => setSelectedProfile(p.domain)}
                className={`text-left p-3 rounded-xl border text-xs ${
                  selectedProfile === p.domain
                    ? 'bg-primary/20 border-primary/30'
                    : 'glass border-white/5 hover:border-white/20'
                }`}>
                <div className="font-semibold text-gray-200 capitalize mb-1">{p.domain.replace(/_/g, ' ')}</div>
                <div className="text-gray-500">{p.description}</div>
                <div className="text-gray-600 mt-1">Understanding: {(p.understanding_level * 100).toFixed(0)}%</div>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="flex justify-center">
        <button onClick={handleBirth} disabled={!selectedType || loading}
          className="px-8 py-3 rounded-xl text-sm font-semibold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 disabled:opacity-30 disabled:cursor-not-allowed transition-all text-white">
          {loading ? 'Initializing...' : `Born as ${currentOption?.name || '...'}`}
        </button>
      </div>
    </div>
  );
};

export default CognitiveBirth;
