"""FASE 6 / 7 / 10 — Semantic characterization of the "COSA HO APRESO" report.

This module pins the SEMANTICS of every field of the acquisition-axes block
("## Assi di acquisizione", "## Evoluzione cognitiva", "## Limiti attuali")
as produced by ``KnowledgeQueryService.aggregate()`` and rendered by
``KnowledgeSummaryBuilder.build_cognitive()``.

It is a CHARACTERIZATION suite: it asserts the behaviour actually implemented,
derived by reading the producer, not an intended contract. Where the audit
brief proposed an expected value that the code cannot produce, the case is
implemented literally AND the real value is asserted; the divergence is
documented below instead of being papered over.

Isolation
---------
No live datastore. The fakes are the ones already used by
``tests/test_knowledge_query_service.py`` (reused, not re-scaffolded), and
``tests/conftest.py`` re-points ``persistence.SAVE_PATH`` / ``auth.USERS_FILE``
to a temp dir at import time, before any test module is imported.

MEASURED DIVERGENCES between the audit brief and the code
---------------------------------------------------------
The brief's CASO B/C/D expected values diverged from the code at audit time
(2026-09-29); the semantic repair (2026-10-02) changed the contract for C/D.
The current outcomes are governed by two producer facts, re-verified by reading
``knowledge_query_service.py``:


Two producer facts govern the CURRENT contract (semantic repair, 2026-10-02):

  (1) A KG node reaches the ``acquired`` axis only with provenance —
      ``sources`` non-empty, ``access_count > 0``, ``evidence_ids``, or a
      fact-level source. A node with empty provenance and no use is a bare
      semantic SIGNAL (the ``source`` origin stamp is admission metadata, not
      acquisition evidence).
      => brief's CASO B ("sources=[]" -> acquired=1) still yields acquired=0.

  (2) ``aggregate()`` counts are authoritative and mutually exclusive
      (verified -> consolidated, provenanced-unverified -> acquired, else
      signal): ``signal + acquired + consolidated == KG nodes``. The old
      in-aggregate coherence guard (``validated==0 or acquired==0 ->
      consolidated=0``) was REMOVED because it made the KG partition valid only
      by accident and could drive ``consolidation_level`` above 1. Coherence is
      now a PRESENTATION rule in ``build_cognitive`` (consolidated labels and
      section are withheld without acquisition backing) and never falsifies a
      count.
      => brief's CASO C (1 validated + 1 verified node) now yields
         consolidated=1 (the section is still withheld at presentation).
      => brief's CASO D (conflicting + 1 verified node) yields consolidated=1;
         a conflicting candidate is never consolidated.

Each case is implemented twice: ``_as_specified`` (asserting the real,
post-repair authoritative outcome) and ``_intended`` (the minimum backing that
also renders the section at presentation time).
"""

import pytest

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.knowledge_query_service import KnowledgeQueryService
from tests.test_knowledge_query_service import (
    _Candidate,
    _FakeCandidates,
    _FakeKG,
)

ABSTENTION = (
    "Non ho ancora abbastanza conoscenze consolidate per "
    "costruire una sintesi affidabile."
)

COUNT_AXES = (
    "signal", "candidate", "validated", "acquired", "consolidated",
    "pending", "rejected", "conflicting", "duplicates",
)

