import { useEffect } from "react";
import { useDCFStore } from "../../stores/dcfStore";

export default function PeerList() {
  const { peers, fetchPeers } = useDCFStore();

  useEffect(() => { fetchPeers(); }, []);

  return (
    <div className="glass rounded-lg p-4">
      <h3 className="text-sm font-semibold text-white mb-3">Peers</h3>
      <div className="space-y-1">
        {peers.map(p => (
          <div key={p.aeon_id} className="flex items-center justify-between text-[10px] font-mono bg-black/20 rounded p-1.5">
            <div className="flex items-center gap-2">
              <div className={`w-1.5 h-1.5 rounded-full ${p.status === "online" ? "bg-green-500" : "bg-gray-500"}`} />
              <span className="text-gray-300">{p.aeon_id.slice(0, 20)}</span>
            </div>
            <span className="text-gray-500">{p.ip_address}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
