"""Knowledge Explanation: stati di conoscenza (Cognitive State Model a 6
livelli: unknown/semantic_signal/information/candidate/validated/consolidated
+ conflict), motivi di blocco, indicatori interpretabili e rifiuti coerenti.

Verifica:
  1. Stato unknown senza concetti né dati; semantic_signal da solo concetto.
  2. Stato candidate con candidati in attesa di validazione.
  3. Stato information da sole informazioni recuperate (memoria): mai
     conoscenza preliminare senza candidati.
  4. Stato consolidated da fatti nel Knowledge Graph; validated da fatti
     validati.
  5. Stato conflict da candidati in conflitto.
  6. Una sola fonte non è consolidabile (candidate + fonte singola).
  7. Gli indicatori esposti hanno significato, come è calcolato e perché.
  8. build_refusal_answer spiega cosa sa, perché non risponde e come consolidare.
  9. Il Response Validation Layer non blocca un rifiuto coerente
     ("Stato della conoscenza su X: ...") con query_alignment, e la
     knowledge_explanation viene propagata nella composizione.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.cognitive.response_composer import CognitiveComposition
from core.cognitive.response_composer import compose as compose_response
from core.knowledge_explanation import (
    build_refusal_answer,
    detect_knowledge_state,
)

CONCEPT = "python"


@dataclass
class FakeCandidate:
    subject: str = ""
    predicate: str = ""
    object: str = ""
    state: str = "pending"


@dataclass
class FakeCandidateStore:
    items: list = field(default_factory=list)

    def all(self):
        return self.items


@dataclass
class FakeAcquisition:
    candidates: FakeCandidateStore


@dataclass
class FakeKG:
    facts: list = field(default_factory=list)
    edges: list = field(default_factory=list)

    def get_facts(self):
        return self.facts


@dataclass
class FakeMemoryItem:
    content: str
    source: str = "conversation"


def _candidate(subject=CONCEPT, predicate="has_property",
               object="linguaggio di programmazione", state="pending"):
    return FakeCandidate(subject, predicate, object, state)


def _memory_item(content="Python è un linguaggio di programmazione.",
                 source="conversation"):
    return FakeMemoryItem(content, source)


def _partial_signal_router_result():
    return {
        "confidence": 0.38,
        "explanation": {
            "semantic_similarity": 0.57,
            "memory_coverage": 1.0,
            "neuron_agreement": 0.84,
            "knowledge_sources": 1,
        },
    }


class TestStateDetection:
    def test_unknown_when_no_concept_and_no_data(self):
        status = detect_knowledge_state(
            router_result={},
            acquisition=None,
            kg=None,
            memory_items=None,
            concepts=[],
        )
        assert status.state == "unknown"
        assert status.level == 0
        assert status.block_reason == "nessuna_conoscenza"
        assert status.confidence == 0.0
        assert status.consolidated_facts == 0
        assert status.candidates == 0

    def test_semantic_signal_from_recognized_concept_only(self):
        status = detect_knowledge_state(
            router_result={},
            acquisition=None,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "semantic_signal"
        assert status.activated_concepts == 1
        assert status.block_reason == "solo_segnale_semantico"
        assert status.retrieved_items == 0
        assert status.candidates == 0

    def test_candidate_from_pending_candidates(self):
        acq = FakeAcquisition(FakeCandidateStore([_candidate(state="pending")]))
        status = detect_knowledge_state(
            router_result={},
            acquisition=acq,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "candidate"
        assert status.candidates == 1
        assert status.pending_candidates == 1
        assert status.block_reason == "validazione_incompleta"
        assert status.candidate_summary

    def test_information_from_retrieved_memory_only(self):
        status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None,
            kg=None,
            memory_items=[_memory_item()],
            concepts=[CONCEPT],
        )
        assert status.state == "information"
        assert status.memory_hits == 1
        assert status.candidates == 0
        assert status.block_reason == "solo_informazioni_recuperate"
        assert status.confidence == 0.38

    def test_validated_from_validated_facts(self):
        acq = FakeAcquisition(FakeCandidateStore([_candidate(state="validated")]))
        status = detect_knowledge_state(
            router_result={"confidence": 0.8},
            acquisition=acq,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "validated"
        assert status.validated_facts == 1
        assert status.decision == "can_answer"
        assert status.block_reason == ""

    def test_consolidated_from_kg_facts(self):
        kg = FakeKG(facts=[{
            "subject": "Python",
            "predicate": "è un",
            "object": "linguaggio di programmazione",
            "content": "Python è un linguaggio di programmazione.",
        }])
        status = detect_knowledge_state(
            router_result={"confidence": 0.8, "evidence": [
                {"source": "doc1", "content": "Python è un linguaggio."},
            ]},
            acquisition=None,
            kg=kg,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "consolidated"
        assert status.consolidated_facts == 1
        assert status.sources == 1
        assert status.decision == "can_answer"
        assert status.block_reason == ""
        assert status.facts

    def test_conflict_from_conflicting_candidates(self):
        acq = FakeAcquisition(FakeCandidateStore([
            _candidate(object="linguaggio compilato", state="conflicting"),
            _candidate(object="linguaggio interpretato", state="conflicting"),
        ]))
        status = detect_knowledge_state(
            router_result={},
            acquisition=acq,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "conflict"
        assert status.conflicting_candidates == 2
        assert status.block_reason == "fonti_in_conflitto"

    def test_single_source_is_not_consolidable(self):
        acq = FakeAcquisition(FakeCandidateStore([_candidate(state="hypothesis")]))
        status = detect_knowledge_state(
            router_result={"confidence": 0.5, "evidence": [
                {"source": "doc1", "content": "Python è un linguaggio."},
            ]},
            acquisition=acq,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
        )
        assert status.state == "candidate"
        assert status.sources == 1
        assert status.block_reason == "una_sola_fonte"

    def test_uploaded_file_becomes_information_not_knowledge(self):
        from core.document_provenance import DocumentProvenanceRegistry
        reg = DocumentProvenanceRegistry()
        reg.record_many([CONCEPT], source="manuale.pdf", location="pagina 12")
        status = detect_knowledge_state(
            router_result={"confidence": 0.6},
            acquisition=None,
            kg=None,
            memory_items=None,
            concepts=[CONCEPT],
            document_provenance=reg,
        )
        assert status.state == "information"
        assert status.retrieved_items == 1
        assert status.sources == 1
        assert "file_upload/manuale.pdf" in status.source_list
        assert status.block_reason == "solo_informazioni_recuperate"
        assert status.decision == "cannot_answer"
        answer = build_refusal_answer(status, topic=CONCEPT)
        assert "non sono ancora stati trasformati in conoscenza acquisita" in answer


class TestIndicators:
    def test_indicators_have_meaning_how_why(self):
        status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None,
            kg=None,
            memory_items=[_memory_item()],
            concepts=[CONCEPT],
        )
        assert status.indicators
        keys = {i.key for i in status.indicators}
        assert {"overall", "semantic_similarity", "memory_coverage",
                "neuron_agreement", "knowledge_sources"} <= keys
        for ind in status.indicators:
            assert ind.meaning
            assert ind.how_computed
            assert ind.why
            d = ind.to_dict()
            assert d["meaning"] and d["how_computed"] and d["why"]
            assert isinstance(d["value"], float) or isinstance(d["value"], int)

    def test_knowledge_status_to_dict_roundtrip(self):
        status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None,
            kg=None,
            memory_items=[_memory_item()],
            concepts=[CONCEPT],
        )
        d = status.to_dict()
        assert d["state"] == "information"
        assert d["state_label"]
        assert d["state_description"]
        assert d["block_reason"] == "solo_informazioni_recuperate"
        assert d["block_reason_text"]
        assert d["consolidation_steps"]
        assert isinstance(d["indicators"], list)


class TestRefusalAnswer:
    def test_refusal_explains_why_and_how(self):
        status = detect_knowledge_state(
            router_result=_partial_signal_router_result(),
            acquisition=None,
            kg=None,
            memory_items=[_memory_item()],
            concepts=[CONCEPT],
        )
        answer = build_refusal_answer(status, topic=CONCEPT)
        assert "stato della conoscenza su python" in answer.lower()
        assert "informazioni recuperate" in answer.lower()
        assert "Non rispondo perché" in answer
        assert status.block_reason_text in answer
        assert "Per consolidare" in answer

    def test_refusal_unknown_state(self):
        status = detect_knowledge_state(
            router_result={},
            acquisition=None,
            kg=None,
            memory_items=None,
            concepts=[],
        )
        answer = build_refusal_answer(status, topic="qualcosa")
        assert "Stato della conoscenza su qualcosa" in answer
        assert "nessun dato disponibile" in answer.lower()


class TestComposerRefusalNotBlocked:
    def test_coherent_refusal_passes_query_alignment(self):
        router_result = {
            "response_mode": "no_knowledge",
            "confidence": 0.2,
            "answer": (
                "Stato della conoscenza su Python: Conoscenza preliminare.\n"
                "Perché non rispondo: La confidenza complessiva è sotto la "
                "soglia di risposta.\nPer consolidare: fornisci fonti "
                "indipendenti."
            ),
            "resolved_concepts": ["Python"],
            "evidence": [],
            "source_trace": [],
            "knowledge_status_info": {
                "state": "preliminary",
                "state_label": "Conoscenza preliminare",
                "block_reason": "confidenza_insufficiente",
                "block_reason_text": (
                    "La confidenza complessiva è sotto la soglia di risposta."
                ),
                "consolidation_steps": [
                    "Fornire fonti indipendenti aggiuntive.",
                ],
                "confidence": 0.2,
                "indicators": [],
            },
            "reasoning_status": "NOT_REQUIRED",
        }
        comp = compose_response(
            router_result, query="che cos'è Python?", question_type="knowledge"
        )
        assert isinstance(comp, CognitiveComposition)
        assert comp.validation.valid is True
        assert comp.validation.checks.get("query_alignment") is True
        assert comp.validation.checks.get("source_relevance") is True
        assert comp.knowledge_explanation.get("block_reason") == "confidenza_insufficiente"
        assert comp.response_type == "insufficient"
        assert "Python" in comp.summary

    def test_knowledge_explanation_in_to_dict(self):
        router_result = {
            "response_mode": "no_knowledge",
            "confidence": 0.1,
            "answer": "Stato della conoscenza su RMI: Assente.",
            "resolved_concepts": ["RMI"],
            "evidence": [],
            "source_trace": [],
            "knowledge_status_info": {
                "state": "absent",
                "state_label": "Conoscenza assente",
                "block_reason_text": "Non esiste conoscenza su RMI.",
            },
            "reasoning_status": "NOT_REQUIRED",
        }
        comp = compose_response(
            router_result, query="cos'è RMI?", question_type="knowledge"
        )
        d = comp.to_dict()
        assert "knowledge_explanation" in d
        assert d["knowledge_explanation"]["state"] == "absent"
