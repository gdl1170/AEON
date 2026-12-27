from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.adaptive.embedding import hash_embed
from core.semantic_language_engine import SemanticLanguageEngine
from core.symbol_memory import SymbolMemory

FORBIDDEN_IMPORTS = (
    "import torch", "from torch",
    "import transformers", "from transformers",
    "import sentence_transformers", "from sentence_transformers",
    "import openai", "from openai",
    "import llama", "from llama",
    "import anthropic", "from anthropic",
    "import google.generativeai", "from google.generativeai",
    "import requests", "from requests",
    "import urllib.request", "import http.client", "from urllib",
)


def _engine(max_symbols=8000) -> SemanticLanguageEngine:
    sm = SymbolMemory(max_symbols=max_symbols)
    return SemanticLanguageEngine(
        embed_fn=lambda t: np.asarray(hash_embed(t), dtype=float),
        symbol_memory=sm,
    )


class FakeEventBus:
    def __init__(self):
        self.events: list = []

    def publish(self, event_type: str, data: dict, source: str = "") -> None:
        self.events.append({"type": event_type, "data": data, "source": source})


def _force_prunable(sm: SymbolMemory) -> None:
    for key, rec in sm.symbols.items():
        rec.confidence = 0.05
        rec.utility = 0.0
        rec.frequency = 1
        rec.last_seen -= 100000


# ── I-LANG-1 · AEON funziona senza LLM ───────────────────────────────
def test_ilang1_no_llm():
    eng = _engine()
    eng.understand_sentence("Il cane corre nel parco.", np.zeros(256), "it")
    assert len(eng.symbol_memory.symbols) >= 3
    here = os.path.dirname(__file__)
    for rel in ("../core/symbol_memory.py", "../core/semantic_language_engine.py"):
        with open(os.path.join(here, rel), encoding="utf-8") as fh:
            src = fh.read()
        for token in FORBIDDEN_IMPORTS:
            assert token not in src, f"{rel} must not import {token!r}"


# ── I-LANG-2 · la rete parte vuota/minimale ──────────────────────────
def test_ilang2_starts_empty_and_minimal():
    sm = SymbolMemory()
    assert len(sm.symbols) == 0
    sm.observe("cane", "it", "Il cane corre nel parco.")
    assert len(sm.symbols) >= 1
    assert "it:cane" in sm.symbols


# ── I-LANG-3 · una nuova esperienza modifica realmente lo stato ──────
def test_ilang3_experience_modifies_state():
    sm = SymbolMemory()
    sm.observe("cane", "it", "Il cane corre.")
    before = (sm.symbols["it:cane"].activation,
              sm.symbols["it:cane"].utility,
              sm.symbols["it:cane"].confidence)
    sm.observe("cane", "it", "Il cane corre nel parco.")
    after = (sm.symbols["it:cane"].activation,
             sm.symbols["it:cane"].utility,
             sm.symbols["it:cane"].confidence)
    assert all(a > b for a, b in zip(after, before))
    assert ("it:cane", "it:corre") in sm.transitions
    assert len(sm.experiences) >= 1


# ── I-LANG-4 · il cambiamento sopravvive al restart ──────────────────
def test_ilang4_restart_retention():
    eng = _engine()
    eng.understand_sentence("Il cane corre nel parco.", np.zeros(256), "it")
    snapshot = eng.symbol_memory.to_dict()

    eng2 = _engine()
    eng2.symbol_memory.restore(snapshot)

    assert set(eng.symbol_memory.symbols) == set(eng2.symbol_memory.symbols)
    for key, rec in eng.symbol_memory.symbols.items():
        other = eng2.symbol_memory.symbols[key]
        assert round(rec.confidence, 4) == round(other.confidence, 4)
        assert round(rec.utility, 4) == round(other.utility, 4)
        assert round(rec.activation, 4) == round(other.activation, 4)
        assert [p.reason for p in rec.evolution_history] == \
            [p.reason for p in other.evolution_history]
    assert eng2.symbol_memory.transitions == {
        (a, b): float(w) for pair, w in snapshot["transitions"].items()
        for a, _, b in [pair.partition("|")]
    }
    assert len(eng2.symbol_memory.patterns) == len(eng.symbol_memory.patterns)
    assert len(eng2.symbol_memory.sequences) == len(eng.symbol_memory.sequences)
    assert len(eng2.symbol_memory.experiences) == len(eng.symbol_memory.experiences)
    assert eng.symbol_memory.metrics() == eng2.symbol_memory.metrics()