# Keys aggregate() returns that are NOT acquisition axes: the presentation
# labels, the derived ratio, and the edge-level reconciliation counters
# (``consolidated_relations`` / ``validated_candidates_consolidated``). The two
# counters are cross-population DERIVED readings that reconcile the statement
# axis with the node axes — they are not members of the mutually exclusive KG
# partition, so they are listed here rather than in COUNT_AXES.
NON_AXIS_KEYS = {
    "labels", "consolidation_level",
    # 2026-11-07 — the CONSOLIDATED axis read by provenance class, the same
    # derived refinement H1 gives the acquired axis (documentary + technical
    # == consolidated by construction), never a new bucket.
    "consolidated_documentary_provenance",
    "consolidated_technical_provenance",
    "consolidated_relations", "validated_candidates_consolidated",
    # RC-4 P3 — further DERIVED cross-population readings added to the same
    # reconciliation block, by candidate ID, never by label:
    #   * validated_without_consolidated_relation: validated candidates with no
    #     KG edge carrying their ``validated:<id>`` rule;
    #   * edges_referencing_nonvalidated_candidates: EDGE count (not candidate)
    #     whose rule points at a candidate no longer ``validated``.
    "validated_without_consolidated_relation",
    "edges_referencing_nonvalidated_candidates",
    # H1 (governed decision 2026-10-17, option A) — the ACQUIRED axis READ by
    # provenance CLASS. Derived refinement of the same nodes, never a new
    # bucket: documentary + technical == acquired by construction.
    "acquired_documentary_provenance",
    "acquired_technical_provenance",
    "acquired_technical_producers",
    # Conflict-verdict coherence (2026-10-18) — DERIVED sub-populations of the
    # ``conflicting`` lifecycle axis. ``conflicting`` stays the state
    # partition; these two say how many of those verdicts the certified
    # detector still demonstrates and how many are pre-R6/R7 history.
    "conflicting_effective",
    "conflicting_superseded",
    # RC-8 — the evidence census is a NESTED census object published under one
    # key (edges by class, nodes by level, per-document split, verification
    # status). It is not an axis of the KG partition: it classifies the
    # evidence BEHIND the existing buckets and adds no node/candidate bucket.
    "evidence",
    # RC-8 / FASE E — DERIVED cross-population readings of the ONE census.
    # ``duplicates`` (the pre-existing axis) counts CandidateStore candidates
    # reinforced from >1 source; the two keys below SPLIT that same population
    # by what the repetition actually is: a re-observation of one source versus
    # agreement between independent sources. They are subsets of ``duplicates``
    # by construction and are never added to the KG partition.
    "duplicates_repeated_same_source",
    "duplicates_corroborated_multiple_sources",
}


class _CandidateWithHits(_Candidate):
    """_Candidate plus the ``source_hits`` field read by aggregate() line 304.

    The base fake has no ``source_hits``, so aggregate() falls back to the
    default 1 and the duplicates axis is structurally 0. Carrying the field
    explicitly is what allows the orthogonal-counter claim to be tested.
    """

    def __init__(self, subject, state="pending", source_hits=1):
        super().__init__(subject, state=state)
        self.source_hits = source_hits


def _aggregate(candidates=None, kg=None):
    svc = KnowledgeQueryService(
        knowledge_graph=kg,
        candidate_store=_FakeCandidates(candidates) if candidates is not None else None,
    )
    return svc.aggregate()


def _render(axes):
    return KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )


def _kg_with(verified_nodes=(), provenanced_nodes=()):
    """Build a fake KG. ``provenanced`` nodes carry access_count=3, which is
    what the existing test_acquired_when_kg_node_not_verified (line 124-134)
    already relies on to reach the ACQUIRED axis."""
    kg = _FakeKG()
    for label in verified_nodes:
        kg.add_node(label, verified=True)
    for label in provenanced_nodes:
        nid = kg.add_node(label, verified=False)
        kg.nodes[nid].access_count = 3
    return kg


# ── FASE 6, CASO A: validated>0, acquired=0, consolidated=0 ────────────


def test_caso_a_validated_without_kg_has_no_consolidation():
    """1 validated candidate, empty KG. No acquisition, no consolidation."""
    agg = _aggregate(candidates=[_Candidate("Alpha", state="validated")])

    assert agg["validated"] == 1
    assert agg["candidate"] == 1
    assert agg["acquired"] == 0
    assert agg["consolidated"] == 0
    # acquired == 0 -> max(1, 0) == 1 -> 0 / 1 == 0.0
    assert agg["consolidation_level"] == 0.0

    text = _render(agg)
    assert "• Validati: 1" in text
    assert "• Acquisiti: 0" in text
    assert "• Consolidati: 0" in text
    assert "Livello consolidamento: 0%" in text
    assert "## Conoscenze acquisite" not in text
    assert "## Conoscenze consolidate" not in text
    # validated label is the only one that may render
    assert "## Conoscenze validate" in text


# ── FASE 6, CASO B as literally specified ───────────────────────────────


