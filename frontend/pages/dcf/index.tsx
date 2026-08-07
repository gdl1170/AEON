import { useState, useEffect, Suspense } from "react";
import dynamic from "next/dynamic";
import Head from "next/head";
import { useDCFStore } from "../../stores/dcfStore";

const PeerDashboard = dynamic(() => import("./peers"), { ssr: false });
const NetworkGraphPage = dynamic(() => import("./network"), { ssr: false });
const ArtifactExplorerPage = dynamic(() => import("./artifacts"), { ssr: false });
const TrustDashboardPage = dynamic(() => import("./trust"), { ssr: false });
const EvolutionDashboardPage = dynamic(() => import("./evolution"), { ssr: false });
const ConfigPanelPage = dynamic(() => import("./config"), { ssr: false });

type DCFTab = "peers" | "network" | "artifacts" | "trust" | "evolution" | "config";

export default function DCFPage() {
  const [tab, setTab] = useState<DCFTab>("peers");
  const { status, fetchStatus, refreshAll, startPolling, stopPolling } = useDCFStore();

  useEffect(() => {
    fetchStatus();
    startPolling(5000);
    return () => stopPolling();
  }, []);

  const tabs: { key: DCFTab; label: string; icon: string }[] = [
    { key: "peers", label: "Peers", icon: "◉" },
    { key: "network", label: "Network", icon: "◈" },
    { key: "artifacts", label: "Artifacts", icon: "▣" },
    { key: "trust", label: "Trust", icon: "◑" },
    { key: "evolution", label: "Evolution", icon: "◈" },
    { key: "config", label: "Config", icon: "⚙" },
  ];

  return (
    <div className="h-full flex flex-col p-4 gap-4">
      <Head><title>DCF - Distributed Cognitive Fabric</title></Head>

      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-white">Distributed Cognitive Fabric</h2>
          <p className="text-[10px] text-gray-500">
            {status?.running ? "● Active" : "○ Inactive"}
            {status?.peers && ` · ${status.peers.online}/${status.peers.total} peers online`}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className={`px-2 py-1 rounded text-[10px] font-mono ${
            status?.running ? "bg-green-500/10 text-green-400" : "bg-gray-500/10 text-gray-500"
          }`}>
            v{String(status?.config?.port ?? "—")}
          </div>
          <button onClick={refreshAll} className="px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all">
            ↻
          </button>
        </div>
      </div>

      <nav className="flex gap-1.5 flex-wrap">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
              tab === t.key
                ? "bg-primary/20 text-primary border border-primary/30"
                : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
            }`}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </nav>

      <div className="flex-1 overflow-y-auto scrollbar-thin">
        {tab === "peers" && <PeerDashboard />}
        {tab === "network" && <NetworkGraphPage />}
        {tab === "artifacts" && <ArtifactExplorerPage />}
        {tab === "trust" && <TrustDashboardPage />}
        {tab === "evolution" && <EvolutionDashboardPage />}
        {tab === "config" && <ConfigPanelPage />}
      </div>
    </div>
  );
}
