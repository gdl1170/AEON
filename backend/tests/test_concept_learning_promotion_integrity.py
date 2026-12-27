"""Acquisition-integrity contract for the concept-learning producer.

Defect (measured on the certified canonical ``b32c9a2d…``): the
concept-learning producer promoted *lexical fragments* into the Knowledge
Graph as autonomous knowledge — 29 nodes with ``source='concept_learning_engine'``
including ``orientata``, ``orchestrazione``, ``milioni`` … The general cause
was twofold:

1. the relation frames captured endpoints with a lazy ``.+?`` over a whole
   sentence, so a fragment could be the *only* semantic anchor of a unit
   (``"Lucenta è un framework di orchestrazione distribuita"`` produced the
   bare object ``orchestrazione``);
2. promotion accepted *any* unit whose ``extraction_kind`` was not ``token``
   (so ``phrase`` — the n-gram garbage — was unconditionally promotable),
   and ``safe_add_edge`` auto-created endpoint nodes for the malformed
   relations.

The fix keeps the rule **general** — a unit is promotable iff it is a *named
entity* or a *relation anchor* (a genuine endpoint of a clause-bounded,
boundary-normalised frame), and a relation is materialised only when **both**
endpoints are vouched (promoted in this pass or already in the graph).  No
word blacklist, no per-fragment exception, no threshold change, no fabricated
``verified=True``, no retro-filter of existing nodes.

The contract does **not** deviate from EPIC G.1 §3 on the one point that was
already declared: a unit whose kind the extractor did not classify is never
filtered (fail-open).  That branch is unreachable from the ordinary path
because ``_form_concepts`` now stamps an explicit ``extraction_kind`` on every
unit it forms — which is what makes "unknown kind" mean "not classified by the
extractor" rather than "no stamp".

These tests pin that contract at the producer, with the ingestion sink
monkeypatched (no Knowledge Graph write, no live canonical access).
"""
from __future__ import annotations

import contextlib
import sys

sys.path.insert(0, ".")

import numpy as np
import pytest

from core.concept_formation_engine import ConceptFormationEngine
from core.concept_learning_engine import ConceptLearningEngine
from core.grammar_engine import GrammarEngine
from core.ontology_engine import OntologyEngine

# ─── hermetic fixtures (same pattern as test_concept_learning_confidence.py) ──

def _embed(label: str) -> np.ndarray:
    seed = abs(hash(label.lower())) % (2 ** 32)
    return np.random.default_rng(seed).standard_normal(64)


class _HermeticAcquisition:
    """Neutral grammar stub — never touches the KAE→ACOS bridge."""

    def get_token(self, w: str) -> dict:
        return {"token": w, "pos": "", "lemma": "", "labels": []}

    def get_grammar_productions(self, entry: str = "") -> list:
        return []

    def get_grammar_rules(self, head: str = "") -> list:
        return []


class _NoopEmergence:
    clusters: dict = {}

    def observe(self, embedding, source: str = "", context: str = "") -> None:
        return None


def _engine() -> ConceptLearningEngine:
    return ConceptLearningEngine(
        concept_formation=ConceptFormationEngine(embed_fn=_embed),
        ontology_engine=OntologyEngine(embed_fn=_embed),
        grammar_engine=GrammarEngine(acquisition=_HermeticAcquisition()),
        concept_emergence=_NoopEmergence(),
        embed_fn=_embed,
    )


class _FakeKG:
    """Minimal Knowledge Graph double: read-only lookups used by the gate."""

    def __init__(self, labels=()):
        self._by_label = {l.lower(): {"id": f"n_{l}", "label": l} for l in labels}
        self.deleted: list = []

    def find_node(self, label):
        return self._by_label.get((label or "").strip().lower())

    def labels(self):
        return {v["label"] for v in self._by_label.values()}


