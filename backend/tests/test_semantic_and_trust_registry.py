"""Regression tests: semantic extraction rules (R1), canonical identity (R3),
multidimensional confidence (R4) and the "what I learned" report (R9).

Scope: the canonical `extract_knowledge` producer (not the lighter
semantic-learning path), the EnhancedKnowledgeGraph alias layer, the KAE
candidate confidence dimensions and the /knowledge/what-i-learned bucket
report. Read-only with respect to the canonical state: the module-scoped
conftest epoch isolates all persistence.
"""

import sys

import pytest

sys.path.insert(0, ".")

from core.candidate_knowledge import (
    STATE_VALIDATED,
    CandidateKnowledge,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_extraction import extract_knowledge

# ── R1 — propositional relation extraction (canonical producer) ─────────────

TEXT = """Python è un linguaggio di programmazione interpretato.
Python supporta la programmazione orientata agli oggetti.
Il framework Flask è scritto in Python.
Java è un altro linguaggio di programmazione."""


@pytest.fixture(scope="module")
def r1_result():
    return extract_knowledge(TEXT, source="probe_r1")


def test_r1_python_is_a_language(r1_result):
    assert ("Python", "is_a", "linguaggio di programmazione") in [
        (r.subject, r.predicate, r.object) for r in r1_result.relations
    ]


def test_r1_python_supports_oop(r1_result):
    assert ("Python", "supports", "programmazione orientata agli oggetti") in [
        (r.subject, r.predicate, r.object) for r in r1_result.relations
    ]


def test_r1_flask_written_in_python_not_is_a(r1_result):
    rels = [(r.subject, r.predicate, r.object) for r in r1_result.relations]
    assert ("Flask", "written_in", "Python") in rels
    assert ("Flask", "uses", "Python") not in rels
    assert ("Flask", "is_a", "Python") not in rels


def test_r1_java_is_a_language(r1_result):
    assert ("Java", "is_a", "linguaggio di programmazione") in [
        (r.subject, r.predicate, r.object) for r in r1_result.relations
    ]


def test_r1_filler_determiner_never_becomes_a_class():
    """Regression: a stacked indefinite determiner must not survive as the
    head of a taxonomic object. "Java e' un altro linguaggio" used to yield
    the junk class `altro linguaggio`; the class head is now `linguaggio`.
    The canonical long form must keep resolving to its domain phrase."""
    bare = extract_knowledge("Java è un altro linguaggio.", source="probe_r1_bare")
    rels = [(r.subject, r.predicate, r.object) for r in bare.relations]
    assert ("Java", "is_a", "linguaggio") in rels
    assert not [r for r in rels if r[2].split()[0].lower() in
                ("altro", "altra", "altri", "altre")]

    canonical = extract_knowledge(
        "Java è un altro linguaggio di programmazione.", source="probe_r1_full")
    rels_full = [(r.subject, r.predicate, r.object) for r in canonical.relations]
    assert ("Java", "is_a", "linguaggio di programmazione") in rels_full


def test_r1_languages_are_technologies_not_brands(r1_result):
    entities = {e.name: e.type for e in r1_result.entities}
    assert entities.get("Python") == "tecnologia"
    assert entities.get("Flask") == "tecnologia"


@pytest.fixture(scope="module")
def r3_graph():
    import numpy as np

    g = EnhancedKnowledgeGraph()
    # A standalone probe graph: give it a permissive explicit guard so the
    # read-only test can build its own nodes (the runtime guard remains KAE).
    g.set_write_guard(lambda *a, **k: True)
    nid = g.add_node(
        "Python", "concept", np.zeros(8),
        aliases=["Python language", "linguaggio python"],
    )
    return g, nid


def test_r3_aliases_resolve(r3_graph):
    g, nid = r3_graph
    node = g.find_node("Python language")
    assert node is not None and node.id == nid
    assert g.find_node("linguaggio python").id == nid


def test_r3_alias_dedup_collapses(r3_graph):
    g, nid = r3_graph
    again = g.add_node("linguaggio python", "concept")
    assert again == nid


def test_r3_add_alias_to_node(r3_graph):
    g, nid = r3_graph
    assert g.add_alias_to_node(nid, "Py") is True
    assert g.find_node("py").id == nid


# ── R4 — multidimensional confidence persisted (KAE chain) ──────────────────

@pytest.fixture(scope="module")
def r4_validated():

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda *a, **k: True)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    cand = kae.submit_candidate(
        "Python", "is_a", "linguaggio di programmazione",
        source="file:tutorial_python.md", extraction_confidence=0.95,
        evidence=["guida ufficiale", "esempi pratici", "tutorial ufficiale"],
        independent_sources=2,
        context="Python è un linguaggio di programmazione",
    )
    _state = kae.validate_candidate(cand.id)
    return kae, cand, kg


