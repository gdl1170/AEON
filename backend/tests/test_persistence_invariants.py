"""Cross-module invariants enforced at commit time, and the ones that may not be.

The snapshot is assembled section by section, so a state can be structurally
valid (parseable, schema-correct, no dangling KG edge) while two sections
disagree about identity. Two classes exist, separated by real evidence:

HARD (rejected by the validator, so a write or a recovery cannot introduce
them): a consolidated memory item filed under someone else's id, and duplicate
ephemeral ids. Both historical survivors satisfy them — live state 895/895 and
50/50, aug-12 backup 817/817 and 50/50 — so failing closed here rejects no
legitimate state.

SOFT (reported, never blocking): duplicate candidate fingerprints. The aug-12
production backup has 2000 candidates with only 976 distinct fingerprints
(1024 duplicates). Making that a hard error would classify a knowledge-bearing,
recoverable state as corrupt and let an emptier backup win recovery — the exact
defect the ranking logic exists to prevent. The live state is now clean
(2000/2000), so it is a degradation to surface, not a save blocker.

Measured:
  live state.json      consolidated 895/895, ephemeral 50/50, fp 2000/2000
  aug-12 backup        consolidated 817/817, ephemeral 50/50, fp 976/2000
"""

import json
import os

import core.persistence_safety as ps


def _state(**memory):
    payload = {"evolutionary_memory": {}, "system_state": {}}
    payload["evolutionary_memory"].update(memory)
    return payload


def _ok(data):
    return ps.validate_state_dict(data)


def test_consolidated_item_must_be_filed_under_its_own_id():
    ok, issues = _ok(_state(consolidated={"filed-under": {"id": "different-id"}}))
    assert not ok
    assert any("consolidated" in issue and "id" in issue for issue in issues), issues


def test_duplicate_ephemeral_ids_are_rejected():
    ok, issues = _ok(_state(ephemeral=[{"id": "same"}, {"id": "same"}]))
    assert not ok
    assert any("duplicate ephemeral" in issue for issue in issues), issues


def test_duplicate_candidate_fingerprints_are_a_warning_not_a_rejection():
    data = {
        "evolutionary_memory": {},
        "system_state": {},
        "candidate_knowledge": {
            "candidates": [
                {"id": "c1", "fingerprint": "same"},
                {"id": "c2", "fingerprint": "same"},
            ]
        },
    }
    ok, issues = _ok(data)
    assert ok, "a duplicate fingerprint must not make the state unwritable"
    assert issues == []
    assert ps.integrity_warnings(data) == [
        "duplicate candidate fingerprints: 1 of 2"
    ]


def test_the_measured_clean_shape_still_validates():
    data = {
        "evolutionary_memory": {
            "consolidated": {"a": {"id": "a"}, "b": {"id": "b"}},
            "ephemeral": [{"id": "x"}, {"id": "y"}],
        },
        "system_state": {},
        "candidate_knowledge": {
            "candidates": [
                {"id": "c1", "fingerprint": "f1"},
                {"id": "c2", "fingerprint": "f2"},
            ]
        },
    }
    ok, issues = _ok(data)
    assert ok, issues
    assert ps.integrity_warnings(data) == []


def test_the_commit_path_logs_a_degraded_state_without_refusing_it(tmp_path, monkeypatch, caplog):
    """Wiring: the soft check runs inside the real write, and only reports."""
    import core.persistence as p

    monkeypatch.setattr(p, "SAVE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(p, "_ASSET_DIR", str(tmp_path / "state_assets"))
    monkeypatch.setattr(p, "_dirty_modules", set())
    monkeypatch.setattr(p, "_dirty_generation", {})
    monkeypatch.setattr(p, "_module_json_cache", {})

    prepared = p._PreparedSave(
        parts=[], full_json=None, is_full=True, generations={}, now=0.0,
        expected_version=1,
    )
    payload = json.dumps(
        {
            "evolutionary_memory": {},
            "system_state": {},
            "candidate_knowledge": {
                "candidates": [
                    {"id": "c1", "fingerprint": "same"},
                    {"id": "c2", "fingerprint": "same"},
                ]
            },
        }
    )
    with caplog.at_level("WARNING", logger="aeon"):
        assert p._commit_snapshot(prepared, payload) is True
    assert os.path.exists(p.SAVE_PATH), "a degraded state must still be persisted"
    assert any("STATE_INTEGRITY" in r.message for r in caplog.records), caplog.text


def test_the_aug12_backup_is_accepted_but_reported_as_degraded():
    """The real incident state must stay recoverable, and stay visible."""
    path = os.path.join(os.path.dirname(__file__), "..", "state.json.bak.1786541308")
    if not os.path.exists(path):
        return  # fixture only present on the owner machine
    with open(path, "rb") as f:
        raw = f.read()
    parsed = ps.parse_state_bytes(raw)
    # The incident artifact is a recoverable prefix, not a complete document:
    # trailing bytes after the last section are exactly why PHASE 2 needed a
    # partial-restore path at all.
    assert parsed is not None and parsed.data
    ok, issues = ps.validate_state_dict(parsed.data)
    assert ok, issues[:5]
    warnings = ps.integrity_warnings(parsed.data)
    assert warnings == ["duplicate candidate fingerprints: 1024 of 2000"], warnings
