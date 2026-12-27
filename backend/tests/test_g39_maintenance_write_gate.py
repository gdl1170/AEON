"""g39 — maintenance write gating for sidecar state artifacts.

Gap g39: ``acos_state.json`` was written by a raw ``open()`` inside
``ACOS.save_state()``. The canonical blob is frozen by maintenance mode at the
single choke-point ``AEONState.persist``, but this sidecar was not, so the live
dev server re-stamped it every save cycle even with ``AEON_MAINTENANCE_MODE=1``.
That unauthorized write is what made the release candidate end with
"85 passed + 1 environmental error" (P1 isolation guard).

The fix routes every governed sidecar write through
``core.state_artifacts.write_state_artifact``, which applies the same
maintenance decision as the canonical gate (``core.maintenance``).
"""

from __future__ import annotations

import ast
import json
import os

import pytest

from core import state_artifacts
from core.state_artifacts import (
    GOVERNED_ARTIFACTS,
    KNOWN_UNMIGRATED_SIDECARS,
    SIDECAR_REGISTRY,
    state_artifact_path,
    write_state_artifact,
)

CORE_DIR = os.path.dirname(os.path.abspath(state_artifacts.__file__))
ARTIFACT = "acos_state.json"


@pytest.fixture(autouse=True)
def _isolated_artifacts(tmp_path, monkeypatch):
    """Never touch backend/data/: resolve the artifact inside tmp_path."""
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ACOS_STATE_PATH", str(tmp_path / ARTIFACT))
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(False)
    yield
    set_maintenance_mode(False)
    state_artifacts.reset_refusal_counts()


def _acos():
    from core.acos.acos import ACOS

    return ACOS()


# ── 1. blocked outside maintenance ────────────────────────────────────────
def test_g39_acos_write_blocked_outside_maintenance():
    """Outside maintenance there is still no sanctioned bypass of the gate.

    Normal mode is the permissive one — the gate must not become a loophole:
    an unauthorized attempt is refused, and no raw path is handed out for a
    non-governed artifact.
    """
    from core.maintenance import maintenance_mode

    assert maintenance_mode() is False, "precondition: NORMAL mode"

    # An ungoverned artifact cannot be written through the gate.
    outcome = write_state_artifact("evil_bypass.json", {"x": 1})
    assert outcome.written is False
    assert outcome.reason == "unregistered_artifact"
    assert not os.path.exists(str(tmp_path_of("evil_bypass.json")))

    # No raw write path is exposed for a non-governed artifact.
    with pytest.raises(KeyError):
        state_artifact_path("evil_bypass.json")

    # The canonical blob belongs exclusively to AEONState.persist.
    canonical = write_state_artifact("state.json", {"x": 1})
    assert canonical.written is False
    assert canonical.reason == "canonical_reserved"

    # Its recovery family is reserved too.
    for name in ("state.json.bak", "state.json.manifest", "state.json.journal"):
        assert write_state_artifact(name, {"x": 1}).reason == "canonical_reserved"


def tmp_path_of(name: str) -> str:
    return os.path.join(os.environ["AEON_DATA_DIR"], name)


# ── 2. allowed in maintenance (authorized write) ──────────────────────────
def test_g39_acos_write_allowed_in_maintenance():
    """In maintenance an AUTHORIZED write (force=True) is still possible.

    Maintenance freezes the artifact, but it must not make the system
    unwritable: the explicit administrative write path keeps working.
    """
    from core.maintenance import maintenance_mode, set_maintenance_mode

    set_maintenance_mode(True)
    assert maintenance_mode() is True, "precondition: MAINTENANCE mode"

    # The writer is identified from the call stack, so a test that exercises the
    # gate explicitly declares the writer it stands in for.
    with state_artifacts._test_caller_override("core.acos.acos"):
        # Non-forced autosave is refused while frozen.
        refused = write_state_artifact(ARTIFACT, {"genome": "seed"})
        assert refused.written is False
        assert refused.reason == "maintenance_freeze"

        # Authorized (forced) administrative write goes through.
        ok = write_state_artifact(ARTIFACT, {"genome": "admin-flush"}, force=True)
        assert ok.written is True
        assert ok.reason == "ok"
        assert json.loads(open(ok.path, encoding="utf-8").read()) == {"genome": "admin-flush"}