def test_r4_five_dimensions_persisted(r4_validated):
    kae, cand, _ = r4_validated
    c = kae.candidates.get(cand.id)
    assert c is not None and c.state == STATE_VALIDATED
    d = c.to_dict()
    for k in ("semantic_confidence", "validation_confidence",
              "evidence_confidence", "acquisition_confidence",
              "consolidation_confidence"):
        assert k in d, k
        assert 0.0 <= d[k] <= 1.0, (k, d[k])


def test_r4_consolidation_reflects_validation(r4_validated):
    kae, cand, kg = r4_validated
    c = kae.candidates.get(cand.id)
    d = c.to_dict()
    assert d["consolidation_confidence"] == pytest.approx(
        d["validation_confidence"], abs=0.01
    )
    assert len(kg.edges) == 1, "a validated candidate must consolidate an edge"


def test_r4_roundtrip_preserves_dimensions(r4_validated):
    kae, cand, _ = r4_validated
    d = kae.candidates.get(cand.id).to_dict()
    restored = CandidateKnowledge.from_dict(d)
    assert restored is not None
    for k in ("semantic_confidence", "validation_confidence",
              "evidence_confidence", "acquisition_confidence",
              "consolidation_confidence"):
        assert restored.to_dict()[k] == pytest.approx(d[k], abs=0.002)


def test_r4_legacy_candidate_defaults_zero():
    """Old persisted candidates (no dims) must deserialize without error and
    report 'unmeasured' (0.0), never crash."""
    legacy = CandidateKnowledge.from_dict({
        "subject": "Python", "predicate": "is_a",
        "object": "linguaggio di programmazione", "confidence": 0.6,
    })
    assert legacy is not None
    assert legacy.semantic_confidence == 0.0
    assert legacy.consolidation_confidence == 0.0


# ── R9 — "what I learned" distinct buckets ──────────────────────────────────

def test_r9_endpoint_returns_distinct_buckets():
    from fastapi.testclient import TestClient

    import main as app_module
    from core.state_manager import get_state

    # Reuse the same module epoch (conftest) instead of touching canonical.
    st = get_state()
    acquisition = getattr(st, "acquisition", None)
    assert acquisition is not None, "KAE must be wired in the test state"

    # Submit + validate a real candidate so the report has non-zero buckets.
    cand = acquisition.submit_candidate(
        "R9Probe", "is_a", "concetto di test",
        source="file:probe_r9.md", extraction_confidence=0.9,
        evidence=["prova"], independent_sources=1,
    )
    acquisition.validate_candidate(cand.id)

    client = TestClient(app_module.app)
    resp = client.get("/api/v1/knowledge/what-i-learned")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for bucket in ("osservazioni", "osservazioni_nuove",
                   "candidati_pending", "candidati_validati",
                   "candidati_rifiutati", "candidati_conflitti",
                   "candidati_obsoleti", "candidati_totali",
                   "acquisizioni", "relazioni", "inferenze",
                   "non_verificati", "duplicati_collassati", "quality"):
        assert bucket in body, bucket
    assert body["candidati_totali"] >= 1
    assert isinstance(body["acquisizioni"], int)
    assert isinstance(body["non_verificati"], int)
    # R10 — quality is structurally computed, never a bare count.
    q = body["quality"]
    assert "quality" in q and "dimensions" in q and "volume" in q
    assert 0.0 <= q["quality"] <= 1.0


