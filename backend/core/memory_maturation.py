"""F5 — Memory Maturation & Cognitive Memory Lifecycle.

Formalizes the *observable* maturation of memory items WITHOUT granting the
memory any epistemic authority. Memory maturation is a change of mnemonic
state; it is NOT knowledge creation. This module is read-only with respect to
the Knowledge Graph, the candidate store, KnowledgeState and the evolution
ledger (INV-11 / INV-F5-01): it never calls ``safe_add_*``, never sets
``verified``, never builds KnowledgeState, never records an AEON transition.

States (derived from the real CMC ``MemoryActivationState`` + access metrics):

    CREATED → ACTIVE → REINFORCED → STABLE → DECAYING → DORMANT → ARCHIVED

Only ``REINFORCED`` / ``DORMANT`` / ``ARCHIVED`` are F5 additions; the existing
four-state decay gradient (STRONG → WEAK → LATENT → INACTIVE) is preserved and
made observable. Nothing here deletes memory, and nothing here promotes memory
to knowledge.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# ── maturation states ────────────────────────────────────────────────────────


class MemoryMaturationState(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    REINFORCED = "reinforced"
    STABLE = "stable"
    DECAYING = "decaying"
    DORMANT = "dormant"
    ARCHIVED = "archived"


_MATURATION_ORDER: Dict[str, int] = {
    MemoryMaturationState.CREATED.value: 0,
    MemoryMaturationState.ACTIVE.value: 1,
    MemoryMaturationState.REINFORCED.value: 2,
    MemoryMaturationState.STABLE.value: 3,
    MemoryMaturationState.DECAYING.value: 4,
    MemoryMaturationState.DORMANT.value: 5,
    MemoryMaturationState.ARCHIVED.value: 6,
}


class MaturationTrigger(str, Enum):
    CREATION = "creation"
    RETRIEVAL = "retrieval"
    REINFORCEMENT = "reinforcement"
    REACTIVATION = "reactivation"
    DECAY = "decay"
    ARCHIVAL = "archival"
    MANUAL = "manual"


# ── maturation record ────────────────────────────────────────────────────────


@dataclass
class MemoryMaturationRecord:
    record_id: str
    entry_id: str
    previous_state: str
    new_state: str
    trigger: str
    timestamp: float
    provenance: str = ""
    lineage_ref: str = ""
    confidence_delta: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "entry_id": self.entry_id,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "trigger": self.trigger,
            "timestamp": self.timestamp,
            "provenance": self.provenance,
            "lineage_ref": self.lineage_ref,
            "confidence_delta": round(float(self.confidence_delta), 4),
            "metadata": self.metadata,
        }


class MemoryMaturationLedger:
    """Append-only, observable ledger of memory maturation transitions.

    Persisted with the CMC (module key ``"cmc"``) so that maturation is never
    lost silently and survives restart. Deterministic record ids keep repeated
    records idempotent.
    """

    def __init__(self, max_records: int = 5000) -> None:
        self._records: List[MemoryMaturationRecord] = []
        self._max_records = max_records

    def record(
        self,
        *,
        entry_id: str,
        previous_state: str,
        new_state: str,
        trigger: str,
        provenance: str = "",
        lineage_ref: str = "",
        confidence_delta: float = 0.0,
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[float] = None,
    ) -> MemoryMaturationRecord:
        import hashlib
        ts = timestamp if timestamp is not None else time.time()
        seed = f"{entry_id}:{previous_state}:{new_state}:{trigger}:{ts:.3f}"
        record_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
        record = MemoryMaturationRecord(
            record_id=record_id,
            entry_id=entry_id,
            previous_state=previous_state,
            new_state=new_state,
            trigger=trigger,
            timestamp=ts,
            provenance=provenance,
            lineage_ref=lineage_ref,
            confidence_delta=confidence_delta,
            metadata=metadata or {},
        )
        self._records.append(record)
        if len(self._records) > self._max_records:
            self._records = self._records[-self._max_records:]
        return record

    def history(self, entry_id: Optional[str] = None) -> List[Dict[str, Any]]:
        records = self._records
        if entry_id:
            records = [
                r for r in records
                if (r.entry_id if isinstance(r, MemoryMaturationRecord) else r["entry_id"]) == entry_id
            ]
        return [r.to_dict() if isinstance(r, MemoryMaturationRecord) else r for r in records]

    def count(self) -> int:
        return len(self._records)

    def continuity(self) -> Dict[str, Any]:
        """The maturation chain of every entry is contiguous (states never jump
        backwards). Returns ok + gaps."""
        gaps: List[Dict[str, Any]] = []
        per_entry: Dict[str, List[MemoryMaturationRecord]] = {}
        for r in self._records:
            per_entry.setdefault(r.entry_id, []).append(r)
        for entry_id, records in per_entry.items():
            ordered = sorted(records, key=lambda r: r.timestamp)
            for prev, nxt in zip(ordered, ordered[1:]):
                if _MATURATION_ORDER.get(nxt.new_state, 0) < _MATURATION_ORDER.get(prev.new_state, 0):
                    gaps.append({
                        "entry_id": entry_id,
                        "from": prev.new_state,
                        "to": nxt.new_state,
                        "record_id": nxt.record_id,
                    })
        return {"ok": not gaps, "gaps": gaps, "records": len(self._records)}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_records": self._max_records,
            "records": [r.to_dict() for r in self._records],
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        for rd in data.get("records", []):
            if not isinstance(rd, dict) or not rd.get("record_id"):
                continue
            self._records.append(MemoryMaturationRecord(
                record_id=rd.get("record_id", ""),
                entry_id=rd.get("entry_id", ""),
                previous_state=rd.get("previous_state", ""),
                new_state=rd.get("new_state", ""),
                trigger=rd.get("trigger", ""),
                timestamp=rd.get("timestamp", 0.0),
                provenance=rd.get("provenance", ""),
                lineage_ref=rd.get("lineage_ref", ""),
                confidence_delta=rd.get("confidence_delta", 0.0),
                metadata=rd.get("metadata", {}),
            ))


# ── pure derivation of the maturation state from a real memory entry ────────


def maturation_state_of(entry: Any) -> MemoryMaturationState:
    """Derive the observable maturation state from a real MemoryEntry.

    Read-only and deterministic: uses only existing fields
    (``activation_state``, ``access_count``, ``reactivation_count``,
    ``latent_since``, and the F5 ``archived`` flag when present). Never
    mutates the entry and never touches the KG / candidate / knowledge state.
    """
    if entry is None:
        return MemoryMaturationState.CREATED

    archived = bool(getattr(entry, "archived", False))
    if archived:
        return MemoryMaturationState.ARCHIVED

    activation = getattr(entry, "activation_state", "") or ""
    try:
        activation = activation.value if hasattr(activation, "value") else activation
    except Exception as exc:
        log.debug("memory_maturation: cannot normalize activation state: %s", exc)
    activation = str(activation).lower()

    access_count = int(getattr(entry, "access_count", 0) or 0)
    reactivation_count = int(getattr(entry, "reactivation_count", 0) or 0)
    latent_since = getattr(entry, "latent_since", None)

    if activation in ("latent", "inactive"):
        if latent_since is not None:
            try:
                age = time.time() - float(latent_since)
                if age >= 86400.0:
                    return MemoryMaturationState.DORMANT
            except Exception as exc:
                log.debug("memory_maturation: cannot parse latent_since: %s", exc)
        return MemoryMaturationState.DECAYING

    if activation in ("strong", "weak"):
        if reactivation_count > 0 and access_count >= 5:
            return MemoryMaturationState.STABLE
        if access_count >= 2 or reactivation_count > 0:
            return MemoryMaturationState.REINFORCED
        return MemoryMaturationState.ACTIVE

    return MemoryMaturationState.ACTIVE


# ── maturation helper ────────────────────────────────────────────────────────


class MemoryMaturation:
    """Observability contract over the existing memory lifecycle.

    ``note(entry, trigger, ...)`` derives the current maturation state and
    records a transition in the ledger when the state changed. It is a pure
    observer: it never mutates the KG / candidate store / knowledge state and
    it never promotes memory to knowledge.
    """

    def __init__(self, ledger: Optional[MemoryMaturationLedger] = None) -> None:
        self._ledger = ledger or MemoryMaturationLedger()

    @property
    def ledger(self) -> MemoryMaturationLedger:
        return self._ledger

    def note(
        self,
        entry: Any,
        trigger: str = MaturationTrigger.MANUAL.value,
        provenance: str = "",
        lineage_ref: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[MemoryMaturationRecord]:
        if entry is None:
            return None
        state = maturation_state_of(entry)
        previous = str(getattr(entry, "_maturation_state", "") or "")
        if previous and previous == state.value:
            return None
        if not previous:
            previous = MemoryMaturationState.CREATED.value
        entry._maturation_state = state.value  # type: ignore[attr-defined]
        return self._ledger.record(
            entry_id=getattr(entry, "entry_id", "") or getattr(entry, "id", ""),
            previous_state=previous,
            new_state=state.value,
            trigger=trigger,
            provenance=provenance,
            lineage_ref=lineage_ref,
            confidence_delta=0.0,
            metadata=metadata,
        )

    def state(self, entry: Any) -> str:
        return maturation_state_of(entry).value

    def summary(self, entries: List[Any]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for e in entries:
            s = maturation_state_of(e).value
            counts[s] = counts.get(s, 0) + 1
        return counts
