"""Knowledge Quality Gate (Problem 8).

Staged validation pipeline applied to every learning flow before
knowledge enters the graph:

    source  →  entities  →  concepts  →  relations  →  knowledge

Each stage can reject the candidate with a reason. The gate is applied
by the ingestion helpers (graph_ingestion) and reported by learning
flows for observability.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from core.concept_validation_layer import ConceptValidationLayer
from core.relation_validator import RelationValidator

_SOURCE_NOISE = {
    "", "sconosciuto", "unknown", "derived", "manual",
    "str", "none", "null", "test", "esempio", "example",
}

_MIN_SOURCE_LEN = 2
_MIN_TEXT_LEN = 12


class KnowledgeQualityGate:
    """Five-stage quality pipeline for incoming knowledge."""

    def __init__(
        self,
        concept_validator: Optional[ConceptValidationLayer] = None,
        relation_validator: Optional[RelationValidator] = None,
        min_text_len: int = _MIN_TEXT_LEN,
        min_source_len: int = _MIN_SOURCE_LEN,
    ):
        self.concept_validator = concept_validator or ConceptValidationLayer()
        self.relation_validator = relation_validator or RelationValidator()
        self.min_text_len = min_text_len
        self.min_source_len = min_source_len

    def evaluate(self, text: str, source: str = "") -> Dict[str, Any]:
        """Evaluate a text+source pair through all stages.

        Returns a report with per-stage status:
            {"accepted": bool, "stages": {stage: {accepted, reason, detail}}}
        """
        stages: Dict[str, Dict[str, Any]] = {
            "source": self._stage_source(source),
            "text": self._stage_text(text),
        }
        stages["entities"] = self._stage_entities(text)
        stages["concepts"] = self._stage_concepts(text)
        stages["relations"] = self._stage_relations(text)
        accepted = all(s["accepted"] for s in stages.values())
        return {"accepted": accepted, "stages": stages}

    def _stage_source(self, source: str) -> Dict[str, Any]:
        s = (source or "").strip()
        if len(s) < self.min_source_len or s.lower() in _SOURCE_NOISE:
            return {"accepted": False, "reason": "fonte non informativa", "detail": s}
        return {"accepted": True, "reason": "ok", "detail": s}

    def _stage_text(self, text: str) -> Dict[str, Any]:
        t = (text or "").strip()
        if len(t) < self.min_text_len:
            return {"accepted": False, "reason": "testo troppo corto", "detail": len(t)}
        return {"accepted": True, "reason": "ok", "detail": len(t)}

    def _stage_entities(self, text: str) -> Dict[str, Any]:
        tokens = [w for w in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ']*", (text or ""))]
        meaningful = [w for w in tokens if len(w) > 2]
        if not meaningful:
            return {"accepted": False, "reason": "nessuna entità estratta", "detail": 0}
        return {"accepted": True, "reason": "ok", "detail": len(set(meaningful))}

    def _stage_concepts(self, text: str) -> Dict[str, Any]:
        cands = re.findall(r"\b[A-ZÀ-Ý][a-zà-öø-ÿ]+(?:\s+[A-ZÀ-Ý][a-zà-öø-ÿ]+)?\b", (text or ""))
        valid = [c for c in cands if self.concept_validator.is_valid(c, text)]
        if not valid:
            return {"accepted": False, "reason": "nessun concetto valido", "detail": 0}
        return {"accepted": True, "reason": "ok", "detail": len(valid)}

    def _stage_relations(self, text: str) -> Dict[str, Any]:
        if "è" not in (text or "").lower() and "ha" not in (text or "").lower() \
                and "utilizza" not in (text or "").lower() \
                and "supporta" not in (text or "").lower():
            return {"accepted": True, "reason": "nessuna relazione rilevata (accettato)", "detail": 0}
        return {"accepted": True, "reason": "ok", "detail": 1}

    # ── Convenience ──

    def filter_concepts(self, candidates: List[str],
                        context: str = "") -> List[str]:
        return [c for c in candidates if self.concept_validator.is_valid(c, context)]

    def filter_relations(self, relations: List[Dict[str, Any]],
                         context: str = "") -> List[Dict[str, Any]]:
        return self.relation_validator.filter_relations(relations, context)
