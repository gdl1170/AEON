import { useMemo } from "react";
import { useNeuralStore, ActivityEvent } from "../../stores/neuralStore";
import { EmptyHint, formatTime, intensityColor } from "./NeuralPanel";

const COLS = 24; // time buckets
const MAX_ROWS = 8; // top modules by activity

function bucketIndex(ts: number, span: number): number {
  if (span <= 0) return 0;
  const idx = Math.floor(((ts % span) / span) * COLS);
  return Math.max(0, Math.min(COLS - 1, idx));
}

export default function ActivityHeatmap() {
  const events = useNeuralStore((s) => s.events);

  const model = useMemo(() => {
    const list: ActivityEvent[] = events.slice(-240);
    if (!list.length) return null;

    const now = Math.max(...list.map((e) => e.timestamp));
    const span = Math.max(60, now - Math.min(...list.map((e) => e.timestamp)) + 1);

    const byModule: Record<string, number> = {};
    list.forEach((e) => {
      byModule[e.module_name] = (byModule[e.module_name] || 0) + 1;
    });
    const modules = Object.entries(byModule)
      .sort((a, b) => b[1] - a[1])
      .slice(0, MAX_ROWS)
      .map(([m]) => m);

    const grid: number[][] = modules.map(() => Array(COLS).fill(0));
    const intensity: number[][] = modules.map(() => Array(COLS).fill(0));
    const moduleIndex: Record<string, number> = {};
    modules.forEach((m, i) => (moduleIndex[m] = i));

    list.forEach((e) => {
      const idx = bucketIndex(e.timestamp, span);
      const mi = moduleIndex[e.module_name];
      if (mi === undefined) return;
      grid[mi][idx] += 1;
      intensity[mi][idx] = Math.max(intensity[mi][idx], e.intensity);
    });

    let maxCount = 0;
    grid.forEach((row) => row.forEach((c) => (maxCount = Math.max(maxCount, c))));
    maxCount = Math.max(1, maxCount);

    const spanStart = Math.min(...list.map((e) => e.timestamp));
    const spanEnd = Math.max(...list.map((e) => e.timestamp));
    const bucketMs = spanEnd - spanStart + 1;

    return { modules, grid, intensity, maxCount, span, spanStart, bucketMs };
  }, [events]);

  if (!model) return <EmptyHint text="No activity yet — events will fill the grid in real time." />;

  const { modules, grid, intensity, maxCount, span, spanStart, bucketMs } = model;

  const bucketTime = (col: number) => spanStart + col * (bucketMs / COLS);

  return (
    <div className="space-y-2">
      <div className="text-[10px] text-gray-400 uppercase tracking-wider">
        Module activity · last {span < 3600 ? `${Math.max(1, Math.round(span / 60))} min` : `${(span / 3600).toFixed(1)} h`}
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[520px]">
          <div className="grid gap-0.5" style={{ gridTemplateColumns: `120px repeat(${COLS}, minmax(10px,1fr))` }}>
            {modules.map((m, row) => (
              <div key={m} className="contents">
                <div className="text-[10px] text-gray-400 truncate pr-2 flex items-center">
                  {m}
                </div>
                {Array.from({ length: COLS }).map((_, col) => {
                  const count = grid[row][col];
                  const alpha = count ? Math.min(1, 0.12 + (count / maxCount) * 0.88) : 0;
                  const base = intensity[row][col] >= 0.7 ? "0,212,170" : count ? "34,211,238" : "255,255,255";
                  return (
                    <div
                      key={col}
                      title={`${m} · ${count} events · near ${formatTime(bucketTime(col))}`}
                      className="aspect-square rounded-[3px] transition-colors duration-300"
                      style={{ backgroundColor: count ? `rgba(${base},${alpha})` : "rgba(255,255,255,0.04)" }}
                    />
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="flex items-center gap-1 text-[10px] text-gray-400">
        <span>less</span>
        {[0, 0.3, 0.55, 0.8, 1].map((a) => (
          <span key={a} className="w-3 h-3 rounded-sm" style={{ backgroundColor: intensityColor(a) }} />
        ))}
        <span>more</span>
        <span className="ml-auto">peak intensity tinted teal</span>
      </div>
    </div>
  );
}