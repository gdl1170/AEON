import { openLiveStream } from "../lib/liveStream";
import { useEffect, useMemo, useState } from "react";
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { useSourceEvolutionStore } from "../stores/sourceEvolutionStore";
import type { LedgerTransition, LiveEvent, SourceSegment, SourceSummary } from "../stores/sourceEvolutionStore";
import { buildAssimilationTimeline, lifecycleVisual, segmentVisual, triggerVisual } from "../lib/sourceEvolutionVisuals";
import { authedFetch } from "../lib/api";
import { visibleInterval } from "../lib/polling";

const API = `${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1`;

const LIFECYCLE_ORDER = [
  "received", "ingested", "segmented", "partially_processed", "processed",
  "knowledge_extracted", "validated", "pending", "conflicting", "rejected",
  "low_relevance", "obsolete", "reprocess_required", "reprocessing",
  "consolidated", "archived",
];

function fmtPct(v: number | undefined): string {
  return `${Math.round((v ?? 0) * 100)}%`;
}

function MiniBar({ value }: { value: number }) {
  return (
    <div className="h-1.5 w-full rounded-full bg-white/10 overflow-hidden">
      <div
        className="h-full rounded-full bg-primary/70 transition-all"
        style={{ width: `${Math.min(100, Math.max(0, (value ?? 0) * 100))}%` }}
      />
    </div>
  );
}

// ── Source Timeline (T0..T10) ────────────────────────────────────────────
// Reconstructs the assimilation path of a single source from the real ledger
// provenance_refs + per-segment processing timestamps. Coverage is the
// cumulative share of processed segments (no fake ramps).
interface TimelinePoint {
  t: string;
  coverage: number;
  events: number;
}

function SourceTimeline({ source, ledger, segments }: {
  source: SourceSummary;
  ledger: LedgerTransition[];
  segments: SourceSegment[];
}) {
  const data = useMemo<TimelinePoint[]>(() => buildAssimilationTimeline(source.source_id, ledger, segments), [ledger, segments, source.source_id]);

  if (data.length === 0) {
    return <p className="text-2xs text-gray-500">Timeline non disponibile (nessun evento registrato).</p>;
  }
  return (
    <div>
      <ResponsiveContainer width="100%" height={140}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
          <XAxis dataKey="t" tick={{ fill: "#9ca3af", fontSize: 9 }} />
          <YAxis hide domain={[0, 100]} />
          <Tooltip
            contentStyle={{ background: "#111", border: "1px solid rgba(255,255,255,0.1)" }}
            formatter={(v: number | string, name: string) =>
              name === "coverage" ? `${v}%` : v
            }
          />
          <Line type="monotone" dataKey="coverage" stroke="#a78bfa" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
      <p className="text-2xs text-gray-600 mt-1">
        Percorso T0→T9 ricostruito da ledger (provenance_refs) + timestamp segmenti reali.
      </p>
    </div>
  );
}

// ── Per-source assimilation graph ────────────────────────────────────────
function SourceGraph({ segments }: { segments: SourceSegment[] }) {
  const nodes = useMemo(() => {
    return segments.map((s, i) => ({
      x: (i % 8) * 13 + 8,
      y: Math.floor(i / 8) * 34 + 16,
      state: s.state,
      id: s.segment_id,
    }));
  }, [segments]);
  if (nodes.length === 0) return <p className="text-2xs text-gray-500">Nessun segmento.</p>;
  return (
    <div>
      <svg viewBox="0 0 100 70" className="w-full">
        {nodes.map((n, i) => {
          const next = nodes[i + 1];
          return (
            <g key={n.id}>
              {next && (
                <line
                  x1={n.x} y1={n.y + 5} x2={next.x} y2={next.y - 5}
                  stroke="rgba(255,255,255,0.15)" strokeWidth={0.6}
                />
              )}
              <circle
                cx={n.x} cy={n.y} r={3.4}
                fill={segmentVisual(n.state).hex}
                stroke="rgba(255,255,255,0.2)" strokeWidth={0.5}
              />
            </g>
          );
        })}
      </svg>
      <div className="flex flex-wrap gap-2 mt-1">
        {["unseen", "extracted", "pending", "validated", "consolidated", "rejected", "conflicting"].map((s) => (
          <span key={s} className="flex items-center gap-1 text-2xs text-gray-500">
            <span className="h-2 w-2 rounded-full" style={{ background: segmentVisual(s).hex }} />
            {s}
          </span>
        ))}
      </div>
    </div>
  );
}

