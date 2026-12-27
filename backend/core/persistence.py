from __future__ import annotations

import base64
import json
import hashlib
import logging
import os
import tempfile
import time
from contextlib import nullcontext
from typing import Any, Dict, Iterable

import numpy as np

from core.adaptation_memory import AdaptationEvent, AdaptationTracker
from core.attention_mechanism import AttentionMechanism
from core.autonomy_module import AutonomyModule
from core.budget_manager import BudgetManager
from core.coherence_engine import CoherenceEngine
from core.cognitive_engine import CognitiveEngine
from core.communication_api import CommunicationAPI
from core.curiosity_engine import CuriosityEngine
from core.error_evaluator import ErrorEvaluator
from core.error_handling import log_silent_error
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
from core.persistence_safety import (
    StateOutcome,
    atomic_write,
    integrity_warnings,
    note_boot_verification_in_meta,
    record_write,
    recovery_transaction,
    select_recovery_candidate,
    validate_state_dict,
)
from models.neuron import Connection, Neuron, SynapticTrace
from models.state import AutonomyPhase, LanguageState, OutputQualityMetric, ProgressionVectorAdvanced, SystemState

log = logging.getLogger("aeon")

SAVE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "state.json")

# PHASE 2 §16 — schema version of the persisted state envelope.
_STATE_SCHEMA_VERSION = 2
# Monotonic per-process state version used in the journal/manifest.
_state_version_counter = 0


def current_state_version() -> int:
    """Public read-only accessor for the persistence journal counter."""
    return _state_version_counter


def _seed_state_version(data: dict) -> None:
    """Continue the persisted state version across restarts.

    state_version is a monotonic, PERSISTENT journal counter: the counter is
    seeded from the last persisted _meta.state_version on load, so restarts
    keep incrementing instead of resetting to 1. New/empty state.json (no
    _meta) seeds from 0, making the first full save version 1."""
    global _state_version_counter
    try:
        meta = data.get("_meta") or {}
        _state_version_counter = int(meta.get("state_version", 0))
    except (TypeError, ValueError):
        _state_version_counter = 0


# --- S9: versioned capability history -------------------------------------
# _meta.capability_history records WHAT changed in the capability surface at
# each state version (stato t -> t+1 diff). Repeated saves with an unchanged
# capability set produce NO new entry, keeping the full blob byte-stable.
_CAPABILITY_HISTORY_MAX = 200
_capability_history: list = []
_last_capability_snapshot: Optional[dict] = None


def _normalize_capabilities(capabilities: Optional[dict]) -> dict:
    """Top-level capability map rendered deterministically for diffing:
    {name: json.dumps(value, sort_keys)} — order/serialization independent."""
    out: dict = {}
    for k, v in (capabilities or {}).items():
        try:
            out[str(k)] = json.dumps(v, sort_keys=True, default=_to_serializable)
        except Exception:
            out[str(k)] = str(v)
    return out


def _diff_capabilities(previous: Optional[dict], current: dict) -> Dict[str, Any]:
    added = sorted(k for k in current if previous is None or k not in previous)
    removed = sorted(k for k in previous if k not in current) if previous else []
    changed = sorted(
        k for k in current
        if previous is not None and k in previous and previous[k] != current[k]
    )
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "same": bool(previous is not None and not added and not removed and not changed),
    }


def _update_capability_history(state_version: int, now: float,
                               capabilities: Optional[dict], meta: dict) -> None:
    """Diff current capabilities against the previous snapshot and append a
    chrono entry when the surface moved (S9). Repeated saves with an unchanged
    capability set add nothing, keeping the blob byte-stable."""
    global _last_capability_snapshot, _capability_history
    current = _normalize_capabilities(capabilities)
    diff = _diff_capabilities(_last_capability_snapshot, current)
    _last_capability_snapshot = current
    if diff["same"]:
        return  # no surface move since the last tracked snapshot
    entry = {
        "state_version": int(state_version),
        "ts": now,
        "added": diff["added"][:50],
        "removed": diff["removed"][:50],
        "changed": diff["changed"][:50],
    }
    _capability_history.append(entry)
    if len(_capability_history) > _CAPABILITY_HISTORY_MAX:
        _capability_history = _capability_history[-_CAPABILITY_HISTORY_MAX:]
    meta["capability_history"] = _capability_history


def _seed_capability_history(data: dict) -> None:
    """Restore history from the persisted _meta on load (S9); the snapshot is
    re-seeded at the next full save."""
    global _capability_history, _last_capability_snapshot
    meta = data.get("_meta") or {}
    hist = meta.get("capability_history") or []
    _capability_history = list(hist)
    _last_capability_snapshot = None