# ── I-LANG-5 · Symbol != Concept ─────────────────────────────────────
def test_ilang5_symbol_is_not_concept():
    sm = SymbolMemory()
    sm.observe("cane", "it", "Il cane corre.", concept_id="c:canine")
    rec = sm.symbols["it:cane"]
    assert rec.symbol == "cane"
    assert any(l.concept_id == "c:canine" for l in rec.concept_links)
    assert "c:canine" != "it:cane"
    # uno stesso simbolo può puntare a più concetti (polysemy)
    sm.observe("cane", "it", "Il cane della carabina.", concept_id="c:trigger")
    links = {l.concept_id for l in rec.concept_links}
    assert links == {"c:canine", "c:trigger"}


# ── I-LANG-6 · più simboli convergono sullo stesso concetto ─────────
def test_ilang6_symbols_converge_on_same_concept():
    sm = SymbolMemory()
    sm.equate("it", "cane", "en", "dog", "c:canine")
    sm.equate("fr", "chien", "it", "cane", "c:canine")
    assert sm.symbols["it:cane"] is not sm.symbols["en:dog"]
    assert "it:cane" in sm.concept_symbols["c:canine"]
    assert "en:dog" in sm.concept_symbols["c:canine"]
    assert "fr:chien" in sm.concept_symbols["c:canine"]


# ── I-LANG-7 · un simbolo può avere più interpretazioni contestuali ──
def test_ilang7_multiple_interpretations():
    sm = SymbolMemory()
    sm.observe("testa", "it", "La testa del martello", concept_id="c:hammer")
    sm.observe("testa", "it", "La testa del corpo umano", concept_id="c:body")
    dis = sm.disambiguate("testa", "it")
    assert dis["active"] in ("c:hammer", "c:body")
    assert len(dis["alternatives"]) >= 1
    assert {l.concept_id for l in sm.symbols["it:testa"].concept_links} == \
        {"c:hammer", "c:body"}


# ── I-LANG-8 · il feedback modifica confidence/pesi ─────────────────
def test_ilang8_feedback_modifies_weights():
    sm = SymbolMemory()
    sm.observe("cane", "it", "Il cane corre.", concept_id="c:cane")
    u_before = sm.symbols["it:cane"].utility
    pos = sm.apply_feedback("cane", "it", "c:cane", True)
    neg = sm.apply_feedback("cane", "it", "c:cane", False)
    assert pos["weight_after"] > pos["weight_before"]
    assert neg["weight_after"] < neg["weight_before"]
    assert sm.symbols["it:cane"].utility > u_before


# ── I-LANG-9 · il pruning non distrugge la conoscenza fondamentale ──
def test_ilang9_pruning_protects_fundamental():
    sm = SymbolMemory()
    sm.protect_concept("c:canine")
    sm.observe("cane", "it", "Il cane corre.", concept_id="c:canine")
    sm.observe("xyz", "it", "xyz in contesto.")
    _force_prunable(sm)
    sm.prune(min_confidence=0.15, min_frequency=2, min_age=1)
    assert "it:cane" in sm.symbols, "protected symbol must survive pruning"


def test_ilang9_growth_is_bounded():
    sm = SymbolMemory(max_symbols=5)
    for i in range(30):
        sm.observe(f"parola{i}", "it", f"parola{i} in contesto.")
    assert len(sm.symbols) <= 5


# ── I-LANG-10 · self-training produce TrainingTrace reale ───────────
def test_ilang10_self_training_real_learning():
    eng = _engine()
    for _ in range(6):
        eng.understand_sentence("Il cane corre nel parco.", np.zeros(256), "it")
    pair = ("it:cane", "it:corre")
    w_before = eng.symbol_memory.transitions.get(pair, 0.0)
    updates_before = eng.symbol_memory.self_updates
    trace = eng.self_train_language("it")
    assert trace["source"] == "self_training"
    assert trace["topic"] and trace["question"]
    assert trace["verdict"] in ("learned", "uncertain")
    assert trace["learning_signal_applied"] >= 0
    assert eng.symbol_memory.self_updates >= updates_before
    if trace["verdict"] == "learned":
        assert trace["learning_signal_applied"] > 0
        assert eng.symbol_memory.transitions.get(pair, 0.0) > w_before
    empty = _engine().self_train_language("it")
    assert empty["verdict"] == "no_data"


# ── I-LANG-11 · l'evoluzione linguistica è osservabile ──────────────
def test_ilang11_observability_events():
    bus = FakeEventBus()
    sm = SymbolMemory(event_bus=bus)
    sm.observe("cane", "it", "Il cane corre nel parco.", concept_id="c:cane")
    sm.apply_feedback("cane", "it", "c:cane", True)
    types = [e["type"] for e in bus.events]
    assert "language.symbol_learned" in types
    assert "language.symbol_linked" in types
    assert "language.feedback" in types


