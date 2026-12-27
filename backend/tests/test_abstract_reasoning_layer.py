"""Abstract Reasoning Layer (ARL): astrazione concettuale ibrida.

Verifica:
  1. Il livello di astrazione è una gerarchia 1-5 (concreta → universale).
  2. AbstractConcept espone origine, principi, analogie, confidence, livello
     e stato di validazione (formato spec §output).
  3. NeuralPatternNetwork riconosce strutture, pattern e analogie tra domini.
  4. SymbolicReasoningEngine verifica coerenza e individua contraddizioni.
  5. ConceptSynthesizer produce candidati concettuali con confidence e livello.
  6. ARL.abstract non solleva mai eccezioni (input vuoti/rotti inclusi).
  7. ARL.submit sottopone i concetti al CandidateKnowledgeStore (pending):
     vincolo fondamentale — nessuna scrittura diretta nel Knowledge Graph.
  8. Persistenza: to_dict/restore e registrazione in persistence.
"""
from __future__ import annotations

import numpy as np

from core.abstract_reasoning_layer import (
    AbstractConcept,
    AbstractionLevel,
    AbstractReasoningLayer,
    ConceptSynthesizer,
    NeuralPatternNetwork,
    SymbolicReasoningEngine,
)
from core.candidate_knowledge import STATE_PENDING

ITEMS = [
    {"label": "sistemi complessi adattivi", "domain": "biologia",
     "features": ["sistema", "adattivo", "emergenza", "rete"]},
    {"label": "reti neurali profonde", "domain": "reti neurali",
     "features": ["rete", "adattivo", "apprendimento", "emergenza"]},
    {"label": "omeostasi biologica", "domain": "biologia",
     "features": ["feedback", "equilibrio", "stabilita"]},
]


def _concept(**overrides):
    defaults = dict(
        label="sistemi complessi adattivi",
        origin=["biologia", "reti neurali"],
        principles=["pattern recognition", "teoria dei sistemi"],
        analogies=["biologia ↔ reti neurali"],
        confidence=0.62,
        abstraction_level=AbstractionLevel.SYSTEMIC.value,
    )
    defaults.update(overrides)
    return AbstractConcept(**defaults)


class TestAbstractionLevel:
    def test_levels_are_ordered_1_to_5(self):
        assert AbstractionLevel.CONCRETE.value == 1
        assert AbstractionLevel.CATEGORICAL.value == 2
        assert AbstractionLevel.STRUCTURAL.value == 3
        assert AbstractionLevel.SYSTEMIC.value == 4
        assert AbstractionLevel.UNIVERSAL.value == 5


class TestAbstractConcept:
    def test_required_fields(self):
        c = _concept()
        assert c.label
        assert c.origin
        assert c.principles
        assert c.analogies
        assert 0.0 <= c.confidence <= 1.0
        assert c.abstraction_level >= 1
        assert c.validation_state == "candidate"

    def test_render_matches_required_output(self):
        d = _concept().render()
        assert d["concetto_candidato"] == "sistemi complessi adattivi"
        assert d["origine"] == ["biologia", "reti neurali"]
        assert d["principi_utilizzati"]
        assert d["analogie_individuate"]
        assert d["confidence"] == 0.62
        assert d["livello_astrazione"]
        assert d["stato"] == "candidate"
        assert d["necessita"] == "validazione"

    def test_confidence_and_level_clamped(self):
        c = _concept(confidence=1.7, abstraction_level=99)
        assert c.confidence == 1.0
        assert c.abstraction_level == AbstractionLevel.UNIVERSAL.value

    def test_empty_label_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            AbstractConcept(label="  ")

    def test_to_dict_roundtrip(self):
        c = _concept()
        restored = AbstractConcept.from_dict(c.to_dict())
        assert restored is not None
        assert restored.label == c.label
        assert restored.origin == c.origin
        assert restored.principles == c.principles
        assert restored.analogies == c.analogies
        assert restored.confidence == c.confidence
        assert restored.abstraction_level == c.abstraction_level

    def test_from_dict_rejects_garbage(self):
        assert AbstractConcept.from_dict(None) is None
        assert AbstractConcept.from_dict({"label": ""}) is None