# --- Sidecar asset store -----------------------------------------------------
# Heavy payloads (embedding vectors, raw file contents) are persisted OUTSIDE
# the state.json blob into a companion "state_assets/" directory, keyed by a
# stable signature. state.json keeps only lightweight references, so the JSON
# stays small and cheap to rewrite on every full save.
_ASSET_DIR = os.path.join(os.path.dirname(SAVE_PATH), "state_assets")


def asset_dir() -> str:
    """Asset directory, always consistent with the CURRENT ``SAVE_PATH``.

    ``_ASSET_DIR`` stays a supported override seam (conftest / m8_isolation /
    test_benchmark set it next to ``SAVE_PATH``), but the two must never
    diverge: assets written beside a *different* blob are both unreachable and a
    silent way to touch the live state_assets/. So an override that disagrees
    with the path derived from ``SAVE_PATH`` is reported and the derived one
    wins.
    """
    derived = os.path.join(os.path.dirname(SAVE_PATH), "state_assets")
    if _ASSET_DIR != derived:
        log.warning(
            "asset dir override disagrees with SAVE_PATH; using the derived path",
            extra={"override": _ASSET_DIR, "derived": derived, "save_path": SAVE_PATH},
        )
        return derived
    return _ASSET_DIR


_last_vocab_sig = None
_saved_file_assets = set()
# prefix -> signature to keep. A sidecar is retired only after the state.json
# that references the new signature has been committed: pruning during the
# prepare phase deleted the asset the still-current state pointed to.
_pending_sidecar_prunes: Dict[str, str] = {}


def _asset_write(name: str, data: Any) -> None:
    path = os.path.join(asset_dir(), name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.", suffix=".tmp",
        dir=os.path.dirname(path),
    )
    try:
      with os.fdopen(fd, "w") as f:
        json.dump(data, f, separators=(",", ":"), default=_to_serializable)
        f.flush()
        os.fsync(f.fileno())
      os.replace(tmp, path)
      from core.persistence_safety import fsync_directory
      fsync_directory(os.path.dirname(path))
    except Exception:
      try:
        os.unlink(tmp)
      except FileNotFoundError:
        pass
      raise


def _asset_read(name: str, default: Any = None) -> Any:
    try:
        with open(os.path.join(asset_dir(), name), "r") as f:
            return json.load(f)
    except Exception:
        return default


def _asset_exists(name: str) -> bool:
    return os.path.isfile(os.path.join(asset_dir(), name))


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
        for name in os.listdir(asset_dir()):
            if not name.startswith(prefix):
                continue
            if name == current:
                continue
            try:
                os.remove(os.path.join(asset_dir(), name))
            except OSError:
                pass
    except OSError:
        pass


def _flush_pending_sidecar_prunes() -> None:
    """Retire superseded sidecars after a successful commit.

    Called only from ``_commit_snapshot`` once the state document is on disk,
    so the asset set on disk is always a superset of what the canonical state
    references. A failed commit leaves every pending prune queued and every
    old artifact readable.
    """
    for prefix in list(_pending_sidecar_prunes):
        keep = _pending_sidecar_prunes.get(prefix)
        if not keep:
            _pending_sidecar_prunes.pop(prefix, None)
            continue
        _prune_sidecars(prefix, keep=keep)
        if _pending_sidecar_prunes.get(prefix) == keep:
            _pending_sidecar_prunes.pop(prefix, None)


def _restore_vocabulary(engine: Any, vocab_data: Any,
                       saved_dims: int, target_dim: int) -> None:
    """Repopulate ``engine.vocab`` from whichever representation was saved.

    Inline dicts are the legacy shape; ``asset:<sig>`` points at a
    ``vocab_<sig>.json`` sidecar. A reference to a sidecar that is not on disk
    is an integrity failure, not a fresh install: it is logged as
    ``VOCAB_ASSET_MISSING`` and the vocabulary stays empty, which is visible
    degradation rather than a silent substitution of ``{}``.
    """
    engine.vocab.clear()

    def _put(items: Dict[str, Any]) -> None:
        for token, vec in items.items():
            v = _from_serializable(vec)
            if saved_dims != target_dim:
                v = _maybe_pad(v, target_dim)
            engine.vocab[token] = v

    if isinstance(vocab_data, dict) and vocab_data:
        _put(vocab_data)
    elif isinstance(vocab_data, str) and vocab_data.startswith("asset:"):
        sig = vocab_data.split(":")[-1]
        asset = _asset_read("vocab_{}.json".format(sig), None)
        if asset is None:
            log.error(
                "VOCAB_ASSET_MISSING: state references vocab_%s.json "
                "but the sidecar is absent; the vocabulary will load "
                "empty and the language layer is degraded",
                sig,
            )
            return
        _put(asset)


