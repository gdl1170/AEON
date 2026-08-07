"""Hardware Adaptation Layer (ACOS profile).

Profiles: LEGACY / STANDARD / ADVANCED. Adapts loaded modules, cache,
embedding, parallelization and learning frequency to the machine.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional

from core.adaptive.engine import AdaptivePerformanceEngine
from core.adaptive.profiles import (
    PROFILES,
    PROFILE_ADVANCED,
    PROFILE_LEGACY,
    PROFILE_STANDARD,
    RuntimeProfile,
    choose_profile,
    resolve_profile_key,
)

log = logging.getLogger(__name__)


class HardwareAdaptationLayer:
    def __init__(self, profile_key: Optional[str] = None, hardware: Optional[object] = None):
        self.engine = AdaptivePerformanceEngine(profile_key=profile_key, hardware=hardware)
        self.profile_key = self.engine.profile_key

    def detect(self) -> dict:
        return self.engine.profiler.snapshot()

    def apply(self, profile_key: Optional[str] = None) -> dict:
        if profile_key is None:
            profile_key = choose_profile(
                ram_gb=self.engine.hardware.ram_gb,
                cores=self.engine.hardware.cpu_cores,
                gpu=self.engine.hardware.gpu_available,
            )
        return self.engine.set_profile(profile_key)

    def profile(self) -> RuntimeProfile:
        return self.engine.profile

    def is_module_enabled(self, module: str) -> bool:
        return self.engine.is_module_enabled(module)

    def get_state(self) -> dict:
        state = self.engine.get_state()
        state["profiles_available"] = {
            PROFILE_LEGACY: PROFILES[resolve_profile_key(PROFILE_LEGACY)].name,
            PROFILE_STANDARD: PROFILES[resolve_profile_key(PROFILE_STANDARD)].name,
            PROFILE_ADVANCED: PROFILES[resolve_profile_key(PROFILE_ADVANCED)].name,
        }
        return state
