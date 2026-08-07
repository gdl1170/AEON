import { useEffect, useState } from "react";
import { useDCFStore } from "../../stores/dcfStore";
import * as dcfService from "../../services/dcfService";

export default function ConfigPanelPage() {
  const { config, fetchConfig, updateConfig, setProfile, connectPeer, disconnectPeer, peers, fetchPeers, status } = useDCFStore();
  const [hostname, setHostname] = useState("");
  const [port, setPort] = useState("9100");
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    fetchConfig();
    fetchPeers();
  }, []);

  const showMessage = (type: "success" | "error", text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  const handleConnect = async () => {
    if (!hostname) return;
    const result = await connectPeer(hostname, parseInt(port));
    if (result.success) {
      showMessage("success", `Connected to ${hostname}:${port}`);
      setHostname("");
    } else {
      showMessage("error", (result.error as string) || "Connection failed");
    }
  };

  const handleDisconnect = async (aeonId: string) => {
    await disconnectPeer(aeonId);
    showMessage("success", `Disconnected from ${aeonId}`);
  };

  const handleToggleEngine = async () => {
    if (status?.running) {
      await dcfService.stopEngine();
      showMessage("success", "DCF engine stopped");
    } else {
      await dcfService.startEngine();
      showMessage("success", "DCF engine started");
    }
  };

  const configSections = config ? (config as Record<string, unknown>) : {};

  return (
    <div className="flex flex-col gap-4">
      {message && (
        <div className={`px-3 py-2 rounded-lg text-xs font-mono animate-[fadeIn_0.2s_ease-in] ${
          message.type === "success" ? "bg-green-500/10 text-green-400 border border-green-500/20" : "bg-red-500/10 text-red-400 border border-red-500/20"
        }`}>
          {message.text}
        </div>
      )}

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Engine Control</h3>
        <div className="flex items-center gap-3">
          <button
            onClick={handleToggleEngine}
            className={`px-4 py-2 rounded-lg text-xs font-medium transition-all ${
              status?.running
                ? "bg-red-500/20 text-red-400 border border-red-500/30 hover:bg-red-500/30"
                : "bg-green-500/20 text-green-400 border border-green-500/30 hover:bg-green-500/30"
            }`}
          >
            {status?.running ? "■ Stop Engine" : "▶ Start Engine"}
          </button>
          <span className={`text-[10px] font-mono ${status?.running ? "text-green-400" : "text-gray-500"}`}>
            {status?.running ? "Running" : "Stopped"}
          </span>
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Manual Connect</h3>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={hostname}
            onChange={e => setHostname(e.target.value)}
            placeholder="Hostname or IP"
            className="flex-1 px-3 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 placeholder-gray-600 focus:outline-none focus:border-primary/30"
            onKeyDown={e => e.key === "Enter" && handleConnect()}
          />
          <input
            type="number"
            value={port}
            onChange={e => setPort(e.target.value)}
            placeholder="Port"
            className="w-20 px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 placeholder-gray-600 focus:outline-none focus:border-primary/30"
          />
          <button
            onClick={handleConnect}
            className="px-4 py-1.5 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-all"
          >
            Connect
          </button>
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Connected Peers</h3>
        <div className="space-y-2">
          {peers.map(p => (
            <div key={p.aeon_id} className="flex items-center justify-between bg-black/20 rounded p-2">
              <div className="flex items-center gap-2">
                <div className={`w-2 h-2 rounded-full ${p.status === "online" ? "bg-green-500" : "bg-gray-500"}`} />
                <span className="text-xs text-white">{p.aeon_id}</span>
                <span className="text-[10px] text-gray-500">{p.ip_address}:{p.port}</span>
                <span className={`text-[10px] font-mono ${p.trust_score > 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                  {(p.trust_score * 100).toFixed(0)}%
                </span>
              </div>
              <button
                onClick={() => handleDisconnect(p.aeon_id)}
                className="px-2 py-1 rounded text-[10px] font-mono text-red-400 border border-red-400/20 hover:border-red-400/40 transition-all"
              >
                Disconnect
              </button>
            </div>
          ))}
          {peers.length === 0 && (
            <p className="text-[10px] text-gray-600 text-center py-4">No peers connected</p>
          )}
        </div>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Profile</h3>
        <select
          onChange={async e => {
            await setProfile(e.target.value);
            showMessage("success", `Profile set to ${e.target.value}`);
          }}
          value={(configSections.profile as string) || "standard"}
          className="px-3 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30 w-full"
        >
          {(configSections.available_profiles as string[] || ["minimal", "standard", "aggressive", "isolated"]).map(p => (
            <option key={p} value={p}>{p}</option>
          ))}
        </select>
      </div>

      <div className="glass rounded-lg p-4">
        <h3 className="text-sm font-semibold text-white mb-3">Configuration</h3>
        <div className="space-y-3 text-[10px] font-mono">
          {Object.entries(configSections).filter(([k]) => k !== "available_profiles" && k !== "profile").map(([section, values]) => (
            <div key={section}>
              <h4 className="text-primary/80 font-medium mb-1 capitalize">{section.replace(/_/g, " ")}</h4>
              <div className="grid grid-cols-2 gap-1 bg-black/20 rounded p-2">
                {typeof values === "object" && values !== null && Object.entries(values as Record<string, unknown>).map(([k, v]) => (
                  <div key={k} className="flex justify-between">
                    <span className="text-gray-500">{k}</span>
                    <span className="text-gray-300">{typeof v === "boolean" ? (v ? "✓" : "✗") : String(v)}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
