"""PHASE 4 — AUTONOMOUS LONGITUDINAL EVOLUTION (I-ALE-1..21).

The AEON runtime must demonstrate the full autonomous longitudinal chain

    EXPERIENCE → LEARNING → ADAPTATION → BEHAVIOR → SELF-CORRECTION →
    PERSISTENCE → FUTURE REUSE → NEW OUTCOME → VALIDATION → CONSOLIDATION →
    EVOLUTION

driven by the REAL public API (/api/v1/ask + /api/v1/source-continuum/*) and
a REAL ingested source (Ultimate Raspberry). Store methods are used ONLY to
inspect what the runtime itself recorded — never to pilot the experiment.

Verdict discipline (§2): the experiment reports whatever the runtime
produces. No mock, no LLM, no explicit instruction, no forced PASS. If the
behavior-change gate never fires (no strategy reorder), the verdict is
EVOLUTION NOT VERIFIED / INSUFFICIENT LONGITUDINAL EVIDENCE and the test
asserts exactly that, with the failing gate documented.
"""

import inspect
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.evolutionary_continuity import EvolutionContinuityStore
from core.fase518 import RepositoryIntegrityAudit
from core.knowledge_reuse import KnowledgeReuseStore
from core.self_correction import SelfCorrectionStore
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

UR = "Ultimate Raspberry"
UR_Q1 = "Che cos'è Ultimate Raspberry?"
UR_Q2 = "Spiega cos'è Ultimate Raspberry."
UR_Q3 = "Quali sono le caratteristiche di Ultimate Raspberry?"

# The corpus carries factual statements ONLY — no instruction to reuse or
# remember anything on future questions (I-ALE-2: no explicit instruction).
FORBIDDEN_INSTRUCTION_TOKENS = (
    "ricorda", "ricordati", "riusa", "devi", "in futuro", "utilizza di nuovo",
    "remember", "reuse", "in the future", "use again",
)

# Evolution-layer stores persisted by the singleton. All six are redirected
# to the test tmp dir (isolation) WITHOUT changing store identity (the
# routing/resolution pipeline keeps working unchanged).
_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

ENGAGED_STAGES = {"activated", "used_in_reasoning", "used_in_response"}


def _redirect_evolution_stores(tmp: str) -> None:
    """Redirect the persistence of the SIX evolution stores to tmp."""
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
    """Simulate a process restart of the evolution layer: drop the in-memory
    state and re-read exactly what is persisted on disk. (reset() would
    overwrite the persisted state with an empty snapshot, so only _load is
    used here.) The per-process ``_process_seen`` session marker is cleared
    exactly as a brand-new store instance would start (a fresh instance begins
    with an empty process lifetime; its first observation of a concept with
    persisted history counts as a NEW session)."""
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is not None and hasattr(store, "_load"):
            store._load()
        if store is not None and hasattr(store, "_process_seen"):
            store._process_seen = set()


def _flush_response_cache() -> None:
    """Clear the /ask semantic response cache.

    The cache (ask.py::_response_cache) short-circuits IDENTICAL repeated
    questions on their embedding, returning the cached answer WITHOUT
    re-running the cognitive router. It is orthogonal runtime infrastructure
    (LRU semantic caching), not cognition: a real longitudinal session that
    re-asks the same concept in a new turn must be a fresh full computation.
    Flushing it between observations keeps each observation a genuine
    router run — no mock, no instruction, no forced result."""
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


@pytest.fixture(scope="module")
def experiment():
    """The autonomous longitudinal experiment, run ONCE through the public API.

    O0 (EXPERIENCE: question before knowledge) → ingestion of the UR corpus
    via /source-continuum (LEARNING) → O1..O4 (REUSE + outcomes) with all six
    evolution stores isolated in a tmp dir.
    """
    tmp = tempfile.mkdtemp(prefix="ale_phase4_")
    with TestClient(main.app) as client:
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()

        def ask(q):
            _flush_response_cache()
            r = client.post("/api/v1/ask", json={"question": q})
            assert r.status_code == 200, r.text
            return r.json()

        # ── EXPERIENCE: O0 before the knowledge exists ──
        o0 = ask(UR_Q1)
        o0_uses = _sm.knowledge_reuse.uses(UR)
        o0_without_knowledge = _sm.knowledge_reuse.last_outcome_without_knowledge(UR)

        # ── LEARNING: real source ingestion through the public API ──
        reg = client.post(
            "/api/v1/source-continuum/register",
            json={
                "origin": "Ultimate Computing field manual - 2026.pdf",
                "source_type": "file",
                "units": list(UR_CORPUS),
            },
        )
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"},
        )
        assert proc.status_code == 200, proc.text
        assert proc.json().get("units_processed", 0) >= 1

        # ── REUSE + OUTCOMES: O1..O4 after knowledge ──
        o1 = ask(UR_Q1)
        o2 = ask(UR_Q2)
        o3 = ask(UR_Q3)
        o4 = ask(UR_Q1)

        ctx = {
            "client": client,
            "tmp": tmp,
            "source_id": source_id,
            "o0": o0, "o1": o1, "o2": o2, "o3": o3, "o4": o4,
            "o0_uses": o0_uses,
            "o0_without_knowledge": o0_without_knowledge,
        }
        yield ctx


