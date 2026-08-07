import { useEffect, useState } from "react";
import { useDCFStore } from "../../stores/dcfStore";

export default function EvolutionDashboardPage() {
  const { status, statistics, history, peers, fetchStatistics, fetchHistory } = useDCFStore();
  const [timeRange, setTimeRange] = useState<string>("1h");

  useEffect(() => {
    fetchStatistics();
    fetchHistory();
  }, []);

  const capabilityDeltas = history.filter(e => e.type === "capability.updated");
  const evolutionEvents = history.filter(e => e.type === "evolution.shared");
  const learningEvents = history.filter(e => e.type === "knowledge.received" || e.type === "knowledge.accepted");

  const stats = statistics;
  const exchangeStats = stats?.exchange || {};
  const syncStats = stats?.sync || {};

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-xl font-bold text-white">{exchangeStats.received || 0}</div>
          <div className="text-[10px] text-gray-500">Artifacts Received</div>
        </div>
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-xl font-bold text-green-400">{exchangeStats.accepted || 0}</div>
          <div className="text-[10px] text-gray-500">Accepted</div>
        </div>
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-xl font-bold text-blue-400">{syncStats.total_artifacts_synced || 0}</div>
          <div className="text-[10px] text-gray-500">Synced Artifacts</div>
        </div>
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-xl font-bold text-purple-400">{evolutionEvents.length}</div>
          <div className="text-[10px] text-gray-500">Evolution Events</div>
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Knowledge Growth</h3>
        <div className="flex items-center gap-3 mb-3">
          <span className="text-[10px] text-gray-500">
            {exchangeStats.shared || 0} shared · {exchangeStats.pushed || 0} pushed · {exchangeStats.pulled || 0} pulled
          </span>
          <select
            value={timeRange}
            onChange={e => setTimeRange(e.target.value)}
            className="px-2 py-1 rounded text-[10px] bg-gray-900 border border-white/10 text-gray-300 focus:outline-none"
          >
            <option value="1h">Last hour</option>
            <option value="24h">Last 24h</option>
            <option value="7d">Last 7 days</option>
          </select>
        </div>

        <div className="space-y-2">
          {learningEvents.slice(-10).reverse().map((e, i) => (
            <div key={i} className="flex items-center gap-2 text-[10px] font-mono">
              <span className="text-gray-600">{(e.timestamp as number) ? new Date((e.timestamp as number) * 1000).toLocaleTimeString() : "—"}</span>
              <span className="text-primary/80">●</span>
              <span className="text-gray-400">{(e as Record<string, unknown>).type as string}</span>
              <span className="text-gray-600">{((e.data as Record<string, unknown>)?.artifact_id as string | undefined) ? String((e.data as Record<string, unknown>).artifact_id).slice(0, 8) : ""}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Capability Evolution</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {peers.filter(p => Object.keys(p.capabilities).length > 0).slice(0, 8).map(peer => (
            <div key={peer.aeon_id} className="bg-black/20 rounded p-2">
              <div className="text-[10px] font-medium text-white mb-1 truncate">{peer.aeon_id}</div>
              {Object.entries(peer.capabilities)
                .sort(([, a], [, b]) => b - a)
                .slice(0, 4)
                .map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between text-[9px] font-mono">
                    <span className="text-gray-500">{k}</span>
                    <span className="text-primary">{(v * 100).toFixed(0)}%</span>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Timeline</h3>
        <div className="space-y-1.5">
          {history.slice(-20).reverse().map((e, i) => (
            <div key={i} className="flex items-start gap-2 text-[10px] font-mono">
              <span className="text-gray-600 shrink-0 w-16">
                {(e.timestamp as number) ? new Date((e.timestamp as number) * 1000).toLocaleTimeString() : "—"}
              </span>
              <span className="text-primary/60 mt-0.5">▶</span>
              <div>
                <span className="text-gray-400">{(e as Record<string, unknown>).type as string}</span>
                <span className="text-gray-600 ml-1">
                  {((e.data as Record<string, unknown>)?.artifact_id as string | undefined) ? String((e.data as Record<string, unknown>).artifact_id).slice(0, 8) : ""}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
