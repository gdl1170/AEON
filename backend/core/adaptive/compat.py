"""Environment Compatibility Layer.

Guards AEON against unsupported/legacy environments: checks importability of
accelerated dependencies, protects against dangerous operations, and reports
which features must degrade gracefully.
"""

from __future__ import annotations

import importlib.util
import logging
import platform
import sys
from typing import Dict, List

log = logging.getLogger(__name__)


class EnvironmentCompatibilityLayer:
    def __init__(self) -> None:
        self.checks: Dict[str, bool] = {}
        self.features: Dict[str, str] = {}

    def run_checks(self, hardware=None) -> Dict[str, bool]:
        checks = {
            "python3": sys.version_info >= (3, 8),
            "numpy": importlib.util.find_spec("numpy") is not None,
            "sentence_transformers": importlib.util.find_spec("sentence_transformers") is not None,
            "faiss": importlib.util.find_spec("faiss") is not None,
            "fastapi": importlib.util.find_spec("fastapi") is not None,
            "os_supported": platform.system() in ("Darwin", "Linux", "Windows"),
        }
        self.checks = checks
        self._derive_features(checks, hardware)
        return checks

    def _derive_features(self, checks: Dict[str, bool], hardware) -> None:
        legacy = (
            hardware is not None and getattr(hardware, "ram_gb", 0) < 4
        ) or not checks.get("numpy", False)
        self.features = {
            "semantic_embeddings": "degraded" if legacy else "full",
            "vector_index": "compressed" if legacy else "full",
            "web_scanning": "off" if legacy else "on",
            "background_loops": "off" if legacy else "on",
            "multilingual": "off" if legacy else "on",
            "fabric_modules": "off" if legacy else "on",
        }

    def ensure_safe(self, data_dir: str) -> List[str]:
        warnings = []
        if platform.system() not in ("Darwin", "Linux", "Windows"):
            warnings.append(f"OS {platform.system()} is not officially supported")
        if not self.checks.get("numpy", False):
            warnings.append("numpy unavailable: cognitive embeddings unavailable")
        return warnings


def checks(name: str, default: bool = False) -> bool:
    env = EnvironmentCompatibilityLayer()
    return env.run_checks().get(name, default)


class CompatibilityReport:
    def __init__(self, layers: List[EnvironmentCompatibilityLayer]):
        self.layers = layers

    def is_compatible(self) -> bool:
        return all(layer.checks.get("numpy", False) for layer in self.layers)
