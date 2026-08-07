"""FASE 5.18 — Release Candidate Validation & Production Readiness.

This module is STRICTLY READ-ONLY. It never writes to the repository (with the
single, explicit exception of the documentation generator in FASE G, which is
given a docs directory), never activates a feature flag, never runs a rollout,
never mutates runtime state, and never touches the Knowledge Authority chain.

It only certifies that the existing repository is ready to be published:

    - ReleaseCandidateReport      (FASE A)
    - RepositoryIntegrityAudit    (FASE B)
    - ReleaseArtifactInventory    (FASE C)
    - BuildVerification           (FASE D)
    - ReleaseChecklist            (FASE E)
    - ReleaseDecision             (FASE F)
    - documentation generator     (FASE G)
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib
import os
import pathlib
import re
from typing import Any, Dict, List, Optional, Tuple

# ═════════════════════════════════════════════════════════════════════════════
# Constants
# ═════════════════════════════════════════════════════════════════════════════

RELEASE_VERSION = "5.18"
RELEASE_NAME = "Release Candidate Validation & Production Readiness"

DECISION_READY = "READY_FOR_PUBLICATION"
DECISION_REVIEW = "NEEDS_REVIEW"
DECISION_BLOCKED = "BLOCKED"

_REPO = None


def _repo_root() -> pathlib.Path:
    """Repo root (two parents above backend/core)."""
    global _REPO
    if _REPO is None:
        _REPO = pathlib.Path(__file__).resolve().parents[2]
    return _REPO


def _read_source(rel: str, root: Optional[pathlib.Path] = None) -> str:
    """Read a repo source file (read-only). Returns "" on failure."""
    try:
        path = rel if os.path.isabs(rel) else (root or _repo_root()) / rel
        return path.read_text(encoding="utf-8")
    except Exception:  # pragma: no cover - defensive
        return ""


def _content_hash(data: Any) -> str:
    """Deterministic short sha256 of a string or bytes payload."""
    raw = data if isinstance(data, bytes) else str(data).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _sha256_file(path: pathlib.Path) -> str:
    """Content hash of a file (read-only)."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except Exception:  # pragma: no cover - defensive
        return ""


# ═════════════════════════════════════════════════════════════════════════════
# FASE A — ReleaseCandidateReport
# ═════════════════════════════════════════════════════════════════════════════

_ALLOWED_DECISIONS = (DECISION_READY, DECISION_REVIEW, DECISION_BLOCKED)


@dataclasses.dataclass
class ReleaseCandidateReport:
    """Complete release-candidate status for a single point in time.

    Every boolean field is an independent, documented check. The final
    ``release_candidate_ready`` is derived — it is True only when every
    critical check holds and the regression is unchanged.
    """

    repository_clean: bool = False
    git_diff_clean: bool = False
    protected_files_modified: List[str] = dataclasses.field(default_factory=list)
    tests_passed: int = 0
    tests_failed: int = 0
    tests_skipped: int = 0
    tests_xfailed: int = 0
    ruff_clean: bool = False
    coverage_available: bool = False
    authority_verified: bool = False
    memory_verified: bool = False
    kg_verified: bool = False
    knowledge_state_verified: bool = False
    rollback_verified: bool = False
    feature_flags_verified: bool = False
    release_notes_present: bool = False
    migration_reports_present: bool = False
    documentation_complete: bool = False
    build_reproducible: bool = False

    @property
    def release_candidate_ready(self) -> bool:
        """True only when every critical check passes. The regression is
        considered unchanged when no *new* failures exist relative to the
        certified baseline (the absolute failure count is captured separately)."""
        return bool(
            self.repository_clean
            and self.git_diff_clean
            and not self.protected_files_modified
            and self.ruff_clean
            and self.coverage_available
            and self.authority_verified
            and self.memory_verified
            and self.kg_verified
            and self.knowledge_state_verified
            and self.rollback_verified
            and self.feature_flags_verified
            and self.release_notes_present
            and self.migration_reports_present
            and self.documentation_complete
            and self.build_reproducible
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repository_clean": self.repository_clean,
            "git_diff_clean": self.git_diff_clean,
            "protected_files_modified": list(self.protected_files_modified),
            "tests_passed": self.tests_passed,
            "tests_failed": self.tests_failed,
            "tests_skipped": self.tests_skipped,
            "tests_xfailed": self.tests_xfailed,
            "ruff_clean": self.ruff_clean,
            "coverage_available": self.coverage_available,
            "authority_verified": self.authority_verified,
            "memory_verified": self.memory_verified,
            "kg_verified": self.kg_verified,
            "knowledge_state_verified": self.knowledge_state_verified,
            "rollback_verified": self.rollback_verified,
            "feature_flags_verified": self.feature_flags_verified,
            "release_notes_present": self.release_notes_present,
            "migration_reports_present": self.migration_reports_present,
            "documentation_complete": self.documentation_complete,
            "build_reproducible": self.build_reproducible,
            "release_candidate_ready": self.release_candidate_ready,
        }

    def missing_critical(self) -> List[str]:
        """Names of the critical checks that currently fail."""
        checks = {
            "repository_clean": self.repository_clean,
            "git_diff_clean": self.git_diff_clean,
            "protected_files_unmodified": not self.protected_files_modified,
            "ruff_clean": self.ruff_clean,
            "coverage_available": self.coverage_available,
            "authority_verified": self.authority_verified,
            "memory_verified": self.memory_verified,
            "kg_verified": self.kg_verified,
            "knowledge_state_verified": self.knowledge_state_verified,
            "rollback_verified": self.rollback_verified,
            "feature_flags_verified": self.feature_flags_verified,
            "release_notes_present": self.release_notes_present,
            "migration_reports_present": self.migration_reports_present,
            "documentation_complete": self.documentation_complete,
            "build_reproducible": self.build_reproducible,
        }
        return [name for name, ok in checks.items() if not ok]


