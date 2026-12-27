import { useEffect, useState } from "react";
import { useDCFStore } from "../../stores/dcfStore";
import { TrustDTO } from "../../services/dcfService";

function TrustBar({ value, label }: { value: number; label: string }) {
  const pct = Math.max(0, Math.min(100, value * 100));
  const color = pct > 70 ? "bg-green-500" : pct > 40 ? "bg-yellow-500" : "bg-red-500";
  return (
    <div className="flex items-center gap-2">
      <span className="text-2xs font-mono text-gray-500 w-24 shrink-0">{label}</span>
      <div className="flex-1 h-1.5 bg-gray-800 rounded-full overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-2xs font-mono text-gray-400 w-10 text-right">{pct.toFixed(0)}%</span>
    </div>
  );
}

export default function TrustDashboardPage() {
  const { trust, peers, fetchTrust, fetchPeers } = useDCFStore();
  const [sortBy, setSortBy] = useState<string>("trust");

  useEffect(() => {
    fetchTrust();
    fetchPeers();
  }, []);

  const trustList = trust ?? [];
  const sorted = [...trustList].sort((a, b) => {
    if (sortBy === "trust") return b.trust - a.trust;
    return 0;
  });

  const avgTrust = trustList.length ? trustList.reduce((s, t) => s + t.trust, 0) / trustList.length : 0;
  const highTrust = trustList.filter(t => t.trust > 0.7).length;
  const lowTrust = trustList.filter(t => t.trust < 0.3).length;

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-2xl font-bold text-white">{(avgTrust * 100).toFixed(0)}%</div>
          <div className="text-2xs text-gray-500">Average Trust</div>
        </div>
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-2xl font-bold text-green-400">{highTrust}</div>
          <div className="text-2xs text-gray-500">High Trust (70%+)</div>
        </div>
        <div className="glass rounded-lg p-3 text-center">
          <div className="text-2xl font-bold text-red-400">{lowTrust}</div>
          <div className="text-2xs text-gray-500">Low Trust (30%-)</div>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <select
          value={sortBy}
          onChange={e => setSortBy(e.target.value)}
          className="px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30"
        >
          <option value="trust">Highest Trust</option>
        </select>
        <span className="text-2xs text-gray-500">{trust.length} peers tracked</span>
      </div>

      <div className="space-y-2">
        {sorted.map(t => {
          const peer = peers.find(p => p.aeon_id === t.aeon_id);
          return (
            <div key={t.aeon_id} className="glass rounded-lg p-3 animate-[fadeIn_0.3s_ease-in]">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <div className={`w-2 h-2 rounded-full ${peer?.status === "online" ? "bg-green-500" : "bg-gray-500"}`} />
                  <span className="text-sm font-medium text-white">{t.aeon_id}</span>
                </div>
                <div className="flex items-center gap-2">
                  {peer && (
                    <span className="text-2xs text-gray-500">
                      {peer.latency ? `${(peer.latency * 1000).toFixed(0)}ms` : "—"}
                    </span>
                  )}
                </div>
              </div>
              <TrustBar value={t.trust} label="Overall Trust" />
            </div>
          );
        })}
      </div>

      {sorted.length === 0 && (
        <div className="flex flex-col items-center justify-center py-12 text-gray-500">
          <div className="text-3xl mb-2">◑</div>
          <p className="text-xs">No trust data yet</p>
        </div>
      )}
    </div>
  );
}
