from __future__ import annotations

import json
import hashlib
import logging
import os
import time
from contextlib import nullcontext
from typing import Any, Dict

import numpy as np

from core.adaptation_memory import AdaptationTracker
from core.attention_mechanism import AttentionMechanism
from core.autonomy_module import AutonomyModule
from core.budget_manager import BudgetManager
from core.coherence_engine import CoherenceEngine
from core.cognitive_engine import CognitiveEngine
from core.communication_api import CommunicationAPI
from core.curiosity_engine import CuriosityEngine
from core.error_evaluator import ErrorEvaluator
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import (
    EvolutionaryMemory,
    KnowledgeItem,
)
from core.ontology_engine import OntologyEngine
from core.procedural_memory import ProceduralMemory
from core.reasoning_engine import ReasoningEngine
from core.simulation_engine import SimulationEngine
from core.meta_cognitive_monitor import MetaCognitiveMonitor
from core.value_system import ValueSystem
from core.goal_generator import GoalGenerator
from core.executive_decision_engine import ExecutiveDecisionEngine
from core.creative_synthesis import CreativeSynthesis
from core.social_cognition import SocialCognition
from core.narrative_identity import NarrativeIdentity
from core.cognitive_economy import CognitiveEconomy
from core.global_workspace import GlobalWorkspace
from core.observatory import AEONObservatory
from core.experience_engine import ExperienceEngine
from core.mcrl import MetaCognitiveRepresentationLayer
from core.exploration_module import ExplorationModule
from core.file_parser import FileInfo, FileParser
from core.goal_manager import GoalManager
from core.identity_module import IdentityModule
from core.knowledge_validation import KnowledgeValidationEngine
from core.learning_engine import LearningEngine, LearningEvent
from core.maturity_engine import MaturityEngine
from core.meta_network import MetaNetwork
from core.motivation_module import MotivationModule
from core.plugin_registry import PluginRegistry
from core.progression_module import ProgressionModule
from core.reasoning_module import ReasoningModule
from core.reflection_module import ReflectionModule
from core.self_model import SelfModel
from core.simulation_module import SimulationModule
from core.stability_engine import StabilityEngine
from core.time_engine import TimeEngine
from core.truth_engine import TruthEngine
from core.web_scanner import ScanResult, ScanSchedule, WebScanner
from core.world_model import WorldModel
from core.conversation_learning import ConversationLearningEngine
from models.neuron import Connection, Neuron, SynapticTrace
from models.state import (
    AEONNeuralState,
    AutonomyPhase,
    CognitiveMaturity,
    ConceptFormationState,
    CoherenceState,
    CuriosityState,
    GoalRecord,
    LanguageState,
    MotivationState,
    OutputQualityMetric,
    ProgressionVector,
    ProgressionVectorAdvanced,
    RealityState,
    ReflectionOutput,
    SelfState,
    StabilityState,
    SystemState,
    WorldEntityState,
)

log = logging.getLogger("aeon")

_BASE_DIR = os.path.dirname(os.path.dirname(__file__))
_SAVE_PATH_ENV = os.environ.get("AEON_STATE_PATH", "").strip()
if _SAVE_PATH_ENV:
    SAVE_PATH = _SAVE_PATH_ENV if os.path.isabs(_SAVE_PATH_ENV) else os.path.join(_BASE_DIR, _SAVE_PATH_ENV)
else:
    SAVE_PATH = os.path.join(_BASE_DIR, "state.json")

# --- Sidecar asset store -----------------------------------------------------
# Heavy payloads (embedding vectors, raw file contents) are persisted OUTSIDE
# the state.json blob into a companion "state_assets/" directory, keyed by a
# stable signature. state.json keeps only lightweight references, so the JSON
# stays small and cheap to rewrite on every full save.
_ASSET_DIR = os.path.join(os.path.dirname(SAVE_PATH), "state_assets")
_last_vocab_sig = None
_saved_file_assets = set()


def _asset_write(name: str, data: Any) -> None:
    path = os.path.join(_ASSET_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, separators=(",", ":"), default=_to_serializable)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _asset_read(name: str, default: Any = None) -> Any:
    try:
        with open(os.path.join(_ASSET_DIR, name), "r") as f:
            return json.load(f)
    except Exception:
        return default


def _asset_exists(name: str) -> bool:
    return os.path.isfile(os.path.join(_ASSET_DIR, name))


def _vocab_signature(vocab: Any) -> Any:
    """Cheap, stable-enough signature of the vocab key set. Only rewriting the
    sidecar when this changes avoids re-serializing ~40MB of embeddings on every
    full save. In-place embedding updates are NOT tracked (rare in practice)."""
    if not vocab:
        return None
    try:
        keys = sorted(vocab.keys())
        return hashlib.md5("|".join(keys).encode()).hexdigest()[:16]
    except Exception:
        return None


def _prune_sidecars(prefix: str, keep: str) -> None:
    """Keep only the current sidecar for a given prefix.

    vocab_*.json sidecars are ~40MB each and every vocab signature change
    previously wrote a new one without ever deleting the old: 10 orphan
    variants (~360MB) had accumulated. Also removes leftover ``.tmp`` files
    from interrupted writes.
    """
    try:
        current = f"{prefix}{keep}.json"
        for name in os.listdir(_ASSET_DIR):
            if not name.startswith(prefix):
                continue
            if name == current:
                continue
            try:
                os.remove(os.path.join(_ASSET_DIR, name))
            except OSError:
                pass
    except OSError:
        pass


def _extract_cognitive_engine(engine: Any) -> Dict:
    global _last_vocab_sig
    vocab = getattr(engine, "vocab", {}) or {}
    sig = _vocab_signature(vocab)
    if sig and sig != _last_vocab_sig:
        _asset_write("vocab_{}.json".format(sig),
                     {t: _to_serializable(v) for t, v in vocab.items()})
        _prune_sidecars("vocab_", keep=sig)
        _last_vocab_sig = sig
    return {
        "n_dims": engine.n_dims,
        "neurons": {nid: _neuron_to_dict(n) for nid, n in engine.neurons.items()},
        "vocab": "asset:vocab:{}".format(sig) if sig else {},
        "evolution_history": engine.evolution_history[-100:],
    }


def _extract_file_parser(file_parser: Any) -> Dict:
    out = {"upload_dir": file_parser.upload_dir, "files": {}}
    global _saved_file_assets
    for fid, info in file_parser.files.items():
        h = getattr(info, "_content_hash", "") or ""
        content = getattr(info, "content", None)
        rec = {
            "id": info.id, "filename": info.filename,
            "original_name": info.original_name, "ext": info.ext,
            "size": info.size, "timestamp": info.timestamp,
            "content_hash": h,
            "pipeline_result": getattr(info, "pipeline_result", None),
        }
        asset_name = "files/{}.json".format(h)
        if h and content is not None and (
                h not in _saved_file_assets or not _asset_exists(asset_name)):
            _asset_write(asset_name, {
                "content": content,
                "chunks": getattr(info, "chunks", []),
                "semantic_report": getattr(info, "semantic_report", None),
            })
            _saved_file_assets.add(h)
        if h and _asset_exists(asset_name):
            rec["content_asset"] = asset_name
        else:
            rec["content"] = content
            rec["chunks"] = getattr(info, "chunks", [])
            rec["semantic_report"] = getattr(info, "semantic_report", None)
        out["files"][fid] = rec
    return out

_dirty_modules: set = set()
_ALL_MODULE_KEYS = [
    "cognitive_engine", "evolutionary_memory", "learning_engine", "meta_network",
    "error_evaluator", "budget_manager", "identity_module", "system_state",
    "web_scanner", "file_parser", "reasoning_module", "simulation_module",
    "autonomy_module", "exploration_module", "progression_module",
    "communication_api", "plugin_registry", "self_model", "goal_manager",
    "world_model", "curiosity_engine", "motivation_module", "reflection_module",
    "knowledge_validation", "time_engine", "experience_engine", "stability_engine",
    "maturity_engine", "coherence_engine", "language_acquisition", "language_state",
    "concept_space", "internal_representation", "multilingual_mapper",
    "semantic_language_engine", "language_evolution_state", "ontology_engine",
    "concept_formation",
    "knowledge_graph", "reasoning_memory", "procedural_memory", "adaptation_tracker",
    "reasoning_engine", "attention_mechanism", "simulation_engine",
    "meta_cognition", "value_system", "goal_generator", "decision_engine",
    "creative_synthesis", "social_cognition", "narrative_identity",
    "cognitive_economy", "global_workspace", "observatory",
    "cognitive_evolution_observatory",
    "cognitive_lineage", "cognitive_bootstrap", "cognitive_capability",
    "conversation_learning",
    "episodic_memory",
    "candidate_knowledge",
    "cmc",
    "lil",
    "cognitive_cycle",
    "knowledge_object_store",
    "mcrl",
    "document_provenance",
    "abstract_reasoning_layer",
    "cognitive_problem_solver",
]
_last_full_save: float = 0.0
_FORCE_SAVE_INTERVAL = 30.0
_module_json_cache: Dict[str, str] = {}


def mark_dirty(module_key: str) -> None:
    _dirty_modules.add(module_key)


def _to_serializable(obj):
    if isinstance(obj, np.ndarray):
        return {"__numpy__": True, "data": obj.tolist()}
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer, np.bool_)):
        return int(obj) if isinstance(obj, np.integer) else bool(obj)
    return obj


def _from_serializable(obj):
    if isinstance(obj, dict) and obj.get("__numpy__"):
        return np.array(obj["data"], dtype=np.float64)
    return obj


def _state_obj_to_dict(obj: Any) -> Optional[Dict[str, Any]]:
    """Serialize a dataclass state object (or None) to a plain dict.

    These state sub-objects (SelfState, GoalRecord, RealityState, ...)
    contain only primitives, so ``asdict`` is JSON-safe once passed
    through ``_to_serializable``.
    """
    if obj is None:
        return None
    import dataclasses

    return dataclasses.asdict(obj, dict_factory=lambda items: {
        k: _to_serializable(v) for k, v in items
    })


def _state_obj_from_dict(cls: Any, data: Any, default: Any = None) -> Any:
    """Rebuild a dataclass state object from a persisted dict (or None).

    Returns ``default`` when ``data`` is empty so that fields absent from
    older state files keep the model's current default value.
    """
    if not data:
        return default
    try:
        return cls(**dict(data))
    except TypeError:
        log.exception("Failed to rebuild %s state from persisted dict", cls.__name__)
        return default


def _neuron_to_dict(n: Neuron) -> Dict:
    return {
        "id": n.id,
        "internal_state": _to_serializable(n.internal_state),
        "representation_vector": _to_serializable(n.representation_vector),
        "local_memory": {
            "recent_activations": n.local_memory.recent_activations[-30:],
            "patterns": n.local_memory.patterns[-30:],
            "concepts": n.local_memory.concepts[-30:],
            "events": n.local_memory.events[-30:],
            "stats": dict(n.local_memory.stats),
        },
        "connections": [
            {
                "target_id": c.target_id,
                "weight": c.weight,
                "created_at": c.created_at,
                "last_activated": c.last_activated,
                "strength": c.strength,
                "reliability": c.reliability,
                "utilization": c.utilization,
                "age": c.age,
                "usage_count": c.usage_count,
                "confidence": c.confidence,
                "plasticity": c.plasticity,
            }
            for c in n.connections
        ],
        "weight": n.weight,
        "confidence": n.confidence,
        "activation_count": n.activation_count,
        "last_activation": n.last_activation,
        "creation_time": n.creation_time,
        "evolutionary_history": [
            {
                "timestamp": t.timestamp,
                "input_signal": t.input_signal,
                "output_signal": t.output_signal,
                "error": t.error,
                "modified": t.modified,
            }
            for t in n.evolutionary_history
        ],
        "local_identity": _to_serializable(n.local_identity),
        "activity_level": n.activity_level,
        "synthetic_history": n.synthetic_history[-50:],
        "energy_state": n.energy_state,
        "sleep_mode": n.sleep_mode,
        "specialization": n.specialization,
        "specialization_profile": dict(n.specialization_profile),
        "reliability": n.reliability,
        "experience_count": n.experience_count,
        "curiosity_score": n.curiosity_score,
        "plasticity": n.plasticity,
        "stability": n.stability,
        "internal_goal": n.internal_goal,
        "local_attention": n.local_attention,
        "cognitive_state": {
            "activation": n.cognitive_state.activation,
            "utility": n.cognitive_state.utility,
            "reliability": n.cognitive_state.reliability,
            "experience": n.cognitive_state.experience,
            "curiosity": n.cognitive_state.curiosity,
            "plasticity": n.cognitive_state.plasticity,
            "memory": n.cognitive_state.memory,
        },
    }


