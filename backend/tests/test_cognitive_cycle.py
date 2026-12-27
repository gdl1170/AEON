from __future__ import annotations

import numpy as np

from core.cognitive_cycle import CognitiveCycle
from core.cognitive_memory_controller import CognitiveMemoryController
from core.evolutionary_memory import EvolutionaryMemory
from core.memory_of_change import MemoryOfChange
from core.prediction_engine import PredictionEngine
from core.reality_alignment import RealityAlignment
from core.world_model import WorldModel
from models.epistemic_models import EpistemicKind


def _make_cmc():
    memory = type("M", (), {
        "retrieve": lambda *a, **kw: [],
        "consolidated": type("C", (), {"add": lambda *a, **kw: None})(),
        "ephemeral": type("E", (), {"add": lambda *a, **kw: None})(),
    })()
    ontology = type("O", (), {
        "extract_entities": lambda *a, **kw: [],
        "find_node": lambda *a, **kw: None,
    })()
    procedural = type("P", (), {
        "search": lambda *a, **kw: [],
        "get_statistics": lambda: {},
    })()
    experience = type("X", (), {
        "record_experience": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    validation = type("V", (), {
        "register_knowledge": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    def embed_fn(x):
        return np.zeros(384)
    return CognitiveMemoryController(memory, ontology, procedural, experience, validation, embed_fn)


def _ortho_embed(text: str) -> np.ndarray:
    m = {"A": [1, 0, 0, 0], "B": [0, 1, 0, 0],
         "C": [0, 0, 1, 0], "D": [0, 0, 0, 1]}
    return np.asarray(m.get(text.upper(), [0, 0, 0, 0]), dtype=float)


def _token_embed(text: str) -> np.ndarray:
    vec = np.zeros(16)
    for token in text.lower().split():
        idx = sum(ord(c) for c in token) % 16
        vec[idx] += 1.0
    return vec


def _make_cycle(embed_fn=_token_embed):
    cmc = _make_cmc()
    cycle = CognitiveCycle(
        embed_fn=embed_fn,
        prediction_engine=PredictionEngine(embed_fn=embed_fn),
        memory_of_change=MemoryOfChange(),
        memory=None,
        cmc=cmc,
        air=None,
        world_model=None,
        reality_alignment=None,
        curiosity_engine=None,
        observatory=None,
        event_bus=None,
    )
    return cycle, cmc


def _make_cycle_full(embed_fn=_token_embed):
    """Cycle with the real world model + reality alignment wired in, so the
    alignment decision is computed from real evidence (improvement pass)."""
    cmc = _make_cmc()
    world_model = WorldModel(memory=EvolutionaryMemory())
    reality_alignment = RealityAlignment(embed_fn=embed_fn)
    cycle = CognitiveCycle(
        embed_fn=embed_fn,
        prediction_engine=PredictionEngine(embed_fn=embed_fn),
        memory_of_change=MemoryOfChange(),
        memory=None,
        cmc=cmc,
        air=None,
        world_model=world_model,
        reality_alignment=reality_alignment,
        curiosity_engine=None,
        observatory=None,
        event_bus=None,
    )
    return cycle, cmc, world_model, reality_alignment


# ── 1. Learning benchmark: A→B→C→D improves prediction ──

def test_prediction_engine_learns_ab_relation():
    pe = PredictionEngine(embed_fn=_ortho_embed)
    pred = None
    last = None
    for t in ["A", "B", "C", "D"]:
        v = _ortho_embed(t)
        if last is not None:
            pe.observe(pred, v)
            pe.update(last, v, source=t)
        pred = pe.predict(v)
        last = v

    pred_a = pe.predict(_ortho_embed("A"))
    dist_b = float(np.linalg.norm(pred_a.prediction - _ortho_embed("B")))
    dist_c = float(np.linalg.norm(pred_a.prediction - _ortho_embed("C")))
    assert dist_b < dist_c, f"A->B not learned: d(B)={dist_b}, d(C)={dist_c}"


def test_cycle_learning_reduces_prediction_error():
    cycle, _ = _make_cycle(embed_fn=_ortho_embed)
    seq = ["A", "B", "C", "D"]

    pass1 = []
    for t in seq:
        r = cycle.step(t, source="user", confidence=0.7)
        if r.prediction_error is not None:
            pass1.append(r.prediction_error.magnitude)

    pass2 = []
    for t in seq:
        r = cycle.step(t, source="user", confidence=0.7)
        if r.prediction_error is not None:
            pass2.append(r.prediction_error.magnitude)

    assert sum(pass2) < sum(pass1)
    assert cycle.step_count == 8
    metrics = cycle.get_metrics()
    assert metrics["predictions"]["mean_prediction_error"] > 0
    assert metrics["predictions"]["transitions_learned"] > 0


# ── 2. Memory benchmark: knowledge stored and retrievable ──

def test_memory_benchmark_store_and_probe():
    cycle, cmc = _make_cycle()
    cycle.step("il cielo è blu", source="user", confidence=0.8)
    cycle.step("l'acqua bolle a 100 gradi", source="web", confidence=0.9)

    assert cycle.probe("il cielo è blu") > 0.0
    assert cycle.probe("l'acqua bolle a 100 gradi") > 0.0
    hits = cmc.retrieve("il cielo è blu", top_k=5)
    assert len(hits) >= 1
    assert cmc.metrics.total_entries >= 2


# ── 3. Contradiction benchmark ──

def test_contradiction_detected():
    cycle, cmc = _make_cycle()
    cycle.step("il cielo è blu", source="user", confidence=0.8)
    r2 = cycle.step("il cielo non è blu", source="web", confidence=0.8)

    assert r2.belief is not None
    assert r2.belief["status"] == "conflict"
    assert len(cmc.get_conflicts()) >= 1
    conflict_beliefs = [b for b in cycle.memory_of_change.get_beliefs()
                        if b.status == "conflict"]
    assert len(conflict_beliefs) >= 1


# ── 4. Belief revision benchmark: v1 → evidence → CONFLICT → v2 ──

def test_belief_revision_traceable():
    cycle, _ = _make_cycle()
    cycle.step("la terra è piatta", source="user", confidence=0.8)
    r2 = cycle.step("la terra non è piatta", source="sensor", confidence=0.9)

    assert r2.revision is not None
    assert r2.revision["conflict_id"]
    assert r2.revision["status_old"] == "uncertain"
    assert r2.revision["status_new"] == "conflict"

    revisions = cycle.memory_of_change.get_revisions()
    assert len(revisions) == 1
    rev = revisions[0]
    assert rev.conflict_id
    assert rev.confidence_old == 0.8

    old_belief = cycle.memory_of_change.find_belief("la terra è piatta")
    assert old_belief is not None
    assert old_belief.status == "conflict"
    assert old_belief.version >= 2

    cycle.memory_of_change.mark_revision_correct(rev.revision_id, True)
    metrics = cycle.memory_of_change.get_metrics()
    assert metrics["revision_accuracy"] > 0.0


# ── 5. Anti-self-confirmation benchmark ──

def test_internal_provenance_cannot_certify_fact():
    cycle, _ = _make_cycle()
    cycle.step("i neuroni si sincronizzano", source="internal_inference", confidence=0.95)
    b = cycle.memory_of_change.find_belief("i neuroni si sincronizzano")
    assert b is not None
    assert b.kind == EpistemicKind.INFERENCE
    assert b.kind != EpistemicKind.FACT
    assert b.independent_sources == []


def test_fact_requires_two_independent_external_sources():
    cycle, _ = _make_cycle()
    cycle.step("acqua bolle a 100 gradi", source="user", confidence=0.7)
    cycle.step("acqua bolle a 100 gradi", source="internal_inference", confidence=0.95)
    b = cycle.memory_of_change.find_belief("acqua bolle a 100 gradi")
    assert b is not None
    assert b.kind != EpistemicKind.FACT
    assert len(b.independent_sources) == 1

    cycle.step("acqua bolle a 100 gradi", source="web", confidence=0.9)
    b = cycle.memory_of_change.find_belief("acqua bolle a 100 gradi")
    assert b.kind == EpistemicKind.FACT
    assert len(b.independent_sources) == 2


# ── 6. Forgetting benchmark: belief store does not decay ──

def test_forgetting_belief_survives_new_learning():
    cycle, _ = _make_cycle()
    cycle.step("il cielo è blu", source="user", confidence=0.8)
    probe_before = cycle.probe("il cielo è blu")

    for i in range(5):
        cycle.step(f"fatto irrelato numero {i}", source="web", confidence=0.6)

    b = cycle.memory_of_change.find_belief("il cielo è blu")
    assert b is not None
    assert b.confidence == 0.8

    probe_after = cycle.probe("il cielo è blu")
    assert probe_after >= probe_before - 0.3

    metrics = cycle.get_metrics()
    assert metrics["forgetting"]["decay_free"] is True


# ── Metrics / persistence ──

def test_metrics_exposed():
    cycle, _ = _make_cycle()
    cycle.step("il cielo è blu", source="user", confidence=0.8)
    cycle.step("il cielo non è blu", source="web", confidence=0.8)
    m = cycle.get_metrics()
    assert "steps" in m
    assert "provenance_completeness" in m
    assert m["provenance_completeness"] == 1.0
    assert "belief_revision_accuracy" in m
    assert m["predictions"]["ece"] >= 0.0
    assert m["predictions"]["brier_score"] >= 0.0


def test_persistence_roundtrip():
    cycle, _ = _make_cycle()
    cycle.step("il cielo è blu", source="user", confidence=0.8)
    cycle.step("il cielo non è blu", source="sensor", confidence=0.9)

    data = cycle.persist()
    assert data["memory_of_change"]["beliefs"]
    assert data["prediction_engine"]["transitions"]

    cycle2 = CognitiveCycle(embed_fn=_token_embed, cmc=_make_cmc())
    cycle2.restore(data)
    assert len(cycle2.memory_of_change.get_beliefs()) == 2
    assert cycle2.prediction_engine.get_metrics()["transitions_learned"] == 1
    assert cycle2.memory_of_change.get_revisions()


def test_result_structure_and_kinds():
    cycle, _ = _make_cycle()
    r = cycle.step("il cielo è blu", source="user", confidence=0.8)
    d = r.to_dict()
    assert d["step_id"]
    assert d["text"] == "il cielo è blu"
    assert d["source"] == "user"
    assert d["embedded"] is True
    assert d["next_prediction"]["prediction"] is not None

    assert cycle.memory_of_change.resolve_kind("user") == EpistemicKind.OBSERVATION
    assert cycle.memory_of_change.resolve_kind("web") == EpistemicKind.CLAIM
    assert cycle.memory_of_change.resolve_kind("internal_inference") == EpistemicKind.INFERENCE
    assert cycle.memory_of_change.resolve_kind("internal_hypothesis") == EpistemicKind.HYPOTHESIS


# ── 7. Reality alignment + world-model feedback (improvement pass) ──

def test_alignment_computed_not_none():
    """compute_alignment() is called with real arguments, so alignment is a
    real number and the reality layer records the observation (case A)."""
    cycle, _, _wm, ra = _make_cycle_full(embed_fn=_ortho_embed)
    r = cycle.step("A", source="user", confidence=0.8)
    assert r.alignment is not None
    assert 0.0 <= r.alignment <= 1.0
    assert ra.state.total_observations >= 1
    assert cycle.alignment_cache


def test_prediction_error_registered():
    """A real prediction error > 0 is produced and registered on the step
    (case B: prediction -> observation -> error -> alignment)."""
    cycle, _, _wm, _ra = _make_cycle_full(embed_fn=_ortho_embed)
    cycle.step("A", source="user", confidence=0.8)
    r2 = cycle.step("B", source="user", confidence=0.8)
    assert r2.prediction_error is not None
    assert r2.prediction_error.magnitude > 0
    assert r2.alignment is not None


def test_world_model_query_feedback():
    """The world model is queried after incorporate, so its evidence
    (reliability) feeds the alignment decision (case C)."""
    cycle, _, wm, _ra = _make_cycle_full(embed_fn=_ortho_embed)
    cycle.step("il cielo è blu", source="user", confidence=0.9)
    r2 = cycle.step("il cielo è blu", source="user", confidence=0.9)
    entity = wm.query("il cielo è blu")
    assert entity is not None
    assert entity["reliability"] >= 0.8
    assert r2.alignment is not None


def test_no_fabricated_alignment_when_unwired():
    """Without a reality-alignment component no value is invented — alignment
    stays None instead of a fake constant (case D)."""
    cycle, _ = _make_cycle()
    r = cycle.step("il cielo è blu", source="user", confidence=0.8)
    assert r.alignment is None