def _extract_cognitive_engine(engine: Any) -> Dict:
    global _last_vocab_sig
    vocab = getattr(engine, "vocab", {}) or {}
    sig = _vocab_signature(vocab)
    if sig and sig != _last_vocab_sig:
        _asset_write("vocab_{}.json".format(sig),
                     {t: _to_serializable(v) for t, v in vocab.items()})
        # Retirement is deferred to the commit: the sidecar currently named by
        # state.json stays on disk until the document that references this new
        # signature has been atomically written. Pruning here (prepare phase)
        # made a failed commit leave a dangling reference and silently emptied
        # the vocabulary on the next boot.
        _pending_sidecar_prunes["vocab_"] = sig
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
# Generation-safe dirty tracking (hardening Fix A): each `mark_dirty` bumps a
# global counter and records per-module generations. A snapshot taken on the
# caller thread records the generations it serialised; `_clear_dirty_since`
# then only clears modules whose generation is UNCHANGED since that snapshot,
# so a module mutated by a worker thread *during* the write stays dirty and is
# re-serialised on the next save (no torn/partially-serialised snapshot and no
# silent loss of concurrent mutations).
_dirty_generation: Dict[str, int] = {}
_dirty_counter: int = 0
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
    "concept_formation", "symbol_memory",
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
    "evolution_history",
    "source_continuum",
    "knowledge_reuse",
    "behavioral_adaptation",
    "evolutionary_continuity",
    "cognitive_adaptation",
    "reasoning_policy",
    "strategy_exploration_policy",
    "strategy_comparison_store",
]
_last_full_save: float = 0.0
_FORCE_SAVE_INTERVAL = 30.0
_module_json_cache: Dict[str, str] = {}


def mark_dirty(module_key: str) -> None:
    global _dirty_counter
    _dirty_counter += 1
    if module_key == "*":
        _dirty_modules.update(_ALL_MODULE_KEYS)
    else:
        _dirty_modules.add(module_key)
    _dirty_generation[module_key] = _dirty_counter


def _clear_dirty_since(generations: Dict[str, int]) -> None:
    """Clear the dirty set, but keep every module whose generation advanced
    past the generations captured at serialisation time, so a mutation that
    raced with the write is persisted on the next pass.

    `recorded == 0` marks a module that had no recorded mutation when the
    snapshot was taken: it clears unless a later `mark_dirty` advanced its
    generation past 0."""
    if not generations:
        _dirty_modules.clear()
        _dirty_generation.clear()
        return
    for key in list(_dirty_modules):
        recorded = generations.get(key)
        if recorded is not None and _dirty_generation.get(key, recorded) == recorded:
            _dirty_modules.discard(key)
            _dirty_generation.pop(key, None)
    for key in list(_dirty_generation):
        if key not in _dirty_modules:
            _dirty_generation.pop(key, None)


def _dirty_generations_for(dirty_keys: Iterable[str]) -> Dict[str, int]:
    return {k: _dirty_generation.get(k, _dirty_counter) for k in dirty_keys}


def is_dirty() -> bool:
    """True when at least one module has unsaved in-memory mutations.

    Single source of truth for the dirty contract (M4): `persist()` decides
    whether to save by observing `_dirty_modules`, never a separate counter.
    """
    return bool(_dirty_modules)


# AEON_COMPACT_STATE (default OFF; 1/true/yes/on): a 1-D array is written as
# the base64 of its little-endian float64 bytes. Restore always produced
# float64, so the restored array is bit-for-bit the one the list format gives;
# the decoder reads both formats whatever the flag. Measured on a copy of the
# live state: 65.6 -> 48.2 MB, json.dumps 0.58 -> 0.12 s. A blob written with
# the flag on is not readable by older code: turn it off and re-save first.
_COMPACT_STATE_FLAG = "AEON_COMPACT_STATE"


def _compact_state_enabled() -> bool:
    return os.environ.get(_COMPACT_STATE_FLAG, "").strip().lower() in ("1", "true", "yes", "on")


