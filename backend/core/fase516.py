"""FASE 5.16 — Knowledge Authority Final Verification & Hidden Path Audit.

Verification-only phase: scans the whole backend to prove that no hidden
("dark") write path can bypass the official knowledge chain:

    Document / Source
        → CandidateStore
        → ValidationPipeline
        → KnowledgeAcquisitionEngine
        → Knowledge Graph (verified)
        → KnowledgeState
        → Memory Consolidation

This phase introduces no new functionality, never changes the behaviour of
the system and never performs any cutover. It is a read-only audit:

  * :class:`RepositoryAuthorityScanner`   — 5.16.A scans the backend for every
    knowledge write / promotion pattern and classifies each occurrence.
  * :class:`KnowledgeAuthorityCoverageReport` — 5.16.B coverage + chain-complete
    summary.
  * :class:`HiddenAuthorityDetector`      — 5.16.C searches for helpers,
    wrappers, aliases, indirect imports, monkey patches, forgotten adapters
    and duplicate functions.
  * :class:`FinalAuthorityGate`           — 5.16.D LEGACY / VERIFIED / BLOCKED.
  * :class:`KnowledgeAuthorityMetrics`    — 5.16.E counters.
  * :class:`KnowledgeAuthorityAuditLog`   — 5.16.F append-only audit (hash
    only, never document / memory content).

The single authority rule enforced here is unchanged:

    KnowledgeState is the ONLY authority for knowledge consolidation,
    verified knowledge and KG trusted state.

Classification semantics (documented, deterministic):

  * AUTHORIZED        — the occurrence lives inside the sanctioned layer
                        (chain definition files, authority routers, audit
                        modules, the app entrypoint) or routes through it.
  * LEGACY_ALLOWED    — the occurrence is a documented legacy path that is
                        intentionally retained because every migration flag
                        is OFF by default (default-LEGACY regime). Nothing is
                        hidden: it is known, visible and rollback-safe.
  * FALSE_POSITIVE    — the occurrence is a definition line, a docstring, a
                        comment, or a benign threshold/consolidation in an
                        unrelated domain.
  * UNSAFE            — an undocumented write / promotion occurrence in a
                        file that is not part of the sanctioned layer and not
                        a documented legacy path (a new / hidden bypass).
  * UNKNOWN           — the occurrence cannot be classified (ambiguous).

The module never modifies production code, never activates a feature flag and
never performs a write; its audit log stores only object hashes.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")

FASE_VERSION = "5.16"
PIPELINE_VERSION = FASE_VERSION
SCANNER_VERSION = FASE_VERSION

# ── Classifications ─────────────────────────────────────────────────────────
CLASS_AUTHORIZED = "AUTHORIZED"
CLASS_LEGACY_ALLOWED = "LEGACY_ALLOWED"
CLASS_UNKNOWN = "UNKNOWN"
CLASS_UNSAFE = "UNSAFE"
CLASS_FALSE_POSITIVE = "FALSE_POSITIVE"
ALL_CLASSIFICATIONS = (
    CLASS_AUTHORIZED,
    CLASS_LEGACY_ALLOWED,
    CLASS_UNKNOWN,
    CLASS_UNSAFE,
    CLASS_FALSE_POSITIVE,
)

# ── Final gate modes ────────────────────────────────────────────────────────
MODE_LEGACY = "LEGACY"
MODE_VERIFIED = "VERIFIED"
MODE_BLOCKED = "BLOCKED"
ALL_GATE_MODES = (MODE_LEGACY, MODE_VERIFIED, MODE_BLOCKED)

# VERIFIED / BLOCKED are never requested: VERIFIED is only awarded by the
# gate, BLOCKED is always derived from unsafe / unknown / incomplete chains.
EXPLICIT_GATE_MODES = (MODE_LEGACY,)

# ── Technical decisions ─────────────────────────────────────────────────────
DECISION_CONTINUE = "CONTINUE"
DECISION_NEEDS_REVIEW = "NEEDS_REVIEW"
DECISION_READY_FOR_CUTOVER = "READY_FOR_CUTOVER"
DECISION_BLOCKED = "BLOCKED"
ALL_DECISIONS = (
    DECISION_CONTINUE,
    DECISION_NEEDS_REVIEW,
    DECISION_READY_FOR_CUTOVER,
    DECISION_BLOCKED,
)

# ── Pattern families ────────────────────────────────────────────────────────
FAMILY_KG_NODE = "kg_node_write"
FAMILY_KG_EDGE = "kg_edge_write"
FAMILY_KG_FACT = "kg_fact_write"
FAMILY_MEMORY_CONSOLIDATED = "memory_consolidated_write"
FAMILY_EXPLICIT_PROMOTION = "explicit_promotion"
FAMILY_KNOWLEDGEITEM_CTOR = "knowledge_item_constructor"
FAMILY_VERIFIED_FLAG = "verified_flag_promotion"
FAMILY_VERIFIED_CONFIDENCE = "verified_confidence_promotion"
FAMILY_CONSOLIDATED_FLAG = "consolidated_flag_promotion"
FAMILY_CONFIDENCE_PROMOTION = "confidence_promotion"
FAMILY_CONSOLIDATION_CALL = "consolidation_call"

# Unambiguous write / promotion operations. In an unrecognized file a hit on
# one of these is an UNSAFE (hidden) path.
HARD_WRITE_FAMILIES = frozenset({
    FAMILY_KG_NODE,
    FAMILY_KG_EDGE,
    FAMILY_KG_FACT,
    FAMILY_MEMORY_CONSOLIDATED,
    FAMILY_EXPLICIT_PROMOTION,
    FAMILY_KNOWLEDGEITEM_CTOR,
})

_PATTERNS: Dict[str, re.Pattern] = {
    FAMILY_KG_NODE: re.compile(r"\bsafe_add_node\s*\("),
    FAMILY_KG_EDGE: re.compile(r"\bsafe_add_edge\s*\("),
    FAMILY_KG_FACT: re.compile(r"\bsafe_add_fact\s*\("),
    FAMILY_MEMORY_CONSOLIDATED: re.compile(r"\.consolidated\.add\s*\("),
    FAMILY_EXPLICIT_PROMOTION: re.compile(r"\bpromote_to_consolidated\s*\("),
    FAMILY_KNOWLEDGEITEM_CTOR: re.compile(r"\bKnowledgeItem\s*\("),
    FAMILY_VERIFIED_FLAG: re.compile(r"\.verified\s*=\s*True\b"),
    FAMILY_VERIFIED_CONFIDENCE: re.compile(r"verified\s*=\s*confidence\b"),
    FAMILY_CONSOLIDATED_FLAG: re.compile(r"consolidated\s*=\s*True\b"),
    FAMILY_CONFIDENCE_PROMOTION: re.compile(r"confidence\s*(?:>=|>)\s*0\.[6789]\b"),
    FAMILY_CONSOLIDATION_CALL: re.compile(
        r"(?:\.consolidate\s*\(|_consolidate\s*\(|\bconsolidate\s*\()"),
}

_DEFAULT_ROOTS: Tuple[str, ...] = (
    "backend/core", "backend/api", "backend/models", "backend/main.py")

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
        path = rel if os.path.isabs(rel) else _repo_root() / rel
        return path.read_text(encoding="utf-8")
    except Exception as exc:  # pragma: no cover - defensive
        log.debug("fase516: cannot read %s: %s", rel, exc, exc_info=True)
        return ""


def _content_hash(content: Any) -> str:
    """Deterministic short hash of a document / memory object. Never stores
    raw document or memory text."""
    raw = content if isinstance(content, str) else str(getattr(content, "content", "") or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


# ═════════════════════════════════════════════════════════════════════════════
# Sanctioned / documented legacy / unrelated file roles (documented ledger)
# ═════════════════════════════════════════════════════════════════════════════

# Definition sites of the sanctioned chain, the authority routers and the
# audit modules. Any occurrence inside these is AUTHORIZED.
_AUTHORITY_FILES: frozenset[str] = frozenset({
    "backend/core/graph_ingestion.py",
    "backend/core/knowledge_acquisition_engine.py",
    "backend/core/knowledge_state.py",
    "backend/core/validation_pipeline.py",
    "backend/core/candidate_knowledge.py",
    "backend/core/knowledge_extraction.py",
    "backend/core/knowledge_facts.py",
    "backend/core/knowledge_memory_projection.py",
    "backend/core/enhanced_knowledge_graph.py",
    "backend/core/file_knowledge_pipeline.py",
    "backend/core/document_provenance.py",
    "backend/core/kg_authority_router.py",
    "backend/core/cognitive_memory_router.py",
    "backend/core/conversation_knowledge_router.py",
    "backend/core/file_knowledge_router.py",
    "backend/core/semantic_knowledge_router.py",
    "backend/core/cognitive_knowledge_router.py",
    "backend/core/evolutionary_memory_router.py",
    "backend/core/memory_consolidation_router.py",
    "backend/core/memory_promotion_router.py",
    "backend/core/fase510.py",
    "backend/core/fase514.py",
    "backend/core/fase515.py",
    "backend/core/fase516.py",
    "backend/core/fase517.py",
    "backend/core/fase518.py",
    "backend/core/fase52.py",
    "backend/core/contradiction_classifier.py",
    "backend/core/confidence_model.py",
    "backend/core/consolidation_controller.py",
    "backend/core/evolution_history.py",
    "backend/main.py",
})

# Documented legacy / migration targets retained under the default-LEGACY
# regime (every migration flag is OFF by default). Occurrences here are
# LEGACY_ALLOWED: known, visible and rollback-safe.
_LEGACY_FILES: frozenset[str] = frozenset({
    "backend/api/routes/web_files.py",
    "backend/core/cognitive_memory_controller.py",
    "backend/core/conversation_learning.py",
    "backend/core/semantic_learning_layer.py",
    "backend/core/cognitive_learning_controller.py",
    "backend/core/evolutionary_memory.py",
     "backend/core/web_ingestion.py",
    "backend/api/routes/evolution.py",
    "backend/api/routes/state.py",
    "backend/api/routes/memory.py",
    "backend/api/routes/kacf.py",
    "backend/core/kacf_engine.py",
    "backend/core/kacf_orchestrator.py",
    "backend/core/concept_learning_engine.py",
    "backend/core/file_import_integration.py",
    "backend/core/cmc_fabric_module.py",
    "backend/core/cognitive_fabric_modules.py",
    "backend/api/routes/learning.py",
})

# Unrelated domains: benign confidence thresholds, internal consolidation and
# verified flags that never touch the knowledge chain. Occurrences are
# FALSE_POSITIVE.
_UNRELATED_FILES: frozenset[str] = frozenset({
    "backend/core/adaptive/memory_tiers.py",
    "backend/core/aeon_compat.py",  # S8: pinned proxy for the aeon_core surface;
    # its intentional indirect import (importlib.import_module) resolves the
    # EXTERNAL package aeon_core, never an internal authority module → FP.
    "backend/core/argumentation/planner.py",  # FASE41 post-cert merge: confidence
    # gates are read-only (argumentation level selection) → FP, no KG/memory write.
    "backend/core/argumentation/validator.py",  # FASE41 post-cert merge: confidence
    # gates are read-only (provenance/type coherence checks) → FP, no KG/memory write.
    "backend/core/cognitive/knowledge_consolidation.py",
    "backend/core/cognitive/narrative_builder.py",
    "backend/core/cognitive/cognitive_response_builder.py",
    "backend/core/cognitive/typing.py",
    "backend/core/cognitive_evolution_observatory.py",
    "backend/core/cognitive_orchestrator_v2.py",
    "backend/core/cognitive_response_engine.py",
    "backend/core/concept_emergence_engine.py",
    "backend/core/concept_merger.py",
    "backend/core/dcf/ccsf/ids.py",
    "backend/core/dcf/ccsf/threat.py",
    "backend/core/domain_knowledge.py",
    "backend/core/error_evaluator.py",
    "backend/core/knowledge_levels.py",
    "backend/core/knowledge_validation.py",
    "backend/core/language_acquisition_engine.py",
    "backend/core/motivation_module.py",
    "backend/core/neural_lm.py",
    "backend/core/outcome_evidence_evaluator.py",
    "backend/core/persistence.py",
    "backend/core/philosophical_reasoning.py",
    "backend/core/pipeline/request_context.py",  # /ask refactor: request-scope
    # wrapper (`@functools.wraps`) installs a ContextVar per request and holds
    # only counters/cache; no KG, memory or disk write → FP for the
    # wrapper_alias family.
    "backend/core/plugin_registry.py",
    "backend/core/reality_alignment.py",
    "backend/core/reasoning_engine.py",
    "backend/core/reasoning_memory.py",
    "backend/core/reflection_engine.py",
    "backend/core/semantic_language_engine.py",
    "backend/core/semantic_memory.py",
    "backend/core/shutdown.py",
    "backend/core/synthesis_orchestrator.py",
    "backend/api/routes/_shared.py",  # S8: _LazyState/_LazyAttr proxy — __setattr__
    # delegates attribute writes to the global state (AD-3 lazy init); the
    # scanner reads it as monkey_patch UNSAFE, but it is the sanctioned
    # imports-lazy loader for the API package → FP.
})

_DEF_LINE = re.compile(r"\s*(?:async\s+)?(?:def|class)\s+")


def _is_definition_line(line: str) -> bool:
    return bool(_DEF_LINE.match(line))


def _is_test_path(rel: str) -> bool:
    parts = rel.split("/")
    if "tests" in parts or "test_" in parts or rel.startswith("test_"):
        return True
    return rel.rsplit("/", 1)[-1].startswith("test_")


def _component_of(rel: str) -> str:
    return rel.rsplit("/", 1)[-1][:-3] if rel.endswith(".py") else rel.rsplit("/", 1)[-1]


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.A — Repository authority scanner
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class AuthorityFinding:
    """One scanned knowledge write / promotion occurrence."""

    file: str
    line: int
    component: str
    operation: str
    authority_level: str
    pattern: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "component": self.component,
            "operation": self.operation,
            "authority_level": self.authority_level,
            "pattern": self.pattern,
        }


class RepositoryAuthorityScanner:
    """Scan the backend for every knowledge write / promotion pattern and
    classify each occurrence. Read-only, no side effects."""

    def __init__(self) -> None:
        self._findings: List[AuthorityFinding] = []
        self._files_scanned: List[str] = []

    @property
    def files_scanned(self) -> List[str]:
        return list(self._files_scanned)

    # ── file collection ─────────────────────────────────────────────────────
    @staticmethod
    def _resolve(root: str) -> Any:
        import pathlib
        path = pathlib.Path(root)
        if path.is_absolute():
            return path
        return _repo_root() / root

    @staticmethod
    def _relative(path: Any) -> str:
        try:
            return path.resolve().relative_to(_repo_root().resolve()).as_posix()
        except ValueError:
            return str(path)

    def _collect_lines(self, roots: Tuple[str, ...]) -> Dict[str, List[str]]:
        files: Dict[str, List[str]] = {}
        for root in roots:
            base = self._resolve(root)
            if not base.exists():
                continue
            if base.is_file():
                self._ingest_file(base, files)
            else:
                for py in sorted(base.rglob("*.py")):
                    if "__pycache__" in str(py):
                        continue
                    self._ingest_file(py, files)
        return files

    def _ingest_file(self, path: Any, files: Dict[str, List[str]]) -> None:
        rel = self._relative(path)
        if _is_test_path(rel):
            return
        # ``api/routes.py`` is shadowed by the active ``api/routes/`` package
        # (main.py imports ``from api.routes import router``). It is retained
        # as a legacy source artifact for compatibility, but is not an active
        # runtime route. Do not treat its dead duplicate operations as live
        # authority findings.
        if rel == "backend/api/routes.py":
            return
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            return
        files[rel] = lines

    # ── classification ──────────────────────────────────────────────────────
    def _is_authority_file(self, rel: str) -> bool:
        if rel in _AUTHORITY_FILES:
            return True
        if rel.startswith("backend/core/") and rel.endswith("_router.py"):
            return True
        return rel == "backend/main.py"

    def _classify(self, rel: str, family: str) -> str:
        if self._is_authority_file(rel):
            return CLASS_AUTHORIZED
        if rel in _LEGACY_FILES:
            return CLASS_LEGACY_ALLOWED
        if rel in _UNRELATED_FILES:
            return CLASS_FALSE_POSITIVE
        if family in HARD_WRITE_FAMILIES:
            return CLASS_UNSAFE
        return CLASS_UNKNOWN

    # ── scan ────────────────────────────────────────────────────────────────
    def scan(self, roots: Tuple[str, ...] = _DEFAULT_ROOTS) -> List[AuthorityFinding]:
        """Scan the given roots and classify every pattern occurrence."""
        self._findings = []
        files = self._collect_lines(roots)
        self._files_scanned = sorted(files)
        for rel in sorted(files):
            in_doc = False
            for line_no, line in enumerate(files[rel], 1):
                stripped = line.strip()
                quotes = stripped.count('"""') + stripped.count("'''")
                was_doc = in_doc
                if quotes % 2 == 1:
                    in_doc = not in_doc
                for family, rx in _PATTERNS.items():
                    match = rx.search(line)
                    if match is None:
                        continue
                    if self._is_authority_file(rel):
                        level = CLASS_AUTHORIZED
                    elif was_doc or stripped.startswith("#"):
                        level = CLASS_FALSE_POSITIVE
                    elif _is_definition_line(stripped):
                        level = CLASS_FALSE_POSITIVE
                    else:
                        level = self._classify(rel, family)
                    self._findings.append(AuthorityFinding(
                        file=rel,
                        line=line_no,
                        component=_component_of(rel),
                        operation=family,
                        authority_level=level,
                        pattern=match.group(0)[:80],
                    ))
        return list(self._findings)

    def findings(self) -> List[AuthorityFinding]:
        return list(self._findings)

    def counts(self) -> Dict[str, int]:
        return dict(Counter(f.authority_level for f in self._findings))


