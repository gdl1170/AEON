"""PHASE 2 — Persistence safety, fail-closed recovery and write-path protection.

Encapsulates the recovery/validation/atomic-write/rotation logic that replaces
the destructive behaviour observed in PHASE 1 (recover_state() silently
restored an empty backup, json.loads on the whole file discarded a recoverable
prefix, a shared state.json.tmp allowed concurrent-write corruption).

Design rules implemented here (AEON PHASE 2 spec):
  * RECOVERY FAILURE != VALID EMPTY STATE  (fail-closed, no `{}` fallback)
  * latest valid backup, not latest backup
  * unique temporary files (no shared .tmp path)
  * serialize -> write temp -> flush -> fsync -> reopen -> parse -> validate
    -> atomic replace ; on any failure KEEP PREVIOUS VALID STATE
  * corrupted backups are preserved, never deleted/normalized in-place
  * rotation never removes recovery artifacts or the only valid backup
"""
from __future__ import annotations

import fcntl
import glob
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

log = logging.getLogger("aeon")

# ---------------------------------------------------------------------------
# Failure semantics (PHASE 2 §32)
# ---------------------------------------------------------------------------


class StateError(Exception):
    """Base class for explicit persistence failure semantics."""


class StateCorrupted(StateError):  # noqa: N818
    """A state file exists but cannot be parsed (or only a prefix parses)."""


class StateMissing(StateError):  # noqa: N818
    """No state file exists (distinct from a corrupted one)."""


class StateSchemaInvalid(StateError):  # noqa: N818
    """State parses but does not satisfy the required schema."""


class StateValidationFailed(StateError):  # noqa: N818
    """A candidate/serialized state fails pre/post-save validation."""


class RecoveryRequired(StateError):  # noqa: N818
    """Recovery could not complete; the system MUST halt, not boot empty."""


class NoValidBackup(RecoveryRequired):  # noqa: N818
    """State is unusable and no valid backup candidate exists."""


class AtomicWriteFailed(StateError):  # noqa: N818
    """The atomic write sequence failed (write/flush/fsync/replace)."""


class ConcurrentWriteConflict(StateError):  # noqa: N818
    """A concurrent writer is active on the same state artifact."""


class BackupValidationFailed(StateError):  # noqa: N818
    """A backup failed validation during rotation or recovery."""


# ---------------------------------------------------------------------------
# State outcomes (PHASE 2 §4, §5)
# ---------------------------------------------------------------------------


class StateOutcome(str, Enum):
    VALID = "VALID"                      # parses, schema+semantics OK
    VALID_EMPTY = "VALID_EMPTY"          # explicit empty state, schema OK
    MISSING = "MISSING"                  # no file at all -> legitimate fresh
    CORRUPTED = "CORRUPTED"              # unparseable / only prefix parses
    INVALID_SCHEMA = "INVALID_SCHEMA"    # parses but missing required keys
    INVALID_SEMANTICS = "INVALID_SEMANTICS"  # parses but refs/ids inconsistent
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"  # HALT condition
    RECOVERED = "RECOVERED"              # recovery activated a backup/prefix


# ---------------------------------------------------------------------------
# Data carriers
# ---------------------------------------------------------------------------


@dataclass
class ParseResult:
    data: Any
    end_offset: int          # byte offset where the valid document ends
    full: bool               # True when the whole file parsed cleanly


@dataclass
class Inspection:
    outcome: StateOutcome
    reason: str
    path: str
    parse: Optional[ParseResult] = None
    raw_hash: Optional[str] = None
    schema_ok: bool = False
    semantic_ok: bool = False
    stats: Dict[str, int] = field(default_factory=dict)
    issues: List[str] = field(default_factory=list)


@dataclass
class BackupAssessment:
    path: str
    mtime: float
    size: int
    raw_hash: str
    parse: Optional[ParseResult]
    schema_ok: bool
    semantic_ok: bool
    stats: Dict[str, int]
    score: float
    missing: List[str] = field(default_factory=list)
    complete: bool = False


@dataclass
class RecoveryResult:
    outcome: StateOutcome
    path: str
    reason: str
    preserved_path: Optional[str] = None
    selected_backup: Optional[str] = None
    activated: bool = False
    content_hash: Optional[str] = None
    from_prefix: bool = False


# ---------------------------------------------------------------------------
# Schema / semantics validation (PHASE 2 §13, §14)
# ---------------------------------------------------------------------------

# The intersection invariant across all real AEON eras (07-10: 37 keys,
# 12-08: 60 keys, current: 61 keys). `cognitive_engine` is intentionally NOT
# required: the knowledge-bearing 12-08 backup predates that key and must
# remain recoverable (PHASE 1 incident regression).
_SCHEMA_REQUIRED_KEYS = ("evolutionary_memory", "system_state")

