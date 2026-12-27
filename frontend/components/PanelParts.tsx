import type { ReactNode } from "react";

export type Counts = Record<string, number>;

export const n = (v: number) => v.toLocaleString("it-IT");
export const share = (part: number, whole: number) => (whole > 0 ? `${((100 * part) / whole).toFixed(1).replace(".", ",")}%` : "non misurabile");
export const when = (at: number) => new Date(at * 1000).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });

export function Section({ letter, title, note, children }: { letter?: string; title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="glass rounded-xl border border-white/10 p-4" aria-label={title}>
      <h3 className="text-sm font-semibold text-white">
        {letter && <span className="mr-2 font-mono text-gray-500">{letter}</span>}{title}
      </h3>
      {note && <p className="mt-0.5 text-2xs text-gray-400">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="glass rounded-xl border border-white/10 px-4 py-3">
      <div className="text-2xs text-gray-400">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums text-white">{value}</div>
      <div className="text-2xs text-gray-400">{note}</div>
    </div>
  );
}

/** Counts of one population, each with its share of the declared total. */
export function Bars({ rows, total }: { rows: { key: string; label: string; value: number; hint?: string }[]; total: number }) {
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.key} title={r.hint}>
          <div className="flex items-baseline justify-between gap-3 text-xs">
            <span className="text-gray-300">{r.label}</span>
            <span className="shrink-0 tabular-nums text-gray-200">{n(r.value)} · {share(r.value, total)}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-white/5">
            <div className="h-full rounded-full bg-primary" style={{ width: `${total > 0 ? (100 * r.value) / total : 0}%` }} />
          </div>
          {r.hint && <div className="mt-0.5 text-2xs text-gray-500">{r.hint}</div>}
        </li>
      ))}
    </ul>
  );
}

export const rowsOf = (counts: Counts, names: Record<string, string>, hints: Record<string, string> = {}) =>
  Object.keys(names).filter((k) => counts[k]).map((k) => ({ key: k, label: names[k], value: counts[k], hint: hints[k] }));

export const button = "rounded-lg border border-white/10 px-2.5 py-1 text-2xs text-gray-200 hover:bg-white/5 disabled:opacity-40";
export const field = "max-w-full rounded-lg border border-white/10 bg-transparent px-2.5 py-1.5 text-xs text-gray-200";