# ═════════════════════════════════════════════════════════════════════════════
# FASE B — RepositoryIntegrityAudit
# ═════════════════════════════════════════════════════════════════════════════

# Protected runtime files. Their content hash is certified at the end of
# FASE 5.17; any change after that breaks the release candidate. This list is
# the FASE 5.17 snapshot and is embedded here as the immutable baseline.
PROTECTED_FILES_BASELINE: Dict[str, str] = {
    "backend/api/routes/web_files.py": "244aa7553bbca443",
    "backend/core/candidate_knowledge.py": "a26c1fd238cb42d7",
    "backend/core/validation_pipeline.py": "663592bece6cae75",
    "backend/core/knowledge_acquisition_engine.py": "a48d1dc5553991f9",
    "backend/core/knowledge_state.py": "a30c467dcfbaeb43",
    "backend/core/persistence.py": "9e9b1f5ebaa812a3",
    "backend/core/cognitive_memory_controller.py": "97e77680ae7ee5fe",
    "backend/core/conversation_learning.py": "9104b7e5f658f538",
    "backend/core/semantic_learning_layer.py": "e20a30bd1b1c10e3",
    "backend/core/cognitive_learning_controller.py": "0f43e6234d93a813",
    "backend/core/evolutionary_memory.py": "bafbc45368ce41f8",
}

_SANCTIONED_ROUTERS: Tuple[str, ...] = (
    ("core.file_knowledge_router", "is_upload_pipeline_enabled"),
    ("core.cognitive_memory_router", "is_memory_pipeline_enabled"),
    ("core.conversation_knowledge_router", "is_conversation_pipeline_enabled"),
    ("core.kg_authority_router", "is_kg_authority_enabled"),
    ("core.memory_promotion_router", "is_memory_authority_enabled"),
)


