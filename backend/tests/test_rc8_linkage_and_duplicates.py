"""RC-8 / FASE E — LINKAGE (P5) and DUPLICATES (D9), read from ONE census.

FASE D reconciled *admission* vs *acquisition* per producer. FASE E closes the
two remaining divergences the ``COSA HO APPRESO`` panel left to the reader:

* **P5 — a validated DECLARATION is not a materialised RELATION.** ``Validati:
  203`` (CandidateStore) and ``Relazioni consolidate: 189`` (KG edges) are
  populations of different kinds; the difference must say WHY a validated
  declaration produced no edge instead of being a bare subtraction. The census
  proves which endpoint is not a node (``subject_not_in_graph`` /
  ``object_not_in_graph``) or that both endpoints exist yet no edge carries the
  rule (``endpoints_present_edge_not_materialised``), and splits those
  declarations by EVIDENCE CLASS (extracted vs generated).
* **D9 — a duplicate is a RE-OBSERVATION, not corroboration.** ``source_hits >
  1`` counts seeing the SAME declaration again; independent agreement is
  ``independent_sources > 1``. The two classes are disjoint and are never summed
  into one "duplicates = quality" signal.

Everything here reads the ONE census (``core.evidence_census``): the panel and
the endpoint only format it, and no consumer recounts. The endpoint and renderer
tests assert the published shape, never a re-derivation.

The canonical cross-validation is a PIN: on a different blob it skips with the
instruction to re-measure, never silently accepting drifted numbers.
"""

from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from api.routes.knowledge import _what_i_learned_payload
from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.evidence_census import (
    DUPLICATE_CORROBORATED,
    DUPLICATE_READING,
    DUPLICATE_REPEATED,
    DUPLICATE_RULE,
    LINKAGE_ORPHAN_MISSING,
    LINKAGE_ORPHAN_OTHER,
    LINKAGE_ORPHAN_REVALIDATION,
    LINKAGE_READING,
    LINKAGE_REASON_ENDPOINTS_PRESENT,
    LINKAGE_REASON_OBJECT_ABSENT,
    LINKAGE_REASON_SUBJECT_ABSENT,
    _int_field,
    census,
    summary,
)
from core.knowledge_extraction import (
    DESCRIPTION_TEMPLATE_CATEGORY,
    GeneratedText,
)

CANONICAL = pathlib.Path(__file__).resolve().parents[1] / "state.json"

#: The blob the recorded expectations were measured on.
PINNED_CANONICAL_SHA256 = (
    # 32a re-cert 2026-12-19 (owner GO "fix all problem"); content values were
    # re-measured identical on the new blob. Previous pin 6d73bc9c (31a) kept
    # as history in .audit_p0_hashes.json.
    "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
)
#: Re-measured 2026-12-17 after the 31a ri-cert (F-09 D3).
#: Prior measurement history: 2026-11-07 after the 30a ri-cert (historical source recovery:
#: Alfabit + 13 core modules re-processed through SourceContinuum). Previous
#: pin 1105ec3d kept as history; its values are in the comment below.
#: Superseded pin, re-measured 2026-10-28 after the governed FASE-G O3+O6 swap:
#: the 11 stale `conflicting` candidates were requeued to `pending` (O3) and the
#: 2 orphan edges were declared retired in place (O6). Measured on the live blob:
#: edges count was ALREADY 194 on the pre-image (7bb55c35…, the historical
#: "195/189" figures refer to older blobs, e.g. b32c9a2d…), so no edge was
#: dropped; O6 changed only the 2 orphan edges' flags (dbddb463, ed431638) and
#: O3 changed only the 11 candidate states. Pre-image kept in
#: ~/AEON_quarantine/fase_g_o3_preimage_20261028_001527/ with MANIFEST.sha256.

GENERATED_SENTENCE = DESCRIPTION_TEMPLATE_CATEGORY.format(
    label="Python", category="Tecnologia"
)


# ── in-memory fakes (no datastore, no persistence) ──────────────────────────


class _Node:
    def __init__(self, label, *, verified=False, source="", sources=None,
                 access_count=0, aliases=None):
        self.id = label.strip().casefold()
        self.label = label
        self.verified = verified
        self.source = source
        self.sources = list(sources or [])
        self.access_count = access_count
        self.aliases = list(aliases or [])
        self.conversation_uses = 0
        self.evidence_ids = []
        self.fact = None


