import {
  useCognitiveGraphStore,
  type LongitudinalData,
  type TimelineEvent,
  type SourceSummaryLite,
} from "../../stores/cognitiveGraphStore";

function fmtTime(t?: number): string {
  if (!t) return "—";
  return new Date(t * 1000).toLocaleString();
}

/** Runtime-safe numeric formatter: the backend may omit fields that the TS
 * interface declares as `number` — render "—" instead of "NaN"/throwing. */
function fmtNum(v: number | undefined | null, digits?: number): string | number {
  if (typeof v !== "number" || !Number.isFinite(v)) return "—";
  return digits === undefined ? v : v.toFixed(digits);
}

function pct(v: number | undefined | null): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "—";
  return `${Math.round(v * 100)}%`;
}

function MetricCard({ label, value, accent }: { label: string; value: string | number; accent?: string }) {
  return (
    <div className="rounded-lg border border-white/10 bg-white/5 px-3 py-2">
      <div className="text-2xs uppercase tracking-wider text-gray-500">{label}</div>
      <div className={`text-sm font-semibold ${accent || "text-gray-100"}`}>{value}</div>
    </div>
  );
}

function GrowthRow({
  label,
  before,
  after,
  delta,
}: {
  label: string;
  before: number | null;
  after: number | null;
  delta: number | null;
}) {
  const growth = delta != null && delta > 0;
  return (
    <div className="flex items-center justify-between text-2xs py-1 border-b border-white/5">
      <span className="text-gray-400 w-24">{label}</span>
      <span className="text-gray-500">{before == null ? "—" : before}</span>
      <span className="text-gray-300">→</span>
      <span className="text-gray-100">{after == null ? "—" : after}</span>
      <span
        className={`font-mono w-12 text-right ${growth ? "text-emerald-300" : delta != null && delta < 0 ? "text-amber-300" : "text-gray-500"}`}
      >
        {delta == null ? "—" : delta > 0 ? `+${delta}` : delta}
      </span>
    </div>
  );
}

function TimelineItem({ ev, last }: { ev: TimelineEvent; last: boolean }) {
  const deltas: string[] = [];
  if (typeof ev.delta === "number" && ev.delta !== 0) deltas.push(`Δ${ev.delta}`);
  if (typeof ev.new_concepts === "number" && ev.new_concepts !== 0) deltas.push(`+${ev.new_concepts} concepts`);
  if (typeof ev.new_knowledge === "number" && ev.new_knowledge !== 0) deltas.push(`+${ev.new_knowledge} kg`);
  if (typeof ev.units === "number") deltas.push(`${ev.units} units`);
  if (typeof ev.validated === "number" && ev.validated !== 0) deltas.push(`${ev.validated} validated`);
  if (typeof ev.consolidated === "number" && ev.consolidated !== 0) deltas.push(`${ev.consolidated} consolidated`);
  if (typeof ev.unresolved_units === "number" && ev.unresolved_units !== 0)
    deltas.push(`${ev.unresolved_units} unresolved`);
  return (
    <div className="relative pl-4 pb-3">
      {!last && <div className="absolute left-1.5 top-2 bottom-0 w-px bg-white/10" />}
      <div className="absolute left-0 top-1.5 w-3 h-3 rounded-full border-2 border-white/20 bg-black" />
      <div className="flex items-center gap-2">
        <span className="text-2xs font-mono text-gray-500">{ev.stage}</span>
        <span className="text-2xs uppercase tracking-wider text-gray-400">{ev.label}</span>
      </div>
      <div className="text-2xs font-mono text-primary/80 truncate">
        {ev.event} · {fmtTime(ev.timestamp)}
      </div>
      {deltas.length > 0 && <div className="text-2xs text-gray-400">{deltas.join(" · ")}</div>}
    </div>
  );
}

