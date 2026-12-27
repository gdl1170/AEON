import { useEffect } from "react";
import {
  useCognitiveGraphStore,
  type FutureReuseData,
  type LongitudinalData,
  type LongitudinalGate,
  type LongitudinalVerdict,
  type ValidationData,
} from "../../stores/cognitiveGraphStore";

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(4);
}

const VERDICT_STYLE: Record<string, string> = {
  "EVOLUTION VERIFIED":
    "text-fuchsia-300 border-fuchsia-500/50 bg-fuchsia-500/15",
  "EVOLUTION NOT VERIFIED":
    "text-rose-300 border-rose-500/40 bg-rose-500/10",
  "INSUFFICIENT LONGITUDINAL EVIDENCE":
    "text-gray-500 border-white/10 bg-white/[0.02]",
};

const VERDICT_LABEL: Record<string, string> = {
  "EVOLUTION VERIFIED": "AUTONOMOUS EVOLUTION VERIFIED",
  "EVOLUTION NOT VERIFIED": "EVOLUTION NOT VERIFIED",
  "INSUFFICIENT LONGITUDINAL EVIDENCE": "INSUFFICIENT LONGITUDINAL EVIDENCE",
};

/** Phase 4 — AUTONOMOUS LONGITUDINAL EVOLUTION verdict panel.
 *
 * Renders the real longitudinal chain:
 *
 *   CORRECTION VERIFIED → PERSISTED → REUSED AFTER RESTART → NEW OUTCOME →
 *   Δ → VALIDATED → CONSOLIDATED → EVOLUTION VERIFIED
 *
 * (or EVOLUTION NOT VERIFIED / INSUFFICIENT LONGITUDINAL EVIDENCE, both
 * honest). Everything is read from the backend verdict/chain endpoints —
 * no node is drawn just to look complete. */
