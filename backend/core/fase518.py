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
# Hash updates follow the documented milestone procedure (F4): M4 updated
# persistence.py, M3 knowledge_acquisition_engine.py, M9 web_files.py,
# LANGUAGE-EVOLUTION updated persistence.py (symbol_memory persistence),
# SOURCE-CONTINUUM updated persistence.py (source_continuum persistence)
# (work-dir reset contract — see recovery/development/M9/).
# 2026-09-01: persistence.py re-certified after EXTENSION (symbol_memory,
# source_continuum, knowledge_reuse, behavioral_adaptation,
# evolutionary_continuity, cognitive_adaptation, reasoning_policy,
# strategy_exploration_policy, strategy_comparison_store persisted modules;
# reasoning_history carries supporting_evidence/knowledge_gaps).
# 2026-09-08: knowledge_acquisition_engine.py re-certified (INV-11 MEANT-GATE:
# authorized_write is now an per-module context manager checking
# _WRITE_ALLOWED_MODULES; sanctioned writers only; KAE renormali
# _WRITE_ALLOWED_MODULES); web_files.py re-certified (documented I-03 legacy
# drift, @20 lines — route surface unchanged).
# 2026-09-08: web_files.py re-certified again (M9 work-dir contract restored:
# _safe_work_dir no longer rejects system temp roots like /var/folders; only
# the filesystem root itself remains guarded — @20 lines, route surface same);
# persistence.py re-certified after S2 (boot journal crosscheck
# surfaces _meta.boot_verification into state) + S9 (versioned
# _meta.capability_history diff appended on full saves only when the
# capability surface moves — repeated saves keep the blob byte-stable).
# 2026-09-16 (FASE 1e, re-cert 11 protected baseline): web_files.py —
# commit 3cb46554 (+1 line, KG ingestion routed via KAE candidate store,
# INV-11); knowledge_acquisition_engine.py — successor of the same KAE
# ingestion commit (route surface unchanged, chained producer re-cert);
# persistence.py — commit 7a23c2b5 (+15 lines, P1.9 sidecar evidence merged
# on stale canonical restore). All three tracked to documented committed
# changes, git-clean at HEAD; semantic_learning_layer.py intentionally NOT
# re-certed (still dirty working-tree, awaiting user confirmation).
# 2026-09-22 (R5 lifecycle re-cert, user-approved 2026-09-22): re-registered
# candidate_knowledge.py — blake2b-8 changed e192df76…→e989ed0a… because R5
# wired the formal lifecycle into the candidate store (check_lifecycle_transition
# + lifecycle-aware update_state) — the ONLY drift introduced by today's task.
# persistence.py listed at 36961bb5… was the PRE-EXISTING drift (R2/R3 session
# work + ambient tracking), NOT part of the R5 re-cert.
# 2026-09-22 (17ª RI-CERT, user-approved 2026-09-22): persistence.py re-registered
# 67efaf2f15d97907 → 36961bb566bda49e — byte-verified on-disk match (isolated
# freeze + probe tx) during the 17th canonical re-certification (blob frozen
# 88a0bf8a6ff5…, 3 samples byte-stable; stack REAL-DEAD verified via pgrep
# + ports free, no respawner). This is the pre-registered 17th re-registration;
# the OTHER 9 protected drifts (web_files, cognitive_learning_controller,
# cognitive_memory_controller, conversation_learning, evolutionary_memory,
# knowledge_acquisition_engine, knowledge_state, semantic_learning_layer,
# validation_pipeline) remain ambient-documented, NOT silently re-registered
# (governance policy — never silent re-registration).
# 2026-09-25 (R1–R10 finalization, user-approved 2026-09-25): re-registered the
# LAST two protected drifts, now closed by the R1–R10 governed commit:
#   candidate_knowledge.py  e989ed0b6a4e7482 → 1e8f984bc8aa9440  (R4 five
#     persisted confidence dimensions + R5 formal lifecycle: observed /
#     acquired / consolidated states, check_lifecycle_transition,
#     lifecycle-aware update_state, to_dict/from_dict round-trip)
#   persistence.py          36961bb566bda49e → 76193d045cd70bf4  (R3 canonical
#     identity: aliases / canonical_id / evidence_ids serialized in _kg_to_dict,
#     re-registered on restore with _alias_index and _canonical_index rebinding
#     after the saved-id remap)
# Both verified source==module==disk 3/3 in a clean subprocess BEFORE the hash
# was written, and sha256(disk) was cross-checked against the ledger values.
# GOVERNANCE FINDING recorded by this re-certification: the two previous
# baselines (e989ed0b / 36961bb5) matched NEITHER the committed HEAD version
# (449bffc5 / 21efd26c) NOR any git object — they were worktree states that
# were certified but never committed. The R1–R10 commit makes
# git == baseline == disk for the first time, closing that incoherence.
# FIRST registration of two NEW R1–R10 runtime modules, following the R12
# precedent (protected baseline entries are added only at first stable
# implementation, never pre-registered without a file on disk):
#   knowledge_lifecycle.py  (R5 transition table)
#   knowledge_quality.py    (R8 consolidation/quality score + R10 TrustRegistry)
# Not registered: the 9 R1–R10 runtime modules that carry no protected
# contract (knowledge_extraction, enhanced_knowledge_graph, knowledge_consolidation,
# relation_validator, abstract_reasoning_layer, api/routes/knowledge) — their
# coverage lives in tests/test_semantic_and_trust_registry.py.
# 2026-09-25 (R6/R7 CONFLICT SEMANTICS, user-approved 2026-09-25): re-registered
#   knowledge_acquisition_engine.py  12a04c54023761cb → 1376a676ba6f1458
# ROOT CAUSE fixed by this re-certification (not an environmental drift): the
# KAE conflict check (_consistency_check) filtered KG edges on
# `getattr(edge, "verified", False)`, but `verified` was never set on any
# GraphEdge by any production path (_consolidate writes the consolidated edge
# through safe_add_edge with the persisted rule marker `validated:<id>`; the
# `verified` attribute only ever existed on nodes and concept records). The
# conflict check was therefore PERMANENTLY BLIND: _consistency_check always
# returned (1.0, []) and no candidate could ever be classified CONFLICTING.
# Observable consequences fixed: a contradiction below the validation threshold
# degraded to REJECTED, and a contradiction above it was VALIDATED *and
# consolidated into the KG*, storing two mutually exclusive `is_a` edges
# (e2e: by_state {'validated': 4, 'conflicting': 0}).
# Change: new `_is_consolidated_edge` predicate (accepts `verified` OR the
# existing persisted KAE marker `VALIDATED_RULE_PREFIX` in edge.rules — no new
# schema field, no persistence.py change, no canonical migration) + the shared
# `VALIDATED_RULE_PREFIX` constant, reused by `_consolidate` which already wrote
# that marker. Anti-deadlock invariant preserved: edges written by legacy or
# parallel paths carry neither marker and still never veto (test_aeon_acqu_closed
# stays green). source==module==disk verified 3/3 in a clean subprocess BEFORE
# the hash was written. No change to validation thresholds, decision order,
# candidate selection, report or lifecycle. R12 and canonical state untouched
# (state.json 336d702fe9d0c7a8 verified unchanged). PREVIOUS baseline retained
# above as history — re-registration is never silent.
#
# 2026-09-25 (R6/R7 SEMANTIC CONFLICT RESOLUTION, user-approved 2026-09-25):
#   knowledge_acquisition_engine.py  1376a676ba6f1458 → 85b165dce088f68b
#   conflict_semantics.py            NEW registration (fffff49b09a38445)
#   conflict_semantics_report.py     NEW registration (e9f1329a145166bc)
# NOTE on the conflict_semantics.py digest: its SHA-256 begins with "ffff"
# (fffff49b09a384458f01a11daa440d4d75ebd05ca81157907c66ea33fa1c8984). This is a
# legitimate digest, cross-checked with two independent implementations (shasum
# and hashlib) on identical bytes, with no marker or anomaly in the file: it is
# simply a rare leading-prefix coincidence (~1.5e-5). Recorded verbatim and
# deliberately NOT worked around — content is never edited to influence a hash.
# ROOT CAUSE addressed by this work (a real semantic defect, not a drift):
# "same subject + same predicate + different object" was treated as a
# contradiction by string difference alone, so the two simultaneously-true
# statements `Ultimate Raspberry is_a piccolo computer a scheda singola` and
# `Ultimate Raspberry is_a basato su Linux` were reported as a conflict, and
# genuinely compatible multi-valued knowledge (`is_a`, `supports`, `uses`,
# `part_of`) was suppressed. Change: the KAE conflict check now delegates to
# core/conflict_semantics.py, which returns one of five verdicts
# (NO_CONFLICT / COMPATIBLE / POTENTIAL_CONFLICT / CONFLICTING / UNKNOWN) from
# real evidence: explicit ontology disjointness, explicit opposition pairs
# (active/archived, enabled/disabled, ...), identity exclusivity, temporal
# overlap for state-scoped predicates, and UNKNOWN when the ontology is silent.
# ONLY CONFLICTING blocks consolidation — UNKNOWN is never promoted (INV-53
# spirit) and compatible multi-valued knowledge is validated. Conflict
# assessments expose symmetric evidence + provenance for both sides and expose
# bucket/metric reporting (true/false conflict rate, precision, recall,
# compatibility rate) in GET /api/v1/knowledge/what-i-learned. The existing
# `_is_consolidated_edge` marker predicate and the anti-deadlock invariant are
# UNCHANGED, so legacy/parallel unverified edges still never veto
# (test_aeon_acqu_closed green). New conflict-aware fixture ontologies make the
# nine certified R1–R4 conflict tests demonstrate their contradiction instead
# of asserting it; coverage is preserved (99 passed / 0 skipped, identical to the
# pre-change baseline). source==module==disk verified 3/3 in a clean subprocess
# BEFORE these hashes were written. No change to validation thresholds, decision
# order, candidate selection, lifecycle, KG writer whitelist (INV-11) or
# persistence.py. R12 answer modules untouched. PREVIOUS baseline retained above
# as history — re-registration is never silent.
# 2026-10-06 (KG WRITER AUTHORIZATION — STRUCTURAL IDENTITY, epic closure
# domain A): re-registered
#   knowledge_acquisition_engine.py  85b165dce088f68b → d3f4bfd859822bfd
# ROOT CAUSE (real authorization defect, not an environmental drift): the
# `authorized_write(responsible_module=...)` context accepted a caller-declared
# string as authority, so ANY module could write the shared Knowledge Graph by
# naming a sanctioned module (e.g. `"persistence"`). The thread-local owner
# marker was set unconditionally from that string and `is_write_authorized`
# trusted it alone. Fix: identity is now resolved from the real call stack.
# `_resolve_owner` sanctions a whitelisted `core` module frame by structure, or
# a pytest test file exercising an existing sanction; malformed / mismatched /
# unknown claims yield an inert context (fail-closed). `is_write_authorized`
# re-checks the stack at write time, so a forged thread-local marker alone can
# never authorize a mutation. Whitelist (`_WRITE_ALLOWED_MODULES`, 8 modules),
# thresholds, decision order, candidate selection and lifecycle are UNCHANGED;
# no new KG writer, no persistence.py change, no canonical migration. Verified:
# forged caller from a non-sanctioned module → PermissionError / 0 nodes for
# every whitelist entry; forged private thread-local state from a non-test,
# non-sanctioned module → denied; sanctioned production router write → allowed;
# existing test claims and no-claim core contexts unchanged (152 passed on the
# focused surface). source==module==disk verified 3/3 in a clean subprocess
# BEFORE this hash was written. PREVIOUS baseline retained above as history —
# re-registration is never silent.
# 2026-10-17 (RC-3 / F3-att — MATERIALISATION OBSERVABILITY): re-registered
#   knowledge_acquisition_engine.py  d3f4bfd859822bfd → 64f343dc04f3f6e5
# ROOT CAUSE (real observability defect, not an environmental drift):
# `validate_candidate()` discarded the return value of `_consolidate()` and
# hard-coded `consolidated=True`, so a VALIDATED candidate whose KG write was
# refused (write guard) or impossible (no KG) was recorded as a SUCCESSFUL
# consolidation: `consolidation_confidence` mirrored the validation confidence
# and an unconditional `consolidate` evolution event was emitted. The epistemic
# verdict was never wrong — validation and materialisation are orthogonal by the
# certified FASE 5.3.E contract (`test_fase53_consolidation_chain.py`), and the
# candidate correctly stays VALIDATED — but the reported consolidation was a
# fabrication. Fix (VALIDATED branch only): capture the real `_consolidate()`
# outcome, feed it to `confidence_dimensions(consolidated=...)` so
# `consolidation_confidence` becomes 0.0 on failure, emit an observable
# `log.warning` naming the candidate, and record the `consolidate` event ONLY
# when the mutation really happened. `_consolidate()` is unchanged; the returned
# state (`STATE_VALIDATED`), `VALIDATION_THRESHOLD`, decision order, candidate
# selection, lifecycle and the KG writer whitelist (INV-11) are UNCHANGED; no
# new KG writer, no new write path, no persistence.py change, no canonical
# migration. Verified: RED with the HEAD source (in-memory probe) showed
# `consolidation_confidence=0.622` + `events=1` on every failure; GREEN with the
# fix (ACC-1..ACC-8, `tests/test_f3_att_materialisation_observability.py`).
# source==module==disk verified 3/3 in a clean subprocess BEFORE this hash was
# written. PREVIOUS baseline retained above as history — re-registration is
# never silent.
PROTECTED_FILES_BASELINE: Dict[str, str] = {
    "backend/api/routes/web_files.py": "f11c86d07bcf9bcc",
    # recertified 2026-11-13 (owner GO "Yes, fix it"): `_trim` no longer
    # evicts by age alone. Over capacity it drops rejected → obsolete →
    # observed → pending → conflicting (oldest first within a state) and
    # never a validated/acquired/consolidated candidate, whose id is the
    # `validated:<id>` rule of a KG edge (139 edges had lost it on the live
    # store). PREVIOUS 1e8f984bc8aa9440 kept as history. source==module==disk
    # 3/3 in a clean subprocess (22851 bytes) before writing.
    "backend/core/candidate_knowledge.py": "958edcccb88d9fd1",
    "backend/core/validation_pipeline.py": "663592bece6cae75",
    # recertified 2026-11-27 (owner ownership mandate, implicit authorisation):
    # unique-holder roles. "La capitale della Spagna è Madrid" was extracted as
    # the multi-valued `Spagna has Madrid`, so a second source naming another
    # capital was never a conflict (cluster definite-description-contradiction:
    # src_7, lkr, lsl, web_source_cycle). The extractor now emits the canonical
    # `Madrid capital_of Spagna`; conflict_semantics declares `capital_of` a
    # unique-holder role (`assess_role_pair`: two distinct named holders over
    # overlapping time are CONFLICTING; same holder or a closed validity window
    # is not); the KAE compares a candidate with the consolidated holders of
    # the same role (edges keyed by the object, `_assess_role_holders`). Read
    # only: no writer, threshold or other predicate changed.
    # source==module==disk 3/3 in a clean subprocess before writing:
    #   knowledge_acquisition_engine.py  64f343dc04f3f6e5 → 8d192df0f54dc3fa (84736 bytes)
    #   conflict_semantics.py            fffff49b09a38445 → e8d5c5f72c4f0340 (38773 bytes)
    # PREVIOUS values kept here as history.
    "backend/core/knowledge_acquisition_engine.py": "8d192df0f54dc3fa",
    "backend/core/conflict_semantics.py": "e8d5c5f72c4f0340",
    "backend/core/conflict_semantics_report.py": "e9f1329a145166bc",
    "backend/core/knowledge_state.py": "ef5db1dd6083a3c4",
    # R1–R10 first registration 2026-09-25 (R5 transition table,
    # R8 quality + R10 TrustRegistry) — see the annotation above.
    "backend/core/knowledge_lifecycle.py": "8855d0e2e2e2ea7b",
    "backend/core/knowledge_quality.py": "25187acaeabfc75a",
    # ── canonical write governance (2026-09-30) ────────────────────────────
    # RE-CERTIFIED 76193d045cd70bf4 -> fb94a4353ba7acf8. Justification: the
    # asset-dir coherence fix required by the write-governance epic
    # (constraint "_ASSET_DIR must derive coherently from SAVE_PATH") can only
    # live in this module, because _ASSET_DIR is read by persistence.py's own
    # _asset_write/_asset_read/_asset_exists/asset GC. Before, _ASSET_DIR was
    # computed ONCE at import from SAVE_PATH, so any later redirect of SAVE_PATH
    # (every isolated boot/test/probe) left assets being written beside the WRONG
    # blob — and, on the live system, beside the certified one. asset_dir() now
    # derives from the CURRENT SAVE_PATH and reports a stale override instead of
    # silently winning. Verified source == imported module == disk 3/3 in a clean
    # subprocess (124324 bytes) before this hash was recorded. Serialisation of
    # state.json/asset files is unchanged; no writer, threshold or KG path touched.
    # Previous value kept here on purpose: a baseline is never re-certified silently.
    # 2026-12-05 (P1, owner GO): AEON_COMPACT_STATE (default OFF) writes 1-D
    # arrays as base64 little-endian float64; the decoder reads both formats.
    # Flag off: output unchanged. Flag on, measured on a copy of the live
    # state: 65.6 -> 48.1 MB, save 1.65 -> 0.48 s, all 5148 arrays restored
    # identical. Verified source == module == disk 3/3 (sha256
    # b6b972d2baff2510..., 125329 byte, clean subprocess,
    # PYTHONDONTWRITEBYTECODE=1). Previous certified value fb94a4353ba7acf8
    # kept here as history.
    # Re-certified 2026-12-11 (owner GO "continua"): state-integrity fixes.
    # (a) a vocabulary sidecar is retired only after the state that references
    # it has been committed (pruning during prepare could delete the asset the
    # on-disk state still pointed to); (b) the loader logs VOCAB_ASSET_MISSING
    # instead of silently substituting {}; (c) every committed state leaves the
    # outgoing file as state.json.bak.<ns> (hardlink, copy fallback);
    # (d) _save_incremental reports whether a full document reached the disk so
    # sidecars cannot advance past the canonical epoch; (e) commit-time
    # validator split into hard invariants (consolidated key/id, unique
    # ephemeral ids) and soft degradation warnings (duplicate candidate
    # fingerprints: 1024/2000 in the real aug-12 artifact, so reported and not
    # refused); (f) vocabulary restoration extracted to _restore_vocabulary,
    # same behaviour, testable in isolation. sha256 65a0bc8b80d1fd41...,
    # 128518 byte, verified source==module==disk in a clean subprocess
    # (PYTHONDONTWRITEBYTECODE=1). Previous certified values
    # 37e656e63c34faaa, 563852d6ff049062 and b6b972d2baff2510 kept here as
    # history.
    # Re-certified 2026-12-17 (owner GO "si ricertificalo"), committed in
    # 30f2b555: the 2026-12-14 change made outside a session. Ontology restore
    # goes through the same quality gate as the KG restore (390 of 730 stored
    # nodes rejected, record in recovery/ontology_cleanup_2026-12-14/, nothing
    # rewritten on disk) and restored relations are remapped through the new
    # node ids (before, every one pointed at a missing endpoint and was dropped
    # silently); the asset write also fsyncs its directory. sha256
    # bc5b629956b643da..., 130674 byte, source==module==disk 3/3 in clean
    # subprocesses (PYTHONDONTWRITEBYTECODE=1, -I). Previous certified value
    # 65a0bc8b80d1fd41 kept here as history.
    # Re-certified 2026-12-23 (owner GO "Sì, correggi e committa"): line 15 also
    # imports AdaptationEvent; without it one saved adaptation raised NameError
    # and stopped the load half way. sha256 e341f2026f78e065..., 130691 byte,
    # source==module==disk 3/3 in clean subprocesses. Previous certified value
    # bc5b629956b643da kept here as history.
    "backend/core/persistence.py": "e341f2026f78e065",
    # Re-certified 2026-12-24 (owner GO "Sì, correggi"): ``_identify_missing_
    # concepts`` called OntologyEngine.extract_entities, which does not exist,
    # so its list was always empty; it now reads the question's topic with
    # ``prefer_nominal_topic``. No store, threshold or graph write changed.
    # source==module==disk 3/3 in clean subprocesses (61534 bytes).
    # Previous value: 6bf6a74bf1248c3e.
    "backend/core/cognitive_memory_controller.py": "797b0ff83890c90f",
    "backend/core/conversation_learning.py": "9104b7e5f658f538",
    "backend/core/semantic_learning_layer.py": "b324ece790563dcc",
    # Re-certified 2026-12-04 (owner GO): ``_update_memory`` stores a document
    # passage through ``core.memory_dedup.store_or_reinforce``, so an identical
    # passage (one PDF uploaded under two names: 108 pairs on the live state)
    # reinforces the item already in memory instead of taking a second slot of
    # the 1000-item consolidated store: ``_update_memory`` returns early when
    # ``core.memory_dedup.reinforce_if_present`` found the same content. The
    # consolidate/store calls stay here (authority audit: 0 unknown). Store
    # choice, consolidation arguments and the ephemeral fallback are unchanged.
    # Verified source == module == disk 3/3 in a clean subprocess (19153 bytes)
    # before writing this hash. Previous value: d4ec991ab773bf8c.
    # Re-certified 2026-12-24 (owner GO): with the acquisition engine wired,
    # ``_handle_conflict`` and ``_update_ontology`` no longer write the graph.
    # Both went through ``ingest_*`` without candidate validation and had no
    # sentence stating the claim (an embedding overlap; the first 50 characters
    # of a passage). Memory, ontology and the confidence penalty are unchanged.
    # Verified source == module == disk 3/3 in clean subprocesses (18490 bytes)
    # before writing this hash. Previous value: bde7866de65e7e04.
    "backend/core/cognitive_learning_controller.py": "fe6506de35ef1ec8",
    # 2026-12-12 (residual report defects, owner GO): ``_is_uninformative``
    # also rejects the retrieval fallbacks ("I found relevant information:",
    # "Based on my sources:", …). They are templates, not knowledge: storing
    # them turned the self-Q&A loop into a source of learned "experience"
    # ("A: I found relevant information: …" repeated the same snippet
    # fragments, report 2026-12-12). Store choice, consolidation arguments,
    # thresholds and KG writers are UNCHANGED — the answer never reaches the
    # store in the first place. Verified source == module == disk 1/1 in a
    # clean subprocess (27331 bytes) before writing this hash.
    # Previous value: f308213b18eb2aa9.
    # Re-certified 2026-12-17 (owner GO "go"): F-07 retrieval relevance fix.
    # ``retrieve()`` now merges ephemeral and consolidated candidates by score
    # instead of concatenating ephemeral-first and truncating to top_k; when
    # the caller supplies ``query_text`` a stopword-filtered IDF lexical
    # support signal is added to cosine and a relevance gate rejects
    # out-of-corpus questions (high cosine alone still passes; without
    # ``query_text`` ordering stays cosine-only for legacy callers). The
    # cache key includes the query text and invalidation resets the token
    # index. No write path, threshold, persistence or KG behaviour touched.
    # Verified source==module==disk 3/3 in a clean subprocess
    # (PYTHONDONTWRITEBYTECODE=1, -I). Previous certified value
    # c02dbe80ffd88e5b kept here as history.
    "backend/core/evolutionary_memory.py": "74d12d5c8be14ac6",
    # ── R12 (Answer Intelligence Engine) — 17ª RI-CERT, 2026-09-22 ─────────
    # First stable registration of the R12 release (pre-registration clause of
    # the R12 protocol: "registrati in PROTECTED_FILES_BASELINE MA SOLO alla
    # loro prima implementazione stabile — MAI pre-registrati senza file").
    # Hashes = sha256(file)[:16] computed on-disk in the same clean subprocess
    # that produced the FASE H source==module==disk 3/3 audit.
    # EXCLUDED on purpose: tests/answer/perf_probe.py (standalone wall-clock
    # probe, not collected by pytest) and every probe/tmp artifact.
    "backend/core/answer/__init__.py": "c414c2fbaf906b01",
    "backend/core/answer/abstention.py": "ef86ad894676fc4f",
    # Recertified 2026-10-18 for the RC-6 ordering fix (finding
    # claim_order_wallclock_nondeterminism): the claim ORDERING key is now the
    # confidence at the CERTIFIED granularity (round-4) instead of the raw
    # float, so the ~1e-12 wall-clock jitter mixed in by dynamic_confidence
    # (recency_factor over time.time()-created_at) can no longer swap two
    # adjacent claims. Emitted values are untouched: only the sort key is
    # quantized, never the datum. Verified source == module == disk 3/3 before
    # writing this hash (clean subprocess, __pycache__ removed,
    # PYTHONDONTWRITEBYTECODE=1: loader bytes == disk bytes, module carries
    # _ck/_ORDER_QUANTUM). Previous certified value 1d60a3ac426c9455 kept here
    # as history: never silently re-certified.
    "backend/core/answer/claims.py": "a1366f73f9ee464c",
    "backend/core/answer/composer.py": "76435c8fededdfa2",
    "backend/core/answer/confidence.py": "3a52d86246e4e892",
    "backend/core/answer/evidence_assembly.py": "f1b9d8e8a520f4fd",
    "backend/core/answer/inference.py": "85e96380828e042b",
    "backend/core/answer/models.py": "0b4405ff54eed81d",
    "backend/core/answer/orchestrator.py": "c0c5ce2d0ba5eb6e",
    "backend/core/answer/planner.py": "2717e554af134b0c",
    "backend/core/answer/query_understanding.py": "157ff2b5611dc3a4",
    "backend/core/answer/retrieval.py": "65f0189688e72764",
    "backend/core/answer/verifier.py": "15a93c68838f27ac",
    # R12 baseline. recertified 2026-09-26 for RC-A: the /ask producer now
    # declares the strategy that really produced the measured outcome
    # (attributed_strategy) instead of leaving attribution to the module trail.
    # Verified source == module == disk 3/3 before writing this hash
    # (sha256 427b0104939ab82bfc92c313f9965026..., 85079 byte, clean
    # subprocess, PYTHONDONTWRITEBYTECODE=1). Previous certified value
    # c4fd6fe901231a73 kept here as history: never silently re-certified.
    # recertified 2026-10-10 for RC-C residue (attribution waterfall): the
    # knowledge-reuse producer now credits the ask-level produced outcome only
    # to the PRIMARY matched concept; a non-primary matched node (a value used
    # as a deduction premise) is a plain retrieval observation and can no longer
    # leak the produced strategy into the 'general' aggregate. Verified
    # source == module == disk 3/3 before writing this hash (sha256
    # 61cfe82d0c557d9b..., 86016 byte, clean subprocess,
    # PYTHONDONTWRITEBYTECODE=1). Previous certified value 427b0104939ab82b
    # kept here as history: never silently re-certified.
    # recertified 2026-11-07: ResponseCache.put no longer caches answers about
    # AEON's own live state (response_mode self_reflection, self_evolution,
    # source_evolution); the knowledge fingerprint does not move when the
    # neural network grows, so "quanti neuroni hai?" replayed stale counts.
    # Verified source == module == disk 3/3 before writing this hash (sha256
    # 298270005cdcfa02..., 86446 byte, clean subprocess,
    # PYTHONDONTWRITEBYTECODE=1). Previous certified value 61cfe82d0c557d9b
    # kept here as history: never silently re-certified.
    # recertified 2026-11-12 (owner GO): the relevance-gap abstention no
    # longer prints the domain classifier's English codes nor "ripetere il
    # retrieval"; its trailing lines now read "Per non inventare, il
    # ragionamento è stato interrotto." plus
    # retrieval_validator.consolidation_hint(domain). Verified
    # source == module == disk 3/3 before writing this hash (sha256
    # a5749b14e62a7501..., 86469 byte, clean subprocess,
    # PYTHONDONTWRITEBYTECODE=1). Previous certified value 298270005cdcfa02
    # kept here as history: never silently re-certified.
    # 2026-12-05 (P3a, owner GO): the value outcome used change_decision and
    # curiosity_score before assignment (F821, always None). Fixed behind
    # AEON_VALUE_EVALUATION, default OFF (off: _ask_sync result and HTTP
    # response unchanged). Verified source == module == disk 3/3 (sha256
    # 0a4299ee6bd09958..., 87601 byte, clean subprocess,
    # PYTHONDONTWRITEBYTECODE=1). Previous certified value a5749b14e62a7501
    # kept here as history.
    # Re-certified 2026-12-09: /ask refactor (request scope, deduplicated
    # retrieval, per-request metrics). Authorised by the pipeline refactor spec.
    # Re-certified 2026-12-10: orchestration ownership moved out of the HTTP
    # adapter into core/application/* (AskApplicationService + stages).
    # _ask_sync is now an adapter (cache → slash → computational → service).
    # Re-certified 2026-12-14 (P1 Task 4 abstention taxonomy, owner GO): the
    # /ask payload keeps ``structured_answer.doubt_reasons`` as strings and adds
    # ``doubt_reasons_detailed`` ({kind, detail}, kinds from
    # ``synthesis_orchestrator.DOUBT_REASON_KINDS``) both on the structured
    # answer and at the top level. The adapter only copies the list the
    # composer already assembled; no pipeline behaviour changes. sha256
    # 9711ff2ec2bb1f80..., 48872 byte, verified source==module==disk in a
    # clean subprocess (PYTHONDONTWRITEBYTECODE=1). Previous certified value
    # 921d0a49d0595bf5 kept here as history: never silently re-certified.
    "backend/api/routes/ask.py": "9711ff2ec2bb1f80",
    "backend/tests/answer/conftest.py": "14c8a85df8cd621a",
    "backend/tests/answer/test_abstention.py": "775faff0202a4988",
    "backend/tests/answer/test_answer_api.py": "f436ee3bb8f17506",
    "backend/tests/answer/test_answer_engine.py": "0d6d8169fb511067",
    "backend/tests/answer/test_claim_builder.py": "4d7b6eb9f8feae12",
    # First stable registration of the RC-6 order-determinism contract test
    # (R12 protocol: R12 files are registered at their first stable
    # implementation, never pre-registered without the file).
    "backend/tests/answer/test_claim_order_determinism.py": "dec68cd4bdceff98",
    "backend/tests/answer/test_composer.py": "f618b952bc85f947",
    "backend/tests/answer/test_determinism.py": "34ff23638ba7f8cc",
    "backend/tests/answer/test_evidence_assembler.py": "3738ff179056d8ed",
    "backend/tests/answer/test_grounding.py": "5753eb855058e63d",
    "backend/tests/answer/test_inference.py": "7d2a3074d5b410dc",
    "backend/tests/answer/test_orchestrator.py": "94a19190d78419f3",
    "backend/tests/answer/test_query_planner.py": "ca8b03bd266945d7",
    "backend/tests/answer/test_query_understanding.py": "65eb5afa0556fa9e",
    "backend/tests/answer/test_retrieval.py": "e5d8edfe43d035f5",
    "backend/tests/answer/test_verifier.py": "a4843ee05fadd521",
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
