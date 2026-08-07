import { useMemo } from "react";
import { useNeuralStore } from "../../../stores/neuralStore";
import { COGNITIVE_MODULES, mapEventToModule, getModule } from "../../../lib/neuro/modules";
import { buildSeries, findPeaks, computeSync } from "../../../lib/neuro/series";

const BUCKETS = 110;
const WINDOW_MS = 60000;
const W = 800;
const H = 300;
const PAD = 8;

interface Pt { x: number; y: number }

export default function CognitiveOscilloscope() {
  const events = useNeuralStore((s) => s.events);
  const livePeaks = useNeuralStore((s) => s.metrics.activation.peaks || []);
  const peakCount = useNeuralStore((s) => s.metrics.activation.peak_count || 0);

  const view = useMemo(() => {
    const now = Date.now();
    const itemized = events
      .map((e) => {
        const module = mapEventToModule(e);
        if (!module) return null;
        const ts = (e.timestamp || Date.now() / 1000) * 1000;
        return { ts, module, intensity: e.intensity ?? 0.5 };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);
    const t1 = itemized.length ? Math.max(now, itemized[itemized.length - 1].ts) : now;
    const t0 = t1 - WINDOW_MS;
    const series = buildSeries(itemized, COGNITIVE_MODULES.map((m) => m.id), t0, t1, BUCKETS);
    let mx = 0;
    for (const m of COGNITIVE_MODULES) {
      for (const v of series.data[m.id]) if (v > mx) mx = v;
    }
    mx = Math.max(0.01, mx);
    const peaks = findPeaks(series.data, BUCKETS);
    const sync = computeSync(series.data, COGNITIVE_MODULES.map((m) => m.id));
    return { t0, t1, series, mx, peaks, sync, count: itemized.length };
  }, [events]);

  const modulePoints = useMemo(() => {
    const map = new Map<string, Pt[]>();
    for (const m of COGNITIVE_MODULES) {
      const pts: Pt[] = view.series.data[m.id].map((v, b) => ({
        x: PAD + (b / (BUCKETS - 1)) * (W - PAD * 2),
        y: H - PAD - (v / view.mx) * (H - PAD * 2),
      }));
      map.set(m.id, pts);
    }
    return map;
  }, [view]);

  const totalSeries = useMemo(() => {
    const pts: Pt[] = [];
    for (let b = 0; b < BUCKETS; b++) {
      let v = 0;
      for (const m of COGNITIVE_MODULES) v += view.series.data[m.id][b];
      pts.push({
        x: PAD + (b / (BUCKETS - 1)) * (W - PAD * 2),
        y: H - PAD - ((v / (view.mx * 2)) * (H - PAD * 2)),
      });
    }
    return pts;
  }, [view]);

  const topSync = useMemo(
    () =>
      [...COGNITIVE_MODULES.map((m) => ({ id: m.id, v: view.sync[m.id] ?? 0, color: m.color }))].sort(
        (a, b) => b.v - a.v,
      ),
    [view],
  );

  return (
    <div className="absolute inset-0 p-4 overflow-hidden flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-sm font-semibold text-onglass">Cognitive Oscilloscope</div>
        <div className="text-[11px] text-gray-500 font-mono">
          {view.count} events · {peakCount} live peaks · {view.peaks.length} detected
        </div>
      </div>

      {/* Activation over time (multi-module) */}
      <div className="relative flex-1 min-h-0 glass rounded-xl border border-white/10 overflow-hidden">
        <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 w-full h-full" preserveAspectRatio="none">
          {/* grid */}
          {[0, 1, 2, 3].map((i) => (
            <line key={i} x1={PAD} x2={W - PAD} y1={PAD + (i * (H - PAD * 2)) / 3} y2={PAD + (i * (H - PAD * 2)) / 3} stroke="rgba(255,255,255,0.05)" />
          ))}
          {/* total area */}
          <polyline points={totalSeries.map((p) => `${p.x},${p.y}`).join(" ")} fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth={1.5} strokeDasharray="6 4" />
          {/* module curves */}
          {COGNITIVE_MODULES.map((m) => {
            const pts = modulePoints.get(m.id)!;
            return (
              <polyline
                key={m.id}
                points={pts.map((p) => `${p.x},${p.y}`).join(" ")}
                fill="none"
                stroke={m.color}
                strokeWidth={1.4}
                opacity={0.7}
              />
            );
          })}
          {/* detected peaks */}
          {view.peaks.map((b) => {
            const x = PAD + (b / (BUCKETS - 1)) * (W - PAD * 2);
            return (
              <g key={b}>
                <line x1={x} x2={x} y1={PAD} y2={H - PAD} stroke="rgba(245,158,11,0.28)" strokeDasharray="2 3" />
                <polygon points={`${x},${PAD} ${x - 4},${PAD + 7} ${x + 4},${PAD + 7}`} fill="#fbbf24" />
              </g>
            );
          })}
        </svg>
        {view.count === 0 && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <span className="text-[11px] text-gray-600 bg-black/40 px-3 py-1.5 rounded-lg border border-white/5">
              no cognitive activity observed yet
            </span>
          </div>
        )}
        <div className="absolute top-2 left-2 text-[10px] text-gray-500 uppercase tracking-wider">activation over last {WINDOW_MS / 1000}s</div>
      </div>

      {/* Module synchronization */}
      <div className="shrink-0 glass rounded-xl px-4 py-3 border border-white/10">
        <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-2">Module synchronization</div>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {topSync.map((s) => (
            <div key={s.id} className="flex items-center gap-1.5 text-[11px]">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: s.color }} />
              <span className="text-gray-300">{getModule(s.id).label}</span>
              <span className="font-mono text-gray-400">{(s.v * 100).toFixed(0)}%</span>
            </div>
          ))}
        </div>
        {/* sync bars */}
        <div className="mt-2 space-y-1">
          {topSync.slice(0, 5).map((s) => (
            <div key={s.id} className="flex items-center gap-2">
              <span className="w-28 shrink-0 text-[10px] text-gray-500">{getModule(s.id).label}</span>
              <div className="flex-1 h-1.5 rounded-full bg-white/5 overflow-hidden">
                <div className="h-full rounded-full" style={{ width: `${s.v * 100}%`, backgroundColor: s.color }} />
              </div>
            </div>
          ))}
        </div>
        <div className="mt-2 text-[9px] text-gray-600">Top-5 co-activation with the global wave. Triangle markers = detected peaks.</div>
      </div>
    </div>
  );
}