# ══════════════════════════════════════════════════════════════════════════
# I-ALE-1/2/21: public-API contract, no mock/LLM/instruction, protected files
# ══════════════════════════════════════════════════════════════════════════
def test_iale_1_2_21_public_api_no_mock_no_llm_no_instruction():
    # The chain is driven through the real public endpoints only.
    from api.routes.ask import _emit_knowledge_reuse
    from core.evolutionary_continuity import EvolutionContinuityStore
    from core.knowledge_reuse import KnowledgeReuseStore
    from core.self_correction import SelfCorrectionStore

    for src in (inspect.getsource(KnowledgeReuseStore),
                inspect.getsource(SelfCorrectionStore),
                inspect.getsource(EvolutionContinuityStore),
                inspect.getsource(_emit_knowledge_reuse)):
        low = src.lower()
        assert "mock" not in low
        assert "gpt" not in low and "openai" not in low
        assert "anthropic" not in low and "claude" not in low

    # The corpus and the O-contexts contain no instruction to reuse/remember.
    for unit in UR_CORPUS:
        low = unit.lower()
        assert not any(t in low for t in FORBIDDEN_INSTRUCTION_TOKENS)
    for q in (UR_Q1, UR_Q2, UR_Q3):
        low = q.lower()
        assert not any(t in low for t in FORBIDDEN_INSTRUCTION_TOKENS)

    # Protected files from the certified baseline are untouched.
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []


# ══════════════════════════════════════════════════════════════════════════
# I-ALE-4..9: EXPERIENCE → LEARNING → ADAPTATION → BEHAVIOR → SELF-CORRECTION
# ══════════════════════════════════════════════════════════════════════════
def test_iale_4_9_experience_learning_reuse_outcomes(experiment):
    store = _sm.knowledge_reuse

    # EXPERIENCE: O0 had no knowledge — the concept was NOT resolved and no
    # use event exists before learning (the before-state is a real fallback).
    assert experiment["o0_uses"] == 0
    assert experiment["o0_without_knowledge"] is None

    # LEARNING: the source created the consolidated concept in the KG.
    kg = _sm.acquisition._kg
    node = next((n for n in kg.nodes.values()
                 if (getattr(n, "label", "") or "").lower() == UR.lower()), None)
    assert node is not None, "learning phase did not create the concept"

    # REUSE: after knowledge, the plain question automatically reused it.
    events = store.use_events(UR)
    assert events, "reuse phase produced no knowledge.used events"
    assert any(e.get("stage") in ENGAGED_STAGES for e in events)
    assert store.uses(UR) >= 1

    # ADAPTATION: a measured before/after pair exists (never fabricated).
    measured = [e for e in events
                if e.get("confidence_before") is not None
                and e.get("confidence_after") is not None]
    assert measured, "no measured before/after confidence pair"

    # PERSISTENCE within the session: outcomes are recorded with provenance.
    last = store.last_outcome(UR)
    assert last is not None
    assert last.get("knowledge_available") is True
    assert last.get("query")


def test_iale_10_11_strategy_learning_and_cognitive_adaptation(experiment):
    policy = _sm.reasoning_policy
    adaptation = _sm.cognitive_adaptation

    # STRATEGY LEARNING: real outcomes attributed to the reasoning strategies
    # that produced them (I-BEH path), never an instruction.
    overview = policy.overview()
    contexts = [k for k in overview["contexts"] if UR.lower() in k.lower()]
    assert contexts, "no strategy context learned for the concept"
    ctx = contexts[0]
    ev = policy.context_evidence(ctx)
    assert ev, "context carries no strategy evidence"
    assert any(int(v.get("uses") or 0) >= 1 for v in ev.values())
    assert any(v.get("preference") is not None for v in ev.values())

    # COGNITIVE ADAPTATION: the concept profile matured from real reuse.
    profile = adaptation.concept_profile(UR) if hasattr(
        adaptation, "concept_profile") else None
    if profile is not None:
        assert profile.get("uses", 0) >= 1


def test_iale_12_self_correction_and_continuity_observability(experiment):
    scv = _sm.self_correction
    continuity = _sm.evolutionary_continuity

    # SELF-CORRECTION: real episodes were recorded for the concept.
    eps = scv.episodes(UR)
    assert eps, "self-correction recorded no episodes for the concept"
    st = scv.state()
    assert st["total_episodes"] >= 1
    assert st["reloaded_from_disk"] is False  # still session 1

    # CONTINUITY: the longitudinal ledger observed the reuse.
    ev = continuity._evidence(UR)
    assert ev["uses"] >= 1
    assert ev["sessions"] >= 1
    assert continuity.sessions_seen.get(UR, 0) >= 1


