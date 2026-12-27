"""RC-7 / P1 — evidence contract on the UPLOAD path (real runtime).

RC-7 closed the evidence contract inside the canonical producer
(``submit_extracted_knowledge``): a generated description is never admissible
evidence and an unlinked concept is rejected with ``no_extracted_evidence``.

This module answers two questions about the *other* entry point — a real HTTP
upload — and pre-registers the answers as gates:

  B1  the upload reaches the canonical producer: ``submit_extracted_knowledge``
      is actually invoked (not merely "some writer ran");
  B2  no edge produced by the contract path carries anything other than an
      EXTRACTED sentence: every ``validated:<id>`` edge's evidence is a
      non-empty ``str`` that occurs verbatim in the uploaded text;
  B3  no candidate or edge carries generated prose: no ``GeneratedText``
      instance survives persistence and no evidence matches either
      ``DescriptionGenerator`` template;
  B4  the separate ``concept_learning_engine`` writer is DECLARED, not
      silently trusted: on this path it writes edges with **no** evidence at
      all (never generated prose). This is the open gap documented before
      commit — CLE promotes nodes/edges through the whitelisted KAE/GI writers
      without passing ``submit_extracted_knowledge``.

  D   ``abstract_reasoning_layer.submit_relations`` produces SYNTHETIC evidence
      (``relazione astratta: …`` / ``analogia: …``). This gate proves it cannot
      reach a validated KG by itself: submitting relations leaves the KG
      untouched and the candidates ``pending``. No production sweep validates
      a pending candidate, so a synthetic ARL relation can only ever be
      validated by an explicit operator/API action.

Isolation: per-module epoch from ``conftest`` (SAVE_PATH and ``_ASSET_DIR``
already redirected), seeded with a COPY of the live canonical; ``main`` is
imported after the seeding. Nothing here writes the live canonical or the live
auth store.

Run (from backend/):
    .venv/bin/python -m pytest tests/test_rc7_upload_path_contract.py -v -p no:randomly
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

UPLOAD_NAME = "veltrix_rc7_contract.txt"
UPLOAD_TEXT = (
    "Veltrix è un framework di orchestrazione distribuita.\n"
    "Veltrix supporta l'isolamento dei processi.\n"
    "Il compilatore di Veltrix è scritto in Rust.\n"
)

# Both DescriptionGenerator templates (presentation prose, never evidence).
GENERATED_TEMPLATES = [
    re.compile(r"«.+» è un elemento relativo alla categoria .+, rilevato dalla pagina sorgente\."),
    re.compile(r"«.+» è un concetto emergente rilevato nel contenuto analizzato\."),
]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _items(collection):
    """The graph exposes ``nodes`` as a dict and ``edges`` as a list."""
    return list(collection.values()) if isinstance(collection, dict) else list(collection)


def _edge_field(edge, name, default=None):
    """GraphEdge objects carry the real fields; ``to_dict`` truncates them."""
    return getattr(edge, name, default)


def _evidence_items(edge):
    ev = _edge_field(edge, "evidence") or []
    if isinstance(ev, str):
        ev = [ev]
    return [str(x) for x in ev]


def _matches_generated(items):
    return [e for e in items if any(t.search(e) for t in GENERATED_TEMPLATES)]


def _rules(edge):
    return [str(r) for r in (_edge_field(edge, "rules") or [])]


@pytest.fixture(scope="module")
def upload_run():
    import core.persistence as persistence

    run_state = persistence.SAVE_PATH
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, run_state)

    canonical_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient  # noqa: E402

    import core.knowledge_extraction as ke  # noqa: E402
    import main as m  # noqa: E402  (after epoch seeding)
    from api.routes._shared import _sm  # noqa: E402
    from core.state_manager import get_state  # noqa: E402

    calls: list = []
    original = ke.submit_extracted_knowledge

    def traced(*args, **kwargs):
        summary = original(*args, **kwargs)
        calls.append(summary)
        return summary

    out = {"calls": calls}
    ke.submit_extracted_knowledge = traced
    try:
        with TestClient(m.app) as client:
            kg = _sm.knowledge_graph
            assert len(kg.nodes) >= 100, "restore did not load the canonical KG"

            nodes_before = {n.id for n in _items(kg.nodes)}
            edges_before = {e.id for e in _items(kg.edges)}
            cands_before = {c.id for c in get_state().candidate_store.all()}

            resp = client.post(
                "/api/v1/files/upload?save_to_disk=false",
                files={"file": (UPLOAD_NAME, UPLOAD_TEXT.encode("utf-8"),
                                "text/plain")},
            )
            assert resp.status_code == 200, resp.text[:400]

            out["response"] = resp.json()
            out["new_nodes"] = [n for n in _items(kg.nodes)
                                if n.id not in nodes_before]
            out["new_edges"] = [e for e in _items(kg.edges)
                                if e.id not in edges_before]
            out["new_candidates"] = [c for c in get_state().candidate_store.all()
                                     if c.id not in cands_before]
    finally:
        ke.submit_extracted_knowledge = original

        out["canonical_before"] = canonical_before
        out["canonical_after"] = _sha256(CANONICAL_LIVE)
        out["users_before"] = users_before
        out["users_after"] = _sha256(USER_LIVE)

    yield out


# ── B1 ───────────────────────────────────────────────────────────────────
def test_b1_upload_reaches_the_canonical_producer(upload_run):
    assert upload_run["calls"], (
        "the upload did not reach submit_extracted_knowledge: the declared "
        "evidence contract does not cover this entry point"
    )
    assert any(int(c.get("candidates_submitted", 0)) > 0
               or int(c.get("candidates_without_extracted_evidence", 0)) > 0
               for c in upload_run["calls"]), (
        "the producer ran but submitted nothing — the upload path is not "
        "exercising the extraction contract"
    )


# ── B2 ───────────────────────────────────────────────────────────────────
def test_b2_contract_edges_only_carry_text_present_in_the_upload(upload_run):
    contract_edges = [e for e in upload_run["new_edges"]
                      if any(r.startswith("validated:") for r in _rules(e))]
    assert contract_edges, "the upload consolidated no edge — gate is vacuous"

    for edge in contract_edges:
        ev = _evidence_items(edge)
        assert ev, (
            f"validated edge {_edge_field(edge, 'id')} has no evidence: a "
            "consolidated relation must be backed by the sentence that "
            "asserted it"
        )
        for item in ev:
            assert item in UPLOAD_TEXT, (
                f"validated edge {_edge_field(edge, 'id')} carries evidence "
                f"that is NOT in the uploaded text: {item!r}"
            )


# ── B3 ───────────────────────────────────────────────────────────────────
def test_b3_no_generated_prose_survives_persistence(upload_run):
    import core.knowledge_extraction as ke

    for edge in upload_run["new_edges"]:
        bad = _matches_generated(_evidence_items(edge))
        assert not bad, (
            f"edge {_edge_field(edge, 'id')} persisted generated prose: {bad}")

    for cand in upload_run["new_candidates"]:
        ev = cand.evidence or []
        if isinstance(ev, str):
            ev = [ev]
        assert not any(isinstance(x, ke.GeneratedText) for x in ev), (
            f"candidate {cand.id} persisted a GeneratedText as evidence")
        bad = _matches_generated([str(x) for x in ev])
        assert not bad, f"candidate {cand.id} persisted generated prose: {bad}"


# ── B4 ───────────────────────────────────────────────────────────────────
def test_b4_separate_clean_writer_is_declared_not_trusted(upload_run):
    """The CLE writer is OUTSIDE the RC-7 contract — and it must not fabricate.

    CLE promotes nodes/edges through the whitelisted KAE/GI writers without
    passing ``submit_extracted_knowledge``, so RC-7 cannot constrain it. This
    gate makes that separation explicit and asserts the one thing that must
    hold regardless: CLE never derives its own evidence from generated prose.

    Measured on this upload: CLE reported ``kg_nodes: 2 / kg_edges: 1`` to its
    own counters, but those endpoints already existed and ``safe_add_edge``
    deduplicated them — the net contract edges are 3, all ``file:``. Hence the
    dynamic loop below is legitimately empty for THIS text; the static guards
    are what keep the gate non-vacuous.
    """
    from core.knowledge_acquisition_engine import _WRITE_ALLOWED_MODULES

    assert "concept_learning_engine" in _WRITE_ALLOWED_MODULES, (
        "the CLE writer is no longer a sanctioned KG writer — this gate's "
        "premise changed")
    cle_src = open(os.path.join(BACKEND, "core", "concept_learning_engine.py"),
                   encoding="utf-8").read()
    assert "submit_extracted_knowledge" not in cle_src, (
        "CLE now routes through the canonical producer: the declared gap is "
        "closed and this record must be updated")
    # Gap D5 closed (2026-11-07): CLE writes no node on its own; a concept
    # becomes a node only as an endpoint of a relation the KAE validates.
    assert "ingest_node(" not in cle_src, (
        "CLE writes nodes directly again: gap D5 is reopened")
    assert "ingest_edge(" not in cle_src, (
        "CLE edges must go through submit_candidate + validate_candidate")

    cle_edges = [e for e in upload_run["new_edges"]
                 if str(_edge_field(e, "source")) == "concept_learning_engine"]
    for edge in cle_edges:
        ev = _evidence_items(edge)
        assert not ev, (
            f"CLE edge {_edge_field(edge, 'id')} unexpectedly carries evidence "
            f"{ev!r}: the separate writer's evidence semantics changed and "
            "need a governed review")
        assert not _matches_generated(ev)


# ── D ────────────────────────────────────────────────────────────────────
def test_d_abstract_reasoning_cannot_write_a_validated_kg(upload_run):
    """Synthetic ARL evidence stays pending; the KG is not touched."""
    from api.routes._shared import _sm
    from core.abstract_reasoning_layer import AbstractReasoningLayer, AbstractRelation

    arl = AbstractReasoningLayer(embed_fn=_sm.engine.embed_text)
    rel = AbstractRelation(
        subject="Veltrix",
        predicate="associated_with",
        object="Rust",
        principle="analogia tra domini",
        confidence=0.6,
        evidence=["analogia: struttura comune tra domini"],
        source="rc7_contract_probe",
    )
    kg = _sm.knowledge_graph
    nodes_before = len(kg.nodes)
    edges_before = len(kg.edges)

    summary = arl.submit_relations(_sm.acquisition, [rel])

    assert summary["submitted"] == 1, summary
    assert len(kg.nodes) == nodes_before, "ARL wrote a node into the KG"
    assert len(kg.edges) == edges_before, "ARL wrote an edge into the KG"

    store = _sm.candidate_store
    for cid in summary["candidate_ids"]:
        cand = store.get(cid)
        assert cand is not None
        assert str(cand.state) == "pending", (
            f"ARL candidate {cid} is {cand.state}: a synthetic relation reached "
            "a non-pending state without an explicit validation")
        assert any("analogia:" in str(e) or "relazione astratta:" in str(e)
                   for e in (cand.evidence or [])), (
            "authoritative ARL evidence is no longer marked as synthetic — the "
            "risk of it being read as extracted text changed")

    # Static guard: the layer has no knowledge-graph writer at all.
    import core.abstract_reasoning_layer as arl_mod
    src = open(arl_mod.__file__, encoding="utf-8").read()
    for writer in ("safe_add_node", "safe_add_edge", "ingest_node", "ingest_edge"):
        assert writer not in src, f"ARL references the KG writer {writer}"


# ── GATE1 ────────────────────────────────────────────────────────────────
@pytest.mark.live_canonical
def test_gate1_live_canonical_and_users_are_untouched(upload_run):
    assert upload_run["canonical_after"] == upload_run["canonical_before"], (
        "the live canonical changed during the upload contract test")
    assert upload_run["users_after"] == upload_run["users_before"], (
        "the live auth store changed during the upload contract test")
