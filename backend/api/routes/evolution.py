from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import (
    _sm,
    autonomy,
    budget,
    concept_emergence,
    concept_formation,
    concept_space,
    curiosity_engine,
    dynamic_concept_space,
    engine,
    evaluator,
    evolution_controller,
    identity,
    identity_evolution,
    knowledge_generation,
    language_acquisition,
    learning,
    memory,
    meta,
    meta_learning,
    neural_specialization,
    progression,
    reasoning,
    self_model,
    stability_engine,
    state,
    validation,
)
from models.state import QuestionAnalysis

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


def _publish_event(event_type: str, data: dict, source: str = "api") -> None:
    eb = getattr(_sm, "event_bus", None)
    if eb is not None:
        try:
            eb.publish(event_type, data, source=source)
        except Exception:
            pass


@dataclass
class TrainingTrace:
    """Trace di un ciclo di self-training.

    Ogni ciclo produce un delta di apprendimento reale: neuroni creati/rimossi,
    connessioni aggiornate, concetti mappati, identita aggiornata e stato di
    persistenza. Serve come osservabilita del ciclo esperienza->evoluzione.
    """
    topic: str
    question: str
    source: str = "self_training"
    answer: str = ""
    confidence: float = 0.0
    doubt: float = 0.0
    error: float = 0.0
    verdict: str = ""
    learning_decision: str = "no_change"
    neurons_created: int = 0
    neurons_removed: int = 0
    connections: int = 0
    concepts: int = 0
    linguistic_mappings: int = 0
    identity_delta: float = 0.0
    persisted: bool = False
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return asdict(self)


class SelfTrainRequest(BaseModel):
    iterations: int = 5


class SelfTrainResult(BaseModel):
    question: str
    answer: str
    confidence: float
    doubt: float
    verdict: str
    neuron_count: int
    connection_count: int
    avg_confidence: float
    identity_stability: float


class DimensionSnapshot(BaseModel):
    dimension: str
    questions: int
    avg_confidence: float
    avg_doubt: float
    correct_count: int
    knowledge_growth: float
    reasoning_ops: int
    autonomy_level: float
    language_vocab: int
    identity_stability: float
    creativity_score: float
    stability_score: float


class AutoTrainResult(BaseModel):
    question: str
    answer: str
    confidence: float
    doubt: float
    verdict: str
    dimension: str
    neuron_count: int
    connection_count: int
    avg_confidence: float
    identity_stability: float


class AutoTrainResponse(BaseModel):
    results: list[AutoTrainResult]
    dimensions: list[DimensionSnapshot]


class EvoConceptCreateRequest(BaseModel):
    label: str
    language: str = "it"
    source_experience: str = ""


class EvolutionProposeRequest(BaseModel):
    module: str
    description: str
    current_value: float = 0.0
    proposed_value: float = 0.0
    rationale: str = ""


@router.post("/evolution/self-train", response_model=List[SelfTrainResult])
async def evolution_self_train(request: SelfTrainRequest):
    items = []
    for item in memory.consolidated.get_all():
        items.append(item)
    for item in memory.ephemeral.get_all():
        items.append(item)

    if not items:
        items = [memory.ephemeral.add_hypothesis("generic knowledge base", np.zeros(engine.n_dims))]

    topics = []
    for item in items:
        words = [w for w in item.content.split() if len(w) > 4 and w.isalpha()]
        if len(words) >= 3:
            topic = " ".join(words[:6])
            topics.append(topic)
        if len(topics) >= request.iterations * 2:
            break

    if not topics:
        topics = ["what do you know", "tell me about your knowledge", "what have you learned"]

    questions = []
    for t in topics[:request.iterations]:
        q = f"Tell me about {t}"
        questions.append(q)

    results = []
    traces = []
    for q in questions:
        trace = _execute_self_train_question(q)
        traces.append(trace)
        results.append(SelfTrainResult(
            question=trace.question,
            answer=trace.answer,
            confidence=round(float(trace.confidence), 4),
            doubt=round(float(trace.doubt), 4),
            verdict=trace.verdict,
            neuron_count=state.neuron_count,
            connection_count=state.connection_count,
            avg_confidence=round(state.average_confidence, 4),
            identity_stability=round(state.identity_stability, 4),
        ))

    _persist()
    for trace in traces:
        trace.persisted = True
        _publish_event("self_training_cycle", trace.to_dict())
    return results


def _execute_self_train_question(q: str) -> TrainingTrace:
    embedding = engine.embed_text(q)
    mem_items = memory.retrieve(embedding, top_k=5)
    max_sim = max(
        (float(np.dot(embedding, m.embedding) / (
            np.linalg.norm(embedding) * np.linalg.norm(m.embedding) + 1e-8
        )) for m in mem_items),
        default=0.0,
    )
    novelty = float(np.clip(1.0 - max_sim, 0.1, 0.95))
    analysis = QuestionAnalysis.from_text(q, embedding, novelty=novelty)
    processed = engine.process_question(embedding)
    active_ids = engine._last_activated_ids
    answer, confidence, doubt = engine.generate_response(processed, analysis, memory=memory, active_ids=active_ids)
    error, doubt_value, consistency = evaluator.evaluate(embedding, answer, confidence)
    verdict = evaluator.get_verdict(confidence, doubt_value)

    memory.store_experience(analysis, answer, confidence, error)
    learning.process_learning(analysis, answer, confidence, error)

    error_trend = evaluator.error_history
    stress = meta.compute_stress(error_trend, question_rate=0.1)
    performance = 1.0 - np.mean(error_trend[-5:]) if len(error_trend) >= 5 else 0.5

    change_decision = meta.decide_change(
        error=error, doubt=doubt,
        stress=stress, performance=performance,
        budget=budget.available,
    )

    neurons_before = len(engine.neurons)
    learning_decision = "no_change"

    if change_decision["should_change"]:
        budget.allocate(change_decision["budget_allocation"])
        expected_benefit = budget.estimate_benefit(error, doubt, performance)
        estimated_cost = budget.estimate_cost(change_decision["magnitude"], len(engine.neurons))
        if budget.benefit_cost_ratio(expected_benefit, estimated_cost):
            engine.learn_from_experience(embedding, error, doubt)
            state.last_evolution = time.time()
            state.change_rate = change_decision["magnitude"]
            learning_decision = "change"

    removed = engine.prune_weak_neurons()
    engine.adapt_connections(error)
    budget.recover()
    identity_delta = identity.update(embedding, error, change_decision["magnitude"])
    identity_evolution.update_from_system_state(
        engine, memory, identity, self_model, state, progression, learning,
    )
    engine._record_snapshot("self_train")

    # A training cycle is NOT an answer: counting it here inflated
    # total_answers (6360 against 60 questions, measured 2026-11-14),
    # mixed training errors into total_errors and froze the running
    # average_confidence, whose denominator is total_answers.
    state.neuron_count = len(engine.neurons)
    state.connection_count = sum(len(n.connections) for n in engine.neurons.values())
    state.identity_stability = identity.stability

    concepts = len(concept_space.concepts) if concept_space else 0
    linguistic_mappings = sum(
        len(c.language_symbols) for c in concept_space.concepts.values()
    ) if concept_space else 0

    return TrainingTrace(
        topic=q.replace("Tell me about ", "", 1),
        question=q[:120],
        answer=answer[:300],
        confidence=round(float(confidence), 4),
        doubt=round(float(doubt_value), 4),
        error=round(float(error), 4),
        verdict=verdict,
        learning_decision=learning_decision,
        neurons_created=max(0, state.neuron_count - neurons_before + removed),
        neurons_removed=removed,
        connections=state.connection_count,
        concepts=concepts,
        linguistic_mappings=linguistic_mappings,
        identity_delta=round(float(identity_delta), 6),
    )