export default function SourceEvolutionPanel() {
  const sources = useCognitiveGraphStore((s) => s.sources);
  const selectedSourceId = useCognitiveGraphStore((s) => s.selectedSourceId);
  const longitudinal = useCognitiveGraphStore((s) => s.longitudinal);
  const longitudinalLoading = useCognitiveGraphStore((s) => s.longitudinalLoading);
  const setSelectedSource = useCognitiveGraphStore((s) => s.setSelectedSource);

  const snap = longitudinal?.snapshot;
  const metrics = longitudinal?.metrics;
  const timeline = longitudinal?.timeline.events || [];

  // "Before" is a reconstruction (current value − measured growth). When the
  // subtraction would go negative the reconstruction is not trustworthy, so we
  // show "—" instead of a fabricated (clamped) number.
  const before = (after?: number, delta?: number): number | null => {
    if (typeof after !== "number" || typeof delta !== "number") return null;
    const v = after - delta;
    return v >= 0 ? Math.round(v) : null;
  };
  const growthBefore: Record<string, number | null> = {
    concepts: before(snap?.concepts, metrics?.ConceptGrowth),
    relations: before(snap?.relations, metrics?.RelationGrowth),
    inferences: before(snap?.inferences, metrics?.InferenceGrowth),
    consolidated: before(snap?.consolidated, metrics?.ConsolidationGrowth),
  };

  return (
    <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-gray-500">Source Evolution</div>
      </div>

      <select
        value={selectedSourceId || ""}
        onChange={(e) => setSelectedSource(e.target.value || null)}
        className="w-full rounded-lg bg-white/5 border border-white/10 text-2xs text-gray-200 px-2 py-1.5 outline-none"
      >
        <option value="">— select source —</option>
        {sources.map((s) => (
          <option key={s.source_id} value={s.source_id}>
            {s.origin} ({s.source_id.slice(0, 12)}…)
          </option>
        ))}
      </select>

      {!selectedSourceId && (
        <div className="text-2xs text-gray-500">
          Select a persistent source to inspect its longitudinal evolution: acquisition → partial
          consolidation → gap → reprocessing → reflection.
        </div>
      )}

      {longitudinalLoading && <div className="text-2xs text-gray-500">loading real state…</div>}

      {!longitudinalLoading && snap && selectedSourceId && (
        <>
          <div className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 space-y-0.5">
            <div className="text-2xs uppercase tracking-wider text-gray-500">source</div>
            <div className="text-2xs font-mono text-gray-200 truncate">{snap.source_id}</div>
            <div className="text-2xs text-gray-400 truncate">{snap.origin} · {snap.lifecycle}</div>
            <div className="text-2xs text-gray-500 font-mono">hash {snap.content_hash ? `${String(snap.content_hash).slice(0, 12)}…` : "—"}</div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <MetricCard label="Source coverage" value={pct(snap.processing_coverage)} />
            <MetricCard label="Knowledge conf" value={fmtNum(snap.confidence, 2)} accent="text-emerald-300" />
            <MetricCard label="Consolidated" value={snap.consolidated} accent="text-violet-300" />
            <MetricCard label="Unprocessed" value={snap.unprocessed} accent={snap.unprocessed > 0 ? "text-amber-300" : "text-gray-100"} />
            <MetricCard label="Reprocessable" value={snap.unresolved_units} accent={snap.unresolved_units > 0 ? "text-amber-300" : "text-gray-100"} />
            <MetricCard label="Utilization" value={fmtNum(snap.utilization, 2)} accent="text-sky-300" />
          </div>

          {metrics && (
            <>
              <div className="text-2xs uppercase tracking-wider text-gray-500 pt-1">Knowledge growth</div>
              <div className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5">
                <GrowthRow label="Concepts" before={growthBefore.concepts} after={snap.concepts} delta={metrics.ConceptGrowth} />
                <GrowthRow label="Relations" before={growthBefore.relations} after={snap.relations} delta={metrics.RelationGrowth} />
                <GrowthRow label="Inferences" before={growthBefore.inferences} after={snap.inferences} delta={metrics.InferenceGrowth} />
                <GrowthRow label="Consolidated" before={growthBefore.consolidated} after={snap.consolidated} delta={metrics.ConsolidationGrowth} />
                <GrowthRow
                  label="Coverage"
                  before={
                    typeof metrics.CoverageGrowth === "number" &&
                    typeof snap.processing_coverage === "number" &&
                    metrics.CoverageGrowth <= snap.processing_coverage
                      ? Math.round((snap.processing_coverage - metrics.CoverageGrowth) * 100)
                      : null
                  }
                  after={typeof snap.processing_coverage === "number" ? Math.round(snap.processing_coverage * 100) : null}
                  delta={typeof metrics.CoverageGrowth === "number" ? Math.round(metrics.CoverageGrowth * 100) : null}
                />
              </div>
              <div className="flex items-center justify-between text-2xs text-gray-500">
                <span>reprocessing cycles</span>
                <span className="font-mono text-gray-200">{metrics.reprocessing_count}</span>
              </div>
            </>
          )}

          <div className="text-2xs uppercase tracking-wider text-gray-500 pt-1">Timeline</div>
          <div className="rounded-lg border border-white/10 bg-white/5 p-2">
            {timeline.length === 0 && <div className="text-2xs text-gray-500">no real events yet</div>}
            {timeline.map((ev, i) => (
              <TimelineItem key={`${ev.stage}-${i}`} ev={ev} last={i === timeline.length - 1} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}