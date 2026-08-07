import { useNeuralStore, MemoryStoreKey, MEMORY_STORE_LABELS } from "../../stores/neuralStore";
import { EmptyHint } from "./NeuralPanel";

const STORE_ORDER: MemoryStoreKey[] = [
  "working_memory",
  "episodic_memory",
  "semantic_memory",
  "reasoning_memory",
  "candidate_knowledge",
];

const ACCENTS: Record<MemoryStoreKey, string> = {
  working_memory: "from-cyan-500 to-teal-400",
  episodic_memory: "from-violet-500 to-purple-400",
  semantic_memory: "from-emerald-500 to-green-400",
  reasoning_memory: "from-amber-500 to-yellow-400",
  candidate_knowledge: "from-rose-500 to-pink-400",
};

export default function MemoryMonitor() {
  const memory = useNeuralStore((s) => s.metrics?.memory);

  if (!memory) return <EmptyHint text="No memory metrics yet." />;

  const totals = memory.totals || { reads: 0, writes: 0, hits: 0, misses: 0, hit_rate: 0, growth: 0 };
  const stores = memory.stores || {};

  const maxOp = Math.max(
    1,
    ...STORE_ORDER.map((k) => Math.max(stores[k]?.reads || 0, stores[k]?.writes || 0)),
  );

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Reads</div>
          <div className="text-lg font-bold font-mono text-cyan-400">{totals.reads}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Writes</div>
          <div className="text-lg font-bold font-mono text-emerald-400">{totals.writes}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Hit rate</div>
          <div className="text-lg font-bold font-mono text-primary">{(totals.hit_rate * 100).toFixed(0)}%</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Misses</div>
          <div className="text-lg font-bold font-mono text-amber-400">{totals.misses}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Growth</div>
          <div className="text-lg font-bold font-mono text-rose-400">{totals.growth > 0 ? `+${totals.growth}` : totals.growth}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Hits</div>
          <div className="text-lg font-bold font-mono">{totals.hits}</div>
        </div>
      </div>

      <div className="grid sm:grid-cols-2 gap-2">
        {STORE_ORDER.map((key) => {
          const s = stores[key] || {} as { reads: number; writes: number; hits: number; misses: number; hit_rate: number; growth: number; avg_latency_ms: number; events: number };
          return (
            <div key={key} className="rounded-xl bg-subtle border border-subtle p-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] text-onglass font-medium">{MEMORY_STORE_LABELS[key]}</span>
                <span className="text-[10px] font-mono text-gray-400">
                  hit {(s.hit_rate * 100).toFixed(0)}%
                </span>
              </div>
              <div className="flex items-end gap-1 h-10 mb-1">
                <div className="flex-1 flex flex-col justify-end" title={`reads ${s.reads}`}>
                  <div className="w-full rounded-t bg-cyan-500/70 transition-all duration-500" style={{ height: `${((s.reads || 0) / maxOp) * 100}%` }} />
                </div>
                <div className="flex-1 flex flex-col justify-end" title={`writes ${s.writes}`}>
                  <div className="w-full rounded-t bg-emerald-500/70 transition-all duration-500" style={{ height: `${((s.writes || 0) / maxOp) * 100}%` }} />
                </div>
              </div>
              <div className="flex justify-between text-[10px] font-mono text-gray-400">
                <span>R{s.reads}</span>
                <span>W{s.writes}</span>
                <span>hit {s.hits} / miss {s.misses}</span>
                <span>{s.growth > 0 ? `+${s.growth}` : s.growth}</span>
              </div>
              {(s.avg_latency_ms ?? 0) > 0 && (
                <div className="text-[10px] text-gray-400 mt-1">latency {s.avg_latency_ms.toFixed(1)} ms</div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}