class _Edge:
    def __init__(self, source_id, target_id, *, origin="file:doc.pdf",
                 evidence=None, candidate_id="c1", relation_type="is_a"):
        self.id = f"e::{source_id}::{target_id}"
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = relation_type
        self.source = origin
        self.evidence = list(evidence or [])
        self.rules = [f"validated:{candidate_id}"] if candidate_id else []
        self.weight = 1.0


class _Cand:
    def __init__(self, cid, *, state="validated", subject="", predicate="is_a",
                 object="", evidence=None, source_hits=1, access_count=1,
                 independent_sources=1, state_reason=""):
        self.id = cid
        self.state = state
        self.subject = subject
        self.predicate = predicate
        self.object = object
        self.evidence = list(evidence or [])
        self.source_hits = source_hits
        self.access_count = access_count
        self.independent_sources = independent_sources
        self.state_reason = state_reason


class _KG:
    def __init__(self, nodes=None, edges=None):
        self.nodes = {n.id: n for n in (nodes or [])}
        self._order = [n.id for n in (nodes or [])]
        self.edges = list(edges or [])


class _Store:
    def __init__(self, candidates=None):
        self._candidates = list(candidates or [])

    def all(self):
        return list(self._candidates)

    def stats(self):
        by_state: dict = {}
        for candidate in self._candidates:
            state = getattr(candidate, "state", "") or ""
            by_state[state] = by_state.get(state, 0) + 1
        return {"by_state": by_state, "total": len(self._candidates)}


def _census(kg, candidates=None):
    """Full census (per-candidate detail included) for a small in-memory graph."""
    store = _Store(candidates) if candidates is not None else None
    return census(kg, store)


def _payload(kg, candidates=None):
    store = _Store(candidates) if candidates is not None else None
    return _what_i_learned_payload(kg=kg, store=store)


# ── 1. P5 — WHY a validated declaration has no relation ─────────────────────


def test_reason_names_the_missing_endpoint_not_a_bare_subtraction():
    # Subject is not a node, object is a node.
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [_Cand("c1", subject="Aeon", object="Python")])
    linkage = bodies["linkage"]

    assert linkage["validated_candidates_consolidated"] == 0
    assert linkage["validated_without_consolidated_relation"] == 1
    reasons = linkage["validated_without_consolidated_relation_by_reason"]
    assert reasons[LINKAGE_REASON_SUBJECT_ABSENT] == 1
    assert reasons[LINKAGE_REASON_OBJECT_ABSENT] == 0
    assert reasons[LINKAGE_REASON_ENDPOINTS_PRESENT] == 0


def test_reason_names_object_absent_when_only_the_subject_is_a_node():
    kg = _KG(nodes=[_Node("Aeon")])
    bodies = _census(kg, [_Cand("c1", subject="Aeon", object="Python")])
    reasons = bodies["linkage"]["validated_without_consolidated_relation_by_reason"]

    assert reasons[LINKAGE_REASON_SUBJECT_ABSENT] == 0
    assert reasons[LINKAGE_REASON_OBJECT_ABSENT] == 1
    assert reasons[LINKAGE_REASON_ENDPOINTS_PRESENT] == 0


def test_reason_is_endpoints_present_when_both_nodes_exist():
    kg = _KG(nodes=[_Node("Aeon"), _Node("Python")])
    bodies = _census(kg, [_Cand("c1", subject="Aeon", object="Python")])
    reasons = bodies["linkage"]["validated_without_consolidated_relation_by_reason"]

    # Both endpoints ARE nodes; the edge simply was not materialised. The
    # reason says so instead of pretending an endpoint is missing.
    assert reasons[LINKAGE_REASON_ENDPOINTS_PRESENT] == 1
    assert reasons[LINKAGE_REASON_SUBJECT_ABSENT] == 0
    assert reasons[LINKAGE_REASON_OBJECT_ABSENT] == 0


