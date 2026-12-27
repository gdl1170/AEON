"""F2/F4: persistence and read side of the declared-only reflection registry.

``core.reflection_cycle`` stays a pure function by contract (its test pins its
imports and forbids writer names), so the gated write lives here. The registry
is declared-only: nothing in this module executes a remedy, and it never writes
the Knowledge Graph or the CandidateStore.

Reading computes the registry regardless of ``AEON_REFLECTION_CYCLE``: the flag
says whether a cycle is switched on, not whether its findings may be looked at.
``enabled`` in the result reports the real flag, and ``persisted`` says whether
a copy is on disk.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Mapping, Optional

from core.reflection_cycle import FLAG, run
from core.state_artifacts import (
    refusal_counts,
    state_artifact_path,
    write_state_artifact,
)

ARTIFACT = "reflection_registry.json"
_READ_ENV = {FLAG: "1"}


def build_registry(census_summary: Any, candidates: Any,
                   env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """The live registry, with ``enabled`` stating the real flag value."""
    registry = run(census_summary, candidates, env=dict(_READ_ENV))
    registry["enabled"] = run({}, [], env=dict(env or {})) is not None
    return registry


def read_persisted() -> Optional[Dict[str, Any]]:
    """The registry on disk, or ``None`` when absent or unreadable."""
    try:
        with open(state_artifact_path(ARTIFACT), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def persistence_report(registry: Mapping[str, Any]) -> Dict[str, Any]:
    """Whether this registry is on disk. A stale copy is reported, not hidden."""
    stored = read_persisted()
    if stored is None:
        return {"persisted": False, "persisted_digest": None,
                "matches_live": False, "persisted_at": None}
    try:
        persisted_at: Optional[float] = os.path.getmtime(state_artifact_path(ARTIFACT))
    except OSError:
        persisted_at = None
    digest = stored.get("digest")
    return {"persisted": True, "persisted_digest": digest,
            "matches_live": digest == registry.get("digest"),
            "persisted_at": persisted_at}


def persist_registry(registry: Mapping[str, Any]) -> Dict[str, Any]:
    """Write through the sidecar gate. A refused write is returned, never raised."""
    outcome = write_state_artifact(ARTIFACT, dict(registry), operation="reflection_run")
    return {
        "written": bool(outcome.written),
        "reason": outcome.reason,
        "refusals_for_reason": 0 if outcome.written
        else int(refusal_counts().get(outcome.reason, 0)),
    }
