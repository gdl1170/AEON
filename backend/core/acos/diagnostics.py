"""Self Diagnostic Engine.

Analyzes AEON itself: unused or failing modules, error rates, performance,
answer quality and resource consumption, then proposes concrete
optimizations.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, List

log = logging.getLogger(__name__)


class SelfDiagnosticEngine:
    def __init__(self):
        self.last_report: dict = {}
        self.history: List[dict] = []
        self.max_history = 30

    def scan(self, acos) -> dict:
        registry = getattr(getattr(acos, "kernel", None), "plugins", None)
        adaptive = getattr(acos, "adaptive", None)
        genome = getattr(acos, "genome", None)

        plugins_state = registry.get_state() if registry else {}
        usage = plugins_state.get("usage", {})
        errors = plugins_state.get("errors", {})
        quality = plugins_state.get("quality", {})

        unused = [
            name for name in registry.manifests
            if usage.get(name, 0) == 0 and registry.is_enabled(name)
        ]
        failing = [name for name, count in errors.items() if count > 0]
        low_quality = [
            name for name, score in quality.items() if score < 0.4
        ]

        resource = {}
        if adaptive is not None:
            engine = getattr(adaptive, "engine", adaptive)
            cache = engine.cache.get_state()
            load = engine.load_manager.get_state()
            resource = {
                "cache_size": cache["size"],
                "cache_hit_rate": cache["hit_rate"],
                "current_load": load["current_load"],
                "suspended": load["suspended"],
            }

        genome_state = genome.get_state() if genome else {}
        suggestions = self._suggest(
            unused=unused,
            failing=failing,
            low_quality=low_quality,
            resource=resource,
            genome=genome_state,
        )

        report = {
            "time": time.time(),
            "unused_modules": unused,
            "failing_modules": failing,
            "low_quality_modules": low_quality,
            "resource": resource,
            "genome": genome_state,
            "suggestions": suggestions,
        }
        self.last_report = report
        self.history.append(report)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        return report

    def _suggest(self, unused, failing, low_quality, resource, genome) -> List[dict]:
        suggestions = []
        for name in unused:
            suggestions.append({
                "action": "suspend_plugin",
                "target": name,
                "impact": "low",
                "reason": "module never used since boot",
            })
        for name in failing:
            suggestions.append({
                "action": "review_plugin",
                "target": name,
                "impact": "high",
                "reason": "module recorded errors",
            })
        for name in low_quality:
            suggestions.append({
                "action": "adjust_plugin",
                "target": name,
                "impact": "medium",
                "reason": "low quality metric",
            })
        hit_rate = resource.get("cache_hit_rate", 0.0)
        if hit_rate < 0.2:
            suggestions.append({
                "action": "resize_cache",
                "target": "cache",
                "impact": "medium",
                "reason": f"cache hit rate low ({hit_rate})",
            })
        if resource.get("suspended"):
            suggestions.append({
                "action": "keep_suspended",
                "target": "load_manager",
                "impact": "medium",
                "reason": "module gating active on constrained profile",
            })
        return suggestions

    def get_report(self) -> dict:
        return self.last_report or {"suggestions": [], "scanned": False}
