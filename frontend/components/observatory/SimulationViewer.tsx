import React, { useEffect, useState } from 'react';
import { authedFetch } from "../../lib/api";
import { useLiveRefresh } from "../../lib/polling";

interface SimulationData {
  total: number;
  accuracy: number | null;
}

interface Props {
  baseUrl: string;
}

const SimulationViewer: React.FC<Props> = ({ baseUrl }) => {
  const [data, setData] = useState<SimulationData | null>(null);
  const [loading, setLoading] = useState(false);

  const fetchSimulations = async () => {
    setLoading(true);
    try {
      const res = await authedFetch(`${baseUrl}/observatory/v2/simulations`);
      const json = await res.json();
      setData(json);
    } catch { /* ignore */ }
    setLoading(false);
  };

  useLiveRefresh(fetchSimulations, 8000, [baseUrl]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-bold text-white">Simulation Viewer</h3>
        <button onClick={fetchSimulations} className="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-700">
          {loading ? '...' : 'Refresh'}
        </button>
      </div>

      {!data ? (
        <div className="text-center text-gray-500 py-8">Loading simulations...</div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50 text-center">
              <div className="text-3xl font-bold text-amber-400">{data.total}</div>
              <div className="text-xs text-gray-400 mt-1 uppercase">Simulations Created</div>
            </div>
            <div className="bg-gray-800/40 rounded-xl p-5 border border-gray-700/50 text-center">
              <div className="text-3xl font-bold text-emerald-400" data-testid="simulation-accuracy">
                {typeof data.accuracy === "number" ? `${(data.accuracy * 100).toFixed(0)}%` : "—"}
              </div>
              <div className="text-xs text-gray-400 mt-1 uppercase">Prediction Accuracy</div>
              {typeof data.accuracy === "number" ? (
                <div className="mt-2 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                  <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${data.accuracy * 100}%` }} />
                </div>
              ) : (
                <div className="text-xs text-gray-500 mt-2">non misurato: nessun archivio registra l&apos;esito delle simulazioni</div>
              )}
            </div>
          </div>

          <div className="bg-gray-800/30 rounded-xl p-5 border border-gray-700/50">
            <h4 className="text-sm font-semibold text-gray-300 mb-3">Causal Chain</h4>
            <div className="flex items-center gap-2 text-xs text-gray-400">
              <span className="px-3 py-1.5 bg-gray-700/80 rounded-lg text-white">Hypothesis</span>
              <span className="text-gray-600">→</span>
              <span className="px-3 py-1.5 bg-gray-700/80 rounded-lg text-white">Simulation</span>
              <span className="text-gray-600">→</span>
              <span className="px-3 py-1.5 bg-gray-700/80 rounded-lg text-white">Prediction</span>
              <span className="text-gray-600">→</span>
              <span className="px-3 py-1.5 bg-gray-700/80 rounded-lg text-white">Validation</span>
            </div>
            <p className="text-xs text-gray-500 mt-3">
              Le simulazioni permettono ad AEON di prevedere le conseguenze delle azioni
              prima di eseguirle, riducendo il rischio di errori.
            </p>
          </div>
        </>
      )}
    </div>
  );
};

export default SimulationViewer;
