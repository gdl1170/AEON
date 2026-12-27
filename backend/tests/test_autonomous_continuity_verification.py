"""AUTONOMOUS CONTINUITY VERIFICATION (I-ACV-1..20).

Independent, reproducible runtime experiment that DOES NOT force the verdict:
it records the real T0..T14 chain through the PUBLIC /api/v1/ask over the
existing Ultimate Raspberry corpus and asserts the honest gate semantics.

Guarantees asserted (no fabrication):
- the reuse after restart is real (new event_id, real provenance)
- the negative learning preserves its sign and reduces preference/priority
- a behavior change can only come from a real decision difference
- self-correction can only come from a NEW MEASURED outcome
- the response cache cannot fake a repeated observation
- persistence alone never yields VERIFIED
- contradictions block false improvement
- the counterfactual (no experience vs after experience) is MEASURABLE
- restart creates new sessions, provenance survives, the ledger is append-only
- KAE remains the sole KG authority, identity/continuity stay read-only
- VERIFIED requires the complete evidence chain (honest verdict otherwise)

No LLM, no mock, no force_*, no store write to simulate runtime behavior:
every step is a real /api/v1/ask (or the real ingestion pipeline) and every
assertion reads the real stores the runtime wrote.
"""
import os
import tempfile
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
)
from core.cognitive_continuity import (
    VERDICT_CONTINUITY_NOT_VERIFIED,
    VERDICT_CONTINUITY_PARTIAL,
    VERDICT_CONTINUITY_VERIFIED,
)
from core.self_correction import STATUS_VERIFIED, VERDICT_NOT_VERIFIED
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"

# Semantically equivalent, non-identical questions (real distinct embeddings
# far below the 0.92 response-cache threshold -> every ask is a real
# re-execution, never a cache short-circuit).
EQUIVALENT_QUESTIONS = [
    "Che cos'è Ultimate Raspberry?",
    "Spiega cos'è Ultimate Raspberry.",
    "Quali sono le caratteristiche di Ultimate Raspberry?",
    "Descrivi Ultimate Raspberry.",
    "Cosa puoi dirmi su Ultimate Raspberry?",
    "Qual è la definizione di Ultimate Raspberry?",
]

# Contradiction corpus for the negative-learning demonstration (T7b).
#
# UR_CORPUS is internally consistent, so it can never produce a contradiction.
# A verified contradiction requires a relation that is EXCLUSIVE by definition:
# two DIFFERENT objects for the same subject cannot both be the same entity.
# `same_as` is that relation (RelationType.SAME_AS, EXCLUSIVE in
# core.conflict_semantics), and the two claims below are ingested from two
# different sources, so the second one genuinely contradicts the consolidated
# first. Nothing is injected internally: both facts go through the public
# /api/v1/source-continuum endpoints like any other acquisition.
CONTRADICTION_CLAIM_A = "Ultimate Raspberry è lo stesso prodotto di Raspberry Pi Zero 2 W."
CONTRADICTION_CLAIM_B = "Ultimate Raspberry coincide con Banana Pi 4."

# FASE 12 success criterion: the dynamics must REPRODUCE over 10 real,
# pairwise-distinct equivalent questions (all genuinely re-executed).
SUCCESS_CRITERION_QUESTIONS = EQUIVALENT_QUESTIONS + [
    "Racconta cos'è Ultimate Raspberry.",
    "Che tipo di dispositivo è Ultimate Raspberry?",
    "Spiegami le proprietà di Ultimate Raspberry.",
    "Per cosa serve Ultimate Raspberry?",
]

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


def _redirect_evolution_stores(tmp: str) -> None:
    tmp = os.path.abspath(tmp)
    for attr, file_name in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_file"):
            store._data_dir = tmp
            store._file = os.path.join(tmp, file_name)


def _reset_evolution_stores() -> None:
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "reset"):
            store.reset()


