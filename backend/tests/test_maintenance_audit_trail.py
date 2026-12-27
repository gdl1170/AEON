"""Canonical-write gate auditability (maintenance forgery RCA — finding F4).

The forgery RCA (§6 / F4) left an AUDITABILITY GAP: ``_TRACE`` records only
*issuance* of a maintenance capability, so the gate's **use** side — an
authentic capability accepted, or a forged / duck-typed / mis-scoped one
refused — left no trace at all. "Was a capability ever used, and was it
accepted?" was unanswerable from the runtime.

These tests assert the observable contract of the canonical-write audit trail:

  - the authorised use is recorded with the capability's fields;
  - every forced-branch refusal is recorded, with its specific reason;
  - the two routine states (maintenance OFF ``ok``; maintenance ON non-forced
    ``maintenance_freeze``) are deliberately NOT recorded, so normal operation
    does not flood the buffer;
  - the buffer is bounded and its accessor returns copies;
  - ``/health`` exposes the count and the last decision.

The trail is process-global and never reset, so every assertion is a *relative*
delta against a sequence snapshot, never the absolute state (see
``tests/trace_delta.py`` for the contract this follows).
"""

import pytest

from core.maintenance import (
    CANONICAL_ARTIFACT,
    MaintenanceCapability,
    authorize_canonical_write,
    canonical_write_audit,
    canonical_write_audit_count,
    last_canonical_write_decision,
)
from core.state_manager import maintenance_admin, set_maintenance_mode


@pytest.fixture(autouse=True)
def _maintenance_off_each_test():
    set_maintenance_mode(False)
    yield
    set_maintenance_mode(False)


def _watermark():
    """Highest audit sequence observed so far (relative-attribution anchor)."""
    return max((e["seq"] for e in canonical_write_audit()), default=0)


def _delta_after(seq):
    return [e for e in canonical_write_audit() if e["seq"] > seq]


def _authentic_capability():
    """Issue a real capability through the one sanctioned production path.

    ``maintenance_write`` derives the caller from the stack and only accepts
    ``core.state_manager``, so a test cannot construct one directly — it must go
    through ``maintenance_admin``, exactly like production.
    """
    cm = maintenance_admin("unit-test authorised use")
    return cm, cm.__enter__()


def test_authorised_use_is_audited_with_capability_fields():
    set_maintenance_mode(True)
    cm, cap = _authentic_capability()
    try:
        seq = _watermark()
        allowed, reason = authorize_canonical_write(
            force=True, capability=cap, writer="core.state_manager")
        assert allowed is True
        assert reason == "authorized_maintenance_capability"

        delta = _delta_after(seq)
        assert len(delta) == 1
        entry = delta[0]
        assert entry["decision"] == "allow"
        assert entry["reason"] == "authorized_maintenance_capability"
        assert entry["writer"] == "core.state_manager"
        assert entry["force"] is True
        assert entry["capability"]["purpose"] == "unit-test authorised use"
        assert entry["capability"]["writer"] == "core.state_manager"
        assert entry["capability"]["artifact"] == CANONICAL_ARTIFACT
        assert isinstance(entry["capability"]["issued_at"], float)
    finally:
        cm.__exit__(None, None, None)


def test_rebuilt_capability_is_refused_and_recorded():
    """A value-identical copy is not authority and must appear in the trail."""
    set_maintenance_mode(True)
    cm, cap = _authentic_capability()
    try:
        forged = MaintenanceCapability(
            purpose=cap.purpose, artifact=cap.artifact,
            writer=cap.writer, issued_at=cap.issued_at)
        assert forged == cap  # equal by value; still not issued
    finally:
        cm.__exit__(None, None, None)

    seq = _watermark()
    allowed, reason = authorize_canonical_write(
        force=True, capability=forged, writer="core.state_manager")
    assert allowed is False
    assert reason == "capability_not_issued"

    delta = _delta_after(seq)
    assert len(delta) == 1
    entry = delta[0]
    assert entry["decision"] == "deny"
    assert entry["reason"] == "capability_not_issued"
    assert entry["capability"]["writer"] == "core.state_manager"