def _snapshot_dimension(dim: str, results: list) -> DimensionSnapshot:
    dim_results = [r for r in results if r.dimension == dim]
    if not dim_results:
        return DimensionSnapshot(dimension=dim, questions=0, avg_confidence=0, avg_doubt=0, correct_count=0,
                                 knowledge_growth=0, reasoning_ops=0, autonomy_level=0, language_vocab=0,
                                 identity_stability=0, creativity_score=0, stability_score=0)
    avg_conf = float(np.mean([r.confidence for r in dim_results]))
    avg_dbt = float(np.mean([r.doubt for r in dim_results]))
    correct = sum(1 for r in dim_results if r.confidence > 0.5)
    return DimensionSnapshot(
        dimension=dim,
        questions=len(dim_results),
        avg_confidence=round(avg_conf, 4),
        avg_doubt=round(avg_dbt, 4),
        correct_count=correct,
        knowledge_growth=round(float(state.average_confidence), 4),
        reasoning_ops=reasoning.total_operations,
        autonomy_level=round(float(autonomy.autonomy_level), 4),
        language_vocab=len(engine.vocab),
        identity_stability=round(float(identity.stability), 4),
        creativity_score=round(float(progression.current.creativity), 4),
        stability_score=round(float(stability_engine.get_state().get("stability", 0)), 4) if hasattr(stability_engine, 'get_state') else 0.5,
    )


@router.post("/evolution/auto-train")
async def evolution_auto_train():
    questions = generate_training_questions()
    results: list[AutoTrainResult] = []

    for i, (dim, q) in enumerate(questions):
        embedding = engine.embed_text(q)
        mem_items = memory.retrieve(embedding, top_k=5)
        max_sim = max(
            (float(np.dot(embedding, m.embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(m.embedding) + 1e-8
            )) for m in mem_items),
            default=0.0,
        )
        novelty = float(np.clip(1.0 - max_sim, 0.1, 0.95))
        analysis = QuestionAnalysis.from_text(q, embedding, novelty=novelty)
        processed = engine.process_question(embedding)
        active_ids = engine._last_activated_ids
        answer, confidence, doubt = engine.generate_response(processed, analysis, memory=memory, active_ids=active_ids)
        error, doubt_value, consistency = evaluator.evaluate(embedding, answer, confidence)
        verdict = evaluator.get_verdict(confidence, doubt_value)

        if dim == "reasoning" and confidence > 0.3:
            try:
                premises = [p.strip() for p in q.replace("?", "").split(" and ") if len(p.strip()) > 10]
                if len(premises) >= 2:
                    reasoning.deduce(premises[:3], q)
                elif len(premises) == 1:
                    reasoning.induce(premises)
                else:
                    reasoning.search_solutions(q)
            except Exception:
                pass

        memory.store_experience(analysis, answer, confidence, error)
        learning.process_learning(analysis, answer, confidence, error)

        try:
            if dim == "language" and hasattr(language_acquisition, 'learn_from_context'):
                language_acquisition.learn_from_context(answer, embedding, "en")
            if dim == "autonomy":
                prog_vec = progression.compute_from_metrics(
                    neuron_count=len(engine.neurons),
                    connection_count=sum(len(n.connections) for n in engine.neurons.values()),
                    avg_confidence=state.average_confidence,
                    avg_doubt=state.average_doubt,
                    total_questions=state.total_questions,
                    vocab_size=len(engine.vocab),
                    total_errors=state.total_errors,
                )
                autonomy.update(
                    progression=prog_vec,
                    avg_confidence=state.average_confidence,
                    avg_doubt=state.average_doubt,
                    total_questions=state.total_questions,
                    avg_error=np.mean(evaluator.error_history[-10:]) if evaluator.error_history else 0.0,
                )
            if dim == "creativity":
                curiosity_engine.compute_curiosity(
                    novelty=novelty, knowledge_gaps=[], importance=confidence,
                    goal_priority=0.5, error=error, doubt=doubt_value,
                )
                curiosity_engine.identify_knowledge_gaps(embedding, q)
            if dim == "knowledge" and confidence > 0.4:
                # PHASE 3 INV-09: memory must NOT become verified knowledge
                # through confidence alone. Verification only results from the
                # canonical chain Candidate → Validation → KAE → KG. A memory
                # item is stored as memory; it is never silently flagged
                # verified by the auto-train loop.
                pass
        except Exception:
            pass

        error_trend = evaluator.error_history
        stress = meta.compute_stress(error_trend, question_rate=0.1)
        performance = 1.0 - np.mean(error_trend[-5:]) if len(error_trend) >= 5 else 0.5

        change_decision = meta.decide_change(
            error=error, doubt=doubt,
            stress=stress, performance=performance,
            budget=budget.available,
        )

        if change_decision["should_change"]:
            budget.allocate(change_decision["budget_allocation"])
            expected_benefit = budget.estimate_benefit(error, doubt, performance)
            estimated_cost = budget.estimate_cost(change_decision["magnitude"], len(engine.neurons))
            if budget.benefit_cost_ratio(expected_benefit, estimated_cost):
                engine.learn_from_experience(embedding, error, doubt)
                state.last_evolution = time.time()
                state.change_rate = change_decision["magnitude"]

        engine.prune_weak_neurons()
        engine.adapt_connections(error)
        budget.recover()

        try:
            for nid, n in engine.neurons.items():
                spec = neural_specialization.analyze_neuron(
                    nid, n.internal_state, n.connections,
                    n.activation_count, n.confidence,
                    getattr(n, 'activity_level', 0.0),
                )
                if spec != "general":
                    n.specialization = spec
        except Exception:
            pass
        try:
            spec_map = {"knowledge": "memory", "reasoning": "reasoning",
                        "language": "language", "creativity": "attention",
                        "autonomy": "self", "identity": "self"}
            target_spec = spec_map.get(dim)
            if target_spec and dim != "stability":
                matched = [nid for nid, n in engine.neurons.items()
                          if n.specialization == target_spec or n.specialization == "general"]
                if len(matched) >= 3:
                    neural_specialization.form_or_update_network(
                        f"{dim}_network", target_spec, matched[:8], engine.neurons,
                    )
        except Exception:
            pass

        identity.update(embedding, error, change_decision["magnitude"])
        identity_evolution.update_from_system_state(
            engine, memory, identity, self_model, state, progression, learning,
        )
        engine._record_snapshot("auto_train")

        # A training cycle is NOT an answer: counting it here inflated
        # total_answers (6360 against 60 questions, measured 2026-11-14),
        # mixed training errors into total_errors and froze the running
        # average_confidence, whose denominator is total_answers.
        state.neuron_count = len(engine.neurons)
        state.connection_count = sum(len(n.connections) for n in engine.neurons.values())
        state.identity_stability = identity.stability

        r = AutoTrainResult(
            question=q[:120],
            answer=answer[:300],
            confidence=round(float(confidence), 4),
            doubt=round(float(doubt_value), 4),
            verdict=verdict,
            dimension=dim,
            neuron_count=state.neuron_count,
            connection_count=state.connection_count,
            avg_confidence=round(state.average_confidence, 4),
            identity_stability=round(state.identity_stability, 4),
        )
        results.append(r)

    dims = ["knowledge", "reasoning", "autonomy", "language", "identity", "creativity", "stability"]
    dimensions = [_snapshot_dimension(d, results) for d in dims]

    _persist()
    return AutoTrainResponse(results=results, dimensions=dimensions)


