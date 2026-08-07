import React, { useEffect, useState } from 'react';

const API_BASE = `${process.env.NEXT_PUBLIC_API_URL || ''}/api/v1`;

interface CapabilityItem {
  name: string;
  value: number;
}

const CapabilityBar: React.FC<{ name: string; value: number; color: string }> = ({ name, value, color }) => (
  <div className="mb-3">
    <div className="flex justify-between text-xs mb-1">
      <span className="text-gray-300 font-medium">{name}</span>
      <span className="text-gray-500 font-mono">{(value * 100).toFixed(0)}%</span>
    </div>
    <div className="h-2 bg-gray-700 rounded-full overflow-hidden">
      <div className={`h-full rounded-full ${color} transition-all duration-700`} style={{ width: `${value * 100}%` }} />
    </div>
  </div>
);

const CognitiveCapabilities: React.FC = () => {
  const [dashboard, setDashboard] = useState<CapabilityItem[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [dRes, hRes] = await Promise.all([
          fetch(`${API_BASE}/capabilities/dashboard`),
          fetch(`${API_BASE}/capabilities/history`),
        ]);
        if (dRes.ok) {
          const d = await dRes.json();
          setDashboard(d.dashboard || []);
        }
        if (hRes.ok) {
          const h = await hRes.json();
          setHistory(h.history || []);
        }
      } catch { /* offline */ }
      setLoading(false);
    };
    load();
  }, []);

  const capColors: Record<string, string> = {
    Reasoning: 'bg-violet-500',
    Simulation: 'bg-blue-500',
    Planning: 'bg-amber-500',
    Prediction: 'bg-cyan-500',
    Metacognition: 'bg-purple-500',
    Curiosity: 'bg-pink-500',
    'Transfer Learning': 'bg-teal-500',
    Explanation: 'bg-indigo-500',
    Creativity: 'bg-rose-500',
    Autonomy: 'bg-emerald-500',
    'Ethical Maturity': 'bg-orange-500',
  };

  if (loading) {
    return <div className="text-sm text-gray-500 text-center py-8">Loading capabilities...</div>;
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
        <h3 className="text-sm font-semibold text-white mb-4">Cognitive Capabilities</h3>
        <p className="text-[10px] text-gray-500 mb-4 uppercase tracking-wider">How AEON thinks</p>
        {dashboard.map(item => (
          <CapabilityBar
            key={item.name}
            name={item.name}
            value={item.value}
            color={capColors[item.name] || 'bg-gray-500'}
          />
        ))}
      </div>

      <div className="space-y-4">
        <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
          <h3 className="text-sm font-semibold text-white mb-1">Knowledge Coverage</h3>
          <p className="text-[10px] text-gray-500 mb-3 uppercase tracking-wider">What AEON knows</p>
          <div className="flex items-center gap-3">
            <div className="text-3xl font-bold text-cyan-400">--</div>
            <div className="text-xs text-gray-500">Connect to backend for live data</div>
          </div>
        </div>

        {history.length > 0 && (
          <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Capability Evolution</h3>
            <div className="text-xs text-gray-500 space-y-1">
              {history.slice(-5).reverse().map((h: any, i: number) => (
                <div key={i} className="flex justify-between">
                  <span>{new Date(h.timestamp * 1000).toLocaleString()}</span>
                  <span className="font-mono text-gray-400">
                    {h.capabilities ? Object.values(h.capabilities).reduce((a: number, b: any) => a + (b as number), 0) / Object.keys(h.capabilities).length : 0}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default CognitiveCapabilities;
