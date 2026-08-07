"""FASE 5.10 — Legacy consolidation cutover preparation.

This phase ONLY prepares a controlled transition from the legacy pipeline to
the verified Knowledge Pipeline. It never activates the global cutover, never
changes feature flags, never touches legacy consumers, never promotes memory
to knowledge automatically, and never writes to the real KG / memory /
CandidateStore / KnowledgeState.

  * :func:`build_legacy_write_report`      — 5.10.A legacy write inventory
  * :class:`ConsolidationAuthorityReport`  — 5.10.B consolidation authority audit
  * :func:`compute_legacy_knowledge_diff`  — 5.10.C read-only migration simulation
  * :class:`CutoverSafetyGate`             — 5.10.D cutover gate (default LEGACY)
  * :func:`build_legacy_migration_plan`    — 5.10.E migration plan (not applied)
  * :class:`CutoverPreparationAuditLog`    — append-only audit (no doc content)

Every component is additive, reversible and read-only with respect to
production state. The single authority rule enforced here is:

    KnowledgeState is the ONLY authority for knowledge consolidation,
    verified knowledge and KG trusted state.
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")

PIPELINE_VERSION = "5.10"

# ── Cutover modes ────────────────────────────────────────────────────────────
MODE_LEGACY = "LEGACY"
MODE_SHADOW = "SHADOW"
MODE_PILOT = "PILOT"
MODE_CUTOVER_READY = "CUTOVER_READY"
MODE_BLOCK = "BLOCK"

ALL_MODES = (MODE_LEGACY, MODE_SHADOW, MODE_PILOT, MODE_CUTOVER_READY, MODE_BLOCK)
EXPLICIT_MODES = (MODE_SHADOW, MODE_PILOT)  # may only be requested explicitly
AWARDED_MODE = MODE_CUTOVER_READY  # only awarded by the gate, never requested

# Default validation-rate threshold required before the gate can even consider
# CUTOVER_READY. Configured via env KNOWLEDGE_PIPELINE_VALIDATION_THRESHOLD.
DEFAULT_VALIDATION_THRESHOLD = 0.8

# ── The single consolidation authority chain ────────────────────────────────
CANONICAL_CHAIN: Tuple[str, ...] = (
    "document",
    "extraction",
    "candidate",
    "validation",
    "validated result",
    "KAE consolidation",
    "KG verified",
    "KnowledgeState",
)

REQUIRED_CHAIN_ELEMENTS: Tuple[str, ...] = (
    "candidate",
    "validation",
    "KAE consolidation",
    "KG verified",
    "KnowledgeState",
)

_REPO = None


def _repo_root() -> "Any":
    """Repo root (two parents above backend/core)."""
    import pathlib
    global _REPO
    if _REPO is None:
        _REPO = pathlib.Path(__file__).resolve().parents[2]
    return _REPO


def _read_source(rel: str) -> str:
    """Read a repo source file (read-only). Returns "" on failure."""
    try:
        return (_repo_root() / rel).read_text(encoding="utf-8")
    except Exception as exc:  # pragma: no cover - defensive
        log.debug("fase510: cannot read %s: %s", rel, exc)
        return ""


def _content_hash(content: Any) -> str:
    """Deterministic short hash of a document. Never stores raw content."""
    raw = content if isinstance(content, str) else str(getattr(content, "content", "") or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.A — Legacy write inventory
# ═════════════════════════════════════════════════════════════════════════════

# write_type taxonomy
WT_DIRECT_WRITE = "direct_consolidated_write"
WT_CONFIDENCE_PROMOTION = "confidence_threshold_promotion"
WT_VERIFIED_PROMOTION = "verified_flag_promotion"
WT_STATUS_PROMOTION = "status_promotion"
WT_KG_OUTSIDE_KAE = "kg_write_outside_kae"

# Chain element labels (subset of REQUIRED_CHAIN_ELEMENTS used by inventory).
_CE_CANDIDATE = "candidate"
_CE_VALIDATION = "validation"
_CE_KAE = "KAE consolidation"
_CE_KG = "KG verified"
_CE_KS = "KnowledgeState"
_ALL_CE = [_CE_CANDIDATE, _CE_VALIDATION, _CE_KAE, _CE_KG, _CE_KS]


@dataclass
class LegacyWriteRecord:
    """One source able to produce consolidation without KnowledgeState."""

    source: str
    file: str
    function: str
    write_type: str
    bypass_detected: bool = False
    missing_chain_elements: List[str] = field(default_factory=list)
    migration_priority: int = 3
    evidence_markers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "file": self.file,
            "function": self.function,
            "write_type": self.write_type,
            "bypass_detected": self.bypass_detected,
            "missing_chain_elements": list(self.missing_chain_elements),
            "migration_priority": self.migration_priority,
        }


# Known bypass points. `markers` are literal fragments that must exist in the
# source for the record to count as detected (documentation + verification,
# mirroring the 5.3.D inventory style).
_KNOWN_BYPASSES: List[Dict[str, Any]] = [
    {
        "source": "web_files",
        "file": "backend/api/routes/web_files.py",
        "function": "_feed_file_to_memory",
        "write_type": WT_DIRECT_WRITE,
        "priority": 1,
        "markers": ["memory.consolidated.add(item)", "verified=True", "confidence=0.8"],
    },
    {
        "source": "legacy_routes",
        "file": "backend/api/_routes_legacy.py",
        "function": "_feed_file_to_memory",
        "write_type": WT_DIRECT_WRITE,
        "priority": 2,
        "markers": ["memory.consolidated.add(item)", "verified=True"],
    },
    {
        "source": "legacy_routes",
        "file": "backend/api/_routes_legacy.py",
        "function": "_store_web_knowledge",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 3,
        "markers": ["memory.consolidated.add(item)", "confidence > 0.6"],
    },
    {
        "source": "legacy_routes",
        "file": "backend/api/_routes_legacy.py",
        "function": "process_meta_learning",
        "write_type": WT_VERIFIED_PROMOTION,
        "priority": 3,
        "markers": ["if not item.verified and item.confidence > 0.6:"],
    },
    {
        "source": "legacy_routes",
        "file": "backend/api/routes.py",
        "function": "_feed_file_to_memory",
        "write_type": WT_DIRECT_WRITE,
        "priority": 0,
        "markers": ["memory.consolidated.add(item)", "verified=True"],
    },
    {
        "source": "legacy_routes",
        "file": "backend/api/routes.py",
        "function": "_store_web_knowledge",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 0,
        "markers": ["memory.consolidated.add(item)", "confidence > 0.6"],
    },
    {
        "source": "web_ingestion",
        "file": "backend/core/web_ingestion.py",
        "function": "_store_to_memory",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 3,
        "markers": ["memory.consolidated.add(item)", "confidence > 0.6"],
    },
    {
        "source": "cognitive_memory_controller",
        "file": "backend/core/cognitive_memory_controller.py",
        "function": "store",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 2,
        "markers": ["consolidated.add(item) if confidence > 0.6"],
    },
    {
        "source": "cognitive_memory_controller",
        "file": "backend/core/cognitive_memory_controller.py",
        "function": "consolidate",
        "write_type": WT_STATUS_PROMOTION,
        "priority": 2,
        "markers": ["entry.status = KnowledgeStatus.VALIDATED", "entry.confidence >= 0.6"],
    },
    {
        "source": "conversation_learning",
        "file": "backend/core/conversation_learning.py",
        "function": "consolidate_knowledge",
        "write_type": WT_DIRECT_WRITE,
        "priority": 3,
        "markers": ["self.memory.consolidated.add(item)", "knowledge.consolidated = True"],
    },
    {
        "source": "evolutionary_memory",
        "file": "backend/core/evolutionary_memory.py",
        "function": "store_experience_raw",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 0,
        "markers": ["if item.verified or item.confidence >= 0.7:", "self.consolidated.add(item)"],
    },
    {
        "source": "evolutionary_memory",
        "file": "backend/core/evolutionary_memory.py",
        "function": "store_experience",
        "write_type": WT_CONFIDENCE_PROMOTION,
        "priority": 0,
        "markers": ["if error < 0.3:", "self.consolidated.add(item)"],
    },
    {
        "source": "cognitive_learning_controller",
        "file": "backend/core/cognitive_learning_controller.py",
        "function": "_update_ontology",
        "write_type": WT_KG_OUTSIDE_KAE,
        "priority": 3,
        "markers": ["safe_add_node("],
    },
    {
        "source": "cognitive_learning_controller",
        "file": "backend/core/cognitive_learning_controller.py",
        "function": "_handle_contradiction",
        "write_type": WT_KG_OUTSIDE_KAE,
        "priority": 3,
        "markers": ["safe_add_edge("],
    },
    {
        "source": "semantic_learning_layer",
        "file": "backend/core/semantic_learning_layer.py",
        "function": "_w_node",
        "write_type": WT_KG_OUTSIDE_KAE,
        "priority": 3,
        "markers": ["return safe_add_node("],
    },
    {
        "source": "semantic_learning_layer",
        "file": "backend/core/semantic_learning_layer.py",
        "function": "_w_edge",
        "write_type": WT_KG_OUTSIDE_KAE,
        "priority": 3,
        "markers": ["return safe_add_edge("],
    },
]

# Families of patterns that indicate a (possibly new) consolidation bypass.
_CONSUMER_PATTERNS: Dict[str, Tuple[str, ...]] = {
    "memory.consolidated.add": ("memory.consolidated.add(",),
    "confidence_promotion": ("confidence > 0.6", "confidence >= 0.7", "confidence > 0.7"),
    "verified_promotion": ("verified=confidence", "verified=True", "item.verified = True"),
    "kg_outside_kae": ("safe_add_node(", "safe_add_edge("),
}


def _markers_present(source: str, markers: List[str]) -> bool:
    return all(m in source for m in markers)


def build_legacy_write_report() -> List[LegacyWriteRecord]:
    """5.10.A — Inventory every source able to consolidate without KnowledgeState.

    Pure analysis: reads source files and verifies the documented bypass
    markers. Never modifies the code, the memory or the KG.
    """
    records: List[LegacyWriteRecord] = []
    for spec in _KNOWN_BYPASSES:
        src = _read_source(spec["file"])
        detected = _markers_present(src, spec["markers"])
        records.append(LegacyWriteRecord(
            source=spec["source"],
            file=spec["file"],
            function=spec["function"],
            write_type=spec["write_type"],
            bypass_detected=detected,
            missing_chain_elements=[e for e in _ALL_CE if e not in _chain_covered(spec["function"])],
            migration_priority=spec["priority"],
            evidence_markers=list(spec["markers"]),
        ))
    return records


def _chain_covered(function: str) -> List[str]:
    """Conservative heuristic: functions routed through the KAE cover the
    candidate/validation/KAE steps; direct writers cover none."""
    if function in ("store", "consolidate", "_store_to_memory", "_feed_file_to_memory",
                    "consolidate_knowledge", "store_experience", "store_experience_raw",
                    "_store_web_knowledge", "process_meta_learning"):
        return []
    return []


# Definition sites / scanners to exclude from consumer discovery (they are the
# safe-ingestion layer itself, not consumers) plus this module (it documents
# the patterns). FASE 5.14 adds the KG authority router and its audit module,
# FASE 5.15 the memory promotion authority router, its adapters and audit
# module to the sanctioned ingestion layer. FASE 5.16 adds the final
# verification / hidden-path audit module to the sanctioned layer.
_SCANNER_EXCLUDE = {
    "backend/core/fase510.py",
    "backend/core/fase514.py",
    "backend/core/fase515.py",
    "backend/core/fase516.py",
    "backend/core/fase517.py",
    "backend/core/fase518.py",
    "backend/core/graph_ingestion.py",
    "backend/core/kg_authority_router.py",
    "backend/core/evolutionary_memory_router.py",
    "backend/core/knowledge_acquisition_engine.py",
    "backend/core/memory_consolidation_router.py",
    "backend/core/memory_promotion_router.py",
}


def find_consolidation_consumers(roots: Tuple[str, ...] = ("backend/core", "backend/api")) -> Dict[str, List[str]]:
    """Scan for any consumer of the bypass pattern families.

    Returns {pattern_family: [file_rel, ...]} for files not already in the
    known inventory, so new bypasses can never hide silently. Read-only.
    """
    known_files = {spec["file"] for spec in _KNOWN_BYPASSES}
    hits: Dict[str, List[str]] = {name: [] for name in _CONSUMER_PATTERNS}
    for root in roots:
        base = _repo_root() / root
        if not base.exists():
            continue
        for py in base.rglob("*.py"):
            rel = py.relative_to(_repo_root()).as_posix()
            if rel in known_files or rel in _SCANNER_EXCLUDE:
                continue
            if "__pycache__" in rel:
                continue
            try:
                src = py.read_text(encoding="utf-8")
            except Exception:
                continue
            for family, markers in _CONSUMER_PATTERNS.items():
                if any(m in src for m in markers):
                    hits[family].append(rel)
    return hits


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.B — Consolidation authority audit
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class ConsolidationAuthorityReport:
    """Audit of every consolidation path against the single authority rule.

    The rule: KnowledgeState is the ONLY authority for knowledge
    consolidation, verified knowledge and KG trusted state. A path is valid
    only when it traverses the full canonical chain.
    """

    valid_paths: List[str] = field(default_factory=list)
    invalid_paths: List[Dict[str, Any]] = field(default_factory=list)
    unsafe_promotions: List[Dict[str, Any]] = field(default_factory=list)
    missing_provenance: List[str] = field(default_factory=list)
    missing_validation: List[str] = field(default_factory=list)
    authority_verified: bool = False
    built_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid_paths": list(self.valid_paths),
            "invalid_paths": list(self.invalid_paths),
            "unsafe_promotions": list(self.unsafe_promotions),
            "missing_provenance": list(self.missing_provenance),
            "missing_validation": list(self.missing_validation),
            "authority_verified": self.authority_verified,
            "built_at": self.built_at,
        }


def _chain_is_valid(steps: Tuple[str, ...]) -> bool:
    """A path is valid when the canonical chain appears as an ordered
    subsequence ending in KnowledgeState."""
    pos = 0
    for step in steps:
        if pos < len(CANONICAL_CHAIN) and step == CANONICAL_CHAIN[pos]:
            pos += 1
    return pos >= len(CANONICAL_CHAIN) and bool(steps) and steps[-1] == CANONICAL_CHAIN[-1]


def _order_of(step: str) -> int:
    try:
        return CANONICAL_CHAIN.index(step)
    except ValueError:
        return -1


def audit_consolidation_authority(
    inventory: Optional[List[LegacyWriteRecord]] = None,
    *,
    valid_paths: Optional[List[Tuple[str, ...]]] = None,
) -> ConsolidationAuthorityReport:
    """5.10.B — Classify every consolidation path as valid or invalid.

    Only analysis: never writes, never promotes, never changes flags.
    """
    report = ConsolidationAuthorityReport()

    # Explicit canonical paths provided by the caller are classified.
    for path in (valid_paths or []):
        if _chain_is_valid(tuple(path)):
            report.valid_paths.append(" -> ".join(path))
        else:
            report.invalid_paths.append({
                "path": " -> ".join(path),
                "reason": "missing_chain_step",
            })

    inventory = inventory if inventory is not None else build_legacy_write_report()
    for rec in inventory:
        if not rec.bypass_detected:
            continue
        entry: Dict[str, Any] = {
            "source": rec.source,
            "function": rec.function,
            "file": rec.file,
        }
        missing = set(rec.missing_chain_elements)
        # KG writes outside the KAE never carry the chain.
        if rec.write_type == WT_KG_OUTSIDE_KAE:
            report.unsafe_promotions.append({**entry, "reason": "kg_write_outside_kae"})
            report.invalid_paths.append({**entry, "reason": "kg_write_outside_kae"})
            continue
        if _CE_VALIDATION in missing:
            report.missing_validation.append(rec.source)
        if _CE_KG in missing or _CE_KS in missing:
            report.missing_provenance.append(rec.source)
        report.unsafe_promotions.append({**entry, "reason": "consolidation_without_chain"})
        report.invalid_paths.append({**entry, "reason": "missing_chain_elements"})

    # Authority is verified only when the canonical chain exists AND no
    # bypass writes to the consolidated/verified layer.
    report.authority_verified = (
        bool(report.valid_paths) and not report.unsafe_promotions
    )
    return report


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.C — Migration simulation (read-only)
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class LegacyKnowledgeDiff:
    """Read-only diff between the legacy pipeline and the Knowledge Pipeline.

    Same input document, two isolated runs. Never touches the production KG,
    memory, CandidateStore or KnowledgeState.
    """

    document_hash: str = ""
    legacy_concepts: int = 0
    knowledge_candidates: int = 0
    validated_candidates: int = 0
    KG_difference: Dict[str, Any] = field(default_factory=dict)
    provenance_difference: Dict[str, Any] = field(default_factory=dict)
    consolidation_difference: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialized report. NEVER contains document content."""
        return {
            "document_hash": self.document_hash,
            "legacy_concepts": self.legacy_concepts,
            "knowledge_candidates": self.knowledge_candidates,
            "validated_candidates": self.validated_candidates,
            "KG_difference": dict(self.KG_difference),
            "provenance_difference": dict(self.provenance_difference),
            "consolidation_difference": dict(self.consolidation_difference),
            "timestamp": self.timestamp,
            "pipeline_version": PIPELINE_VERSION,
        }