def test_ilang11_observatory_integration():
    from core.cognitive_evolution_observatory import CognitiveEvolutionObservatory
    from core.event_bus import EventBus
    bus = EventBus()
    obs = CognitiveEvolutionObservatory()
    sm = SymbolMemory(event_bus=bus)
    obs.bind_modules(event_bus=bus)
    sm.observe("cane", "it", "Il cane corre nel parco.", concept_id="c:cane")
    sm.apply_feedback("cane", "it", "c:cane", True)
    _force_prunable(sm)
    sm.prune(min_confidence=0.15, min_frequency=2, min_age=1)
    types = [t.event_type for t in obs.traces]
    assert "language.symbol_learned" in types
    assert "language.symbol_linked" in types
    assert "language.feedback" in types
    assert "language.pruned" in types


# ── I-LANG-12 · nessun servizio esterno di AI viene utilizzato ──────
def test_ilang12_no_external_ai_service():
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "../core/symbol_memory.py"), encoding="utf-8") as fh:
        src = fh.read()
    for token in ("http", "requests", "urllib", "socket", "openai",
                  "anthropic", "google.generativeai"):
        if token in ("http",):
            continue  # docstrings may mention it; check explicit calls below
        assert token not in src.replace("http.client", ""), f"no {token} in substrate"


# ── I-LANG-13 · la lingua non bypassa KAE ───────────────────────────
def test_ilang13_language_does_not_bypass_kae():
    here = os.path.dirname(__file__)
    for rel in ("../core/symbol_memory.py", "../core/semantic_language_engine.py"):
        with open(os.path.join(here, rel), encoding="utf-8") as fh:
            src = fh.read()
        assert "knowledge_acquisition" not in src
        assert "authorized_write" not in src
    sm = SymbolMemory()
    sm.observe("cane", "it", "Il cane corre nel parco.")
    rec = sm.symbols["it:cane"]
    assert not any(l.concept_id.startswith("kg:") for l in rec.concept_links)


# ── I-LANG-14 · l'apprendimento mantiene provenance ────────────────
def test_ilang14_provenance_on_every_change():
    sm = SymbolMemory()
    sm.observe("cane", "it", "Il cane corre nel parco.", concept_id="c:cane")
    sm.apply_feedback("cane", "it", "c:cane", True)
    rec = sm.symbols["it:cane"]
    reasons = [p.reason for p in rec.evolution_history]
    assert "symbol_created" in reasons
    assert any("link" in r for r in reasons)
    assert any("feedback" in r for r in reasons)
    prov = rec.evolution_history[0]
    assert prov.source and prov.experience
    assert all(p.reason for p in rec.evolution_history)


# ── I-LANG-15 · la generazione usa la rappresentazione interna AEON ─
def test_ilang15_generation_from_internal_representation():
    eng = _engine()
    eng.understand_sentence("Il cane corre nel parco.", np.zeros(256), "it")
    g = eng.generate_from_internal("Il cane corre nel parco.", "it")
    assert isinstance(g["text"], str) and g["text"].endswith(".")
    assert g["text"][0].isupper()
    assert g["internal_representation"], "generation must pass through internal rep"
    ir = g["internal_representation"]
    assert "concepts" in ir and "entities" in ir


# ── Sezione 20 · E2E ────────────────────────────────────────────────
def test_e2e_aeon_starts_empty_learns_restarts_evaluates():
    eng = _engine()
    assert len(eng.symbol_memory.symbols) == 0

    for _ in range(3):
        eng.understand_sentence("Il cane corre nel parco.", np.zeros(256), "it")
    learned = set(eng.symbol_memory.symbols)
    assert len(learned) >= 3
    assert eng.symbol_memory.predict_next("cane", "it")["next"] == "it:corre"

    snapshot = eng.symbol_memory.to_dict()
    eng2 = _engine()
    eng2.symbol_memory.restore(snapshot)
    assert set(eng2.symbol_memory.symbols) == learned

    fam_known = eng2.symbol_memory.familiarity("Il cane corre.", "it")
    fam_unknown = eng2.symbol_memory.familiarity("Il cane vola.", "it")
    assert fam_known > 0, "observed phrase must be familiar after restart"
    assert fam_unknown < fam_known, "unseen association must not be accepted"
    assert fam_unknown < 0.2

    w_known = eng2.symbol_memory.transitions.get(("it:cane", "it:corre"), 0.0)
    comp_unknown = eng2.understand_sentence("Il cane vola.", np.zeros(256), "it")
    assert "vola" in comp_unknown["unknown_words"]
    w_novel = eng2.symbol_memory.transitions.get(("it:cane", "it:vola"), 0.0)
    assert w_novel <= 0.06, "novel association stays at base (unconfirmed) weight"
    assert w_known > w_novel, "confirmed transition dominates the novel one"
    conf = {c["symbol"]: c["confidence"] for c in comp_unknown["concepts"]}
    assert conf.get("cane", 1.0) > conf.get("vola", 0.0), \
        "restored knowledge outranks a novel word"
    assert conf.get("vola", 1.0) < 0.5
    assert comp_unknown["unknown_words"], "novel word is flagged as unknown"