class TestNeuralPatternNetwork:
    def test_detects_structural_pattern(self):
        npn = NeuralPatternNetwork()
        patterns = npn.detect_structures(ITEMS)
        assert patterns
        grouped = [p for p in patterns if len(p.members) >= 2]
        assert grouped
        assert grouped[0].strength > 0.0

    def test_finds_cross_domain_analogy(self):
        npn = NeuralPatternNetwork()
        analogies = npn.find_analogies(ITEMS)
        assert analogies
        an = analogies[0]
        assert an.source != an.target
        assert an.shared_features
        assert an.strength > 0.0
        assert an.describe()

    def test_no_analogy_within_single_domain(self):
        npn = NeuralPatternNetwork()
        same = [
            {"label": "a", "domain": "bio", "features": ["x", "y"]},
            {"label": "b", "domain": "bio", "features": ["x", "y"]},
        ]
        assert npn.find_analogies(same) == []

    def test_empty_inputs(self):
        npn = NeuralPatternNetwork()
        assert npn.detect_structures([]) == []
        assert npn.find_analogies([]) == []

    def test_embedding_similarity(self):
        npn = NeuralPatternNetwork()
        a = {"label": "x", "domain": "d1", "features": ["x", "y", "z", "w"],
             "embedding": np.array([1.0, 0.0])}
        b = {"label": "y", "domain": "d2", "features": ["x", "y", "z", "w"],
             "embedding": np.array([0.9, 0.1])}
        patterns = npn.detect_structures([a, b])
        assert any(len(p.members) >= 2 for p in patterns)

    def test_classify_kinds(self):
        npn = NeuralPatternNetwork()
        assert npn._classify(["causa", "effetto"]) == "causal"
        assert npn._classify(["sistema", "feedback"]) == "systemic"
        assert npn._classify(["a", "b", "c", "d"]) == "structural"


class TestSymbolicReasoningEngine:
    def test_coherent_concept(self):
        sre = SymbolicReasoningEngine()
        r = sre.check_coherence(_concept())
        assert r["coherent"] is True
        assert r["score"] == 1.0

    def test_incoherent_concept_flagged(self):
        sre = SymbolicReasoningEngine()
        c = _concept(origin=[], analogies=["a ↔ b"])
        r = sre.check_coherence(c)
        assert r["coherent"] is False
        assert r["issues"]

    def test_contradictory_knowledge_lowers_confidence(self):
        sre = SymbolicReasoningEngine()
        c = _concept()
        r = sre.verify_inference(c, [
            {"subject": "sistemi complessi adattivi", "predicate": "contradicts",
             "object": "x"},
        ])
        assert r["issues"] == ["conoscenza_contraddittoria"]
        assert r["adjustment"] < 0

    def test_detect_contradictions_finds_duplicates(self):
        sre = SymbolicReasoningEngine()
        c1 = _concept(label="stesso concetto")
        c2 = _concept(label="Stesso concetto")
        cons = sre.detect_contradictions([c1, c2])
        assert cons and cons[0]["type"] == "duplicato"


class TestConceptSynthesizer:
    def test_synthesizes_candidate_concept(self):
        npn = NeuralPatternNetwork()
        synth = ConceptSynthesizer()
        pattern = npn.detect_structures(ITEMS)[0]
        analogies = npn.find_analogies(ITEMS)
        concept = synth.synthesize(pattern, analogies,
                                   ["biologia", "reti neurali"], source="test")
        assert concept.validation_state == "candidate"
        assert concept.origin
        assert concept.principles
        assert concept.analogies
        assert 0.0 < concept.confidence <= 0.95
        assert concept.abstraction_level >= AbstractionLevel.STRUCTURAL.value

    def test_single_concrete_item_stays_concrete(self):
        npn = NeuralPatternNetwork()
        synth = ConceptSynthesizer()
        pattern = npn.detect_structures(
            [{"label": "osservazione isolata", "domain": "d",
              "features": ["dato"]}])[0]
        concept = synth.synthesize(pattern, [], ["d"], source="test")
        assert concept.abstraction_level == AbstractionLevel.CONCRETE.value


