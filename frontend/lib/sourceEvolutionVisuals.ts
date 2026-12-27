/**
 * Source Evolution — centralized visual semantics.
 *
 * Single source of truth for the semantic → visual mapping of source
 * lifecycle states, segment cognitive states and reprocessing triggers.
 * Dashboards import from here; colors are never hardcoded in components.
 */

export interface VisualSemantic {
  label: string;
  badge: string; // tailwind badge classes
  dot: string;   // tailwind dot classes
  hex: string;   // raw color (svg graph nodes)
}

export const LIFECYCLE_VISUALS: Record<string, VisualSemantic> = {
  received: { label: "Received", badge: "bg-white/5 text-gray-400 border border-white/10", dot: "bg-gray-400", hex: "#9ca3af" },
  ingested: { label: "Ingested", badge: "bg-sky-500/10 text-sky-300 border border-sky-500/30", dot: "bg-sky-400", hex: "#38bdf8" },
  segmented: { label: "Segmented", badge: "bg-cyan-500/10 text-cyan-300 border border-cyan-500/30", dot: "bg-cyan-400", hex: "#22d3ee" },
  partially_processed: { label: "Partially Processed", badge: "bg-amber-500/10 text-amber-300 border border-amber-500/30", dot: "bg-amber-400", hex: "#fbbf24" },
  processed: { label: "Processed", badge: "bg-teal-500/10 text-teal-300 border border-teal-500/30", dot: "bg-teal-400", hex: "#2dd4bf" },
  knowledge_extracted: { label: "Knowledge Extracted", badge: "bg-indigo-500/10 text-indigo-300 border border-indigo-500/30", dot: "bg-indigo-400", hex: "#818cf8" },
  validated: { label: "Validated", badge: "bg-green-500/10 text-green-300 border border-green-500/30", dot: "bg-green-400", hex: "#4ade80" },
  conflicting: { label: "Conflicting", badge: "bg-rose-500/10 text-rose-300 border border-rose-500/30", dot: "bg-rose-400", hex: "#fb7185" },
  pending: { label: "Pending", badge: "bg-yellow-500/10 text-yellow-300 border border-yellow-500/30", dot: "bg-yellow-400", hex: "#facc15" },
  rejected: { label: "Rejected", badge: "bg-red-500/10 text-red-300 border border-red-500/30", dot: "bg-red-400", hex: "#f87171" },
  low_relevance: { label: "Low Relevance", badge: "bg-stone-500/10 text-stone-300 border border-stone-500/30", dot: "bg-stone-400", hex: "#a8a29e" },
  obsolete: { label: "Obsolete", badge: "bg-purple-500/10 text-purple-300 border border-purple-500/30", dot: "bg-purple-400", hex: "#a78bfa" },
  reprocess_required: { label: "Reprocess Required", badge: "bg-orange-500/10 text-orange-300 border border-orange-500/30", dot: "bg-orange-400", hex: "#fb923c" },
  reprocessing: { label: "Reprocessing", badge: "bg-fuchsia-500/10 text-fuchsia-300 border border-fuchsia-500/30", dot: "bg-fuchsia-400", hex: "#e879f9" },
  consolidated: { label: "Consolidated", badge: "bg-emerald-500/10 text-emerald-300 border border-emerald-500/30", dot: "bg-emerald-400", hex: "#34d399" },
  archived: { label: "Archived", badge: "bg-white/5 text-gray-500 border border-white/10", dot: "bg-gray-600", hex: "#4b5563" },
};

export const SEGMENT_STATE_VISUALS: Record<string, VisualSemantic> = {
  unseen: { label: "Unseen", badge: "bg-white/5 text-gray-500 border border-white/10", dot: "bg-gray-500", hex: "#6b7280" },
  extracted: { label: "Extracted", badge: "bg-sky-500/10 text-sky-300 border border-sky-500/30", dot: "bg-sky-400", hex: "#38bdf8" },
  pending: { label: "Pending", badge: "bg-yellow-500/10 text-yellow-300 border border-yellow-500/30", dot: "bg-yellow-400", hex: "#facc15" },
  validated: { label: "Validated", badge: "bg-green-500/10 text-green-300 border border-green-500/30", dot: "bg-green-400", hex: "#4ade80" },
  rejected: { label: "Rejected", badge: "bg-red-500/10 text-red-300 border border-red-500/30", dot: "bg-red-400", hex: "#f87171" },
  conflicting: { label: "Conflicting", badge: "bg-rose-500/10 text-rose-300 border border-rose-500/30", dot: "bg-rose-400", hex: "#fb7185" },
  consolidated: { label: "Consolidated", badge: "bg-emerald-500/10 text-emerald-300 border border-emerald-500/30", dot: "bg-emerald-400", hex: "#34d399" },
  revisit_required: { label: "Revisit Required", badge: "bg-orange-500/10 text-orange-300 border border-orange-500/30", dot: "bg-orange-400", hex: "#fb923c" },
  obsolete: { label: "Obsolete", badge: "bg-purple-500/10 text-purple-300 border border-purple-500/30", dot: "bg-purple-400", hex: "#a78bfa" },
};

