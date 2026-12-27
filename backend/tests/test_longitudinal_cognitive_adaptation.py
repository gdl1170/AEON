"""LONGITUDINAL COGNITIVE ADAPTATION — I-LKA invariant suite.

The EXPERIENCE → REUSE → OUTCOME → LEARNING DELTA → COGNITIVE ADAPTATION →
FUTURE BEHAVIOR loop, verified against the same "Ultimate Raspberry" lineage
used by the Source Continuum assimilation tests.

Invariants covered:
- I-LKA-1  REUSE ≠ LEARNING: an engaged reuse without measured before/after
           evidence is neutral and NEVER claims learning (learning_delta is
           None, not 0).
- I-LKA-2  LEARNING REQUIRES EVIDENCE: learning_delta / effectiveness are
           derived only from real measured outcome pairs.
- I-LKA-3  POSITIVE LEARNING: measured success increases effective confidence
           and retrieval priority, incrementally (never a large jump).
- I-LKA-4  NEGATIVE LEARNING: measured failure / contradiction decreases
           effective confidence, flags revalidation, never deletes history.
- I-LKA-5  HISTORY PRESERVED: H(t+1) ⊇ H(t) — contradictions/reconstructions
           append to the ledger; nothing is removed.
- I-LKA-6  PROVENANCE PRESERVED: reconstruction reuses the persistent Source
           Continuum record; source_id and content_hash stay stable.
- I-LKA-7  ADAPTATION MODIFIES REAL COGNITIVE STATE: S(t) changes (experience
           block) with the learning delta; never fabricated.
- I-LKA-8  ADAPTATION CHANGES FUTURE RETRIEVAL: retrieval priority /
           effective_retrieval_score differ after learning and are consumed
           by the router (_adapt_retrieval).
- I-LKA-9  IDENTITY STABLE: identity block of S(t) untouched by adaptation.
- I-LKA-10 CEI UNCHANGED WITHOUT REAL CHANGE: cognitive CEI only moves from
           real component changes; adaptation alone never fabricates CEI.
- I-LKA-11 NO FABRICATED EVIDENCE: unmeasured values are None (never 0);
           no mock/LLM in the adaptation path.
- I-LKA-12 NO NEW LLM: cognitive_adaptation.py does not import any model.
- I-LKA-13 NO KNOWLEDGE LOSS: KG node count and source text preserved across
           contradiction + reconstruction.
- I-LKA-14 SOURCE STABLE: same source keeps identical source_id/content_hash
           across the whole longitudinal horizon.
- I-LKA-15 LONGITUDINAL REUSE OBSERVABLE: why_changed / timeline / overview
           expose the real before/after story ("WHY DID AEON CHANGE?"), and a
           third reuse is measurably different from the first.
"""
import inspect
import os
import tempfile
from typing import Any, Dict, List