def _to_serializable(obj):
    if isinstance(obj, np.ndarray):
        if obj.ndim == 1 and _compact_state_enabled():
            raw = np.asarray(obj, dtype="<f8").tobytes()
            return {"__numpy__": True, "b64f64": base64.b64encode(raw).decode("ascii")}
        return {"__numpy__": True, "data": obj.tolist()}
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer, np.bool_)):
        return int(obj) if isinstance(obj, np.integer) else bool(obj)
    return obj


def _from_serializable(obj):
    if isinstance(obj, dict) and obj.get("__numpy__"):
        if "b64f64" in obj:
            raw = base64.b64decode(obj["b64f64"])
            return np.frombuffer(raw, dtype="<f8").astype(np.float64)
        return np.array(obj["data"], dtype=np.float64)
    return obj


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
        processing_type=d.get("processing_type", "general"),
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
        "knowledge_state": item.knowledge_state,
        "status": getattr(item.status, "value", item.status),
        "version": int(item.version),
    }


def _knowledge_from_dict(d: Dict) -> KnowledgeItem:
    from core.evolutionary_memory import KnowledgeItem, KnowledgeStatus

    item = KnowledgeItem(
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
        knowledge_state=d.get("knowledge_state", "observation"),
        status=KnowledgeStatus(d.get("status", "uncertain")),
        version=int(d.get("version", 1)),
    )
    return item


_MAX_BACKUPS = 5