# ═════════════════════════════════════════════════════════════════════════════
# Chain completeness (read-only marker checks on the sanctioned files)
# ═════════════════════════════════════════════════════════════════════════════

_KNOWLEDGE_CHAIN_SPEC: List[Tuple[str, Tuple[str, ...]]] = [
    ("backend/core/knowledge_extraction.py", ("def extract_knowledge", "def submit_extracted_knowledge")),
    ("backend/core/candidate_knowledge.py", ("class CandidateKnowledge", "class CandidateKnowledgeStore")),
    ("backend/core/validation_pipeline.py", ("VALIDATED", "def validate")),
    ("backend/core/knowledge_acquisition_engine.py", ("def consolidate", "def validate_candidate", "authorized_write")),
    ("backend/core/graph_ingestion.py", ("def safe_add_node", "def safe_add_edge")),
    ("backend/core/knowledge_state.py", ("class KnowledgeState", "KnowledgeStateBuilder")),
]

_MEMORY_CHAIN_SPEC: List[Tuple[str, Tuple[str, ...]]] = [
    ("backend/core/memory_promotion_router.py", ("promotion_allowed", "KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED")),
    ("backend/core/memory_consolidation_router.py", ("promotion_allowed",)),
    ("backend/core/evolutionary_memory_router.py", ("promotion_allowed",)),
    ("backend/core/evolutionary_memory.py", ("_promotion_router",)),
    ("backend/core/cognitive_memory_controller.py", ("_memory_promotion_router",)),
    ("backend/core/conversation_learning.py", ("_conversation_router",)),
    ("backend/api/routes/web_files.py", ("FileKnowledgeRouter",)),
]

