import React, { memo, useMemo } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";

function formatNumber(n: number): string {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
  return String(n);
}

function ProgressBar({ value, color }: { value: number; color: string }) {
  return (
    <div className="w-16 h-1 bg-white/5 rounded-full overflow-hidden">
      <div
        className="h-full rounded-full transition-all duration-300 ease-out"
        style={{ width: `${Math.round(value * 100)}%`, backgroundColor: color }}
      />
    </div>
  );
}

const PulseDot = memo(function PulseDot({
  color,
  animate,
}: {
  color: string;
  animate: boolean;
}) {
  return (
    <span className="relative inline-flex items-center justify-center w-2 h-2">
      <span
        className={`absolute inline-flex w-full h-full rounded-full ${
          animate ? "cognitive-pulse-ring" : ""
        }`}
        style={{ backgroundColor: color }}
      />
      <span
        className="relative inline-flex w-1.5 h-1.5 rounded-full"
        style={{ backgroundColor: color }}
      />
    </span>
  );
});

const STATUS_CONFIG: Record<string, { label: string; color: string }> = {
  learning: { label: "AEON Learning", color: "#22c55e" },
  consolidating: { label: "AEON Consolidating", color: "#3b82f6" },
  evolving: { label: "AEON Evolving", color: "#a855f7" },
  reflection: { label: "AEON Reflection", color: "#eab308" },
  idle: { label: "AEON Idle", color: "#6b7280" },
};

function AeonCognitiveStatusBar() {
  const status = useCognitiveStore((s) => s.status);
  const activity = useCognitiveStore((s) => s.activity);
  const connected = useCognitiveStore((s) => s.connected);
  const metrics = useCognitiveStore((s) => s.metrics);

  const cfg = STATUS_CONFIG[status] || STATUS_CONFIG.idle;

  const processBars = useMemo(
    () => [
      {
        key: "learning" as const,
        label: "Learn",
        color: "#22c55e",
        value: metrics.confidence,
        active: status === "learning",
      },
      {
        key: "memory" as const,
        label: "Mem",
        color: "#3b82f6",
        value: metrics.identity_stability,
        active: status === "consolidating",
      },
      {
        key: "evolution" as const,
        label: "Evo",
        color: "#a855f7",
        value: metrics.curiosity,
        active: status === "evolving",
      },
    ],
    [metrics, status]
  );

  const activityShort = activity.length > 24 ? activity.slice(0, 22) + ".." : activity;

  return (
    <div
      className={`flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-1 rounded-lg text-2xs font-mono transition-all ${
        connected
          ? "bg-primary/5 border border-primary/10"
          : "bg-red-500/5 border border-red-500/10"
      }`}
    >
      <div className="flex items-center gap-1.5 min-w-[100px]">
        <PulseDot color={cfg.color} animate={status !== "idle"} />
        <span className="font-semibold tracking-wide" style={{ color: cfg.color }}>
          {cfg.label}
        </span>
      </div>

      {processBars.map((p) => (
        <div key={p.key} className="flex items-center gap-1.5">
          <span
            className="text-gray-500 font-medium"
            style={{ color: p.active ? p.color : undefined }}
          >
            {p.label}
          </span>
          <ProgressBar value={p.value} color={p.color} />
          <span className="text-gray-600 w-6 tabular-nums text-right">
            {Math.round(p.value * 100)}%
          </span>
        </div>
      ))}

      <div className="w-px h-4 bg-white/10" />

      <div className="flex items-center gap-2 text-gray-500">
        <span className="text-gray-600">Events</span>
        <span className="text-gray-300 font-semibold tabular-nums">
          {formatNumber(metrics.events)}
        </span>
      </div>
      <div className="flex items-center gap-2 text-gray-500">
        <span className="text-gray-600">Concepts</span>
        <span className="text-gray-300 font-semibold tabular-nums">
          {formatNumber(metrics.concepts)}
        </span>
      </div>
      <div className="flex items-center gap-2 text-gray-500">
        <span className="text-gray-600">Fitness</span>
        <span className="text-gray-300 font-semibold tabular-nums">
          {(metrics.confidence * 100).toFixed(0)}%
        </span>
      </div>

      {status !== "idle" && activity !== "idle" && (
        <span className="text-gray-600 italic truncate max-w-[120px] hidden lg:inline">
          {activityShort}
        </span>
      )}
    </div>
  );
}

export default memo(AeonCognitiveStatusBar);