def _neuron_from_dict(d: Dict) -> Neuron:
    from models.neuron import LocalMemory

    internal_state = _from_serializable(d["internal_state"])
    ndim = len(internal_state)

    n = Neuron(
        id=d["id"],
        internal_state=internal_state,
        weight=d["weight"],
        confidence=d["confidence"],
        activation_count=d.get("activation_count", 0),
        last_activation=d.get("last_activation", 0.0),
        creation_time=d.get("creation_time", time.time()),
        specialization=d.get("specialization", "general"),
        reliability=d.get("reliability", 0.5),
        experience_count=d.get("experience_count", 0),
        curiosity_score=d.get("curiosity_score", 0.3),
        activity_level=d.get("activity_level", 0.0),
        energy_state=d.get("energy_state", 1.0),
        sleep_mode=d.get("sleep_mode", "ACTIVE"),
        plasticity=d.get("plasticity", 0.5),
        stability=d.get("stability", 0.5),
    )

    # Representation vector
    if "representation_vector" in d:
        n.representation_vector = _from_serializable(d["representation_vector"])
    else:
        n.representation_vector = internal_state.copy()

    # Local memory
    lm = d.get("local_memory", {})
    n.local_memory = LocalMemory(
        recent_activations=lm.get("recent_activations", [])[-LocalMemory.max_size:],
        patterns=lm.get("patterns", [])[-LocalMemory.max_size:],
        concepts=lm.get("concepts", [])[-LocalMemory.max_size:],
        events=lm.get("events", [])[-LocalMemory.max_size:],
        stats={
            "total_activations": lm.get("stats", {}).get("total_activations", 0.0),
            "avg_activation_strength": lm.get("stats", {}).get("avg_activation_strength", 0.0),
            "novelty_rate": lm.get("stats", {}).get("novelty_rate", 0.0),
            "coherence": lm.get("stats", {}).get("coherence", 0.5),
            "dominant_frequency": lm.get("stats", {}).get("dominant_frequency", 0.0),
        },
    )

    # Connections
    for cd in d.get("connections", []):
        conn = Connection(
            target_id=cd["target_id"],
            weight=cd["weight"],
            created_at=cd.get("created_at", time.time()),
            last_activated=cd.get("last_activated", time.time()),
            strength=cd.get("strength", 1.0),
            reliability=cd.get("reliability", 0.5),
            utilization=cd.get("utilization", 0.0),
            age=cd.get("age", 0.0),
            usage_count=cd.get("usage_count", 0),
            confidence=cd.get("confidence", 0.5),
            plasticity=cd.get("plasticity", 0.5),
        )
        n.connections.append(conn)

    # Traces
    for td in d.get("evolutionary_history", []):
        trace = SynapticTrace(
            timestamp=td["timestamp"],
            input_signal=td.get("input_signal", ""),
            output_signal=td.get("output_signal", ""),
            error=td.get("error", 0.0),
            modified=td.get("modified", False),
        )
        n.evolutionary_history.append(trace)

    # Other fields
    if "local_identity" in d:
        n.local_identity = _from_serializable(d["local_identity"])
    if "synthetic_history" in d:
        n.synthetic_history = d["synthetic_history"][-50:]
    if "internal_goal" in d:
        n.internal_goal = d.get("internal_goal")
    if "local_attention" in d:
        n.local_attention = d.get("local_attention", 0.0)
    if "specialization_profile" in d:
        profile = d["specialization_profile"]
        for k, v in (profile.items() if isinstance(profile, dict) else {}):
            n.specialization_profile[k] = v

    # Cognitive state
    cs = d.get("cognitive_state", {})
    if cs:
        n.cognitive_state.update(
            activation=cs.get("activation", n.activity_level),
            utility=cs.get("utility", 0.0),
            reliability=cs.get("reliability", n.reliability),
            experience=cs.get("experience", min(1.0, n.experience_count / 100.0)),
            curiosity=cs.get("curiosity", n.curiosity_score),
            plasticity=cs.get("plasticity", n.plasticity),
            memory=cs.get("memory", 0.5),
        )

    return n


def _knowledge_to_dict(item: KnowledgeItem) -> Dict:
    return {
        "id": item.id,
        "content": item.content,
        "embedding": _to_serializable(item.embedding),
        "confidence": float(item.confidence),
        "creation_time": item.creation_time,
        "last_access": item.last_access,
        "access_count": int(item.access_count),
        "source": item.source,
        "verified": bool(item.verified),
        "related_ids": item.related_ids,
    }


def _knowledge_from_dict(d: Dict) -> KnowledgeItem:
    return KnowledgeItem(
        id=d["id"],
        content=d["content"],
        embedding=_from_serializable(d["embedding"]),
        confidence=d["confidence"],
        creation_time=d["creation_time"],
        last_access=d["last_access"],
        access_count=d.get("access_count", 0),
        source=d.get("source", "unknown"),
        verified=d.get("verified", False),
        related_ids=d.get("related_ids", []),
    )


_MAX_BACKUPS = 5


def _cleanup_old_backups():
    import glob
    # Match state.json.bak.* AND manually-named backups (state.json.cleanup.bak,
    # state.json.pre_sidecar.bak) that the older ".bak.*" glob never matched.
    backups = sorted(glob.glob(SAVE_PATH + ".bak*"), key=os.path.getmtime)
    while len(backups) > _MAX_BACKUPS:
        try:
            os.remove(backups.pop(0))
        except OSError:
            pass