def test_without_relation_population_is_exhaustive_and_disjoint():
    kg = _KG(nodes=[_Node("Python"), _Node("Flask")])
    candidates = [
        _Cand("c1", subject="Aeon", object="Python"),      # subject absent
        _Cand("c2", subject="Flask", object="Django"),     # object absent
        _Cand("c3", subject="Flask", object="Python"),     # both present
    ]
    bodies = _census(kg, candidates)
    linkage = bodies["linkage"]
    reasons = linkage["validated_without_consolidated_relation_by_reason"]

    assert linkage["validated_without_consolidated_relation"] == 3
    assert sum(reasons.values()) == linkage["validated_without_consolidated_relation"]
    assert reasons == {
        LINKAGE_REASON_SUBJECT_ABSENT: 1,
        LINKAGE_REASON_OBJECT_ABSENT: 1,
        LINKAGE_REASON_ENDPOINTS_PRESENT: 1,
    }


def test_without_relation_splits_by_evidence_class():
    kg = _KG(nodes=[_Node("Python")])
    candidates = [
        _Cand("c1", subject="Aeon", object="Python",
              evidence=["Aeon is based on Python."]),
        _Cand("c2", subject="Flask", object="Python",
              evidence=[GeneratedText(GENERATED_SENTENCE)]),
    ]
    bodies = _census(kg, candidates)
    linkage = bodies["linkage"]
    by_class = linkage["validated_without_consolidated_relation_by_evidence_class"]

    assert linkage["validated_without_consolidated_relation"] == 2
    assert by_class["extracted"] == 1
    assert by_class["generated"] == 1
    assert sum(by_class.values()) == linkage["validated_without_consolidated_relation"]


def test_a_materialised_edge_excludes_the_candidate_from_without():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="c1")],
    )
    bodies = _census(kg, [_Cand("c1", subject="Aeon", object="Python")])
    linkage = bodies["linkage"]

    assert linkage["validated_candidates_consolidated"] == 1
    assert linkage["validated_without_consolidated_relation"] == 0
    assert linkage["validated_without_consolidated_relation_by_reason"] == {
        LINKAGE_REASON_SUBJECT_ABSENT: 0,
        LINKAGE_REASON_OBJECT_ABSENT: 0,
        LINKAGE_REASON_ENDPOINTS_PRESENT: 0,
    }


# ── 2. P5 — endpoint matching is exact (casefold + aliases, never fuzzy) ────


def test_endpoint_match_is_casefolded():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [_Cand("c1", subject="PYTHON", object="PYTHON")])
    detail = _validated_detail(bodies, "c1")
    assert detail["subject_in_graph"] is True
    assert detail["object_in_graph"] is True


def test_endpoint_match_resolves_aliases():
    kg = _KG(nodes=[_Node("Python", aliases=["CPython", "py"])])
    bodies = _census(kg, [_Cand("c1", subject="cpython", object="PY")])
    detail = _validated_detail(bodies, "c1")
    assert detail["subject_in_graph"] is True
    assert detail["object_in_graph"] is True


def test_endpoint_match_is_exact_not_fuzzy():
    # "pyth" and "python3" are NOT the node "Python": the census never stems,
    # regularises or infers, so "not an endpoint" stays a provable statement.
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        _Cand("c1", subject="pyth", object="Python"),
        _Cand("c2", subject="python3", object="Python"),
    ])
    assert _validated_detail(bodies, "c1")["subject_in_graph"] is False
    assert _validated_detail(bodies, "c2")["subject_in_graph"] is False


def test_subject_and_object_totals_count_the_same_population():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        _Cand("c1", subject="Python", object="Python"),
        _Cand("c2", subject="Aeon", object="Python"),
    ])
    linkage = bodies["linkage"]
    assert linkage["subject_in_graph_total"] == 1
    assert linkage["object_in_graph_total"] == 2
    assert linkage["reading"] == LINKAGE_READING


# ── 3. orphan edges: the rule references a candidate no longer validated ────


def test_orphan_edge_names_the_candidate_current_state():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    bodies = _census(kg, [_Cand("gone1", state="pending")])
    linkage = bodies["linkage"]

    assert linkage["edges_referencing_nonvalidated_candidates"] == 1
    assert linkage["edges_referencing_nonvalidated_candidates_by_state"] == {
        "pending": 1
    }
    assert linkage["edges_referencing_nonvalidated_candidate_ids"] == ["gone1"]


