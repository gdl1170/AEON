"""RC-8 / FASE F — the answer path DECLARES the evidence class of a relation.

The behavioural contract proven here:

* an EXTRACTED-backed relation is stated with its own predicate (``supporta X``);
* any other class — generated / absent / no rule / unclassified — is DECLARED
  as "senza una frase estratta a supporto e quindi non verificate" and is
  NEVER asserted as a plain relation;
* a node's registered provenance is quoted, and omitted when the node has none;
* the per-relation class is read from the SINGLE census classifier, so a
  private re-implementation in the answer path would be caught here.

Self-contained: the test builds its own nodes/edges inside the conftest epoch
and never asserts a canonical golden value. The classes are produced by the
real census, so it cannot pass with a second classifier.
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

from core import evidence_census as ec
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX,
    authorized_write,
)
from core.knowledge_extraction import DESCRIPTION_TEMPLATE_EMERGENT
from core.state_manager import get_state

# Generic phrase kept as a negative check: no relation may be asserted with it.
PLAIN = "è in relazione con"
CAUTION = "senza una frase estratta a supporto e quindi non verificat"  # -a / -e (2026-12-17)


def _build(subject: str,
           edges: Sequence[Tuple[str, str, List[str], List[str]]]):
    """Create *subject* with the given (relation, target, evidence, rules).

    Returns ``(router, subject_id)``. Labels are unique per subject so the
    module-scoped singleton cannot leak between tests. The writes go through
    the sanctioned ``authorized_write`` boundary (a pytest file may claim a
    sanctioned module to exercise the write path) — the test never weakens
    the KG-writer invariant.
    """
    router = get_state().cognitive_router
    kg = router._kg
    with authorized_write("knowledge_acquisition_engine"):
        sid = kg.add_node(subject, node_type="concept",
                          description=f"Concetto: {subject}.")
        for rel, target, evidence, rules in edges:
            tid = kg.add_node(target, node_type="concept")
            kg.add_edge(sid, tid, rel, confidence=0.8,
                        evidence=list(evidence), rules=list(rules))
    return router, sid


def _answer(router, subject: str) -> str:
    out = router._graph_concept_answer(subject)
    assert out is not None, f"no answer composed for {subject!r}"
    return out[0]


def _answer_q(router, subject: str, query: str) -> str:
    out = router._graph_concept_answer(subject, query)
    assert out is not None, f"no answer composed for {subject!r}"
    return out[0]


# ── (i) extracted relation: stated, not hedged, not over-claimed ────────────

def test_extracted_relation_is_stated_plainly_and_not_declared_unverified():
    router, _ = _build("ZephyrionA", [
        ("supports", "Protocollo Alfa",
         ["ZephyrionA supporta il protocollo Alfa."],
         [f"{VALIDATED_RULE_PREFIX}ftest_extracted"]),
    ])
    ans = _answer(router, "ZephyrionA")
    assert "ZephyrionA supporta Protocollo Alfa" in ans
    assert PLAIN not in ans
    assert CAUTION not in ans
    # "extracted" means "no generated template trace", never "verified".
    assert "verificato" not in ans.lower()


# ── (iii) generated relation: declared, never asserted ──────────────────────

def test_generated_relation_is_declared_and_never_asserted():
    router, _ = _build("ZephyrionB", [
        ("is_a", "PersoneB",
         [DESCRIPTION_TEMPLATE_EMERGENT.format(label="ZephyrionB")],
         [f"{VALIDATED_RULE_PREFIX}ftest_generated"]),
    ])
    ans = _answer(router, "ZephyrionB")
    assert CAUTION in ans
    assert f"{PLAIN} PersoneB" not in ans
    assert "ZephyrionB è PersoneB" not in ans
    assert "una relazione con PersoneB, ma senza una frase estratta" in ans


def test_absent_evidence_relation_is_declared():
    router, _ = _build("ZephyrionC", [
        ("is_a", "GeografiaC", [], [f"{VALIDATED_RULE_PREFIX}ftest_absent"]),
    ])
    ans = _answer(router, "ZephyrionC")
    assert CAUTION in ans
    assert f"{PLAIN} GeografiaC" not in ans
    assert "ZephyrionC è GeografiaC" not in ans


def test_rule_less_relation_is_declared_even_with_plain_evidence():
    # No ``validated:`` rule -> the edge was not produced by the consolidation
    # path, so its evidence cannot back a statement.
    router, _ = _build("ZephyrionD", [
        ("is_a", "TecnologiaD", ["ZephyrionD è una tecnologia."], []),
    ])
    ans = _answer(router, "ZephyrionD")
    assert CAUTION in ans
    assert f"{PLAIN} TecnologiaD" not in ans
    assert "ZephyrionD è TecnologiaD" not in ans


def test_mixed_relations_are_split_into_the_right_clauses():
    router, _ = _build("ZephyrionE", [
        # "E" alone would read as a trailing conjunction, not as a name.
        ("supports", "Protocollo Eta",
         ["ZephyrionE supporta il protocollo Eta."],
         [f"{VALIDATED_RULE_PREFIX}ftest_mix_ok"]),
        ("is_a", "PersoneE",
         [DESCRIPTION_TEMPLATE_EMERGENT.format(label="ZephyrionE")],
         [f"{VALIDATED_RULE_PREFIX}ftest_mix_gen"]),
    ])
    ans = _answer(router, "ZephyrionE")
    assert "ZephyrionE supporta Protocollo Eta" in ans
    assert f"{PLAIN} PersoneE" not in ans
    assert "ZephyrionE è PersoneE" not in ans
    assert "una relazione con PersoneE, ma senza una frase estratta" in ans


# ── provenance ──────────────────────────────────────────────────────────────

def test_registered_provenance_is_quoted_and_absent_when_none():
    router, sid = _build("ZephyrionF", [
        ("supports", "Protocollo F",
         ["ZephyrionF supporta il protocollo F."],
         [f"{VALIDATED_RULE_PREFIX}ftest_prov"]),
    ])
    kg = router._kg
    with authorized_write("knowledge_acquisition_engine"):
        kg.register_source(sid, "file:ftest-f1.txt")
    ans = _answer(router, "ZephyrionF")
    assert "fonti:" in ans and "file:ftest-f1.txt" in ans

    # A node with no registered provenance must NOT claim one.
    router2, _ = _build("ZephyrionG", [
        ("supports", "Protocollo G",
         ["ZephyrionG supporta il protocollo G."],
         [f"{VALIDATED_RULE_PREFIX}ftest_noprov"]),
    ])
    ans2 = _answer(router2, "ZephyrionG")
    assert "fonti:" not in ans2


# ── the class comes from the SINGLE census classifier ───────────────────────

def test_relation_class_is_the_census_class_not_a_local_rule():
    router, sid = _build("ZephyrionH", [
        ("supports", "Protocollo H",
         ["ZephyrionH supporta il protocollo H."],
         [f"{VALIDATED_RULE_PREFIX}ftest_id_ok"]),
        ("is_a", "PersoneH",
         [DESCRIPTION_TEMPLATE_EMERGENT.format(label="ZephyrionH")],
         [f"{VALIDATED_RULE_PREFIX}ftest_id_gen"]),
    ])
    kg = router._kg
    view = router._semantic_memory.get("ZephyrionH")
    assert view.relations, "the view must expose the relations"
    assert all(r.get("evidence_class") in ec.EDGE_CLASSES
               for r in view.relations), view.relations
    for e in kg.get_edges(sid):
        other = e.target_id if e.source_id == sid else e.source_id
        label = kg.nodes[other].label
        expected, _rule = ec.classify_edge(e)
        match = [r for r in view.relations if r["target"] == label]
        assert match, f"relation to {label!r} missing from the view"
        assert match[0]["evidence_class"] == expected, (
            f"answer path disagrees with the census for {label!r}: "
            f"{match[0]['evidence_class']!r} != {expected!r}")


# ── honest abstention + stability ───────────────────────────────────────────

def test_unknown_topic_is_never_composed():
    router = get_state().cognitive_router
    assert router._graph_concept_answer("ZephyrionNonEsisteXyzzy") is None


def test_the_composed_answer_is_stable_across_calls():
    router, _ = _build("ZephyrionI", [
        ("is_a", "PersoneI",
         [DESCRIPTION_TEMPLATE_EMERGENT.format(label="ZephyrionI")],
         [f"{VALIDATED_RULE_PREFIX}ftest_stable"]),
    ])
    assert _answer(router, "ZephyrionI") == _answer(router, "ZephyrionI")


# ── near-miss resolution is DECLARED (RC-8 / FASE F) ────────────────────────
# A topic reached through semantic neighbour resolution was not named by the
# query: the answer must say it is reporting the nearest concept. The clause is
# token-based (never a substring test), so ``ZephyrionM`` inside ``ZephyrionMx``
# is NOT a naming.

def test_a_query_naming_the_topic_carries_no_disclosure():
    router, _ = _build("ZephyrionJ", [
        ("supports", "Protocollo J",
         ["ZephyrionJ supporta il protocollo J."],
         [f"{VALIDATED_RULE_PREFIX}ftest_named"]),
    ])
    ans = _answer_q(router, "ZephyrionJ", "cos'è ZephyrionJ?")
    assert "Nessuna corrispondenza esatta" not in ans, ans
    assert "supporta Protocollo J" in ans, ans


def test_a_query_not_naming_the_topic_is_disclosed():
    router, _ = _build("ZephyrionK", [
        ("supports", "Protocollo K",
         ["ZephyrionK supporta il protocollo K."],
         [f"{VALIDATED_RULE_PREFIX}ftest_unnamed"]),
    ])
    ans = _answer_q(router, "ZephyrionK", "cos'è ZephyronK?")
    assert "Nessuna corrispondenza esatta nel grafo" in ans, ans
    assert "«ZephyrionK»" in ans, ans
    # The declaration only prepends: the real answer is still composed.
    assert "supporta Protocollo K" in ans, ans


def test_an_empty_query_never_carries_the_disclosure():
    router, _ = _build("ZephyrionL", [
        ("supports", "Protocollo L",
         ["ZephyrionL supporta il protocollo L."],
         [f"{VALIDATED_RULE_PREFIX}ftest_noquery"]),
    ])
    ans = _answer(router, "ZephyrionL")
    assert "Nessuna corrispondenza esatta" not in ans, ans


def test_a_substring_is_not_a_naming_of_the_topic():
    router, _ = _build("ZephyrionM", [
        ("supports", "Protocollo M",
         ["ZephyrionM supporta il protocollo M."],
         [f"{VALIDATED_RULE_PREFIX}ftest_substring"]),
    ])
    # ``ZephyrionM`` is a substring of ``ZephyrionMx`` but not a token of it.
    ans = _answer_q(router, "ZephyrionM", "cos'è ZephyrionMx?")
    assert "Nessuna corrispondenza esatta nel grafo" in ans, ans
