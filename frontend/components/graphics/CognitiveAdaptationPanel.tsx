import { useEffect } from "react";
import {
  useCognitiveGraphStore,
  type AdaptationConceptView,
  type LearningEntry,
  type WhyAdaptationData,
} from "../../stores/cognitiveGraphStore";

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(4);
}

export default function CognitiveAdaptationPanel() {
  const overview = useCognitiveGraphStore((s) => s.learningOverview);
  const overviewLoading = useCognitiveGraphStore((s) => s.learningOverviewLoading);
  const ticker = useCognitiveGraphStore((s) => s.learningTicker);
  const why = useCognitiveGraphStore((s) => s.whyAdaptation);
  const whyLoading = useCognitiveGraphStore((s) => s.whyAdaptationLoading);
  const fetchOverview = useCognitiveGraphStore((s) => s.fetchAdaptationOverview);
  const fetchWhy = useCognitiveGraphStore((s) => s.fetchWhyAdaptation);
  const clearWhy = useCognitiveGraphStore((s) => s.clearWhyAdaptation);

  useEffect(() => {
    fetchOverview();
  }, [fetchOverview]);

  const learned = (overview?.concepts || []).filter((c) => c.last_learning !== null);
  const noLearning = (overview?.concepts || []).filter(
    (c) => c.last_learning === null && c.reuse_count > 0,
  );

  const renderRow = (c: AdaptationConceptView) => (
    <button
      key={c.concept}
      onClick={() => fetchWhy(c.concept)}
      className="w-full text-left rounded-md border border-white/10 bg-white/[0.02] px-2.5 py-2 space-y-1 hover:border-emerald-500/40"
    >
      <div className="flex items-center justify-between">
        <span className="text-2xs text-emerald-300 truncate">{c.concept}</span>
        <span
          className={`text-2xs px-1.5 py-0.5 rounded ${
            c.last_learning !== null
              ? "bg-emerald-500/20 text-emerald-300"
              : "bg-gray-600/30 text-gray-400"
          }`}
        >
          {c.last_learning !== null ? "LEARNED" : "NO-LEARNING"}
        </span>
      </div>
      <div className="text-2xs text-gray-500 grid grid-cols-2 gap-1">
        <span>confidence {fmt(c.confidence)}</span>
        <span>utility {fmt(c.utility)}</span>
        <span>retrieval {fmt(c.retrieval_priority)}</span>
        <span>reuses {c.reuse_count}</span>
      </div>
      {c.last_learning !== null && (
        <div className="text-2xs text-amber-300">learning_delta {fmt(c.last_learning)}</div>
      )}
    </button>
  );

  return (
    <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-emerald-300">
          Cognitive Adaptation · Long-Term Learning
        </div>
        <button
          onClick={() => {
            clearWhy();
            fetchOverview();
          }}
          className="text-gray-500 hover:text-white text-xs"
        >
          ↻
        </button>
      </div>

      {/* REUSE ≠ LEARNING overview (real evidence only) */}
      {overviewLoading ? (
        <div className="text-2xs text-gray-500">aggregating real evidence…</div>
      ) : overview ? (
        <div className="grid grid-cols-2 gap-2 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">adapted</div>
            <div className="text-emerald-300 text-lg">{overview.adapted_concepts}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">learned</div>
            <div className="text-amber-300 text-lg">{overview.learned_concepts}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">negative</div>
            <div className="text-rose-300 text-lg">{overview.negative_learning_concepts}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">deltas</div>
            <div className="text-sky-300 text-lg">{overview.learning_deltas}</div>
          </div>
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no reuse evidence yet — AEON DID NOT LEARN.</div>
      )}

      {/* real learning delta ticker */}
      {ticker.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">LearningDelta ledger</div>
          {ticker.slice(0, 4).map((e: LearningEntry) => (
            <div
              key={e.event_id}
              className={`text-2xs px-2 py-1.5 rounded-md border ${
                e.learned
                  ? "border-emerald-500/30 bg-emerald-500/5"
                  : "border-gray-700/40 bg-gray-800/20"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-emerald-300 truncate">{e.concept_label}</span>
                <span className="text-gray-500">{e.status}</span>
              </div>
              <div className="text-gray-400 mt-0.5">
                {e.learned ? (
                  <>
                    Δ = <span className="text-amber-300">{fmt(e.learning_delta)}</span> · conf{" "}
                    {fmt(e.confidence_before)} → {fmt(e.confidence_after)} · utility{" "}
                    {fmt(e.utility_before)} → {fmt(e.utility_after)}
                  </>
                ) : (
                  <span className="text-gray-500">
                    AEON DID NOT LEARN — knowledge reusata ma senza evidenza misurata
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* learned concepts */}
      {learned.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            Concepts learned (real evidence)
          </div>
          {learned.map(renderRow)}
        </div>
      )}

      {/* concepts reused but NOT learned (honest) */}
      {noLearning.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            Reused but NOT learned
          </div>
          {noLearning.map(renderRow)}
        </div>
      )}

      {/* WHY DID AEON CHANGE? */}
      {why && (
        <div className="pt-1 border-t border-white/10 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-gray-500">
              Why did AEON change? · {why.concept}
            </div>
            <button onClick={clearWhy} className="text-gray-500 hover:text-white text-xs">
              ✕
            </button>
          </div>
          <div
            className={`text-2xs rounded-md border px-2.5 py-2 ${
              why.learned
                ? "border-emerald-500/30 bg-emerald-500/5 text-emerald-200"
                : "border-amber-500/30 bg-amber-500/5 text-amber-200"
            }`}
          >
            {why.statement}
          </div>
          {why.learned && (
            <div className="grid grid-cols-2 gap-2 text-2xs text-gray-400">
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">confidence</div>
                <div>
                  {fmt(why.previous_confidence)} <span className="text-gray-600">→</span>{" "}
                  <span className="text-emerald-300">{fmt(why.new_confidence)}</span>
                </div>
              </div>
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">utility</div>
                <div>
                  {fmt(why.previous_utility)} <span className="text-gray-600">→</span>{" "}
                  <span className="text-emerald-300">{fmt(why.new_utility)}</span>
                </div>
              </div>
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">learning_delta</div>
                <div className="text-amber-300">{fmt(why.learning_delta)}</div>
              </div>
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">uses</div>
                <div>
                  {why.successful_uses}✓ · {why.failed_uses}✗ · {why.contradictions}⚠
                </div>
              </div>
            </div>
          )}
          {why.affected_concepts && why.affected_concepts.length > 0 && (
            <div className="text-2xs text-gray-500">
              affected: {why.affected_concepts.slice(0, 5).join(", ")}
              {why.affected_neural_structures?.length
                ? ` · neural: ${why.affected_neural_structures.slice(0, 3).join(", ")}`
                : ""}
            </div>
          )}
        </div>
      )}

      <div className="pt-1 border-t border-white/10">
        {whyLoading ? (
          <div className="text-2xs text-gray-500">resolving real ledger…</div>
        ) : (
          <button
            onClick={fetchOverview}
            className="w-full px-2.5 py-1.5 rounded-md text-2xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 hover:bg-emerald-500/20"
          >
            SYNC REAL LEDGER
          </button>
        )}
      </div>
    </div>
  );
}

export type { WhyAdaptationData };