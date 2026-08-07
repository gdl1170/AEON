import { useEffect } from "react";
import { useNeuralStore } from "../../stores/neuralStore";
import { Panel } from "./NeuralPanel";
import CognitiveStats from "./CognitiveStats";
import ActivityHeatmap from "./ActivityHeatmap";
import ModuleGraph from "./ModuleGraph";
import NeuralTimeline from "./NeuralTimeline";
import MemoryMonitor from "./MemoryMonitor";
import ReasoningMonitor from "./ReasoningMonitor";

export default function NeuralDashboard() {
  const connected = useNeuralStore((s) => s.connected);
  const error = useNeuralStore((s) => s.error);
  const events = useNeuralStore((s) => s.events);
  const connect = useNeuralStore((s) => s.connect);
  const disconnect = useNeuralStore((s) => s.disconnect);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  return (
    <div className="min-h-screen bg-gray-900 text-white overflow-y-auto scrollbar-thin">
      <div className="max-w-[1400px] mx-auto p-3 md:p-6 space-y-4">
        {/* Header */}
        <div className="mb-6">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-purple-500 to-indigo-600 flex items-center justify-center text-sm font-bold">N</div>
            <div>
              <h1 className="text-xl font-bold">Neural Dashboard</h1>
              <p className="text-xs text-gray-400">Neural Substrate &amp; Attention</p>
            </div>
          </div>
        </div>

        {/* Connection Status */}
        <div className="mb-4 flex items-center gap-2 text-xs">
          <div className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"}`} />
          <span className="text-gray-400">{connected ? "Live" : "Offline"}</span>
          <span className="font-mono text-gray-400 ml-2">{events.length} buffered</span>
          <button onClick={connect} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
        </div>

        {error && (
          <div className="text-[11px] text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
            {error} — retrying automatically.
          </div>
        )}

        {/* Metrics grid — each panel independent */}
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Cognitive Stats" subtitle="Activation metrics" icon="📈" className="min-h-[260px]">
            <CognitiveStats />
          </Panel>
          <Panel title="Reasoning Monitor" subtitle="Depth · operations · confidence" icon="🧠" className="min-h-[260px]">
            <ReasoningMonitor />
          </Panel>
        </div>

        <Panel title="Activity Heatmap" subtitle="Module activity over time" icon="🌡️">
          <ActivityHeatmap />
        </Panel>

        <Panel title="Module Graph" subtitle="Activation & flows between modules" icon="🕸️">
          <ModuleGraph />
        </Panel>

        <Panel title="Memory Monitor" subtitle="Per-store read / write / hit / miss" icon="💾">
          <MemoryMonitor />
        </Panel>

        <Panel title="Neural Timeline" subtitle="Live activity stream" icon="⏱️" className="min-h-[200px]">
          <NeuralTimeline limit={40} />
        </Panel>

        <footer className="pt-2 pb-4 text-center text-[10px] text-gray-400">
          Neural Observatory UI · SSE realtime · panels are independent
        </footer>
      </div>
    </div>
  );
}