def test_orphan_edge_reason_revalidation_when_marked():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    bodies = _census(kg, [
        _Cand("gone1", state="pending",
              state_reason="RIVALIDATION_2026-09-11 below threshold"),
    ])
    reasons = bodies["linkage"][
        "edges_referencing_nonvalidated_candidates_by_reason"
    ]
    assert reasons == {LINKAGE_ORPHAN_REVALIDATION: 1}


def test_orphan_edge_reason_missing_when_candidate_absent():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    bodies = _census(kg, [])
    linkage = bodies["linkage"]

    assert linkage["edges_referencing_nonvalidated_candidates_by_state"] == {
        "missing_from_store": 1
    }
    assert linkage["edges_referencing_nonvalidated_candidates_by_reason"] == {
        LINKAGE_ORPHAN_MISSING: 1
    }


def test_orphan_edge_reason_other_state_change():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    bodies = _census(kg, [_Cand("gone1", state="rejected")])
    reasons = bodies["linkage"][
        "edges_referencing_nonvalidated_candidates_by_reason"
    ]
    assert reasons == {LINKAGE_ORPHAN_OTHER: 1}


def test_edge_details_name_the_candidate_state_per_edge():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    bodies = _census(kg, [_Cand("gone1", state="pending")])
    row = [e for e in bodies["edges"] if e["candidate_id"] == "gone1"][0]
    assert row["candidate_state"] == "pending"


# ── 4. D9 — duplicates: re-observation, NOT corroboration ───────────────────


def test_repeated_same_source_is_not_corroboration():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        _Cand("c1", subject="Python", object="Python",
              source_hits=3, independent_sources=1),
    ])
    block = bodies["duplicates"]

    assert block["total"] == 1
    assert block["by_class"][DUPLICATE_REPEATED] == 1
    assert block["by_class"][DUPLICATE_CORROBORATED] == 0
    assert block["repeated_same_source"] == 1
    assert block["corroborated_multiple_sources"] == 0
    assert block["max_source_hits"] == 3


def test_corroboration_requires_independent_sources():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        _Cand("c1", subject="Python", object="Python",
              source_hits=4, independent_sources=2),
    ])
    block = bodies["duplicates"]

    assert block["by_class"][DUPLICATE_CORROBORATED] == 1
    assert block["by_class"][DUPLICATE_REPEATED] == 0
    assert block["corroborated_multiple_sources"] == 1


def test_absent_source_hits_defaults_to_one_so_it_is_not_a_duplicate():
    # The producer's own default for the dedup counters is 1: a candidate that
    # never recorded a re-observation is seen ONCE, never zero.
    kg = _KG(nodes=[_Node("Python")])

    class _Bare:
        id = "c1"
        state = "validated"
        evidence: list = []

    bodies = summary(kg, _Store([_Bare()]))
    assert bodies["duplicates"]["total"] == 0
    assert bodies["duplicates"]["max_source_hits"] == 0


def test_int_field_falls_back_to_the_default_on_unreadable_values():
    class _Obj:
        good = 5
        bad = "not-an-int"
        none = None

    assert _int_field(_Obj(), "good", 1) == 5
    assert _int_field(_Obj(), "bad", 1) == 1
    assert _int_field(_Obj(), "none", 1) == 1
    assert _int_field(_Obj(), "missing", 1) == 1
    # A dict-shaped candidate behaves identically (canonical JSON).
    assert _int_field({"source_hits": 0}, "source_hits", 1) == 0


def test_duplicate_class_and_state_are_exhaustive_and_disjoint():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        _Cand("c1", subject="Python", object="Python",
              state="validated", source_hits=2, independent_sources=1),
        _Cand("c2", subject="Python", object="Python",
              state="rejected", source_hits=5, independent_sources=3),
        _Cand("c3", subject="Python", object="Python", state="validated"),
    ])
    block = bodies["duplicates"]

    assert block["total"] == 2
    assert sum(block["by_class"].values()) == block["total"]
    assert block["identity_total_equals_by_class"] is True
    assert block["by_state"] == {"validated": 1, "rejected": 1}
    assert block["rule"] == DUPLICATE_RULE
    assert block["reading"] == DUPLICATE_READING
    assert block["by_class"] == {
        DUPLICATE_REPEATED: 1,
        DUPLICATE_CORROBORATED: 1,
    }


