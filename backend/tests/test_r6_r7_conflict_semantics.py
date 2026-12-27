"""R6/R7 — semantic conflict resolution (spec §20–§25, §28, §30).

The rule under test:

    same subject + same predicate + different object
    is NOT sufficient to declare a conflict. The conflict must be
    SEMANTICALLY DEMONSTRATED, never merely deduced from string difference.

Final classification principle exercised here:

    A has two compatible properties  -> KNOWLEDGE        (no conflict)
    A has two incompatible ones      -> CONFLICTING     (blocks consolidation)
    A has insufficient information   -> UNKNOWN         (never promoted)
"""

from __future__ import annotations

import json

import pytest

from core.conflict_semantics import (
    ConflictMetrics,
    ConflictVerdict,
    Exclusivity,
    ObjectRelation,
    Proposition,
    TemporalOverlap,
    assess_pair,
    is_disjoint,
    is_opposed,
    relation_exclusivity,
)
from tests.semantic_fixtures import (
    COMPATIBLE_ONTOLOGY,
    contradiction_ontology,
    lifecycle_ontology,
    ontology_with_disjoint,
    type_ontology,
)


def _pair(subject, predicate, obj_a, obj_b, *, ontology=None,
          a_from=None, b_from=None, evidence_a=None, evidence_b=None,
          provenance_a=None, provenance_b=None):
    a = Proposition(
        subject, predicate, obj_a, label=obj_a, evidence=evidence_a,
        provenance=provenance_a or {"origin": "consolidated_kg"},
        valid_from=a_from,
    )
    b = Proposition(
        subject, predicate, obj_b, label=obj_b, evidence=evidence_b,
        provenance=provenance_b or {"origin": "candidate"},
        valid_from=b_from,
    )
    return assess_pair(subject, predicate, a, b, ontology=ontology)


# ── §20 Ultimate Raspberry: compatible multi-valued knowledge ───────────
def test_ur_is_a_small_single_board_computer_and_linux_based_is_no_conflict():
    """The reported false conflict: both statements are simultaneously true."""
    a = _pair(
        "Ultimate Raspberry", "is_a",
        "piccolo computer a scheda singola", "basato su Linux",
    )
    assert a.verdict is ConflictVerdict.COMPATIBLE
    assert a.blocks_consolidation is False
    assert a.exclusivity is Exclusivity.NON_EXCLUSIVE
    assert a.reason


def test_ur_both_edges_can_survive_together():
    """No side effect may veto either statement."""
    for other in ("basato su Linux", "computer didattico", "single board computer"):
        verdict = _pair("Ultimate Raspberry", "is_a",
                        "piccolo computer a scheda singola", other).verdict
        assert verdict is not ConflictVerdict.CONFLICTING, other


# ── §21 true conflict: opposite states, same instant ─────────────────────
def test_current_status_active_vs_archived_is_conflicting():
    a = _pair("A", "current_status", "ACTIVE", "ARCHIVED",
              a_from=100.0, b_from=100.0)
    assert a.verdict is ConflictVerdict.CONFLICTING
    assert a.blocks_consolidation is True
    assert a.object_relation is ObjectRelation.OPPOSED
    assert a.temporal is TemporalOverlap.OVERLAP


def test_true_conflict_without_timestamps_is_still_conflicting():
    """Absent temporal data must not silently excuse a real contradiction."""
    a = _pair("A", "current_status", "ACTIVE", "ARCHIVED")
    assert a.verdict is ConflictVerdict.CONFLICTING


@pytest.mark.parametrize("left,right", [
    ("active", "archived"),
    ("enabled", "disabled"),
    ("true", "false"),
    ("aperto", "chiuso"),
])
def test_canonical_polar_opposites_conflict(left, right):
    assert is_opposed(left, right)
    assert _pair("A", "status", left, right).verdict is ConflictVerdict.CONFLICTING


