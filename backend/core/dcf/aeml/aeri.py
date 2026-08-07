from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.models import (
    CognitiveParameters, EvolutionReadinessResult, ExportStatus,
)

log = logging.getLogger("aeon.aeml.aeri")


class EvolutionReadinessIndex:
    def __init__(self, config: AEMLConfig):
        self._config = config
        self._lock = Lock()
        self._parameters = CognitiveParameters()
        self._training_cycles = 0
        self._knowledge_size = 0
        self._memory_size = 0
        self._capabilities: List[str] = []

    def load_params(self, params: CognitiveParameters) -> None:
        with self._lock:
            self._parameters = params

    def update_param(self, name: str, value: float) -> None:
        with self._lock:
            if hasattr(self._parameters, name):
                setattr(self._parameters, name, max(0.0, min(100.0, value)))

    def update_params(self, params: Dict[str, float]) -> None:
        with self._lock:
            for k, v in params.items():
                if hasattr(self._parameters, k):
                    setattr(self._parameters, k, max(0.0, min(100.0, v)))

    def set_training_cycles(self, n: int) -> None:
        self._training_cycles = n

    def set_knowledge_size(self, n: int) -> None:
        self._knowledge_size = n

    def set_memory_size(self, n: int) -> None:
        self._memory_size = n

    def set_capabilities(self, caps: List[str]) -> None:
        self._capabilities = caps

    def get_parameters(self) -> CognitiveParameters:
        with self._lock:
            return CognitiveParameters(**self._parameters.to_dict())

    def calculate_score(self) -> float:
        params = self.get_parameters()
        values = list(params.all_params.values())
        if not values:
            return 0.0
        return sum(values) / len(values)

    def evaluate(self) -> EvolutionReadinessResult:
        params = self.get_parameters()
        score = self.calculate_score()
        threshold = self._config.export_threshold
        min_param = self._config.min_param_threshold

        below_threshold = params.check_threshold(min_param)

        if score >= threshold and not below_threshold:
            status = ExportStatus.AVAILABLE
        else:
            status = ExportStatus.LOCKED

        return EvolutionReadinessResult(
            aeon_id=self._config.aeon_id,
            evolution_score=score,
            parameters=params,
            export_status=status,
            below_threshold_params=below_threshold,
            timestamp=time.time(),
        )

    def get_capabilities(self) -> List[str]:
        return self._capabilities.copy()

    def get_training_cycles(self) -> int:
        return self._training_cycles

    def get_knowledge_size(self) -> int:
        return self._knowledge_size

    def get_memory_size(self) -> int:
        return self._memory_size

    def to_dict(self) -> Dict[str, Any]:
        return self.evaluate().to_dict()
