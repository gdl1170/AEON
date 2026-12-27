import { useEffect } from "react";
import {
  useCognitiveGraphStore,
  type ContinuityGateKey,
  type ContinuityMetrics,
  type ContinuityOutcomes,
  type ContinuityState,
  type ContinuityTimeline,
  type ContinuityVerdictResponse,
} from "../../stores/cognitiveGraphStore";

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "NOT MEASURABLE";
  return v.toFixed(4);
}

/** Every honest verdict the backend CognitiveContinuityStore can emit.
 * CONTINUITY VERIFIED is one of three states — NOT VERIFIED and PARTIAL are
 * correct, honest results that always name the exact missing gate(s). */
const VERDICT_STYLE: Record<string, string> = {
  "AUTONOMOUS CONTINUITY VERIFIED":
    "text-emerald-300 border-emerald-500/40 bg-emerald-500/10",
  "AUTONOMOUS CONTINUITY NOT VERIFIED":
    "text-amber-300 border-amber-500/30 bg-amber-500/10",
  PARTIAL:
    "text-sky-300 border-sky-500/30 bg-sky-500/10",
};

const GATE_LABELS: Record<ContinuityGateKey, string> = {
  experience: "experience (≥2 measured outcomes)",
  learning: "learning measured (LearningDelta)",
  behavior_change: "real behavior change",
  self_correction: "verified self-correction",
  persistence: "persistence (files + reload)",
  restart_survival: "restart survival (≥2 sessions)",
  autonomous_reuse: "autonomous reuse (no force_*)",
  improved_outcome: "improved outcome over O₀",
  repeated_outcome: "repeated outcome (≥2 sessions)",
};

/** Backend-backed AUTONOMOUS COGNITIVE CONTINUITY panel.
 *
 * Renders whether a VERIFIED self-correction became a stable, persisted,
 * autonomously-reused part of AEON's future behavior. The verdict is a
 * read-only projection of the real stores; null = NOT MEASURABLE, never 0;
 * the UI never derives CONTINUITY VERIFIED from weaker events. */
