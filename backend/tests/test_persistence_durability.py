"""Durability of the atomic replace: fsync the payload AND the directory entry.

`atomic_write` fsyncs the temp file before the rename, but a rename is not
durable across a power loss until the parent directory itself is fsynced.
Without that step the file content can survive while the directory entry is
rolled back to the previous inode, which is exactly the class of failure the
atomic-write contract is supposed to rule out.
"""

import json
import os

import pytest

import core.persistence as p
import core.persistence_safety as ps


def _prepared():
    return p._PreparedSave(
        parts=[],
        full_json=None,
        is_full=True,
        generations={},
        now=0.0,
        expected_version=1,
    )


def _valid_payload(neuron_count: int) -> str:
    return json.dumps(
        {
            "evolutionary_memory": {},
            "system_state": {"neuron_count": neuron_count},
        }
    )


@pytest.fixture
def state_home(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "SAVE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(p, "_ASSET_DIR", str(tmp_path / "state_assets"))
    monkeypatch.setattr(p, "_dirty_modules", set())
    monkeypatch.setattr(p, "_dirty_generation", {})
    monkeypatch.setattr(p, "_module_json_cache", {})
    return tmp_path


def test_commit_keeps_the_previous_state_as_a_backup(state_home):
    p._commit_snapshot(_prepared(), _valid_payload(1))
    p._commit_snapshot(_prepared(), _valid_payload(2))

    backups = sorted(state_home.glob("state.json.bak.*"))
    assert len(backups) == 1, "the state before the last commit must remain readable"
    assert json.loads(backups[0].read_text())["system_state"]["neuron_count"] == 1
    assert json.loads((state_home / "state.json").read_text())["system_state"]["neuron_count"] == 2


def test_rejected_payload_does_not_create_a_backup(state_home):
    p._commit_snapshot(_prepared(), _valid_payload(1))

    with pytest.raises(Exception):
        p._commit_snapshot(_prepared(), json.dumps({"system_state": {}}))

    assert list(state_home.glob("state.json.bak.*")) == [], (
        "a payload rejected by the validator must not displace the current state"
    )
    assert json.loads((state_home / "state.json").read_text())["system_state"]["neuron_count"] == 1


def test_backups_rotate_to_the_configured_maximum(state_home):
    for n in range(1, 9):
        p._commit_snapshot(_prepared(), _valid_payload(n))

    backups = list(state_home.glob("state.json.bak.*"))
    assert 0 < len(backups) <= p._MAX_BACKUPS


def test_atomic_write_fsyncs_the_parent_directory(tmp_path, monkeypatch):
    real_open, real_fsync = os.open, os.fsync
    opened, synced = {}, []

    def spy_open(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        opened[fd] = os.fspath(path)
        return fd

    def spy_fsync(fd):
        synced.append(opened.get(fd))
        return real_fsync(fd)

    monkeypatch.setattr(ps.os, "open", spy_open)
    monkeypatch.setattr(ps.os, "fsync", spy_fsync)

    target = tmp_path / "state.json"
    ps.atomic_write(
        str(target),
        json.dumps({"evolutionary_memory": {}, "system_state": {}}),
    )

    assert str(tmp_path) in synced, (
        "the rename is not durable until the parent directory is fsynced"
    )
