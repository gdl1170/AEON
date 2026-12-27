"""Longitudinal strategy adaptation tests (LSA-01..LSA-20).

Verifies that AEON can complete the full loop:
    REAL EXPERIENCE → STRATEGY ATTRIBUTION → LEARNING → STRATEGY EVIDENCE
    → POLICY CHANGE → NEXT EXECUTION → POST-CHANGE OUTCOME → IMPROVEMENT

using exclusively real runtime requests.
"""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
)
from core.knowledge_reuse import STAGE_USED_IN_RESPONSE

client = TestClient(main.app)


def _clear_runtime() -> None:
    from core.state_manager import get_state
    state = get_state()
    state.knowledge_reuse._events.clear()
    state.knowledge_reuse._outcomes.clear()
    state.knowledge_reuse._baselines.clear()
    state.cognitive_adaptation._adaptations.clear()
    state.cognitive_adaptation._learning_deltas.clear()
    state.reasoning_policy._policies.clear()
    state.reasoning_policy._decisions.clear()
    state.behavioral_adaptation._behavior_changes.clear()
    state.behavioral_adaptation._meta.clear()
    state._learning_bridge_seen = set()
    if hasattr(state.cognitive_router, '_resolved_kg_nodes'):
        state.cognitive_router._resolved_kg_nodes = []
    if hasattr(state.cognitive_router, '_resolved_concepts'):
        state.cognitive_router._resolved_concepts = []
    if hasattr(state.cognitive_router, '_resolved_entities'):
        state.cognitive_router._resolved_entities = []
    if hasattr(state, 'file_parser'):
        state.file_parser.files.clear()
        state.file_parser._name_index.clear()
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _upload_knowledge(text: str, filename: str = "lsa_knowledge.txt"):
    resp = client.post(
        "/api/v1/files/upload",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
        data={"save_to_disk": "false"},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.text}"
    return resp.json()


def _ask(q: str):
    resp = client.post("/api/v1/ask", json={"question": q})
    assert resp.status_code == 200, f"Ask failed: {resp.text}"
    return resp.json()


def _strategy_from_path(reasoning_path):
    joined = " ".join(str(p) for p in (reasoning_path or []))
    if "reasoning_module_deduce" in joined:
        return "MEMORY_DEDUCTION"
    if "reasoning_engine" in joined:
        return "REASONING_ENGINE"
    return "OTHER"


def _events_for_query(store, q_prefix: str):
    return [e for e in store._events if e.get("query", "").startswith(q_prefix[:30])]


def _policy_snapshot(policy_store) -> dict:
    return {k: dict(v) for k, v in policy_store._policies.items()}


# LSA-01: real runtime produces strategy attribution
def test_lsa_01_real_runtime_produces_strategy_attribution():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    _result = _ask("What is Athens?")
    events = _events_for_query(_sm.knowledge_reuse, "What is Athens")
    assert events, "no knowledge.used events produced"

    for e in events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        strategy = _strategy_from_path(rpath)
        assert strategy in ("REASONING_ENGINE", "MEMORY_DEDUCTION", "GRAPH_CONCEPT",
                            "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL", "DOMAIN_COMPOSITION"), \
            f"invalid strategy: {strategy}"


# LSA-02: strategy evidence accumulates naturally
def test_lsa_02_strategy_evidence_accumulates_naturally():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    _ask("What is Athens?")
    _ask("Tell me about Athens.")

    policy = _sm.reasoning_policy
    # Read through the store's own reader. The policy keys are the LOWERCASE
    # canonical context ("athens|DOMAIN_COMPOSITION", normalised at the single
    # write choke-point), so the old raw scan for the substring "Athens" in
    # ``_policies`` could not match anything even though the evidence existed
    # (measured 2026-11-14: uses == 2 under "athens").
    athens_entries = list(policy.context_evidence("Athens").values())
    assert athens_entries, "no strategy evidence accumulated for Athens"
    assert all(v.get("context") == "athens" for v in athens_entries)
    total_uses = sum(int(v.get("uses") or 0) for v in athens_entries)
    assert total_uses >= 2, "insufficient strategy evidence"
    # an unrelated context has none: the reader is not matching everything
    assert policy.context_evidence("Sparta") == {}


