"""Regression: published statistics must be deterministic.

Contract (TDD RED): published sets (``reasoning_types``, ``sources``,
``evidence_sources``, ``inference_types``) come from ``list(set(...))`` in
production, which is non-deterministic across processes. They must
preserve first-occurrence order of the underlying iteration, like the
certified ``dict.fromkeys`` pattern (RC-10 FASE 0).
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from core.cognitive.cognitive_response_builder import CognitiveResponseBuilder
from core.cognitive.evidence_graph import EvidenceGraph, EvidenceNode
from core.cognitive.evidence_synthesizer import EvidenceSynthesizer
from core.cognitive.inference_engine import InferenceEngine
from core.cognitive_router import CognitiveRouter
from core.interaction_orchestrator import InteractionOrchestrator
from core.knowledge_sufficiency_engine import KnowledgeSufficiencyEngine
from core.query_intent_classifier import QueryIntentClassifier
from core.reasoning_engine import ReasoningEngine

# --- 1. ReasoningEngine.get_statistics → reasoning_types -------------------


def test_reasoning_statistics_types_preserve_insertion_order():
    eng = ReasoningEngine()

    # Interleaved, repeated types: first-occurrence order is a, c, b.
    cache: dict[str, SimpleNamespace] = {}
    for idx, rtype in enumerate(["a", "c", "a", "b", "c", "b"]):
        cache[str(idx)] = SimpleNamespace(
            reasoning_type=rtype,
            confidence=0.5,
        )
    object.__setattr__(eng, "inference_cache", cache)

    stats = eng.get_statistics()

    assert stats["reasoning_types"] == ["a", "c", "b"], (
        f"set-order leaked: {stats['reasoning_types']}"
    )


# --- 2. EvidenceSynthesizer._extract_primary_claims → sources --------------


def test_primary_claim_sources_preserve_first_occurrence_order():
    synth = EvidenceSynthesizer()

    groups = [
        ("k1", [
            SimpleNamespace(
                weight=1.0,
                content="c",
                _activation=0.5,
                certainty_label="validated",
                source_origin="file:x",
            ),
            SimpleNamespace(
                weight=0.5,
                content="c2",
                _activation=0.4,
                certainty_label="validated",
                source_origin="web:y",
            ),
        ]),
        ("k2", [
            SimpleNamespace(
                weight=1.0,
                content="c3",
                _activation=0.6,
                certainty_label="witnessed",
                source_origin="file:x",  # repeat → already present
            ),
            SimpleNamespace(
                weight=0.3,
                content="c4",
                _activation=0.2,
                certainty_label="witnessed",
                source_origin="memory:z",
            ),
        ]),
    ]

    claims = synth._extract_primary_claims(groups)

    assert len(claims) == 2
    assert claims[0].sources == ["file:x", "web:y"], claims[0].sources
    assert claims[1].sources == ["file:x", "memory:z"], claims[1].sources


# --- 3+4. CognitiveResponseBuilder._compose_synthesis ----------------------


def _stub_graph(nodes_meta):
    nodes = [
        SimpleNamespace(source_type=st, source="x", label="n")
        for st in nodes_meta
    ]
    return SimpleNamespace(nodes=nodes, edges=[])


def _compose(builder, graph, inferences):
    return builder._compose_synthesis(
        narrative_result=SimpleNamespace(
            narrative="test",
            certainty_distribution={},
            structured={},
        ),
        synthesized=SimpleNamespace(
            knowledge_gaps=[],
            total_evidence=1,
            conflicts=[],
        ),
        inferences=inferences,
        conflicts=[],
        resolved_conflicts=[],
        graph=graph,
        consensus_result=None,
        confidence_breakdown=None,
        response_mode_result=None,
        sufficiency=None,
        raw_answer="raw",
        quality=SimpleNamespace(
            to_dict=lambda: {"overall": 0.5, "confidence": 0.8,
                             "coherence": 0.5, "coverage": 0.5}
        ),
        hypotheses=[
            SimpleNamespace(statement="h1", confidence=0.4, certainty_level="low"),
        ],
        metacognitive=SimpleNamespace(to_dict=lambda: {}),
        ranking_result=SimpleNamespace(to_dict=lambda: {"ranked": []}),
    )


def test_composed_evidence_sources_preserve_first_occurrence_order(tmp_path):
    builder = CognitiveResponseBuilder()
    # Replace evolution tracker: real one was not seeded in this test.
    builder.knowledge_evolution = SimpleNamespace(get_evolution_summary=lambda: {})

    graph = _stub_graph(
        ["file:x", "web:y", "file:x", "memory:z", "web:y"]
    )
    inferences = [SimpleNamespace(type="t1", strength=0.5, conclusion="c",
                                  confidence=0.5, basis=[], metadata={})]

    out = _compose(builder, graph, inferences)

    assert out.evidence_sources == ["file:x", "web:y", "memory:z"], (
        out.evidence_sources
    )
    assert out.inference_types == ["t1"], out.inference_types


def test_composed_inference_types_preserve_first_occurrence_order():
    builder = CognitiveResponseBuilder()
    builder.knowledge_evolution = SimpleNamespace(get_evolution_summary=lambda: {})

    graph = _stub_graph(["file:x"])
    inferences = [
        SimpleNamespace(type="deduction", strength=0.5, conclusion="c",
                        confidence=0.5, basis=[], metadata={}),
        SimpleNamespace(type="abduction", strength=0.4, conclusion="c2",
                        confidence=0.5, basis=[], metadata={}),
        SimpleNamespace(type="deduction", strength=0.3, conclusion="c3",
                        confidence=0.5, basis=[], metadata={}),
        SimpleNamespace(type="induction", strength=0.2, conclusion="c4",
                        confidence=0.5, basis=[], metadata={}),
        SimpleNamespace(type="abduction", strength=0.1, conclusion="c5",
                        confidence=0.5, basis=[], metadata={}),
    ]

    out = _compose(builder, graph, inferences)

    assert out.inference_types == ["deduction", "abduction", "induction"], (
        out.inference_types
    )


# --- 5. InferenceEngine._convergent_evidence → metadata["sources"] ----------


def test_convergent_evidence_sources_preserve_first_occurrence_order():
    def _mk(nid, act, origin):
        return EvidenceNode(
            id=nid,
            content=f"content {nid}",
            source_type="memory",
            source_origin=origin,
            confidence=0.9,
            relevance=0.8,
            weight=1.0,
            timestamp=0.0,
            concepts=["alpi"],
            _activation=act,
        )

    nodes = [
        _mk("n1", 0.9, "file:a.pdf"),
        _mk("n2", 0.8, "web:http://b"),
        _mk("n3", 0.7, "file:d.pdf"),
        _mk("n4", 0.6, "file:a.pdf"),  # repeat of file:a.pdf → already present
    ]
    inferences = InferenceEngine()._convergent_evidence(EvidenceGraph(nodes=nodes))

    assert len(inferences) == 1
    inf = inferences[0]
    assert inf.metadata["sources"] == ["file:a.pdf", "web:http://b", "file:d.pdf"], (
        f"set-order leaked: {inf.metadata['sources']}"
    )
    assert inf.metadata["concept"] == "alpi"
    assert inf.conclusion == "content n1; content n2; content n3"
    assert sorted(inf.basis) == ["n1", "n2", "n3", "n4"]
    assert inf.strength == 4
    assert inf.type == "convergent_evidence"


# --- 6. CognitiveRouter._run_language → "concepts" (set-slice bug repair) ---


def test_run_language_never_promotes_structural_understanding_keys_to_concepts():
    # ``_run_language`` sets ``understood=True`` from a truthy understanding dict,
    # but dict KEYS are structural ("tokens", "concepts", "entities", ...), not
    # concepts. HEAD enforced this only accidentally: the set-slice TypeError
    # fired AFTER ``understood = True`` and was swallowed, leaving concepts = [].
    # Opzione 1 restores that effective behaviour deliberately.
    router = CognitiveRouter.__new__(CognitiveRouter)
    stub_understanding = {
        "tokens": 1, "concepts": 2, "entities": 3, "syntax": 4,
        "semantics": 5, "intents": 6, "domains": 7, "features": 8,
        "relations": 9, "facts": 10, "topics": 11, "keywords": 12,
    }
    router._lang = type(
        "StubLang",
        (),
        {"understand": lambda self, q, e: stub_understanding},
    )()

    res = router._run_language("q", np.zeros(4))

    assert res["understood"] is True
    # Structural dict keys are NEVER emitted as concepts.
    assert res["concepts"] == [], f"leaked keys: {res['concepts']}"


# --- 7. QueryIntentClassifier → concepts ------------------------------------


def test_query_intent_concepts_preserve_first_occurrence_order():
    qic = QueryIntentClassifier()

    assert list(qic.analyze("Elenca Alpi, Apenini e Alpi Apenini").concepts) == [
        "Elenca", "Alpi", "Apenini", "elenca", "alpi", "apenini",
        "elenca alpi,", "alpi, apenini", "alpi apenini",
    ]
    assert list(qic.analyze("Quanti monti contiene l'Alpi?\nMonti Alpi").concepts) == [
        "Quanti", "Alpi", "Monti", "quanti", "monti", "contiene",
        "l'alpi", "alpi", "quanti monti", "monti contiene",
        "contiene l'alpi?", "l'alpi? monti", "monti alpi",
    ]
    assert list(qic.analyze("If Alpi is tall then Apenini rises").concepts) == [
        "Alpi", "Apenini", "alpi", "tall", "then", "apenini",
        "rises", "tall then", "then apenini", "apenini rises",
    ]
    assert list(qic._extract_concepts("gatti, cani e cavalli; gatti cani cavalli")) == [
        "gatti", "cani", "cavalli", "gatti, cani", "cavalli; gatti",
        "gatti cani", "cani cavalli",
    ]


# --- 8. KnowledgeSufficiencyEngine._extract_concepts ------------------------


def test_knowledge_sufficiency_concepts_preserve_first_occurrence_order():
    kse = KnowledgeSufficiencyEngine.__new__(KnowledgeSufficiencyEngine)

    assert list(kse._extract_concepts(
        "Python supporta oggetti, Java supporta classi, Python e Java"
    )) == [
        "python", "supporta", "oggetti", "java", "classi",
        "python supporta", "supporta oggetti,", "oggetti, java",
        "java supporta", "supporta classi,", "classi, python",
    ]


# --- 9. InteractionOrchestrator._extract_entities ---------------------------


def test_interaction_entities_preserve_first_occurrence_order():
    io = InteractionOrchestrator.__new__(InteractionOrchestrator)

    assert list(io._extract_entities(
        "Il sistema gestisce Parigi, Roma e Milano, poi Torino e Napoli"
    )) == ["Parigi", "Roma", "Milano", "Torino", "Napoli"]
