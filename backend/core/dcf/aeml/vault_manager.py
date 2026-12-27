from __future__ import annotations

import json
import logging
import os
from threading import Lock
from typing import Any, Dict, List, Optional

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.models import (
    AeonVaultEntry,
    ExportStatus,
)
from core.state_artifacts import write_state_artifact

log = logging.getLogger("aeon.aeml.vault")


class VaultManager:
    def __init__(self, config: AEMLConfig):
        self._config = config
        self._lock = Lock()
        self._entries: Dict[str, AeonVaultEntry] = {}
        self._vault_index_path = os.path.join(config.vault_dir, "vault_index.json")
        os.makedirs(config.vault_dir, exist_ok=True)
        self._load_index()

    def _load_index(self) -> None:
        if os.path.exists(self._vault_index_path):
            try:
                with open(self._vault_index_path) as f:
                    data = json.load(f)
                for item in data:
                    entry = AeonVaultEntry(**item)
                    self._entries[entry.export_id] = entry
                log.info("Loaded %d vault entries", len(self._entries))
            except Exception as e:
                log.warning("Failed to load vault index: %s", e)

    def _save_index(self) -> None:
        try:
            data = [e.to_dict() for e in self._entries.values()]
            write_state_artifact(self._vault_index_path, data, indent=2, artifact="vault_index.json")
        except Exception as e:
            log.error("Failed to save vault index: %s", e)

    def add_entry(self, entry: AeonVaultEntry) -> None:
        with self._lock:
            self._entries[entry.export_id] = entry
            self._save_index()

    def remove_entry(self, export_id: str) -> bool:
        with self._lock:
            if export_id in self._entries:
                del self._entries[export_id]
                self._save_index()
                return True
            return False

    def get_entry(self, export_id: str) -> Optional[AeonVaultEntry]:
        return self._entries.get(export_id)

    def list_entries(self, aeon_id: Optional[str] = None) -> List[AeonVaultEntry]:
        entries = list(self._entries.values())
        if aeon_id:
            entries = [e for e in entries if e.aeon_id == aeon_id]
        return sorted(entries, key=lambda e: e.created_at, reverse=True)

    def get_stats(self) -> Dict[str, Any]:
        entries = self._entries.values()
        total = len(entries)
        active = sum(1 for e in entries if e.status == ExportStatus.AVAILABLE)
        total_size = sum(e.size_bytes for e in entries)
        return {
            "total_exports": total,
            "active_exports": active,
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "unique_aeons": len(set(e.aeon_id for e in entries)),
        }