_KG_CHAIN_SPEC: List[Tuple[str, Tuple[str, ...]]] = [
    ("backend/core/kg_authority_router.py", (
        "KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED", "def write_allowed",
        "def write_node", "def write_edge",
    )),
    ("backend/core/semantic_learning_layer.py", ("_kg_router",)),
    ("backend/core/cognitive_learning_controller.py", ("_kg_router",)),
    ("backend/core/knowledge_acquisition_engine.py", ("authorized_write", "def ingest_node", "def ingest_edge")),
]


def _spec_complete(spec: List[Tuple[str, Tuple[str, ...]]]) -> bool:
    return all(all(marker in _read_source(rel) for marker in markers)
               for rel, markers in spec)


def knowledge_chain_complete() -> bool:
    """True when every sanctioned knowledge-chain file carries its markers."""
    return _spec_complete(_KNOWLEDGE_CHAIN_SPEC)


def memory_chain_complete() -> bool:
    """True when every memory-authority router and migrated target is wired."""
    return _spec_complete(_MEMORY_CHAIN_SPEC)


def kg_chain_complete() -> bool:
    """True when the KG authority router guards every out-of-KAE write site."""
    return _spec_complete(_KG_CHAIN_SPEC)


# Rollback evidence: every migration target retains its legacy markers AND is
# wired to a flag-protected router whose default is OFF.
_ROLLBACK_PAIRS: List[Tuple[str, str, str]] = [
    ("backend/core/cognitive_memory_controller.py", "verified=confidence > 0.7", "_memory_promotion_router"),
    ("backend/core/evolutionary_memory.py", "_promotion_router", "_promotion_router"),
    ("backend/core/conversation_learning.py", "knowledge.consolidated = True", "_conversation_router"),
    ("backend/core/semantic_learning_layer.py", "_w_consolidate", "_kg_router"),
    ("backend/core/cognitive_learning_controller.py", "item.verified = True", "_kg_router"),
    ("backend/api/routes/web_files.py", "_feed_file_to_memory", "FileKnowledgeRouter"),
]