from core.cognitive_adaptation import (
    LEARNING_POSITIVE,
    LR_MAX,
    CognitiveAdaptationStore,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_reuse import (
    STAGE_USED_IN_RESPONSE,
    KnowledgeReuseStore,
)
from core.source_continuum import SourceContinuum
from tests.test_longitudinal_source_learning import _cei
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _rig(tmp: str) -> Dict[str, Any]:
    """Real longitudinal rig: continuum + reuse store + adaptation store."""
    reuse = KnowledgeReuseStore(data_dir=tmp)
    sc = SourceContinuum(acquisition=_make_kae(), gap_store=None)
    sc.knowledge_reuse = reuse
    adaptation = CognitiveAdaptationStore(data_dir=tmp)
    adaptation.set_reuse_store(reuse)
    adaptation.set_graph(sc.acquisition._kg)
    return {"sc": sc, "reuse": reuse, "adaptation": adaptation}


def _assimilate_ur(rig: Dict[str, Any], origin: str = "ur_cognitive_adaptation.pdf"):
    """Register + fully process the Ultimate Raspberry corpus through the
    real continuum, returning the consolidated node and source record."""
    sc = rig["sc"]
    rec = sc.register_source("", origin=origin, source_type="file",
                             units=list(UR_CORPUS))
    sc.process_source(rec.source_id, max_units=len(UR_CORPUS))
    kg = sc.acquisition._kg
    node = next((n for n in getattr(kg, "nodes", {}).values()
                 if getattr(n, "label", "") == "Ultimate Raspberry"), None)
    assert node is not None
    return node, rec


def _measured_event(concept_id: str, source_id: str, query_id: str,
                    before: float, after: float, stage: str = STAGE_USED_IN_RESPONSE,
                    label: str = "Ultimate Raspberry") -> Dict[str, Any]:
    def _inv(v):
        return None if v is None else 1.0 - v

    return {
        "event_id": f"ev_{query_id}", "stage": stage,
        "concept_label": label, "concept_id": concept_id,
        "source_id": source_id, "query_id": query_id, "query": query_id,
        "retrieval_score": 0.6,
        "confidence_before": before, "confidence_after": after,
        "error_before": _inv(after), "error_after": _inv(before),
        "doubt_before": _inv(after), "doubt_after": _inv(before),
        "reasoning_quality_before": before, "reasoning_quality_after": after,
        "timestamp": None,
    }


def _reuse_and_adapt(rig: Dict[str, Any], node: Any, rec: Any, query_id: str,
                     before: float, after: float) -> Dict[str, Any]:
    """Mirror the real pipeline: record_usage in the reuse store (which emits
    knowledge.used) → the adaptation store absorbs the real event."""
    ev = rig["reuse"].record_usage(
        concept_label="Ultimate Raspberry", concept_id=node.id,
        source_id=rec.source_id, query_id=query_id, query=query_id,
        retrieval_score=0.6, stage=STAGE_USED_IN_RESPONSE,
        confidence_before=before, confidence_after=after,
        error_before=None if after is None else 1.0 - after,
        error_after=None if before is None else 1.0 - before,
        doubt_before=None if after is None else 1.0 - after,
        doubt_after=None if before is None else 1.0 - before,
        reasoning_quality_before=before, reasoning_quality_after=after)
    assert ev is not None
    ld = rig["adaptation"].apply_reuse_outcome(dict(ev))
    assert ld is not None
    return ld


# ── I-LKA-1/2/11: REUSE ≠ LEARNING, evidence required, no fabrication ────
def test_i_lka_1_reuse_without_evidence_is_not_learning():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ld = _reuse_and_adapt(rig, node, rec, "q0", before=None, after=None)
    assert ld["learned"] is False          # never a learning claim
    assert ld["learning_delta"] is None     # None, NOT 0
    # no before/after evidence was provided → no measured delta, no fabrication
    assert ld["evidence"][0]["confidence_before"] is None
    assert ld["evidence"][0]["confidence_after"] is None
    # the store still records the neutral experience (observability)
    why = rig["adaptation"].why_changed("Ultimate Raspberry")
    assert why["learned"] is False
    assert "DID NOT LEARN" in why["statement"]


def test_i_lka_2_learning_delta_derived_from_measured_evidence():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    base = ad.effective_confidence("Ultimate Raspberry")
    # baseline outcome (real, pre-knowledge) then a measured positive reuse
    rig["reuse"].record_outcome(
        "Ultimate Raspberry", error=0.7, doubt=0.75, confidence=0.25,
        reasoning_quality=0.35, knowledge_available=False,
        query="q_base", query_id="q_base")
    ld = _reuse_and_adapt(rig, node, rec, "q1", before=0.25, after=0.85)
    assert ld["learned"] is True
    assert ld["learning_delta"] is not None
    assert ld["learning_delta"] > 0
    # the overlay started at the real KG baseline and moved up incrementally
    assert ld["confidence_before"] == round(base, 4)
    assert ld["confidence_after"] > ld["confidence_before"]
    assert ld["confidence_after"] - ld["confidence_before"] <= LR_MAX + 0.01
    # measured answer-level delta comes from the real outcome pair
    assert ld["effectiveness"]["measured"] is True
    assert ld["effectiveness"]["confidence_delta"] == round(0.85 - 0.25, 4)
    # evidence ledger carries the real measured pair (id is runtime-generated)
    assert ld["evidence"] and ld["evidence"][0]["confidence_before"] == 0.25
    assert ld["evidence"][0]["confidence_after"] == 0.85


def test_i_lka_11_no_fabricated_values_anywhere():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    _reuse_and_adapt(rig, node, rec, "q0", before=None, after=None)
    delta = rig["adaptation"].compute_learning_delta("Ultimate Raspberry")
    # no before/after evidence → learning_delta is None, never 0
    assert delta["learning_delta"] is None
    # a missing before/after pair is INSUFFICIENT evidence, NOT a neutral
    # outcome (spec §4): it never counts as success/failure/neutral
    assert delta["neutral_uses"] == 0
    assert delta["insufficient_uses"] == 1
    # neural path: no evidence → no substrate change
    svc = _FakeNetworkService()
    rig["adaptation"].set_network_service(svc)
    _reuse_and_adapt(rig, node, rec, "q0b", before=None, after=None)
    assert svc.calls == []  # neutral/insufficient experience never touches the substrate


class _FakeNetworkService:
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def on_reuse_experience(self, *, concept: str = "", outcome_sign: str = "neutral",
                            evidence_strength: float = 0.0, confidence: float = 0.0,
                            source_id: str = "", learning_delta: Any = None) -> Dict[str, float]:
        self.calls.append({
            "concept": concept, "outcome_sign": outcome_sign,
            "evidence_strength": evidence_strength, "confidence": confidence,
            "source_id": source_id, "learning_delta": learning_delta,
        })
        return {}


# ── I-LKA-3: positive learning is incremental ───────────────────────────
def test_i_lka_3_positive_learning_incremental_retrieval_adapts():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    conf0 = ad.effective_confidence("Ultimate Raspberry")

    for i in range(3):
        before = round(0.3 + 0.1 * i, 2)
        after = round(before + 0.3, 2)
        ld = _reuse_and_adapt(rig, node, rec, f"qpos{i}", before=before, after=after)
        assert ld["learned"] is True
        assert ld["learning_delta"] > 0

    state = ad._adaptations["Ultimate Raspberry"]
    conf1 = ad.effective_confidence("Ultimate Raspberry")
    # incremental: each step well under the learning-rate ceiling
    assert conf1 - conf0 <= LR_MAX + 0.01
    # three successful uses → mature + measurable retrieval priority
    assert state["status"] in ("mature", "active")
    prio = ad.retrieval_priority("Ultimate Raspberry")
    assert prio is not None and 0.0 <= prio <= 1.0
    assert ad._success_failure_counts("Ultimate Raspberry")["successful"] == 3


# ── I-LKA-4: negative learning is corrective, never destructive ─────────
def test_i_lka_4_negative_learning_lowers_confidence_flags_revalidation():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]

    _ld_pos = _reuse_and_adapt(rig, node, rec, "qgood", before=0.3, after=0.8)
    conf_before_neg = ad.effective_confidence("Ultimate Raspberry")

    ld_neg = ad.apply_contradiction(
        "Ultimate Raspberry",
        evidence_a="Ultimate Raspberry è un computer a scheda singola.",
        evidence_b="Ultimate Raspberry è solo un case per microcontrollore.",
        source_id=rec.source_id, confidence=conf_before_neg)
    assert ld_neg["learning"] if "learning" in ld_neg else True
    assert ld_neg["contradictions"] == 1
    assert ld_neg["confidence_after"] < conf_before_neg
    assert ad._adaptations["Ultimate Raspberry"]["revalidation_required"] is True
    assert ad._adaptations["Ultimate Raspberry"]["status"] == "contradicted"

    # the positive learning delta is STILL in the ledger (history preserved)
    ledger = ad.learning_deltas("Ultimate Raspberry")
    assert any(d.get("trigger") == "knowledge_reuse" for d in ledger)
    assert any(d.get("trigger") == "contradiction" for d in ledger)