def test_max_source_hits_is_measured_over_duplicates_only():
    kg = _KG(nodes=[_Node("Python")])
    bodies = _census(kg, [
        # Not a duplicate (seen once) but a huge legacy access_count: it must
        # never inflate the duplicates' max.
        _Cand("c1", subject="Python", object="Python", access_count=99),
        _Cand("c2", subject="Python", object="Python", source_hits=7),
    ])
    assert bodies["duplicates"]["max_source_hits"] == 7


# ── 5. aggregate() publishes exactly the census numbers ─────────────────────


def _aggregate(kg, candidates):
    from core.knowledge_query_service import KnowledgeQueryService

    return KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=_Store(candidates),
    ).aggregate()


def test_aggregate_duplicates_equals_the_census_total():
    kg = _KG(nodes=[_Node("Python")])
    candidates = [
        _Cand("c1", subject="Python", object="Python", source_hits=2),
        _Cand("c2", subject="Python", object="Python"),
    ]
    agg = _aggregate(kg, candidates)
    block = agg["evidence"]["duplicates"]

    # The surface is a VIEW of the census: one number, one producer.
    assert agg["duplicates"] == block["total"] == 1
    assert agg["duplicates_repeated_same_source"] == block["repeated_same_source"]
    assert (
        agg["duplicates_corroborated_multiple_sources"]
        == block["corroborated_multiple_sources"]
    )


def test_aggregate_linkage_counters_are_derived_from_the_census():
    kg = _KG(nodes=[_Node("Python")])
    candidates = [
        _Cand("c1", subject="Aeon", object="Python"),  # subject not a node
    ]
    agg = _aggregate(kg, candidates)
    linkage = agg["evidence"]["linkage"]

    assert agg["validated_candidates_consolidated"] == (
        linkage["validated_candidates_consolidated"]
    )
    assert agg["validated_without_consolidated_relation"] == (
        linkage["validated_without_consolidated_relation"]
    )
    assert agg["edges_referencing_nonvalidated_candidates"] == (
        linkage["edges_referencing_nonvalidated_candidates"]
    )


# ── 6. endpoint: the block declares units and populations ───────────────────


def _endpoint_fixture():
    kg = _KG(
        nodes=[_Node("Aeon"), _Node("Python")],
        edges=[_Edge("aeon", "python", candidate_id="gone1")],
    )
    candidates = [
        # Subject not a node -> no relation materialised.
        _Cand("c1", subject="Ghost", object="Python",
              evidence=["Ghost is based on Python."]),
        # Object not a node -> no relation materialised.
        _Cand("c2", subject="Python", object="Django",
              evidence=[GeneratedText(GENERATED_SENTENCE)]),
        # Both endpoints ARE nodes, yet no edge carries the rule; also a
        # duplicate: seen 3 times, all in the SAME source.
        _Cand("c3", subject="Python", object="Aeon",
              state="validated", source_hits=3, independent_sources=1),
        # Orphan edge target.
        _Cand("gone1", state="pending"),
    ]
    return kg, candidates


def test_endpoint_publishes_the_validation_relation_block():
    kg, candidates = _endpoint_fixture()
    body = _payload(kg, candidates)
    block = body["evidenza"]["validazione_relazioni"]

    assert block["dichiarazioni_validate"] == 3
    assert block["dichiarazioni_con_relazione"] == 0
    assert block["dichiarazioni_senza_relazione"] == 3
    assert block["senza_relazione_soggetto_non_nel_grafo"] == 1
    assert block["senza_relazione_oggetto_non_nel_grafo"] == 1
    assert block["senza_relazione_estremi_presenti_arco_non_materializzato"] == 1
    assert block["senza_relazione_evidenza_estratta"] == 1
    assert block["senza_relazione_evidenza_generata"] == 1
    assert block["archi_con_candidato_non_validato"] == 1
    assert block["archi_con_candidato_non_validato_per_stato"] == {"pending": 1}
    assert block["regola"] == LINKAGE_READING