# LSA-03: learning references real events
def test_lsa_03_learning_references_real_events():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    _ask("What is Athens?")
    time.sleep(0.1)

    deltas = []
    for ld_list in _sm.cognitive_adaptation._learning_deltas.values():
        for ld in ld_list:
            if isinstance(ld, dict):
                deltas.append(ld)

    assert deltas, "no learning deltas produced"
    for ld in deltas:
        evidence = ld.get("evidence", [])
        assert evidence, "learning delta missing evidence"
        for ev in evidence:
            assert ev.get("event_id"), "learning delta evidence missing event_id"


# LSA-04: policy remains unchanged below gate
def test_lsa_04_policy_unchanged_below_gate():
    _clear_runtime()
    _upload_knowledge("Paris is the capital of France.")
    time.sleep(0.2)

    _policy_before = _policy_snapshot(_sm.reasoning_policy)
    _ask("What is Paris?")
    policy_after = _policy_snapshot(_sm.reasoning_policy)

    # With only 1 use, policy should not reorder
    for k, v in policy_after.items():
        uses = int(v.get("uses") or 0)
        pref = float(v.get("preference") or 0.5)
        if uses >= MIN_EVIDENCE_USES:
            assert pref <= 0.5 + MIN_EVIDENCE_DELTA, \
                f"policy changed with insufficient evidence: {k} uses={uses} pref={pref}"


# LSA-05: policy changes only after genuine evidence
def test_lsa_05_policy_changes_only_after_genuine_evidence():
    _clear_runtime()
    _upload_knowledge("Rome is the capital of Italy.")
    time.sleep(0.2)

    _ask("What is Rome?")
    _ask("Tell me about Rome.")

    plan = _sm.cognitive_router._reasoning_plan("Rome")
    # With only 2 uses for one strategy, check if preference gap is enough
    # The default order should remain unless evidence is strong enough
    # Read through the store's reader: keys are the lowercase canonical context,
    # so the old raw scan for "Rome" never entered the loop and this test
    # asserted nothing (same defect as LSA-02, measured 2026-11-14).
    rome_entries = _sm.reasoning_policy.context_evidence("Rome")
    assert rome_entries, "no strategy evidence accumulated for Rome"
    for k, v in rome_entries.items():
        uses = int(v.get("uses") or 0)
        pref = float(v.get("preference") or 0.5)
        if uses >= MIN_EVIDENCE_USES:
            assert pref > 0.5 + MIN_EVIDENCE_DELTA or plan["changed"] is False, \
                "policy changed without genuine evidence gap"
    # and the converse: a changed plan needs a strategy that cleared the gate
    if plan["changed"]:
        assert any(
            int(v.get("uses") or 0) >= MIN_EVIDENCE_USES
            and float(v.get("preference") or 0.5) > 0.5 + MIN_EVIDENCE_DELTA
            for v in rome_entries.values()), "plan changed without qualifying evidence"


# LSA-06: changed policy reaches reasoning plan
def test_lsa_06_changed_policy_reaches_reasoning_plan():
    _clear_runtime()
    _upload_knowledge("London is the capital of UK.")
    time.sleep(0.2)

    _ask("What is London?")
    _ask("Tell me about London.")
    _ask("Describe London.")

    plan = _sm.cognitive_router._reasoning_plan("London")
    policy = _sm.reasoning_policy
    london_evidence = policy.context_evidence("London")

    if london_evidence:
        usable = {s: st for s, st in london_evidence.items()
                  if int(st.get("uses") or 0) >= MIN_EVIDENCE_USES}
        if usable:
            pref = {s: (st.get("preference") or 0.5) for s, st in usable.items()}
            best = max(pref.items(), key=lambda kv: kv[1])
            if best[1] > 0.5 + MIN_EVIDENCE_DELTA:
                assert plan["changed"] is True, "policy evidence not reflected in reasoning plan"
                assert plan["chosen"] != plan["default"], "reasoning plan not changed despite policy change"


# LSA-07: reasoning plan reaches executor
def test_lsa_07_reasoning_plan_reaches_executor():
    _clear_runtime()
    _upload_knowledge("Madrid is the capital of Spain.")
    time.sleep(0.2)

    _ask("What is Madrid?")

    plan = _sm.cognitive_router._reasoning_plan("Madrid")
    chosen = plan.get("chosen", [])
    output_strategies = [s for s in chosen if s in ("REASONING_ENGINE", "MEMORY_DEDUCTION")]

    # The executor should try strategies from the plan
    assert output_strategies, "no executable strategies in plan"
    assert output_strategies[0] in ("REASONING_ENGINE", "MEMORY_DEDUCTION"), \
        "first executable strategy is invalid"