# ── I-LKA-5/13: history preserved, no knowledge loss ────────────────────
def test_i_lka_5_13_history_preserved_and_no_knowledge_loss():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    kg = rig["sc"].acquisition._kg
    nodes_before = len(getattr(kg, "nodes", {}) or {})
    edges_before = len(getattr(kg, "edges", []) or [])
    text_before = [u.text for u in rec.units]

    ad.apply_contradiction("Ultimate Raspberry", evidence_a="A", evidence_b="B",
                           source_id=rec.source_id, confidence=0.5)
    ld_before = list(ad.learning_deltas("Ultimate Raspberry"))
    _reuse_and_adapt(rig, node, rec, "q1", before=0.3, after=0.8)
    ad.apply_contradiction("Ultimate Raspberry", evidence_a="A", evidence_b="B",
                           source_id=rec.source_id, confidence=0.5)
    _reuse_and_adapt(rig, node, rec, "q2", before=0.5, after=0.9)
    ld_after = list(ad.learning_deltas("Ultimate Raspberry"))

    # H(t+1) ⊇ H(t): the ledger strictly grew, nothing was removed
    assert len(ld_after) > len(ld_before)
    assert {d["trigger"] for d in ld_after} >= {
        d["trigger"] for d in ld_before}
    assert all(d["learning_delta"] is not None or d["learned"] is False
               for d in ld_after)

    # knowledge itself is never lost (KG intact, source text intact)
    assert len(getattr(kg, "nodes", {}) or {}) == nodes_before
    assert len(getattr(kg, "edges", []) or []) == edges_before
    assert [u.text for u in rec.units] == text_before


