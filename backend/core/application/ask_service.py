"""Application service for /ask: the single owner of orchestration.

This module owns the *sequence* of the /ask pipeline after the cheap entry
checks (response cache, source slash commands, computational short-circuit).
Every step is a stage with one responsibility:

    InteractionStage → RetrievalStage → CognitiveCoreStage
    → ObservabilityStage → ModuleOrchestrator → ResponsePipeline
    → ResponseAssembly → AnswerComposer

The HTTP handler keeps only the adapter duties (cache lookup, slash commands,
computational answers, HTTP mapping). Dependencies are injected explicitly by
the adapter so this module never imports the API layer.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from typing import Any, Dict

import numpy as np

from core.application.answer_composer import AnswerComposer
from core.application.cognitive_core_stage import CognitiveCoreStage
from core.application.deterministic_answer import (
    build_deterministic_result,
    route_carries_terminal_answer,
)
from core.application.interaction_stage import InteractionStage
from core.application.module_orchestrator import ModuleOrchestrator
from core.application.observability_stage import ObservabilityStage
from core.application.response_assembly import ResponseAssembly
from core.application.response_pipeline import ResponsePipeline
from core.application.retrieval_stage import RetrievalStage
from core.cognitive_query_router import QueryCategory
from core.experience_object import SourceType
from core.pipeline.request_context import current_request_context
from models.state import OutputQualityMetric, QuestionAnalysis

log = logging.getLogger("aeon")

_SINGLETONS = (
    "autonomy",
    "budget",
    "cognitive_cycle",
    "cognitive_router",
    "cre",
    "curiosity_engine",
    "engine",
    "evaluator",
    "exploration",
    "goal_manager",
    "identity",
    "identity_evolution",
    "interaction_controller",
    "interaction_orchestrator",
    "knowledge_graph",
    "language_cognition",
    "learning",
    "memory",
    "meta",
    "meta_cognition",
    "motivation",
    "observatory",
    "ontology",
    "orchestrator",
    "progression",
    "reasoning",
    "self_model",
    "simulation",
    "state",
    "value_system",
    "world_model",
)

_CALLABLES = (
    "emit_knowledge_reuse",
    "maybe_reprocess",
    "note_failure",
    "publish_event",
    "publish_request_metrics",
    "value_evaluation_enabled",
)

_SERVICES = (
    "argumentation_planner",
    "argumentation_validator",
    "compose",
    "lossless_blob",
    "query_router",
    "response_cache",
    "sm",
)


class AskApplicationService:
    """Run one /ask request through the canonical pipeline."""

    def run(
        self,
        *,
        q: str,
        ctx_raw: Any,
        embedding: Any,
        route: Any,
        fingerprint: str,
        start_time: float,
        deps: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Injected singletons and adapters, bound to names the pipeline body
        # reads. Explicit injection keeps core independent from the API layer.

        autonomy = deps["autonomy"]
        budget = deps["budget"]
        cognitive_cycle = deps["cognitive_cycle"]
        cognitive_router = deps["cognitive_router"]
        cre = deps["cre"]
        curiosity_engine = deps["curiosity_engine"]
        engine = deps["engine"]
        evaluator = deps["evaluator"]
        exploration = deps["exploration"]
        goal_manager = deps["goal_manager"]
        identity = deps["identity"]
        identity_evolution = deps["identity_evolution"]
        interaction_controller = deps["interaction_controller"]
        interaction_orchestrator = deps["interaction_orchestrator"]
        knowledge_graph = deps["knowledge_graph"]
        language_cognition = deps["language_cognition"]
        learning = deps["learning"]
        memory = deps["memory"]
        meta = deps["meta"]
        meta_cognition = deps["meta_cognition"]
        motivation = deps["motivation"]
        observatory = deps["observatory"]
        ontology = deps["ontology"]
        orchestrator = deps["orchestrator"]
        progression = deps["progression"]
        reasoning = deps["reasoning"]
        self_model = deps["self_model"]
        simulation = deps["simulation"]
        state = deps["state"]
        value_system = deps["value_system"]
        world_model = deps["world_model"]
        emit_knowledge_reuse = deps["emit_knowledge_reuse"]
        maybe_reprocess = deps["maybe_reprocess"]
        note_failure = deps["note_failure"]
        publish_event = deps["publish_event"]
        publish_request_metrics = deps["publish_request_metrics"]
        value_evaluation_enabled = deps["value_evaluation_enabled"]
        argumentation_planner = deps["argumentation_planner"]
        argumentation_validator = deps["argumentation_validator"]
        compose = deps["compose"]
        lossless_blob = deps["lossless_blob"]
        query_router = deps["query_router"]
        detect_question_type = deps["detect_question_type"]
        reasoning_conclusion_text = deps["reasoning_conclusion_text"]
        response_cache = deps["response_cache"]
        sm = deps["sm"]

        # ── Deterministic route answers ──
        # The router may already hold the final answer: a computed value, or the
        # explicit statement that the requested capability does not exist.
        # Without this guard an ACTION/GENERATION request falls through to the
        # knowledge pipeline and is answered as if it were a question
        # ("Scrivi un prototipo Python" → "Conoscenza su Python").
        if route_carries_terminal_answer(route):
            return build_deterministic_result(
                route,
                q=q,
                embedding=embedding,
                fingerprint=fingerprint,
                deps=deps,
                composer=AnswerComposer(note_failure),
            )

        # ── Interaction Orchestrator: create ExperienceObject ──
        # Extracted to core.application.InteractionStage (migration table, block 4).
        _int_stage = InteractionStage(note_failure)
        exp, orchestrator_result, transparency_report = _int_stage.create_and_process(
            interaction_orchestrator,
            q=q,
            ctx_raw=ctx_raw,
            source_type=SourceType.USER_MESSAGE,
            process_deps={
                "engine": engine,
                "memory": memory,
                "ontology": ontology,
                "reasoning": reasoning,
                "simulation": simulation,
                "meta_cognition": meta_cognition,
                "curiosity_engine": curiosity_engine,
                "goal_manager": goal_manager,
                "motivation": motivation,
                "self_model": self_model,
                "world_model": world_model,
                "exploration": exploration,
                "autonomy": autonomy,
                "identity": identity,
                "progression": progression,
                "evaluator": evaluator,
                "budget": budget,
                "user_model": sm.user_model,
            },
        )

        # ── Retrieval + question analysis (migration table blocks 5, 6) ──
        _retrieval = RetrievalStage(note_failure)
        _ret = _retrieval.run(
            q=q,
            embedding=embedding,
            ctx_raw=ctx_raw,
            memory=memory,
            memory_retrieval=sm.memory_retrieval,
            engine=engine,
            request_ctx=current_request_context(),
            publish_event=publish_event,
            detect_question_type=detect_question_type,
            question_analysis_cls=QuestionAnalysis,
        )
        memory_items = _ret.memory_items
        augmented_memory_items = _ret.augmented_memory_items
        novelty = _ret.novelty
        analysis = _ret.analysis
        question_type = _ret.question_type
        ctx = _ret.ctx

        language_analysis = None
        # Extracted to InteractionStage (migration table, block 11).
        curiosity_questions = _int_stage.collect_curiosity(
            orchestrator_result=orchestrator_result,
            exp=exp,
            curiosity_engine=curiosity_engine,
            embedding=embedding,
            q=q,
        )

        # ── Cognitive Router: unified pipeline ──
        # Extracted to core.application.CognitiveCoreStage (blocks 20, 22).
        _core = CognitiveCoreStage(note_failure).run(
            cognitive_router=cognitive_router,
            q=q,
            embedding=embedding,
            question_type=question_type,
            memory_items=memory_items,
            ctx=ctx,
            engine=engine,
        )
        router_result = _core.router_result
        srv_rejected_all = _core.srv_rejected_all
        srv_gap_info = _core.srv_gap_info
        srv_report = router_result.get("semantic_relevance_validation")
        answer = _core.answer
        confidence = _core.confidence
        doubt = _core.doubt
        knowledge_status = _core.knowledge_status
        related_concepts = _core.related_concepts
        response_id = _core.response_id
        intent = _core.intent
        entities = _core.entities
        reasoning_status = _core.reasoning_status
        num_activated = _core.num_activated

        # ── Self-referential responses must surface memory-based curiosity only ──
        # Extracted to InteractionStage (migration table, block 13).
        curiosity_questions = _int_stage.apply_self_referential_curiosity(
            router_result, curiosity_questions
        )

        # ── SRV: all documents rejected → structured KnowledgeGap response ──
        if srv_rejected_all and srv_gap_info:
            expected_domain = srv_gap_info.get("expected_domain", "unknown")
            gap_reason = srv_gap_info.get("reason", "Documenti non pertinenti alla domanda.")
            from core.relevance.retrieval_validator import consolidation_hint

            answer = (
                f"{gap_reason}\n\n"
                f"Per non inventare, il ragionamento è stato interrotto.\n"
                f"{consolidation_hint(expected_domain)}"
            )
            confidence = 0.05
            doubt = 0.95
            knowledge_status = "knowledge_gap"

        # ── Knowledge Explanation: stato cognitivo esplicito ──
        # Rileva se la conoscenza su questa domanda è assente, preliminare,
        # consolidata o in conflitto (candidati, fatti KG, memoria) e sostituisce
        # i messaggi ambigui del tipo "Non possiedo ancora conoscenza consolidata"
        # con una spiegazione del perché AEON non risponde e di come consolidare.
        # Attivo SOLO per le Knowledge Query (conoscenza del mondo), come da
        # policy del Cognitive Query Router.
        if route.category == QueryCategory.KNOWLEDGE:
            try:
                from core.knowledge_explanation import (
                    build_refusal_answer,
                    detect_knowledge_state,
                )

                acquisition = getattr(sm, "acquisition", None)
                status_concepts = (
                    router_result.get("resolved_concepts") or router_result.get("related_concepts") or entities
                )
                knowledge_state = detect_knowledge_state(
                    router_result=router_result,
                    acquisition=acquisition,
                    kg=knowledge_graph,
                    memory_items=memory_items,
                    concepts=[str(c) for c in status_concepts] if status_concepts else None,
                    policy=getattr(sm, "mcrl", None).thresholds() if getattr(sm, "mcrl", None) else None,
                    document_provenance=getattr(sm, "document_provenance", None),
                )
                router_result["knowledge_status_info"] = knowledge_state.to_dict()
                if router_result.get("response_mode") == "no_knowledge":
                    from core.cognitive.abstention import _clean_topic_terms

                    topic = str((knowledge_state.concepts or entities or ["questo argomento"])[0])
                    # "l'ossigeno" -> "ossigeno": the topic as a noun, not as quoted.
                    topic = (_clean_topic_terms([topic], q) or [topic])[0]
                    answer = build_refusal_answer(knowledge_state, topic=topic)
                    router_result["answer"] = answer
            except Exception as e:
                note_failure("knowledge_explanation", e, phase="composizione", degraded=False)
                log.warning("Knowledge explanation build failed", exc_info=True)

        # ── Observability: SRV metrics + cognitive cycle ──
        # Extracted to core.application.ObservabilityStage (migration table
        # blocks 16, 17): fail-open, identical semantics.
        _obs_stage = ObservabilityStage(note_failure)
        _obs_stage.record_srv_metrics(observatory, srv_report, srv_gap_info)
        _obs_stage.step_cognitive_cycle(cognitive_cycle, q, confidence, ctx)

        # Neural engine activation ran once in RetrievalStage above; the second
        # identical ``process_question(embedding)`` call was duplicate work for an
        # unused return value (it doubled the connection-strength step).

        # Compute reasoning/simulation/output modules in parallel.
        # Extracted to core.application.ModuleOrchestrator (migration table,
        # block 19): the handler no longer owns the executor or the per-module
        # failure handling, but the semantics are identical.
        _module_outputs = ModuleOrchestrator(note_failure).run(
            q=q,
            embedding=embedding,
            answer=answer,
            confidence=confidence,
            question_type=question_type,
            router_result=router_result,
            augmented_memory_items=augmented_memory_items,
            reasoning=reasoning,
            simulation=simulation,
            evaluator=evaluator,
            language_cognition=language_cognition,
            request_ctx=current_request_context(),
            sm=sm,
        )
        reasoning_output = _module_outputs.reasoning_output
        simulation_result = _module_outputs.simulation_result
        evaluator_output = _module_outputs.evaluator_output
        if _module_outputs.lang_result is not None:
            language_analysis = _module_outputs.lang_result

        # Epistemic contract (F35): the top-level confidence is ALWAYS the router's
        # composed overall (confidence_breakdown.overall). A sub-module reasoning
        # inference must never override it: observed inflation on no-knowledge
        # answers (confidence=0.6 vs confidence_breakdown.overall=0.13) made the
        # user-facing number overstate certainty on unknown topics.
        # Reasoning status (F42): DEDUCTION_FOUND is claimed only when a substantive
        # inference exists AND the answer mode actually supports deduction —
        # never on no_knowledge / low_confidence / pipeline_error responses.
        best_deductive = None
        decisive_reasoning = False
        if reasoning_output is not None:
            is_valid_reasoning = False
            if hasattr(reasoning_output, "inferences") and reasoning_output.inferences:
                for inf in reasoning_output.inferences:
                    if inf.reasoning_type in ("deductive", "inductive", "abductive"):
                        is_valid_reasoning = True
                        if best_deductive is None or inf.confidence > best_deductive.confidence:
                            best_deductive = inf
            elif hasattr(reasoning_output, "reasoning_type"):
                is_valid_reasoning = reasoning_output.reasoning_type in (
                    "deduction",
                    "induction",
                    "abduction",
                    "memory_deduction",
                )
            if is_valid_reasoning and best_deductive is not None:
                if (
                    best_deductive.confidence > 0
                    and best_deductive.conclusion
                    and len(best_deductive.conclusion.strip()) > 0
                ):
                    decisive_reasoning = True
            elif is_valid_reasoning:
                rc = reasoning_conclusion_text(reasoning_output)
                rc_conf = getattr(reasoning_output, "overall_confidence", None)
                if rc_conf is None and hasattr(reasoning_output, "confidence"):
                    rc_conf = reasoning_output.confidence
                if rc and rc_conf is not None and float(rc_conf) > 0.0:
                    decisive_reasoning = True

        _resp_mode = router_result.get("response_mode") or ""
        if decisive_reasoning and _resp_mode not in (
            "no_knowledge",
            "low_confidence",
            "pipeline_error",
        ):
            reasoning_status = "DEDUCTION_FOUND"

        # ── Argumentation: organise existing cognitive data into a verifiable
        #    argumentation trace (no new reasoning — reuses ReasoningEngine /
        #    CognitiveRouter outputs).  Planned early so synthesis can render it
        #    and the validator can gate it before the response is composed. ──
        # Extracted to core.application.ResponsePipeline (migration table, block 21).
        _resp_stage = ResponsePipeline(note_failure)
        argumentation_plan, argumentation_validation = _resp_stage.plan_argumentation(
            q=q,
            router_result=router_result,
            reasoning_output=reasoning_output,
            lossless_blob_fn=lossless_blob,
            planner=argumentation_planner,
            validator=argumentation_validator,
        )

        error = 1.0 - evaluator_output.consistency
        doubt = evaluator_output.doubt

        verdict = evaluator.get_verdict(confidence, doubt)

        # The value outcome used change_decision and curiosity_score before they
        # were assigned, so it always raised and value_evaluation stayed None. The
        # eight dimensions known here are captured now (identity.stability changes
        # below); growth and curiosity are added once they exist. Behind
        # AEON_VALUE_EVALUATION, default OFF: off keeps the response unchanged.
        value_evaluation = None
        _value_outcome = None
        if value_system is not None and value_evaluation_enabled():
            try:
                _value_outcome = {
                    "truth": float(np.clip(confidence, 0.0, 1.0)),
                    "utility": float(np.clip(1.0 - error, 0.0, 1.0)),
                    "coherence": float(np.clip(evaluator_output.consistency if evaluator_output else 0.5, 0.0, 1.0)),
                    "novelty": float(np.clip(novelty, 0.0, 1.0)),
                    "simplicity": float(np.clip(1.0 - analysis.complexity, 0.0, 1.0)),
                    "complexity": float(np.clip(analysis.complexity, 0.0, 1.0)),
                    "fairness": 0.7,
                    "stability": float(np.clip(identity.stability, 0.0, 1.0)),
                }
            except Exception as e:
                note_failure("value_outcome", e, phase="composizione", degraded=False)
                log.warning("value outcome capture failed", exc_info=True)
                _value_outcome = None

        philosophical_analysis = None
        argumentative_text = None
        if (
            getattr(sm, "philosophical_reasoning", None) is not None
            or getattr(sm, "argumentative_generator", None) is not None
        ):
            try:
                q_emb = embedding
                if getattr(sm, "philosophical_reasoning", None) is not None:
                    philosophical_analysis = sm.philosophical_reasoning.analyze_question(q)
                if getattr(sm, "argumentative_generator", None) is not None and philosophical_analysis is not None:
                    if philosophical_analysis.get("reasonable_doubt") or philosophical_analysis.get("undecidable"):
                        argumentative_text = sm.argumentative_generator.generate(q, q_emb)
            except Exception as e:
                note_failure("philosophical_analysis", e, phase="composizione", degraded=False)
                philosophical_analysis = None
                argumentative_text = None

        # ── Separation of learning and response: the response path is strictly
        #    read-only for the knowledge memories. Conversation events go to
        #    EpisodicMemory and any learning candidates go to the
        #    CandidateKnowledgeStore through the Knowledge Acquisition Engine;
        #    the assistant answer never becomes knowledge directly (no
        #    self-reinforcement). ──
        acquisition = getattr(sm, "acquisition", None)
        if acquisition is not None:
            try:
                acquisition.record_episodic(
                    event_type="user_question",
                    content=q,
                    actor="user",
                    confidence=confidence,
                    context={
                        "question_type": question_type,
                        "knowledge_status": knowledge_status,
                        "intent": intent,
                    },
                )
                acquisition.record_episodic(
                    event_type="system_answer",
                    content=answer,
                    actor="system",
                    confidence=confidence,
                    context={
                        "response_id": response_id,
                        "knowledge_status": knowledge_status,
                    },
                )
            except Exception as e:
                note_failure("kae_episodic_recording", e, phase="composizione", degraded=False)
                log.warning("KAE episodic recording failed", exc_info=True)

        error_trend = evaluator.error_history
        stress = meta.compute_stress(error_trend, question_rate=0.1)
        performance = 1.0 - np.mean(error_trend[-5:]) if len(error_trend) >= 5 else 0.5

        change_decision = meta.decide_change(
            error=error,
            doubt=doubt,
            stress=stress,
            performance=performance,
            budget=budget.available,
        )

        publish_event(
            "memory.stored",
            {
                "confidence": confidence,
                "error": error,
                "memory_size": len(memory.consolidated.items),
            },
        )
        publish_event(
            "cognitive.learned",
            {
                "confidence": confidence,
                "error": error,
                "question_type": question_type,
                "stress": stress,
                "performance": performance,
                "change_rate": change_decision.get("magnitude", 0.0),
                "budget_allocated": change_decision.get("budget_allocation", 0.0),
            },
        )

        # ── Record interaction through orchestrator ──
        try:
            if interaction_orchestrator and exp is not None:
                interaction_orchestrator.record_interaction(
                    exp=exp,
                    answer=answer,
                    confidence=confidence,
                    user_model=sm.user_model,
                )
        except Exception as exc:
            note_failure("interaction_record", exc)

        if change_decision["should_change"]:
            budget.allocate(change_decision["budget_allocation"])
            expected_benefit = budget.estimate_benefit(error, doubt, performance)
            estimated_cost = budget.estimate_cost(change_decision["magnitude"], len(engine.neurons))
            if budget.benefit_cost_ratio(expected_benefit, estimated_cost):
                engine.learn_from_experience(embedding, error, doubt)
                state.last_evolution = time.time()
                state.change_rate = change_decision["magnitude"]
            engine.prune_weak_neurons(threshold=0.008)
            engine.adapt_connections(error)
        budget.recover()

        identity.update(embedding, error, change_decision["magnitude"])

        publish_event(
            "identity.updated",
            {
                "stability": identity.stability,
                "mutation_rate": identity.history[-1]["mutation_rate"] if identity.history else 0.01,
                "error": error,
                "change_rate": change_decision["magnitude"],
                "identity_delta": identity.history[-1]["identity_delta"] if identity.history else 0.0,
            },
        )

        identity_evolution.update_from_system_state(
            engine,
            memory,
            identity,
            self_model,
            state,
            progression,
            learning,
        )

        exploration_level = exploration.compute_exploration(
            novelty,
            error,
            doubt,
            state.average_confidence,
            autonomy.autonomy_level,
        )

        prog_vector = progression.compute_from_metrics(
            neuron_count=len(engine.neurons),
            connection_count=sum(len(n.connections) for n in engine.neurons.values()),
            avg_confidence=state.average_confidence,
            avg_doubt=state.average_doubt,
            total_questions=state.total_questions,
            vocab_size=len(engine.vocab),
            total_errors=state.total_errors,
        )

        autonomy.update(
            progression=prog_vector,
            avg_confidence=state.average_confidence,
            avg_doubt=state.average_doubt,
            total_questions=state.total_questions,
            avg_error=np.mean(error_trend[-10:]) if error_trend else 0.0,
        )

        self_model.update(
            engine_state={"connection_count": len(engine.neurons)},
            autonomy_phase=autonomy.phase,
            autonomy_level=autonomy.autonomy_level,
            progression_composite=prog_vector.composite(),
            neuron_count=len(engine.neurons),
            vocab_size=len(engine.vocab),
        )

        curiosity_score = curiosity_engine.compute_curiosity(
            novelty=novelty,
            knowledge_gaps=[g["gap"] for g in curiosity_engine.knowledge_gaps[-5:]],
            importance=1.0 - error,
            goal_priority=goal_manager.get_highest_priority_goal().priority
            if goal_manager.get_highest_priority_goal()
            else 0.3,
            error=error,
            doubt=doubt,
        )

        if _value_outcome is not None:
            try:
                _ordered = ("truth", "utility", "coherence", "novelty", "simplicity",
                            "complexity", "fairness", "growth", "stability", "curiosity")
                _value_outcome["growth"] = 1.0 if change_decision.get("should_change") else 0.3
                _value_outcome["curiosity"] = float(np.clip(curiosity_score, 0.0, 1.0))
                value_evaluation = value_system.evaluate({k: _value_outcome[k] for k in _ordered})
            except Exception as e:
                note_failure("value_evaluation", e, phase="composizione", degraded=False)
                log.warning("value evaluation failed", exc_info=True)
                value_evaluation = None

        # ── Interaction Controller: governa postura e follow-up ──
        interaction_decision = None
        try:
            interaction_decision = interaction_controller.decide(
                intent=intent,
                interaction_mode=getattr(exp, "mode", None).value if exp and getattr(exp, "mode", None) else None,
                knowledge_status=knowledge_status,
                confidence=confidence,
                doubt=doubt,
                curiosity_score=curiosity_score,
                gaps=[g["gap"] for g in curiosity_engine.knowledge_gaps[-3:]],
                candidate_questions=curiosity_questions,
            )
        except Exception as exc:
            note_failure("introspective_state", exc)

        goal_manager.derive_goals_from_experience(
            error=error,
            doubt=doubt,
            avg_confidence=state.average_confidence,
            progression_composite=prog_vector.composite(),
            vocab_size=len(engine.vocab),
        )
        publish_event(
            "goal.updated",
            {
                "active_goals": len(goal_manager.goals),
                "completed_goals": len(goal_manager.completed_goals),
            },
        )

        motivation.update_drives(
            error=error,
            doubt=doubt,
            avg_confidence=state.average_confidence,
            progression_composite=prog_vector.composite(),
            curiosity=curiosity_score,
            goal_priority=goal_manager.get_highest_priority_goal().priority
            if goal_manager.get_highest_priority_goal()
            else 0.3,
            autonomy_level=autonomy.autonomy_level,
        )

        world_model.incorporate(q, embedding, "question", confidence)

        # ── World-model feedback: query the entity just touched so its
        #    reliability/confirmation state becomes part of the decision output
        #    (real loop: incorporate → query → decision signal) ──
        wm_feedback = None
        try:
            if hasattr(world_model, "query"):
                wm_feedback = world_model.query(q[:40].strip())
        except Exception as e:
            note_failure("world_model_feedback", e, phase="composizione", degraded=False)
            wm_feedback = None

        state.self_state.capabilities = dict(self_model.capabilities)
        state.self_state.identity_coherence = identity.stability
        state.curiosity_state.curiosity_score = curiosity_score
        state.motivation_state.dominant_drive = motivation.get_dominant_drive()[0]
        state.motivation_state.drives = dict(motivation.drives)

        if exploration.should_explore(embedding):
            exploration_questions = exploration.get_exploration_questions(q, embedding, max_questions=2)
            for eq in exploration_questions:
                eq_emb = engine.embed_text(eq)
                exploration.discover_topic(eq, eq_emb)

        state.exploration_level = float(exploration_level)
        state.autonomy_level = autonomy.autonomy_level
        state.autonomy_phase = autonomy.phase
        state.total_reasoning_ops = reasoning.total_operations
        state.total_simulations = simulation.total_simulations

        engine._record_snapshot("after_ask")

        state.total_answers += 1
        state.total_errors += error
        state.average_confidence = (state.average_confidence * (state.total_answers - 1) + confidence) / state.total_answers
        state.average_doubt = (state.average_doubt * (state.total_answers - 1) + doubt) / state.total_answers
        state.neuron_count = len(engine.neurons)
        state.connection_count = sum(len(n.connections) for n in engine.neurons.values())
        state.identity_stability = identity.stability

        kg_provenance = router_result.get("provenance") or None
        structured = orchestrator.synthesize(
            analysis, answer, confidence, doubt,
            kg_provenance=kg_provenance,
            argumentation_plan=argumentation_plan,
            doubt_context={
                "response_mode": router_result.get("response_mode", ""),
                "knowledge_status": knowledge_status,
                "degraded_phases": router_result.get("degraded_phases") or [],
                "matched_pattern": getattr(route, "matched_pattern", ""),
                "route_reason": getattr(route, "reason", ""),
            },
        )
        if transparency_report is not None:
            transparency_report.processing_path = structured.processing_path
        response_time_ms = (time.time() - start_time) * 1000

        question_hash = hashlib.md5(q.encode()).hexdigest()[:12]
        num_sources = len(structured.evidence)
        metric = OutputQualityMetric(
            timestamp=time.time(),
            question_hash=question_hash,
            response_length=len(answer),
            confidence_score=confidence,
            doubt_score=doubt,
            num_neurons_activated=num_activated,
            num_sources_used=num_sources,
            response_time_ms=response_time_ms,
        )
        state.output_quality_history.append(metric)
        if len(state.output_quality_history) > 500:
            state.output_quality_history = state.output_quality_history[-300:]

        # ── Response assembly: CRE identity + knowledge reuse ──
        # Extracted to core.application.ResponseAssembly (migration table, block 30).
        _assembly = ResponseAssembly(note_failure)
        response_id = _assembly.build_response_id(
            cre,
            question=q,
            answer=structured.answer,
            confidence=confidence,
            doubt=doubt,
            structured=structured,
            evaluator_output=evaluator_output,
            engine=engine,
            memory=memory,
            ontology=ontology,
            identity=identity,
            progression=prog_vector,
            autonomy=autonomy,
            reasoning_output=reasoning_output,
            simulation_result=simulation_result,
            curiosity_questions=curiosity_questions or [],
            total_questions=state.total_questions,
        )

        # Real read-path instrumentation: every consolidated KG concept resolved
        # by the question produces a canonical knowledge.used event, and the
        # question outcome is recorded against that concept so before/after
        # effectiveness is measurable (EXPERIENCE → KNOWLEDGE → REUSE, observed).
        _assembly.emit_knowledge_reuse(
            cognitive_router,
            emit_knowledge_reuse,
            q=q,
            response_id=response_id,
            confidence=confidence,
            error=error,
            doubt=doubt,
            consistency=float(evaluator_output.consistency),
            router_result=router_result,
        )

        # ── Final assembly (migration table blocks 31, 32) ──
        _answer_composer = AnswerComposer(note_failure)
        confidence, doubt = _answer_composer.sanitize_confidence(confidence, doubt)

        # ── Question-driven reprocessing (spec: knowledge gap → source revisit) ──
        # When the answer is weak (low confidence / knowledge gap), scan the
        # Source Continuum for candidate sources, mark the relevant ones
        # REPROCESS_REQUIRED and run a small bounded pass over the best EIG
        # segments. This is what makes a failed question actually drive
        # re-elaboration of previously ingested sources.
        question_driven = maybe_reprocess(
            q=q,
            confidence=confidence,
            knowledge_status=knowledge_status,
        )

        result = _answer_composer.assemble(
            answer=answer,
            confidence=confidence,
            doubt=doubt,
            router_result=router_result,
            extras={
                "change_decision": change_decision,
                "verdict": verdict,
                "num_activated": num_activated,
                "structured": structured,
                "evaluator_output": evaluator_output,
                "autonomy": autonomy,
                "prog_vector": prog_vector,
                "exploration_level": exploration_level,
                "question_type": question_type,
                "reasoning_output": reasoning_output,
                "argumentation_plan": argumentation_plan,
                "argumentation_validation": argumentation_validation,
                "simulation_result": simulation_result,
                "curiosity_questions": curiosity_questions,
                "interaction_decision": interaction_decision,
                "language_analysis": language_analysis,
                "response_id": response_id,
                "intent": intent,
                "knowledge_status": knowledge_status,
                "question_driven": question_driven,
                "entities": entities,
                "related_concepts": related_concepts,
                "reasoning_status": reasoning_status,
                "value_evaluation": value_evaluation,
                "philosophical_analysis": philosophical_analysis,
                "argumentative_text": argumentative_text,
                "transparency_report": transparency_report,
                "wm_feedback": wm_feedback,
                "query_router": route.to_dict(),
                "query_router_diagnostic": query_router.diagnostic(route),
            },
        )

        # ── Cognitive Response Composer: structured, transparent response ──
        # Extracted to ResponsePipeline (migration table, block 32 composition).
        result["composition"] = _resp_stage.compose(
            compose_fn=compose,
            router_result=router_result,
            structured=structured,
            q=q,
            question_type=question_type,
            reasoning_output=reasoning_output,
            best_deductive=best_deductive,
            curiosity_questions=curiosity_questions or [],
            embed_fn=engine.embed_text,
            policy=getattr(sm, "mcrl", None).thresholds() if getattr(sm, "mcrl", None) else None,
        )

        # ── MCRL: osservazione dello stato reale vs rappresentazione ──
        # Extracted to ObservabilityStage (migration table, block 32 MCRL part).
        _obs_stage.observe_mcrl(sm, router_result, result, evaluator_output)

        # ── Finalize: flags, per-request metrics, optional R12, cache put ──
        # R12 gate ambientale AEON_ANSWER_INTELLIGENCE=1 (default OFF). Il blocco
        # e di OSSERVABILITA: per /ask la risposta certificata resta quella del
        # percorso canonico; l'allegato non puo alterarla o fallire il request.
        _r12_enabled = (os.environ.get("AEON_ANSWER_INTELLIGENCE") or "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        return _answer_composer.finalize(
            result,
            q=q,
            embedding=embedding,
            fingerprint=fingerprint,
            response_cache=response_cache,
            publish_metrics=publish_request_metrics,
            sm=sm,
            r12_enabled=_r12_enabled,
            cre=cre,
        )