def _cleanup_old_backups():
    """PHASE 2 — rotation that never removes recovery artifacts or the only
    valid backup, and never runs inside a live save transaction."""
    from core.persistence_safety import safe_cleanup_backups
    try:
        safe_cleanup_backups(SAVE_PATH, max_backups=_MAX_BACKUPS)
    except Exception:
        log.exception("safe backup rotation failed")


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
    symbol_memory = kwargs.get("symbol_memory")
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
    evolution_history = kwargs.get("evolution_history")
    source_continuum = kwargs.get("source_continuum")
    knowledge_reuse = kwargs.get("knowledge_reuse")
    behavioral_adaptation = kwargs.get("behavioral_adaptation")
    evolutionary_continuity = kwargs.get("evolutionary_continuity")
    cognitive_adaptation = kwargs.get("cognitive_adaptation")
    reasoning_policy = kwargs.get("reasoning_policy")
    strategy_exploration_policy = kwargs.get("strategy_exploration_policy")
    strategy_comparison_store = kwargs.get("strategy_comparison_store")

    extractors = {
        "cognitive_engine": lambda: _extract_cognitive_engine(engine),
        "evolutionary_memory": lambda: {
            "ephemeral": [
                _knowledge_to_dict(item) for item in memory.ephemeral.items[-50:] if item is not None
            ],
            "ephemeral_hypotheses": [
                _knowledge_to_dict(item) for item in memory.ephemeral.hypotheses[-20:] if item is not None
            ],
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
                {
                    "reasoning_type": r.reasoning_type,
                    "premises": list(r.premises or []),
                    "conclusion": r.conclusion,
                    "confidence": r.confidence,
                    "supporting_evidence": list(getattr(r, "supporting_evidence", None) or []),
                    "knowledge_gaps": list(getattr(r, "knowledge_gaps", None) or []),
                }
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
        "concept_space": lambda: concept_space.serialize() if concept_space else {},
        "symbol_memory": lambda: symbol_memory.to_dict() if symbol_memory else {},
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
        "cognitive_lineage": lambda: lineage.get_state() if lineage else {},
        "cognitive_bootstrap": lambda: bootstrap.get_state() if bootstrap else {},
        "cognitive_capability": lambda: capability.get_state() if capability else {},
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
        "evolution_history": lambda: (
            evolution_history.get_state() if evolution_history else {}
        ),
        "source_continuum": lambda: (
            source_continuum.to_dict() if source_continuum else {}
        ),
        "knowledge_reuse": lambda: (
            knowledge_reuse.to_dict() if knowledge_reuse else {}
        ),
        "behavioral_adaptation": lambda: (
            behavioral_adaptation.to_dict() if behavioral_adaptation else {}
        ),
        "evolutionary_continuity": lambda: (
            evolutionary_continuity.to_dict() if evolutionary_continuity else {}
        ),
        "cognitive_adaptation": lambda: (
            cognitive_adaptation.to_dict() if cognitive_adaptation else {}
        ),
        "reasoning_policy": lambda: (
            reasoning_policy.to_dict() if reasoning_policy else {}
        ),
        "strategy_exploration_policy": lambda: (
            strategy_exploration_policy.to_dict() if strategy_exploration_policy else {}
        ),
        "strategy_comparison_store": lambda: (
            strategy_comparison_store.to_dict() if strategy_comparison_store else {}
        ),
    }

    extractor = extractors.get(module_key)
    if not extractor:
        return None
    try:
        return extractor()
    except Exception:
        log.exception("Failed to extract module %s", module_key)
        return None


def _extract_module_data_with_retry(module_key: str, **kwargs) -> dict | None:
    """Extract a module paying the RuntimeError retry tax.

    Some extractors iterate over live engine structures from a background
    thread (e.g. memory maturation / self-correction mutating
    ``evolutionary_memory``) while a save thread snapshots them, which can
    raise the GIL-held 'RuntimeError: dictionary changed size during
    iteration'. Retry once after a short yield so a concurrent mutation
    finishes before we give up and mark the snapshot as failed.
    """
    try:
        return _extract_module_data(module_key, **kwargs)
    except RuntimeError:
        time.sleep(0.05)
        return _extract_module_data(module_key, **kwargs)


class _PreparedSave:
    """Frozen snapshot of the serialised state, produced on the CALLER
    thread and committed by a worker thread. No module object is kept alive
    post-serialisation; only the JSON strings and the dirty generations
    captured *before* serialisation travel across the thread boundary."""

    __slots__ = ("parts", "full_json", "is_full", "generations", "now", "expected_version")

    def __init__(self, parts, full_json, is_full, generations, now, expected_version):
        self.parts = parts
        self.full_json = full_json
        self.is_full = is_full
        self.generations = generations
        self.now = now
        self.expected_version = expected_version


def _prepare_snapshot(kwargs: dict, force_full: bool = False) -> _PreparedSave | None:
    """Serialise the dirty modules into the JSON cache (CALLER thread).

    Never touches the disk, never blocks the writer thread, and never clears
    the dirty set. Returns the prepared payload (or None when no write is
    due). The dirty generations are captured BEFORE serialisation so that any
    ``mark_dirty`` racing with the write keeps that module dirty afterwards.
    """
    global _dirty_counter

    now = time.time()
    is_full_save = (
        force_full
        or not _dirty_modules
        or (now - _last_full_save) >= _FORCE_SAVE_INTERVAL
        or not os.path.exists(SAVE_PATH)
    )

    if is_full_save:
        dirty_keys = set(_ALL_MODULE_KEYS)
        _dirty_modules.update(dirty_keys)
    else:
        dirty_keys = set(_dirty_modules)

    if not dirty_keys:
        return None

    generations = {k: _dirty_generation.get(k, 0) for k in dirty_keys}

    for key in list(_dirty_modules):
        data = _extract_module_data_with_retry(key, **kwargs)
        if data is not None:
            _module_json_cache[key] = json.dumps(
                data, separators=(",", ":"), default=_to_serializable
            )

    parts = []
    for key in _ALL_MODULE_KEYS:
        cached = _module_json_cache.get(key)
        if cached is not None:
            parts.append(f'"{key}":{cached}')

    full_json = None
    expected_version = None
    if is_full_save:
        expected_version = _state_version_counter + 1
        now = time.time()
        return _PreparedSave(
            parts=parts,
            full_json=None,
            is_full=True,
            generations=generations,
            now=now,
            expected_version=expected_version,
        )

    return _PreparedSave(
        parts=parts,
        full_json=None,
        is_full=False,
        generations=generations,
        now=now,
        expected_version=None,
    )


def _build_full_json(prepared: _PreparedSave, kwargs: dict) -> str:
    """Build the full JSON payload (still caller thread — needs the counter
    and the live self_model for the capability-history bookkeeping)."""
    global _state_version_counter

    if not prepared.is_full:
        return ""
    _state_version_counter += 1
    meta_obj = {
        "schema_version": _STATE_SCHEMA_VERSION,
        "state_version": prepared.expected_version,
        "written_at": prepared.now,
    }
    # S9 — versioned capability chronology: append the stato t -> t+1
    # diff only when the capability surface actually moved.
    sm = kwargs.get("self_model")
    _update_capability_history(
        prepared.expected_version, prepared.now,
        sm.capabilities if sm is not None else None,
        meta_obj,
    )
    _meta = json.dumps(meta_obj, separators=(",", ":"))
    return "{" + ",".join(prepared.parts + [f'"_meta":{_meta}']) + "}"


def _validated_full_state(data: Any):
    """Commit-time validator: hard schema/semantics, soft degradation warnings.

    Runs inside the atomic write on the already-parsed payload, so the
    degradation report costs no extra parse and cannot race the written bytes.
    """
    ok, issues = validate_state_dict(data)
    if ok:
        for warning in integrity_warnings(data):
            log.warning("STATE_INTEGRITY: %s", warning)
    return ok, issues


def _commit_snapshot(prepared: _PreparedSave, full_json: str) -> bool:
    """Atomically write the prepared payload and clear the observed dirty set
    (WORKER thread). Only runs after a successful atomic_write + record_write,
    so a failed write keeps the dirty set intact for the next retry.

    Returns True when the document actually reached the disk; a non-full pass
    refreshes the in-memory cache only and returns False, which is what lets
    the caller keep dependent sidecars from running ahead of the canonical.
    """
    global _last_full_save

    if not prepared.is_full:
        return False
    now = prepared.now
    payload_hash = atomic_write(
        SAVE_PATH, full_json,
        validator=_validated_full_state,
        validate_raw=True,
        backup_before_replace=True,
    )
    _last_full_save = now
    _cleanup_old_backups()
    record_write(
        SAVE_PATH, payload_hash, _STATE_SCHEMA_VERSION,
        writer="aeon-persist",
        state_version=prepared.expected_version,
    )
    # The state that references the new sidecar is now durable: only here is
    # it safe to retire the artifact the previous state pointed to.
    _flush_pending_sidecar_prunes()
    _clear_dirty_since(prepared.generations)
    return True


def _save_incremental(kwargs: dict, force_full: bool = False) -> bool:
    """Synchronous save (M4/g1 contract for the direct test path).

    Hardening Fix A: serialisation now happens on the calling thread
    (`_prepare_snapshot`) and only the bounded, module-free payload is handed
    to `_commit_snapshot`; the historical single-writer semantics are
    unchanged. Exceptions propagate to `save_state` exactly as before.

    Returns True only when a full document was committed to disk.
    """
    prepared = _prepare_snapshot(kwargs, force_full=force_full)
    if prepared is None:
        return False
    try:
        full_json = _build_full_json(prepared, kwargs)
        return _commit_snapshot(prepared, full_json)
    except Exception:
        log.exception("Incremental save failed")
        raise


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
    symbol_memory: "SymbolMemory" | None = None,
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
    evolution_history: Any | None = None,
    source_continuum: Any | None = None,
    knowledge_reuse: Any | None = None,
    behavioral_adaptation: Any | None = None,
    evolutionary_continuity: Any | None = None,
    cognitive_adaptation: Any | None = None,
    reasoning_policy: Any | None = None,
    strategy_exploration_policy: Any | None = None,
    strategy_comparison_store: Any | None = None,
    force_full: bool = False,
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
            symbol_memory=symbol_memory,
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
            evolution_history=evolution_history,
            source_continuum=source_continuum,
            knowledge_reuse=knowledge_reuse,
            behavioral_adaptation=behavioral_adaptation,
            evolutionary_continuity=evolutionary_continuity,
            cognitive_adaptation=cognitive_adaptation,
            reasoning_policy=reasoning_policy,
            strategy_exploration_policy=strategy_exploration_policy,
            strategy_comparison_store=strategy_comparison_store,
        )
        _save_incremental(kwargs, force_full=force_full)
    except Exception:
        log.exception("Save failed")
        raise


