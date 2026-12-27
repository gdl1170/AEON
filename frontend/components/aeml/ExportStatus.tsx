import { useCallback, useState } from "react";
import { AeonEvolutionAPI, ExportData, HistoryEntry } from "./AeonEvolutionAPI";

interface Props {
  aeonId: string;
  aeonName?: string;
  evolutionScore: number;
  onExportCreated: () => void;
}

export default function ExportStatus({ aeonId, aeonName, evolutionScore, onExportCreated }: Props) {
  const [exports, setExports] = useState<ExportData[]>([]);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [expRes, histRes] = await Promise.all([
        AeonEvolutionAPI.listExports(),
        AeonEvolutionAPI.getExportHistory(),
      ]);
      setExports(expRes.exports);
      setHistory(histRes.history);
    } catch { /* ignore */ }
  }, []);

  const handleCreate = async () => {
    setLoading(true);
    setMsg("");
    try {
      const res = await AeonEvolutionAPI.createExport(aeonName);
      if (res.success) {
        setMsg("Export created successfully");
        onExportCreated();
        refresh();
      }
    } catch (e: any) {
      const status = e?.message?.match(/\d{3}/)?.[0];
      setMsg(status === "403" ? "Poweruser role required" : e.message || "Export failed");
    }
    setLoading(false);
  };

  const handleVerify = async (exportId: string) => {
    try {
      const res = await AeonEvolutionAPI.verifyExport(exportId);
      setMsg(res.valid ? "Integrity verified" : res.message);
    } catch { setMsg("Verification failed"); }
  };

  const handleDelete = async (exportId: string) => {
    try {
      await AeonEvolutionAPI.deleteExport(exportId);
      setMsg("Export deleted");
      refresh();
    } catch { setMsg("Delete failed"); }
  };

  const handleDuplicate = async (exportId: string) => {
    try {
      const res = await AeonEvolutionAPI.duplicateExport(exportId);
      if (res.success) {
        setMsg("Export duplicated");
        refresh();
      }
    } catch { setMsg("Duplicate failed"); }
  };

  return (
    <div className="glass border border-white/10 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-white">Export Status</h2>
        <button onClick={refresh} className="text-2xs text-gray-500 hover:text-gray-300 transition-colors">
          refresh
        </button>
      </div>

      <div className="flex gap-2 mb-3">
        <button
          onClick={handleCreate}
          disabled={loading}
          className="flex-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-all disabled:opacity-40"
        >
          {loading ? "Creating..." : "Create Export"}
        </button>
      </div>

      {msg && (
        <div className="mb-2 p-1.5 bg-gray-800 border border-white/10 rounded-lg text-2xs text-gray-300 font-mono">
          {msg}
        </div>
      )}

      {history.length > 0 && (
        <div className="mb-3">
          <h3 className="text-2xs text-gray-500 font-semibold mb-1">Version History</h3>
          <div className="space-y-1">
            {history.map((h) => (
              <div key={h.version} className="flex items-center justify-between text-2xs font-mono text-gray-500 bg-gray-800/50 rounded px-2 py-1">
                <span>v{h.version}</span>
                <span>{h.evolution_score.toFixed(1)}%</span>
                <span className={h.score_change >= 0 ? "text-green-500" : "text-red-500"}>
                  {h.score_change >= 0 ? "+" : ""}{h.score_change.toFixed(1)}%
                </span>
                <span className="text-gray-600">{h.cognitive_growth}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {exports.length > 0 && (
        <div>
          <h3 className="text-2xs text-gray-500 font-semibold mb-1">Exports</h3>
          <div className="space-y-1 max-h-48 overflow-y-auto">
            {exports.map((exp) => (
              <div key={exp.export_id} className="flex items-center gap-1 text-2xs font-mono bg-gray-800/30 rounded px-2 py-1.5 border border-white/5">
                <span className="text-gray-300 flex-1 truncate">{exp.filename}</span>
                <span className="text-gray-500">{exp.evolution_score.toFixed(1)}%</span>
                <span className="text-gray-600">{(exp.size_bytes / 1024).toFixed(1)}KB</span>
                <div className="flex gap-1">
                  <a
                    href={AeonEvolutionAPI.downloadExport(exp.export_id)}
                    className="text-blue-400 hover:text-blue-300"
                    title="Download"
                  >DL</a>
                  <button onClick={() => handleVerify(exp.export_id)} className="text-green-400 hover:text-green-300" title="Verify">V</button>
                  <button onClick={() => handleDuplicate(exp.export_id)} className="text-yellow-400 hover:text-yellow-300" title="Duplicate">D</button>
                  <button onClick={() => handleDelete(exp.export_id)} className="text-red-400 hover:text-red-300" title="Delete">X</button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