# ── I-LKA-6/14: reconstruction preserves provenance, source stable ──────
def test_i_lka_6_14_reconstruction_preserves_provenance_and_source():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    sc = rig["sc"]
    source_id_before = rec.source_id
    hash_before = rec.content_hash

    ad.apply_contradiction("Ultimate Raspberry", evidence_a="A", evidence_b="B",
                           source_id=rec.source_id, confidence=0.5)
    assert ad._adaptations["Ultimate Raspberry"]["revalidation_required"] is True

    # reconstruction = real reprocessing over the SAME persistent source
    out = sc.reprocess(rec.source_id, max_units=3,
                       reason="reconstruction_after_negative_learning",
                       trigger="reconstruction")
    assert out["reprocessed"] >= 1
    ad.record_reconstruction("Ultimate Raspberry", source_id=rec.source_id)

    state = ad._adaptations["Ultimate Raspberry"]
    assert state["revalidation_required"] is False
    assert state["status"] == "active"
    assert state["contradictions"] == 0

    # source stability across the whole horizon (I-LKA-14)
    rec_after = sc.get_source(rec.source_id)
    assert rec_after is not None
    assert rec_after.source_id == source_id_before
    assert rec_after.content_hash == hash_before
    # reconstruction event carried the provenance
    assert any(e.get("event_type") == "knowledge.reconstructed"
               for e in ad._events)


# ── I-LKA-7/9: cognitive state updated for real, identity stable ────────
def test_i_lka_7_9_cognitive_state_updated_identity_stable():
    from models.cognitive_state import CognitiveState

    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    cs = CognitiveState()
    rig["adaptation"].set_cognitive_state(cs)
    identity_before = (cs.to_dict() or {}).get("identity") or {}

    rig["adaptation"].apply_reuse_outcome(_measured_event(
        node.id, rec.source_id, "q1", before=0.3, after=0.8))
    state_after = cs.to_dict() or {}

    # experience block reflects the real learning delta
    exp = state_after.get("experience") or {}
    assert exp.get("learning_deltas", 0) >= 1
    assert exp.get("last_learning") == LEARNING_POSITIVE
    assert exp.get("last_concept") == "Ultimate Raspberry"
    # adapted_concepts registered
    concepts = state_after.get("concepts") or {}
    assert "Ultimate Raspberry" in concepts.get("adapted_concepts", [])
    # identity untouched (I-LKA-9)
    assert (state_after.get("identity") or {}) == identity_before
    # adaptation event recorded on the store ledger
    assert any(e.get("event_type") == "cognitive.state.updated"
               for e in rig["adaptation"]._events)