def test_caso_b_as_specified_unprovenanced_node_is_signal_not_acquired():
    """Brief CASO B: 1 validated + 1 node verified=False, sources=[].

    MEASURED: the node has no provenance (sources empty AND access_count 0),
    so aggregate() classifies it as a semantic SIGNAL, not ACQUIRED.
    Expected ``acquired == 1`` is unreachable with this fixture.
    """
    kg = _FakeKG()
    kg.add_node("Beta", verified=False)          # sources=[], access_count=0
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")], kg=kg,
    )

    assert agg["signal"] == 1
    assert agg["acquired"] == 0                 # NOT 1 — see module docstring
    assert agg["consolidated"] == 0
    assert agg["consolidation_level"] == 0.0
    assert agg["labels"]["signal"] == ["Beta"]
    assert agg["labels"]["acquired"] == []
    assert "## Nodi KG senza evidenza di acquisizione" in _render(agg)
    assert "## Conoscenze acquisite" not in _render(agg)


# ── FASE 6, CASO B intended (minimum backing that reaches ACQUIRED) ────


def test_caso_b_intended_provenanced_node_is_acquired_without_consolidation():
    """Same intent as brief CASO B, with the provenance the producer requires."""
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")],
        kg=_kg_with(provenanced_nodes=["Beta"]),
    )

    assert agg["validated"] == 1
    assert agg["acquired"] == 1
    assert agg["consolidated"] == 0
    assert agg["consolidation_level"] == 0.0   # 0 / max(1,1)
    assert agg["labels"]["acquired"] == ["Beta"]
    assert "## Conoscenze acquisite" in _render(agg)
    assert "## Conoscenze consolidate" not in _render(agg)


# ── FASE 6, CASO C as literally specified ───────────────────────────────


def test_caso_c_as_specified_counts_the_verified_node_but_renders_no_section():
    """Brief CASO C: 1 validated + 1 node verified=True.

    CONTRACT CHANGE (semantic repair, FASE 9): the coherence guard that used to
    live INSIDE ``aggregate()`` (``knowledge_query_service.py:353``) was
    removed. It made verified nodes disappear from the KG partition and drove
    ``consolidation_level`` above 1.

    The counts are now authoritative: ``consolidated == 1``. The coherence
    requirement survives as a PRESENTATION rule in ``build_cognitive``, which
    withholds the consolidated *labels* and the section header without
    falsifying any count. So the node is counted, and the section is still not
    rendered.
    """
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")],
        kg=_kg_with(verified_nodes=["Gamma"]),
    )

    # authoritative counts: the verified node is in the KG partition
    assert agg["consolidated"] == 1
    assert agg["acquired"] == 0
    assert agg["labels"]["consolidated"] == ["Gamma"]
    # 1 / (0 + 1) — bounded, and 1.0 means "everything learned is verified"
    assert agg["consolidation_level"] == 1.0
    # presentation still withholds the section: labels need acquisition backing
    assert "## Conoscenze consolidate" not in _render(agg)


# ── FASE 6, CASO C intended (consolidation actually reachable) ──────────


def test_caso_c_intended_consolidated_renders_with_full_backing():
    """consolidated == 1 with provenance backing: the minimum real state that
    renders the section.

    CONTRACT CHANGE: ``consolidation_level`` is now the consolidated share of
    the learned KG subgraph — ``consolidated / (acquired + consolidated)`` —
    so 1 of 2 learned nodes is 50%, not 100%. The previous
    ``consolidated / max(1, acquired)`` compared two mutually exclusive buckets
    and could exceed 1.
    """
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")],
        kg=_kg_with(
            verified_nodes=["Gamma"],
            provenanced_nodes=["Beta"],
        ),
    )

    assert agg["validated"] == 1
    assert agg["acquired"] == 1
    assert agg["consolidated"] == 1
    assert agg["consolidation_level"] == 0.5    # 1 / (1 + 1)
    assert agg["labels"]["consolidated"] == ["Gamma"]
    text = _render(agg)
    assert "## Conoscenze acquisite" in text
    assert "## Conoscenze consolidate" in text
    assert "• Consolidati: 1" in text
    assert "Livello consolidamento: 50%" in text


# ── FASE 6, CASO D as literally specified ───────────────────────────────


