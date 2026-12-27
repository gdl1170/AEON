from __future__ import annotations

import hashlib
import json
import logging
import os
from threading import Lock
from typing import Any, Dict, List, Optional

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.models import AuditEntry, AuditEventType
from core.state_artifacts import write_state_artifact

log = logging.getLogger("aeon.aeml.audit")


class AuditService:
    def __init__(self, config: AEMLConfig):
        self._config = config
        self._lock = Lock()
        self._entries: List[AuditEntry] = []
        self._audit_path = os.path.join(config.audit_dir, "audit_log.json")
        os.makedirs(config.audit_dir, exist_ok=True)
        self._load()

    def _load(self) -> None:
        if os.path.exists(self._audit_path):
            try:
                with open(self._audit_path) as f:
                    data = json.load(f)
                for item in data:
                    try:
                        entry = AuditEntry(
                            event_type=AuditEventType(item["event_type"]),
                            user=item["user"],
                            aeon_id=item["aeon_id"],
                            export_id=item.get("export_id", ""),
                            details=item.get("details", {}),
                            hash_value=item.get("hash", ""),
                            signature=item.get("signature", ""),
                            timestamp=item["timestamp"],
                            entry_id=item["entry_id"],
                        )
                        self._entries.append(entry)
                    except Exception:
                        continue
                log.info("Loaded %d audit entries", len(self._entries))
            except Exception as e:
                log.warning("Failed to load audit log: %s", e)

    def _save(self) -> None:
        try:
            data = [e.to_dict() for e in self._entries[-self._config.audit_max_entries:]]
            write_state_artifact(self._audit_path, data, indent=2, artifact="audit_log.json")
        except Exception as e:
            log.error("Failed to save audit log: %s", e)

    def _compute_hash(self, entry: AuditEntry) -> str:
        data = json.dumps({
            "event_type": entry.event_type.value,
            "user": entry.user,
            "aeon_id": entry.aeon_id,
            "export_id": entry.export_id,
            "details": entry.details,
            "timestamp": entry.timestamp,
        }, sort_keys=True).encode()
        return hashlib.sha256(data).hexdigest()

    def log(
        self,
        event_type: AuditEventType,
        user: str,
        aeon_id: str,
        export_id: str = "",
        details: Optional[Dict[str, Any]] = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            event_type=event_type,
            user=user,
            aeon_id=aeon_id,
            export_id=export_id,
            details=details or {},
        )
        entry.hash_value = self._compute_hash(entry)

        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._config.audit_max_entries:
                self._entries = self._entries[-self._config.audit_max_entries:]
            self._save()

        log.info("Audit: %s by %s on %s", event_type.value, user, aeon_id)
        return entry

    def get_entries(
        self,
        limit: int = 100,
        event_type: Optional[AuditEventType] = None,
        aeon_id: Optional[str] = None,
    ) -> List[AuditEntry]:
        entries = list(self._entries)
        if event_type:
            entries = [e for e in entries if e.event_type == event_type]
        if aeon_id:
            entries = [e for e in entries if e.aeon_id == aeon_id]
        return sorted(entries, key=lambda e: e.timestamp, reverse=True)[:limit]

    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_entries": len(self._entries),
            "events_by_type": {
                t.value: sum(1 for e in self._entries if e.event_type == t)
                for t in AuditEventType
            },
        }
