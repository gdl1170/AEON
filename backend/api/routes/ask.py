from __future__ import annotations

import asyncio
import concurrent.futures
import functools
import threading
import hashlib
import logging
import time
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel

from api.routes._shared import (
    _sm, engine, memory, learning, ontology, knowledge_graph,
    reasoning_engine, attention, simulation_engine,
    meta_cognition, value_system, goal_generator, decision_engine,
    creative_synthesis, social_cognition, narrative_identity,
    cognitive_economy, global_workspace, observatory,
    cre, orchestrator_v2,
    meta, evaluator, budget, identity, identity_evolution, state,
    reasoning, simulation, autonomy, exploration, progression,
    self_model, goal_manager, world_model, curiosity_engine, motivation,
    reflection, knowledge_validation, time_engine, experience_engine,
    stability_engine, maturity_engine, truth_engine, coherence_engine,
    runtime, scheduler, message_bus, thought_engine,
    semantic_graph, language_cognition, language_generator, language_learning,
    internal_language, concept_formation, concept_space,
    internal_representation, multilingual_mapper, semantic_language_engine,
    language_acquisition, grammar_engine, language_state,
    language_evolution_state, reality_alignment, concept_emergence,
    dynamic_concept_space, meta_learning, evolution_controller,
    knowledge_generation, user_model, user_interface, explanation_engine,
    neural_specialization, neural_plasticity, neural_population,
    concept_space_engine, language_evolution, self_organization,
    collective_intelligence, cognitive_state, validation,
    kacf_engine, kacf_orchestrator, acef_engine, cmc, fabric,
    fabric_runtime, orchestrator, cognitive_router, trace,
    interaction_orchestrator, interaction_controller,
    cognitive_transparency, cognitive_cycle,
)
from core.cognitive_response_engine import CognitiveResponseEngine
from core.cognitive.response_composer import compose as compose_response
from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory
from core.experience_object import SourceType
from models.state import (
    CognitiveResponse,
    EvaluatorOutput,
    EvidenceItem,
    OutputQualityMetric,
    ProgressionVectorAdvanced,
    QuestionAnalysis,
    ReflectionOutput,
    SleepMode,
    StructuredResponse,
)

log = logging.getLogger("aeon")

router = APIRouter()


def _publish_event(event_type: str, data: dict, source: str = "api") -> None:
    eb = getattr(_sm, "event_bus", None)
    if eb is not None:
        try:
            eb.publish(event_type, data, source=source)
        except Exception:
            pass


class ResponseCache:
    def __init__(self, max_size: int = 50, sim_threshold: float = 0.92):
        self.max_size = max_size
        self.sim_threshold = sim_threshold
        self._entries: List[Dict] = []
        self._access_order: List[int] = []

    def get(self, embedding: np.ndarray) -> Optional[Dict]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return None

        emb_hash = self._approximate_hash(embedding)

        for i, entry in enumerate(self._entries):
            if entry.get("hash") == emb_hash:
                sim = float(np.dot(embedding, entry["embedding"]) / (
                    emb_norm * np.linalg.norm(entry["embedding"]) + 1e-8
                ))
                if sim > self.sim_threshold:
                    if i in self._access_order:
                        self._access_order.remove(i)
                    self._access_order.append(i)
                    return entry["result"]
        return None

    def put(self, embedding: np.ndarray, result: dict) -> None:
        entry = {
            "embedding": embedding.copy(),
            "result": result,
            "hash": self._approximate_hash(embedding),
        }
        self._entries.append(entry)
        self._access_order.append(len(self._entries) - 1)

        while len(self._entries) > self.max_size:
            if self._access_order:
                oldest_idx = self._access_order.pop(0)
                if oldest_idx < len(self._entries):
                    self._entries.pop(oldest_idx)
                    self._access_order = [i - 1 for i in self._access_order if i > oldest_idx]
            else:
                self._entries.pop(0)

    def _approximate_hash(self, embedding: np.ndarray) -> int:
        signs = np.sign(embedding)
        return hash(signs.tobytes())