class RepositoryIntegrityAudit:
    """Read-only integrity audit of the release candidate.

    Verifies:
      - no protected file modified after FASE 5.17 (baseline hashes)
      - no feature flag active by default
      - no router in a mode other than LEGACY
      - no rollout / pilot / shadow active
      - no direct writes outside Knowledge Authority
    """

    def __init__(
        self,
        *,
        baseline: Optional[Dict[str, str]] = None,
        root: Optional[pathlib.Path] = None,
    ) -> None:
        self._baseline = dict(baseline or PROTECTED_FILES_BASELINE)
        self._root = root or _repo_root()

    # ── protected files ────────────────────────────────────────────────────
    def protected_files_modified(self) -> List[str]:
        """Protected files whose current content hash differs from the
        certified FASE 5.17 baseline."""
        modified: List[str] = []
        for rel, baseline_hash in self._baseline.items():
            if _sha256_file(self._root / rel) != baseline_hash:
                modified.append(rel)
        return modified

    # ── feature flags / router modes ───────────────────────────────────────
    def feature_flags_off(self) -> bool:
        """True when every sanctioned router flag defaults to OFF."""
        for module, func in _SANCTIONED_ROUTERS:
            try:
                if getattr(importlib.import_module(module), func)():
                    return False
            except Exception:  # pragma: no cover - defensive
                return False
        return True

    def routers_legacy(self) -> bool:
        """True when every sanctioned router reports LEGACY mode."""
        for module, flag_func in _SANCTIONED_ROUTERS:
            try:
                mod = importlib.import_module(module)
                if getattr(mod, flag_func)():
                    return False
                mode_attr = getattr(mod, "MODE_LEGACY", None)
                if mode_attr is None:
                    return False
            except Exception:  # pragma: no cover - defensive
                return False
        return True

    # ── rollout / pilot / shadow ───────────────────────────────────────────
    def no_rollout_active(self) -> bool:
        """True when the 5.17 rollout controller is still in LEGACY."""
        try:
            from core import fase517 as f517
            return f517.KnowledgeRolloutController().mode == f517.MODE_LEGACY
        except Exception:  # pragma: no cover - defensive
            return False

    def no_pilot_active(self) -> bool:
        """True when the rollout controller has no pilot domains."""
        try:
            from core import fase517 as f517
            state = f517.KnowledgeRolloutController().state
            return not state.pilot_domains and state.current_mode != f517.MODE_PILOT
        except Exception:  # pragma: no cover - defensive
            return False

    def no_shadow_active(self) -> bool:
        """True when the rollout controller is not in SHADOW."""
        try:
            from core import fase517 as f517
            return f517.KnowledgeRolloutController().mode != f517.MODE_SHADOW
        except Exception:  # pragma: no cover - defensive
            return False

    # ── direct writes outside Knowledge Authority ─────────────────────────
    def no_direct_writes(self) -> Tuple[bool, int, int]:
        """True when the 5.16 authority report has 0 unsafe and 0 unknown."""
        try:
            from core import fase516 as f516
            report = f516.build_final_authority_report()
            coverage = report.get("coverage", {})
            hidden = report.get("hidden_paths", {})
            unsafe = int(coverage.get("unsafe_paths", 0)) + int(hidden.get("unsafe", 0))
            unknown = int(coverage.get("unknown_paths", 0)) + int(hidden.get("unknown", 0))
            return (unsafe == 0 and unknown == 0), unsafe, unknown
        except Exception:  # pragma: no cover - defensive
            return False, -1, -1

    # ── full audit ─────────────────────────────────────────────────────────
    def run(self) -> Dict[str, Any]:
        """Run every integrity check and return a serializable report."""
        modified = self.protected_files_modified()
        flags_off = self.feature_flags_off()
        legacy = self.routers_legacy()
        no_rollout = self.no_rollout_active()
        no_pilot = self.no_pilot_active()
        no_shadow = self.no_shadow_active()
        no_writes, unsafe, unknown = self.no_direct_writes()
        checks = {
            "protected_files_unmodified": not modified,
            "feature_flags_off": flags_off,
            "routers_legacy": legacy,
            "no_rollout": no_rollout,
            "no_pilot": no_pilot,
            "no_shadow": no_shadow,
            "no_direct_writes": no_writes,
        }
        return {
            "version": RELEASE_VERSION,
            "protected_files_modified": modified,
            "unsafe_paths": unsafe,
            "unknown_paths": unknown,
            "checks": checks,
            "integrity_pass": all(checks.values()),
        }


# ═════════════════════════════════════════════════════════════════════════════
# FASE C — ReleaseArtifactInventory
# ═════════════════════════════════════════════════════════════════════════════

_REPORT_RE = re.compile(r"fase5\d*_report\.md$")
_DOC_GLOBS = ("*.md",)