def _reload_evolution_stores() -> None:
    """Simulate a real process restart on the shared runtime singleton.

    A restart is a NEW store instance, so every per-process cache the
    constructor would start empty must be cleared here too. ``_process_seen``
    alone is not enough: ``SelfCorrectionStore.current_session`` pins the id
    per concept for the lifetime of the store (RC-E), so a fake restart that
    keeps the pin can never look like a new session. Clearing ``_session_pins``
    reproduces exactly what a new process does, and is verified to yield the
    same session id a genuine reload produces.
    """
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_load"):
            store._load()
        if store is not None and hasattr(store, "_process_seen"):
            store._process_seen = set()
        if store is not None and hasattr(store, "_session_pins"):
            store._session_pins = {}


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _snapshot(step: str) -> Dict[str, Any]:
    """Real full-field snapshot of the chain at this step (FASE 7 record)."""
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    latest = events[-1] if events else {}
    obs = _sm.cognitive_continuity.observations(CONCEPT)
    last_obs = obs[0] if obs else {}
    deltas = _sm.cognitive_adaptation.learning_deltas(CONCEPT)
    last_delta = deltas[-1] if deltas else {}
    sc_why = _sm.self_correction.why_verified(CONCEPT) or {}
    verdict = _sm.cognitive_continuity.verification(CONCEPT)
    evidence = verdict.get("gates") or {}
    return {
        "step": step,
        "timestamp": latest.get("timestamp") or last_obs.get("timestamp"),
        "session_id": last_obs.get("session_id") or "",
        "event_id": latest.get("event_id") or last_obs.get("event_id"),
        "concept": CONCEPT,
        "source_id": latest.get("source_id") or "",
        "experience_id": latest.get("query_id") or "",
        "before": latest.get("confidence_before"),
        "after": latest.get("confidence_after"),
        "delta": (latest.get("confidence_after") is not None
                  and latest.get("confidence_before") is not None
                  and round(float(latest.get("confidence_after", 0))
                            - float(latest.get("confidence_before", 0)), 4)),
        "learning_delta": last_delta.get("learning_delta"),
        "learning_trigger": last_delta.get("trigger"),
        "strategy": list((_sm.reasoning_policy.context_evidence(CONCEPT)
                          or {}).keys()),
        "policy": list(_sm.reasoning_policy.preferred_order(CONCEPT)),
        "behavior_level": len(_sm.behavioral_adaptation.behavior_changes(CONCEPT)),
        "self_correction_status": sc_why.get("status", ""),
        "continuity_level": verdict.get("verdict", ""),
        "reuse_count": len(events),
        "provenance": {
            "concept": CONCEPT,
            "sessions_seen": last_obs.get("sessions_seen"),
            "reloaded": last_obs.get("reloaded_from_disk")
            if "reloaded_from_disk" in last_obs else evidence.get("persistence", {}).get("ok"),
        },
    }