_response_cache = ResponseCache()

_query_router = CognitiveQueryRouter()


def _build_computational_result(route) -> dict:
    """Risposta deterministica per Computational Query: nessuna ricerca in
    conoscenza, nessuna confidence epistemica, nessun Knowledge Explanation."""
    verdict = evaluator.get_verdict(1.0, 0.0) if evaluator else "certain"
    evaluator_output = EvaluatorOutput(
        confidence=1.0,
        doubt=0.0,
        consistency=1.0,
        verdict=verdict,
        confidence_label="alta",
        doubt_explanation="",
        improvement_suggestion="",
    )
    structured = StructuredResponse(
        answer=route.answer,
        evidence=[
            EvidenceItem(
                source_type="computational",
                content=route.answer,
                confidence=1.0,
                reason="Calcolo deterministico eseguito dal Cognitive Query Router (Calculator).",
                source_name="cognitive_query_router",
            )
        ],
        confidence_score=1.0,
        doubt_reasons=[],
        knowledge_gaps=[],
        processing_path="query_router.computational",
    )
    prog_vector = progression.current if progression else None
    if prog_vector is None:
        prog_vector = ProgressionVectorAdvanced(
            knowledge_growth=0.0, problem_solving=0.0, adaptation_rate=0.0,
            efficiency=0.0, strategy_creation=0.0,
        )

    state.total_answers += 1
    state.total_errors += 0.0
    state.average_confidence = (
        (state.average_confidence * (state.total_answers - 1) + 1.0) / state.total_answers
    )
    state.average_doubt = (
        (state.average_doubt * (state.total_answers - 1) + 0.0) / state.total_answers
    )

    route_dict = route.to_dict()
    return {
        "answer": route.answer,
        "confidence": 1.0,
        "doubt": 0.0,
        "learning_event": False,
        "verdict": verdict,
        "num_activated": 0,
        "structured": structured,
        "evaluator": evaluator_output,
        "autonomy": autonomy,
        "progression": prog_vector,
        "exploration_level": 0.0,
        "question_type": "computational",
        "reasoning_conclusion": None,
        "simulation_outcome": None,
        "curiosity_questions": [],
        "interaction_controller": None,
        "language_analysis": None,
        "cre_response_id": "",
        "intent": "COMPUTATIONAL",
        "knowledge_status": "computational",
        "entities": [],
        "related_concepts": [],
        "reasoning_status": "NOT_REQUIRED",
        "response_mode": "computational",
        "response_mode_explanation": route.reason,
        "self_model_confidence": 0.0,
        "knowledge_confidence": 1.0,
        "external_sources": 0,
        "reasoning_required": False,
        "self_reflection": None,
        "consensus": None,
        "fused_knowledge": None,
        "explanation": None,
        "confidence_breakdown": {
            "overall": 1.0, "source": 1.0, "reason": "calcolo deterministico",
        },
        "cognitive_synthesis": None,
        "transparency": None,
        "domain_knowledge": None,
        "knowledge_artifact": None,
        "domain_validation": None,
        "domain_evolution": None,
        "knowledge_level": "computational",
        "resolved_concepts": [],
        "unresolved_terms": [],
        "registered_knowledge_gaps": [],
        "cognitive_reasoning": None,
        "composition": None,
        "query_router": route_dict,
        "query_router_diagnostic": _query_router.diagnostic(route),
    }


def _is_binary(content: str) -> bool:
    return bool(content and sum(1 for c in content if ord(c) > 127 or c == '\x00') > len(content) * 0.3)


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


class ConceptRefOut(BaseModel):
    name: str
    source: str = "query"


class InfoRefOut(BaseModel):
    fact: str
    source: str
    confidence: float


class CognitiveLinkOut(BaseModel):
    concept_a: str
    relation: str
    concept_b: str
    source: str
    confidence: float