# Snapshot-coverage invariant (audit F5-01): a state that lacks a critical
# knowledge/adaptation section must never *silently* win recovery over a
# complete one. This is a TIERED constraint: complete candidates always outrank
# incomplete ones, but an incomplete candidate remains eligible as the ONLY
# option (lose-lose case -> explicit PARTIAL_RESTORE log), preserving the
# PHASE 2 fail-closed guarantee that a recoverable prefix beats nothing.
CRITICAL_SECTIONS = frozenset({
    "_meta",
    "knowledge_graph",
    "ontology_engine",
    "evolutionary_memory",
    "candidate_knowledge",
    "reasoning_engine",
    "reasoning_policy",
    "behavioral_adaptation",
    "cognitive_adaptation",
    "evolutionary_continuity",
    "knowledge_reuse",
    "strategy_exploration_policy",
    "strategy_comparison_store",
})

# Dominates any plausible richness score (nodes*10 + edges*6 + candidates*4
# + consolidated*2 + ephemeral*1); worst observed real value is < 3e4.
_COMPLETE_COVERAGE_BONUS = 10_000_000.0


def missing_critical_sections(data: Any) -> List[str]:
    """Sections in CRITICAL_SECTIONS absent from a state dict (audit F5-01)."""
    if not isinstance(data, dict):
        return sorted(CRITICAL_SECTIONS)
    return sorted(k for k in CRITICAL_SECTIONS if k not in data)


def journal_consistency(
    state_path: str, journal_path: Optional[str] = None
) -> Dict[str, Any]:
    """Compare the current state file against the last write-journal entry.

    The journal (`state_path + ".manifest.json"`) is written after each
    accepted atomic replace; a cold boot whose state hash differs from the
    last journaled hash is evidence of a crash between replace and journal,
    or of an out-of-band state swap (audit F5-02). Returns:
    {"known", "ok", "last_hash", "last_version", "current_hash", "reason"}.
    """
    if journal_path is None:
        journal_path = state_path + ".manifest.json"
    result: Dict[str, Any] = {
        "known": False, "ok": None, "reason": "",
        "current_hash": None, "last_hash": None, "last_version": None,
    }
    try:
        if not os.path.exists(journal_path):
            result["reason"] = "journal absent"
            return result
        with open(journal_path) as f:
            data = json.load(f)
        writes = (data or {}).get("writes") or []
        if not writes:
            result["reason"] = "no writes recorded"
            return result
        last = writes[-1]
        result["last_hash"] = last.get("content_hash")
        result["last_version"] = last.get("state_version")
        if not os.path.exists(state_path):
            result["reason"] = "state absent"
            return result
        with open(state_path, "rb") as f:
            raw = f.read()
        result["current_hash"] = content_hash(raw)
        result["known"] = True
        result["ok"] = result["last_hash"] == result["current_hash"]
        if not result["ok"]:
            result["reason"] = "content_hash mismatch vs last journal entry"
    except (OSError, ValueError) as e:
        result["reason"] = f"journal unreadable: {e}"
    return result


# S2 — boot-time journal crosscheck surfaced as an explicit, observable flag.
# The journal already existed (F5-02); the gap was that a mismatch only logged a
# warning and boot proceeded silently. `_LAST_BOOT_VERIFICATION` makes the last
# crosscheck queryable (surfaced in state._meta on load) and
# AEON_ENFORCE_JOURNAL=1 turns a mismatch into a fail-closed boot refusal.
class JournalMismatchError(RuntimeError):
    """Raised on boot when AEON_ENFORCE_JOURNAL=1 and the canonical state hash
    diverges from the last journaled write (S2 hard gate)."""


_LAST_BOOT_VERIFICATION: Dict[str, Any] = {"checked": False}


def _record_boot_verification(jc: Dict[str, Any]) -> None:
    _LAST_BOOT_VERIFICATION.clear()
    _LAST_BOOT_VERIFICATION.update({
        "checked": True,
        "ts": time.time(),
        "journal_known": bool(jc.get("known")),
        "ok": bool(jc.get("known")) and bool(jc.get("ok")),
        "reason": jc.get("reason") or "",
        "current_hash": jc.get("current_hash"),
        "journal_last_hash": jc.get("last_hash"),
        "last_version": jc.get("last_version"),
    })


def boot_verification_report() -> Dict[str, Any]:
    """Read-only snapshot of the last boot-time journal crosscheck."""
    return dict(_LAST_BOOT_VERIFICATION)


