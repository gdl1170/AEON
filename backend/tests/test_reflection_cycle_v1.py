"""F1 — declared-only reflection registry: contract tests for ``core.reflection_cycle``.

Contract under test (all declared-only, default OFF, zero LLM, no KG writes):

- ``run(census_summary, candidates, env=None)`` returns ``None`` when OFF and the
  full registry mapping when ON; ``env=None`` means OFF (run never reads
  ``os.environ`` — the wiring layer decides what to pass).
- Registry = {schema, enabled, entry_count, entries, counters, digest};
  three gate entries ``declare_conflict → subject_not_in_graph →
  reflective_cycle_open``, every entry ``remedy_status="declared"``.
- gate1 counters are an exact passthrough of the single conflict classifier
  ``core.conflict_verdicts.classify_candidates`` — deep-equal, never re-derived.
- gate2 counters are exactly the three linkage counters owned by the single
  census ``core.evidence_census.linkage`` — direct (flat) form on the passed
  summary wins over the nested form; decoys are never surfaced.
- Identifiers and the digest are content-derived (``refl:`` + sha1, sha256 over
  the canonical JSON of the entries) and byte-stable across runs.
- The source module imports nothing beyond ``hashlib``/``json`` + the two
  single-classifier symbols and contains no writer names token-wise.
"""

import ast
import hashlib
import io
import json
import tokenize
from pathlib import Path

import pytest

from core.conflict_verdicts import classify_candidates
from core.reflection_cycle import run

SOURCE_PATH = (
    Path(__file__).resolve().parent.parent / "core" / "reflection_cycle.py"
)

FLAG = "AEON_REFLECTION_CYCLE"

_TRUTHY_SAMPLES = ["1", "true", "yes", "on", "True", "  ON  ", "YES"]
_UNRECOGNIZED_SAMPLES = ["2", "enabled", "0", "false", "off", "", "no"]

_GATE1_KEYS = {
    "id",
    "gate",
    "counters",
    "candidate_ids",
    "remedy_status",
    "provenance",
}
_GATE2_KEYS = _GATE1_KEYS
_GATE3_KEYS = {
    "id",
    "gate",
    "cycle_state",
    "references",
    "counters",
    "remedy_status",
    "provenance",
}

_FORBIDDEN_NAMES = {
    "open",
    "dump",
    "write",
    "writelines",
    "write_text",
    "ingest_node",
    "ingest_edge",
    "submit_candidate",
    "submit_extracted_knowledge",
    "safe_add_node",
    "safe_add_edge",
    "update_state",
    "register_source",
}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _candidates():
    """Bare-dict candidate fixture: 3 decoys (non-conflicting) + 3 conflicting."""
    return [
        {"id": "p-1", "state": "pending"},
        {"id": "v-1", "state": "validated"},
        {"id": "r-1", "state": "rejected"},
        {"id": "c-z", "state": "conflicting"},
        {"id": "c-a", "state": "conflicting"},
        {"id": "c-M", "state": "conflicting"},
    ]


def _census_nested():
    """Census shape where the linkage block lives under ``"linkage"``."""
    return {
        "linkage": {
            "validated_without_consolidated_relation": 2,
            "validated_without_consolidated_relation_ids": ["L-9", "L-1"],
            "validated_without_consolidated_relation_by_evidence_class": {
                "extracted": 2
            },
            "validated_without_consolidated_relation_by_reason": {
                "subject_not_in_graph": 2
            },
        },
        # flat decoy published by aggregate(); must never be surfaced
        "consolidated_relations": 189,
    }


def _census_direct():
    """Flat (direct) form: linkage counters at top level, even a decoy present."""
    return {
        "validated_without_consolidated_relation": 7,
        "validated_without_consolidated_relation_ids": ["L-9", "L-1", "L-4"],
        "validated_without_consolidated_relation_by_evidence_class": {
            "extracted": 5,
            "generated": 2,
        },
        "validated_without_consolidated_relation_by_reason": {
            "subject_not_in_graph": 7
        },
        "consolidated_relations": 189,
    }


