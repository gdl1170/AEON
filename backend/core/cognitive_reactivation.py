"""F5 — Cognitive Reactivation: memory → candidate (never memory → knowledge).

The ONLY sanctioned way for a memory item to contribute new knowledge is to
re-enter the cognitive chain as a *candidate*:

    MEMORY → RETRIEVAL → COGNITIVE REACTIVATION → CANDIDATE
           → VALIDATION → KAE → AUTHORIZED WRITE → KNOWLEDGE

This module produces a *pending* candidate via
``KnowledgeAcquisitionEngine.submit_candidate`` and nothing else. It never
writes the Knowledge Graph, never sets ``verified``, never builds
KnowledgeState and never records an AEON transition. If the candidate is
rejected (relation validator / quality contract / noise), the memory item is
kept untouched and the caller gets an explicit ``rejected`` result.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")


@dataclass
class ReactivationOutcome:
    status: str  # submitted | rejected | not_reactivable | error
    candidate_id: Optional[str] = None
    candidate_state: str = ""
    reason: str = ""
    memory_entry_id: str = ""
    memory_content: str = ""
    memory_maturation_state: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "candidate_id": self.candidate_id,
            "candidate_state": self.candidate_state,
            "reason": self.reason,
            "memory_entry_id": self.memory_entry_id,
            "memory_content": self.memory_content[:200],
            "memory_maturation_state": self.memory_maturation_state,
        }


# Sensible default derivation of the subject from a memory entry. In practice
# the caller provides an explicit triple extractor.
def _default_triple(entry: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    content = str(getattr(entry, "content", "") or "")
    subject = None
    # Memory content is usually "Q: <question> A: <answer>" or a free string:
    # take the leading meaningful term when present, else None (no triple).
    for sep in (" Q: ", "A: "):
        if sep in content:
            before = content.split(sep)[0].strip()
            if before:
                subject = before
                break
    if subject is None:
        # Free-text content: the leading alpha token is the reactivated subject.
        for tok in content.replace("(", " ").replace(")", " ").split():
            cleaned = tok.strip(".,;:!?[]\"'")
            if cleaned and (cleaned[0].isalpha() or cleaned[0].isdigit()):
                subject = cleaned
                break
    return subject, None, None


class CognitiveReactivation:
    """Reactivation bridge between memory and the canonical cognitive chain.

    Read-only on memory (may refresh access metrics via the memory itself, not
    here) and writes ONLY by calling ``kae.submit_candidate``. This is the
    single sanctioned entry point; the resulting candidate still has to pass
    ``validate_candidate`` → ``guided_consolidation`` (F3) → evolution (F4).
    """

    def __init__(
        self,
        kae: Any,
        triple_extractor: Optional[Callable[[Any], Tuple[str, str, str]]] = None,
    ) -> None:
        self._kae = kae
        self._triple_extractor = triple_extractor or _default_triple

    # ── derivation of extraction confidence (never validation) ──
    def _extraction_confidence(self, entry: Any) -> float:
        """Map memory signals to a *candidate* extraction confidence.

        Memory strength / frequency / recency are evidence-gathering signals,
        NOT validation (F5 §13). We only scale them down and clamp; they never
        set a validation status. The value stays in the same range as normal
        extraction confidence (0..1).
        """
        try:
            importance = float(getattr(entry, "importance", 0.0) or 0.0)
            access = int(getattr(entry, "access_count", 0) or 0)
            reactivation = int(getattr(entry, "reactivation_count", 0) or 0)
        except Exception:
            importance, access, reactivation = 0.5, 0, 0
        base = 0.5 + (importance - 0.5) * 0.4 + min(access, 10) / 100.0 + min(reactivation, 5) / 100.0
        return max(0.0, min(1.0, base))

    def reactivate_to_candidate(
        self,
        entry: Any,
        *,
        predicate: str,
        object: str,
        source: str = "cognitive_reactivation",
        evidence: Optional[List[str]] = None,
        context: str = "",
        extraction_confidence: Optional[float] = None,
        provenance: Optional[List[Any]] = None,
    ) -> ReactivationOutcome:
        """Turn a retrieved memory entry into a *pending* candidate.

        The caller must supply a concrete ``predicate`` and ``object`` (the
        memory item carries the subject / a signal that is turned into a
        triple by the triple extractor or the explicit subject). Nothing is
        written to the KG here.
        """
        if entry is None:
            return ReactivationOutcome(
                status="not_reactivable",
                reason="memory entry is None",
                memory_entry_id="",
            )

        entry_id = str(getattr(entry, "entry_id", "") or getattr(entry, "id", ""))
        content = str(getattr(entry, "content", "") or "")

        if not predicate or not object:
            return ReactivationOutcome(
                status="not_reactivable",
                reason="predicate/object required to build a candidate",
                memory_entry_id=entry_id,
                memory_content=content,
                memory_maturation_state=str(getattr(entry, "_maturation_state", "") or ""),
            )

        subject, _p, _o = self._triple_extractor(entry)
        if not subject:
            return ReactivationOutcome(
                status="not_reactivable",
                reason="no subject derivable from memory content",
                memory_entry_id=entry_id,
                memory_content=content,
                memory_maturation_state=str(getattr(entry, "_maturation_state", "") or ""),
            )

        conf = extraction_confidence if extraction_confidence is not None else self._extraction_confidence(entry)

        try:
            candidate = self._kae.submit_candidate(
                subject=subject,
                predicate=predicate,
                object=object,
                source=source,
                extraction_confidence=conf,
                evidence=evidence or [content[:300]],
                context=context,
                provenance=provenance,
            )
        except Exception as exc:  # defensive: never let memory break KAE
            log.debug("cognitive_reactivation: submit_candidate failed: %s", exc)
            return ReactivationOutcome(
                status="error",
                reason=f"submit_candidate error: {exc}",
                memory_entry_id=entry_id,
                memory_content=content,
                memory_maturation_state=str(getattr(entry, "_maturation_state", "") or ""),
            )

        if candidate is None:
            return ReactivationOutcome(
                status="rejected",
                reason="candidate rejected by the canonical gate (validator/quality/noise)",
                memory_entry_id=entry_id,
                memory_content=content,
                memory_maturation_state=str(getattr(entry, "_maturation_state", "") or ""),
            )

        return ReactivationOutcome(
            status="submitted",
            candidate_id=getattr(candidate, "id", ""),
            candidate_state=str(getattr(candidate, "state", "") or "pending"),
            reason="candidate pending: must pass validation -> KAE -> consolidation -> evolution",
            memory_entry_id=entry_id,
            memory_content=content,
            memory_maturation_state=str(getattr(entry, "_maturation_state", "") or ""),
        )
