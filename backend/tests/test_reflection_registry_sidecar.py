"""F2/F4: the reflection registry reads live and persists only through the gate."""
from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

from core import state_artifacts
from core.launch_policy import set_persistence_policy
from core.maintenance import set_maintenance_mode
from core.reflection_cycle import FLAG
from core.reflection_registry_store import (
    ARTIFACT,
    build_registry,
    persist_registry,
    persistence_report,
    read_persisted,
)
from core.security import is_power_only

CENSUS = {
    "linkage": {
        "validated_without_consolidated_relation": 2,
        "validated_without_consolidated_relation_ids": ["b", "a"],
        "validated_without_consolidated_relation_by_evidence_class": {"generated": 2},
        "validated_without_consolidated_relation_by_reason": {"subject_not_in_graph": 2},
    }
}
CANDIDATES = [
    {"id": "c2", "state": "conflicting", "subject": "X", "predicate": "same_as", "object": "Y"},
    {"id": "c1", "state": "validated", "subject": "X", "predicate": "is_a", "object": "Z"},
]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path))
    state_artifacts.set_data_dir_override(str(tmp_path))
    state_artifacts.reset_refusal_counts()
    set_maintenance_mode(False)
    set_persistence_policy("authorised")
    yield tmp_path
    set_persistence_policy(None)
    state_artifacts.clear_data_dir_override()
    state_artifacts.reset_refusal_counts()


def test_reading_works_with_the_flag_off_and_reports_it():
    registry = build_registry(CENSUS, CANDIDATES, env={})
    assert registry["enabled"] is False
    assert registry["entry_count"] == 3
    assert registry["counters"]["executed_remedies"] == 0
    assert registry["counters"]["declared_remedies"]["subject_not_in_graph"] == 2
    assert build_registry(CENSUS, CANDIDATES, env={FLAG: "1"})["enabled"] is True


def test_the_flag_does_not_change_the_findings():
    off = build_registry(CENSUS, CANDIDATES, env={})
    on = build_registry(CENSUS, CANDIDATES, env={FLAG: "on"})
    assert off["digest"] == on["digest"]


def test_not_persisted_until_written(data_dir):
    registry = build_registry(CENSUS, CANDIDATES, env={})
    assert read_persisted() is None
    assert persistence_report(registry)["persisted"] is False


def test_authorised_write_round_trips(data_dir):
    registry = build_registry(CENSUS, CANDIDATES, env={})
    outcome = persist_registry(registry)
    assert outcome == {"written": True, "reason": "ok", "refusals_for_reason": 0}
    assert os.path.exists(data_dir / ARTIFACT)
    report = persistence_report(registry)
    assert report["persisted"] is True and report["matches_live"] is True
    assert report["persisted_digest"] == registry["digest"]


def test_read_only_write_is_refused_and_counted(data_dir):
    set_persistence_policy("read_only")
    registry = build_registry(CENSUS, CANDIDATES, env={})
    first = persist_registry(registry)
    second = persist_registry(registry)
    assert first["written"] is False and first["reason"] == "launch_read_only"
    assert first["refusals_for_reason"] == 1 and second["refusals_for_reason"] == 2
    assert not os.path.exists(data_dir / ARTIFACT)
    assert persistence_report(registry)["persisted"] is False


def test_maintenance_freeze_refuses_the_write(data_dir):
    set_maintenance_mode(True)
    try:
        outcome = persist_registry(build_registry(CENSUS, CANDIDATES, env={}))
    finally:
        set_maintenance_mode(False)
    assert outcome["written"] is False and outcome["reason"] == "maintenance_freeze"


def test_stale_copy_is_reported_as_stale(data_dir):
    persist_registry(build_registry(CENSUS, CANDIDATES, env={}))
    changed = build_registry(CENSUS, CANDIDATES[1:], env={})
    report = persistence_report(changed)
    assert report["persisted"] is True and report["matches_live"] is False


def test_unreadable_file_is_not_persisted(data_dir):
    (data_dir / ARTIFACT).write_text("{not json", encoding="utf-8")
    assert persistence_report({"digest": "x"})["persisted"] is False


def test_only_the_declared_writer_may_write(data_dir):
    outcome = state_artifacts.write_state_artifact(ARTIFACT, {})
    assert outcome.written is False and outcome.reason == "unauthorized_writer"


def test_read_is_open_and_run_is_poweruser():
    assert is_power_only("/api/v1/reflection/registry", "GET") is False
    assert is_power_only("/api/v1/reflection/registry/run", "POST") is True


def test_routes_declare_no_second_classifier():
    src = open(os.path.join(os.path.dirname(__file__), "..", "api", "routes", "knowledge.py"),
               encoding="utf-8").read()
    body = src[src.index("def _live_reflection_registry"):src.index('@router.get("/knowledge/candidates")')]
    assert ".aggregate()" in body
    assert not re.search(r"\b(classify_edge|classify_evidence|classify_text|census)\(", body)


def test_store_never_touches_kg_writers():
    src = open(os.path.join(os.path.dirname(__file__), "..", "core",
                            "reflection_registry_store.py"), encoding="utf-8").read()
    for name in ("ingest_node", "ingest_edge", "submit_candidate", "update_state",
                 "safe_add_node", "safe_add_edge"):
        assert name not in src


def test_digest_is_stable_across_hash_seeds():
    code = (
        "import json,sys;sys.path.insert(0,'.');"
        "from core.reflection_registry_store import build_registry as b;"
        f"print(b({CENSUS!r},{CANDIDATES!r},env={{}})['digest'])"
    )
    backend = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    seen = set()
    for seed in ("0", "1", "42", "7", "123", "987654"):
        out = subprocess.run([sys.executable, "-c", code], cwd=backend, capture_output=True,
                             text=True, env={**os.environ, "PYTHONHASHSEED": seed}, check=True)
        seen.add(out.stdout.strip().splitlines()[-1])
    assert len(seen) == 1
