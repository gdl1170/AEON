import { useEffect, useState } from "react";
import SelfCorrectionPanel from "./SelfCorrectionPanel";
import LongitudinalEvolutionPanel from "./LongitudinalEvolutionPanel";
import {
  useCognitiveGraphStore,
  type EvolutionEntry,
  type EvolutionLevelView,
  type EvolutionMetrics,
} from "../../stores/cognitiveGraphStore";

const LEVEL_LABELS: Record<number, string> = {
  0: "NO_CHANGE",
  1: "EXPERIENCE",
  2: "ADAPTATION",
  3: "LEARNING",
  4: "CONSOLIDATED_LEARNING",
  5: "EVOLUTION",
};

const LEVEL_COLORS: Record<number, string> = {
  0: "text-gray-400 bg-gray-600/30",
  1: "text-sky-300 bg-sky-500/20",
  2: "text-cyan-300 bg-cyan-500/20",
  3: "text-emerald-300 bg-emerald-500/20",
  4: "text-amber-300 bg-amber-500/20",
  5: "text-fuchsia-300 bg-fuchsia-500/20",
};

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(3);
}

function metric(v: number | null): string {
  if (v === null || v === undefined) return "NOT MEASURABLE";
  return v.toFixed(3);
}

/** The three UI states of an evolution claim. ACTIVE requires the evolved
 * behavior to still be observable in the CURRENT runtime (real order change);
 * HISTORY means evolution was reached but is not currently active; NOT
 * VERIFIED means the longitudinal evidence never reached LEVEL 5. */
type EvolutionState = "ACTIVE" | "VERIFIED IN HISTORY" | "NOT VERIFIED";

function evolutionState(lv: EvolutionLevelView): EvolutionState {
  const reached = (lv.historical_level ?? lv.level) >= 5;
  if (!reached) return "NOT VERIFIED";
  return lv.active ? "ACTIVE" : "VERIFIED IN HISTORY";
}

const STATE_STYLE: Record<EvolutionState, string> = {
  ACTIVE: "text-fuchsia-300 bg-fuchsia-500/20 border-fuchsia-500/40",
  "VERIFIED IN HISTORY": "text-amber-300 bg-amber-500/15 border-amber-500/30",
  "NOT VERIFIED": "text-gray-500 bg-white/5 border-white/10",
};

const CHAIN_STEPS = [
  "SOURCE",
  "KNOWLEDGE",
  "EXPERIENCE",
  "REUSE",
  "ADAPTATION",
  "BEHAVIOR",
  "EVIDENCE",
  "CONSOLIDATION",
  "STRUCTURAL CHANGE",
  "EVOLUTION",
  "RESTART",
  "REUSE AFTER RESTART",
];

