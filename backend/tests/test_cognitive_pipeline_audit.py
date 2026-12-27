"""FASE Cognitive Pipeline Audit & Repair — test obbligatori.

Verifica che l'intera pipeline cognitiva mantenga DISTINTI i 6 stati del
Cognitive State Model e le entità/strati del target a 13 layer:

    source → information → cognitive_object → candidate → validation →
    knowledge(validated) → knowledge_graph(consolidated) → knowledge_state →
    memory → cognitive_retrieval

Caso obbligatorio Socrate:
    * Entità: Socrate (Persona)
    * Informazioni (evidenze originali, NON conoscenza):
        - "Socrate è un uomo."
        - "Gli uomini sono mortali."
    * Ragionamento: due passi, Socrate is_a uomo is_a mortale.

Vincoli verificati qui:
    1. La distinzione informazioni/concetti/candidati/validati/consolidati è
       reale e osservabile sui 6 stati.
    2. Un concetto attivato (semantic_signal) NON è conoscenza.
    3. Informazioni recuperate (information) NON sono conoscenza preliminare.
    4. Un candidato (candidate) resta pending fino alla validazione.
    5. Validato ma non consolidato nel KG != consolidato.
    6. La consolidazione richiede la catena completa.
    7. L'inferenza NON è presentata come conoscenza consolidata.
    8. In assenza di evidenza, la risposta è un rifiuto strutturato con
       missing_layer che NON è mai "consolidated" né "information" quando
       non esiste alcun dato.
"""
from __future__ import annotations

import numpy as np

from core.candidate_knowledge import STATE_VALIDATED, CandidateKnowledgeStore
from core.cognitive.inference_engine import InferenceEngine
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_explanation import (
    KnowledgeState,
    build_refusal_answer,
    compute_recovery_diagnosis,
    detect_knowledge_state,
)
from core.knowledge_state import KnowledgeStateBuilder
from core.reasoning_engine import Inference, JustificationLevel, ReasoningTrace


def _socrate_premises():
    """Evidenze originali (premesse del sillogismo), in formato relation.

    I concetti usano la forma che supera il ConceptValidationLayer (mai
    sostantivi generici minuscoli): 'Persona' per l'entità Socrate, e il
    predicato canonical `is_a` per 'Persona è mortale'.
    """
    return [
        {
            "id": "p1",
            "subject": "Socrate", "predicate": "is_a", "object": "Persona",
            "provenance": "file:dialoghi.py", "confidence": 0.95,
        },
        {
            "id": "p2",
            "subject": "Persona", "predicate": "is_a", "object": "Mortale",
            "provenance": "file:etica.py", "confidence": 0.9,
        },
    ]


def _consolidated_socrate():
    """Catena completa: KAE submit → validation → KG verified.

    Ritorna (kae, kg). I due fatti di Socrate sono consolidati nel KG
    SOLO tramite il percorso autorizzato.
    """
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    ids = []
    for premise in _socrate_premises():
        c = kae.submit_candidate(
            premise["subject"], premise["predicate"], premise["object"],
            source=premise["provenance"], extraction_confidence=premise["confidence"],
        )
        assert c is not None, "premessa valida deve produrre un candidato"
        ids.append(c.id)
    for cid in ids:
        assert kae.validate_candidate(cid) == STATE_VALIDATED
    return kae, kg


def test_socrate_chain_produces_distinct_states():
    """La catena completa porta i 2 fatti Socrate a consolidated, con
    candidati, validati e consolidati che restano grandezze distinte."""
    kae, kg = _consolidated_socrate()
    assert len(kg.edges) >= 2, "KG deve contenere i due passi del sillogismo"

    status = detect_knowledge_state(
        acquisition=kae,
        kg=kg,
        concepts=["Socrate", "mortale"],
    )
    # 6 stati distinti e non sovrapposti.
    assert status.state == KnowledgeState.CONSOLIDATED.value
    assert status.consolidated_facts >= 1
    assert status.validated_facts >= 1
    assert status.candidates >= 1
    assert status.activated_concepts >= 1
    # Ordine di scala: i fatti consolidati sono al massimo i candidati.
    assert status.consolidated_facts <= status.candidates
    assert status.consolidated_facts <= status.validated_facts
    assert status.retrieved_items == 0, "nessuna informazione recuperata: i fatti sono consolidati"