def enforce_journal_gate() -> bool:
    """True when AEON_ENFORCE_JOURNAL=1 — mismatch at boot refuses startup."""
    return os.environ.get("AEON_ENFORCE_JOURNAL", "") == "1"


def note_boot_verification_in_meta(data: Dict[str, Any]) -> None:
    """Surface the boot crosscheck into state._meta (S2).

    Called by load_state after seeding; only injects on a detected mismatch so
    healthy boots keep the persisted blob byte-stable. Mutates `data` in place.
    """
    report = _LAST_BOOT_VERIFICATION
    if not report.get("checked") or report.get("ok"):
        return
    data.setdefault("_meta", {})["boot_verification"] = (
        report.get("reason") or "journal_mismatch"
    )


def content_hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def validate_schema(data: Any) -> Tuple[bool, List[str]]:
    issues: List[str] = []
    if not isinstance(data, dict):
        return False, ["top-level value is not an object"]
    for key in _SCHEMA_REQUIRED_KEYS:
        if key not in data or not isinstance(data[key], dict):
            issues.append(f"missing required key: {key}")
    if issues:
        return False, issues
    return True, []


def validate_semantics(data: Any) -> Tuple[bool, List[str]]:
    """Structural integrity: unique ids, dangling references, counts."""
    issues: List[str] = []
    if not isinstance(data, dict):
        return False, ["top-level value is not an object"]

    kg = data.get("knowledge_graph")
    if kg is not None:
        if not isinstance(kg, dict):
            issues.append("knowledge_graph is not an object")
        else:
            nodes, edges = kg.get("nodes", []), kg.get("edges", [])
            if not isinstance(nodes, list) or not isinstance(edges, list):
                issues.append("knowledge_graph.nodes/edges are not lists")
            else:
                node_ids: Set[str] = set()
                for n in nodes:
                    if not isinstance(n, dict) or "id" not in n:
                        issues.append("knowledge_graph node missing id")
                        continue
                    nid = n["id"]
                    if nid in node_ids:
                        issues.append(f"duplicate node id: {nid}")
                    node_ids.add(nid)
                seen_edges: Set[str] = set()
                for e in edges:
                    if not isinstance(e, dict) or "id" not in e:
                        issues.append("knowledge_graph edge missing id")
                        continue
                    eid = e["id"]
                    if eid in seen_edges:
                        issues.append(f"duplicate edge id: {eid}")
                    seen_edges.add(eid)
                    src, tgt = e.get("source_id"), e.get("target_id")
                    if src not in node_ids or tgt not in node_ids:
                        issues.append(
                            f"dangling edge {eid}: source={src} target={tgt}"
                        )

    cand = data.get("candidate_knowledge")
    if cand is not None and isinstance(cand, dict):
        cands = cand.get("candidates", [])
        if not isinstance(cands, list):
            issues.append("candidate_knowledge.candidates is not a list")
        else:
            seen_c: Set[str] = set()
            for c in cands:
                if not isinstance(c, dict) or "id" not in c:
                    issues.append("candidate missing id")
                    continue
                cid = c["id"]
                if cid in seen_c:
                    issues.append(f"duplicate candidate id: {cid}")
                seen_c.add(cid)
                if "fingerprint" not in c:
                    issues.append(f"candidate missing fingerprint: {cid}")

    mem = data.get("evolutionary_memory")
    if mem is not None and isinstance(mem, dict):
        seen_eph: Set[str] = set()
        for it in mem.get("ephemeral", []):
            if not isinstance(it, dict) or "id" not in it:
                issues.append("ephemeral item missing id")
                continue
            eid = it["id"]
            # A double-append is a real bug: the same episode must not be
            # persisted twice, or replay/consolidation sees it as two events.
            if eid in seen_eph:
                issues.append(f"duplicate ephemeral id: {eid}")
            seen_eph.add(eid)
        seen_m: Set[str] = set()
        for cid, it in (mem.get("consolidated") or {}).items():
            if cid in seen_m:
                issues.append(f"duplicate consolidated id: {cid}")
            seen_m.add(cid)
            if not isinstance(it, dict):
                issues.append(f"consolidated item {cid} is not an object")
                continue
            # The canonical map is keyed by the item's own id; a mismatch means
            # a lookup by id can miss the item that id names.
            item_id = it.get("id")
            if item_id is not None and item_id != cid:
                issues.append(
                    f"consolidated key/id mismatch: key={cid} id={item_id}"
                )

    return (not issues, issues)


def validate_state_dict(data: Any) -> Tuple[bool, List[str]]:
    ok_s, iss_s = validate_schema(data)
    if not ok_s:
        return False, iss_s
    ok_e, iss_e = validate_semantics(data)
    return (ok_s and ok_e, iss_s + iss_e)


