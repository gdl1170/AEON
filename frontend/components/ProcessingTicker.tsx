import React, { memo, useMemo } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";

const STATUS_COLORS: Record<string, string> = {
  learning: "#22c55e",
  consolidating: "#3b82f6",
  evolving: "#a855f7",
  reflection: "#eab308",
};

function ProcessingTicker() {
  const status = useCognitiveStore((s) => s.status);
  const activity = useCognitiveStore((s) => s.activity);
  const events = useCognitiveStore((s) => s.events);

  const isActive = status !== "idle" && activity !== "idle";

  const displayText = useMemo(() => {
    if (!isActive) return "";

    const recent = events.slice(-8);

    for (let i = recent.length - 1; i >= 0; i--) {
      const e = recent[i];
      const d = e.data || {};

      if (e.type === "cognitive.thought" && d.question) {
        return String(d.question).slice(0, 100);
      }
      if (e.type === "cognitive.learned" && d.query) {
        return String(d.query).slice(0, 100);
      }
      if (e.type === "concept.created" && d.concept) {
        return String(d.concept);
      }
      if (e.type === "language.understood" && d.text) {
        return String(d.text).slice(0, 100);
      }
      if (e.type === "reasoning.deduced" && d.query) {
        return String(d.query).slice(0, 100);
      }
      if (e.type === "memory.stored" && d.content) {
        return String(d.content).slice(0, 100);
      }
    }

    return "";
  }, [isActive, events, activity]);

  const color = STATUS_COLORS[status] || "#6b7280";

  return (
    <div
      className="flex justify-center overflow-hidden transition-all duration-500 ease-in-out"
      style={{
        maxHeight: isActive && displayText ? "24px" : "0px",
        opacity: isActive && displayText ? 1 : 0,
      }}
    >
      <div
        className="flex items-center gap-2 px-4 py-1 rounded-full text-[10px] font-mono tracking-wide max-w-lg"
        style={{
          background: `linear-gradient(90deg, ${color}08, ${color}18, ${color}08)`,
          border: `1px solid ${color}25`,
        }}
      >
        <span className="shrink-0 font-semibold" style={{ color }}>
          ●
        </span>
        <span className="truncate" style={{ color: `${color}dd` }}>
          {displayText}
        </span>
      </div>
    </div>
  );
}

export default memo(ProcessingTicker);
