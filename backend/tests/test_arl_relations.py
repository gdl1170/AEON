"""Abstract Reasoning Layer (ARL) — Prompt 3: relazioni astratte candidate.

Verifica le capacità aggiuntive richieste:
  1. AbstractRelation: relazione astratta candidate nel formato spec
     (soggetto/predicato/oggetto/principio/confidence/livello/stato/necessita).
  2. FormalLogicEngine: logica formale — modus ponens, implicazioni per
     pattern kind, transitività, verifica di coerenza con conoscenza nota.
  3. MathematicalPrinciplesEngine: principi matematici — proporzionalità,
     invarianza di scala, ordinamento, additività, probabilità.
  4. ARL.relate(): costruisce relazioni astratte candidate (mai consolidate).
  5. ARL.submit_relations(): sottopone le relazioni al CandidateKnowledgeStore
     (pending) via KAE; vincolo — nessuna scrittura diretta nel Knowledge Graph.
  6. Persistenza: to_dict/restore includono le relazioni.
"""
from __future__ import annotations

import numpy as np

from core.abstract_reasoning_layer import (
    AbstractReasoningLayer,
    AbstractRelation,
    FormalLogicEngine,
    MathematicalPrinciplesEngine,
)
from core.candidate_knowledge import STATE_PENDING


class TestAbstractRelation:
    def test_required_fields(self):
        r = AbstractRelation(subject="a", predicate="causes", object="b",
                             principle="modus ponens", confidence=0.7)
        assert r.subject and r.predicate and r.object
        assert 0.0 <= r.confidence <= 1.0
        assert r.validation_state == "candidate"

    def test_render_matches_required_output(self):
        r = AbstractRelation(subject="sistema", predicate="depends_on",
                             object="stato del sistema", principle="teoria dei sistemi")
        d = r.render()
        assert d["relazione_candidata"] == "sistema depends_on stato del sistema"
        assert d["soggetto"] == "sistema"
        assert d["predicato"] == "depends_on"
        assert d["oggetto"] == "stato del sistema"
        assert d["principio_utilizzato"] == "teoria dei sistemi"
        assert d["stato"] == "candidate"
        assert d["necessita"] == "validazione"

    def test_empty_subject_or_object_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            AbstractRelation(subject="  ", predicate="is_a", object="b")
        with pytest.raises(ValueError):
            AbstractRelation(subject="a", predicate="is_a", object="  ")

    def test_confidence_clamped_and_predicate_lowered(self):
        r = AbstractRelation(subject="a", predicate="IS_A", object="b",
                             confidence=1.5)
        assert r.confidence == 1.0
        assert r.predicate == "is_a"

    def test_to_dict_roundtrip(self):
        r = AbstractRelation(subject="a", predicate="causes", object="b",
                             principle="relazioni causali", confidence=0.6)
        restored = AbstractRelation.from_dict(r.to_dict())
        assert restored is not None
        assert restored.subject == r.subject
        assert restored.predicate == r.predicate
        assert restored.object == r.object
        assert restored.principle == r.principle

    def test_from_dict_rejects_garbage(self):
        assert AbstractRelation.from_dict(None) is None
        assert AbstractRelation.from_dict({"subject": "", "object": "b"}) is None