def integrity_warnings(data: Any) -> List[str]:
    """Degradation signals that must never block a write or a recovery.

    Distinct from ``validate_semantics`` on purpose. The measured history
    forces the split: the aug-12 production state (the one ``PHASE 2`` recovers
    from) holds 2000 candidates with only 976 distinct fingerprints, i.e. 1024
    duplicates. Rejecting that would have classified a recoverable, knowledge-
    bearing state as corrupt and let an emptier backup win — the exact defect
    the recovery ranking was built to prevent.

    So duplicates are surfaced (log/metric) instead of refused: a dedup miss
    is a degradation of the candidate store, not a reason to stop persisting.
    """
    warnings: List[str] = []
    if not isinstance(data, dict):
        return warnings
    cand = data.get("candidate_knowledge")
    if isinstance(cand, dict):
        cands = cand.get("candidates")
        if isinstance(cands, list):
            seen: Set[str] = set()
            duplicates = 0
            for c in cands:
                if not isinstance(c, dict):
                    continue
                fp = c.get("fingerprint")
                if not fp:
                    continue
                if fp in seen:
                    duplicates += 1
                else:
                    seen.add(fp)
            if duplicates:
                warnings.append(
                    f"duplicate candidate fingerprints: {duplicates} of {len(cands)}"
                )
    return warnings


def state_stats(data: Any) -> Dict[str, int]:
    stats: Dict[str, int] = {"nodes": 0, "edges": 0, "candidates": 0,
                             "consolidated": 0, "ephemeral": 0}
    if not isinstance(data, dict):
        return stats
    kg = data.get("knowledge_graph") or {}
    if isinstance(kg, dict):
        stats["nodes"] = len(kg.get("nodes") or [])
        stats["edges"] = len(kg.get("edges") or [])
    cand = data.get("candidate_knowledge") or {}
    if isinstance(cand, dict):
        stats["candidates"] = len(cand.get("candidates") or [])
    mem = data.get("evolutionary_memory") or {}
    if isinstance(mem, dict):
        stats["consolidated"] = len(mem.get("consolidated") or {})
        stats["ephemeral"] = len(mem.get("ephemeral") or [])
    return stats


def _is_empty(data: Any) -> bool:
    s = state_stats(data)
    return sum(s.values()) == 0


# ---------------------------------------------------------------------------
# Parsing: strict JSON first, then recoverable JSON prefix (PHASE 2 §6, §8)
# ---------------------------------------------------------------------------


def parse_state_bytes(raw: bytes) -> Optional[ParseResult]:
    """Parse the raw bytes.

    Returns a ParseResult for the *longest* valid JSON document, or None if
    nothing parses. Uses json.JSONDecoder.raw_decode so trailing garbage is
    tolerated only when a full document precedes it (the PHASE 1 incident:
    valid state + 434KB of interleaved garbage + truncated second document).
    """
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    try:
        obj, end = json.JSONDecoder().raw_decode(text)
    except (json.JSONDecodeError, ValueError):
        return None
    return ParseResult(data=obj, end_offset=end, full=end >= len(text))


def inspect_state(path: str) -> Inspection:
    """Classify the state file at `path` into a StateOutcome (PHASE 2 §4)."""
    if not os.path.exists(path):
        return Inspection(outcome=StateOutcome.MISSING, reason="file does not exist",
                          path=path)
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        return Inspection(outcome=StateOutcome.CORRUPTED, reason=f"unreadable: {e}",
                          path=path)
    h = content_hash(raw)
    parsed = parse_state_bytes(raw)
    if parsed is None:
        return Inspection(outcome=StateOutcome.CORRUPTED,
                          reason="no valid JSON document found",
                          path=path, raw_hash=h)
    ok_s, iss_s = validate_schema(parsed.data)
    if not ok_s:
        return Inspection(outcome=StateOutcome.INVALID_SCHEMA,
                          reason="; ".join(iss_s), path=path, parse=parsed,
                          raw_hash=h)
    ok_e, iss_e = validate_semantics(parsed.data)
    stats = state_stats(parsed.data)
    if not ok_e:
        return Inspection(outcome=StateOutcome.INVALID_SEMANTICS,
                          reason="; ".join(iss_e), path=path, parse=parsed,
                          raw_hash=h, schema_ok=True, stats=stats,
                          issues=iss_e)
    if _is_empty(parsed.data):
        return Inspection(outcome=StateOutcome.VALID_EMPTY,
                          reason="explicit empty state, schema OK",
                          path=path, parse=parsed, raw_hash=h,
                          schema_ok=True, semantic_ok=True, stats=stats)
    return Inspection(outcome=StateOutcome.VALID, reason="valid state",
                      path=path, parse=parsed, raw_hash=h,
                      schema_ok=True, semantic_ok=True, stats=stats)