# ── R5 — lifecycle transition table enforcement ─────────────────────────────

def test_r5_legacy_pending_maps_to_candidate():
    from core.knowledge_lifecycle import STATE_CANDIDATE, can_transition
    assert can_transition("pending", "validated")
    assert can_transition("pending", "conflicting")
    assert can_transition(STATE_CANDIDATE, "validated")
    assert can_transition(STATE_CANDIDATE, "rejected")


def test_r5_table_roundtrip_from_pending_to_consolidated():
    """The real KAE path pending -> validated -> acquired -> consolidated is
    legal end-to-end (legacy `pending` == formal CANDIDATE)."""
    from core.knowledge_lifecycle import can_transition
    path = ["pending", "validated", "acquired", "consolidated"]
    for src, dst in zip(path, path[1:]):
        assert can_transition(src, dst), f"{src} -> {dst}"

    # Rejected/obsolete are terminal-exits; a closed fact never re-populates.
    assert not can_transition("obsolete", "acquired")
    assert not can_transition("obsolete", "consolidated")
    assert not can_transition("rejected", "validated")


def test_r5_update_state_accepts_valid_transitions():

    from core.candidate_knowledge import (
        STATE_CONFLICTING,
        STATE_REJECTED,
        STATE_VALIDATED,
    )

    g = EnhancedKnowledgeGraph()
    g.set_write_guard(lambda *a, **k: True)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=g)
    store = kae.candidates
    cand = kae.submit_candidate(
        "R5Probe", "is_a", "concetto di test",
        source="file:probe_r5.md", extraction_confidence=0.8,
        evidence=["prova"], independent_sources=1,
    )
    # legal: pending -> validated
    assert store.update_state(cand.id, STATE_VALIDATED, reason="ok") is True
    # legal: validated -> conflicting (arbitration re-opens it)
    assert store.update_state(cand.id, STATE_CONFLICTING, reason="conflict") is True
    # legal: conflicting -> validated (re-validated after arbitration)
    assert store.update_state(cand.id, STATE_VALIDATED, reason="arbitrated") is True
    # legal: validated -> rejected
    assert store.update_state(cand.id, STATE_REJECTED, reason="disproved") is True
    c = store.get(cand.id)
    assert c is not None and c.state == STATE_REJECTED


# ── R8 — consolidation score quality factors ────────────────────────────────

def test_r8_occurrences_do_not_inflate_score():
    from core.knowledge_consolidation import KnowledgeConsolidationSystem

    sys = KnowledgeConsolidationSystem()
    # Re-encountering the same fact (sources/uses growing) saturates: going
    # from 10 -> 10000 sources / 10 -> 500 uses adds ~0 score.
    a = sys.score(confidence=0.6, sources=10, uses=10, connections=2)
    b = sys.score(confidence=0.6, sources=10000, uses=500, connections=2)
    assert abs(b - a) < 0.001, (a, b)
    assert a <= 1.0 and b <= 1.0


def test_r8_contradictions_and_duplicates_reduce_score():
    from core.knowledge_consolidation import KnowledgeConsolidationSystem

    sys = KnowledgeConsolidationSystem()
    base = sys.score(confidence=0.6, sources=3, uses=3, connections=2)
    degraded = sys.score(
        confidence=0.6, sources=3, uses=3, connections=2,
        contradiction_count=2, duplicate_count=3,
    )
    assert degraded < base
    # penalties: contradiction -min(0.10,0.06)=-0.06; dup -min(0.10,0.06)=-0.06
    assert abs(degraded - (base - 0.12)) < 0.011, (base, degraded)