class TestFormalLogicEngine:
    def test_modus_ponens_systemic(self):
        fle = FormalLogicEngine()
        rel = fle.apply_modus_ponens(
            [{"label": "sistema X", "features": ["sistema", "feedback", "adattivo"]}],
            source="test")
        # "feedback" → retroazione, "adattivo" → risposta alle perturbazioni
        predicates = {r.predicate for r in rel}
        assert predicates
        assert all(r.validation_state == "candidate" for r in rel)

    def test_implication_rules_by_kind(self):
        fle = FormalLogicEngine()
        rel = fle.apply_implication_rules(
            [{"label": "sistema X", "features": ["sistema", "retroazione", "rete"]}])
        assert any(r.predicate == "depends_on" for r in rel)
        rel_causal = fle.apply_implication_rules(
            [{"label": "fenomeno", "features": ["causa", "effetto"]}])
        assert any(r.predicate == "causes" for r in rel_causal)

    def test_transitivity(self):
        fle = FormalLogicEngine()
        r1 = AbstractRelation(subject="a", predicate="is_a", object="b", confidence=0.7)
        r2 = AbstractRelation(subject="b", predicate="is_a", object="c", confidence=0.8)
        out = fle.apply_transitivity([r1, r2])
        assert any(r.subject == "a" and r.object == "c" for r in out)

    def test_verify_consistency_filters_contradictions(self):
        fle = FormalLogicEngine()
        r = AbstractRelation(subject="a", predicate="causes", object="b")
        knowledge = [{"subject": "a", "predicate": "contradicts", "object": "b"}]
        out = fle.verify_consistency([r], knowledge)
        assert out == []

    def test_no_rules_no_relations(self):
        fle = FormalLogicEngine()
        assert fle.apply_modus_ponens([]) == []
        assert fle.apply_implication_rules([]) == []


class TestMathematicalPrinciplesEngine:
    def test_apply_detects_principles(self):
        mpe = MathematicalPrinciplesEngine()
        rel = mpe.apply(
            [{"label": "modello", "domain": "d1",
              "features": ["proporzionale", "scala", "invarianza"]}],
            source="test")
        assert rel
        for r in rel:
            assert r.principle in ("proporzionalità", "invarianza")
            assert r.validation_state == "candidate"

    def test_ordering_and_probability(self):
        mpe = MathematicalPrinciplesEngine()
        rel = mpe.apply(
            [{"label": "classifica", "domain": "d1",
              "features": ["ordinamento", "priorità"]},
             {"label": "rischio", "domain": "d2",
              "features": ["probabilità", "incertezza"]}])
        principles = {r.principle for r in rel}
        assert "ordinamento" in principles
        assert "probabilità" in principles

    def test_cross_domain_proportions(self):
        mpe = MathematicalPrinciplesEngine()
        rel = mpe.apply(
            [{"label": "a", "domain": "biologia",
              "features": ["proporzionale", "scala"]},
             {"label": "b", "domain": "economia",
              "features": ["proporzionale", "scala"]}])
        assert any(r.predicate == "associated_with" for r in rel)

    def test_scaling_invariance(self):
        mpe = MathematicalPrinciplesEngine()
        rel = mpe.apply_scaling_invariance(
            [np.array([1.0, 2.0]), np.array([3.0, 6.0])],
            labels=["piccolo", "grande"])
        assert rel and rel[0].predicate == "same_as"
        assert rel[0].principle == "invarianza di scala"

    def test_scaling_invariance_short(self):
        mpe = MathematicalPrinciplesEngine()
        assert mpe.apply_scaling_invariance([], []) == []

    def test_no_math_features_yields_empty(self):
        mpe = MathematicalPrinciplesEngine()
        rel = mpe.apply([{"label": "x", "features": ["semplicemente", "testo"]}])
        assert rel == []


