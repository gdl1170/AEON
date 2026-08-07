from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import (
    SandboxStatus, SandboxEntry, ThreatSeverity, AuditEntry, AuditEventType,
)

log = logging.getLogger("aeon.ccsf.sandbox")


class SecuritySandbox:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._sandboxed: Dict[str, SandboxEntry] = {}
        self._validations: Dict[str, Set[str]] = {}
        self._test_results: Dict[str, List[bool]] = {}
        self._hooks: List[Callable] = []
        self._lock = Lock()

    def register_hook(self, hook: Callable[[SandboxEntry], None]):
        with self._lock:
            self._hooks.append(hook)

    def sandbox_peer(
        self, aeon_id: str, reason: str = "initial_sandbox",
        sandbox_duration: Optional[int] = None,
    ) -> SandboxEntry:
        duration = sandbox_duration or self._config.sandbox_duration
        entry = SandboxEntry(
            aeon_id=aeon_id,
            status=SandboxStatus.PENDING,
            reason=reason,
            created_at=time.time(),
            expires_at=time.time() + duration,
            validations_received=0,
            tests_passed=0,
            minimum_validations=self._config.sandbox_min_peer_validations,
            minimum_tests=self._config.sandbox_min_tests_passed,
        )
        with self._lock:
            self._sandboxed[aeon_id] = entry
            self._validations.setdefault(aeon_id, set())
            self._test_results.setdefault(aeon_id, [])

        for hook in self._hooks:
            try:
                hook(entry)
            except Exception:
                log.exception("Sandbox hook failed for %s", aeon_id)
        log.info("Peer sandboxed: %s (reason=%s)", aeon_id, reason)
        return entry

    def validate_peer(self, aeon_id: str, validator_id: str) -> Tuple[SandboxStatus, str]:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if not entry:
                return SandboxStatus.UNSANDBOXED, "Not in sandbox"
            if entry.is_expired():
                entry.status = SandboxStatus.EXPIRED
                return SandboxStatus.EXPIRED, "Sandbox expired"

            self._validations[aeon_id].add(validator_id)
            entry.validations_received = len(self._validations[aeon_id])

            if entry.can_exit():
                entry.status = SandboxStatus.RELEASED
                log.info("Peer released from sandbox: %s", aeon_id)
                return SandboxStatus.RELEASED, f"Released with {entry.validations_received} validations"

            return SandboxStatus.PENDING, f"Validations: {entry.validations_received}/{entry.minimum_validations}"

    def report_test_result(self, aeon_id: str, passed: bool) -> Tuple[SandboxStatus, str]:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if not entry:
                return SandboxStatus.UNSANDBOXED, "Not in sandbox"
            if entry.is_expired():
                entry.status = SandboxStatus.EXPIRED
                return SandboxStatus.EXPIRED, "Sandbox expired"

            self._test_results[aeon_id].append(passed)
            entry.tests_passed = sum(1 for r in self._test_results[aeon_id] if r)

            if entry.can_exit():
                entry.status = SandboxStatus.RELEASED
                log.info("Peer released from sandbox: %s", aeon_id)
                return SandboxStatus.RELEASED, f"Released with {entry.tests_passed}/{len(self._test_results[aeon_id])} tests passed"

            return SandboxStatus.PENDING, f"Tests: {entry.tests_passed}/{entry.minimum_tests}"

    def release_peer(self, aeon_id: str) -> bool:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if entry:
                entry.status = SandboxStatus.RELEASED
                log.info("Peer manually released: %s", aeon_id)
                return True
            return False

    def quarantine_peer(self, aeon_id: str, reason: str = "") -> bool:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if entry:
                entry.status = SandboxStatus.QUARANTINED
                entry.reason = reason or "quarantined"
                log.warning("Peer quarantined: %s (reason=%s)", aeon_id, reason)
                return True
            return False

    def is_sandboxed(self, aeon_id: str) -> bool:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if not entry:
                return False
            if entry.is_expired():
                entry.status = SandboxStatus.EXPIRED
                return True
            return entry.status in (SandboxStatus.PENDING, SandboxStatus.QUARANTINED)

    def get_sandbox_status(self, aeon_id: str) -> Optional[SandboxEntry]:
        with self._lock:
            entry = self._sandboxed.get(aeon_id)
            if entry and entry.is_expired():
                entry.status = SandboxStatus.EXPIRED
            return entry

    def cleanup_expired(self) -> int:
        removed = 0
        with self._lock:
            expired = [aid for aid, e in self._sandboxed.items() if e.is_expired()]
            for aid in expired:
                self._sandboxed[aid].status = SandboxStatus.EXPIRED
                removed += 1
        if removed:
            log.info("Cleaned up %d expired sandbox entries", removed)
        return removed

    def get_all_entries(self) -> List[SandboxEntry]:
        with self._lock:
            return list(self._sandboxed.values())

    def get_statistics(self) -> dict:
        with self._lock:
            entries = list(self._sandboxed.values())
            return {
                "total_sandboxed": len(entries),
                "pending": sum(1 for e in entries if e.status == SandboxStatus.PENDING),
                "released": sum(1 for e in entries if e.status == SandboxStatus.RELEASED),
                "quarantined": sum(1 for e in entries if e.status == SandboxStatus.QUARANTINED),
                "expired": sum(1 for e in entries if e.status == SandboxStatus.EXPIRED),
            }

    def export_state(self) -> dict:
        with self._lock:
            return {
                "sandboxed": {k: v.to_dict() for k, v in self._sandboxed.items()},
                "validations": {k: list(v) for k, v in self._validations.items()},
                "test_results": {k: list(v) for k, v in self._test_results.items()},
            }

    def import_state(self, data: dict):
        for aid, entry_data in data.get("sandboxed", {}).items():
            with self._lock:
                self._sandboxed[aid] = SandboxEntry(**entry_data)
        for aid, validators in data.get("validations", {}).items():
            with self._lock:
                self._validations[aid] = set(validators)
        for aid, tests in data.get("test_results", {}).items():
            with self._lock:
                self._test_results[aid] = list(tests)
