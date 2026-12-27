import React, { useEffect, useState } from 'react';
import { authedFetch } from "../../lib/api";
import { useLiveRefresh } from "../../lib/polling";

interface BeliefData {
  total: number;
  supported: number;
  hypotheses: number;
}

interface Props {
  baseUrl: string;
}

const BeliefMonitor: React.FC<Props> = ({ baseUrl }) => {
  const [data, setData] = useState<BeliefData | null>(null);
  const [loading, setLoading] = useState(false);

  const fetchBeliefs = async () => {
    setLoading(true);
    try {
      const res = await authedFetch(`${baseUrl}/observatory/v2/beliefs`);
      const json = await res.json();
      setData(json);
    } catch { /* ignore */ }
    setLoading(false);
  };

  useLiveRefresh(fetchBeliefs, 5000, [baseUrl]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-bold text-white">Belief Monitor</h3>
        <button onClick={fetchBeliefs} className="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-700">
          {loading ? '...' : 'Refresh'}
        </button>
      </div>
      {!data ? (
        <div className="text-center text-gray-500 py-8">Loading beliefs...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50 text-center">
            <div className="text-3xl font-bold text-blue-400">{data.total}</div>
            <div className="text-xs text-gray-400 mt-1 uppercase">Total Beliefs</div>
          </div>
          <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50 text-center">
            <div className="text-3xl font-bold text-emerald-400">{data.supported}</div>
            <div className="text-xs text-gray-400 mt-1 uppercase">Supported</div>
            {data.total > 0 && (
              <div className="mt-2 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${(data.supported / data.total) * 100}%` }} />
              </div>
            )}
          </div>
          <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50 text-center">
            <div className="text-3xl font-bold text-amber-400">{data.hypotheses}</div>
            <div className="text-xs text-gray-400 mt-1 uppercase">Hypotheses</div>
            {data.total > 0 && (
              <div className="mt-2 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                <div className="h-full bg-amber-500 rounded-full" style={{ width: `${(data.hypotheses / data.total) * 100}%` }} />
              </div>
            )}
          </div>
        </div>
      )}
      <div className="bg-gray-800/30 rounded-xl p-4 border border-gray-700/50">
        <p className="text-xs text-gray-500">
          Le credenze rappresentano proposizioni che AEON considera valide.
          Ogni credenza ha un livello di confidenza e una storia di revisioni.
          Le ipotesi sono credenze in attesa di validazione.
        </p>
      </div>
    </div>
  );
};

export default BeliefMonitor;