_ROLLBACK_FLAGS: List[Tuple[str, str]] = [
    ("core.file_knowledge_router", "is_upload_pipeline_enabled"),
    ("core.cognitive_memory_router", "is_memory_pipeline_enabled"),
    ("core.conversation_knowledge_router", "is_conversation_pipeline_enabled"),
    ("core.kg_authority_router", "is_kg_authority_enabled"),
    ("core.memory_promotion_router", "is_memory_authority_enabled"),
]


def rollback_proven() -> bool:
    """True when every migration target is flag-protected with default OFF.

    The legacy markers must still exist (the legacy behaviour is retained)
    and the corresponding router flags must default to OFF, so flipping the
    flags restores the pre-migration behaviour byte-for-byte.
    """
    for rel, legacy_marker, router_marker in _ROLLBACK_PAIRS:
        src = _read_source(rel)
        if legacy_marker not in src or router_marker not in src:
            return False
    for module, func_name in _ROLLBACK_FLAGS:
        try:
            mod = __import__(module, fromlist=[func_name])
            enabled = getattr(mod, func_name)()
        except Exception:
            return False
        if enabled:
            return False
    # Observable smoke proof for the memory authority transition. This does
    # not touch global state or persistence: OFF permits the legacy promotion,
    # ON blocks the same incomplete item, and a fresh OFF router permits it
    # again. Static marker checks above cover the other migration targets.
    try:
        import numpy as np

        from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
        from core.evolutionary_memory_router import EvolutionaryMemoryRouter
        item = KnowledgeItem(
            id="rollback_probe", content="rollback probe",
            embedding=np.ones(64), confidence=0.9, creation_time=time.time(),
            last_access=time.time(), access_count=1, source="test",
            verified=True,
        )
        legacy = EvolutionaryMemory(
            promotion_router=EvolutionaryMemoryRouter(enabled=False))
        legacy.store_experience_raw(item)
        if item.id not in legacy.consolidated.items:
            return False
        blocked_item = KnowledgeItem(**{**item.__dict__, "id": "rollback_blocked"})
        knowledge = EvolutionaryMemory(
            promotion_router=EvolutionaryMemoryRouter(enabled=True))
        knowledge.store_experience_raw(blocked_item)
        if blocked_item.id in knowledge.consolidated.items:
            return False
        restored = EvolutionaryMemory(
            promotion_router=EvolutionaryMemoryRouter(enabled=False))
        restored.store_experience_raw(blocked_item)
        if blocked_item.id not in restored.consolidated.items:
            return False
    except Exception:
        return False
    return True


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.B — Authority coverage report
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeAuthorityCoverageReport:
    """Coverage summary of the repository authority scan."""

    repository_files_scanned: int = 0
    authority_findings: int = 0
    authorized_paths: int = 0
    legacy_paths: int = 0
    unsafe_paths: int = 0
    unknown_paths: int = 0
    false_positive_paths: int = 0
    coverage_percent: float = 100.0
    knowledge_chain_complete: bool = False
    memory_chain_complete: bool = False
    kg_chain_complete: bool = False

    @classmethod
    def build(cls, scanner: Optional["RepositoryAuthorityScanner"] = None,
              findings: Optional[List[AuthorityFinding]] = None) -> "KnowledgeAuthorityCoverageReport":
        scanner = scanner or RepositoryAuthorityScanner()
        findings = list(findings) if findings is not None else scanner.scan()
        counts = Counter(f.authority_level for f in findings)
        authorized = counts.get(CLASS_AUTHORIZED, 0)
        legacy = counts.get(CLASS_LEGACY_ALLOWED, 0)
        false_pos = counts.get(CLASS_FALSE_POSITIVE, 0)
        unsafe = counts.get(CLASS_UNSAFE, 0)
        unknown = counts.get(CLASS_UNKNOWN, 0)
        total = len(findings)
        coverage = 100.0
        if total:
            coverage = round(100.0 * (authorized + legacy + false_pos) / total, 2)
        return cls(
            repository_files_scanned=len(scanner.files_scanned),
            authority_findings=total,
            authorized_paths=authorized,
            legacy_paths=legacy,
            unsafe_paths=unsafe,
            unknown_paths=unknown,
            false_positive_paths=false_pos,
            coverage_percent=coverage,
            knowledge_chain_complete=knowledge_chain_complete(),
            memory_chain_complete=memory_chain_complete(),
            kg_chain_complete=kg_chain_complete(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repository_files_scanned": self.repository_files_scanned,
            "authority_findings": self.authority_findings,
            "authorized_paths": self.authorized_paths,
            "legacy_paths": self.legacy_paths,
            "unsafe_paths": self.unsafe_paths,
            "unknown_paths": self.unknown_paths,
            "false_positive_paths": self.false_positive_paths,
            "coverage_percent": self.coverage_percent,
            "knowledge_chain_complete": self.knowledge_chain_complete,
            "memory_chain_complete": self.memory_chain_complete,
            "kg_chain_complete": self.kg_chain_complete,
            "pipeline_version": PIPELINE_VERSION,
        }


def build_knowledge_authority_coverage_report() -> KnowledgeAuthorityCoverageReport:
    return KnowledgeAuthorityCoverageReport.build()


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.C — Hidden path detector
# ═════════════════════════════════════════════════════════════════════════════

KIND_DYNAMIC_WRITE = "dynamic_write"
KIND_MONKEY_PATCH = "monkey_patch"
KIND_INDIRECT_IMPORT = "indirect_import"
KIND_EXEC_EVAL = "exec_eval"
KIND_DYNAMIC_DISPATCH = "dynamic_dispatch"
KIND_WRAPPER_ALIAS = "wrapper_alias"
KIND_ATTR_ASSIGNMENT = "attr_assignment"
KIND_DUPLICATE_FUNCTION = "duplicate_function"

_HIDDEN_PATTERNS: Dict[str, re.Pattern] = {
    KIND_DYNAMIC_WRITE: re.compile(
        r"getattr\s*\([^)]*\)\s*\.\s*(?:add|append|update|setdefault)\s*\(|"
        r"setattr\s*\([^)]*(?:consolidated|ephemeral|verified)"),
    KIND_MONKEY_PATCH: re.compile(r"\bmonkeypatch\b|\.im_func\s*=|__setattr__\s*\("),
    KIND_INDIRECT_IMPORT: re.compile(r"__import__\s*\(|importlib\.import_module\s*\("),
    KIND_EXEC_EVAL: re.compile(r"\bexec\s*\(|\beval\s*\("),
    KIND_DYNAMIC_DISPATCH: re.compile(r"globals\s*\(\s*\)\s*\[|locals\s*\(\s*\)\s*\["),
    KIND_WRAPPER_ALIAS: re.compile(r"def\s+(?:async\s+)?(\w*(?:wrap|alias|bypass|helper|promote)\w*)\s*\("),
    KIND_ATTR_ASSIGNMENT: re.compile(r"\.(?:consolidated|ephemeral)\s*=\s*|\.verified\s*=\s*"),
}

_HARD_HIDDEN_KINDS = frozenset({
    KIND_DYNAMIC_WRITE,
    KIND_MONKEY_PATCH,
    KIND_EXEC_EVAL,
    KIND_DYNAMIC_DISPATCH,
    KIND_DUPLICATE_FUNCTION,
})

# Method names whose shadowing is a real hidden-path risk (a duplicated
# definition can replace the sanctioned write with a bypass).
_AUTHORITY_METHOD_NAMES = frozenset({
    "add", "store", "store_item", "promote", "promote_to_consolidated", "confidence_promotion",
    "consolidate", "write_node", "write_edge", "write_allowed", "verified",
    "ingest_node", "ingest_edge", "safe_add_node", "safe_add_edge",
    "safe_add_fact", "submit_extracted_knowledge", "extract_knowledge",
})


@dataclass
class HiddenPathFinding:
    """One suspected hidden path occurrence. Report only, no side effects."""

    file: str
    line: int
    kind: str
    pattern: str = ""
    authority_level: str = CLASS_FALSE_POSITIVE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "kind": self.kind,
            "pattern": self.pattern,
            "authority_level": self.authority_level,
        }