export default function LongitudinalEvolutionPanel({
  concept,
}: {
  /** Optionale: senza concept il pannello rende l'esito onesto "no longitudinal evidence". */
  concept?: string;
}) {
  const verdict = useCognitiveGraphStore((s) => s.longitudinalVerdict);
  const verdictLoading = useCognitiveGraphStore(
    (s) => s.longitudinalVerdictLoading,
  );
  const chain = useCognitiveGraphStore((s) => s.longitudinalChain);
  const chainLoading = useCognitiveGraphStore((s) => s.longitudinalChainLoading);
  const futureReuse = useCognitiveGraphStore((s) => s.futureReuse);
  const futureReuseLoading = useCognitiveGraphStore((s) => s.futureReuseLoading);
  const validation = useCognitiveGraphStore((s) => s.validation);
  const validationLoading = useCognitiveGraphStore((s) => s.validationLoading);
  const fetchVerdict = useCognitiveGraphStore((s) => s.fetchLongitudinalVerdict);
  const fetchChain = useCognitiveGraphStore((s) => s.fetchLongitudinalChain);
  const fetchFutureReuse = useCognitiveGraphStore((s) => s.fetchFutureReuse);
  const fetchValidation = useCognitiveGraphStore((s) => s.fetchValidation);

  useEffect(() => {
    if (concept) {
      fetchVerdict(concept);
      fetchChain(concept);
      fetchFutureReuse(concept);
      fetchValidation(concept);
    }
  }, [concept, fetchVerdict, fetchChain, fetchFutureReuse, fetchValidation]);

  const v: LongitudinalVerdict | null = verdict;
  const c: LongitudinalData | null = chain;
  const fr: FutureReuseData | null = futureReuse;
  const va: ValidationData | null = validation;

  return (
    <div className="pt-1 space-y-2">
      <div className="text-2xs uppercase tracking-wider text-fuchsia-300">
        Longitudinal evolution · verified → persisted → reused → validated
      </div>

      {verdictLoading || chainLoading ? (
        <div className="text-2xs text-gray-500">
          resolving longitudinal verdict…
        </div>
      ) : v ? (
        <>
          {/* verdict badge */}
          <div
            className={`rounded-md border px-2.5 py-2 text-2xs ${
              VERDICT_STYLE[v.verdict] || VERDICT_STYLE["INSUFFICIENT LONGITUDINAL EVIDENCE"]
            }`}
          >
            <div className="font-medium uppercase tracking-wider">
              {VERDICT_LABEL[v.verdict] || v.verdict}
            </div>
            {v.weakened && (
              <div className="text-2xs mt-1 text-rose-200/80">
                evolution weakened by negative evidence (contradiction /
                validation failure).
              </div>
            )}
            {v.verdict === "EVOLUTION VERIFIED" && (
              <div className="text-2xs mt-1 text-fuchsia-200/80">
                the verified correction survived a restart, was reused and a
                NEW measured outcome validated it (O₂ ≥ O₁ − tolerance).
              </div>
            )}
            {v.negative && (
              <div className="text-2xs mt-1 text-rose-200/80">
                negative verdict — longitudinal evidence contradicted the
                expected outcome.
              </div>
            )}
            <div className="flex flex-wrap gap-x-2 text-2xs mt-1 text-gray-500">
              <span>LEVEL {v.level}</span>
              <span>sessions {v.sessions_seen}</span>
              <span>contradictions {v.contradictions}</span>
              {v.verified_episode_id && (
                <span className="truncate">episode {v.verified_episode_id}</span>
              )}
            </div>
          </div>

          {/* gate-by-gate real evidence */}
          <div className="space-y-1">
            {[
              ["correction_verified", "correction verified"],
              ["persisted", "persisted (restart)"],
              ["future_reuse", "reused after restart"],
              ["new_outcome", "new outcome O₂"],
              ["validation", "validated (Δ)"],
              ["consolidated", "consolidated"],
              ["structural", "structural change"],
              ["identity_ok", "identity ok"],
            ].map(([key, label]) => {
              const g: LongitudinalGate | undefined = v.gates?.[key];
              if (!g) return null;
              const hasVal =
                key === "new_outcome" || key === "validation" || key === "identity_ok";
              return (
                <div
                  key={key}
                  className="flex items-center justify-between text-2xs px-2 py-1 rounded border border-white/10 bg-white/[0.02]"
                >
                  <span className="text-gray-500 uppercase tracking-wider">
                    {label}
                  </span>
                  <span className={g.ok ? "text-emerald-300" : "text-rose-300"}>
                    {hasVal && g.o2 !== undefined ? fmt(g.o2) : ""}
                    {key === "validation" && g.delta_o2_minus_o1 !== undefined
                      ? ` Δ${fmt(g.delta_o2_minus_o1)}`
                      : ""}
                    {key === "identity_ok" && g.identity_delta !== undefined
                      ? ` Δid ${fmt(g.identity_delta)}`
                      : ""}
                    {g.ok ? " ✓" : " ✗"}
                  </span>
                </div>
              );
            })}
          </div>

          {/* FUTURE REUSE after restart — real reuse outcome + measured delta */}
          {futureReuseLoading ? (
            <div className="text-2xs text-gray-500">resolving future reuse…</div>
          ) : fr ? (
            <div className="rounded-md border border-white/10 bg-white/[0.02] px-2 py-1.5 text-2xs space-y-0.5">
              <div className="text-gray-500 uppercase tracking-wider">
                Future reuse after restart
              </div>
              <div className="flex items-center justify-between">
                <span className="text-gray-300">
                  {fr.reused
                    ? `reused in session ${fr.o2_session || "2"}`
                    : "NOT REUSED"}
                </span>
                <span
                  className={fr.reused && fr.measurable ? "text-emerald-300" : "text-rose-300"}
                >
                  {fr.reused ? (fr.measurable ? " ✓ measured" : " ✓ not measurable") : " ✗"}
                </span>
              </div>
              {fr.o2_before !== null && fr.o2_before !== undefined && (
                <div className="text-gray-600">
                  O₂ {fmt(fr.o2_before)} → {fmt(fr.o2_after)}
                </div>
              )}
              {fr.behavior_active === true && (
                <div className="text-fuchsia-200/80">evolved behavior still active</div>
              )}
              {fr.detail && <div className="text-gray-600">{fr.detail}</div>}
            </div>
          ) : null}

          {/* VALIDATION — real O₁/O₂ Δ comparison */}
          {validationLoading ? (
            <div className="text-2xs text-gray-500">resolving validation…</div>
          ) : va ? (
            <div className="rounded-md border border-white/10 bg-white/[0.02] px-2 py-1.5 text-2xs space-y-0.5">
              <div className="text-gray-500 uppercase tracking-wider">
                Validation · O₁ vs O₂
              </div>
              <div className="flex items-center justify-between">
                <span className="text-gray-300">
                  {va.measurable
                    ? `O₁ ${fmt(va.o1)} → O₂ ${fmt(va.o2)}`
                    : "NOT MEASURABLE"}
                </span>
                <span className={va.validated ? "text-emerald-300" : "text-rose-300"}>
                  {va.measurable
                    ? va.validated
                      ? "✓ validated"
                      : "✗ not validated"
                    : "✗"}
                </span>
              </div>
              {va.delta_o2_minus_o1 !== null && va.delta_o2_minus_o1 !== undefined && (
                <div className="text-gray-600">
                  Δ {fmt(va.delta_o2_minus_o1)} (tolerance {fmt(va.tolerance)})
                </div>
              )}
              {va.reason && <div className="text-gray-600">{va.reason}</div>}
            </div>
          ) : null}
        </>
      ) : (
        <div className="text-2xs text-gray-500">
          no longitudinal evidence for this concept.
        </div>
      )}

      {/* real temporal chain (session/provenance/before-after/delta) */}
      {chainLoading ? (
        <div className="text-2xs text-gray-500">resolving chain…</div>
      ) : c?.steps?.length ? (
        <div className="pt-1 space-y-1">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            Real temporal chain
          </div>
          {c.steps.map((step, i) => (
            <div
              key={`${step.step}-${i}`}
              className="flex items-start gap-2 text-2xs"
            >
              <span
                className={`w-1.5 h-1.5 rounded-full shrink-0 mt-0.5 ${
                  step.step === "CORRECTION VERIFIED"
                    ? "bg-emerald-400"
                    : step.step === "RESTART"
                      ? "bg-amber-400"
                      : step.step === "VERDICT"
                        ? "bg-fuchsia-400"
                        : "bg-sky-400/60"
                }`}
              />
              <div className="min-w-0">
                <div className="text-gray-400">{step.step}</div>
                <div className="text-gray-600 truncate">
                  {step.session ? `session ${step.session} · ` : ""}
                  {step.episode ? `episode ${step.episode} · ` : ""}
                  {step.detail}
                  {step.outcome_after !== undefined && step.outcome_after !== null
                    ? ` O₂ ${fmt(step.outcome_after)}`
                    : ""}
                  {step.o2_after !== undefined && step.o2_after !== null
                    ? ` O₂ ${fmt(step.o2_after)}`
                    : ""}
                  {step.delta !== undefined && step.delta !== null
                    ? ` Δ${fmt(step.delta)}`
                    : ""}
                  {step.validated === false ? " ✗" : ""}
                  {step.validated === true ? " ✓" : ""}
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}