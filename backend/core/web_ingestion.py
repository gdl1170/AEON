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


def _enrich_via_orchestrator(content: str, confidence: float, source: str) -> None:
    """Run the scanned content through the InteractionOrchestrator so web
    perception also feeds the cognitive cycle (episodic experience,
    curiosity, goals), not only the knowledge pipeline."""
    gs = _state()
    orchestrator = getattr(gs, "interaction_orchestrator", None)
    if orchestrator is None:
        return
    try:
        from core.experience_object import SourceType

        exp = orchestrator.create_experience(
            raw_input=content[:500],
            source_type=SourceType.WEB_PAGE,
            source_name=source,
            context={
                "full_content": content[:2000],
                "confidence": confidence,
                "truncated": len(content) > 500,
            },
        )
        exp.epistemic.confidence = confidence
        orchestrator.process(
            exp=exp,
            engine=getattr(gs, "engine", None),
            memory=getattr(gs, "memory", None),
            ontology=getattr(gs, "ontology", None),
            reasoning=getattr(gs, "reasoning", None),
            simulation=getattr(gs, "simulation", None),
            meta_cognition=getattr(gs, "meta_cognition", None),
            curiosity_engine=getattr(gs, "curiosity_engine", None),
            goal_manager=getattr(gs, "goal_manager", None),
            motivation=getattr(gs, "motivation", None),
            self_model=getattr(gs, "self_model", None),
            world_model=getattr(gs, "world_model", None),
            exploration=getattr(gs, "exploration", None),
            autonomy=getattr(gs, "autonomy", None),
            identity=getattr(gs, "identity", None),
            progression=getattr(gs, "progression", None),
            evaluator=getattr(gs, "evaluator", None),
            budget=getattr(gs, "budget", None),
            user_model=getattr(gs, "user_model", None),
        )
    except Exception:
        log.debug("Orchestrator web processing failed", exc_info=True)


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

    # 0) Register the ingested page as a persistent SourceRecord in the Source
    # Continuum so it becomes re-elaborable, regardless of the extraction path.
    try:
        from core.source_continuum import register_ingested_source
        register_ingested_source(
            content=content,
            origin=web_source,
            source_type="web",
            provenance={"scanner": "web_ingestion", "url": str(source)[:500]},
            initial_process=True,
        )
    except Exception:
        log.debug("web_ingestion: continuum registration skipped", exc_info=True)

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
                _enrich_via_orchestrator(content, confidence, web_source)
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
                _enrich_via_orchestrator(content, confidence, web_source)
                return
        except Exception:
            log.exception("Web ingestion via KAE failed — falling back to memory")

    # 3) Fallback: legacy evolutionary-memory path (KAE not wired).
    _store_to_memory(gs, content, embedding, confidence, source)
    _enrich_via_orchestrator(content, confidence, web_source)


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