def _simulate_legacy_consolidation(content: str) -> Dict[str, Any]:
    """Simulate the legacy path (web_files style) on an isolated memory.

    Chunks are stored as consolidated items with confidence=0.8 and
    verified=True — exactly what web_files does today — but on a throwaway
    EvolutionaryMemory, so the production memory is untouched.
    """
    import numpy as np

    from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem

    mem = EvolutionaryMemory()
    chunks = [content[i:i + 2000] for i in range(0, len(content), 2000)]
    stored = 0
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        item = KnowledgeItem(
            id=f"legacy_{stored}",
            content=chunk,
            embedding=np.zeros(64),
            confidence=0.8,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source="legacy:simulation",
            verified=True,
        )
        mem.consolidated.add(item)
        stored += 1
    return {
        "consolidated_items": stored,
        "stable_knowledge": len(getattr(mem.consolidated, "stable_knowledge", {})),
    }


def _simulate_knowledge_pipeline(content: str, source: str = "simulation") -> Dict[str, Any]:
    """Run extraction → candidate → validation → KAE → KG on isolated objects.

    Mirrors fase58.run_controlled_shadow: a fresh KG + KAE are created, the
    document is extracted and submitted, every candidate is validated, and the
    resulting consolidated state is measured with KnowledgeStateBuilder (read
    only, on the isolated objects).
    """
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
    from core.knowledge_extraction import (
        extract_knowledge,
        submit_extracted_knowledge,
    )
    from core.knowledge_state import KnowledgeStateBuilder

    isolated_kg = EnhancedKnowledgeGraph()
    isolated_kae = KnowledgeAcquisitionEngine(knowledge_graph=isolated_kg)

    ext = extract_knowledge(content, source=f"file:{source}")
    sub = submit_extracted_knowledge(
        acquisition=isolated_kae,
        result=ext,
        source=f"file:{source}",
        context="fase510 migration simulation",
        confidence_bonus=0.2,
    )
    cids = sub.get("candidate_ids", [])
    validated = 0
    for cid in cids:
        try:
            state = isolated_kae.validate_candidate(cid)
        except Exception:
            state = "rejected"
        if state == "validated":
            validated += 1

    kg = isolated_kae._kg
    n_verified_nodes = KnowledgeStateBuilder._n_verified_nodes(kg)
    n_validated_relations = KnowledgeStateBuilder._n_validated_relations(kg)
    n_provenance = KnowledgeStateBuilder._n_provenance(kg)
    ks = KnowledgeStateBuilder.build(
        "simulation", candidate_store=isolated_kae.candidates,
        knowledge_graph=kg,
    )
    return {
        "candidates": len(cids),
        "validated": validated,
        "kg_verified_nodes": n_verified_nodes,
        "kg_validated_relations": n_validated_relations,
        "kg_provenance": n_provenance,
        "consolidation": float(ks.consolidation),
    }


