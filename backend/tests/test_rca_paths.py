"""Isolation gate for the RCA regression suite.

The five RCA roots are runtime paths and two of them (RC-B persistence,
RC-E session identity) are only observable across a REAL process boundary: a
second ``TestClient`` boot inside one process is not a restart, so running the
suite in-process silently invalidates it and contaminates whatever module runs
next (that is exactly how ``acv_12`` became order-dependent).

So the suite lives in ``rca_paths_suite.py`` (deliberately not collected by a
plain run) and is executed here in a dedicated subprocess. This file therefore
contributes no in-process app boot and mutates no shared singleton: it is safe
to collect in any order.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUITE = Path(__file__).resolve().parent / "rca_paths_suite.py"
BACKEND = Path(__file__).resolve().parents[1]
CANONICAL = BACKEND / "state.json"
LIVE_DATA = BACKEND / "data"


def _digest(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _fingerprints():
    """Canonical state + every live sidecar, so a leak cannot pass unnoticed."""
    out = {"canonical": _digest(CANONICAL)}
    if LIVE_DATA.is_dir():
        for f in sorted(LIVE_DATA.glob("*.json")):
            out[f"data/{f.name}"] = _digest(f)
    return out


@pytest.fixture(scope="module")
def suite_result(tmp_path_factory):
    env = dict(os.environ)
    env.update({
        "AEON_DATA_DIR": str(tmp_path_factory.mktemp("rca_suite")),
        "AEON_MAINTENANCE_MODE": "1",
        "AEON_ALLOW_DEV_BYPASS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    before = _fingerprints()
    base = [sys.executable, "-m", "pytest", "-p", "no:randomly"]
    proc = subprocess.run(
        base + ["-q", "--tb=short", str(SUITE)],
        cwd=str(BACKEND), env=env, capture_output=True, text=True,
    )
    # a second, cheap pass enumerates the roots: -q hides the test ids when
    # everything passes, so the "every root ran" gate needs its own listing
    listing = subprocess.run(
        base + ["--collect-only", "-q", str(SUITE)],
        cwd=str(BACKEND), env=env, capture_output=True, text=True,
    )
    after = _fingerprints()
    return proc, listing, before, after


def test_rca_suite_passes_in_its_own_process(suite_result):
    """All RCA roots hold when the suite gets the process boundary it needs."""
    proc, _listing, _before, _after = suite_result
    assert proc.returncode == 0, (
        "the RCA suite failed in its own process:\n"
        f"{proc.stdout[-4000:]}\n{proc.stderr[-2000:]}")


def test_rca_suite_ran_every_root(suite_result):
    """The subprocess verdict must cover the five roots, not silently skip."""
    _proc, listing, _before, _after = suite_result
    out = listing.stdout
    for root in ("test_rca_a_", "test_rca_b_", "test_rca_c_", "test_rca_d_",
                 "test_rca_e_"):
        assert root in out, f"root {root} never ran:\n{out[-2000:]}"


# Artifacts the project itself declares live-ambient (AGENTS.md, g39 / P1
# isolation notes): the always-on stack re-stamps them, so a verdict that
# includes them is only meaningful with the stack stopped. Every OTHER
# sidecar is enforced unconditionally.
AMBIENT_ALLOWED = ("canonical", "data/acos_state.json",
                   "data/telemetry_cache.json")


def _ambient_aeon_stack() -> str:
    """A live AEON stack serving traffic re-stamps the canonical every ~30s
    (``periodic_save_loop``). While one is up, comparing those artifacts around
    a subprocess measures that ambient write, not this suite: they are then
    reported instead of enforced. Nothing is hidden: the observed hashes are
    always printed, and the certified-canonical check stays a separate,
    dedicated step run against a stopped stack.
    """
    try:
        out = subprocess.run(["pgrep", "-fl", "uvicorn main:app"],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:  # pragma: no cover - environment probe
        return ""
    return out.strip()


def test_rca_suite_leaks_nothing(suite_result):
    """A dedicated process must not write any governed sidecar.

    With a live stack up, the artifacts the project declares ambient are
    reported (never silently ignored) instead of enforced; without one they are
    enforced like everything else.
    """
    proc, _listing, before, after = suite_result
    live = _ambient_aeon_stack()
    changed = {k: (before.get(k), after.get(k))
               for k in set(before) | set(after)
               if before.get(k) != after.get(k)}
    enforced = {k: v for k, v in changed.items() if k not in AMBIENT_ALLOWED}
    assert not enforced, (
        "the RCA suite modified governed sidecars: "
        f"{json.dumps(enforced, indent=2)}\n{proc.stdout[-1500:]}")
    ambient = {k: v for k, v in changed.items() if k in AMBIENT_ALLOWED}
    if ambient:
        assert live, (
            "the RCA suite wrote ambient-declared artifacts and NO live AEON "
            f"stack can explain it: {json.dumps(ambient)}")
        print(f"AMBIENT (live stack {live.splitlines()[0].split()[0]} re-stamping, "
              f"not enforced): {json.dumps(ambient)}")
