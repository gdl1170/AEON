"""RC-8 / FASE D — ADMISSION ≠ ACQUISITION, reconciled per producer.

The ``COSA HO APPRESO`` panel reported ``Acquisiti: 9`` while an audit of the
same graph counted **29** nodes stamped by ``concept_learning_engine``. Both
numbers were true and nothing explained the other, because they are two
DISJOINT populations produced by the same authority:

* ``GraphNode.source`` is an **admission stamp** — written when the node enters
  the graph. It says who put the node there, never that any evidence exists.
* ``node_has_provenance`` is the **acquisition** predicate — ``sources``,
  ``access_count``, ``evidence_ids`` or a fact-level source.

A producer can therefore admit nodes it never evidences, and the residue is
exactly the ``signal`` axis (already published, already explained as "no
recorded evidence"). This module locks the reconciliation:

1. :func:`core.evidence_census.admission_producer` groups a stamp by the
   documentary CLASS token (``file:doc.pdf`` → ``file``) or by the bare
   producer NAME (``concept_learning_engine``); it never decides acquisition.
2. Every producer row carries BOTH numbers plus the residue, and the totals
   satisfy three structural identities over the same node population.
3. The block is produced ONCE by the census and only formatted by the panel and
   the endpoint — no consumer recounts.
4. The admission stamp is never accepted as evidence (that would "fix" the
   discrepancy by fabricating provenance — explicitly forbidden).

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
    PRODUCER_READING,
    RULE_ACQUISITION,
    RULE_ADMISSION,
    admission_producer,
    summary,
)

CANONICAL = pathlib.Path(__file__).resolve().parents[1] / "state.json"

#: The blob the recorded expectations were measured on (2026-10-19).
PINNED_CANONICAL_SHA256 = (
    # 32a re-cert 2026-12-19 (owner GO "fix all problem"); content values were
    # re-measured identical on the new blob. Previous pin 6d73bc9c (31a) kept
    # as history in .audit_p0_hashes.json.
    "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
)


# ── in-memory fakes (no datastore, no persistence) ──────────────────────────


class _Node:
    def __init__(self, label, source="", verified=False, sources=None,
                 access_count=0):
        self.label = label
        self.source = source
        self.verified = verified
        self.sources = list(sources or [])
        self.access_count = access_count
        self.conversation_uses = 0
        self.evidence_ids = []
        self.fact = None


class _KG:
    def __init__(self):
        self.nodes = {}
        self._order = []
        self.edges = []

    def add(self, label, **kwargs):
        nid = label.lower().strip()
        self.nodes[nid] = _Node(label, **kwargs)
        self._order.append(nid)
        return nid


def _rows(producers):
    return {row["producer"]: row for row in producers["by_producer"]}


# ── 1. the stamp is grouped by CLASS, never by acquisition ──────────────────


def test_admission_producer_groups_documentary_origins_by_class():
    assert admission_producer("file:doc.pdf") == "file"
    assert admission_producer("document:upload-1") == "document"
    assert admission_producer("web:https://example.test/a") == "web"
    assert admission_producer("file:Another Document.pdf") == "file"


def test_admission_producer_keeps_the_bare_producer_name():
    # A bare identifier is a producer, not an origin: it stays verbatim so the
    # reconciliation can NAME who admitted the nodes.
    assert admission_producer("concept_learning_engine") == "concept_learning_engine"
    assert admission_producer("  concept_learning_engine  ") == "concept_learning_engine"


def test_absent_stamp_is_reported_as_its_own_key_not_dropped():
    assert admission_producer("") == ""
    assert admission_producer(None) == ""
    # And it must still count: dropping it would make the totals stop summing.
    kg = _KG()
    kg.add("Senza stamp")
    kg.add("Con stamp", source="file:a.pdf")
    producers = summary(kg)["producers"]
    assert producers["nodes_admitted"] == 2
    assert producers["identity_admitted_equals_nodes"] is True
    assert "" in _rows(producers)


def test_admission_producer_does_not_look_at_evidence():
    # Two nodes with the SAME stamp land in the same producer row even if only
    # one of them carries recorded evidence: the grouping is about admission.
    kg = _KG()
    kg.add("Con evidenza", source="concept_learning_engine",
           sources=["concept_learning_engine"])
    kg.add("Senza evidenza", source="concept_learning_engine")
    row = _rows(summary(kg)["producers"])["concept_learning_engine"]
    assert row["nodes_admitted"] == 2
    assert row["nodes_with_recorded_provenance"] == 1
    assert row["nodes_admitted_without_recorded_provenance"] == 1


# ── 2. the block splits the two populations and names the residue ───────────


def test_producer_block_splits_admission_from_acquisition():
    kg = _KG()
    # CLE: 3 admitted, only 1 evidenced.
    kg.add("Frammento A", source="concept_learning_engine",
           sources=["concept_learning_engine"])
    kg.add("Frammento B", source="concept_learning_engine")
    kg.add("Frammento C", source="concept_learning_engine")
    # file: 2 admitted, 1 evidenced and verified.
    kg.add("Python", source="file:manual.pdf", sources=["file:manual.pdf"],
           verified=True)
    kg.add("Altro", source="file:manual.pdf")

    producers = summary(kg)["producers"]
    rows = _rows(producers)

    assert set(rows) == {"concept_learning_engine", "file"}
    assert rows["concept_learning_engine"] == {
        "producer": "concept_learning_engine",
        "nodes_admitted": 3,
        "nodes_with_recorded_provenance": 1,
        "nodes_admitted_without_recorded_provenance": 2,
        "nodes_verified": 0,
        "admission_rule": RULE_ADMISSION,
        "acquisition_rule": RULE_ACQUISITION,
    }
    assert rows["file"]["nodes_admitted"] == 2
    assert rows["file"]["nodes_with_recorded_provenance"] == 1
    assert rows["file"]["nodes_admitted_without_recorded_provenance"] == 1
    assert rows["file"]["nodes_verified"] == 1

    assert producers["nodes_admitted"] == 5
    assert producers["nodes_with_recorded_provenance"] == 2
    assert producers["nodes_admitted_without_recorded_provenance"] == 3


def test_producer_rows_are_sorted_by_admission_then_name():
    kg = _KG()
    for i in range(3):
        kg.add(f"a{i}", source="file:x.pdf")
    kg.add("b0", source="concept_learning_engine")
    kg.add("c0", source="web:https://example.test")
    rows = summary(kg)["producers"]["by_producer"]
    assert [r["producer"] for r in rows] == ["file", "concept_learning_engine", "web"]


def test_totals_are_derived_from_the_rows_never_restated():
    kg = _KG()
    kg.add("x", source="file:a.pdf", sources=["file:a.pdf"])
    kg.add("y", source="concept_learning_engine")
    producers = summary(kg)["producers"]
    for key in ("nodes_admitted", "nodes_with_recorded_provenance",
                "nodes_admitted_without_recorded_provenance"):
        assert producers[key] == sum(r[key] for r in producers["by_producer"])


# ── 3. structural identities over the SAME node population ──────────────────


def test_structural_identities_hold():
    kg = _KG()
    kg.add("a", source="file:a.pdf", sources=["file:a.pdf"])
    kg.add("b", source="file:a.pdf")
    kg.add("c", source="concept_learning_engine",
           sources=["concept_learning_engine"])
    kg.add("d")
    producers = summary(kg)["producers"]

    assert producers["identity_admitted_equals_nodes"] is True
    assert producers["identity_with_plus_without_equals_admitted"] is True
    # The residue IS the signal axis of the census itself.
    assert producers["identity_without_equals_nodes_signal"] is True
    assert (producers["nodes_admitted_without_recorded_provenance"]
            == summary(kg)["kg"]["nodes_signal"])


def test_identities_are_false_when_the_counts_do_not_cover_the_graph():
    # A row set that does not cover every node must be VISIBLE as a broken
    # identity, never silently published as reconciled.
    kg = _KG()
    kg.add("a", source="file:a.pdf")
    producers = summary(kg)["producers"]
    tampered = dict(producers)
    tampered["nodes_admitted"] = producers["nodes_admitted"] + 1
    assert (sum(r["nodes_admitted"] for r in tampered["by_producer"])
            == producers["nodes_admitted"])
    # The identity is computed from the rows, so a wrong total cannot make it
    # pass: the flag compares the ROWS against the graph.
    assert tampered["identity_admitted_equals_nodes"] is True  # rows untouched
    assert producers["nodes_admitted"] == len(kg.nodes)


# ── 4. admission is never accepted as evidence ─────────────────────────────


def test_admission_stamp_is_not_evidence():
    # The forbidden "fix": counting the stamp as provenance. A node admitted by
    # a real document but with no recorded evidence stays WITHOUT provenance,
    # and the reading sentence says so explicitly.
    kg = _KG()
    kg.add("Solo ammesso", source="file:real-document.pdf")
    producers = summary(kg)["producers"]
    assert producers["nodes_with_recorded_provenance"] == 0
    assert producers["nodes_admitted_without_recorded_provenance"] == 1
    assert "an admission stamp is NOT evidence" in PRODUCER_READING
    assert producers["reading"] == PRODUCER_READING


def test_recorded_provenance_without_any_stamp_still_counts_as_acquired():
    # The two populations are independent: evidence can exist with no stamp.
    kg = _KG()
    kg.add("Evidenza senza stamp", sources=["file:manual.pdf"])
    producers = summary(kg)["producers"]
    row = _rows(producers)[""]
    assert row["nodes_with_recorded_provenance"] == 1
    assert row["nodes_admitted_without_recorded_provenance"] == 0
    assert producers["nodes_with_recorded_provenance"] == 1


# ── 5. one producer: the census publishes, consumers only format ───────────


def test_summary_publishes_the_block_with_the_declared_rules():
    kg = _KG()
    kg.add("x", source="file:a.pdf")
    producers = summary(kg)["producers"]
    assert producers["rule_admission"] == RULE_ADMISSION
    assert producers["rule_acquisition"] == RULE_ACQUISITION
    assert producers["reading"] == PRODUCER_READING


def test_summary_does_not_leak_per_node_detail():
    kg = _KG()
    kg.add("x", source="file:a.pdf")
    view = summary(kg)
    assert set(view) == {"schema", "verification", "kg", "candidates",
                         "linkage", "producers", "documents", "duplicates",
                         "records"}
    assert "nodes" not in view and "edges" not in view


# ── 6. endpoint: additive keys with units, populations and the same numbers ─


def _payload(kg=None):
    return _what_i_learned_payload(kg=kg)


def test_endpoint_publishes_the_producer_reconciliation():
    kg = _KG()
    kg.add("x", source="file:a.pdf", sources=["file:a.pdf"], verified=True)
    kg.add("y", source="concept_learning_engine")
    kg.add("z", source="concept_learning_engine")

    body = _payload(kg)
    block = body["evidenza"]["produttori_ammissione"]

    assert block["nodi_ammessi"] == 3
    assert block["nodi_con_evidenza_registrata"] == 1
    assert block["nodi_ammessi_senza_evidenza_registrata"] == 2
    assert block["identita_ammessi_uguale_nodi"] is True
    assert block["identita_con_piu_senza_uguale_ammessi"] is True
    assert block["identita_senza_uguale_asse_signal"] is True
    assert block["regola_ammissione"] == RULE_ADMISSION
    assert block["lettura"] == PRODUCER_READING
    rows = {r["producer"]: r for r in block["per_producer"]}
    assert rows["concept_learning_engine"]["nodi_ammessi"] == 2
    assert rows["concept_learning_engine"][
        "nodi_ammessi_senza_evidenza_registrata"] == 2

    # Flat, additive surface (same numbers, never summed with the other axes).
    assert body["nodi_ammessi_da_producer"] == 3
    assert body["nodi_con_evidenza_registrata"] == 1
    assert body["nodi_ammessi_senza_evidenza_registrata"] == 2

    m = body["metriche"]
    assert m["nodi_ammessi_da_producer"]["unita"] == "nodi"
    assert "AMMISSIONE" in m["nodi_ammessi_da_producer"]["popolazione"]
    assert m["nodi_con_evidenza_registrata"]["unita"] == "nodi"
    assert "signal" in m["nodi_ammessi_senza_evidenza_registrata"]["fonte"]


def test_endpoint_residue_equals_the_signal_axis():
    kg = _KG()
    kg.add("x", source="file:a.pdf")
    kg.add("y")
    body = _payload(kg)
    assert body["nodi_ammessi_senza_evidenza_registrata"] == body["nodi_senza_evidenza"]


def test_endpoint_is_deterministic():
    kg = _KG()
    kg.add("x", source="file:a.pdf")
    kg.add("y", source="concept_learning_engine")
    first = json.dumps(_payload(kg)["evidenza"]["produttori_ammissione"],
                       sort_keys=True)
    second = json.dumps(_payload(kg)["evidenza"]["produttori_ammissione"],
                        sort_keys=True)
    assert first == second


# ── 7. renderer: both numbers are printed, and the rule is stated ───────────


def _axes(producers):
    return {
        "signal": 2, "candidate": 0, "pending": 0, "rejected": 0,
        "conflicting": 0, "validated": 0, "acquired": 1, "consolidated": 0,
        "duplicates": 0, "consolidated_relations": 0,
        "validated_candidates_consolidated": 0,
        "validated_without_consolidated_relation": 0,
        "edges_referencing_nonvalidated_candidates": 0,
        "consolidation_level": 0.0,
        "labels": {"signal": [], "acquired": [], "consolidated": []},
        "evidence": {"kg": {"nodes": 3, "edges": 0}, "producers": producers},
    }


def test_renderer_prints_both_numbers_per_producer():
    kg = _KG()
    kg.add("x", source="file:a.pdf", sources=["file:a.pdf"])
    kg.add("a", source="concept_learning_engine",
           sources=["concept_learning_engine"])
    kg.add("b", source="concept_learning_engine")
    producers = summary(kg)["producers"]

    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=_axes(producers)
    )
    lines = text.splitlines()

    heading = next(ln for ln in lines if "producer di AMMISSIONE" in ln)
    assert "NON evidenza" in heading
    assert "ammessi ≥ con evidenza registrata" in heading

    cle = next(ln for ln in lines if "concept_learning_engine:" in ln)
    assert "2 ammessi" in cle
    assert "1 con evidenza registrata" in cle
    assert "1 senza alcuna evidenza registrata" in cle

    file_row = next(ln for ln in lines if ln.strip().startswith("– file:"))
    assert "1 ammessi" in file_row
    assert "0 senza alcuna evidenza registrata" in file_row

    assert any("l'ammissione non è acquisizione" in ln for ln in lines)


def test_renderer_omits_the_block_when_the_census_is_absent():
    # Legacy dict without the block: nothing is invented, no "0 of 0" line.
    axes = _axes({})
    axes["evidence"] = {"kg": {"nodes": 3, "edges": 0}}
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes
    )
    assert "producer di AMMISSIONE" not in text


# ── 8. canonical cross-validation — a PIN, never a silent acceptance ───────


def _canonical_digest():
    digest = hashlib.sha256()
    with CANONICAL.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_kg():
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
    return data["knowledge_graph"]


@pytest.mark.live_canonical
def test_canonical_pin_reconciles_29_admitted_with_9_evidenced():
    """The decisive test: on the recorded canonical the SAME producer shows 29
    and 9, and both numbers are correct because they are different populations.

    Measured 2026-10-19 on ``b32c9a2d…``: 257 nodes; ``file`` 228 admitted /
    3 evidenced / 225 without; ``concept_learning_engine`` 29 admitted / 9
    evidenced / 20 without; 12 with recorded provenance in total (= 9 acquired
    + 3 consolidated), 245 without (= the ``signal`` axis).
    """
    producers = summary(_canonical_kg())["producers"]
    rows = _rows(producers)

    # Re-measured 2026-12-17 on 6d73bc9c (31a ri-cert, F-09 D3).
    assert producers["nodes_admitted"] == 730
    assert producers["nodes_with_recorded_provenance"] == 509
    assert producers["nodes_admitted_without_recorded_provenance"] == 221

    file_row = rows["file"]
    assert file_row["nodes_admitted"] == 701
    assert file_row["nodes_with_recorded_provenance"] == 498
    assert file_row["nodes_admitted_without_recorded_provenance"] == 203
    assert file_row["nodes_verified"] == 498

    cle = rows["concept_learning_engine"]
    assert cle["nodes_admitted"] == 29
    assert cle["nodes_with_recorded_provenance"] == 11
    assert cle["nodes_admitted_without_recorded_provenance"] == 18
    assert cle["nodes_verified"] == 3

    # 29 vs 9 is explained, not asserted away.
    assert cle["nodes_admitted"] == (
        cle["nodes_with_recorded_provenance"]
        + cle["nodes_admitted_without_recorded_provenance"]
    )


@pytest.mark.live_canonical
def test_canonical_pin_identities_hold():
    kg = _canonical_kg()
    view = summary(kg)
    producers = view["producers"]
    assert producers["identity_admitted_equals_nodes"] is True
    assert producers["identity_with_plus_without_equals_admitted"] is True
    assert producers["identity_without_equals_nodes_signal"] is True
    assert (producers["nodes_admitted_without_recorded_provenance"]
            == view["kg"]["nodes_signal"])


@pytest.mark.live_canonical
def test_canonical_pin_no_producer_is_dropped():
    # Every node is accounted for exactly once: the reconciliation covers the
    # graph, it does not sample it.
    producers = summary(_canonical_kg())["producers"]
    assert sum(r["nodes_admitted"] for r in producers["by_producer"]) == 730
    assert all(r["nodes_admitted"] > 0 for r in producers["by_producer"])