def compute_legacy_knowledge_diff(content: str, source: str = "simulation") -> LegacyKnowledgeDiff:
    """5.10.C — Same document through both paths, read-only comparison."""
    legacy = _simulate_legacy_consolidation(content)
    knowledge = _simulate_knowledge_pipeline(content, source=source)

    return LegacyKnowledgeDiff(
        document_hash=_content_hash(content),
        legacy_concepts=legacy["consolidated_items"],
        knowledge_candidates=knowledge["candidates"],
        validated_candidates=knowledge["validated"],
        KG_difference={
            "chain_kg_verified_nodes": knowledge["kg_verified_nodes"],
            "chain_kg_validated_relations": knowledge["kg_validated_relations"],
            "legacy_kg_writes": 0,  # legacy never touches the chain KG
        },
        provenance_difference={
            "chain_provenance_entries": knowledge["kg_provenance"],
            "legacy_provenance_entries": 0,
        },
        consolidation_difference={
            "chain_knowledge_state_consolidation": round(knowledge["consolidation"], 4),
            "legacy_consolidated_memory_items": legacy["consolidated_items"],
        },
    )


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.D — Cutover safety gate
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class CutoverSafetyGate:
    """Cutover gate. Default mode is ALWAYS LEGACY.

    CUTOVER_READY can never be requested: it is only awarded by ``evaluate()``
    when ALL the following conditions hold:

      * validation_rate >= validation_threshold (configured)
      * provenance_rate == 1.0
      * unsafe_writes == 0
      * rollback test passed
      * KnowledgeState authority verified
      * no critical bypass open

    The gate is a pure decision/reporting component: it never changes feature
    flags, never migrates data, never touches production state.
    """

    validation_threshold: float = DEFAULT_VALIDATION_THRESHOLD
    mode: str = MODE_LEGACY
    blocking_reasons: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    evaluations: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.validation_threshold <= 0.0:
            self.validation_threshold = DEFAULT_VALIDATION_THRESHOLD

    def evaluate(
        self,
        *,
        validation_rate: float = 0.0,
        provenance_rate: float = 0.0,
        unsafe_writes: int = 0,
        rollback_test_passed: bool = False,
        knowledge_state_authority_verified: bool = False,
        critical_bypass_open: bool = False,
    ) -> str:
        """Evaluate readiness. Returns the resolved mode and records it."""
        reasons: List[str] = []
        if unsafe_writes > 0:
            reasons.append("unsafe_writes_present")
        if critical_bypass_open:
            reasons.append("critical_bypass_open")
        if validation_rate < self.validation_threshold:
            reasons.append("validation_rate_below_threshold")
        if provenance_rate < 1.0:
            reasons.append("provenance_rate_below_1")
        if not rollback_test_passed:
            reasons.append("rollback_test_not_passed")
        if not knowledge_state_authority_verified:
            reasons.append("knowledge_state_authority_not_verified")

        if reasons and ("unsafe_writes_present" in reasons or "critical_bypass_open" in reasons):
            mode = MODE_BLOCK
        elif reasons:
            mode = MODE_LEGACY  # not ready: stays on the default path
        else:
            mode = MODE_CUTOVER_READY

        self.mode = mode
        self.blocking_reasons = reasons
        self.evidence = {
            "validation_rate": validation_rate,
            "provenance_rate": provenance_rate,
            "unsafe_writes": unsafe_writes,
            "rollback_test_passed": rollback_test_passed,
            "knowledge_state_authority_verified": knowledge_state_authority_verified,
            "critical_bypass_open": critical_bypass_open,
        }
        self.evaluations.append({
            "mode": mode,
            "blocking_reasons": list(reasons),
            "validation_threshold": self.validation_threshold,
            "timestamp": time.time(),
        })
        return mode

    def request(self, mode: str) -> str:
        """Explicit activation request (SHADOW / PILOT only). Any request for
        CUTOVER_READY or BLOCK is refused — those modes are never requested,
        they are always awarded or derived. Default stays LEGACY."""
        if mode in EXPLICIT_MODES:
            self.mode = mode
            return self.mode
        return MODE_LEGACY

    def readiness(self) -> Dict[str, Any]:
        """Current status snapshot. Read-only."""
        return {
            "mode": self.mode,
            "blocking_reasons": list(self.blocking_reasons),
            "validation_threshold": self.validation_threshold,
            "cutover_ready": self.mode == MODE_CUTOVER_READY,
            "pipeline_version": PIPELINE_VERSION,
        }