@pytest.fixture
def sink(monkeypatch):
    """Replace the CLE's ingestion sink so the *decision* is observable.

    ``safe_add_node``/``safe_add_edge`` are imported by name inside
    ``_feed_to_infrastructure``, so patching the module attributes is
    effective.  ``authorized_write`` is neutralised to keep the test hermetic
    (no authorization machinery, no real graph).
    """
    recorded = {"node_labels": [], "edges": []}

    def fake_safe_add_node(kg, label, **kw):
        recorded["node_labels"].append(label)
        return f"n{len(recorded['node_labels'])}"

    def fake_safe_add_edge(kg, source_label, target_label, predicate, **kw):
        recorded["edges"].append((source_label, str(predicate), target_label))
        return f"e{len(recorded['edges'])}"

    monkeypatch.setattr("core.graph_ingestion.safe_add_node", fake_safe_add_node)
    monkeypatch.setattr("core.graph_ingestion.safe_add_edge", fake_safe_add_edge)
    monkeypatch.setattr(
        "core.knowledge_acquisition_engine.authorized_write", contextlib.nullcontext
    )
    return recorded


# ─── 1. relation extraction is sound (the original root cause) ────────────────

def test_relation_object_is_the_full_complement_not_a_fragment():
    eng = _engine()
    rels = eng._extract_relations_from_sentences(
        ["Lucenta è un framework di orchestrazione distribuita."], []
    )
    assert len(rels) == 1
    assert rels[0]["subject"] == "Lucenta"
    assert rels[0]["predicate"] == "is_a"
    # the object is the WHOLE complement — never the bare lexeme at which a
    # lazy capture used to stop (the fragment that became "knowledge")
    assert rels[0]["object"] == "framework di orchestrazione distribuita"


def test_relation_frames_are_clause_bounded():
    eng = _engine()
    rels = eng._extract_relations_from_sentences(
        ["Alfa è un sistema, Beta è un protocollo."], []
    )
    pairs = sorted((r["subject"], r["object"]) for r in rels)
    assert pairs == [("Alfa", "sistema"), ("Beta", "protocollo")]


def test_malformed_frame_is_discarded_not_repaired():
    eng = _engine()
    # object normalises to a 2-char residue: no noun captured -> no fact, and
    # above all no "anchor" power for whatever word happened to sit there
    assert eng._extract_relations_from_sentences(["Alfa è un."], []) == []


# ─── 2. the promotion rule is general (entity OR relation anchor) ─────────────

def test_anchored_bare_token_is_promoted(sink):
    """The rule must not over-suppress: an endpoint IS identifiable."""
    eng = _engine()
    text = "Veltrix usa il motore. Il motore elabora."
    sentences = eng._split_sentences(text)
    entities = eng._extract_entities(
        text, eng._lemmatize(eng._tokenize(text), "it"), eng._parse_syntax(text, "it")
    )
    raw, relations = eng._extract_concepts_and_relations(
        text, sentences, entities, eng._tokenize(text)
    )
    assert ("motore" in {r["object"].lower() for r in relations})  # it IS anchored
    formed = eng._form_concepts(raw, source_id="t")
    kinds = {c.label.lower(): (c.properties or {}).get("extraction_kind") for c in formed}
    assert kinds.get("motore") == "token"  # a bare token, not an entity

    onto, kg_nodes, _ = eng._feed_to_infrastructure(formed, relations, _FakeKG())
    assert "motore" in sink["node_labels"]  # anchored -> promoted
    assert "Veltrix" in sink["node_labels"]  # entity -> promoted
    assert onto == len(formed)


def test_unanchored_token_and_phrase_are_not_promoted(sink):
    """The former ``kind != 'token'`` loophole is closed, generally."""
    eng = _engine()
    formed = eng._form_concepts(
        [
            {"label": "Veltrix", "confidence": 0.7, "frequency": 1,
             "sentences": [], "kind": "entity"},
            {"label": "miliardi", "confidence": 0.5, "frequency": 1,
             "sentences": [], "kind": "token"},
            {"label": "calcolo distribuito", "confidence": 0.5, "frequency": 1,
             "sentences": [], "kind": "phrase"},
        ],
        source_id="t",
    )
    eng._feed_to_infrastructure(formed, [], _FakeKG())
    assert sink["node_labels"] == ["Veltrix"]