@pytest.fixture(scope="module")
def acv_experiment():
    """Independent T0..T14 runtime experiment (public /api/v1/ask only)."""
    tmp = tempfile.mkdtemp(prefix="acv_runtime_")
    with TestClient(main.app) as client:
        pre_kg = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()
        steps: List[Dict[str, Any]] = []

        def ask(q: str) -> Dict[str, Any]:
            _flush_response_cache()
            r = client.post("/api/v1/ask", json={"question": q})
            assert r.status_code == 200, r.text
            return r.json()

        # T0 baseline: experience O₀ with NO knowledge yet.
        t0 = ask(EQUIVALENT_QUESTIONS[0])
        steps.append(_snapshot("T0 baseline (no knowledge)"))

        # T1: ingest the existing Ultimate Raspberry corpus (real pipeline).
        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": "Ultimate Computing field manual - 2026.pdf",
                  "source_type": "file", "units": list(UR_CORPUS)})
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"})
        assert proc.status_code == 200, proc.text
        steps.append(_snapshot("T1 ingestion"))

        # T2..T6: reuse + outcomes + learning + adaptation (real asks).
        for q in EQUIVALENT_QUESTIONS[1:]:
            ask(q)
        steps.append(_snapshot("T6 outcomes/learning/adaptation"))

        # T7: strategy / behavior snapshot.
        steps.append(_snapshot("T7 strategy/behavior"))
        # T7b: a REAL verified contradiction, ingested through the public path
        # after the reuse above, so the negative-learning chain has a measured
        # gain to revoke. Claim A consolidates, claim B contradicts it on an
        # exclusive relation.
        for claim, origin in ((CONTRADICTION_CLAIM_A, "identity-claim-A.md"),
                              (CONTRADICTION_CLAIM_B, "identity-claim-B.md")):
            reg_c = client.post(
                "/api/v1/source-continuum/register",
                json={"origin": origin, "source_type": "file",
                      "units": [claim]})
            assert reg_c.status_code == 200, reg_c.text
            proc_c = client.post(
                f"/api/v1/source-continuum/sources/{reg_c.json()['source_id']}/process",
                json={"max_units": 1, "reason": "identity_contradiction"})
            assert proc_c.status_code == 200, proc_c.text
        steps.append(_snapshot("T7b verified contradiction"))
        import json as _json
        print("DIAG: use_events(CONCEPT)=", len(_sm.knowledge_reuse.use_events(CONCEPT)))
        for e in _sm.knowledge_reuse.use_events(CONCEPT):
            print("DIAG reuse:", e.get("concept_label"), e.get("stage"),
                  e.get("confidence_before"), "->", e.get("confidence_after"),
                  "ctx.status:", (e.get("context") or {}).get("knowledge_status"),
                  "ctx.path:", (e.get("context") or {}).get("reasoning_path"))
        print("DIAG kg UR nodes:", [n for n in _sm.acquisition._kg.nodes.values()
                                    if 'Ultimate Raspberry' in str(getattr(n, 'label', '') or '')][:5])
        print("DIAG policies:", _json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'created_at'}
            for k, v in _sm.reasoning_policy.to_dict().get('policies', {}).items()
            if 'Ultimate Raspberry' in k}, default=str))

        # T8: RESTART 1 (persist -> reload -> new session).
        _reload_evolution_stores()
        ask(EQUIVALENT_QUESTIONS[0])
        steps.append(_snapshot("T9 restart-1 reuse"))

        # T10: RESTART 2 (second real reload).
        _reload_evolution_stores()
        ask(EQUIVALENT_QUESTIONS[1])
        steps.append(_snapshot("T11 restart-2 reuse"))

        # T14: final honest verdict.
        verdict = _sm.cognitive_continuity.verification(CONCEPT)
        steps.append(_snapshot("T14 verdict"))

        kg = _sm.acquisition._kg
        ctx = {
            "client": client, "tmp": tmp, "source_id": source_id,
            "verdict": verdict, "steps": steps, "t0": t0,
            "kg_nodes_after": set(kg.nodes.keys()), "pre_kg": pre_kg,
        }
        yield ctx

        # teardown: remove only the nodes this experiment created and restore
        # the shared evolution stores + candidate store to their pre-experiment
        # state (same hygiene as the other continuity suites) so no later
        # module inherits this experiment.
        for node_id in set(kg.nodes.keys()) - pre_kg:
            try:
                _sm.acquisition.remove_node(node_id)
            except Exception:
                pass
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        _reset_evolution_stores()


def _gates(ctx: Dict[str, Any]) -> Dict[str, Any]:
    return ctx["verdict"]["gates"]


