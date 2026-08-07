import { useCallback, useEffect, useState } from "react";
import { AeonEvolutionAPI, EvolutionStatus, FullStatus } from "./AeonEvolutionAPI";
import EvolutionMeter from "./EvolutionMeter";
import CognitiveParameters from "./CognitiveParameters";
import ExportStatus from "./ExportStatus";
import AeonVault from "./AeonVault";
import AeonFileExplorer from "./AeonFileExplorer";

export default function EvolutionCenter({ aeonName }: { aeonName?: string } = {}) {
  const [status, setStatus] = useState<EvolutionStatus | null>(null);
  const [fullStatus, setFullStatus] = useState<FullStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"dashboard" | "vault" | "explorer" | "import">("dashboard");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importResult, setImportResult] = useState<any>(null);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [evo, full] = await Promise.all([
        AeonEvolutionAPI.getEvolutionStatus(),
        AeonEvolutionAPI.getFullStatus(),
      ]);
      setStatus(evo as EvolutionStatus);
      setFullStatus(full);
    } catch { /* ignore */ }
    setLoading(false);
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const handleExportCreated = () => {
    refresh();
  };

  const handleImport = async () => {
    if (!importFile) return;
    try {
      const res = await AeonEvolutionAPI.importAeon(importFile);
      setImportResult(res);
      setMsg("Import successful — cognitive seed ready");
      refresh();
    } catch (e: any) {
      setMsg(e.message || "Import failed");
    }
  };

  const handleValidate = async () => {
    if (!importFile) return;
    try {
      const res = await AeonEvolutionAPI.validateImport(importFile);
      setImportResult(res);
    } catch { setMsg("Validation failed"); }
  };

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-lg font-bold text-white">AEON Evolution Center</h1>
        <button
          onClick={refresh}
          disabled={loading}
          className="px-3 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all disabled:opacity-40"
        >
          {loading ? "..." : "refresh"}
        </button>
      </div>

      <nav className="flex gap-1 border-b border-white/5 pb-2">
        {(["dashboard", "vault", "explorer", "import"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-colors ${
              tab === t
                ? "bg-primary/20 text-primary border border-primary/30"
                : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
            }`}
          >
            {t === "dashboard" ? "Dashboard" : t === "vault" ? "Vault" : t === "explorer" ? "Explorer" : "Import"}
          </button>
        ))}
      </nav>

      {tab === "dashboard" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="space-y-4">
            <EvolutionMeter status={status} />
            {fullStatus?.certificate && (
              <div className="glass border border-white/10 rounded-xl p-3">
                <h3 className="text-[10px] text-gray-500 font-semibold mb-1">Certificate Info</h3>
                <div className="text-[9px] font-mono text-gray-400 space-y-0.5">
                  <div>Active: {fullStatus.certificate.active_certs}</div>
                  <div>Total: {fullStatus.certificate.certificates_count}</div>
                  <div>Public Key: {fullStatus.certificate.public_key?.slice(0, 24)}...</div>
                </div>
              </div>
            )}
          </div>
          <div className="lg:col-span-2 space-y-4">
            <CognitiveParameters status={status} />
            <ExportStatus
              aeonId={status?.aeon_id ?? "AEON-001"}
              aeonName={aeonName}
              evolutionScore={status?.evolution_score ?? 0}
              onExportCreated={handleExportCreated}
            />
          </div>
        </div>
      )}

      {tab === "vault" && <AeonVault />}

      {tab === "explorer" && <AeonFileExplorer />}

      {tab === "import" && (
        <div className="glass border border-white/10 rounded-xl p-4 max-w-lg">
          <h2 className="text-sm font-semibold text-white mb-3">Import .aeon File</h2>
          <div className="space-y-3">
            <input
              type="file"
              accept=".aeon"
              onChange={(e) => setImportFile(e.target.files?.[0] ?? null)}
              className="block w-full text-[10px] text-gray-400 file:mr-2 file:px-3 file:py-1 file:rounded file:border-0 file:text-[10px] file:font-semibold file:bg-primary/20 file:text-primary hover:file:bg-primary/30"
            />
            <div className="flex gap-2">
              <button
                onClick={handleValidate}
                disabled={!importFile}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-gray-700/50 text-gray-300 border border-white/10 hover:bg-gray-700 transition-all disabled:opacity-40"
              >
                Validate
              </button>
              <button
                onClick={handleImport}
                disabled={!importFile}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-all disabled:opacity-40"
              >
                Import
              </button>
            </div>

            {msg && (
              <div className="p-2 bg-gray-800 border border-white/10 rounded-lg text-[10px] text-gray-300 font-mono">
                {msg}
              </div>
            )}

            {importResult && (
              <div className="space-y-2">
                {importResult.compatibility && (
                  <div>
                    <h3 className="text-[10px] text-gray-500 font-semibold mb-1">Compatibility</h3>
                    {importResult.compatibility.map((c: any, i: number) => (
                      <div key={i} className="flex items-center gap-1 text-[9px] font-mono text-gray-400">
                        <span className={c.compatible ? "text-green-400" : "text-red-400"}>
                          {c.compatible ? "✓" : "✗"}
                        </span>
                        <span>{c.target_system}</span>
                        <span className="text-gray-600">{c.score.toFixed(0)}%</span>
                      </div>
                    ))}
                  </div>
                )}
                {importResult.adaptations && (
                  <div>
                    <h3 className="text-[10px] text-gray-500 font-semibold mb-1">Adaptation</h3>
                    <pre className="text-[9px] text-gray-400 font-mono bg-gray-900/50 rounded p-1.5 max-h-32 overflow-y-auto">
                      {JSON.stringify(importResult.adaptations, null, 1)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
