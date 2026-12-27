"""Parallel module orchestration for the /ask pipeline.

Extracted from ``api.routes.ask._ask_sync`` (blocco 19 of the migration table).
Owns ONE responsibility: run the four supporting modules (reasoning, simulation,
evaluator, language analysis) concurrently and return their outputs.

The heavy cognitive pipeline (``CognitiveRouter.process``) runs *before* this;
these modules decorate or support its result and never re-decide the answer.
Simulation is routed through the request-scoped cache so the router's own
simulation phase and this one are paid once when semantically identical.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, List


@dataclass
class ModuleOutputs:
    reasoning_output: Any = None
    simulation_result: Any = None
    evaluator_output: Any = None
    lang_result: Any = None


class ModuleOrchestrator:
    """Run the four supporting modules in parallel, fail-open per module."""

    def __init__(self, note_failure: Callable[..., None]) -> None:
        # ``note_failure(component, exc)`` reports an optional module failure
        # without costing the answer. Injected so behaviour is identical to the
        # handler's existing ``_note_optional_failure``.
        self._note_failure = note_failure

    def run(
        self,
        *,
        q: str,
        embedding: Any,
        answer: str,
        confidence: float,
        question_type: str,
        router_result: Dict[str, Any],
        augmented_memory_items: List[Any],
        reasoning: Any,
        simulation: Any,
        evaluator: Any,
        language_cognition: Any,
        request_ctx: Any,
        sm: Any,
    ) -> ModuleOutputs:
        def _run_reasoning() -> Any:
            try:
                plan = router_result.get("reasoning_plan") or {}
                planned_order = plan.get("chosen") or ["REASONING_ENGINE", "MEMORY_DEDUCTION"]
                supported = {"REASONING_ENGINE", "MEMORY_DEDUCTION"}
                output_strategies = [s for s in planned_order if s in supported]
                if not output_strategies:
                    output_strategies = ["REASONING_ENGINE", "MEMORY_DEDUCTION"]

                for strategy in output_strategies:
                    if strategy == "REASONING_ENGINE" and getattr(sm, "reasoning_engine", None) is not None:
                        try:
                            target_concepts = router_result.get("resolved_concepts") or router_result.get("concepts") or []
                            if not target_concepts and router_result.get("entities"):
                                ents = [
                                    e
                                    for e in router_result["entities"]
                                    if isinstance(e, str)
                                    and len(e) > 2
                                    and e.lower()
                                    not in {
                                        "what", "can", "be", "deduced", "about",
                                        "who", "where", "when", "why", "how",
                                    }
                                ]
                                target_concepts = ents[:3]
                            trace = sm.reasoning_engine.reason(
                                q,
                                ontology=getattr(sm, "ontology", None),
                                knowledge_graph=getattr(sm, "knowledge_graph", None),
                                procedural_memory=getattr(sm, "procedural_memory", None),
                                target_concepts=target_concepts,
                            )
                            if trace is not None and trace.inferences:
                                for inf in trace.inferences:
                                    if inf.reasoning_type in ("deductive", "inductive", "abductive"):
                                        router_result.setdefault("reasoning_path", []).append(
                                            f"reasoning_engine: {str(getattr(trace, 'conclusion', '') or '')[:100]}"
                                        )
                                        return trace
                        except Exception as exc:
                            self._note_failure("reasoning_engine_strategy", exc)

                    elif strategy == "MEMORY_DEDUCTION" and reasoning:
                        try:
                            premises = [m.content for m in augmented_memory_items[:3] if len(m.content) > 10]
                            if question_type in ("reasoning", "knowledge"):
                                res = reasoning.deduce(premises or [q], q)
                                if res is not None:
                                    router_result.setdefault("reasoning_path", []).append(
                                        f"reasoning_module_deduce: {str(res)[:100]}"
                                    )
                                return res
                            elif question_type == "creativity":
                                return reasoning.analogize(q, "creative scenario")
                            else:
                                return reasoning.induce([q])
                        except Exception as exc:
                            self._note_failure("reasoning_module_strategy", exc)
            except Exception as exc:
                self._note_failure("reasoning_strategy", exc)
            return None

        def _run_simulation() -> Any:
            try:
                if simulation and question_type in ("reasoning", "creativity"):
                    if request_ctx is not None:
                        # The router's simulation phase asks the same engine the
                        # same scenario in the same request: pay once.
                        return request_ctx.simulate(
                            "ask.module_simulation", q, {},
                            lambda: simulation.simulate(q),
                            engine=simulation,
                        )
                    return simulation.simulate(q)
            except Exception as exc:
                self._note_failure("simulation_module", exc)
            return None

        def _run_evaluator() -> Any:
            return evaluator.evaluate_full(embedding, answer, confidence)

        def _run_language_analysis() -> Any:
            try:
                if language_cognition:
                    return language_cognition.understand(q, embedding)
            except Exception as exc:
                self._note_failure("language_analysis", exc)
            return None

        executor = ThreadPoolExecutor(max_workers=4)
        futures = {
            "reasoning": executor.submit(_run_reasoning),
            "simulation": executor.submit(_run_simulation),
            "evaluator": executor.submit(_run_evaluator),
            "language": executor.submit(_run_language_analysis),
        }
        try:
            return ModuleOutputs(
                reasoning_output=futures["reasoning"].result(),
                simulation_result=futures["simulation"].result(),
                evaluator_output=futures["evaluator"].result(),
                lang_result=futures["language"].result(),
            )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