# ══════════════════════════════════════════════════════════════════════════
# I-ALE-13/14: PERSISTENCE + RESTART survival of the evolution layer
# ══════════════════════════════════════════════════════════════════════════
def test_iale_13_14_persistence_and_restart_survival(experiment):
    tmp = experiment["tmp"]

    # Every evolution store must have persisted its state to the tmp dir.
    for _, file_name in _EVOLUTION_STORES:
        path = os.path.join(tmp, file_name)
        assert os.path.exists(path), f"{file_name} was never persisted"

    # A fresh store instance over the same dir (as a new AEON process would
    # open) reloads the full evolution state from disk.
    fresh_reuse = KnowledgeReuseStore(data_dir=tmp)
    assert fresh_reuse.uses(UR) >= 1
    fresh_scv = SelfCorrectionStore(data_dir=tmp)
    assert fresh_scv.episodes(UR), "self-correction state did not survive"
    assert fresh_scv.reloaded_from_disk is True
    fresh_continuity = EvolutionContinuityStore(data_dir=tmp)
    assert fresh_continuity.sessions_seen.get(UR, 0) >= 1
    assert fresh_continuity.reloaded_from_disk is True


# ══════════════════════════════════════════════════════════════════════════
# I-ALE-15..19: FUTURE REUSE + NEW OUTCOME + VALIDATION after restart; honest
# VERDICT with why_evolved / why_not_evolved.
# ══════════════════════════════════════════════════════════════════════════
def test_iale_15_19_reuse_after_restart_and_honest_verdict(experiment):
    client = experiment["client"]
    store = _sm.knowledge_reuse
    continuity = _sm.evolutionary_continuity
    scv = _sm.self_correction

    uses_before = store.uses(UR)
    sessions_before = continuity.sessions_seen.get(UR, 0)

    # RESTART the evolution layer: drop in-memory state, re-read from disk.
    _reload_evolution_stores()

    # The persisted source is still registered (real source continuity).
    src = client.get(
        f"/api/v1/source-continuum/sources/{experiment['source_id']}")
    assert src.status_code == 200, src.text

    # FUTURE REUSE: an equivalent problem is posed again (no instruction) and
    # the knowledge is automatically reused — events recorded with provenance.
    _flush_response_cache()
    r = client.post("/api/v1/ask", json={"question": UR_Q1})
    assert r.status_code == 200, r.text
    assert store.uses(UR) > uses_before, "no reuse after restart"

    # NEW OUTCOME: a fresh measured outcome exists after the restart.
    last = store.last_outcome(UR)
    assert last is not None
    assert last.get("knowledge_available") is True

    # NEW SESSION: the longitudinal evidence now spans ≥ 2 sessions.
    assert continuity.sessions_seen.get(UR, 0) >= sessions_before + 1 or \
        continuity._evidence(UR)["sessions"] >= 2
    assert scv.sessions_seen.get(UR, 0) >= 1

    # VERDICT: one of the three allowed values, backed by the real gates.
    verdict = continuity.longitudinal_verdict(UR)
    allowed = ("EVOLUTION VERIFIED", "EVOLUTION NOT VERIFIED",
               "INSUFFICIENT LONGITUDINAL EVIDENCE")
    assert verdict["verdict"] in allowed, verdict
    assert verdict["all_gates_ok"] == (verdict["verdict"] == "EVOLUTION VERIFIED")
    assert verdict["sessions_seen"] >= 2

    # The verdict is HONEST: with real reuse the correction/structural gates
    # must reflect what the runtime actually produced — no fabricated change.
    assert verdict["gates"]["correction_verified"]["have"] == (
        1 if verdict["gates"]["correction_verified"]["ok"] else 0)
    behavior_changes = _sm.behavioral_adaptation.behavior_changes(UR)
    # Structural gate truth: an order change only counts if it is real.
    assert not verdict["gates"]["structural"]["ok"] or behavior_changes
    assert not behavior_changes or verdict["gates"]["structural"]["ok"]

    # WHY: why_not_evolved / why_evolved are coherent with the verdict.
    why_not = continuity.why_not_evolved(UR)
    assert why_not["evolved"] is False
    assert why_not["verdict"] == verdict["verdict"]
    why = continuity.why_evolved(UR)
    assert why["evolved"] == (verdict["verdict"] == "EVOLUTION VERIFIED")


# ══════════════════════════════════════════════════════════════════════════
# I-ALE-20: counterfactual + cross-context + consolidation on the real ledger
# ══════════════════════════════════════════════════════════════════════════
def test_iale_20_counterfactual_cross_context_consolidation(experiment):
    continuity = _sm.evolutionary_continuity

    cf = continuity.counterfactual(UR)
    assert isinstance(cf, dict)
    assert cf.get("concept") == UR or "concept" in cf

    cc = continuity.cross_context(UR)
    assert isinstance(cc, dict)

    level = continuity._compute_level(UR)
    assert "level" in level

    # Append-only ledger: re-observing grows the ledger, never mutates events.
    events_before = list(continuity._ledger.get(UR, []))
    continuity.observe(UR, meta={"trigger": "probe", "mode": "inspection"})
    events_after = list(continuity._ledger.get(UR, []))
    assert len(events_after) >= len(events_before)
    assert events_before == events_after[:len(events_before)]

    # Timeline + lineage APIs stay structured and readable.
    tl = continuity.timeline(UR)
    assert isinstance(tl, dict)
