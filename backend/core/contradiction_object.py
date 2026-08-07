from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from models.lil_models import LilContradictionObject

log = logging.getLogger("aeon.lil.contradiction")

_EXPLANATION_TEMPLATES = {
    "it": {
        "temporal": "Non è una vera contraddizione: i due dati valgono in momenti diversi ({a}; {b}). Il tempo di riferimento li rende compatibili.",
        "contextual": "Non è una vera contraddizione: i due dati valgono in contesti diversi ({a}; {b}).",
        "source": "I dati provengono da fonti con affidabilità diversa ({a}; {b}). La discrepanza potrebbe dipendere dalle fonti.",
        "apparent": "La contraddizione è solo apparente: uno dei due dati è espresso con linguaggio incerto o ipotetico.",
        "unresolved": "Ho registrato una contraddizione interna non ancora risolta tra \"{a}\" e \"{b}\". Non posso confermare nessuna delle due in modo definitivo.",
    },
    "en": {
        "temporal": "This is not a real contradiction: the two facts hold at different times ({a}; {b}). The reference time makes them compatible.",
        "contextual": "This is not a real contradiction: the two facts hold in different contexts ({a}; {b}).",
        "source": "The facts come from sources with different reliability ({a}; {b}). The discrepancy may depend on the sources.",
        "apparent": "The contradiction is only apparent: one of the two facts is expressed with uncertain or hypothetical language.",
        "unresolved": "I registered an unresolved internal contradiction between \"{a}\" and \"{b}\". I cannot confirm either of them definitively.",
    },
}

_SEVERITY_RULES = [
    ("source", "low"),
    ("temporal", "low"),
    ("contextual", "low"),
    ("apparent", "medium"),
]