class SourceRefOut(BaseModel):
    name: str
    source_type: str
    confidence: float
    excerpt: str


class ValidationReportOut(BaseModel):
    valid: bool
    checks: Dict[str, bool] = {}
    failure_reasons: List[str] = []


class CognitiveCompositionOut(BaseModel):
    response_type: str
    summary: str
    concepts_used: List[ConceptRefOut] = []
    known_information: List[InfoRefOut] = []
    cognitive_links: List[CognitiveLinkOut] = []
    reasoning_explanation: List[str] = []
    confidence_explanation: str = ""
    limitations: List[str] = []
    sources: List[SourceRefOut] = []
    related_questions: List[str] = []
    validation: ValidationReportOut
    raw_answer: str = ""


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
    cre_response_id: str = ""
    intent: str = "GENERAL"
    complexity: float = 0.0
    knowledge_status: str = "unknown"
    entities: List[str] = []
    related_concepts: List[str] = []
    resolved_concepts: List[str] = []
    unresolved_terms: List[str] = []
    registered_knowledge_gaps: Optional[List[str]] = None
    cognitive_reasoning: Optional[Dict[str, Any]] = None
    reasoning_status: str = "NOT_REQUIRED"
    response_mode: str = ""
    response_mode_explanation: str = ""
    self_model_confidence: float = 0.0
    knowledge_confidence: float = 0.0
    external_sources: int = 0
    reasoning_required: bool = False
    self_reflection: Optional[Dict[str, Any]] = None
    consensus: Optional[Dict[str, Any]] = None
    fused_knowledge: Optional[Dict[str, Any]] = None
    explanation: Optional[Dict[str, Any]] = None
    confidence_breakdown: Optional[Dict[str, Any]] = None
    cognitive_synthesis: Optional[Dict[str, Any]] = None
    transparency: Optional[Dict[str, Any]] = None
    composition: Optional[CognitiveCompositionOut] = None
    domain_knowledge: Optional[Dict[str, Any]] = None
    knowledge_artifact: Optional[Dict[str, Any]] = None
    domain_validation: Optional[Dict[str, Any]] = None
    domain_evolution: Optional[Dict[str, Any]] = None
    knowledge_level: str = ""
    query_router: Optional[Dict[str, Any]] = None


# Serialized ask execution would make every /ask wait behind the slowest
# concurrent ask (the only inference path). 2 workers give meaningful
# throughput headroom while keeping engine-state contention low (the runtime
# tick already mutates the engine concurrently with asks). _ask_sync mutates
# shared engine state (memory, engine, curiosity, KG), so executions are
# serialized through a reentrant lock even though the pool has 2 workers.
_ask_executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
_ask_lock = threading.RLock()


def _store_web_knowledge(content: str, embedding: np.ndarray, confidence: float, source: str):
    if _is_binary(content):
        return
    from core.web_ingestion import store_web_knowledge
    store_web_knowledge(content, embedding, confidence, source)


scanner = _sm.scanner
scanner.set_store_callback(_store_web_knowledge)


def bg_persist():
    _sm.persist()


