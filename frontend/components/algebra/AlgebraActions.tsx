import React, { useState } from 'react';
import { api } from '../../lib/api';

interface AlgebraActionsProps {
  onActionComplete: () => void;
}

const ActionCard: React.FC<{
  title: string; icon: string; color: string; description: string;
  fields: { key: string; label: string; type: string; placeholder?: string; defaultValue?: string }[];
  onSubmit: (data: Record<string, any>) => Promise<void>;
}> = ({ title, icon, color, description, fields, onSubmit }) => {
  const [form, setForm] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const handleSubmit = async () => {
    setLoading(true);
    setResult(null);
    try {
      await onSubmit(form);
      setResult('✓ Done');
    } catch (e: any) {
      setResult(`✗ ${e.message}`);
    }
    setLoading(false);
    setTimeout(() => setResult(null), 3000);
  };

  return (
    <div className={`glass rounded-xl p-4 border border-white/5 ${color}`}>
      <div className="flex items-center gap-2 mb-2">
        <span className="text-lg">{icon}</span>
        <h3 className="text-sm font-semibold text-white">{title}</h3>
      </div>
      <p className="text-[10px] text-gray-500 mb-3">{description}</p>
      <div className="space-y-2 mb-3">
        {fields.map(f => (
          <div key={f.key}>
            {f.type === 'text' && (
              <input type="text" placeholder={f.placeholder || f.label}
                value={form[f.key] ?? f.defaultValue ?? ''}
                onChange={e => setForm(p => ({ ...p, [f.key]: e.target.value }))}
                className="w-full bg-white/5 border border-white/10 rounded px-2 py-1.5 text-xs text-white placeholder-gray-500" />
            )}
            {f.type === 'number' && (
              <input type="number" placeholder={f.placeholder || f.label}
                value={form[f.key] ?? f.defaultValue ?? ''}
                onChange={e => setForm(p => ({ ...p, [f.key]: parseFloat(e.target.value) || 0 }))}
                className="w-full bg-white/5 border border-white/10 rounded px-2 py-1.5 text-xs text-white placeholder-gray-500" step="0.1" />
            )}
            {f.type === 'checkbox' && (
              <label className="flex items-center gap-2 text-xs text-gray-400 cursor-pointer">
                <input type="checkbox" checked={form[f.key] ?? true}
                  onChange={e => setForm(p => ({ ...p, [f.key]: e.target.checked }))}
                  className="rounded bg-white/5 border-white/10" />
                {f.label}
              </label>
            )}
          </div>
        ))}
      </div>
      <button onClick={handleSubmit} disabled={loading}
        className="w-full px-3 py-1.5 rounded-lg text-xs font-medium bg-white/10 hover:bg-white/20 text-white disabled:opacity-40 transition-colors">
        {loading ? 'Processing...' : result || title}
      </button>
    </div>
  );
};

const AlgebraActions: React.FC<AlgebraActionsProps> = ({ onActionComplete }) => {
  const post = async (path: string, body: any) => {
    const res = await api(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Request failed' }));
      throw new Error(err.detail || 'Request failed');
    }
    onActionComplete();
    return res.json();
  };

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-medium text-white">Algebra Operator Controls</h3>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <ActionCard title="Integrate Knowledge" icon="📖" color="border-purple-500/30"
          description="⊕ — Integrate new knowledge into the cognitive state space"
          fields={[
            { key: 'content', label: 'Content', type: 'text', placeholder: 'New knowledge content...' },
            { key: 'new_concepts', label: 'New Concepts', type: 'number', defaultValue: '0' },
            { key: 'new_relations', label: 'New Relations', type: 'number', defaultValue: '0' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/integrate', {
            content: data.content || 'auto-generated',
            new_concepts: data.new_concepts || 0,
            new_relations: data.new_relations || 0,
          })} />
        <ActionCard title="Revise Beliefs" icon="🎯" color="border-blue-500/30"
          description="ρ — Revise beliefs with new evidence"
          fields={[
            { key: 'hypothesis', label: 'Hypothesis', type: 'text', placeholder: 'Belief to revise...' },
            { key: 'supports', label: 'Supports hypothesis', type: 'checkbox' },
            { key: 'confidence_shift', label: 'Confidence Shift', type: 'number', defaultValue: '0.1' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/revise', {
            hypothesis: data.hypothesis || 'default_hypothesis',
            supports: data.supports ?? true,
            confidence_shift: data.confidence_shift || 0.1,
          })} />
        <ActionCard title="Evaluate Understanding" icon="🧠" color="border-emerald-500/30"
          description="γ — Map knowledge to understanding space"
          fields={[
            { key: 'experience_factor', label: 'Experience (0-1)', type: 'number', defaultValue: '0.5' },
            { key: 'reasoning_factor', label: 'Reasoning (0-1)', type: 'number', defaultValue: '0.5' },
            { key: 'prediction_factor', label: 'Prediction (0-1)', type: 'number', defaultValue: '0.5' },
            { key: 'transfer_factor', label: 'Transfer (0-1)', type: 'number', defaultValue: '0.5' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/understand', data)} />
        <ActionCard title="Simulate Future" icon="🔮" color="border-cyan-500/30"
          description="σ — Run cognitive simulation"
          fields={[
            { key: 'hypothesis', label: 'Hypothesis', type: 'text', placeholder: 'What to simulate...' },
            { key: 'confidence', label: 'Confidence', type: 'number', defaultValue: '0.5' },
            { key: 'alternatives', label: 'Alternatives', type: 'number', defaultValue: '2' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/simulate', {
            hypothesis: data.hypothesis || 'default_simulation',
            confidence: data.confidence || 0.5,
            alternatives: data.alternatives || 2,
            expected_outcome: '',
          })} />
        <ActionCard title="Evolve State" icon="⏳" color="border-amber-500/30"
          description="τ — Apply evolution protocol"
          fields={[
            { key: 'protocol', label: 'Protocol', type: 'text', placeholder: 'e.g. default, growth, consolidate' },
            { key: 'events', label: 'Events', type: 'number', defaultValue: '1' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/evolve', {
            protocol: data.protocol || 'default',
            events: data.events || 1,
          })} />
        <ActionCard title="Metacognition" icon="μ" color="border-pink-500/30"
          description="μ — Analyze self-knowledge & limits"
          fields={[
            { key: 'limits', label: 'Limits (comma-sep)', type: 'text', placeholder: 'e.g. memory, speed, knowledge' },
          ]}
          onSubmit={async data => post('/api/v1/algebra/metacognition', {
            limits: (data.limits || '').split(',').map((s: string) => s.trim()).filter(Boolean),
          })} />
      </div>

      <div className="flex gap-2 pt-2">
        <button onClick={() => post('/api/v1/algebra/fitness', {})}
          className="px-3 py-1.5 rounded-lg text-xs bg-white/10 hover:bg-white/20 text-white transition-colors">
          Recalculate Fitness
        </button>
        <button onClick={() => post('/api/v1/algebra/reset', {})}
          className="px-3 py-1.5 rounded-lg text-xs bg-red-900/30 hover:bg-red-800/40 text-red-300 border border-red-700/30 transition-colors">
          Reset Algebra State
        </button>
        <button onClick={async () => {
          const res = await api('/api/v1/algebra/state');
          const data = await res.json();
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = `aeon-algebra-state-${Date.now()}.json`;
          a.click();
        }}
          className="px-3 py-1.5 rounded-lg text-xs bg-white/10 hover:bg-white/20 text-white transition-colors">
          Export State JSON
        </button>
      </div>
    </div>
  );
};

export default AlgebraActions;