export default function SourceEvolutionDashboard() {
  const {
    overview, sources, segments, ledger, liveEvents, selectedSource,
    selectedSegment, loading, fetchOverview, fetchSources, fetchSegments,
    fetchLedger, reprocessSegment, reprocessSource, evaluateTriggers,
    archiveSource, restoreSource, refreshAll,
  } = useSourceEvolutionStore();

  const [evalBusy, setEvalBusy] = useState(false);

  useEffect(() => {
    refreshAll();
    const interval = visibleInterval(() => refreshAll(), 5000);
    return () => clearInterval(interval);
  }, [refreshAll]);

  // live events; the five-second refresh above also reloads the ledger
  useEffect(() => openLiveStream(`${API}/source-evolution/stream`, (ev) => {
    try {
      const data = JSON.parse(ev.data) as LiveEvent;
      useSourceEvolutionStore.setState((s) => ({ liveEvents: [data, ...s.liveEvents].slice(0, 40) }));
    } catch {
      /* malformed frame */
    }
  }), []);

  const report = overview?.coverage_report;
  const metrics = overview?.metrics;

  const lifecycleData = useMemo(() => {
    const dist = metrics?.lifecycle_distribution || {};
    return LIFECYCLE_ORDER.filter((k) => (dist[k] || 0) > 0).map((k) => ({
      name: lifecycleVisual(k).label,
      key: k,
      count: dist[k] || 0,
    }));
  }, [metrics]);

  const selected = sources.find((s) => s.source_id === selectedSource) || null;
  const selectedSegs = (selectedSource ? segments[selectedSource] : []) || [];

  const handleTriggerEvaluate = async () => {
    setEvalBusy(true);
    await evaluateTriggers({ demand: 0.8, budget_units: 8 });
    setEvalBusy(false);
  };

  return (
    <div className="p-4 sm:p-6 space-y-6 overflow-y-auto h-full">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold tracking-tight text-white">Source Evolution Map</h2>
        <span className="text-2xs text-gray-500">
          {loading ? "aggiornamento..." : "live"}
        </span>
      </div>

      {/* ── overview metrics (real backend data) ── */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
        {[
          { label: "Source Coverage", value: fmtPct(report?.coverage_ratio), raw: report?.coverage_ratio ?? 0 },
          { label: "Knowledge Yield", value: `${Math.round(report?.knowledge_yield ?? 0)}/100`, raw: (report?.knowledge_yield ?? 0) / 100 },
          { label: "Recovery Rate", value: fmtPct(report?.recovery_rate), raw: report?.recovery_rate ?? 0 },
          { label: "Reprocessing Rate", value: fmtPct(report?.reprocessing_rate), raw: report?.reprocessing_rate ?? 0 },
          { label: "Unprocessed Backlog", value: `${report?.unprocessed_backlog ?? 0}`, raw: 0 },
          { label: "Sources", value: `${metrics?.sources_count ?? 0}`, raw: 0 },
        ].map((m) => (
          <div key={m.label} className="glass p-3 rounded-xl text-center">
            <div className="text-xl font-bold text-primary">{m.value}</div>
            <div className="text-2xs text-gray-500 mt-1">{m.label}</div>
            {m.raw > 0 && <div className="mt-2"><MiniBar value={m.raw} /></div>}
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* ── lifecycle distribution ── */}
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Lifecycle Distribution</h3>
          {lifecycleData.length === 0 ? (
            <p className="text-xs text-gray-500">Nessuna fonte registrata.</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={lifecycleData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                <XAxis dataKey="name" tick={{ fill: "#9ca3af", fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fill: "#9ca3af", fontSize: 10 }} />
                <Tooltip contentStyle={{ background: "#111", border: "1px solid rgba(255,255,255,0.1)" }} />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {lifecycleData.map((d) => (
                    <Cell key={d.key} fill={lifecycleVisual(d.key).dot} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* ── CEI contribution ── */}
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">CEI Contribution (source quality)</h3>
          {overview?.cei_contribution ? (
            <div className="space-y-3">
              {Object.entries(overview.cei_contribution).map(([k, v]) => (
                <div key={k}>
                  <div className="flex justify-between text-xs text-gray-400 mb-1">
                    <span>{k}</span>
                    <span>{fmtPct(v)}</span>
                  </div>
                  <MiniBar value={v} />
                </div>
              ))}
              <p className="text-2xs text-gray-600 mt-2">
                Opzionale per il componente K del CEI; non modifica compute_cei.
              </p>
            </div>
          ) : (
            <p className="text-xs text-gray-500">Non disponibile.</p>
          )}
        </div>
      </div>

      {/* ── source evolution pipeline (real sources → real lifecycle) ── */}
      <div className="glass p-4 rounded-xl">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-white">Pipeline sorgenti</h3>
          <button
            onClick={handleTriggerEvaluate}
            disabled={evalBusy}
            className="px-3 py-1.5 rounded-lg text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 disabled:opacity-40 transition-colors"
          >
            {evalBusy ? "evaluation..." : "Evaluate triggers (demand)"}
          </button>
        </div>
        {sources.length === 0 ? (
          <p className="text-xs text-gray-500">
            Nessuna fonte. Registra un documento da "Files" per vedere l'evoluzione.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {sources.map((s) => {
              const v = lifecycleVisual(s.lifecycle);
              return (
                <div
                  key={s.source_id}
                  className={`rounded-xl border p-3 transition-colors cursor-pointer ${
                    selectedSource === s.source_id
                      ? "border-primary/50 bg-primary/5"
                      : "border-white/10 bg-white/5 hover:border-white/20"
                  }`}
                  onClick={() => {
                    useSourceEvolutionStore.setState({ selectedSource: s.source_id, selectedSegment: null });
                    fetchSegments(s.source_id);
                  }}
                >
                  <div className="flex items-center gap-2 mb-2">
                    <span className={`h-2 w-2 rounded-full ${v.dot}`} />
                    <span className="text-xs font-semibold text-white truncate flex-1">
                      {s.origin || s.source_id}
                    </span>
                    <span className={`text-2xs px-2 py-0.5 rounded-full ${v.badge}`}>{v.label}</span>
                  </div>
                  <div className="flex justify-between text-2xs text-gray-500 mb-1">
                    <span>elaborati {s.processed_units}/{s.total_units}</span>
                    <span>knowledge {fmtPct(s.knowledge_coverage)}</span>
                  </div>
                  <MiniBar value={s.processing_coverage} />
                  <div className="flex gap-2 mt-2">
                    <button
                      onClick={(e) => { e.stopPropagation(); reprocessSource(s.source_id); }}
                      className="px-2 py-0.5 rounded text-2xs bg-white/10 hover:bg-white/15 text-gray-300 transition-colors"
                    >
                      reprocess
                    </button>
                    {s.lifecycle === "archived" ? (
                      <button
                        onClick={(e) => { e.stopPropagation(); restoreSource(s.source_id); }}
                        className="px-2 py-0.5 rounded text-2xs bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 transition-colors"
                      >
                        restore
                      </button>
                    ) : (
                      <button
                        onClick={(e) => { e.stopPropagation(); archiveSource(s.source_id); }}
                        className="px-2 py-0.5 rounded text-2xs bg-white/5 hover:bg-white/10 text-gray-500 transition-colors"
                      >
                        archive
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* ── segment detail ── */}
      {selected && (
        <div className="glass p-4 rounded-xl">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">
              Segmenti — {selected.origin} <span className="text-gray-500 font-normal">{selected.source_id}</span>
            </h3>
            <span className="text-2xs text-gray-500">
              lifecycle: {lifecycleVisual(selected.lifecycle).label} · reprocess n.{selected.reprocess_count}
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
            <div>
              <h4 className="text-2xs uppercase tracking-wider text-gray-500 mb-1">
                Timeline assimilazione (T0 → T9)
              </h4>
              <SourceTimeline source={selected} ledger={ledger} segments={selectedSegs} />
            </div>
            <div>
              <h4 className="text-2xs uppercase tracking-wider text-gray-500 mb-1">
                Grafo di sorgente (segmenti reali)
              </h4>
              <SourceGraph segments={selectedSegs} />
            </div>
          </div>

          {selectedSegs.length === 0 ? (
            <p className="text-xs text-gray-500">Nessun segmento.</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-72 overflow-y-auto">
              {selectedSegs.map((seg: SourceSegment) => {
                const sv = segmentVisual(seg.state);
                const isSel = selectedSegment === seg.segment_id;
                return (
                  <div
                    key={seg.segment_id}
                    className={`rounded-lg border p-2 cursor-pointer ${
                      isSel ? "border-primary/50 bg-primary/5" : "border-white/10 bg-white/5"
                    }`}
                    onClick={() => useSourceEvolutionStore.setState({ selectedSegment: seg.segment_id })}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`h-1.5 w-1.5 rounded-full ${sv.dot}`} />
                      <span className="text-2xs text-white font-medium">{seg.segment_id}</span>
                      <span className={`text-2xs px-1.5 py-0.5 rounded-full ${sv.badge}`}>{sv.label}</span>
                      <span className="ml-auto text-2xs text-gray-500">
                        rel {Math.round(seg.relevance * 100)}% · conf {Math.round(seg.confidence * 100)}%
                      </span>
                    </div>
                    <p className="text-2xs text-gray-400 line-clamp-2">{seg.text}</p>
                    <div className="flex items-center justify-between mt-1">
                      <span className="text-2xs text-gray-600">hash {seg.content_hash?.slice(0, 8)}</span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          reprocessSegment(selected.source_id, seg.segment_id);
                        }}
                        disabled={!seg.processed}
                        className="px-2 py-0.5 rounded text-2xs bg-white/10 hover:bg-white/15 text-gray-300 disabled:opacity-30 transition-colors"
                      >
                        reprocess
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ── evolution history + live events ── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Evoluzione (ledger)</h3>
          {ledger.length === 0 ? (
            <p className="text-xs text-gray-500">Nessuna transizione registrata.</p>
          ) : (
            <div className="space-y-1 max-h-64 overflow-y-auto">
              {ledger.map((t) => {
                const v = lifecycleVisual(t.resulting_version);
                return (
                  <div key={t.transition_id} className="flex items-center gap-2 text-2xs text-gray-400">
                    <span className={`h-1.5 w-1.5 rounded-full ${v.dot}`} />
                    <span className="text-gray-600">{new Date((t.timestamp as number) * 1000).toLocaleTimeString()}</span>
                    <span className="text-gray-300">{t.event_type}</span>
                    <span className="text-gray-600">→</span>
                    <span className={`px-1.5 py-0.5 rounded-full text-2xs ${v.badge}`}>{v.label}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Live events (SSE)</h3>
          {liveEvents.length === 0 ? (
            <p className="text-xs text-gray-500">In attesa di eventi sorgente...</p>
          ) : (
            <div className="space-y-1 max-h-64 overflow-y-auto">
              {liveEvents.map((ev, i) => {
                const tv = triggerVisual(ev.after_state?.trigger as string | undefined);
                const sid = ev.after_state?.source_id;
                return (
                  <div key={`${ev.id ?? i}-${i}`} className="flex items-center gap-2 text-2xs text-gray-400">
                    <span className={`h-1.5 w-1.5 rounded-full ${tv.dot}`} />
                    <span className="text-gray-600">{new Date(ev.timestamp * 1000).toLocaleTimeString()}</span>
                    <span className="text-gray-300">{ev.event_type}</span>
                    {typeof sid === "string" && sid !== "" && (
                      <span className="text-gray-500">{sid.slice(0, 12)}</span>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}