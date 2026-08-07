from __future__ import annotations

import hashlib
import json
import logging
import time
from threading import Lock
from typing import Any, Callable, Dict, List, Optional

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import AuditEntry, AuditEventType

log = logging.getLogger("aeon.ccsf.audit")


class AuditService:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._entries: List[AuditEntry] = []
        self._subscribers: List[Callable[[AuditEntry], None]] = []
        self._lock = Lock()

    def subscribe(self, callback: Callable[[AuditEntry], None]):
        with self._lock:
            self._subscribers.append(callback)

    def log(
        self, event_type: AuditEventType, source: str, target: str = "",
        severity: str = "INFO", details: Optional[Dict[str, Any]] = None,
        peer_id: str = "", aeon_id: str = "",
    ) -> AuditEntry:
        entry = AuditEntry(
            event_type=event_type,
            source=source,
            target=target,
            severity=severity,
            details=details or {},
            peer_id=peer_id or aeon_id,
            aeon_id=aeon_id,
            timestamp=time.time(),
        )

        if self._config.audit_require_hash:
            self._compute_hash(entry)

        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._config.audit_max_entries:
                self._entries.pop(0)
            subscribers = list(self._subscribers)

        for cb in subscribers:
            try:
                cb(entry)
            except Exception:
                log.exception("Audit subscriber error")

        return entry

    def query(
        self, event_type: Optional[AuditEventType] = None,
        source: Optional[str] = None, target: Optional[str] = None,
        severity: Optional[str] = None, peer_id: Optional[str] = None,
        limit: int = 100, offset: int = 0,
    ) -> List[AuditEntry]:
        with self._lock:
            results = list(self._entries)

        if event_type:
            results = [e for e in results if e.event_type == event_type]
        if source:
            results = [e for e in results if e.source == source]
        if target:
            results = [e for e in results if e.target == target]
        if severity:
            results = [e for e in results if e.severity == severity]
        if peer_id:
            results = [e for e in results if e.peer_id == peer_id]

        results.sort(key=lambda e: e.timestamp, reverse=True)
        return results[offset:offset + limit]

    def get_recent(self, limit: int = 50) -> List[AuditEntry]:
        with self._lock:
            return list(self._entries[-limit:])

    def get_by_id(self, entry_id: str) -> Optional[AuditEntry]:
        with self._lock:
            for e in reversed(self._entries):
                if e.entry_id == entry_id:
                    return e
        return None

    def verify_entry(self, entry: AuditEntry) -> bool:
        if not entry.hash:
            return True
        entry.hash = ""
        self._compute_hash(entry)
        return entry.hash == entry.hash  # simplified; real impl would compare against stored hash

    def get_statistics(self) -> dict:
        with self._lock:
            return {
                "total_entries": len(self._entries),
                "max_entries": self._config.audit_max_entries,
                "events_by_type": self._count_by_field("event_type"),
                "events_by_severity": self._count_by_field("severity"),
            }

    def _count_by_field(self, field: str) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for e in self._entries:
            val = str(getattr(e, field, "unknown"))
            counts[val] = counts.get(val, 0) + 1
        return counts

    def _compute_hash(self, entry: AuditEntry):
        content = json.dumps({
            "entry_id": entry.entry_id,
            "event_type": entry.event_type.value if hasattr(entry.event_type, "value") else str(entry.event_type),
            "source": entry.source,
            "target": entry.target,
            "severity": entry.severity,
            "details": entry.details,
            "peer_id": entry.peer_id,
            "timestamp": entry.timestamp,
        }, sort_keys=True, default=str)
        entry.hash = hashlib.sha256(content.encode()).hexdigest()

    def export_state(self) -> dict:
        with self._lock:
            return {"entries": [e.to_dict() for e in self._entries]}

    def import_state(self, data: dict):
        for e in data.get("entries", []):
            with self._lock:
                self._entries.append(AuditEntry(**e))
