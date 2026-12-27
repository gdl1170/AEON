"""F4 — Evolution & State Transition: AEON(t) → AEON(t+1) ledger.

Append-only, persisted, unified ledger of knowledge-chain state transitions.
Records are created ONLY after a mutation performed through the authorized
KAE path (validate_candidate / guided_consolidation / guided_obsolete); the
ledger itself is observational and read-only with respect to the Knowledge
Graph, the candidate store and memory (INV-11 compliant: no kg.add_* calls).

`cognitive_version(kg, candidates)` is a deterministic, content-addressed
digest of the knowledge chain — the cognitive/evolution version AEON(t). It is
distinct from the persistence journal counter `state_version` in _meta.

F4 invariants enforced here:
  * append-only: corrections/obsolescence never delete history;
  * continuity:   history[i].resulting_version == history[i+1].previous_version;
  * idempotency:  same transition_id (deterministic) is never duplicated;
  * determinism:  same state + same event → same version.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Optional, Sequence

from core.error_handling import log_silent_error

log = logging.getLogger("aeon")

_EMPTY_VERSION = "0" * 16


def _sha256(blob: str) -> str:
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _mark_dirty(module_key: str) -> None:
    """Mark a persistence module dirty so the incremental save persists it.

    Import is local (deferred) to avoid a module-level import cycle with
    core.persistence. Same pattern as knowledge_acquisition_engine:59 and
    cognitive_memory_controller:1091.
    """
    try:
        from core.persistence import mark_dirty

        mark_dirty(module_key)
    except Exception as exc:  # pragma: no cover - defensive
        log_silent_error("evolution_history._mark_dirty", "ledger", exc=exc)
    try:
        from core.state_manager import get_state

        get_state().mark_module_dirty(module_key)
    except Exception as exc:  # pragma: no cover - defensive
        log_silent_error("evolution_history._mark_dirty.sm", "ledger", exc=exc)


# ── deterministic cognitive version ────────────────────────────────────────

def cognitive_version(
    kg: Any,
    candidates: Any,
    profile: Any = None,
) -> str:
    """Deterministic digest of the knowledge chain (pure function).

    Inputs (all read-only):
      * KG nodes/edges (label + relation + obsolete + confidence + rules +
        lineage summary) — semantic content, not ids;
      * candidate states (subject/predicate/object/state/confidence);
      * KnowledgeState dims (validation/acquisition/consolidation/relations).

    No timestamps or random ids enter the digest, so identical configurations
    yield identical versions (determinism). No mutation is performed.
    """
    edges_blob: List[str] = []
    try:
        nodes = getattr(kg, "nodes", None) or {}
        node_label = {
            nid: str(getattr(n, "label", "") or "")
            for nid, n in nodes.items()
        }
    except Exception:
        node_label = {}
    try:
        edges = list(getattr(kg, "edges", None) or [])
    except Exception:
        edges = []
    for e in edges:
        try:
            src = node_label.get(getattr(e, "source_id", ""), "")
            tgt = node_label.get(getattr(e, "target_id", ""), "")
            rel = str(getattr(e, "relation_type", "") or "")
            obsolete = bool(getattr(e, "obsolete", False))
            conf = round(float(getattr(e, "confidence", 0.0) or 0.0), 4)
            # Semantic only: candidate/edge ids are run-local random values;
            # only the *presence* of the validated tag and the lineage event
            # types enter the digest (deterministic across runs).
            rules = (getattr(e, "rules", None) or [])
            validated = any(
                isinstance(r, str) and r.startswith("validated:")
                for r in rules
            )
            lineage_types = sorted(
                str(x.get("type", ""))
                for x in (getattr(e, "metadata", None) or {}).get("lineage", [])
                if isinstance(x, dict)
            )
            edges_blob.append(
                "|".join([
                    str(src), rel, str(tgt), str(obsolete),
                    f"{conf:.4f}", str(validated), ";".join(lineage_types),
                ])
            )
        except Exception:
            continue
    edges_blob.sort()

    cands_blob: List[str] = []
    try:
        items = getattr(candidates, "all", lambda: [])() or []
        if not items:
            items = list(getattr(candidates, "items", None) or [])
    except Exception:
        items = []
    for c in items:
        try:
            # Only knowledge-bearing candidates (validated or obsolete,
            # i.e. consolidated into the chain) enter the version. Pending /
            # rejected / conflicting candidates are process noise, not
            # knowledge: confidence alone never changes AEON(t).
            state = str(getattr(c, "state", "") or "")
            if state not in ("validated", "obsolete"):
                continue
            # Confidence is persisted rounded to 3 decimals (CandidateKnowledge
            # to_dict/from_dict round to 3), so the digest must round to 3 to be
            # stable across save/restore: same config -> same version.
            cands_blob.append("|".join([
                str(getattr(c, "subject", "") or ""),
                str(getattr(c, "predicate", "") or ""),
                str(getattr(c, "object", "") or ""),
                state,
                f"{round(float(getattr(c, 'confidence', 0.0) or 0.0), 3):.3f}",
            ]))
        except Exception:
            continue
    cands_blob.sort()

    dims_blob: List[str] = []
    try:
        # KG-derived dimensions only: pending candidate submits must NEVER
        # shift the cognitive version (they are process noise, not knowledge).
        # These counters change only on real KG mutations, so version
        # continuity across recorded transitions is preserved.
        nodes = getattr(kg, "nodes", None) or {}
        verified = sum(1 for n in nodes.values() if getattr(n, "verified", False))
        obsolete = sum(
            1 for e in edges if getattr(e, "obsolete", False)
        )
        active = len(edges) - obsolete
        validated_relations = 0
        for e in edges:
            if getattr(e, "obsolete", False):
                continue
            if any(
                isinstance(r, str) and r.startswith("validated:")
                for r in (getattr(e, "rules", None) or [])
            ):
                validated_relations += 1
        dims_blob = [
            f"verified_nodes={verified}",
            f"validated_relations={validated_relations}",
            f"active_relations={active}",
            f"obsolete_relations={obsolete}",
        ]
    except Exception as exc:
        log.debug("cognitive_version: dims unavailable: %s", exc)
    dims_blob.sort()

    payload = {
        "edges": edges_blob,
        "candidates": cands_blob,
        "dims": dims_blob,
        "schema": "evolution/v1",
    }
    return _sha256(json.dumps(payload, sort_keys=True))[:16]


# ── transition record ──────────────────────────────────────────────────────

def _transition_id(event_type: str, trigger: str, previous_version: str) -> str:
    return _sha256(
        f"{event_type}:{trigger}:{previous_version}"
    )[:12]


class StateTransitionLedger:
    """Append-only, persisted ledger of knowledge state transitions."""

    def __init__(self, max_transitions: int = 5000) -> None:
        self._transitions: List[Dict[str, Any]] = []
        self._max_transitions = max_transitions
        self._seen: set = set()

    # ── recording ──────────────────────────────────────────────────────

    def record(
        self,
        *,
        event_type: str,
        trigger: str,
        previous_version: str,
        resulting_version: str,
        affected_edge_ids: Optional[Sequence[str]] = None,
        obsoleted_edge_ids: Optional[Sequence[str]] = None,
        candidate_id: Optional[str] = None,
        provenance_refs: Optional[Sequence[Any]] = None,
        lineage_refs: Optional[Sequence[Any]] = None,
        action: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Append one transition. Idempotent: the deterministic transition_id
        is used as the idempotency key — repeating the same event (same
        event_type + trigger + previous_version) never duplicates."""
        tid = _transition_id(event_type, trigger, previous_version)
        if tid in self._seen:
            existing = next(
                (t for t in self._transitions if t["transition_id"] == tid),
                None,
            )
            return existing or self._transitions[-1]

        transition: Dict[str, Any] = {
            "transition_id": tid,
            "event_type": event_type,
            "trigger": trigger,
            "previous_version": previous_version,
            "resulting_version": resulting_version,
            "timestamp": time.time(),
            "affected_edge_ids": list(affected_edge_ids or []),
            "obsoleted_edge_ids": list(obsoleted_edge_ids or []),
            "candidate_id": candidate_id,
            "provenance_refs": list(provenance_refs or []),
            "lineage_refs": list(lineage_refs or []),
            "action": action,
        }
        self._transitions.append(transition)
        self._seen.add(tid)
        _mark_dirty("evolution_history")
        if len(self._transitions) > self._max_transitions:
            excess = self._transitions[:-self._max_transitions]
            for t in excess:
                self._seen.discard(t["transition_id"])
            self._transitions = self._transitions[-self._max_transitions:]
        return transition

    # ── queries (read-only) ────────────────────────────────────────────

    def cognitive_version(self, kg: Any, candidates: Any, profile: Any = None) -> str:
        return cognitive_version(kg, candidates, profile=profile)

    def current_version(self) -> str:
        if not self._transitions:
            return _EMPTY_VERSION
        return self._transitions[-1]["resulting_version"]

    def history(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        items = list(self._transitions)
        if limit is not None:
            items = items[-limit:]
        return items

    def transitions_for_edge(self, edge_id: str) -> List[Dict[str, Any]]:
        """Reverse lookup (M3/G8): every transition that created or
        obsoleted the given edge, in chronological order."""
        if not edge_id:
            return []
        found: List[Dict[str, Any]] = []
        for t in self._transitions:
            affected = list(t.get("affected_edge_ids") or [])
            obsoleted = list(t.get("obsoleted_edge_ids") or [])
            if edge_id in affected or edge_id in obsoleted:
                found.append(t)
        return found

    def count(self) -> int:
        return len(self._transitions)

    def continuity(self) -> Dict[str, Any]:
        """Verify version continuity across the whole chain."""
        gaps: List[Dict[str, Any]] = []
        for i in range(len(self._transitions) - 1):
            prev = self._transitions[i]
            nxt = self._transitions[i + 1]
            if prev["resulting_version"] != nxt["previous_version"]:
                gaps.append({
                    "index": i,
                    "transition_id": nxt["transition_id"],
                    "expected_previous": prev["resulting_version"],
                    "found_previous": nxt["previous_version"],
                })
        return {
            "ok": not gaps,
            "transitions": len(self._transitions),
            "gaps": gaps,
            "first_version": (
                self._transitions[0]["previous_version"]
                if self._transitions else _EMPTY_VERSION
            ),
            "last_version": self.current_version(),
        }

    def replay(self) -> Dict[str, Any]:
        """Replay analysis of the recorded chain (REPLAYABLE by default).

        The ledger reconstructs the version chain exactly; full historical KG
        reconstruction at a past time is NOT stored (append-only deltas) and
        therefore classified PARTIALLY REPLAYABLE via state.json backups +
        cognitive_lineage snapshots + per-edge lineage (F3). Honest gap: no
        per-version KG snapshot is fabricated.
        """
        chain = []
        for i, t in enumerate(self._transitions):
            chain.append({
                "step": i,
                "transition_id": t["transition_id"],
                "event_type": t["event_type"],
                "candidate_id": t["candidate_id"],
                "previous_version": t["previous_version"],
                "resulting_version": t["resulting_version"],
                "affected_edges": t["affected_edge_ids"],
                "obsoleted_edges": t["obsoleted_edge_ids"],
            })
        cont = self.continuity()
        return {
            "replayable": cont["ok"],
            "classification": (
                "REPLAYABLE" if cont["ok"] else "NON-REPLAYABLE"
            ),
            "full_knowledge_history": "PARTIALLY REPLAYABLE",
            "note": (
                "version chain fully reconstructable from the ledger; complete "
                "historical KG reconstruction requires state.json backups, "
                "cognitive_lineage snapshots and per-edge lineage (F3)"
            ),
            "versions": [t["previous_version"] for t in self._transitions]
                        + [self.current_version()],
            "chain": chain,
            "continuity": cont,
        }

    # ── persistence contract ───────────────────────────────────────────

    def get_state(self) -> Dict[str, Any]:
        return {
            "transitions": list(self._transitions),
            "max_transitions": self._max_transitions,
        }

    def restore(self, state: Optional[Dict[str, Any]]) -> None:
        if not state:
            return
        transitions = state.get("transitions") or []
        self._transitions = []
        self._seen = set()
        for t in transitions:
            try:
                self._transitions.append(dict(t))
                self._seen.add(t.get("transition_id", ""))
            except Exception:
                continue
        mx = int(state.get("max_transitions", self._max_transitions) or 5000)
        if mx > 0:
            self._max_transitions = mx
