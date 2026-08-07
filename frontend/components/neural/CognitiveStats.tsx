import { useNeuralStore } from "../../stores/neuralStore";
import { Panel, Stat, EmptyHint } from "./NeuralPanel";

export default function CognitiveStats() {
  const activation = useNeuralStore((s) => s.metrics?.activation);
  const lifetime = useNeuralStore((s) => s.metrics?.lifetime);

  if (!activation) {
    return <EmptyHint text="Waiting for metrics…" />;
  }

  const mostActive = activation.most_active_modules || [];
  const moduleTimes = activation.avg_module_time_ms || {};

  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        <Stat label="Events" value={activation.events} accent="text-cyan-400" />
        <Stat label="Rate" value={activation.events_per_second} unit="/s" accent="text-cyan-400" />
        <Stat label="Avg intensity" value={activation.avg_intensity.toFixed(2)} accent="text-primary" />
        <Stat label="Peaks" value={activation.peak_count} accent="text-amber-400" />
        <Stat label="Avg duration" value={activation.avg_duration_ms.toFixed(1)} unit="ms" />
        <Stat label="Max intensity" value={activation.max_intensity.toFixed(2)} accent="text-rose-400" />
      </div>

      {lifetime && (
        <div className="flex items-center gap-2 text-[11px] text-gray-400">
          <span>Lifetime observed:</span>
          <span className="font-mono text-onglass">{lifetime.total_observed}</span>
          <span className="mx-1">·</span>
          <span>rate</span>
          <span className="font-mono text-onglass">{lifetime.rate_per_second.toFixed(2)}/s</span>
        </div>
      )}

      {activation.peaks && activation.peaks.length > 0 && (
        <div className="space-y-1">
          <div className="text-[10px] text-gray-400 uppercase tracking-wider">Recent peaks</div>
          {activation.peaks.slice(0, 4).map((p, i) => (
            <div key={i} className="flex justify-between text-[11px] rounded-lg bg-subtle px-2 py-1">
              <span className="text-onglass truncate">{p.module}</span>
              <span className="text-gray-400 font-mono">{p.intensity.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}

      {mostActive.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-[10px] text-gray-400 uppercase tracking-wider">Most active modules</div>
          {mostActive.slice(0, 6).map((m) => (
            <div key={m.module} className="space-y-1">
              <div className="flex justify-between text-[11px]">
                <span className="text-onglass truncate">{m.module}</span>
                <span className="text-gray-400 font-mono">{m.count} · {(m.frequency * 100).toFixed(0)}%</span>
              </div>
              <div className="h-1.5 bg-subtle rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-primary to-cyan-500 transition-all duration-500"
                  style={{ width: `${Math.min(100, m.frequency * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {moduleTimes && Object.keys(moduleTimes).length > 0 && (
        <div className="hidden md:block">
          <div className="text-[10px] text-gray-400 uppercase tracking-wider mb-1">
            Avg module time (ms)
          </div>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(moduleTimes)
              .sort((a, b) => b[1] - a[1])
              .slice(0, 8)
              .map(([module, ms]) => (
                <span key={module} className="text-[10px] font-mono bg-subtle rounded-md px-1.5 py-0.5 text-onglass">
                  {module}: {ms.toFixed(1)}
                </span>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}