def test_endpoint_publishes_the_duplicates_block():
    kg, candidates = _endpoint_fixture()
    body = _payload(kg, candidates)
    block = body["evidenza"]["duplicati"]

    assert block["totale"] == 1
    assert block["riaservazione_stessa_fonte"] == 1
    assert block["corroborati_fonti_indipendenti"] == 0
    assert block["max_source_hits"] == 3
    assert block["per_stato"] == {"validated": 1}
    assert block["regola"] == DUPLICATE_RULE
    assert block["lettura"] == DUPLICATE_READING


def test_endpoint_flat_keys_match_the_nested_blocks():
    kg, candidates = _endpoint_fixture()
    body = _payload(kg, candidates)
    linkage = body["evidenza"]["validazione_relazioni"]
    duplicates = body["evidenza"]["duplicati"]

    assert body["candidati_validati_senza_relazione"] == (
        linkage["dichiarazioni_senza_relazione"]
    )
    assert body["candidati_validati_senza_relazione_soggetto_non_nel_grafo"] == (
        linkage["senza_relazione_soggetto_non_nel_grafo"]
    )
    assert body["candidati_validati_senza_relazione_oggetto_non_nel_grafo"] == (
        linkage["senza_relazione_oggetto_non_nel_grafo"]
    )
    assert body["candidati_validati_senza_relazione_estremi_presenti"] == (
        linkage["senza_relazione_estremi_presenti_arco_non_materializzato"]
    )
    assert body["duplicati_riaservazione_stessa_fonte"] == (
        duplicates["riaservazione_stessa_fonte"]
    )
    assert body["duplicati_corroborati_fonti_indipendenti"] == (
        duplicates["corroborati_fonti_indipendenti"]
    )


def test_endpoint_metriche_declare_units_and_populations():
    kg, candidates = _endpoint_fixture()
    metriche = _payload(kg, candidates)["metriche"]

    subj = metriche[
        "candidati_validati_senza_relazione_soggetto_non_nel_grafo"
    ]
    assert subj["unita"] == "candidati"
    assert "SOGGETTO" in subj["popolazione"]

    rep = metriche["duplicati_riaservazione_stessa_fonte"]
    assert rep["unita"] == "candidati"
    assert "NON" in rep["popolazione"]

    cor = metriche["duplicati_corroborati_fonti_indipendenti"]
    assert cor["unita"] == "candidati"
    assert "indipendenti" in cor["popolazione"]

    mx = metriche["duplicati_max_source_hits"]
    assert mx["unita"] == "osservazioni"


# ── 7. renderer: the reason and the class are stated, never guessed ─────────


def _axes(evidence_extra=None, **overrides):
    axes = {
        "signal": 245, "candidate": 251, "pending": 6, "rejected": 31,
        "conflicting": 11, "validated": 203, "acquired": 9, "consolidated": 3,
        "duplicates": 51, "consolidated_relations": 189,
        "validated_candidates_consolidated": 187,
        "validated_without_consolidated_relation": 16,
        "edges_referencing_nonvalidated_candidates": 2,
        "consolidation_level": 0.25,
        "labels": {
            "signal": ["nodo senza evidenza"],
            "acquired": ["language"],
            "consolidated": ["Python"],
        },
        "evidence": {"kg": {"nodes": 257, "edges": 195}},
    }
    axes.update(overrides)
    if evidence_extra:
        axes["evidence"].update(evidence_extra)
    return axes


def test_renderer_prints_the_reason_breakdown():
    axes = _axes(evidence_extra={
        "linkage": {
            "validated_without_consolidated_relation_by_reason": {
                LINKAGE_REASON_SUBJECT_ABSENT: 16,
                LINKAGE_REASON_OBJECT_ABSENT: 0,
                LINKAGE_REASON_ENDPOINTS_PRESENT: 0,
            },
        },
    }, validated_without_consolidated_relation=16)
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes
    )

    # The rendered line names EACH reason with its own modelled count, so the
    # reader never has to guess which endpoint is absent.
    assert "senza relazione materializzata perché" in text
    assert "soggetto non nel grafo 16" in text
    assert "oggetto non nel grafo 0" in text
    assert "estremi presenti e arco non creato 0" in text