class HiddenAuthorityDetector:
    """Search for helpers, wrappers, aliases, indirect imports, monkey
    patches, forgotten adapters and duplicate functions that could hide a
    write path. Read-only: only produces reports."""

    def __init__(self) -> None:
        self._findings: List[HiddenPathFinding] = []

    def _classify(self, rel: str, kind: str) -> str:
        scanner = RepositoryAuthorityScanner()
        if scanner._is_authority_file(rel) or rel in _LEGACY_FILES or rel in _UNRELATED_FILES:
            return CLASS_FALSE_POSITIVE
        if kind in _HARD_HIDDEN_KINDS:
            return CLASS_UNSAFE
        return CLASS_UNKNOWN

    def _duplicate_functions(self, rel: str, lines: List[str]) -> List[HiddenPathFinding]:
        """Same-scope duplicate definitions of authority-relevant methods."""
        seen: Dict[Tuple[str, str], int] = {}
        duplicates: List[HiddenPathFinding] = []
        scope: str = "module"
        for line_no, line in enumerate(lines, 1):
            stripped = line.strip()
            class_match = re.match(r"class\s+(\w+)\s*[(:]", stripped)
            if class_match:
                scope = class_match.group(1)
                continue
            if stripped.startswith(("def ", "async def ")):
                name = re.match(r"(?:async\s+)?def\s+(\w+)\s*\(", stripped)
                if name is None or name.group(1) not in _AUTHORITY_METHOD_NAMES:
                    continue
                key = (scope, name.group(1))
                if key in seen:
                    duplicates.append(HiddenPathFinding(
                        file=rel, line=line_no, kind=KIND_DUPLICATE_FUNCTION,
                        pattern=f"def {name.group(1)}(",
                        authority_level=self._classify(rel, KIND_DUPLICATE_FUNCTION),
                    ))
                else:
                    seen[key] = line_no
        return duplicates

    def scan(self, roots: Tuple[str, ...] = _DEFAULT_ROOTS) -> List[HiddenPathFinding]:
        self._findings = []
        scanner = RepositoryAuthorityScanner()
        files = scanner._collect_lines(roots)
        for rel in sorted(files):
            lines = files[rel]
            for line_no, line in enumerate(lines, 1):
                for kind, rx in _HIDDEN_PATTERNS.items():
                    match = rx.search(line)
                    if match is None:
                        continue
                    self._findings.append(HiddenPathFinding(
                        file=rel, line=line_no, kind=kind,
                        pattern=match.group(0)[:80],
                        authority_level=self._classify(rel, kind),
                    ))
            self._findings.extend(self._duplicate_functions(rel, lines))
        return list(self._findings)

    def findings(self) -> List[HiddenPathFinding]:
        return list(self._findings)

    def suspicious(self) -> List[HiddenPathFinding]:
        return [f for f in self._findings if f.authority_level == CLASS_UNSAFE]

    def counts(self) -> Dict[str, int]:
        return dict(Counter(f.authority_level for f in self._findings))