def _extract_module_data(module_key: str, **kwargs) -> dict | None:
    """Extract serialization data for a single module key."""
    engine = kwargs.get("engine")
    memory = kwargs.get("memory")
    learning = kwargs.get("learning")
    meta = kwargs.get("meta")
    evaluator = kwargs.get("evaluator")
    budget = kwargs.get("budget")
    identity = kwargs.get("identity")
    state_obj = kwargs.get("state")
    scanner = kwargs.get("scanner")
    file_parser = kwargs.get("file_parser")
    reasoning = kwargs.get("reasoning")
    simulation = kwargs.get("simulation")
    autonomy = kwargs.get("autonomy")
    exploration = kwargs.get("exploration")
    progression = kwargs.get("progression")
    communication = kwargs.get("communication")
    plugins = kwargs.get("plugins")
    self_model = kwargs.get("self_model")
    goal_manager = kwargs.get("goal_manager")
    world_model = kwargs.get("world_model")
    curiosity_engine = kwargs.get("curiosity_engine")
    motivation = kwargs.get("motivation")
    reflection = kwargs.get("reflection")
    knowledge_validation = kwargs.get("knowledge_validation")
    time_engine = kwargs.get("time_engine")
    experience_engine = kwargs.get("experience_engine")
    stability_engine = kwargs.get("stability_engine")
    maturity_engine = kwargs.get("maturity_engine")
    coherence_engine = kwargs.get("coherence_engine")
    language_acquisition = kwargs.get("language_acquisition")
    language_state = kwargs.get("language_state")
    concept_space = kwargs.get("concept_space")
    internal_representation = kwargs.get("internal_representation")
    multilingual_mapper = kwargs.get("multilingual_mapper")
    semantic_language_engine = kwargs.get("semantic_language_engine")
    language_evolution_state = kwargs.get("language_evolution_state")
    ontology = kwargs.get("ontology")
    concept_formation = kwargs.get("concept_formation")
    knowledge_graph = kwargs.get("knowledge_graph")
    reasoning_memory = kwargs.get("reasoning_memory")
    procedural_memory = kwargs.get("procedural_memory")
    adaptation_tracker = kwargs.get("adaptation_tracker")
    reasoning_engine = kwargs.get("reasoning_engine")
    attention = kwargs.get("attention")
    simulation_engine = kwargs.get("simulation_engine")
    meta_cognition = kwargs.get("meta_cognition")
    value_system = kwargs.get("value_system")
    goal_generator = kwargs.get("goal_generator")
    decision_engine = kwargs.get("decision_engine")
    creative_synthesis = kwargs.get("creative_synthesis")
    social_cognition = kwargs.get("social_cognition")
    narrative_identity = kwargs.get("narrative_identity")
    cognitive_economy = kwargs.get("cognitive_economy")
    global_workspace = kwargs.get("global_workspace")
    observatory = kwargs.get("observatory")
    cognitive_evolution_observatory = kwargs.get("cognitive_evolution_observatory")
    lineage = kwargs.get("lineage")
    bootstrap = kwargs.get("bootstrap")
    capability = kwargs.get("capability")
    conversation_learning = kwargs.get("conversation_learning")
    episodic_memory = kwargs.get("episodic_memory")
    candidate_store = kwargs.get("candidate_store")
    cmc = kwargs.get("cmc")
    lil_interface = kwargs.get("lil_interface")
    cognitive_cycle = kwargs.get("cognitive_cycle")
    knowledge_object_store = kwargs.get("knowledge_object_store")
    mcrl = kwargs.get("mcrl")
    document_provenance = kwargs.get("document_provenance")
    abstract_reasoning_layer = kwargs.get("abstract_reasoning_layer")
    cognitive_problem_solver = kwargs.get("cognitive_problem_solver")

    extractors = {
        "cognitive_engine": lambda: _extract_cognitive_engine(engine),
        "evolutionary_memory": lambda: {
            "ephemeral": [_knowledge_to_dict(item) for item in memory.ephemeral.items[-50:]],
            "ephemeral_hypotheses": [_knowledge_to_dict(item) for item in memory.ephemeral.hypotheses[-20:]],
            "ephemeral_max_size": memory.ephemeral.max_size,
            "consolidated": {iid: _knowledge_to_dict(item) for iid, item in memory.consolidated.items.items()},
            "consolidated_relations": {
                f"{k[0]}||{k[1]}": v for k, v in memory.consolidated.relations.items()
            },
            "identity": {
                "identity_vector": _to_serializable(memory.identity.identity_vector),
                "principles": memory.identity.principles,
                "history": memory.identity.history[-50:],
                "stable_strategies": memory.identity.stable_strategies,
            },
            "historical_records": memory.historical.records[-200:],
        },
        "learning_engine": lambda: {
            "events": [
                {"type": e.type, "description": e.description, "impact": e.impact, "timestamp": e.timestamp}
                for e in learning.events[-50:]
            ],
            "learning_rate": learning.learning_rate,
            "curiosity_factor": learning.curiosity_factor,
        },
        "meta_network": lambda: {
            "change_history": meta.change_history[-50:],
            "change_threshold": meta.change_threshold,
            "last_change": meta.last_change,
            "cooldown_period": meta.cooldown_period,
            "module_change_history": {
                mod: history[-20:] for mod, history in meta.module_change_history.items()
            },
        },
        "error_evaluator": lambda: {
            "error_history": evaluator.error_history[-50:],
            "doubt_history": evaluator.doubt_history[-50:],
            "feedback_log": evaluator.feedback_log[-50:],
        },
        "budget_manager": lambda: {
            "total_budget": budget.total_budget,
            "available": budget.available,
            "allocation_history": budget.allocation_history[-50:],
            "recovery_rate": budget.recovery_rate,
            "resource_usage": budget.resource_usage,
        },
        "identity_module": lambda: {
            "identity_vector": _to_serializable(identity.identity_vector),
            "stability": identity.stability,
            "mutation_rate": identity.mutation_rate,
            "critical_mutation_rate": identity.critical_mutation_rate,
            "history": identity.history[-50:],
            "creation_time": identity.creation_time,
            "preferences": identity.preferences,
            "strategies": identity.strategies[-20:],
            "values": identity.values,
        },
        "system_state": lambda: {
            "alive": state_obj.alive,
            "total_questions": state_obj.total_questions,
            "total_answers": state_obj.total_answers,
            "total_errors": state_obj.total_errors,
            "average_confidence": state_obj.average_confidence,
            "average_doubt": state_obj.average_doubt,
            "change_rate": state_obj.change_rate,
            "computational_budget": state_obj.computational_budget,
            "identity_stability": state_obj.identity_stability,
            "neuron_count": state_obj.neuron_count,
            "connection_count": state_obj.connection_count,
            "last_evolution": state_obj.last_evolution,
            "creation_time": state_obj.creation_time,
            "output_quality_history": [
                {
                    "timestamp": m.timestamp, "question_hash": m.question_hash,
                    "response_length": m.response_length, "confidence_score": m.confidence_score,
                    "doubt_score": m.doubt_score, "num_neurons_activated": m.num_neurons_activated,
                    "num_sources_used": m.num_sources_used, "user_satisfaction": m.user_satisfaction,
                    "hallucination_flag": m.hallucination_flag, "response_time_ms": m.response_time_ms,
                }
                for m in state_obj.output_quality_history[-200:]
            ],
            "autonomy_phase": state_obj.autonomy_phase.value,
            "autonomy_level": state_obj.autonomy_level,
            "exploration_level": state_obj.exploration_level,
            "total_reasoning_ops": state_obj.total_reasoning_ops,
            "total_simulations": state_obj.total_simulations,
            "progression": _state_obj_to_dict(state_obj.progression),
            "progression_advanced": _state_obj_to_dict(state_obj.progression_advanced),
            "self_state": _state_obj_to_dict(state_obj.self_state),
            "goal_state": _state_obj_to_dict(state_obj.goal_state),
            "world_state": _state_obj_to_dict(state_obj.world_state),
            "curiosity_state": _state_obj_to_dict(state_obj.curiosity_state),
            "motivation_state": _state_obj_to_dict(state_obj.motivation_state),
            "reflection_output": _state_obj_to_dict(state_obj.reflection_output),
            "autonomy_phase_reflective": state_obj.autonomy_phase_reflective,
            "cognitive_maturity": _state_obj_to_dict(state_obj.cognitive_maturity),
            "stability": _state_obj_to_dict(state_obj.stability),
            "coherence": _state_obj_to_dict(state_obj.coherence),
            "total_experiences": state_obj.total_experiences,
            "validated_knowledge_count": state_obj.validated_knowledge_count,
            "active_contradictions": state_obj.active_contradictions,
            "knowledge_nodes": state_obj.knowledge_nodes,
            "total_concepts_formed": state_obj.total_concepts_formed,
            "concept_formation_state": _state_obj_to_dict(state_obj.concept_formation_state),
            "reality_state": _state_obj_to_dict(state_obj.reality_state),
            "neural_substrate": _state_obj_to_dict(state_obj.neural_substrate),
        },
        "web_scanner": lambda: {
            "scan_history": [
                {
                    "id": r.id, "query": r.query, "country": r.country,
                    "sources": r.sources, "articles": r.articles,
                    "confidence": r.confidence, "error": r.error,
                    "memory_items_created": r.memory_items_created,
                    "timestamp": r.timestamp, "duration_ms": r.duration_ms,
                }
                for r in scanner.scan_history[-50:]
            ],
            "custom_urls": scanner.custom_urls,
            "topics": scanner.topics,
            "schedule": (
                {
                    "interval_seconds": scanner.schedule.interval_seconds,
                    "countries": scanner.schedule.countries,
                    "queries": scanner.schedule.queries,
                    "custom_urls": scanner.schedule.custom_urls,
                    "active": scanner.schedule.active,
                    "last_scan": scanner.schedule.last_scan,
                    "next_scan": scanner.schedule.next_scan,
                    "total_scans": scanner.schedule.total_scans,
                }
                if scanner.schedule else None
            ),
        },
        "file_parser": lambda: _extract_file_parser(file_parser),
        "reasoning_module": lambda: {
            "total_operations": reasoning.total_operations,
            "reasoning_history": [
                {"reasoning_type": r.reasoning_type, "conclusion": r.conclusion[:200],
                 "confidence": r.confidence, "premises": r.premises[:3]}
                for r in reasoning.reasoning_history[-30:]
            ],
        },
        "simulation_module": lambda: {
            "total_simulations": simulation.total_simulations,
            "simulation_history": [
                {"hypothesis": r.hypothesis[:100], "confidence": r.confidence,
                 "estimated_impact": r.estimated_impact, "risk_score": r.risk_score}
                for r in simulation.simulation_history[-30:]
            ],
        },
        "autonomy_module": lambda: {
            "phase": autonomy.phase.value,
            "autonomy_level": autonomy.autonomy_level,
            "maturity": autonomy.maturity,
            "reliability": autonomy.reliability,
            "allowed_modules": autonomy.allowed_modules,
            "phase_history": autonomy.phase_history[-20:],
            "creation_time": autonomy.creation_time,
        },
        "exploration_module": lambda: {
            "exploration_level": exploration.exploration_level,
            "curiosity_factor": exploration.curiosity_factor,
            "base_exploration": exploration.base_exploration,
            "discovered_topics": exploration.discovered_topics[-50:],
            "total_explorations": exploration.total_explorations,
        },
        "progression_module": lambda: {
            "current_knowledge_growth": progression.current.knowledge_growth,
            "current_problem_solving": progression.current.problem_solving,
            "current_adaptation_rate": progression.current.adaptation_rate,
            "current_efficiency": progression.current.efficiency,
            "current_strategy_creation": progression.current.strategy_creation,
            "current_identity_development": progression.current.identity_development,
            "current_creativity": progression.current.creativity,
            "history": [
                {"knowledge_growth": v.knowledge_growth, "problem_solving": v.problem_solving,
                 "adaptation_rate": v.adaptation_rate, "efficiency": v.efficiency,
                 "strategy_creation": v.strategy_creation,
                 "identity_development": v.identity_development, "creativity": v.creativity,
                 "timestamp": v.timestamp}
                for v in progression.history[-50:]
            ],
            "creation_time": progression.creation_time,
        },
        "communication_api": lambda: {
            "known_entities": {
                eid: info for eid, info in list(communication.known_entities.items())[:20]
            },
            "total_messages_sent": communication.total_messages_sent,
            "total_messages_received": communication.total_messages_received,
            "outbox": [
                {"message_id": m.message_id, "message_type": m.message_type,
                 "receiver_id": m.receiver_id, "content": m.content[:100],
                 "confidence": m.confidence, "timestamp": m.timestamp}
                for m in communication.outbox[-20:]
            ],
            "inbox": [
                {"message_id": m.message_id, "message_type": m.message_type,
                 "sender_id": m.sender_id, "content": m.content[:100],
                 "confidence": m.confidence, "timestamp": m.timestamp}
                for m in communication.inbox[-20:]
            ],
        },
        "plugin_registry": lambda: {
            "enabled_plugins": plugins._enabled_plugins,
            "plugin_metadata": plugins._plugin_metadata,
        },
        "self_model": lambda: {
            "capabilities": self_model.capabilities if self_model else {},
            "limits": self_model.limits if self_model else {},
            "transformation_history": self_model.transformation_history[-50:] if self_model else [],
            "creation_time": self_model.creation_time if self_model else time.time(),
        } if self_model else {},
        "goal_manager": lambda: {
            "goals": [
                {"id": g.id, "goal_type": g.goal_type, "description": g.description,
                 "priority": g.priority, "progress": g.progress, "source": g.source,
                 "created_at": g.created_at, "completed_at": g.completed_at, "active": g.active}
                for g in (goal_manager.goals if goal_manager else [])
            ],
            "completed_goals": [
                {"id": g.id, "goal_type": g.goal_type, "description": g.description,
                 "priority": g.priority, "progress": g.progress, "source": g.source,
                 "created_at": g.created_at, "completed_at": g.completed_at}
                for g in (goal_manager.completed_goals if goal_manager else [])
            ][-50:],
        } if goal_manager else {},
        "world_model": lambda: {
            "entities": {
                name: {"name": e.name, "entity_type": e.entity_type, "description": e.description,
                       "source": e.source, "reliability": e.reliability,
                       "confirmation_level": e.confirmation_level,
                       "observations": e.observations[-20:],
                       "relations": dict(e.relations),
                       "created_at": e.created_at, "last_updated": e.last_updated}
                for name, e in (world_model.entities if world_model else {}).items()
            },
            "hypotheses": world_model.hypotheses[-30:] if world_model else [],
            "event_log": world_model.event_log[-50:] if world_model else [],
            "creation_time": world_model.creation_time if world_model else time.time(),
        } if world_model else {},
        "curiosity_engine": lambda: {
            "curiosity_score": curiosity_engine.curiosity_score if curiosity_engine else 0.3,
            "internal_questions": curiosity_engine.internal_questions[-30:] if curiosity_engine else [],
            "knowledge_gaps": curiosity_engine.knowledge_gaps[-30:] if curiosity_engine else [],
            "cognitive_experiments": curiosity_engine.cognitive_experiments[-20:] if curiosity_engine else [],
            "total_questions_generated": curiosity_engine.total_questions_generated if curiosity_engine else 0,
        } if curiosity_engine else {},
        "motivation_module": lambda: {
            "drives": motivation.drives if motivation else {},
            "decision_history": motivation.decision_history[-30:] if motivation else [],
            "creation_time": motivation.creation_time if motivation else time.time(),
        } if motivation else {},
        "reflection_module": lambda: {
            "reflection_history": reflection.reflection_history[-30:] if reflection else [],
            "cycle_count": reflection.cycle_count if reflection else 0,
            "insights": reflection.insights[-30:] if reflection else [],
        } if reflection else {},
        "knowledge_validation": lambda: {
            "contradictions": knowledge_validation.contradictions[-30:] if knowledge_validation else [],
            "validation_history": knowledge_validation.validation_history[-30:] if knowledge_validation else [],
        } if knowledge_validation else {},
        "time_engine": lambda: {
            "global_time": time_engine.global_time if time_engine else time.time(),
        } if time_engine else {},
        "experience_engine": lambda: {
            "experiences": [
                {"event": e.event, "context": e.context, "decision": e.decision,
                 "result": e.result, "evaluation": e.evaluation, "timestamp": e.timestamp,
                 "experience_id": e.experience_id}
                for e in (experience_engine.experiences[-50:] if experience_engine else [])
            ],
        } if experience_engine else {},
        "stability_engine": lambda: {
            "stability": stability_engine.stability.stability if stability_engine else 1.0,
            "recent_changes": stability_engine.stability.recent_changes if stability_engine else 0,
            "change_log": stability_engine.change_log[-30:] if stability_engine else [],
        } if stability_engine else {},
        "maturity_engine": lambda: {
            "history": maturity_engine.history[-50:] if maturity_engine else [],
        } if maturity_engine else {},
        "coherence_engine": lambda: {
            "history": coherence_engine.history[-50:] if coherence_engine else [],
        } if coherence_engine else {},
        "ontology_engine": lambda: _ontology_to_dict(ontology) if ontology else {},
        "language_evolution_state": lambda: language_evolution_state.to_dict() if language_evolution_state else {},
        "concept_formation": lambda: _concept_formation_to_dict(concept_formation) if concept_formation else {},
        "knowledge_graph": lambda: _kg_to_dict(knowledge_graph) if knowledge_graph else {},
        "reasoning_memory": lambda: reasoning_memory.to_dict() if reasoning_memory else {},
        "procedural_memory": lambda: _pm_to_dict(procedural_memory) if procedural_memory else {},
        "adaptation_tracker": lambda: _at_to_dict(adaptation_tracker) if adaptation_tracker else {},
        "reasoning_engine": lambda: _re_to_dict(reasoning_engine) if reasoning_engine else {},
        "attention_mechanism": lambda: _attn_to_dict(attention) if attention else {},
        "simulation_engine": lambda: _se_to_dict(simulation_engine) if simulation_engine else {},
        "meta_cognition": lambda: meta_cognition.get_state() if meta_cognition else {},
        "value_system": lambda: value_system.get_state() if value_system else {},
        "goal_generator": lambda: goal_generator.get_state() if goal_generator else {},
        "decision_engine": lambda: decision_engine.get_state() if decision_engine else {},
        "creative_synthesis": lambda: creative_synthesis.get_state() if creative_synthesis else {},
        "social_cognition": lambda: social_cognition.get_state() if social_cognition else {},
        "narrative_identity": lambda: narrative_identity.get_state() if narrative_identity else {},
        "cognitive_economy": lambda: cognitive_economy.get_state() if cognitive_economy else {},
        "global_workspace": lambda: global_workspace.get_state() if global_workspace else {},
        "observatory": lambda: observatory.get_state() if observatory else {},
        "cognitive_evolution_observatory": lambda: (
            cognitive_evolution_observatory.get_state()
            if cognitive_evolution_observatory else {}
        ),
        "conversation_learning": lambda: conversation_learning.persist() if conversation_learning else {},
        "episodic_memory": lambda: episodic_memory.to_dict() if episodic_memory else {},
        "candidate_knowledge": lambda: candidate_store.to_dict() if candidate_store else {},
        "cmc": lambda: cmc.persist() if cmc else {},
        "lil": lambda: lil_interface.persist() if lil_interface else {},
        "cognitive_cycle": lambda: cognitive_cycle.persist() if cognitive_cycle else {},
        "knowledge_object_store": lambda: {
            "objects": [o.to_dict() for o in knowledge_object_store.list()],
        } if knowledge_object_store else {},
        "mcrl": lambda: mcrl.to_dict() if mcrl else {},
        "document_provenance": lambda: document_provenance.to_dict()
        if document_provenance else {},
        "abstract_reasoning_layer": lambda: abstract_reasoning_layer.to_dict()
        if abstract_reasoning_layer else {},
        "cognitive_problem_solver": lambda: cognitive_problem_solver.to_dict()
        if cognitive_problem_solver else {},
    }

    extractor = extractors.get(module_key)
    if not extractor:
        return None
    try:
        return extractor()
    except Exception:
        log.exception("Failed to extract module %s", module_key)
        return None


