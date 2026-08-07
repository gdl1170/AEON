from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from core.evolutionary_memory import KnowledgeItem
from core.security import validate_file_upload
from core.user_model import InteractionRecord
from core.state_manager import get_state
from core.web_scanner import COUNTRIES, SCAN_INTERVALS
from models.state import (
    OutputQualityMetric,
    QuestionAnalysis,
    ReflectionOutput,
    SleepMode,
)

log = logging.getLogger("aeon")

router = APIRouter()

_sm = get_state()
engine = _sm.engine
memory = _sm.memory
learning = _sm.learning
ontology = _sm.ontology
knowledge_graph = _sm.knowledge_graph
procedural_memory = _sm.procedural_memory
adaptation_tracker = _sm.adaptation_tracker
reasoning_engine = _sm.reasoning_engine
attention = _sm.attention
simulation_engine = _sm.simulation_engine
meta_cognition = _sm.meta_cognition
value_system = _sm.value_system
goal_generator = _sm.goal_generator
decision_engine = _sm.decision_engine
creative_synthesis = _sm.creative_synthesis
social_cognition = _sm.social_cognition
narrative_identity = _sm.narrative_identity
cognitive_economy = _sm.cognitive_economy
global_workspace = _sm.global_workspace
observatory = _sm.observatory


def bg_persist():
    _sm.persist()


# Semantic response cache
class ResponseCache:
    def __init__(self, max_size: int = 50, sim_threshold: float = 0.92):
        self.max_size = max_size
        self.sim_threshold = sim_threshold
        self._entries: List[Dict] = []

    def get(self, embedding: np.ndarray) -> Optional[Dict]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return None
        for entry in self._entries:
            sim = float(np.dot(embedding, entry["embedding"]) / (
                emb_norm * np.linalg.norm(entry["embedding"]) + 1e-8
            ))
            if sim > self.sim_threshold:
                return entry["result"]
        return None

    def put(self, embedding: np.ndarray, result: dict) -> None:
        self._entries.append({"embedding": embedding.copy(), "result": result})
        if len(self._entries) > self.max_size:
            self._entries.pop(0)


_response_cache = ResponseCache()
meta = _sm.meta
evaluator = _sm.evaluator
budget = _sm.budget
identity = _sm.identity
state = _sm.state
scanner = _sm.scanner
file_parser = _sm.file_parser
orchestrator = _sm.orchestrator
reasoning = _sm.reasoning
simulation = _sm.simulation
autonomy = _sm.autonomy
exploration = _sm.exploration
progression = _sm.progression
communication = _sm.communication
plugins = _sm.plugins
self_model = _sm.self_model
goal_manager = _sm.goal_manager
world_model = _sm.world_model
curiosity_engine = _sm.curiosity_engine
motivation = _sm.motivation
reflection = _sm.reflection
knowledge_validation = _sm.knowledge_validation
time_engine = _sm.time_engine
experience_engine = _sm.experience_engine
stability_engine = _sm.stability_engine
maturity_engine = _sm.maturity_engine
truth_engine = _sm.truth_engine
coherence_engine = _sm.coherence_engine
runtime = _sm.runtime
scheduler = _sm.scheduler
message_bus = _sm.message_bus
thought_engine = _sm.thought_engine
semantic_graph = _sm.semantic_graph
language_cognition = _sm.language_cognition
language_generator = _sm.language_generator
language_learning = _sm.language_learning
internal_language = _sm.internal_language
concept_formation = _sm.concept_formation
concept_space = _sm.concept_space
internal_representation = _sm.internal_representation
multilingual_mapper = _sm.multilingual_mapper
semantic_language_engine = _sm.semantic_language_engine
language_acquisition = _sm.language_acquisition
language_state = _sm.language_state
language_evolution_state = _sm.language_evolution_state
reality_alignment = _sm.reality_alignment
concept_emergence = _sm.concept_emergence
dynamic_concept_space = _sm.dynamic_concept_space
meta_learning = _sm.meta_learning
evolution_controller = _sm.evolution_controller
knowledge_generation = _sm.knowledge_generation
user_model = _sm.user_model
user_interface = _sm.user_interface
explanation_engine = _sm.explanation_engine
neural_specialization = _sm.neural_specialization
neural_plasticity = _sm.neural_plasticity
neural_population = _sm.neural_population
concept_space_engine = _sm.concept_space_engine
language_evolution = _sm.language_evolution
self_organization = _sm.self_organization
collective_intelligence = _sm.collective_intelligence
cognitive_state = _sm.cognitive_state
validation = _sm.validation

restored = _sm.restore()
if restored:
    print("[AEON] Stato ripristinato da state.json")
else:
    print("[AEON] Avvio fresco — nessuno stato precedente trovato")
_sm.persist()


_QUESTION_TYPES = {
    "knowledge": ["what is", "what are", "who is", "where is", "when did", "explain",
                   "define", "describe", "tell me about", "what does", "meaning of",
                   "definition", "capitale", "significa", "cos'è", "che cos'è"],
    "reasoning": ["why", "how does", "how can", "if", "then", "therefore",
                  "explain why", "what if", "logical", "reason", "prove",
                  "perché", "quindi", "se", "allora", "dimostra"],
    "language": ["translate", "meaning", "word", "language", "say in", "grammar",
                 "sentence", "traduci", "lingua", "parola", "francese", "italiano",
                 "inglese", "haiku", "poem", "poesia", "etimologia"],
    "creativity": ["create", "imagine", "invent", "write a story", "design",
                   "what if", "futuristic", "dream", "inventa", "immagina",
                   "racconto", "crea", "colore", "futuristica"],
    "identity": ["who are you", "your name", "describe yourself", "your purpose",
                 "what are you", "your identity", "chi sei", "esistenza",
                 "valori", "ti definisci", "yourself", "your values"],
    "autonomy": ["what should i", "plan", "goal", "next step", "improve",
                 "what to do", "suggerisci", "piano", "obiettivo", "migliorare"],
    "stability": ["consistent", "change your mind", "same as before", "yesterday",
                  "coerente", "cambiare idea", "cambiato", "stesso"],
}


def _detect_question_type(question: str) -> str:
    q = question.lower().strip()
    scores: Dict[str, float] = {}
    for qtype, patterns in _QUESTION_TYPES.items():
        score = sum(2.0 if p in q else 0.0 for p in patterns)
        if score > 0:
            scores[qtype] = score
    if not scores:
        return "knowledge"
    return max(scores, key=scores.get)


def _store_web_knowledge(content: str, embedding: np.ndarray, confidence: float, source: str):
    if _is_binary(content):
        return
    from core.web_ingestion import store_web_knowledge
    store_web_knowledge(content, embedding, confidence, source)


scanner.set_store_callback(_store_web_knowledge)


def _persist():
    _sm.persist()


class ConversationTurn(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str
    neural_lm: bool = True
    conversation_context: Optional[List[ConversationTurn]] = None


class EvidenceItemOut(BaseModel):
    source_type: str
    content: str
    confidence: float
    reason: str
    source_name: str


class StructuredAnswerOut(BaseModel):
    answer: str
    evidence: List[EvidenceItemOut]
    confidence_score: float
    doubt_reasons: List[str]
    knowledge_gaps: List[str]
    processing_path: str


class EvaluatorOut(BaseModel):
    confidence: float
    doubt: float
    consistency: float
    verdict: str
    confidence_label: str
    doubt_explanation: str
    improvement_suggestion: str


class AutonomyOut(BaseModel):
    phase: str
    autonomy_level: float
    maturity: float
    reliability: float
    allowed_modules: List[str]


class ProgressionOut(BaseModel):
    knowledge_growth: float
    problem_solving: float
    adaptation_rate: float
    efficiency: float
    strategy_creation: float
    identity_development: float = 0.0
    creativity: float = 0.0
    composite: float


class AskResponse(BaseModel):
    answer: str
    question: str = ""
    confidence: float
    doubt: float
    learning_event: bool
    verdict: str
    neural_lm: bool = True
    num_neurons_activated: int = 0
    timestamp: float = 0.0
    structured_answer: Optional[StructuredAnswerOut] = None
    evaluator_output: Optional[EvaluatorOut] = None
    autonomy: Optional[AutonomyOut] = None
    progression: Optional[ProgressionOut] = None
    exploration_level: float = 0.0
    question_type: str = "knowledge"
    reasoning_conclusion: Optional[str] = None
    simulation_outcome: Optional[str] = None
    curiosity_questions: List[str] = []
    language_analysis: Optional[Dict] = None


import concurrent.futures
_ask_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)

@router.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest, background_tasks: BackgroundTasks):
    q = request.question
    ctx_raw = request.conversation_context
    use_neural_lm = request.neural_lm
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(_ask_executor, _ask_sync, q, ctx_raw, use_neural_lm)

    background_tasks.add_task(bg_persist)
    struct = result["structured"]
    evaluator_output = result["evaluator"]
    autonomy = result["autonomy"]
    prog = result["progression"]
    return AskResponse(
        answer=result["answer"],
        question=q,
        confidence=round(float(result["confidence"]), 4),
        doubt=round(float(result["doubt"]), 4),
        learning_event=bool(result["learning_event"]),
        verdict=result["verdict"],
        neural_lm=use_neural_lm,
        num_neurons_activated=result["num_activated"],
        structured_answer=StructuredAnswerOut(
            answer=struct.answer,
            evidence=[
                EvidenceItemOut(
                    source_type=e.source_type,
                    content=e.content,
                    confidence=round(float(e.confidence), 3),
                    reason=e.reason,
                    source_name=e.source_name,
                )
                for e in struct.evidence
            ],
            confidence_score=round(float(struct.confidence_score), 4),
            doubt_reasons=struct.doubt_reasons,
            knowledge_gaps=struct.knowledge_gaps,
            processing_path=struct.processing_path,
        ),
        evaluator_output=EvaluatorOut(
            confidence=round(float(evaluator_output.confidence), 4),
            doubt=round(float(evaluator_output.doubt), 4),
            consistency=round(float(evaluator_output.consistency), 4),
            verdict=evaluator_output.verdict,
            confidence_label=evaluator_output.confidence_label,
            doubt_explanation=evaluator_output.doubt_explanation,
            improvement_suggestion=evaluator_output.improvement_suggestion,
        ),
        autonomy=AutonomyOut(
            phase=autonomy.phase.value,
            autonomy_level=round(float(autonomy.autonomy_level), 4),
            maturity=round(float(autonomy.maturity), 4),
            reliability=round(float(autonomy.reliability), 4),
            allowed_modules=autonomy.allowed_modules,
        ),
        progression=ProgressionOut(
            knowledge_growth=round(float(prog.knowledge_growth), 4),
            problem_solving=round(float(prog.problem_solving), 4),
            adaptation_rate=round(float(prog.adaptation_rate), 4),
            efficiency=round(float(prog.efficiency), 4),
            strategy_creation=round(float(prog.strategy_creation), 4),
            identity_development=round(float(prog.identity_development), 4),
            creativity=round(float(prog.creativity), 4),
            composite=round(float(prog.composite()), 4),
        ),
        exploration_level=round(float(result["exploration_level"]), 4),
        question_type=result["question_type"],
        reasoning_conclusion=result.get("reasoning_conclusion"),
        simulation_outcome=result.get("simulation_outcome"),
        curiosity_questions=result.get("curiosity_questions", []),
        language_analysis=result.get("language_analysis"),
        timestamp=time.time(),
    )


