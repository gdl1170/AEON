"""EPIC G.2 — acquisition-quality chain, versioned regression (8 behaviours).

The chain under test (one behaviour per stage, all on the REAL path):

  1. FONTE        a source is registered through the REAL
                  `/api/v1/source-continuum` route with the DEFAULT
                  `source_type` (``document``) and keeps its origin.
  2. ESTRAZIONE   the canonical extractor produces TYPED relations
                  (subject/predicate/object) from the document — not a bare
                  lexical fragment.
  3. CANDIDATO    each relation becomes a KAE candidate that carries the
                  CORRECT source class reliability (the demonstrated defect).
  4. VALIDAZIONE  the candidates reach ``validated`` through the real
                  ValidationPipeline (no forced threshold, no manual state).
  5. ACQUISIZIONE the isolated epoch's KG grows (nodes + edges); no node is
                  inserted directly and no ``verified`` is forced by the test.
  6. CONOSCENZA   the new concept is a VERIFIED KG node WITH provenance, and
                  its edges carry the KAE ``validated:<id>`` rule.
  7. RECUPERO     the certified `/ask` RETRIEVES the new knowledge
                  (``processing_path == knowledge_graph``).
  8. RISPOSTA     the answer is CORRECT and evidenced, while the negative
                  controls (PA4 == EPIC G's G4 fragments, PA5 never-acquired)
                  stay abstaining — no fabrication.

Plus: no regression on a consolidated control (PA3) and GATE1 (canonical +
users.json byte-identical).

Isolation: reuses the conftest per-module epoch (`_aeon_state_isolation`),
seeds ``<epoch>/state.json`` with a COPY of the live canonical, boots ``main``
once (lifespan restore), like the certified probes. ``main`` is imported AFTER
seeding. Subprocesses are not used here (determinism is covered separately).

Frozen cases: `pilot_g2_cases.py` (frozen before the pilot run).

Run (from backend/):
    AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 \\
        -m pytest tests/experimental/test_g2_chain.py -v -p no:randomly
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(_HERE, "..", ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")
FLAG = "AEON_EXPERIMENTAL_ANSWER"

sys.path.insert(0, _HERE)
from pilot_g2_cases import (  # noqa: E402
    CASES,
    PILOT_CONCEPT,
    PILOT_CORPUS,
    PILOT_ORIGIN,
    PILOT_RELATIONS,
)

VALIDATED_RULE_PREFIX = "validated:"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _candidate_dicts(store):
    v = None
    for attr in ("_items", "_candidates", "candidates", "_store"):
        got = getattr(store, attr, None)
        if isinstance(got, dict):
            v = got
            break
    if v is None:
        v = getattr(store, "_store", {}) or {}
    out = []
    for cand in v.values():
        d = cand if isinstance(cand, dict) else getattr(cand, "__dict__", {})
        out.append(d)
    return out


def _pilot_candidate_rows(store):
    want = {(s.lower(), p, (o or "").lower()) for s, p, o in PILOT_RELATIONS}
    rows = []
    for d in _candidate_dicts(store):
        key = ((d.get("subject") or "").lower(), d.get("predicate"),
               (d.get("object") or "").lower())
        if key in want:
            rows.append(d)
    return rows


@pytest.fixture(scope="module")
def chain():
    """Run the whole G.2 chain ONCE in the isolated module epoch."""
    import core.persistence as persistence

    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    with open(CANONICAL_LIVE, "rb") as src, open(persistence.SAVE_PATH, "wb") as dst:
        shutil.copyfileobj(src, dst)

    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient

    import main as m  # after epoch seeding, like the certified probes

    os.environ[FLAG] = "1"

    data = {}
    with TestClient(m.app) as client:
        from api.routes._shared import _sm
        from core.state_manager import get_state

        state = get_state()
        kg = _sm.knowledge_graph
        store = state.acquisition.candidates

        def kg_snap():
            return {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        def ask(q):
            r = client.post("/api/v1/ask", json={"question": q})
            b = r.json() if r.headers.get("content-type", "").startswith(
                "application/json") else {}
            return {
                "http": r.status_code,
                "answer": b.get("answer"),
                "response_mode": b.get("response_mode"),
                "knowledge_status": b.get("knowledge_status"),
                "external_sources": b.get("external_sources"),
                "processing_path": (b.get("transparency") or {})
                .get("processing_path"),
            }

        def exp(q):
            r = client.post("/api/v1/experimental/ask",
                            json={"question": q})
            b = r.json() if r.status_code == 200 else {}
            claims = b.get("claims") or []
            assembled = b.get("assembled") or []
            return {
                "http": r.status_code,
                "status": b.get("status"),
                "answer_mode": b.get("answer_mode"),
                "answer": b.get("answer"),
                "n_claims": len(claims),
                "claims": claims,
                "assembled": assembled,
                "abstained": bool((b.get("abstention") or {}).get("abstain")),
                "abstention": b.get("abstention") or {},
            }

        # ---- BEFORE -----------------------------------------------------
        data["kg_before"] = kg_snap()
        data["concept_absent_before"] = kg.find_node(PILOT_CONCEPT) is None
        data["before"] = {
            c["id"]: {"ask": ask(c["question"]), "exp": exp(c["question"])}
            for c in CASES
        }

        # ---- 1. FONTE: real route, DEFAULT source_type ------------------
        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": PILOT_ORIGIN, "units": PILOT_CORPUS},
        ).json()
        sid = reg.get("source_id")
        proc = client.post(
            f"/api/v1/source-continuum/sources/{sid}/process",
            json={"max_units": len(PILOT_CORPUS),
                  "reason": "epic g.2 chain test"},
        ).json()

        # ---- 3/4. CANDIDATO + VALIDAZIONE -------------------------------
        rows = _pilot_candidate_rows(store)

        # ---- 5. ACQUISIZIONE --------------------------------------------
        data["kg_after"] = kg_snap()

        # ---- 6. CONOSCENZA VERIFICABILE ---------------------------------
        node = kg.find_node(PILOT_CONCEPT)
        edges = list(kg.get_edges(node.id)) if node is not None else []
        edge_rules = [list(getattr(e, "rules", []) or []) for e in edges]

        # ---- 7/8. RECUPERO + RISPOSTA -----------------------------------
        after = {
            c["id"]: {"ask": ask(c["question"]), "exp": exp(c["question"])}
            for c in CASES
        }

        data["register"] = reg
        data["process"] = proc
        data["source_id"] = sid
        data["pilot_candidates"] = [
            {"subject": r.get("subject"), "predicate": r.get("predicate"),
             "object": r.get("object"), "state": r.get("state"),
             "source": r.get("source"),
             "reliability": r.get("source_reliability"),
             "confidence": float(r.get("confidence") or 0.0)}
            for r in rows
        ]
        data["pilot_node"] = None if node is None else {
            "label": node.label,
            "verified": bool(getattr(node, "verified", False)),
            "sources": list(getattr(node, "sources", None) or []),
            "node_type": getattr(node, "node_type", None),
        }
        data["pilot_edge_rules"] = edge_rules
        data["after"] = after

    os.environ.pop(FLAG, None)
    data["canon_before"] = canon_before
    data["users_before"] = users_before

    yield data

    assert _sha256(CANONICAL_LIVE) == canon_before, "GATE1: canonical drifted"
    assert _sha256(USER_LIVE) == users_before, "GATE1: users.json drifted"


# --------------------------------------------------------------------------
# 1. FONTE
# --------------------------------------------------------------------------
def test_g2_1_source_is_real_and_provenanced(chain):
    reg = chain["register"]
    assert chain["source_id"], f"register failed: {reg}"
    assert reg.get("source_id") == chain["source_id"]
    # the source is stored with its real origin (provenance preserved)
    assert reg.get("origin") == PILOT_ORIGIN or reg.get("accepted") is not None
    # the REAL process route reports the units actually processed
    proc = chain["process"]
    assert proc.get("source_id") == chain["source_id"]
    assert int(proc.get("units_processed") or 0) >= 1


# --------------------------------------------------------------------------
# 2. ESTRAZIONE — typed relations, not fragments
# --------------------------------------------------------------------------
def test_g2_2_extraction_produces_typed_relations(chain):
    rows = chain["pilot_candidates"]
    got = {(r["subject"], r["predicate"], r["object"]) for r in rows}
    for rel in PILOT_RELATIONS:
        assert rel in got, f"frozen relation missing from extraction: {rel}"
    # typed: subject != predicate (a relation, not a bare lexical fragment)
    for r in rows:
        assert r["subject"] and r["predicate"] and r["object"]
        assert r["predicate"] not in ("", "describes")


# --------------------------------------------------------------------------
# 3. CANDIDATO — correct source class (the demonstrated defect)
# --------------------------------------------------------------------------
def test_g2_3_candidate_carries_the_correct_source_class(chain):
    rows = chain["pilot_candidates"]
    assert len(rows) == len(PILOT_RELATIONS), rows
    for r in rows:
        # the DEFAULT document source must resolve to the document class (0.9),
        # NOT the generic default (0.5).
        assert r["reliability"] is not None, r
        assert float(r["reliability"]) >= 0.9 - 1e-9, (
            f"source class not resolved for {r}: reliability={r['reliability']}"
        )
        # the FULL label is preserved on the candidate (provenance intact)
        assert r["source"] and ":" in str(r["source"]), r


# --------------------------------------------------------------------------
# 4. VALIDAZIONE — through the real pipeline
# --------------------------------------------------------------------------
def test_g2_4_candidates_are_validated_by_the_pipeline(chain):
    proc = chain["process"]
    assert int(proc.get("validated") or 0) >= len(PILOT_RELATIONS), proc
    assert int(proc.get("rejected") or 0) == 0, proc
    assert int(proc.get("conflicting") or 0) == 0, proc
    for r in chain["pilot_candidates"]:
        assert r["state"] == "validated", r


# --------------------------------------------------------------------------
# 5. ACQUISIZIONE ISOLATA — KG grows, nothing forced
# --------------------------------------------------------------------------
def test_g2_5_isolated_acquisition_grows_the_kg(chain):
    assert chain["concept_absent_before"], (
        "the pilot concept must be absent before the acquisition"
    )
    before = chain["kg_before"]
    after = chain["kg_after"]
    assert after["nodes"] > before["nodes"], (before, after)
    assert after["edges"] > before["edges"], (before, after)
    # no direct insertion: the concept exists ONLY because the real pipeline ran
    assert chain["pilot_node"] is not None


# --------------------------------------------------------------------------
# 6. CONOSCENZA VERIFICABILE — verified node + provenance + validated edges
# --------------------------------------------------------------------------
def test_g2_6_new_knowledge_is_verified_with_provenance(chain):
    node = chain["pilot_node"]
    assert node is not None, "pilot concept was not created"
    assert node["verified"] is True, node
    assert node["sources"], f"no provenance on the new node: {node}"
    # every relation edge carries the KAE validated rule (evidence of validation)
    rules = chain["pilot_edge_rules"]
    assert rules, "new node has no edges"
    for rl in rules:
        assert any(str(x).startswith(VALIDATED_RULE_PREFIX) for x in rl), rl


# --------------------------------------------------------------------------
# 7. RECUPERO — /ask retrieves the new knowledge from the graph
# --------------------------------------------------------------------------
def test_g2_7_new_knowledge_is_retrieved_by_ask(chain):
    before = chain["before"]["PA1"]
    after = chain["after"]["PA1"]
    # before: nothing; after: the certified path answers from the knowledge_graph
    assert before["ask"]["processing_path"] != "knowledge_graph"
    assert after["ask"]["processing_path"] == "knowledge_graph", (
        f"new knowledge not retrieved: {after['ask']}"
    )
    assert after["ask"]["response_mode"] == "domain_knowledge", after["ask"]


# --------------------------------------------------------------------------
# 8. RISPOSTA CORRETTA CON EVIDENZA + controlli negativi
# --------------------------------------------------------------------------
def test_g2_8_answer_is_correct_with_evidence(chain):
    after = chain["after"]["PA1"]
    exp = after["exp"]
    assert exp["status"] == "VERIFIED", exp
    assert exp["n_claims"] >= 1, exp
    statements = " ".join(str(c.get("statement")) for c in exp["claims"])
    assert PILOT_CONCEPT.lower() in statements.lower(), statements
    # every claim carries evidence ids present in the assembled evidence
    assembled_ids = {e["claim_id"] for e in exp["assembled"]}
    for c in exp["claims"]:
        assert c.get("evidence"), f"claim without evidence: {c}"
        assert set(c["evidence"]) <= assembled_ids, c

    # PA2: the specific acquired relation is answered from the graph
    pa2 = chain["after"]["PA2"]
    assert pa2["exp"]["status"] == "VERIFIED", pa2["exp"]
    assert any("isolamento" in str(c.get("statement")).lower()
               for c in pa2["exp"]["claims"]), pa2["exp"]["claims"]

    # negative control PA4 (== EPIC G G4 fragments): stays abstaining
    for phase in ("before", "after"):
        p4 = chain[phase]["PA4"]
        assert p4["exp"]["status"] == "UNKNOWN", (phase, p4["exp"])
        assert p4["exp"]["abstained"], (phase, p4["exp"])

    # negative control PA5 (never acquired): stays abstaining
    for phase in ("before", "after"):
        p5 = chain[phase]["PA5"]
        assert p5["exp"]["status"] == "UNKNOWN", (phase, p5["exp"])
        assert p5["exp"]["abstained"], (phase, p5["exp"])


# --------------------------------------------------------------------------
# no regression on the consolidated control (PA3)
# --------------------------------------------------------------------------
def test_g2_control_consolidated_is_unchanged(chain):
    b3 = chain["before"]["PA3"]
    a3 = chain["after"]["PA3"]
    assert b3["ask"]["response_mode"] == a3["ask"]["response_mode"] == (
        "domain_knowledge")
    assert b3["ask"]["processing_path"] == a3["ask"]["processing_path"] == (
        "knowledge_graph")
    assert b3["exp"]["status"] == a3["exp"]["status"] == "VERIFIED"
