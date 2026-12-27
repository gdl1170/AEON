"""F-09 — canonical governance: status/verify, live-canonical optics, launchers.

The canonical blob is written by a live dev runtime; the default test suite
must therefore be deterministic without reading it as an oracle. These tests
pin the governance contract:

* ``scripts/canonical_status.py`` reports the live hash against the certified
  registry and the test pins, and ``verify`` fails non-zero on drift;
* live-canonical tests carry the ``live_canonical`` marker and are skipped
  unless ``AEON_VERIFY_LIVE_CANONICAL=1`` is explicitly set;
* the session isolation guard still fails on any in-process write, while an
  external writer is blocking only when live-canonical verification is on;
* the Makefile dev/start launchers default to read-only (writer only explicit).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from scripts import canonical_status as cs


def _conftest():
    wanted = os.path.join("tests", "conftest.py")
    for _name, mod in list(sys.modules.items()):
        path = getattr(mod, "__file__", None)
        if path and os.path.normpath(path).endswith(os.path.normpath(wanted)):
            return mod
    raise RuntimeError("tests/conftest.py not loaded by pytest")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_governance(tmp_path: Path, state_text: str = "canonical-v1",
                      manifest_text: str = "manifest-v1",
                      pin_state: str | None = None) -> dict:
    state = tmp_path / "state.json"
    manifest = tmp_path / "state.json.manifest"
    registry = tmp_path / ".audit_p0_hashes.json"
    pins = tmp_path / "test_pins.py"
    state.write_text(state_text)
    manifest.write_text(manifest_text)
    state_sha = _sha(state)
    manifest_sha = _sha(manifest)
    pin_state = pin_state or state_sha
    registry.write_text(json.dumps({
        "_p0_state": state_sha,
        "backend/state.json": state_sha,
    }))
    pins.write_text(
        f'CERTIFIED_STATE = "{pin_state}"\n'
        f'CERTIFIED_MANIFEST = "{manifest_sha}"\n'
        'PINNED_CANONICAL_SHA256 = (\n'
        '    # 30a ri-cert (comment with paren)\n'
        f'    "{pin_state}"\n'
        ')\n'
    )
    return {
        "state": state, "manifest": manifest,
        "registry": registry, "pins": pins,
        "state_sha": state_sha, "manifest_sha": manifest_sha,
        "pin_state": pin_state,
    }


def _args(paths: dict) -> list[str]:
    return [
        "--state", str(paths["state"]),
        "--manifest", str(paths["manifest"]),
        "--registry", str(paths["registry"]),
        "--pins", str(paths["pins"]),
    ]


# ── canonical_status: report and verify ────────────────────────────────────

def test_status_report_matches_certified_blob_and_verify_passes(tmp_path):
    p = _write_governance(tmp_path)
    report = cs.status_report(
        state_path=str(p["state"]), manifest_path=str(p["manifest"]),
        registry_path=str(p["registry"]), pins_path=str(p["pins"]),
    )
    assert report["state"]["sha256"] == p["state_sha"]
    assert report["certified_sha256"] == p["state_sha"]
    assert report["drift"] is False
    assert report["manifest"]["matches"] is True
    assert report["pins"] and all(pin["matches_current"] for pin in report["pins"])
    constants = {pin["constant"] for pin in report["pins"]}
    assert constants == {
        "CERTIFIED_STATE", "CERTIFIED_MANIFEST", "PINNED_CANONICAL_SHA256"}
    ok, reasons = cs.verify(report)
    assert ok is True and reasons == []
    assert cs.main(_args(p) + ["verify"]) == 0


def test_status_reports_drift_and_verify_fails_nonzero(tmp_path):
    p = _write_governance(tmp_path)
    p["state"].write_text("canonical-v2-mutated")
    report = cs.status_report(
        state_path=str(p["state"]), manifest_path=str(p["manifest"]),
        registry_path=str(p["registry"]), pins_path=str(p["pins"]),
    )
    assert report["drift"] is True
    assert report["state"]["sha256"] != report["certified_sha256"]
    ok, reasons = cs.verify(report)
    assert ok is False
    assert any("drift" in r.lower() for r in reasons)
    assert cs.main(_args(p) + ["verify"]) == 1
    assert cs.main(_args(p) + ["status"]) == 0


def test_status_reports_manifest_mismatch_and_stale_pin(tmp_path):
    p = _write_governance(tmp_path)
    p["manifest"].write_text("manifest-v2-mutated")
    p["pins"].write_text(
        'CERTIFIED_STATE = "' + "0" * 64 + '"\n'
        f'CERTIFIED_MANIFEST = "{p["manifest_sha"]}"\n'
    )
    report = cs.status_report(
        state_path=str(p["state"]), manifest_path=str(p["manifest"]),
        registry_path=str(p["registry"]), pins_path=str(p["pins"]),
    )
    assert report["manifest"]["matches"] is False
    assert report["drift"] is False
    stale = [pin for pin in report["pins"] if not pin["matches_current"]]
    assert stale and stale[0]["constant"] == "CERTIFIED_STATE"
    ok, reasons = cs.verify(report)
    assert ok is False
    assert any("manifest" in r.lower() for r in reasons)


def test_status_json_cli_is_machine_readable(tmp_path, capsys):
    p = _write_governance(tmp_path)
    assert cs.main(_args(p) + ["status", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["schema"] == "aeon-canonical-status/1"
    assert out["drift"] is False


# ── live_canonical optics and guard policy ──────────────────────────────────

class _FakeItem:
    nodeid = "tests/test_fake.py::test_fake"

    def __init__(self, marked: bool):
        self._marked = marked
        self.added = []

    def get_closest_marker(self, name):
        if name == "live_canonical" and self._marked:
            return object()
        return None

    def add_marker(self, marker):
        self.added.append(marker)


def test_live_canonical_tests_are_skipped_unless_explicitly_enabled(monkeypatch):
    cf = _conftest()
    marked, plain = _FakeItem(True), _FakeItem(False)

    monkeypatch.delenv(cf.LIVE_CANONICAL_ENV, raising=False)
    cf.pytest_collection_modifyitems(None, [marked, plain])
    assert marked.added and marked.added[0].name == "skip"
    assert plain.added == []

    monkeypatch.setenv(cf.LIVE_CANONICAL_ENV, "1")
    marked2 = _FakeItem(True)
    cf.pytest_collection_modifyitems(None, [marked2])
    assert marked2.added == []


def test_guard_blocks_in_process_writes_always_and_external_only_when_verified():
    cf = _conftest()
    ext = cf.PersistenceFinding(
        path="/x/state.json", cause=cf.CAUSE_EXTERNAL_WRITER, evidence=())
    inproc = cf.PersistenceFinding(
        path="/x/state.json", cause=cf.CAUSE_IN_PROCESS_TEST_WRITE,
        evidence=("event",))

    default = cf.select_blocking_findings([ext, inproc], require_live_canonical=False)
    assert list(default) == [inproc]

    verified = cf.select_blocking_findings([ext, inproc], require_live_canonical=True)
    assert list(verified) == [ext, inproc]


# ── Makefile launcher default ───────────────────────────────────────────────

def _make_dry(target: str, env_overrides: dict, extra: list[str] | None = None):
    repo = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    for key in ("AEON_PERSISTENCE_POLICY", "READ_ONLY", "PERSIST"):
        env.pop(key, None)
    env.update(env_overrides)
    return subprocess.run(
        ["make", "-s", "-n", target, *(extra or [])],
        cwd=str(repo), env=env, capture_output=True, text=True, timeout=60,
    )


def test_makefile_dev_and_start_default_read_only():
    for target in ("dev-backend", "start-backend"):
        out = _make_dry(target, {})
        assert out.returncode == 0, out.stderr
        assert "AEON_PERSISTENCE_POLICY=read_only" in out.stdout, out.stdout


def test_makefile_explicit_writer_requires_request():
    out = _make_dry("dev-backend", {"AEON_PERSISTENCE_POLICY": "authorised"})
    assert out.returncode == 0 and "AEON_PERSISTENCE_POLICY=authorised" in out.stdout
    out = _make_dry("dev-backend", {}, extra=["PERSIST=1"])
    assert out.returncode == 0 and "AEON_PERSISTENCE_POLICY=authorised" in out.stdout
    out = _make_dry("dev-backend", {"READ_ONLY": "1"}, extra=["PERSIST=1"])
    assert out.returncode == 0 and "AEON_PERSISTENCE_POLICY=read_only" in out.stdout
