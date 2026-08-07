"""Tests for the additive cognitive network plasticity evolution.

Covers: per-network evolutionary state, knowledge-driven training
(only from validated knowledge written into the KG), competence
inference, traceability records, observatory views, and the guarantee
that the service never touches memory or the Knowledge Graph directly.
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from core.cognitive.network_evolution import (  # noqa: E402
    KNOWLEDGE_ADDED_EVENT,
    NetworkEvolutionService,
    NetworkEvolutionState,
    infer_competence,
)
from core.cognitive.typing import CognitiveArtifactType  # noqa: E402


class TestInferCompetence:
    def test_language_domain(self):
        assert infer_competence("sintassi", "definisce", "le frasi") == "language"

    def test_concept_domain(self):
        assert infer_competence("concetto di memoria", "spiega", "il significato") == "concept"

    def test_attention_domain(self):
        assert infer_competence("attenzione selettiva", "è", "un filtro") == "attention"

    def test_prediction_domain(self):
        assert infer_competence("previsione del futuro", "stima", "le tendenze") == "prediction"

    def test_abstraction_domain(self):
        assert infer_competence("astrazione", "generalizza", "il modello") == "abstraction"

    def test_memory_domain_default(self):
        assert infer_competence("qualcosa", "di", "altro") == "memory"
        assert infer_competence("", "", "") == "memory"


class TestNetworkEvolutionState:
    def test_state_fields(self):
        st = NetworkEvolutionState(network_id="language_network",
                                   specialization="language",
                                   producer="cognitive_vision",
                                   competence="language")
        st.bump()
        d = st.to_dict()
        assert d["network_id"] == "language_network"
        assert d["update_count"] == 1
        assert d["state_version"] == 1
        assert d["last_learning"] == 0.0
        assert "history" in d and "metrics" in d and "experience_count" in d


class TestPlasticityService:
    def make_service(self):
        service = NetworkEvolutionService(event_bus=None, observatory=None)
        service.bind_networks()
        return service

    def test_registers_vision_networks(self):
        svc = self.make_service()
        for nid in ("language_network", "concept_network", "attention_network",
                    "associative_memory_network", "prediction_network",
                    "abstraction_network"):
            assert svc.get_network_state(nid) is not None

    def test_training_only_from_validated_knowledge(self):
        svc = self.make_service()
        # A raw response/retrieval-like payload must not produce learning.
        svc.on_knowledge_validated({"subject": "", "predicate": ""})
        assert svc.get_state()["total_updates"] == 0

        # Validated knowledge event trains the right network.
        svc.on_knowledge_validated({
            "subject": "attenzione selettiva",
            "predicate": "è un meccanismo cognitivo che",
            "object": "seleziona informazioni rilevanti",
            "confidence": 0.9,
            "edge_id": "edge_1",
            "source": "document",
        })
        st = svc.get_network_state("attention_network")
        assert st["update_count"] == 1
        assert st["experience_count"] == 1
        assert st["state_version"] == 1
        assert st["last_learning"] > 0
        # Other networks must NOT evolve (independent evolution).
        assert svc.get_network_state("language_network")["update_count"] == 0
        assert svc.get_network_state("concept_network")["update_count"] == 0

    def test_dedup_same_payload_within_second(self):
        svc = self.make_service()
        payload = {
            "subject": "sintassi", "predicate": "governa", "object": "le frasi",
            "confidence": 0.8, "edge_id": "edge_x", "source": "document",
        }
        svc.on_knowledge_validated(dict(payload))
        svc.on_knowledge_validated(dict(payload))  # duplicate (hook + bus)
        assert svc.get_network_state("language_network")["update_count"] == 1

    def test_traceability_record(self):
        svc = self.make_service()
        svc.on_knowledge_validated({
            "subject": "previsione", "predicate": "stima", "object": "le tendenze",
            "confidence": 0.85, "edge_id": "edge_p", "source": "document",
        })
        rel = svc.get_knowledge_network_relations()
        assert len(rel) == 1
        r = rel[0]
        assert r["network_id"] == "prediction_network"
        assert r["competence"] == "prediction"
        assert r["knowledge_id"] == "edge_p"
        assert r["timestamp"] > 0
        assert r["metric_deltas"]  # which metrics changed

    def test_learning_progression_windows(self):
        svc = self.make_service()
        svc.on_knowledge_validated({
            "subject": "grammatica", "predicate": "organizza", "object": "le parole",
            "confidence": 0.7, "edge_id": "edge_g", "source": "document",
        })
        prog = svc.get_learning_progression()
        assert prog["total"] == 1
        assert prog["windows"]["1h"] == 1
        assert "language_network" in prog["active_networks"]

    def test_service_never_touches_memory_or_kg(self):
        """The service only holds internal state: no memory/KG references
        are required to operate, and its state contains only network data."""
        svc = self.make_service()
        svc.on_knowledge_validated({
            "subject": "concetto astratto", "predicate": "astrae", "object": "il modello",
            "confidence": 0.9, "edge_id": "edge_a", "source": "document",
        })
        st = svc.get_state()
        assert "networks" in st
        assert st["total_updates"] == 1
        for nid, net in st["networks"].items():
            for key in ("network_id", "specialization", "producer",
                        "experience_count", "update_count", "metrics",
                        "history", "last_learning", "state_version"):
                assert key in net
        # No KG/memory mutation surface: no store attributes at all.
        assert not hasattr(svc, "knowledge_graph")
        assert not hasattr(svc, "memory")


class TestObservatoryNeuralViews:
    def test_mirror_and_views(self):
        from core.observatory import AEONObservatory
        obs = AEONObservatory()
        obs.set_neural_evolution({
            "enabled": True,
            "total_updates": 3,
            "networks": {
                "language_network": {
                    "network_id": "language_network",
                    "specialization": "language",
                    "competence": "language",
                    "experience_count": 2,
                    "update_count": 2,
                    "last_learning": 1234.0,
                    "state_version": 2,
                },
            },
        })
        obs.record_neural_update({
            "knowledge_id": "edge_1",
            "knowledge_summary": "sintassi governa le frasi",
            "network_id": "language_network",
            "competence": "language",
            "timestamp": time.time(),
            "metric_deltas": {"experience": 1.0},
            "state_version": 2,
        })
        assert obs.get_neural_evolution()["total_updates"] == 3
        prog = obs.get_neural_learning_progression()
        assert prog["networks"][0]["network_id"] == "language_network"
        assert prog["networks"][0]["update_count"] == 2
        comp = obs.get_neural_competence_progression()
        assert comp["language"]["experience_count"] == 2
        rel = obs.get_knowledge_network_relations()
        assert len(rel) == 1
        assert rel[0]["network_id"] == "language_network"
        hist = obs.get_neural_update_history()
        assert hist[0]["knowledge_id"] == "edge_1"


class TestKaeKnowledgeHook:
    def test_hook_fired_on_consolidation(self):
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        from core.candidate_knowledge import CandidateKnowledgeStore, CandidateKnowledge

        received = []

        def hook(payload):
            received.append(payload)

        kae = KnowledgeAcquisitionEngine(
            knowledge_graph=None,
            candidate_store=CandidateKnowledgeStore(),
        )
        kae.register_knowledge_hook(hook)
        assert len(kae._knowledge_hooks) == 1

        cand = CandidateKnowledge(
            subject="s", predicate="p", object="o", source="document",
            extraction_confidence=0.9,
        )
        kae._notify_knowledge_validated(cand, 0.9, "edge_42")
        assert len(received) == 1
        p = received[0]
        assert p["subject"] == "s"
        assert p["edge_id"] == "edge_42"
        assert p["confidence"] == 0.9

    def test_hook_failure_never_breaks_pipeline(self):
        from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
        from core.candidate_knowledge import CandidateKnowledgeStore

        def broken(payload):
            raise RuntimeError("hook boom")

        kae = KnowledgeAcquisitionEngine(
            knowledge_graph=None,
            candidate_store=CandidateKnowledgeStore(),
        )
        kae.register_knowledge_hook(broken)
        # Must not raise.
        kae._notify_knowledge_validated(None, 0.5, None)