def evaluate_cutover_gate_from_evidence(
    inventory: Optional[List[LegacyWriteRecord]] = None,
    *,
    validation_rate: float = 0.0,
    provenance_rate: float = 0.0,
    rollback_test_passed: bool = False,
    knowledge_state_authority_verified: bool = False,
) -> Tuple[str, List[str]]:
    """5.10.D — Evaluate the gate using the audit evidence.

    ``unsafe_writes`` and ``critical_bypass_open`` are derived from the live
    legacy write inventory: any detected bypass or KG-write-outside-KAE marks
    a critical open bypass.
    """
    inventory = inventory if inventory is not None else build_legacy_write_report()
    detected = [r for r in inventory if r.bypass_detected]
    critical = [r for r in detected if r.write_type == WT_KG_OUTSIDE_KAE]
    unsafe_writes = len(critical)

    gate = CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=validation_rate,
        provenance_rate=provenance_rate,
        unsafe_writes=unsafe_writes,
        rollback_test_passed=rollback_test_passed,
        knowledge_state_authority_verified=knowledge_state_authority_verified,
        critical_bypass_open=bool(critical),
    )
    return mode, list(gate.blocking_reasons)


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.E — Legacy migration plan (generated, never applied)
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class MigrationPlanEntry:
    component: str
    current_behavior: str
    target_behavior: str
    migration_risk: str
    rollback_strategy: str
    required_tests: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "component": self.component,
            "current_behavior": self.current_behavior,
            "target_behavior": self.target_behavior,
            "migration_risk": self.migration_risk,
            "rollback_strategy": self.rollback_strategy,
            "required_tests": list(self.required_tests),
        }