def _census_nested_zero():
    return {
        "linkage": {
            "validated_without_consolidated_relation": 0,
            "validated_without_consolidated_relation_ids": [],
            "validated_without_consolidated_relation_by_evidence_class": {},
            "validated_without_consolidated_relation_by_reason": {},
        }
    }


def _census_direct_zero():
    return {
        "validated_without_consolidated_relation": 0,
        "validated_without_consolidated_relation_ids": [],
        "validated_without_consolidated_relation_by_evidence_class": {},
        "validated_without_consolidated_relation_by_reason": {},
    }


def _gate2_counters_zero():
    return {
        "validated_without_consolidated_relation": 0,
        "validated_without_consolidated_relation_by_evidence_class": {},
        "validated_without_consolidated_relation_by_reason": {},
    }


@pytest.fixture()
def on():
    def _on(census, candidates=None):
        return run(census, candidates or _candidates(), {FLAG: "1"})

    return _on


# ── OFF semantics ────────────────────────────────────────────────────────────


def test_off_when_env_argument_omitted():
    assert run(_census_nested(), _candidates()) is None


def test_off_with_empty_env():
    assert run(_census_nested(), _candidates(), {}) is None


def test_off_with_empty_flag_value():
    assert run(_census_nested(), _candidates(), {FLAG: ""}) is None


def test_off_with_non_dict_env():
    assert run(_census_nested(), _candidates(), "1") is None


def test_off_when_env_dict_lacks_the_flag():
    assert run(_census_nested(), _candidates(), {"OTHER": "1"}) is None


