import { useNeuralStore } from "../../stores/neuralStore";
import { EmptyHint } from "./NeuralPanel";

export default function ReasoningMonitor() {
  const reasoning = useNeuralStore((s) => s.metrics?.reasoning);

  if (!reasoning) return <EmptyHint text="No reasoning metrics yet." />;

  const ops = [
    { label: "Hypotheses", value: reasoning.hypotheses, color: "bg-violet-500" },
    { label: "Deductions", value: reasoning.deductions, color: "bg-cyan-500" },
    { label: "Simulations", value: reasoning.simulations, color: "bg-emerald-500" },
    { label: "Validations", value: reasoning.validations, color: "bg-amber-500" },
  ];
  const totalOps = ops.reduce((a, o) => a + o.value, 0) || 1;

  const depthMax = Math.max(reasoning.max_depth, 1);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Events</div>
          <div className="text-lg font-bold font-mono">{reasoning.reasoning_events}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Avg depth</div>
          <div className="text-lg font-bold font-mono">{reasoning.avg_depth.toFixed(1)}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Max depth</div>
          <div className="text-lg font-bold font-mono text-violet-400">{reasoning.max_depth}</div>
        </div>
        <div className="rounded-xl bg-subtle border border-subtle px-3 py-2 text-center">
          <div className="text-[10px] text-gray-400 uppercase">Confidence</div>
          <div className="text-lg font-bold font-mono text-primary">{(reasoning.avg_confidence * 100).toFixed(0)}%</div>
        </div>
      </div>

      <div>
        <div className="text-[10px] text-gray-400 uppercase tracking-wider mb-1">Reasoning operations</div>
        <div className="flex gap-1 h-4 rounded-full overflow-hidden bg-subtle">
          {ops.map((o) => (
            <div
              key={o.label}
              className={`h-full ${o.color} transition-all duration-500`}
              style={{ width: `${(o.value / totalOps) * 100}%` }}
              title={`${o.label}: ${o.value}`}
            />
          ))}
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1 mt-2">
          {ops.map((o) => (
            <span key={o.label} className="text-[10px] text-gray-400">
              <span className={`inline-block w-2 h-2 rounded-sm mr-1 ${o.color}`} />
              {o.label} <span className="font-mono text-onglass">{o.value}</span>
            </span>
          ))}
        </div>
      </div>

      <div>
        <div className="text-[10px] text-gray-400 uppercase tracking-wider mb-1">Depth distribution</div>
        <div className="space-y-1">
          {Object.entries(reasoning.depth_distribution || {})
            .map(([depth, count]) => ({ depth: Number(depth), count }))
            .sort((a, b) => a.depth - b.depth)
            .map((d) => (
              <div key={d.depth} className="flex items-center gap-2">
                <span className="text-[10px] font-mono text-gray-400 w-5">d{d.depth}</span>
                <div className="flex-1 h-1.5 bg-subtle rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full bg-violet-500/70 transition-all duration-500"
                    style={{ width: `${(d.count / depthMax) * 100}%` }}
                  />
                </div>
                <span className="text-[10px] font-mono text-gray-400 w-6 text-right">{d.count}</span>
              </div>
            ))}
        </div>
      </div>
    </div>
  );
}