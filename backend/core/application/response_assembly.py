"""Response assembly for /ask: CRE response id and knowledge-reuse emission.

Extracted from ``api.routes.ask._ask_sync`` (migration table block 30). Owns
the identity decoration of the answer (the Cognitive Response Engine object) and
the read-path knowledge-reuse observation. Both are fail-open: a failure is
reported through ``note_failure`` and the answer stands.

No new reasoning is performed here; it consumes what the pipeline produced.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List

log = logging.getLogger("aeon")


class ResponseAssembly:
    """CRE identity + knowledge-reuse observation."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        self._note_failure = note_failure

    def build_response_id(
        self,
        cre: Any,
        *,
        question: str,
        answer: str,
        confidence: float,
        doubt: float,
        structured: Any,
        evaluator_output: Any,
        engine: Any,
        memory: Any,
        ontology: Any,
        identity: Any,
        progression: Any,
        autonomy: Any,
        reasoning_output: Any,
        simulation_result: Any,
        curiosity_questions: List[str],
        total_questions: int,
    ) -> str:
        try:
            cre_response = cre.build(
                question=question,
                answer=answer,
                confidence=confidence,
                doubt=doubt,
                structured=structured,
                evaluator_output=evaluator_output,
                engine_state={
                    "neuron_count": len(engine.neurons),
                    "connection_count": sum(len(n.connections) for n in engine.neurons.values()),
                    "total_questions": total_questions,
                },
                memory_state={
                    "item_count": len(memory.consolidated.items) + len(memory.ephemeral.items)
                    if hasattr(memory, "consolidated")
                    else 0
                },
                ontology_state={"version": len(ontology.entities) if hasattr(ontology, "entities") else 0},
                identity_state={"stability": identity.stability},
                progression=progression,
                autonomy=autonomy,
                reasoning_output=reasoning_output,
                simulation_result=simulation_result,
                curiosity_questions=curiosity_questions or [],
                neuron_count=len(engine.neurons),
                connection_count=sum(len(n.connections) for n in engine.neurons.values()),
                concept_count=len(ontology.entities) if hasattr(ontology, "entities") else 0,
                relation_count=len(ontology.relations) if hasattr(ontology, "relations") else 0,
            )
            return cre_response.response_id
        except Exception as e:
            self._note_failure("response_id", e, phase="composizione", degraded=False)
            log.warning(f"CRE build failed: {e}")
            return ""

    def emit_knowledge_reuse(
        self,
        cognitive_router: Any,
        emit_fn: Callable[..., None],
        *,
        q: str,
        response_id: str,
        confidence: float,
        error: float,
        doubt: float,
        consistency: float,
        router_result: Dict[str, Any],
    ) -> None:
        try:
            kg_nodes = list(cognitive_router._last_kg_nodes() or []) if hasattr(cognitive_router, "_last_kg_nodes") else []
            emit_fn(
                q=q,
                query_id=response_id,
                confidence=confidence,
                error=error,
                doubt=doubt,
                consistency=consistency,
                router_result=router_result,
                kg_nodes=kg_nodes,
            )
        except Exception as e:
            self._note_failure("knowledge_reuse_emission", e, phase="composizione", degraded=False)
            log.debug("knowledge reuse emission skipped", exc_info=True)
