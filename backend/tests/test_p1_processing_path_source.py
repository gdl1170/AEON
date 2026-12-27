"""P1 provenance: what class of producer is ``transparency.processing_path``?

FASE 4 of Runtime Launch Governance. The governance register recorded that a
cold-boot isolated runtime emitted ``processing_path: None`` while the live
server emitted ``knowledge_graph``. That record had no cause attached, so this
module measures the candidate producers instead of assuming one:

  (A) persisted      — restored from the canonical          -> 0 occurrences in the blob
  (B) derived        — computed per request from the evidence actually used
  (C) initialised    — a runtime default that survives      -> no such default
  (D) runtime-only   — never written back to the canonical

Measured classification: **(B) derived + (D) runtime-only**, produced by
``core.synthesis_orchestrator.SynthesisOrchestrator._determine_processing_path``
with the ``kg_as_origin`` override. There is no persisted producer, and no
runtime default, so a missing value cannot be "an uninitialised field restored
as None" — which is what the old record assumed.

What this pins, in two boots:

* **restored boot** (the certified blob) — ``knowledge_graph``, external_sources 4,
  the exact P1 contract (re-measured on the 2026-12-17 recertified canonical
  ``6d73bc9c…``; the pinned 1 came from an older blob);
* **cold boot** (no blob at all) — ``neural_only``, external_sources 0. Declaring
  ``knowledge_graph`` with an empty graph would be a lie; declaring *nothing*
  would be the regression this epic removes.

Both must return HTTP 200 with a populated ``transparency.processing_path``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(BACKEND, "tests", "p1_path_probe.py")
LIVE_CANONICAL = os.path.join(BACKEND, "state.json")


def _run_probe(mode: str, timeout: int = 900):
    """Boot AEON on an isolated copy/absent canonical and measure the field."""
    env = dict(os.environ, AEON_ALLOW_DEV_BYPASS="1")
    out = subprocess.run(
        [sys.executable, PROBE, LIVE_CANONICAL, mode, "authorised"],
        capture_output=True, text=True, timeout=timeout, env=env, cwd=BACKEND)
    lines = [l for l in out.stdout.splitlines() if l.startswith("P1_PATH_JSON=")]
    assert lines, f"probe produced no measurement (rc={out.returncode}):\n" \
                  f"{out.stdout[-1500:]}\n{out.stderr[-1500:]}"
    return json.loads(lines[-1][len("P1_PATH_JSON="):])


@pytest.fixture(scope="module")
def restored_boot():
    return _run_probe("copy")


@pytest.fixture(scope="module")
def cold_boot():
    return _run_probe("absent")


def test_measurement_was_taken_on_an_isolated_canonical(restored_boot):
    """No measurement may be taken against the live blob."""
    assert restored_boot["save_path_is_isolated"] is True


def test_processing_path_is_never_persisted(restored_boot):
    """Producer class (A) is ruled out by measurement, not by reading code."""
    assert restored_boot["processing_path_in_blob_bytes"] == 0


def test_restored_boot_reproduces_the_certified_p1_contract(restored_boot):
    assert restored_boot["status_code"] == 200
    assert restored_boot["response_mode"] == "domain_knowledge"
    assert restored_boot["processing_path_transparency"] == "knowledge_graph"
    # Re-measured on the certified canonical 6d73bc9cc235f27a… (2026-12-17):
    # the concept in the probe carries 4 registered sources.
    assert restored_boot["external_sources"] == 4


def test_cold_boot_still_populates_the_field_honestly(cold_boot):
    """The regression this epic removes was ``None`` — not a wrong value.

    With no knowledge graph there is nothing to attribute, so ``neural_only``
    with ``external_sources: 0`` is the truthful answer; the failure mode to
    guard is an absent/None field.
    """
    assert cold_boot["status_code"] == 200
    assert cold_boot["processing_path_transparency"] == "neural_only"
    assert cold_boot["external_sources"] == 0
    assert cold_boot["response_mode"] == "no_knowledge"


def test_the_value_is_derived_per_request_not_a_snapshot(restored_boot, cold_boot):
    """Same question, different boot state, different value -> derived, not stored."""
    assert (restored_boot["processing_path_transparency"]
            != cold_boot["processing_path_transparency"])
    assert restored_boot["question"] == cold_boot["question"]


def test_the_producer_is_the_synthesis_orchestrator():
    """Pin the named producer so a rename cannot silently change the class."""
    source = os.path.join(BACKEND, "core", "synthesis_orchestrator.py")
    with open(source, encoding="utf-8") as fh:
        text = fh.read()
    assert "def _determine_processing_path" in text
    assert 'processing_path = "knowledge_graph"' in text
    assert "self._determine_processing_path(evidence_list, web_results)" in text


def test_an_invalid_blob_is_refused_rather_than_degraded():
    """M7 fail-closed: a present-but-invalid canonical aborts the boot.

    This is the configuration that made the old P1 record unreproducible: an
    *empty* ``{}`` file is corrupt, not absent, so the boot is refused instead of
    silently answering as if the system had no memory. Distinct from cold boot.
    """
    out = subprocess.run(
        [sys.executable, PROBE, LIVE_CANONICAL, "empty", "authorised"],
        capture_output=True, text=True, timeout=900,
        env=dict(os.environ, AEON_ALLOW_DEV_BYPASS="1"), cwd=BACKEND)
    assert out.returncode != 0
    assert not [l for l in out.stdout.splitlines() if l.startswith("P1_PATH_JSON=")]
    assert "StateSchemaInvalid" in out.stderr or "RECOVERY_REQUIRED" in out.stderr
