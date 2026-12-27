import sys

sys.path.insert(0, '.')

import numpy as np

from core.concept_formation_engine import ConceptFormationEngine
from core.concept_learning_engine import ConceptLearningEngine
from core.grammar_engine import GrammarEngine
from core.ontology_engine import OntologyEngine


def _embed(label: str) -> np.ndarray:
    seed = abs(hash(label.lower())) % (2 ** 32)
    return np.random.default_rng(seed).standard_normal(64)


class _HermeticAcquisition:
    """Stub ermetico del LanguageAcquisitionEngine. Il GrammarEngine reale,
    in parse(), chiama `self.acquisition.get_token(w)`,
    `.get_grammar_productions(entry)` e `.get_grammar_rules(head)`
    (:468-471): regole vuote = grammatica neutrale (nessuna produzione
    IS-A inventata) e NESSUN attraversamento KAE→ACOS (acos_state.json,
    g39/P1)."""

    def get_token(self, w: str) -> dict:
        return {"token": w, "pos": "", "lemma": "", "labels": []}

    def get_grammar_productions(self, entry: str = "") -> list:
        return []

    def get_grammar_rules(self, head: str = "") -> list:
        return []


class _NoopEmergence:
    """Stub ermetico del ConceptEmergenceEngine. Il CLE usa solo
    `self.emergence.observe(...)` (:590) e `len(self.emergence.clusters)`
    (:649). L'emergence reale attraversa il ponte ACOS (acos_state.json) —
    MAI in test."""

    clusters: dict = {}

    def observe(self, embedding: np.ndarray, source: str = "",
                context: str = "") -> None:
        return None


def _engine() -> ConceptLearningEngine:
    return ConceptLearningEngine(
        concept_formation=ConceptFormationEngine(embed_fn=_embed),
        ontology_engine=OntologyEngine(embed_fn=_embed),
        grammar_engine=GrammarEngine(acquisition=_HermeticAcquisition()),
        concept_emergence=_NoopEmergence(),
        embed_fn=_embed,
    )


def _confidence_by_label(eng: ConceptLearningEngine, label: str) -> float | None:
    low = label.lower()
    values = [
        c.confidence for c in eng.concept_formation.concepts.values()
        if c.label.lower() == low
    ]
    return max(values) if values else None


# "Geografia" appears mid-sentence: a capital that only opens a sentence is
# not an entity (2026-11-07), so the entity example must be named in-sentence.
TEXT = (
    "Oggi la Geografia studia la Terra e il territorio. "
    "Oggi la Geografia analizza il territorio. "
    "Oggi la Geografia descrive i paesaggi nel territorio. "
    "Oggi la Geografia studia i climi del territorio. "
    "Oggi la Geografia esamina le regioni del territorio e la loro evoluzione."
)


def test_confianza_ancorata_al_segnale_linguistico():
    eng = _engine()
    res = eng.process_text(TEXT, source_id="geo.md", language="it")
    assert res.success
    geo = _confidence_by_label(eng, "Geografia")
    terr = _confidence_by_label(eng, "territorio")
    assert geo is not None and terr is not None
    # Entity ancorata a 0.70 (entity) e token a 0.50 (token): MAI il vecchio
    # 0.80 piatto, MAI il tetto 0.95 violato.
    assert abs(geo - 0.70) < 1e-9
    assert abs(terr - 0.50) < 1e-9
    assert geo > terr
    assert geo <= 0.95 and terr <= 0.95
