"""Canonical write governance — who may write backend/state.json, and when.

Defect this file locks down
----------------------------
``core.state_manager`` imported maintenance's ``_MAINTENANCE_MODE`` **by value**
and re-bound it to a second module-level snapshot. ``set_maintenance_mode()``
flipped only ``core.maintenance``'s global, so the snapshot went stale and the
write gate could disagree with the policy. On top of that the gate read
``if _MAINTENANCE_MODE and not force: return`` — meaning ``force=True`` skipped
the freeze unconditionally. The only production ``force=True`` is the
automatic shutdown flush (``main.py``: ``gs.persist(force=True)``, retried up to
3 times), so every exit of a maintenance-mode runtime rewrote the certified
canonical. Measured on an isolated copy: -4796216 bytes.

The contract asserted here
--------------------------
  1. maintenance OFF + force=False                      -> WRITE
  2. maintenance ON  + force=False                      -> REFUSED
  3. maintenance ON  + force=True, no capability        -> REFUSED  (was: WRITE)
  4. maintenance ON  + force=True, authorised capability -> WRITE
  5. maintenance OFF + force=True                       -> WRITE
  6. maintenance ON  + automatic shutdown path          -> canonical byte-identical

Identity is taken from the call stack, never from a parameter: there is no
``writer=`` a caller can lie with.

Every test here runs against an isolated copy (conftest redirects persistence),
never the live canonical.
"""

import dataclasses
import hashlib
import json
import os
import time
from dataclasses import dataclass
from unittest import mock

import pytest

from core import persistence
from core.maintenance import (
    CANONICAL_ARTIFACT,
    CANONICAL_MAINTENANCE_WRITERS,
    MaintenanceCapability,
    authorize_canonical_write,
    capability_trace,
    maintenance_write,
    set_maintenance_mode,
)
from core.persistence import _dirty_modules, mark_dirty
from core.state_manager import AEONState, maintenance_admin
from tests.trace_delta import describe_trace, trace_delta