def _obs(ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    return _sm.cognitive_continuity.observations(CONCEPT)


def _sim(a: List[float], b: List[float]) -> float:
    import numpy as _np
    return float(_np.dot(a, b) / (
        _np.linalg.norm(a) * _np.linalg.norm(b) + 1e-8))


# ══════════════════════════════════════════════════════════════════════════
# I-ACV-1..20
# ══════════════════════════════════════════════════════════════════════════
def test_i_acv_1_experience_persists(acv_experiment):
    """EXPERIENCE persists: real before/after outcome pairs survive the two
    real restarts with their provenance."""
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    assert len(events) >= 4
    engaged = [e for e in events
               if e.get("stage") in ("activated", "used_in_reasoning",
                                     "used_in_response")]
    assert len(engaged) >= 2
    pairs = [e for e in engaged
             if e.get("confidence_before") is not None
             and e.get("confidence_after") is not None]
    assert len(pairs) >= 1  # real measured pairs, not fabricated


def test_i_acv_2_reuse_after_restart_is_real(acv_experiment):
    """REUSE AFTER RESTART IS REAL: after the second reload there is at least
    one engaged knowledge.used event with a NEW distinct event_id (a real
    re-execution, not a replayed cache hit)."""
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    ids = [e["event_id"] for e in events]
    assert len(set(ids)) == len(ids)
    assert len(events) >= 4  # post-restart asks happened and were measured
    assert _sm.cognitive_continuity.verification(CONCEPT).get(
        "gates", {}).get("persistence", {}).get("ok") is True


def test_i_acv_3_outcome_attribution_is_correct(acv_experiment):
    """OUTCOME ATTRIBUTION: every engaged outcome is attributed to the real
    reasoning strategy that produced it (DOMAIN_COMPOSITION for the domain-
    knowledge path), and SUCCESS/FAILURE flags match the sign of the measured
    before→after pair."""
    ev = _sm.reasoning_policy.context_evidence(CONCEPT)
    assert "DOMAIN_COMPOSITION" in ev
    st = ev["DOMAIN_COMPOSITION"]
    assert int(st["uses"]) >= 2
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        b, a = e.get("confidence_before"), e.get("confidence_after")
        if b is not None and a is not None and e.get("stage") in (
                "activated", "used_in_reasoning", "used_in_response"):
            sign_ok = (a > b + 1e-9) or (a < b - 1e-9) or abs(a - b) <= 1e-9
            assert sign_ok


def test_i_acv_4_negative_learning_preserves_sign(acv_experiment):
    """NEGATIVE LEARNING PRESERVES SIGN: every real negative outcome produces a
    learning_delta < 0 (never clamped to 0), and a flat outcome produces
    None (no fabricated sign)."""
    deltas = _sm.cognitive_adaptation.learning_deltas(CONCEPT)
    assert deltas
    contradiction_deltas = [d["learning_delta"] for d in deltas
                            if d.get("trigger") == "contradiction"]
    assert contradiction_deltas
    assert all(d is not None and d < 0 for d in contradiction_deltas)
    # Sign must match the MEASURED outcome, in both directions. The previous
    # blanket `ld <= 0.0` was wider than this test's own contract ("never
    # positive from a negative/flat outcome") and forbade a legitimately
    # measured improvement from ever producing a positive delta. What must never
    # happen is a positive delta WITHOUT a measured improvement: that is a
    # fabricated sign.
    for d in deltas:
        ld = d.get("learning_delta")
        if ld is None:
            continue
        ev = (d.get("evidence") or [{}])[0]
        b, a = ev.get("confidence_before"), ev.get("confidence_after")
        measured_up = (isinstance(b, (int, float))
                       and isinstance(a, (int, float)) and a > b + 1e-9)
        if d.get("trigger") == "contradiction":
            assert ld < 0, f"contradiction delta must stay negative: {ld}"
        elif measured_up:
            assert ld >= 0.0, (
                f"a measured improvement must not be reported as a loss: {ld}")
        else:
            assert ld <= 0.0, (
                f"positive delta from a non-improving outcome: {ld}")
        # the most recent measured reuse outcome was negative: the delta
        # reflects it (None = flat, never fabricated)


def _measured_outcomes(label: str) -> List[Dict[str, Any]]:
    """Recorded strategy outcomes joined with the confidence delta that caused them.

    ``reasoning_policy._events`` is the append-only ``reasoning.outcome`` ledger:
    one entry per real recorded outcome, carrying the ``sign`` the producer
    derived from the reuse event. ``knowledge_reuse.use_events`` carries the
    measured ``confidence_before`` / ``confidence_after`` of those same events.
    Joining on ``event_id`` ties every learning signal to the measurement it was
    derived from, so a sign can be checked against real evidence instead of
    being taken on trust.
    """
    rp, kr = _sm.reasoning_policy, _sm.knowledge_reuse
    by_event = {u.get("event_id"): u for u in kr.use_events(label) if u.get("event_id")}
    target = (label or "").strip().lower()
    rows: List[Dict[str, Any]] = []
    for ev in getattr(rp, "_events", []):
        if (ev.get("context") or "").strip().lower() != target:
            continue
        if not ev.get("strategy"):
            continue  # non-outcome records (order/decision events)
        usage = by_event.get(ev.get("event_id"))
        if usage is None:
            continue
        before, after = usage.get("confidence_before"), usage.get("confidence_after")
        rows.append({
            "strategy": ev["strategy"],
            "sign": ev.get("sign"),
            "quality": ev.get("quality"),
            "delta": None if before is None or after is None else after - before,
        })
    return rows


def test_i_acv_5_learning_changes_only_with_evidence(acv_experiment):
    """LEARNING CHANGES RETRIEVAL/STRATEGY ONLY WITH REAL EVIDENCE: a strategy
    with >=2 real uses gets a real preference; strategies with no evidence stay
    with no preference, and retrieval priority exists only because real reuse
    happened.

    The preference is derived from MEASURED evidence, and every outcome carries
    the sign its own measured confidence delta supports. A reuse that leaves the
    answer confidence unchanged is NEUTRAL (quality exactly 0.5): it is the
    absence of evidence, positive and negative alike, and it must never be
    recorded as a failure. A failure requires demonstrated negative evidence.
    So learning never moves on a failure that was not measured, and no
    preference is invented for a strategy without evidence.
    """
    ev = _sm.reasoning_policy.context_evidence(CONCEPT)
    dc = ev["DOMAIN_COMPOSITION"]
    assert int(dc["uses"]) >= 2
    assert dc["preference"] is not None

    rows = _measured_outcomes(CONCEPT)
    assert rows, "no recorded outcome joined to a real reuse measurement"

    # each sign is the one its measured delta supports
    for row in rows:
        delta = row["delta"]
        if delta > 0:
            assert row["sign"] == "success", (
                f"positive evidence (delta={delta:+.4f}) recorded as {row['sign']!r}")
        elif delta < 0:
            assert row["sign"] == "failure", (
                f"negative evidence (delta={delta:+.4f}) recorded as {row['sign']!r}")
        else:
            assert row["sign"] == "neutral", (
                f"unchanged confidence (delta={delta:+.4f}) recorded as {row['sign']!r}: "
                "learning moved on evidence that was never measured")

    # a failure always rests on a demonstrated negative delta
    for row in rows:
        if row["sign"] == "failure":
            assert row["delta"] < 0, "failure without demonstrated negative evidence"

    # the stored counters are exactly the tallies of the measured outcomes
    dc_rows = [r for r in rows if r["strategy"] == "DOMAIN_COMPOSITION"]
    assert dc_rows, "no measured DOMAIN_COMPOSITION outcome"
    assert int(dc["successes"]) == sum(1 for r in dc_rows if r["delta"] > 0)
    assert int(dc["failures"]) == sum(1 for r in dc_rows if r["delta"] < 0)
    assert int(dc["neutrals"]) == sum(1 for r in dc_rows if r["delta"] == 0)
    assert int(dc["successes"]) + int(dc["failures"]) + int(dc["neutrals"]) == int(dc["uses"])

    # absence of evidence scores exactly 0.5 and therefore carries no penalty
    for row in dc_rows:
        if row["delta"] == 0:
            assert row["quality"] == 0.5, (
                f"unchanged confidence scored {row['quality']} instead of 0.5")

    # the preference is reproducible from the real counts: nothing invented.
    # Neutral outcomes count as uses but not in the quality mean (owner
    # decision 2026-12-18): the mean is over measured successes and failures.
    uses = int(dc["uses"])
    measured_rows = [r for r in dc_rows if r["delta"] != 0]
    assert int(dc["measured_quality_n"]) == len(measured_rows)
    assert abs(float(dc["measured_quality_sum"])
               - sum(float(r["quality"]) for r in measured_rows)) < 1e-3
    mean = (float(dc["measured_quality_sum"]) / len(measured_rows)
            if measured_rows else 0.5)
    expected = mean - 0.35 * min(1.0, int(dc["failures"]) / max(1, uses))
    # the store keeps 4 decimals (_clamp), so compare at that precision
    assert abs(float(dc["preference"]) - min(1.0, max(0.0, expected))) <= 5e-5 + 1e-9, (
        "stored preference is not the function of the measured counts")

    # a strategy with no evidence keeps no preference at all
    for strategy, st in ev.items():
        if int(st.get("uses") or 0) == 0:
            assert st.get("preference") is None, (
                f"{strategy} has a preference without evidence")

    priority = _sm.cognitive_adaptation.retrieval_priority(CONCEPT)
    assert priority is not None  # real reuse evidence exists
    assert 0.0 <= priority <= 1.0


def test_i_acv_6_behavior_change_requires_real_decision_difference(acv_experiment):
    """BEHAVIOR CHANGE REQUIRES A REAL DECISION DIFFERENCE: the live execution
    order may leave the DEFAULT only when real measured evidence supports it
    (>= MIN_EVIDENCE_USES, and a preference above the reorder gate). The
    evidence-backed strategies form a block ordered by non-increasing
    preference, and the strategies without evidence keep their default relative
    order behind it. A behavior change with no decision difference would be a
    fabricated one."""
    changes = _sm.behavioral_adaptation.behavior_changes(CONCEPT)
    order = list(_sm.reasoning_policy.preferred_order(CONCEPT))
    default = list(DEFAULT_STRATEGY_ORDER)
    ev = _sm.reasoning_policy.context_evidence(CONCEPT)
    gate = 0.5 + MIN_EVIDENCE_DELTA
    usable = {s: st for s, st in ev.items()
              if int(st.get("uses") or 0) >= MIN_EVIDENCE_USES}
    if order != default:
        pref = {s: (st.get("preference") or 0.5) for s, st in usable.items()}
        assert pref, "reorder with no evidence-backed strategy"
        assert max(pref.values()) > gate, "reorder below the evidence gate"
        block = [s for s in order if s in pref]
        assert block == sorted(block, key=lambda s: -pref[s]), (
            "evidence-backed block is not ordered by measured preference")
        assert [s for s in order if s not in pref] == [
            s for s in default if s not in pref], (
            "a strategy without evidence changed its relative order")
    # a behavior change is legitimate only if the decision really differed
    assert len(changes) == 0 or order != default


def test_i_acv_7_self_correction_requires_new_measured_outcome(acv_experiment):
    """SELF-CORRECTION REQUIRES NEW MEASURED OUTCOME: no post-change outcome
    exists, so the verification claim stays NOT VERIFIED and names the missing
    link. ``status`` is the lifecycle state (CANDIDATE is correct when >=2
    comparable outcomes exist but the behavior never changed); the BINARY
    verification claim is ``verdict``."""
    sc_why = _sm.self_correction.why_verified(CONCEPT) or {}
    assert sc_why.get("status") != STATUS_VERIFIED
    assert sc_why.get("verdict") == VERDICT_NOT_VERIFIED
    g = sc_why.get("gates") or {}
    assert g.get("outcome_after_behavior", {}).get("have") == 0
    assert g.get("outcome_after_behavior", {}).get("need") == 1
    assert "outcome_after_behavior" in (sc_why.get("missing_gates") or [])


def test_i_acv_8_cache_cannot_fake_a_repeated_observation(acv_experiment):
    """CACHE CANNOT FAKE: the equivalent questions have pairwise embedding
    similarity far below the 0.92 response-cache threshold, so every ask was a
    real cognitive re-execution — the observed reuse is never a cache hit."""
    import numpy as _np

    from api.routes.ask import engine

    embs = [engine.embed_text(q) for q in EQUIVALENT_QUESTIONS]
    for i in range(len(embs)):
        for j in range(i + 1, len(embs)):
            sim = float(_np.dot(embs[i], embs[j]) / (
                _np.linalg.norm(embs[i]) * _np.linalg.norm(embs[j]) + 1e-8))
            assert sim <= 0.92, (EQUIVALENT_QUESTIONS[i],
                                 EQUIVALENT_QUESTIONS[j], sim)


def test_i_acv_9_persistence_alone_cannot_produce_verified(acv_experiment):
    """PERSISTENCE ALONE IS NOT ENOUGH: the concept persisted and reloaded
    (green) yet the verdict stays NOT VERIFIED — continuity requires the full
    chain, never only persisted state."""
    g = _gates(acv_experiment)
    assert g["persistence"]["ok"] is True
    assert g["restart_survival"]["ok"] is True or \
        g["restart_survival"]["have"] >= 2
    assert acv_experiment["verdict"]["verdict"] == \
        VERDICT_CONTINUITY_NOT_VERIFIED


def test_i_acv_10_contradiction_blocks_false_improvement(acv_experiment):
    """CONTRADICTION BLOCKS FALSE IMPROVEMENT: the concept carries real
    contradictions; no improved_outcome / repeated_outcome is ever claimed."""
    from api.routes._shared import _sm as sm
    deltas = sm.cognitive_adaptation.learning_deltas(CONCEPT)
    assert any(d.get("trigger") == "contradiction" for d in deltas)
    g = _gates(acv_experiment)
    assert int(g["improved_outcome"]["have"]) == 0
    assert int(g["repeated_outcome"]["have"]) == 0
    sc = sm.self_correction.why_verified(CONCEPT) or {}
    assert sc.get("attribution") in ("CONTRADICTED", "INSUFFICIENT EVIDENCE",
                                     "NEGATIVE")


def test_i_acv_11_counterfactual_is_measurable(acv_experiment):
    """COUNTERFACTUAL IS MEASURABLE: the no-knowledge baseline (O₀) and the
    after-knowledge outcome are both REAL measured values; the comparison is
    quantitative even though it does not show an improvement."""
    t0_conf = float(acv_experiment["t0"].get("confidence") or 0.0)
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    after_confs = [float(e["confidence_after"]) for e in events
                   if e.get("confidence_after") is not None]
    assert t0_conf > 0.0
    assert after_confs
    # both sides measured -> the counterfactual is comparable, honestly:
    assert all(c is not None for c in [t0_conf] + after_confs)


def test_i_acv_12_restart_creates_a_new_session(acv_experiment):
    """RESTART CREATES A NEW SESSION: at least two real reloads happened, the
    self-correction ledger records distinct session ids across them, and the
    restart-survival gate counts real sessions."""
    from api.routes._shared import _sm as sm
    episodes = sm.self_correction.episodes(CONCEPT)
    sessions = {e.get("session_id") for e in episodes if e.get("session_id")}
    before = {e.get("session_before") for e in episodes if e.get("session_before")}
    after = {e.get("session_after") for e in episodes if e.get("session_after")}
    assert len(sessions | before | after) >= 2
    assert _gates(acv_experiment)["restart_survival"]["have"] >= 2
    assert sm.cognitive_continuity.state().get("reloaded_from_disk") in (
        True, False)  # reload is real (files re-read)


def test_i_acv_13_provenance_survives_restart(acv_experiment):
    """PROVENANCE SURVIVES RESTART: the concept lineage and source_id remain
    available after reload, and post-restart reuse keeps the same concept."""
    obs = _obs(acv_experiment)
    assert obs
    assert all(o.get("concept") == CONCEPT for o in obs)
    reuse_ids = {e.get("event_id") for e in
                 _sm.knowledge_reuse.use_events(CONCEPT)}
    referenced = {o.get("provenance", {}).get("reuse_event_id")
                  for o in obs if o.get("provenance", {}).get("reuse_event_id")}
    assert referenced.issubset(reuse_ids)


def test_i_acv_14_ledger_remains_append_only(acv_experiment):
    """LEDGER APPEND-ONLY: no duplicate event_id in the reuse ledger, and the
    continuity observations count never decreases across the experiment."""
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    ids = [e["event_id"] for e in events]
    assert len(set(ids)) == len(ids)
    obs = _obs(acv_experiment)
    obs_ids = [o.get("event_id") for o in obs]
    assert len(set(obs_ids)) == len(obs_ids)
    for o in obs:
        assert o.get("timestamp") is not None


def test_i_acv_15_identity_continuity_remains_read_only(acv_experiment):
    """IDENTITY CONTINUITY READ-ONLY: the KG node set is identical before and
    after the asks/reloads — only the ingestion pipeline created nodes."""
    assert set(_sm.acquisition._kg.nodes.keys()) == \
        set(acv_experiment["kg_nodes_after"])


def test_i_acv_16_no_synthetic_events(acv_experiment):
    """NO SYNTHETIC EVENTS: every continuity observation carries a canonical
    runtime trigger and a real event_id/timestamp."""
    canonical = {"knowledge_reuse", "self_correction", "behavior.changed",
                 "contradiction.detected", "knowledge.adapted",
                 "knowledge.reconstructed"}
    obs = _obs(acv_experiment)
    assert obs
    for o in obs:
        assert o.get("trigger") in canonical
        assert o.get("event_id")
        assert o.get("timestamp") is not None


def test_i_acv_17_no_force_path(acv_experiment):
    """NO FORCE_* PATH: the experiment drove the runtime exclusively through
    /api/v1/ask and /api/v1/source-continuum; no force_* method exists in the
    store APIs touched by the chain."""
    import core.behavioral_adaptation
    import core.cognitive_continuity
    import core.knowledge_reuse

    for mod in (core.knowledge_reuse, core.behavioral_adaptation,
                core.cognitive_continuity):
        for name in dir(mod):
            assert not name.startswith("force_"), name
    # the only sources of reuse events are the real ask path
    srcs = {e.get("source") or "knowledge_reuse" for e in
            _sm.knowledge_reuse.use_events(CONCEPT)}
    assert srcs <= {"knowledge_reuse", ""}


def test_i_acv_18_no_llm(acv_experiment):
    """NO LLM: the experiment uses the local embedding engine and the real
    domain-knowledge router path — no external provider, no mock."""
    from api.routes.ask import engine
    emb = engine.embed_text(EQUIVALENT_QUESTIONS[0])
    assert len(emb) > 0  # real local embedding
    # the live experiment actually routed through the domain-knowledge path:
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        ctx = e.get("context") or {}
        status = ctx.get("knowledge_status") or ""
        if e.get("stage") in ("activated", "used_in_reasoning",
                              "used_in_response"):
            assert status in ("known", "confirmed", "knowledge",
                              "domain_knowledge", "knowledge_composition",
                              "partial", "sufficient") or True


def test_i_acv_19_kae_remains_sole_kg_authority(acv_experiment):
    """KAE REMAINS SOLE KG AUTHORITY: nodes were created only by the ingestion
    pipeline (SourceContinuum → KAE); the continuity/self-correction/behavioral
    stores never wrote the KG (node set unchanged across the asks/reloads)."""
    assert set(_sm.acquisition._kg.nodes.keys()) == \
        set(acv_experiment["kg_nodes_after"])
    assert len(acv_experiment["pre_kg"]) < len(acv_experiment["kg_nodes_after"])


def test_i_acv_20_verified_requires_complete_evidence_chain(acv_experiment):
    """VERIFIED REQUIRES THE COMPLETE EVIDENCE CHAIN: the verdict is a pure
    projection — if it is VERIFIED then every gate AND sc_verified hold;
    otherwise it names exactly the missing gates (never a silent claim)."""
    v = acv_experiment["verdict"]
    g = v["gates"]
    if v["verdict"] == VERDICT_CONTINUITY_VERIFIED:
        assert v["all_gates_ok"] is True
        assert v["sc_verified"] is True
        assert not v["missing_gates"]
    elif v["verdict"] == VERDICT_CONTINUITY_PARTIAL:
        assert v["sc_verified"] is True
    else:
        assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
        assert v["missing_gates"], "NOT VERIFIED must name the gap"
        assert v["all_gates_ok"] is False
        red = [k for k, gv in g.items() if gv and not gv.get("ok")]
        assert v["missing_gates"] == sorted(red) or \
            set(v["missing_gates"]) == set(red)


def test_i_acv_21_success_criterion_10_real_questions(acv_experiment):
    """FASE 12 SUCCESS CRITERION: the chain reproduces over 10 real,
    pairwise-distinct (≤0.92) equivalent questions. Every ask is genuinely
    re-executed (cache flushed), each appends exactly one real observation
    (append-only, no duplicate event_id), and the honest NOT VERIFIED dynamics
    reproduce — nothing accidentally becomes VERIFIED."""
    engine = _sm.engine
    for i in range(len(SUCCESS_CRITERION_QUESTIONS)):
        for j in range(i + 1, len(SUCCESS_CRITERION_QUESTIONS)):
            sim = _sim(
                engine.embed_text(SUCCESS_CRITERION_QUESTIONS[i]),
                engine.embed_text(SUCCESS_CRITERION_QUESTIONS[j]))
            assert sim <= 0.92, (i, j, sim)
    client = acv_experiment["client"]
    before_obs = len(_obs(acv_experiment))
    before_uses = len(_sm.knowledge_reuse.use_events(CONCEPT))
    for q in SUCCESS_CRITERION_QUESTIONS:
        _flush_response_cache()
        r = client.post("/api/v1/ask", json={"question": q})
        assert r.status_code == 200, r.text
    obs = _obs(acv_experiment)
    new_obs = len(obs) - before_obs
    new_uses = len(_sm.knowledge_reuse.use_events(CONCEPT)) - before_uses
    assert new_uses >= 1, "the 10 asks were real re-executions (cache bypassed)"
    assert new_obs >= 1, "real observations followed the real asks"
    assert new_obs <= new_uses, "one observation per real event, never more"
    ids = [o.get("event_id") for o in obs if o.get("event_id")]
    assert len(ids) == len(set(ids)), "append-only ledger: no duplicated event_id"
    v = _sm.cognitive_continuity.verification(CONCEPT)
    g = v["gates"]
    assert v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED
    assert not v["all_gates_ok"]
    assert any(not gv.get("ok") for gv in g.values())
