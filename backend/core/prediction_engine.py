from __future__ import annotations

import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from models.epistemic_models import PredictionError, PredictionResult

from core.embedding_provider import EmbeddingProvider


def _to_vec(value: Any, embed: Callable[[str], Any]) -> np.ndarray:
    if isinstance(value, str):
        return np.asarray(embed(value), dtype=float).reshape(-1)
    if isinstance(value, np.ndarray):
        return value.reshape(-1).astype(float)
    if isinstance(value, (list, tuple)):
        return np.asarray(value, dtype=float).reshape(-1)
    return np.asarray([float(value)], dtype=float)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na < 1e-12 or nb < 1e-12:
        return 1.0
    return float(1.0 - np.dot(a, b) / (na * nb))


class PredictionEngine:
    """Memory-based next-state predictor.

    The predictor is deliberately simple (weighted k-nearest neighbours over
    observed transitions) so it is inspectable, needs no external model, and
    demonstrably improves as the system observes transitions: each state the
    system encodes is a prediction of the following state.

    predict(state)  -> PredictionResult        (next state estimate)
    observe(...)    -> PredictionError         (magnitude/normalized/surprise)
    update(...)     -> registers the transition so the model learns
    """

    def __init__(self, embed_fn: Optional[Callable[[str], Any]] = None,
                 max_transitions: int = 5000,
                 max_history: int = 1000,
                 model_version: int = 1):
        self._provider = EmbeddingProvider(embed_fn)
        self._transitions: List[Tuple[np.ndarray, np.ndarray, str, float]] = []
        self._max_transitions = max_transitions
        self._history: List[PredictionError] = []
        self._max_history = max_history
        self._mpe = 0.0
        self._mpe_count = 0
        self._brier_sum = 0.0
        self._brier_count = 0
        self._bins: Dict[int, List[float]] = {}
        self._last_prediction: Optional[PredictionResult] = None
        self._last_state: Optional[np.ndarray] = None
        self._model_version = model_version

    # ── core loop ──────────────────────────────────────────────

    def predict(self, state: Any) -> PredictionResult:
        s = _to_vec(state, self._provider.encode)
        if not self._transitions:
            prediction = s.copy()
            uncertainty = 1.0
            k = 0
        else:
            k = min(5, len(self._transitions))
            dists = sorted((_cosine(s, t_s), i)
                           for i, (t_s, _, _, _) in enumerate(self._transitions))
            top = dists[:k]
            weights = [1.0 / (d + 1e-6) for d, _ in top]
            total = sum(weights)
            prediction = sum(w / total * self._transitions[i][1]
                             for w, (_, i) in zip(weights, top))
            uncertainty = float(np.mean([d for d, _ in top]))
        result = PredictionResult(
            prediction=prediction,
            uncertainty=uncertainty,
            timestamp=time.time(),
            model_version=self._model_version,
            prediction_id=uuid.uuid4().hex[:12],
        )
        self._last_prediction = result
        self._last_state = s
        return result

    def observe(self, prediction: Any, observation: Any) -> PredictionError:
        p = _to_vec(prediction if not isinstance(prediction, PredictionResult)
                    else prediction.prediction, self._provider.encode)
        o = _to_vec(observation, self._provider.encode)
        magnitude = float(np.linalg.norm(o - p))
        normalized = float(magnitude / (np.linalg.norm(o) + 1e-9))
        uncertainty = getattr(prediction, "uncertainty", 1.0) or 1.0
        surprise = float(magnitude / (uncertainty + 1e-9))
        pe = PredictionError(
            magnitude=magnitude,
            normalized=normalized,
            surprise=surprise,
            prediction_id=getattr(prediction, "prediction_id", ""),
            observation_id=uuid.uuid4().hex[:12],
            timestamp=time.time(),
        )
        self._update_metrics(pe)
        self._history.append(pe)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]
        return pe

    def update(self, state: Any, observation: Any,
               prediction_error: Optional[PredictionError] = None,
               source: str = "") -> None:
        s = _to_vec(state, self._provider.encode)
        o = _to_vec(observation, self._provider.encode)
        self._transitions.append((s, o, source, time.time()))
        if len(self._transitions) > self._max_transitions:
            self._transitions = self._transitions[-self._max_transitions:]

    # ── metrics ────────────────────────────────────────────────

    def _update_metrics(self, pe: PredictionError) -> None:
        alpha = 0.1
        self._mpe = self._mpe * (1 - alpha) + pe.magnitude * alpha
        self._mpe_count += 1
        correct = 1.0 if pe.normalized < 0.5 else 0.0
        conf = float(np.clip(1.0 / (1.0 + pe.surprise), 0.0, 1.0))
        self._brier_sum += (conf - correct) ** 2
        self._brier_count += 1
        bin_idx = int(np.clip(conf * 10, 0, 9))
        self._bins.setdefault(bin_idx, []).append((conf, correct))

    def get_metrics(self) -> Dict[str, Any]:
        ece = 0.0
        total = sum(len(v) for v in self._bins.values()) or 1
        for v in self._bins.values():
            n = len(v)
            conf = sum(c for c, _ in v) / n
            acc = sum(corr for _, corr in v) / n
            ece += (n / total) * abs(acc - conf)
        return {
            "model_version": self._model_version,
            "transitions_learned": len(self._transitions),
            "predictions_made": self._mpe_count,
            "mean_prediction_error": round(self._mpe, 6),
            "brier_score": round(self._brier_sum / (self._brier_count or 1), 6),
            "ece": round(ece, 6),
            "last_uncertainty": self._last_prediction.uncertainty
            if self._last_prediction else None,
        }

    def get_history(self, n: int = 20) -> List[Dict[str, Any]]:
        return [pe.to_dict() for pe in self._history[-n:]]

    # ── persistence ────────────────────────────────────────────

    def persist(self) -> Dict[str, Any]:
        return {
            "model_version": self._model_version,
            "transitions": [
                {"state": t[0].tolist(), "observation": t[1].tolist(),
                 "source": t[2], "t": t[3]} for t in self._transitions
            ],
            "history": [pe.to_dict() for pe in self._history],
            "mpe": self._mpe,
            "mpe_count": self._mpe_count,
            "brier_sum": self._brier_sum,
            "brier_count": self._brier_count,
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self._model_version = int(data.get("model_version", 1))
        self._transitions = [
            (np.asarray(t["state"], dtype=float),
             np.asarray(t["observation"], dtype=float),
             t.get("source", ""), float(t.get("t", time.time())))
            for t in data.get("transitions", [])
        ]
        self._history = [PredictionError.from_dict(h) for h in data.get("history", [])]
        self._mpe = float(data.get("mpe", 0.0))
        self._mpe_count = int(data.get("mpe_count", 0))
        self._brier_sum = float(data.get("brier_sum", 0.0))
        self._brier_count = int(data.get("brier_count", 0))

    def get_state(self) -> Dict[str, Any]:
        return {
            "transitions_learned": len(self._transitions),
            "predictions_made": self._mpe_count,
            "last_prediction": self._last_prediction.to_dict()
            if self._last_prediction else None,
        }
