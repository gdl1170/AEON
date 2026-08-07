"""Meta-Cognitive Representation Layer (MCRL) — Fase 2.

Parametrizza le soglie deterministiche della spiegazione (knowledge_explanation
e response_composer) con pesi regolabili dai dati: verdetto dell'evaluator,
consistenza interna e feedback utente.

L'MCRL è un OSSERVATORE: non genera conoscenza, non modifica il Knowledge
Graph, non tocca CandidateKnowledgeStore, non influenza reasoning né il
Validation Layer. Regola esclusivamente la FORMA della rappresentazione
(soglie di classificazione dello stato e parametri di presentazione),
inizializzati ai valori deterministici correnti → comportamento identico
senza dati, e gradualmente adattati con dati sufficienti.
"""
from __future__ import annotations

import logging
import time
from collections import deque
from statistics import median
from typing import Any, Deque, Dict, Optional, Tuple

log = logging.getLogger("aeon")

# Valori deterministici attuali: la policy parte da qui (comportamento
# identico al Livello 4 statico) e si sposta entro _BOUNDS con i dati.
DEFAULT_POLICY: Dict[str, float] = {
    # knowledge_explanation.build_block_reason
    "low_confidence_threshold": 0.4,    # confidence < soglia → confidenza_insufficiente
    "single_source_threshold": 1.0,     # sources <= soglia → una_sola_fonte
    # response_composer._build_validation
    "alignment_gate": 0.40,             # coseno minimo query/summary
    "confidence_coherent_gate": 0.4,    # mode no_knowledge → confidence < gate
    # presentazione (usata nelle Fasi 3+)
    "detail_level": 1.0,                # 0 sintetico · 1 normale · 2 approfondito
    "uncertainty_emphasis": 1.0,        # quanto evidenziare l'incertezza
}

_BOUNDS: Dict[str, Tuple[float, float]] = {
    "low_confidence_threshold": (0.2, 0.6),
    "single_source_threshold": (1.0, 3.0),
    "alignment_gate": (0.25, 0.55),
    "confidence_coherent_gate": (0.2, 0.6),
    "detail_level": (0.0, 2.0),
    "uncertainty_emphasis": (0.0, 2.0),
}

_MIN_OBSERVATIONS = 30
_MIN_ANSWERABLE = 10