def test_caso_d_as_specified_conflicting_candidate_is_not_consolidated():
    """Brief CASO D: 1 conflicting candidate + 1 verified node.

    CONTRACT CHANGE (semantic repair, FASE 9): with the in-aggregate guard
    removed, the verified node is counted (``consolidated == 1``). What still
    holds is the claim the brief actually cared about: a CONFLICTING candidate
    is never consolidated. The conflict is reported in its own axis and the
    section is withheld at presentation time.
    """
    agg = _aggregate(
        candidates=[_Candidate("Delta", state="conflicting")],
        kg=_kg_with(verified_nodes=["Gamma"]),
    )

    assert agg["conflicting"] == 1
    assert agg["candidate"] == 1
    assert agg["validated"] == 0
    # the conflicting candidate contributed nothing to the consolidated axis
    assert agg["consolidated"] == 1              # == the verified KG node only
    assert agg["consolidation_level"] == 1.0    # 1 / (0 + 1)
    assert agg["labels"]["consolidated"] == ["Gamma"]
    text = _render(agg)
    assert "• In conflitto: 1" in text
    assert "## Conoscenze consolidate" not in text


# ── FASE 6, CASO D intended (conflict vs consolidation, fully backed) ───


def test_caso_d_intended_conflicting_label_absent_from_consolidated():
    """A conflicting candidate coexists with a genuinely consolidated node;
    the conflict must not leak into the consolidated population."""
    agg = _aggregate(
        candidates=[
            _Candidate("Alpha", state="validated"),
            _Candidate("Delta", state="conflicting"),
        ],
        kg=_kg_with(
            verified_nodes=["Gamma"],
            provenanced_nodes=["Beta"],
        ),
    )

    assert agg["conflicting"] == 1
    assert agg["consolidated"] == 1
    assert agg["labels"]["consolidated"] == ["Gamma"]
    assert "Delta" not in agg["labels"]["consolidated"]
    assert "Delta" not in agg["labels"]["validated"]
    assert "• In conflitto: 1" in _render(agg)
    assert "## Conoscenze consolidate" in _render(agg)


# ── FASE 6, duplicates: orthogonal counter ──────────────────────────────


def test_duplicates_axis_counts_candidates_with_multiple_source_hits():
    agg = _aggregate(candidates=[
        _CandidateWithHits("Alpha", state="validated", source_hits=1),
        _CandidateWithHits("Beta", state="pending", source_hits=2),
        _CandidateWithHits("Gamma", state="rejected", source_hits=3),
    ])

    assert agg["duplicates"] == 2
    # the duplicate flag is ORTHOGONAL to the lifecycle state: the same
    # candidate is counted once in its state and once in duplicates.
    assert agg["candidate"] == 3
    assert agg["validated"] + agg["pending"] + agg["rejected"] == 3
    assert "• Duplicati fra candidati (CandidateStore): 2" in _render(agg)


def test_duplicates_axis_is_zero_when_every_source_hits_is_one():
    agg = _aggregate(candidates=[
        _CandidateWithHits("Alpha", state="validated", source_hits=1),
    ])
    assert agg["duplicates"] == 0


def test_duplicates_absent_key_defaults_to_one_not_to_an_error():
    """A candidate object with no source_hits at all (the base _Candidate
    fake) must not crash the axis: aggregate() defaults it to 1."""
    agg = _aggregate(candidates=[_Candidate("Alpha", state="validated")])
    assert agg["duplicates"] == 0


# ── Invariants that ARE guaranteed by the producer ──────────────────────


@pytest.mark.parametrize("state", ["pending", "rejected", "conflicting"])
def test_lifecycle_states_are_disjoint_from_validated(state):
    agg = _aggregate(candidates=[
        _Candidate("Alpha", state="validated"),
        _Candidate("Beta", state=state),
    ])
    assert agg["validated"] == 1
    assert agg[state] == 1
    assert agg["candidate"] == 2


def test_validated_plus_lifecycle_states_equals_candidate():
    agg = _aggregate(candidates=[
        _Candidate("Alpha", state="validated"),
        _Candidate("Beta", state="pending"),
        _Candidate("Gamma", state="rejected"),
        _Candidate("Delta", state="conflicting"),
    ])
    total = (
        agg["validated"] + agg["pending"] + agg["rejected"] + agg["conflicting"]
    )
    assert total == agg["candidate"] == 4
    assert agg["validated"] <= agg["candidate"]