def _atomic_write(payload: str, path: str) -> None:
    """Write ``payload`` atomically to ``path``.

    The temporary file is unique per process so that multiple uvicorn
    workers writing to the same state file never interleave; ``os.replace``
    keeps the final swap atomic.
    """
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _save_incremental(kwargs: dict) -> None:
    """Save only dirty modules by caching serialized JSON per module."""
    global _last_full_save

    now = time.time()
    is_full_save = (
        not _dirty_modules
        or (now - _last_full_save) >= _FORCE_SAVE_INTERVAL
        or not os.path.exists(SAVE_PATH)
    )

    if is_full_save:
        _dirty_modules.update(_ALL_MODULE_KEYS)

    if not _dirty_modules:
        return

    try:
        for key in list(_dirty_modules):
            data = _extract_module_data(key, **kwargs)
            if data is not None:
                _module_json_cache[key] = json.dumps(
                    data, separators=(",", ":"), default=_to_serializable
                )

        _dirty_modules.clear()

        parts = []
        for key in _ALL_MODULE_KEYS:
            cached = _module_json_cache.get(key)
            if cached is not None:
                parts.append(f'"{key}":{cached}')

        full_json = "{" + ",".join(parts) + "}"

        # Every incremental save is written durably to disk: the JSON is
        # cheaply reassembled from the per-module cache, and relying on an
        # in-memory cache would silently drop state on a crash.
        _atomic_write(full_json, SAVE_PATH)
        _cleanup_old_backups()
        _last_full_save = now

    except Exception:
        log.exception("Incremental save failed")


def save_state(
    engine: CognitiveEngine,
    memory: EvolutionaryMemory,
    learning: LearningEngine,
    meta: MetaNetwork,
    evaluator: ErrorEvaluator,
    budget: BudgetManager,
    identity: IdentityModule,
    state: SystemState,
    scanner: WebScanner,
    file_parser: FileParser,
    reasoning: ReasoningModule,
    simulation: SimulationModule,
    autonomy: AutonomyModule,
    exploration: ExplorationModule,
    progression: ProgressionModule,
    communication: CommunicationAPI,
    plugins: PluginRegistry,
    self_model: SelfModel | None = None,
    goal_manager: GoalManager | None = None,
    world_model: WorldModel | None = None,
    curiosity_engine: CuriosityEngine | None = None,
    motivation: MotivationModule | None = None,
    reflection: ReflectionModule | None = None,
    knowledge_validation: KnowledgeValidationEngine | None = None,
    time_engine: TimeEngine | None = None,
    experience_engine: ExperienceEngine | None = None,
    stability_engine: StabilityEngine | None = None,
    maturity_engine: MaturityEngine | None = None,
    truth_engine: TruthEngine | None = None,
    coherence_engine: "CoherenceEngine" | None = None,
    language_acquisition: "LanguageAcquisitionEngine" | None = None,
    language_state: "LanguageState" | None = None,
    concept_space: "ConceptSpace" | None = None,
    internal_representation: "InternalRepresentationEngine" | None = None,
    multilingual_mapper: "MultilingualMapper" | None = None,
    semantic_language_engine: "SemanticLanguageEngine" | None = None,
    language_evolution_state: "LanguageEvolutionState" | None = None,
    ontology: "OntologyEngine" | None = None,
    concept_formation: "ConceptFormationEngine" | None = None,
    knowledge_graph: "EnhancedKnowledgeGraph" | None = None,
    reasoning_memory: Any | None = None,
    procedural_memory: "ProceduralMemory" | None = None,
    adaptation_tracker: "AdaptationTracker" | None = None,
    reasoning_engine: "ReasoningEngine" | None = None,
    attention: "AttentionMechanism" | None = None,
    simulation_engine: "SimulationEngine" | None = None,
    meta_cognition: "MetaCognitiveMonitor" | None = None,
    value_system: "ValueSystem" | None = None,
    goal_generator: "GoalGenerator" | None = None,
    decision_engine: "ExecutiveDecisionEngine" | None = None,
    creative_synthesis: "CreativeSynthesis" | None = None,
    social_cognition: "SocialCognition" | None = None,
    narrative_identity: "NarrativeIdentity" | None = None,
    cognitive_economy: "CognitiveEconomy" | None = None,
    global_workspace: "GlobalWorkspace" | None = None,
    observatory: "AEONObservatory" | None = None,
    cognitive_evolution_observatory: Any | None = None,
    lineage: "SnapshotLineageEngine" | None = None,
    bootstrap: "CognitiveBootstrapEngine" | None = None,
    capability: "CognitiveCapabilityEngine" | None = None,
    conversation_learning: "ConversationLearningEngine" | None = None,
    episodic_memory: Any | None = None,
    candidate_store: Any | None = None,
    cmc: "CognitiveMemoryController" | None = None,
    lil_interface: "LILInterface" | None = None,
    cognitive_cycle: "CognitiveCycle" | None = None,
    knowledge_object_store: Any | None = None,
    mcrl: "MetaCognitiveRepresentationLayer" | None = None,
    document_provenance: Any | None = None,
    abstract_reasoning_layer: Any | None = None,
    cognitive_problem_solver: Any | None = None,
) -> None:
    try:
        kwargs = dict(
            engine=engine, memory=memory, learning=learning, meta=meta,
            evaluator=evaluator, budget=budget, identity=identity, state=state,
            scanner=scanner, file_parser=file_parser, reasoning=reasoning,
            simulation=simulation, autonomy=autonomy, exploration=exploration,
            progression=progression, communication=communication, plugins=plugins,
            self_model=self_model, goal_manager=goal_manager, world_model=world_model,
            curiosity_engine=curiosity_engine, motivation=motivation,
            reflection=reflection, knowledge_validation=knowledge_validation,
            time_engine=time_engine, experience_engine=experience_engine,
            stability_engine=stability_engine, maturity_engine=maturity_engine,
            truth_engine=truth_engine, coherence_engine=coherence_engine,
            language_acquisition=language_acquisition, language_state=language_state,
            concept_space=concept_space, internal_representation=internal_representation,
            multilingual_mapper=multilingual_mapper,
            semantic_language_engine=semantic_language_engine,
            language_evolution_state=language_evolution_state,
            ontology=ontology, concept_formation=concept_formation,
            knowledge_graph=knowledge_graph, reasoning_memory=reasoning_memory,
            procedural_memory=procedural_memory,
            adaptation_tracker=adaptation_tracker,
            reasoning_engine=reasoning_engine, attention=attention,
            simulation_engine=simulation_engine, meta_cognition=meta_cognition,
            value_system=value_system, goal_generator=goal_generator,
            decision_engine=decision_engine, creative_synthesis=creative_synthesis,
            social_cognition=social_cognition, narrative_identity=narrative_identity,
            cognitive_economy=cognitive_economy, global_workspace=global_workspace,
            observatory=observatory,
            cognitive_evolution_observatory=cognitive_evolution_observatory,
            lineage=lineage, bootstrap=bootstrap,
            capability=capability, conversation_learning=conversation_learning,
            episodic_memory=episodic_memory, candidate_store=candidate_store,
            cmc=cmc, lil_interface=lil_interface,
            cognitive_cycle=cognitive_cycle,
            knowledge_object_store=knowledge_object_store,
            mcrl=mcrl,
            document_provenance=document_provenance,
            abstract_reasoning_layer=abstract_reasoning_layer,
            cognitive_problem_solver=cognitive_problem_solver,
        )
        _save_incremental(kwargs)
    except Exception:
        log.exception("Save failed")


def _ontology_to_dict(ontology: "OntologyEngine") -> Dict:
    nodes = []
    for n in ontology.nodes.values():
        nodes.append({
            "id": n.id, "name": n.name, "node_type": n.node_type,
            "kind": n.kind, "embedding": _to_serializable(n.embedding),
            "description": n.description, "confidence": n.confidence,
            "source": n.source, "created_at": n.created_at,
            "version": n.version, "properties": n.properties,
            "history": n.history[-10:],
            "aliases": n.aliases,
        })
    relations = []
    for r in ontology.relations.values():
        relations.append({
            "id": r.id, "source_id": r.source_id, "target_id": r.target_id,
            "relation_type": r.relation_type, "weight": r.weight,
            "confidence": r.confidence, "source": r.source,
            "evidence": r.evidence, "created_at": r.created_at,
            "properties": r.properties,
        })
    return {"nodes": nodes, "relations": relations}


def _concept_formation_to_dict(cf) -> Dict:
    return {
        "concepts": [
            {
                "id": c.id,
                "label": c.label,
                "embedding": _to_serializable(c.embedding),
                "properties": c.properties,
                "relations": c.relations,
                "origin_events": c.origin_events,
                "confidence": c.confidence,
                "stability": c.stability,
                "age": c.age,
                "language_labels": c.language_labels,
                "historical_versions": c.historical_versions,
                "formed_at": c.formed_at,
                "last_updated": c.last_updated,
                "experience_count": c.experience_count,
                "category_id": c.category_id,
                "parent_concept_id": c.parent_concept_id,
                "is_emergent": c.is_emergent,
                "linguistic_name": c.linguistic_name,
                "decay_rate": c.decay_rate,
            }
            for c in cf.concepts.values()
        ],
        "total_formations": cf._total_formations,
        "total_emergent": cf._total_emergent,
        "contradictions_resolved": cf._contradictions_resolved,
        "concept_history": cf._concept_history[-50:],
    }