def _clamp(value: float, bounds: Tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


class MetaCognitiveRepresentationLayer:
    """Livello metacognitivo di rappresentazione dello stato cognitivo.

    Read-only rispetto a conoscenza/reasoning/validation: legge gli stessi
    segnali già disponibili (confidence, stati, verdetto evaluator) e regola
    solo i parametri di rappresentazione. Nessun side-effect su apprendimento.
    """

    def __init__(self, embed_fn: Any = None, observatory: Any = None) -> None:
        self._embed_fn = embed_fn
        self._observatory = observatory
        self._policy: Dict[str, float] = dict(DEFAULT_POLICY)
        self._buffer: Deque[Dict[str, Any]] = deque(maxlen=500)
        self._evolve_count = 0

    # ── serializzazione (persistenza) ────────────────────────────────────

    def to_dict(self) -> Dict[str, Any]:
        """Stato serializzabile: policy, contatore evoluzioni e buffer.

        embed_fn/observatory non sono persistiti: al restore restano quelli
        iniettati dall'istanza corrente.
        """
        return {
            "policy": dict(self._policy),
            "evolve_count": self._evolve_count,
            "buffer": list(self._buffer),
        }

    def restore(self, data: Dict[str, Any]) -> bool:
        """Ripristina policy/evolve_count/buffer dal dato salvato.

        I pesi vengono ri-clampati ai _BOUNDS (difesa contro file corrotti o
        modificati) e i parametri ignoti restano al valore di default.
        """
        if not isinstance(data, dict):
            return False
        try:
            policy = data.get("policy")
            if isinstance(policy, dict):
                merged = dict(DEFAULT_POLICY)
                for key, value in policy.items():
                    if key in _BOUNDS:
                        merged[key] = _clamp(float(value), _BOUNDS[key])
                    elif key in DEFAULT_POLICY:
                        merged[key] = float(value)
                self._policy = merged
            self._evolve_count = max(0, int(data.get("evolve_count", 0)))
            buf = data.get("buffer")
            if isinstance(buf, list):
                self._buffer.clear()
                for item in buf:
                    if isinstance(item, dict):
                        self._buffer.append(item)
            return True
        except Exception:
            log.exception("MCRL restore failed")
            return False

    # ── accesso read-only alla policy ────────────────────────────────────

    def thresholds(self) -> Dict[str, float]:
        """Pesi correnti (copia): usati da knowledge_explanation e composer."""
        return dict(self._policy)

    def policy_summary(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "component": "mcrl",
            "evolve_count": self._evolve_count,
            "policy": dict(self._policy),
            "observations": len(self._buffer),
        }
        return out

    # ── osservazione ─────────────────────────────────────────────────────

    def observe(self, *, confidence: float, real_state: str, claim_state: str,
                evaluator_consistency: Optional[float] = None,
                evaluator_doubt: Optional[float] = None,
                feedback: float = 0.0, blocked: bool = False,
                sources: int = 0) -> None:
        """Registra un errore di rappresentazione osservato.

        real_state = stato deterministico (ground truth dello snapshot);
        claim_state = stato dichiarato nella rappresentazione. La distanza
        tra i due (più verdetto/feedback utente) è il segnale di evoluzione.
        """
        self._buffer.append({
            "confidence": float(confidence),
            "real_state": str(real_state),
            "claim_state": str(claim_state),
            "consistency": evaluator_consistency,
            "doubt": evaluator_doubt,
            "feedback": float(feedback),
            "blocked": bool(blocked),
            "sources": int(sources),
            "t": time.time(),
        })
        if len(self._buffer) >= _MIN_OBSERVATIONS:
            self.evolve()

    # ── evoluzione: verso la calibrazione osservata ──────────────────────

    def evolve(self, lr: float = 0.03) -> int:
        """Aggiorna i pesi di rappresentazione dai dati raccolti.

        Regole (documentate, conservative e bounded):
        - low_confidence_threshold: si sposta verso la mediana della
          confidence dei casi "rispondibili" (dubbio basso, non bloccati).
          Se AEON risponde affidabilmente a confidence sotto soglia, la soglia
          scende; viceversa sale.
        - single_source_threshold: si sposta verso la mediana delle fonti dei
          casi rispondibili, senza mai scendere sotto 1.

        Con dati insufficienti (buffer < _MIN_OBSERVATIONS o < _MIN_ANSWERABLE
        casi valutabili) non cambia nulla: comportamento identico al default.
        """
        if len(self._buffer) < _MIN_OBSERVATIONS:
            return 0

        with_data = [o for o in self._buffer if o.get("doubt") is not None]
        answerable = [o for o in with_data
                      if o.get("doubt", 1.0) < 0.5 and not o.get("blocked")]

        adjusted = 0
        if len(answerable) >= _MIN_ANSWERABLE:
            conf_target = float(median([o["confidence"] for o in answerable]))
            bounds = _BOUNDS["low_confidence_threshold"]
            current = self._policy["low_confidence_threshold"]
            new_val = _clamp(current * (1 - lr) + conf_target * lr, bounds)
            if abs(new_val - current) > 1e-4:
                self._policy["low_confidence_threshold"] = new_val
                adjusted += 1

            src_target = float(median([o.get("sources", 0) for o in answerable]))
            src_current = self._policy["single_source_threshold"]
            src_bounds = _BOUNDS["single_source_threshold"]
            new_src = _clamp(
                src_current * (1 - lr) + max(1.0, src_target) * lr, src_bounds)
            if abs(new_src - src_current) > 1e-4:
                self._policy["single_source_threshold"] = new_src
                adjusted += 1

        if adjusted and self._observatory is not None:
            try:
                self._observatory.update_trajectory("mcrl", self.policy_summary())
            except Exception:
                log.warning("MCRL trajectory recording failed", exc_info=True)

        if adjusted:
            self._evolve_count += 1
        return adjusted
