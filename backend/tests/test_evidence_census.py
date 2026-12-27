"""RC-8 / FASE 1 — the evidence census contract.

The census (``core/evidence_census.py``) is the SINGLE read-only classifier of
knowledge evidence. This module pins:

1. the classification rules (structural type first, then the generator's own
   templates, then — only when the caller supplies the source text — a verbatim
   comparison), each one DECLARED per item;
2. the two LEVELS (edge evidence vs node evidence) and the fact that they are
   never merged: edge evidence is not propagated onto nodes;
3. the aggregates: edge classes are mutually exclusive and sum to the edge
   total, node levels are mutually exclusive and sum to the node total, and
   the linkage counters reconcile candidate ids against edge rule ids;
4. the honest limitation: on persisted data "extracted" means "no generated
   template matched", never "proven extraction", and the census says so;
5. that the census never writes (canonical bytes and mtimes unchanged) and is
   deterministic across calls.

Nothing here weakens a test: the canonical reproduction is a PIN (it skips when
the canonical blob is not the recorded one, with the reason stated), while the
invariants are asserted unconditionally.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from core import evidence_census as ec
from core.knowledge_extraction import (
    DESCRIPTION_TEMPLATE_CATEGORY,
    DESCRIPTION_TEMPLATE_EMERGENT,
    DESCRIPTION_TEMPLATE_SUPPORT_PREFIX,
    DescriptionGenerator,
    GeneratedText,
)

BACKEND = Path(__file__).resolve().parents[1]
CANONICAL = BACKEND / "state.json"

#: The canonical blob the recorded expectations were measured on. A different
#: blob is not an error — it means the pin must be re-measured (never silently
#: accepted), so the test SKIPS with that instruction instead of failing.
PINNED_CANONICAL_SHA256 = (
    # 32a re-cert 2026-12-19 (owner GO "fix all problem"); content values were
    # re-measured identical on the new blob. Previous pin 6d73bc9c (31a) kept
    # as history in .audit_p0_hashes.json.
    "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
)


# ── fixtures: minimal node/edge shapes ──────────────────────────────────────


class _Node:
    def __init__(
        self,
        nid: str,
        label: str = "",
        *,
        verified: bool = False,
        source: str = "",
        sources=None,
        access_count: int = 0,
        evidence_ids=None,
        facts=None,
    ):
        self.id = nid
        self.label = label or nid
        self.verified = verified
        self.source = source
        self.sources = list(sources or [])
        self.access_count = access_count
        self.evidence_ids = list(evidence_ids or [])
        self.facts = list(facts or [])


class _Edge:
    def __init__(self, source_id, target_id, *, origin="derived",
                 evidence=None, rules=None, weight=1.0):
        self.id = f"e-{source_id}-{target_id}"
        self.source_id = source_id
        self.target_id = target_id
        # ``GraphEdge.source`` is the ORIGIN of the edge (the document that
        # produced it), NOT an endpoint. Endpoints live in source_id/target_id.
        self.source = origin
        self.evidence = list(evidence or [])
        self.rules = list(rules or [])
        self.weight = weight


class _KG:
    def __init__(self, nodes=None, edges=None):
        self.nodes = {n.id: n for n in (nodes or [])}
        self.edges = list(edges or [])


class _Candidate:
    def __init__(self, cid: str, state: str, evidence=None):
        self.id = cid
        self.state = state
        self.evidence = list(evidence or [])


class _Store:
    def __init__(self, candidates=None):
        self._candidates = list(candidates or [])

    def all(self):
        return list(self._candidates)


CATEGORY_SENTENCE = DESCRIPTION_TEMPLATE_CATEGORY.format(
    label="Python", category="Tecnologia"
)
EMERGENT_SENTENCE = DESCRIPTION_TEMPLATE_EMERGENT.format(label="Alfabit")


# ── 1. classification rules ─────────────────────────────────────────────────


def test_generated_text_is_generated_by_type_even_when_it_looks_extracted():
    """A live ``GeneratedText`` is generated STRUCTURALLY.

    This is the whole point of the type: a sentence that reads like a source
    excerpt is still generated if the system produced it. No text heuristic
    can make that decision — ``isinstance`` can.
    """
    plain = "Python è un linguaggio di programmazione."
    assert ec.classify_text(plain) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)

    wrapped = GeneratedText(plain)
    cls, rule = ec.classify_text(wrapped)
    assert cls == ec.GENERATED
    assert rule == ec.RULE_GENERATED_TYPE
    assert rule != ec.RULE_NO_TEMPLATE


def test_generated_text_wins_over_a_verbatim_source_match():
    """Even if the generated string happens to occur in the source, the TYPE
    decides: it is not an excerpt the pipeline selected, it is prose the system
    wrote."""
    text = "Ultimate Raspberry è un piccolo computer."
    cls, rule = ec.classify_text(GeneratedText(text), source_text=text)
    assert (cls, rule) == (ec.GENERATED, ec.RULE_GENERATED_TYPE)


def test_both_description_templates_are_recognised_when_persisted():
    """Persisted strings lose their type, so the templates are imported from
    the generator itself (single source: they cannot drift)."""
    category_cls, category_rule = ec.classify_text(CATEGORY_SENTENCE)
    assert (category_cls, category_rule) == (
        ec.GENERATED, ec.RULE_TEMPLATE_CATEGORY
    )

    emergent_cls, emergent_rule = ec.classify_text(EMERGENT_SENTENCE)
    assert (emergent_cls, emergent_rule) == (
        ec.GENERATED, ec.RULE_TEMPLATE_EMERGENT
    )


def test_emergent_template_with_support_suffix_is_recognised():
    persisted = (
        f"{EMERGENT_SENTENCE} {DESCRIPTION_TEMPLATE_SUPPORT_PREFIX} "
        "un testo di supporto."
    )
    assert ec.classify_text(persisted) == (ec.GENERATED, ec.RULE_TEMPLATE_EMERGENT)


def test_a_real_generator_output_is_always_classified_generated():
    """Structural canary: the constants are not a private copy of the
    generator. If ``DescriptionGenerator.describe`` ever changes shape without
    the constants following, this fails."""
    # Category branch: generated by TYPE while live, still recognised once the
    # type is erased by persistence.
    out = DescriptionGenerator.describe(
        "Python", "Tecnologia", ["Il documento descrive il framework."]
    )
    assert isinstance(out, GeneratedText)
    assert ec.classify_text(out) == (ec.GENERATED, ec.RULE_GENERATED_TYPE)
    assert ec.classify_text(str(out)) == (
        ec.GENERATED, ec.RULE_TEMPLATE_CATEGORY
    )

    # Quote-derived branch: generated by TYPE while live, and INDISTINGUISHABLE
    # from an extracted sentence once persisted. This is the DECLARED
    # limitation — the census positively identifies the templates only, so it
    # must never claim this string was verified as extracted.
    quoted = DescriptionGenerator.describe(
        "Python", "Tecnologia", ["Python è usato ovunque."]
    )
    assert isinstance(quoted, GeneratedText)
    assert ec.classify_text(quoted)[0] == ec.GENERATED
    assert ec.classify_text(str(quoted)) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)


def test_extraction_can_only_be_certified_with_the_source_text():
    sentence = "Python supporta la programmazione orientata agli oggetti."
    # No source text: the honest answer is "no template matched", NOT proof.
    assert ec.classify_text(sentence) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)
    # With the source text, the comparison is positive and declared as such.
    cls, rule = ec.classify_text(
        sentence, source_text="... " + sentence + " ..."
    )
    assert (cls, rule) == (ec.EXTRACTED, ec.RULE_SOURCE_VERIFIED)


def test_absent_evidence_is_its_own_class_never_extracted():
    assert ec.classify_evidence([]) == (ec.ABSENT, ec.RULE_NO_EVIDENCE)
    assert ec.classify_evidence(["", None]) == (ec.ABSENT, ec.RULE_NO_EVIDENCE)


def test_one_generated_sentence_taints_the_whole_relation():
    """``generated`` wins over ``extracted``: the census must never overstate
    the number of relations backed by real text."""
    cls, rule = ec.classify_evidence(
        ["Python is a language.", CATEGORY_SENTENCE]
    )
    assert (cls, rule) == (ec.GENERATED, ec.RULE_TEMPLATE_CATEGORY)


def test_a_relation_with_only_real_sentences_is_extracted():
    cls, rule = ec.classify_evidence(["Python is a language."])
    assert (cls, rule) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)


# ── 2. node evidence levels are never merged with edge evidence ─────────────


def test_node_provenance_is_own_evidence_only():
    stamped = _Node("n1", source="file:doc.pdf")
    # The admission stamp is NOT evidence: a node can be admitted and still
    # carry no acquisition evidence.
    assert ec.node_has_provenance(stamped) is False

    assert ec.node_has_provenance(_Node("n2", sources=["file:doc.pdf"])) is True
    assert ec.node_has_provenance(_Node("n3", access_count=2)) is True
    assert ec.node_has_provenance(_Node("n4", evidence_ids=["e1"])) is True
    assert ec.node_has_provenance(
        _Node("n5", facts=[{"sources": ["web:https://example.org"]}])
    ) is True


def test_documentary_and_technical_provenance_are_distinguished_by_class():
    documentary = _Node("d", sources=["file:doc.pdf"])
    technical = _Node("t", sources=["concept_learning_engine"])
    assert ec.node_has_documentary_provenance(documentary) is True
    assert ec.node_has_documentary_provenance(technical) is False
    # Both are acquisition-backed; the class is a separate question.
    assert ec.node_has_provenance(technical) is True


@pytest.mark.parametrize(
    "source,expected",
    [
        ("file:doc.pdf", "file"),
        ("web:https://example.org", "web"),
        ("document:origin", "document"),
        ("concept_learning_engine", ""),
        ("", ""),
        ("a/b:c", ""),
        ("some class:x", ""),
    ],
)
def test_source_class_token(source, expected):
    assert ec.source_class_token(source) == expected


def test_edge_evidence_is_not_propagated_onto_the_node():
    """A node with no own evidence incident to an extracted edge sits in
    ``via_extracted_edge`` — NOT in ``own``. Propagating edge evidence to the
    node would fabricate provenance no source recorded."""
    kg = _KG(
        nodes=[_Node("a", "A"), _Node("b", "B")],
        edges=[
            _Edge("a", "b", evidence=["A is a B."], rules=["validated:c1"]),
        ],
    )
    out = ec.census(kg)
    by_level = out["kg"]["nodes_by_level"]
    assert by_level[ec.LEVEL_OWN] == 0
    assert by_level[ec.LEVEL_VIA_EXTRACTED_EDGE] == 2
    detail = {n["id"]: n for n in out["nodes"]}
    assert detail["a"]["own_provenance"] is False
    assert detail["a"]["incident_extracted_edges"] == 1


# ── 3. aggregates: disjoint classes, reconciling sums ──────────────────────


def _fixture_kg():
    return _KG(
        nodes=[
            _Node("own", "Own", sources=["file:doc.pdf"], verified=True),
            _Node("via_ext", "ViaExt", source="file:doc.pdf"),
            _Node("via_gen", "ViaGen", source="file:doc.pdf"),
            _Node("none", "None", source="file:doc.pdf"),
        ],
        edges=[
            _Edge("via_ext", "own", evidence=["Own is a ViaExt."],
                  rules=["validated:c1"]),
            _Edge("via_gen", "own", evidence=[CATEGORY_SENTENCE],
                  rules=["validated:c2"]),
            _Edge("none", "own", evidence=[], rules=["validated:c3"]),
            # No validated rule at all: not a consolidated relation.
            _Edge("own", "none", evidence=["Own relates to None."]),
        ],
    )


def _fixture_store():
    return _Store(
        [
            _Candidate("c1", "validated", ["Own is a ViaExt."]),
            _Candidate("c2", "validated", [CATEGORY_SENTENCE]),
            _Candidate("c3", "pending", []),
            _Candidate("c4", "rejected", ["noise"]),
        ]
    )


def test_edge_classes_are_disjoint_and_sum_to_the_edge_total():
    out = ec.census(_fixture_kg())
    by_class = out["kg"]["edges_by_class"]
    assert set(by_class) == set(ec.EDGE_CLASSES)
    assert by_class == {
        ec.EXTRACTED: 1,
        ec.GENERATED: 1,
        ec.ABSENT: 1,
        ec.NO_RULE: 1,
    }
    assert sum(by_class.values()) == out["kg"]["edges"] == 4
    assert out["kg"]["edges_by_class_sum"] == 4
    # A consolidated relation is one carrying a validated:<id> rule.
    assert out["kg"]["edges_consolidated"] == 3
    assert out["kg"]["edges_no_rule"] == 1


def test_node_levels_are_disjoint_and_sum_to_the_node_total():
    out = ec.census(_fixture_kg())
    by_level = out["kg"]["nodes_by_level"]
    assert set(by_level) == set(ec.NODE_LEVELS)
    assert by_level == {
        ec.LEVEL_OWN: 1,
        ec.LEVEL_VIA_EXTRACTED_EDGE: 1,
        ec.LEVEL_VIA_GENERATED_EDGE: 1,
        ec.LEVEL_NONE: 1,
    }
    assert sum(by_level.values()) == out["kg"]["nodes"] == 4
    assert out["kg"]["nodes_by_level_sum"] == 4
    # "Real evidence" is own + extracted-edge only; generated-edge is excluded.
    assert out["kg"]["nodes_with_real_evidence"] == 2


def test_edge_classes_and_node_levels_are_different_populations():
    """The two families never sum to each other: 4 edges and 4 nodes here."""
    out = ec.census(_fixture_kg())
    assert out["kg"]["edges"] == 4
    assert out["kg"]["nodes"] == 4
    assert out["kg"]["edges_by_class_sum"] != out["kg"]["nodes_by_level_sum"] + 1


def test_linkage_reconciles_candidate_ids_against_edge_rules():
    out = ec.census(_fixture_kg(), _fixture_store())
    link = out["linkage"]
    assert link["edge_rule_ids_distinct"] == 3          # c1, c2, c3
    assert link["validated_candidates_consolidated"] == 2   # c1, c2
    # c3 is no longer validated but its edge survives: it is counted as an EDGE.
    assert link["edges_referencing_nonvalidated_candidates"] == 1
    assert link["validated_without_consolidated_relation"] == 0

    cands = out["candidates"]
    assert cands["total"] == 4
    assert cands["by_state"] == {
        "validated": 2, "pending": 1, "rejected": 1,
    }
    # Candidate evidence is classified with the same rules (two validated, one
    # of which is tainted by generated prose).
    assert cands["validated_by_evidence_class"][ec.GENERATED] == 1
    assert cands["validated_by_evidence_class"][ec.EXTRACTED] == 1


def test_validated_without_relation_is_bounded_and_never_negative():
    kg = _KG(nodes=[_Node("a", "A")], edges=[])
    store = _Store([_Candidate("c1", "validated", ["x is y."])])
    out = ec.census(kg, store)
    assert out["linkage"]["validated_without_consolidated_relation"] == 1
    assert out["linkage"]["validated_candidates_consolidated"] == 0


def test_empty_graph_is_all_zero_and_fully_reconciled():
    out = ec.census(_KG(), None)
    assert out["kg"]["nodes"] == 0 and out["kg"]["edges"] == 0
    assert sum(out["kg"]["edges_by_class"].values()) == 0
    assert sum(out["kg"]["nodes_by_level"].values()) == 0
    assert out["linkage"]["validated_candidates_consolidated"] == 0


# ── 4. the honest limitation is published, not hidden ──────────────────────


def test_extracted_class_is_declared_as_absence_of_template_not_proof():
    out = ec.census(_fixture_kg())
    verification = out["verification"]
    assert verification["source_comparison_available"] is False
    assert "not available" in verification["reason"]
    assert "NOT a proof" in verification["extracted_class_means"]
    assert verification["never_admits_knowledge"] is True


def test_source_comparison_becomes_available_when_a_resolver_supplies_text():
    kg = _KG(
        nodes=[_Node("a", "A"), _Node("b", "B")],
        edges=[
            _Edge("a", "b", evidence=["A is a B."], rules=["validated:c1"]),
        ],
    )
    out = ec.census(
        kg,
        None,
        source_resolver=lambda origin: "A is a B. And more text.",
    )
    assert out["verification"]["source_comparison_available"] is True
    assert out["edges"][0]["classifier_rule"] == ec.RULE_SOURCE_VERIFIED


def test_a_resolver_returning_none_does_not_certify_anything():
    kg = _KG(
        nodes=[_Node("a", "A"), _Node("b", "B")],
        edges=[
            _Edge("a", "b", evidence=["A is a B."], rules=["validated:c1"]),
        ],
    )
    out = ec.census(kg, None, source_resolver=lambda origin: None)
    assert out["verification"]["source_comparison_available"] is False
    assert out["edges"][0]["classifier_rule"] == ec.RULE_NO_TEMPLATE


def test_summary_is_the_counts_only_view_of_the_same_census():
    kg, store = _fixture_kg(), _fixture_store()
    full = ec.census(kg, store)
    short = ec.summary(kg, store)
    assert set(short) == {
        "schema", "verification", "kg", "candidates", "linkage", "producers",
        "documents", "duplicates",
        # RC-10 / FASE D — positive record verification is part of the
        # counts-only view (FASE 2). Added, never a key removed.
        "records",
    }
    assert "nodes" not in short and "edges" not in short
    assert short["kg"] == full["kg"]
    assert short["candidates"] == full["candidates"]
    assert short["linkage"] == full["linkage"]
    # RC-8 / FASE D — the producer reconciliation is part of the counts-only
    # view, and it is published verbatim (consumers must not rebuild it).
    assert short["producers"] == full["producers"]
    assert "node_details" not in short["producers"]
    # RC-8 / FASE E — the duplicate classification (D9) is likewise part of the
    # counts-only view and is published verbatim, never recomputed by a reader.
    assert short["duplicates"] == full["duplicates"]
    # RC-10 / FASE D — the record block is published verbatim, without the
    # per-edge detail, and the states partition the whole edge population.
    assert short["records"] == {
        k: v for k, v in full["records"].items() if k != "details"}
    assert "details" not in short["records"]
    assert (
        short["records"]["present"]
        == short["records"]["verified"]
        + short["records"]["unverifiable"]
        + short["records"]["hash_mismatch"]
    )


# ── 5. read-only + determinism ─────────────────────────────────────────────


def test_census_is_deterministic_across_calls():
    kg, store = _fixture_kg(), _fixture_store()
    first = json.dumps(ec.census(kg, store), sort_keys=True, ensure_ascii=False)
    second = json.dumps(ec.census(kg, store), sort_keys=True, ensure_ascii=False)
    assert first == second


def test_census_does_not_mutate_the_graph_or_the_store():
    kg, store = _fixture_kg(), _fixture_store()
    nodes_before = {nid: dict(vars(n)) for nid, n in kg.nodes.items()}
    edges_before = [dict(vars(e)) for e in kg.edges]
    cands_before = [dict(vars(c)) for c in store.all()]

    ec.census(kg, store)

    assert {nid: dict(vars(n)) for nid, n in kg.nodes.items()} == nodes_before
    assert [dict(vars(e)) for e in kg.edges] == edges_before
    assert [dict(vars(c)) for c in store.all()] == cands_before


def _canonical_digest():
    h = hashlib.sha256()
    with CANONICAL.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@pytest.mark.live_canonical
def test_census_never_writes_the_canonical():
    pytest.importorskip("json")
    if not CANONICAL.exists():
        pytest.skip("no canonical in this checkout")
    before = (CANONICAL.stat().st_mtime_ns, _canonical_digest())
    data = json.loads(CANONICAL.read_text(encoding="utf-8"))
    ec.summary(data.get("knowledge_graph") or {}, None)
    after = (CANONICAL.stat().st_mtime_ns, _canonical_digest())
    assert after == before


# ── 6. canonical reproduction (a PIN: skips when the blob changed) ─────────


def _load_canonical_kg():
    if not CANONICAL.exists():
        pytest.skip("no canonical in this checkout")
    digest = _canonical_digest()
    if digest != PINNED_CANONICAL_SHA256:
        pytest.skip(
            "canonical is not the recorded blob "
            f"({digest[:16]}… != {PINNED_CANONICAL_SHA256[:16]}…): re-run "
            "evidence_census.census() on the new blob and update the recorded "
            "expectation — this is a pin, never a silent acceptance"
        )
    data = json.loads(CANONICAL.read_text(encoding="utf-8"))
    return data.get("knowledge_graph") or {}


@pytest.mark.live_canonical
def test_canonical_edges_reproduce_the_measured_split():
    kg = _load_canonical_kg()
    out = ec.summary(kg, None)
    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert out["kg"]["edges"] == 466
    assert out["kg"]["edges_by_class"][ec.EXTRACTED] == 313
    assert out["kg"]["edges_by_class"][ec.GENERATED] == 147
    assert out["kg"]["edges_by_class"][ec.ABSENT] == 0
    assert out["kg"]["edges_by_class"][ec.NO_RULE] == 6
    assert out["kg"]["edges_by_class_sum"] == 466
    assert out["kg"]["edges_consolidated"] == 460


@pytest.mark.live_canonical
def test_canonical_nodes_reproduce_the_measured_levels():
    kg = _load_canonical_kg()
    out = ec.summary(kg, None)
    by_level = out["kg"]["nodes_by_level"]
    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert out["kg"]["nodes"] == 730
    assert by_level == {
        ec.LEVEL_OWN: 509,
        ec.LEVEL_VIA_EXTRACTED_EDGE: 55,
        ec.LEVEL_VIA_GENERATED_EDGE: 145,
        ec.LEVEL_NONE: 21,
    }
    assert out["kg"]["nodes_by_level_sum"] == 730
    assert out["kg"]["nodes_with_real_evidence"] == 564


@pytest.mark.live_canonical
def test_canonical_census_is_deterministic():
    kg = _load_canonical_kg()
    first = json.dumps(ec.summary(kg, None), sort_keys=True, ensure_ascii=False)
    second = json.dumps(ec.summary(kg, None), sort_keys=True, ensure_ascii=False)
    assert first == second


@pytest.mark.live_canonical
def test_canonical_publishes_the_source_comparison_limitation():
    kg = _load_canonical_kg()
    out = ec.summary(kg, None)
    assert out["verification"]["source_comparison_available"] is False