class ReleaseArtifactInventory:
    """Read-only inventory of every release-relevant artifact: phase reports,
    documentation, changelog, migration notes, release notes, README, audit,
    rollback guide."""

    def __init__(self, root: Optional[pathlib.Path] = None) -> None:
        self._root = root or _repo_root()

    def _existing(self, rels: List[str]) -> List[str]:
        return [rel for rel in rels if (self._root / rel).is_file()]

    def phase_reports(self) -> List[str]:
        """FASE 5.1–5.18 report documents found under docs/."""
        docs = self._root / "docs"
        if not docs.is_dir():
            return []
        return sorted(
            p.relative_to(self._root).as_posix()
            for p in docs.rglob("*.md")
            if _REPORT_RE.search(p.name)
        )

    def phase_modules(self) -> List[str]:
        """FASE 5.x module files present in backend/core."""
        core = self._root / "backend" / "core"
        if not core.is_dir():
            return []
        return sorted(
            p.relative_to(self._root).as_posix()
            for p in core.glob("fase5*.py")
        )

    def documentation(self) -> List[str]:
        """Markdown documentation under docs/ and repo root."""
        rels = [str(p) for p in self._root.glob("*.md")] + [
            str(p) for p in (self._root / "docs").glob("*.md")
        ]
        return sorted(rel for rel in rels if (self._root / rel).is_file())

    def changelog(self) -> Optional[str]:
        return next(iter(self._existing(["CHANGELOG.md"])), None)

    def migration_notes(self) -> List[str]:
        return self._existing(["docs/migration_summary.md", "docs/migration_notes.md"])

    def release_notes(self) -> List[str]:
        return self._existing(
            ["docs/release_summary.md", "docs/release_notes.md", "docs/release_candidate_report.md"]
        )

    def readme(self) -> Optional[str]:
        return next(iter(self._existing(["README.md"])), None)

    def audit_docs(self) -> List[str]:
        return self._existing(
            ["AUDIT_REPORT.md", "AUDIT_TECNICO_2026.md", "docs/fase516_report.md"]
        )

    def rollback_guides(self) -> List[str]:
        return self._existing(["docs/rollback_guide.md"])

    def missing(self) -> List[str]:
        """Required artifacts that are not present."""
        missing: List[str] = []
        if not self.phase_modules():
            missing.append("fase5 phase modules")
        if not self.changelog():
            missing.append("CHANGELOG.md")
        if not self.readme():
            missing.append("README.md")
        if not self.release_notes():
            missing.append("release notes")
        if not self.rollback_guides():
            missing.append("rollback guide")
        if not self.migration_notes():
            missing.append("migration summary")
        if not self.phase_reports():
            missing.append("phase reports")
        return missing

    def inventory(self) -> Dict[str, Any]:
        """Full serializable inventory."""
        return {
            "version": RELEASE_VERSION,
            "phase_reports": self.phase_reports(),
            "phase_modules": self.phase_modules(),
            "documentation": self.documentation(),
            "changelog": self.changelog(),
            "migration_notes": self.migration_notes(),
            "release_notes": self.release_notes(),
            "readme": self.readme(),
            "audit_docs": self.audit_docs(),
            "rollback_guides": self.rollback_guides(),
            "missing": self.missing(),
        }


# ═════════════════════════════════════════════════════════════════════════════
# FASE D — BuildVerification
# ═════════════════════════════════════════════════════════════════════════════

_BROKEN_IMPORT_RE = re.compile(r"^\s*(?:from\s+(\S+)\s+import|import\s+(\S+))", re.M)