def test_unknown_kind_is_fail_open_and_never_filtered(sink):
    """EPIC G.1 §3 is preserved: a unit whose kind the extractor did not
    classify is never filtered.  Reachable only for a unit built outside the
    extractor, because ``_form_concepts`` stamps every unit it forms."""
    eng = _engine()
    formed = eng._form_concepts(
        [
            {"label": "Veltrix", "confidence": 0.7, "frequency": 1,
             "sentences": [], "kind": "entity"},
            {"label": "ente_sconosciuto", "confidence": 0.6, "frequency": 1,
             "sentences": [], "kind": "kind_the_extractor_never_emits"},
        ],
        source_id="t",
    )
    eng._feed_to_infrastructure(formed, [], _FakeKG())
    assert set(sink["node_labels"]) == {"Veltrix", "ente_sconosciuto"}


def test_every_formed_unit_carries_an_explicit_extraction_kind():
    """The extractor classifies every unit it forms, so "unknown kind" cannot
    arise from the ordinary path — it is reserved for external callers."""
    eng = _engine()
    text = "\n".join(BENCH_LINES)
    entities = eng._extract_entities(
        text, eng._lemmatize(eng._tokenize(text), "it"), eng._parse_syntax(text, "it")
    )
    raw, _ = eng._extract_concepts_and_relations(
        text, eng._split_sentences(text), entities, eng._tokenize(text)
    )
    formed = eng._form_concepts(raw, source_id="t")
    assert formed, "the corpus must form at least one unit"
    kinds = {(c.properties or {}).get("extraction_kind") for c in formed}
    assert None not in kinds
    assert kinds <= {"entity", "token", "phrase"}


def test_promotion_is_deterministic_over_the_same_input(sink):
    results = []
    for _ in range(3):
        sink["node_labels"].clear()
        eng = _engine()
        formed = eng._form_concepts(
            [
                {"label": "Veltrix", "confidence": 0.7, "frequency": 1,
                 "sentences": [], "kind": "entity"},
                {"label": "miliardi", "confidence": 0.5, "frequency": 1,
                 "sentences": [], "kind": "token"},
                {"label": "protocollo Nimbus", "confidence": 0.5, "frequency": 1,
                 "sentences": [], "kind": "phrase"},
            ],
            source_id="t",
        )
        eng._feed_to_infrastructure(formed, [], _FakeKG())
        results.append(tuple(sorted(sink["node_labels"])))
    assert len(set(results)) == 1


# ─── 3. relation materialisation requires BOTH endpoints vouched ──────────────

def test_relation_with_unvouched_endpoint_is_dropped_and_mints_no_node(sink):
    eng = _engine()
    formed = eng._form_concepts(
        [{"label": "Veltrix", "confidence": 0.7, "frequency": 1,
          "sentences": [], "kind": "entity"}],
        source_id="t",
    )
    relations = [{
        "subject": "Veltrix",
        "predicate": "uses",
        "object": "orchestrazione distribuita",  # captured span, nothing vouches it
        "confidence": 0.6,
        "source_sentence": "Veltrix usa orchestrazione distribuita.",
    }]
    _, kg_nodes, kg_edges = eng._feed_to_infrastructure(formed, relations, _FakeKG())
    assert kg_nodes == 1
    assert "orchestrazione distribuita" not in sink["node_labels"]
    # (safe_add_edge would have auto-created that endpoint as a node)
    assert sink["edges"] == []
    assert kg_edges == 0


