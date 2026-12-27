"""FASE 0 — Baseline RED: competenza dichiarata senza validazione KG.

Congela il comportamento ATTUALE di `CompetenceEngine.evaluate`: un profilo
con definizione, concetti, procedure ed esempi sufficienti produce
`available=True` per una competenza ANCHE quando quei concetti NON sono stati
validati sul KnowledgeGraph (nessuna relazione valida, nessun nodo
verificato, nessun CandidateStore approvato).

Fotografa che la competenza oggi deriva esclusivamente dal profilo
(memoria + concetti dichiarati), non dall'integrità del grafo.

Dopo KnowledgeState migrazione questo scenario dovrà produrre
`available=False` fino a che la competenza non sia `validata`.
"""
from __future__ import annotations

import pytest

from core.competence_engine import (
    COMPETENCE_EXPLAIN,
    COMPETENCE_TEACH,
    CompetenceEngine,
)
from core.domain_knowledge import KnowledgeProfile


def _profile(confidence: float = 0.9,
             concepts: int = 5,
             relations: int = 2,
             procedures: int = 1,
             examples: int = 2,
             definition: bool = True) -> KnowledgeProfile:
    """Profilo completo di competenza ma con ZERO validazione sul grafo."""
    sources = [{"type": "procedura", "content": f"proc{i}", "confidence": 0.7}
               for i in range(procedures)]
    sources += [{"type": "memoria", "content": f"mem{i}", "confidence": 0.7}
                for i in range(max(0, 6 - procedures))]
    return KnowledgeProfile(
        name="python",
        confidence=confidence,
        consolidation=90.0,
        related_concepts=[f"c{i}" for i in range(concepts)],
        relations=[{"source": "a", "relation": "r", "target": f"t{i}"}
                   for i in range(relations)],
        sources=sources,
        examples=[f"e{i}" for i in range(examples)],
        definition="def" if definition else "",
    )


class TestCompetenceRequiresValidationBaseline:
    """Baseline: la competenza è available anche senza validazione."""

    def test_explain_available_without_kg_validation(self):
        engine = CompetenceEngine()
        records = engine.evaluate("python", _profile())
        by_name = {r.competence: r for r in records}
        # oggi: spiegare è dichiarato disponibile senza un nodo verificato
        assert by_name[COMPETENCE_EXPLAIN].available is True
        assert by_name[COMPETENCE_EXPLAIN].level >= 60.0

    def test_competences_present_with_zero_graph_validation(self):
        engine = CompetenceEngine()
        records = engine.evaluate("python", _profile())
        assert len(records) > 0
        assert any(r.available for r in records)

    def test_teach_above_threshold_without_validation(self):
        engine = CompetenceEngine(threshold=60.0)
        result = engine.can_do("python", _profile(), COMPETENCE_TEACH)
        assert result["available"] is True
        assert result["level"] >= result["threshold"]

    @pytest.mark.xfail(reason="FASE-0-BASELINE: post-migrazione la competenza "
                              "richiederà validazione KG (oggi è disponibile)",
                       strict=False)
    def test_future_competence_unavailable_when_not_validated(self):
        """Con la migrazione, competenza non validata NON deve essere
        disponibile (verde in futuro, per ora fallisce = prova del baseline)."""
        engine = CompetenceEngine()
        records = engine.evaluate("python", _profile())
        assert not any(r.available for r in records)