class TestAbstractReasoningLayer:
    def test_abstract_produces_candidates(self):
        arl = AbstractReasoningLayer()
        concepts = arl.abstract(ITEMS, source="test")
        assert concepts
        for c in concepts:
            assert c.validation_state == "candidate"
            assert c.confidence >= 0.2

    def test_abstract_never_raises_on_bad_input(self):
        arl = AbstractReasoningLayer()
        assert arl.abstract(None) == []
        assert arl.abstract([]) == []
        assert arl.abstract(["not a dict"]) == []
        assert arl.abstract([{"label": ""}]) == []
        assert arl.abstract([{"label": "x", "features": [1, 2, "c"]}]) is not None

    def test_submit_creates_pending_candidates(self):
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        arl = AbstractReasoningLayer()
        acq = KnowledgeAcquisitionEngine()
        concepts = arl.abstract(ITEMS, source="test")
        summary = arl.submit(acq, concepts, source="test")
        assert summary["submitted"] == len(concepts)
        pending = acq.candidates.pending()
        assert len(pending) == len(concepts)
        assert all(c.state == STATE_PENDING for c in pending)

    def test_submit_never_writes_to_knowledge_graph(self):
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        kg = EnhancedKnowledgeGraph()
        edges_before = len(kg.edges)
        nodes_before = len(kg.nodes)
        arl = AbstractReasoningLayer()
        acq = KnowledgeAcquisitionEngine(knowledge_graph=kg)
        concepts = arl.abstract(ITEMS, source="test")
        arl.submit(acq, concepts, source="test")
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before

    def test_submit_noop_without_acquisition(self):
        arl = AbstractReasoningLayer()
        summary = arl.submit(None, arl.abstract(ITEMS))
        assert summary["submitted"] == 0

    def test_recent_and_stats(self):
        arl = AbstractReasoningLayer()
        concepts = arl.abstract(ITEMS, source="test")
        for c in concepts:
            arl._record(c)
        assert len(arl.recent(10)) == len(concepts)
        stats = arl.stats()
        assert stats["total_generated"] == len(concepts)
        assert stats["history_size"] == len(concepts)

    def test_embed_fn_is_used(self):
        calls = []

        def embed(text):
            calls.append(text)
            return np.ones(8)

        arl = AbstractReasoningLayer(embed_fn=embed)
        arl.abstract([{"label": "qualcosa di nuovo", "domain": "d"}])
        assert calls

    def test_persistence_roundtrip(self):
        arl = AbstractReasoningLayer()
        concepts = arl.abstract(ITEMS, source="test")
        for c in concepts:
            arl._record(c)
        data = arl.to_dict()
        arl2 = AbstractReasoningLayer()
        assert arl2.restore(data) is True
        assert arl2.stats() == arl.stats()
        assert arl2.recent(5)[0].label == concepts[0].label

    def test_restore_rejects_garbage(self):
        arl = AbstractReasoningLayer()
        assert arl.restore(None) is False
        assert arl.restore("garbage") is False

    def test_submit_lowercase_labels_now_submitted(self):
        """Regression (ARL bug): a JSON metadata context without the label made
        ConceptValidationLayer mark every lowercase concept as document-
        dependent → submit() returned submitted=0 even for valid concepts."""
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        arl = AbstractReasoningLayer()
        items = [
            {"label": "feedback", "features": ["feedback", "sistema"], "domain": "ciber"},
            {"label": "retroazione", "features": ["feedback", "retroazione"], "domain": "ing"},
            {"label": "ciclo", "features": ["feedback", "ciclo"], "domain": "bio"},
        ]
        concepts = arl.abstract(items, source="regression")
        assert concepts
        acq = KnowledgeAcquisitionEngine()
        summary = arl.submit(acq, concepts, source="regression")
        assert summary["submitted"] == len(concepts), summary
        assert len(acq.candidates.pending()) == len(concepts)

    def test_multi_member_label_never_noise(self):
        """Regression (ARL bug): a multi-element pattern produced the label
        "X e Y (e N altri)" which the extraction noise-gate rejected, so the
        whole concept was dropped and nothing was submitted."""
        from core.knowledge_extraction import is_noise_label
        arl = AbstractReasoningLayer(similarity_threshold=0.4)
        items = [
            {"label": "Alpha", "features": ["x", "y"], "domain": "d1"},
            {"label": "Beta", "features": ["x", "y"], "domain": "d2"},
            {"label": "Gamma", "features": ["x", "y"], "domain": "d3"},
        ]
        concepts = arl.abstract(items, source="regression")
        assert concepts
        for c in concepts:
            assert not is_noise_label(c.label), c.label
            assert "(e" not in c.label and " altri" not in c.label, c.label


class TestPersistenceRegistration:
    def test_arl_is_registered_in_persistence_modules(self):
        from core.persistence import _ALL_MODULE_KEYS, _extract_module_data

        assert "abstract_reasoning_layer" in _ALL_MODULE_KEYS
        arl = AbstractReasoningLayer()
        c = _concept()
        arl._record(c)
        data = _extract_module_data("abstract_reasoning_layer",
                                    abstract_reasoning_layer=arl)
        assert data["history"][0]["label"] == c.label
        assert _extract_module_data("abstract_reasoning_layer",
                                    abstract_reasoning_layer=None) == {}