def _persist():
    _sm.persist()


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
    autonomy_out = result["autonomy"]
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
            phase=autonomy_out.phase.value,
            autonomy_level=round(float(autonomy_out.autonomy_level), 4),
            maturity=round(float(autonomy_out.maturity), 4),
            reliability=round(float(autonomy_out.reliability), 4),
            allowed_modules=autonomy_out.allowed_modules,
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
        cre_response_id=result.get("cre_response_id", ""),
        intent=result.get("intent", "GENERAL"),
        complexity=result.get("complexity", 0.0),
        knowledge_status=result.get("knowledge_status", "unknown"),
        entities=result.get("entities", []),
        related_concepts=result.get("related_concepts", []),
        resolved_concepts=result.get("resolved_concepts", []),
        unresolved_terms=result.get("unresolved_terms", []),
        registered_knowledge_gaps=result.get("registered_knowledge_gaps"),
        cognitive_reasoning=result.get("cognitive_reasoning"),
        reasoning_status=result.get("reasoning_status", "NOT_REQUIRED"),
        response_mode=result.get("response_mode", ""),
        response_mode_explanation=result.get("response_mode_explanation", ""),
        self_model_confidence=round(float(result.get("self_model_confidence", 0.0) or 0.0), 4),
        knowledge_confidence=round(float(result.get("knowledge_confidence", 0.0) or 0.0), 4),
        external_sources=int(result.get("external_sources", 0) or 0),
        reasoning_required=bool(result.get("reasoning_required", False)),
        self_reflection=result.get("self_reflection"),
        consensus=result.get("consensus"),
        fused_knowledge=result.get("fused_knowledge"),
        explanation=result.get("explanation"),
        confidence_breakdown=result.get("confidence_breakdown"),
        cognitive_synthesis=result.get("cognitive_synthesis"),
        transparency=result.get("transparency"),
        domain_knowledge=result.get("domain_knowledge"),
        knowledge_artifact=result.get("knowledge_artifact"),
        domain_validation=result.get("domain_validation"),
        domain_evolution=result.get("domain_evolution"),
        knowledge_level=result.get("knowledge_level", ""),
        composition=result.get("composition"),
        query_router=result.get("query_router"),
        timestamp=time.time(),
    )


def _with_ask_lock(func):
    @functools.wraps(func)
    def _ask_locked(q: str, ctx_raw, use_neural_lm: bool) -> dict:
        with _ask_lock:
            return func(q, ctx_raw, use_neural_lm)
    return _ask_locked