def _restore_ontology(ont_data: Dict, ontology: "OntologyEngine") -> Dict[str, int]:
    """Restore ontology nodes through the quality gate, remapping relation ids.

    Two defects are closed here:

    * ontology nodes bypassed the gate the KG restore already applies, so the
      stored 730 included 390 labels the current quality contract rejects
      ("che non", "della lingua", "Come"). They are skipped, never mutated on
      disk by this function; the boot log reports the count.
    * ``relate`` was called with the *saved* node ids, but ``_add_node`` mints
      a new id, so every restored relation pointed at a non-existent endpoint
      and ``relate`` dropped it silently. With 0 stored relations the bug was
      invisible; the relation feed added on import would not have survived a
      restart. Endpoints are now translated through ``id_map``.

    Returns ``{"nodes", "dropped", "relations"}`` for the boot log.
    """
    qcl = None
    try:
        from core.quality_contract import get_quality_contract_layer

        qcl = get_quality_contract_layer()
    except Exception:
        qcl = None

    id_map: Dict[str, str] = {}
    dropped = 0
    for nd in ont_data.get("nodes", []):
        nd["embedding"] = _from_serializable(nd.get("embedding", {}))
        name = nd.get("name", "")
        if qcl is not None and not qcl.concept_allowed(
            name, confidence=float(nd.get("confidence", 0.5)),
        ):
            log.warning("Ontology restore: scartato nodo rumore '%s' (QCL)", name)
            dropped += 1
            continue
        nid = ontology._add_node(
            name, nd["node_type"], nd["kind"],
            nd.get("embedding"), nd.get("description", ""),
            nd.get("confidence", 0.5), nd.get("source", "restored"),
            nd.get("properties"), nd.get("aliases", []),
        )
        id_map[nd.get("id")] = nid

    from core.ontology_engine import RelationType

    linked = 0
    for rd in ont_data.get("relations", []):
        source_id = id_map.get(rd.get("source_id"))
        target_id = id_map.get(rd.get("target_id"))
        if not source_id or not target_id:
            continue
        try:
            relation_type = RelationType(rd.get("relation_type"))
        except ValueError:
            relation_type = RelationType.RELATED
        rid = ontology.relate(
            source_id, target_id, relation_type,
            rd.get("weight", 0.5), rd.get("confidence", 0.5),
            rd.get("source", "restored"), rd.get("evidence", []),
        )
        if rid:
            linked += 1
    return {"nodes": len(id_map), "dropped": dropped, "relations": linked}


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
            "aliases": list(n.aliases),
            "canonical_id": n.canonical_id,
            "evidence_ids": list(n.evidence_ids),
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
            "obsolete": e.obsolete,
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
    """PHASE 2 — schema+semantics validation (fail-closed, no 3-key shortcut).

    Backward-compatible signature kept for existing callers.
    """
    from core.persistence_safety import validate_state_dict
    ok, _ = validate_state_dict(data)
    return ok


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
    """PHASE 2 — best *valid* backup (prefix-recoverable allowed), not merely
    the most recent. Raises nothing: returns None when nothing is usable."""
    from core.persistence_safety import _list_backups
    best = select_recovery_candidate(_list_backups(SAVE_PATH))
    return best.path if best is not None else None


