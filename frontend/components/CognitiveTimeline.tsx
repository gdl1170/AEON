import React, { memo, useRef, useEffect } from "react";
import { useCognitiveStore, TimelineEntry } from "../stores/cognitiveStore";

const SOURCE_COLORS: Record<string, string> = {
  system: "#6b7280",
  cognitive_engine: "#22c55e",
  memory: "#3b82f6",
  reasoning: "#f59e0b",
  language: "#ec4899",
  simulation: "#8b5cf6",
  concept: "#14b8a6",
  goal: "#f97316",
  identity: "#a855f7",
  attention: "#06b6d4",
  frontend_test: "#ef4444",
};

function TimelineIcon({ type }: { type: string }) {
  const dot = type.includes("created")
    ? "+"
    : type.includes("completed")
    ? "\u2713"
    : type.includes("error")
    ? "\u2717"
    : type.includes("consolidated")
    ? "\u25B6"
    : "\u2022";
  return (
    <span className="w-4 text-center text-[10px] font-mono text-gray-500">
      {dot}
    </span>
  );
}

const TimelineRow = memo(function TimelineRow({
  entry,
  isLatest,
}: {
  entry: TimelineEntry;
  isLatest: boolean;
}) {
  const ts = new Date(entry.timestamp * 1000);
  const time = ts.toLocaleTimeString();
  const color = SOURCE_COLORS[entry.source] || "#6b7280";

  return (
    <div
      className={`flex items-start gap-2 px-2 py-1 rounded ${
        isLatest ? "bg-primary/5" : ""
      } transition-colors`}
    >
      <span className="text-[10px] text-gray-600 font-mono w-14 shrink-0 tabular-nums">
        {time}
      </span>
      <span
        className="text-[10px] font-mono w-20 shrink-0"
        style={{ color }}
      >
        {entry.source}
      </span>
      <TimelineIcon type={entry.type} />
      <span className="text-[11px] text-gray-300 font-mono truncate">
        {entry.summary}
      </span>
    </div>
  );
});

const CognitiveTimeline = memo(function CognitiveTimeline() {
  const timeline = useCognitiveStore((s) => s.timeline);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [timeline.length]);

  return (
    <div className="glass rounded-lg p-3 max-h-[400px] overflow-y-auto scrollbar-thin">
      <div className="flex items-center justify-between mb-2">
        <span className="text-[10px] text-gray-500 font-mono uppercase tracking-wider">
          Cognitive Timeline
        </span>
        <span className="text-[10px] text-gray-600 font-mono">
          {timeline.length} events
        </span>
      </div>
      {timeline.length === 0 ? (
        <div className="text-[10px] text-gray-600 font-mono text-center py-4">
          Waiting for events...
        </div>
      ) : (
        timeline.map((entry, i) => (
          <TimelineRow
            key={entry.id}
            entry={entry}
            isLatest={i === timeline.length - 1}
          />
        ))
      )}
      <div ref={bottomRef} />
    </div>
  );
});

export default CognitiveTimeline;