export const TRIGGER_VISUALS: Record<string, VisualSemantic> = {
  demand: { label: "Demand", badge: "bg-blue-500/10 text-blue-300 border border-blue-500/30", dot: "bg-blue-400", hex: "#60a5fa" },
  curiosity: { label: "Curiosity", badge: "bg-violet-500/10 text-violet-300 border border-violet-500/30", dot: "bg-violet-400", hex: "#a78bfa" },
  error: { label: "Error", badge: "bg-rose-500/10 text-rose-300 border border-rose-500/30", dot: "bg-rose-400", hex: "#fb7185" },
  concept: { label: "Concept", badge: "bg-cyan-500/10 text-cyan-300 border border-cyan-500/30", dot: "bg-cyan-400", hex: "#22d3ee" },
  scheduled: { label: "Scheduled", badge: "bg-amber-500/10 text-amber-300 border border-amber-500/30", dot: "bg-amber-400", hex: "#fbbf24" },
  manual: { label: "Manual", badge: "bg-white/10 text-gray-300 border border-white/15", dot: "bg-gray-300", hex: "#d1d5db" },
};

export function lifecycleVisual(state?: string): VisualSemantic {
  return LIFECYCLE_VISUALS[state || ""] || { label: state || "unknown", badge: "bg-white/5 text-gray-500 border border-white/10", dot: "bg-gray-500", hex: "#6b7280" };
}

export function segmentVisual(state?: string): VisualSemantic {
  return SEGMENT_STATE_VISUALS[state || ""] || { label: state || "unknown", badge: "bg-white/5 text-gray-500 border border-white/10", dot: "bg-gray-500", hex: "#6b7280" };
}

export function triggerVisual(trigger?: string): VisualSemantic {
  return TRIGGER_VISUALS[trigger || ""] || { label: trigger || "unknown", badge: "bg-white/10 text-gray-300 border border-white/15", dot: "bg-gray-300", hex: "#d1d5db" };
}

// ── Assimilation timeline (T0 → T9) builder ───────────────────────────────
// Pure derivation of ten real buckets from ledger provenance_refs and
// per-segment processing timestamps. No fabricated coverage ramps: coverage
// is the cumulative fraction of segments actually processed up to each
// bucket's last real event timestamp.

export interface TimelineBucket {
  t: string;
  coverage: number;
  events: number;
}

export function buildAssimilationTimeline(
  sourceId: string,
  ledger: { timestamp: number; provenance_refs?: unknown }[],
  segments: { first_processed_at?: number }[],
): TimelineBucket[] {
  const events: { ts: number }[] = [];
  for (const t of ledger) {
    const refs = Array.isArray(t.provenance_refs) ? (t.provenance_refs as { source_id?: string }[]) : [];
    if (refs.some((r) => r?.source_id === sourceId)) {
      events.push({ ts: t.timestamp * 1000 });
    }
  }
  for (const s of segments) {
    if (s.first_processed_at && s.first_processed_at > 0) {
      events.push({ ts: s.first_processed_at * 1000 });
    }
  }
  if (events.length === 0) return [];
  const sorted = events.sort((a, b) => a.ts - b.ts);
  const min = sorted[0].ts;
  const max = sorted[sorted.length - 1].ts;
  const span = Math.max(1, max - min);
  const buckets: (TimelineBucket & { ts: number })[] = Array.from({ length: 10 }, () => ({ t: "", coverage: 0, events: 0, ts: 0 }));
  for (const ev of sorted) {
    const idx = Math.min(9, Math.floor(((ev.ts - min) / span) * 10));
    buckets[idx].events += 1;
    buckets[idx].ts = Math.max(buckets[idx].ts, ev.ts);
  }
  for (let i = 0; i < 10; i++) {
    const cutoff = buckets[i].ts || min;
    const covered = segments.filter(
      (s) => s.first_processed_at && s.first_processed_at <= cutoff / 1000,
    ).length;
    buckets[i].coverage = Math.round((covered / Math.max(1, segments.length)) * 100);
    buckets[i].t = `T${i}`;
  }
  return buckets.map(({ t, coverage, events }) => ({ t, coverage, events }));
}