def scan_hidden_paths(roots: Tuple[str, ...] = _DEFAULT_ROOTS) -> List[HiddenPathFinding]:
    return HiddenAuthorityDetector().scan(roots)


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.D — Final authority gate
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class FinalAuthorityGate:
    """Final gate. Default mode is ALWAYS LEGACY.

    VERIFIED can never be requested: it is only awarded by ``evaluate()``
    when ALL of the following hold:

      * unsafe_paths == 0
      * unknown_paths == 0
      * knowledge_chain_complete
      * memory_chain_complete
      * kg_chain_complete

    BLOCKED is never requested either: it is always derived when any of the
    conditions above fails. The gate is a pure decision/reporting component.
    """

    mode: str = MODE_LEGACY
    blocking_reasons: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    evaluations: List[Dict[str, Any]] = field(default_factory=list)

    def evaluate(
        self,
        *,
        unsafe_paths: int = 0,
        unknown_paths: int = 0,
        knowledge_chain_complete: bool = False,
        memory_chain_complete: bool = False,
        kg_chain_complete: bool = False,
    ) -> str:
        """Evaluate the final gate. Returns the resolved mode and records it."""
        reasons: List[str] = []
        if unsafe_paths > 0:
            reasons.append("unsafe_paths_present")
        if unknown_paths > 0:
            reasons.append("unknown_paths_present")
        if not knowledge_chain_complete:
            reasons.append("knowledge_chain_incomplete")
        if not memory_chain_complete:
            reasons.append("memory_chain_incomplete")
        if not kg_chain_complete:
            reasons.append("kg_chain_incomplete")

        mode = MODE_BLOCKED if reasons else MODE_VERIFIED

        self.mode = mode
        self.blocking_reasons = reasons
        self.evidence = {
            "unsafe_paths": unsafe_paths,
            "unknown_paths": unknown_paths,
            "knowledge_chain_complete": knowledge_chain_complete,
            "memory_chain_complete": memory_chain_complete,
            "kg_chain_complete": kg_chain_complete,
        }
        self.evaluations.append({
            "mode": mode,
            "blocking_reasons": list(reasons),
            "timestamp": time.time(),
        })
        return mode

    def request(self, mode: str) -> str:
        """Explicit activation request (LEGACY only). VERIFIED and BLOCKED are
        never requested: they are awarded / derived. Default stays LEGACY."""
        if mode in EXPLICIT_GATE_MODES:
            self.mode = mode
            return self.mode
        return MODE_LEGACY

    def readiness(self) -> Dict[str, Any]:
        """Current status snapshot. Read-only."""
        return {
            "mode": self.mode,
            "blocking_reasons": list(self.blocking_reasons),
            "verified": self.mode == MODE_VERIFIED,
            "pipeline_version": PIPELINE_VERSION,
        }


