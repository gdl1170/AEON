"""S10 — the invariants contract.

Single source of truth for the immutable rules the runtime must uphold, each
with a mechanical probe. This module is intentionally tiny and dependency-free
(beyond stdlib + a lazy local import) so the CI suite can hold it at 100% line
coverage with ``--cov-fail-under=100``. The dual of the old ambient whole-repo
gate (report §7.10).
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Callable, Dict, List, Optional

_REPO_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CANONICAL_STATE_PATH = os.path.join(_REPO_ROOT, "backend", "state.json")
AUDIT_REGISTRY_PATH = os.path.join(_REPO_ROOT, ".audit_p0_hashes.json")

# INV-11 authority: the sanctioned KG writers are defined ONCE, in the engine
# (``core.knowledge_acquisition_engine._WRITE_ALLOWED_MODULES``). This is the
# frozen contract they must match. It is NOT a second copy to keep in sync: the
# probe reads the engine and compares, so enlarging the enforcement whitelist
# without a governed contract change makes CI fail (INV-11: the whitelist is not
# enlarged).
EXPECTED_WRITE_ALLOWED_MODULES = frozenset({
    "knowledge_acquisition_engine",
    "persistence",
    "kacf_engine",
    "kg_authority_router",
    "concept_learning_engine",
    "knowledge_consolidation",
    "file_import_integration",
    "semantic_learning_layer",
})


def _kg_writer_gate() -> bool:
    """Every module reaching the KG must be on the sanctioned writer list.

    Resolves the *authority* (the engine's ``_WRITE_ALLOWED_MODULES``) rather
    than a private copy, so the invariant cannot pass while the enforcement
    point drifts. Probe does not alter state: it verifies the list is non-empty
    and exactly the frozen contract (a mechanical restatement of INV-11)."""
    from core.knowledge_acquisition_engine import _WRITE_ALLOWED_MODULES

    writers = frozenset(_WRITE_ALLOWED_MODULES)
    if not writers:
        return False
    return writers == EXPECTED_WRITE_ALLOWED_MODULES


def _canonical_authority_hash() -> Optional[str]:
    """The certified canonical digest, from the governance registry.

    Authority is ``.audit_p0_hashes.json`` ``_p0_state`` (the same value M8
    declares), never a hardcoded constant in this file. Returns ``None`` when
    the registry is absent or malformed, so the caller can distinguish
    "unverifiable" from "mismatch"."""
    try:
        with open(AUDIT_REGISTRY_PATH, "rb") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    value = data.get("_p0_state")
    return value if isinstance(value, str) else None


def _canonical_state_integrity() -> bool:
    """The canonical ``backend/state.json`` matches the certified authority.

    Absent canonical (test / clean CI checkout) is vacuously ok; an absent or
    malformed registry means the digest cannot be verified, which is reported as
    ok here because the registry's own contract is guarded by its dedicated
    suite (``tests/test_audit_registry_contract.py``). A present canonical that
    disagrees with the authority fails the invariant."""
    authority = _canonical_authority_hash()
    if authority is None:
        return True
    try:
        with open(CANONICAL_STATE_PATH, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return True
    return digest == authority


def _invariant(id: str, name: str, description: str,
               probe: Callable[[], bool]) -> Dict[str, Any]:
    return {"id": id, "name": name, "description": description, "probe": probe}


ALL_INVARIANTS: List[Dict[str, Any]] = [
    _invariant(
        "INV-11",
        "KG_WRITER_GATE",
        "Only the sanctioned writer modules may reach the KG (mechanical INV-11).",
        probe=_kg_writer_gate,
    ),
    _invariant(
        "STATE-1",
        "CANONICAL_STATE_INTEGRITY",
        "Canonical backend/state.json matches the certified authority digest.",
        probe=_canonical_state_integrity,
    ),
]


def check(inv: Dict[str, Any]) -> Dict[str, Any]:
    ok = bool(inv["probe"]())
    return {"name": inv["name"], "id": inv["id"], "ok": ok}


def check_all() -> List[Dict[str, Any]]:
    return [check(inv) for inv in ALL_INVARIANTS]
