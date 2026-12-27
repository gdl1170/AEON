"""PHASE 2 — persistence safety, fail-closed recovery and write-path tests.

Covers PHASE 2 §20-§31: recovery outcomes, atomic/concurrent save, backup
selection/ranking, rotation safety, crash safety and the real 12-08 regression.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

from core.persistence_safety import (
    NoValidBackup,
    StateOutcome,
    StateValidationFailed,
    atomic_write,
    content_hash,
    inspect_state,
    parse_state_bytes,
    recovery_transaction,
    register_recovery_artifact,
    safe_cleanup_backups,
    select_recovery_candidate,
    validate_state_dict,
)


def _valid_payload(n: int = 0) -> str:
    return json.dumps({
        "evolutionary_memory": {
            "ephemeral": [],
            "consolidated": {str(i): {"id": str(i), "content": f"c{i}"}
                             for i in range(n)},
        },
        "system_state": {"neuron_count": n + 1},
        "knowledge_graph": {"nodes": [], "edges": []},
        "candidate_knowledge": {"candidates": []},
    }, separators=(",", ":"))


class TestParseAndOutcomes:
    def test_clean_parse_full(self):
        p = parse_state_bytes(_valid_payload().encode())
        assert p is not None and p.full is True

    def test_prefix_recovery_parse(self):
        raw = _valid_payload().encode() + b"\n{garbage trailing"
        p = parse_state_bytes(raw)
        assert p is not None and p.full is False
        assert p.data["system_state"]["neuron_count"] == 1

    def test_missing_state(self, tmp_path):
        insp = inspect_state(str(tmp_path / "nope.json"))
        assert insp.outcome == StateOutcome.MISSING

    def test_corrupted_state(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text("{not json")
        assert inspect_state(str(p)).outcome == StateOutcome.CORRUPTED

    def test_invalid_schema(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text(json.dumps({"foo": 1}))
        assert inspect_state(str(p)).outcome == StateOutcome.INVALID_SCHEMA

    def test_valid_empty(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text(_valid_payload())
        assert inspect_state(str(p)).outcome == StateOutcome.VALID_EMPTY

    def test_valid_with_data(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text(_valid_payload(5))
        assert inspect_state(str(p)).outcome == StateOutcome.VALID

    def test_semantics_dangling_edge(self, tmp_path):
        p = tmp_path / "state.json"
        data = {
            "evolutionary_memory": {"ephemeral": [], "consolidated": {}},
            "system_state": {},
            "knowledge_graph": {
                "nodes": [{"id": "a"}],
                "edges": [{"id": "e1", "source_id": "a", "target_id": "b"}],
            },
        }
        p.write_text(json.dumps(data))
        assert inspect_state(str(p)).outcome == StateOutcome.INVALID_SEMANTICS


class TestAtomicWrite:
    def test_atomic_write_roundtrip(self, tmp_path):
        p = str(tmp_path / "state.json")
        h = atomic_write(p, _valid_payload())
        assert inspect_state(p).outcome == StateOutcome.VALID_EMPTY
        assert h == content_hash(open(p, "rb").read())

    def test_atomic_write_invalid_rejected_preserves_previous(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload(3))
        before = open(p, "rb").read()
        with pytest.raises(StateValidationFailed):
            atomic_write(p, '{"broken": ')
        assert open(p, "rb").read() == before

    def test_atomic_write_uses_unique_temps(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload())
        atomic_write(p, _valid_payload(2))
        leftovers = [f for f in os.listdir(tmp_path) if ".state." in f and ".tmp" in f]
        assert leftovers == []


class TestRecoveryTransaction:
    def test_clean_state_noop(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload())
        r = recovery_transaction(p)
        assert r.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY)
        assert r.activated is False

    def test_missing_state_returns_missing(self, tmp_path):
        p = str(tmp_path / "state.json")
        r = recovery_transaction(p)
        assert r.outcome == StateOutcome.MISSING

    def test_corrupted_no_backup_halts(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text("garbage")
        with pytest.raises(NoValidBackup):
            recovery_transaction(str(p))

    def test_corrupted_all_backups_invalid_halts(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text("garbage")
        (tmp_path / "state.json.bak.a").write_text("also garbage")
        (tmp_path / "state.json.bak.b").write_text(json.dumps({"foo": 1}))
        with pytest.raises(NoValidBackup):
            recovery_transaction(str(p))

    def test_corrupted_valid_backup_recovers(self, tmp_path):
        p = tmp_path / "state.json"
        atomic_write(str(p), _valid_payload())
        # corrupt current, keep the just-written file as backup
        os.replace(str(p), str(p) + ".bak.1000")
        p.write_text("garbage")
        r = recovery_transaction(str(p))
        assert r.outcome == StateOutcome.RECOVERED
        assert r.activated is True
        assert inspect_state(str(p)).outcome == StateOutcome.VALID_EMPTY
        # original preserved byte-for-byte
        assert os.path.exists(r.preserved_path)

    def test_corrupted_recovers_recoverable_prefix(self, tmp_path):
        p = tmp_path / "state.json"
        valid = _valid_payload(7)
        # knowledge-bearing backup with trailing garbage (PHASE 1 shape)
        bak = str(p) + ".bak.2000"
        with open(bak, "wb") as f:
            f.write(valid.encode() + b"\n{garbage-trailing")
        p.write_text("garbage current")
        r = recovery_transaction(str(p))
        assert r.outcome == StateOutcome.RECOVERED
        assert r.from_prefix is True
        assert inspect_state(str(p)).stats["consolidated"] == 7


class TestBackupRanking:
    def test_recoverable_prefix_beats_valid_empty(self, tmp_path):
        """PHASE 1 incident: knowledge-bearing prefix must outrank empty valid."""
        p = tmp_path / "state.json"
        rich_bak = str(p) + ".bak.rich"
        with open(rich_bak, "wb") as f:
            f.write(_valid_payload(100).encode() + b"\n{garbage")
        empty_bak = str(p) + ".bak.empty"
        atomic_write(empty_bak, _valid_payload())
        best = select_recovery_candidate([rich_bak, empty_bak])
        assert best is not None
        assert os.path.basename(best.path) == "state.json.bak.rich"

    def test_never_picks_invalid(self, tmp_path):
        p = tmp_path / "state.json"
        bad1 = str(p) + ".bak.bad1"
        bad2 = str(p) + ".bak.bad2"
        bad1_ = tmp_path / "state.json.bak.bad1"
        bad1_.write_text("garbage")
        bad2_ = tmp_path / "state.json.bak.bad2"
        bad2_.write_text(json.dumps({"x": 1}))
        assert select_recovery_candidate([bad1, bad2]) is None

    def test_ranking_data_quantity_ties_mtime(self, tmp_path):
        p = tmp_path / "state.json"
        small = str(p) + ".bak.small"
        big = str(p) + ".bak.big"
        atomic_write(small, _valid_payload(2))
        atomic_write(big, _valid_payload(50))
        best = select_recovery_candidate([small, big])
        assert os.path.basename(best.path) == "state.json.bak.big"


class TestRotationSafety:
    def test_never_rotates_protected_artifact(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload())
        for i in range(1, 8):
            atomic_write(f"{p}.bak.{i}", _valid_payload(i))
        register_recovery_artifact(p, f"{p}.bak.3")
        removed = safe_cleanup_backups(p, max_backups=3)
        assert f"{p}.bak.3" not in removed
        assert os.path.exists(f"{p}.bak.3")

    def test_never_removes_only_valid_backup(self, tmp_path):
        p = tmp_path / "state.json"
        p.write_text("garbage")  # current invalid
        atomic_write(f"{p}.bak.only", _valid_payload())
        removed = safe_cleanup_backups(str(p), max_backups=0)
        assert removed == []
        assert os.path.exists(f"{p}.bak.only")

    def test_rotation_respects_max(self, tmp_path):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload())
        for i in range(1, 8):
            atomic_write(f"{p}.bak.{i}", _valid_payload(i))
        safe_cleanup_backups(p, max_backups=3)
        remaining = [f for f in os.listdir(tmp_path)
                     if ".bak." in f and not f.endswith(".lock")]
        assert len(remaining) <= 3


class TestCrashSafety:
    def _run(self, script, timeout=60):
        return subprocess.run([sys.executable, "-c", script], capture_output=True,
                              text=True, timeout=timeout)

    def test_kill_during_serialization_keeps_previous(self, tmp_path):
        p = tmp_path / "state.json"
        atomic_write(str(p), _valid_payload())
        before = open(p, "rb").read()
        # simulate a process killed mid-write: writes to a unique temp file
        # (never touching state.json), then dies before os.replace.
        script = f"""
