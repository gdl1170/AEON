import { useState, useEffect } from "react";
import { useDCFStore } from "../../stores/dcfStore";
import { PeerDTO } from "../../services/dcfService";

function PeerCard({ peer }: { peer: PeerDTO }) {
  const statusColors: Record<string, string> = {
    online: "bg-green-500",
    offline: "bg-gray-500",
    unreachable: "bg-red-500",
    suspended: "bg-yellow-500",
    unknown: "bg-gray-500/50",
  };

  return (
    <div className="glass rounded-lg p-3 flex flex-col gap-2 animate-[fadeIn_0.3s_ease-in]">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${statusColors[peer.status] || "bg-gray-500"}`} />
          <span className="text-sm font-medium text-white">{peer.aeon_id}</span>
        </div>
        <span className="text-[10px] font-mono text-gray-500">{peer.protocol_version || "1.0"}</span>
      </div>
      <div className="grid grid-cols-2 gap-1 text-[10px] font-mono text-gray-400">
        <span>{peer.ip_address}:{peer.port}</span>
        <span>{peer.hostname}</span>
        <span>Trust: {(peer.trust_score * 100).toFixed(0)}%</span>
        <span>Latency: {peer.latency ? `${(peer.latency * 1000).toFixed(0)}ms` : "—"}</span>
        <span>Cognitive: {peer.cognitive_level.toFixed(2)}</span>
        <span>Maturity: {peer.maturity.toFixed(2)}</span>
      </div>
      <div className="flex gap-1.5 flex-wrap">
        {Object.entries(peer.capabilities)
          .filter(([, v]) => v > 0.5)
          .sort(([, a], [, b]) => b - a)
          .slice(0, 5)
          .map(([k, v]) => (
            <span key={k} className="px-1.5 py-0.5 rounded text-[9px] font-mono bg-primary/10 text-primary/80 border border-primary/20">
              {k}:{(v * 100).toFixed(0)}%
            </span>
          ))}
      </div>
    </div>
  );
}

export default function PeerDashboard() {
  const { peers, onlinePeers, fetchPeers, fetchOnlinePeers, loading } = useDCFStore();
  const [filter, setFilter] = useState<string>("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    fetchPeers();
    fetchOnlinePeers();
  }, []);

  const filtered = (peers ?? []).filter(p => {
    if (filter !== "all" && p.status !== filter) return false;
    if (search && !p.aeon_id.toLowerCase().includes(search.toLowerCase()) && !p.ip_address.includes(search)) return false;
    return true;
  });

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <input
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search peers..."
          className="flex-1 px-3 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 placeholder-gray-600 focus:outline-none focus:border-primary/30"
        />
        <select
          value={filter}
          onChange={e => setFilter(e.target.value)}
          className="px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30"
        >
          <option value="all">All ({peers.length})</option>
          <option value="online">Online ({onlinePeers.length})</option>
          <option value="offline">Offline</option>
          <option value="unreachable">Unreachable</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>

      {loading["connect"] && (
        <div className="text-[10px] text-primary/60 animate-pulse">Connecting...</div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {filtered.map(peer => (
          <PeerCard key={peer.aeon_id} peer={peer} />
        ))}
      </div>

      {filtered.length === 0 && (
        <div className="flex flex-col items-center justify-center py-12 text-gray-500">
          <div className="text-3xl mb-2">◉</div>
          <p className="text-xs">No peers found</p>
          <p className="text-[10px] text-gray-600">Add peers via the Config tab</p>
        </div>
      )}
    </div>
  );
}