# ---------------------------------------------------------------------------
# Backup assessment and ranking (PHASE 2 §6, §7, §8)
# ---------------------------------------------------------------------------


def _backup_score(stats: Dict[str, int], schema_ok: bool, semantic_ok: bool,
                  missing: List[str], mtime: float, full: bool) -> float:
    """Deterministic ranking of a backup candidate.

    Weighted by data quantity (nodes/edges/candidates/memory), not by mtime
    alone. A recoverable prefix (full=False) is still eligible and outranks a
    valid-but-empty backup, fixing the PHASE 1 incident where an empty 07-10
    backup beat the knowledge-bearing 12-08 file only because it parsed.

    Audit F5-01: candidates that cover all CRITICAL_SECTIONS receive a
    completeness bonus that dominates any richness figure, so a *complete*
    backup always beats a *mutilariched* one; incomplete candidates remain
    eligible (unchanged) but are ranked below every complete candidate.
    """
    richness = (
        10.0 * stats["nodes"] + 6.0 * stats["edges"]
        + 4.0 * stats["candidates"] + 2.0 * stats["consolidated"]
        + 1.0 * stats["ephemeral"]
    )
    if not schema_ok:
        return -1.0
    score = richness + (0.5 if semantic_ok else 0.0) + (1.0 if full else 0.0)
    if not missing:
        score += _COMPLETE_COVERAGE_BONUS
    return score


def assess_backup(path: str) -> BackupAssessment:
    mtime = os.path.getmtime(path)
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read()
    h = content_hash(raw)
    parsed = parse_state_bytes(raw)
    if parsed is None:
        return BackupAssessment(path=path, mtime=mtime, size=size, raw_hash=h,
                                parse=None, schema_ok=False, semantic_ok=False,
                                stats={}, score=-1.0, missing=[],
                                complete=False)
    ok_s, _ = validate_schema(parsed.data)
    ok_e, _ = validate_semantics(parsed.data) if ok_s else (False, [])
    missing = missing_critical_sections(parsed.data) if ok_s else []
    stats = state_stats(parsed.data)
    score = _backup_score(stats, ok_s, ok_e, missing, mtime, parsed.full)
    return BackupAssessment(path=path, mtime=mtime, size=size, raw_hash=h,
                            parse=parsed, schema_ok=ok_s, semantic_ok=ok_e,
                            stats=stats, score=score, missing=missing,
                            complete=ok_s and not missing)


def select_recovery_candidate(backup_paths: List[str]) -> Optional[BackupAssessment]:
    """Pick the best *valid* recovery candidate (PHASE 2 §6, §7).

    Never picks a merely newer-but-empty backup over a recoverable richer one.
    """
    best: Optional[BackupAssessment] = None
    for p in backup_paths:
        try:
            a = assess_backup(p)
        except OSError:
            continue
        if a.score < 0:
            continue
        if best is None or a.score > best.score or (
            a.score == best.score and a.mtime > best.mtime
        ):
            best = a
    return best


# ---------------------------------------------------------------------------
# Atomic write with unique temporary file (PHASE 2 §10, §12, §13, §14, §15)
# ---------------------------------------------------------------------------


@contextmanager
def state_lock(path: str):
    """Cross-process advisory lock on <path>.lock (PHASE 2 §11).

    Guards the whole write/recovery/rotation critical section. Not a
    threading.Lock replacement: thread-local _save_lock is handled by the
    state manager; this protects multiple processes/containers/workers.
    """
    lock_path = path + ".lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def atomic_write(path: str, payload: str,
                 validator: Optional[Callable[[Any], Tuple[bool, List[str]]]] = None,
                 validate_raw: bool = True, lock: bool = True,
                 backup_before_replace: bool = False) -> str:
    """serialize -> unique temp -> flush -> fsync -> reopen -> parse -> validate
    -> atomic replace. On any failure the previous valid state is untouched
    and the temp file is removed. Returns the sha256 of the written payload.
    When `lock` is True the cross-process state lock is acquired around the
    write+replace critical section.

    ``backup_before_replace`` keeps the outgoing file as
    ``<path>.bak.<ns>`` (hardlink, copy as fallback) inside the same critical
    section, so every committed state has a previous-good artifact next to it.
    Rotation is the caller's job (``safe_cleanup_backups``).
    """
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".state.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        _safe_unlink(tmp)
        raise AtomicWriteFailed(f"temp write/fsync failed: {e}") from e

    try:
        with open(tmp, "rb") as f:
            raw = f.read()
    except OSError as e:
        _safe_unlink(tmp)
        raise AtomicWriteFailed(f"reopen for validation failed: {e}") from e

    parsed = parse_state_bytes(raw)
    if parsed is None or not parsed.full:
        _safe_unlink(tmp)
        raise StateValidationFailed(
            "written artifact does not contain a complete valid JSON document"
        )
    if validator is not None:
        ok, issues = validator(parsed.data)
        if not ok:
            _safe_unlink(tmp)
            raise StateValidationFailed("; ".join(issues))
    if validate_raw:
        ok, issues = validate_schema(parsed.data)
        if not ok:
            _safe_unlink(tmp)
            raise StateValidationFailed("; ".join(issues))

    def _replace() -> str:
        if backup_before_replace:
            _backup_existing(path)
        try:
            os.replace(tmp, path)
        except OSError as e:
            _safe_unlink(tmp)
            raise AtomicWriteFailed(f"atomic replace failed: {e}") from e
        # A rename is only durable once the parent directory entry is flushed;
        # fsyncing the payload alone leaves a power-loss window where the new
        # inode is written but the directory still points at the old one.
        fsync_directory(directory)
        return content_hash(raw)

    if lock:
        with state_lock(path):
            return _replace()
    return _replace()