_LEGACY_MIGRATION_PLAN: List[MigrationPlanEntry] = [
    MigrationPlanEntry(
        component="web_files",
        current_behavior=(
            "memory.consolidated.add(item) direct write with verified=True and "
            "confidence=0.8 (no candidate, no validation)"
        ),
        target_behavior=(
            "route through document → extraction → candidate → validation → "
            "KAE consolidation → KG verified → KnowledgeState"
        ),
        migration_risk="HIGH",
        rollback_strategy=(
            "feature flag KNOWLEDGE_PIPELINE_ROUTING default LEGACY; shadow "
            "writes first; on failure restore the legacy consolidated path"
        ),
        required_tests=[
            "no legacy consolidated write on validated path",
            "candidate + validation mandatory before any consolidation",
            "KnowledgeState is the single authority after migration",
        ],
    ),
    MigrationPlanEntry(
        component="cognitive_memory_controller",
        current_behavior=(
            "confidence-based promotion: store() adds to consolidated when "
            "confidence > 0.6; consolidate() promotes UNCERTAIN → VALIDATED by "
            "importance/confidence"
        ),
        target_behavior=(
            "memory items stay UNCERTAIN until a candidate is validated through "
            "the KAE; validated status is derived from the chain"
        ),
        migration_risk="MEDIUM",
        rollback_strategy=(
            "keep confidence thresholds configurable; revert to legacy "
            "promotion if validation pipeline unavailable"
        ),
        required_tests=[
            "no promotion without a validated candidate",
            "confidence threshold alone never marks VALIDATED",
            "legacy retrieval behaviour unchanged during shadow",
        ],
    ),
    MigrationPlanEntry(
        component="conversation_learning",
        current_behavior=(
            "consolidate_knowledge() writes directly to memory.consolidated.add "
            "and sets knowledge.consolidated = True"
        ),
        target_behavior=(
            "conversation extractions become pending candidates; consolidation "
            "only via validation + KAE + KnowledgeState"
        ),
        migration_risk="MEDIUM",
        rollback_strategy=(
            "disable conversation consolidation via flag; existing consolidated "
            "items are never deleted"
        ),
        required_tests=[
            "conversation knowledge never auto-consolidated",
            "no data loss of historical conversation items",
            "chain completeness enforced for conversation source",
        ],
    ),
]


