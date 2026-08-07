import type { ModuleId } from "./modules";

export interface SeriesPoint {
  t: number;
  value: number;
}

/** Bin module-intensity history into a fixed number of buckets over [t0,t1]. */
export function buildSeries(
  items: { ts: number; module: ModuleId; intensity: number }[],
  modules: ModuleId[],
  t0: number,
  t1: number,
  buckets = 90,
): { labels: number[]; data: Record<ModuleId, number[]> } {
  const data = {} as Record<ModuleId, number[]>;
  for (const m of modules) data[m] = new Array(buckets).fill(0);
  const labels: number[] = [];
  const span = Math.max(1, t1 - t0);
  for (let b = 0; b < buckets; b++) {
    labels.push(t0 + ((b + 0.5) / buckets) * span);
  }
  // Growing window sensitivity: later buckets carry weight from recent bursts.
  for (const it of items) {
    const norm = (it.ts - t0) / span;
    if (norm < 0 || norm > 1) continue;
    const b = Math.min(buckets - 1, Math.max(0, Math.floor(norm * buckets)));
    const decay = 0.6 + 0.4 * (b / buckets); // recent ≈ louder
    data[it.module][b] += it.intensity * decay;
  }
  return { labels, data };
}

/** Local maxima per bucket (peaks across all modules). */
export function findPeaks(
  data: Record<ModuleId, number[]>,
  buckets: number,
): number[] {
  const total = new Array(buckets).fill(0);
  const keys = Object.keys(data) as ModuleId[];
  for (const m of keys) {
    const s = data[m];
    for (let i = 0; i < buckets; i++) total[i] += s[i];
  }
  const peaks: number[] = [];
  for (let i = 1; i < buckets - 1; i++) {
    if (total[i] > total[i - 1] && total[i] >= total[i + 1]) peaks.push(i);
  }
  return peaks;
}

/**
 * Synchronization index per module: Pearson-style correlation of each
 * module's series with the summed activation, mapped to [0,1].
 */
export function computeSync(
  data: Record<ModuleId, number[]>,
  modules: ModuleId[],
): Record<ModuleId, number> {
  const buckets = modules.length ? (data[modules[0]]?.length ?? 0) : 0;
  const total = new Array(buckets).fill(0);
  for (const m of modules) {
    const s = data[m];
    for (let i = 0; i < buckets; i++) total[i] += s[i];
  }
  const out = {} as Record<ModuleId, number>;
  for (const m of modules) {
    out[m] = corr(data[m], total);
  }
  return out;
}

function corr(a: number[], b: number[]): number {
  if (a.length === 0) return 0;
  const n = a.length;
  let ma = 0;
  let mb = 0;
  for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
  ma /= n;
  mb /= n;
  let num = 0;
  let da = 0;
  let db = 0;
  for (let i = 0; i < n; i++) {
    const daa = a[i] - ma;
    const dbb = b[i] - mb;
    num += daa * dbb;
    da += daa * daa;
    db += dbb * dbb;
  }
  if (da === 0 || db === 0) return 0;
  // map correlation [-1,1] → sync [0,1] (0.5 = neutral)
  const r = num / Math.sqrt(da * db);
  return Math.max(0, Math.min(1, (r + 1) / 2));
}