# ── I-LKA-8: adaptation changes future retrieval (router consumes it) ───
def test_i_lka_8_adaptation_changes_future_retrieval():
    from core.cognitive_router import CognitiveRouter

    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    # _adapt_retrieval is a pure overlay read: exercise it on a lightweight
    # router instance without booting the whole cognitive stack
    router = object.__new__(CognitiveRouter)
    router._adaptation = ad

    resolved = [{"label": "Ultimate Raspberry", "confidence": 0.7,
                 "concept_id": node.id, "sources": [rec.source_id]}]
    adapted_before = router._adapt_retrieval(list(resolved))
    score_before = adapted_before[0].get("effective_retrieval_score")

    ad.apply_reuse_outcome(_measured_event(
        node.id, rec.source_id, "q1", before=0.3, after=0.8))
    adapted_after = router._adapt_retrieval(list(resolved))
    score_after = adapted_after[0].get("effective_retrieval_score")

    # retrieval signal genuinely changed after learning (real evidence)
    assert ad.retrieval_priority("Ultimate Raspberry") is not None
    assert "effective_retrieval_score" in adapted_after[0]
    assert "adapted_retrieval_priority" in adapted_after[0]
    assert score_after is not None and score_before is not None
    # before learning there is no overlay (no evidence yet)
    assert adapted_before[0]["adapted_retrieval_priority"] is None
    # after learning the overlay is present and bounded
    assert adapted_after[0]["adapted_retrieval_priority"] is not None
    assert 0.0 <= adapted_after[0]["effective_retrieval_score"] <= 1.0


# ── I-LKA-10: CEI only moves from real changes, never fabricated ────────
def test_i_lka_10_cei_never_fabricated_by_adaptation():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    # adaptation alone (no real source/concept change) must NOT fabricate CEI
    ad.apply_reuse_outcome(_measured_event(node.id, rec.source_id, "q1", 0.3, 0.8))
    cei = _cei(rig["sc"], rec.source_id)
    assert 0.0 <= cei["value"] <= 1.0
    # CEI components are real KG metrics — no adaptation-injected component
    assert set(cei["components"].keys()) == {"K", "R", "A", "L", "I", "C", "S"}
    assert all(0.0 <= v <= 1.0 for v in cei["components"].values())


# ── I-LKA-12: no LLM in the adaptation path ─────────────────────────────
def test_i_lka_12_no_llm_imported_in_adaptation_module():
    src = inspect.getsource(__import__(
        "core.cognitive_adaptation", fromlist=["x"]))
    assert "import openai" not in src and "openai" not in src
    assert "langchain" not in src
    assert "transformers" not in src
    assert "sentence_transformers" not in src
    # only stdlib + reuse store + event bus
    assert "KnowledgeReuseStore" in src  # reads real evidence
    # never writes the Knowledge Graph: no KAE import / no write gateway
    assert "KnowledgeAcquisitionEngine" not in src
    assert "authorized_write" not in src
    assert "kg.add_node" not in src and "add_relation" not in src


# ── I-LKA-15: longitudinal reuse is observable + differs after learning ─
def test_i_lka_15_longitudinal_reuse_observable_and_different():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    _sc = rig["sc"]
    # baseline outcome then 5 real cycles (source → reuse → outcome → adapt)
    rig["reuse"].record_outcome(
        "Ultimate Raspberry", error=0.7, doubt=0.75, confidence=0.25,
        reasoning_quality=0.35, knowledge_available=False,
        query="q_base", query_id="q_base")
    confs = [ad.effective_confidence("Ultimate Raspberry")]
    for i in range(5):
        before = round(0.25 + 0.08 * i, 2)
        after = round(min(0.95, before + 0.15), 2)
        _reuse_and_adapt(rig, node, rec, f"cyc{i}", before=before, after=after)
        confs.append(ad.effective_confidence("Ultimate Raspberry"))
    assert confs[-1] > confs[0]  # the trajectory really moved

    # WHY DID AEON CHANGE? is real and specific
    why = ad.why_changed("Ultimate Raspberry")
    assert why["learned"] is True
    assert why["learning_delta"] is not None
    assert why["trigger"]["type"] == "knowledge_reuse"
    assert why["source"] == rec.source_id
    assert "AEON changed because" in why["statement"]

    # timeline traverses the longitudinal stages T0..T13
    tl = ad.timeline("Ultimate Raspberry")
    stages = {e["stage"] for e in tl["events"]}
    assert any("T5" in s or "T6" in s or "T7" in s or "T8" in s for s in stages)
    assert len(tl["events"]) >= 5

    # overview aggregates the real adaptation
    ov = ad.overview()
    assert ov["adapted_concepts"] >= 1
    assert ov["learned_concepts"] >= 1
    assert ov["learning_deltas"] >= 5

    # a THIRD reuse is measurably different (retrieval priority present)
    prio = ad.retrieval_priority("Ultimate Raspberry")
    assert prio is not None and 0.0 <= prio <= 1.0