def test_signal_plus_acquired_plus_consolidated_equals_kg_nodes():
    """KG buckets are mutually exclusive per node (lines 338-349)."""
    kg = _kg_with(
        verified_nodes=["Gamma", "Epsilon"],
        provenanced_nodes=["Beta", "Zeta"],
    )
    kg.add_node("Eta", verified=False)          # bare signal
    agg = _aggregate(candidates=[_Candidate("Alpha", state="validated")], kg=kg)

    assert agg["signal"] + agg["acquired"] + agg["consolidated"] == len(kg.nodes)


def test_labels_are_a_subset_of_counts_for_every_labeled_axis():
    agg = _aggregate(
        candidates=[
            _Candidate("Alpha", state="validated"),
            _Candidate("Delta", state="conflicting"),
        ],
        kg=_kg_with(
            verified_nodes=["Gamma"],
            provenanced_nodes=["Beta"],
        ),
    )
    for axis, labels in agg["labels"].items():
        assert len(labels) <= agg[axis], axis
        if labels:
            assert agg[axis] >= 1, axis


# ── Invariants that are NOT global (populations differ) ────────────────


def test_acquired_exceeding_validated_is_possible_and_not_an_invariant():
    """1 validated candidate but 2 provenance-backed KG nodes: acquired(2) >
    validated(1). The two axes count different populations."""
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")],
        kg=_kg_with(provenanced_nodes=["Beta", "Zeta"]),
    )
    assert agg["acquired"] == 2
    assert agg["validated"] == 1
    assert agg["acquired"] > agg["validated"]


def test_consolidated_exceeding_acquired_is_possible_and_not_an_invariant():
    """3 verified KG nodes but only 1 acquired node: consolidated(3) >
    acquired(1). Both are KG buckets but of different sub-populations."""
    agg = _aggregate(
        candidates=[_Candidate("Alpha", state="validated")],
        kg=_kg_with(
            verified_nodes=["Gamma", "Epsilon", "Theta"],
            provenanced_nodes=["Beta"],
        ),
    )
    assert agg["consolidated"] == 3
    assert agg["acquired"] == 1
    assert agg["consolidated"] > agg["acquired"]


# ── FASE 7, empty state ─────────────────────────────────────────────────


def test_empty_state_axes_dict_abstains_verbatim():
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes={},
    )
    assert ABSTENTION in text
    assert "• Nessuna conoscenza ancora consolidata." in text
    assert "## Assi di acquisizione" not in text
    assert "## Conoscenze validate" not in text


def test_empty_state_axes_none_abstains_verbatim():
    """state_axes=None takes the summary.acquisition_axes() fallback; with a
    structurally empty KnowledgeSummary every axis is zero, so the report must
    abstain and must NOT infer knowledge from empty containers."""
    summary = KnowledgeSummary()
    assert summary.acquisition_axes()["candidate"] == 0
    assert summary.new_concepts == []
    assert summary.new_relations == []
    assert summary.consolidated_knowledge == []

    text = KnowledgeSummaryBuilder.build_cognitive(summary, state_axes=None)
    assert ABSTENTION in text
    assert "## Assi di acquisizione" not in text


def test_labels_without_counts_abstain_and_never_render_knowledge():
    """Labels are presentation-only: they can never become a knowledge source."""
    text = _render({
        "signal": 0, "candidate": 0, "validated": 0,
        "acquired": 0, "consolidated": 0,
        "labels": {
            "signal": ["Sigma"],
            "validated": ["Alpha"],
            "acquired": ["Beta"],
        },
    })
    assert ABSTENTION in text
    assert "## Conoscenze validate" not in text
    assert "## Conoscenze acquisite" not in text
    assert "Sigma" not in text
    assert "Alpha" not in text