def test_r8_consistency_dimensions_bonus():
    from core.knowledge_consolidation import KnowledgeConsolidationSystem

    sys = KnowledgeConsolidationSystem()
    plain = sys.score(confidence=0.6, sources=3, uses=3, connections=2)
    consistent = sys.score(
        confidence=0.6, sources=3, uses=3, connections=2,
        semantic_consistency=1.0, temporal_consistency=1.0,
    )
    assert consistent >= plain
    # Semantics bound the bonus so a single dim never overpowers confidence.
    assert consistent - plain <= 0.101


# ── R10 — structural knowledge quality score ────────────────────────────────

def test_r10_quality_is_not_volume():
    import numpy as np

    from core.knowledge_quality import knowledge_quality_score

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda *a, **k: True)

    def add(label, verified, uses=0, alias=None, relations=0):
        nid = kg.add_node(
            label, "concept", np.zeros(8), aliases=[alias] if alias else [],
        )
        kg.nodes[nid].verified = verified
        kg.nodes[nid].conversation_uses = uses
        return nid

    # A: many concepts but duplicated + unverified + no relations.
    a_kg = EnhancedKnowledgeGraph()
    a_kg.set_write_guard(lambda *a, **k: True)
    for i in range(20):
        nid = a_kg.add_node(f"Concetto{i}", "concept", np.zeros(8))
        a_kg.nodes[nid].verified = False

    b_kg = EnhancedKnowledgeGraph()
    b_kg.set_write_guard(lambda *a, **k: True)
    n1 = b_kg.add_node("ConcettoReale", "concept", np.zeros(8))
    n2 = b_kg.add_node("ConcettoCorrelato", "concept", np.zeros(8))
    b_kg.nodes[n1].verified = True
    b_kg.nodes[n2].verified = True
    b_kg.nodes[n1].conversation_uses = 5
    b_kg.add_edge(n1, n2, "related_to")
    b_kg.set_consolidation(n1, 0.9)
    b_kg.set_consolidation(n2, 0.9)

    # A duplicated candidate store vs a clean one.
    from core.candidate_knowledge import CandidateKnowledge, CandidateKnowledgeStore
    store_a = CandidateKnowledgeStore()
    store_b = CandidateKnowledgeStore()
    for i in range(40):
        c = CandidateKnowledge(
            subject="ConcettoX", predicate="is_a", object="concetto duplicato",
            confidence=0.5, source="file:dup.md",
        )
        c.source_hits = 3
        store_a._candidates[c.id] = c
    c = CandidateKnowledge(
        subject="ConcettoReale", predicate="is_a", object="concetto vero",
        confidence=0.9, source="file:vera.md",
    )
    c.source_hits = 1
    c.state = STATE_VALIDATED
    store_b._candidates[c.id] = c

    qa = knowledge_quality_score(kg=a_kg, candidates=store_a)
    qb = knowledge_quality_score(kg=b_kg, candidates=store_b)
    assert qa["volume"]["nodes"] == 20
    assert qb["volume"]["nodes"] == 2
    assert qa["volume"]["candidates"] == 40
    # R10 — quality(B) > quality(A) even though volume(A) >> volume(B).
    assert qb["quality"] > qa["quality"], (qa["quality"], qb["quality"])
    for dim, val in qb["dimensions"].items():
        assert 0.0 <= val <= 1.0, (dim, val)


def test_r10_trust_registry_roundtrip():
    from core.knowledge_quality import TrustRegistry

    reg = TrustRegistry()
    reg.observe("file:tutorial.md", verified=True)
    reg.observe("file:tutorial.md", verified=True)
    reg.observe("web:forum", contradictory=True)
    trust_file = reg.trust("file:tutorial.md")
    trust_web = reg.trust("web:forum")
    assert trust_file > trust_web

    data = reg.to_dict()
    reg2 = TrustRegistry()
    reg2.from_dict(data)
    assert reg2.trust("file:tutorial.md") == trust_file
    assert reg2.trust("web:forum") == trust_web
    # Restored registry can keep observing.
    reg2.observe("file:tutorial.md", verified=True)
    assert reg2.trust("file:tutorial.md") >= trust_file