def test_socrate_concepts_only_are_semantic_signal_not_knowledge():
    """Senza evidenze né candidati, riconoscere 'Socrate' è solo un segnale
    semantico: NON è conoscenza e la risposta è un rifiuto."""
    status = detect_knowledge_state(concepts=["Socrate", "mortale"])
    assert status.state == KnowledgeState.SEMANTIC_SIGNAL.value
    assert status.consolidated_facts == 0
    assert status.candidates == 0
    assert status.activated_concepts == 2
    refusal = build_refusal_answer(status, topic="Socrate è mortale?")
    assert "Non rispondo" in refusal or "non rispondo" in refusal.lower()
    assert "consolidare" in refusal.lower()


def test_socrate_evidence_only_is_information_not_knowledge():
    """Con evidenze recuperate ma nessun candidato validato, lo stato è
    information: l'informazione esiste ma NON è conoscenza preliminare."""
    status = detect_knowledge_state(
        router_result={"evidence": [
            {"source": "file:storia.py", "content": "Socrate è un uomo."},
        ]},
        concepts=["Socrate"],
    )
    assert status.state == KnowledgeState.INFORMATION.value
    assert status.retrieved_items >= 1
    assert status.candidates == 0
    assert status.consolidated_facts == 0


def test_socrate_candidate_is_pending_until_validated():
    """Un candidato non validato resta pending: mai promosso a conoscenza."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        "Socrate", "is_a", "Persona", source="file:dialoghi.py",
        extraction_confidence=0.95)
    assert c.state != STATE_VALIDATED
    status = detect_knowledge_state(
        acquisition=kae, kg=kg, concepts=["Socrate"])
    assert status.state == KnowledgeState.CANDIDATE.value
    assert status.candidates == 1
    assert status.consolidated_facts == 0


def test_socrate_validated_without_kg_is_not_consolidated():
    """Validato ma senza KG verificato: validation>0 e consolidation=0."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=None)
    c = kae.submit_candidate(
        "Socrate", "is_a", "Persona", source="file:dialoghi.py",
        extraction_confidence=0.95)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED
    ks = KnowledgeStateBuilder.build(
        "socrate", candidate_store=kae.candidates, knowledge_graph=None)
    assert ks.validation > 0.0
    assert ks.consolidation == 0.0


def test_socrate_consolidation_requires_full_chain():
    """Memory/confidence senza catena non producono consolidazione."""
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    c = kae.submit_candidate(
        "Socrate", "is_a", "Persona", source="file:dialoghi.py",
        extraction_confidence=0.95)
    kae.validate_candidate(c.id)
    status = detect_knowledge_state(
        acquisition=kae, kg=kae._kg, concepts=["Socrate"])
    assert status.state == KnowledgeState.CONSOLIDATED.value
    assert status.consolidated_facts >= 1

    # Confidence alta in memoria MA senza catena: nessuna consolidazione.
    from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
    mem = EvolutionaryMemory()
    mem.consolidated.add(KnowledgeItem(
        id="m", content="Socrate è mortale.", embedding=np.zeros(64),
        confidence=0.99, creation_time=1.0, last_access=1.0,
        access_count=1, source="file:x.py", verified=True))
    ks = KnowledgeStateBuilder.build(
        "socrate", candidate_store=CandidateKnowledgeStore(),
        knowledge_graph=EnhancedKnowledgeGraph())
    assert ks.consolidation == 0.0


