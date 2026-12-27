from __future__ import annotations

import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.cognitive_transparency import CognitiveTransparency, TransparencyReport
from core.error_handling import log_silent_error
from core.experience_object import (
    EpistemicMetadata,
    EpistemicStatus,
    ExperienceObject,
    InteractionMode,
    SourceType,
)
from core.pipeline.request_context import current_request_context
from core.user_model import InteractionRecord, UserState

log = logging.getLogger("aeon.orchestrator")

_WHAT_IF = re.compile(
    r"\b(cosa|che)\s+(succede|succederebbe|accade|accadrebbe)\s+se\b"
    r"|^\s*e\s+se\b|\bsupponiamo\s+che\b|\bipotizziamo\s+che\b"
    r"|\bwhat\s+if\b|\bwhat\s+would\s+happen\s+if\b",
    re.IGNORECASE,
)
_WHAT_IF_CLAUSE = re.compile(r"\b(?:se|if|che)\b(.*)$", re.IGNORECASE)


def is_what_if(text: str) -> bool:
    return bool(_WHAT_IF.search(text or ""))


class InteractionOrchestrator:
    def __init__(self, embed_fn: Optional[Callable] = None):
        self._embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.transparency = CognitiveTransparency()
        self._history: List[ExperienceObject] = []
        self._max_history = 500
        self._bootstrap_done = False
        self._stores: Optional[Callable[[], Dict[str, Any]]] = None

    def bind_stores(self, stores: Callable[[], Dict[str, Any]]) -> None:
        """Late-bound access to stores built after this object (and rebuilt on reset)."""
        self._stores = stores

    def bootstrap(self, engine=None, memory=None, ontology=None) -> None:
        if self._bootstrap_done:
            return
        self.transparency.snapshot_baseline(engine=engine, memory=memory, ontology=ontology)
        self._bootstrap_done = True
        log.info("InteractionOrchestrator bootstrapped")

    def _classify_epistemic(
        self, text: str, source_type: SourceType, confidence: float
    ) -> Tuple[EpistemicStatus, float, float]:
        if source_type == SourceType.USER_MESSAGE:
            return EpistemicStatus.OBSERVED, 0.7, 0.3
        elif source_type == SourceType.FILE:
            return EpistemicStatus.REPORTED, 0.6, 0.5
        elif source_type == SourceType.WEB_PAGE:
            return EpistemicStatus.REPORTED, 0.4, 0.6

        text_lower = text.lower()
        indicators = {
            EpistemicStatus.OBSERVED: ["vedo", "osservo", "noto", "rilevo", "ecco", "ho qui"],
            EpistemicStatus.REPORTED: ["ho letto", "mi hanno detto", "dicono che", "secondo", "pare che"],
            EpistemicStatus.HYPOTHESIZED: ["forse", "potrebbe", "ipotizzo", "supponiamo", "se"],
            EpistemicStatus.INFERRED: ["quindi", "dunque", "pertanto", "ne consegue", "implica"],
        }
        best_status = EpistemicStatus.UNCERTAIN
        best_score = 0
        for status, patterns in indicators.items():
            score = sum(2 if p in text_lower else 0 for p in patterns)
            if score > best_score:
                best_score = score
                best_status = status

        reliability = 0.5 + (best_score * 0.05)
        temporality = 0.5
        if best_status == EpistemicStatus.OBSERVED:
            reliability = 0.7
        elif best_status == EpistemicStatus.HYPOTHESIZED:
            reliability = 0.3
            temporality = 0.7
        return best_status, min(1.0, reliability), min(1.0, temporality)

    def _extract_entities(self, text: str) -> List[str]:
        entities = []
        words = text.split()
        for i, w in enumerate(words):
            if w and w[0].isupper() and len(w) > 2 and i > 0:
                clean = w.strip(".,!?;:()[]{}'\"")
                if clean and clean not in ("Il", "La", "Le", "Gli", "Un", "Una", "Lo", "L"):
                    entities.append(clean)
        return list(dict.fromkeys(entities))

    def _detect_mode(self, text: str, source_type: SourceType) -> InteractionMode:
        if source_type in (SourceType.FILE, SourceType.WEB_PAGE):
            return InteractionMode.ANALYSIS

        text_lower = text.lower()
        mode_map = {
            InteractionMode.ANALYSIS: ["analizza", "valuta", "esamina", "studia", "confronta"],
            InteractionMode.TEMPORARY: ["temporaneo", "provvisorio", "momento", "non salvare"],
            InteractionMode.PERSISTENT: ["ricorda", "memorizza", "salva", "impara questo"],
            InteractionMode.LEARNING: ["insegnami", "spiegami", "cos'è", "come funziona", "definisci"],
            InteractionMode.RESEARCH: ["cerca", "trova", "ricerca", "approfondisci", "indaga"],
        }
        for mode, patterns in mode_map.items():
            if any(p in text_lower for p in patterns):
                return mode
        return InteractionMode.ANALYSIS

    def _retrieve(self, memory, embedding, top_k: int, caller: str) -> List[Any]:
        """Retrieve, reusing an identical ask already paid for in this request.

        The orchestrator and the router ask the same memory for the same
        embedding; before this helper each paid separately. The key is the
        embedding + top_k + the store's membership signature, so nothing is
        reused when the semantics differ.
        """
        if memory is None:
            return []
        ctx = current_request_context()
        if ctx is None:
            return list(memory.retrieve(embedding, top_k=top_k))
        return list(ctx.retrieve(
            caller, embedding, top_k,
            lambda: memory.retrieve(embedding, top_k=top_k),
            store=memory,
        ))

    def _compute_novelty(self, embedding: np.ndarray, memory_retriever: Optional[Callable],
                         store: Any = None) -> float:
        if memory_retriever is None:
            return 1.0
        try:
            ctx = current_request_context()
            if ctx is not None and store is not None:
                items = ctx.retrieve(
                    "interaction_orchestrator.novelty", embedding, 3,
                    lambda: memory_retriever(embedding, top_k=3),
                    store=store,
                )
            else:
                items = memory_retriever(embedding, top_k=3)
            if not items:
                return 1.0
            max_sim = max(
                float(np.dot(embedding, item.embedding) / (
                    np.linalg.norm(embedding) * np.linalg.norm(item.embedding) + 1e-8
                ))
                for item in items
            )
            return float(np.clip(1.0 - max_sim, 0.05, 0.95))
        except Exception:
            return 0.5

    def create_experience(
        self,
        raw_input: str,
        source_type: SourceType = SourceType.USER_MESSAGE,
        source_name: str = "",
        source_url: str = "",
        context: Optional[Dict[str, Any]] = None,
        mode: Optional[InteractionMode] = None,
    ) -> ExperienceObject:

        embedding = self._embed_fn(raw_input) if self._embed_fn else np.zeros(64)
        detected_mode = mode or self._detect_mode(raw_input, source_type)
        status, reliability, temporality = self._classify_epistemic(raw_input, source_type, confidence=0.5)
        entities = self._extract_entities(raw_input)

        epistemic = EpistemicMetadata(
            source_type=source_type,
            epistemic_status=status,
            reliability=reliability,
            temporality=temporality,
            entities=entities,
            source_name=source_name,
            source_url=source_url,
            metadata={"epistemic_kind": status.to_epistemic_kind().value},
        )

        exp = ExperienceObject(
            raw_input=raw_input,
            embedding=embedding,
            mode=detected_mode,
            epistemic=epistemic,
            context=context or {},
        )
        return exp

    def process(
        self,
        exp: ExperienceObject,
        engine=None,
        memory=None,
        ontology=None,
        reasoning=None,
        simulation=None,
        meta_cognition=None,
        curiosity_engine=None,
        goal_manager=None,
        motivation=None,
        self_model=None,
        world_model=None,
        exploration=None,
        autonomy=None,
        identity=None,
        progression=None,
        evaluator=None,
        budget=None,
        user_model: Optional[UserState] = None,
    ) -> Tuple[Dict[str, Any], TransparencyReport]:
        start_time = time.time()

        novelty = self._compute_novelty(exp.embedding, getattr(memory, 'retrieve', None), store=memory)
        exp.novelty_score = novelty

        if user_model and exp.raw_input:
            user_model.track_interest(exp.raw_input[:100], category=exp.epistemic.domain or "general")
            user_model.add_topic_explored(exp.raw_input[:60])
            user_model.adjust_knowledge(0.01 * (1.0 - novelty))

        result = {}

        if reasoning and hasattr(reasoning, 'deduce'):
            try:
                premises = []
                if memory:
                    premises = [m.content for m in self._retrieve(
                        memory, exp.embedding, 3, "interaction_orchestrator.premises"
                    ) if len(m.content) > 10]
                if exp.mode == InteractionMode.ANALYSIS:
                    reasoning_output = reasoning.deduce(premises or [exp.raw_input], exp.raw_input)
                elif exp.mode == InteractionMode.LEARNING:
                    reasoning_output = reasoning.induce([exp.raw_input])
                else:
                    reasoning_output = reasoning.deduce(premises, exp.raw_input)
                result["reasoning_output"] = reasoning_output
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "internal", exc=exc)

        if curiosity_engine and hasattr(curiosity_engine, 'identify_knowledge_gaps'):
            try:
                gaps = curiosity_engine.identify_knowledge_gaps(exp.embedding, exp.raw_input)
                if gaps:
                    exp.knowledge_gaps = [str(g) for g in gaps[:3]]
                questions = curiosity_engine.generate_internal_questions(exp.embedding, exp.raw_input, max_questions=2)
                if questions:
                    result["curiosity_questions"] = [str(q)[:120] for q in questions]
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "internal", exc=exc)

        if world_model and hasattr(world_model, 'incorporate'):
            try:
                world_model.incorporate(
                    exp.raw_input, exp.embedding,
                    "experience" if exp.epistemic.source_type != SourceType.USER_MESSAGE else "question",
                    exp.epistemic.confidence,
                )
                result["world_updated"] = True
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "internal", exc=exc)

        if goal_manager and hasattr(goal_manager, 'derive_goals_from_experience'):
            try:
                goal_manager.derive_goals_from_experience(
                    error=result.get("error", 0.3),
                    doubt=result.get("doubt", 0.3),
                    avg_confidence=0.7,
                    progression_composite=0.5,
                    vocab_size=100,
                )
                result["goals_updated"] = True
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "internal", exc=exc)

        if exploration and hasattr(exploration, 'should_explore'):
            try:
                if exploration.should_explore(exp.embedding):
                    eqs = exploration.get_exploration_questions(exp.raw_input, exp.embedding, max_questions=2)
                    if eqs:
                        result["exploration_questions"] = eqs
                        exp.knowledge_gaps.extend([str(q)[:80] for q in eqs])
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "internal", exc=exc)

        if exp.epistemic.source_type == SourceType.USER_MESSAGE:
            self._note_question(exp, memory, simulation, meta_cognition, novelty, result)

        exp.processed = True

        latency_ms = (time.time() - start_time) * 1000

        knowledge_gaps = exp.knowledge_gaps[:3]

        report = self.transparency.generate(
            exp=exp,
            engine=engine,
            memory=memory,
            ontology=ontology,
            reasoning_output=result.get("reasoning_output"),
            curiosity_questions=result.get("curiosity_questions"),
            confidence_delta=novelty * 0.1,
            start_time=start_time,
            exploration_triggered=bool(result.get("exploration_questions")),
            knowledge_gaps=knowledge_gaps,
            goals_updated=["Goal derivati dall'esperienza"] if result.get("goals_updated") else [],
            latency_ms=latency_ms,
        )

        self._history.append(exp)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        result["transparency"] = report
        result["experience"] = exp
        result["novelty"] = novelty

        return result, report

    def _note_question(self, exp: ExperienceObject, memory, simulation, meta_cognition,
                       novelty: float, result: Dict[str, Any]) -> None:
        """What every question leaves behind besides the answer.

        Writes only where no answer reads back: working memory, the simulation
        history and the monitor. The route already records the episodic event.
        The formal protocol (P30 ∘ … ∘ P1) runs in the router, where its ethics
        operator can refuse the answer. Semantic memory is written by the KAE projection when a
        fact is consolidated and procedural memory by the router once the answer
        is composed, never here.
        """
        stores = self._stores() if self._stores else {}
        text = exp.raw_input or ""
        try:
            cmc = stores.get("cmc")
            if cmc is not None and text:
                cmc.working_set(text[:500], context=exp.mode.value, confidence=float(exp.epistemic.reliability))
        except Exception as exc:
            log_silent_error("interaction_orchestrator", "question_memory", exc=exc)

        if is_what_if(text):
            try:
                result["simulation"] = self._simulate_what_if(text, simulation, stores)
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "what_if", exc=exc)

        if meta_cognition is not None:
            try:
                self._observe_question(exp, memory, meta_cognition, novelty, result)
            except Exception as exc:
                log_silent_error("interaction_orchestrator", "meta_cognition", exc=exc)

    def _simulate_what_if(self, text: str, simulation, stores: Dict[str, Any]) -> Dict[str, Any]:
        outcome: Dict[str, Any] = {}
        if simulation is not None and hasattr(simulation, "simulate"):
            ctx = current_request_context()
            if ctx is not None:
                # The router's simulation phase may ask the same engine the
                # same scenario in this request; reuse instead of repeating.
                predicted = ctx.simulate(
                    "interaction_orchestrator.what_if", text, {},
                    lambda: simulation.simulate(text),
                    engine=simulation,
                )
                outcome["predicted_outcome"] = predicted.predicted_outcome
            else:
                outcome["predicted_outcome"] = simulation.simulate(text).predicted_outcome
        engine = stores.get("simulation_engine")
        if engine is not None:
            match = _WHAT_IF_CLAUSE.search(text)
            clause = match.group(1) if match else text
            changes = {
                word: "supposed" for word in
                (w.strip(".,;:!?'\"()").lower() for w in clause.split())
                if len(word) > 3
            }
            run = engine.simulate_what_if(text, changes, knowledge_graph=stores.get("knowledge_graph"))
            outcome["what_if_id"] = run.id
            outcome["steps"] = len(run.steps)
        return outcome

    def _observe_question(self, exp: ExperienceObject, memory, monitor, novelty: float,
                          result: Dict[str, Any]) -> None:
        query = np.asarray(exp.embedding, dtype=float)
        norm_q = float(np.linalg.norm(query)) or 1.0

        def cosine(a: np.ndarray, b: np.ndarray) -> float:
            if a.shape != b.shape:
                return 0.0
            return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1e-8))

        items = self._retrieve(
            memory, query, 5, "interaction_orchestrator.observe"
        ) if memory is not None else []
        vectors = [np.asarray(item.embedding, dtype=float) for item in items]
        sims = [cosine(query, v) for v in vectors]
        pairs = [cosine(vectors[i], vectors[j])
                 for i in range(len(vectors)) for j in range(i + 1, len(vectors))]

        population: List[Any] = []
        if memory is not None:
            population = list(memory.ephemeral.get_all()) + list(memory.consolidated.get_all())
        newest_share = None
        if items and population:
            ordered = sorted(float(p.creation_time) for p in population)
            cut = ordered[int(len(ordered) * 0.75)]
            newest_share = sum(1 for it in items if float(it.creation_time) >= cut) / len(items)

        recent = [e for e in self._history[-20:] if getattr(e, "embedding", None) is not None]
        repeat_share = None
        if recent:
            repeat_share = sum(
                1 for e in recent if cosine(query, np.asarray(e.embedding, dtype=float)) >= 0.9
            ) / len(recent)

        output = result.get("reasoning_output")
        reasoning_conf = getattr(output, "confidence", None)
        if reasoning_conf is not None:
            monitor.observe("reasoning", "reasoning_confidence", float(reasoning_conf), detect_bias=False)
        monitor.observe("memory_retrieval", "memory_relevance", max(sims) if sims else 0.0, detect_bias=False)
        monitor.observe("learning", "novelty", float(novelty),
                        context={"query_norm": round(norm_q, 3)}, detect_bias=False)
        monitor.assess_interaction({
            "similarities": sims,
            "sources": [str(it.source) for it in items],
            "confidences": [float(it.confidence) for it in items],
            "pairwise_mean": float(np.mean(pairs)) if pairs else None,
            "newest_share": newest_share,
            "memory_size": len(population),
            "repeat_share": repeat_share,
            "history_size": len(recent),
            "reasoning_confidence": reasoning_conf,
        })

    def record_interaction(
        self,
        exp: ExperienceObject,
        answer: str,
        confidence: float,
        user_model: Optional[UserState] = None,
        feedback: Optional[float] = None,
    ) -> None:
        if not user_model:
            return
        record = InteractionRecord(
            input=exp.raw_input[:200] if exp.raw_input else "",
            intent=exp.mode.value if exp.mode else "analysis",
            context={"source_type": exp.epistemic.source_type.value, "novelty": exp.novelty_score},
            reasoning_used=[exp.mode.value] if exp.mode else [],
            result=answer[:200] if answer else "",
            feedback=feedback,
            confidence=confidence,
        )
        user_model.record_interaction(record)
        if feedback is not None:
            user_model.record_feedback(
                interaction_id=record.id,
                rating=feedback,
                aspect="general",
            )

    def recent_experiences(self, n: int = 10) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._history[-n:]]

    def get_stats(self) -> Dict[str, Any]:
        if not self._history:
            return {"total_interactions": 0}
        return {
            "total_interactions": len(self._history),
            "modes": {
                mode.value: sum(1 for e in self._history if e.mode == mode)
                for mode in InteractionMode
            },
            "source_types": {
                st.value: sum(1 for e in self._history if e.epistemic.source_type == st)
                for st in SourceType
            },
            "avg_novelty": float(np.mean([e.novelty_score for e in self._history]) or 0.0) if self._history else 0,
            "avg_learning_value": 0.0 if not self._history or not [e for e in self._history if e.learning_value > 0] else float(np.mean([e.learning_value for e in self._history if e.learning_value > 0])),
        }