# LSA-08: actual strategy equals planned strategy
def test_lsa_08_actual_strategy_equals_planned():
    _clear_runtime()
    _upload_knowledge("Tokyo is the capital of Japan.")
    time.sleep(0.2)

    _ask("What is Tokyo?")

    plan = _sm.cognitive_router._reasoning_plan("Tokyo")
    events = _events_for_query(_sm.knowledge_reuse, "What is Tokyo")

    planned_strategies = [s for s in plan.get("chosen", [])
                          if s in ("REASONING_ENGINE", "MEMORY_DEDUCTION")]

    for e in events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        actual = _strategy_from_path(rpath)
        if actual in ("REASONING_ENGINE", "MEMORY_DEDUCTION"):
            assert actual in planned_strategies, \
                f"actual strategy {actual} not in planned strategies {planned_strategies}"


# LSA-09: post-change outcome is real
def test_lsa_09_post_change_outcome_is_real():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    _ask("What is Athens?")
    _ask("Tell me about Athens.")

    events_before = len(_sm.knowledge_reuse._events)
    _ask("Describe Athens.")
    events_after = len(_sm.knowledge_reuse._events)

    new_events = events_after - events_before
    assert new_events > 0, "no new events after third query"

    for e in _sm.knowledge_reuse._events[-new_events:]:
        assert e.get("confidence_after") is not None, "missing confidence_after"
        assert e.get("error_after") is not None, "missing error_after"
        assert e.get("doubt_after") is not None, "missing doubt_after"
        assert e.get("reasoning_quality_after") is not None, "missing reasoning_quality_after"


# LSA-10: improvement uses real before/after
def test_lsa_10_improvement_uses_real_before_after():
    _clear_runtime()
    _upload_knowledge("Rome is the capital of Italy.")
    time.sleep(0.2)

    _ask("What is Rome?")

    events = _sm.knowledge_reuse._events
    for e in events:
        if e.get("stage") in ("activated", "used_in_reasoning", "used_in_response"):
            cb = e.get("confidence_before")
            ca = e.get("confidence_after")
            assert cb is not None and ca is not None, "missing before/after confidence"
            # improvement must use real values, not fabricated
            assert 0.0 <= cb <= 1.0, f"invalid confidence_before: {cb}"
            assert 0.0 <= ca <= 1.0, f"invalid confidence_after: {ca}"


# LSA-11: repeated improvement requires independent evidence
def test_lsa_11_repeated_improvement_requires_independent_evidence():
    _clear_runtime()
    _upload_knowledge("Paris is the capital of France.")
    time.sleep(0.2)

    _ask("What is Paris?")
    _ask("Tell me about Paris.")

    deltas = []
    for ld_list in _sm.cognitive_adaptation._learning_deltas.values():
        for ld in ld_list:
            if isinstance(ld, dict):
                deltas.append(ld)

    event_ids = set()
    for ld in deltas:
        for ev in ld.get("evidence", []):
            eid = ev.get("event_id")
            if eid:
                event_ids.add(eid)

    # Each learning delta should reference distinct events
    assert len(event_ids) >= len(deltas), "duplicate events in learning deltas"


# LSA-12: duplicate events cannot trigger policy
def test_lsa_12_duplicate_events_cannot_trigger_policy():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    _ask("What is Athens?")
    time.sleep(0.1)

    policy_before = len(_sm.reasoning_policy._policies)
    events_before = len(_sm.knowledge_reuse._events)

    # Publish duplicate event
    last_event = _sm.knowledge_reuse._events[-1]
    _sm.event_bus.publish("knowledge.used", dict(last_event), source="knowledge_reuse")
    time.sleep(0.1)

    policy_after = len(_sm.reasoning_policy._policies)
    events_after = len(_sm.knowledge_reuse._events)

    # Duplicate event should not create new policy entries or events
    assert policy_after == policy_before, "duplicate event created new policy entry"
    assert events_after == events_before, "duplicate event created new knowledge.used event"


# LSA-13: irrelevant queries cannot trigger policy
def test_lsa_13_irrelevant_queries_cannot_trigger_policy():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)

    _ask("What is Athens?")
    policy_after_athens = len(_sm.reasoning_policy._policies)

    _ask("How do I bake a chocolate cake?")
    time.sleep(0.1)
    policy_after_irrelevant = len(_sm.reasoning_policy._policies)

    # Irrelevant query should not create new policy entries
    assert policy_after_irrelevant == policy_after_athens, \
        "irrelevant query created new policy entries"