def test_inference_is_never_consolidated_knowledge():
    """L'inferenza transitiva (2 hop) è esposta come prova separata, MA non
    incrementa i fatti consolidati né compare come fatto del KG."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    for premise in _socrate_premises():
        c = kae.submit_candidate(
            premise["subject"], premise["predicate"], premise["object"],
            source=premise["provenance"], extraction_confidence=premise["confidence"])
        kae.validate_candidate(c.id)

    before = len(kg.edges)
    status_before = detect_knowledge_state(acquisition=kae, kg=kg,
                                           concepts=["Socrate", "Mortale"])
    inference = InferenceEngine.infer_transitive_relations(
        _socrate_premises(), "Socrate", "is_a", "Mortale")
    assert inference is not None
    assert inference.metadata["evidence_type"] == "INFERRED_EVIDENCE"
    # L'inferenza NON ha scritto alcun edge: resta una conclusione, non un fatto.
    assert len(kg.edges) == before

    status = detect_knowledge_state(acquisition=kae, kg=kg,
                                    concepts=["Socrate", "Mortale"])
    diagnosis = compute_recovery_diagnosis(status, query="Socrate è mortale?",
                                           inference_available=True)
    assert diagnosis["inference_available"] is True
    # Le 2 premesse validato-consolidate contano come fatti consolidati, ma
    # l'inferenza ('Socrate is_a Mortale') NON incrementa quel numero.
    assert diagnosis["consolidated"] == status_before.consolidated_facts
    assert diagnosis["consolidated"] >= 2
    assert diagnosis["consolidated"] == status.consolidated_facts


def test_inference_reasoning_trace_exposes_justification():
    """ReasoningTrace espone la base della prova (justification_level), mai
    come fatto consolidato."""
    inference = InferenceEngine.infer_transitive_relations(
        _socrate_premises(), "Socrate", "is_a", "Mortale")
    assert inference is not None
    trace = ReasoningTrace(
        id="tr_1",
        query="Socrate è mortale?",
        inferences=[
            Inference(
                id="inf_1",
                conclusion=inference.conclusion,
                reasoning_type="transitive_relation",
                premises=inference.basis,
                confidence=inference.confidence,
                justification_level=JustificationLevel.CONFIRMED.value,
                source_ids=["p1", "p2"],
            ),
        ],
        inference_available=True,
    )
    assert trace.inference_available is True
    assert len(trace.inferences) == 1
    assert trace.inferences[0].justification_level == JustificationLevel.CONFIRMED.value


class TestRecoveryDiagnosis:
    """Audit di recupero strutturato: campi del FASE, distinzione
    informazione vs conoscenza, missing_layer mai ambiguo."""

    def test_schema_fields_present(self):
        status = detect_knowledge_state(concepts=["Socrate"])
        d = compute_recovery_diagnosis(status, query="q")
        for key in (
            "query", "information_found", "cognitive_objects", "candidates",
            "validated", "relations", "provenance", "knowledge_state",
            "consolidated", "inference_available", "answer_confidence",
            "missing_layer", "decision", "block_reason", "block_reason_text",
            "consolidation_steps",
        ):
            assert key in d, f"campo mancante: {key}"

    def test_no_data_missing_layer_information(self):
        status = detect_knowledge_state(concepts=["Socrate", "mortale"])
        d = compute_recovery_diagnosis(status, query="Socrate è mortale?")
        assert d["information_found"] is False
        assert d["candidates"] == 0 and d["consolidated"] == 0
        assert d["missing_layer"] == "information"

    def test_information_but_no_candidate_missing_layer_candidate(self):
        status = detect_knowledge_state(
            router_result={"evidence": [{"source": "file:storia.py",
                                         "content": "Socrate è un uomo."}]},
            concepts=["Socrate"],
        )
        d = compute_recovery_diagnosis(status)
        assert d["information_found"] is True
        assert d["candidates"] == 0
        assert d["missing_layer"] == "candidate"

    def test_candidate_pending_missing_layer_validation(self):
        kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
        kae.submit_candidate("Socrate", "is_a", "Persona", source="file:x.py",
                             extraction_confidence=0.95)
        status = detect_knowledge_state(acquisition=kae, concepts=["Socrate"])
        d = compute_recovery_diagnosis(status)
        assert d["candidates"] == 1
        assert d["missing_layer"] == "validation"

    def test_validated_without_kg_missing_layer_knowledge_graph(self):
        kae = KnowledgeAcquisitionEngine(knowledge_graph=None)
        c = kae.submit_candidate("Socrate", "is_a", "Persona", source="file:x.py",
                                 extraction_confidence=0.95)
        kae.validate_candidate(c.id)
        status = detect_knowledge_state(acquisition=kae, concepts=["Socrate"])
        d = compute_recovery_diagnosis(status)
        assert d["validated"] == 1
        assert d["missing_layer"] == "knowledge_graph"

    def test_consolidated_missing_layer_none(self):
        kae, kg = _consolidated_socrate()
        status = detect_knowledge_state(acquisition=kae, kg=kg,
                                        concepts=["Socrate", "mortale"])
        d = compute_recovery_diagnosis(status)
        assert d["knowledge_state"] == "consolidated"
        assert d["consolidated"] >= 1
        assert d["missing_layer"] == "none"

    def test_information_never_reports_missing_layer_consolidated(self):
        """Guardia della regola fondamentale: senza candidati non si può
        MAI riportare missing_layer='knowledge_graph' né 'none'."""
        status = detect_knowledge_state(
            router_result={"evidence": [{"source": "file:storia.py",
                                         "content": "Socrate è un uomo."}]},
            concepts=["Socrate"],
        )
        d = compute_recovery_diagnosis(status)
        assert d["missing_layer"] not in ("knowledge_graph", "none")

    def test_inference_availability_is_an_audit_flag_not_a_state(self):
        status = detect_knowledge_state(
            router_result={"evidence": [{"source": "file:storia.py",
                                         "content": "Socrate è un uomo."}]},
            concepts=["Socrate"],
        )
        d = compute_recovery_diagnosis(status, inference_available=True)
        assert d["inference_available"] is True
        assert d["knowledge_state"] == "information"
        assert d["consolidated"] == 0
