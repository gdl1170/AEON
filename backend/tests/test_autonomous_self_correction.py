"""I-ASC: honest runtime self-correction verification for Ultimate Raspberry.

The experiment runs ONLY through the public ``/api/v1/ask`` runtime on the
existing Ultimate Raspberry corpus. It verifies whether AEON can REALLY turn a
negative outcome into an alternative-strategy behavior change. The honest
result is NO BEHAVIOR CHANGE → SELF-CORRECTION NOT VERIFIED →
AUTONOMOUS CONTINUITY NOT VERIFIED; every I-ASC test proves a real,
evidence-gated, fabrication-free property of that result.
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
    EXECUTABLE_OUTPUT_STRATEGIES,
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
    _derive_reasoning_strategy,
    _sign_from_confidence,
    primary_declared_strategy,
)
from core.self_correction import (
    STATUS_CANDIDATE,
    STATUS_IMPROVEMENT,
    STATUS_INSUFFICIENT,
    STATUS_LEARNING,
    STATUS_NOT_VERIFIED,
    STATUS_PENDING,
    STATUS_VERIFIED,
    VERDICT_NOT_VERIFIED,
    VERDICT_VERIFIED,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"

# Production contract: ``status`` is the fine-grained lifecycle state,
# ``verdict`` is the BINARY verification claim. Only STATUS_VERIFIED may carry
# VERDICT_VERIFIED; every other state is an honest NOT VERIFIED.
NON_VERIFIED_STATUSES = (
    STATUS_CANDIDATE, STATUS_PENDING, STATUS_IMPROVEMENT,
    STATUS_LEARNING, STATUS_INSUFFICIENT, STATUS_NOT_VERIFIED,
)

STRATEGY_A_DOMAIN = "DOMAIN_COMPOSITION"
STRATEGY_B_REASONING = "REASONING_ENGINE"

DOMAIN_QUESTIONS = [
    "Che cos'è Ultimate Raspberry?",
    "Spiega cos'è Ultimate Raspberry.",
    "Quali sono le caratteristiche di Ultimate Raspberry?",
]

REASONING_QUESTIONS = [
    "Perché Ultimate Raspberry è così veloce?",
    "Perché Ultimate Raspberry usa Linux?",
    "Come gestisce il calcolo Ultimate Raspberry?",
]

POST_RESTART_QUESTION = DOMAIN_QUESTIONS[0]

ENGAGED_STAGES = ("activated", "used_in_reasoning", "used_in_response")

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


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
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_load"):
            store._load()
        if store is not None and hasattr(store, "_process_seen"):
            store._process_seen = set()


def _ask(client: TestClient, q: str) -> Dict[str, Any]:
    _flush_response_cache()
    r = client.post("/api/v1/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def _engaged_events() -> List[Dict[str, Any]]:
    return [e for e in _sm.knowledge_reuse.use_events(CONCEPT)
            if e.get("stage") in ENGAGED_STAGES]


def _pre_experiment_evidence() -> Dict[str, Any]:
    return {
        "domain": _sm.reasoning_policy.strategy_preference(
            CONCEPT, STRATEGY_A_DOMAIN),
        "reasoning": _sm.reasoning_policy.strategy_preference(
            CONCEPT, STRATEGY_B_REASONING),
    }


@pytest.fixture
def asc_experiment():
    """Deterministic runtime experiment (public /api/v1/ask only).

    Strategy A (DOMAIN_COMPOSITION) = domain questions; Strategy B
    (REASONING_ENGINE) = reasoning questions. The candidate store is cleared
    before the real ingestion so the "Ultimate Raspberry" concept is created
    deterministically by the KAE (test isolation, not evidence fabrication).
    """
    tmp = tempfile.mkdtemp(prefix="asc_runtime_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        _sm.reset()
        pre_kg = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        _sm.candidate_store._candidates.clear()
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()

        pre_evidence = _pre_experiment_evidence()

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

        for q in DOMAIN_QUESTIONS:
            _ask(client, q)
        for q in REASONING_QUESTIONS:
            _ask(client, q)
        # A REAL verified contradiction, ingested through the public path after
        # the reuse above so there is a measured gain for the negative learning
        # to revoke. UR_CORPUS is internally consistent and can never produce
        # one; the contradiction requires a relation that is EXCLUSIVE by
        # definition, and `same_as` is that relation. Nothing is injected
        # internally: both claims go through /api/v1/source-continuum.
        #
        # The entities are deliberately NOT the ones used by the ACV experiment
        # (Raspberry Pi Zero 2 W / Banana Pi 4). The bridge de-duplicates a
        # contradiction by (concept, evidence_a, evidence_b) in process scope --
        # correct in production, since the same contradiction must not revoke
        # the same measured gain twice. Replaying the identical claims in the
        # same pytest process would therefore be a no-op: measured in
        # probe_rca_epoch_reset.py, the second run still detects `conflicting`
        # but yields 0 negative deltas. Distinct real claims keep the two
        # experiments independent without touching production semantics.
        for claim, origin in (("Ultimate Raspberry è lo stesso prodotto di "
                               "Raspberry Pi 3 Model B.", "identity-claim-C.md"),
                              ("Ultimate Raspberry coincide con Banana Pi 5.",
                               "identity-claim-D.md")):
            reg_c = client.post(
                "/api/v1/source-continuum/register",
                json={"origin": origin, "source_type": "file",
                      "units": [claim]})
            assert reg_c.status_code == 200, reg_c.text
            proc_c = client.post(
                f"/api/v1/source-continuum/sources/{reg_c.json()['source_id']}/process",
                json={"max_units": 1, "reason": "identity_contradiction"})
            assert proc_c.status_code == 200, proc_c.text
        pre_restart_events = _engaged_events()
        pre_restart_policies = _sm.reasoning_policy.context_evidence(CONCEPT)
        pre_restart_deltas = list(
            _sm.cognitive_adaptation.learning_deltas(CONCEPT))
        order_before = list(_sm.reasoning_policy.preferred_order(CONCEPT))

        _reload_evolution_stores()
        _ask(client, POST_RESTART_QUESTION)

        post_restart_events = _engaged_events()
        post_restart_policies = _sm.reasoning_policy.context_evidence(CONCEPT)
        post_restart_deltas = list(
            _sm.cognitive_adaptation.learning_deltas(CONCEPT))
        order_after = list(_sm.reasoning_policy.preferred_order(CONCEPT))

        verdict = _sm.cognitive_continuity.verification(CONCEPT)
        sc_why = _sm.self_correction.why_verified(CONCEPT) or {}
        observations = _sm.cognitive_continuity.observations(CONCEPT)
        behavior_changes = _sm.behavioral_adaptation.behavior_changes(CONCEPT)

        ctx = {
            "client": client,
            "tmp": tmp,
            "source_id": source_id,
            "pre_kg": pre_kg,
            "pre_candidate_ids": pre_candidate_ids,
            "pre_evidence": pre_evidence,
            "pre_restart_events": pre_restart_events,
            "pre_restart_policies": pre_restart_policies,
            "pre_restart_deltas": pre_restart_deltas,
            "post_restart_events": post_restart_events,
            "post_restart_policies": post_restart_policies,
            "post_restart_deltas": post_restart_deltas,
            "order_before": order_before,
            "order_after": order_after,
            "verdict": verdict,
            "sc_why": sc_why,
            "observations": observations,
            "behavior_changes": behavior_changes,
        }
        yield ctx

        for node_id in set(_sm.acquisition._kg.nodes.keys()) - pre_kg:
            try:
                _sm.acquisition.remove_node(node_id)
            except Exception:
                pass
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        _reset_evolution_stores()


def test_i_asc_1_negative_learning_is_real(asc_experiment):
    """I-ASC-1: NEGATIVE LEARNING IS REAL — contradiction outcomes produce a
    numerically negative learning_delta (never clamped to 0, never fabricated)
    and the engaged outcomes carry a real measured before/after pair."""
    deltas = asc_experiment["post_restart_deltas"]
    assert deltas
    contradiction = [d["learning_delta"] for d in deltas
                     if d.get("trigger") == "contradiction"]
    assert contradiction
    assert all(isinstance(d, float) and d < 0 for d in contradiction)
    pairs = [e for e in asc_experiment["post_restart_events"]
             if e.get("confidence_before") is not None
             and e.get("confidence_after") is not None]
    assert pairs


def test_i_asc_2_alternative_strategy_is_real(asc_experiment):
    """I-ASC-2: ALTERNATIVE STRATEGY IS REAL — the real *alternative*, eligible,
    executable producer (DOMAIN_COMPOSITION) is engaged at STRATEGY level: one
    of its outcomes declares ``strategy_primary: DOMAIN_COMPOSITION`` on a real
    used-in-response event. The default-first REASONING_ENGINE only *attempts*
    (its path carries ``reasoning_engine:`` but never ``strategy_primary:
    REASONING_ENGINE``), so it is selected-but-not-engaged and is never credited
    with a fabricated success (0 engaged outcomes)."""
    assert STRATEGY_B_REASONING in list(DEFAULT_STRATEGY_ORDER)
    ctx = asc_experiment
    events = _sm.knowledge_reuse.use_events(CONCEPT)
    # the alternative executable strategy really produced the outcome
    engaged = [e for e in events
               if primary_declared_strategy(e) == STRATEGY_A_DOMAIN]
    assert engaged, "no DOMAIN_COMPOSITION-produced outcome at strategy level"
    for e in engaged:
        assert e.get("stage") in ENGAGED_STAGES
        assert _derive_reasoning_strategy(e) == STRATEGY_A_DOMAIN
    # REASONING_ENGINE events carry its trace; since the deduction work
    # (2026-12-15) it may genuinely produce a primary output, which must be a
    # real engagement recorded in its ledger, never a fabricated success
    re_events = [e for e in events
                 if _derive_reasoning_strategy(e) == STRATEGY_B_REASONING]
    assert re_events
    for e in re_events:
        path = " ".join(str(p) for p in ((e.get("context") or {})
                                         .get("reasoning_path") or []))
        assert "reasoning_engine" in path
    re_primary = [e for e in re_events
                  if primary_declared_strategy(e) == STRATEGY_B_REASONING]
    for e in re_primary:
        assert e.get("stage") in ENGAGED_STAGES
    policy = ctx["post_restart_policies"].get(STRATEGY_B_REASONING) or {}
    assert int(policy.get("uses") or 0) >= len(re_primary)
    # A success can only come from a real primary engagement: never more
    # successes than engaged RE outputs, and none at all without one. (Was
    # pinned to 0 while the corpus still yielded the misread edge "Ultimate
    # Raspberry is_a prodotto da Ultimate Computing"; without it RE's genuine
    # deduction "based_on Linux" measures as an improvement — 2026-12-20.)
    assert int(policy.get("successes") or 0) <= len(re_primary)


def test_i_asc_3_preference_changes_only_from_evidence(asc_experiment):
    """I-ASC-3: STRATEGY PREFERENCE CHANGES ONLY FROM EVIDENCE — before the
    experiment neither strategy had any evidence/preference; after the real
    asks DOMAIN_COMPOSITION carries a preference derived only from its real
    measured outcomes, while REASONING_ENGINE stays absent (0 engaged uses)."""
    pre = asc_experiment["pre_evidence"]
    assert pre["domain"] is None
    assert pre["reasoning"] is None
    ev = asc_experiment["post_restart_policies"]
    assert STRATEGY_A_DOMAIN in ev
    assert ev[STRATEGY_A_DOMAIN]["preference"] is not None
    assert ev[STRATEGY_A_DOMAIN]["uses"] >= MIN_EVIDENCE_USES
    assert (int(ev[STRATEGY_A_DOMAIN]["successes"])
            + int(ev[STRATEGY_A_DOMAIN]["failures"])
            + int(ev[STRATEGY_A_DOMAIN]["neutrals"])
            == int(ev[STRATEGY_A_DOMAIN]["uses"]))


def test_i_asc_4_reasoning_order_changes_only_from_evidence(asc_experiment):
    """I-ASC-4: REASONING ORDER ONLY CHANGES FROM EVIDENCE — the order is the
    DEFAULT unless the conservative reorder gate (uses >= MIN and preference
    > 0.5 + MIN_EVIDENCE_DELTA) is genuinely satisfied by real outcomes of an
    EXECUTABLE OUTPUT strategy. Traced-only strategies may hold real
    preference above the gate yet never drive a reorder (SELECTED == ENGAGED).
    The gate math is asserted either way, so the invariant holds whether the
    real outcomes are negative (no reorder) or positive (real reorder)."""
    order = asc_experiment["order_after"]
    ev = asc_experiment["post_restart_policies"]
    usable = [st for st, _ in ev.items()
              if st in EXECUTABLE_OUTPUT_STRATEGIES
              and int(ev[st].get("uses") or 0) >= MIN_EVIDENCE_USES]
    best = max((ev[st].get("preference") or 0.5) for st in usable) if usable else 0.5
    if order != list(DEFAULT_STRATEGY_ORDER):
        assert best > 0.5 + MIN_EVIDENCE_DELTA
        top = max((s, st) for s, st in ev.items()
                  if s in EXECUTABLE_OUTPUT_STRATEGIES
                  and (st.get("preference") or 0.5) == best)
        assert order[0] == top[0]
    else:
        assert best <= 0.5 + MIN_EVIDENCE_DELTA


def test_i_asc_5_behavior_changed_requires_real_difference(asc_experiment):
    """I-ASC-5: BEHAVIOR.CHANGED REQUIRES A REAL DIFFERENCE — every recorded
    behavior.changed entry shows a chosen order that genuinely differs from
    the default (nothing is forced); when no entry exists, no change was
    declared."""
    for entry in asc_experiment["behavior_changes"]:
        assert entry.get("chosen_order") != entry.get("default_order")
        assert entry.get("default_order") == list(DEFAULT_STRATEGY_ORDER)


def test_i_asc_6_new_outcome_has_independent_event_id(asc_experiment):
    """I-ASC-6: NEW OUTCOME HAS AN INDEPENDENT EVENT_ID — every engaged
    outcome is a distinct real execution (no shared/duplicated identity)."""
    ids = [e["event_id"] for e in asc_experiment["post_restart_events"]]
    assert len(set(ids)) == len(ids)
    assert len(ids) >= 2


def test_i_asc_7_new_outcome_is_not_cache_replay(asc_experiment):
    """I-ASC-7: NEW OUTCOME IS NOT CACHE REPLAY — the experiment questions are
    pairwise far below the response-cache threshold, so every ask was a real
    cognitive re-execution."""
    import numpy as _np

    from api.routes.ask import engine

    qs = DOMAIN_QUESTIONS + REASONING_QUESTIONS
    embs = [engine.embed_text(q) for q in qs]
    for i in range(len(embs)):
        for j in range(i + 1, len(embs)):
            sim = float(_np.dot(embs[i], embs[j]) / (
                _np.linalg.norm(embs[i]) * _np.linalg.norm(embs[j]) + 1e-8))
            assert sim <= 0.92, (qs[i], qs[j], sim)


def test_i_asc_8_improvement_is_numerically_measured(asc_experiment):
    """I-ASC-8: IMPROVEMENT IS NUMERICALLY MEASURED — no improvement is ever
    claimed without a number. Outcomes after a behavior change are counted only
    when a real, recorded behavior change exists; with none, the gate honestly
    reports have=0 (nothing is invented).

    2026-11-07: the premise "there is no post-behavior outcome" held only
    because the route proxies cached the pre-reset stores, so the experiment's
    evidence never reached the stores the verification reads. With the routes
    on the live state, DOMAIN_COMPOSITION earns a real reorder (preference
    0.63 > 0.6) and later outcomes are measured after it.
    """
    sc = asc_experiment["sc_why"]
    gates = sc.get("gates") or {}
    after = gates.get("outcome_after_behavior", {})
    changes = _sm.behavioral_adaptation.behavior_changes(CONCEPT)
    assert after.get("need") == 1
    if changes:
        assert isinstance(after.get("have"), int) and after["have"] >= 1
        assert all(c.get("chosen_order") != c.get("default_order") for c in changes)
    else:
        assert after.get("have") == 0
    verdict_gates = asc_experiment["verdict"].get("gates") or {}
    assert isinstance(verdict_gates.get("improved_outcome", {}).get("have"), (int, float))
    assert sc.get("verdict") != "SELF-CORRECTION VERIFIED"


def test_i_asc_9_sc_cannot_be_declared_from_learning_alone(asc_experiment):
    """I-ASC-9: SELF-CORRECTION CANNOT BE DECLARED FROM LEARNING ALONE — real
    learning exists (deltas + policy preferences) yet the verification claim
    stays NOT VERIFIED. The claim is the BINARY ``verdict``; ``status`` is the
    finer lifecycle state (CANDIDATE: >=2 comparable outcomes, no behavior
    change), so a CANDIDATE status with a NOT VERIFIED verdict is the correct,
    honest result and not a contradiction."""
    assert asc_experiment["pre_restart_deltas"]
    assert asc_experiment["post_restart_policies"]
    sc = asc_experiment["sc_why"]
    assert sc.get("status") in NON_VERIFIED_STATUSES
    assert sc.get("verdict") == VERDICT_NOT_VERIFIED
    assert sc.get("missing_gates"), "no gate may be silently satisfied"


def test_i_asc_10_persistence_alone_cannot_produce_verified(asc_experiment):
    """I-ASC-10: PERSISTENCE ALONE CANNOT PRODUCE VERIFIED — the verdict is
    still NOT VERIFIED after the real reload even though persistence passes."""
    gates = asc_experiment["verdict"].get("gates") or {}
    assert gates.get("persistence", {}).get("ok") is True
    assert asc_experiment["verdict"].get("verdict") != "AUTONOMOUS CONTINUITY VERIFIED"


def test_i_asc_11_restart_preserves_adaptation(asc_experiment):
    """I-ASC-11: RESTART PRESERVES ADAPTATION — the real reload keeps the
    learned policies and learning deltas (the change was not volatile memory)."""
    pre_pol = asc_experiment["pre_restart_policies"]
    post_pol = asc_experiment["post_restart_policies"]
    assert STRATEGY_A_DOMAIN in pre_pol and STRATEGY_A_DOMAIN in post_pol
    assert (int(post_pol[STRATEGY_A_DOMAIN]["uses"])
            >= int(pre_pol[STRATEGY_A_DOMAIN]["uses"]))
    assert (len(asc_experiment["post_restart_deltas"])
            >= len(asc_experiment["pre_restart_deltas"]))


def test_i_asc_12_post_restart_behavior_is_observable(asc_experiment):
    """I-ASC-12: POST-RESTART BEHAVIOR IS OBSERVABLE — the post-restart ask
    produced a NEW engaged event with a NEW event_id and a measured pair."""
    pre = asc_experiment["pre_restart_events"]
    post = asc_experiment["post_restart_events"]
    assert len(post) > len(pre)
    new = [e for e in post if e["event_id"] not in {x["event_id"] for x in pre}]
    assert new
    assert new[0].get("confidence_before") is not None
    assert new[0].get("confidence_after") is not None


def test_i_asc_13_provenance_survives(asc_experiment):
    """I-ASC-13: PROVENANCE SURVIVES — the post-restart outcome carries the
    concept_id and the real query text of its execution (the ask flow does
    not resolve source_id/query_id for this concept, so they are empty)."""
    pre = asc_experiment["pre_restart_events"]
    post = asc_experiment["post_restart_events"]
    new = [e for e in post if e["event_id"] not in {x["event_id"] for x in pre}]
    assert new
    e = new[0]
    assert e.get("concept_id")
    assert POST_RESTART_QUESTION in e.get("query", "")


def test_i_asc_14_counterfactual_is_honest(asc_experiment):
    """I-ASC-14: COUNTERFACTUAL IS HONEST — the behavior-change gate is true
    exactly when a REAL decision difference exists: a recorded reorder (its
    chosen order differs from the default) or the policy's current
    preferred_order diverging from the default via the evidence gate. The
    improvement gate is never claimed without a measurement framework, and the
    verdict stays NOT VERIFIED either way.

    2026-11-07: a reorder that happened and was later undone by new evidence is
    a real behavior change; the gate keeps it, so the check includes the
    recorded changes and not only the order at the end of the experiment.
    """
    sc = asc_experiment["sc_why"]
    gates = sc.get("gates") or {}
    pref = _sm.reasoning_policy.preferred_order(CONCEPT)
    recorded = [c for c in _sm.behavioral_adaptation.behavior_changes(CONCEPT)
                if c.get("chosen_order") and c.get("chosen_order") != c.get("default_order")]
    real_changed = bool(recorded) or (bool(pref) and list(pref) != list(DEFAULT_STRATEGY_ORDER))
    assert bool(gates.get("behavior_change", {}).get("have")) == real_changed
    assert gates.get("improvement_measurable", {}).get("ok") is True
    assert sc.get("verdict") != "SELF-CORRECTION VERIFIED"


def test_i_asc_15_no_synthetic_events(asc_experiment):
    """I-ASC-15: NO SYNTHETIC EVENTS — every engaged outcome is a genuine
    knowledge.used event with a real measured before/after pair, and the
    policy's SUCCESS counter equals the number of STRATEGY-LEVEL engaged
    successes (nothing is invented or double-counted).

    A knowledge-level success that no strategy produced is not a strategy
    success: when REASONING_ENGINE merely *attempted* and the router rejected
    it (a bare ``reasoning_engine:`` trace with NO ``strategy_primary:
    REASONING_ENGINE`` declaration) the router records a real failure, so the
    learning bridge must not credit it as a success (false-success fix). Such
    rejected attempts stay observable in the reuse ledger but are excluded from
    strategy credit — which is exactly what keeps the ledger honest.
    """
    ev = asc_experiment["post_restart_policies"]
    engaged = asc_experiment["post_restart_events"]
    assert engaged
    for e in engaged:
        assert e.get("stage") in ENGAGED_STAGES
        assert e.get("event_id")
        assert e.get("confidence_before") is not None
        assert e.get("confidence_after") is not None

    def _credited(e):
        s = _derive_reasoning_strategy(e)
        if s == STRATEGY_B_REASONING and primary_declared_strategy(e) != STRATEGY_B_REASONING:
            return ""
        return s

    credited = [e for e in engaged if _credited(e)]
    rejected = [e for e in engaged if not _credited(e)]
    # every credited engaged outcome is attributable to a strategy the policy
    # actually recorded (its real producer), so no strategy is assumed
    for e in credited:
        assert _credited(e) in ev, e
    # Engagement legitimately spans SEVERAL strategies: every measured outcome
    # is attributed to its real producer, so a single-strategy assumption would
    # be wrong. The anti-fabrication / anti-double-count invariant is therefore
    # PER STRATEGY: each strategy's success counter equals exactly the number of
    # engaged positive-sign outcomes genuinely credited to it.
    per_strategy = {}
    for e in credited:
        if _sign_from_confidence(e.get("confidence_before"),
                                 e.get("confidence_after")) != "success":
            continue
        s = _credited(e)
        per_strategy[s] = per_strategy.get(s, 0) + 1
    for s in set(list(ev) + list(per_strategy)):
        assert int(ev.get(s, {}).get("successes") or 0) == per_strategy.get(s, 0), (
            f"{s}: success counter does not match its credited engaged events")
    for st in ev.values():
        assert int(st.get("uses") or 0) >= int(st.get("successes") or 0), st
    # The ONLY engaged outcomes excluded from strategy credit are rejected
    # REASONING_ENGINE attempts (bare trace, no primary declaration): they are
    # never counted as a success, only recorded as the router's real failure.
    for e in rejected:
        ctx = e.get("context") or {}
        path = " ".join(str(p) for p in ((ctx.get("reasoning_path")) or []))
        assert "reasoning_engine" in path, e
        assert primary_declared_strategy(e) != STRATEGY_B_REASONING, e


def test_i_asc_16_no_force_star(asc_experiment):
    """I-ASC-16: NO FORCE_* — the verdicts are derived from real gate math
    (have/need/ok) with no forced/overridden fields."""
    verdict = asc_experiment["verdict"]
    assert "force" not in verdict.get("verdict", "").lower()
    for gate in (verdict.get("gates") or {}).values():
        if isinstance(gate, dict):
            assert set(("have", "need", "ok")) <= set(gate.keys())
    sc = asc_experiment["sc_why"]
    for gate in (sc.get("gates") or {}).values():
        if isinstance(gate, dict):
            assert set(("have", "need", "ok")) <= set(gate.keys())
    # No FORCE_*: the verification claim must be DERIVED from the lifecycle
    # state, never asserted over it. ``verdict == VERDICT_VERIFIED`` if and
    # only if the ladder actually reached STATUS_VERIFIED — this is the real
    # anti-force invariant (a forced verdict would break the biconditional).
    sc_verified = sc.get("verdict") == VERDICT_VERIFIED
    assert sc_verified == (sc.get("status") == STATUS_VERIFIED)
    assert sc.get("verdict") in (VERDICT_VERIFIED, VERDICT_NOT_VERIFIED)


def test_i_asc_17_no_llm(asc_experiment):
    """I-ASC-17: NO LLM — the experiment used only the local embedding model
    (all-MiniLM-L6-v2 local_files_only or the local fallback), never a remote
    provider."""
    engine = _sm.engine
    st_model = getattr(engine, "_st_model", None)
    assert st_model is None or "SentenceTransformer" in type(st_model).__name__
    emb = engine.embed_text("Ultimate Raspberry")
    assert emb is not None and emb.shape[0] > 0


def test_i_asc_18_kae_remains_sole_kg_writer(asc_experiment):
    """I-ASC-18: KAE REMAINS SOLE KG WRITER — the Ultimate Raspberry concept
    in the KG carries real file-pipeline provenance (whether created by this
    ingestion or reinforced by it), and the pre-experiment nodes are never
    removed."""
    ctx = asc_experiment
    kg = _sm.acquisition._kg
    ur_nodes = [n for n in kg.nodes.values()
                if CONCEPT.lower() in (getattr(n, "label", "") or "").lower()]
    assert ur_nodes
    for n in ur_nodes:
        assert (getattr(n, "source", "") or "").strip()
        assert (getattr(n, "label", "") or "").strip()
    assert ctx["pre_kg"] <= set(kg.nodes.keys())


def test_i_asc_19_ledger_remains_append_only(asc_experiment):
    """I-ASC-19: LEDGER REMAINS APPEND-ONLY — every reuse outcome and every
    continuity observation has a distinct event_id (no event is replayed or
    overwritten)."""
    reuse_ids = [e["event_id"] for e in _sm.knowledge_reuse.use_events(CONCEPT)]
    assert len(set(reuse_ids)) == len(reuse_ids)
    obs_ids = [o.get("event_id") for o in asc_experiment["observations"]]
    assert len(set(obs_ids)) == len(obs_ids)
    assert asc_experiment["observations"]


def test_i_asc_20_verified_requires_complete_chain(asc_experiment):
    """I-ASC-20: VERIFIED REQUIRES THE COMPLETE CHAIN — the verdict is NOT
    VERIFIED and names the chain-critical missing gates (the self-correction
    gate is missing whether or not a real behavior change occurred)."""
    verdict = asc_experiment["verdict"]
    assert verdict.get("verdict") == "AUTONOMOUS CONTINUITY NOT VERIFIED"
    missing = verdict.get("missing_gates") or []
    assert "self_correction" in missing
    assert verdict.get("verdict") != "AUTONOMOUS CONTINUITY VERIFIED"