def test_duck_typed_capability_is_refused_and_recorded():
    class Duck:
        artifact = CANONICAL_ARTIFACT

        def valid_for(self, artifact):
            return True

    set_maintenance_mode(True)
    seq = _watermark()
    allowed, reason = authorize_canonical_write(
        force=True, capability=Duck(), writer="core.state_manager")
    assert allowed is False
    assert reason == "capability_not_a_maintenance_capability"

    delta = _delta_after(seq)
    assert len(delta) == 1
    assert delta[0]["decision"] == "deny"
    assert delta[0]["reason"] == "capability_not_a_maintenance_capability"
    assert delta[0]["capability"] is None


def test_artifact_mismatch_is_refused_and_recorded():
    set_maintenance_mode(True)
    forged = MaintenanceCapability(
        purpose="wrong scope", artifact="other.json",
        writer="core.state_manager", issued_at=0.0)
    seq = _watermark()
    allowed, reason = authorize_canonical_write(
        force=True, capability=forged, writer="core.state_manager")
    assert allowed is False
    assert reason == "capability_artifact_mismatch"

    delta = _delta_after(seq)
    assert len(delta) == 1
    assert delta[0]["reason"] == "capability_artifact_mismatch"
    assert delta[0]["capability"]["artifact"] == "other.json"


def test_forced_write_without_capability_is_refused_and_recorded():
    set_maintenance_mode(True)
    seq = _watermark()
    allowed, reason = authorize_canonical_write(
        force=True, capability=None, writer="core.state_manager")
    assert allowed is False
    assert reason == "maintenance_capability_required"

    delta = _delta_after(seq)
    assert len(delta) == 1
    assert delta[0]["reason"] == "maintenance_capability_required"
    assert delta[0]["capability"] is None


def test_routine_states_are_not_recorded():
    """OFF ``ok`` and ON non-forced ``maintenance_freeze`` are not gate events."""
    set_maintenance_mode(False)
    seq = _watermark()
    assert authorize_canonical_write(
        force=False, capability=None, writer="core.state_manager") == (True, "ok")
    assert authorize_canonical_write(
        force=True, capability=None, writer="core.state_manager") == (True, "ok")
    assert _delta_after(seq) == []

    set_maintenance_mode(True)
    assert authorize_canonical_write(
        force=False, capability=None, writer="core.state_manager") == (
            False, "maintenance_freeze")
    assert _delta_after(seq) == []


def test_audit_buffer_is_bounded(monkeypatch):
    import core.maintenance as m

    monkeypatch.setattr(m, "_WRITE_AUDIT_LIMIT", 3)
    set_maintenance_mode(True)

    seqs = []
    for i in range(5):
        authorize_canonical_write(
            force=True, capability=None, writer="core.state_manager")
        seqs.append(canonical_write_audit()[-1]["seq"])

    assert canonical_write_audit_count() == 3
    # The three most recent decisions survive, in order.
    assert [e["seq"] for e in canonical_write_audit()] == seqs[-3:]


def test_audit_accessor_returns_copies():
    set_maintenance_mode(True)
    seq = _watermark()
    try:
        cm, cap = _authentic_capability()
        try:
            authorize_canonical_write(
                force=True, capability=cap, writer="core.state_manager")
        finally:
            cm.__exit__(None, None, None)

        entry = _delta_after(seq)[0]
        entry["reason"] = "tampered"
        entry["capability"]["purpose"] = "tampered"

        fresh = [e for e in canonical_write_audit() if e["seq"] == entry["seq"]][0]
        assert fresh["reason"] == "authorized_maintenance_capability"
        assert fresh["capability"]["purpose"] == "unit-test authorised use"

        last = last_canonical_write_decision()
        last["reason"] = "tampered"
        assert last_canonical_write_decision()["reason"] != "tampered"
    finally:
        set_maintenance_mode(False)


def test_health_exposes_the_audit_surface():
    from fastapi.testclient import TestClient

    from main import app

    set_maintenance_mode(True)
    try:
        before = canonical_write_audit_count()
        with TestClient(app) as client:
            body = client.get("/health").json()
            assert isinstance(body["canonical_write_audit_count"], int)
            assert "last_canonical_write_decision" in body

            authorize_canonical_write(
                force=True, capability=None, writer="core.state_manager")
            body = client.get("/health").json()
            assert body["canonical_write_audit_count"] == before + 1
            assert body["last_canonical_write_decision"]["reason"] == (
                "maintenance_capability_required")
    finally:
        set_maintenance_mode(False)