def test_renderer_prints_the_duplicate_class_line():
    axes = _axes(evidence_extra={
        "duplicates": {
            "total": 51,
            "repeated_same_source": 51,
            "corroborated_multiple_sources": 0,
            "max_source_hits": 18,
        },
    }, duplicates=51)
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes
    )

    assert "RI-OSSERVAZIONE" in text
    assert "stessa fonte: 51" in text
    assert "fonti indipendenti: 0" in text
    assert "source_hits massimo: 18" in text


def test_renderer_omits_the_new_lines_when_no_evidence_is_published():
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=_axes()
    )
    assert "RI-OSSERVAZIONE" not in text
    assert "senza relazione materializzata perché" not in text


# ── 8. canonical PIN — measured 2026-10-19 on b32c9a2d… ─────────────────────


def _canonical_digest():
    digest = hashlib.sha256()
    with CANONICAL.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical():
    if not CANONICAL.exists():
        pytest.skip("no canonical in this checkout")
    digest = _canonical_digest()
    if digest != PINNED_CANONICAL_SHA256:
        pytest.skip(
            "canonical is not the recorded blob "
            f"({digest[:16]}… != {PINNED_CANONICAL_SHA256[:16]}…): re-measure "
            "the pin before trusting it (never accept a drifted blob silently)"
        )
    data = json.loads(CANONICAL.read_text(encoding="utf-8"))
    return data["knowledge_graph"], _Store(
        data["candidate_knowledge"]["candidates"]
    )