def _sha(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.fixture()
def isolated_state_path(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(state_file))
    monkeypatch.setattr(persistence, "_last_full_save", 0.0)
    _dirty_modules.clear()
    yield state_file
    _dirty_modules.clear()


@pytest.fixture(autouse=True)
def _maintenance_off_each_test():
    set_maintenance_mode(False)
    yield
    set_maintenance_mode(False)


def _fresh_state():
    _dirty_modules.clear()
    return AEONState()


def _mutate(gs):
    """A real, serialised mutation.

    Asserting only on the file digest would let these tests pass because
    ``_meta`` moved; reading the field back proves the payload change landed.
    """
    gs.state.neuron_count += 1          # a plain int that IS in the payload
    mark_dirty("*")
    persistence._last_full_save = 0.0   # interval elapsed -> a real write is due


def _payload_marker(path):
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return json.load(f).get("system_state", {}).get("neuron_count")


def _write_and_capture(gs, path, *, force):
    """mutate + persist + flush.

    Returns (digest_before, digest_after, marker_before, marker_after) so a
    refused write is distinguishable from a no-op write by the payload, not by
    the digest alone.
    """
    before = _sha(path)
    marker_before = _payload_marker(path)
    _mutate(gs)
    gs.persist(force=force)
    gs.flush(timeout=30)
    return before, _sha(path), marker_before, _payload_marker(path)


# ── the 6-case matrix ───────────────────────────────────────────────────────

def test_case1_maintenance_off_force_false_writes(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(False)

    before, after, marker_before, marker_after = _write_and_capture(
        gs, isolated_state_path, force=False)
    assert after != before, "normal autosave must write when maintenance is OFF"
    assert marker_after == marker_before + 1, "the mutation must land"


def test_case2_maintenance_on_force_false_refused(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    before, after, marker_before, marker_after = _write_and_capture(
        gs, isolated_state_path, force=False)
    assert after == before, "freeze must hold for a non-forced persist"
    assert marker_after == marker_before, "the mutation must not land"


def test_case3_maintenance_on_force_true_without_capability_refused(isolated_state_path):
    """The regression: force=True used to bypass the freeze unconditionally.

    The trace assertion is relative (snapshot -> operation -> delta), never
    absolute: ``capability_trace()`` is process-global and legitimately carries
    capabilities issued by tests that ran earlier.
    """
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    trace_before = tuple(capability_trace())
    before, after, marker_before, marker_after = _write_and_capture(
        gs, isolated_state_path, force=True)
    trace_after = tuple(capability_trace())
    refused = trace_delta(trace_before, trace_after)
    assert after == before, "force=True alone must not write under the freeze"
    assert marker_after == marker_before, "the mutation must not land"
    assert refused == [], (
        "a refused write must not be traced as authorised; relative delta "
        "was {delta}".format(delta=describe_trace(refused))
    )


def test_case4_maintenance_on_force_true_with_capability_writes(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    before = _sha(isolated_state_path)
    marker_before = _payload_marker(isolated_state_path)
    trace_before = tuple(capability_trace())
    _mutate(gs)
    with maintenance_admin("test: authorised maintenance write") as cap:
        assert cap.valid_for(CANONICAL_ARTIFACT)
        gs.persist(force=True, capability=cap)
        gs.flush(timeout=30)
    traced = trace_delta(trace_before, tuple(capability_trace()))
    assert _sha(isolated_state_path) != before, (
        "an authorised maintenance capability must be able to write"
    )
    assert _payload_marker(isolated_state_path) == marker_before + 1, (
        "the mutation must land"
    )
    assert len(traced) == 1, (
        "an authorised write must be traced exactly once; relative delta was "
        "{delta}".format(delta=describe_trace(traced))
    )
    assert traced[0].writer == "core.state_manager", (
        "the traced capability must record the real writer, from the call stack"
    )


def test_case5_maintenance_off_force_true_writes(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(False)

    before, after, marker_before, marker_after = _write_and_capture(
        gs, isolated_state_path, force=True)
    assert after != before, "force=True needs no capability when the freeze is off"
    assert marker_after == marker_before + 1, "the mutation must land"


def test_case6_automatic_shutdown_leaves_canonical_byte_identical(tmp_path, monkeypatch):
    """The production path: main.py's shutdown flush, retried 3x like the real loop."""
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(persistence, "SAVE_PATH", str(state_file))
    _dirty_modules.clear()

    gs = _fresh_state()
    gs.persist(force=True)          # seed the copy while the freeze is off
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    before = _sha(state_file)
    marker_before = _payload_marker(state_file)
    _mutate(gs)
    for attempt in range(1, 4):     # exactly main.py's retry loop
        gs.persist(force=True)      # no capability: automatic persistence
        gs.flush(timeout=30)
        assert _sha(state_file) == before, (
            f"shutdown flush attempt {attempt} wrote to a frozen canonical"
        )
    assert _payload_marker(state_file) == marker_before, (
        "the dirty payload must still be in memory, not on disk"
    )
    _dirty_modules.clear()


def test_refused_write_is_not_traced_after_a_prior_capability(isolated_state_path):
    """Order-independence gate for the capability trace.

    This failure is caused by ABSOLUTE observation of a GLOBAL trace, not by a
    write authorization failure.

    ``core.maintenance._TRACE`` is a process-global list that is never reset.
    ``tests/test_launch_governance.py`` legitimately emits a capability through
    ``maintenance_admin`` — by design, every authorised use is traced. A test
    that does not own the whole process lifecycle must therefore not assert the
    absolute emptiness of that list, or it fails on events produced by tests
    that ran earlier.

    The reproducer makes the precondition explicit and in-process, so it fails
    in isolation instead of depending on module ordering: a prior capability is
    issued first (fully authorised, writer ``core.state_manager``), then the
    canonical write is attempted WITHOUT a capability and must be refused.

    Expected after the fix: both halves pass. ``prior`` proves a capability was
    really emitted; ``refused delta`` proves the refused write emitted none.
    """
    set_maintenance_mode(True)

    prior_before = tuple(capability_trace())
    with maintenance_admin("reproducer: prior capability from an earlier test"):
        pass
    prior = trace_delta(prior_before, tuple(capability_trace()))

    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    trace_before = tuple(capability_trace())
    before, after, marker_before, marker_after = _write_and_capture(
        gs, isolated_state_path, force=True)
    trace_after = tuple(capability_trace())

    assert after == before, "force=True alone must not write under the freeze"
    assert marker_after == marker_before, "the mutation must not land"

    # Self-validating precondition: the prior capability really is in the trace.
    assert len(prior) == 1, (
        "reproducer precondition: exactly one prior capability must be present "
        "in the global trace, otherwise this test proves nothing"
    )
    refused = trace_delta(trace_before, trace_after)
    assert refused == [], (
        "a refused write must not be traced as authorised, relative to the "
        "snapshot taken before it; relative delta was {delta}".format(
            delta=describe_trace(refused))
    )


# ── policy coherence: no stale snapshot, one source of truth ────────────────

def test_state_manager_snapshot_is_not_the_gate():
    """The deprecated import-time snapshot must not be what decides writes."""
    from core import state_manager

    set_maintenance_mode(True)
    # Poison the deprecated snapshot the way the old bug read it.
    state_manager._MAINTENANCE_MODE = False

    allowed, reason = authorize_canonical_write(
        force=False, capability=None, writer="core.state_manager")
    assert allowed is False
    assert reason == "maintenance_freeze", (
        "the gate must follow maintenance_mode(), not the stale snapshot"
    )
    state_manager._MAINTENANCE_MODE = True


def test_set_maintenance_mode_is_visible_to_the_gate_immediately():
    """The exact staleness the defect came from, asserted as a contract."""
    allowed_off, _ = authorize_canonical_write(
        force=True, capability=None, writer="core.state_manager")
    set_maintenance_mode(True)
    allowed_on, reason = authorize_canonical_write(
        force=True, capability=None, writer="core.state_manager")
    set_maintenance_mode(False)

    assert allowed_off is True
    assert allowed_on is False
    assert reason == "maintenance_capability_required"


def test_policy_module_is_the_single_source_of_truth():
    """state_manager must re-export the policy, not hold a second copy."""
    from core import maintenance as leaf
    from core import state_manager

    assert state_manager.maintenance_mode is leaf.maintenance_mode
    assert state_manager.set_maintenance_mode is leaf.set_maintenance_mode


# ── capability integrity ────────────────────────────────────────────────────

def test_capability_is_scoped_to_one_artifact(isolated_state_path):
    set_maintenance_mode(True)
    with maintenance_admin("test: scoping") as cap:
        assert cap.valid_for(CANONICAL_ARTIFACT) is True
        assert cap.valid_for("users.json") is False
        assert cap.valid_for("acos_state.json") is False


def test_capability_records_purpose_and_writer():
    set_maintenance_mode(True)
    with maintenance_admin("operator: re-certificazione") as cap:
        assert cap.purpose == "operator: re-certificazione"
        assert cap.writer == "core.state_manager"
        assert cap.artifact == CANONICAL_ARTIFACT


def test_unauthorised_module_cannot_obtain_a_capability():
    """A non-declared caller is refused, not silently downgraded."""
    set_maintenance_mode(True)
    assert CANONICAL_MAINTENANCE_WRITERS == frozenset({"core.state_manager"})
    with pytest.raises(PermissionError):
        with maintenance_write("tentativo non autorizzato", artifact=CANONICAL_ARTIFACT):
            pass


def test_capability_for_another_artifact_is_refused():
    set_maintenance_mode(True)
    with pytest.raises(PermissionError):
        with maintenance_write("tentativo", artifact="users.json"):
            pass


def test_forged_capability_for_another_artifact_does_not_authorise():
    # With the freeze OFF no capability is needed at all (correct); the forging
    # question only has teeth while the freeze is ON.
    set_maintenance_mode(True)
    forged = MaintenanceCapability(
        purpose="forged", artifact="users.json",
        writer="core.state_manager", issued_at=0.0)
    allowed, reason = authorize_canonical_write(
        force=True, capability=forged, writer="core.state_manager")
    assert allowed is False
    assert reason == "capability_artifact_mismatch"


def test_allow_write_no_longer_treats_force_as_authorisation():
    from core.maintenance import allow_write

    set_maintenance_mode(True)
    assert allow_write(force=True) is False, "force=True must not be a bypass"
    set_maintenance_mode(False)
    assert allow_write(force=True) is True


# ── asset dir coherence ─────────────────────────────────────────────────────

def test_asset_dir_follows_save_path():
    """_ASSET_DIR must never diverge from SAVE_PATH (assets beside the wrong blob)."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        original_save, original_assets = persistence.SAVE_PATH, persistence._ASSET_DIR
        try:
            persistence.SAVE_PATH = os.path.join(tmp, "state.json")
            persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
            assert persistence.asset_dir() == os.path.join(tmp, "state_assets")

            # Now simulate a partial redirect: only SAVE_PATH re-pointed.
            persistence._ASSET_DIR = os.path.join(original_assets)
            assert persistence.asset_dir() == os.path.join(tmp, "state_assets"), (
                "a stale _ASSET_DIR override must not win over SAVE_PATH"
            )
        finally:
            persistence.SAVE_PATH = original_save
            persistence._ASSET_DIR = original_assets


# ── capability forgery: same fields != same authority ───────────────────────
#
# Defect closed here: ``MaintenanceCapability`` is a public frozen dataclass, so
# anybody could rebuild one with the very same four fields. The gate only asked
# ``valid_for()`` — a duck-typed method — and never asked whether the instance
# was ever issued. Measured before the fix: reconstructed copy, Mock(valid_for)
# and an unissued subclass were all AUTHORISED, and a forged capability produced
# an actual canonical write (426 706 B on a temporary sink).
#
# The property under test: equality by fields does NOT imply authority. A
# dataclass copy is ``==`` and shares the ``hash()`` of the authentic instance,
# so the gate cannot rely on either: it must rely on instance identity.

class _DuckTyped:
    """Not a MaintenanceCapability at all — only a duck-typed valid_for()."""

    def valid_for(self, artifact):
        return True


class _NoValidFor:
    """No valid_for() method: the old gate raised AttributeError on this."""


@dataclass(frozen=True)
class _UnissuedSubclass(MaintenanceCapability):
    """A subclass that was never issued by maintenance_write()."""

    def valid_for(self, artifact):
        return True


def _authorize(capability):
    return authorize_canonical_write(
        force=True, capability=capability, writer="core.state_manager")


def _fields_of(cap):
    return dataclasses.asdict(cap)


def _rebuild(cap, **overrides):
    data = _fields_of(cap)
    data.update(overrides)
    return MaintenanceCapability(**data)


# RED 1 — the essential property: equal by fields, different authority.

def test_reconstructed_capability_is_refused_though_equal_to_the_authentic_one():
    set_maintenance_mode(True)
    with maintenance_admin("forgery: equality probe") as auth:
        forged = _rebuild(auth)
        # The forged copy is indistinguishable from the authentic one by value.
        assert auth == forged, "dataclass equality is field-based, by design"
        assert hash(auth) == hash(forged), "hash is field-based too, by design"
        assert auth is not forged
        assert forged.valid_for(CANONICAL_ARTIFACT) is True

        allowed_auth, reason_auth = _authorize(auth)
        allowed_forged, reason_forged = _authorize(forged)

    assert allowed_auth is True, "an issued capability must stay authorised"
    assert reason_auth == "authorized_maintenance_capability"
    assert allowed_forged is False, (
        "an equal-by-fields copy must NOT inherit authority; got "
        f"{reason_forged}"
    )
    assert reason_forged == "capability_not_issued"


# RED 2/3/4 — duck typing, mocks and unissued subclasses.

@pytest.mark.parametrize("factory", [
    pytest.param(lambda: _DuckTyped(), id="duck_typed_valid_for"),
    pytest.param(lambda: _NoValidFor(), id="object_without_valid_for"),
    pytest.param(
        lambda: mock.Mock(**{"valid_for.return_value": True}),
        id="mock_valid_for_true"),
    pytest.param(
        lambda: _UnissuedSubclass(purpose="forged", artifact=CANONICAL_ARTIFACT,
                                 writer="core.state_manager", issued_at=0.0),
        id="unissued_subclass"),
    pytest.param(
        lambda: _UnissuedSubclass(purpose="other", artifact=CANONICAL_ARTIFACT,
                                 writer="core.state_manager",
                                 issued_at=time.time()),
        id="unissued_subclass_other_fields"),
])
def test_capability_that_was_never_issued_is_refused(factory):
    set_maintenance_mode(True)
    with maintenance_admin("forgery: type probes") as auth:
        candidate = factory()
        allowed, reason = _authorize(candidate)
        # Self-validating precondition: the real capability IS authorised, so a
        # refusal below is attributable to the candidate, not to the gate.
        assert _authorize(auth)[0] is True
    assert allowed is False, f"{type(candidate).__name__} must be refused"
    assert reason in {"capability_not_a_maintenance_capability",
                      "capability_not_issued"}


# RED 5 — altered fields, each of them individually.

@pytest.mark.parametrize("overrides", [
    {"writer": "evil_writer"},
    {"issued_at": 0.0},
    {"issued_at": time.time() + 315_360_000.0},
    {"purpose": "legit operator flush"},
], ids=["writer", "timestamp_zero", "timestamp_future", "purpose"])
def test_capability_with_altered_fields_is_refused(overrides):
    set_maintenance_mode(True)
    with maintenance_admin("forgery: altered fields") as auth:
        forged = _rebuild(auth, **overrides)
        assert forged.artifact == CANONICAL_ARTIFACT, (
            "only the altered field may differ; scope stays the canonical one"
        )
        allowed, reason = _authorize(forged)
    assert allowed is False, f"{overrides} must not confer authority"
    assert reason == "capability_not_issued"


# The property, stated explicitly over many field combinations.

def test_property_same_fields_never_imply_authority():
    """``cap_a == cap_b`` does NOT imply ``authorised(cap_b)``.

    This is the essential property of the finding: the dataclass compares by
    value, so authority has to come from somewhere else entirely.
    """
    set_maintenance_mode(True)
    with maintenance_admin("forgery: property") as auth:
        assert _authorize(auth)[0] is True
        for writer in ("core.state_manager", "evil_writer", "", "persistence"):
            for issued_at in (0.0, auth.issued_at, auth.issued_at + 1.0, -1.0):
                for purpose in ("", "operator flush", auth.purpose):
                    twin = MaintenanceCapability(
                        purpose=purpose, artifact=CANONICAL_ARTIFACT,
                        writer=writer, issued_at=issued_at)
                    allowed, reason = _authorize(twin)
                    assert allowed is False, (
                        f"twin{_fields_of(twin)} was authorised: {reason}"
                    )
                    assert reason == "capability_not_issued"


# R5 — an issued capability keeps working, and stays reusable.

def test_issued_capability_stays_authorised_and_reusable():
    set_maintenance_mode(True)
    with maintenance_admin("forgery: authentic must keep working") as auth:
        first = _authorize(auth)
        second = _authorize(auth)
    assert first == (True, "authorized_maintenance_capability")
    assert second == first, "a capability is reusable, not single-use"
    # ... and it is still valid after the issuing context has exited.
    assert _authorize(auth)[0] is True


def test_registry_reclaims_dead_instances():
    """White-box: the registry must not grow without bound, nor leak authority.

    ``maintenance_write`` registers an instance that also lands in the audit
    trace, so a traced capability stays alive (and stays reusable) for as long as
    the trace holds it. Reclamation is what protects the registry when that is
    not the case, and what prevents a recycled ``id()`` from inheriting a dead
    capability's authority.
    """
    from core import maintenance as leaf

    before = leaf.issued_capability_count()
    orphan = MaintenanceCapability(
        purpose="white-box: unreferenced issuance",
        artifact=CANONICAL_ARTIFACT, writer="core.state_manager", issued_at=1.0)
    leaf._register_issued(orphan)
    assert leaf.issued_capability_count() == before + 1

    del orphan
    assert leaf.issued_capability_count() == before, (
        "a reclaimed instance must not keep a registry entry"
    )


# The write-level proof: no forged capability may reach the sink.

def test_forged_capability_never_reaches_the_canonical_sink(isolated_state_path):
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    before = _sha(isolated_state_path)
    marker_before = _payload_marker(isolated_state_path)
    _mutate(gs)
    with maintenance_admin("forgery: sink probe") as auth:
        forged = _rebuild(auth)
        assert _authorize(forged)[0] is False
        gs.persist(force=True, capability=forged)
        gs.flush(timeout=30)
    assert _sha(isolated_state_path) == before, (
        "a forged capability must not change a single byte on disk"
    )
    assert _payload_marker(isolated_state_path) == marker_before


def test_authentic_capability_reaches_the_canonical_sink(isolated_state_path):
    """Control for the negative test above: the sink is reachable in principle."""
    gs = _fresh_state()
    gs.persist(force=True)
    gs.flush(timeout=30)
    set_maintenance_mode(True)

    before = _sha(isolated_state_path)
    marker_before = _payload_marker(isolated_state_path)
    _mutate(gs)
    with maintenance_admin("forgery: sink control") as auth:
        gs.persist(force=True, capability=auth)
        gs.flush(timeout=30)
    assert _sha(isolated_state_path) != before
    assert _payload_marker(isolated_state_path) == marker_before + 1