export default function CognitiveContinuityPanel({ concept }: { concept: string }) {
  const overview = useCognitiveGraphStore((s) => s.continuityOverview);
  const overviewLoading = useCognitiveGraphStore((s) => s.continuityOverviewLoading);
  const verdict = useCognitiveGraphStore((s) => s.continuityVerdict);
  const verdictLoading = useCognitiveGraphStore((s) => s.continuityVerdictLoading);
  const why = useCognitiveGraphStore((s) => s.continuityWhy);
  const whyLoading = useCognitiveGraphStore((s) => s.continuityWhyLoading);
  const timeline = useCognitiveGraphStore((s) => s.continuityTimeline);
  const timelineLoading = useCognitiveGraphStore((s) => s.continuityTimelineLoading);
  const outcomes = useCognitiveGraphStore((s) => s.continuityOutcomes);
  const outcomesLoading = useCognitiveGraphStore((s) => s.continuityOutcomesLoading);
  const metrics = useCognitiveGraphStore((s) => s.continuityMetrics);
  const metricsLoading = useCognitiveGraphStore((s) => s.continuityMetricsLoading);
  const ticker = useCognitiveGraphStore((s) => s.continuityTicker);

  const fetchOverview = useCognitiveGraphStore((s) => s.fetchContinuityOverview);
  const fetchVerdict = useCognitiveGraphStore((s) => s.fetchContinuityVerdict);
  const fetchWhy = useCognitiveGraphStore((s) => s.fetchContinuityWhy);
  const fetchTimeline = useCognitiveGraphStore((s) => s.fetchContinuityTimeline);
  const fetchOutcomes = useCognitiveGraphStore((s) => s.fetchContinuityOutcomes);
  const fetchMetrics = useCognitiveGraphStore((s) => s.fetchContinuityMetrics);

  useEffect(() => {
    fetchOverview();
    fetchMetrics();
    if (!concept) return;
    fetchVerdict(concept);
    fetchWhy(concept);
    fetchTimeline(concept);
    fetchOutcomes(concept);
  }, [concept, fetchOverview, fetchMetrics, fetchVerdict, fetchWhy, fetchTimeline, fetchOutcomes]);

  if (!concept) {
    return (
      <div className="pt-1 space-y-2">
        <div className="text-2xs uppercase tracking-wider text-gray-500">
          Cognitive continuity · autonomous continuity
        </div>
        <div className="text-2xs text-gray-500">
          select a concept to verify whether its self-correction became autonomous continuity.
        </div>
      </div>
    );
  }

  const st: ContinuityState | null = overview;
  const w: ContinuityVerdictResponse | null = why;
  const v: ContinuityVerdictResponse | null = verdict;
  const tl: ContinuityTimeline | null = timeline;
  const oc: ContinuityOutcomes | null = outcomes;
  const mt: ContinuityMetrics | null = metrics;

  const status = w?.verdict || v?.verdict || "AUTONOMOUS CONTINUITY NOT VERIFIED";
  const continuityVerified = status === "AUTONOMOUS CONTINUITY VERIFIED";
  const gates = w?.gates || v?.gates;
  const missing = w?.missing_gates?.length
    ? w.missing_gates
    : v?.missing_gates || [];
  const missingList = missing.length
    ? missing
    : gates
      ? (Object.keys(gates) as ContinuityGateKey[]).filter(
          (k) => gates[k] && !gates[k]!.ok,
        )
      : [];
  const scStatus = w?.sc_status || v?.sc_status || "";

  const live = ticker.find((e) => e.concept === concept);

  return (
    <div className="pt-1 space-y-2">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-gray-500">
          Cognitive continuity · SOURCE → … → AUTONOMOUS CONTINUITY · {concept}
        </div>
        {tl?.correction_episode_id && (
          <div className="text-2xs text-gray-600 truncate">
            corr {tl.correction_episode_id}
          </div>
        )}
      </div>

      {/* aggregate evidence counters */}
      {overviewLoading ? (
        <div className="text-2xs text-gray-500">collecting continuity evidence…</div>
      ) : st ? (
        <div className="grid grid-cols-3 gap-1.5 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">verified</div>
            <div className={st.verified > 0 ? "text-emerald-300" : "text-gray-200"}>
              {st.verified}
            </div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">partial</div>
            <div className="text-sky-300">{st.partial}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
            <div className="text-gray-600 uppercase tracking-wider">not verified</div>
            <div className="text-amber-300">{st.not_verified}</div>
          </div>
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no continuity observations yet.</div>
      )}

      {/* VERDICT — the honest state (verified OR not, never forced) */}
      <div
        className={`text-2xs rounded-md border px-2.5 py-2 ${
          VERDICT_STYLE[status] || VERDICT_STYLE["AUTONOMOUS CONTINUITY NOT VERIFIED"]
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="truncate">{status}</span>
          {scStatus && (
            <span className="text-2xs px-1.5 py-0.5 rounded border border-white/10 bg-white/[0.03]">
              {scStatus}
            </span>
          )}
        </div>
        {!continuityVerified && (
          <div className="text-2xs mt-1 text-gray-400">
            {w?.reason ||
              "AUTONOMOUS CONTINUITY NOT VERIFIED — a verified correction must persist, survive the restart and be autonomously re-used with repeated measurable improvements."}
          </div>
        )}
      </div>

      {/* live continuity events (real backend SSE events only) */}
      {live && (
        <div className="space-y-1">
          <div className="text-2xs uppercase tracking-wider text-gray-600">
            live continuity events
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2 text-2xs space-y-1 max-h-28 overflow-y-auto">
            {ticker.map((e) => (
              <div key={e.event_id} className="flex items-center justify-between gap-2">
                <span className="text-cyan-300 truncate">{e.event_type}</span>
                <span className="text-gray-300 truncate">{e.verdict}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* WHY IS CONTINUITY VERIFIED? — gate-by-gate HAVE/NEED/GAP */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">
          why is continuity verified? · gates
        </div>
        {whyLoading ? (
          <div className="text-2xs text-gray-500">reading real gates…</div>
        ) : gates ? (
          <div className="space-y-1">
            {(Object.keys(gates) as ContinuityGateKey[]).map((k) => {
              const g = gates[k];
              if (!g) return null;
              const ok = Boolean(g.ok);
              return (
                <div
                  key={k}
                  className={`flex items-center justify-between gap-2 text-2xs rounded-md border px-2 py-1 ${
                    ok
                      ? "border-emerald-500/20 bg-emerald-500/[0.04]"
                      : "border-rose-500/20 bg-rose-500/[0.04]"
                  }`}
                >
                  <span className="text-gray-300">{GATE_LABELS[k] || k}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-gray-500">
                      {ok ? (
                        <span className="text-emerald-300">✓</span>
                      ) : (
                        <span className="text-rose-300">✗</span>
                      )}
                    </span>
                    <span className="text-gray-500 font-mono">
                      {String(g.have)}/{String(g.need)}
                    </span>
                  </span>
                </div>
              );
            })}
            {missingList.length > 0 && (
              <div className="text-2xs text-rose-300">
                missing gates ({missingList.length}): {missingList.join(", ")}
              </div>
            )}
          </div>
        ) : (
          <div className="text-2xs text-gray-500">
            no gate evidence for this concept yet.
          </div>
        )}
      </div>

      {/* WHY DID AEON CONTINUE? — the real 8-link continuity chain */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">
          why did aeon continue? · real chain
        </div>
        {(() => {
          const g = v?.gates ?? w?.gates;
          const ev = w;
          const link = (
            label: string,
            ok: boolean | null,
            evidence: string,
          ): { label: string; ok: boolean | null; evidence: string } => ({
            label,
            ok,
            evidence,
          });
          const chain = [
            link(
              "previous experience",
              g?.experience?.ok ?? null,
              g?.experience
                ? `real measured outcomes ${g.experience.have}/${g.experience.need}`
                : "NOT MEASURABLE",
            ),
            link(
              "previous correction",
              ev?.sc_verified ?? null,
              ev?.sc_status ?? "NOT MEASURABLE",
            ),
            link(
              "persisted policy",
              g?.persistence?.ok ?? null,
              g?.persistence?.ok
                ? `persisted+reloaded (${String(g.persistence.have)}/${String(g.persistence.need)})`
                : "no persisted policy evidence",
            ),
            link(
              "post-restart reuse",
              g?.restart_survival?.ok ?? null,
              g?.restart_survival
                ? `reuse across ${g.restart_survival.have}/${g.restart_survival.need} session(s)`
                : "NOT MEASURABLE",
            ),
            link(
              "autonomous reuse",
              g?.autonomous_reuse?.ok ?? null,
              g?.autonomous_reuse
                ? `no force_* (${String(g.autonomous_reuse.have)}/${String(g.autonomous_reuse.need)})`
                : "NOT MEASURABLE",
            ),
            link(
              "new outcome",
              oc?.strategy_b_outcome != null ? true : null,
              oc?.strategy_b_outcome != null
                ? `O₁=${fmt(oc.strategy_b_outcome)} measured`
                : oc?.counterfactual ?? "NOT MEASURABLE",
            ),
            link(
              "improvement over O₀",
              oc?.strategy_a_outcome != null &&
                oc?.strategy_b_outcome != null &&
                (oc.strategy_b_outcome ?? 0) >= (oc.strategy_a_outcome ?? 0)
                ? true
                : g?.improved_outcome?.ok ?? null,
              oc?.strategy_a_outcome != null &&
                oc?.strategy_b_outcome != null
                ? `O₀=${fmt(oc.strategy_a_outcome)} → O₁=${fmt(oc.strategy_b_outcome)}`
                : "NOT MEASURABLE",
            ),
            link(
              "repeated confirmation",
              g?.repeated_outcome?.ok ?? null,
              g?.repeated_outcome
                ? `${g.repeated_outcome.have}/${g.repeated_outcome.need} confirmed session(s)`
                : "NOT MEASURABLE",
            ),
          ];
          return (
            <div className="space-y-0.5">
              {chain.map((c, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2 text-2xs rounded-md border border-gray-800 px-2 py-1"
                >
                  <span
                    className={`shrink-0 ${
                      c.ok === true
                        ? "text-emerald-300"
                        : c.ok === false
                          ? "text-rose-400"
                          : "text-gray-600"
                    }`}
                  >
                    {c.ok === true ? "✓" : c.ok === false ? "✗" : "·"}
                  </span>
                  <span className="text-gray-400 shrink-0 w-44 truncate">
                    {c.label}
                  </span>
                  <span className="text-gray-500 truncate">{c.evidence}</span>
                </div>
              ))}
              <div
                className={`flex items-center justify-between text-2xs rounded-md border px-2 py-1 ${
                  v?.verdict === "AUTONOMOUS CONTINUITY VERIFIED"
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                }`}
              >
                <span className="uppercase tracking-wider">final verdict</span>
                <span className="font-mono">{v?.verdict ?? status}</span>
              </div>
              {v && v.missing_gates.length > 0 && (
                <div className="text-2xs text-rose-300">
                  NOT VERIFIED because: {v.missing_gates.join(", ")}
                </div>
              )}
            </div>
          );
        })()}
      </div>

      {/* timeline — the real 13-step cognitive history */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">
          cognitive history · SOURCE → … → CONTINUITY
        </div>
        {timelineLoading ? (
          <div className="text-2xs text-gray-500">reading real history…</div>
        ) : tl && tl.steps.length > 0 ? (
          <div className="space-y-0.5">
            {tl.steps.map((s, i) => {
              const st: string = s.status ?? (s.ok ? "VERIFIED" : "NOT VERIFIED");
              const stColor =
                st === "VERIFIED"
                  ? "text-emerald-300 border-emerald-300/30 bg-emerald-300/10"
                  : st === "FAILED"
                    ? "text-rose-300 border-rose-300/40 bg-rose-300/10"
                    : st === "NOT MEASURABLE"
                      ? "text-gray-400 border-gray-400/30 bg-gray-400/10"
                      : "text-amber-300 border-amber-300/30 bg-amber-300/10";
              return (
                <details key={i} className="group text-2xs">
                  <summary className="flex items-start gap-2 cursor-pointer list-none">
                    <span
                      className={`shrink-0 px-1.5 rounded border text-2xs leading-4 ${stColor}`}
                    >
                      {st === "VERIFIED" ? "✓" : st === "NOT MEASURABLE" ? "·" : "✗"}{" "}
                      {st}
                    </span>
                    <span className="text-gray-400 shrink-0 w-40 truncate">{s.step}</span>
                    <span className="text-gray-500 truncate">{s.detail}</span>
                  </summary>
                  <div className="ml-7 mt-1 space-y-0.5 text-2xs text-gray-500 border-l border-white/10 pl-2">
                    <div>
                      <span className="text-gray-600">observed</span>{" "}
                      <span className="font-mono text-gray-400">
                        {typeof s.observed === "object"
                          ? JSON.stringify(s.observed)
                          : String(s.observed ?? "None")}
                      </span>
                    </div>
                    <div>
                      <span className="text-gray-600">required</span>{" "}
                      <span className="text-gray-400">{s.required}</span>
                    </div>
                    <div>
                      <span className="text-gray-600">evidence</span>{" "}
                      <span className="text-gray-400">{s.evidence}</span>
                    </div>
                    {s.event_id && (
                      <div>
                        <span className="text-gray-600">event_id</span>{" "}
                        <span className="font-mono">{s.event_id}</span>
                      </div>
                    )}
                    {s.timestamp && (
                      <div>
                        <span className="text-gray-600">timestamp</span>{" "}
                        <span className="font-mono">{s.timestamp}</span>
                      </div>
                    )}
                    <div>
                      <span className="text-gray-600">provenance</span>{" "}
                      <span className="text-gray-400">{s.provenance}</span>
                    </div>
                  </div>
                </details>
              );
            })}
          </div>
        ) : (
          <div className="text-2xs text-gray-500">no real history recorded yet.</div>
        )}
      </div>

      {/* counterfactual A/B outcomes */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">
          counterfactual · strategy A vs B
        </div>
        {outcomesLoading ? (
          <div className="text-2xs text-gray-500">reading measured outcomes…</div>
        ) : oc ? (
          <div className="space-y-1">
            <div className="grid grid-cols-2 gap-1.5 text-2xs">
              <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
                <div className="text-gray-600 uppercase tracking-wider">strategy A (before)</div>
                <div className="text-gray-200">{fmt(oc.strategy_a_outcome)}</div>
              </div>
              <div className="rounded-md bg-white/[0.02] border border-white/10 p-1.5">
                <div className="text-gray-600 uppercase tracking-wider">strategy B (after)</div>
                <div className="text-gray-200">{fmt(oc.strategy_b_outcome)}</div>
              </div>
            </div>
            <div className="text-2xs text-gray-500">
              counterfactual: {oc.counterfactual} · measured {oc.measured}
            </div>
            {oc.outcomes.length > 0 && (
              <div className="space-y-0.5 max-h-32 overflow-y-auto">
                {oc.outcomes.map((o, i) => (
                  <div key={i} className="flex items-center gap-2 text-2xs text-gray-500">
                    <span className={o.success ? "text-emerald-300" : o.failure ? "text-rose-300" : "text-gray-500"}>
                      {o.success ? "SUCCESS" : o.failure ? "FAILURE" : "NEUTRAL"}
                    </span>
                    <span className="font-mono">{fmt(o.before)} → {fmt(o.after)}</span>
                    <span className="font-mono text-gray-600">Δ {fmt(o.delta)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="text-2xs text-gray-500">no measurable outcomes yet.</div>
        )}
      </div>

      {/* metrics — value/source/calculation/evidence; None = NOT MEASURABLE */}
      <div className="space-y-1">
        <div className="text-2xs uppercase tracking-wider text-gray-600">
          continuity metrics
        </div>
        {metricsLoading ? (
          <div className="text-2xs text-gray-500">reading metrics…</div>
        ) : mt ? (
          <div className="space-y-1">
            {(["EC", "PS", "AR", "OI", "RS", "CC"] as const).map((k) => {
              const m = mt[k];
              if (!m) return null;
              return (
                <div key={k} className="rounded-md bg-white/[0.02] border border-white/10 p-1.5 text-2xs">
                  <div className="flex items-center justify-between">
                    <span className="text-gray-400 uppercase tracking-wider">
                      {k} · {m.label}
                    </span>
                    <span className={m.value === null ? "text-gray-600" : "text-emerald-300 font-mono"}>
                      {m.value === null ? "NOT MEASURABLE" : m.value.toFixed(4)}
                    </span>
                  </div>
                  <div className="text-gray-600 mt-0.5">{m.calculation}</div>
                  <div className="text-gray-600/80">{m.evidence}</div>
                  {m.reason && <div className="text-amber-300">{m.reason}</div>}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-2xs text-gray-500">no continuity metrics yet.</div>
        )}
      </div>
    </div>
  );
}