def _safe_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _backup_existing(path: str) -> Optional[str]:
    """Keep the outgoing state as ``<path>.bak.<ns>`` before it is replaced.

    A hardlink is O(1) and preserves the previous inode even though the
    directory entry is swapped; a copy is the fallback for filesystems or
    mounts where links are unavailable. Failure to back up never aborts a
    validated write — losing the write because the backup could not be made
    would be worse than the reduced history — but it is never silent.
    """
    if not os.path.exists(path):
        return None
    backup = f"{path}.bak.{time.time_ns()}"
    try:
        os.link(path, backup)
        return backup
    except OSError as link_error:
        try:
            shutil.copy2(path, backup)
            return backup
        except OSError as copy_error:
            log.warning(
                "pre-write backup failed for %s: link=%s copy=%s",
                path, link_error, copy_error,
            )
            return None


def fsync_directory(directory: str) -> None:
    """Flush the directory entry after an atomic replace.

    Best-effort by contract: a filesystem that refuses to fsync a directory
    must not turn a successful data write into a failed save. The payload has
    already been fsynced and validated at this point; only the rename's
    durability is at stake.
    """
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError as e:
        log.warning("directory fsync open failed: %s (%s)", directory, e)
        return
    try:
        os.fsync(fd)
    except OSError as e:
        log.warning("directory fsync failed: %s (%s)", directory, e)
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------
# Recovery transaction (PHASE 2 §9, §8)
# ---------------------------------------------------------------------------


def _list_backups(state_path: str) -> List[str]:
    return sorted(
        (p for p in glob.glob(state_path + ".bak*") if not p.endswith(".lock")),
        key=os.path.getmtime,
    )