def test_lifecycle_detail_lines_render_whenever_the_axes_block_is_reached():
    """``if state_axes:`` guards the pending/rejected/conflicting lines, and it
    is falsy only for {}. But {} aborts into the abstention before the axes
    block, so in practice the axes block is only ever reached with a NON-EMPTY
    dict, where those lines are always rendered.

    Measured consequence: the lifecycle lines cannot be suppressed by a
    resolved-but-empty axes dict, and they are never emitted alongside the
    abstention."""
    text = _render({"signal": 1, "candidate": 0, "validated": 0,
                    "acquired": 0, "consolidated": 0,
                    "labels": {"signal": ["Sigma"]}})
    assert "## Assi di acquisizione" in text
    assert "• In attesa di validazione: 0" in text
    assert "• Rifiutati: 0" in text
    assert "• In conflitto: 0" in text

    # and the only falsy dict never reaches them
    abstained = _render({})
    assert ABSTENTION in abstained
    assert "• In attesa di validazione:" not in abstained


# ── C1 CONTRACT: `discarded` is not an aggregate axis (finding resolved) ──


def test_contract_aggregate_has_no_discarded_axis():
    """C1: the ``discarded`` axis does not exist in the aggregate contract.

    The RCA (measured, not assumed) proved the key was never a *missing*
    producer: it was **out of domain**. ``KnowledgeQueryService`` is built
    from the KG and the CandidateStore only, while a discard count lives in
    episodic memory. An episodic item confirmed as an artifact moves the
    fallback count and leaves ``aggregate()`` untouched, so no wiring could
    ever have produced a value here.

    C1 therefore REMOVES the key rather than zeroing or re-filling it.
    """
    kg = _kg_with(verified_nodes=["Gamma"], provenanced_nodes=["Beta"])
    agg = _aggregate(candidates=[
        _Candidate("Alpha", state="validated"),
        _Candidate("Noise", state="rejected"),
        _Candidate("Clash", state="conflicting"),
    ], kg=kg)

    assert "discarded" not in agg, (
        "the key is outside aggregate()'s domain; if a producer now exists "
        "here the semantic contract moved and C3 must be opened as its own "
        "epic with its own exit criteria"
    )

    # The rest of the acquisition contract is intact: no collateral loss, and
    # no new ingestion counter smuggled in as a side effect (that is C3,
    # explicitly deferred).
    assert set(agg) - NON_AXIS_KEYS == set(COUNT_AXES)

    # The real rejection axis is untouched: `discarded` was NOT folded into it
    # (C2 is forbidden — rejected stays "failed validation", never "never
    # extracted").
    assert agg["rejected"] == 1
    assert agg["conflicting"] == 1
    assert agg["candidate"] == 3

    # And the renderer shows no discard figure for such a state.
    assert "Scartati" not in _render(agg)


def test_contract_documents_discarded_is_episodic_only_and_survives_its_own_name():
    """C1: ``documents_discarded`` survives as an explicitly episodic measure.

    It is no longer published under the ambiguous name ``discarded`` — that
    name is precisely what made the two read paths collide — but the datum
    itself is neither lost nor renamed away.

    The *rendering* half of this contract (the population gate, so an empty
    episodic population is never shown as "0 discarded") is pinned end-to-end
    through the real producer in
    ``test_cosa_ho_appreso_semantic_contract.py``; asserting it here as well
    would only duplicate it against a hand-built summary that would take the
    abstention early-return and never reach the section.
    """
    summary = KnowledgeSummary(documents_discarded=7, covered_experiences=3)

    axes = summary.acquisition_axes()
    assert "discarded" not in axes, (
        "the fallback must stop re-publishing documents_discarded under the "
        "name `discarded`: that name is what made the two read paths collide"
    )

    # The rest of the axes contract is untouched: the fallback derives only
    # the axes it can honestly compute without the CandidateStore. The
    # lifecycle keys (pending/rejected/conflicting) come from the
    # authoritative state_axes, not from here.
    assert set(axes) == {
        "signal", "candidate", "validated", "acquired", "consolidated",
        "duplicates",
    }

    # The datum survives under its own explicit name, so removing the axis
    # cannot be mistaken for losing the measurement.
    payload = summary.to_dict()
    assert payload["documents_discarded"] == 7
    assert payload["covered_experiences"] == 3

    # The episodic population is derivable from published fields alone — no
    # new counter was introduced to satisfy the gate.
    assert (
        payload["documents_discarded"] + payload["covered_experiences"]
    ) == 10
