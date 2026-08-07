"""Auto Configurator.

Runs on first boot: detects hardware, runs a quick benchmark, selects the
runtime profile and produces a configuration decision log.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, List

from core.adaptive.benchmark import PerformanceBenchmark
from core.adaptive.hardware_profiler import HardwareProfiler
from core.adaptive.profiles import (
    PROFILE_STANDARD,
    choose_profile,
    resolve_profile_key,
)

log = logging.getLogger(__name__)


class AutoConfigurator:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn
        self.decisions: List[dict] = []
        self.profile_key: str = PROFILE_STANDARD

    def configure(
        self, hardware: dict | None = None, run_benchmark: bool = True, epochs: int = 1
    ) -> dict:
        t0 = time.time()
        profiler = HardwareProfiler()
        if hardware is None:
            hardware = profiler.detect()
        cpu_class = profiler.classify(hardware)
        profile_key = choose_profile(
            ram_gb=hardware.ram_gb,
            cores=hardware.cpu_cores,
            gpu=hardware.gpu_available,
            cpu_class=cpu_class,
        )
        self.profile_key = resolve_profile_key(profile_key)

        decisions = [
            {
                "step": "hardware_detected",
                "detail": hardware.to_dict(),
            },
            {"step": "cpu_classified", "detail": {"cpu_class": cpu_class}},
            {"step": "profile_selected", "detail": {"profile": self.profile_key}},
        ]

        if run_benchmark and self.embed_fn is not None:
            benchmark = PerformanceBenchmark(embed_fn=self.embed_fn)
            results = benchmark.run(epochs=max(1, epochs))
            decisions.append({"step": "benchmark", "detail": results})

        self.decisions = decisions
        decisions.append(
            {
                "step": "completed",
                "detail": {"duration_s": round(time.time() - t0, 3)},
            }
        )
        return self.get_state()

    def get_state(self) -> dict:
        return {
            "profile": self.profile_key,
            "decisions": self.decisions,
        }
