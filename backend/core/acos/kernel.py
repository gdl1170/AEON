"""Immutable Cognitive Kernel.

The always-active core of ACOS. It does not modify its own code: it enforces
security and integrity, guards resources, manages the plugin registry,
provides the cognitive scheduler hook and supports rollback of genome
evolutions.
"""

from __future__ import annotations

import logging
import time
from typing import List, Optional

from core.acos.genome import CognitiveGenome
from core.acos.plugins import PluginRegistry
from core.error_handling import log_silent_error

log = logging.getLogger(__name__)

CRITICAL_PLUGINS = ("memory", "embedding", "reasoning", "attention")

KERNEL_VERSION = "1.0.0"


class AcosKernel:
    def __init__(
        self,
        plugins: Optional[PluginRegistry] = None,
        load_manager=None,
        scheduler=None,
    ):
        self.version = KERNEL_VERSION
        self.plugins = plugins or PluginRegistry()
        self.load_manager = load_manager
        self.scheduler = scheduler
        self.booted = False
        self.boot_errors: List[str] = []
        self.snapshots: List[dict] = []
        self.max_snapshots = 20
        self._integrity_log: List[dict] = []

    # ── boot ───────────────────────────────────────────────────────────

    def boot(self) -> bool:
        errors = self.integrity_check()
        self.boot_errors = errors
        if errors:
            log.warning("ACOS kernel boot with integrity warnings: %s", errors)
        if self.load_manager is not None:
            for manifest in self.plugins.manifests.values():
                self.load_manager.register_cost(manifest.name, manifest.cost)
        self.booted = True
        return not errors

    def integrity_check(self) -> List[str]:
        errors = []
        for critical in CRITICAL_PLUGINS:
            if not self.plugins.is_enabled(critical):
                errors.append(f"critical_plugin_missing:{critical}")
        if self.scheduler is None:
            errors.append("scheduler_missing")
        return errors

    # ── plugin lifecycle (decided by kernel) ───────────────────────────

    def load_plugin(self, name: str, budget_max_load: float = 6.0) -> dict:
        if not self.plugins.satisfy_budget([name], budget_max_load):
            return {"ok": False, "reason": "budget_exceeded"}
        ok = self.plugins.load(name)
        return {"ok": ok, "plugin": name}

    def suspend_plugin(self, name: str, reason: str = "kernel") -> dict:
        ok = self.plugins.suspend(name, reason=reason)
        return {"ok": ok, "plugin": name, "reason": reason}

    def resume_plugin(self, name: str) -> dict:
        ok = self.plugins.resume(name)
        return {"ok": ok, "plugin": name}

    # ── resource guard ─────────────────────────────────────────────────

    def guard(self, module: str, importance: float = 0.5) -> bool:
        if not self.plugins.is_enabled(module):
            return False
        if self.load_manager is not None:
            return self.load_manager.acquire(module, importance)
        return True

    def release(self, module: str) -> None:
        if self.load_manager is not None:
            self.load_manager.release(module)

    def check_quota(self) -> dict:
        quota = {"ok": True, "available_ram_gb": None}
        try:
            import psutil  # type: ignore

            mem = psutil.virtual_memory()
            quota["available_ram_gb"] = round(mem.available / (1024 ** 3), 2)
            quota["ok"] = mem.available / mem.total > 0.05
        except Exception as exc:
            log_silent_error("kernel", "internal", exc=exc)
        return quota

    # ── snapshots & rollback ───────────────────────────────────────────

    def snapshot(self, genome: CognitiveGenome, reason: str = "manual") -> str:
        entry = {
            "fingerprint": genome.fingerprint(),
            "genome": genome.to_dict(),
            "time": time.time(),
            "reason": reason,
        }
        self.snapshots.append(entry)
        if len(self.snapshots) > self.max_snapshots:
            self.snapshots = self.snapshots[-self.max_snapshots:]
        return entry["fingerprint"]

    def rollback(self, fingerprint: Optional[str] = None) -> Optional[CognitiveGenome]:
        if fingerprint is None:
            if not self.snapshots:
                return None
            entry = self.snapshots[-2] if len(self.snapshots) > 1 else self.snapshots[-1]
        else:
            entry = next(
                (s for s in reversed(self.snapshots) if s["fingerprint"] == fingerprint),
                None,
            )
        if entry is None:
            return None
        return CognitiveGenome.from_dict(entry["genome"])

    def get_state(self) -> dict:
        return {
            "version": self.version,
            "booted": self.booted,
            "boot_errors": self.boot_errors,
            "snapshots": [
                {"fingerprint": s["fingerprint"], "reason": s["reason"],
                 "time": s["time"], "generation": s["genome"].get("generation")}
                for s in self.snapshots
            ],
            "quota": self.check_quota(),
        }