def test_g39_force_is_not_a_generic_escape():
    """``force=True`` is an administrative override, not a hidden bypass.

    Only the writers the manifest declares as maintenance writers may force a
    write while the artifact is frozen: any other authorised writer is refused.
    """
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(True)
    # Self-correction is a legitimate writer, but not a maintenance writer.
    with state_artifacts._test_caller_override("core.self_correction"):
        assert write_state_artifact("self_correction.json", {"a": 1}).reason == \
            "maintenance_freeze"
        forced = write_state_artifact("self_correction.json", {"a": 1}, force=True)
        assert forced.written is False
        assert forced.reason == "force_not_authorized"
    assert state_artifacts.refusal_counts().get("force_not_authorized", 0) >= 1


# ── 3. no bypass writer ───────────────────────────────────────────────────
def _write_sites(tree: ast.AST):
    """Yield (lineno, mode) for every file-opening call in a module."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = None
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name != "open":
            continue
        mode = "r"
        if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
            mode = node.args[1].value
        for kw in node.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                mode = kw.value.value
        yield node.lineno, mode


def test_g39_no_bypass_writer():
    """No module writes a governed artifact behind the gate's back.

    The governance claim is only meaningful if the gate is the *only* write
    path. Proven statically over all of ``core/`` (and asserted dynamically on
    the live writer).
    """
    gate = os.path.abspath(state_artifacts.__file__)
    offenders = []

    for root, _dirs, files in os.walk(CORE_DIR):
        if "__pycache__" in root:
            continue
        for fname in files:
            if not fname.endswith(".py"):
                continue
            path = os.path.join(root, fname)
            if os.path.abspath(path) == gate:
                continue  # the gate itself is the sanctioned writer
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            if ARTIFACT not in source:
                continue
            for lineno, mode in _write_sites(ast.parse(source, path)):
                if any(m in str(mode) for m in ("w", "a", "+")):
                    offenders.append(f"{os.path.relpath(path, CORE_DIR)}:{lineno}")

    assert not offenders, (
        "governance bypass: direct write of a governed artifact outside "
        f"core/state_artifacts.py -> {offenders}"
    )

    # The live writer is the gate: ACOS performs no write-mode open() at all.
    acos = _acos()
    assert not hasattr(acos, "write_raw"), "ACOS must not expose a raw writer"
    acos_path = os.path.join(CORE_DIR, "acos", "acos.py")
    with open(acos_path, encoding="utf-8") as fh:
        acos_writes = [
            lineno
            for lineno, mode in _write_sites(ast.parse(fh.read(), acos_path))
            if any(m in str(mode) for m in ("w", "a", "+"))
        ]
    assert not acos_writes, f"ACOS still writes directly at lines {acos_writes}"

    # The un-migrated sidecar debt is declared, not forgotten: it is closed only
    # once every classified writer routes through the gate.
    assert KNOWN_UNMIGRATED_SIDECARS == (), (
        "every classified sidecar writer must be migrated before the debt closes")
    for migrated in ("telemetry_cache.json", "self_correction.json", "users.json"):
        assert migrated not in KNOWN_UNMIGRATED_SIDECARS
        assert migrated in SIDECAR_REGISTRY, migrated
    # The rebuildable cache is registered but deliberately outside the frozen
    # set: a stale metrics cache must not freeze the refusal counters.
    assert "telemetry_cache.json" not in GOVERNED_ARTIFACTS


# ── regression: the exact g39 symptom (byte-stability under maintenance) ──
def test_g39_acos_state_byte_stable_under_maintenance():
    """The release-candidate symptom: a save cycle must not restamp the file."""
    from core.maintenance import set_maintenance_mode

    acos = _acos()
    assert acos.save_state() is True
    path = state_artifact_path(ARTIFACT)
    before = open(path, "rb").read()
    stat_before = os.stat(path).st_mtime_ns

    set_maintenance_mode(True)
    for _ in range(5):  # simulate repeated autosave cycles of the live server
        assert acos.save_state() is False

    assert open(path, "rb").read() == before, "content changed under maintenance"
    assert os.stat(path).st_mtime_ns == stat_before, "file re-stamped under maintenance"
    assert state_artifacts.refusal_counts().get("maintenance_freeze", 0) >= 5


def test_g39_acos_state_written_in_normal_mode():
    """Sanity: the gate must not disable normal runtime persistence."""
    acos = _acos()
    assert acos.save_state() is True
    path = state_artifact_path(ARTIFACT)
    assert os.path.exists(path)
    payload = json.loads(open(path, encoding="utf-8").read())
    assert "genome" in payload and "saved_at" in payload