# ── §22 multi-type: ontologically compatible classes ─────────────────────
def test_multi_type_compatible_classes_are_no_conflict():
    a = _pair("A", "is_a", "strumento", "linguaggio",
              ontology=COMPATIBLE_ONTOLOGY)
    assert a.verdict is ConflictVerdict.COMPATIBLE
    assert a.blocks_consolidation is False


def test_multi_type_unknown_classes_are_compatible_not_conflicting():
    """Different types are not a contradiction: absence of proof != conflict."""
    a = _pair("A", "is_a", "X", "Y", ontology=type_ontology("X", "Y"))
    assert a.verdict is not ConflictVerdict.CONFLICTING


# ── §23 disjointness ─────────────────────────────────────────────────────
def test_explicitly_disjoint_classes_conflict():
    a = _pair("A", "is_a", "Mammal", "Not-Mammal",
              ontology=ontology_with_disjoint(("Mammal", "Not-Mammal")))
    assert a.verdict is ConflictVerdict.CONFLICTING
    assert a.object_relation is ObjectRelation.DISJOINT


def test_disjointness_requires_ontology_never_string_difference():
    assert is_disjoint("Mammal", "Not-Mammal", None) is False
    assert _pair("A", "is_a", "Mammal", "Not-Mammal").verdict is not ConflictVerdict.CONFLICTING


# ── §24 temporal: succession is not contradiction ────────────────────────
def test_status_succession_over_time_is_no_conflict():
    a = _pair("A", "status", "ACTIVE", "ARCHIVED", a_from=100.0, b_from=200.0)
    assert a.verdict is ConflictVerdict.NO_CONFLICT
    assert a.temporal is TemporalOverlap.DISJOINT
    assert a.blocks_consolidation is False


def test_state_predicate_same_instant_is_conflict():
    a = _pair("A", "status", "ACTIVE", "ARCHIVED", a_from=100.0, b_from=100.0)
    assert a.verdict is ConflictVerdict.CONFLICTING


def test_belief_predicate_does_not_expire_with_time():
    """A newer belief does not retire an older one (is_a persists)."""
    a = _pair("A", "is_a", "animale", "linguaggio",
              a_from=100.0, b_from=999.0, ontology=contradiction_ontology())
    assert a.verdict is ConflictVerdict.CONFLICTING
    assert a.temporal is TemporalOverlap.OVERLAP


# ── §25 UNKNOWN is never promoted ────────────────────────────────────────
def test_unknown_predicate_yields_unknown_not_conflicting():
    a = _pair("A", "xyzzy_predicate", "X", "Y", ontology=contradiction_ontology())
    assert a.verdict is ConflictVerdict.UNKNOWN
    assert a.blocks_consolidation is False


def test_no_ontology_yields_no_manufactured_conflict():
    for predicate in ("is_a", "supports", "uses", "part_of"):
        a = _pair("A", predicate, "X", "Y", ontology=None)
        assert a.verdict is not ConflictVerdict.CONFLICTING, predicate


# ── relation exclusivity vocabulary ──────────────────────────────────────
@pytest.mark.parametrize("predicate", ["is_a", "tipo_di", "supports", "usa",
                                       "part_of", "written_in", "has_property"])
def test_multi_valued_predicates_are_non_exclusive(predicate):
    assert relation_exclusivity(predicate) is Exclusivity.NON_EXCLUSIVE


def test_identity_predicate_is_exclusive():
    assert relation_exclusivity("stesso_di") is Exclusivity.EXCLUSIVE
    a = _pair("A", "stesso_di", "X", "Y")
    assert a.verdict is ConflictVerdict.CONFLICTING


def test_unknown_predicate_exclusivity_is_unknown():
    assert relation_exclusivity("xyzzy_predicate") is Exclusivity.UNKNOWN