class TestAbstractReasoningLayerRelations:
    ITEMS = [
        {"label": "sistemi complessi adattivi", "domain": "biologia",
         "features": ["sistema", "adattivo", "emergenza", "feedback"]},
        {"label": "reti neurali profonde", "domain": "reti neurali",
         "features": ["rete", "adattivo", "emergenza"]},
        {"label": "mercati finanziari", "domain": "economia",
         "features": ["sistema", "feedback", "proporzionale", "scala"]},
    ]

    def test_relate_produces_candidate_relations(self):
        arl = AbstractReasoningLayer()
        rel = arl.relate(self.ITEMS, source="test")
        assert rel
        for r in rel:
            assert r.validation_state == "candidate"
            assert r.predicate
            assert r.confidence > 0

    def test_relate_includes_formal_and_math(self):
        arl = AbstractReasoningLayer()
        rel = arl.relate(self.ITEMS, source="test")
        principles = {r.principle for r in rel}
        assert principles & {"modus ponens", "teoria dei sistemi"}
        assert principles & {"proporzionalità tra domini",
                             "proporzionalità", "invarianza"}

    def test_relate_includes_cross_domain_analogies(self):
        arl = AbstractReasoningLayer()
        rel = arl.relate(self.ITEMS, source="test")
        assert any(r.principle == "analogia tra domini" for r in rel)

    def test_relate_never_raises_on_bad_input(self):
        arl = AbstractReasoningLayer()
        assert arl.relate(None) == []
        assert arl.relate([]) == []
        assert arl.relate(["not a dict"]) == []

    def test_relate_no_duplicate_keys(self):
        arl = AbstractReasoningLayer()
        rel = arl.relate(self.ITEMS, source="test")
        keys = [(r.subject.lower(), r.predicate, r.object.lower()) for r in rel]
        assert len(keys) == len(set(keys))

    def test_submit_relations_creates_pending_candidates(self):
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        arl = AbstractReasoningLayer()
        acq = KnowledgeAcquisitionEngine()
        rel = arl.relate(self.ITEMS, source="test")
        summary = arl.submit_relations(acq, rel, source="test")
        assert summary["submitted"] > 0
        pending = acq.candidates.pending()
        assert any(c.state == STATE_PENDING for c in pending)

    def test_submit_relations_never_writes_to_knowledge_graph(self):
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        kg = EnhancedKnowledgeGraph()
        edges_before = len(kg.edges)
        nodes_before = len(kg.nodes)
        arl = AbstractReasoningLayer()
        acq = KnowledgeAcquisitionEngine(knowledge_graph=kg)
        rel = arl.relate(self.ITEMS, source="test")
        arl.submit_relations(acq, rel, source="test")
        assert len(kg.edges) == edges_before
        assert len(kg.nodes) == nodes_before

    def test_submit_relations_noop_without_acquisition(self):
        arl = AbstractReasoningLayer()
        rel = arl.relate(self.ITEMS, source="test")
        summary = arl.submit_relations(None, rel, source="test")
        assert summary["submitted"] == 0

    def test_persistence_roundtrip_includes_relations(self):
        arl = AbstractReasoningLayer()
        arl.relate(self.ITEMS, source="test")
        data = arl.to_dict()
        assert data["relations"]
        arl2 = AbstractReasoningLayer()
        assert arl2.restore(data) is True
        assert arl2.stats() == arl.stats()
        assert arl2.recent_relations(1)[0].subject == \
            arl.recent_relations(1)[0].subject

    def test_recent_relations_and_stats(self):
        arl = AbstractReasoningLayer()
        arl.relate(self.ITEMS, source="test")
        assert arl.total_relations == len(arl.relations)
        stats = arl.stats()
        assert stats["total_relations"] == len(arl.relations)
        assert stats["by_predicate"]
        assert arl.recent_relations(5)

    def test_restore_rejects_garbage(self):
        arl = AbstractReasoningLayer()
        assert arl.restore(None) is False
        assert arl.restore("garbage") is False

    def test_embed_fn_used_in_relate(self):
        calls = []

        def embed(text):
            calls.append(text)
            return np.ones(8)

        arl = AbstractReasoningLayer(embed_fn=embed)
        arl.relate([{"label": "qualcosa di nuovo", "domain": "d"}], source="test")
        assert calls


class TestPersistenceRegistration:
    def test_relations_registered_in_state(self):
        arl = AbstractReasoningLayer()
        arl.relate(TestAbstractReasoningLayerRelations.ITEMS, source="test")
        data = arl.to_dict()
        assert isinstance(data["relations"], list)
        assert data["relations"]
        assert "by_predicate" in arl.stats()
