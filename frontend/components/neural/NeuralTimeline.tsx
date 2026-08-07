import { useMemo } from "react";
import { useNeuralStore } from "../../stores/neuralStore";
import { EmptyHint, formatTime } from "./NeuralPanel";

function regionColor(region: string): string {
  const map: Record<string, string> = {
    perception: "text-cyan-400",
    semantic_learning: "text-emerald-400",
    entity_recognition: "text-lime-400",
    knowledge_acquisition: "text-blue-400",
    validation: "text-amber-400",
    memory_consolidation: "text-fuchsia-400",
    reasoning: "text-violet-400",
    decision: "text-rose-400",
    response_generation: "text-orange-400",
  };
  return map[region] || "text-slate-400";
}

export default function NeuralTimeline({ limit = 40 }: { limit?: number }) {
  const events = useNeuralStore((s) => s.events);

  const rows = useMemo(() => events.slice(-limit).reverse(), [events, limit]);

  if (!rows.length) return <EmptyHint text="Waiting for neural activity…" />;

  return (
    <div className="space-y-1 max-h-[420px] overflow-y-auto pr-1 scrollbar-thin">
      {rows.map((e) => (
        <div
          key={e.id}
          className="flex items-center gap-2 rounded-lg bg-subtle border border-subtle px-2 py-1.5"
        >
          <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${regionColor(e.cognitive_region)}`} />
          <span className="text-[10px] font-mono text-gray-400 w-[70px] shrink-0">
            {formatTime(e.timestamp)}
          </span>
          <span className="text-[11px] text-onglass truncate min-w-0 flex-1">
            {e.event_type}
          </span>
          <span className="text-[10px] text-gray-400 truncate hidden sm:block max-w-[140px]">
            {e.module_name}
          </span>
          <span className="shrink-0 flex items-center gap-1.5">
            <span title="intensity" className="text-[10px] font-mono text-primary">
              {e.intensity.toFixed(1)}
            </span>
            {e.reasoning_depth > 0 && (
              <span title="reasoning depth" className="text-[10px] font-mono text-violet-400">
                d{e.reasoning_depth}
              </span>
            )}
            {(e.memory_reads > 0 || e.memory_writes > 0) && (
              <span title="memory ops" className="text-[10px] font-mono text-fuchsia-400">
                R{e.memory_reads}·W{e.memory_writes}
              </span>
            )}
          </span>
        </div>
      ))}
    </div>
  );
}