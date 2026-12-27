"""F1 — declared-only reflection registry.

``run(census_summary, candidates, env=None)`` returns ``None`` when the flag is
absent or not recognized, and the full declared-only registry when ON. The
wiring layer owns ``os.environ``; this module never reads it. Zero LLM, zero KG
writers: gate1 counters are an exact passthrough of the single conflict
classifier and gate2 counters of the single evidence census.
"""

import hashlib
import json

from core.conflict_verdicts import (
    CONFLICT_STATE_CONFLICTING,
    classify_candidates,
)
from core.evidence_census import LINKAGE_REASON_SUBJECT_ABSENT

FLAG = "AEON_REFLECTION_CYCLE"

_TRUTHY_VALUES = frozenset({"1", "true", "yes", "on"})

_SCHEMA = "reflection-registry/v1"

_LINKAGE_COUNT = "validated_without_consolidated_relation"
_LINKAGE_IDS = "validated_without_consolidated_relation_ids"
_LINKAGE_CLASSES = "validated_without_consolidated_relation_by_evidence_class"
_LINKAGE_REASONS = "validated_without_consolidated_relation_by_reason"

_GATE_CONFLICT = "declare_conflict"
_GATE_LINKAGE = "subject_not_in_graph"
_GATE_CYCLE = "reflective_cycle_open"

_CYCLE_STATE = "open"
_CYCLE_REFERENCES = ["asc_2", "pscr_8"]

_PROVENANCE_CONFLICT = "core.conflict_verdicts.classify_candidates"
_PROVENANCE_LINKAGE = "core.evidence_census.linkage"
_PROVENANCE_CYCLE = "declared_reflection_cycle_gate"

_REMEDY_DECLARED = "declared"


def _canon(obj):
    """Canonical JSON text: sorted keys, compact, non-ASCII preserved."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _copy(value):
    """Deep-copy a JSON-shaped value; the inputs are never mutated."""
    return json.loads(json.dumps(value))


def _reflective_gate_enabled(env):
    if not isinstance(env, dict):
        return False
    raw = env.get(FLAG)
    if not isinstance(raw, str):
        return False
    return raw.strip().lower() in _TRUTHY_VALUES


def _int_field(mapping, key):
    value = mapping.get(key)
    if isinstance(value, int) and not isinstance(value, bool):
        return int(value)
    return 0


def _mapping_field(mapping, key):
    value = mapping.get(key)
    if isinstance(value, dict):
        return dict(value)
    return {}


def _ids_field(mapping, key):
    value = mapping.get(key)
    if isinstance(value, list):
        return list(value)
    return []


def _entry_id(payload):
    """Content-derived identifier: ``refl:`` + sha1(canon(entry-without-id))."""
    body = {key: value for key, value in payload.items() if key != "id"}
    return "refl:" + hashlib.sha1(_canon(body).encode("utf-8")).hexdigest()[:16]


def run(census_summary, candidates, env=None):
    """Return the declared-only reflection registry when ON, ``None`` when OFF."""
    if not _reflective_gate_enabled(env):
        return None

    summary = _copy(census_summary) if isinstance(census_summary, dict) else {}
    candidate_list = _copy(candidates) if isinstance(candidates, list) else []

    # ── gate1 — declared conflict (single classifier, exact passthrough) ─────
    classifier_counters = classify_candidates(candidate_list)
    conflict_ids = sorted(
        item["id"]
        for item in candidate_list
        if isinstance(item, dict)
        and item.get("state") == CONFLICT_STATE_CONFLICTING
        and "id" in item
    )
    gate1 = {
        "gate": _GATE_CONFLICT,
        "counters": classifier_counters,
        "candidate_ids": conflict_ids,
        "remedy_status": _REMEDY_DECLARED,
        "provenance": _PROVENANCE_CONFLICT,
    }

    # ── gate2 — subject_not_in_graph (single census linkage, honest zeroes) ──
    nested = summary.get("linkage")
    if not isinstance(nested, dict):
        nested = {}
    combined = {}
    for key in (_LINKAGE_COUNT, _LINKAGE_IDS, _LINKAGE_CLASSES, _LINKAGE_REASONS):
        if key in summary:
            combined[key] = summary[key]
        elif key in nested:
            combined[key] = nested[key]

    gate2_counters = {
        _LINKAGE_COUNT: _int_field(combined, _LINKAGE_COUNT),
        _LINKAGE_CLASSES: _mapping_field(combined, _LINKAGE_CLASSES),
        _LINKAGE_REASONS: _mapping_field(combined, _LINKAGE_REASONS),
    }
    gate2 = {
        "gate": _GATE_LINKAGE,
        "counters": gate2_counters,
        "candidate_ids": sorted(_ids_field(combined, _LINKAGE_IDS)),
        "remedy_status": _REMEDY_DECLARED,
        "provenance": _PROVENANCE_LINKAGE,
    }

    # ── gate3 — open reflective cycle declaration ────────────────────────────
    gate3 = {
        "gate": _GATE_CYCLE,
        "cycle_state": _CYCLE_STATE,
        "references": list(_CYCLE_REFERENCES),
        "counters": {"closed_cycles": 0},
        "remedy_status": _REMEDY_DECLARED,
        "provenance": _PROVENANCE_CYCLE,
    }

    entries = []
    for payload in (gate1, gate2, gate3):
        entry = dict(payload)
        entry["id"] = _entry_id(payload)
        entries.append(entry)

    declared_remedies = {
        _GATE_CONFLICT: len(conflict_ids),
        _GATE_LINKAGE: int(
            gate2_counters[_LINKAGE_REASONS].get(
                LINKAGE_REASON_SUBJECT_ABSENT
            )
            or 0
        ),
        _GATE_CYCLE: 1,
    }

    return {
        "schema": _SCHEMA,
        "enabled": True,
        "entry_count": len(entries),
        "entries": entries,
        "counters": {
            "declared_remedies": declared_remedies,
            "executed_remedies": 0,
        },
        "digest": hashlib.sha256(_canon(entries).encode("utf-8")).hexdigest(),
    }