def test_run_never_reads_environ(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    # env=None must stay OFF even though the real process environment is ON.
    assert run(_census_nested(), _candidates(), env=None) is None
    # The same runtime turns ON only when the env is passed explicitly.
    out = run(_census_nested(), _candidates(), {FLAG: "1"})
    assert out is not None and out["enabled"] is True


# ── flag value handling ─────────────────────────────────────────────────────


@pytest.mark.parametrize("value", _TRUTHY_SAMPLES)
def test_truthy_flag_values_enable(value, on):
    out = on(_census_nested())
    rebuilt = run(_census_nested(), _candidates(), {FLAG: value})
    assert rebuilt["enabled"] is True
    assert rebuilt["entry_count"] == 3
    assert rebuilt == out


@pytest.mark.parametrize("value", _UNRECOGNIZED_SAMPLES)
def test_unrecognized_flag_values_stay_off(value, on):
    out = on(_census_nested())
    assert value not in _TRUTHY_SAMPLES or True  # guards are exhaustive below
    rebuilt = run(_census_nested(), _candidates(), {FLAG: value})
    assert rebuilt is None
    # an ON sample still works, proving the fixture/runtime are exercised
    assert out["enabled"] is True


# ── top-level shape ────────────────────────────────────────────────────────


def test_top_level_shape(on):
    out = on(_census_nested())
    assert set(out) == {
        "schema",
        "enabled",
        "entry_count",
        "entries",
        "counters",
        "digest",
    }
    assert out["schema"] == "reflection-registry/v1"
    assert out["enabled"] is True
    assert out["entry_count"] == 3
    assert len(out["entries"]) == 3
    assert set(out["counters"]) == {"declared_remedies", "executed_remedies"}
    assert out["counters"]["executed_remedies"] == 0


def test_gate_order(on):
    out = on(_census_nested())
    assert [e["gate"] for e in out["entries"]] == [
        "declare_conflict",
        "subject_not_in_graph",
        "reflective_cycle_open",
    ]


def test_entry_key_sets(on):
    out = on(_census_nested())
    entries = out["entries"]
    assert set(entries[0]) == _GATE1_KEYS
    assert set(entries[1]) == _GATE2_KEYS
    assert set(entries[2]) == _GATE3_KEYS


def test_no_time_or_uuid_keys_anywhere(on):
    def _walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                lowered = str(key).lower()
                assert "time" not in lowered, key
                assert "_at" not in lowered, key
                assert "uuid" not in lowered, key
                _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(on(_census_nested()))
    _walk(on(_census_direct()))


# ── identity + digest derivation ───────────────────────────────────────────


def test_entry_ids_derived_from_content_and_unique(on):
    out = on(_census_nested())
    ids = [e["id"] for e in out["entries"]]
    assert len(set(ids)) == 3
    for entry in out["entries"]:
        payload = dict(entry)
        del payload["id"]
        expected = "refl:" + hashlib.sha1(_canon(payload).encode("utf-8")).hexdigest()[:16]
        assert entry["id"] == expected


def test_digest_matches_canonical_entries(on):
    out = on(_census_nested())
    assert out["digest"] == hashlib.sha256(
        _canon(out["entries"]).encode("utf-8")
    ).hexdigest()
    assert len(out["digest"]) == 64


# ── gate1 — declared conflict passthrough ──────────────────────────────────


def test_gate1_counters_are_the_classifier_passthrough(on):
    out = on(_census_nested())
    classifier_counters = classify_candidates(_candidates())
    assert out["entries"][0]["counters"] == classifier_counters
    assert set(out["entries"][0]["counters"]) == set(classifier_counters.keys())


def test_gate1_candidate_ids_exclude_decoys_and_sort_ascii(on):
    out = on(_census_nested())
    assert out["entries"][0]["candidate_ids"] == ["c-M", "c-a", "c-z"]


def test_gate1_declares_three_conflict_remedies(on):
    out = on(_census_nested())
    assert out["counters"]["declared_remedies"]["declare_conflict"] == len(
        out["entries"][0]["candidate_ids"]
    )


# ── gate2 — subject_not_in_graph linkage counters ──────────────────────────


def test_gate2_nested_form_counters(on):
    out = on(_census_nested())
    assert out["entries"][1]["counters"] == {
        "validated_without_consolidated_relation": 2,
        "validated_without_consolidated_relation_by_evidence_class": {"extracted": 2},
        "validated_without_consolidated_relation_by_reason": {
            "subject_not_in_graph": 2
        },
    }


def test_gate2_direct_form_counters(on):
    out = on(_census_direct())
    assert out["entries"][1]["counters"] == {
        "validated_without_consolidated_relation": 7,
        "validated_without_consolidated_relation_by_evidence_class": {
            "extracted": 5,
            "generated": 2,
        },
        "validated_without_consolidated_relation_by_reason": {
            "subject_not_in_graph": 7
        },
    }


def test_gate2_candidate_ids_sorted_ascii(on):
    nested = on(_census_nested())
    direct = on(_census_direct())
    assert nested["entries"][1]["candidate_ids"] == ["L-1", "L-9"]
    assert direct["entries"][1]["candidate_ids"] == ["L-1", "L-4", "L-9"]


def test_gate2_decoy_never_surfaced(on):
    for census in (_census_nested(), _census_direct()):
        out = on(census)
        assert "consolidated_relations" not in out["entries"][1]["counters"]
        assert set(out["entries"][1]["counters"]) == {
            "validated_without_consolidated_relation",
            "validated_without_consolidated_relation_by_evidence_class",
            "validated_without_consolidated_relation_by_reason",
        }


def test_gate2_presence_at_zero_nested(on):
    out = on(_census_nested_zero())
    assert out["entries"][1]["counters"] == _gate2_counters_zero()
    assert out["entries"][1]["candidate_ids"] == []


def test_gate2_presence_at_zero_direct(on):
    out = on(_census_direct_zero())
    assert out["entries"][1]["counters"] == _gate2_counters_zero()
    assert out["entries"][1]["candidate_ids"] == []


def test_gate2_census_without_linkage_declares_honest_zeroes(on):
    out = on({})
    assert out["entries"][1]["counters"] == _gate2_counters_zero()
    assert out["counters"]["declared_remedies"]["subject_not_in_graph"] == 0


def test_gate2_empty_linkage_dict_declares_honest_zeroes(on):
    out = on({"linkage": {}})
    assert out["entries"][1]["counters"] == _gate2_counters_zero()
    assert out["entries"][1]["candidate_ids"] == []


def test_gate2_nested_form_with_missing_side_keys(on):
    out = on({"linkage": {"validated_without_consolidated_relation": 4}})
    assert out["entries"][1]["counters"] == {
        "validated_without_consolidated_relation": 4,
        "validated_without_consolidated_relation_by_evidence_class": {},
        "validated_without_consolidated_relation_by_reason": {},
    }
    assert out["entries"][1]["candidate_ids"] == []
    assert out["counters"]["declared_remedies"]["subject_not_in_graph"] == 0


def test_direct_form_wins_over_nested(on):
    merged = {**_census_nested(), **_census_direct()}
    out = on(merged)
    counters = out["entries"][1]["counters"]
    assert counters["validated_without_consolidated_relation"] == 7
    assert (
        counters["validated_without_consolidated_relation_by_evidence_class"]
        == {"extracted": 5, "generated": 2}
    )
    assert out["entries"][1]["candidate_ids"] == ["L-1", "L-4", "L-9"]


# ── declared remedies + gate3 ──────────────────────────────────────────────


def test_declared_remedies_aggregation(on):
    out = on(_census_nested())
    assert out["counters"]["declared_remedies"] == {
        "declare_conflict": 3,
        "subject_not_in_graph": 2,
        "reflective_cycle_open": 1,
    }
    assert out["counters"]["executed_remedies"] == 0


def test_gate3_shape(on):
    entry = on(_census_nested())["entries"][2]
    assert entry["cycle_state"] == "open"
    assert entry["references"] == ["asc_2", "pscr_8"]
    assert entry["counters"] == {"closed_cycles": 0}


def test_all_entries_declared_only(on):
    for census in (_census_nested(), _census_direct(), _census_direct_zero()):
        out = on(census)
        assert [e["remedy_status"] for e in out["entries"]] == [
            "declared",
            "declared",
            "declared",
        ]


def test_provenance_strings(on):
    out = on(_census_nested())
    assert out["entries"][0]["provenance"] == (
        "core.conflict_verdicts.classify_candidates"
    )
    assert out["entries"][1]["provenance"] == "core.evidence_census.linkage"
    assert out["entries"][2]["provenance"]


# ── determinism + purity ───────────────────────────────────────────────────


def test_determinism_two_runs_deep_equal(on):
    first = on(_census_nested())
    second = run(_census_nested(), _candidates(), {FLAG: "1"})
    assert first == second
    # digest equality is asserted inside the deep-equal already; be explicit:
    assert first["digest"] == second["digest"]


def test_inputs_are_never_mutated(on):
    census = {"linkage": {"validated_without_consolidated_relation": 2,
                          "validated_without_consolidated_relation_ids": ["L-9"],
                          "validated_without_consolidated_relation_by_evidence_class":
                          {"extracted": 2},
                          "validated_without_consolidated_relation_by_reason":
                          {"subject_not_in_graph": 2}},
              "consolidated_relations": 189}
    candidates = _candidates()
    census_before = json.loads(json.dumps(census))
    candidates_before = json.loads(json.dumps(candidates))
    on(census, candidates)
    assert census == census_before
    assert candidates == candidates_before


# ── source-module guards (AST + tokens) ────────────────────────────────────


def test_module_ast_allowlist():
    tree = ast.parse(SOURCE_PATH.read_text())
    import_aliases = sorted(
        {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
    )
    import_froms = sorted(
        {
            (node.module, alias.name)
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
    )
    assert len(import_aliases) >= 1  # non-vacuous guard
    assert len(import_froms) >= 3  # non-vacuous guard
    assert import_aliases == ["hashlib", "json"]
    assert import_froms == [
        ("core.conflict_verdicts", "CONFLICT_STATE_CONFLICTING"),
        ("core.conflict_verdicts", "classify_candidates"),
        ("core.evidence_census", "LINKAGE_REASON_SUBJECT_ABSENT"),
    ]


def test_forbidden_writer_names_absent_from_source_tokens():
    source = SOURCE_PATH.read_text()
    names = {
        token.string
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.NAME
    }
    assert "run" in names  # non-vacuous guard: the module is the real one
    assert "classify_candidates" in names  # the classifier is actually called
    assert names.isdisjoint(_FORBIDDEN_NAMES)