@_with_ask_lock
def _ask_sync(q: str, ctx_raw, use_neural_lm: bool) -> dict:
    start_time = time.time()
    state.total_questions += 1

    embedding = engine.embed_text(q)

    cached = _response_cache.get(embedding)
    if cached is not None:
        return cached

    # ── Cognitive Query Router: classificazione preliminare ──
    # Le Computational Query (calcoli, conversioni) vengono eseguite
    # direttamente dal Calculator: non passano da Knowledge Graph, Knowledge
    # Explanation Layer, confidence epistemica o MCRL.
    route = _query_router.route(q)
    if route.category == QueryCategory.COMPUTATIONAL:
        result = _build_computational_result(route)
        _response_cache.put(embedding, result)
        return result
    log.info(
        "Cognitive Query Router: %s (%s)",
        route.category.value, route.matched_pattern,
    )

    # ── Interaction Orchestrator: create ExperienceObject ──
    exp = None
    transparency_report = None
    orchestrator_result = None
    if interaction_orchestrator:
        try:
            exp = interaction_orchestrator.create_experience(
                raw_input=q,
                source_type=SourceType.USER_MESSAGE,
                context={"conversation_context": str(ctx_raw[:6] if ctx_raw else [])},
            )
            orchestrator_result, transparency_report = interaction_orchestrator.process(
                exp=exp,
                engine=engine, memory=memory, ontology=ontology,
                reasoning=reasoning, simulation=simulation,
                meta_cognition=meta_cognition,
                curiosity_engine=curiosity_engine,
                goal_manager=goal_manager, motivation=motivation,
                self_model=self_model, world_model=world_model,
                exploration=exploration, autonomy=autonomy,
                identity=identity, progression=progression,
                evaluator=evaluator, budget=budget,
                user_model=_sm.user_model,
            )
        except Exception as e:
            log.warning(f"InteractionOrchestrator failed: {e}")

    memory_items = memory.retrieve(embedding, top_k=5)
    _publish_event("cognitive.thought", {
        "question": q[:120], "memory_items": len(memory_items),
        "neurons": len(engine.neurons),
    })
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

    engine.process_question(embedding)
    question_type = _detect_question_type(q)
    engine.update_neuron_specializations(question_type, embedding)

    language_analysis = None
    curiosity_questions = []
    try:
        if orchestrator_result and orchestrator_result.get("curiosity_questions"):
            curiosity_questions = [str(q)[:120] for q in orchestrator_result["curiosity_questions"]]
        if not curiosity_questions and exp is not None and getattr(exp, "knowledge_gaps", None):
            curiosity_questions = [str(g)[:120] for g in exp.knowledge_gaps[:2]]
        if not curiosity_questions and curiosity_engine:
            curiosity_engine.identify_knowledge_gaps(embedding, q)
            curiosity_questions = curiosity_engine.generate_internal_questions(embedding, q, max_questions=2)
    except Exception:
        pass

    # ── Cognitive Router: unified pipeline ──
    srv_rejected_all = False
    srv_gap_info = None
    router_result = {}
    try:
        router_result = cognitive_router.process(
            query=q,
            embedding=embedding,
            question_type=question_type,
            memory_items=memory_items,
            conversation_context=str(ctx) if ctx else None,
        )
        srv_report = router_result.get("semantic_relevance_validation")
        srv_gap_info = router_result.get("knowledge_gap")
        if srv_report and srv_report.get("accepted_count", 0) == 0 and srv_report.get("rejected_count", 0) > 0:
            srv_rejected_all = True
        answer = router_result["answer"]
        confidence = router_result.get("confidence",
                    router_result["confidence_breakdown"].get("overall",
                    router_result["confidence_breakdown"].get("source", 0.5)))
        doubt = router_result.get("doubt", 1.0 - confidence)
        knowledge_status = router_result["knowledge_status"]
        source_trace = router_result["source_trace"]
        reasoning_path = router_result["reasoning_path"]
        related_concepts = router_result["related_concepts"]
        uncertainties = router_result["uncertainties"]
        pipeline_trace = router_result["pipeline_trace"]
        response_id = router_result["response_id"]
        intent = router_result.get("intent", "GENERAL")
        entities = router_result.get("entities", [])
        reasoning_status = router_result.get("reasoning_status", "NOT_REQUIRED")
        num_activated = len(getattr(engine, '_last_activated_ids', []))
    except Exception as e:
        log.warning(f"CognitiveRouter failed, falling back: {e}")
        answer = "I'm unable to process this question at the moment."
        confidence = 0.1
        doubt = 0.9
        knowledge_status = "unknown"
        source_trace = []
        reasoning_path = []
        related_concepts = []
        uncertainties = []
        pipeline_trace = None
        response_id = ""
        intent = "GENERAL"
        entities = []
        reasoning_status = "NOT_REQUIRED"
        num_activated = 0

    # ── Self-referential responses must surface memory-based curiosity only ──
    if router_result.get("response_mode") in (
        "self_reflection", "self_evolution", "self_knowledge",
        "domain_knowledge", "knowledge_composition",
    ):
        curiosity_questions = [
            str(q)[:120] for q in router_result.get("curiosity_questions", [])
        ]

    # ── SRV: all documents rejected → structured KnowledgeGap response ──
    if srv_rejected_all and srv_gap_info:
        expected_domain = srv_gap_info.get("expected_domain", "unknown")
        retrieved_domains = srv_gap_info.get("retrieved_domains", ["unknown"])
        gap_reason = srv_gap_info.get("reason", "Documenti non pertinenti alla domanda.")
        answer = (
            f"{gap_reason}\n\n"
            f"Per evitare allucinazioni il ragionamento è stato interrotto.\n"
            f"Si consiglia di ripetere il retrieval vincolando il dominio a '{expected_domain}'."
        )
        confidence = 0.05
        doubt = 0.95
        knowledge_status = "knowledge_gap"
        uncertainties = [gap_reason]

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
                detect_knowledge_state,
                build_refusal_answer,
            )
            acquisition = getattr(_sm, "acquisition", None)
            status_concepts = (
                router_result.get("resolved_concepts")
                or router_result.get("related_concepts")
                or entities
            )
            knowledge_state = detect_knowledge_state(
                router_result=router_result,
                acquisition=acquisition,
                kg=knowledge_graph,
                memory_items=memory_items,
                concepts=[str(c) for c in status_concepts] if status_concepts else None,
                policy=getattr(_sm, "mcrl", None).thresholds()
                if getattr(_sm, "mcrl", None) else None,
                document_provenance=getattr(_sm, "document_provenance", None),
            )
            router_result["knowledge_status_info"] = knowledge_state.to_dict()
            if router_result.get("response_mode") == "no_knowledge":
                topic = (knowledge_state.concepts or entities or ["questo argomento"])[0]
                answer = build_refusal_answer(knowledge_state, topic=str(topic))
                router_result["answer"] = answer
                if knowledge_state.block_reason_text:
                    uncertainties = [knowledge_state.block_reason_text]
        except Exception:
            log.warning("Knowledge explanation build failed", exc_info=True)

    # ── Record SRV metrics to Observatory ──
    try:
        if srv_report:
            domain_matched = True
            if srv_gap_info:
                retrieved = srv_gap_info.get("retrieved_domains", [])
                expected = srv_gap_info.get("expected_domain", "")
                domain_matched = expected in retrieved if retrieved and expected else True
            accepted = srv_report.get("accepted_count", 0)
            rejected = srv_report.get("rejected_count", 0)
            avg_score = srv_report.get("average_score", 0.0)
            event_type = ("validated" if accepted > 0
                          else ("rejected" if rejected > 0 else "validation"))
            observatory.record_event(
                component="semantic_relevance",
                event_type=event_type,
                impact_score=avg_score,
                metadata={
                    "score": avg_score,
                    "accepted_count": accepted,
                    "rejected_count": rejected,
                    "domain_matched": bool(domain_matched),
                    "was_retry": False,
                },
            )
    except Exception:
        pass

    # ── Cognitive cycle: observe every user input (prediction -> error ->
    #    memory -> belief -> revision) so the main flow feeds the loop ──
    try:
        if cognitive_cycle is not None:
            cycle_context = str(ctx) if ctx else ""
            cognitive_cycle.step(
                text=q, source="user", confidence=confidence,
                language="it", context=cycle_context, external=True,
            )
    except Exception:
        pass

    # Compute reasoning/simulation outputs in parallel with other modules
    from concurrent.futures import ThreadPoolExecutor
    _module_executor = ThreadPoolExecutor(max_workers=4)

    futures = {}

    def _run_reasoning():
        try:
            if reasoning:
                premises = [m.content for m in memory_items[:3] if len(m.content) > 10]
                if question_type in ("reasoning", "knowledge"):
                    return reasoning.deduce(premises or [q], q)
                elif question_type == "creativity":
                    return reasoning.analogize(q, "creative scenario")
                else:
                    return reasoning.induce([q])
        except Exception:
            pass
        return None

    def _run_simulation():
        try:
            if simulation and question_type in ("reasoning", "creativity"):
                return simulation.simulate(q)
        except Exception:
            pass
        return None

    def _run_evaluator():
        return evaluator.evaluate_full(embedding, answer, confidence)

    def _run_language_analysis():
        try:
            if language_cognition:
                return language_cognition.understand(q, embedding)
        except Exception:
            pass
        return None

    futures["reasoning"] = _module_executor.submit(_run_reasoning)
    futures["simulation"] = _module_executor.submit(_run_simulation)
    futures["evaluator"] = _module_executor.submit(_run_evaluator)
    futures["language"] = _module_executor.submit(_run_language_analysis)

    try:
        reasoning_output = futures["reasoning"].result()
        simulation_result = futures["simulation"].result()
        evaluator_output = futures["evaluator"].result()
        lang_result = futures["language"].result()
    finally:
        _module_executor.shutdown(wait=False, cancel_futures=True)

    if lang_result is not None:
        language_analysis = lang_result

    error = 1.0 - evaluator_output.consistency
    doubt = evaluator_output.doubt

    verdict = evaluator.get_verdict(confidence, doubt)

    # ── Separation of learning and response: the response path is strictly
    #    read-only for the knowledge memories. Conversation events go to
    #    EpisodicMemory and any learning candidates go to the
    #    CandidateKnowledgeStore through the Knowledge Acquisition Engine;
    #    the assistant answer never becomes knowledge directly (no
    #    self-reinforcement). ──
    acquisition = getattr(_sm, "acquisition", None)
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
        except Exception:
            log.warning("KAE episodic recording failed", exc_info=True)

    _publish_event("memory.stored", {
        "confidence": confidence, "error": error, "memory_size": len(memory.consolidated.items),
    })
    _publish_event("cognitive.learned", {
        "confidence": confidence, "error": error, "question_type": question_type,
    })

    # ── Record interaction through orchestrator ──
    try:
        if interaction_orchestrator and exp is not None:
            interaction_orchestrator.record_interaction(
                exp=exp,
                answer=answer,
                confidence=confidence,
                user_model=_sm.user_model,
            )
    except Exception:
        pass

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

    identity_evolution.update_from_system_state(
        engine, memory, identity, self_model, state, progression, learning,
    )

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
    except Exception:
        pass

    goal_manager.derive_goals_from_experience(
        error=error, doubt=doubt, avg_confidence=state.average_confidence,
        progression_composite=prog_vector.composite(), vocab_size=len(engine.vocab),
    )
    _publish_event("goal.updated", {
        "active_goals": len(goal_manager.goals),
        "completed_goals": len(goal_manager.completed_goals),
    })

    motivation.update_drives(
        error=error, doubt=doubt, avg_confidence=state.average_confidence,
        progression_composite=prog_vector.composite(), curiosity=curiosity_score,
        goal_priority=goal_manager.get_highest_priority_goal().priority if goal_manager.get_highest_priority_goal() else 0.3,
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
    except Exception:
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

    # ── Build Cognitive Response Object ──
    try:
        cre_response = cre.build(
            question=q,
            answer=structured.answer,
            confidence=confidence,
            doubt=doubt,
            structured=structured,
            evaluator_output=evaluator_output,
            engine_state={"neuron_count": len(engine.neurons), "connection_count": sum(len(n.connections) for n in engine.neurons.values()), "total_questions": state.total_questions},
            memory_state={"item_count": len(memory.consolidated.items) + len(memory.ephemeral.items) if hasattr(memory, "consolidated") else 0},
            ontology_state={"version": len(ontology.entities) if hasattr(ontology, "entities") else 0},
            identity_state={"stability": identity.stability},
            progression=prog_vector,
            autonomy=autonomy,
            reasoning_output=reasoning_output,
            simulation_result=simulation_result,
            curiosity_questions=curiosity_questions or [],
            neuron_count=len(engine.neurons),
            connection_count=sum(len(n.connections) for n in engine.neurons.values()),
            concept_count=len(ontology.entities) if hasattr(ontology, "entities") else 0,
            relation_count=len(ontology.relations) if hasattr(ontology, "relations") else 0,
        )
        response_id = cre_response.response_id
    except Exception as e:
        log.warning(f"CRE build failed: {e}")
        response_id = ""

    if confidence is None or (isinstance(confidence, float) and (np.isnan(confidence) or np.isinf(confidence))):
        confidence = 0.05
    if doubt is None or (isinstance(doubt, float) and (np.isnan(doubt) or np.isinf(doubt))):
        doubt = 0.95

    result = {
        "answer": answer,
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
        ),        "simulation_outcome": (
            simulation_result.predicted_outcome[:300] if simulation_result and hasattr(simulation_result, 'predicted_outcome') else None
        ),
        "curiosity_questions": [q[:120] for q in (curiosity_questions or [])],
        "interaction_controller": interaction_decision.to_dict() if interaction_decision else None,
        "language_analysis": language_analysis,
        "cre_response_id": response_id,
        "intent": intent,
        "knowledge_status": knowledge_status,
        "entities": entities,
        "related_concepts": related_concepts,
        "reasoning_status": reasoning_status,
        # ── Pass through new cognitive framework fields ──
        "response_mode": router_result.get("response_mode", ""),
        "response_mode_explanation": router_result.get("response_mode_explanation", ""),
        "self_model_confidence": router_result.get("self_model_confidence", 0.0),
        "knowledge_confidence": router_result.get("knowledge_confidence", 0.0),
        "external_sources": router_result.get("external_sources", 0),
        "reasoning_required": router_result.get("reasoning_required", False),
        "self_reflection": router_result.get("self_reflection"),
        "consensus": router_result.get("consensus"),
        "fused_knowledge": router_result.get("fused_knowledge"),
        "explanation": router_result.get("explanation"),
        "confidence_breakdown": router_result.get("confidence_breakdown"),
        "cognitive_synthesis": router_result.get("cognitive_synthesis"),
        "transparency": transparency_report.to_dict() if transparency_report else None,
        "world_model_feedback": wm_feedback,
        "domain_knowledge": router_result.get("domain_knowledge"),
        "knowledge_artifact": router_result.get("knowledge_artifact"),
        "domain_validation": router_result.get("domain_validation"),
        "domain_evolution": router_result.get("domain_evolution"),
        "knowledge_level": router_result.get("knowledge_level", ""),
        "resolved_concepts": router_result.get("resolved_concepts", []),
        "unresolved_terms": router_result.get("unresolved_terms", []),
        "registered_knowledge_gaps": router_result.get("registered_knowledge_gaps"),
        "cognitive_reasoning": router_result.get("cognitive_reasoning"),
    }

    # ── Cognitive Query Router: diagnostica di classificazione ──
    result["query_router"] = route.to_dict()
    result["query_router_diagnostic"] = _query_router.diagnostic(route)

    # ── Cognitive Response Composer: structured, transparent response ──
    try:
        composition = compose_response(
            router_result=router_result,
            structured=structured,
            query=q,
            question_type=question_type,
            reasoning_conclusion=(
                reasoning_output.conclusion[:300]
                if reasoning_output and hasattr(reasoning_output, 'conclusion') else None
            ),
            curiosity_questions=curiosity_questions or [],
            embed_fn=engine.embed_text,
            policy=getattr(_sm, "mcrl", None).thresholds()
            if getattr(_sm, "mcrl", None) else None,
        )
        result["composition"] = composition.to_dict()
    except Exception as e:
        log.warning(f"ResponseComposer failed: {e}")
        result["composition"] = None

    # ── MCRL: osservazione dello stato reale vs rappresentazione ──
    # L'MCRL registra (stato deterministico, stato comunicato, verdetto
    # evaluator, blocco) per calibrare le proprie soglie di rappresentazione.
    try:
        mcrl = getattr(_sm, "mcrl", None)
        if mcrl is not None:
            status_info = router_result.get("knowledge_status_info") or {}
            comp = result.get("composition") or {}
            mcrl.observe(
                confidence=float(router_result.get("confidence", 0.0) or 0.0),
                real_state=str(status_info.get("state", "absent")),
                claim_state=str(router_result.get("response_mode", "") or "unknown"),
                evaluator_consistency=(
                    float(evaluator_output.consistency)
                    if evaluator_output is not None else None
                ),
                evaluator_doubt=(
                    float(evaluator_output.doubt)
                    if evaluator_output is not None else None
                ),
                blocked=bool(comp.get("validation", {}).get("valid") is False),
                sources=int(status_info.get("sources", 0) or 0),
            )
            _sm.observatory.update_trajectory("mcrl", mcrl.policy_summary())
    except Exception:
        log.warning("MCRL observation failed", exc_info=True)

    _response_cache.put(embedding, result)
    return result