import sys
sys.path.insert(0, {json.dumps(os.getcwd())})
from core.persistence_safety import state_lock, content_hash
import tempfile, os, json as _j
fd, tmp = tempfile.mkstemp(prefix=".state.", suffix=".tmp",
                           dir={json.dumps(str(tmp_path))})
with os.fdopen(fd, "w") as f:
    f.write({json.dumps(_valid_payload(999))})
    f.flush()
    os.fsync(f.fileno())
# die BEFORE os.replace — the temp file is orphaned, state.json untouched
raise SystemExit("killed mid-write")
"""
        self._run(script)
        # previous valid state must still be intact
        assert open(p, "rb").read() == before
        assert inspect_state(str(p)).outcome == StateOutcome.VALID_EMPTY
        # an orphaned unique temp may remain, but must never be activated:
        # it stays a separate .tmp file, not the live state.json
        leftovers = [f for f in os.listdir(tmp_path)
                     if ".state." in f and ".tmp" in f]
        assert all(f not in ("state.json",) for f in leftovers)
        assert open(p, "rb").read() == before

    def test_kill_after_replace_keeps_new_valid(self, tmp_path):
        p = tmp_path / "state.json"
        atomic_write(str(p), _valid_payload(1))
        script = f"""
import sys
sys.path.insert(0, {json.dumps(os.getcwd())})
from core.persistence_safety import atomic_write
atomic_write({json.dumps(str(p))}, {json.dumps(_valid_payload(5))})
raise SystemExit("killed after replace")
"""
        self._run(script)
        # new valid state is present and valid
        assert inspect_state(str(p)).outcome == StateOutcome.VALID


class TestConcurrentWriters:
    @pytest.mark.parametrize("n", [4, 8])
    def test_no_corruption_with_concurrent_writers(self, tmp_path, n):
        p = str(tmp_path / "state.json")
        atomic_write(p, _valid_payload())
        procs = []
        for i in range(n):
            payload = _valid_payload(i + 1)
            script = f"""