def _ask_sync(q: str, ctx_raw, use_neural_lm: bool) -> dict:
    start_time = time.time()
    state.total_questions += 1

    embedding = engine.embed_text(q)

    cached = _response_cache.get(embedding)
    if cached is not None:
        return cached

    memory_items = memory.retrieve(embedding, top_k=5)
    max_sim = max(
        (float(np.dot(embedding, m.embedding) / (
            np.linalg.norm(embedding) * np.linalg.norm(m.embedding) + 1e-8
        )) for m in memory_items),
        default=0.0,
    )
    novelty = float(np.clip(1.0 - max_sim, 0.1, 0.95))
    analysis = QuestionAnalysis.from_text(q, embedding, novelty=novelty)

    ctx: Optional[List[Dict[str, Any]]] = None
    if ctx_raw:
        ctx = [{'role': t.role, 'content': t.content} for t in ctx_raw[-6:]]

    processed = engine.process_question(embedding)
    question_type = _detect_question_type(q)
    engine.update_neuron_specializations(question_type, embedding)

    reasoning_output = None
    try:
        if reasoning:
            premises = [m.content for m in memory_items[:3] if len(m.content) > 10]
            if question_type in ("reasoning", "knowledge"):
                reasoning_output = reasoning.deduce(premises or [q], q)
            elif question_type == "creativity":
                reasoning_output = reasoning.analogize(q, "creative scenario")
            else:
                reasoning_output = reasoning.induce([q])
    except Exception:
        pass

    language_analysis = None
    try:
        if language_cognition:
            language_analysis = language_cognition.understand(q, embedding)
    except Exception:
        pass

    simulation_result = None
    try:
        if simulation and question_type in ("reasoning", "creativity"):
            simulation_result = simulation.simulate(q)
    except Exception:
        pass

    curiosity_questions = []
    try:
        if curiosity_engine:
            curiosity_engine.identify_knowledge_gaps(embedding, q)
            curiosity_questions = curiosity_engine.generate_internal_questions(embedding, q, max_questions=2)
    except Exception:
        pass

    answer, confidence, doubt, num_activated = engine.generate_response_structured(
        processed, analysis, memory=memory, neural_lm=use_neural_lm, conversation_context=ctx,
    )

    extra_parts = []
    if reasoning_output and reasoning_output.confidence > 0.4:
        extra_parts.append(f"[reasoning] {reasoning_output.conclusion[:200]}")
    if simulation_result and simulation_result.confidence > 0.4:
        extra_parts.append(f"[simulation] {simulation_result.predicted_outcome[:200]}")
    if curiosity_questions:
        extra_parts.append(f"[explore] {curiosity_questions[0][:200]}")
    if extra_parts and len(answer) < 100:
        answer += " " + " | ".join(extra_parts)

    # ── Full pipeline (runs in executor thread) ──
    evaluator_output = evaluator.evaluate_full(embedding, answer, confidence)
    error = 1.0 - evaluator_output.consistency
    doubt = evaluator_output.doubt

    verdict = evaluator.get_verdict(confidence, doubt)

    memory.store_experience(analysis, answer, confidence, error)
    learning.process_learning(analysis, answer, confidence, error)

    error_trend = evaluator.error_history
    stress = meta.compute_stress(error_trend, question_rate=0.1)
    performance = 1.0 - np.mean(error_trend[-5:]) if len(error_trend) >= 5 else 0.5

    change_decision = meta.decide_change(
        error=error, doubt=doubt, stress=stress,
        performance=performance, budget=budget.available,
    )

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

    exploration_level = exploration.compute_exploration(
        novelty, error, doubt, state.average_confidence, autonomy.autonomy_level,
    )

    prog_vector = progression.compute_from_metrics(
        neuron_count=len(engine.neurons),
        connection_count=sum(len(n.connections) for n in engine.neurons.values()),
        avg_confidence=state.average_confidence, avg_doubt=state.average_doubt,
        total_questions=state.total_questions, vocab_size=len(engine.vocab),
        total_errors=state.total_errors,
    )

    autonomy.update(progression=prog_vector, avg_confidence=state.average_confidence,
                    avg_doubt=state.average_doubt, total_questions=state.total_questions,
                    avg_error=np.mean(error_trend[-10:]) if error_trend else 0.0)

    self_model.update(
        engine_state={"connection_count": len(engine.neurons)},
        autonomy_phase=autonomy.phase, autonomy_level=autonomy.autonomy_level,
        progression_composite=prog_vector.composite(),
        neuron_count=len(engine.neurons), vocab_size=len(engine.vocab),
    )

    curiosity_score = curiosity_engine.compute_curiosity(
        novelty=novelty,
        knowledge_gaps=[g["gap"] for g in curiosity_engine.knowledge_gaps[-5:]],
        importance=1.0 - error,
        goal_priority=goal_manager.get_highest_priority_goal().priority if goal_manager.get_highest_priority_goal() else 0.3,
        error=error, doubt=doubt,
    )

    curiosity_engine.identify_knowledge_gaps(embedding, q)
    curiosity_engine.generate_internal_questions(embedding, q, max_questions=2)

    goal_manager.derive_goals_from_experience(
        error=error, doubt=doubt, avg_confidence=state.average_confidence,
        progression_composite=prog_vector.composite(), vocab_size=len(engine.vocab),
    )


    motivation.update_drives(
        error=error, doubt=doubt, avg_confidence=state.average_confidence,
        progression_composite=prog_vector.composite(), curiosity=curiosity_score,
        goal_priority=goal_manager.get_highest_priority_goal().priority if goal_manager.get_highest_priority_goal() else 0.3,
        autonomy_level=autonomy.autonomy_level,
    )

    world_model.incorporate(q, embedding, "question", confidence)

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

    structured = orchestrator.synthesize(analysis, answer, confidence, doubt)
    response_time_ms = (time.time() - start_time) * 1000

    question_hash = hashlib.md5(q.encode()).hexdigest()[:12]
    num_sources = len(structured.evidence)
    metric = OutputQualityMetric(
        timestamp=time.time(), question_hash=question_hash,
        response_length=len(answer), confidence_score=confidence, doubt_score=doubt,
        num_neurons_activated=num_activated, num_sources_used=num_sources,
        response_time_ms=response_time_ms,
    )
    state.output_quality_history.append(metric)
    if len(state.output_quality_history) > 500:
        state.output_quality_history = state.output_quality_history[-300:]

    result = {
        "answer": structured.answer,
        "confidence": confidence,
        "doubt": doubt,
        "learning_event": bool(change_decision["should_change"]),
        "verdict": verdict,
        "num_activated": num_activated,
        "structured": structured,
        "evaluator": evaluator_output,
        "autonomy": autonomy,
        "progression": prog_vector,
        "exploration_level": exploration_level,
        "question_type": question_type,
        "reasoning_conclusion": (
            reasoning_output.conclusion[:300] if reasoning_output and hasattr(reasoning_output, 'conclusion') else None
        ),
        "simulation_outcome": (
            simulation_result.predicted_outcome[:300] if simulation_result and hasattr(simulation_result, 'predicted_outcome') else None
        ),
        "curiosity_questions": [q[:120] for q in (curiosity_questions or [])],
        "language_analysis": language_analysis,
    }
    _response_cache.put(embedding, result)
    return result


@router.get("/memory")
async def get_memory():
    return memory.get_all_memory()


@router.get("/evolution")
async def get_evolution():
    return {
        "meta_network": meta.get_state(),
        "budget": budget.get_state(),
        "identity": identity.get_identity(),
        "learning": learning.get_learning_state(),
        "system_state": {
            "alive": state.alive,
            "total_questions": state.total_questions,
            "total_answers": state.total_answers,
            "average_confidence": state.average_confidence,
            "average_doubt": state.average_doubt,
            "change_rate": state.change_rate,
            "neuron_count": state.neuron_count,
            "connection_count": state.connection_count,
            "identity_stability": state.identity_stability,
            "last_evolution": state.last_evolution,
            "uptime_seconds": time.time() - state.creation_time,
            "autonomy_phase": state.autonomy_phase.value,
            "autonomy_level": state.autonomy_level,
            "exploration_level": state.exploration_level,
        },
        "error_evaluator": evaluator.get_state(),
        "cognitive": engine.get_state(),
        "evolution_history": engine.get_evolution_history(),
        "reasoning": reasoning.get_state(),
        "simulation": simulation.get_state(),
        "autonomy": autonomy.get_state(),
        "exploration": exploration.get_state(),
        "progression": progression.get_state(),
        "communication": communication.get_state(),
        "plugins": plugins.get_state(),
        "self_model": self_model.get_self_representation(),
        "goal_manager": goal_manager.get_state(),
        "world_model": world_model.get_state(),
        "curiosity_engine": curiosity_engine.get_state(),
        "motivation": motivation.get_state(),
        "reflection": reflection.get_state(),
        "knowledge_validation": knowledge_validation.get_state(),
        "time_engine": time_engine.get_state(),
        "experience_engine": experience_engine.get_state(),
        "stability_engine": stability_engine.get_state(),
        "maturity_engine": maturity_engine.get_state(),
        "truth_engine": truth_engine.get_state(),
        "coherence_engine": coherence_engine.get_state(),

        # --- Language modules ---
        "semantic_graph": semantic_graph.get_state() if hasattr(semantic_graph, 'get_state') else {"concepts": list(semantic_graph.concepts.keys())},
        "language_cognition": language_cognition.get_state(),
        "language_generator": language_generator.get_state() if hasattr(language_generator, 'get_state') else {},
        "language_learning": language_learning.get_state(),
        "internal_language": internal_language.get_state(),

        # --- Concept Formation ---
        "concept_formation": concept_formation.get_state(),

        # --- Reality Alignment ---
        "reality_alignment": reality_alignment.get_state(),

        # --- Neural Substrate ---
        "neural_substrate": {
            "specialization": neural_specialization.get_state(),
            "plasticity": neural_plasticity.get_state(),
            "engine_substrate": engine.get_substrate_state(),
        },

        # --- Level 9 Evolution Modules ---
        "concept_emergence": concept_emergence.get_state(),
        "dynamic_concept_space": dynamic_concept_space.get_state(),
        "meta_learning": meta_learning.get_state(),
        "evolution_controller": evolution_controller.get_state(),
        "knowledge_generation": knowledge_generation.get_state(),

        # --- HCI Modules ---
        "user_model": user_model.get_state(),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),

        # --- Cognitive Evolution Framework ---
        "neural_population": neural_population.get_state(),
        "concept_space_engine": concept_space_engine.get_state(),
        "language_evolution": language_evolution.get_state(),
        "self_organization": self_organization.get_state(),
        "collective_intelligence": collective_intelligence.get_state(),
        "cognitive_state": cognitive_state.to_dict(),
    }


@router.get("/reasoning/state")
async def get_reasoning_state():
    return reasoning.get_state()


class ReasoningRequest(BaseModel):
    type: str
    premises: List[str]
    query: Optional[str] = None


@router.post("/reasoning/execute")
async def execute_reasoning(request: ReasoningRequest):
    if request.type == "deduction":
        result = reasoning.deduce(request.premises, request.query or "")
    elif request.type == "induction":
        result = reasoning.induce(request.premises)
    elif request.type == "comparison":
        result = reasoning.compare(request.premises)
    elif request.type == "analogy":
        if len(request.premises) >= 2:
            result = reasoning.analogize(request.premises[0], request.premises[1])
        else:
            raise HTTPException(status_code=400, detail="Analogy requires at least 2 premises")
    elif request.type == "solution_search":
        solutions = reasoning.search_solutions(request.query or request.premises[0] if request.premises else "")
        return {"results": [{"conclusion": s.conclusion, "confidence": s.confidence} for s in solutions]}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown reasoning type: {request.type}")

    state.total_reasoning_ops = reasoning.total_operations
    _persist()
    return {
        "reasoning_type": result.reasoning_type,
        "premises": result.premises,
        "conclusion": result.conclusion,
        "confidence": round(float(result.confidence), 4),
        "supporting_evidence": result.supporting_evidence,
        "knowledge_gaps": result.knowledge_gaps,
    }


class SimulationRequest(BaseModel):
    hypothesis: str
    context: Optional[List[str]] = None
    module: Optional[str] = None
    proposed_change: Optional[str] = None


@router.post("/simulation/execute")
async def execute_simulation(request: SimulationRequest):
    if request.module and request.proposed_change:
        current = {
            "stability": identity.stability,
            "neuron_count": len(engine.neurons),
            "autonomy_phase": autonomy.phase.value,
        }
        result = simulation.simulate_change(request.module, request.proposed_change, current)
    else:
        result = simulation.simulate(request.hypothesis, context=request.context)

    state.total_simulations = simulation.total_simulations
    _persist()
    return {
        "hypothesis": result.hypothesis,
        "predicted_outcome": result.predicted_outcome,
        "confidence": round(float(result.confidence), 4),
        "estimated_impact": round(float(result.estimated_impact), 4),
        "risk_score": round(float(result.risk_score), 4),
        "alternative_outcomes": result.alternative_outcomes,
    }


@router.get("/autonomy/state")
async def get_autonomy_state():
    return autonomy.get_state()


@router.get("/exploration/state")
async def get_exploration_state():
    return exploration.get_state()


@router.get("/progression/state")
async def get_progression_state():
    return progression.get_state()


@router.get("/communication/state")
async def get_communication_state():
    return communication.get_state()


@router.get("/self/state")
async def get_self_state():
    return self_model.get_self_representation()


class SelfQuestionRequest(BaseModel):
    question: str


@router.post("/self/question")
async def ask_self(request: SelfQuestionRequest):
    return {"answer": self_model.answer_self_question(request.question)}


@router.get("/goals/state")
async def get_goals_state():
    return goal_manager.get_state()


@router.post("/goals/add")
async def add_goal(goal_type: str = Query(...), description: str = Query(...),
                   priority: float = Query(0.5), source: str = Query("external")):
    gid = goal_manager.add_goal(goal_type, description, priority, source)
    _persist()
    return {"goal_id": gid, "status": "created"}


@router.get("/world/state")
async def get_world_state():
    return world_model.get_state()


@router.get("/curiosity/state")
async def get_curiosity_state():
    return curiosity_engine.get_state()


@router.get("/motivation/state")
async def get_motivation_state():
    return motivation.get_state()


@router.get("/reflection/state")
async def get_reflection_state():
    return reflection.get_state()


