import { useEffect, useState } from "react";
import { useNeuralStore } from "../../stores/neuralStore";
import { cognitiveActivity } from "../../lib/neuro/activityStream";
import { COGNITIVE_MODULES } from "../../lib/neuro/modules";
import CognitiveGraph3D from "./CognitiveGraph3D";
import CognitiveEvolutionGraph from "./CognitiveEvolutionGraph";
import BrainModelView from "./BrainModelView";
import CognitiveReplay from "./replay/CognitiveReplay";
import CognitiveOscilloscope from "./replay/CognitiveOscilloscope";
import WorldModelMonitor from "./replay/WorldModelMonitor";
import KnowledgeEvolutionMonitor from "./replay/KnowledgeEvolutionMonitor";

type GfxView = "graph" | "evolution" | "brain" | "split" | "replay" | "oscilloscope" | "world" | "knowledge";

const VIEW_OPTIONS: { key: GfxView; label: string; icon: string; three?: boolean }[] = [
  { key: "graph", label: "Cognitive Graph", icon: "🕸", three: true },
  { key: "evolution", label: "Evolution", icon: "🌱" },
  { key: "brain", label: "Brain Model", icon: "🧠", three: true },
  { key: "split", label: "Split 3D", icon: "▭", three: true },
  { key: "replay", label: "Replay", icon: "⏪" },
  { key: "oscilloscope", label: "Oscilloscope", icon: "📈" },
  { key: "world", label: "World Model", icon: "🌍" },
  { key: "knowledge", label: "Knowledge", icon: "🧬" },
];

export default function GraphicsDashboard() {
  const connected = useNeuralStore((s) => s.connected);
  const error = useNeuralStore((s) => s.error);
  const events = useNeuralStore((s) => s.events);
  const connect = useNeuralStore((s) => s.connect);
  const disconnect = useNeuralStore((s) => s.disconnect);

  const [view, setView] = useState<GfxView>("graph");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    cognitiveActivity.connect();
    connect();
    return () => {
      disconnect();
      cognitiveActivity.disconnect();
    };
  }, [connect, disconnect]);

  // Throttled HUD refresh (~2 Hz) for the activity legend.
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 500);
    return () => clearInterval(id);
  }, []);

  const now = Date.now();

  const renderView = (key: GfxView) => {
    switch (key) {
      case "graph":
        return <div className="absolute inset-0"><CognitiveGraph3D /></div>;
      case "evolution":
        return <div className="absolute inset-0"><CognitiveEvolutionGraph /></div>;
      case "brain":
        return <div className="absolute inset-0"><BrainModelView /></div>;
      case "split":
        return (
          <div className="absolute inset-0 grid grid-rows-2 lg:grid-cols-2 lg:grid-rows-1">
            <div className="relative"><CognitiveGraph3D /></div>
            <div className="relative border-t lg:border-t-0 lg:border-l border-white/5"><BrainModelView /></div>
          </div>
        );
      case "replay":
        return <CognitiveReplay />;
      case "oscilloscope":
        return <CognitiveOscilloscope />;
      case "world":
        return <WorldModelMonitor />;
      case "knowledge":
        return <KnowledgeEvolutionMonitor />;
    }
  };

  const is3D = VIEW_OPTIONS.find((v) => v.key === view)?.three ?? false;

  return (
    <div className="relative w-full h-full overflow-hidden bg-[var(--bg)]">
      {renderView(view)}

      {/* Top toolbar */}
      <div className="no-scrollbar absolute top-3 inset-x-3 mx-auto w-fit max-w-[calc(100%-1.5rem)] overflow-x-auto z-20 flex items-center gap-1 rounded-xl glass px-1.5 py-1 border border-white/10">
        {VIEW_OPTIONS.map((o) => (
          <button
            key={o.key}
            onClick={() => setView(o.key)}
            className={`shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition-all border whitespace-nowrap ${
              view === o.key
                ? "bg-primary/20 text-primary border-primary/30"
                : "bg-transparent text-gray-400 border-transparent hover:bg-white/5 hover:text-white"
            }`}
          >
            <span>{o.icon}</span>
            <span className="hidden sm:inline">{o.label}</span>
          </button>
        ))}
        <div className="mx-1 h-4 w-px bg-white/10" />
        <span className="shrink-0 flex items-center gap-1.5 text-2xs text-gray-400 px-2">
          <span className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"} animate-pulse`} />
          {connected ? "Live" : "Offline"} · {events.length}
          {connected && events.length === 0 && (
            <span className="text-gray-600">· waiting for cognitive activity</span>
          )}
        </span>
      </div>

      {error && (
        <div className="absolute top-14 left-1/2 -translate-x-1/2 z-20 text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-1.5">
          {error} — retrying automatically.
        </div>
      )}

      {/* Activity legend (3D views only) */}
      {is3D && (
        <div className="absolute bottom-3 right-3 z-20 glass rounded-lg px-3 py-2 border border-white/10 max-w-[200px] hidden md:block">
          <div className="text-2xs text-gray-500 uppercase tracking-wider mb-1.5">Cognitive Activity</div>
          <div className="space-y-1">
            {COGNITIVE_MODULES.map((m) => {
              const v = cognitiveActivity.getValue(m.id, now);
              return (
                <div key={m.id} className="flex items-center justify-between gap-2 text-2xs">
                  <span className="flex items-center gap-1.5 text-gray-300">
                    <span
                      className="w-2 h-2 rounded-full transition-transform"
                      style={{
                        backgroundColor: m.color,
                        transform: `scale(${0.8 + v.size * 1.5})`,
                      }}
                    />
                    {m.label}
                  </span>
                  <span className="font-mono text-gray-500">{v.count}</span>
                </div>
              );
            })}
          </div>
          {events.length === 0 && (
            <div className="mt-1 text-2xs text-gray-600">
              no activity observed yet — the observatory records real cognitive events (learning, reasoning, memory).
            </div>
          )}
          <div className="mt-2 pt-1.5 border-t border-white/5 text-2xs text-gray-600">
            <span>pulse = event burst</span> · <span>opacity = flow intensity</span>
          </div>
        </div>
      )}

      <div className="absolute bottom-3 left-3 z-20 pointer-events-none">
        <div className="glass rounded-lg px-2.5 py-1 text-2xs text-gray-500">
          {is3D ? `${view} · drag to orbit · scroll to zoom · click a node` : `${view} · live analytics`}
        </div>
      </div>
    </div>
  );
}