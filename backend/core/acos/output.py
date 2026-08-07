"""Output Response Architecture.

Every AEON response is wrapped in a coherent envelope:

Comprensione richiesta -> Concetti utilizzati -> Processo cognitivo attivato
-> Conoscenza disponibile -> Pensiero generato -> Risposta finale ->
Livello di confidenza -> Eventuali limiti.

The envelope stays compatible with the existing ``composition`` keys used by
the response composer and the frontend.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


class ResponseArchitecture:
    def build(
        self,
        query: str,
        attention: Dict[str, Any],
        workspace: Dict[str, Any],
        thought: Dict[str, Any],
        answer: str,
        confidence: float,
        limitations: List[str],
        sources: Optional[List[Dict[str, Any]]] = None,
        related_questions: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        concepts = workspace.get("concepts") or attention.get("concepts") or []
        evidence = attention.get("activated_knowledge") or []
        comprehension = self._comprehension(query, concepts, evidence)

        return {
            "comprensione_richiesta": comprehension,
            "concetti_utilizzati": concepts,
            "processo_cognitivo": self._cognitive_process(
                attention, workspace, thought
            ),
            "conoscenza_disponibile": [
                {"content": k.get("content", ""), "source": k.get("source", "memory"),
                 "confidence": k.get("confidence", 0.0), "verified": k.get("verified", False)}
                for k in evidence
            ],
            "pensiero_generato": {
                "inferences": thought.get("inferences", []),
                "explanations": thought.get("explanations", []),
                "hypotheses": [h.get("content") for h in thought.get("hypotheses", [])],
                "connections": thought.get("connections", []),
            },
            "risposta_finale": answer,
            "livello_confidenza": round(float(confidence), 4),
            "limiti": list(limitations),
            "fonti": sources or [],
            "domande_correlate": related_questions or [],
            "composizione_time": time.time(),
        }

    def _comprehension(self, query: str, concepts: List[str],
                       evidence: List[Dict[str, Any]]) -> str:
        if not concepts:
            return "Richiesta ricevuta, nessun concetto chiave estratto."
        parts = [concepts[0]]
        if len(concepts) > 1:
            parts.append(concepts[1])
        found = "con" if evidence else "senza"
        return (
            f"Comprendo la richiesta sui concetti: {', '.join(parts)} — "
            f"risposta costruita {found} conoscenza disponibile."
        )

    def _cognitive_process(self, attention: Dict[str, Any],
                           workspace: Dict[str, Any],
                           thought: Dict[str, Any]) -> str:
        stages = ["analisi_concezione", "attivazione_conoscenza"]
        if workspace.get("relations"):
            stages.append("costruzione_relazioni")
        if thought.get("inferences"):
            stages.append("inferenza")
        if thought.get("explanations"):
            stages.append("spiegazione")
        return "->".join(stages)
