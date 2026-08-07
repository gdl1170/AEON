import { useCallback, useEffect, useState } from "react";
import { AeonEvolutionAPI, VaultEntry } from "./AeonEvolutionAPI";

export default function AeonVault() {
  const [entries, setEntries] = useState<VaultEntry[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const res = await AeonEvolutionAPI.getVault();
      setEntries(res.entries);
      setStats(res.stats);
    } catch { /* ignore */ }
    setLoading(false);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const handleDelete = async (exportId: string) => {
    try {
      await AeonEvolutionAPI.deleteExport(exportId);
      setMsg("Deleted from vault");
      refresh();
    } catch { setMsg("Delete failed"); }
  };

  const handleVerify = async (exportId: string) => {
    try {
      const res = await AeonEvolutionAPI.verifyExport(exportId);
      setMsg(res.valid ? "Valid" : res.message);
    } catch { setMsg("Verify failed"); }
  };

  return (
    <div className="glass border border-white/10 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-white">AEON Vault</h2>
        <button onClick={refresh} className="text-[10px] text-gray-500 hover:text-gray-300">
          refresh
        </button>
      </div>

      {stats && (
        <div className="grid grid-cols-3 gap-2 mb-3">
          <div className="bg-gray-800/50 rounded-lg p-2 text-center">
            <div className="text-lg font-bold text-white">{stats.total_exports}</div>
            <div className="text-[8px] text-gray-500">Exports</div>
          </div>
          <div className="bg-gray-800/50 rounded-lg p-2 text-center">
            <div className="text-lg font-bold text-green-400">{stats.active_exports}</div>
            <div className="text-[8px] text-gray-500">Active</div>
          </div>
          <div className="bg-gray-800/50 rounded-lg p-2 text-center">
            <div className="text-lg font-bold text-blue-400">{stats.total_size_mb?.toFixed(1)}MB</div>
            <div className="text-[8px] text-gray-500">Size</div>
          </div>
        </div>
      )}

      {msg && (
        <div className="mb-2 p-1.5 bg-gray-800 border border-white/10 rounded-lg text-[10px] text-gray-300 font-mono">
          {msg}
        </div>
      )}

      <div className="space-y-1 max-h-60 overflow-y-auto">
        {entries.map((e) => (
          <div key={e.export_id} className="flex items-center gap-1 text-[10px] font-mono bg-gray-800/30 rounded px-2 py-1.5 border border-white/5">
            <span className={`w-1.5 h-1.5 rounded-full ${e.status === "available" ? "bg-green-500" : "bg-gray-500"}`} />
            <span className="text-gray-300 flex-1 truncate">{e.filename}</span>
            <span className="text-gray-500">v{e.version}</span>
            <span className="text-gray-500">{e.evolution_score.toFixed(1)}%</span>
            <div className="flex gap-1">
              <a
                href={AeonEvolutionAPI.downloadExport(e.export_id)}
                className="text-blue-400 hover:text-blue-300"
              >DL</a>
              <button onClick={() => handleVerify(e.export_id)} className="text-green-400 hover:text-green-300">V</button>
              <button onClick={() => handleDelete(e.export_id)} className="text-red-400 hover:text-red-300">X</button>
            </div>
          </div>
        ))}
        {!loading && entries.length === 0 && (
          <p className="text-[10px] text-gray-600 text-center py-4">No exports in vault</p>
        )}
      </div>
    </div>
  );
}