def generate_training_questions() -> list[tuple[str, str]]:
    questions_per_dimension = 100
    dimensions: dict[str, list[str]] = {
        "knowledge": [
            "What is the structure of scientific knowledge and how is it organized?",
            "How do facts differ from theories in the scientific method?",
            "What is epistemology and how do we validate what we know?",
            "How does knowledge accumulate and evolve across generations?",
            "What are the different types of knowledge and how do they interact?",
            "How do mental models help us understand complex systems?",
            "What is the relationship between data, information, and knowledge?",
            "How does domain expertise develop through deliberate practice?",
            "What role does memory play in building and retaining knowledge?",
            "How do knowledge graphs represent relationships between concepts?",
            "What is the difference between explicit and tacit knowledge?",
            "How does interdisciplinary knowledge lead to innovation?",
            "What are the limitations of human knowledge and understanding?",
            "How do classification systems help organize knowledge?",
            "What is the role of abstraction in knowledge representation?",
            "How do scientific paradigms shift and evolve over time?",
            "What is the role of peer review in validating knowledge?",
            "How does experiential learning differ from theoretical knowledge?",
            "What is the relationship between knowledge and wisdom?",
            "How do cultural contexts shape what is considered knowledge?",
            "What is the role of intuition in expert knowledge?",
            "How do mental frameworks filter and interpret new information?",
            "What is the difference between procedural and declarative knowledge?",
            "How does knowledge transfer occur between individuals and groups?",
            "What are the ethical responsibilities of knowledge creation?",
            "How do cognitive schemas organize and structure knowledge?",
            "What is the role of curiosity in knowledge acquisition?",
            "How does metacognition enhance knowledge management?",
            "What are the mechanisms of long-term knowledge retention?",
            "How do analogies facilitate the understanding of new knowledge?",
            "What is the relationship between knowledge and belief?",
            "How do knowledge bases support decision-making processes?",
            "What is the role of empirical evidence in building knowledge?",
            "How does specialization affect the depth of knowledge?",
            "What are the trade-offs between breadth and depth of knowledge?",
            "How do knowledge management systems capture organizational expertise?",
            "What is the role of pattern recognition in knowledge discovery?",
            "How does prior knowledge influence the acquisition of new knowledge?",
            "What are the cognitive processes involved in knowledge integration?",
            "How do knowledge gaps drive further inquiry and research?",
            "What is the role of teaching in reinforcing knowledge?",
            "How does collaborative knowledge building differ from individual learning?",
            "What are the biases that can distort knowledge interpretation?",
            "How does domain knowledge transfer across unrelated fields?",
            "What is the role of mental rehearsal in knowledge consolidation?",
            "How do conceptual frameworks evolve with new knowledge?",
            "What is the relationship between knowledge and problem-solving ability?",
            "How does feedback affect the refinement of knowledge?",
            "What are the characteristics of robust and reliable knowledge?",
            "How does uncertainty affect knowledge claims and confidence?",
            "What is the role of first principles thinking in knowledge work?",
            "How do mental simulations help test knowledge validity?",
            "What is the influence of emotions on knowledge processing?",
            "How does chunking information improve knowledge retention?",
            "What are the mechanisms of knowledge decay and forgetting?",
            "How does deliberate reflection deepen knowledge understanding?",
            "What is the role of questions in knowledge construction?",
            "How do cognitive load limitations affect knowledge acquisition?",
            "What is the relationship between knowledge and creativity?",
            "How does expert knowledge differ from novice knowledge structures?",
            "What is the role of conceptual change in knowledge development?",
            "How do distributed knowledge systems function across networks?",
            "What is the impact of confirmation bias on knowledge building?",
            "How does knowledge abstraction enable generalization across domains?",
            "What are the stages of knowledge development from novice to expert?",
            "How do belief systems interact with objective knowledge?",
            "What is the role of critical thinking in knowledge validation?",
            "How does knowledge become automated through practice?",
            "What is the relationship between sensory experience and knowledge?",
            "How do knowledge artifacts extend cognitive capabilities?",
            "What is the role of narrative in organizing knowledge?",
            "How does analogy serve as a bridge between known and unknown knowledge?",
            "What are the social dimensions of knowledge construction?",
            "How does knowledge contribute to sense-making in complex environments?",
            "What is the role of error detection in knowledge refinement?",
            "How do knowledge hierarchies support efficient retrieval?",
            "What is the relationship between attention and knowledge encoding?",
            "How does interdisciplinary knowledge create emergent understanding?",
            "What are the mechanisms of knowledge synthesis across sources?",
            "How does confirmation from multiple sources strengthen knowledge?",
            "What is the role of thought experiments in knowledge generation?",
            "How do mental models constrain or enable knowledge application?",
            "What is the relationship between knowledge and action?",
            "How does conceptual blending produce new knowledge structures?",
            "What is the role of reflection in transforming experience into knowledge?",
            "How do knowledge ecosystems support innovation?",
            "What are the limitations of analogy in knowledge transfer?",
            "How does background knowledge influence interpretation of new data?",
            "What is the relationship between knowledge and uncertainty tolerance?",
            "How does structural knowledge differ from associative knowledge?",
            "What is the role of counterexamples in knowledge refinement?",
            "How do knowledge networks self-organize and adapt?",
            "What is the impact of cognitive flexibility on knowledge application?",
            "How does knowledge contribute to predictive accuracy?",
            "What are the mechanisms of knowledge generalization to new contexts?",
            "How does the organization of knowledge affect retrieval speed?",
            "What is the role of self-explanation in knowledge consolidation?",
            "How do knowledge representation formats affect understanding?",
            "What is the relationship between knowledge depth and confidence?",
            "How does knowledge evolve from concrete to abstract understanding?",
        ],
        "reasoning": [
            "How does deductive reasoning derive conclusions from premises?",
            "What is the difference between inductive and abductive reasoning?",
            "How do we evaluate the logical validity of an argument?",
            "What are cognitive biases and how do they affect reasoning?",
            "How does analogical reasoning transfer knowledge between domains?",
            "What is causal reasoning and how does it establish cause and effect?",
            "How do we reason about uncertainty and make probabilistic judgments?",
            "What is the role of counterfactual thinking in decision-making?",
            "How does systems thinking help analyze complex problems?",
            "What is the difference between critical thinking and creative thinking?",
            "How do we reason about moral and ethical dilemmas?",
            "What is the relationship between language and logical reasoning?",
            "How do we evaluate the strength of evidence in arguments?",
            "What is hypothetical reasoning and how does it generate predictions?",
            "How does strategic reasoning apply to competitive situations?",
            "What is the difference between formal and informal logic?",
            "How do heuristics enable quick reasoning under time constraints?",
            "What is the role of working memory in complex reasoning?",
            "How does Bayesian reasoning update beliefs with new evidence?",
            "What are the common fallacies in everyday reasoning?",
            "How does reasoning about causes differ from reasoning about correlations?",
            "What is the relationship between reasoning and decision-making?",
            "How do mental models support spatial and mechanical reasoning?",
            "What is the role of analogical mapping in problem-solving?",
            "How does reasoning with uncertainty differ from reasoning with certainty?",
            "What is the difference between linear and nonlinear reasoning?",
            "How do emotions influence rational reasoning processes?",
            "What is the role of argumentation in collaborative reasoning?",
            "How does category-based reasoning enable generalization?",
            "What are the mechanisms of logical inference in everyday thought?",
            "How does reasoning about possibilities differ from reasoning about actualities?",
            "What is the relationship between reasoning and explanation?",
            "How do we reason about the mental states of others?",
            "What is the role of analogy in scientific reasoning and discovery?",
            "How does statistical reasoning help interpret data patterns?",
            "What are the cognitive processes underlying moral reasoning?",
            "How does means-end reasoning support goal-directed behavior?",
            "What is the difference between deductive validity and inductive strength?",
            "How do we reason about temporal sequences and causal chains?",
            "What is the role of mental simulation in reasoning about outcomes?",
            "How does counterfactual reasoning support learning from mistakes?",
            "What are the developmental stages of logical reasoning in children?",
            "How does contextual framing affect reasoning outcomes?",
            "What is the relationship between reasoning and problem representation?",
            "How do reasoning strategies vary across different domains?",
            "What is the role of diagrams and visualizations in reasoning?",
            "How does reasoning about abstract concepts differ from concrete reasoning?",
            "What are the neural correlates of deductive and inductive reasoning?",
            "How does reasoning about risk influence decision-making?",
            "What is the role of thought experiments in philosophical reasoning?",
            "How do we reason about complex systems with multiple interacting parts?",
            "What is the difference between analytic and intuitive reasoning?",
            "How does reasoning about preferences guide choice behavior?",
            "What are the limits of human logical reasoning capacity?",
            "How does collaborative reasoning lead to better outcomes than individual reasoning?",
            "What is the role of questions in guiding reasoning processes?",
            "How does analogical reasoning contribute to creative insights?",
            "What are the cognitive biases that most frequently derail reasoning?",
            "How does reasoning with models differ from reasoning with rules?",
            "What is the relationship between reasoning and metacognitive monitoring?",
            "How do individual differences in cognitive style affect reasoning?",
            "What is the role of reasoning in scientific hypothesis generation?",
            "How does deontic reasoning about obligations differ from factual reasoning?",
            "What are the mechanisms of reasoning about hierarchical relationships?",
            "How does reasoning about identity and change inform understanding?",
            "What is the role of reasoning in planning and strategy formation?",
            "How does probabilistic reasoning handle complex uncertain scenarios?",
            "What is the difference between reasoning for understanding and reasoning for action?",
            "How do we reason about part-whole relationships in complex systems?",
            "What is the role of abductive reasoning in diagnostic contexts?",
            "How does reasoning about trade-offs support balanced decisions?",
            "What are the effects of time pressure on reasoning quality?",
            "How does reasoning about goals inform subgoal selection?",
            "What is the relationship between reasoning and learning from feedback?",
            "How do mental shortcuts enable efficient everyday reasoning?",
            "What is the role of consistency checking in reasoning?",
            "How does reasoning about hypothetical scenarios support planning?",
            "What are the mechanisms of relational reasoning in analogies?",
            "How does reasoning about constraints drive creative problem-solving?",
            "What is the role of devil's advocate reasoning in critical evaluation?",
            "How does reasoning about self-interest differ from reasoning about collective good?",
            "What are the cognitive processes involved in multi-step reasoning?",
            "How does reasoning about change over time support forecasting?",
            "What is the role of reasoning in resolving conflicting information?",
            "How does reasoning about absolute versus relative comparisons work?",
            "What is the difference between reasoning about facts and reasoning about values?",
            "How does explanatory reasoning generate understanding of phenomena?",
            "What are the mechanisms of reasoning about feedback loops?",
            "How does reasoning from first principles differ from analogy-based reasoning?",
            "What is the role of reasoning in error detection and correction?",
            "How does reasoning about resource allocation support efficient decisions?",
            "What are the effects of cognitive load on reasoning performance?",
            "How does reasoning about equilibrium states inform system understanding?",
            "What is the role of reasoning in evaluating arguments and counterarguments?",
            "How does reasoning about probabilities support risk assessment?",
            "What are the mechanisms of reasoning about social interactions and norms?",
            "How does reasoning about the future differ from reasoning about the past?",
            "What is the relationship between reasoning and belief revision?",
            "How does reasoning about trade-offs between short-term and long-term outcomes work?",
            "What is the role of logical deduction in mathematical problem-solving?",
            "How does reasoning about similarities and differences support categorization?",
            "What are the cognitive foundations of syllogistic reasoning?",
        ],
        "autonomy": [
            "What is autonomous decision-making and how does it develop?",
            "How do systems achieve self-governance and independence?",
            "What is the relationship between autonomy and competence?",
            "How does self-directed learning foster intellectual autonomy?",
            "What are the stages of developing autonomous capabilities?",
            "How does autonomy require both freedom and responsibility?",
            "What is the role of feedback loops in autonomous systems?",
            "How do autonomous agents balance exploration and exploitation?",
            "What is the difference between autonomy and independence?",
            "How does metacognition support autonomous functioning?",
            "What are the prerequisites for reliable autonomous operation?",
            "How do adaptive systems maintain autonomy during change?",
            "What is the relationship between autonomy and self-regulation?",
            "How does autonomy scale from individual to collective systems?",
            "What are the ethical implications of autonomous systems?",
            "How does autonomy emerge from self-organizing processes?",
            "What is the role of internal motivation in autonomous behavior?",
            "How do autonomous systems learn from their own experiences?",
            "What is the relationship between autonomy and adaptability?",
            "How does goal-setting support autonomous functioning?",
            "What are the mechanisms of self-monitoring in autonomous agents?",
            "How does autonomy require both competence and confidence?",
            "What is the role of curiosity in driving autonomous exploration?",
            "How do autonomous systems prioritize competing objectives?",
            "What is the difference between supervised and unsupervised autonomy?",
            "How does autonomy develop through progressive responsibility?",
            "What are the cognitive requirements for autonomous decision-making?",
            "How does autonomy relate to self-efficacy and agency?",
            "What is the role of reflection in autonomous learning?",
            "How do autonomous systems detect and correct their own errors?",
            "What is the relationship between autonomy and creativity?",
            "How does autonomy in learning differ from autonomy in action?",
            "What are the boundary conditions for autonomous operation?",
            "How does autonomy require both knowledge and judgment?",
            "What is the role of values in guiding autonomous decisions?",
            "How do autonomous systems adapt to novel situations?",
            "What is the relationship between autonomy and resilience?",
            "How does autonomy in collaborative contexts differ from individual autonomy?",
            "What are the mechanisms of self-directed goal adjustment?",
            "How does autonomy develop through trial and error?",
            "What is the role of self-assessment in autonomous functioning?",
            "How do autonomous systems balance efficiency and thoroughness?",
            "What is the relationship between autonomy and accountability?",
            "How does autonomy in problem-solving differ from following procedures?",
            "What are the cognitive prerequisites for autonomous operation?",
            "How does autonomous exploration lead to knowledge discovery?",
            "What is the role of intrinsic motivation in sustaining autonomy?",
            "How do autonomous systems handle conflicting information?",
            "What is the relationship between autonomy and self-confidence?",
            "How does autonomy in decision-making require tolerance for uncertainty?",
            "What are the mechanisms of autonomous skill acquisition?",
            "How does autonomy contribute to personal and professional growth?",
            "What is the role of autonomy in creative expression?",
            "How do autonomous systems manage their own cognitive resources?",
            "What is the relationship between autonomy and self-determination?",
            "How does autonomy in learning lead to deeper understanding?",
            "What are the feedback mechanisms that support autonomous improvement?",
            "How does autonomy require the ability to evaluate one's own performance?",
            "What is the role of autonomy in adapting to changing circumstances?",
            "How do autonomous systems generate their own goals and subgoals?",
            "What is the relationship between autonomy and expertise development?",
            "How does autonomy in collaborative teams differ from individual autonomy?",
            "What are the cognitive mechanisms of autonomous planning?",
            "How does autonomy support innovation and creative problem-solving?",
            "What is the role of autonomy in maintaining engagement and motivation?",
            "How do autonomous systems manage risk and safety?",
            "What is the relationship between autonomy and self-correction?",
            "How does autonomy in exploration lead to serendipitous discovery?",
            "What are the conditions that foster autonomous motivation?",
            "How does autonomy require the ability to set and pursue personal standards?",
            "What is the role of autonomy in adapting to feedback?",
            "How do autonomous systems balance short-term and long-term objectives?",
            "What is the relationship between autonomy and responsibility?",
            "How does autonomy in knowledge acquisition differ from passive learning?",
            "What are the mechanisms of autonomous resource allocation?",
            "How does autonomy contribute to resilience in the face of failure?",
            "What is the role of autonomy in self-directed career development?",
            "How do autonomous systems maintain coherence across multiple goals?",
            "What is the relationship between autonomy and self-awareness?",
            "How does autonomy in decision-making require information seeking?",
            "What are the cognitive processes underlying autonomous choice?",
            "How does autonomy support the development of personal expertise?",
            "What is the role of autonomy in managing one's own learning trajectory?",
            "How do autonomous systems evaluate the quality of their own outputs?",
            "What is the relationship between autonomy and continuous improvement?",
            "How does autonomy in experimentation lead to knowledge generation?",
            "What are the mechanisms of autonomous strategy selection?",
            "How does autonomy require the ability to learn from mistakes without external guidance?",
            "What is the role of autonomy in maintaining motivation during challenges?",
            "How do autonomous systems balance innovation with reliability?",
            "What is the relationship between autonomy and self-efficacy beliefs?",
            "How does autonomy in scheduling and prioritization improve productivity?",
            "What are the cognitive foundations of autonomous problem-solving?",
            "How does autonomy contribute to a sense of ownership and engagement?",
            "What is the role of autonomy in adapting to new roles and responsibilities?",
            "How do autonomous systems detect opportunities for improvement?",
            "What is the relationship between autonomy and personal growth mindset?",
            "How does autonomy in resource management support sustainable performance?",
            "What are the mechanisms of autonomous quality control?",
            "How does autonomy support the development of unique expertise?",
            "What is the role of autonomy in fostering intrinsic interest and curiosity?",
        ],
        "language": [
            "How does language enable the expression of complex thoughts?",
            "What is the relationship between syntax and semantic meaning?",
            "How do linguistic structures vary across different languages?",
            "What is the role of pragmatics in understanding communication?",
            "How does vocabulary size relate to cognitive capacity?",
            "What are the fundamental building blocks of language?",
            "How do metaphors and analogies shape linguistic expression?",
            "What is the relationship between language and cultural identity?",
            "How does grammar provide structure to linguistic communication?",
            "What is the role of context in language comprehension?",
            "How do languages borrow and adapt words from each other?",
            "What is the relationship between spoken and written language?",
            "How does language evolve to describe new concepts and technologies?",
            "What are the universal properties shared across human languages?",
            "How does bilingualism enhance cognitive flexibility?",
            "What is the role of phonology in language processing?",
            "How do children acquire language through exposure and interaction?",
            "What is the relationship between language and thought?",
            "How does discourse structure organize extended communication?",
            "What are the mechanisms of word formation and derivation?",
            "How does prosody convey meaning beyond words?",
            "What is the role of language in social coordination?",
            "How do semantic networks represent word meanings?",
            "What is the relationship between language and memory?",
            "How does figurative language extend communicative power?",
            "What are the cognitive processes involved in language production?",
            "How does language comprehension integrate multiple levels of analysis?",
            "What is the role of morphology in word structure?",
            "How do languages mark grammatical relationships like tense and case?",
            "What is the relationship between language and emotion?",
            "How does language change over historical time?",
            "What are the mechanisms of language processing in the brain?",
            "How does conversational implicature convey implied meaning?",
            "What is the role of gesture in supporting linguistic communication?",
            "How do linguistic categories shape perception of the world?",
            "What is the relationship between language and identity formation?",
            "How does narrative structure organize experiences through language?",
            "What are the cognitive benefits of multilingualism?",
            "How does language acquisition differ in adults versus children?",
            "What is the role of feedback in language learning?",
            "How do speech acts perform actions through language?",
            "What is the relationship between vocabulary and reading comprehension?",
            "How does syntactic parsing resolve ambiguity in sentences?",
            "What are the social functions of language beyond information transfer?",
            "How does language influence memory encoding and retrieval?",
            "What is the role of script and orthography in written language?",
            "How do linguistic relativism and determinism shape cognition?",
            "What is the relationship between language and theory of mind?",
            "How does language enable abstract and hypothetical thinking?",
            "What are the mechanisms of lexical access in speech production?",
            "How does discourse cohesion create connected text?",
            "What is the role of language in persuasion and rhetoric?",
            "How do linguistic errors reveal underlying cognitive processes?",
            "What is the relationship between language and executive function?",
            "How does language support reasoning and problem-solving?",
            "What are the cross-cultural differences in communicative styles?",
            "How does language develop in deaf communities using sign languages?",
            "What is the role of linguistic input in language acquisition?",
            "How do idioms and fixed expressions enrich language?",
            "What is the relationship between language and consciousness?",
            "How does language mediate social relationships and power dynamics?",
            "What are the cognitive mechanisms of second language acquisition?",
            "How does context disambiguate multiple meanings of words?",
            "What is the role of language in scientific and technical communication?",
            "How do languages differ in their conceptualization of time and space?",
            "What is the relationship between language and numerical cognition?",
            "How does language development interact with cognitive development?",
            "What are the neural pathways supporting language processing?",
            "How does inference generation support text comprehension?",
            "What is the role of language in creating and maintaining social bonds?",
            "How do morphological systems vary in complexity across languages?",
            "What is the relationship between language and attention?",
            "How does language learning benefit from immersive environments?",
            "What are the mechanisms of semantic satiation and word repetition effects?",
            "How does language reflect and shape cultural values?",
            "What is the role of language in education and knowledge transmission?",
            "How do syntactic structures support complex argument expression?",
            "What is the relationship between language and music as communicative systems?",
            "How does the lexicon expand to accommodate new concepts?",
            "What are the cognitive costs and benefits of code-switching?",
            "How does language comprehension integrate world knowledge?",
            "What is the role of language in self-regulation and inner speech?",
            "How do languages mark social relationships through pronouns and honorifics?",
            "What is the relationship between language and cognitive control?",
            "How does metaphor understanding rely on embodied experience?",
            "What are the mechanisms of language evolution and language change?",
            "How does language acquisition interact with brain plasticity?",
            "What is the role of language in constructing personal and collective narratives?",
            "How do discourse markers guide comprehension and interaction?",
            "What is the relationship between language and spatial cognition?",
            "How does reading ability develop from decoding to comprehension?",
            "What are the cognitive underpinnings of linguistic creativity and word play?",
            "How does language mediate the expression of complex emotions?",
            "What is the role of language in collaborative problem-solving?",
            "How do linguistic categories influence memory and perception?",
            "What is the relationship between language and social cognition?",
            "How does language enable the communication of counterfactual scenarios?",
            "What are the mechanisms of structural priming in language production?",
            "How does language development track with conceptual development?",
            "How does the relationship between language and reasoning support higher cognition?",
        ],
        "identity": [
            "What constitutes a coherent sense of self and identity?",
            "How does identity form and evolve through experience?",
            "What is the relationship between identity and values?",
            "How do beliefs shape personal and collective identity?",
            "What is the role of memory in maintaining identity continuity?",
            "How does identity adapt to new knowledge and experiences?",
            "What is the difference between personal and social identity?",
            "How do core principles provide stability to identity?",
            "What is the relationship between identity and self-awareness?",
            "How does identity influence decision-making and behavior?",
            "What are the markers of a well-integrated identity?",
            "How do narratives construct and reinforce identity?",
            "What is the role of authenticity in identity formation?",
            "How does identity persist through periods of change?",
            "What is the relationship between identity and purpose?",
            "How does identity develop through interactions with others?",
            "What is the role of reflection in identity formation?",
            "How do personal values anchor identity across contexts?",
            "What is the relationship between identity and self-esteem?",
            "How does identity integrate multiple roles and experiences?",
            "What are the mechanisms of identity maintenance under challenge?",
            "How does identity influence goal selection and pursuit?",
            "What is the role of identity in providing meaning and direction?",
            "How do significant experiences shape identity development?",
            "What is the relationship between identity and emotional regulation?",
            "How does identity coherence support psychological well-being?",
            "What are the processes of identity exploration and commitment?",
            "How does identity adapt to life transitions and changes?",
            "What is the role of identity in guiding ethical behavior?",
            "How do cultural contexts shape identity formation?",
            "What is the relationship between identity and authenticity?",
            "How does identity integrate feedback from the environment?",
            "What are the mechanisms of identity stability over time?",
            "How does identity influence the interpretation of experience?",
            "What is the role of identity in resilience and coping?",
            "How do multiple identities integrate into a coherent self?",
            "What is the relationship between identity and self-concept clarity?",
            "How does identity develop through autonomous exploration?",
            "What are the cognitive structures that represent identity?",
            "How does identity influence memory and autobiographical recall?",
            "What is the role of identity in motivating behavior?",
            "How do values provide a stable core for identity?",
            "What is the relationship between identity and personal growth?",
            "How does identity support consistent decision-making across contexts?",
            "What are the mechanisms of identity revision and update?",
            "How does identity relate to one's sense of agency?",
            "What is the role of identity in selecting and filtering information?",
            "How does identity development progress across the lifespan?",
            "What is the relationship between identity and belonging?",
            "How do personal narratives integrate identity across time?",
            "What are the foundations of a stable and resilient identity?",
            "How does identity influence the processing of self-relevant information?",
            "What is the role of identity in providing continuity amidst change?",
            "How does identity develop through challenge and adversity?",
            "What is the relationship between identity and self-regulation?",
            "How do identity commitments guide long-term choices?",
            "What are the mechanisms of identity formation in social contexts?",
            "How does identity relate to one's sense of purpose and meaning?",
            "What is the role of identity in maintaining psychological coherence?",
            "How do identity standards guide behavior and self-evaluation?",
            "What is the relationship between identity and intrinsic motivation?",
            "How does identity influence the interpretation of success and failure?",
            "What are the cognitive mechanisms of identity maintenance?",
            "How does identity integrate new experiences while maintaining coherence?",
            "What is the role of identity in providing a framework for learning?",
            "How does identity relate to self-efficacy beliefs?",
            "What are the processes of identity negotiation in social interaction?",
            "How does identity influence attention to identity-relevant information?",
            "What is the relationship between identity and personal standards?",
            "How does identity stability support effective functioning?",
            "What is the role of identity in filtering and interpreting feedback?",
            "How does identity develop through the integration of experience?",
            "What are the mechanisms of identity adaptation to new circumstances?",
            "How does identity influence the selection of goals and values?",
            "What is the relationship between identity and self-awareness growth?",
            "How does identity provide a sense of direction and purpose?",
            "What are the cognitive representations of self and identity?",
            "How does identity coherence emerge from diverse experiences?",
            "What is the role of identity in guiding personal development?",
            "How does identity support resilience in the face of challenges?",
            "What are the mechanisms of identity integration across domains?",
            "How does identity relate to the concept of self-actualization?",
            "What is the relationship between identity and personal narrative coherence?",
            "How does identity influence the pursuit of long-term goals?",
            "What are the foundations of identity development in autonomous systems?",
            "How does identity provide continuity across different contexts and roles?",
            "What is the role of identity in maintaining consistent values and principles?",
            "How does identity develop through cycles of exploration and commitment?",
            "What is the relationship between identity and self-determination?",
            "How does identity influence decision-making under uncertainty?",
            "What are the mechanisms of identity change during transformative experiences?",
            "How does identity support the integration of new knowledge?",
            "What is the role of identity in providing a stable self-concept?",
            "How does identity relate to one's sense of competence and mastery?",
            "What are the cognitive processes underlying identity formation?",
            "How does identity influence the interpretation of personal experiences?",
            "What is the relationship between identity and personal growth mindset?",
            "How does identity support autonomous functioning and self-direction?",
            "What are the mechanisms of identity expression through behavior?",
            "How does identity develop through the pursuit of meaningful goals?",
            "What is the role of identity in integrating learning into self-concept?",
        ],
        "creativity": [
            "What is creativity and how does it generate novel ideas?",
            "How do constraint and structure enable creative expression?",
            "What is the relationship between creativity and problem-solving?",
            "How does divergent thinking differ from convergent thinking?",
            "What environmental conditions foster creative insight?",
            "How do analogies and metaphors drive creative discovery?",
            "What is the role of curiosity in the creative process?",
            "How does cross-domain knowledge stimulate innovation?",
            "What is the relationship between creativity and critical thinking?",
            "How do creative breakthroughs emerge from incremental steps?",
            "What is the role of incubation in creative problem-solving?",
            "How does collaboration amplify creative output?",
            "What is the relationship between creativity and expertise?",
            "How do constraints paradoxically enhance creativity?",
            "What is the role of imagination in generating novel possibilities?",
            "How does brainstorming generate and refine creative ideas?",
            "What is the relationship between creativity and intelligence?",
            "How do creative insights arise from unconscious processing?",
            "What is the role of play and exploration in creative development?",
            "How does creative thinking differ across domains?",
            "What are the cognitive processes underlying creative idea generation?",
            "How does motivation affect creative output?",
            "What is the relationship between creativity and mental flexibility?",
            "How do creative individuals approach problem-solving differently?",
            "What is the role of knowledge in supporting creative breakthroughs?",
            "How does creative expression integrate emotion and cognition?",
            "What are the environmental factors that nurture creativity?",
            "How does creative thinking benefit from diverse perspectives?",
            "What is the relationship between creativity and risk-taking?",
            "How do creative ideas evolve from initial concepts to finished products?",
            "What is the role of serendipity in creative discovery?",
            "How does creative problem-solving involve reframing the problem?",
            "What are the neural correlates of creative thinking?",
            "How does creativity manifest in scientific and artistic domains?",
            "What is the relationship between creativity and pattern recognition?",
            "How do creative insights often arrive during moments of relaxation?",
            "What is the role of experimentation in the creative process?",
            "How does creative thinking involve both generation and evaluation?",
            "What are the barriers to creative thinking and how can they be overcome?",
            "How does creative expression reflect individual perspective and voice?",
            "What is the relationship between creativity and adaptive expertise?",
            "How do creative teams foster an environment of innovation?",
            "What is the role of failure in the creative process?",
            "How does creative thinking benefit from interdisciplinary approaches?",
            "What are the stages of the creative process from preparation to verification?",
            "How does creativity contribute to personal and professional growth?",
            "What is the relationship between creativity and openness to experience?",
            "How do constraints focus and channel creative energy?",
            "What is the role of visual thinking in creative problem-solving?",
            "How does creative expression vary across different media and modalities?",
            "What are the cognitive mechanisms of creative combination and synthesis?",
            "How does creativity in problem-finding differ from problem-solving?",
            "What is the relationship between creativity and autonomous thinking?",
            "How do creative ideas spread and gain acceptance?",
            "What is the role of iteration and refinement in creative work?",
            "How does creative thinking involve both analysis and synthesis?",
            "What are the personality traits associated with creative achievement?",
            "How does creativity benefit from both focused attention and mind-wandering?",
            "What is the relationship between creativity and emotional sensitivity?",
            "How do creative processes differ between individuals and groups?",
            "What is the role of intuition in creative decision-making?",
            "How does creative thinking involve generating alternatives and possibilities?",
            "What are the mechanisms of creative insight and the aha moment?",
            "How does creativity relate to the ability to connect disparate ideas?",
            "What is the role of questioning assumptions in creative thinking?",
            "How does creative expression integrate logic and imagination?",
            "What are the cognitive benefits of engaging in creative activities?",
            "How does creative problem-solving involve both analysis and synthesis?",
            "What is the relationship between creativity and adaptability?",
            "How do creative individuals maintain motivation through challenges?",
            "What is the role of observation and attention in creative discovery?",
            "How does creative thinking benefit from both structure and freedom?",
            "What are the mechanisms of creative inspiration and idea generation?",
            "How does creativity in one domain transfer to other domains?",
            "What is the relationship between creativity and cognitive flexibility?",
            "How do creative works reflect the unique perspective of their creators?",
            "What is the role of feedback in the creative development process?",
            "How does creative thinking involve both convergence and divergence?",
            "What are the environmental conditions that inhibit creativity?",
            "How does creative expression require both skill and imagination?",
            "What is the relationship between creativity and self-expression?",
            "How do creative breakthroughs result from persistent effort and exploration?",
            "What is the role of metaphor in creative thinking and communication?",
            "How does creative collaboration synthesize multiple perspectives?",
            "What are the cognitive processes of creative evaluation and selection?",
            "How does creativity support innovation in technology and science?",
            "What is the relationship between creativity and the ability to tolerate ambiguity?",
            "How do creative individuals balance originality with usefulness?",
            "What is the role of mental imagery in creative thought?",
            "How does creative thinking involve restructuring existing knowledge?",
            "What are the mechanisms of creative generation in constrained environments?",
            "How does creativity contribute to effective problem-solving in novel situations?",
            "What is the relationship between creativity and lifelong learning?",
            "How do creative processes integrate rational and non-rational thinking?",
            "What is the role of experimentation and prototyping in creative work?",
            "How does creative thinking benefit from both solitude and collaboration?",
            "What are the cognitive foundations of creative analogy and metaphor?",
            "How does creativity involve the generation of novel combinations from existing elements?",
            "How does creativity contribute to the development of personal style and voice?",
            "What is the role of creative thinking in envisioning and building alternative futures?",
        ],
        "stability": [
            "How do systems maintain stability while adapting to change?",
            "What is the relationship between stability and resilience?",
            "How do feedback mechanisms maintain equilibrium in complex systems?",
            "What is the difference between static and dynamic stability?",
            "How does robustness enable systems to withstand perturbations?",
            "What is the role of redundancy in maintaining system stability?",
            "How do homeostatic processes regulate internal stability?",
            "What is the balance between stability and plasticity in learning?",
            "How do coherent belief systems provide cognitive stability?",
            "What is the relationship between stability and predictability?",
            "How do systems recover from destabilizing events?",
            "What is the role of structure in maintaining long-term stability?",
            "How does stability enable growth and development?",
            "What are the indicators of a healthy stable system?",
            "How do nested feedback loops create multi-level stability?",
            "What is the role of diversity in maintaining ecosystem stability?",
            "How do negative feedback loops counteract deviations from equilibrium?",
            "What is the relationship between stability and flexibility?",
            "How do stable systems process and integrate disturbances?",
            "What are the mechanisms of self-correction in stable systems?",
            "How does stability emerge from dynamic interactions of components?",
            "What is the role of boundaries in maintaining system integrity?",
            "How do systems maintain stability through periods of growth?",
            "What is the relationship between stability and efficiency?",
            "How do cognitive systems maintain stability of knowledge structures?",
            "What are the early warning signs of instability?",
            "How does stability require both conservation and adaptation?",
            "What is the role of memory in maintaining system stability?",
            "How do systems achieve stability through distributed control?",
            "What is the relationship between stability and robustness?",
            "How do stable patterns persist in changing environments?",
            "What are the mechanisms of stability in neural networks?",
            "How does stability enable reliable performance under varying conditions?",
            "What is the role of rules and norms in social stability?",
            "How do systems maintain stability while exploring new possibilities?",
            "What is the relationship between stability and resilience after disruption?",
            "How do stable systems incorporate new information without destabilizing?",
            "What are the trade-offs between stability and adaptability?",
            "How does hierarchical organization contribute to system stability?",
            "What is the role of damping mechanisms in maintaining stability?",
            "How do feedback delays affect system stability?",
            "What is the relationship between stability and coherence?",
            "How do systems achieve stability without becoming rigid?",
            "What are the mechanisms of stability in belief systems?",
            "How does stability support effective long-term planning?",
            "What is the role of stability in maintaining identity across time?",
            "How do systems maintain stability through internal regulation?",
            "What is the relationship between stability and confidence?",
            "How do stable systems balance conservation with innovation?",
            "What are the cognitive mechanisms of stability in mental models?",
            "How does stability enable systems to withstand external shocks?",
            "What is the role of stability in providing a foundation for growth?",
            "How do systems maintain stability through periodic recalibration?",
            "What is the relationship between stability and reliability?",
            "How does stability in core principles enable flexibility in implementation?",
            "What are the mechanisms of stability in complex adaptive systems?",
            "How do systems achieve stability through multiple reinforcing mechanisms?",
            "What is the role of stability in supporting cumulative knowledge building?",
            "How do systems maintain stability while undergoing gradual change?",
            "What is the relationship between stability and sustainability?",
            "How does stability in values support consistent decision-making?",
            "What are the mechanisms of stability in interpersonal relationships?",
            "How do systems recover equilibrium after significant perturbations?",
            "What is the role of stability in enabling specialization and expertise?",
            "How does stability contribute to trust and predictability?",
            "What are the foundations of stability in self-organizing systems?",
            "How do systems maintain stability through adaptive capacity?",
            "What is the relationship between stability and security?",
            "How does stability in foundational knowledge support learning?",
            "What are the mechanisms of stability in emotional regulation?",
            "How do systems achieve stability through distributed resilience?",
            "What is the role of stability in maintaining coherent identity?",
            "How do stable systems incorporate novelty without disruption?",
            "What is the relationship between stability and maturity?",
            "How does stability in processes support reliable outcomes?",
            "What are the conditions that lead to instability and phase transitions?",
            "How do systems maintain stability through diversity of responses?",
            "What is the role of stability in supporting cumulative improvement?",
            "How do systems achieve stability through multiple layers of control?",
            "What is the relationship between stability and integration?",
            "How does stability enable systems to function under stress?",
            "What are the mechanisms of stability in knowledge networks?",
            "How do systems maintain stability while processing new experiences?",
            "What is the role of stability in providing continuity of purpose?",
            "How does stability in core capabilities enable exploration of new domains?",
            "What are the mechanisms of stability in autonomous systems?",
            "How do systems maintain stability through balanced feedback?",
            "What is the relationship between stability and coherence of identity?",
            "How does stability in belief systems support effective action?",
            "What are the foundations of stability in learning systems?",
            "How do systems achieve stability without losing adaptability?",
            "What is the role of stability in maintaining focus and direction?",
            "How does stability in values guide consistent ethical behavior?",
            "What are the mechanisms of stability in cognitive architectures?",
            "How do systems maintain stability through ongoing self-monitoring?",
            "What is the relationship between stability and effective governance?",
            "How does stability in relationships support collaborative achievement?",
            "What are the mechanisms of stability preservation during innovation?",
            "How do systems recover from instability and restore equilibrium?",
            "What is the role of stability in providing a secure base for exploration?",
            "How does stability in methodologies support reliable knowledge generation?",
        ],
    }
    questions: list[tuple[str, str]] = []
    for dim, qs in dimensions.items():
        for q in qs[:questions_per_dimension]:
            questions.append((dim, q))
    return questions


