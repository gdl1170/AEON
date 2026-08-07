import { EvolutionStatus } from "./AeonEvolutionAPI";

interface Props {
  status: EvolutionStatus | null;
}

export default function EvolutionMeter({ status }: Props) {
  const score = status?.evolution_score ?? 0;
  const ready = status?.export_status === "available";
  const locked = status?.export_status === "locked";
  const pct = Math.min(100, Math.max(0, score));

  const barColor = pct >= 85 ? "bg-green-500" : pct >= 60 ? "bg-yellow-500" : "bg-red-500";

  return (
    <div className="glass border border-white/10 rounded-xl p-4">
      <h2 className="text-sm font-semibold text-white mb-2">Evolution Meter</h2>
      <div className="text-xs text-gray-500 mb-1">{status?.aeon_id ?? "AEON"}</div>

      <div className="w-full bg-gray-800 rounded-full h-5 mb-1 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="flex items-center justify-between mb-2">
        <span className="text-lg font-bold text-white">{pct.toFixed(1)}%</span>
        <span className={`text-[10px] px-2 py-0.5 rounded-full font-mono ${
          ready ? "bg-green-900/40 text-green-400 border border-green-500/30" :
          locked ? "bg-red-900/40 text-red-400 border border-red-500/30" :
          "bg-yellow-900/40 text-yellow-400 border border-yellow-500/30"
        }`}>
          {ready ? "EXPORT READY" : locked ? "LOCKED" : "EVOLVING"}
        </span>
      </div>

      {status && status.below_threshold_params.length > 0 && (
        <div className="mt-2 p-2 bg-red-900/20 border border-red-500/20 rounded-lg">
          <p className="text-[10px] text-red-400 font-mono">Below threshold:</p>
          {status.below_threshold_params.map((p, i) => (
            <p key={i} className="text-[10px] text-red-300 font-mono">- {p}</p>
          ))}
        </div>
      )}

      <div className="mt-2 text-[10px] text-gray-600 font-mono">
        Threshold: 85% | Min param: 70%
      </div>
    </div>
  );
}