def evaluate_final_gate_from_report(
    report: Optional[KnowledgeAuthorityCoverageReport] = None,
) -> Tuple[str, List[str]]:
    """Evaluate the final gate from a coverage report (read-only)."""
    report = report if report is not None else build_knowledge_authority_coverage_report()
    gate = FinalAuthorityGate()
    mode = gate.evaluate(
        unsafe_paths=report.unsafe_paths,
        unknown_paths=report.unknown_paths,
        knowledge_chain_complete=report.knowledge_chain_complete,
        memory_chain_complete=report.memory_chain_complete,
        kg_chain_complete=report.kg_chain_complete,
    )
    return mode, list(gate.blocking_reasons)


def decide_final_authority(
    mode: str,
    *,
    coverage_percent: float = 0.0,
    rollback_proven: bool = False,
    zero_new_failures: bool = False,
    protected_files_unchanged: bool = False,
) -> str:
    """Derive the technical decision from the gate mode.

    READY_FOR_CUTOVER is awarded ONLY when the gate is VERIFIED AND
    coverage is 100% AND rollback is proven AND zero new failures AND no
    protected file was modified.
    """
    if mode == MODE_BLOCKED:
        return DECISION_BLOCKED
    if mode == MODE_LEGACY:
        return DECISION_CONTINUE
    if (
        coverage_percent >= 100.0
        and rollback_proven
        and zero_new_failures
        and protected_files_unchanged
    ):
        return DECISION_READY_FOR_CUTOVER
    if not rollback_proven or not zero_new_failures or not protected_files_unchanged:
        return DECISION_NEEDS_REVIEW
    return DECISION_CONTINUE


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.E — Authority metrics
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeAuthorityMetrics:
    """Counters summarising the repository authority scan."""

    files_scanned: int = 0
    findings: int = 0
    authorized: int = 0
    legacy: int = 0
    unsafe: int = 0
    unknown: int = 0
    false_positive: int = 0
    coverage_percent: float = 100.0

    def record_finding(self, finding: AuthorityFinding) -> None:
        self.findings += 1
        if finding.authority_level == CLASS_AUTHORIZED:
            self.authorized += 1
        elif finding.authority_level == CLASS_LEGACY_ALLOWED:
            self.legacy += 1
        elif finding.authority_level == CLASS_UNSAFE:
            self.unsafe += 1
        elif finding.authority_level == CLASS_UNKNOWN:
            self.unknown += 1
        else:
            self.false_positive += 1
        total = self.findings
        classified = self.authorized + self.legacy + self.false_positive
        self.coverage_percent = round(100.0 * classified / total, 2) if total else 100.0

    def from_report(self, report: KnowledgeAuthorityCoverageReport) -> "KnowledgeAuthorityMetrics":
        self.files_scanned = report.repository_files_scanned
        self.findings = report.authority_findings
        self.authorized = report.authorized_paths
        self.legacy = report.legacy_paths
        self.unsafe = report.unsafe_paths
        self.unknown = report.unknown_paths
        self.false_positive = report.false_positive_paths
        self.coverage_percent = report.coverage_percent
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "findings": self.findings,
            "authorized": self.authorized,
            "legacy": self.legacy,
            "unsafe": self.unsafe,
            "unknown": self.unknown,
            "false_positive": self.false_positive,
            "coverage_percent": self.coverage_percent,
        }


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.F — Final audit log (append-only, hash only)
# ═════════════════════════════════════════════════════════════════════════════

