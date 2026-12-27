import { useEffect } from "react";
import {
  useCognitiveGraphStore,
  type SelfCorrectionConceptEvidence,
  type SelfCorrectionEpisode,
  type SelfCorrectionGateKey,
  type SelfCorrectionState,
  type SelfCorrectionWhyVerified,
} from "../../stores/cognitiveGraphStore";

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "NOT MEASURABLE";
  return v.toFixed(4);
}

/** Every real verification status the backend can emit. VERIFIED is one of
 * many states — IMPROVEMENT DETECTED / PENDING / NOT VERIFIED are honest,
 * correct results too. */
const VERDICT_STYLE: Record<string, string> = {
  "SELF-CORRECTION VERIFIED":
    "text-emerald-300 border-emerald-500/40 bg-emerald-500/10",
  "SELF-CORRECTION NOT VERIFIED":
    "text-amber-300 border-amber-500/30 bg-amber-500/10",
  "CORRECTION PENDING":
    "text-sky-300 border-sky-500/30 bg-sky-500/10",
  "CORRECTION IMPROVEMENT DETECTED":
    "text-cyan-300 border-cyan-500/30 bg-cyan-500/10",
  "SELF-CORRECTION CANDIDATE":
    "text-gray-400 border-white/10 bg-white/[0.02]",
  "LEARNING OBSERVED":
    "text-gray-400 border-white/10 bg-white/[0.02]",
  "INSUFFICIENT EVIDENCE":
    "text-gray-500 border-white/10 bg-white/[0.02]",
};

const ATTR_STYLE: Record<string, string> = {
  DIRECT: "text-emerald-300 bg-emerald-500/10 border-emerald-500/30",
  PLAUSIBLE: "text-sky-300 bg-sky-500/10 border-sky-500/30",
  CONTRADICTED: "text-rose-300 bg-rose-500/10 border-rose-500/30",
  INSUFFICIENT_EVIDENCE: "text-gray-500 bg-white/[0.02] border-white/10",
};

const GATE_LABELS: Record<SelfCorrectionGateKey, string> = {
  outcomes: "measured outcomes (≥2)",
  learning_measured: "learning measured",
  behavior_change: "real behavior change",
  improvement_measurable: "improvement measurable",
  negative_outcome: "no post-change decline",
  negative_learning: "no negative learning",
  adaptation: "adaptation present",
  outcome_after_behavior: "outcome after behavior",
  repeated_improvement: "repeated improvement (≥2)",
  latest_outcome_improves: "latest outcome improves",
  repeated_across_sessions: "repeated across sessions (≥2)",
};

/** Backend-backed VERIFIED self-correction panel.
 *
 * Renders the persisted correction-episode ledger for one concept: the
 * honest verdict (VERIFIED / NOT VERIFIED / CORRECTION PENDING / IMPROVEMENT
 * DETECTED), the O₀ → LEARNING → ADAPTATION → BEHAVIOR → O₁ → O₂ chain, the
 * gate-by-gate WHY answer and the real provenance. null = NOT MEASURABLE,
 * never 0; the UI never derives VERIFIED from weaker events. */
