import { useCallback, useEffect, useState } from "react";
import { AeonEvolutionAPI, ExportData, HistoryEntry } from "./AeonEvolutionAPI";

export default function AeonFileExplorer() {
  const [exports, setExports] = useState<ExportData[]>([]);
  const [selected, setSelected] = useState<ExportData | null>(null);
  const [fullData, setFullData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const res = await AeonEvolutionAPI.listExports();
      setExports(res.exports);
    } catch { /* ignore */ }
    setLoading(false);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const handleSelect = async (exp: ExportData) => {
    setSelected(exp);
    try {
      const res = await AeonEvolutionAPI.readExport(exp.export_id);
      setFullData(res.export);
    } catch { setFullData(null); }
  };

  const handleVerifyFile = async () => {
    if (!selected) return;
    try {
      const res = await AeonEvolutionAPI.verifyExport(selected.export_id);
      setMsg(res.valid ? "Integrity verified" : res.message);
    } catch { setMsg("Verify failed"); }
  };

  return (
    <div className="glass border border-white/10 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-white">AEON File Explorer</h2>
        <button onClick={refresh} className="text-[10px] text-gray-500 hover:text-gray-300">
          refresh
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="space-y-1 max-h-80 overflow-y-auto border border-white/5 rounded-lg p-2">
          {exports.map((exp) => (
            <button
              key={exp.export_id}
              onClick={() => handleSelect(exp)}
              className={`w-full text-left text-[10px] font-mono px-2 py-1.5 rounded transition-colors ${
                selected?.export_id === exp.export_id
                  ? "bg-primary/20 text-primary border border-primary/30"
                  : "text-gray-400 hover:text-gray-200 hover:bg-white/5 border border-transparent"
              }`}
            >
              <div className="truncate">{exp.filename}</div>
              <div className="text-gray-600">{exp.evolution_score.toFixed(1)}% | {(exp.size_bytes / 1024).toFixed(1)}KB</div>
            </button>
          ))}
          {!loading && exports.length === 0 && (
            <p className="text-[10px] text-gray-600 text-center py-4">No exports</p>
          )}
        </div>

        <div className="border border-white/5 rounded-lg p-2 max-h-80 overflow-y-auto">
          {msg && (
            <div className="mb-2 p-1.5 bg-gray-800 rounded text-[10px] text-gray-300 font-mono">
              {msg}
              <button onClick={() => setMsg("")} className="ml-2 text-gray-600">&times;</button>
            </div>
          )}
          {selected ? (
            <div className="space-y-1.5">
              <div className="flex justify-between items-center">
                <h3 className="text-xs font-semibold text-white truncate">{selected.filename}</h3>
                <button onClick={handleVerifyFile} className="text-[9px] text-green-400 hover:text-green-300">Verify</button>
              </div>
              <div className="text-[10px] font-mono space-y-0.5">
                <Row label="AEON ID" value={selected.aeon_id} />
                <Row label="Version" value={`v${selected.version}`} />
                <Row label="Score" value={`${selected.evolution_score.toFixed(1)}%`} />
                <Row label="Size" value={`${(selected.size_bytes / 1024).toFixed(1)} KB`} />
                <Row label="Status" value={selected.status} />
                <Row label="Hash" value={selected.integrity_hash || "—"} />
                <Row label="Created" value={new Date(selected.created_at * 1000).toLocaleDateString()} />
              </div>

              {fullData?.manifest && (
                <div className="mt-2">
                  <h4 className="text-[10px] text-gray-500 font-semibold mb-1">Manifest</h4>
                  <pre className="text-[9px] text-gray-400 font-mono bg-gray-900/50 rounded p-1.5 overflow-x-auto">
                    {JSON.stringify(fullData.manifest, null, 1)}
                  </pre>
                </div>
              )}

              {fullData?.certificate && (
                <div className="mt-1">
                  <h4 className="text-[10px] text-gray-500 font-semibold mb-1">Certificate</h4>
                  <pre className="text-[9px] text-gray-400 font-mono bg-gray-900/50 rounded p-1.5 overflow-x-auto">
                    {JSON.stringify(fullData.certificate, null, 1)}
                  </pre>
                </div>
              )}

              {fullData?.parameters && (
                <div className="mt-1">
                  <h4 className="text-[10px] text-gray-500 font-semibold mb-1">Parameters</h4>
                  <pre className="text-[9px] text-gray-400 font-mono bg-gray-900/50 rounded p-1.5 overflow-x-auto">
                    {JSON.stringify(fullData.parameters, null, 1)}
                  </pre>
                </div>
              )}

              {selected.status === "available" && (
                <a
                  href={AeonEvolutionAPI.downloadExport(selected.export_id)}
                  className="block mt-2 text-center px-2 py-1 rounded text-[10px] font-semibold bg-blue-600/20 text-blue-400 border border-blue-500/30 hover:bg-blue-600/30 transition-all"
                >
                  Download .aeon
                </a>
              )}
            </div>
          ) : (
            <p className="text-[10px] text-gray-600 text-center py-8">Select an export to explore</p>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-gray-600">{label}:</span>
      <span className="text-gray-300 truncate ml-2">{value}</span>
    </div>
  );
}