@router.post("/reflection/run")
async def run_reflection():
    error_trend = evaluator.error_history
    doubt_trend = evaluator.doubt_history
    goals_data = [
        {"id": g.id, "type": g.goal_type, "progress": g.progress, "priority": g.priority}
        for g in goal_manager.goals if g.active
    ]
    result = reflection.reflect(
        error_history=error_trend,
        doubt_history=doubt_trend,
        avg_confidence=state.average_confidence,
        neuron_count=len(engine.neurons),
        connection_count=sum(len(n.connections) for n in engine.neurons.values()),
        vocab_size=len(engine.vocab),
        progression_composite=progression.current.composite(),
        autonomy_level=autonomy.autonomy_level,
        goals=goals_data,
    )
    state.reflection_output = ReflectionOutput(
        cycle=result["cycle"],
        error_trend=result["error_analysis"].get("trend", "stable"),
        knowledge_state=result["knowledge_analysis"].get("knowledge_state", "initial"),
        improvements_count=len(result["improvements"]),
        insights_count=len(reflection.insights),
        summary=f"Cycle {result['cycle']}: {result['error_analysis'].get('trend', 'stable')} errors, {len(result['improvements'])} improvements",
    )
    _persist()
    return result


@router.get("/knowledge-validation/state")
async def get_knowledge_validation_state():
    return knowledge_validation.get_state()


@router.post("/knowledge-validation/validate")
async def validate_knowledge(item_id: str = Query(...),
                               evidence: str = Query(...),
                               supports: bool = Query(True),
                               confidence: float = Query(0.5)):
    status = knowledge_validation.validate(item_id, evidence, supports, confidence)
    _persist()
    return {"item_id": item_id, "new_status": status.value}


@router.get("/time/state")
async def get_time_state():
    return time_engine.get_state()


@router.get("/experience/state")
async def get_experience_state():
    return experience_engine.get_state()


@router.post("/experience/record")
async def record_experience(event: str = Query(...), context: str = Query(""),
                             decision: str = Query(""), result: str = Query(""),
                             evaluation: float = Query(0.5)):
    eid = experience_engine.record_experience(event, context, decision, result, evaluation)
    _persist()
    return {"experience_id": eid, "status": "recorded"}


@router.get("/stability/state")
async def get_stability_state():
    return stability_engine.get_state()


@router.get("/maturity/state")
async def get_maturity_state():
    return maturity_engine.get_state()


@router.get("/truth/state")
async def get_truth_state():
    return truth_engine.get_state()


@router.post("/truth/register")
async def register_truth(statement_id: str = Query(...),
                          probability: float = Query(0.5)):
    truth_engine.register_statement(statement_id, probability)
    return {"statement_id": statement_id, "probability": probability}


@router.post("/truth/evidence")
async def add_truth_evidence(statement_id: str = Query(...),
                              evidence: str = Query(...),
                              supports: bool = Query(True)):
    result = truth_engine.add_evidence(statement_id, evidence, supports)
    _persist()
    return result


@router.get("/coherence/state")
async def get_coherence_state():
    return coherence_engine.get_state()


@router.get("/plugins/state")
async def get_plugins_state():
    return plugins.get_state()


@router.get("/quality-metrics")
async def get_quality_metrics(range_hours: int = Query(24, alias="range")):
    cutoff = time.time() - range_hours * 3600
    recent = [m for m in state.output_quality_history if m.timestamp >= cutoff]
    if not recent:
        return {"metrics": [], "summary": {}}
    avg_confidence = float(np.mean([m.confidence_score for m in recent]))
    avg_doubt = float(np.mean([m.doubt_score for m in recent]))
    avg_sources = float(np.mean([m.num_sources_used for m in recent]))
    avg_response_ms = float(np.mean([m.response_time_ms for m in recent]))
    feedback_count = sum(1 for m in recent if m.user_satisfaction is not None)
    ratings = [m.user_satisfaction for m in recent if m.user_satisfaction is not None]
    avg_satisfaction = float(np.mean(ratings)) if ratings else None
    return {
        "metrics": [
            {
                "timestamp": m.timestamp,
                "question_hash": m.question_hash,
                "confidence_score": m.confidence_score,
                "doubt_score": m.doubt_score,
                "num_sources_used": m.num_sources_used,
                "response_time_ms": m.response_time_ms,
                "user_satisfaction": m.user_satisfaction,
            }
            for m in recent[-100:]
        ],
        "summary": {
            "total_queries": len(recent),
            "avg_confidence": round(avg_confidence, 4),
            "avg_doubt": round(avg_doubt, 4),
            "avg_sources_used": round(avg_sources, 2),
            "avg_response_time_ms": round(avg_response_ms, 1),
            "avg_user_satisfaction": round(avg_satisfaction, 4) if avg_satisfaction is not None else None,
            "feedback_count": feedback_count,
        },
    }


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


@router.post("/evolution/self-train", response_model=List[SelfTrainResult])
async def evolution_self_train(request: SelfTrainRequest):
    results = await asyncio.to_thread(_evolution_self_train_sync, request)
    _persist()
    return results


def _evolution_self_train_sync(request: SelfTrainRequest) -> list:
    """CPU-heavy self-train loop; runs off the event loop (to_thread)."""
    iters = max(1, min(request.iterations, 50))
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
        if len(topics) >= iters * 2:
            break

    if not topics:
        topics = ["what do you know", "tell me about your knowledge", "what have you learned"]

    questions = []
    for t in topics[:iters]:
        q = f"Tell me about {t}"
        questions.append(q)

    results = []
    for q in questions:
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
        identity.update(embedding, error, change_decision["magnitude"])
        engine._record_snapshot("self_train")

        state.total_answers += 1
        state.total_errors += error
        state.neuron_count = len(engine.neurons)
        state.connection_count = sum(len(n.connections) for n in engine.neurons.values())
        state.identity_stability = identity.stability

        results.append(SelfTrainResult(
            question=q[:120],
            answer=answer[:300],
            confidence=round(float(confidence), 4),
            doubt=round(float(doubt_value), 4),
            verdict=verdict,
            neuron_count=state.neuron_count,
            connection_count=state.connection_count,
            avg_confidence=round(state.average_confidence, 4),
            identity_stability=round(state.identity_stability, 4),
        ))

    return results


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
    resp = await asyncio.to_thread(_evolution_auto_train_sync)
    _persist()
    return resp


def _evolution_auto_train_sync() -> AutoTrainResponse:
    """CPU-heavy auto-train loop (100 questions x 7 dimensions); runs off
    the event loop (to_thread)."""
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
                for item in memory.consolidated.items:
                    if not item.verified and item.confidence > 0.6:
                        item.verified = True
                for item in memory.ephemeral.items:
                    if not item.verified and item.confidence > 0.6:
                        item.verified = True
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
        engine._record_snapshot("auto_train")

        state.total_answers += 1
        state.total_errors += error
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


@router.get("/network")
async def get_network():
    return await asyncio.to_thread(engine.get_network_graph)


@router.get("/network/activation")
async def get_network_activation():
    return await asyncio.to_thread(engine.get_activation_data)


@router.get("/state")
async def get_state_route():
    return {
        "system_state": {
            "alive": state.alive,
            "total_questions": state.total_questions,
            "total_answers": state.total_answers,
            "average_confidence": state.average_confidence,
            "average_doubt": state.average_doubt,
            "change_rate": state.change_rate,
            "neuron_count": state.neuron_count,
            "connection_count": state.connection_count,
            "identity_stability": state.identity_stability,
            "uptime_seconds": time.time() - state.creation_time,
            "autonomy_phase": state.autonomy_phase.value,
            "autonomy_level": state.autonomy_level,
            "exploration_level": state.exploration_level,
        },
        "cognitive": engine.get_state(),
        "meta": meta.get_state(),
        "identity": identity.get_identity(),
        "autonomy": autonomy.get_state(),
        "progression": progression.get_state(),
        "reasoning": reasoning.get_state(),
        "self_model": self_model.get_self_representation(),
        "goal_manager": goal_manager.get_state(),
        "world_model": world_model.get_state(),
        "curiosity_engine": curiosity_engine.get_state(),
        "motivation": motivation.get_state(),
        "reflection": reflection.get_state(),
        "knowledge_validation": knowledge_validation.get_state(),
        "time_engine": time_engine.get_state(),
        "experience_engine": experience_engine.get_state(),
        "stability_engine": stability_engine.get_state(),
        "maturity_engine": maturity_engine.get_state(),
        "truth_engine": truth_engine.get_state(),
        "coherence_engine": coherence_engine.get_state(),

        # --- Language modules ---
        "semantic_graph": semantic_graph.get_state() if hasattr(semantic_graph, 'get_state') else {"concepts": list(semantic_graph.concepts.keys())},
        "language_cognition": language_cognition.get_state(),
        "language_generator": language_generator.get_state() if hasattr(language_generator, 'get_state') else {},
        "language_learning": language_learning.get_state(),
        "internal_language": internal_language.get_state(),

        # --- Concept Formation ---
        "concept_formation": concept_formation.get_state(),

        # --- Reality Alignment ---
        "reality_alignment": reality_alignment.get_state(),

        # --- Neural Substrate ---
        "neural_substrate": {
            "specialization": neural_specialization.get_state(),
            "plasticity": neural_plasticity.get_state(),
            "engine_substrate": engine.get_substrate_state(),
        },

        # --- Level 9 Evolution Modules ---
        "concept_emergence": concept_emergence.get_state(),
        "dynamic_concept_space": dynamic_concept_space.get_state(),
        "meta_learning": meta_learning.get_state(),
        "evolution_controller": evolution_controller.get_state(),
        "knowledge_generation": knowledge_generation.get_state(),

        # --- HCI Modules ---
        "user_model": user_model.get_state(),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),

        # --- Cognitive Evolution Framework ---
        "neural_population": neural_population.get_state(),
        "concept_space_engine": concept_space_engine.get_state(),
        "language_evolution": language_evolution.get_state(),
        "self_organization": self_organization.get_state(),
        "collective_intelligence": collective_intelligence.get_state(),
        "cognitive_state": cognitive_state.to_dict(),
    }


class FeedbackRequest(BaseModel):
    question_id: str
    rating: float


@router.post("/feedback")
async def feedback(request: FeedbackRequest):
    if request.rating < 0 or request.rating > 5:
        raise HTTPException(status_code=400, detail="Rating must be between 0 and 5")
    evaluator.receive_feedback(request.question_id, request.rating)

    for m in state.output_quality_history:
        if m.question_hash == request.question_id or m.question_hash == request.question_id[:12]:
            m.user_satisfaction = request.rating / 5.0
            break

    _persist()
    return {"status": "ok", "rating": request.rating}


@router.post("/reset")
async def reset(confirm: bool = Query(False)):
    if not confirm:
        raise HTTPException(status_code=400, detail="Reset requires confirm=true query parameter")
    import core.state_manager as sm
    global _sm, engine, memory, learning, meta, evaluator, budget, identity, state, scanner, file_parser, orchestrator
    global reasoning, simulation, autonomy, exploration, progression, communication, plugins
    global self_model, goal_manager, world_model, curiosity_engine, motivation, reflection
    global knowledge_validation, time_engine, experience_engine, stability_engine, maturity_engine, truth_engine, coherence_engine
    global runtime, scheduler, message_bus, thought_engine
    global semantic_graph, language_cognition, language_generator, language_learning, internal_language
    global concept_formation, reality_alignment, neural_specialization, neural_plasticity
    global concept_emergence, dynamic_concept_space, meta_learning, evolution_controller, knowledge_generation
    global user_model, user_interface, explanation_engine
    global neural_population, concept_space_engine, language_evolution, self_organization
    global collective_intelligence, cognitive_state
    global validation
    _sm.reset()
    sm.STATE = _sm
    engine = _sm.engine
    memory = _sm.memory
    learning = _sm.learning
    meta = _sm.meta
    evaluator = _sm.evaluator
    budget = _sm.budget
    identity = _sm.identity
    state = _sm.state
    scanner = _sm.scanner
    file_parser = _sm.file_parser
    orchestrator = _sm.orchestrator
    reasoning = _sm.reasoning
    simulation = _sm.simulation
    autonomy = _sm.autonomy
    exploration = _sm.exploration
    progression = _sm.progression
    communication = _sm.communication
    plugins = _sm.plugins
    self_model = _sm.self_model
    goal_manager = _sm.goal_manager
    world_model = _sm.world_model
    curiosity_engine = _sm.curiosity_engine
    motivation = _sm.motivation
    reflection = _sm.reflection
    knowledge_validation = _sm.knowledge_validation
    time_engine = _sm.time_engine
    experience_engine = _sm.experience_engine
    stability_engine = _sm.stability_engine
    maturity_engine = _sm.maturity_engine
    truth_engine = _sm.truth_engine
    coherence_engine = _sm.coherence_engine
    runtime = _sm.runtime
    scheduler = _sm.scheduler
    message_bus = _sm.message_bus
    thought_engine = _sm.thought_engine
    semantic_graph = _sm.semantic_graph
    language_cognition = _sm.language_cognition
    language_generator = _sm.language_generator
    language_learning = _sm.language_learning
    internal_language = _sm.internal_language
    concept_formation = _sm.concept_formation
    reality_alignment = _sm.reality_alignment
    neural_specialization = _sm.neural_specialization
    neural_plasticity = _sm.neural_plasticity
    neural_population = _sm.neural_population
    concept_space_engine = _sm.concept_space_engine
    language_evolution = _sm.language_evolution
    self_organization = _sm.self_organization
    collective_intelligence = _sm.collective_intelligence
    cognitive_state = _sm.cognitive_state
    concept_emergence = _sm.concept_emergence
    dynamic_concept_space = _sm.dynamic_concept_space
    meta_learning = _sm.meta_learning
    evolution_controller = _sm.evolution_controller
    knowledge_generation = _sm.knowledge_generation
    user_model = _sm.user_model
    user_interface = _sm.user_interface
    explanation_engine = _sm.explanation_engine
    validation = _sm.validation
    scanner.set_store_callback(_store_web_knowledge)
    log.info("System reset complete")
    return {"status": "reset_complete"}