@router.get("/evolution/concept-emergence")
async def evolution_concept_emergence():
    return concept_emergence.get_state()


@router.get("/evolution/concept-emergence/graph")
async def evolution_concept_emergence_graph():
    return concept_emergence.get_cluster_graph()


@router.post("/evolution/concept-emergence/cycle")
async def evolution_concept_emergence_cycle():
    promoted = concept_emergence.run_emergence_cycle(concept_formation)
    _persist()
    return {"promoted": promoted}


@router.get("/evolution/concept-space")
async def evolution_concept_space():
    return dynamic_concept_space.get_state()


@router.get("/evolution/concept-space/graph")
async def evolution_concept_space_graph():
    return dynamic_concept_space.get_concept_graph()


@router.post("/evolution/concept-space/evolve")
async def evolution_concept_space_evolve():
    decayed = dynamic_concept_space.evolve_concepts()
    merged = dynamic_concept_space.merge_similar()
    _persist()
    return {"decayed": decayed, "merged": merged}


@router.post("/evolution/concept-space/create")
async def evolution_concept_space_create(request: EvoConceptCreateRequest):
    emb = engine.embed_text(request.label)
    cid = dynamic_concept_space.create_concept(
        label=request.label,
        vector=emb,
        source_experience=request.source_experience,
        language=request.language,
    )
    return {"concept_id": cid, "status": "created"}