export default function SelfCorrectionPanel({ concept }: { concept: string }) {
  const overview = useCognitiveGraphStore((s) => s.selfCorrectionOverview);
  const overviewLoading = useCognitiveGraphStore((s) => s.selfCorrectionOverviewLoading);
  const episodes = useCognitiveGraphStore((s) => s.selfCorrectionEpisodes);
  const episodesLoading = useCognitiveGraphStore((s) => s.selfCorrectionEpisodesLoading);
  const evidence = useCognitiveGraphStore((s) => s.selfCorrectionEvidenceByConcept);
  const evidenceLoading = useCognitiveGraphStore(
    (s) => s.selfCorrectionEvidenceByConceptLoading,
  );
  const why = useCognitiveGraphStore((s) => s.selfCorrectionWhyVerified);
  const whyLoading = useCognitiveGraphStore((s) => s.selfCorrectionWhyVerifiedLoading);
  const timeline = useCognitiveGraphStore((s) => s.selfCorrectionTimeline);
  const timelineLoading = useCognitiveGraphStore((s) => s.selfCorrectionTimelineLoading);
  const ticker = useCognitiveGraphStore((s) => s.selfCorrectionTicker);

  const fetchEpisodes = useCognitiveGraphStore((s) => s.fetchSelfCorrectionEpisodes);
  const fetchEvidence = useCognitiveGraphStore(
    (s) => s.fetchSelfCorrectionEvidenceByConcept,
  );
  const fetchWhy = useCognitiveGraphStore((s) => s.fetchWhySelfCorrectionVerified);
  const fetchTimeline = useCognitiveGraphStore((s) => s.fetchSelfCorrectionTimeline);

  useEffect(() => {
    if (!concept) return;
    fetchEpisodes(concept);
    fetchEvidence(concept);
    fetchWhy(concept);
    fetchTimeline(concept);
  }, [concept, fetchEpisodes, fetchEvidence, fetchWhy, fetchTimeline]);

  if (!concept) {
    return (
      <div className="pt-1 space-y-2">
        <div className="text-2xs uppercase tracking-wider text-gray-500">
          Self-correction · verified ledger
        </div>
        <div className="text-2xs text-gray-500">
          select a concept to inspect its correction episode.
        </div>
      </div>
    );
  }

  const ev: SelfCorrectionConceptEvidence | null = evidence;
  const st: SelfCorrectionState | null = overview;
  const byConcept: SelfCorrectionEpisode[] = episodes;
  const live: SelfCorrectionEpisode | undefined = ticker.find((e) => e.concept === concept);
  const latest: SelfCorrectionEpisode | null =
    byConcept.length > 0
      ? [...byConcept].sort((a, b) => b.timestamp - a.timestamp)[0]
      : live ?? null;

  const status = why?.status || latest?.status || "INSUFFICIENT EVIDENCE";
  const attribution = why?.attribution || latest?.attribution || "INSUFFICIENT_EVIDENCE";
  const learningDelta =
    ev?.learning_delta ?? latest?.learning_signal ?? null;
  const behaviorChanged = ev?.behavior_changed ?? latest?.behavior_change ?? false;
  const correctionVerified = status === "SELF-CORRECTION VERIFIED";

  const outcomeAfter: number | null = (() => {
    const posts = ev?.post_change_outcomes || [];
    const last = posts[posts.length - 1];
    if (last && typeof last.outcome_after === "number") return Number(last.outcome_after);
    return latest?.outcome_after ?? null;
  })();

  const learningDirection: "POSITIVE" | "NEGATIVE" | "NEUTRAL" | "NOT MEASURABLE" =
    learningDelta === null
      ? "NOT MEASURABLE"
      : learningDelta > 0
        ? "POSITIVE"
        : learningDelta < 0
          ? "NEGATIVE"
          : "NEUTRAL";

  const strategyBefore = ev?.strategy_before?.length
    ? ev.strategy_before
    : latest?.strategy_before?.length
      ? latest.strategy_before
      : null;
  const strategyAfter = ev?.strategy_after?.length
    ? ev.strategy_after
    : latest?.strategy_after?.length
      ? latest.strategy_after
      : null;

  const gates = why?.gates;
  const missing = why?.missing_gates || [];
  const missingList = missing.length
    ? missing
    : (gates
        ? (Object.keys(gates).filter((k) => k !== "ok") as SelfCorrectionGateKey[]).filter(
            (k) => gates[k] && !gates[k]!.ok,
          )
        : []);

  return (
    <div className="pt-1 space-y-2">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-gray-500">
          Self-correction · O₀ → L → A → B → O₁ → O₂ · {concept}
        </div>
        {latest && (
          <div className="text-2xs text-gray-600 truncate">
            corr {latest.correction_episode_id || "—"}
          </div>
        )}
      </div>

      {/* aggregate evidence counters (honest: None = NOT MEASURABLE) */}
      {overviewLoading ? (
        <div className="text-2xs text-gray-500">collecting self-correction evidence…</div>
      ) : st ? (
        <div className="grid grid-cols-3 gap-1.5 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">verified</div>
            <div className={st.verified > 0 ? "text-emerald-300" : "text-gray-200"}>
              {st.verified}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">improvement detected</div>
            <div className="text-cyan-300">{st.improvement_detected}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">pending</div>
            <div className="text-sky-300">{st.pending}</div>
          </div>
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no self-correction evidence yet.</div>
      )}

      {/* VERDICT — the honest state (verified OR not, never forced) */}
      <div
        className={`text-2xs rounded-md border px-2.5 py-2 ${
          VERDICT_STYLE[status] || VERDICT_STYLE["INSUFFICIENT EVIDENCE"]
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="truncate">{status}</span>
          <span
            className={`text-2xs px-1.5 py-0.5 rounded border ${
              ATTR_STYLE[attribution] || ATTR_STYLE["INSUFFICIENT_EVIDENCE"]
            }`}
          >
            {attribution}
          </span>
        </div>
        {!correctionVerified && (
          <div className="text-2xs mt-1 text-gray-400">
            {why?.reason ||
              latest?.reason ||
              "SELF-CORRECTION NOT VERIFIED — verification requires a repeated, measurable improvement after a real behavior change."}
          </div>
        )}
      </div>

      {/* 1. OUTCOME — real before/after/Δ */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">1 · outcome</div>
        <div className="grid grid-cols-3 gap-1.5 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">O₀ before</div>
            <div className={ev?.baseline_before_change === null ? "text-gray-600" : "text-gray-200"}>
              {fmt(ev?.baseline_before_change ?? latest?.outcome_before ?? null)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">after</div>
            <div className={outcomeAfter === null ? "text-gray-600" : "text-gray-200"}>
              {fmt(outcomeAfter)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">Δ improvement</div>
            <div
              className={
                latest?.improvement_measurable
                  ? "text-emerald-300"
                  : "text-gray-600"
              }
            >
              {latest?.improvement_measurable ? fmt(latest.improvement) : "NOT MEASURABLE"}
            </div>
          </div>
        </div>
        <div className="text-2xs text-gray-600">
          Measured:{" "}
          {outcomeAfter !== null || (ev?.post_change_outcomes?.length ?? 0) > 0
            ? "YES"
            : "NO"}
        </div>
      </div>

      {/* 2. LEARNING — real learning_delta + direction */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">2 · learning</div>
        <div className="grid grid-cols-2 gap-1.5 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">learning Δ</div>
            <div className={learningDelta === null ? "text-gray-600" : "text-gray-200"}>
              {fmt(learningDelta)}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">direction</div>
            <div
              className={
                learningDirection === "POSITIVE"
                  ? "text-emerald-300"
                  : learningDirection === "NEGATIVE"
                    ? "text-rose-300"
                    : "text-gray-200"
              }
            >
              {learningDirection}
            </div>
          </div>
        </div>
        <div className="text-2xs text-gray-600">
          Evidence: {ev?.outcomes ?? latest?.outcomes ?? 0} / 2 outcomes
        </div>
      </div>

      {/* 3. ADAPTATION — real strategy/confidence change */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">3 · adaptation</div>
        <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5 text-2xs">
          <div className="flex items-center justify-between">
            <span className="text-gray-600">before strategy</span>
            <span className="text-gray-300 truncate max-w-[60%]">
              {strategyBefore?.length ? strategyBefore.join(" → ") : "default"}
            </span>
          </div>
          <div className="flex items-center justify-between mt-0.5">
            <span className="text-gray-600">after strategy</span>
            <span className="text-gray-300 truncate max-w-[60%]">
              {strategyAfter?.length ? strategyAfter.join(" → ") : "default"}
            </span>
          </div>
          <div className="flex items-center justify-between mt-0.5 text-gray-600">
            <span>retrieval confidence</span>
            <span className="text-gray-300">
              {ev?.adaptation_before === null && ev?.adaptation_after === null
                ? "NOT MEASURABLE"
                : `${fmt(ev?.adaptation_before ?? null)} → ${fmt(ev?.adaptation_after ?? null)}`}
            </span>
          </div>
        </div>
      </div>

      {/* 4. BEHAVIOR — real behavior change */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">4 · behavior</div>
        <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5 text-2xs">
          <div className="flex items-center justify-between">
            <span className="text-gray-600">behavior change</span>
            <span className={behaviorChanged ? "text-emerald-300" : "text-gray-500"}>
              {behaviorChanged ? "YES" : "NO"}
            </span>
          </div>
          {behaviorChanged && (
            <div className="flex items-center justify-between mt-0.5 text-gray-600">
              <span>order</span>
              <span className="text-gray-300 truncate max-w-[65%]">
                {strategyBefore?.length
                  ? `${strategyBefore.join(" > ")} → ${strategyAfter?.join(" > ") || "default"}`
                  : "changed"}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* 5. VERIFICATION — repeated improvement is the gate to VERIFIED */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">5 · verification</div>
        <div className="grid grid-cols-3 gap-1.5 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">first improvement</div>
            <div className={(ev?.improvements_after?.length ?? 0) >= 1 ? "text-cyan-300" : "text-gray-600"}>
              {(ev?.improvements_after?.length ?? 0) >= 1 ? "YES" : "NO"}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">repeated</div>
            <div className={ev?.repeated_improvement ? "text-emerald-300" : "text-gray-600"}>
              {ev?.repeated_improvement ? "YES" : "NO"}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">correction verified</div>
            <div className={correctionVerified ? "text-emerald-300" : "text-amber-300"}>
              {correctionVerified ? "YES" : "NO"}
            </div>
          </div>
        </div>
      </div>

      {/* 6. WHY? — gate-by-gate with real numbers */}
      {whyLoading ? (
        <div className="text-2xs text-gray-500">resolving WHY…</div>
      ) : gates ? (
        <div className="space-y-1">
          <div className="text-2xs uppercase tracking-wider text-gray-600">
            6 · why {correctionVerified ? "verified" : "not verified"}
          </div>
          {missingList.length > 0 && (
            <div className="text-2xs text-amber-300/90">
              missing gates ({missingList.length}): {missingList.join(", ")}
            </div>
          )}
          {(Object.keys(gates).filter((k) => k !== "ok") as SelfCorrectionGateKey[]).map(
            (k) => {
              const g = gates[k];
              if (!g) return null;
              const have = typeof g.have === "number" ? g.have : g.have ? 1 : 0;
              const need = g.need;
              return (
                <div
                  key={k}
                  className="flex items-center justify-between text-2xs px-2 py-1 rounded border border-white/10 bg-white/[0.02]"
                >
                  <span className="text-gray-500 uppercase tracking-wider">
                    {GATE_LABELS[k] || k}
                  </span>
                  <span className={g.ok ? "text-emerald-300" : "text-rose-300"}>
                    {have}
                    {need !== undefined
                      ? ` / ${typeof need === "number" ? need : need ? 1 : 0}`
                      : ""}{" "}
                    {g.ok ? "✓" : "✗"}
                  </span>
                </div>
              );
            },
          )}
          <div className="text-2xs text-gray-500">{why?.reason}</div>
        </div>
      ) : null}

      {/* 7. PROVENANCE — every id references a real runtime event */}
      {latest && (
        <div className="rounded-md border border-white/10 bg-white/[0.02] px-2 py-1.5 text-2xs space-y-0.5 text-gray-600">
          <div className="text-gray-500 uppercase tracking-wider">provenance</div>
          <div className="truncate">
            source {latest.source_id || "—"} · exp {latest.experience_id || "—"} · episode{" "}
            {latest.episode_id}
          </div>
          <div className="truncate">
            session {latest.session_before || "—"} → {latest.session_after || latest.session_id || "—"}
          </div>
          <div className="truncate">
            L {latest.learning_event_id || "—"} · B {latest.behavior_event_id || "—"} · O₁{" "}
            {String((latest.evidence as Record<string, unknown>)?.reuse_event_id || "—")}
          </div>
        </div>
      )}

      {/* 8. TIMELINE — the 8 real steps O₀ → … → IMPROVEMENT */}
      {timelineLoading ? (
        <div className="text-2xs text-gray-500">resolving real timeline…</div>
      ) : timeline ? (
        <div className="space-y-1">
          <div className="text-2xs uppercase tracking-wider text-gray-600">
            8 · timeline
          </div>
          {timeline.steps.map((s, i) => (
            <div key={`${s.step}-${i}`} className="flex items-center gap-2 text-2xs">
              <span
                className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                  s.ok ? "bg-emerald-400" : "bg-rose-400/70"
                }`}
              />
              <span className="text-gray-500 w-36 shrink-0">{s.step}</span>
              <span className="text-gray-300 truncate">{s.detail}</span>
              {i < timeline.steps.length - 1 && (
                <span className="ml-auto text-gray-600">↓</span>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="text-2xs text-gray-500">
          no self-correction timeline for this concept yet.
        </div>
      )}
    </div>
  );
}