"""Sidecar ordering: a vocabulary asset is retired only AFTER the state
document that replaces it has been committed.

Regression for a silent data-loss path. `_extract_cognitive_engine` used to
prune the previous ``vocab_<sig>.json`` while *preparing* the snapshot. If the
commit then failed (validator rejection, disk full, cross-process lock refused,
process killed) the still-current ``state.json`` kept pointing at ``<sig>``
whose file had just been deleted, and the loader's
``_asset_read(..., {})`` silently returned an empty vocabulary.

The contract these tests pin:

* preparing a snapshot writes the new sidecar but never removes the one the
  on-disk state still references;
* a successful commit retires the previous sidecar (no unbounded growth);
* a failed commit leaves both files on disk, so a later boot can still follow
  the old ``state.json`` reference.
"""

import json

import numpy as np
import pytest

import core.persistence as ps
from core.persistence_safety import AtomicWriteFailed

VALID_PAYLOAD = json.dumps({"evolutionary_memory": {}, "system_state": {}})


class _Engine:
    n_dims = 4
    neurons = {}
    evolution_history = []

    def __init__(self, vocab):
        self.vocab = vocab


@pytest.fixture
def state_dir(tmp_path, monkeypatch):
    save_path = tmp_path / "state.json"
    assets = tmp_path / "state_assets"
    assets.mkdir()
    monkeypatch.setattr(ps, "SAVE_PATH", str(save_path))
    monkeypatch.setattr(ps, "_ASSET_DIR", str(assets))
    monkeypatch.setattr(ps, "_last_vocab_sig", None)
    monkeypatch.setattr(ps, "_module_json_cache", {})
    monkeypatch.setattr(ps, "_dirty_modules", set())
    monkeypatch.setattr(ps, "_dirty_generation", {})
    return tmp_path, save_path, assets


def _prepare_new_vocab():
    """Serialize a NEW vocabulary signature without committing anything."""
    ps._extract_cognitive_engine(_Engine({"token": [0.1, 0.2, 0.3, 0.4]}))


def _prepared():
    return ps._PreparedSave(
        parts=[],
        full_json=None,
        is_full=True,
        generations={},
        now=0.0,
        expected_version=1,
    )


def test_prepare_keeps_the_sidecar_the_current_state_references(state_dir):
    _tmp, save_path, assets = state_dir
    ps._asset_write("vocab_old.json", {"token": [1.0, 0.0, 0.0, 0.0]})
    save_path.write_text(json.dumps({"cognitive_engine": {"vocab": "asset:vocab:old"}}))

    _prepare_new_vocab()

    assert (assets / "vocab_old.json").exists(), (
        "preparing a snapshot must not retire the asset the on-disk state "
        "still points to: a failed commit would leave that reference dangling"
    )
    assert len(list(assets.glob("vocab_*.json"))) == 2


def test_successful_commit_prunes_the_previous_sidecar(state_dir):
    _tmp, _save_path, assets = state_dir
    ps._asset_write("vocab_old.json", {"token": [1.0, 0.0, 0.0, 0.0]})
    _prepare_new_vocab()

    ps._commit_snapshot(_prepared(), VALID_PAYLOAD)

    names = sorted(p.name for p in assets.glob("vocab_*.json"))
    assert names != ["vocab_old.json"], "the superseded sidecar must not survive a commit"
    assert len(names) == 1, f"sidecar rotation must keep exactly the current asset: {names}"


def test_failed_commit_keeps_both_sidecars_for_recovery(state_dir, monkeypatch):
    _tmp, _save_path, assets = state_dir
    ps._asset_write("vocab_old.json", {"token": [1.0, 0.0, 0.0, 0.0]})
    _prepare_new_vocab()

    def _boom(*_args, **_kwargs):
        raise AtomicWriteFailed("simulated write failure")

    monkeypatch.setattr(ps, "atomic_write", _boom)
    with pytest.raises(AtomicWriteFailed):
        ps._commit_snapshot(_prepared(), VALID_PAYLOAD)

    assert (assets / "vocab_old.json").exists(), (
        "after a failed commit the old state still references this asset"
    )
    assert len(list(assets.glob("vocab_*.json"))) == 2


def test_a_pending_retirement_survives_a_failed_commit(state_dir, monkeypatch):
    """The prune queue must not be consumed by an attempt that never committed."""
    _tmp, save_path, assets = state_dir
    ps._asset_write("vocab_old.json", {"token": [1.0, 0.0, 0.0, 0.0]})
    _prepare_new_vocab()

    real_atomic = ps.atomic_write
    fail = {"on": True}

    def _flaky(*args, **kwargs):
        if fail["on"]:
            raise AtomicWriteFailed("simulated write failure")
        return real_atomic(*args, **kwargs)

    # Same seam, same fixture: no undo() here, or the fixture's own patches
    # (SAVE_PATH/_ASSET_DIR) would be reverted and the commit would land on the
    # live state.
    monkeypatch.setattr(ps, "atomic_write", _flaky)
    with pytest.raises(AtomicWriteFailed):
        ps._commit_snapshot(_prepared(), VALID_PAYLOAD)
    assert ps.SAVE_PATH == str(save_path), "the test must stay inside tmp_path"

    fail["on"] = False
    ps._commit_snapshot(_prepared(), VALID_PAYLOAD)

    names = sorted(p.name for p in assets.glob("vocab_*.json"))
    assert len(names) == 1 and names != ["vocab_old.json"], (
        f"the retry that committed must still retire the superseded asset: {names}"
    )


def test_a_missing_vocab_asset_is_an_explicit_error_not_a_silent_empty(state_dir, caplog):
    _tmp, _save_path, _assets = state_dir
    ps._asset_write("vocab_present.json", {"token": [1.0, 0.0, 0.0, 0.0]})

    engine = _Engine({"stale": [9.0, 9.0, 9.0, 9.0]})
    with caplog.at_level("ERROR", logger="aeon"):
        ps._restore_vocabulary(engine, "asset:gone", 4, 4)

    assert engine.vocab == {}
    assert any(
        "VOCAB_ASSET_MISSING" in r.message and "gone" in r.message
        for r in caplog.records
    ), caplog.text


def test_a_present_vocab_asset_loads_and_is_padded(state_dir):
    _tmp, _save_path, _assets = state_dir
    ps._asset_write(
        "vocab_present.json",
        {"token": ps._to_serializable(np.array([1.0, 0.0, 0.0, 0.0]))},
    )

    engine = _Engine({})
    ps._restore_vocabulary(engine, "asset:present", 4, 5)

    assert list(engine.vocab) == ["token"]
    assert len(engine.vocab["token"]) == 5, "dims are padded to the target width"