export default function EvolutionContinuumPanel() {
  const overview = useCognitiveGraphStore((s) => s.evolutionOverview);
  const overviewLoading = useCognitiveGraphStore((s) => s.evolutionOverviewLoading);
  const ticker = useCognitiveGraphStore((s) => s.evolutionTicker);
  const levelView = useCognitiveGraphStore((s) => s.evolutionLevelView);
  const levelViewLoading = useCognitiveGraphStore((s) => s.evolutionLevelViewLoading);
  const whyNot = useCognitiveGraphStore((s) => s.whyNotConsolidated);
  const whyNotLoading = useCognitiveGraphStore((s) => s.whyNotConsolidatedLoading);
  const lineage = useCognitiveGraphStore((s) => s.evolutionLineage);
  const lineageLoading = useCognitiveGraphStore((s) => s.evolutionLineageLoading);
  const fetchOverview = useCognitiveGraphStore((s) => s.fetchEvolutionOverview);
  const fetchLevelView = useCognitiveGraphStore((s) => s.fetchEvolutionLevelView);
  const fetchLineage = useCognitiveGraphStore((s) => s.fetchEvolutionLineage);
  const fetchWhyNot = useCognitiveGraphStore((s) => s.fetchWhyNotConsolidated);
  const [selected, setSelected] = useState<string>("");

  useEffect(() => {
    fetchOverview();
  }, [fetchOverview]);

  const metrics: EvolutionMetrics | null = overview?.metrics || null;
  const concepts = Object.entries(overview?.levels || {})
    .sort(([a], [b]) => Number(a) - Number(b))
    .flatMap(([level, list]) =>
      list.map((c) => ({ concept: c, level: Number(level) })),
    );

  const select = (concept: string) => {
    setSelected(concept);
    fetchLevelView(concept);
    fetchLineage(concept);
    fetchWhyNot(concept);
  };

  return (
    <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-fuchsia-300">
          Evolutionary Continuity · EVIDENCE → LEVEL 0..5
        </div>
        <button
          onClick={() => fetchOverview()}
          className="text-gray-500 hover:text-white text-xs"
        >
          ↻
        </button>
      </div>

      {/* aggregate metrics (honest: None = NOT MEASURABLE) */}
      {overviewLoading ? (
        <div className="text-2xs text-gray-500">collecting evolution evidence…</div>
      ) : metrics ? (
        <div className="grid grid-cols-2 gap-2 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">ER · retention</div>
            <div className={metrics.ER === null ? "text-gray-600" : "text-sky-300"}>
              {metric(metrics.ER)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">LP · persistence</div>
            <div className={metrics.LP === null ? "text-gray-600" : "text-cyan-300"}>
              {metric(metrics.LP)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">BG · generalization</div>
            <div className={metrics.BG === null ? "text-gray-600" : "text-emerald-300"}>
              {metric(metrics.BG)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">IC · identity</div>
            <div className={metrics.IC === null ? "text-gray-600" : "text-amber-300"}>
              {metric(metrics.IC)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2 col-span-2">
            <div className="flex items-center justify-between">
              <span className="text-gray-600 uppercase tracking-wider">
                SC · structural changes
              </span>
              <span className="text-fuchsia-300">{metrics.SC}</span>
            </div>
            <div className="mt-1 flex items-center justify-between text-gray-600">
              <span>
                consolidated {metrics.consolidated} · evolved {metrics.evolved} ·{" "}
                {metrics.concepts} concepts
              </span>
            </div>
          </div>
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no evolution evidence yet.</div>
      )}

      {/* evolution.* ticker (REAL events, deduped by event_id) */}
      {ticker.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            evolution.* · longitudinal events
          </div>
          {ticker
            .slice(0)
            .reverse()
            .slice(0, 5)
            .map((e: EvolutionEntry) => (
              <div
                key={e.event_id}
                className="text-2xs px-2 py-1.5 rounded-md border border-fuchsia-500/30 bg-fuchsia-500/5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-fuchsia-200 truncate">{e.concept}</span>
                  <span
                    className={`px-1.5 py-0.5 rounded text-2xs ${
                      LEVEL_COLORS[e.level] || LEVEL_COLORS[0]
                    }`}
                  >
                    L{e.level} {e.label}
                  </span>
                </div>
                <div className="text-gray-400 mt-0.5 truncate">
                  {e.event_type} · cause {e.cause || "—"}
                </div>
                <div className="text-gray-600 mt-0.5 truncate">
                  uses {e.uses} · S{e.successes}/F{e.failures} · ctx {e.contexts_seen} ·
                  sess {e.sessions_seen}
                </div>
              </div>
            ))}
        </div>
      )}

      {/* LEVEL 0..5 per concept */}
      <div className="space-y-1.5">
        <div className="text-2xs uppercase tracking-wider text-gray-500">
          LEVEL per knowledge (0 → 5)
        </div>
        {concepts.length > 0 ? (
          concepts.map(({ concept, level }) => (
            <button
              key={concept}
              onClick={() => select(concept)}
              className={`w-full text-left rounded-md border px-2.5 py-2 hover:border-fuchsia-500/40 ${
                selected === concept
                  ? "border-fuchsia-500/40 bg-fuchsia-500/5"
                  : "border-white/10 bg-white/[0.02]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-2xs text-fuchsia-100 truncate">{concept}</span>
                <span
                  className={`text-2xs px-1.5 py-0.5 rounded ${
                    LEVEL_COLORS[level] || LEVEL_COLORS[0]
                  }`}
                >
                  LEVEL {level} · {LEVEL_LABELS[level] || "NO_CHANGE"}
                </span>
              </div>
            </button>
          ))
        ) : (
          <div className="text-2xs text-gray-500">no concept tracked yet.</div>
        )}
      </div>

      {/* evidence-backed LEVEL view for the selected concept */}
      {levelViewLoading ? (
        <div className="text-2xs text-gray-500">resolving real evolution evidence…</div>
      ) : levelView ? (
        <div className="pt-1 border-t border-white/10 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-gray-500">
              Evidence · {levelView.concept}
            </div>
            <button
              onClick={() => setSelected("")}
              className="text-gray-500 hover:text-white text-xs"
            >
              ✕
            </button>
          </div>
          <div
            className={`text-2xs rounded-md border px-2.5 py-2 ${STATE_STYLE[evolutionState(levelView)]}`}
          >
            <div className="flex items-center justify-between">
              <span>
                LEVEL {levelView.level} · {levelView.label}
              </span>
              <span className="text-2xs uppercase tracking-wider">
                {evolutionState(levelView)}
              </span>
            </div>
            {levelView.historical_level !== undefined &&
              levelView.historical_level > levelView.level && (
                <div className="text-2xs mt-1 text-amber-200/80">
                  historical max LEVEL {levelView.historical_level} — evolution was
                  reached but is not currently active.
                </div>
              )}
            {levelView.active && (
              <div className="text-2xs mt-1 text-fuchsia-200/80">
                evolved behavior is still observable in the current runtime (reasoning
                order differs from default).
              </div>
            )}
          </div>
          <div className="grid grid-cols-2 gap-1.5 text-2xs">
            <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
              <div className="text-gray-600 uppercase tracking-wider">uses</div>
              <div className="text-gray-200">
                {String((levelView.evidence as Record<string, unknown>)?.uses ?? "—")}
              </div>
            </div>
            <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
              <div className="text-gray-600 uppercase tracking-wider">success rate</div>
              <div className="text-gray-200">
                {fmt(
                  Number((levelView.evidence as Record<string, unknown>)?.success_rate) ||
                    null,
                )}
              </div>
            </div>
            <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
              <div className="text-gray-600 uppercase tracking-wider">measured</div>
              <div
                className={
                  (levelView.evidence as Record<string, unknown>)?.measured
                    ? "text-emerald-300"
                    : "text-gray-600"
                }
              >
                {(levelView.evidence as Record<string, unknown>)?.measured
                  ? "YES (before/after)"
                  : "NOT MEASURABLE"}
              </div>
            </div>
            <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
              <div className="text-gray-600 uppercase tracking-wider">Δ confidence</div>
              <div className="text-gray-200">
                {fmt(
                  Number((levelView.evidence as Record<string, unknown>)?.confidence_delta) ||
                    null,
                )}
              </div>
            </div>
            <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5 col-span-2">
              <div className="text-gray-600 uppercase tracking-wider">
                outcome ledger · S/F/N/I
              </div>
              <div className="text-gray-200">
                {[
                  ["S", "successes"],
                  ["F", "failures"],
                  ["N", "neutral"],
                  ["I", "insufficient"],
                ]
                  .map(
                    ([k, field]) =>
                      `${k}${String((levelView.evidence as Record<string, unknown>)?.[field] ?? 0)}`,
                  )
                  .join(" · ")}
              </div>
            </div>
          </div>
          <div className="text-2xs text-gray-600">
            structural_change {levelView.structural_change ? "●" : "○"} · persisted{" "}
            {levelView.structural_persisted ? "●" : "○"} · identity_ok{" "}
            {levelView.identity_ok ? "●" : "○"} · Δid {fmt(levelView.identity_delta)}
          </div>

          {/* VERIFIED SELF-CORRECTION — backend-backed episode ledger
              (O₀ → L → A → B → O₁ → ΔOutcome) with honest verdicts and
              NOT MEASURABLE states. */}
          <SelfCorrectionPanel concept={levelView.concept} />

          {/* AUTONOMOUS LONGITUDINAL EVOLUTION — real verdict chain */}
          <LongitudinalEvolutionPanel concept={levelView.concept} />

          {/* causal chain timeline — only the steps that REALLY happened */}
          <div className="pt-1 space-y-1">
            <div className="text-2xs uppercase tracking-wider text-gray-500">
              Causal chain · SOURCE → … → EVOLUTION
            </div>
            {lineageLoading ? (
              <div className="text-2xs text-gray-500">resolving causal chain…</div>
            ) : lineage?.chain?.length ? (
              <div className="space-y-0.5">
                {lineage.chain.map((step, i) => {
                  const isEvolution =
                    step.step === "EVOLUTION" || step.step === "REUSE AFTER RESTART";
                  const isRestart = step.step === "RESTART";
                  return (
                    <div
                      key={`${step.step}-${i}`}
                      className="flex items-center gap-2 text-2xs"
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                          isEvolution
                            ? "bg-fuchsia-400"
                            : isRestart
                              ? "bg-amber-400"
                              : "bg-sky-400/60"
                        }`}
                      />
                      <span className="text-gray-500 w-28 shrink-0">{step.step}</span>
                      <span className="text-gray-300 truncate">{step.detail}</span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="text-2xs text-gray-500">
                no causal chain available for this concept.
              </div>
            )}
          </div>
        </div>
      ) : null}

      {/* WHY NOT CONSOLIDATED — numeric gate-by-gate evidence */}
      {whyNotLoading ? (
        <div className="text-2xs text-gray-500">resolving gate evidence…</div>
      ) : whyNot ? (
        <div className="pt-1 border-t border-white/10 space-y-2">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            {whyNot.consolidated ? "CONSOLIDATION REACHED" : "WHY NOT CONSOLIDATED?"}
          </div>
          {!whyNot.consolidated && (
            <div className="space-y-1">
              {(["uses", "success_rate", "contexts_seen", "sessions_seen"] as const).map(
                (k) => {
                  const g = whyNot.gate_evidence?.[k];
                  if (!g) return null;
                  const have = g.have ?? 0;
                  const need = g.need;
                  return (
                    <div
                      key={k}
                      className="flex items-center justify-between text-2xs px-2 py-1 rounded border border-white/10 bg-white/[0.02]"
                    >
                      <span className="text-gray-500 uppercase tracking-wider">{k}</span>
                      <span className={g.ok ? "text-emerald-300" : "text-rose-300"}>
                        {have} {need !== undefined ? `/ ${need}` : ""} {g.ok ? "✓" : "✗"}
                      </span>
                    </div>
                  );
                },
              )}
            </div>
          )}
          <div className="text-2xs text-gray-500">{whyNot.reason}</div>
        </div>
      ) : null}

      <div className="pt-1 border-t border-white/10">
        <button
          onClick={() => {
            fetchOverview();
            if (selected) select(selected);
          }}
          className="w-full px-2.5 py-1.5 rounded-md text-2xs text-fuchsia-300 bg-fuchsia-500/10 border border-fuchsia-500/30 hover:bg-fuchsia-500/20"
        >
          SYNC EVOLUTION LEDGER
        </button>
      </div>
    </div>
  );
}

export type { EvolutionEntry, EvolutionMetrics };