# LSA-14: persistence preserves policy evidence
def test_lsa_14_persistence_preserves_policy_evidence():
    _clear_runtime()
    _upload_knowledge("Berlin is the capital of Germany.")
    time.sleep(0.2)

    _ask("What is Berlin?")
    _ask("Tell me about Berlin.")

    policy_before = _policy_snapshot(_sm.reasoning_policy)
    _sm.persist(force=True)
    _sm.flush()

    new_state = type(_sm)()
    new_state.restore()
    policy_after = _policy_snapshot(new_state.reasoning_policy)

    for k in policy_before:
        if policy_before[k].get("uses", 0) > 0:
            assert k in policy_after, f"policy entry {k} lost after persistence"
            assert policy_after[k].get("uses") == policy_before[k].get("uses"), \
                f"policy uses not preserved for {k}"


# LSA-15: restart preserves learned preference
def test_lsa_15_restart_preserves_learned_preference():
    _clear_runtime()
    _upload_knowledge("Rome is the capital of Italy.")
    time.sleep(0.2)

    _ask("What is Rome?")
    _ask("Tell me about Rome.")

    plan_before = _sm.cognitive_router._reasoning_plan("Rome")
    _sm.persist(force=True)
    _sm.flush()

    new_state = type(_sm)()
    new_state.restore()
    plan_after = new_state.cognitive_router._reasoning_plan("Rome")

    assert plan_after["default"] == plan_before["default"], "default order changed after restart"
    assert plan_after["changed"] == plan_before["changed"], "plan changed flag changed after restart"


# LSA-16: provenance complete
def test_lsa_16_provenance_complete():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece. Greece is in Europe.")
    time.sleep(0.2)

    result = _ask("What is Athens?")
    assert result.get("cre_response_id"), "missing cre_response_id"

    events = _events_for_query(_sm.knowledge_reuse, "What is Athens")
    assert events, "no events for provenance"

    for e in events:
        assert e.get("event_id"), "event missing event_id"
        assert e.get("query_id"), "event missing query_id"
        assert e.get("concept_label"), "event missing concept_label"
        assert e.get("timestamp") > 0, "event missing timestamp"


# LSA-17: no synthetic evidence
def test_lsa_17_no_synthetic_evidence():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)

    _ask("What is Athens?")

    for e in _sm.knowledge_reuse._events:
        assert e.get("query"), "event missing query (synthetic?)"
        assert e.get("timestamp") > 0, "event missing timestamp (synthetic?)"


# LSA-18: no forced policy change
def test_lsa_18_no_forced_policy_change():
    _clear_runtime()
    _upload_knowledge("Paris is the capital of France.")
    time.sleep(0.2)

    _ask("What is Paris?")

    # Policy should not have changed with only 1 use
    plan = _sm.cognitive_router._reasoning_plan("Paris")
    assert plan["changed"] is False, "policy changed with insufficient evidence"


# LSA-19: no forced behavior change
def test_lsa_19_no_forced_behavior_change():
    _clear_runtime()
    _upload_knowledge("London is the capital of UK.")
    time.sleep(0.2)

    _ask("What is London?")

    behavior_changes = len(_sm.behavioral_adaptation._behavior_changes)
    assert behavior_changes == 0, "behavior changed without genuine evidence"


# LSA-20: self-correction only when all gates genuinely satisfied
def test_lsa_20_self_correction_only_when_gates_satisfied():
    _clear_runtime()
    _upload_knowledge("Tokyo is the capital of Japan.")
    time.sleep(0.2)

    _ask("What is Tokyo?")
    _ask("Tell me about Tokyo.")

    policy = _sm.reasoning_policy
    any_gate_satisfied = False
    for k, v in policy._policies.items():
        uses = int(v.get("uses") or 0)
        pref = float(v.get("preference") or 0.5)
        if uses >= MIN_EVIDENCE_USES and pref > 0.5 + MIN_EVIDENCE_DELTA:
            any_gate_satisfied = True
            break

    # Self-correction (policy change) should only happen when gates are satisfied
    plan = _sm.cognitive_router._reasoning_plan("Tokyo")
    if plan["changed"]:
        assert any_gate_satisfied, "policy changed without satisfying evidence gates"
    else:
        # This is the expected outcome: gates not satisfied, no change
        pass