def _kg_to_dict(kg: "EnhancedKnowledgeGraph") -> Dict:
    nodes = []
    for n in kg.nodes.values():
        nodes.append({
            "id": n.id, "label": n.label, "node_type": n.node_type,
            "embedding": _to_serializable(n.embedding),
            "description": n.description, "confidence": n.confidence,
            "source": n.source, "created_at": n.created_at,
            "updated_at": n.updated_at, "access_count": n.access_count,
            "properties": n.properties,
            "examples": n.examples[-30:],
            "sources": n.sources[-30:],
            "consolidation_score": n.consolidation_score,
            "conversation_uses": n.conversation_uses,
            "verified": n.verified,
            "facts": [f.to_dict() for f in n.facts[-50:]],
        })
    edges = []
    for e in kg.edges:
        edges.append({
            "id": e.id, "source_id": e.source_id, "target_id": e.target_id,
            "relation_type": e.relation_type, "category": e.category,
            "weight": e.weight, "confidence": e.confidence,
            "source": e.source, "evidence": e.evidence,
            "created_at": e.created_at, "metadata": e.metadata,
            "kind": e.kind, "premises": e.premises,
            "rules": e.rules, "sources": e.sources,
        })
    return {"nodes": nodes, "edges": edges}


def _pm_to_dict(pm: "ProceduralMemory") -> Dict:
    procedures = []
    for p in pm.procedures.values():
        steps = []
        for s in p.steps:
            steps.append({
                "id": s.id, "description": s.description, "order": s.order,
                "preconditions": s.preconditions, "postconditions": s.postconditions,
                "expected_duration": s.expected_duration, "dependencies": s.dependencies,
                "embedding": _to_serializable(s.embedding),
            })
        procedures.append({
            "id": p.id, "name": p.name, "description": p.description,
            "category": p.category, "steps": steps, "tags": p.tags,
            "embedding": _to_serializable(p.embedding),
            "confidence": p.confidence, "success_rate": p.success_rate,
            "execution_count": p.execution_count, "avg_duration": p.avg_duration,
            "created_at": p.created_at, "updated_at": p.updated_at,
            "version": p.version, "source": p.source, "metadata": p.metadata,
        })
    executions = []
    for r in pm.execution_history:
        executions.append({
            "id": r.id, "procedure_id": r.procedure_id,
            "start_time": r.start_time, "end_time": r.end_time,
            "success": r.success, "steps_completed": r.steps_completed,
            "total_steps": r.total_steps, "error": r.error, "context": r.context,
        })
    return {"procedures": procedures, "executions": executions}


def _at_to_dict(at: "AdaptationTracker") -> Dict:
    adaptations = []
    for a in at.adaptations:
        adaptations.append({
            "id": a.id, "timestamp": a.timestamp,
            "adaptation_type": a.adaptation_type,
            "target_system": a.target_system, "target_id": a.target_id,
            "target_name": a.target_name, "reason": a.reason,
            "outcome": a.outcome, "context": a.context,
        })
    lineages = []
    for lid, l in at.lineages.items():
        lineages.append({
            "id": lid, "target_system": l.target_system,
            "target_id": l.target_id, "root_id": l.root_id,
            "depth": l.depth, "events": l.events,
            "fitness_history": l.fitness_history,
            "branched_from": l.branched_from,
        })
    return {"adaptations": adaptations, "lineages": lineages}


def _re_to_dict(re: "ReasoningEngine") -> Dict:
    traces = []
    for t in re.traces:
        inferences = []
        for i in t.inferences:
            inferences.append({
                "id": i.id, "conclusion": i.conclusion,
                "reasoning_type": i.reasoning_type, "premises": i.premises,
                "confidence": i.confidence, "justification_level": i.justification_level,
                "source_ids": i.source_ids, "explanation": i.explanation,
            })
        traces.append({
            "id": t.id, "query": t.query, "inferences": inferences,
            "final_conclusion": t.final_conclusion,
            "overall_confidence": t.overall_confidence,
            "duration": t.duration, "timestamp": t.timestamp,
        })
    return {"traces": traces}


def _attn_to_dict(attn: "AttentionMechanism") -> Dict:
    foci = []
    for f in attn.foci.values():
        foci.append({
            "id": f.id, "target_type": f.target_type,
            "target_id": f.target_id, "target_label": f.target_label,
            "salience": f.salience, "level": f.level,
            "mode": f.mode, "source": f.source,
            "duration": f.duration, "created_at": f.created_at,
            "last_updated": f.last_updated,
            "attention_count": f.attention_count,
            "context": f.context, "decay_rate": f.decay_rate,
        })
    return {
        "foci": foci,
        "active_mode": attn._active_mode,
        "history": attn._history[-50:],
    }


def _se_to_dict(se: "SimulationEngine") -> Dict:
    results = []
    for r in se.results:
        steps = []
        for s in r.steps:
            steps.append({
                "id": s.id, "description": s.description, "order": s.order,
                "expected_outcome": s.expected_outcome,
                "actual_outcome": s.actual_outcome,
                "confidence": s.confidence, "duration_estimate": s.duration_estimate,
                "state_before": s.state_before, "state_after": s.state_after,
                "errors": s.errors,
            })
        results.append({
            "id": r.id, "simulation_type": r.simulation_type,
            "scenario": r.scenario, "steps": steps,
            "final_outcome": r.final_outcome,
            "overall_confidence": r.overall_confidence,
            "predicted_utility": r.predicted_utility, "risks": r.risks,
            "status": r.status, "created_at": r.created_at,
            "duration": r.duration, "accuracy": r.accuracy,
            "metadata": r.metadata,
        })
    counterfactuals = []
    for c in se.counterfactuals:
        counterfactuals.append({
            "id": c.id, "antecedent": c.antecedent,
            "antecedent_fact": c.antecedent_fact, "consequent": c.consequent,
            "plausibility": c.plausibility, "confidence": c.confidence,
            "simulation_id": c.simulation_id, "timestamp": c.timestamp,
        })
    return {"results": results, "counterfactuals": counterfactuals,
            "accuracy_history": se._accuracy_history}


def _validate_data(data: dict) -> bool:
    required = {"cognitive_engine", "evolutionary_memory", "system_state"}
    return required.issubset(data.keys())


def _lineage_to_dict(lineage) -> Dict:
    return {
        "lineage_id": lineage.lineage_id,
        "birth_type": lineage.birth_type.value,
        "active_snapshot_id": lineage.active_snapshot_id,
        "root_snapshot_id": lineage.root_snapshot_id,
        "snapshots": [s.to_dict() for s in lineage.snapshots.values()],
        "nodes": [nd.to_dict() for nd in lineage.nodes.values()],
        "major_learning_events": lineage.major_learning_events[-50:],
        "identity_change_log": lineage.identity_change_log[-50:],
    }


def _bootstrap_to_dict(bootstrap) -> Dict:
    return {
        "genome": bootstrap.genome.to_dict(),
        "current_maturity": bootstrap.current_maturity.value,
        "bootstrap_complete": bootstrap.bootstrap_complete,
        "bootstrap_time_seconds": round(bootstrap.bootstrap_time, 3),
        "domain_packs": [p.to_dict() for p in bootstrap.domain_packs.values()],
        "organization_packs": [p.to_dict() for p in bootstrap.organization_packs.values()],
    }


def _capability_to_dict(capability) -> Dict:
    return capability.get_state()


def _find_latest_backup() -> str | None:
    import glob
    backups = sorted(glob.glob(SAVE_PATH + ".bak.*"), key=os.path.getmtime, reverse=True)
    for b in backups:
        try:
            with open(b) as f:
                data = json.loads(f.read())
            if _validate_data(data):
                return b
        except Exception:
            continue
    return None


def recover_state() -> bool:
    if not os.path.exists(SAVE_PATH):
        return False
    try:
        with open(SAVE_PATH) as f:
            raw = f.read()
        data = json.loads(raw)
        if _validate_data(data):
            return True
    except (json.JSONDecodeError, ValueError) as e:
        log.error("Corrupted state.json: %s.", e)
        backup_path = SAVE_PATH + ".bak." + str(int(time.time()))
        try:
            os.rename(SAVE_PATH, backup_path)
            log.info("Corrupted file moved to %s", backup_path)
        except OSError:
            pass
        latest = _find_latest_backup()
        if latest:
            log.info("Restoring from backup: %s", latest)
            try:
                import shutil
                shutil.copy2(latest, SAVE_PATH)
                return True
            except Exception:
                pass
    return False


def _maybe_pad(arr: np.ndarray, target_dim: int) -> np.ndarray:
    if arr.ndim == 1 and arr.shape[0] < target_dim:
        padded = np.zeros(target_dim, dtype=arr.dtype)
        padded[:arr.shape[0]] = arr
        return padded
    return arr