def test_relation_to_pre_existing_knowledge_is_materialised(sink):
    """No over-suppression: knowledge already in the graph still anchors."""
    eng = _engine()
    kg = _FakeKG(labels=["Raft"])
    formed = eng._form_concepts(
        [{"label": "Veltrix", "confidence": 0.7, "frequency": 1,
          "sentences": [], "kind": "entity"}],
        source_id="t",
    )
    relations = [{
        "subject": "Veltrix",
        "predicate": "supports",
        "object": "Raft",
        "confidence": 0.6,
        "source_sentence": "Veltrix supporta Raft.",
    }]
    _, _, kg_edges = eng._feed_to_infrastructure(formed, relations, kg)
    assert kg_edges == 1
    assert sink["edges"] == [("Veltrix", "supports", "Raft")]


# ─── 4. no retro-filter: existing knowledge is never deleted ─────────────────

def test_existing_fragment_like_node_is_never_removed(sink):
    eng = _engine()
    kg = _FakeKG(labels=["orientata", "orchestrazione", "Veltrix"])
    before = kg.labels()
    formed = eng._form_concepts(
        [{"label": "miliardi", "confidence": 0.5, "frequency": 1,
          "sentences": [], "kind": "token"}],
        source_id="t",
    )
    eng._feed_to_infrastructure(formed, [], kg)
    assert kg.labels() == before  # nothing deleted, nothing added
    assert kg.deleted == []
    assert sink["node_labels"] == []  # and the unanchored token was not promoted


# ─── 5. end-to-end: the general invariant holds on a frozen corpus ───────────

BENCH_LINES = (
    "Veltrix è un motore di calcolo distribuito.",
    "Veltrix elabora grandi moli di dati in tempo reale.",
    "Veltrix supporta il protocollo Nimbus.",
    "Veltrix è ottimizzato per l'analisi numerica.",
    "Veltrix gestisce miliardi di operazioni al secondo.",
    "Nimbus è un protocollo di rete affidabile.",
    "Veltrix è un motore di calcolo distribuito.",
    "Serix è un insieme di regole formali.",
)

FRAGMENTS = (
    "miliardi", "operazioni", "grandi", "moli", "dati", "tempo", "reale",
    "secondo", "regole", "formali", "insieme", "protocollo", "affidabile",
    "motore", "calcolo", "distribuito", "analisi", "numerica", "elabora",
    "gestisce", "supporta", "ottimizzato",
)


def test_every_promoted_unit_is_an_entity_or_a_relation_endpoint(sink):
    eng = _engine()
    text = "\n".join(BENCH_LINES)
    eng.process_text(text, source_id="bench.txt", language="it",
                     knowledge_graph=_FakeKG())
    promoted = set(sink["node_labels"])

    sentences = eng._split_sentences(text)
    entities = eng._extract_entities(
        text, eng._lemmatize(eng._tokenize(text), "it"), eng._parse_syntax(text, "it")
    )
    concepts, relations = eng._extract_concepts_and_relations(
        text, sentences, entities, eng._tokenize(text)
    )
    named = {c["label"] for c in concepts if c["kind"] == "entity"}
    endpoints = {r["subject"] for r in relations} | {r["object"] for r in relations}

    # the contract, stated generally: promotion ⊆ named entities ∪ endpoints
    assert promoted <= named | endpoints
    # and in this corpus no bare lexical fragment is promoted
    assert promoted.isdisjoint(FRAGMENTS)


def test_valid_relations_materialise_when_endpoints_are_real_knowledge(sink):
    """The counterpart of the drop test: real knowledge is not suppressed."""
    eng = _engine()
    # emulate the real ordering, where the KAE admitted the complement first
    kg = _FakeKG(labels=["motore di calcolo distribuito", "protocollo di rete affidabile"])
    text = "\n".join([
        "Veltrix è un motore di calcolo distribuito.",
        "Nimbus è un protocollo di rete affidabile.",
    ])
    eng.process_text(text, source_id="bench.txt", language="it", knowledge_graph=kg)
    assert ("Veltrix", "is_a", "motore di calcolo distribuito") in sink["edges"]
    assert ("Nimbus", "is_a", "protocollo di rete affidabile") in sink["edges"]