def recovery_transaction(
    state_path: str,
    manifest_path: Optional[str] = None,
    skip_preserve: bool = False,
) -> RecoveryResult:
    """Fail-closed recovery transaction (PHASE 2 §9).

      detect -> validate -> if invalid: preserve original -> identify candidate
      -> validate candidate -> stage -> verify -> atomically activate; else
      HALT (raises RecoveryRequired/NoValidBackup) — never returns an empty
      state from a failed recovery.
    """
    if manifest_path is None:
        manifest_path = _artifact_manifest_path(state_path)
    insp = inspect_state(state_path)
    if insp.outcome in (StateOutcome.VALID, StateOutcome.VALID_EMPTY):
        if insp.parse is not None:
            miss = missing_critical_sections(insp.parse.data)
            if miss:
                log.warning(
                    "STATE_INCOMPLETE: state %s lacks critical sections %s — "
                    "boot would proceed with section defaults (audit F5-01)",
                    state_path, miss,
                )
        jc = journal_consistency(state_path)
        _record_boot_verification(jc)
        if jc.get("known") and not jc.get("ok"):
            log.error(
                "JOURNAL_MISMATCH: state %s hash %s differs from last manifest "
                "entry (state_version=%s) — crash between atomic replace and "
                "journal, or out-of-band swap (audit F5-02); reason=%s",
                state_path, jc.get("current_hash"), jc.get("last_version"),
                jc.get("reason", ""),
            )
            if enforce_journal_gate():
                raise JournalMismatchError(
                    f"boot refused (AEON_ENFORCE_JOURNAL): {jc.get('reason')}"
                )
        return RecoveryResult(outcome=insp.outcome, path=state_path,
                              reason=insp.reason)
    if insp.outcome == StateOutcome.MISSING:
        return RecoveryResult(outcome=StateOutcome.MISSING, path=state_path,
                              reason="no state file present (legitimate fresh)")
    if insp.outcome == StateOutcome.INVALID_SCHEMA:
        log.error("RECOVERY_REQUIRED: state %s invalid schema: %s",
                  state_path, insp.reason)
        raise StateSchemaInvalid(f"{state_path}: {insp.reason}")
    if insp.outcome == StateOutcome.INVALID_SEMANTICS:
        log.error("RECOVERY_REQUIRED: state %s invalid semantics: %s",
                  state_path, insp.reason)
        raise StateValidationFailed(f"{state_path}: {insp.reason}")

    # CORRUPTED (or unreadable): preserve the original byte-for-byte.
    preserved: Optional[str] = None
    if not skip_preserve:
        ts = str(int(time.time() * 1000))
        preserved = f"{state_path}.bak.{ts}"
        try:
            os.replace(state_path, preserved)
            log.info("CORRUPTED state %s preserved -> %s", state_path, preserved)
        except OSError as e:
            log.error("RECOVERY_REQUIRED: cannot preserve %s: %s", state_path, e)
            raise RecoveryRequired(
                f"cannot preserve corrupted state {state_path}: {e}"
            ) from e
        if manifest_path:
            _register_artifact(manifest_path, preserved, kind="CORRUPTED_ORIGINAL",
                               source=state_path)
    else:
        log.warning("recovery: skipping preserve of %s (test mode)", state_path)

    backups = _list_backups(state_path)
    best = select_recovery_candidate(backups)
    if best is None or best.parse is None:
        log.error(
            "RECOVERY_REQUIRED: state=%s corrupted and no valid backup "
            "candidate among %d backup(s)", state_path, len(backups)
        )
        raise NoValidBackup(
            f"{state_path}: corrupted and no valid backup candidate "
            f"(checked {len(backups)} backup(s))"
        )

    # Stage the candidate (full bytes if clean, valid prefix if recoverable).
    with open(best.path, "rb") as f:
        raw = f.read()
    payload = raw[: best.parse.end_offset].decode("utf-8", errors="strict")

    with state_lock(state_path):
        staged_hash = atomic_write(state_path, payload, lock=False)
    if best.missing:
        log.error(
            "PARTIAL_RESTORE: recovering candidate %s which lacks critical "
            "sections %s — restored knowledge is INCOMPLETE, manual recovery "
            "required (audit F5-01)",
            best.path, best.missing,
        )
    else:
        log.info(
            "RECOVERY_CANDIDATE_COMPLETE: candidate %s covers all critical "
            "sections", best.path,
        )
    log.info(
        "RECOVERED state from %s (%s, %d nodes/%d edges/%d candidates/"
        "%d consolidated/%d ephemeral, hash=%s)",
        best.path, "full" if best.parse.full else "recoverable-prefix",
        best.stats.get("nodes", 0), best.stats.get("edges", 0),
        best.stats.get("candidates", 0), best.stats.get("consolidated", 0),
        best.stats.get("ephemeral", 0), staged_hash,
    )
    if manifest_path:
        _register_artifact(manifest_path, best.path, kind="RECOVERY_SOURCE",
                           source=state_path)
    return RecoveryResult(
        outcome=StateOutcome.RECOVERED, path=state_path,
        reason=f"recovered from {best.path}", preserved_path=preserved,
        selected_backup=best.path, activated=True, content_hash=staged_hash,
        from_prefix=not best.parse.full,
    )


# ---------------------------------------------------------------------------
# Recovery artifacts registry (PHASE 2 §3, §19)
# ---------------------------------------------------------------------------


def _artifact_manifest_path(state_path: str) -> str:
    return state_path + ".recovery_artifacts.json"


def read_recovery_artifacts(manifest_path: str) -> Set[str]:
    """Return the set of protected artifact hashes registered in the manifest."""
    if not os.path.exists(manifest_path):
        return set()
    try:
        with open(manifest_path) as f:
            data = json.load(f)
        return set(data.get("hashes", []))
    except (OSError, ValueError):
        return set()


def register_recovery_artifact(state_path: str, artifact_path: str,
                               kind: str = "RECOVERY_ARTIFACT") -> str:
    """Register a file as a protected recovery artifact (never rotated).

    Records its content hash so rotation can recognize it even if renamed.
    Returns the content hash.
    """
    manifest_path = _artifact_manifest_path(state_path)
    with open(artifact_path, "rb") as f:
        raw = f.read()
    h = content_hash(raw)
    manifest = _read_manifest_json(manifest_path)
    hashes = manifest.get("hashes", [])
    if h not in hashes:
        hashes.append(h)
    entries = manifest.get("artifacts", [])
    entries.append({
        "hash": h, "path": os.path.basename(artifact_path),
        "kind": kind, "registered_at": time.time(),
    })
    manifest["hashes"] = hashes
    manifest["artifacts"] = entries
    manifest["updated_at"] = time.time()
    _write_manifest_json(manifest_path, manifest)
    return h


