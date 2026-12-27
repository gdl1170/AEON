"""Governance contract for ``test_i_acv_5`` flakiness registration.

The gap this guards is a *governance* gap, not a test defect: the node's real,
measured status (intrinsically flaky) was not represented anywhere in
``quality_matrix.json`` with evidence, and the one place that mentioned it
asserted a characterisation that measurement falsified.

The test therefore reads the matrix only. It never imports, executes or
examines ``test_i_acv_5`` itself, and it must keep passing when the underlying
flakiness is still open: registering "flaky" is not resolving it.
"""

import json
import pathlib

import pytest

BACKEND = pathlib.Path(__file__).resolve().parent.parent
MATRIX = BACKEND / "tests" / "quality_matrix.json"

ACV5 = (
    "tests/test_autonomous_continuity_verification.py"
    "::test_i_acv_5_learning_changes_only_with_evidence"
)


def _matrix() -> dict:
    return json.loads(MATRIX.read_text(encoding="utf-8"))


def _failures() -> list:
    return _matrix()["failures"]


def _finding_namespaces() -> dict:
    """Top-level namespaces that act as named findings rather than as ledgers."""
    ledgers = {"failures", "known_open_clusters", "resolved_fixes",
               "sequence_dependent_green_in_isolation", "summary", "total"}
    return {k: v for k, v in _matrix().items()
            if k not in ledgers and isinstance(v, dict)}


def _acv5_namespace() -> tuple:
    for name, body in _finding_namespaces().items():
        if ACV5 in json.dumps(body, ensure_ascii=False):
            return name, body
    return None, None


# ── the RED gate ────────────────────────────────────────────────────────────
def test_acv5_flakiness_is_explicitly_registered_with_evidence():
    """RED before the fix: no namespace represented the node's real status."""
    name, body = _acv5_namespace()
    assert name is not None, (
        "governance gap: quality_matrix.json does not represent "
        f"{ACV5} anywhere; its measured flaky status is undocumented"
    )
    assert body.get("node") == ACV5, (
        f"{name} mentions the node but is not keyed to it: {body.get('node')!r}"
    )


def test_registration_is_resolved_with_evidence_not_a_relabel():
    """The node is now RESOLVED (deterministic neural fix, 50/50 verified).

    This guard used to assert the OPEN/FLAKY registration ("registering it is
    not resolving it").  The cause was then actually fixed, so the guard now
    asserts the inverse and stronger contract: a CLOSED_FIXED status is only
    legitimate when it carries the resolution evidence (root cause, fix,
    canaries, verification) and the superseded OPEN status stays in history.
    A bare status flip cannot pass.
    """
    _, body = _acv5_namespace()
    assert body is not None
    assert body["status"] == "CLOSED_FIXED"
    assert body["cause_fixed"] is True
    assert "FLAKY" not in body["classification"].upper()
    res = body["resolution"]
    for key in ("root_cause", "fix", "test_contract", "canaries", "verification"):
        assert res.get(key), f"resolution.{key} missing: a status flip is not a fix"
    assert "OPEN" in body.get("status_history", ""), (
        "the superseded OPEN registration must stay visible"
    )


def test_registration_carries_measured_evidence_not_a_bare_mention():
    """A mention without pass/fail evidence cannot be audited or re-verified."""
    _, body = _acv5_namespace()
    assert body is not None
    m = body["measurement"]
    assert set(m) >= {"isolated", "module", "pythonhashseed_0"}
    for key, value in m.items():
        assert isinstance(value, str) and value.strip(), f"{key} is empty"


def test_registration_records_the_causes_it_excluded():
    """Negative findings are evidence: they stop the next reader re-doing the RCA."""
    _, body = _acv5_namespace()
    assert body is not None
    excl = body["excluded_causes"]
    assert set(excl) >= {"p1_guard", "live_server", "order_dependence"}


def test_registration_declares_the_falsified_prior_claim_as_open():
    """The wrong characterisation must stay visible, not be silently edited."""
    _, body = _acv5_namespace()
    assert body is not None
    prior = body["prior_registration_falsified"]
    assert prior["where"] == "sequence_dependent_green_in_isolation.nodes"
    assert prior["action"].startswith("NON "), (
        "removing a node from an auditable ledger is a separate decision"
    )


def test_registration_records_why_the_rejected_homes_were_rejected():
    _, body = _acv5_namespace()
    assert body is not None
    cd = body["contract_decision"]
    assert cd["new_taxonomy_introduced"] is False
    assert "failures" in json.dumps(cd, ensure_ascii=False)


# ── invariants the registration must NOT disturb ───────────────────────────
def test_registration_does_not_move_the_node_between_lanes():
    """``failures[]`` is what assigns markers; entering it would move the node
    out of Lane A. Registration must therefore stay out of ``failures[]``."""
    assert all(f["node"] != ACV5 for f in _failures()), (
        "acv_5 entered failures[]: conftest._marker_name would mark it "
        "'integration' and Lane A would lose it (lane membership is out of scope)"
    )


def test_registration_does_not_alter_global_counts():
    """``summary`` is calculated from ``failures[]``; an untouched ledger means
    untouched counts."""
    m = _matrix()
    cats = {}
    for f in _failures():
        cats[f["cat"]] = cats.get(f["cat"], 0) + 1
    assert m["total"] == len(_failures())
    for cat, n in cats.items():
        assert m["summary"].get(cat) == n, f"summary[{cat}] drifted"


def test_no_new_failure_category_was_introduced():
    """The contract has exactly two categories; a third would be a new taxonomy."""
    # "<=": on 2026-12-22 the last OPEN failure was fixed.
    assert {f["cat"] for f in _failures()} <= {"ENVIRONMENTAL", "OPEN"}


def test_registration_is_inert_for_the_only_production_consumer():
    """``conftest._registry`` reads ``failures[]`` only; the namespace must not
    reach it, or it would be a second contractual decision."""
    source = (BACKEND / "conftest.py").read_text(encoding="utf-8")
    assert 'data.get("failures", [])' in source
    name, _ = _acv5_namespace()
    assert name is not None and f'"{name}"' not in source


@pytest.mark.parametrize("namespace", sorted(_finding_namespaces()))
def test_every_finding_namespace_stays_valid_json_object(namespace):
    assert isinstance(_finding_namespaces()[namespace], dict)
