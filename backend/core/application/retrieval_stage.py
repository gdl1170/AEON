"""Retrieval context stage for /ask.

Extracted from ``api.routes.ask._ask_sync`` (migration table blocks 5 and 6).
Owns one responsibility: build the per-request context the cognitive pipeline
consumes — memory items, augmented memory, novelty, question analysis,
question type and the engine's activation for this embedding.

Retrieval is request-scoped: the router's own observation retrieve is the same
call with the same arguments, so ``request_ctx`` makes it paid once.
"""

from __future__ import annotations

import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np

log = logging.getLogger("aeon")


def retrieve_memory(
    memory: Any,
    embedding: Any,
    top_k: int = 5,
    query_text: Optional[str] = None,
) -> List[Any]:
    """Call ``memory.retrieve`` forwarding the query text when supported.

    F-07: the lexical relevance signal needs the question text. Test doubles
    and legacy stores that only accept ``(embedding, top_k)`` keep working.
    """
    retrieve = getattr(memory, "retrieve", None)
    if retrieve is None:
        return []
    accepts_query_text = False
    if query_text is not None:
        try:
            params = inspect.signature(retrieve).parameters
        except (TypeError, ValueError):
            params = {}
        accepts_query_text = "query_text" in params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
    if accepts_query_text:
        return list(retrieve(embedding, top_k=top_k, query_text=query_text))
    return list(retrieve(embedding, top_k=top_k))


@dataclass
class AugmentedMemoryItem:
    """One item added by the augmented (secondary store) retrieval."""

    content: str
    embedding: Any
    source: str
    confidence: float


@dataclass
class RetrievalOutputs:
    memory_items: List[Any] = field(default_factory=list)
    augmented_memory_items: List[Any] = field(default_factory=list)
    novelty: float = 0.5
    analysis: Any = None
    processed: Any = None
    question_type: str = "knowledge"
    ctx: Optional[List[Dict[str, Any]]] = None


class RetrievalStage:
    """Memory retrieval, augmentation and question analysis."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def run(
        self,
        *,
        q: str,
        embedding: Any,
        ctx_raw: Any,
        memory: Any,
        memory_retrieval: Any,
        engine: Any,
        request_ctx: Any,
        publish_event: Callable[[str, Dict[str, Any]], Any],
        detect_question_type: Callable[[str], str],
        question_analysis_cls: Any,
    ) -> RetrievalOutputs:
        if request_ctx is not None:
            # Same embedding, same top_k, same store as the orchestrator's
            # observation retrieve: pay once per request instead of twice.
            memory_items = list(
                request_ctx.retrieve(
                    "ask.memory_items",
                    embedding,
                    5,
                    lambda: retrieve_memory(memory, embedding, 5, q),
                    store=memory,
                )
            )
        else:
            memory_items = retrieve_memory(memory, embedding, 5, q)

        augmented_memory_items = list(memory_items)
        if memory_retrieval is not None:
            try:
                if request_ctx is not None:
                    extra = list(
                        request_ctx.retrieve(
                            "ask.memory_retrieval",
                            embedding,
                            3,
                            lambda: memory_retrieval.retrieve(q, embedding, top_k=3),
                            store=memory_retrieval,
                        )
                    )
                else:
                    extra = memory_retrieval.retrieve(q, embedding, top_k=3)
                seen = {m.content for m in memory_items if hasattr(m, "content") and m.content}
                for r in extra:
                    c = r.get("content", "")
                    if c and c not in seen:
                        seen.add(c)
                        # The original built a class inside this loop and read
                        # the loop locals in its class body; that always raised
                        # NameError, which the except swallowed, so augmented
                        # retrieval never actually contributed an item. A plain
                        # dataclass keeps the intended behaviour and is testable.
                        augmented_memory_items.append(
                            AugmentedMemoryItem(
                                content=c,
                                embedding=embedding,
                                source=r.get("source", "unified"),
                                confidence=float(r.get("score", 0.5)),
                            )
                        )
            except Exception as exc:
                # Augmented retrieval is additive: the base retrieval above is
                # already in memory_items, so the answer stands without it.
                request_ctx_local = request_ctx
                if request_ctx_local is not None:
                    request_ctx_local.record_degradation(
                        phase="memory_retrieval",
                        component="augmented_memory_retrieval",
                        exception_type=type(exc).__name__,
                        failure_policy="fail_open_advisory",
                        fallback_used=True,
                        recovered=True,
                        degraded=False,
                    )

        publish_event(
            "cognitive.thought",
            {
                "question": q[:120],
                "memory_items": len(memory_items),
                "neurons": len(engine.neurons),
            },
        )

        max_sim = max(
            (
                float(
                    np.dot(embedding, m.embedding)
                    / (np.linalg.norm(embedding) * np.linalg.norm(m.embedding) + 1e-8)
                )
                for m in augmented_memory_items
            ),
            default=0.0,
        )
        novelty = float(np.clip(1.0 - max_sim, 0.1, 0.95))
        analysis = question_analysis_cls.from_text(q, embedding, novelty=novelty)

        ctx: Optional[List[Dict[str, Any]]] = None
        if ctx_raw:
            ctx = [{"role": t.role, "content": t.content} for t in ctx_raw[-6:]]

        # The engine's activation is one operation per request: it mutates
        # connection strength, so running it twice for the same embedding
        # doubled the learning step for no result (the return value is unused).
        processed = engine.process_question(embedding)
        question_type = detect_question_type(q)
        engine.update_neuron_specializations(question_type, embedding)

        return RetrievalOutputs(
            memory_items=memory_items,
            augmented_memory_items=augmented_memory_items,
            novelty=novelty,
            analysis=analysis,
            processed=processed,
            question_type=question_type,
            ctx=ctx,
        )
