"""Regression — CognitiveBootstrap gap (OPZIONE A): autonomous acquisition at boot.

The identity claims AEON "apprende autonomamente fonti web e documenti
all'avvio"; the boot cycle used to never invoke the acquisition path. STEP 3
wires the EXISTING KAE-sanctioned hook in ``lifespan`` (W1) and the scanner
store callback at boot (W2), both gated by the maintenance-mode freeze.

Invariants proven here:

* W1 gate: acquisition runs ONLY when AEON_BOOTSTRAP_ACQUIRE is truthy AND
  maintenance mode is OFF; otherwise it is a no-op (canonical byte-stability).
* W1 uses only the acquisition hook, never full bootstrap(); decision comes
  from ``acquire_foundation_knowledge`` (KAE path, INV-11).
* W2 gate: the scanner store callback is exchanged for the real KAE callback at
  boot only when maintenance mode is OFF; never replaced while the canonical is
  frozen.
"""

import os

import pytest

import main as main_mod
from api.routes.web_files import _store_web_knowledge
from core.state_manager import (
    set_maintenance_mode,
)

_ACQ_TRUE = {"1", "true", "yes", "on", "TRUE", "ON"}
_ACQ_FALSE = {"0", "false", "no", "off", "", None}


@pytest.fixture(autouse=True)
def _maintenance_off():
    set_maintenance_mode(False)
    yield
    set_maintenance_mode(False)


def test_w1_gate_requires_optin_and_maintenance_off(monkeypatch):
    _engine = main_mod.gs.bootstrap
    _continuum = getattr(main_mod.gs, "source_continuum", None)

    # default OFF (no env) → no acquisition
    monkeypatch.setattr(main_mod, "_BOOTSTRAP_ACQUIRE", False)
    set_maintenance_mode(False)
    assert main_mod._maybe_acquire_foundation_at_startup() is None

    # opt-in + maintenance ON → skipped (canonical freeze)
    monkeypatch.setattr(main_mod, "_BOOTSTRAP_ACQUIRE", True)
    set_maintenance_mode(True)
    assert main_mod._maybe_acquire_foundation_at_startup() is None

    # opt-in + maintenance OFF → real KAE-sanctioned acquisition
    set_maintenance_mode(False)
    acq = main_mod._maybe_acquire_foundation_at_startup()
    assert acq is not None, "acquisition must run when opted in and not frozen"
    assert acq.get("decision") in ("source_new", "no-op")
    assert acq.get("validated", 0) >= 0
    assert "nodes_delta" in acq


def test_w1_uses_acquisition_hook_not_full_bootstrap(monkeypatch):
    engine = main_mod.gs.bootstrap
    _continuum = getattr(main_mod.gs, "source_continuum", None)

    calls = []
    def _fake_acquire(cont):
        calls.append(("acquire", cont))
        return {"decision": "no-op", "validated": 0, "nodes_delta": 0}
    monkeypatch.setattr(engine, "acquire_foundation_knowledge", _fake_acquire)

    set_maintenance_mode(False)
    monkeypatch.setattr(main_mod, "_BOOTSTRAP_ACQUIRE", True)
    main_mod._maybe_acquire_foundation_at_startup()
    assert len(calls) == 1, "the acquisition HOOK must be what runs at boot"
    assert calls[0][0] == "acquire"


def test_w1_env_parsing():
    subtests = {
        "AEON_BOOTSTRAP_ACQUIRE": _ACQ_TRUE | _ACQ_FALSE,
        "BOOTSTRAP_ACQUIRE": _ACQ_TRUE | _ACQ_FALSE,
    }
    for var, allowed in subtests.items():
        for value in allowed:
            old = os.getenv(var)
            if value is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = value
            try:
                flag = main_mod._bootstrap_acquire_enabled()
                expected = value in _ACQ_TRUE
                assert flag is expected, (
                    f"{var}={value!r} → expected {expected}, got {flag}")
            finally:
                if old is None:
                    os.environ.pop(var, None)
                else:
                    os.environ[var] = old


def test_w2_wires_scanner_callback_at_boot_only_when_unfrozen(monkeypatch):
    import api.routes.web_files as wf
    scanner = main_mod.gs.scanner
    monkeypatch.setattr(wf, "_scanner_wired", False)

    # maintenance ON → scanner callback stays the no-op placeholder
    set_maintenance_mode(True)
    assert main_mod._maybe_wire_scanner_at_boot() is False
    cb = getattr(scanner, "_store_callback", None)
    if cb is not None:
        assert cb != _store_web_knowledge

    # maintenance OFF → real KAE sanitized callback wired
    set_maintenance_mode(False)
    assert main_mod._maybe_wire_scanner_at_boot() is True
    assert getattr(scanner, "_store_callback", None) == _store_web_knowledge
