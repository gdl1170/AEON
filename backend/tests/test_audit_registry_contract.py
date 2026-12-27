"""Contract test for the canonical path-map in .audit_p0_hashes.json.

RED against the ambiguous state that existed before this epic:
`_p0_state = 527ea309` while the active path-map pinned `ffbce5f9`, so two
implicit authorities disagreed and nothing in the codebase consumed either.

These tests assert the semantic contract, not string equality of an arbitrary
key: they check that the path-map carries exactly one authority, that it agrees
with `_p0_state`, that a pin is distinguishable from a fingerprint, and that
every previously certified canonical is still recoverable as history.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.audit_registry_contract import (  # noqa: E402
    AUTHORITATIVE_KEY,
    CANONICAL_PATH_KEY,
    classify,
    classify_value,
    load_registry,
    retention,
    superseded_keys,
)

# The blob certified by the 32a re-cert (2026-12-19), recorded in
# _recert_2026-12-19_recert. Void intermediates 8caf1639 and c009c846 are
# documented there; the 31a blob 6d73bc9c is retained as history in
# _p0_state_superseded_2026-12-19_recert.
CURRENT_CERTIFIED = "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
# 30a authority (historical source recovery, 2026-11-07), superseded by the
# F-09 re-cert and retained in _p0_state_superseded_2026-12-17_f09_recert.
SUPERSEDED_30TH = "99b2f6a9d4012fbe51de2181220ffd212e0be376ce14e50c756f2cc3faf8ba3a"
# 29a authority (O3 requeue + O6 retire, 2026-10-28), superseded by the 30a
# ri-cert and retained in _p0_state_superseded_2026-11-07_source_recovery.
SUPERSEDED_29TH = "1105ec3d195a8ec41bc2dee209dc44979fad096ab981402726918db0d343ad36"
# 27th authority (O1-declare, 2026-10-27), superseded by the 29a ri-cert (O3/O6,
# 2026-10-28) and retained in _p0_state_superseded_2026-10-28_o3_o6.
SUPERSEDED_27TH = "7bb55c357d8ae10784432c21d6980f220a2ec65a0569d57ff4e39733384e6655"
# 26th authority (Domain F, 2026-10-06), superseded by the 27th ri-cert
# (O1-declare, 2026-10-27) and retained in _p0_state_superseded_2026-10-27_o1_stamp.
SUPERSEDED_26TH = "b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e"
# 22nd authority, superseded by the 26th ri-cert (Domain F, 2026-10-06) and
# retained in _p0_state_superseded_2026-10-06_recertF.
SUPERSEDED_22ND = "527ea30967fefc0b5094e9ee40fdfde3ba063231e8eaee10fa6276fbca3cb02c"
SUPERSEDED_19TH = "ffbce5f9ab36068f774bf18f275b6b4e6e3263536bedc3adea9e69d798e27200"


@pytest.fixture(scope="module")
def registry() -> dict:
    return load_registry()


def test_registry_is_parseable_and_declares_an_authority(registry):
    assert AUTHORITATIVE_KEY in registry, "the registry must name the certified canonical"
    assert len(registry[AUTHORITATIVE_KEY]) == 64


def test_canonical_path_map_is_not_ambiguous(registry):
    """The defect this epic closes: two implicit authorities disagreeing."""
    verdict = classify(registry)
    assert verdict.consistent, verdict.detail


def test_path_map_pin_agrees_with_the_authoritative_key(registry):
    """Contract A: the pin is a restatement of `_p0_state`, not an independent fact."""
    verdict = classify(registry)
    assert verdict.pin_kind == "pin", f"expected a bare sha256 pin, got {verdict.pin_kind}"
    assert verdict.pin == verdict.authority


def test_current_certified_authority_is_preserved(registry):
    """e46a674c is the current certified authority (32a re-cert, 2026-12-19)."""
    assert registry[AUTHORITATIVE_KEY] == CURRENT_CERTIFIED
    assert classify(registry).authority == CURRENT_CERTIFIED


def test_30th_authority_is_retained_as_history(registry):
    """99b2f6a9 (30a ri-cert) must stay recoverable after the F-09 re-cert."""
    check = retention(registry, SUPERSEDED_30TH)
    assert check.recoverable and check.via


def test_superseded_authority_is_retained_as_history(registry):
    """A superseded authority keeps its own key; it is never deleted."""
    check = retention(registry, SUPERSEDED_22ND)
    assert check.recoverable, "527ea309 was certified and superseded: keep it"
    assert check.via, "retention must name the key that holds it"


def test_superseded_blob_is_retained_as_history(registry):
    """ffbce5f9 must stay recoverable; dropping it would rewrite history."""
    check = retention(registry, SUPERSEDED_19TH)
    assert check.recoverable, "ffbce5f9 was certified and superseded: it must remain a record"
    assert check.via, "retention must name the keys that hold it"


def test_27th_authority_is_retained_as_history(registry):
    """7bb55c35 (O1-declare ri-cert) must stay recoverable after the 29a ri-cert."""
    check = retention(registry, SUPERSEDED_27TH)
    assert check.recoverable, "7bb55c35 was certified and superseded: keep it"
    assert check.via, "retention must name the key that holds it"


def test_29th_authority_is_retained_as_history(registry):
    """1105ec3d (O3/O6 ri-cert) must stay recoverable after the 30a ri-cert."""
    check = retention(registry, SUPERSEDED_29TH)
    assert check.recoverable, "1105ec3d was certified and superseded: keep it"
    assert check.via, "retention must name the key that holds it"


def test_historical_blobs_live_in_dedicated_keys_not_in_the_path_map(registry):
    """History is keyed explicitly, so the path-map cannot hold a superseded blob."""
    historical = superseded_keys(registry)
    # The digests AGENTS.md records as superseded, each of which must be keyed.
    for digest in (SUPERSEDED_19TH, SUPERSEDED_22ND,
                   "b12262bf3cf3e535ff9d114f81f8073e9f65a845ccf8dbc07e0988d6d7509038",
                   "d8186f681fc9a2e15c03febd191706bb5f419939e07132ed1164694f99c534cb"):
        assert digest in set(historical.values()), (
            f"{digest[:16]} was certified and superseded: it must keep its own key"
        )
    path_map = registry.get(CANONICAL_PATH_KEY)
    if isinstance(path_map, str):
        assert path_map not in set(historical.values()), (
            "the current path-map must not pin a blob that is also recorded as superseded"
        )


def test_a_pin_is_distinguishable_from_a_fingerprint():
    """The registry mixes shapes; only the bare hex string carries authority."""
    assert classify_value("a" * 64) == "pin"
    assert classify_value({"mtime": 1.0, "sha256": "b" * 64, "size": 10}) == "fingerprint"
    assert classify_value(None) == "absent"
    assert classify_value(123) == "unexpected"
    assert classify_value("not-a-hash") == "unexpected"


def test_fingerprint_shaped_canonical_is_rejected_as_authority():
    """A fingerprint is an observation, never a current claim."""
    fake = {AUTHORITATIVE_KEY: CURRENT_CERTIFIED, CANONICAL_PATH_KEY: {"sha256": "c" * 64, "size": 1}}
    verdict = classify(fake)
    assert not verdict.consistent
    assert verdict.pin_kind == "fingerprint"


def test_missing_path_map_is_reported_as_inconsistent_not_silently_accepted():
    fake = {AUTHORITATIVE_KEY: CURRENT_CERTIFIED}
    verdict = classify(fake)
    assert not verdict.consistent
    assert verdict.pin_kind == "absent"


def test_stale_pin_is_detected_and_blames_the_pin_not_the_authority():
    """The direction matters: `_p0_state` is the authority, the pin is the defect."""
    fake = {AUTHORITATIVE_KEY: CURRENT_CERTIFIED, CANONICAL_PATH_KEY: SUPERSEDED_19TH}
    verdict = classify(fake)
    assert not verdict.consistent
    assert verdict.authority == CURRENT_CERTIFIED, "authority must be read from _p0_state"
    assert verdict.pin == SUPERSEDED_19TH, "the stale value must still be reported, not hidden"


def test_classify_does_not_mutate_the_registry(registry):
    before = json.dumps(registry, sort_keys=True)
    classify(registry)
    assert json.dumps(registry, sort_keys=True) == before


def test_a_subprocess_sees_the_same_verdict(registry):
    """No import-time snapshot: the verdict must reflect the file on disk."""
    code = (
        "import sys; sys.path.insert(0, %r);"
        "from tests.audit_registry_contract import classify;"
        "v = classify();"
        "print('%%s|%%s|%%s' %% (v.consistent, v.pin_kind, v.detail))"
    ) % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))),)
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    expected = f"True|pin|{classify(registry).detail}"
    assert out == expected


def test_registry_file_is_tracked_in_git(registry):
    """The registry is governance state; it must be versioned to be auditable."""
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", ".audit_p0_hashes.json"],
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        capture_output=True,
        text=True,
    )
    assert tracked.returncode == 0, ".audit_p0_hashes.json must be tracked"
    assert isinstance(registry, dict)


def test_path_map_is_absent_from_the_protected_baseline():
    """fase518's baseline governs code, not the canonical blob; the two are separate."""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "fase518.py"), encoding="utf-8") as handle:
        body = handle.read()
    idx = body.find("PROTECTED_FILES_BASELINE")
    assert idx != -1
    block = body[idx : idx + 12000]
    assert f'"{CANONICAL_PATH_KEY}"' not in block