class WebScanRequest(BaseModel):
    query: str = ""
    country: str = "IT"
    max_results: int = 5
    use_custom_urls: bool = False


class WebScanScheduleRequest(BaseModel):
    interval: str = "every_1h"
    countries: List[str] = ["IT"]
    use_custom_urls: bool = False


class WebSourcesRequest(BaseModel):
    urls: List[str]


@router.post("/web/scan")
async def web_scan(request: WebScanRequest):
    query = request.query if request.query else "news"
    country = request.country if request.country in COUNTRIES else "IT"
    result = await scanner.scan(
        query=query, country=country,
        max_results=request.max_results,
        use_custom_urls=request.use_custom_urls,
    )
    _persist()
    return {
        "scan_id": result.id,
        "query": result.query,
        "country": result.country,
        "sources": result.sources,
        "articles": result.articles,
        "confidence": round(float(result.confidence), 3),
        "error": round(float(result.error), 3),
        "memory_items_created": result.memory_items_created,
        "duration_ms": round(result.duration_ms, 1),
        "timestamp": result.timestamp,
    }


@router.post("/web/schedule")
async def web_schedule(request: WebScanScheduleRequest):
    if request.interval not in SCAN_INTERVALS:
        raise HTTPException(status_code=400, detail=f"Invalid interval. Options: {list(SCAN_INTERVALS.keys())}")
    valid_countries = [c for c in request.countries if c in COUNTRIES]
    if not valid_countries:
        valid_countries = ["IT"]
    scanner.configure_schedule(request.interval, valid_countries, request.use_custom_urls)
    _persist()
    return {
        "status": "scheduled" if scanner.schedule and scanner.schedule.active else "manual_only",
        "interval": request.interval,
        "interval_seconds": SCAN_INTERVALS[request.interval],
        "countries": valid_countries,
        "use_custom_urls": request.use_custom_urls,
        "schedule": {
            "active": scanner.schedule.active if scanner.schedule else False,
            "interval_seconds": SCAN_INTERVALS[request.interval],
            "countries": valid_countries,
            "total_scans": scanner.schedule.total_scans if scanner.schedule else 0,
        } if scanner.schedule else None,
    }


@router.get("/web/status")
async def web_status():
    return scanner.get_status()


@router.get("/web/history")
async def web_history():
    return {"scans": scanner.get_scan_history(), "total": len(scanner.scan_history)}


@router.post("/web/stop")
async def web_stop():
    scanner.stop_schedule()
    return {"status": "stopped"}


@router.get("/web/countries")
async def web_countries():
    return {"countries": {k: {"name": v["name"], "lang": v["lang"]} for k, v in COUNTRIES.items()},
            "intervals": SCAN_INTERVALS}


@router.post("/web/sources")
async def web_add_sources(request: WebSourcesRequest):
    if not request.urls:
        raise HTTPException(status_code=400, detail="No URLs provided")
    valid_urls = [u for u in request.urls if scanner._validate_url(u)]
    if not valid_urls:
        raise HTTPException(status_code=400, detail="No valid URLs provided (private IPs and invalid schemes blocked)")
    added = scanner.add_urls(valid_urls)
    _persist()
    return {"status": "ok", "added": added, "total": len(scanner.custom_urls), "urls": scanner.custom_urls}


@router.get("/web/sources")
async def web_list_sources():
    return {"urls": scanner.custom_urls, "count": len(scanner.custom_urls)}


@router.delete("/web/sources")
async def web_remove_source(url: str = Query(...)):
    if not url:
        raise HTTPException(status_code=400, detail="URL parameter required")
    removed = scanner.remove_url(url)
    if not removed:
        raise HTTPException(status_code=404, detail="URL not found")
    _persist()
    return {"status": "removed", "url": url, "total": len(scanner.custom_urls)}


def _is_binary(text: str) -> bool:
    if not text:
        return True
    control_chars = 0
    for c in text:
        o = ord(c)
        if o < 9 or (13 < o < 32):
            control_chars += 1
    return control_chars / max(len(text), 1) > 0.10


def _feed_file_to_memory(content: str, filename: str, embed_fn):
    chunks = [content[i:i+2000] for i in range(0, len(content), 2000)]
    created = 0
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk or _is_binary(chunk):
            continue
        chunk_emb = embed_fn(chunk)
        item = KnowledgeItem(
            id=f"file_{int(time.time() * 1000)}_{np.random.randint(0, 9999)}",
            content=chunk,
            embedding=chunk_emb,
            confidence=0.8,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source=f"file:{filename}",
            verified=True,
        )
        memory.consolidated.add(item)
        engine.learn_from_experience(chunk_emb, 0.2, 0.2)
        created += 1
    return created


