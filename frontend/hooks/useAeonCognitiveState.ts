import { useEffect } from "react";
import { getAeonStream } from "../services/aeonStream";
import { useCognitiveStore } from "../stores/cognitiveStore";

export function useAeonCognitiveState() {
  const connected = useCognitiveStore((s) => s.connected);
  const status = useCognitiveStore((s) => s.status);
  const activity = useCognitiveStore((s) => s.activity);
  const metrics = useCognitiveStore((s) => s.metrics);
  const debugMode = useCognitiveStore((s) => s.debugMode);
  const toggleDebug = useCognitiveStore((s) => s.toggleDebug);

  useEffect(() => {
    const stream = getAeonStream();
    stream.connect();

    const handler = (e: KeyboardEvent) => {
      if (e.altKey && e.shiftKey && e.key === "D") {
        toggleDebug();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [toggleDebug]);

  const statusColor = (() => {
    switch (status) {
      case "learning": return "#22c55e";
      case "consolidating": return "#3b82f6";
      case "evolving": return "#a855f7";
      case "reflection": return "#eab308";
      default: return "#6b7280";
    }
  })();

  const activityLabel = status !== "idle"
    ? `AEON ${status.charAt(0).toUpperCase() + status.slice(1)}`
    : "AEON Idle";

  return {
    state: {
      status,
      activity: { name: activity, progress: metrics.confidence },
      processes: {
        learning: { active: status === "learning", progress: metrics.confidence },
        memory: { active: status === "consolidating", progress: metrics.identity_stability },
        evolution: { active: status === "evolving", progress: metrics.curiosity },
      },
      metrics: {
        events: metrics.events,
        concepts: metrics.concepts,
        memories: metrics.memory_size,
        fitness: metrics.confidence,
      },
    },
    connected,
    metrics: {
      events: metrics.events,
      concepts: metrics.concepts,
      memories: metrics.memory_size,
      fitness: metrics.confidence,
    },
    activityLabel,
    pulseColor: statusColor,
    debugMode,
    toggleDebug,
  };
}

export function useInjectTestEvent() {
  return async () => {
    const stream = getAeonStream();
    return stream.injectTestEvent();
  };
}