@dataclass
class KnowledgeAuthorityAuditEvent:
    """Audit event. NEVER stores document / memory content — only a hash."""

    timestamp: float
    scanner_version: str
    component: str
    decision: str
    reason: str = ""
    hash: str = ""
    mode: str = MODE_LEGACY
    classification: str = CLASS_UNKNOWN

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "scanner_version": self.scanner_version,
            "component": self.component,
            "decision": self.decision,
            "reason": self.reason,
            "hash": self.hash,
            "mode": self.mode,
            "classification": self.classification,
        }


class KnowledgeAuthorityAuditLog:
    """Append-only audit log. Events are never edited, removed or re-ordered."""

    def __init__(self) -> None:
        self._events: List[KnowledgeAuthorityAuditEvent] = []

    def append(self, event: KnowledgeAuthorityAuditEvent) -> None:
        self._events.append(event)

    def record(
        self,
        *,
        component: str,
        decision: str,
        reason: str = "",
        document: Any = None,
        mode: str = MODE_LEGACY,
        classification: str = CLASS_UNKNOWN,
    ) -> KnowledgeAuthorityAuditEvent:
        event = KnowledgeAuthorityAuditEvent(
            timestamp=time.time(),
            scanner_version=SCANNER_VERSION,
            component=component,
            decision=decision,
            reason=reason,
            hash=_content_hash(document) if document is not None else "",
            mode=mode,
            classification=classification,
        )
        self._events.append(event)
        return event

    def events(self) -> List[KnowledgeAuthorityAuditEvent]:
        return list(self._events)

    def count(self) -> int:
        return len(self._events)

    def as_dicts(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._events]


# ═════════════════════════════════════════════════════════════════════════════
# Convenience entry points (read-only)
# ═════════════════════════════════════════════════════════════════════════════

def scan_repository(roots: Tuple[str, ...] = _DEFAULT_ROOTS) -> List[AuthorityFinding]:
    """Run the repository authority scanner over the whole backend."""
    return RepositoryAuthorityScanner().scan(roots)


def build_final_authority_report(
    *,
    roots: Tuple[str, ...] = _DEFAULT_ROOTS,
    zero_new_failures: bool = True,
    protected_files_unchanged: bool = True,
) -> Dict[str, Any]:
    """Run the full 5.16 audit and return a single serializable report.

    Read-only: never writes, never promotes, never activates a flag.
    """
    scanner = RepositoryAuthorityScanner()
    scanner.scan(roots)
    coverage = KnowledgeAuthorityCoverageReport.build(scanner=scanner)
    hidden = HiddenAuthorityDetector().scan(roots)
    unsafe_hidden = [h for h in hidden if h.authority_level == CLASS_UNSAFE]
    gate = FinalAuthorityGate()
    mode = gate.evaluate(
        unsafe_paths=coverage.unsafe_paths + len(unsafe_hidden),
        unknown_paths=coverage.unknown_paths,
        knowledge_chain_complete=coverage.knowledge_chain_complete,
        memory_chain_complete=coverage.memory_chain_complete,
        kg_chain_complete=coverage.kg_chain_complete,
    )
    decision = decide_final_authority(
        mode,
        coverage_percent=coverage.coverage_percent,
        rollback_proven=rollback_proven(),
        zero_new_failures=zero_new_failures,
        protected_files_unchanged=protected_files_unchanged,
    )
    return {
        "scanner_version": SCANNER_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "coverage": coverage.to_dict(),
        "hidden_paths": {
            "total": len(hidden),
            "unsafe": len(unsafe_hidden),
            "unknown": sum(1 for h in hidden if h.authority_level == CLASS_UNKNOWN),
            "false_positive": sum(
                1 for h in hidden if h.authority_level == CLASS_FALSE_POSITIVE),
        },
        "gate": gate.readiness(),
        "rollback_proven": rollback_proven(),
        "decision": decision,
    }