@router.post("/files/upload")
async def upload_file(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename")
    data = await file.read()
    err = validate_file_upload(file.filename, len(data))
    if err:
        raise HTTPException(status_code=400, detail=err)
    info = file_parser.save_and_parse(data, file.filename)
    memory_items = _feed_file_to_memory(info.content, info.original_name, engine.embed_text)
    for chunk in info.chunks:
        chunk_emb = engine.embed_text(chunk)
        engine.learn_from_experience(chunk_emb, 0.2, 0.1)
    _persist()
    return {
        "status": "ok",
        "file_id": info.id,
        "name": info.original_name,
        "ext": info.ext,
        "size": info.size,
        "size_formatted": file_parser._format_size(info.size),
        "chunks": len(info.chunks),
        "char_count": len(info.content),
        "memory_items_created": memory_items,
    }


@router.post("/files/upload-batch")
async def upload_files(files: List[UploadFile] = File(...)):
    results = []
    errors = []
    for file in files:
        if not file.filename:
            continue
        data = await file.read()
        err = validate_file_upload(file.filename, len(data))
        if err:
            errors.append({"name": file.filename, "error": err})
            continue
        info = file_parser.save_and_parse(data, file.filename)
        memory_items = _feed_file_to_memory(info.content, info.original_name, engine.embed_text)
        for chunk in info.chunks:
            chunk_emb = engine.embed_text(chunk)
            engine.learn_from_experience(chunk_emb, 0.2, 0.1)
        results.append({
            "status": "ok",
            "file_id": info.id,
            "name": info.original_name,
            "ext": info.ext,
            "size": info.size,
            "size_formatted": file_parser._format_size(info.size),
            "chunks": len(info.chunks),
            "char_count": len(info.content),
            "memory_items_created": memory_items,
        })
    _persist()
    return {"files": results, "errors": errors, "total": len(results)}


@router.get("/files")
async def list_files():
    return {"files": file_parser.list_files(), "total": len(file_parser.files)}


@router.delete("/files/{file_id}")
async def delete_file(file_id: str):
    removed = file_parser.remove_file(file_id)
    if not removed:
        raise HTTPException(status_code=404, detail="File not found")
    _persist()
    return {"status": "removed", "file_id": file_id}


@router.get("/runtime/state")
async def runtime_state():
    return runtime.get_dashboard_data()


@router.get("/neurons/activity")
async def neurons_activity():
    neurons = engine.neurons
    activity_data = []
    for nid, neuron in neurons.items():
        activity_data.append({
            "id": nid,
            "sleep_mode": neuron.sleep_mode,
            "activity_level": round(float(neuron.activity_level), 3),
            "energy_state": round(float(neuron.energy_state), 3),
            "local_attention": round(float(neuron.local_attention), 3),
            "confidence": round(float(neuron.confidence), 3),
            "internal_goal": neuron.internal_goal,
            "connections": len(neuron.connections),
            "last_update": getattr(neuron, 'last_activation', 0.0),
        })
    return {
        "neurons": activity_data,
        "total": len(activity_data),
        "active": sum(1 for n in neurons.values() if n.sleep_mode == "ACTIVE"),
        "sleeping": sum(1 for n in neurons.values() if n.sleep_mode == "SLEEP"),
    }


@router.get("/network/dynamics")
async def network_dynamics():
    return await asyncio.to_thread(_network_dynamics_sync)


def _network_dynamics_sync() -> dict:
    neurons = engine.neurons
    connections = []
    total_strength = 0.0
    total_weight = 0.0
    for nid, neuron in neurons.items():
        for conn in neuron.connections:
            connections.append({
                "source": nid,
                "target": conn.target_id,
                "weight": round(float(conn.weight), 3),
                "strength": round(float(conn.strength), 3),
                "reliability": round(float(conn.reliability), 3),
                "utilization": round(float(conn.utilization), 3),
                "age": round(float(conn.age), 1),
            })
            total_strength += conn.strength
            total_weight += conn.weight
    return {
        "connections": connections,
        "total": len(connections),
        "avg_weight": round(total_weight / max(len(connections), 1), 3),
        "avg_strength": round(total_strength / max(len(connections), 1), 3),
        "scheduler": scheduler.get_neuron_dynamics(neurons),
    }


@router.get("/internal/thoughts")
async def internal_thoughts():
    return thought_engine.get_state()


@router.get("/evolution/cycle")
async def evolution_cycle():
    return {
        "runtime": runtime.get_dashboard_data(),
        "scheduler": scheduler.get_state(),
        "message_bus": message_bus.get_stats(),
        "meta_network": {
            "total_changes": len(meta.change_history),
            "pending_proposals": len([p for p in meta.proposals if p["status"] == "proposed"]),
            "total_applied": len(meta.applied_changes),
        },
        "sleep_mode": state.sleep_mode.value if hasattr(state, 'sleep_mode') else SleepMode.ACTIVE.value,
    }


@router.post("/runtime/sleep-mode")
async def set_sleep_mode(mode: str = Query(...)):
    valid = {e.value for e in SleepMode}
    if mode.upper() not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid mode. Valid: {valid}")
    runtime.state.sleep_mode = SleepMode(mode.upper())
    return {"sleep_mode": mode.upper(), "status": "updated"}


# ── Language & Semantic endpoints ──────────────────────────────────────────

class UnderstandRequest(BaseModel):
    text: str


class GenerateRequest(BaseModel):
    concept: str
    context: Optional[str] = None


class ConceptRelationRequest(BaseModel):
    source: str
    target: str
    relation_type: str = "related"


@router.post("/language/understand")
async def language_understand(request: UnderstandRequest):
    emb = engine.embed_text(request.text)
    result = language_cognition.understand(request.text, emb)
    return {
        "input": request.text,
        "phonemes": result.get("phonemes", []),
        "morphemes": result.get("morphemes", []),
        "syntax_tree": result.get("syntax_tree", {}),
        "resolved": result.get("resolved", {}),
        "meaning_update": result.get("meaning_update", {}),
    }


@router.post("/language/generate-v1")
async def language_generate_v1(request: GenerateRequest):
    text = language_generator.generate(request.concept, request.context)
    return {"generated_text": text}


@router.get("/language/concepts")
async def language_concepts():
    concepts = []
    rel_map: Dict[str, List[Dict]] = {}
    for r in semantic_graph.relations:
        rel_map.setdefault(r.source, []).append({
            "target": r.target,
            "type": r.relation_type,
            "strength": r.strength,
        })
    for cid, c in semantic_graph.concepts.items():
        concepts.append({
            "id": cid,
            "label": c.label,
            "embedding": c.embedding.tolist() if hasattr(c.embedding, 'tolist') else list(c.embedding),
            "relations": rel_map.get(cid, []),
        })
    return {"concepts": concepts}


@router.get("/language/evolution")
async def get_language_evolution():
    return {
        "vocab_size": language_learning.vocab_size if hasattr(language_learning, 'vocab_size') else 0,
        "grammar_rules": len(language_learning.grammar_rules) if hasattr(language_learning, 'grammar_rules') else 0,
        "symbols_learned": len(language_learning.symbols) if hasattr(language_learning, 'symbols') else 0,
        "concepts": len(semantic_graph.concepts),
        "relations": len(semantic_graph.relations),
    }


@router.post("/language/learn")
async def language_learn(text: str = Query(...)):
    language_learning.learn_symbols(text)
    language_learning.learn_words(text)
    emb = engine.embed_text(text)
    language_cognition.understand(text, emb)
    return {"learned": True, "text": text}


class AnalyzeRequest(BaseModel):
    text: str
    language: str = "it"


class GenerateRequest2(BaseModel):
    concept: str
    language: str = "it"
    intention: str = "statement"


class TranslateRequest(BaseModel):
    text: str
    from_lang: str = "it"
    to_lang: str = "en"


@router.post("/language/analyze")
async def language_analyze(request: AnalyzeRequest):
    emb = engine.embed_text(request.text)
    result = language_acquisition.parse_sentence(request.text, request.language)
    context_result = language_acquisition.learn_from_context(request.text, emb, request.language)
    result["learning"] = context_result
    return result


@router.post("/language/generate")
async def language_generate_v2(request: GenerateRequest2):
    result = language_acquisition.generate_language(
        request.concept, request.language, request.intention,
    )
    return result


@router.get("/language/state")
async def language_state_v2():
    acq_state = language_acquisition.get_state()
    ls = language_state.to_dict() if hasattr(language_state, 'to_dict') else {}
    return {
        "acquisition": acq_state,
        "language_state": ls,
        "cognition": language_cognition.get_state(),
        "learning": language_learning.get_state(),
        "internal": internal_language.get_state(),
    }


@router.post("/language/vocabulary/upload")
async def language_vocabulary_upload(file: UploadFile = File(...), language: str = "it"):
    content = await file.read()
    filename = file.filename or ""
    words = []

    if filename.endswith(".json"):
        import json
        data = json.loads(content)
        words = data if isinstance(data, list) else data.get("words", data.get("vocabulary", []))
    elif filename.endswith(".csv"):
        import csv, io
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            words.append({k.strip(): v.strip() for k, v in row.items() if v and v.strip()})
    elif filename.endswith(".txt"):
        text = content.decode("utf-8").strip()
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                words.append({"symbol": line, "pos": "unknown"})
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Use .json, .csv, or .txt")

    if not words:
        raise HTTPException(status_code=400, detail="No words found in file")

    result = language_acquisition.bulk_import_words(words, language)
    return {"file": filename, "language": language, **result}


@router.get("/language/vocabulary")
async def language_vocabulary(
    language: str = "it",
    min_confidence: float = 0.0,
    sort_by: str = "confidence",
):
    vocab = language_acquisition.get_vocabulary(language, min_confidence, sort_by)
    return {
        "language": language,
        "total": len(vocab),
        "vocabulary": vocab,
    }


@router.get("/language/acquisition-state")
async def language_acquisition_state():
    return {
        "state": language_acquisition.state.to_dict(),
        "metrics": language_acquisition.analyze_language_state(),
        "new_terms": language_acquisition.get_new_terms()[-20:],
        "mappings_count": len(language_acquisition.get_multilingual_mappings()),
    }


@router.post("/language/translate")
async def language_translate(request: TranslateRequest):
    return language_acquisition.translate_text(
        request.text, request.from_lang, request.to_lang,
    )


@router.post("/language/learn-word")
async def language_learn_word(text: str = Query(...), lang: str = "it"):
    emb = engine.embed_text(text)
    result = language_acquisition.learn_from_context(text, emb, lang)
    return result


@router.post("/language/neural-map")
async def language_neural_map(language: str = "it"):
    return language_acquisition.language_to_neural_mapping(language)


@router.get("/language/meaning")
async def language_meaning(word: str = Query(...), language: str = "it"):
    return language_acquisition.get_word_meaning(word, language)


@router.get("/semantic/graph")
async def semantic_graph_route():
    links = []
    for r in semantic_graph.relations:
        links.append({
            "source": r.source,
            "target": r.target,
            "type": r.relation_type,
            "strength": r.strength,
        })
    return {
        "nodes": [{"id": cid, "label": c.label} for cid, c in semantic_graph.concepts.items()],
        "links": links,
    }


@router.get("/semantic/neuron-mapping")
async def semantic_neuron_mapping():
    links = engine.map_neurons_to_concepts(semantic_graph)
    return {"mappings": links, "total": len(links)}


@router.get("/internal/think")
async def internal_think():
    result = internal_language.think()
    return {"thought": result}


# ── Concept Formation endpoints ─────────────────────────────────────────────

class ConceptCreateRequest(BaseModel):
    label: str
    features: List[str] = []
    description: str = ""


class ConceptAnalyzeRequest(BaseModel):
    text: str


@router.post("/concept/create")
async def concept_create(request: ConceptCreateRequest):
    emb = engine.embed_text(request.label)
    cid = concept_formation.observe_experience(
        embedding=emb,
        features=request.features,
        source_id="api",
        context=request.description,
        metadata={"source": "api_creation"},
    )
    if cid:
        concept_formation.assign_language_label(
            cid, name=request.label,
            description=request.description,
        )
        return {"concept_id": cid, "label": request.label, "status": "created"}
    return {"status": "already_exists", "label": request.label}


@router.get("/concept/state")
async def concept_state():
    return concept_formation.get_state()


@router.get("/concept/graph")
async def concept_graph():
    return concept_formation.get_concept_graph()


@router.get("/concept/history")
async def concept_history():
    return {"history": concept_formation._concept_history[-50:]}


@router.post("/concept/analyze")
async def concept_analyze(request: ConceptAnalyzeRequest):
    emb = engine.embed_text(request.text)
    gaps = curiosity_engine.identify_knowledge_gaps(emb, request.text)
    cid = concept_formation.observe_experience(
        embedding=emb,
        source_id="analysis",
        context=request.text,
    )
    anomaly, score = concept_formation.pattern_detector.detect_anomaly(emb)
    return {
        "concept_id": cid,
        "anomaly": anomaly,
        "anomaly_score": round(score, 3),
        "knowledge_gaps": gaps[-3:] if gaps else [],
    }


@router.get("/concept/emergent")
async def concept_emergent():
    concepts = concept_formation.get_emergent_concepts()
    return {
        "emergent": [c.to_dict() for c in concepts],
        "count": len(concepts),
    }


@router.post("/concept/form-category")
async def concept_form_category(concept_ids: List[str] = Query(...),
                                 label: str = ""):
    cat_id = concept_formation.form_category(concept_ids, label)
    if cat_id:
        return {"category_id": cat_id, "status": "created"}
    return {"status": "need_at_least_2_concepts"}


@router.post("/concept/assign-language")
async def concept_assign_language(concept_id: str = Query(...),
                                   name: str = Query(...),
                                   description: str = Query(""),
                                   grammatical_category: str = Query("noun")):
    ok = concept_formation.assign_language_label(
        concept_id, name, description, grammatical_category,
    )
    return {"success": ok}


@router.post("/concept/induce")
async def concept_induce(premise_ids: List[str] = Query(...),
                          label: str = ""):
    cid = concept_formation.generate_by_induction(premise_ids, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "induced"}
    return {"status": "need_at_least_2_premises"}


@router.post("/concept/analogize")
async def concept_analogize(source_id: str = Query(...),
                             target_id: str = Query(...),
                             label: str = ""):
    cid = concept_formation.generate_by_analogy(source_id, target_id, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "analogy_created"}
    return {"status": "concepts_not_found"}


@router.post("/concept/combine")
async def concept_combine(concept_a: str = Query(...),
                           concept_b: str = Query(...),
                           label: str = ""):
    cid = concept_formation.generate_by_combination(concept_a, concept_b, engine.embed_text, label)
    if cid:
        return {"concept_id": cid, "status": "combined"}
    return {"status": "concepts_not_found"}


@router.get("/patterns/state")
async def patterns_state():
    return concept_formation.pattern_detector.get_state()


@router.get("/abstractions/state")
async def abstractions_state():
    return concept_formation.abstraction_engine.get_state()


# ── Reality Alignment & Epistemic endpoints ─────────────────────────────────

class HypothesisTestRequest(BaseModel):
    hypothesis_id: str
    prediction: float
    observation: float


@router.get("/reality/state")
async def reality_state():
    return reality_alignment.get_state()


@router.get("/reality/alignment")
async def reality_alignment_route():
    return {
        "alignment_score": round(reality_alignment.state.alignment_score, 3),
        "epistemic_index": round(reality_alignment.state.epistemic_index, 3),
        "stability_plasticity": round(reality_alignment.state.stability_plasticity, 3),
        "world_model_confidence": round(reality_alignment.state.world_model_confidence, 3),
        "total_observations": reality_alignment.state.total_observations,
        "concept_revisions": reality_alignment.state.concept_revisions,
        "last_alignment_time": reality_alignment.state.last_alignment_time,
    }


@router.get("/hypothesis/list")
async def hypothesis_list():
    return reality_alignment.get_hypothesis_list()


@router.post("/hypothesis/create")
async def hypothesis_create(statement: str = Query(...),
                             alternative_group: Optional[str] = Query(None)):
    hid = reality_alignment.create_hypothesis(
        statement=statement,
        alternative_group=alternative_group,
    )
    return {"hypothesis_id": hid, "status": "created"}


@router.post("/hypothesis/test")
async def hypothesis_test(request: HypothesisTestRequest):
    error = reality_alignment.test_hypothesis(
        request.hypothesis_id, request.prediction, request.observation,
    )
    return {
        "hypothesis_id": request.hypothesis_id,
        "prediction_error": round(error, 3),
        "status": "tested",
    }


@router.post("/hypothesis/evidence")
async def hypothesis_evidence(hypothesis_id: str = Query(...),
                               evidence: str = Query(...),
                               supports: bool = Query(True)):
    reality_alignment.add_evidence(hypothesis_id, evidence, supports)
    hyp = reality_alignment.hypotheses.get(hypothesis_id)
    conf = round(hyp.confidence, 3) if hyp else 0.0
    return {"hypothesis_id": hypothesis_id, "confidence": conf}


@router.get("/hypothesis/alternatives")
async def hypothesis_alternatives():
    return reality_alignment.get_alternatives_summary()


@router.get("/knowledge/confidence")
async def knowledge_confidence():
    confirmed = sum(
        1 for c in reality_alignment.observations
        if c.confidence > 0.7 and c.reliability > 0.5
    )
    uncertain = sum(
        1 for c in reality_alignment.observations
        if 0.2 < c.confidence <= 0.7
    )
    returned = {
        "confirmed_knowledge": confirmed,
        "uncertain_knowledge": uncertain,
        "total_observations": len(reality_alignment.observations),
        "alignment_score": round(reality_alignment.state.alignment_score, 3),
    }
    if hasattr(reality_alignment.state, 'rejected_models'):
        returned["rejected_models"] = reality_alignment.state.rejected_models
    return returned


@router.get("/concept/revisions")
async def concept_revisions():
    return reality_alignment.get_revision_history()


@router.post("/reality/observe")
async def reality_observe(source: str = Query(...),
                           data: str = Query(...),
                           confidence: float = Query(0.5)):
    oid = reality_alignment.record_observation(source, data, confidence)
    return {"observation_id": oid, "status": "recorded", "total": reality_alignment.state.total_observations}


# ── Neural Substrate endpoints ─────────────────────────────────────────────


@router.get("/substrate/state")
async def substrate_state():
    return {
        "specialization": neural_specialization.get_state(),
        "plasticity": neural_plasticity.get_state(),
        "engine_substrate": engine.get_substrate_state(),
    }


@router.get("/substrate/functional-networks")
async def substrate_functional_networks(network_type: str = Query("all")):
    return engine.get_functional_network(network_type)


@router.get("/substrate/neural-language-map")
async def substrate_neural_language_map():
    return engine.get_neural_language_mapping(semantic_graph)


@router.get("/substrate/specializations")
async def substrate_specializations():
    return neural_specialization.get_state()


@router.get("/substrate/plasticity")
async def substrate_plasticity():
    return neural_plasticity.get_state()


@router.get("/substrate/metrics")
async def substrate_metrics():
    return neural_plasticity.metrics.to_dict() if hasattr(neural_plasticity, 'metrics') else {}


class SemanticUnderstandRequest(BaseModel):
    text: str
    language: str = "it"


class SemanticGenerateRequest(BaseModel):
    concept: str
    language: str = "it"
    intention: str = "statement"


class SemanticLearnRequest(BaseModel):
    word: str
    context: str
    language: str = "it"


@router.post("/semantic-language/understand")
async def semantic_language_understand(request: SemanticUnderstandRequest):
    emb = engine.embed_text(request.text)
    result = semantic_language_engine.understand_sentence(request.text, emb, request.language)
    return result


@router.post("/semantic-language/generate")
async def semantic_language_generate(request: SemanticGenerateRequest):
    result = semantic_language_engine.generate_sentence(
        request.concept, request.language, request.intention,
    )
    return result


@router.post("/semantic-language/learn")
async def semantic_language_learn(request: SemanticLearnRequest):
    emb = engine.embed_text(request.context)
    result = semantic_language_engine.learn_semantic_meaning(
        request.word, request.context, emb, request.language,
    )
    return result


@router.get("/semantic-language/state")
async def semantic_language_state():
    sle = semantic_language_engine.get_state()
    cs = concept_space.get_graph() if hasattr(concept_space, 'get_graph') else {}
    ir = internal_representation.get_compression_metrics() if hasattr(internal_representation, 'get_compression_metrics') else {}
    mm = multilingual_mapper.get_state() if hasattr(multilingual_mapper, 'get_state') else {}
    les = language_evolution_state.to_dict() if hasattr(language_evolution_state, 'to_dict') else {}
    return {
        "semantic_engine": sle,
        "concept_space": cs,
        "internal_symbols": ir,
        "multilingual": mm,
        "language_evolution": les,
    }


@router.get("/semantic-language/evolution")
async def semantic_language_evolution(limit: int = 20):
    evo = semantic_language_engine.get_evolution_history(limit=limit)
    return {"evolutions": evo, "total": len(evo)}


@router.get("/semantic-language/concept-space")
async def semantic_concept_space():
    return concept_space.get_graph()


@router.post("/semantic-language/create-internal-symbol")
async def semantic_create_internal_symbol(concept_id: str = Query(...)):
    symbol = concept_space.create_internal_symbol(concept_id)
    if symbol:
        created = internal_representation.create_symbol(
            concept_label=concept_id,
            description=f"Internal symbol for {concept_id}",
        )
        return {"symbol": symbol, "internal": created.to_dict()}
    return {"error": "Concept not found"}


@router.get("/semantic-language/internal-symbols")
async def semantic_internal_symbols():
    return internal_representation.get_compression_metrics()


@router.post("/semantic-language/translate-concept")
async def semantic_translate_concept(concept_id: str = Query(...), language: str = Query(...)):
    word = multilingual_mapper.get_word(concept_id, language)
    return {"concept_id": concept_id, "language": language, "word": word} if word else {"error": "No mapping found"}


@router.get("/semantic-language/reflection")
async def semantic_language_reflection():
    return semantic_language_engine.language_reflection()


@router.get("/semantic-language/metrics")
async def semantic_language_metrics():
    return semantic_language_engine.compute_metrics()


@router.post("/semantic-language/neural-activate")
async def semantic_neural_activate(word: str = Query(...), language: str = Query("it")):
    return semantic_language_engine.neural_activate(word, language)


@router.post("/semantic-language/reason")
async def semantic_language_reason(concept: str = Query(...), language: str = Query("it")):
    reasoner = _sm.reasoning if hasattr(_sm, 'reasoning') else None
    return semantic_language_engine.reason_about_concept(concept, language, reasoner=reasoner)


@router.post("/semantic-language/reflect")
async def semantic_language_reflect():
    refl = _sm.reflection if hasattr(_sm, 'reflection') else None
    return semantic_language_engine.reflect_on_language(reflection_module=refl)


# ── Cognitive Evolution endpoints (Level 9) ──────────────────────────────────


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


class EvoConceptCreateRequest(BaseModel):
    label: str
    language: str = "it"
    source_experience: str = ""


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


class EvolutionProposeRequest(BaseModel):
    module: str
    description: str
    current_value: float = 0.0
    proposed_value: float = 0.0
    rationale: str = ""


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


# ── Cognitive Validation Framework endpoints ────────────────────────────────


class ValidationStartRequest(BaseModel):
    label: str = ""


@router.post("/validation/start")
async def validation_start(request: ValidationStartRequest):
    if validation.active:
        return {"status": "already_active", "session_id": validation._current_session}
    sid = validation.start_session(label=request.label)
    return {"status": "started", "session_id": sid}


@router.post("/validation/stop")
async def validation_stop():
    if not validation.active:
        return {"status": "no_active_session"}
    report = validation.stop_session()
    return {"status": "stopped", "report": report}


@router.get("/validation/state")
async def validation_state():
    return validation.get_state()


@router.get("/validation/report")
async def validation_report(index: int = Query(-1)):
    if index < 0:
        report = validation.get_latest_report()
    else:
        report = validation.get_report(index)
    if report is None:
        return {"status": "no_report"}
    return {"status": "ok", "report": report}


@router.get("/validation/history")
async def validation_history(limit: int = Query(50)):
    return {
        "history": validation.get_history(limit=limit),
        "reports": validation.get_all_reports(),
    }


@router.get("/validation/snapshots")
async def validation_snapshots():
    return {
        "snapshots": [
            {"id": sid, "timestamp": s.timestamp, "label": s.label}
            for sid, s in validation.snapshots.items()
        ],
        "count": len(validation.snapshots),
    }


@router.get("/validation/snapshot/{snapshot_id}")
async def validation_snapshot(snapshot_id: str):
    s = validation.get_snapshot(snapshot_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return {"snapshot": s}


# ── Human Cognitive Interface endpoints ─────────────────────────────────────


class UserContextUpdateRequest(BaseModel):
    preferences: Optional[Dict[str, Any]] = None
    interests: Optional[List[str]] = None
    project: Optional[Dict[str, Any]] = None


@router.post("/user/context")
async def user_context(request: UserContextUpdateRequest):
    if request.preferences:
        user_model.update_preferences(request.preferences)
    if request.interests:
        for interest in request.interests:
            user_model.add_interest(interest)
    if request.project:
        user_model.add_project(request.project)
    return {"status": "updated", "user_state": user_model.get_state()}


class UserFeedbackRequest(BaseModel):
    text: str
    rating: Optional[float] = None


@router.post("/user/feedback")
async def user_feedback(request: UserFeedbackRequest):
    result = user_interface.receive_feedback(request.text, request.rating)
    user_model.record_interaction(
        InteractionRecord(
            input=request.text,
            intent="feedback",
            result=str(result),
            feedback=request.rating,
        )
    )
    return {"status": "ok", "analysis": result}


class TeachRequest(BaseModel):
    information: str
    domain: str = "general"
    confidence: float = 0.7


@router.post("/user/teach")
async def user_teach(request: TeachRequest):
    emb = engine.embed_text(request.information)
    item = KnowledgeItem(
        id=f"taught_{int(time.time() * 1000)}",
        content=request.information,
        embedding=emb,
        confidence=request.confidence,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source=f"user_teach:{request.domain}",
        metadata={"domain": request.domain, "taught": True},
    )
    memory.store(item)
    user_model.record_interaction(
        InteractionRecord(
            input=request.information,
            intent="learning",
            result="knowledge_stored",
            confidence=request.confidence,
        )
    )
    user_model.adjust_knowledge(0.05)
    return {"status": "stored", "memory_id": item.id}


class ExplainRequest(BaseModel):
    query: str = ""
    context: Optional[Dict[str, Any]] = None


@router.post("/aeon/explain")
async def aeon_explain(request: ExplainRequest):
    intent = user_interface.understand_intent(request.query) if request.query else None

    recent_memories = memory.retrieve(engine.embed_text(request.query or ""), top_k=5) if request.query else []
    memory_descriptions = [m.content[:80] for m in recent_memories]

    concepts_used = []
    if intent:
        concepts_used = intent.entities.get("key_terms", [])

    explanation = explanation_engine.build_explanation(
        conclusion=f"Analysis for: {request.query or 'current state'}",
        confidence=0.75 if intent else 0.5,
        concepts_used=concepts_used,
        relevant_memories=memory_descriptions,
        reasoning_types=["deductive", "causal"],
        alternatives=["Alternative approach not evaluated"],
        uncertainty_areas=["Limited context available"] if not request.query else [],
    )

    return {"explanation": explanation.to_dict(), "intent": intent.to_dict() if intent else None}


@router.get("/aeon/cognitive_state")
async def aeon_cognitive_state():
    _sm.sync_language_evolution_state()
    lang_evo = (
        language_evolution_state.to_dict()
        if hasattr(language_evolution_state, 'to_dict') else {}
    )
    return {
        "autonomy_level": state.autonomy_level,
        "autonomy_phase": state.autonomy_phase.value if hasattr(state, 'autonomy_phase') else "unknown",
        "knowledge_growth": user_model.knowledge_level,
        "curiosity_score": curiosity_engine.curiosity_score,
        "identity_stability": state.identity_stability,
        "total_concepts": len(concept_space.concepts) if hasattr(concept_space, 'concepts') else 0,
        "total_neurons": state.neuron_count,
        "total_connections": state.connection_count,
        "total_interactions": user_model.total_interactions,
        "user_mode": user_interface.get_state()["current_mode"],
        "language_evolution": lang_evo,
    }


@router.get("/aeon/evolution")
async def aeon_evolution():
    return {
        "total_questions": state.total_questions,
        "total_answers": state.total_answers,
        "average_confidence": state.average_confidence,
        "average_doubt": state.average_doubt,
        "change_rate": state.change_rate,
        "identity_stability": state.identity_stability,
        "autonomy_level": state.autonomy_level,
        "exploration_level": state.exploration_level,
        "curiosity": curiosity_engine.curiosity_score,
        "knowledge_level": user_model.knowledge_level,
        "new_concepts_formed": (
            concept_formation.new_concepts_count
            if hasattr(concept_formation, 'new_concepts_count') else 0
        ),
        "user_interface": user_interface.get_state(),
        "explanation_engine": explanation_engine.get_state(),
        "user_model": user_model.get_state(),
    }


@router.get("/user/context")
async def user_get_context():
    return {
        "context": user_interface.get_state(),
        "user_state": user_model.get_state(),
    }


@router.post("/user/mode")
async def user_set_mode(mode: str = Query(...)):
    ok = user_interface.set_mode(mode)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")
    return {"status": "mode_set", "mode": mode}


@router.post("/aeon/reflect")
async def aeon_reflect():
    reflections = {
        "recent_errors": evaluator.get_state() if hasattr(evaluator, 'get_state') else {},
        "acquired_knowledge": {
            "total_memories": len(memory.items) if hasattr(memory, 'items') else 0,
            "verified_knowledge": knowledge_validation.get_state() if hasattr(knowledge_validation, 'get_state') else {},
        },
        "weak_areas": {
            "avg_doubt": state.average_doubt,
            "confidence_gap": max(0, state.average_doubt - state.average_confidence) if hasattr(state, 'average_doubt') else 0,
        },
        "improved_strategies": {
            "total_interactions": user_model.total_interactions,
            "learning_rate": learning.get_learning_state() if hasattr(learning, 'get_learning_state') else {},
        },
        "explanation_insights": explanation_engine.get_state(),
    }
    return {"reflection": reflections}


@router.post('/test-body')
async def test_body(request: dict):
    return {'received': request, 'len': len(request)}


# ── Ontology API ──

class AddEntityRequest(BaseModel):
    name: str
    entity_type: str = "custom"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"
    aliases: List[str] = []


class AddConceptRequest(BaseModel):
    name: str
    concept_type: str = "custom"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"
    aliases: List[str] = []


class RelateRequest(BaseModel):
    source_id: str
    target_id: str
    relation_type: str = "related"
    weight: float = 0.5
    confidence: float = 0.5
    evidence: List[str] = []


@router.get("/ontology/summary")
async def ontology_summary():
    return ontology.get_evolution_summary()


@router.post("/ontology/entity")
async def add_entity(req: AddEntityRequest):
    nid = ontology.add_entity(
        req.name, req.entity_type, description=req.description,
        confidence=req.confidence, source=req.source, aliases=req.aliases,
    )
    return {"id": nid}


@router.post("/ontology/concept")
async def add_concept(req: AddConceptRequest):
    nid = ontology.add_concept(
        req.name, req.concept_type, description=req.description,
        confidence=req.confidence, source=req.source, aliases=req.aliases,
    )
    return {"id": nid}


@router.get("/ontology/node/{node_id}")
async def get_ontology_node(node_id: str):
    node = ontology.get_node(node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.get("/ontology/find")
async def find_ontology_node(name: str = Query(...)):
    node = ontology.find_node(name)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.get("/ontology/search")
async def search_ontology(q: str = Query(...)):
    return {"results": [n.to_dict() for n in ontology.search_by_name(q)]}


@router.post("/ontology/relate")
async def relate(req: RelateRequest):
    rid = ontology.relate(req.source_id, req.target_id, req.relation_type,
                           req.weight, req.confidence, "manual", req.evidence)
    if not rid:
        raise HTTPException(400, "Invalid source or target ID")
    return {"id": rid}


@router.get("/ontology/relations/{node_id}")
async def ontology_relations(node_id: str, relation_type: Optional[str] = None):
    return {"relations": [r.to_dict() for r in ontology.get_relations(node_id, relation_type)]}


@router.get("/ontology/neighbors/{node_id}")
async def ontology_neighbors(node_id: str, max_depth: int = Query(default=2, le=4)):
    return ontology.get_neighbors(node_id, max_depth)


@router.get("/ontology/path")
async def ontology_path(source: str = Query(...), target: str = Query(...)):
    path = ontology.find_path(source, target)
    return {"path": [r.to_dict() for r in path], "length": len(path)}


@router.get("/ontology/hierarchy/{node_id}")
async def ontology_hierarchy(node_id: str):
    return ontology.get_hierarchy(node_id)


@router.delete("/ontology/node/{node_id}")
async def delete_ontology_node(node_id: str):
    if not ontology.remove_node(node_id):
        raise HTTPException(404, "Node not found")
    return {"status": "deleted"}


# ── Knowledge Graph API ──

class AddGraphNodeRequest(BaseModel):
    label: str
    node_type: str = "concept"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"


class AddGraphEdgeRequest(BaseModel):
    source_id: str
    target_id: str
    relation_type: str = "related"
    weight: float = 0.5
    confidence: float = 0.5
    evidence: List[str] = []


class KGQueryRequest(BaseModel):
    query_type: str
    params: Dict = {}


@router.get("/knowledge-graph/summary")
async def kg_summary():
    return knowledge_graph.get_statistics()


@router.post("/knowledge-graph/node")
async def add_graph_node(req: AddGraphNodeRequest):
    nid = _sm.acquisition.ingest_node(
        req.label,
        node_type=req.node_type,
        description=req.description,
        confidence=req.confidence,
        source=req.source or "manual",
    )
    if nid is None:
        raise HTTPException(400, "Node rejected by validation layer")
    return {"id": nid}


@router.get("/knowledge-graph/node/{node_id}")
async def get_graph_node(node_id: str):
    node = knowledge_graph.get_node(node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.post("/knowledge-graph/edge")
async def add_graph_edge(req: AddGraphEdgeRequest):
    from core.knowledge_facts import make_provenance
    src = knowledge_graph.nodes.get(req.source_id)
    tgt = knowledge_graph.nodes.get(req.target_id)
    if src is None or tgt is None:
        raise HTTPException(400, "Invalid source or target ID")
    eid = _sm.acquisition.ingest_edge(
        src.label,
        req.relation_type,
        tgt.label,
        confidence=req.confidence,
        source="manual",
        evidence=list(req.evidence) or None,
        provenance=make_provenance(
            source="manual",
            excerpt=(req.evidence or [""])[0][:300] if req.evidence else "",
        ),
    )
    if not eid:
        raise HTTPException(400, "Edge rejected by relation validator")
    return {"id": eid}


@router.get("/knowledge-graph/neighbors/{node_id}")
async def kg_neighbors(node_id: str, relation_type: Optional[str] = None,
                        max_depth: int = Query(default=2, le=5)):
    return knowledge_graph.get_neighbors(node_id, relation_type, max_depth)


@router.get("/knowledge-graph/path")
async def kg_path(source: str = Query(...), target: str = Query(...)):
    path = knowledge_graph.find_path(source, target)
    return {"path": [e.to_dict() for e in path], "length": len(path)}


@router.get("/knowledge-graph/subgraph/{node_id}")
async def kg_subgraph(node_id: str, max_depth: int = Query(default=3, le=5)):
    return knowledge_graph.get_subgraph(node_id, max_depth=max_depth)


@router.get("/knowledge-graph/hierarchy/{node_id}")
async def kg_hierarchy(node_id: str):
    return knowledge_graph.get_hierarchy(node_id)


@router.post("/knowledge-graph/query")
async def kg_query(req: KGQueryRequest):
    return knowledge_graph.query(req.query_type, req.params)


@router.delete("/knowledge-graph/node/{node_id}")
async def delete_graph_node(node_id: str):
    if not _sm.acquisition.remove_node(node_id):
        raise HTTPException(404, "Node not found")
    return {"status": "deleted"}


@router.delete("/knowledge-graph/edge/{edge_id}")
async def delete_graph_edge(edge_id: str):
    if not _sm.acquisition.remove_edge(edge_id):
        raise HTTPException(404, "Edge not found")
    return {"status": "deleted"}


# ── Procedural Memory API ──

class AddProcedureRequest(BaseModel):
    name: str
    description: str = ""
    category: str = "general"
    steps: List[Dict] = []
    tags: List[str] = []
    confidence: float = 0.5
    source: str = "manual"


class RecordExecutionRequest(BaseModel):
    procedure_id: str
    success: bool
    steps_completed: int = 0
    error: str = ""
    context: Dict = {}


@router.get("/procedures/summary")
async def pm_summary():
    return procedural_memory.get_statistics()


@router.post("/procedures")
async def add_procedure(req: AddProcedureRequest):
    pid = procedural_memory.add_procedure(
        req.name, req.description, req.category, req.steps,
        req.tags, req.confidence, req.source,
    )
    return {"id": pid}


@router.get("/procedures/{proc_id}")
async def get_procedure(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return proc.to_dict()


@router.get("/procedures/{proc_id}/steps")
async def get_procedure_steps(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return {"steps": [s.to_dict() for s in proc.steps]}


@router.get("/procedures/find/name")
async def find_procedure(name: str = Query(...)):
    proc = procedural_memory.find_procedure(name)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return proc.to_dict()


@router.get("/procedures/find/category")
async def find_procedures_by_category(category: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.find_by_category(category)]}


@router.get("/procedures/find/tag")
async def find_procedures_by_tag(tag: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.find_by_tag(tag)]}


@router.get("/procedures/search")
async def search_procedures(q: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.search(q)]}


@router.post("/procedures/execute")
async def record_execution(req: RecordExecutionRequest):
    eid = procedural_memory.record_execution(
        req.procedure_id, req.success, req.steps_completed,
        req.error, req.context,
    )
    if not eid:
        raise HTTPException(404, "Procedure not found")
    return {"execution_id": eid}


@router.get("/procedures/{proc_id}/history")
async def procedure_execution_history(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    history = [r.to_dict() for r in procedural_memory.execution_history
               if r.procedure_id == proc_id]
    return {"history": history}


@router.delete("/procedures/{proc_id}")
async def delete_procedure(proc_id: str):
    if not procedural_memory.remove_procedure(proc_id):
        raise HTTPException(404, "Procedure not found")
    return {"status": "deleted"}


# ── Adaptation Tracker API ──

class RecordAdaptationRequest(BaseModel):
    target_system: str
    target_id: str
    target_name: str
    adaptation_type: str = "modified"
    previous_state: Dict = {}
    new_state: Dict = {}
    reason: str = ""
    outcome: Optional[float] = None
    context: Dict = {}


@router.get("/adaptations/summary")
async def adaptation_summary():
    return adaptation_tracker.get_evolutionary_trends()


@router.post("/adaptations")
async def record_adaptation(req: RecordAdaptationRequest):
    aid = adaptation_tracker.record_adaptation(
        req.target_system, req.target_id, req.target_name,
        req.adaptation_type, req.previous_state, req.new_state,
        req.reason, req.outcome, req.context,
    )
    return {"id": aid}


@router.get("/adaptations")
async def get_adaptations(target_system: Optional[str] = None,
                           target_id: Optional[str] = None,
                           limit: int = Query(default=50, le=200)):
    return {
        "adaptations": [a.to_dict() for a in adaptation_tracker.get_adaptations(
            target_system, target_id, limit,
        )]
    }


@router.get("/adaptations/fitness/{target_system}/{target_id}")
async def compute_fitness(target_system: str, target_id: str):
    scores = adaptation_tracker.compute_fitness(
        target_system, target_id,
        ontology if target_system == "ontology" else None,
        knowledge_graph if target_system == "knowledge_graph" else None,
        procedural_memory if target_system == "procedural" else None,
    )
    return {"scores": {k: v.to_dict() for k, v in scores.items()}}


@router.get("/adaptations/lineage/{target_system}/{target_id}")
async def get_lineage(target_system: str, target_id: str):
    lineage = adaptation_tracker.get_lineage(target_system, target_id)
    if not lineage:
        raise HTTPException(404, "Lineage not found")
    return lineage.to_dict()


@router.post("/adaptations/prune")
async def prune_low_fitness(threshold: float = Query(default=0.2, ge=0, le=1)):
    pruned = adaptation_tracker.prune_low_fitness(
        threshold=threshold,
        ontology=ontology, knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    return {"pruned": pruned, "threshold": threshold}


# ── Reasoning Engine API ──

class ReasonRequestModel(BaseModel):
    query: str
    context: Dict = {}
    include_explanations: bool = False


@router.get("/reasoning/summary")
async def reasoning_summary():
    return reasoning_engine.get_statistics()


@router.post("/reasoning/reason")
async def reason(req: ReasonRequestModel):
    trace = reasoning_engine.reason(
        req.query, req.context,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    result = trace.to_dict()
    if req.include_explanations:
        result["inferences"] = [i.to_dict() for i in trace.inferences]
    return result


@router.get("/reasoning/trace/{trace_id}")
async def get_reasoning_trace(trace_id: str):
    for t in reasoning_engine.traces:
        if t.id == trace_id:
            result = t.to_dict()
            result["inferences"] = [i.to_dict() for i in t.inferences]
            return result
    raise HTTPException(404, "Trace not found")


@router.get("/reasoning/explain/{inference_id}")
async def explain_inference(inference_id: str):
    explanation = reasoning_engine.explain(inference_id)
    if not explanation:
        raise HTTPException(404, "Inference not found")
    return {"explanation": explanation}


@router.get("/reasoning/traces")
async def list_traces(limit: int = Query(default=20, le=100)):
    sorted_traces = sorted(
        reasoning_engine.traces, key=lambda t: t.timestamp, reverse=True,
    )[:limit]
    return {"traces": [t.to_dict() for t in sorted_traces]}


# ── Attention Mechanism API ──

class AttendRequest(BaseModel):
    target_type: str
    target_id: str
    target_label: str
    salience: float = 0.5
    mode: Optional[str] = None
    source: str = "api"


class SignalRequest(BaseModel):
    source: str
    target_type: str
    target_id: str
    target_label: str
    strength: float
    context: Dict = {}


@router.get("/attention/summary")
async def attention_summary():
    return attention.get_statistics()


@router.post("/attention/attend")
async def attend(req: AttendRequest):
    fid = attention.attend(
        req.target_type, req.target_id, req.target_label,
        req.salience, req.mode, req.source,
    )
    return {"focus_id": fid}


@router.post("/attention/signal")
async def send_signal(req: SignalRequest):
    attention.signal(
        req.source, req.target_type, req.target_id,
        req.target_label, req.strength, req.context,
    )
    return {"status": "signal_received"}


@router.get("/attention/focus")
async def get_focus(top_k: int = Query(default=10, le=50)):
    return {"focus": [f.to_dict() for f in attention.get_current_focus(top_k)]}


@router.get("/attention/focus/{target_type}")
async def get_focus_by_type(target_type: str):
    return {"focus": [f.to_dict() for f in attention.get_focus_by_type(target_type)]}


@router.post("/attention/mode")
async def set_attention_mode(mode: str = Query(...)):
    attention.set_mode(mode)
    return {"mode": mode}


@router.get("/attention/signals")
async def get_signals(source: Optional[str] = None, limit: int = Query(default=20, le=100)):
    return {"signals": [s.to_dict() for s in attention.get_signals(source, limit)]}


# ── Simulation Engine API ──

class WhatIfRequest(BaseModel):
    scenario: str
    changes: Dict[str, Any] = {}


class CounterfactualRequest(BaseModel):
    antecedent: str
    antecedent_fact: str
    consequent: str


class AccuracyRequest(BaseModel):
    simulation_id: str
    actual_outcome: str
    success: bool


@router.get("/simulation/summary")
async def simulation_summary():
    return simulation_engine.get_statistics()


@router.post("/simulation/procedure/{proc_id}")
async def simulate_procedure(proc_id: str):
    result = simulation_engine.simulate_procedure(
        proc_id,
        procedural_memory=procedural_memory,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
    )
    if not result:
        raise HTTPException(404, "Procedure not found")
    return result.to_dict()


@router.post("/simulation/predictive")
async def simulate_predictive(query: str = Query(...)):
    result = simulation_engine.simulate_predictive(
        query,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    return result.to_dict()


@router.post("/simulation/what-if")
async def simulate_what_if(req: WhatIfRequest):
    result = simulation_engine.simulate_what_if(
        req.scenario, req.changes,
        ontology=ontology,
        knowledge_graph=knowledge_graph,
    )
    return result.to_dict()


@router.post("/simulation/counterfactual")
async def simulate_counterfactual(req: CounterfactualRequest):
    cf = simulation_engine.simulate_counterfactual(
        req.antecedent, req.antecedent_fact, req.consequent,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return cf.to_dict()


@router.post("/simulation/accuracy")
async def record_accuracy(req: AccuracyRequest):
    acc = simulation_engine.record_accuracy(
        req.simulation_id, req.actual_outcome, req.success,
    )
    if acc is None:
        raise HTTPException(404, "Simulation not found")
    return {"accuracy": acc}


@router.get("/simulation/{sim_id}")
async def get_simulation(sim_id: str):
    result = simulation_engine.get_simulation(sim_id)
    if not result:
        raise HTTPException(404, "Simulation not found")

    def step_to_dict(s):
        return s.to_dict()
    return {
        **result.to_dict(),
        "steps": [s.to_dict() for s in result.steps],
    }


@router.get("/simulation/counterfactuals")
async def list_counterfactuals(limit: int = Query(default=20, le=100)):
    return {"counterfactuals": [c.to_dict() for c in simulation_engine.get_counterfactuals(limit)]}


# ── Meta-Cognitive Monitor API ──

@router.get("/meta-cognition/health")
async def meta_cognitive_health():
    return meta_cognition.get_cognitive_health()


@router.get("/meta-cognition/observations")
async def meta_observations(limit: int = Query(default=20, le=100)):
    return {"observations": [o.to_dict() for o in meta_cognition.get_recent_observations(limit)]}


@router.get("/meta-cognition/biases")
async def meta_biases(min_severity: float = Query(default=0.3, ge=0, le=1)):
    return {"biases": [b.to_dict() for b in meta_cognition.get_active_biases(min_severity)]}


@router.post("/meta-cognition/observe")
async def meta_observe(process: str = Query(...), metric: str = Query(...), value: float = Query(...)):
    obs = meta_cognition.observe(process, metric, value)
    return obs.to_dict()


# ── Value System API ──

@router.get("/value-system/state")
async def value_system_state():
    return value_system.get_state()


@router.post("/value-system/evaluate")
async def value_evaluate(outcome: Dict[str, float]):
    return value_system.evaluate(outcome)


@router.post("/value-system/weight")
async def value_set_weight(dimension: str = Query(...), weight: float = Query(ge=0, le=1)):
    value_system.set_weight(dimension, weight)
    return {"dimension": dimension, "weight": weight}


@router.post("/value-system/signal")
async def value_signal(dimension: str = Query(...), value: float = Query(ge=-1, le=1),
                        confidence: float = Query(default=0.5, ge=0, le=1),
                        source: str = Query(default="api")):
    value_system.signal(dimension, value, confidence, source)
    return {"status": "signal_recorded"}


@router.post("/value-system/constraint")
async def value_add_constraint(principle: str = Query(...),
                                severity: str = Query(default="medium"),
                                conditions: List[str] = Query(default=[])):
    cid = value_system.add_constraint(principle, severity, conditions)
    return {"id": cid}


# ── Goal Generator API ──

class AddGoalRequest(BaseModel):
    description: str
    priority: str = "medium"
    source: str = "user"
    dependencies: List[str] = []


@router.get("/goals/summary")
async def goals_summary():
    return goal_generator.get_statistics()


@router.post("/goals")
async def add_goal(req: AddGoalRequest):
    gid = goal_generator.add_goal(req.description, req.priority, req.source, req.dependencies)
    return {"id": gid}


@router.get("/goals/active")
async def get_active_goals(priority: Optional[str] = None):
    return {"goals": [g.to_dict() for g in goal_generator.get_active_goals(priority)]}


@router.post("/goals/{goal_id}/progress")
async def update_goal_progress(goal_id: str, progress: float = Query(ge=0, le=1),
                                status: Optional[str] = None):
    if not goal_generator.update_progress(goal_id, progress, status):
        raise HTTPException(404, "Goal not found")
    return {"status": "updated"}


# ── Decision Engine API ──

class DecisionRequest(BaseModel):
    context: str
    options: List[Dict] = []
    rationale: str = ""


@router.get("/decisions/summary")
async def decisions_summary():
    return decision_engine.get_statistics()


@router.post("/decisions/evaluate")
async def evaluate_options(req: DecisionRequest):
    options = decision_engine.evaluate_options(
        req.context, req.options, value_system=value_system,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return {"options": [o.to_dict() for o in options]}


@router.post("/decisions/decide")
async def make_decision(req: DecisionRequest):
    options = decision_engine.evaluate_options(
        req.context, req.options, value_system=value_system,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    decision = decision_engine.decide(req.context, options, req.rationale)
    return decision.to_dict()


@router.post("/decisions/{decision_id}/outcome")
async def record_decision_outcome(decision_id: str, outcome: float = Query(ge=-1, le=1)):
    if not decision_engine.record_outcome(decision_id, outcome):
        raise HTTPException(404, "Decision not found")
    return {"status": "recorded"}


# ── Creative Synthesis API ──

@router.get("/creativity/summary")
async def creativity_summary():
    return creative_synthesis.get_statistics()


@router.post("/creativity/combinatorial")
async def creative_combinatorial(concepts: List[str] = Query(...)):
    from core.creative_synthesis import CreativeIdea
    concept_embs = [(c, creative_synthesis.embed_fn(c)) for c in concepts]
    idea = creative_synthesis.combinatorial(
        concept_embs,
        ontology=ontology, knowledge_graph=knowledge_graph,
    )
    return idea.to_dict()


@router.post("/creativity/analogical")
async def creative_analogical(source: str = Query(...), target: str = Query(...)):
    source_emb = creative_synthesis.embed_fn(source)
    target_emb = creative_synthesis.embed_fn(target)
    idea = creative_synthesis.analogical(
        source, target, source_emb, target_emb,
        knowledge_graph=knowledge_graph,
    )
    return idea.to_dict()


@router.get("/creativity/best")
async def best_ideas(top_k: int = Query(default=10, le=50)):
    return {"ideas": [i.to_dict() for i in creative_synthesis.get_best_ideas(top_k)]}


# ── Social Cognition API ──

@router.get("/social/state")
async def social_state():
    return social_cognition.get_statistics()


@router.post("/social/infer")
async def social_infer(entity_id: str = Query(...), entity_name: str = Query(...),
                        observed_behavior: str = Query(""), confidence: float = 0.5):
    model = social_cognition.infer_belief(entity_id, entity_name, observed_behavior, confidence)
    return model.to_dict()


@router.post("/social/belief")
async def social_update_belief(entity_id: str = Query(...), belief: str = Query(...),
                                value: float = Query(ge=0, le=1)):
    if not social_cognition.update_belief(entity_id, belief, value):
        raise HTTPException(404, "Entity not found")
    return {"status": "updated"}


@router.post("/social/signal")
async def social_send_signal(target_id: str = Query(...), signal_type: str = Query("message"),
                              strength: float = Query(0.5, ge=0, le=1), context: str = ""):
    signal = social_cognition.send_signal(target_id, signal_type, strength, context)
    return signal.to_dict()


# ── Narrative Identity API ──

@router.get("/identity/summary")
async def identity_summary():
    return narrative_identity.get_identity_summary()


@router.post("/identity/chapter")
async def identity_add_chapter(title: str = Query(...), content: str = Query(...),
                                emotional_valence: float = Query(0, ge=-1, le=1),
                                significance: float = Query(0.5, ge=0, le=1),
                                tags: List[str] = Query(default=[])):
    nid = narrative_identity.add_chapter(title, content, emotional_valence, significance, tags)
    return {"id": nid}


# ── Cognitive Economy API ──

@router.get("/economy/state")
async def economy_state():
    return cognitive_economy.get_statistics()


@router.post("/economy/request")
async def economy_request(module: str = Query(...), amount: float = Query(ge=0),
                           priority: float = Query(0.5, ge=0, le=1)):
    granted = cognitive_economy.request(module, amount, priority)
    return {"granted": granted}


@router.post("/economy/release")
async def economy_release(module: str = Query(...), amount: float = Query(ge=0)):
    cognitive_economy.release(module, amount)
    return {"status": "released"}


@router.post("/economy/priority")
async def economy_set_priority(module: str = Query(...), priority: float = Query(ge=0, le=1)):
    cognitive_economy.set_priority(module, priority)
    return {"module": module, "priority": priority}


# ── Global Workspace API ──

@router.get("/workspace/state")
async def workspace_state():
    return global_workspace.get_statistics()


@router.post("/workspace/access")
async def workspace_access(content: str = Query(...), content_type: str = Query("thought"),
                            salience: float = Query(0.3, ge=0, le=1), source: str = Query("api")):
    cid = global_workspace.access(content, content_type, salience, source)
    return {"content_id": cid}


@router.post("/workspace/broadcast/{content_id}")
async def workspace_broadcast(content_id: str, recipients: List[str] = Query(default=[])):
    broadcast = global_workspace.broadcast(content_id, recipients)
    if not broadcast:
        raise HTTPException(404, "Content not found in workspace")
    return broadcast.to_dict()


@router.get("/workspace/current")
async def workspace_current(min_salience: float = Query(default=0.0, ge=0, le=1)):
    return {"contents": [c.to_dict() for c in global_workspace.get_current(min_salience)]}


@router.get("/workspace/integration")
async def workspace_integration():
    return {"integration_level": global_workspace.get_integration_level()}


# ── AEON Evolution Observatory API ──

class ProvenanceQuery(BaseModel):
    query: str


@router.get("/observatory/state")
async def observatory_state():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    return observatory.get_comprehensive_state({"components": module_states})


@router.get("/observatory/cei")
async def observatory_cei():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    return observatory.compute_cei({"components": module_states})


@router.get("/observatory/timeline")
async def observatory_timeline(limit: int = Query(default=100, le=500),
                                component: Optional[str] = None,
                                event_type: Optional[str] = None):
    events = observatory.events.query(
        component=component, event_type=event_type, limit=limit,
    )
    return {"events": [e.to_dict() for e in events], "total": len(events)}


@router.get("/observatory/events/{component}")
async def observatory_component_events(component: str, limit: int = Query(default=50, le=200)):
    events = observatory.events.get_events_by_component(component, limit)
    return {"component": component, "events": [e.to_dict() for e in events]}


@router.get("/observatory/health")
async def observatory_health():
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    health = observatory.compute_health({"components": module_states})
    suggestions = observatory.get_optimization_suggestions(health)
    return {
        "health": [h.to_dict() for h in health],
        "suggestions": suggestions,
    }


@router.get("/observatory/metrics")
async def observatory_metrics():
    return observatory.events.get_statistics()


@router.get("/observatory/trajectories")
async def observatory_trajectories():
    return {"trajectories": observatory.get_all_trajectories()}


@router.get("/observatory/trajectory/{component}")
async def observatory_component_trajectory(component: str, limit: int = Query(default=100, le=500)):
    return observatory.get_trajectory(component, limit)


@router.get("/observatory/heatmap")
async def observatory_heatmap():
    return {"heatmap": observatory.get_heat_map()}


@router.post("/observatory/provenance")
async def observatory_provenance(req: ProvenanceQuery):
    return observatory.get_knowledge_provenance(
        req.query,
        reasoning_engine=_sm.reasoning_engine,
        ontology=_sm.ontology,
        knowledge_graph=_sm.knowledge_graph,
    )


@router.post("/observatory/event")
async def observatory_publish_event(component: str = Query(...),
                                     event_type: str = Query(...),
                                     impact_score: float = Query(default=0.0)):
    eid = observatory.record_event(component, event_type, impact_score=impact_score)
    # Coherence: mirror the event into the Neural Observatory too, so the
    # graphics / replay SSE streams (/observatory/stream, /metrics/stream)
    # observe the same injected activity instead of staying empty.
    neural = getattr(_sm, "neural_observatory", None)
    if neural is not None and getattr(neural, "is_running", False):
        try:
            neural.record(
                module_name=component,
                event_type=event_type,
                intensity=max(0.0, min(1.0, impact_score or 0.5)),
            )
        except Exception:
            log.warning("neural observatory mirror failed", exc_info=True)
    return {"event_id": eid}


@router.get("/observatory/snapshots")
async def observatory_snapshots():
    return {"snapshots": [s.to_dict() for s in observatory.snapshots]}


@router.post("/observatory/snapshot")
async def observatory_record_snapshot(label: str = Query(...)):
    module_states = {}
    for mod_name, mod in _sm.modules.items():
        if hasattr(mod, "get_state"):
            try:
                module_states[mod_name] = mod.get_state()
            except Exception:
                module_states[mod_name] = {}
    sid = observatory.record_snapshot(label, module_states)
    return {"snapshot_id": sid}


@router.get("/observatory")
async def observatory_index():
    return {
        "name": "AEON Evolution Observatory",
        "version": "1.0",
        "description": "Cognitive evolution measurement and analysis system",
        "endpoints": [
            "/observatory/state", "/observatory/cei", "/observatory/timeline",
            "/observatory/health", "/observatory/metrics", "/observatory/trajectories",
            "/observatory/heatmap", "/observatory/provenance", "/observatory/snapshots",
        ],
    }


from api.routes.stream import router as stream_router
router.include_router(stream_router)