def load_state(
    engine: CognitiveEngine,
    memory: EvolutionaryMemory,
    learning: LearningEngine,
    meta: MetaNetwork,
    evaluator: ErrorEvaluator,
    budget: BudgetManager,
    identity: IdentityModule,
    state: SystemState,
    scanner: WebScanner,
    file_parser: FileParser,
    reasoning: ReasoningModule,
    simulation: SimulationModule,
    autonomy: AutonomyModule,
    exploration: ExplorationModule,
    progression: ProgressionModule,
    communication: CommunicationAPI,
    plugins: PluginRegistry,
    self_model: SelfModel | None = None,
    goal_manager: GoalManager | None = None,
    world_model: WorldModel | None = None,
    curiosity_engine: CuriosityEngine | None = None,
    motivation: MotivationModule | None = None,
    reflection: ReflectionModule | None = None,
    knowledge_validation: KnowledgeValidationEngine | None = None,
    time_engine: TimeEngine | None = None,
    experience_engine: ExperienceEngine | None = None,
    stability_engine: StabilityEngine | None = None,
    maturity_engine: MaturityEngine | None = None,
    truth_engine: TruthEngine | None = None,
    coherence_engine: CoherenceEngine | None = None,
    language_acquisition: "LanguageAcquisitionEngine" | None = None,
    language_state: "LanguageState" | None = None,
    concept_space: "ConceptSpace" | None = None,
    internal_representation: "InternalRepresentationEngine" | None = None,
    multilingual_mapper: "MultilingualMapper" | None = None,
    semantic_language_engine: "SemanticLanguageEngine" | None = None,
    language_evolution_state: "LanguageEvolutionState" | None = None,
    ontology: OntologyEngine | None = None,
    concept_formation: "ConceptFormationEngine" | None = None,
    knowledge_graph: EnhancedKnowledgeGraph | None = None,
    reasoning_memory: Any | None = None,
    procedural_memory: ProceduralMemory | None = None,
    adaptation_tracker: AdaptationTracker | None = None,
    reasoning_engine: ReasoningEngine | None = None,
    attention: AttentionMechanism | None = None,
    simulation_engine: SimulationEngine | None = None,
    meta_cognition: MetaCognitiveMonitor | None = None,
    value_system: ValueSystem | None = None,
    goal_generator: GoalGenerator | None = None,
    decision_engine: ExecutiveDecisionEngine | None = None,
    creative_synthesis: CreativeSynthesis | None = None,
    social_cognition: SocialCognition | None = None,
    narrative_identity: NarrativeIdentity | None = None,
    cognitive_economy: CognitiveEconomy | None = None,
    global_workspace: GlobalWorkspace | None = None,
    observatory: AEONObservatory | None = None,
    cognitive_evolution_observatory: Any | None = None,
    lineage: "SnapshotLineageEngine" | None = None,
    bootstrap: "CognitiveBootstrapEngine" | None = None,
    capability: "CognitiveCapabilityEngine" | None = None,
    conversation_learning: ConversationLearningEngine | None = None,
    episodic_memory: Any | None = None,
    candidate_store: Any | None = None,
    cmc: "CognitiveMemoryController" | None = None,
    lil_interface: "LILInterface" | None = None,
    cognitive_cycle: "CognitiveCycle" | None = None,
    knowledge_object_store: Any | None = None,
    mcrl: "MetaCognitiveRepresentationLayer" | None = None,
    document_provenance: Any | None = None,
    abstract_reasoning_layer: Any | None = None,
    cognitive_problem_solver: Any | None = None,
) -> bool:
    if not os.path.exists(SAVE_PATH):
        return False
    if not recover_state():
        return False
    try:
        with open(SAVE_PATH, "r") as f:
            data = json.load(f)

        target_dim = engine.n_dims
        saved_dims: int = 64

        ce = data.get("cognitive_engine", {})
        if "neurons" in ce:
            saved_dims = ce.get("n_dims", 64)
            engine.neurons.clear()
            for nid, nd in ce["neurons"].items():
                n = _neuron_from_dict(nd)
                if saved_dims != target_dim:
                    n.internal_state = _maybe_pad(n.internal_state, target_dim)
                engine.neurons[nid] = n
            engine.n_dims = target_dim
            engine.vocab.clear()
            vocab_data = ce.get("vocab", {})
            if isinstance(vocab_data, dict) and vocab_data:
                for token, vec in vocab_data.items():
                    v = _from_serializable(vec)
                    if saved_dims != target_dim:
                        v = _maybe_pad(v, target_dim)
                    engine.vocab[token] = v
            elif isinstance(vocab_data, str) and vocab_data.startswith("asset:"):
                sig = vocab_data.split(":")[-1]
                for token, vec in (_asset_read("vocab_{}.json".format(sig), {}) or {}).items():
                    v = _from_serializable(vec)
                    if saved_dims != target_dim:
                        v = _maybe_pad(v, target_dim)
                    engine.vocab[token] = v
            engine.evolution_history = ce.get("evolution_history", [])

        em = data.get("evolutionary_memory", {})
        if "ephemeral" in em:
            memory.ephemeral.items = []
            for item in em["ephemeral"]:
                ki = _knowledge_from_dict(item)
                if saved_dims != target_dim:
                    ki.embedding = _maybe_pad(ki.embedding, target_dim)
                memory.ephemeral.items.append(ki)
            memory.ephemeral.hypotheses = []
            for item in em.get("ephemeral_hypotheses", []):
                ki = _knowledge_from_dict(item)
                if saved_dims != target_dim:
                    ki.embedding = _maybe_pad(ki.embedding, target_dim)
                memory.ephemeral.hypotheses.append(ki)
            memory.ephemeral.max_size = em.get("ephemeral_max_size", 100)
        if "consolidated" in em:
            memory.consolidated.items.clear()
            for iid, item in em["consolidated"].items():
                ki = _knowledge_from_dict(item)
                if saved_dims != target_dim:
                    ki.embedding = _maybe_pad(ki.embedding, target_dim)
                memory.consolidated.items[iid] = ki
            memory.consolidated.relations.clear()
            for key, val in em.get("consolidated_relations", {}).items():
                parts = key.split("||")
                if len(parts) == 2:
                    memory.consolidated.relations[(parts[0], parts[1])] = val
        if "identity" in em:
            mem_id = em["identity"]
            vec = mem_id.get("identity_vector", memory.identity.identity_vector)
            memory.identity.identity_vector = _from_serializable(vec)
            if saved_dims != target_dim:
                memory.identity.identity_vector = _maybe_pad(memory.identity.identity_vector, target_dim)
            memory.identity.principles = mem_id.get("principles", memory.identity.principles)
            memory.identity.history = mem_id.get("history", [])
            memory.identity.stable_strategies = mem_id.get("stable_strategies", {})
        if "historical_records" in em:
            memory.historical.records = em["historical_records"]

        le = data.get("learning_engine", {})
        if "events" in le:
            learning.events = []
            for ed in le["events"]:
                ev = LearningEvent(ed["type"], ed.get("description", ""), ed.get("impact", 0.0))
                ev.timestamp = ed.get("timestamp", time.time())
                learning.events.append(ev)
            learning.learning_rate = le.get("learning_rate", 0.1)
            learning.curiosity_factor = le.get("curiosity_factor", 0.3)

        mn = data.get("meta_network", {})
        if "change_history" in mn:
            meta.change_history = mn["change_history"]
            meta.change_threshold = mn.get("change_threshold", 0.15)
            meta.last_change = mn.get("last_change", 0.0)
            meta.cooldown_period = mn.get("cooldown_period", 60.0)
            meta.module_change_history = mn.get("module_change_history", {})
            from core.meta_network import MODULE_WEIGHTS
            for mod in MODULE_WEIGHTS:
                if mod not in meta.module_change_history:
                    meta.module_change_history[mod] = []

        ee = data.get("error_evaluator", {})
        if "error_history" in ee:
            evaluator.error_history = ee["error_history"]
            evaluator.doubt_history = ee.get("doubt_history", [])
            evaluator.feedback_log = ee.get("feedback_log", [])

        bm = data.get("budget_manager", {})
        if "total_budget" in bm:
            budget.total_budget = bm["total_budget"]
            budget.available = bm.get("available", bm["total_budget"])
            budget.allocation_history = bm.get("allocation_history", [])
            budget.recovery_rate = bm.get("recovery_rate", 0.01)
            budget.resource_usage = bm.get("resource_usage", {k: 0.0 for k in budget.resource_usage})

        im = data.get("identity_module", {})
        if "identity_vector" in im:
            identity.identity_vector = _from_serializable(im["identity_vector"])
            if saved_dims != target_dim:
                identity.identity_vector = _maybe_pad(identity.identity_vector, target_dim)
            identity.stability = im.get("stability", 1.0)
            identity.mutation_rate = im.get("mutation_rate", 0.01)
            identity.critical_mutation_rate = im.get("critical_mutation_rate", 0.1)
            identity.history = im.get("history", [])
            identity.creation_time = im.get("creation_time", time.time())
            identity.preferences = im.get("preferences", identity.preferences)
            identity.strategies = im.get("strategies", identity.strategies)
            identity.values = im.get("values", identity.values)

        ss = data.get("system_state", {})
        if "alive" in ss:
            state.alive = ss["alive"]
            state.total_questions = ss.get("total_questions", 0)
            state.total_answers = ss.get("total_answers", 0)
            state.total_errors = ss.get("total_errors", 0.0)
            state.average_confidence = ss.get("average_confidence", 0.5)
            state.average_doubt = ss.get("average_doubt", 0.5)
            state.change_rate = ss.get("change_rate", 0.0)
            state.computational_budget = ss.get("computational_budget", 1.0)
            state.identity_stability = ss.get("identity_stability", 1.0)
            state.neuron_count = ss.get("neuron_count", 0)
            state.connection_count = ss.get("connection_count", 0)
            state.last_evolution = ss.get("last_evolution", time.time())
            state.creation_time = ss.get("creation_time", time.time())
            state.output_quality_history = [
                OutputQualityMetric(**m) for m in ss.get("output_quality_history", [])
            ]
            state.autonomy_phase = AutonomyPhase(ss.get("autonomy_phase", "formation"))
            state.autonomy_level = ss.get("autonomy_level", 0.0)
            state.exploration_level = ss.get("exploration_level", 0.3)
            state.total_reasoning_ops = ss.get("total_reasoning_ops", 0)
            state.total_simulations = ss.get("total_simulations", 0)
            state.progression = _state_obj_from_dict(ProgressionVector, ss.get("progression"), state.progression)
            state.progression_advanced = _state_obj_from_dict(ProgressionVectorAdvanced, ss.get("progression_advanced"), state.progression_advanced)
            state.self_state = _state_obj_from_dict(SelfState, ss.get("self_state"), state.self_state)
            state.goal_state = _state_obj_from_dict(GoalRecord, ss.get("goal_state"), state.goal_state)
            state.world_state = _state_obj_from_dict(WorldEntityState, ss.get("world_state"), state.world_state)
            state.curiosity_state = _state_obj_from_dict(CuriosityState, ss.get("curiosity_state"), state.curiosity_state)
            state.motivation_state = _state_obj_from_dict(MotivationState, ss.get("motivation_state"), state.motivation_state)
            state.reflection_output = _state_obj_from_dict(ReflectionOutput, ss.get("reflection_output"), state.reflection_output)
            state.autonomy_phase_reflective = ss.get("autonomy_phase_reflective", False)
            state.cognitive_maturity = _state_obj_from_dict(CognitiveMaturity, ss.get("cognitive_maturity"), state.cognitive_maturity)
            state.stability = _state_obj_from_dict(StabilityState, ss.get("stability"), state.stability)
            state.coherence = _state_obj_from_dict(CoherenceState, ss.get("coherence"), state.coherence)
            state.total_experiences = ss.get("total_experiences", 0)
            state.validated_knowledge_count = ss.get("validated_knowledge_count", 0)
            state.active_contradictions = ss.get("active_contradictions", 0)
            state.knowledge_nodes = ss.get("knowledge_nodes", 0)
            state.total_concepts_formed = ss.get("total_concepts_formed", 0)
            state.concept_formation_state = _state_obj_from_dict(ConceptFormationState, ss.get("concept_formation_state"), state.concept_formation_state)
            state.reality_state = _state_obj_from_dict(RealityState, ss.get("reality_state"), state.reality_state)
            state.neural_substrate = _state_obj_from_dict(AEONNeuralState, ss.get("neural_substrate"), state.neural_substrate)

        ws = data.get("web_scanner", {})
        if "scan_history" in ws:
            scanner.scan_history = []
            for rd in ws["scan_history"]:
                result = ScanResult(
                    id=rd["id"],
                    query=rd.get("query", ""),
                    country=rd.get("country", "US"),
                    sources=rd.get("sources", []),
                    articles=rd.get("articles", []),
                    confidence=rd.get("confidence", 0.0),
                    error=rd.get("error", 0.0),
                    memory_items_created=rd.get("memory_items_created", 0),
                    timestamp=rd.get("timestamp", time.time()),
                    duration_ms=rd.get("duration_ms", 0.0),
                )
                scanner.scan_history.append(result)
            scanner.custom_urls = ws.get("custom_urls", [])
            scanner.topics = ws.get("topics", ["technology", "science", "artificial intelligence"])
            sched = ws.get("schedule")
            if sched:
                scanner.schedule = ScanSchedule(
                    interval_seconds=sched["interval_seconds"],
                    countries=sched.get("countries", ["US"]),
                    queries=sched.get("queries", []),
                    custom_urls=sched.get("custom_urls", []),
                    active=sched.get("active", False),
                    last_scan=sched.get("last_scan", 0.0),
                    next_scan=sched.get("next_scan", 0.0),
                    total_scans=sched.get("total_scans", 0),
                )

        fp = data.get("file_parser", {})
        if "files" in fp:
            file_parser.files.clear()
            file_parser._name_index.clear()
            for fid, fd in fp["files"].items():
                asset = fd.get("content_asset")
                if asset:
                    payload = _asset_read(asset, None)
                    if payload:
                        content = payload.get("content", "")
                        chunks = payload.get("chunks", [])
                        semantic_report = payload.get("semantic_report")
                        _saved_file_assets.add(asset.split("/")[-1].replace(".json", ""))
                    else:
                        content = fd.get("content", "")
                        chunks = fd.get("chunks", [])
                        semantic_report = fd.get("semantic_report")
                else:
                    content = fd.get("content", "")
                    chunks = fd.get("chunks", [])
                    semantic_report = fd.get("semantic_report")
                info = FileInfo(
                    file_id=fd["id"],
                    filename=fd["filename"],
                    original_name=fd["original_name"],
                    ext=fd.get("ext", ""),
                    size=fd.get("size", 0),
                    content=content,
                    chunks=chunks,
                    timestamp=fd.get("timestamp", time.time()),
                )
                if content_hash := fd.get("content_hash"):
                    info._content_hash = content_hash
                if pr := fd.get("pipeline_result"):
                    info.pipeline_result = pr
                if semantic_report:
                    info.semantic_report = semantic_report
                file_parser.files[fid] = info
                file_parser._name_index[info.original_name.lower()] = fid
        if upload_dir := fp.get("upload_dir"):
            os.makedirs(upload_dir, exist_ok=True)
            file_parser.upload_dir = upload_dir

        rm = data.get("reasoning_module", {})
        if "total_operations" in rm:
            reasoning.total_operations = rm["total_operations"]

        sm = data.get("simulation_module", {})
        if "total_simulations" in sm:
            simulation.total_simulations = sm["total_simulations"]

        am = data.get("autonomy_module", {})
        if "phase" in am:
            autonomy.phase = AutonomyPhase(am["phase"])
            autonomy.autonomy_level = am.get("autonomy_level", 0.0)
            autonomy.maturity = am.get("maturity", 0.0)
            autonomy.reliability = am.get("reliability", 0.0)
            autonomy.allowed_modules = am.get("allowed_modules", [])
            autonomy.phase_history = am.get("phase_history", [])
            autonomy.creation_time = am.get("creation_time", time.time())

        xm = data.get("exploration_module", {})
        if "exploration_level" in xm:
            exploration.exploration_level = xm["exploration_level"]
            exploration.curiosity_factor = xm.get("curiosity_factor", 0.3)
            exploration.base_exploration = xm.get("base_exploration", 0.3)
            exploration.discovered_topics = xm.get("discovered_topics", [])
            exploration.total_explorations = xm.get("total_explorations", 0)

        pm = data.get("progression_module", {})
        if "current_knowledge_growth" in pm:
            progression.current = ProgressionVectorAdvanced(
                knowledge_growth=pm["current_knowledge_growth"],
                problem_solving=pm["current_problem_solving"],
                adaptation_rate=pm["current_adaptation_rate"],
                efficiency=pm["current_efficiency"],
                strategy_creation=pm["current_strategy_creation"],
                identity_development=pm.get("current_identity_development", 0.1),
                creativity=pm.get("current_creativity", 0.1),
            )
            progression.creation_time = pm.get("creation_time", time.time())
            hist_data = pm.get("history", [])
            if hist_data:
                progression.history = [
                    ProgressionVectorAdvanced(**v) for v in hist_data
                ]

        cm = data.get("communication_api", {})
        if "known_entities" in cm:
            communication.known_entities = cm["known_entities"]
            communication.total_messages_sent = cm.get("total_messages_sent", 0)
            communication.total_messages_received = cm.get("total_messages_received", 0)

        pr = data.get("plugin_registry", {})
        if "enabled_plugins" in pr:
            plugins._enabled_plugins = pr["enabled_plugins"]
            plugins._plugin_metadata = pr.get("plugin_metadata", {})

        sm_data = data.get("self_model", {})
        if sm_data and self_model:
            self_model.capabilities = sm_data.get("capabilities", self_model.capabilities)
            self_model.limits = sm_data.get("limits", self_model.limits)
            self_model.transformation_history = sm_data.get("transformation_history", [])
            self_model.creation_time = sm_data.get("creation_time", time.time())

        gm_data = data.get("goal_manager", {})
        if gm_data and goal_manager:
            from core.goal_manager import Goal
            for gd in gm_data.get("goals", []):
                g = Goal(gd["goal_type"], gd["description"], gd.get("priority", 0.5),
                         gd.get("source", "external"))
                g.id = gd["id"]
                g.progress = gd.get("progress", 0.0)
                g.created_at = gd.get("created_at", time.time())
                g.completed_at = gd.get("completed_at")
                g.active = gd.get("active", True)
                goal_manager.goals.append(g)
            for gd in gm_data.get("completed_goals", []):
                g = Goal(gd["goal_type"], gd["description"], gd.get("priority", 0.5),
                         gd.get("source", "external"))
                g.id = gd["id"]
                g.progress = gd.get("progress", 1.0)
                g.created_at = gd.get("created_at", time.time())
                g.completed_at = gd.get("completed_at", time.time())
                g.active = False
                goal_manager.completed_goals.append(g)

        wm_data = data.get("world_model", {})
        if wm_data and world_model:
            from core.world_model import WorldEntity
            for name, ed in wm_data.get("entities", {}).items():
                e = WorldEntity(ed["name"], ed.get("entity_type", "concept"),
                                ed.get("description", ""), ed.get("source", "perception"),
                                ed.get("reliability", 0.5))
                e.id = ed.get("name", name)
                e.confirmation_level = ed.get("confirmation_level", 0.1)
                e.observations = ed.get("observations", [])
                e.relations = ed.get("relations", {})
                e.created_at = ed.get("created_at", time.time())
                e.last_updated = ed.get("last_updated", time.time())
                world_model.entities[name] = e
            world_model.hypotheses = wm_data.get("hypotheses", [])
            world_model.event_log = wm_data.get("event_log", [])
            world_model.creation_time = wm_data.get("creation_time", time.time())

        ce_data = data.get("curiosity_engine", {})
        if ce_data and curiosity_engine:
            curiosity_engine.curiosity_score = ce_data.get("curiosity_score", 0.3)
            curiosity_engine.internal_questions = ce_data.get("internal_questions", [])
            curiosity_engine.knowledge_gaps = ce_data.get("knowledge_gaps", [])
            curiosity_engine.cognitive_experiments = ce_data.get("cognitive_experiments", [])
            curiosity_engine.total_questions_generated = ce_data.get("total_questions_generated", 0)

        mt_data = data.get("motivation_module", {})
        if mt_data and motivation:
            motivation.drives = mt_data.get("drives", motivation.drives)
            motivation.decision_history = mt_data.get("decision_history", [])
            motivation.creation_time = mt_data.get("creation_time", time.time())

        rf_data = data.get("reflection_module", {})
        if rf_data and reflection:
            reflection.reflection_history = rf_data.get("reflection_history", [])
            reflection.cycle_count = rf_data.get("cycle_count", 0)
            reflection.insights = rf_data.get("insights", [])

        kv_data = data.get("knowledge_validation", {})
        if kv_data and knowledge_validation:
            knowledge_validation.contradictions = kv_data.get("contradictions", [])
            knowledge_validation.validation_history = kv_data.get("validation_history", [])

        te_data = data.get("time_engine", {})
        if te_data and time_engine:
            time_engine.global_time = te_data.get("global_time", time.time())

        ee_data = data.get("experience_engine", {})
        if ee_data and experience_engine:
            from models.state import Experience
            for ed in ee_data.get("experiences", []):
                exp = Experience(
                    event=ed.get("event", ""),
                    context=ed.get("context", ""),
                    decision=ed.get("decision", ""),
                    result=ed.get("result", ""),
                    evaluation=ed.get("evaluation", 0.5),
                    timestamp=ed.get("timestamp", time.time()),
                    experience_id=ed.get("experience_id", ""),
                )
                experience_engine.experiences.append(exp)

        se_data = data.get("stability_engine", {})
        if se_data and stability_engine:
            stability_engine.stability.stability = se_data.get("stability", 1.0)
            stability_engine.stability.recent_changes = se_data.get("recent_changes", 0)
            stability_engine.change_log = se_data.get("change_log", [])

        me_data = data.get("maturity_engine", {})
        if me_data and maturity_engine:
            maturity_engine.history = me_data.get("history", [])

        ce_data = data.get("coherence_engine", {})
        if ce_data and coherence_engine:
            coherence_engine.history = ce_data.get("history", [])

        la_data = data.get("language_acquisition")
        if la_data and language_acquisition:
            pass

        ls_data = data.get("language_state")
        if ls_data and language_state:
            for k, v in ls_data.items():
                if hasattr(language_state, k):
                    setattr(language_state, k, v)

        les_data = data.get("language_evolution_state")
        if les_data and language_evolution_state:
            for k, v in les_data.items():
                if hasattr(language_evolution_state, k):
                    setattr(language_evolution_state, k, v)

        ont_data = data.get("ontology_engine", {})
        if ont_data and ontology:
            for nd in ont_data.get("nodes", []):
                nd["embedding"] = _from_serializable(nd.get("embedding", {}))
                n = ontology._add_node(
                    nd["name"], nd["node_type"], nd["kind"],
                    nd.get("embedding"), nd.get("description", ""),
                    nd.get("confidence", 0.5), nd.get("source", "restored"),
                    nd.get("properties"), nd.get("aliases", []),
                )
            for rd in ont_data.get("relations", []):
                ontology.relate(
                    rd["source_id"], rd["target_id"], rd["relation_type"],
                    rd.get("weight", 0.5), rd.get("confidence", 0.5),
                    rd.get("source", "restored"), rd.get("evidence", []),
                )

        cf_data = data.get("concept_formation", {})
        if cf_data and concept_formation:
            from core.concept_formation_engine import FormedConcept
            concept_formation.concepts.clear()
            for cd in cf_data.get("concepts", []):
                cd["embedding"] = _from_serializable(cd.get("embedding", {}))
                c = FormedConcept(
                    id=cd["id"], label=cd["label"], embedding=cd["embedding"],
                    properties=cd.get("properties", {}),
                    relations=cd.get("relations", []),
                    origin_events=cd.get("origin_events", []),
                    confidence=cd.get("confidence", 0.5),
                    stability=cd.get("stability", 0.5),
                    age=cd.get("age", 0.0),
                    language_labels=cd.get("language_labels", {}),
                    historical_versions=cd.get("historical_versions", []),
                    formed_at=cd.get("formed_at", time.time()),
                    last_updated=cd.get("last_updated", time.time()),
                    experience_count=cd.get("experience_count", 1),
                    category_id=cd.get("category_id"),
                    parent_concept_id=cd.get("parent_concept_id"),
                    is_emergent=cd.get("is_emergent", False),
                    linguistic_name=cd.get("linguistic_name", ""),
                    decay_rate=cd.get("decay_rate", 0.01),
                )
                concept_formation.concepts[c.id] = c
            concept_formation._total_formations = cf_data.get("total_formations", 0)
            concept_formation._total_emergent = cf_data.get("total_emergent", 0)
            concept_formation._contradictions_resolved = cf_data.get("contradictions_resolved", 0)
            concept_formation._concept_history = cf_data.get("concept_history", [])

        kg_data = data.get("knowledge_graph", {})
        if kg_data and knowledge_graph:
            try:
                from core.knowledge_acquisition_engine import authorized_write
            except Exception:
                authorized_write = None
            try:
                from core.quality_contract import get_quality_contract_layer
                _qcl = get_quality_contract_layer()
            except Exception:
                _qcl = None
            ctx = authorized_write() if authorized_write is not None else nullcontext()
            try:
                with ctx:
                    _restored_node_ids = set()
                    for nd in kg_data.get("nodes", []):
                        nd["embedding"] = _from_serializable(nd.get("embedding", {}))
                        if _qcl is not None and not _qcl.concept_allowed(
                            nd["label"],
                            confidence=float(nd.get("confidence", 0.5)),
                        ):
                            log.warning(
                                "KG restore: scartato nodo rumore '%s' (QCL)",
                                nd["label"],
                            )
                            _restored_node_ids.add(nd.get("id"))
                            continue
                        nid = knowledge_graph.add_node(
                            nd["label"], nd.get("node_type", "concept"),
                            nd.get("embedding"), nd.get("description", ""),
                            nd.get("confidence", 0.5), nd.get("source", "restored"),
                            nd.get("properties"),
                        )
                        n = knowledge_graph.nodes[nid]
                        saved_id = nd.get("id", nid)
                        if saved_id != nid:
                            n.id = saved_id
                            knowledge_graph.nodes[saved_id] = knowledge_graph.nodes.pop(nid)
                            knowledge_graph._node_index[n.label.lower().strip()] = saved_id
                        n.created_at = nd.get("created_at", n.created_at)
                        n.updated_at = nd.get("updated_at", n.updated_at)
                        n.access_count = nd.get("access_count", 0)
                        n.examples = nd.get("examples", [])
                        n.sources = nd.get("sources", [])
                        n.consolidation_score = nd.get("consolidation_score", 0.0)
                        n.conversation_uses = nd.get("conversation_uses", 0)
                        n.verified = nd.get("verified", False)
                        from core.knowledge_facts import KnowledgeFact
                        for fd in nd.get("facts", []) or []:
                            fact = KnowledgeFact.from_dict(fd)
                            if fact:
                                n.facts.append(fact)
                    for ed in kg_data.get("edges", []):
                        if _restored_node_ids:
                            if ed.get("source_id") in _restored_node_ids or ed.get("target_id") in _restored_node_ids:
                                continue
                        relation_type = ed.get("relation_type", "related")
                        try:
                            from core.relation_validator import RelationValidator
                            if not RelationValidator().is_valid_predicate(relation_type):
                                log.warning(
                                    "KG restore: scartato edge '%s' con predicato non valido",
                                    relation_type,
                                )
                                continue
                        except Exception:
                            pass
                        knowledge_graph.add_edge(
                            ed["source_id"], ed["target_id"],
                            relation_type,
                            ed.get("weight", 0.5), ed.get("confidence", 0.5),
                            ed.get("source", "restored"), ed.get("evidence", []),
                            kind=ed.get("kind", "fact"),
                            premises=ed.get("premises", []),
                            rules=ed.get("rules", []),
                            sources=ed.get("sources", []),
                        )
            except Exception:
                log.exception("KG restore failed")
                raise

        rm_data = data.get("reasoning_memory")
        if rm_data and reasoning_memory is not None:
            try:
                from core.reasoning_memory import ReasoningMemory
                restored = ReasoningMemory.from_dict(rm_data)
                reasoning_memory._entries = restored._entries
                reasoning_memory.max_entries = restored.max_entries
            except Exception:
                log.exception("Failed to restore reasoning_memory")

        pm_data = data.get("procedural_memory", {})
        if pm_data and procedural_memory:
            for pd in pm_data.get("procedures", []):
                steps = []
                for sd in pd.get("steps", []):
                    sd["embedding"] = _from_serializable(sd.get("embedding", {}))
                    steps.append(sd)
                pd["embedding"] = _from_serializable(pd.get("embedding", {}))
                procedural_memory.add_procedure(
                    pd["name"], pd.get("description", ""), pd.get("category", "general"),
                    steps, pd.get("tags", []), pd.get("confidence", 0.5),
                    pd.get("source", "restored"),
                )
            for ed in pm_data.get("executions", []):
                from core.procedural_memory import ExecutionRecord
                er = ExecutionRecord(
                    id=ed["id"], procedure_id=ed["procedure_id"],
                    start_time=ed.get("start_time", 0),
                    end_time=ed.get("end_time"),
                    success=ed.get("success"),
                    steps_completed=ed.get("steps_completed", 0),
                    total_steps=ed.get("total_steps", 0),
                    error=ed.get("error", ""),
                    context=ed.get("context", {}),
                )
                procedural_memory.execution_history.append(er)

        at_data = data.get("adaptation_tracker", {})
        if at_data and adaptation_tracker:
            for ad in at_data.get("adaptations", []):
                adaptation_tracker.adaptations.append(AdaptationEvent(
                    id=ad["id"], timestamp=ad.get("timestamp", 0),
                    adaptation_type=ad.get("adaptation_type", "modified"),
                    target_system=ad.get("target_system", ""),
                    target_id=ad.get("target_id", ""),
                    target_name=ad.get("target_name", ""),
                    reason=ad.get("reason", ""),
                    outcome=ad.get("outcome"),
                    context=ad.get("context", {}),
                ))
            for ld in at_data.get("lineages", []):
                from core.adaptation_memory import EvolutionaryLineage
                adaptation_tracker.lineages[ld["id"]] = EvolutionaryLineage(
                    id=ld["id"], target_system=ld.get("target_system", ""),
                    target_id=ld.get("target_id", ""),
                    root_id=ld.get("root_id", ld["target_id"]),
                    depth=ld.get("depth", 0),
                    events=ld.get("events", []),
                    fitness_history=ld.get("fitness_history", []),
                    branched_from=ld.get("branched_from"),
                )

        re_data = data.get("reasoning_engine", {})
        if re_data and reasoning_engine:
            for td in re_data.get("traces", []):
                inferences = []
                for infd in td.get("inferences", []):
                    from core.reasoning_engine import Inference
                    inferences.append(Inference(
                        id=infd["id"], conclusion=infd.get("conclusion", ""),
                        reasoning_type=infd.get("reasoning_type", "deductive"),
                        premises=infd.get("premises", []),
                        confidence=infd.get("confidence", 0.5),
                        justification_level=infd.get("justification_level", "speculative"),
                        source_ids=infd.get("source_ids", []),
                        explanation=infd.get("explanation", ""),
                    ))
                from core.reasoning_engine import ReasoningTrace
                reasoning_engine.traces.append(ReasoningTrace(
                    id=td["id"], query=td.get("query", ""),
                    inferences=inferences,
                    final_conclusion=td.get("final_conclusion"),
                    overall_confidence=td.get("overall_confidence", 0.0),
                    duration=td.get("duration", 0.0),
                ))
                for inf in inferences:
                    reasoning_engine.inference_cache[inf.id] = inf

        attn_data = data.get("attention_mechanism", {})
        if attn_data and attention:
            attention._active_mode = attn_data.get("active_mode", "exploratory")
            attention._history = attn_data.get("history", [])
            for fd in attn_data.get("foci", []):
                from core.attention_mechanism import Focus
                key = f"{fd['target_type']}:{fd['target_id']}"
                attention.foci[key] = Focus(
                    id=fd["id"], target_type=fd["target_type"],
                    target_id=fd["target_id"], target_label=fd["target_label"],
                    salience=fd.get("salience", 0.5),
                    level=fd.get("level", "low"),
                    mode=fd.get("mode", "exploratory"),
                    source=fd.get("source", "restored"),
                    duration=fd.get("duration", 0),
                    created_at=fd.get("created_at", 0),
                    last_updated=fd.get("last_updated", 0),
                    attention_count=fd.get("attention_count", 0),
                    context=fd.get("context", {}),
                    decay_rate=fd.get("decay_rate", 0.05),
                )

        se_data = data.get("simulation_engine", {})
        if se_data and simulation_engine:
            simulation_engine._accuracy_history = se_data.get("accuracy_history", [])
            for cd in se_data.get("counterfactuals", []):
                from core.simulation_engine import Counterfactual
                simulation_engine.counterfactuals.append(Counterfactual(
                    id=cd["id"], antecedent=cd.get("antecedent", ""),
                    antecedent_fact=cd.get("antecedent_fact", ""),
                    consequent=cd.get("consequent", ""),
                    plausibility=cd.get("plausibility", 0.5),
                    confidence=cd.get("confidence", 0.5),
                    simulation_id=cd.get("simulation_id", ""),
                    timestamp=cd.get("timestamp", 0),
                ))
            for rd in se_data.get("results", []):
                from core.simulation_engine import SimulationResult, SimulatedStep
                steps = []
                for sd in rd.get("steps", []):
                    steps.append(SimulatedStep(
                        id=sd["id"], description=sd.get("description", ""),
                        order=sd.get("order", 0),
                        expected_outcome=sd.get("expected_outcome", ""),
                        actual_outcome=sd.get("actual_outcome"),
                        confidence=sd.get("confidence", 0.5),
                        duration_estimate=sd.get("duration_estimate", 0),
                        state_before=sd.get("state_before", {}),
                        state_after=sd.get("state_after", {}),
                        errors=sd.get("errors", []),
                    ))
                simulation_engine.results.append(SimulationResult(
                    id=rd["id"], simulation_type=rd.get("simulation_type", "predictive"),
                    scenario=rd.get("scenario", ""), steps=steps,
                    final_outcome=rd.get("final_outcome"),
                    overall_confidence=rd.get("overall_confidence", 0),
                    predicted_utility=rd.get("predicted_utility", 0),
                    risks=rd.get("risks", []), status=rd.get("status", "completed"),
                    created_at=rd.get("created_at", 0), duration=rd.get("duration", 0),
                    accuracy=rd.get("accuracy"), metadata=rd.get("metadata", {}),
                ))

        mc_data = data.get("meta_cognition", {})
        if mc_data and meta_cognition:
            meta_cognition._thresholds.update(mc_data)

        vs_data = data.get("value_system", {})
        if vs_data and value_system:
            if "weights" in vs_data:
                value_system._weights.update(vs_data["weights"])

        gg_data = data.get("goal_generator", {})
        if gg_data and goal_generator:
            pass

        de_data = data.get("decision_engine", {})
        if de_data and decision_engine:
            pass

        cs_data = data.get("creative_synthesis", {})
        if cs_data and creative_synthesis:
            pass

        sc_data = data.get("social_cognition", {})
        if sc_data and social_cognition:
            pass

        ni_data = data.get("narrative_identity", {})
        if ni_data and narrative_identity:
            pass

        ce_data = data.get("cognitive_economy", {})
        if ce_data and cognitive_economy:
            pass

        gw_data = data.get("global_workspace", {})
        if gw_data and global_workspace:
            pass

        obs_data = data.get("observatory", {})
        if obs_data and observatory:
            pass

        ceo_data = data.get("cognitive_evolution_observatory", {})
        if ceo_data and cognitive_evolution_observatory:
            try:
                cognitive_evolution_observatory.restore(ceo_data)
            except Exception:
                log.exception("Failed to restore cognitive_evolution_observatory")

        lin_data = data.get("cognitive_lineage", {})
        if lin_data and lineage:
            lineage.load_state(lin_data)

        bs_data = data.get("cognitive_bootstrap", {})
        if bs_data and bootstrap:
            bootstrap.load_state(bs_data)

        cap_data = data.get("cognitive_capability", {})
        if cap_data and capability:
            capability.load_state(cap_data.get("capabilities", cap_data))

        conv_data = data.get("conversation_learning", {})
        if conv_data and conversation_learning:
            conversation_learning.restore(conv_data)

        ep_data = data.get("episodic_memory", {})
        if ep_data and episodic_memory is not None:
            try:
                from core.episodic_memory import EpisodicMemory
                restored = EpisodicMemory.from_dict(ep_data)
                episodic_memory._events = restored._events
                episodic_memory.max_events = restored.max_events
            except Exception:
                log.exception("Failed to restore episodic_memory")

        ck_data = data.get("candidate_knowledge", {})
        if ck_data and candidate_store is not None:
            try:
                from core.candidate_knowledge import CandidateKnowledgeStore
                restored = CandidateKnowledgeStore.from_dict(ck_data)
                candidate_store._candidates = restored._candidates
                candidate_store.max_size = restored.max_size
            except Exception:
                log.exception("Failed to restore candidate_knowledge")

        cmc_data = data.get("cmc", {})
        if cmc_data and cmc:
            cmc.restore(cmc_data)

        lil_data = data.get("lil", {})
        if lil_data and lil_interface:
            lil_interface.restore(lil_data)

        cc_data = data.get("cognitive_cycle", {})
        if cc_data and cognitive_cycle:
            cognitive_cycle.restore(cc_data)

        kos_data = data.get("knowledge_object_store", {})
        if kos_data and knowledge_object_store:
            from core.knowledge_object import KnowledgeObject
            for obj_dict in kos_data.get("objects", []):
                try:
                    knowledge_object_store.add_or_integrate(
                        KnowledgeObject(**obj_dict)
                    )
                except Exception:
                    log.exception("Failed to restore a knowledge object")

        mcrl_data = data.get("mcrl", {})
        if mcrl_data and mcrl is not None:
            try:
                mcrl.restore(mcrl_data)
            except Exception:
                log.exception("Failed to restore mcrl")

        prov_data = data.get("document_provenance", {})
        if prov_data and document_provenance is not None:
            try:
                document_provenance.restore(prov_data)
            except Exception:
                log.exception("Failed to restore document_provenance")

        arl_data = data.get("abstract_reasoning_layer", {})
        if arl_data and abstract_reasoning_layer is not None:
            try:
                abstract_reasoning_layer.restore(arl_data)
            except Exception:
                log.exception("Failed to restore abstract_reasoning_layer")

        cps_data = data.get("cognitive_problem_solver", {})
        if cps_data and cognitive_problem_solver is not None:
            try:
                cognitive_problem_solver.restore(cps_data)
            except Exception:
                log.exception("Failed to restore cognitive_problem_solver")

        if saved_dims != target_dim:
            log.info("Dimension mismatch: %d → %d (vectors padded)", saved_dims, target_dim)

        return True
    except Exception:
        log.exception("Load failed")
        return False