def recover_state() -> bool:
    """PHASE 2 — fail-closed recovery transaction.

    Returns True when the current state (or a validated recovery) is usable.
    Raises RecoveryRequired/NoValidBackup instead of silently booting an empty
    state when the state is corrupted and no valid backup exists.
    """
    if not os.path.exists(SAVE_PATH):
        return False  # MISSING_STATE -> legitimate fresh start
    result = recovery_transaction(SAVE_PATH)
    if result.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY,
                          StateOutcome.RECOVERED):
        return True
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
    symbol_memory: "SymbolMemory" | None = None,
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
    evolution_history: Any | None = None,
    source_continuum: Any | None = None,
    knowledge_reuse: Any | None = None,
    behavioral_adaptation: Any | None = None,
    evolutionary_continuity: Any | None = None,
    cognitive_adaptation: Any | None = None,
    reasoning_policy: Any | None = None,
    strategy_exploration_policy: Any | None = None,
    strategy_comparison_store: Any | None = None,
) -> bool:
    if not os.path.exists(SAVE_PATH):
        return False
    if not recover_state():
        return False
    try:
        with open(SAVE_PATH, "r") as f:
            data = json.load(f)

        _seed_state_version(data)
        _seed_capability_history(data)

        # S2 — surface the boot-time journal crosscheck state so an out-of-band
        # state swap is never silently invisible (recovery_transaction already
        # recorded the report; mismatch also logged at ERROR + optional hard
        # gate AEON_ENFORCE_JOURNAL=1). Only injected when not clean, so normal
        # boots keep the persisted blob byte-stable.
        note_boot_verification_in_meta(data)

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
            _restore_vocabulary(engine, ce.get("vocab", {}), saved_dims, target_dim)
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

        sm_data = data.get("symbol_memory")
        if sm_data and symbol_memory:
            symbol_memory.restore(sm_data)

        ont_data = data.get("ontology_engine", {})
        if ont_data and ontology:
            _ont_stats = _restore_ontology(ont_data, ontology)
            log.info(
                "Ontology restore: %d nodi, %d scartati (QCL), %d relazioni",
                _ont_stats["nodes"], _ont_stats["dropped"],
                _ont_stats["relations"],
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
                            nd.get("properties"), nd.get("aliases", []),
                            evidence_ids=nd.get("evidence_ids"),
                            canonical_id=nd.get("canonical_id"),
                        )
                        n = knowledge_graph.nodes[nid]
                        saved_id = nd.get("id", nid)
                        if saved_id != nid:
                            n.id = saved_id
                            knowledge_graph.nodes[saved_id] = knowledge_graph.nodes.pop(nid)
                            knowledge_graph._node_index[n.label.lower().strip()] = saved_id
                            if n.canonical_id:
                                knowledge_graph._canonical_index[n.canonical_id] = saved_id
                            # aliases may have been indexed under the temporary
                            # nid; rebind them so resolution survives the remap
                            for _a in n.aliases:
                                knowledge_graph._alias_index[_a.lower().strip()] = saved_id
                        n.created_at = nd.get("created_at", n.created_at)
                        n.updated_at = nd.get("updated_at", n.updated_at)
                        n.access_count = nd.get("access_count", 0)
                        n.examples = nd.get("examples", [])
                        n.sources = nd.get("sources", [])
                        n.consolidation_score = nd.get("consolidation_score", 0.0)
                        n.conversation_uses = nd.get("conversation_uses", 0)
                        n.verified = nd.get("verified", False)
                        for alias in nd.get("aliases", []) or []:
                            if n.add_alias(alias):
                                knowledge_graph._alias_index[alias.lower().strip()] = n.id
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
                        except Exception as exc:
                            log_silent_error("persistence", "internal", exc=exc)
                        eid = knowledge_graph.add_edge(
                            ed["source_id"], ed["target_id"],
                            relation_type,
                            ed.get("weight", 0.5), ed.get("confidence", 0.5),
                            ed.get("source", "restored"), ed.get("evidence", []),
                            kind=ed.get("kind", "fact"),
                            premises=ed.get("premises", []),
                            rules=ed.get("rules", []),
                            sources=ed.get("sources", []),
                        )
                        if eid is not None:
                            edge = next(
                                (e for e in knowledge_graph.edges if e.id == eid),
                                None,
                            )
                            if edge is not None:
                                saved_edge_id = ed.get("id", eid)
                                if saved_edge_id != eid:
                                    edge.id = saved_edge_id
                                edge.created_at = ed.get("created_at", edge.created_at)
                                edge.last_used = ed.get("last_used", edge.last_used)
                                edge.metadata = ed.get("metadata", {}) or {}
                                edge.obsolete = bool(ed.get("obsolete", False))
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

        cs_data = data.get("concept_space", {})
        if cs_data and concept_space:
            try:
                concept_space.restore(cs_data)
            except Exception:
                log.exception("Failed to restore concept_space")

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

        eh_data = data.get("evolution_history", {})
        if eh_data and evolution_history is not None:
            try:
                evolution_history.restore(eh_data)
            except Exception:
                log.exception("Failed to restore evolution_history")

        sc_data = data.get("source_continuum", {})
        if sc_data and source_continuum is not None:
            try:
                source_continuum.restore(sc_data)
            except Exception:
                log.exception("Failed to restore source_continuum")

        for name, store in [
            ("knowledge_reuse", knowledge_reuse),
            ("behavioral_adaptation", behavioral_adaptation),
            ("evolutionary_continuity", evolutionary_continuity),
            ("cognitive_adaptation", cognitive_adaptation),
            ("reasoning_policy", reasoning_policy),
            ("strategy_exploration_policy", strategy_exploration_policy),
            ("strategy_comparison_store", strategy_comparison_store),
        ]:
            sdata = data.get(name, {})
            if sdata and store is not None:
                try:
                    # P1.9 resilience: keep runtime (sidecar) evidence that is
                    # newer than the canonical snapshot. The store was loaded
                    # from its sidecar at construction; if the server was
                    # terminated after a runtime outcome but before the next
                    # canonical persist, a plain restore() would roll back that
                    # evidence (e.g. a learned strategy reorder). Snapshot the
                    # sidecar state first so the merge can re-apply anything
                    # the canonical lacks — canonical stays SSOT/authority.
                    runtime_before = (
                        store.to_dict()
                        if hasattr(store, "merge_runtime_state")
                        else None
                    )
                    store.restore(sdata)
                    if runtime_before and hasattr(store, "merge_runtime_state"):
                        store.merge_runtime_state(runtime_before)
                except Exception:
                    log.exception("Failed to restore %s", name)

        if saved_dims != target_dim:
            log.info("Dimension mismatch: %d → %d (vectors padded)", saved_dims, target_dim)

        return True
    except Exception:
        log.exception("Load failed")
        return False
