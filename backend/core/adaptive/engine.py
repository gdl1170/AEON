"""AdaptivePerformanceEngine — Hardware Adaptation Layer.

Owns the runtime profile selected for the current machine and exposes the
concrete knobs AEON uses at runtime: cache sizing, scheduler pool, module
gating, embedding mode and memory tiering.
"""

from __future__ import annotations

import logging
import os
from typing import Dict, Optional

from core.adaptive.benchmark import PerformanceBenchmark
from core.adaptive.cache import CognitiveCache
from core.adaptive.compat import EnvironmentCompatibilityLayer
from core.adaptive.hardware_profiler import HardwareProfiler
from core.adaptive.load_manager import CognitiveLoadManager
from core.adaptive.memory_tiers import MemoryTierManager
from core.adaptive.profiles import (
    PROFILES,
    RuntimeProfile,
    choose_profile,
    resolve_profile_key,
)
from core.adaptive.scheduler import CognitiveScheduler

log = logging.getLogger(__name__)


class AdaptivePerformanceEngine:
    def __init__(
        self,
        profile_key: Optional[str] = None,
        hardware: Optional[object] = None,
    ):
        self.profiler = HardwareProfiler()
        self.hardware = hardware or self.profiler.detect()
        self.profile_key = resolve_profile_key(profile_key or self._default_profile())
        self.profile: RuntimeProfile = PROFILES[self.profile_key]
        self.cache = CognitiveCache(
            max_items=self.profile.cache_max_items,
            ttl_seconds=self.profile.cache_ttl_seconds,
        )
        self.scheduler = CognitiveScheduler(pool_size=self.profile.scheduler_pool)
        self.load_manager = CognitiveLoadManager(
            max_parallel=self.profile.thread_pool_size
        )
        self.compat = EnvironmentCompatibilityLayer()
        self.compat.run_checks(self.hardware)
        self.benchmark = PerformanceBenchmark()
        self.memory_tiers: Optional[MemoryTierManager] = None
        self.decisions: list = []

    def _default_profile(self) -> str:
        return choose_profile(
            ram_gb=self.hardware.ram_gb,
            cores=self.hardware.cpu_cores,
            gpu=self.hardware.gpu_available,
        )

    def attach_memory(self, memory) -> "AdaptivePerformanceEngine":
        self.memory_tiers = MemoryTierManager(memory, profile=self.profile)
        return self

    def set_profile(self, profile_key: str) -> dict:
        key = resolve_profile_key(profile_key)
        if key == self.profile_key:
            return {"changed": False, "profile": key}
        self.profile_key = key
        self.profile = PROFILES[key]
        self.cache.resize(
            max_items=self.profile.cache_max_items,
            ttl_seconds=self.profile.cache_ttl_seconds,
        )
        self.scheduler.resize(self.profile.scheduler_pool)
        self.load_manager.max_parallel = self.profile.thread_pool_size
        if self.memory_tiers is not None:
            self.memory_tiers.profile = self.profile
        self.decisions.append(
            {"step": "profile_switched", "profile": key}
        )
        return {"changed": True, "profile": key}

    def is_module_enabled(self, module: str) -> bool:
        if self.profile.module_gating and module in self.profile.disabled_modules:
            return False
        if self.profile.enabled_modules:
            return self.profile.enabled_modules.get(module, True)
        return True

    def monitoring_hint(self) -> dict:
        return {
            "embedding_mode": self.profile.embedding_mode,
            "embedding_dim": self.profile.embedding_dim,
            "memory_mode": self.profile.memory_mode,
            "reasoning_level": self.profile.reasoning_level,
            "retrieval_engine": self.profile.retrieval_engine,
        }

    def get_state(self) -> dict:
        return {
            "hardware": self.hardware.to_dict(),
            "profile": self.profile.to_dict(),
            "cache": self.cache.get_state(),
            "scheduler": self.scheduler.get_state(),
            "load": self.load_manager.get_state(),
            "compat": {"checks": self.compat.checks, "features": self.compat.features},
            "memory_tiers": self.memory_tiers.get_stats()
            if self.memory_tiers is not None else None,
            "decisions": self.decisions[-20:],
        }