@pytest.mark.live_canonical
def test_canonical_pin_p5_linkage():
    kg, store = _canonical()
    linkage = summary(kg, store)["linkage"]

    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert linkage["edge_rule_ids_distinct"] == 460
    assert linkage["validated_candidates_consolidated"] == 324
    assert linkage["validated_without_consolidated_relation"] == 23
    assert linkage["validated_without_consolidated_relation_by_evidence_class"] == {
        "extracted": 9,
        "generated": 14,
    }
    assert linkage["validated_without_consolidated_relation_by_reason"] == {
        LINKAGE_REASON_SUBJECT_ABSENT: 16,
        LINKAGE_REASON_OBJECT_ABSENT: 5,
        LINKAGE_REASON_ENDPOINTS_PRESENT: 2,
    }
    assert linkage["subject_in_graph_total"] == 416
    assert linkage["object_in_graph_total"] == 1808

    # The orphan edges reference candidates no longer in the store.
    assert linkage["edges_referencing_nonvalidated_candidates"] == 136
    assert linkage["edges_referencing_nonvalidated_candidates_by_state"] == {
        "missing_from_store": 136,
    }
    assert linkage["edges_referencing_nonvalidated_candidates_by_reason"] == {
        LINKAGE_ORPHAN_MISSING: 136,
    }
    assert linkage["edges_referencing_nonvalidated_candidate_ids"] == [
        "02bb4d171543",
        "096433a01a9b",
        "0c18df730560",
        "0dff749e783e",
        "0fa355877a64",
        "12a86235f2c3",
        "1382e8a6d6e8",
        "1888727f354a",
        "18d5a02e1324",
        "19914f77850b",
        "1af42acb4927",
        "1b091e7106b5",
        "1cd00215e760",
        "1f91f24f28c6",
        "23da02973475",
        "27df9d3cd9a1",
        "2dc96134bbb5",
        "2e2e97b3eccc",
        "3131c6ec7ced",
        "3144a45db1bd",
        "31e211be86d9",
        "332b585bc6f5",
        "35d713b24e73",
        "37ff17caf656",
        "3837292ec7c6",
        "38d6ba5d5450",
        "38e642c844b4",
        "3909573b294a",
        "3ba31b52e6b7",
        "3bbe66c13f07",
        "3bc73c306423",
        "3cddf9081039",
        "3dd218743533",
        "3e60e0173f01",
        "3ed17b09af25",
        "4084c22384a2",
        "414e8afdcda5",
        "4189c4c05566",
        "47b3edc16d98",
        "4cfbbedb5908",
        "4e1db8e08c97",
        "4ef499711685",
        "4f013e2974a4",
        "508d8c6bf2d1",
        "50f46a17f8e7",
        "53e0e26a0cfc",
        "57dbfbbfea95",
        "592ab857a13a",
        "59ac54e64d9a",
        "59d1038b2291",
        "5a21934c7b87",
        "5d7a905213c2",
        "618378df5d03",
        "61eb2b0db80b",
        "63bd2e4f4eff",
        "64721b1a554d",
        "66a25e813400",
        "66d25d79845c",
        "68107702f4ca",
        "68e7656dc8e0",
        "6ef93a01a4ad",
        "6fbe9d4c6457",
        "70061c3ba7e0",
        "70dbb91dc144",
        "70e82582612f",
        "721c0001c08a",
        "76894ba64b45",
        "76aaf07b54e0",
        "775dcb9eaecb",
        "792a1604464c",
        "7af79a105a2f",
        "7caa8ca80e8f",
        "7eafed1e3aef",
        "807e894b138c",
        "80bf6dfafb9d",
        "813bf6b52662",
        "8147419fbeca",
        "845345676314",
        "84fee5ee7a9d",
        "851854cf972c",
        "87d0a34b3de7",
        "8a317a14e667",
        "8aac55e1dfc5",
        "9268624c1912",
        "93fd56a01ef1",
        "954e6add5992",
        "96d296579c42",
        "97a567fb5e5b",
        "983373d223f1",
        "9f4cb2c55e80",
        "9f65afb9f3ac",
        "9f7c8b34e6b6",
        "a2f433711418",
        "a3c562e227db",
        "a57b861d2b33",
        "a699d7157962",
        "a6ea9d364431",
        "a753dffe4421",
        "a7b339533f16",
        "a82ae03f6290",
        "ac8eac7a3805",
        "b22d7babd8bc",
        "b47532b7d806",
        "b69f04d5b50b",
        "b712042f71af",
        "b7222c7c35ad",
        "b8cf2c172954",
        "b8d08f34bea1",
        "bc8a36991bce",
        "bd73aa2cb43e",
        "bd8b2579dbe9",
        "bfa64cf072a5",
        "c0690c7862d5",
        "c0b3618a32e2",
        "c1d061180993",
        "c2a85e4ec296",
        "c2d5622afe58",
        "c443975f8f2c",
        "c6d0c832179f",
        "c8c20d24a093",
        "cb479e494340",
        "ccd89f4c4c06",
        "d0b9ddb7c976",
        "d5ef78e9b596",
        "d660733164c5",
        "d7a50c499cdc",
        "d7e39afe5ee8",
        "e102ad66e4f0",
        "e294243c0949",
        "e3c6dfbd627e",
        "e3df97d8e27b",
        "e45497cf045e",
        "e567e6ddb0d8",
        "e662f059ba7e",
        "ee169acf0f85",
        "fd978ffe2ffc",
    ]


@pytest.mark.live_canonical
def test_canonical_pin_d9_duplicates():
    kg, store = _canonical()
    block = summary(kg, store)["duplicates"]

    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert block["total"] == 726
    assert block["by_class"] == {
        DUPLICATE_REPEATED: 722,
        DUPLICATE_CORROBORATED: 4,
    }
    assert block["by_state"] == {'pending': 1, 'rejected': 627, 'validated': 98}
    assert block["max_source_hits"] == 125
    assert block["identity_total_equals_by_class"] is True
    # 722 re-observations, 4 corroborations: never summed into one number.
    assert block["repeated_same_source"] + block["corroborated_multiple_sources"] == 726


# ── 9. determinism ──────────────────────────────────────────────────────────


def test_serialization_is_deterministic():
    kg, candidates = _endpoint_fixture()
    first = json.dumps(_payload(kg, candidates)["evidenza"], sort_keys=True)
    second = json.dumps(_payload(kg, candidates)["evidenza"], sort_keys=True)
    assert first == second


# ── helper ──────────────────────────────────────────────────────────────────


def _validated_detail(bodies, candidate_id):
    for detail in bodies["candidates_detail"]:
        if detail["id"] == candidate_id:
            return detail
    raise AssertionError(f"candidate {candidate_id} not found in census")
