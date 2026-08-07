import React, { memo, useRef, useState } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";

const DebugOverlay = memo(function DebugOverlay() {
  const debugMode = useCognitiveStore((s) => s.debugMode);
  const events = useCognitiveStore((s) => s.events);
  const metrics = useCognitiveStore((s) => s.metrics);
  const status = useCognitiveStore((s) => s.status);
  const connected = useCognitiveStore((s) => s.connected);
  const eventBus = useCognitiveStore((s) => s.eventBus);
  const [visible, setVisible] = useState(true);
  const renders = useRef(0);
  renders.current++;

  if (!debugMode || !visible) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 w-80 max-h-[60vh] overflow-y-auto glass-strong rounded-lg p-3 space-y-2 text-[10px] font-mono shadow-2xl border border-primary/20">
      <div className="flex items-center justify-between">
        <span className="text-primary font-semibold text-xs">
          Debug Mode
        </span>
        <button
          onClick={() => setVisible(false)}
          className="text-gray-500 hover:text-gray-300 text-xs"
        >
          [X]
        </button>
      </div>

      <div className="space-y-1 border-t border-white/5 pt-2">
        <DebugRow label="Renders" value={renders.current.toString()} />
        <DebugRow
          label="Last Update"
          value={
            events.length > 0
              ? new Date(events[events.length - 1].timestamp * 1000).toLocaleTimeString()
              : "never"
          }
        />
        <DebugRow
          label="Source"
          value={events.length > 0 ? events[events.length - 1].source : "none"}
          color={
            events.length > 0
              ? SOURCE_COLORS[events[events.length - 1].source]
              : undefined
          }
        />
        <DebugRow label="Status" value={status} />
        <DebugRow
          label="Connected"
          value={connected ? "YES" : "NO"}
          color={connected ? "#22c55e" : "#ef4444"}
        />
      </div>

      <div className="border-t border-white/5 pt-2 space-y-1">
        <DebugRow label="Events in store" value={events.length.toString()} />
        <DebugRow label="EventBus total" value={(eventBus?.total_events ?? 0).toString()} />
        <DebugRow label="Subscribers" value={(eventBus?.subscribers ?? 0).toString()} />
      </div>

      <div className="border-t border-white/5 pt-2 space-y-1">
        <DebugRow label="Concepts" value={metrics.concepts.toFixed(0)} />
        <DebugRow label="Neurons" value={metrics.neurons.toFixed(0)} />
        <DebugRow label="Connections" value={metrics.connections.toFixed(0)} />
        <DebugRow label="Fitness" value={(metrics.confidence * 100).toFixed(1) + "%"} />
        <DebugRow label="Memory" value={metrics.memory_size.toFixed(0)} />
      </div>

      <div className="border-t border-white/5 pt-2">
        <button
          onClick={() => setVisible(false)}
          className="w-full text-center text-[10px] text-gray-600 hover:text-gray-400 py-1"
        >
          Hide (Alt+Shift+D to show)
        </button>
      </div>
    </div>
  );
});

const SOURCE_COLORS: Record<string, string> = {
  cognitive_engine: "#22c55e",
  memory: "#3b82f6",
  reasoning: "#f59e0b",
  language: "#ec4899",
  system: "#6b7280",
};

function DebugRow({
  label,
  value,
  color,
}: {
  label: string;
  value: string;
  color?: string;
}) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-gray-500">{label}</span>
      <span className="text-gray-300 tabular-nums" style={color ? { color } : undefined}>
        {value}
      </span>
    </div>
  );
}

export default DebugOverlay;
