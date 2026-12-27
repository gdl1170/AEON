"""S10 — invariants contract for CI.

The old ambient gate (`--cov-fail-under=60` over the whole repo) let real
regressions hide behind pre-existing uncovered modules. This module is the
explicit dual: a single suite that reaches 100% coverage over the invariant
contract that the project actually promised, executed by CI:

    pytest tests/test_s10_invariants_ci.py --cov=core.invariants_contract

`core.invariants_contract.ALL_INVARIANTS` is the single source of truth for the
immutable rules the runtime must uphold; each has a probe that returns True
when the invariant holds. 100% line coverage over ``invariants_contract`` is
enforced by ``--cov-fail-under=100`` in CI.
"""
import hashlib
import json

from core.invariants_contract import ALL_INVARIANTS, check, check_all


def test_all_invariants_are_registered():
    assert len(ALL_INVARIANTS) > 0
    names = {i["name"] for i in ALL_INVARIANTS}
    assert {"KG_WRITER_GATE", "CANONICAL_STATE_INTEGRITY"} <= names


def test_each_invariant_has_probe_and_doc():
    for inv in ALL_INVARIANTS:
        assert inv["name"]
        assert inv["description"]
        assert callable(inv["probe"])
        assert inv["id"]


def test_check_returns_contract_dict():
    result = check(ALL_INVARIANTS[0])
    assert result["name"] == ALL_INVARIANTS[0]["name"]
    assert result["ok"] in (True, False)


def test_check_all_reports_each_invariant():
    results = check_all()
    assert len(results) == len(ALL_INVARIANTS)
    assert all(r["ok"] in (True, False) for r in results)


def test_kg_writer_gate_invariant():
    """INV-11 as a mechanical invariant: the engine's sanctioned writer set is
    non-empty and exactly the frozen contract."""
    inv = next(i for i in ALL_INVARIANTS if i["name"] == "KG_WRITER_GATE")
    assert inv["probe"]() is True


def test_canonical_state_integrity_probe():
    inv = next(i for i in ALL_INVARIANTS if i["name"] == "CANONICAL_STATE_INTEGRITY")
    assert inv["probe"]() in (True, False)


def test_kg_writer_gate_denies_empty_engine_set(monkeypatch):
    import core.invariants_contract as c
    import core.knowledge_acquisition_engine as kae

    monkeypatch.setattr(kae, "_WRITE_ALLOWED_MODULES", frozenset())
    assert c._kg_writer_gate() is False


def test_kg_writer_gate_denies_drifted_contract(monkeypatch):
    """A non-empty engine set that does not equal the frozen contract fails the
    invariant (the whitelist may not be silently enlarged)."""
    import core.invariants_contract as c
    import core.knowledge_acquisition_engine as kae

    monkeypatch.setattr(
        kae, "_WRITE_ALLOWED_MODULES",
        frozenset(set(c.EXPECTED_WRITE_ALLOWED_MODULES) | {"evil_writer"}))
    assert c._kg_writer_gate() is False


def test_canonical_integrity_ok_when_registry_absent(monkeypatch, tmp_path):
    import core.invariants_contract as c

    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(tmp_path / "nope.json"))
    monkeypatch.setattr(c, "CANONICAL_STATE_PATH", str(tmp_path / "state.json"))
    assert c._canonical_authority_hash() is None
    assert c._canonical_state_integrity() is True


def test_canonical_integrity_ok_when_registry_malformed(monkeypatch, tmp_path):
    import core.invariants_contract as c

    bad = tmp_path / "reg.json"
    bad.write_text("{ not json")
    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(bad))
    assert c._canonical_authority_hash() is None


def test_canonical_authority_none_when_not_a_string(monkeypatch, tmp_path):
    import core.invariants_contract as c

    reg = tmp_path / "reg.json"
    reg.write_text(json.dumps({"_p0_state": 12345}))
    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(reg))
    assert c._canonical_authority_hash() is None


def test_canonical_integrity_matches_authority(monkeypatch, tmp_path):
    import core.invariants_contract as c

    payload = b"aeon-invariant-fixture"
    digest = hashlib.sha256(payload).hexdigest()
    path = tmp_path / "state.json"
    path.write_bytes(payload)
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"_p0_state": digest}))
    monkeypatch.setattr(c, "CANONICAL_STATE_PATH", str(path))
    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(reg))
    assert c._canonical_state_integrity() is True


def test_canonical_integrity_detects_mismatch(monkeypatch, tmp_path):
    import core.invariants_contract as c

    path = tmp_path / "state.json"
    path.write_bytes(b"drifted-payload")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"_p0_state": "0" * 64}))
    monkeypatch.setattr(c, "CANONICAL_STATE_PATH", str(path))
    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(registry))
    assert c._canonical_state_integrity() is False


def test_canonical_integrity_ok_when_canonical_absent(monkeypatch, tmp_path):
    import core.invariants_contract as c

    registry = tmp_path / "registry.json"
    registry.write_bytes(json.dumps({"_p0_state": hashlib.sha256(b"x").hexdigest()}).encode())
    monkeypatch.setattr(c, "AUDIT_REGISTRY_PATH", str(registry))
    monkeypatch.setattr(c, "CANONICAL_STATE_PATH", str(tmp_path / "missing.json"))
    assert c._canonical_state_integrity() is True