class ContradictionObjectEngine:
    """LIL Contradiction Objects: claims paired with sources, evidence,
    context and temporality, each ready to be explained in natural language.
    Linked to the CMC ConflictRecords when available."""

    def __init__(self, cmc: Any = None, uncertainty_realizer: Any = None) -> None:
        self._cmc = cmc
        self._uncertainty_realizer = uncertainty_realizer
        self._objects: Dict[str, LilContradictionObject] = {}
        self._synced_conflict_ids: set = set()
        self._max_objects = 500

    def create_from_claims(
        self,
        claim_a: str,
        claim_b: str,
        source_a: str = "",
        source_b: str = "",
        context: str = "",
        evidence_a: Optional[List[str]] = None,
        evidence_b: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        contradiction_type = self._classify_type(claim_a, claim_b)
        severity = self._severity(contradiction_type)
        obj = LilContradictionObject(
            contradiction_id=str(uuid.uuid4())[:12],
            claim_a=claim_a,
            claim_b=claim_b,
            source_a=source_a,
            source_b=source_b,
            evidence_a=evidence_a or [],
            evidence_b=evidence_b or [],
            context=context,
            contradiction_type=contradiction_type,
            severity=severity,
        )
        self._objects[obj.contradiction_id] = obj
        if len(self._objects) > self._max_objects:
            excess = len(self._objects) - self._max_objects
            for key in list(self._objects.keys())[:excess]:
                del self._objects[key]
        return obj.to_dict()

    def _classify_type(self, a: str, b: str) -> str:
        a_lower, b_lower = a.lower(), b.lower()
        temporal_terms = ["durante", "prima", "dopo", "nel", "oggi", "ieri",
                          "recentemente", "during", "before", "after", "today", "recently"]
        if any(re.search(r"\b" + re.escape(t) + r"\b", a_lower) or re.search(r"\b" + re.escape(t) + r"\b", b_lower) for t in temporal_terms):
            return "temporal"
        context_terms = ["in contesto", "quando", "se", "nel caso", "in context", "when", "if", "in case"]
        if any(re.search(r"\b" + re.escape(t) + r"\b", a_lower) or re.search(r"\b" + re.escape(t) + r"\b", b_lower) for t in context_terms):
            return "contextual"
        uncertain_terms = ["forse", "probabilmente", "potrebbe", "maybe", "perhaps", "probably", "might"]
        if any(re.search(r"\b" + re.escape(t) + r"\b", a_lower) for t in uncertain_terms) or any(re.search(r"\b" + re.escape(t) + r"\b", b_lower) for t in uncertain_terms):
            return "apparent"
        return "unresolved"

    def _severity(self, contradiction_type: str) -> str:
        for ctype, sev in _SEVERITY_RULES:
            if contradiction_type == ctype:
                return sev
        return "high"

    def explain(self, contradiction_id: str, language: str = "it") -> Optional[str]:
        obj = self._objects.get(contradiction_id)
        if not obj:
            return None
        templates = _EXPLANATION_TEMPLATES.get(language, _EXPLANATION_TEMPLATES["it"])
        template = templates.get(obj.contradiction_type, templates["unresolved"])
        source_a = f"{obj.source_a}" if obj.source_a else "fonte non specificata"
        source_b = f"{obj.source_b}" if obj.source_b else "fonte non specificata"
        if language != "it":
            source_a = source_a if obj.source_a else "unspecified source"
            source_b = source_b if obj.source_b else "unspecified source"
        explanation = template.format(
            a=obj.claim_a[:160], b=obj.claim_b[:160],
            source_a=source_a, source_b=source_b,
        )
        obj.explanation = explanation
        return explanation

    def resolve(
        self,
        contradiction_id: str,
        resolution_strategy: str = "",
        preferred_claim: Optional[str] = None,
    ) -> bool:
        obj = self._objects.get(contradiction_id)
        if not obj:
            return False
        obj.status = "resolved"
        obj.resolution_strategy = resolution_strategy or (
            preferred_claim[:120] if preferred_claim else "documented"
        )
        return True

    def sync_from_cmc(self) -> int:
        if self._cmc is None:
            return 0
        try:
            conflicts = self._cmc.get_conflicts()
        except Exception:
            return 0
        synced = 0
        for conflict in conflicts:
            cid = conflict.get("conflict_id")
            if not cid or cid in self._synced_conflict_ids:
                continue
            obj = LilContradictionObject(
                contradiction_id=str(uuid.uuid4())[:12],
                claim_a=conflict.get("entry_a_content", ""),
                claim_b=conflict.get("entry_b_content", ""),
                source_a=conflict.get("entry_a_source", ""),
                source_b=conflict.get("entry_b_source", ""),
                contradiction_type=conflict.get("contradiction_type", "unresolved"),
                status="resolved" if conflict.get("resolution") else "open",
                related_conflict_ids=[cid],
            )
            self._objects[obj.contradiction_id] = obj
            self._synced_conflict_ids.add(cid)
            synced += 1
        return synced

    def get_contradictions(
        self,
        status: Optional[str] = None,
        contradiction_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        items = list(self._objects.values())
        if status:
            items = [o for o in items if o.status == status]
        if contradiction_type:
            items = [o for o in items if o.contradiction_type == contradiction_type]
        items.sort(key=lambda o: o.detected_at, reverse=True)
        return [o.to_dict() for o in items]

    def get_state(self) -> Dict[str, Any]:
        open_count = sum(1 for o in self._objects.values() if o.status == "open")
        return {
            "objects": len(self._objects),
            "open": open_count,
            "resolved": len(self._objects) - open_count,
            "synced_from_cmc": len(self._synced_conflict_ids),
            "cmc_bound": self._cmc is not None,
        }

    def persist(self) -> Dict[str, Any]:
        return {
            "objects": [o.to_dict() for o in self._objects.values()],
            "synced_conflict_ids": list(self._synced_conflict_ids),
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self._objects.clear()
        for od in data.get("objects", []):
            self._objects[od["contradiction_id"]] = LilContradictionObject(
                contradiction_id=od["contradiction_id"],
                claim_a=od["claim_a"],
                claim_b=od["claim_b"],
                source_a=od.get("source_a", ""),
                source_b=od.get("source_b", ""),
                evidence_a=od.get("evidence_a", []),
                evidence_b=od.get("evidence_b", []),
                context=od.get("context", ""),
                detected_at=od.get("detected_at", time.time()),
                contradiction_type=od.get("contradiction_type", "unresolved"),
                severity=od.get("severity", "medium"),
                status=od.get("status", "open"),
                resolution_strategy=od.get("resolution_strategy", ""),
                explanation=od.get("explanation", ""),
                related_conflict_ids=od.get("related_conflict_ids", []),
            )
        self._synced_conflict_ids = set(data.get("synced_conflict_ids", []))
