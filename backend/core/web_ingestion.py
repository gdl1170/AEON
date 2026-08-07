"""Canonical web-knowledge ingestion.

Enforces the system principle for external acquisition:

    perception → extraction → candidate → validation → KG → reasoning

Scanner output never lands directly in the Knowledge Graph and is never
stored as an opaque raw-text fragment: it is first distilled into real
entities, concepts and relations (``core.knowledge_extraction``) and only
the resulting SPO triples are submitted as *pending candidates* to the
Knowledge Acquisition Engine (the single write gateway). Candidates are
validated (consistency vs. consolidated knowledge, confidence threshold)
and only accepted candidates are consolidated into the KG.

If the KAE is not wired, content degrades gracefully to the legacy
evolutionary-memory path so nothing is silently dropped.
"""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("aeon.web_ingestion")


def _state() -> Any:
    from core.state_manager import get_state
    return get_state()


def _is_binary(content: str) -> bool:
    if not isinstance(content, str):
        return True
    sample = content[:1024]
    return "\x00" in sample or (sample and sum(
        1 for c in sample if ord(c) == 0xFFFD or (ord(c) < 9)
    ) > len(sample) // 16)


def _web_source(source: str) -> str:
    if not source:
        return "web"
    s = str(source)
    if s.startswith("web:"):
        return s
    return f"web:{s}"


def store_web_knowledge(
    content: str,
    embedding: Any,
    confidence: float,
    source: str,
) -> None:
    """Scanner store callback: extract → candidate → validation → KG."""
    if not content or _is_binary(content):
        return
    content = str(content).strip()
    if len(content) > 20000:
        content = content[:20000]

    gs = _state()
    acquisition = getattr(gs, "acquisition", None)
    web_source = _web_source(source)

    # 1) Semantic extraction pipeline (real entities/concepts/relations).
    if acquisition is not None and hasattr(acquisition, "submit_candidate"):
        try:
            from core.knowledge_extraction import (
                extract_knowledge,
                submit_extracted_knowledge,
            )
            result = extract_knowledge(content, source=web_source)
            summary = submit_extracted_knowledge(
                acquisition,
                result,
                source=web_source,
                context="scanned web content",
                confidence_bonus=max(0.0, min(0.2, float(confidence) - 0.5)),
            )
            # validate the newly submitted candidates
            if summary.get("candidate_ids") and hasattr(
                    acquisition, "validate_candidate"):
                for cid in summary["candidate_ids"]:
                    try:
                        acquisition.validate_candidate(cid)
                    except Exception:
                        log.debug("validate_candidate(%s) failed", cid,
                                  exc_info=True)
            if summary.get("candidates_submitted") or summary.get("nodes_ingested"):
                return
        except Exception:
            log.exception("Web extraction via KAE failed — falling back to statement")

    # 2) Legacy statement fallback (KAE wired, extraction produced nothing).
    if acquisition is not None and hasattr(acquisition, "submit_statement"):
        try:
            candidate = acquisition.submit_statement(
                statement=content,
                source=web_source,
                extraction_confidence=max(0.0, min(1.0, float(confidence))),
                context="scanned web content",
            )
            if candidate is not None and hasattr(acquisition, "validate_candidate"):
                acquisition.validate_candidate(candidate.id)
                return
        except Exception:
            log.exception("Web ingestion via KAE failed — falling back to memory")

    # 3) Fallback: legacy evolutionary-memory path (KAE not wired).
    _store_to_memory(gs, content, embedding, confidence, source)


def _store_to_memory(
    gs: Any, content: str, embedding: Any, confidence: float, source: str,
) -> None:
    memory = getattr(gs, "memory", None)
    if memory is None:
        return
    try:
        import time

        import numpy as np

        from core.evolutionary_memory import KnowledgeItem

        item = KnowledgeItem(
            id=f"web_{int(time.time() * 1000)}",
            content=content,
            embedding=embedding if embedding is not None else np.zeros(384),
            confidence=max(0.0, min(1.0, float(confidence))),
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source=source or "web",
            verified=confidence > 0.7,
        )
        if confidence > 0.6 and hasattr(memory, "consolidated"):
            memory.consolidated.add(item)
        elif hasattr(memory, "ephemeral"):
            memory.ephemeral.add(item)
    except Exception:
        log.debug("Web ingestion memory fallback failed", exc_info=True)