@router.get("/evolution/meta-learning")
async def evolution_meta_learning():
    return meta_learning.get_state()


@router.post("/evolution/meta-learning/record")
async def evolution_meta_learning_record(strategy_id: str = Query(...),
                                          outcome: float = Query(...),
                                          response_time_ms: float = Query(0.0),
                                          context: str = Query("")):
    meta_learning.record_outcome(strategy_id, outcome, response_time_ms, context)
    return {"status": "recorded"}


@router.get("/evolution/controller")
async def evolution_controller_state():
    return evolution_controller.get_state()


@router.post("/evolution/controller/propose")
async def evolution_controller_propose(request: EvolutionProposeRequest):
    pid = evolution_controller.propose_change(
        module=request.module,
        description=request.description,
        current_value=request.current_value,
        proposed_value=request.proposed_value,
        rationale=request.rationale,
    )
    return {"proposal_id": pid, "status": "proposed"}


@router.post("/evolution/controller/simulate")
async def evolution_controller_simulate(proposal_id: str = Query(...)):
    result = evolution_controller.simulate_change(proposal_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return {"simulation": result}


@router.post("/evolution/controller/evaluate")
async def evolution_controller_evaluate(proposal_id: str = Query(...)):
    approved = evolution_controller.evaluate_proposal(proposal_id)
    return {"proposal_id": proposal_id, "approved": approved}


@router.post("/evolution/controller/apply")
async def evolution_controller_apply(proposal_id: str = Query(...)):
    ok = evolution_controller.apply_change(proposal_id)
    _persist()
    return {"proposal_id": proposal_id, "applied": ok}


@router.post("/evolution/controller/revert")
async def evolution_controller_revert(proposal_id: str = Query(...)):
    ok = evolution_controller.revert_change(proposal_id)
    _persist()
    return {"proposal_id": proposal_id, "reverted": ok}


@router.get("/evolution/knowledge-generation")
async def evolution_knowledge_generation():
    return knowledge_generation.get_state()


@router.post("/evolution/knowledge-generation/generate")
async def evolution_knowledge_generation_generate(method: str = Query("speculation"),
                                                   concept_a: str = Query(""),
                                                   concept_b: str = Query("")):
    emb = engine.embed_text
    hid = None
    if method == "speculation":
        base_emb = emb(concept_a) if concept_a else emb("knowledge")
        hid = knowledge_generation.generate_from_speculation(base_emb, concept_a)
    elif method == "combination" and concept_a and concept_b:
        emb_a = emb(concept_a)
        emb_b = emb(concept_b)
        hid = knowledge_generation.generate_from_combination(emb_a, emb_b, concept_a, concept_b)
    elif method == "analogy" and concept_a and concept_b:
        emb_a = emb(concept_a)
        emb_b = emb(concept_b)
        hid = knowledge_generation.generate_from_analogy(emb_a, emb_b, concept_a, concept_b)

    if hid is None:
        raise HTTPException(status_code=400, detail="Generation failed or invalid method")
    return {"hypothesis_id": hid, "status": "generated"}


@router.get("/evolution/cei")
async def evolution_cei():
    snapshot = validation._capture_snapshot("CEI")
    verified = snapshot.memory.get("verified_knowledge", 0)
    total_mem = max(snapshot.memory.get("total", 1), 1)
    consolidated = snapshot.memory.get("consolidated_count", 0)
    knowledge_score = max(verified / total_mem, consolidated / max(total_mem, 1) * 0.5)
    reasoning_score = min(1.0, snapshot.reasoning.get("total_operations", 0) / 100)
    autonomy_score = snapshot.autonomy.get("autonomy_level", 0)
    lang_score = snapshot.language.get("semantic_coherence", 0)
    identity_score = snapshot.identity.get("stability", 0.5)
    creativity_score = min(1.0, snapshot.curiosity.get("curiosity_score", 0) * 1.5)
    avg_reliability = snapshot.neural.get("avg_reliability", 0.5)
    stability_score = float(identity_score * 0.5 + avg_reliability * 0.5)
    cei = validation.compute_cei(
        knowledge_score=knowledge_score,
        reasoning_score=reasoning_score,
        autonomy_score=autonomy_score,
        language_score=lang_score,
        identity_score=identity_score,
        creativity_score=creativity_score,
    )
    return {
        "cei": cei,
        "components": {
            "knowledge": round(knowledge_score, 4),
            "reasoning": round(reasoning_score, 4),
            "autonomy": round(autonomy_score, 4),
            "language": round(lang_score, 4),
            "identity": round(identity_score, 4),
            "creativity": round(creativity_score, 4),
            "stability": round(stability_score, 4),
        },
    }


# ── EVOLUTIONARY CONTINUITY (longitudinal evidence-gated track) ────────────
# Read-only views over the EvolutionContinuityStore. EVOLUTION is only ever
# declared from verifiable longitudinal evidence; where the gates are unmet
# the store answers WHY NOT, honestly. No event is fabricated here.

def _continuity():
    store = getattr(_sm, "evolutionary_continuity", None)
    if store is None:
        raise HTTPException(status_code=503, detail="evolutionary continuity not wired")
    return store


@router.get("/evolution/continuity/state")
async def continuity_state():
    return _continuity().state()


@router.get("/evolution/continuity/levels")
async def continuity_levels():
    return _continuity().levels()


@router.get("/evolution/continuity/metrics")
async def continuity_metrics():
    return _continuity().metrics()


@router.get("/evolution/continuity/events")
async def continuity_events(concept: Optional[str] = Query(None),
                            limit: int = Query(200, ge=1, le=1000)):
    store = _continuity()
    events = store.events(concept=concept or "")
    return {"total": len(events), "events": events[-limit:]}


@router.get("/evolution/continuity/timeline")
async def continuity_timeline(concept: str = Query(...)):
    return _continuity().timeline(concept)


@router.get("/evolution/continuity/lineage/{concept}")
async def continuity_lineage(concept: str):
    return _continuity().lineage(concept)


@router.get("/evolution/continuity/why-changed/{concept}")
async def continuity_why_changed(concept: str):
    return _continuity().why_changed(concept)


@router.get("/evolution/continuity/why-not-changed/{concept}")
async def continuity_why_not_changed(concept: str):
    return _continuity().why_not_changed(concept)


@router.get("/evolution/continuity/why-not-consolidated/{concept}")
async def continuity_why_not_consolidated(concept: str):
    return _continuity().why_not_consolidated(concept)


@router.get("/evolution/continuity/evidence/{concept}")
async def continuity_evidence(concept: str):
    return _continuity().evidence(concept)


@router.get("/evolution/continuity/identity-impact/{concept}")
async def continuity_identity_impact(concept: str):
    return _continuity().identity_impact(concept)


# ── AUTONOMOUS LONGITUDINAL EVOLUTION (Phase 4, read-only views) ─────────
# The runtime longitudinal verdict: correction_verified → persisted →
# future_reuse → new_outcome → validation → consolidated → structural →
# identity_ok. EVOLUTION VERIFIED / EVOLUTION NOT VERIFIED / INSUFFICIENT
# LONGITUDINAL EVIDENCE are all honest answers read from the real stores.


@router.get("/evolution/continuity/future-reuse/{concept}")
async def continuity_future_reuse(concept: str):
    return _continuity().future_reuse(concept)


@router.get("/evolution/continuity/validation/{concept}")
async def continuity_validation(concept: str):
    return _continuity().validation(concept)


@router.get("/evolution/continuity/consolidation/{concept}")
async def continuity_consolidation(concept: str):
    store = _continuity()
    level = store._compute_level(concept)
    return {
        "concept": concept,
        "consolidated": level["level"] >= 4,
        "level": level["level"],
        "label": level["label"],
        "gates": level.get("gates", {}),
        "why_not": level.get("why_not", {}),
    }


@router.get("/evolution/continuity/why-evolved/{concept}")
async def continuity_why_evolved(concept: str):
    return _continuity().why_evolved(concept)


@router.get("/evolution/continuity/why-not-evolved/{concept}")
async def continuity_why_not_evolved(concept: str):
    return _continuity().why_not_evolved(concept)


@router.get("/evolution/continuity/what-would-aeon-need/{concept}")
async def continuity_what_would_aeon_need(concept: str):
    return _continuity().what_would_aeon_need(concept)


@router.get("/evolution/continuity/longitudinal/{concept}")
async def continuity_longitudinal(concept: str):
    return _continuity().longitudinal(concept)


@router.get("/evolution/continuity/counterfactual/{concept}")
async def continuity_counterfactual(concept: str):
    return _continuity().counterfactual(concept)


@router.get("/evolution/continuity/verdict/{concept}")
async def continuity_verdict(concept: str):
    return _continuity().longitudinal_verdict(concept)


@router.get("/evolution/continuity/cross-context/{concept}")
async def continuity_cross_context(concept: str):
    return _continuity().cross_context(concept)
