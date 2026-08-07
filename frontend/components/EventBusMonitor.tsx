import React, { memo, useMemo } from "react";
import { useCognitiveStore } from "../stores/cognitiveStore";

const COMPONENT_COLORS: Record<string, string> = {
  cognitive_engine: "#22c55e",
  memory: "#3b82f6",
  reasoning: "#f59e0b",
  language: "#ec4899",
  simulation: "#8b5cf6",
  concept: "#14b8a6",
  goal: "#f97316",
  identity: "#a855f7",
  attention: "#06b6d4",
  system: "#6b7280",
};

const EventBusMonitor = memo(function EventBusMonitor() {
  const eventBus = useCognitiveStore((s) => s.eventBus);
  const events = useCognitiveStore((s) => s.events);

  const sourceStats = useMemo(() => {
    if (!eventBus?.sources) return [];
    return Object.entries(eventBus.sources)
      .sort(([, a], [, b]) => b - a)
      .slice(0, 12)
      .map(([source, count]) => ({
        source,
        count,
        color: COMPONENT_COLORS[source] || "#6b7280",
        lastEvent: events.findLast((e) => e.source === source),
      }));
  }, [eventBus, events]);

  const eventTypeStats = useMemo(() => {
    if (!eventBus?.event_types) return [];
    return Object.entries(eventBus.event_types)
      .sort(([, a], [, b]) => b - a)
      .slice(0, 15)
      .map(([type, count]) => ({ type, count }));
  }, [eventBus]);

  if (!eventBus) {
    return (
      <div className="glass rounded-lg p-3">
        <div className="text-[10px] text-gray-600 font-mono text-center py-4">
          Event Bus offline
        </div>
      </div>
    );
  }

  return (
    <div className="glass rounded-lg p-3 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-[10px] text-gray-500 font-mono uppercase tracking-wider">
          Event Bus Monitor
        </span>
        <span className="text-[10px] text-gray-600 font-mono">
          {eventBus.total_events} total · {eventBus.subscribers} subs
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div>
          <span className="text-[10px] text-gray-600 font-mono mb-1 block">
            Sources
          </span>
          {sourceStats.map((s) => (
            <div
              key={s.source}
              className="flex items-center gap-2 py-0.5"
            >
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{ backgroundColor: s.color }}
              />
              <span className="text-[10px] font-mono text-gray-400 flex-1 truncate">
                {s.source}
              </span>
              <span className="text-[10px] font-mono text-gray-500 tabular-nums">
                {s.count}
              </span>
            </div>
          ))}
        </div>

        <div>
          <span className="text-[10px] text-gray-600 font-mono mb-1 block">
            Event Types
          </span>
          {eventTypeStats.map((t) => (
            <div key={t.type} className="flex items-center gap-2 py-0.5">
              <span className="text-[10px] font-mono text-gray-400 flex-1 truncate">
                {t.type.split(".").pop()}
              </span>
              <span className="text-[10px] font-mono text-gray-500 tabular-nums">
                {t.count}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="flex gap-2 text-[10px] text-gray-600 font-mono">
        <span>
          Bridges: F
          {eventBus.has_fabric_bridge ? "\u2713" : "\u2717"}
        </span>
        <span>
          E{eventBus.has_evolution_bridge ? "\u2713" : "\u2717"}
        </span>
        <span>
          N{eventBus.has_neural_bridge ? "\u2713" : "\u2717"}
        </span>
      </div>
    </div>
  );
});

export default EventBusMonitor;
