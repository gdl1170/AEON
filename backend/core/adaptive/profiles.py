"""Runtime profiles for the Adaptive Performance Engine.

Each profile encodes every resource decision AEON takes: embedding mode,
memory tiering, reasoning level, worker pools, cache sizes, module gating
and background subsystem activity.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List

PROFILE_ULTRA_LOW_RESOURCE = "ultra_low_resource"
PROFILE_STANDARD = "standard"
PROFILE_HIGH_PERFORMANCE = "high_performance"

PROFILE_LEGACY = "legacy"
PROFILE_ADVANCED = "advanced"

PROFILE_NAMES = {
    PROFILE_ULTRA_LOW_RESOURCE: "ULTRA LOW RESOURCE",
    PROFILE_STANDARD: "STANDARD",
    PROFILE_HIGH_PERFORMANCE: "HIGH PERFORMANCE",
    PROFILE_LEGACY: "LEGACY",
    PROFILE_ADVANCED: "ADVANCED",
}


@dataclass
class RuntimeProfile:
    key: str
    name: str
    cpu_class: str
    embedding_mode: str = "auto"
    embedding_dim: int = 384
    memory_mode: str = "full"
    reasoning_level: str = "adaptive"
    retrieval_engine: str = "auto"
    thread_pool_size: int = 2
    background_loops: bool = True
    module_gating: bool = False
    disabled_modules: List[str] = field(default_factory=list)
    cache_ttl_seconds: float = 2.0
    cache_max_items: int = 100
    consolidated_max: int = 1000
    tier_threshold: float = 0.6
    archive_min_items: int = 100
    embed_pool_workers: int = 2
    max_embed_batch: int = 32
    scheduler_pool: int = 1
    benchmark_epochs: int = 3
    quick_boot: bool = False
    offline_mode: bool = False
    sync_embedding: bool = False
    enabled_modules: Dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "cpu_class": self.cpu_class,
            "embedding_mode": self.embedding_mode,
            "embedding_dim": self.embedding_dim,
            "memory_mode": self.memory_mode,
            "reasoning_level": self.reasoning_level,
            "retrieval_engine": self.retrieval_engine,
            "thread_pool_size": self.thread_pool_size,
            "background_loops": self.background_loops,
            "module_gating": self.module_gating,
            "disabled_modules": list(self.disabled_modules),
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "cache_max_items": self.cache_max_items,
            "consolidated_max": self.consolidated_max,
            "embed_pool_workers": self.embed_pool_workers,
            "scheduler_pool": self.scheduler_pool,
            "quick_boot": self.quick_boot,
            "offline_mode": self.offline_mode,
            "sync_embedding": self.sync_embedding,
            "enabled_modules": dict(self.enabled_modules),
        }


PROFILE_ULTRA_LOW = RuntimeProfile(
    key=PROFILE_ULTRA_LOW_RESOURCE,
    name=PROFILE_NAMES[PROFILE_ULTRA_LOW_RESOURCE],
    cpu_class="legacy",
    embedding_mode="legacy",
    embedding_dim=256,
    memory_mode="compressed",
    reasoning_level="low",
    retrieval_engine="compressed",
    thread_pool_size=1,
    background_loops=False,
    module_gating=True,
    disabled_modules=[
        "observatory",
        "observatory_v2",
        "fabric",
        "web_scan",
        "multilingual_mapper",
    ],
    cache_ttl_seconds=10.0,
    cache_max_items=200,
    consolidated_max=250,
    tier_threshold=0.35,
    archive_min_items=50,
    embed_pool_workers=1,
    max_embed_batch=8,
    scheduler_pool=1,
    benchmark_epochs=1,
    quick_boot=True,
    sync_embedding=True,
)

PROFILE_STD = RuntimeProfile(
    key=PROFILE_STANDARD,
    name=PROFILE_NAMES[PROFILE_STANDARD],
    cpu_class="modern",
    embedding_mode="auto",
    embedding_dim=384,
    memory_mode="full",
    reasoning_level="adaptive",
    retrieval_engine="cosine",
    thread_pool_size=2,
    background_loops=True,
    module_gating=False,
    cache_ttl_seconds=2.0,
    cache_max_items=100,
    consolidated_max=1000,
    tier_threshold=0.6,
    archive_min_items=100,
    embed_pool_workers=2,
    max_embed_batch=32,
    scheduler_pool=1,
    benchmark_epochs=3,
    quick_boot=False,
    sync_embedding=False,
)

PROFILE_HIGH = RuntimeProfile(
    key=PROFILE_HIGH_PERFORMANCE,
    name=PROFILE_NAMES[PROFILE_HIGH_PERFORMANCE],
    cpu_class="high_perf",
    embedding_mode="high",
    embedding_dim=512,
    memory_mode="tiered",
    reasoning_level="high",
    retrieval_engine="ann",
    thread_pool_size=4,
    background_loops=True,
    module_gating=False,
    cache_ttl_seconds=1.0,
    cache_max_items=500,
    consolidated_max=3000,
    tier_threshold=0.2,
    archive_min_items=200,
    embed_pool_workers=4,
    max_embed_batch=128,
    scheduler_pool=2,
    benchmark_epochs=5,
    quick_boot=False,
    sync_embedding=False,
)

PROFILES = {
    PROFILE_ULTRA_LOW_RESOURCE: PROFILE_ULTRA_LOW,
    PROFILE_STANDARD: PROFILE_STD,
    PROFILE_HIGH_PERFORMANCE: PROFILE_HIGH,
}

_ALIASES = {
    PROFILE_LEGACY: PROFILE_ULTRA_LOW_RESOURCE,
    "ultra": PROFILE_ULTRA_LOW_RESOURCE,
    "low": PROFILE_ULTRA_LOW_RESOURCE,
    "standard": PROFILE_STANDARD,
    "default": PROFILE_STANDARD,
    PROFILE_ADVANCED: PROFILE_HIGH_PERFORMANCE,
    "high": PROFILE_HIGH_PERFORMANCE,
    "high_perf": PROFILE_HIGH_PERFORMANCE,
}


def resolve_profile_key(key: str) -> str:
    if key in PROFILES:
        return key
    canonical = _ALIASES.get(key)
    if canonical in PROFILES:
        return canonical
    return PROFILE_STANDARD


def choose_profile(
    ram_gb: float = 0.0,
    cores: int = 0,
    gpu: bool = False,
    cpu_class: str = "modern",
) -> str:
    env_profile = os.getenv("AEON_PROFILE", "").strip().lower()
    env_mode = os.getenv("AEON_MODE", "").strip().lower()
    for candidate in (env_profile, env_mode):
        if candidate in PROFILES or candidate in _ALIASES:
            return resolve_profile_key(candidate)
    if ram_gb and ram_gb < 4:
        return PROFILE_ULTRA_LOW_RESOURCE
    if cores and cores <= 2 and not gpu:
        return PROFILE_ULTRA_LOW_RESOURCE
    if ram_gb >= 16 and (cores >= 8 or gpu):
        return PROFILE_HIGH_PERFORMANCE
    return PROFILE_STANDARD