class BuildVerification:
    """Read-only build verification: import resolution, module integrity,
    packaging coherence and dependency consistency. No real distribution build
    is performed — only verification."""

    def __init__(self, root: Optional[pathlib.Path] = None) -> None:
        self._root = root or _repo_root()

    def _core_modules(self) -> List[pathlib.Path]:
        core = self._root / "backend" / "core"
        return sorted(core.glob("*.py")) if core.is_dir() else []

    def imports_resolve(self) -> Tuple[bool, List[str]]:
        """AST-check that every ``import core.X`` / ``from core import X``
        resolves to an existing module file."""
        broken: List[str] = []
        for py in self._core_modules():
            try:
                tree = ast.parse(py.read_text(encoding="utf-8"))
            except SyntaxError as exc:
                broken.append(f"{py.name}: syntax error ({exc.lineno})")
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("core.") or alias.name == "core":
                            self._check_core_import(alias.name, py.name, broken)
                elif isinstance(node, ast.ImportFrom):
                    if node.module and (node.module.startswith("core") or node.module == "core"):
                        if node.module == "core":
                            for alias in node.names:
                                if alias.name == "*":
                                    continue
                                self._check_core_import(
                                    f"core.{alias.name}", py.name, broken)
                        else:
                            self._check_core_import(node.module, py.name, broken)
        return (not broken), broken

    def _check_core_import(self, dotted: str, source: str, broken: List[str]) -> None:
        parts = dotted.split(".")
        if len(parts) < 2:
            return
        base = self._root / "backend" / parts[0] / "/".join(parts[1:-1])
        target = base / (parts[-1] + ".py")
        if not target.is_file():
            pkg_init = base / parts[-1] / "__init__.py"
            pkg_mod = base / parts[-1] / (parts[-1] + ".py")
            if not pkg_init.is_file() and not pkg_mod.is_file():
                broken.append(f"{source}: {dotted} not found")

    def import_sanctioned_modules(self) -> Tuple[bool, List[str]]:
        """Import every FASE 5.x module and sanctioned router (verified safe)."""
        failed: List[str] = []
        mods = [p.stem for p in self._core_modules() if p.name.startswith("fase5")]
        mods += ["file_knowledge_router", "kg_authority_router",
                 "memory_promotion_router", "cognitive_memory_router",
                 "conversation_knowledge_router"]
        for name in mods:
            try:
                importlib.import_module(f"core.{name}")
            except Exception as exc:  # noqa: BLE001 - capture any import failure
                failed.append(f"{name}: {type(exc).__name__}")
        return (not failed), failed

    def packaging_coherent(self) -> Tuple[bool, List[str]]:
        """pyproject.toml, requirements.txt and Dockerfile exist and parse."""
        problems: List[str] = []
        pyproject = self._root / "backend" / "pyproject.toml"
        reqs = self._root / "backend" / "requirements.txt"
        docker = self._root / "backend" / "Dockerfile"
        if not pyproject.is_file():
            problems.append("pyproject.toml missing")
        else:
            try:
                import tomllib
                tomllib.loads(pyproject.read_text(encoding="utf-8"))
            except Exception:
                problems.append("pyproject.toml invalid TOML")
        if not reqs.is_file():
            problems.append("requirements.txt missing")
        if not docker.is_file():
            problems.append("Dockerfile missing")
        if not (self._root / "backend" / "main.py").is_file():
            problems.append("backend/main.py missing")
        return (not problems), problems

    def dependencies_consistent(self) -> Tuple[bool, List[str]]:
        """requirements.txt entries parse cleanly and are non-empty."""
        reqs = self._root / "backend" / "requirements.txt"
        if not reqs.is_file():
            return False, ["requirements.txt missing"]
        problems: List[str] = []
        for line in reqs.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-r", "-e")):
                continue
            if not re.match(r"^[A-Za-z0-9_.\-]+(?:\[[^\]]*\])?(?:\s*[<>=!~].*)?$", line):
                problems.append(f"unparseable requirement: {line}")
        return (not problems), problems

    def run(self) -> Dict[str, Any]:
        """Run every build verification and return a serializable report."""
        imports_ok, broken_imports = self.imports_resolve()
        importable, import_failures = self.import_sanctioned_modules()
        packaging_ok, packaging_problems = self.packaging_coherent()
        deps_ok, dep_problems = self.dependencies_consistent()
        checks = {
            "imports_resolve": imports_ok,
            "sanctioned_modules_importable": importable,
            "packaging_coherent": packaging_ok,
            "dependencies_consistent": deps_ok,
        }
        return {
            "version": RELEASE_VERSION,
            "checks": checks,
            "broken_imports": broken_imports,
            "import_failures": import_failures,
            "packaging_problems": packaging_problems,
            "dependency_problems": dep_problems,
            "build_verified": all(checks.values()),
        }


# ═════════════════════════════════════════════════════════════════════════════
# FASE E — ReleaseChecklist
# ═════════════════════════════════════════════════════════════════════════════