# ── §28 evidence and provenance are symmetric ────────────────────────────
def test_conflict_retains_both_claims_evidence_and_provenance():
    a = _pair(
        "A", "current_status", "ACTIVE", "ARCHIVED",
        evidence_a=["kg edge evidence: source A"],
        evidence_b=["candidate evidence: source B"],
        provenance_a={"origin": "consolidated_kg", "edge_id": "e1"},
        provenance_b={"origin": "candidate", "candidate_id": "c1"},
    )
    assert a.verdict is ConflictVerdict.CONFLICTING
    assert a.claim_a is not None and a.claim_b is not None
    assert a.evidence_a == ["kg edge evidence: source A"]
    assert a.evidence_b == ["candidate evidence: source B"]
    assert a.provenance_a["edge_id"] == "e1"
    assert a.provenance_b["candidate_id"] == "c1"
    payload = a.as_dict()
    assert payload["claim_a"] and payload["claim_b"]
    assert payload["evidence_a"] and payload["evidence_b"]
    assert json.dumps(payload)  # fully serialisable


def test_contradiction_record_carries_both_sides():
    a = _pair("A", "current_status", "ACTIVE", "ARCHIVED")
    record = a.contradiction_record()
    assert record["classification"] == "contradict"
    assert record["existing_label"] == "ACTIVE"
    assert record["candidate_label"] == "ARCHIVED"
    assert record["verdict"] == ConflictVerdict.CONFLICTING.value


# ── determinism ──────────────────────────────────────────────────────────
def test_assessment_is_deterministic():
    runs = [
        json.dumps(
            _pair("Ultimate Raspberry", "is_a", "piccolo computer", "Linux",
                  ontology=lifecycle_ontology()).as_dict(),
            sort_keys=True, default=str,
        )
        for _ in range(5)
    ]
    assert len(set(runs)) == 1


def test_subclass_walk_holds_no_cross_call_state():
    """Regression: the ontology must be an explicit argument of the traversal.

    A module-level holder made a later assessment inherit the ontology of an
    earlier one, so the same pair could be judged differently depending on
    what had been assessed before it.
    """
    from core.conflict_semantics import is_subclass

    strict = ontology_with_disjoint(("Mammal", "Not-Mammal"))
    silent = type_ontology("Mammal", "Not-Mammal")

    # same input, different ontologies, interleaved: never contaminated
    assert is_subclass("Mammal", "Not-Mammal", strict) is False
    first = _pair("A", "is_a", "Mammal", "Not-Mammal", ontology=strict).verdict
    assert is_subclass("Mammal", "Not-Mammal", silent) is False
    again = _pair("A", "is_a", "Mammal", "Not-Mammal", ontology=strict).verdict
    assert first is again is ConflictVerdict.CONFLICTING

    # an ontology-free assessment must not inherit a previous ontology
    with_onto = _pair("A", "is_a", "Mammal", "Not-Mammal", ontology=strict)
    without = _pair("A", "is_a", "Mammal", "Not-Mammal", ontology=None)
    assert with_onto.verdict is ConflictVerdict.CONFLICTING
    assert without.verdict is not ConflictVerdict.CONFLICTING


# ── §30 metrics ──────────────────────────────────────────────────────────
def test_metrics_track_false_conflicts_and_preserve_recall():
    metrics = ConflictMetrics()
    conflicting = ConflictVerdict.CONFLICTING
    compatible = ConflictVerdict.COMPATIBLE
    cases = [
        # (predicate, a, b, ontology, expected)
        ("is_a", "animale", "linguaggio", contradiction_ontology(), conflicting),
        ("current_status", "ACTIVE", "ARCHIVED", None, conflicting),
        ("is_a", "piccolo computer a scheda singola", "basato su Linux", None, compatible),
        ("is_a", "X", "Y", None, compatible),
    ]
    for predicate, a, b, ontology, expected in cases:
        metrics.record(_pair("S", predicate, a, b, ontology=ontology), expected)

    data = metrics.as_dict()
    assert data["comparisons"] == 4
    assert data["false_conflicts"] == 0
    assert data["false_conflict_rate"] == 0.0
    assert data["conflict_precision"] == 1.0
    assert data["conflict_recall"] == 1.0
    assert data["compatibility_rate"] == 0.5
    assert set(data) >= {
        "true_conflict_rate", "false_conflict_rate", "conflict_precision",
        "conflict_recall", "compatibility_rate",
    }