# ── LSA-21 (Epic C.7): a controlled pre/post comparison is session-scoped,
# restart-durable, deterministic, and NEVER writes the live runtime ─────────
def test_lsa_21_controlled_comparison_is_isolated_and_durable():
    import os
    import tempfile

    from core.behavioral_adaptation import (
        DEFAULT_STRATEGY_ORDER,
        MEMORY_DEDUCTION,
        BehavioralAdaptationEngine,
    )
    from core.knowledge_reuse import KnowledgeReuseStore
    from core.self_correction import (
        STATUS_VERIFIED,
        VERDICT_VERIFIED,
        SelfCorrectionStore,
    )

    # fingerprint the LIVE runtime to prove zero leakage into the singleton
    def _live_fingerprint():
        sc = getattr(_sm, "self_correction", None)
        return (
            len(_sm.knowledge_reuse._events),
            len(_sm.knowledge_reuse._outcomes),
            len(_sm.behavioral_adaptation._behavior_changes),
            len(getattr(sc, "_comparisons", {}) or {}),
        )

    live_before = _live_fingerprint()

    tmp = tempfile.mkdtemp()
    concept = "Quantinia"
    unit = "eval_lsa21"

    def _rig():
        reuse = KnowledgeReuseStore(data_dir=tmp)
        eng = BehavioralAdaptationEngine(event_bus=None, data_dir=tmp)
        eng.set_reuse_store(reuse)
        scv = SelfCorrectionStore(data_dir=tmp)
        scv.set_reuse_store(reuse)
        scv.set_behavioral_engine(eng)
        return reuse, eng, scv

    reuse, eng, scv = _rig()
    # real pre-correction baseline (its own identity, no correction_id)
    reuse.record_outcome(
        concept, error=0.8, doubt=0.8, confidence=0.20,
        knowledge_available=False, query="O0", query_id="O0",
        evaluation_unit_id=unit)
    time.sleep(0.003)
    ch = eng.record_behavior_change(
        concept, strategy=MEMORY_DEDUCTION,
        default_order=list(DEFAULT_STRATEGY_ORDER),
        chosen_order=[MEMORY_DEDUCTION] + [
            s for s in DEFAULT_STRATEGY_ORDER if s != MEMORY_DEDUCTION],
        evidence=[{"context": concept, "strategy": MEMORY_DEDUCTION}],
        why="controlled long-term correction")
    bid = ch["event_id"]

    # two REAL sessions, each observed in its own session (C.7 protocol)
    groups = []
    for sess, after in (("s1", 0.90), ("s2", 0.95)):
        time.sleep(0.003)
        reuse.record_usage(
            concept_label=concept, stage=STAGE_USED_IN_RESPONSE,
            query_id="q_%s" % sess, confidence_before=0.20,
            confidence_after=after, error_before=0.8, error_after=0.05,
            doubt_before=0.8, doubt_after=0.05,
            reasoning_quality_before=0.20, reasoning_quality_after=after,
            evaluation_unit_id=unit, correction_id=bid,
            context={"knowledge_status": "domain_knowledge"})
        groups.append(scv.compare_controlled(
            concept, evaluation_unit_id=unit,
            behavior_event_id=bid, session=sess))

    g = groups[-1]
    assert g["status"] == STATUS_VERIFIED
    assert g["verdict"] == VERDICT_VERIFIED
    assert len(g["post_events"]) == 2
    assert g["improvement_sessions"] == ["s1", "s2"]
    assert g["repeated_sessions"] is True

    # RESTART: fresh stores from the SAME data dir (real reload from disk)
    reuse2, eng2, scv2 = _rig()
    g2 = scv2.find_comparison(concept, unit, bid)
    assert g2 is not None
    assert g2["status"] == g["status"]
    assert g2["verdict"] == g["verdict"]
    assert g2["post_events"] == g["post_events"]
    assert g2["improvement_sessions"] == g["improvement_sessions"]

    # the controlled path NEVER touched the live singleton runtime
    assert _live_fingerprint() == live_before
    # the isolated data dir really carries the durable sidecars
    assert os.path.exists(os.path.join(tmp, "self_correction.json"))
    assert os.path.exists(os.path.join(tmp, "knowledge_reuse.json"))
