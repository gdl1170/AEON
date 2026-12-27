import React from 'react';

interface AlgebraStateGraphProps {
  algebraState: {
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
}

const NodeCard: React.FC<{ label: string; value: string | number; sublabel?: string; accent: string }> = ({ label, value, sublabel, accent }) => (
  <div className={`glass rounded-xl p-4 border ${accent}`}>
    <div className="text-2xs text-gray-500 uppercase tracking-wider mb-1">{label}</div>
    <div className="text-lg font-bold text-white">{typeof value === 'number' ? `${(value * 100).toFixed(0)}%` : value}</div>
    {sublabel && <div className="text-2xs text-gray-400 mt-1">{sublabel}</div>}
  </div>
);

const AlgebraStateGraph: React.FC<AlgebraStateGraphProps> = ({ algebraState }) => {
  const { knowledge_space: k, belief_space: b, understanding_space: u, identity_space: id,
          metacognition_space: m, world_model: wm, cognitive_fitness: cf, timestamp: ts } = algebraState;

  const understandingLevel = (u?.level as number) ?? 0;
  const kCoherence = (k?.coherence_score as number) ?? 0;
  const kItems = (k?.total_items as number) ?? 0;
  const kConcepts = (k?.total_concepts as number) ?? 0;
  const selfAwareness = (m?.self_awareness as number) ?? "—";
  const knownUnknowns = (m?.known_unknowns as number) ?? 0;
  const uncertainties = (m?.uncertainties as number) ?? 0;
  const beliefCount = Object.keys(b).length;
  const identityCoherence = (id?.coherence as number) ?? 0.5;
  const wmConfidence = (wm?.confidence as number) ?? "—";

  return (
    <div className="space-y-6">
      <div className="text-xs text-gray-500">Updated {new Date(ts * 1000).toLocaleTimeString()}</div>

      <svg viewBox="0 0 600 380" className="w-full max-w-2xl mx-auto mb-4">
        <defs>
          <marker id="arrowhead" markerWidth="6" markerHeight="4" refX="5" refY="2" orient="auto">
            <polygon points="0 0, 6 2, 0 4" fill="#6b7280" />
          </marker>
          <radialGradient id="centerGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#a855f7" stopOpacity="0.15" />
            <stop offset="100%" stopColor="#a855f7" stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle cx="300" cy="190" r="140" fill="url(#centerGlow)" />
        <text x="300" y="50" textAnchor="middle" fill="#9ca3af" fontSize="10" fontWeight="bold" letterSpacing="2">AEON STATE</text>
        <text x="300" y="65" textAnchor="middle" fill="#6b7280" fontSize="9">μ Metacognition</text>
        <line x1="300" y1="70" x2="180" y2="150" stroke="#4b5563" strokeWidth="0.8" markerEnd="url(#arrowhead)" />
        <line x1="300" y1="70" x2="420" y2="150" stroke="#4b5563" strokeWidth="0.8" markerEnd="url(#arrowhead)" />
        <line x1="180" y1="220" x2="100" y2="310" stroke="#4b5563" strokeWidth="0.8" markerEnd="url(#arrowhead)" />
        <line x1="420" y1="220" x2="500" y2="310" stroke="#4b5563" strokeWidth="0.8" markerEnd="url(#arrowhead)" />
        <line x1="300" y1="290" x2="300" y2="350" stroke="#4b5563" strokeWidth="0.8" markerEnd="url(#arrowhead)" />
        <line x1="180" y1="150" x2="180" y2="220" stroke="#6b7280" strokeWidth="0.5" strokeDasharray="4,4" />
        <line x1="420" y1="150" x2="420" y2="220" stroke="#6b7280" strokeWidth="0.5" strokeDasharray="4,4" />
        <line x1="180" y1="220" x2="420" y2="220" stroke="#6b7280" strokeWidth="0.5" strokeDasharray="4,4" />
        <rect x="120" y="130" width="120" height="50" rx="10" fill="#1f2937" stroke="#8b5cf6" strokeWidth="1.5" />
        <text x="180" y="152" textAnchor="middle" fill="#c4b5fd" fontSize="11" fontWeight="bold">K</text>
        <text x="180" y="166" textAnchor="middle" fill="#9ca3af" fontSize="8">Knowledge</text>
        <rect x="360" y="130" width="120" height="50" rx="10" fill="#1f2937" stroke="#3b82f6" strokeWidth="1.5" />
        <text x="420" y="152" textAnchor="middle" fill="#93c5fd" fontSize="11" fontWeight="bold">B</text>
        <text x="420" y="166" textAnchor="middle" fill="#9ca3af" fontSize="8">Beliefs</text>
        <rect x="120" y="200" width="120" height="50" rx="10" fill="#1f2937" stroke="#10b981" strokeWidth="1.5" />
        <text x="180" y="222" textAnchor="middle" fill="#6ee7b7" fontSize="11" fontWeight="bold">U</text>
        <text x="180" y="236" textAnchor="middle" fill="#9ca3af" fontSize="8">Understanding</text>
        <rect x="360" y="200" width="120" height="50" rx="10" fill="#1f2937" stroke="#f59e0b" strokeWidth="1.5" />
        <text x="420" y="222" textAnchor="middle" fill="#fcd34d" fontSize="11" fontWeight="bold">I</text>
        <text x="420" y="236" textAnchor="middle" fill="#9ca3af" fontSize="8">Identity</text>
        <rect x="240" y="290" width="120" height="40" rx="8" fill="#1f2937" stroke="#6b7280" strokeWidth="1" />
        <text x="300" y="312" textAnchor="middle" fill="#d1d5db" fontSize="10" fontWeight="bold">WM</text>
        <text x="300" y="324" textAnchor="middle" fill="#6b7280" fontSize="7">World Model</text>
        <rect x="265" y="345" width="70" height="24" rx="6" fill="#1f2937" stroke="#6b7280" strokeWidth="0.5" />
        <text x="300" y="361" textAnchor="middle" fill="#9ca3af" fontSize="9">σ Sim</text>
      </svg>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <NodeCard label="Knowledge" value={kCoherence} sublabel={`${kItems} items, ${kConcepts} formed concepts`} accent="border-purple-500/30" />
        <NodeCard label="Beliefs" value={beliefCount > 0 ? Math.min(1, beliefCount / 20) : 0} sublabel={`${beliefCount} beliefs`} accent="border-blue-500/30" />
        <NodeCard label="Understanding" value={understandingLevel} sublabel={`${u?.gaps_reduced ?? 0} gaps reduced`} accent="border-emerald-500/30" />
        <NodeCard label="Identity" value={identityCoherence} accent="border-amber-500/30" />
        <NodeCard label="Self Awareness" value={selfAwareness} sublabel={`${knownUnknowns} known unknowns`} accent="border-pink-500/30" />
        <NodeCard label="Uncertainties" value={uncertainties > 0 ? Math.min(1, uncertainties / 20) : 0} sublabel={`${uncertainties} active`} accent="border-red-500/30" />
        <NodeCard label="World Model" value={wmConfidence} accent="border-gray-500/30" />
        <NodeCard label="Overall CF" value={cf?.overall ?? 0} accent="border-cyan-500/30" />
      </div>
    </div>
  );
};

export default AlgebraStateGraph;
