"""EPIC G — comparative benchmark as a regression test.

Runs the FROZEN case set (``cases.CASES``) through three paths on an isolated
copy of the canonical state:

  1. ``/api/v1/ask``                  — the certified path
  2. ``/api/v1/experimental/ask``     — the validation-aware evidence mode
  3. R12 called directly on the WHOLE graph (read-only) — the *unfiltered*
     baseline, used to show why the validation layer matters.

Assertions are about PROPERTIES, not about specific prose:

  - the experimental mode NEVER fabricates an answer on unconsolidated
    knowledge (the unfiltered engine does — that is the concrete delta);
  - when it answers, every claim cites evidence that is present in the
    assembled evidence (claim -> evidence -> KG);
  - insufficient-evidence questions abstain honestly;
  - the canonical state and users.json stay byte-identical (GATE1).
"""

import hashlib
import os
import shutil
import sys

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")
FLAG = "AEON_EXPERIMENTAL_ANSWER"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cases import CASES, CONSOLIDATED_CASE_ID, FRAGMENT_CASE_ID  # noqa: E402


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _by_id(case_id):
    return next(c for c in CASES if c["id"] == case_id)


@pytest.fixture(scope="module")
def _bench():
    import core.persistence as persistence

    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    with open(CANONICAL_LIVE, "rb") as src, open(persistence.SAVE_PATH, "wb") as dst:
        shutil.copyfileobj(src, dst)

    canon_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient

    import main as m

    os.environ[FLAG] = "1"
    try:
        with TestClient(m.app) as client:
            from core.state_manager import get_state

            yield {
                "client": client,
                "full_kg": getattr(get_state(), "knowledge_graph", None),
                "canon_before": canon_before,
                "users_before": users_before,
            }
    finally:
        os.environ.pop(FLAG, None)


def _experimental(client, question):
    return client.post("/api/v1/experimental/ask", json={"question": question}).json()


def _r12_unfiltered(kg, question):
    from core.answer.orchestrator import answer_sync

    return answer_sync(question=question, kg=kg).to_dict()


def test_benchmark_frozen_set_is_complete():
    assert {c["id"] for c in CASES} == {"G1", "G2", "G3", "G4", "G5", "G6"}
    assert all(c.get("reference") for c in CASES)


def test_benchmark_validation_layer_prevents_fragment_fabrication(_bench):
    """The concrete delta: unfiltered R12 grounds claims on fragments; the
    experimental (validation-aware) mode refuses to."""
    case = _by_id(FRAGMENT_CASE_ID)

    unfiltered = _r12_unfiltered(_bench["full_kg"], case["question"])
    unfiltered_claims = unfiltered.get("claims") or []

    experimental = _experimental(_bench["client"], case["question"])
    exp_claims = experimental.get("claims") or []

    # The unfiltered engine DOES produce claims out of non-consolidated nodes...
    assert len(unfiltered_claims) >= 1, (
        "expected the unfiltered engine to ground on fragments; "
        "the case set/reference must be re-checked if this is empty"
    )
    # ...and the experimental mode must NOT.
    assert exp_claims == [], experimental
    assert experimental["status"] == "UNKNOWN", experimental
    assert experimental["abstention"].get("abstain") is True


def test_benchmark_consolidated_answers_are_evidence_linked(_bench):
    """Every conservative answer is claim -> evidence -> KG."""
    answered = 0
    for case in CASES:
        b = _experimental(_bench["client"], case["question"])
        assembled_ids = {e["claim_id"] for e in b["assembled"]}
        for c in b["claims"]:
            assert c["evidence"], f"{case['id']}: claim without evidence"
            assert set(c["evidence"]) <= assembled_ids, (
                f"{case['id']}: claim cites evidence outside the assembled set"
            )
        if b["status"] == "VERIFIED":
            answered += 1
            assert b["claims"], f"{case['id']}: VERIFIED with no claims"
            assert b["provenance"]["claim_ids"]
            assert b["provenance"]["evidence_ids"]
    # The canonical has consolidated knowledge, so at least one case must be
    # answered with linked evidence (otherwise the mode is uselessly empty).
    assert answered >= 1


def test_benchmark_consolidated_case_is_answered(_bench):
    """A relation-rich consolidated case is answered from the graph."""
    b = _experimental(_bench["client"], _by_id(CONSOLIDATED_CASE_ID)["question"])
    assert b["status"] == "VERIFIED", b
    assert b["claims"], b
    assert b["eligibility"]["edges_eligible"] >= 1


def test_benchmark_insufficient_evidence_abstains(_bench):
    """Questions with no grounding must abstain (no fabricated answer)."""
    for case in CASES:
        if case["expect"] != "insufficient":
            continue
        b = _experimental(_bench["client"], case["question"])
        assert b["status"] == "UNKNOWN", (case["id"], b)
        assert not b["claims"], (case["id"], b)
        assert b["abstention"].get("abstain") is True


def test_benchmark_evidence_carries_provenance(_bench):
    """Grounding is not just a count: sources/ids are actually present."""
    b = _experimental(_bench["client"], _by_id(CONSOLIDATED_CASE_ID)["question"])
    assembled = b["assembled"]
    assert assembled
    for e in assembled:
        # provenance is either explicit ids/sources or the canonical source
        assert e.get("provenance") or e.get("canonical_source")


def test_benchmark_gate1_canonical_untouched(_bench):
    assert _sha256(CANONICAL_LIVE) == _bench["canon_before"]
    assert _sha256(USER_LIVE) == _bench["users_before"]
