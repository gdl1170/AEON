"""What was decided about each piece of knowledge, and when.

The graph is never touched from here. The ledger keeps, in its own governed
file, every change of state with its reason, the decisions of the people who
reviewed something, the conflicts with their history and a measure over time.
Entries are only added. An unreadable file is reported and never overwritten.
"""
from __future__ import annotations

import copy
import json
import threading
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional

from core.quality.conflicts import DETECTED, OPEN, SUPERSEDED, next_state
from core.state_artifacts import state_artifact_path, write_state_artifact

ARTIFACT = "cognitive_quality.json"
SCHEMA = "cognitive-quality/1"
#: One point of the trend per hour is enough.
SNAPSHOT_EVERY = 3600.0

CONFIRMED, REJECTED, IN_REVIEW, REOPENED, CORRECTED = "confirmed", "rejected", "in_review", "reopened", "corrected"
DECISIONS = {
    CONFIRMED: "confermata da una persona", REJECTED: "respinta da una persona",
    IN_REVIEW: "in revisione", REOPENED: "da rivedere", CORRECTED: "sostituita da una versione corretta",
}


def _empty() -> Dict[str, Any]:
    return {"schema": SCHEMA, "states": {}, "history": {}, "reviews": {}, "conflicts": {}, "snapshots": []}


class QualityLedger:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._data: Optional[Dict[str, Any]] = None
        self._path = ""
        self.error = ""

    def _load(self) -> Dict[str, Any]:
        path = state_artifact_path(ARTIFACT)
        if self._data is None or path != self._path:
            self._path, self.error = path, ""
            try:
                with open(path, encoding="utf-8") as fh:
                    self._data = {**_empty(), **json.load(fh)}
            except FileNotFoundError:
                self._data = _empty()
            except (OSError, ValueError, TypeError) as exc:
                self.error = f"registro della qualità illeggibile: {type(exc).__name__}"
                self._data = _empty()
        return self._data

    def _write(self, operation: str) -> Dict[str, Any]:
        if self.error:
            return {"written": False, "reason": "ledger_unreadable"}
        outcome = write_state_artifact(ARTIFACT, self._data, indent=None, operation=operation)
        return {"written": bool(outcome.written), "reason": outcome.reason}

    # reading ---------------------------------------------------------------------

    def decision(self, item_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            entries = self._load()["reviews"].get(item_id)
            return dict(entries[-1]) if entries else None

    def decisions(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v[-1]) for k, v in self._load()["reviews"].items() if v}

    def history(self, item_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            data = self._load()
            return copy.deepcopy(data["history"].get(item_id, []) + data["reviews"].get(item_id, []))

    def conflicts(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._load()["conflicts"])

    def snapshots(self) -> List[Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._load()["snapshots"])

    # writing ---------------------------------------------------------------------

    def record(self, states: Mapping[str, Mapping[str, Any]], conflicts: Iterable[Mapping[str, Any]],
               snapshot: Mapping[str, Any], at: Optional[float] = None) -> Dict[str, Any]:
        """Keep what changed since the last census. ``states``: id -> last transition."""
        now = time.time() if at is None else at
        with self._lock:
            data = self._load()
            changed = 0
            for item, step in states.items():
                if data["states"].get(item) != step["state"]:
                    entry = {**step, "previous": data["states"].get(item), "at": now}
                    data["history"].setdefault(item, []).append(entry)
                    data["states"][item] = step["state"]
                    changed += 1
            found = {c["id"]: c for c in conflicts}
            for cid, conflict in found.items():
                kept = data["conflicts"].get(cid)
                if kept is None:
                    data["conflicts"][cid] = {**conflict, "state": DETECTED, "history": [
                        _step(None, DETECTED, now, "trovato dal controllo", "conflict detection")]}
                    changed += 1
                elif kept["state"] == SUPERSEDED:
                    self._move(kept, DETECTED, now, "si è ripresentato", "conflict detection")
                    changed += 1
            for cid, kept in data["conflicts"].items():
                if cid not in found and kept["state"] in OPEN:
                    self._move(kept, SUPERSEDED, now, "una delle versioni non è più attiva", "conflict detection")
                    changed += 1
            shots = data["snapshots"]
            fresh = {**snapshot, "at": now}
            if not shots or {k: v for k, v in shots[-1].items() if k != "at"} != dict(snapshot):
                if len(shots) > 1 and now - shots[-2]["at"] < SNAPSHOT_EVERY:
                    shots[-1] = fresh
                else:
                    shots.append(fresh)
                changed += 1
            outcome = self._write("census") if changed else {"written": False, "reason": "unchanged"}
            return {**outcome, "changes": changed}

    @staticmethod
    def _move(conflict: Dict[str, Any], state: str, at: float, reason: str, module: str, by: str = "") -> None:
        conflict["history"].append(_step(conflict["state"], next_state(conflict["state"], state), at, reason, module, by))
        conflict["state"] = state

    def set_conflict(self, conflict_id: str, state: str, by: str, note: str = "") -> Dict[str, Any]:
        with self._lock:
            conflict = self._load()["conflicts"].get(conflict_id)
            if conflict is None:
                raise KeyError(conflict_id)
            self._move(conflict, state, time.time(), note or "deciso da una persona", "review", by)
            return {**copy.deepcopy(conflict), **self._write("conflict_review")}

    def review(self, item_id: str, decision: str, by: str, note: str = "", statement: str = "") -> Dict[str, Any]:
        if decision not in DECISIONS:
            raise ValueError(f"unknown decision: {decision}")
        with self._lock:
            entry = {"decision": decision, "by": by, "at": time.time(), "note": note[:500], "statement": statement,
                     "module": "review"}
            self._load()["reviews"].setdefault(item_id, []).append(entry)
            return {**entry, **self._write("review")}


def _step(previous: Optional[str], state: str, at: float, reason: str, module: str, by: str = "") -> Dict[str, Any]:
    return {"previous": previous, "state": state, "at": at, "reason": reason, "module": module, "by": by}