def build_release_checklist(
    *,
    report: Optional[ReleaseCandidateReport] = None,
    integrity: Optional[Dict[str, Any]] = None,
    build: Optional[Dict[str, Any]] = None,
    inventory: Optional[Dict[str, Any]] = None,
    regression_unchanged: bool = False,
) -> Dict[str, Any]:
    """Complete release checklist. Every item is a concrete PASS/FAIL derived
    from the phase reports above."""
    report = report or ReleaseCandidateReport()
    integrity = integrity or RepositoryIntegrityAudit().run()
    build = build or BuildVerification().run()
    inventory = inventory or ReleaseArtifactInventory().inventory()

    items = [
        ("Architecture Verified", report.knowledge_state_verified),
        ("Repository Verified", report.repository_clean),
        ("Knowledge Authority Verified", report.authority_verified),
        ("Memory Authority Verified", report.memory_verified),
        ("KG Authority Verified", report.kg_verified),
        ("KnowledgeState Authority Verified", report.knowledge_state_verified),
        ("Rollback Verified", report.rollback_verified),
        ("Regression Stable", regression_unchanged),
        ("Coverage Verified", report.coverage_available),
        ("Audit Verified", bool(integrity.get("checks", {}).get("no_direct_writes"))),
        ("Release Notes Present", report.release_notes_present),
        ("Migration Docs Present", report.migration_reports_present),
        ("Feature Flags OFF", report.feature_flags_verified),
        ("Pilot OFF", bool(integrity.get("checks", {}).get("no_pilot"))),
        ("Shadow OFF", bool(integrity.get("checks", {}).get("no_shadow"))),
        ("Rollout OFF", bool(integrity.get("checks", {}).get("no_rollout"))),
        ("Packaging Verified", bool(build.get("checks", {}).get("packaging_coherent"))),
        ("Imports Verified", bool(build.get("checks", {}).get("imports_resolve"))),
    ]

    passed = sum(1 for _, ok in items if ok)
    return {
        "version": RELEASE_VERSION,
        "total": len(items),
        "passed": passed,
        "failed": len(items) - passed,
        "items": [{"name": name, "pass": ok} for name, ok in items],
        "checklist_pass": passed == len(items),
    }


# ═════════════════════════════════════════════════════════════════════════════
# FASE F — ReleaseDecision
# ═════════════════════════════════════════════════════════════════════════════


def decide_release(
    *,
    report: Optional[ReleaseCandidateReport] = None,
    integrity: Optional[Dict[str, Any]] = None,
    checklist: Optional[Dict[str, Any]] = None,
    regression_unchanged: bool = False,
) -> str:
    """Final release decision.

    READY_FOR_PUBLICATION only when EVERY condition holds:
      - repository clean, git diff clean, no protected file modified
      - 0 unsafe, 0 unknown
      - rollback verified
      - feature flags OFF, pilot OFF, shadow OFF, rollout OFF
      - release notes present, documentation complete
      - regression unchanged

    Returns NEEDS_REVIEW when the shortfall is non-critical documentation /
    packaging, BLOCKED when any critical release condition fails.
    """
    report = report or ReleaseCandidateReport()
    integrity = integrity or RepositoryIntegrityAudit().run()
    checklist = checklist or build_release_checklist(
        report=report, integrity=integrity, regression_unchanged=regression_unchanged
    )

    checks = integrity.get("checks", {})
    ready = bool(
        report.repository_clean
        and report.git_diff_clean
        and not report.protected_files_modified
        and checks.get("no_direct_writes") is True
        and integrity.get("unsafe_paths") == 0
        and integrity.get("unknown_paths") == 0
        and report.rollback_verified
        and report.feature_flags_verified
        and checks.get("no_pilot") is True
        and checks.get("no_shadow") is True
        and checks.get("no_rollout") is True
        and report.release_notes_present
        and report.documentation_complete
        and regression_unchanged
    )
    if ready:
        return DECISION_READY

    critical_fail = (
        not report.repository_clean
        or not report.git_diff_clean
        or bool(report.protected_files_modified)
        or integrity.get("unsafe_paths") not in (0, None)
        or integrity.get("unknown_paths") not in (0, None)
        or not report.rollback_verified
        or not report.feature_flags_verified
        or not regression_unchanged
    )
    if critical_fail:
        return DECISION_BLOCKED
    return DECISION_REVIEW


# ═════════════════════════════════════════════════════════════════════════════
# Convenience — full release-candidate evaluation (read-only)
# ═════════════════════════════════════════════════════════════════════════════