def _register_artifact(manifest_path: str, artifact_path: str,
                       kind: str, source: str) -> None:
    with open(artifact_path, "rb") as f:
        raw = f.read()
    h = content_hash(raw)
    manifest = _read_manifest_json(manifest_path)
    hashes = manifest.get("hashes", [])
    if h not in hashes:
        hashes.append(h)
    manifest["hashes"] = hashes
    manifest["artifacts"] = manifest.get("artifacts", []) + [{
        "hash": h, "path": os.path.basename(artifact_path),
        "kind": kind, "source": source, "registered_at": time.time(),
    }]
    manifest["updated_at"] = time.time()
    _write_manifest_json(manifest_path, manifest)


def _read_manifest_json(manifest_path: str) -> Dict[str, Any]:
    if not os.path.exists(manifest_path):
        return {"hashes": [], "artifacts": [], "updated_at": 0.0}
    try:
        with open(manifest_path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"hashes": [], "artifacts": [], "updated_at": 0.0}


def _write_manifest_json(manifest_path: str, manifest: Dict[str, Any]) -> None:
    directory = os.path.dirname(manifest_path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".manifest.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(manifest, f, indent=2, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, manifest_path)
    except OSError as e:
        log.error("failed to write recovery artifact manifest %s: %s",
                  manifest_path, e)
    finally:
        # Hygiene hardening: a write interrupted by ANY exception or by a
        # killed process between dump and replace must never leave debris.
        # os.replace() is atomic, so the target is never a partial manifest;
        # this only guarantees the temp file does not survive abandoned.
        _safe_unlink(tmp)


# ---------------------------------------------------------------------------
# Backup rotation safety (PHASE 2 §3, §19)
# ---------------------------------------------------------------------------


def safe_cleanup_backups(state_path: str, max_backups: int = 5,
                         manifest_path: Optional[str] = None) -> List[str]:
    """Rotation that never deletes:
      - registered recovery artifacts (content-hash protected)
      - the only valid backup
      - a backup needed for recovery (when current state is not valid)
    Runs inside the state lock so it never races a save transaction.
    """
    if manifest_path is None:
        manifest_path = _artifact_manifest_path(state_path)
    protected = read_recovery_artifacts(manifest_path)
    backups = _list_backups(state_path)
    removed: List[str] = []

    current_valid = inspect_state(state_path).outcome in (
        StateOutcome.VALID, StateOutcome.VALID_EMPTY
    )

    with state_lock(state_path):
        # Never prune while a save transaction is writing (lock already held).
        by_mtime = sorted(backups, key=os.path.getmtime)
        remaining = list(by_mtime)
        i = 0
        while len(remaining) > max_backups and i < len(remaining):
            candidate = remaining[i]
            try:
                h = content_hash(open(candidate, "rb").read())
            except OSError:
                i += 1
                continue
            if h in protected:
                i += 1
                continue  # recovery artifact: never rotated
            # Do not delete the last valid candidate.
            others = [b for b in remaining if b != candidate]
            if not _any_valid_backup(others) and not current_valid:
                i += 1
                continue
            try:
                os.remove(candidate)
                removed.append(candidate)
                remaining.remove(candidate)
            except OSError:
                i += 1
        return removed


def _any_valid_backup(paths: List[str]) -> bool:
    for p in paths:
        try:
            if assess_backup(p).score >= 0:
                return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------------------
# Write journal / manifest (PHASE 2 §18, §17)
# ---------------------------------------------------------------------------


def record_write(state_path: str, content_hash_val: str, schema_version: int,
                 writer: str, validated: bool = True, activated: bool = True,
                 state_version: Optional[int] = None) -> None:
    """Append a persistence journal entry (state.manifest.json sidecar)."""
    manifest_path = state_path + ".manifest.json"
    entries = []
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path) as f:
                data = json.load(f)
            entries = data.get("writes", [])
        except (OSError, ValueError):
            entries = []
    entries.append({
        "written_at": time.time(),
        "writer": writer,
        "schema_version": schema_version,
        "state_version": state_version,
        "content_hash": content_hash_val,
        "validated": validated,
        "activated": activated,
    })
    manifest = {"writes": entries[-200:]}
    _write_manifest_json(manifest_path, manifest)
