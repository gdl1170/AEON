"""Dynamic Cognitive Plugins.

Existing AEON modules are declared as plugins with a manifest describing
function, computational cost, memory footprint, reliability, dependencies
and quality metrics. The kernel decides loading and suspension.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

log = logging.getLogger(__name__)


@dataclass
class PluginManifest:
    name: str
    function: str
    cost: float = 1.0
    memory_estimate: float = 100.0
    reliability: float = 0.8
    dependencies: List[str] = field(default_factory=list)
    quality_metrics: Dict[str, float] = field(default_factory=dict)
    version: int = 1
    enabled_by_default: bool = True

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "function": self.function,
            "cost": self.cost,
            "memory_estimate": self.memory_estimate,
            "reliability": self.reliability,
            "dependencies": list(self.dependencies),
            "quality_metrics": dict(self.quality_metrics),
            "version": self.version,
            "enabled_by_default": self.enabled_by_default,
        }


DEFAULT_PLUGINS = [
    PluginManifest("reasoning", "multi-step reasoning and inference", cost=3.0,
                   memory_estimate=300.0, reliability=0.9,
                   dependencies=["memory", "embedding"]),
    PluginManifest("memory", "evolutionary memory read/write", cost=1.0,
                   memory_estimate=400.0, reliability=0.95),
    PluginManifest("embedding", "sentence embedding generation", cost=1.0,
                   memory_estimate=200.0, reliability=0.9),
    PluginManifest("attention", "global cognitive attention", cost=1.0,
                   memory_estimate=100.0, reliability=0.9,
                   dependencies=["embedding"]),
    PluginManifest("concept_formation", "concept emergence and refinement", cost=2.0,
                   memory_estimate=250.0, reliability=0.85),
    PluginManifest("reflection", "self reflection and memory replay", cost=2.0,
                   memory_estimate=150.0, reliability=0.8,
                   dependencies=["memory"]),
    PluginManifest("simulation", "scenario simulation", cost=3.0,
                   memory_estimate=300.0, reliability=0.75,
                   dependencies=["reasoning"]),
    PluginManifest("web_scan", "web scanning and knowledge acquisition", cost=6.0,
                   memory_estimate=400.0, reliability=0.6),
    PluginManifest("observatory", "continuous observatory monitoring", cost=2.0,
                   memory_estimate=200.0, reliability=0.7),
    PluginManifest("fabric", "cognitive fabric modules", cost=1.0,
                   memory_estimate=150.0, reliability=0.8),
    PluginManifest("multilingual", "multilingual mapping", cost=2.0,
                   memory_estimate=200.0, reliability=0.8),
    PluginManifest("immune", "cognitive immune system", cost=1.0,
                   memory_estimate=100.0, reliability=0.9,
                   dependencies=["memory"]),
]


class PluginRegistry:
    def __init__(self, plugins: Optional[List[PluginManifest]] = None):
        self.manifests: Dict[str, PluginManifest] = {}
        self._enabled: Set[str] = set()
        self._suspended: Set[str] = set()
        self._suspension_log: List[dict] = []
        self._usage: Dict[str, int] = {}
        self._errors: Dict[str, int] = {}
        self._quality: Dict[str, float] = {}
        if plugins is None:
            plugins = DEFAULT_PLUGINS
        for manifest in plugins:
            self.register(manifest)

    def register(self, manifest: PluginManifest) -> None:
        self.manifests[manifest.name] = manifest
        if manifest.enabled_by_default:
            self._enabled.add(manifest.name)

    def get(self, name: str) -> Optional[PluginManifest]:
        return self.manifests.get(name)

    def is_enabled(self, name: str) -> bool:
        return name in self._enabled

    def is_suspended(self, name: str) -> bool:
        return name in self._suspended

    def enabled_plugins(self) -> List[str]:
        return sorted(self._enabled)

    def load(self, name: str) -> bool:
        manifest = self.manifests.get(name)
        if manifest is None:
            return False
        missing = [d for d in manifest.dependencies if d not in self._enabled]
        if missing:
            self._suspension_log.append(
                {"name": name, "reason": f"missing_deps:{','.join(missing)}",
                 "time": time.time()}
            )
            return False
        self._enabled.add(name)
        self._suspended.discard(name)
        return True

    def suspend(self, name: str, reason: str = "manual") -> bool:
        if name not in self._enabled:
            return False
        dependents = [
            m for m in self.manifests.values()
            if name in m.dependencies and m.name in self._enabled
        ]
        if dependents:
            return False
        self._enabled.discard(name)
        self._suspended.add(name)
        self._suspension_log.append({"name": name, "reason": reason, "time": time.time()})
        return True

    def resume(self, name: str) -> bool:
        if name not in self._suspended:
            return False
        return self.load(name)

    def satisfy_budget(self, names: List[str], max_load: float) -> List[str]:
        total = sum(self.manifests[n].cost for n in names if n in self.manifests)
        if total <= max_load:
            return names
        allowed = []
        current = 0.0
        for name in sorted(names, key=lambda n: self.manifests[n].reliability, reverse=True):
            manifest = self.manifests.get(name)
            if manifest is None:
                continue
            if current + manifest.cost <= max_load:
                allowed.append(name)
                current += manifest.cost
        return allowed

    def record_usage(self, name: str) -> None:
        self._usage[name] = self._usage.get(name, 0) + 1

    def record_error(self, name: str) -> None:
        self._errors[name] = self._errors.get(name, 0) + 1

    def record_quality(self, name: str, score: float) -> None:
        previous = self._quality.get(name)
        if previous is None:
            self._quality[name] = score
        else:
            self._quality[name] = 0.8 * previous + 0.2 * score

    def get_state(self) -> dict:
        return {
            "plugins": {
                name: {**manifest.to_dict(), "enabled": self.is_enabled(name),
                       "suspended": self.is_suspended(name)}
                for name, manifest in self.manifests.items()
            },
            "enabled": self.enabled_plugins(),
            "suspended": sorted(self._suspended),
            "usage": dict(self._usage),
            "errors": dict(self._errors),
            "quality": {k: round(v, 4) for k, v in self._quality.items()},
            "suspension_log": self._suspension_log[-20:],
        }