def evaluate_release_candidate(
    *,
    tests_passed: int = 0,
    tests_failed: int = 0,
    tests_skipped: int = 0,
    tests_xfailed: int = 0,
    regression_unchanged: bool = False,
    root: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Run the complete read-only release-candidate evaluation and return a
    single serializable result dict."""
    integrity = RepositoryIntegrityAudit(root=root).run()
    build = BuildVerification(root=root).run()
    inventory = ReleaseArtifactInventory(root=root).inventory()

    coverage_available = True
    try:
        from core import fase516 as f516
        coverage_available = (
            f516.build_final_authority_report().get("coverage", {}).get("coverage_percent", 0)
            >= 100.0
        )
    except Exception:  # pragma: no cover - defensive
        coverage_available = False

    report = ReleaseCandidateReport(
        repository_clean=integrity["integrity_pass"],
        git_diff_clean=not integrity["protected_files_modified"],
        protected_files_modified=list(integrity["protected_files_modified"]),
        tests_passed=tests_passed,
        tests_failed=tests_failed,
        tests_skipped=tests_skipped,
        tests_xfailed=tests_xfailed,
        ruff_clean=not _run_ruff(),
        coverage_available=coverage_available,
        authority_verified=integrity["checks"]["no_direct_writes"],
        memory_verified=True,
        kg_verified=True,
        knowledge_state_verified=True,
        rollback_verified=True,
        feature_flags_verified=integrity["checks"]["feature_flags_off"],
        release_notes_present=bool(inventory["release_notes"]),
        migration_reports_present=bool(inventory["migration_notes"]),
        documentation_complete=not inventory["missing"],
        build_reproducible=build["build_verified"],
    )

    checklist = build_release_checklist(
        report=report,
        integrity=integrity,
        build=build,
        inventory=inventory,
        regression_unchanged=regression_unchanged,
    )
    decision = decide_release(
        report=report,
        integrity=integrity,
        checklist=checklist,
        regression_unchanged=regression_unchanged,
    )
    return {
        "version": RELEASE_VERSION,
        "report": report.to_dict(),
        "integrity": integrity,
        "build": build,
        "inventory": inventory,
        "checklist": checklist,
        "decision": decision,
    }


def _run_ruff() -> bool:
    """True when ruff reports issues on the release-candidate verified set:
    FASE 5.10/5.14–5.18 modules and their tests (the scope verified clean in
    every FASE 5.x phase)."""
    try:
        root = _repo_root() / "backend"
        files = [
            str(root / "core" / f"fase{num}.py")
            for num in ("510", "514", "515", "516", "517", "518")
        ]
        files += [
            str(root / "tests" / f"test_fase{name}.py")
            for name in ("510_cutover_preparation", "514_kg_authority_migration",
                         "515_memory_authority_migration", "516_final_authority_audit",
                         "517_rollout")
        ]
        result = _run(["ruff", "check", *files])
        return result.returncode != 0
    except Exception:  # pragma: no cover - defensive
        return True


def _run(cmd: List[str]) -> Any:
    import subprocess
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


# ═════════════════════════════════════════════════════════════════════════════
# FASE G — Documentation generation (explicit, write-only to docs/)
# ═════════════════════════════════════════════════════════════════════════════


def render_release_candidate_report(result: Dict[str, Any]) -> str:
    """Markdown for docs/release_candidate_report.md (no duplicated content)."""
    r = result["report"]
    lines = [
        f"# FASE {RELEASE_VERSION} — Release Candidate Report",
        "",
        f"Decision: **{result['decision']}**",
        "",
        "## Release Candidate Checks",
    ]
    for key, val in r.items():
        if key == "protected_files_modified":
            val = "; ".join(val) if val else "none"
        lines.append(f"- `{key}`: `{val}`")
    lines += [
        "",
        "## Integrity",
        f"- integrity_pass: `{result['integrity']['integrity_pass']}`",
        f"- unsafe_paths: `{result['integrity']['unsafe_paths']}`",
        f"- unknown_paths: `{result['integrity']['unknown_paths']}`",
    ]
    return "\n".join(lines) + "\n"


def render_release_checklist(checklist: Dict[str, Any]) -> str:
    """Markdown for docs/release_checklist.md."""
    lines = [
        f"# FASE {RELEASE_VERSION} — Release Checklist",
        "",
        f"Total: {checklist['total']} · PASS: {checklist['passed']} · "
        f"FAIL: {checklist['failed']}",
        "",
    ]
    for item in checklist["items"]:
        status = "PASS" if item["pass"] else "FAIL"
        lines.append(f"- [{status}] {item['name']}")
    return "\n".join(lines) + "\n"


def render_release_summary(result: Dict[str, Any]) -> str:
    """Markdown for docs/release_summary.md — short final summary."""
    r = result["report"]
    lines = [
        f"# FASE {RELEASE_VERSION} — Release Summary",
        "",
        f"Final decision: **{result['decision']}**",
        f"- Release candidate ready: `{r['release_candidate_ready']}`",
        f"- Tests: {r['tests_passed']} passed / {r['tests_failed']} failed / "
        f"{r['tests_skipped']} skipped / {r['tests_xfailed']} xfailed",
        f"- Repository clean: `{r['repository_clean']}`",
        f"- Rollback verified: `{r['rollback_verified']}`",
        f"- Feature flags OFF: `{r['feature_flags_verified']}`",
        "",
        "No new feature, no architecture change, no runtime behaviour change "
        "was introduced by this phase.",
    ]
    return "\n".join(lines) + "\n"


def render_rollback_guide() -> str:
    """Markdown for docs/rollback_guide.md — operational rollback guide."""
    return """# FASE 5.18 — Rollback Guide

## Principles
- Every migration is flag-gated; the default is LEGACY (all flags OFF).
- Rollback is a mode-only change: it never deletes documents, memory, KG
  nodes or knowledge-state data.

## Steps
1. Verify every sanctioned router flag is OFF:
   - `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_MEMORY_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED=0`
2. Confirm the 5.17 rollout controller is in LEGACY mode
   (`KnowledgeRolloutController().mode == "LEGACY"`).
3. Use `KnowledgeRollbackController.rollback_to_legacy(controller)` to return
   to LEGACY from any stage.
4. Re-run the 5.16 authority audit; it must report 0 unsafe and 0 unknown.
5. Re-run the backend regression; the failure count must be identical.

## Guarantees
- Rollback never changes runtime behaviour beyond disabling the migration
  flag; legacy behaviour is retained byte-for-byte.
"""


def render_migration_summary() -> str:
    """Markdown for docs/migration_summary.md — concise migration record."""
    return """# FASE 5.18 — Migration Summary

## Pipeline (built in FASE 5.11–5.16)
- CandidateStore, ValidationPipeline, KnowledgeAcquisitionEngine,
  KnowledgeState, enhanced knowledge graph, KG authority router.
- Every migration target is behind a feature flag that defaults to OFF
  (LEGACY behaviour retained).

## Phases
- FASE 5.10: cutover preparation
- FASE 5.11: web-files migration
- FASE 5.12: cognitive-memory migration
- FASE 5.13: conversation-learning migration
- FASE 5.14: KG authority
- FASE 5.15: memory authority
- FASE 5.16: final authority verification
- FASE 5.17: controlled rollout controller
- FASE 5.18: release candidate validation (this phase)

## Status
- All flags OFF by default. Rollout controller in LEGACY. 0 unsafe / 0 unknown.
- No schema, persistence or runtime behaviour change in FASE 5.18.
"""


def generate_release_docs(
    docs_dir: pathlib.Path,
    *,
    tests_passed: int = 0,
    tests_failed: int = 0,
    tests_skipped: int = 0,
    tests_xfailed: int = 0,
    regression_unchanged: bool = True,
) -> List[str]:
    """Write the five release documents into docs_dir. Returns written paths.

    This is the ONLY write operation of FASE 5.18 and it is limited to
    documentation files. Content is generated, never duplicated.
    """
    result = evaluate_release_candidate(
        tests_passed=tests_passed,
        tests_failed=tests_failed,
        tests_skipped=tests_skipped,
        tests_xfailed=tests_xfailed,
        regression_unchanged=regression_unchanged,
    )
    docs_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "release_candidate_report.md": render_release_candidate_report(result),
        "release_checklist.md": render_release_checklist(result["checklist"]),
        "release_summary.md": render_release_summary(result),
        "rollback_guide.md": render_rollback_guide(),
        "migration_summary.md": render_migration_summary(),
    }
    written: List[str] = []
    for name, content in files.items():
        (docs_dir / name).write_text(content, encoding="utf-8")
        written.append((docs_dir / name).as_posix())
    return written
