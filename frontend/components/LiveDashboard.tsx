import React, { memo, useMemo } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";

function MetricCard({
  label,
  value,
  format,
  color,
}: {
  label: string;
  value: number;
  format?: (n: number) => string;
  color?: string;
}) {
  const fmt = format ?? ((n: number) => {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
    if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
    return n.toFixed(1);
  });
  return (
    <div className="glass rounded-lg px-3 py-2 flex flex-col gap-0.5 min-w-[100px]">
      <span className="text-[10px] text-gray-500 font-mono uppercase tracking-wider">
        {label}
      </span>
      <span
        className="text-lg font-bold font-mono tabular-nums"
        style={color ? { color } : undefined}
      >
        {fmt(value)}
      </span>
    </div>
  );
}

function ProcessBar({
  label,
  value,
  color,
}: {
  label: string;
  value: number;
  color: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-gray-500 font-mono w-16">{label}</span>
      <div className="flex-1 h-2 bg-white/5 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${Math.min(100, Math.round(value * 100))}%`, backgroundColor: color }}
        />
      </div>
      <span className="text-[10px] text-gray-400 font-mono w-8 text-right tabular-nums">
        {(value * 100).toFixed(0)}%
      </span>
    </div>
  );
}

const LiveDashboard = memo(function LiveDashboard() {
  const metrics = useCognitiveStore((s) => s.metrics);
  const status = useCognitiveStore((s) => s.status);
  const activity = useCognitiveStore((s) => s.activity);
  const events = useCognitiveStore((s) => s.events);
  const connected = useCognitiveStore((s) => s.connected);

  const eventsPerSecond = useMemo(() => {
    if (events.length < 2) return 0;
    const now = Date.now() / 1000;
    const recent = events.filter((e) => now - e.timestamp < 10);
    return recent.length / 10;
  }, [events]);

  const statusColor = useMemo(() => {
    switch (status) {
      case "learning": return "#22c55e";
      case "consolidating": return "#3b82f6";
      case "evolving": return "#a855f7";
      case "reflection": return "#eab308";
      default: return "#6b7280";
    }
  }, [status]);

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span
            className="w-2 h-2 rounded-full animate-pulse"
            style={{ backgroundColor: statusColor }}
          />
          <span className="text-xs font-mono font-semibold text-white uppercase tracking-wider">
            {status}
          </span>
          {activity !== "idle" && (
            <span className="text-[10px] text-gray-500 italic">{activity}</span>
          )}
        </div>
        <span
          className={`text-[10px] font-mono ${
            connected ? "text-green-500" : "text-red-500"
          }`}
        >
          {connected ? "LIVE" : "OFFLINE"}
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2">
        <MetricCard label="Events" value={metrics.events} />
        <MetricCard label="Events/s" value={eventsPerSecond} format={(n) => n.toFixed(1)} />
        <MetricCard label="Concepts" value={metrics.concepts} />
        <MetricCard label="Memories" value={metrics.memory_size} />
        <MetricCard label="Neurons" value={metrics.neurons} />
        <MetricCard label="Connections" value={metrics.connections} />
        <MetricCard label="Fitness" value={metrics.confidence} format={(n) => (n * 100).toFixed(0) + "%"} color="#22c55e" />
        <MetricCard label="Doubt" value={metrics.doubt} format={(n) => (n * 100).toFixed(0) + "%"} color="#ef4444" />
        <MetricCard label="Curiosity" value={metrics.curiosity} format={(n) => (n * 100).toFixed(0) + "%"} color="#a855f7" />
        <MetricCard label="Autonomy" value={metrics.autonomy_level} format={(n) => (n * 100).toFixed(0) + "%"} color="#3b82f6" />
        <MetricCard label="Goals" value={metrics.goals} format={(n) => n.toFixed(0)} />
        <MetricCard label="Completed" value={metrics.completed_goals} format={(n) => n.toFixed(0)} />
      </div>

      <div className="glass rounded-lg p-3 space-y-1.5">
        <span className="text-[10px] text-gray-500 font-mono uppercase tracking-wider">
          Cognitive Processes
        </span>
        <ProcessBar label="Learning" value={metrics.confidence} color="#22c55e" />
        <ProcessBar label="Memory" value={metrics.identity_stability} color="#3b82f6" />
        <ProcessBar label="Evolution" value={metrics.curiosity} color="#a855f7" />
        <ProcessBar label="Autonomy" value={metrics.autonomy_level} color="#f59e0b" />
      </div>
    </div>
  );
});

export default LiveDashboard;