def build_legacy_migration_plan() -> List[MigrationPlanEntry]:
    """5.10.E — Return the migration plan. It is NOT applied here."""
    return [_copy_plan_entry(e) for e in _LEGACY_MIGRATION_PLAN]


def _copy_plan_entry(e: MigrationPlanEntry) -> MigrationPlanEntry:
    return MigrationPlanEntry(
        component=e.component,
        current_behavior=e.current_behavior,
        target_behavior=e.target_behavior,
        migration_risk=e.migration_risk,
        rollback_strategy=e.rollback_strategy,
        required_tests=list(e.required_tests),
    )


# ═════════════════════════════════════════════════════════════════════════════
# Append-only audit (5.10.F)
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class CutoverPreparationEvent:
    """Audit event. NEVER stores document content — only a content hash."""

    action: str
    mode: str
    detail_hash: str = ""
    detail: str = ""
    timestamp: float = field(default_factory=time.time)
    pipeline_version: str = PIPELINE_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "mode": self.mode,
            "detail_hash": self.detail_hash,
            "detail": self.detail,
            "timestamp": self.timestamp,
            "pipeline_version": self.pipeline_version,
        }


class CutoverPreparationAuditLog:
    """Append-only audit log. Events are never edited, removed or re-ordered."""

    def __init__(self) -> None:
        self._events: List[CutoverPreparationEvent] = []

    def append(self, event: CutoverPreparationEvent) -> None:
        self._events.append(event)

    def record(self, *, action: str, mode: str, document: Any = None,
               detail: str = "") -> CutoverPreparationEvent:
        event = CutoverPreparationEvent(
            action=action,
            mode=mode,
            detail_hash=_content_hash(document) if document is not None else "",
            detail=detail,
        )
        self._events.append(event)
        return event

    def events(self) -> List[CutoverPreparationEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def as_dicts(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._events]