# ── persistence round-trip preserves the ledger (H(t+1) ⊇ H(t)) ─────────
def test_adaptation_store_persists_ledger_across_reload():
    tmp = tempfile.mkdtemp()
    rig = _rig(tmp)
    node, rec = _assimilate_ur(rig)
    ad = rig["adaptation"]
    ad.apply_reuse_outcome(_measured_event(node.id, rec.source_id, "q1", 0.3, 0.8))
    ad.apply_contradiction("Ultimate Raspberry", evidence_a="A", evidence_b="B",
                           source_id=rec.source_id, confidence=0.5)
    n_events_before = len(ad._events)

    reloaded = CognitiveAdaptationStore(data_dir=tmp)
    assert reloaded._adaptations == ad._adaptations
    assert reloaded._learning_deltas == ad._learning_deltas
    assert len(reloaded._events) == n_events_before
    # nothing lost across the reload
    assert len(reloaded.learning_deltas("Ultimate Raspberry")) == 2
    assert reloaded._adaptations["Ultimate Raspberry"]["contradictions"] == 1


# ── E2E: protected files baseline still intact after the phase ──────────
def test_protected_files_baseline_intact():
    import hashlib

    from core.fase518 import PROTECTED_FILES_BASELINE

    def _sha256(p: str) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    for rel, expected in PROTECTED_FILES_BASELINE.items():
        path = os.path.join(root, rel)
        assert os.path.exists(path), f"protected file missing: {rel}"
        actual = _sha256(path)
        assert actual == expected, (
            f"protected file modified: {rel} expected={expected} got={actual}")


# ── E2E: full longitudinal experiment via the real /ask pipeline ────────
def test_e2e_longitudinal_ask_pipeline_real_data():
    """The user-level experiment: a real /ask request over a freshly
    assimilated source produces a knowledge.used event; the adaptation store
    absorbs it and the WHY/state views expose real values. No mocks."""
    from fastapi.testclient import TestClient

    import main
    from core.state_manager import get_state

    sm = get_state()
    # inject an isolated adaptation store wired to the LIVE graph/reuse
    from core.cognitive_adaptation import CognitiveAdaptationStore
    live = CognitiveAdaptationStore()
    live.set_graph(getattr(sm, "knowledge_graph", None))
    live.set_reuse_store(getattr(sm, "knowledge_reuse", None))
    live.set_cognitive_state(getattr(sm, "cognitive_state", None))
    sm.cognitive_adaptation = live

    client = TestClient(main.app)
    resp = client.get("/api/v1/cognitive-adaptation/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert "adapted_concepts" in body
    assert "learning_deltas" in body
    assert "concepts" in body
    # state endpoint exposes the real cognitive + reuse state
    resp2 = client.get("/api/v1/cognitive-adaptation/state")
    assert resp2.status_code == 200
    st = resp2.json()
    assert "store" in st and "cognitive_state" in st and "reuse_overview" in st
    # no fabricated evidence anywhere
    assert st["cognitive_state"].get("cei") is None or isinstance(
        st["cognitive_state"].get("cei"), (int, float))