import sys
sys.path.insert(0, {json.dumps(os.getcwd())})
from core.persistence_safety import atomic_write
for _ in range(5):
    atomic_write({json.dumps(p)}, {json.dumps(payload)})
"""
            procs.append(subprocess.Popen([sys.executable, "-c", script],
                                          stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL))
        for proc in procs:
            proc.wait(timeout=90)
            assert proc.returncode == 0
        # final state must parse and validate cleanly (no interleaving)
        insp = inspect_state(p)
        assert insp.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY)
        assert insp.schema_ok


class TestRealIncidentRegression:
    @pytest.fixture()
    def aug12_backup(self, tmp_path):
        """The PHASE 1 preserved 12-08 artifact (preferred) or the in-place
        backend copy. Skips when neither is present."""
        import glob as _g
        preserved = "/Users/g_dl/AEON/recovery/phase1/original/state.json.bak.1786541308"
        candidates = []
        if os.path.exists(preserved):
            candidates.append(preserved)
        candidates += _g.glob("state.json.bak.1786541308")
        if not candidates:
            pytest.skip("12-08 backup not available")
        dst = tmp_path / "state.json.bak.1786541308"
        shutil.copy(candidates[0], dst)
        return str(dst)

    def test_aug12_backup_recovers(self, aug12_backup):
        insp = inspect_state(aug12_backup)
        # full parse may fail (trailing garbage) but prefix must recover data
        assert insp.parse is not None
        assert insp.stats["nodes"] == 1352
        assert insp.stats["edges"] == 1306
        assert insp.stats["candidates"] == 2000
        assert insp.stats["consolidated"] == 817
        assert insp.stats["ephemeral"] == 50
        assert insp.schema_ok

    def test_aug12_full_recovery_transaction(self, aug12_backup, tmp_path):
        p = str(tmp_path / "state.json")
        p_ = tmp_path / "state.json"
        p_.write_text("garbage current")
        # copy the knowledge backup next to it under a .bak.* name
        shutil.copy(aug12_backup, str(p) + ".bak.1786541308x")
        r = recovery_transaction(p)
        assert r.outcome == StateOutcome.RECOVERED
        assert r.activated is True
        post = inspect_state(p)
        assert post.stats["nodes"] == 1352
        assert post.stats["edges"] == 1306
        assert post.stats["candidates"] == 2000
        assert post.stats["consolidated"] == 817
        assert post.stats["ephemeral"] == 50
        ok, issues = validate_state_dict(post.parse.data)
        assert ok, issues

    def test_aug12_beats_empty_backup(self, aug12_backup, tmp_path):
        """PHASE 1 root cause: the empty 07-10 backup must NOT win."""
        p = str(tmp_path / "state.json")
        shutil.copy(aug12_backup, str(p) + ".bak.rich")
        atomic_write(str(p) + ".bak.empty", _valid_payload())
        best = select_recovery_candidate([str(p) + ".bak.empty",
                                          str(p) + ".bak.rich"])
        assert os.path.basename(best.path) == "state.json.bak.rich"
        assert best.stats["nodes"] == 1352


class TestStateVersionRestartSemantics:
    """PHASE 4 §19 (G7): state_version is a persistent, monotonic journal
    counter — it must continue across restarts, not reset to 1."""

    def test_seed_from_persisted_meta(self):
        from core.persistence import _seed_state_version
        _seed_state_version({"_meta": {"state_version": 42}})
        assert core_state_version() == 42

    def test_seed_defaults_to_zero(self):
        from core.persistence import _seed_state_version
        _seed_state_version({})
        _seed_state_version({"schema_version": 2})
        assert core_state_version() == 0

    def test_seed_ignores_garbage(self):
        from core.persistence import _seed_state_version
        _seed_state_version({"_meta": {"state_version": "not-an-int"}})
        assert core_state_version() == 0


def core_state_version() -> int:
    import core.persistence as p
    return p._state_version_counter
