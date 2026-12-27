"""Unified write governance for every persistent sidecar artifact.

This module is the single source of truth for *who may write what* and is the
only sanctioned write path for registered artifacts. It generalises the g39
fix (``acos_state.json`` no longer uses a raw ``open()``) to every sidecar,
security store and cache the runtime persists.

Pipeline
--------
Every governed write follows exactly one path::

    SIDECAR WRITE -> CLASSIFY -> AUTHORIZE -> MAINTENANCE POLICY
                  -> ATOMIC WRITE -> TRACE

Classes
-------
``GOVERNED_SIDECAR``
    Real cognitive state. Byte-stability under maintenance mode matters, so
    these are frozen while maintenance is ON.
``SECURITY_STORE``
    Credential / audit / vault material. Governed with a stricter policy
    (file mode, advisory lock) than a cognitive sidecar, and explicitly NOT part
    of the canonical cognitive state.
``CACHE``
    Rebuildable cache. Not maintenance-gated, but still routed here so its write
    is visible instead of a silent raw ``write_text()``.
``EXPORT``
    Operator/admin-explicit export to a caller-supplied path. Not a sidecar: it
    has no canonical location, so it is authorised separately
    (:func:`write_exported_artifact`) and never inferred.
``HELPER``
    A write utility that is not itself an artifact (e.g.
    ``core.dcf.persistence._atomic_write``); its *targets* are what matter and
    they must be classified on their own.
``CANONICAL``
    ``backend/state.json`` and its recovery family. Refused here by name: the
    sidecar gate must never become a second write path to the canonical blob,
    which is governed by ``AEONState.persist``.

Authorisation
-------------
The writer is the *calling module*, read from the call stack: it is not a
parameter, so no caller can claim to be an authorised writer. Writers that own
more than one artifact pass ``artifact=<name>`` to disambiguate an
instance-isolated path (a store built with a custom ``file_name``); the gate is
always applied *after* path resolution and never assumes the production layout.
``force=True`` is the explicit administrative write and is restricted to the
writers declared as maintenance writers for that artifact.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import tempfile
import threading
import time
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Any, Deque, Dict, Optional, Tuple

from core.launch_policy import is_canonical_writer
from core.maintenance import maintenance_mode

log = logging.getLogger(__name__)

# The canonical blob is written exclusively by AEONState.persist.
CANONICAL_ARTIFACT = "state.json"
CANONICAL_RECOVERY_SUFFIXES = (".bak", ".manifest", ".journal")


class SidecarClass(str, Enum):
    GOVERNED_SIDECAR = "GOVERNED_SIDECAR"
    SECURITY_STORE = "SECURITY_STORE"
    CACHE = "CACHE"
    EXPORT = "EXPORT"
    HELPER = "HELPER"
    CANONICAL = "CANONICAL"
    UNKNOWN = "UNKNOWN"


class WriterCategory(str, Enum):
    """What a writer is allowed to do with a governed artifact."""

    AUTHORIZED_RUNTIME_WRITER = "AUTHORIZED_RUNTIME_WRITER"
    AUTHORIZED_MAINTENANCE_WRITER = "AUTHORIZED_MAINTENANCE_WRITER"
    BLOCKED_WRITER = "BLOCKED_WRITER"


@dataclass(frozen=True)
class SidecarSpec:
    """One row of the sidecar manifest."""

    sidecar_id: str
    name: str
    cls: SidecarClass
    writers: Tuple[str, ...]
    owner: str
    atomic: bool = True
    maintenance_required: bool = True
    write_allowed_in_normal_runtime: bool = True
    status: str = "GOVERNED"
    env_override: Optional[str] = None
    note: str = ""
    file_mode: Optional[int] = None
    """Explicit POSIX mode. ``None`` reproduces the umask default of a plain
    ``open(path, "w")``, which is what the migrated writers used."""
    content_type: str = "json"
    """``"json"`` serialises the payload; ``"text"`` writes a str verbatim (used
    by the JWT secret blob, which is not JSON)."""
    advisory_lock: bool = False
    """Hold ``flock(LOCK_EX)`` for the duration of the write (security stores)."""
    maintenance_writers: Tuple[str, ...] = ()
    """Writers allowed to force a write while maintenance mode is ON. Empty
    means: nobody, the artifact is strictly frozen."""

    def is_writer(self, module: str) -> bool:
        return module in self.writers

    def can_force(self, module: str) -> bool:
        return module in (self.maintenance_writers or ())


def _spec(sidecar_id: str, name: str, cls: SidecarClass, writers: Tuple[str, ...],
          owner: str, **kw: Any) -> SidecarSpec:
    return SidecarSpec(sidecar_id=sidecar_id, name=name, cls=cls, writers=writers,
                       owner=owner, **kw)


# ── the manifest: single source of truth for the audit ────────────────────
SIDECAR_REGISTRY: Dict[str, SidecarSpec] = {
    s.name: s
    for s in (
        # g39 — migrated before this epic.
        _spec("c7f421", "acos_state.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.acos.acos",), "core.acos.acos",
              maintenance_writers=("core.acos.acos",)),

        # Cognitive / evolutionary sidecar stores.
        _spec("p1a001", "reasoning_policy.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.behavioral_adaptation",), "core.behavioral_adaptation"),
        _spec("p1a002", "behavioral_adaptation.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.behavioral_adaptation",), "core.behavioral_adaptation"),
        _spec("p1a003", "cognitive_adaptation.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.cognitive_adaptation",), "core.cognitive_adaptation"),
        _spec("p1a004", "cognitive_continuity.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.cognitive_continuity",), "core.cognitive_continuity"),
        _spec("p1a005", "evolutionary_continuity.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.evolutionary_continuity",), "core.evolutionary_continuity"),
        _spec("p1a006", "knowledge_gaps.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.knowledge_gap_store",), "core.knowledge_gap_store"),
        _spec("p1a007", "knowledge_reuse.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.knowledge_reuse",), "core.knowledge_reuse"),
        _spec("p1a008", "self_correction.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.self_correction",), "core.self_correction"),
        _spec("p1a009", "strategy_comparisons.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.strategy_comparison",), "core.strategy_comparison",
              note="FASE 41 preference ledger; garbage entries were purged in 41."),
        _spec("p1a010", "ccsf_state.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.dcf.ccsf.engine",), "core.dcf.ccsf.engine"),
        _spec("p1a011", "dcf_state.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.dcf.distributed_cognition_engine",),
              "core.dcf.distributed_cognition_engine"),
        _spec("p1a012", "calibration_samples.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.confidence_calibration",), "core.confidence_calibration",
              note="S7 calibration sample store; already atomic before migration."),
        _spec("r3f001", "reflection_registry.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.reflection_registry_store",), "core.reflection_registry_store",
              note="F2 declared-only reflection registry; no remedy executes."),
        _spec("q1a001", "cognitive_quality.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.quality.ledger",), "core.quality.ledger",
              note="States, reviews, conflicts and trend of the knowledge quality checks."),
        _spec("l1a001", "linguistic_registry.json", SidecarClass.GOVERNED_SIDECAR,
              ("core.linguistic.registry",), "core.linguistic.registry",
              note="Words, synonyms and readings met in the texts; never documentary knowledge."),

        # Security stores: governed, stricter policy, NOT canonical state.
        # NOT maintenance-gated: the freeze exists to keep the canonical and the
        # evolutionary sidecars byte-stable during an audit, and auth bootstrap is
        # an availability path, not state evolution. Refusing it converts a soft
        # freeze into a startup outage — proven by the isolated restore probe
        # (lifespan -> ensure_admin_user -> RuntimeError: maintenance_freeze).
        _spec("d3a82e", "users.json", SidecarClass.SECURITY_STORE,
              ("core.auth",), "core.auth",
              file_mode=0o600, advisory_lock=True,
              env_override="USERS_FILE", maintenance_required=False,
              note="Credential/identity store: its own governance, never canonical, "
                   "never maintenance-gated (startup availability)."),
        _spec("d3a82f", ".jwt_secret", SidecarClass.SECURITY_STORE,
              ("core.auth",), "core.auth",
              file_mode=0o600, content_type="text",
              env_override="JWT_SECRET_FILE", maintenance_required=False,
              note="Raw signing-secret blob (not JSON); was 0644 via umask; "
                   "never maintenance-gated (startup availability)."),
        _spec("s3c001", "audit_log.json", SidecarClass.SECURITY_STORE,
              ("core.dcf.aeml.audit",), "core.dcf.aeml.audit",
              maintenance_required=False,
              note="Security audit trail: appending an event must not be "
                   "suppressed by an audit-time freeze."),
        _spec("s3c002", "vault_index.json", SidecarClass.SECURITY_STORE,
              ("core.dcf.aeml.vault_manager",), "core.dcf.aeml.vault_manager",
              maintenance_required=False,
              note="Key index: availability path, not canonical state."),

        # Cache: rebuildable, so NOT maintenance-gated, but still governed so
        # the write is visible instead of a silent raw write_text().
        _spec("a91c55", "telemetry_cache.json", SidecarClass.CACHE,
              ("core.error_handling",), "core.error_handling",
              maintenance_required=False, write_allowed_in_normal_runtime=True,
              note="Rebuildable metrics cache; excluded from the g39 guard by design."),
    )
}

_BY_ID: Dict[str, SidecarSpec] = {s.sidecar_id: s for s in SIDECAR_REGISTRY.values()}

#: Classes that are not registered sidecars, with their disposition. Kept in the
#: manifest so the audit can prove every writer was classified, not only the
#: ones that happen to live in ``backend/data``.
NON_SIDECAR_CLASSES: Dict[str, str] = {
    CANONICAL_ARTIFACT: (
        f"{SidecarClass.CANONICAL.value} — written only by AEONState.persist / "
        "core.persistence; refused by this gate, out of scope"
    ),
    "export:core.dcf.peer_discovery.export_peers_json": (
        f"{SidecarClass.EXPORT.value} — operator-supplied path, authorised by "
        "write_exported_artifact(), never inferred from the registry"
    ),
    "export:aeon_core.import_engine.aec_format": (
        f"{SidecarClass.EXPORT.value} — out-of-runtime writer of the binary "
        ".aec interchange format to an operator-supplied output_path; not AEON "
        "state and not a JSON sidecar, so the JSON gate does not apply"
    ),
    "tooling:backend.probe_edge_densification": (
        f"{SidecarClass.EXPORT.value} — standalone audit probe writing its own "
        "report file; never imported by the runtime, no AEON state involved"
    ),
    "tooling:backend.probe_density_audit": (
        f"{SidecarClass.EXPORT.value} — standalone audit probe writing its own "
        "report file; never imported by the runtime, no AEON state involved"
    ),
    "helper:core.dcf.persistence._atomic_write": (
        f"{SidecarClass.HELPER.value} — write utility, not an artifact; its "
        "targets are classified individually (all operator-supplied DCF "
        "exports) and every write now goes through write_exported_artifact()"
    ),
}

#: Writers that persist to disk but sit OUTSIDE the runtime gate's reach
#: (``backend/core``): the root ``aeon_core`` package, standalone probe scripts.
#: They are not sidecars and must never grow into one — the static inventory
#: test fails if a new undeclared writer appears there.
OUT_OF_RUNTIME_WRITERS: Dict[str, str] = {
    "aeon_core/import_engine/aec_format.py": NON_SIDECAR_CLASSES[
        "export:aeon_core.import_engine.aec_format"],
    "backend/probe_edge_densification.py": NON_SIDECAR_CLASSES[
        "tooling:backend.probe_edge_densification"],
    "backend/probe_density_audit.py": NON_SIDECAR_CLASSES[
        "tooling:backend.probe_density_audit"],
}

#: Backwards-compatible alias kept for callers/tests that used the g39 name.
GOVERNED_ARTIFACTS: frozenset = frozenset(
    s.name for s in SIDECAR_REGISTRY.values()
    if s.cls in (SidecarClass.GOVERNED_SIDECAR, SidecarClass.SECURITY_STORE)
)

#: The open debt. Emptied only when every classified writer is migrated and the
#: static gate is green — never before.
KNOWN_UNMIGRATED_SIDECARS: Tuple[str, ...] = ()


#: Programmatic, rebindable data-dir override. This is the single seam an
#: isolation harness needs: a test module that must own *every* artifact path
#: (not just ``persistence.SAVE_PATH``) rebinds it once and the whole governed
#: family follows. It is deliberately more specific than ``AEON_DATA_DIR``:
#: it is set deliberately, in-process, by the owner of the isolation scope,
#: whereas the env var is ambient. Production never sets it.
_DATA_DIR_OVERRIDE: Optional[str] = None


def set_data_dir_override(path: Optional[str]) -> str:
    """Bind (or, with ``None``, unbind) the data-dir override. Returns the
    resolved dir so callers can assert on it."""
    global _DATA_DIR_OVERRIDE
    _DATA_DIR_OVERRIDE = os.path.abspath(path) if path else None
    return default_data_dir()


def clear_data_dir_override() -> None:
    """Drop the override and fall back to ``AEON_DATA_DIR`` / production."""
    global _DATA_DIR_OVERRIDE
    _DATA_DIR_OVERRIDE = None


def current_data_dir_override() -> Optional[str]:
    """The active override, or ``None``. Read-only: callers must not assign."""
    return _DATA_DIR_OVERRIDE


def default_data_dir() -> str:
    """Backend data dir, honouring the ``AEON_DATA_DIR`` isolation knob.

    ``AEONState`` resolves its data dir from the same variable; the sidecar
    stores must agree, otherwise an isolated test run writes into the live
    ``backend/data/`` (the original g39 leak).

    Resolution order: ``AEON_DATA_DIR`` > programmatic override > production
    ``backend/data``. Resolved at *call* time on purpose: an import-time
    snapshot of the env var is frozen for the process lifetime, so a harness
    that rebinds the isolation scope after the first import silently keeps
    resolving the path that was live at import time.

    The env var outranks the programmatic override on purpose. Both express
    "resolve somewhere other than production", but the env var is the
    documented, per-context knob: a single test that redirects it for its own
    scope must not be overruled by a coarser binding made for the whole session.
    """
    env_dir = os.environ.get("AEON_DATA_DIR", "").strip()
    if env_dir:
        return os.path.abspath(env_dir)
    if _DATA_DIR_OVERRIDE:
        return _DATA_DIR_OVERRIDE
    backend_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(backend_root, "data")


def state_artifact_path(name: str) -> str:
    """Resolve a *registered* artifact path (production layout)."""
    spec = SIDECAR_REGISTRY.get(name) or _BY_ID.get(name)
    if spec is None:
        raise KeyError(f"not a registered sidecar: {name!r}")
    override_var = spec.env_override or f"{spec.name.rsplit('.', 1)[0].upper()}_PATH"
    override = os.environ.get(override_var, "").strip()
    if override:
        return os.path.abspath(override)
    return os.path.join(default_data_dir(), spec.name)


@dataclass(frozen=True)
class WriteOutcome:
    """Result of a gated write. ``written`` is the only success signal."""

    written: bool
    reason: str
    path: str
    sidecar_id: str = ""
    writer: str = ""
    category: WriterCategory = WriterCategory.BLOCKED_WRITER
    mode: str = "unknown"

    def __bool__(self) -> bool:  # pragma: no cover - convenience
        return self.written


# ── observability: refusals, traces, per-artifact locks ───────────────────
_REFUSALS: Dict[str, int] = {}
_WRITE_TRACE: Deque[Dict[str, Any]] = deque(maxlen=256)
_LOCKS: Dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_TRACING = threading.Event()
_TRACING.set()

#: Test-only seam (see ``_test_caller_override``). Never populated in runtime.
#: Thread-local: a global would leak between concurrent callers.
_OVERRIDE = threading.local()


def _current_override() -> Optional[str]:
    return getattr(_OVERRIDE, "module", None)


def refusal_counts() -> Dict[str, int]:
    """Refusals by reason, for observability (never silently dropped)."""
    return dict(_REFUSALS)


def reset_refusal_counts() -> None:
    _REFUSALS.clear()


def write_trace() -> Tuple[Dict[str, Any], ...]:
    """Bounded record of the most recent governed writes.

    Only sidecar_id / writer / operation / timestamp / mode are kept: enough to
    trace any modification to a governed artifact, without storing payloads.
    """
    return tuple(_WRITE_TRACE)


def reset_write_trace() -> None:
    _WRITE_TRACE.clear()


def set_tracing(on: bool) -> None:
    if on:
        _TRACING.set()
    else:
        _TRACING.clear()


def _record_trace(spec: SidecarSpec, writer: str, operation: str, mode: str) -> None:
    if not _TRACING.is_set():
        return
    _WRITE_TRACE.append({
        "sidecar_id": spec.sidecar_id,
        "name": spec.name,
        "cls": spec.cls.value,
        "writer": writer,
        "operation": operation,
        "timestamp": time.time(),
        "mode": mode,
        "test_override": _current_override() is not None,
    })


def _lock_for(path: str) -> threading.Lock:
    """Per-artifact lock. Never a single global lock: two writers of two
    different sidecars must not serialise against each other."""
    with _LOCKS_GUARD:
        lock = _LOCKS.get(path)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[path] = lock
        return lock


_READ_ONLY_WARNED: set = set()


def _refuse(reason: str, path: str, *, sidecar_id: str = "", writer: str = "",
            mode: str = "unknown") -> WriteOutcome:
    _REFUSALS[reason] = _REFUSALS.get(reason, 0) + 1
    # Observable by design: a governed write that did not happen is governance
    # relevant and must be visible in the logs, never a silent exception.
    # A read-only runtime refuses on every autosave: warn once per file, the
    # counter above keeps the full count.
    repeated = reason == "launch_read_only" and path in _READ_ONLY_WARNED
    if reason == "launch_read_only":
        _READ_ONLY_WARNED.add(path)
    log.log(
        logging.DEBUG if repeated else logging.WARNING,
        "sidecar write refused: reason=%s path=%s writer=%s maintenance=%s",
        reason, path, writer or "<unknown>", maintenance_mode(),
    )
    return WriteOutcome(written=False, reason=reason, path=path,
                        sidecar_id=sidecar_id, writer=writer,
                        category=WriterCategory.BLOCKED_WRITER, mode=mode)


def caller_module(depth: int = 2) -> str:
    """Module that called into the gate (``depth`` frames above this one)."""
    override = _current_override()
    if override is not None:
        return override
    try:
        frame = sys._getframe(depth)
    except ValueError:  # pragma: no cover - defensive
        return "<unknown>"
    module = frame.f_globals.get("__name__", "<unknown>")
    if module == __name__:
        return "<unknown>"
    return module


@contextlib.contextmanager
def _test_caller_override(module: str):
    """Test-only seam: pretend the gate was called from ``module``.

    The writer is deliberately *not* a function parameter, so production callers
    cannot claim to be an authorised writer. Tests instead use this explicit,
    greppable override; every write made under it is flagged ``test_override``
    in the trace, so a test can never be mistaken for a real runtime write.
    ``tests/test_sidecar_write_governance.py`` statically asserts that no module
    under ``core/`` references it.
    """
    previous = _current_override()
    _OVERRIDE.module = module
    try:
        yield
    finally:
        _OVERRIDE.module = previous


def classify_target(target: str, writer: str) -> Tuple[Optional[SidecarSpec], bool]:
    """Classify a write target.

    Returns ``(spec, is_variant)``. ``spec`` is ``None`` when the target cannot
    be classified, which the gate refuses (fail-closed).

    A *variant* is an instance-isolated path (a store built with a custom
    ``file_name``/``data_dir``, as the test suites do). Its basename is not in
    the registry, so the writer must name the artifact it is acting for via
    ``artifact=``: the gate never guesses from the module, because guessing is
    what would let an owner of one artifact write an arbitrary path under its
    own policy (a fail-open).
    """
    basename = os.path.basename(target)
    if basename == CANONICAL_ARTIFACT or any(
            basename.endswith(s) for s in CANONICAL_RECOVERY_SUFFIXES):
        return None, False
    spec = SIDECAR_REGISTRY.get(basename)
    if spec is not None:
        return spec, False
    return None, True


def authorize(spec: SidecarSpec, writer: str, *, force: bool,
              mode: str) -> Tuple[bool, str, WriterCategory]:
    """The authorisation + maintenance decision for one write."""
    if spec.cls is SidecarClass.UNKNOWN:
        return False, "unknown_artifact", WriterCategory.BLOCKED_WRITER
    if not spec.is_writer(writer):
        return False, "unauthorized_writer", WriterCategory.BLOCKED_WRITER
    if not spec.write_allowed_in_normal_runtime:
        return False, "write_not_allowed", WriterCategory.BLOCKED_WRITER
    if maintenance_mode() and spec.maintenance_required:
        if not force:
            return False, "maintenance_freeze", WriterCategory.BLOCKED_WRITER
        if not spec.can_force(writer):
            # ``force`` is an administrative override, not a generic escape:
            # only the artifact's declared maintenance writers may use it.
            return False, "force_not_authorized", WriterCategory.BLOCKED_WRITER
    if spec.cls is SidecarClass.GOVERNED_SIDECAR and not is_canonical_writer():
        # A read-only runtime does not save the graph, so it must not save the
        # evolutionary state derived from it: after a restart the two would
        # disagree. ``force`` is not an authorisation here either.
        return False, "launch_read_only", WriterCategory.BLOCKED_WRITER
    category = (WriterCategory.AUTHORIZED_MAINTENANCE_WRITER if force
                else WriterCategory.AUTHORIZED_RUNTIME_WRITER)
    return True, "ok", category


def _umask_default_mode() -> int:
    """Mode a plain ``open(path, "w")`` would produce (§11 permissions)."""
    current = os.umask(0)
    os.umask(current)
    return 0o666 & ~current


def _atomic_write(spec: SidecarSpec, path: str, payload: Any, *, indent: Optional[int],
                  ensure_ascii: bool, default: Any) -> None:
    """tmp file in the same directory + fsync + replace.

    A crash mid-write can therefore never leave a partial sidecar on disk: a
    reader either sees the previous content or the new one.
    """
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    mode = spec.file_mode if spec.file_mode is not None else _umask_default_mode()
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=f".{spec.name}.", suffix=".tmp")
    try:
        if spec.advisory_lock:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            if spec.content_type == "text":
                fh.write(str(payload))
            else:
                json.dump(payload, fh, ensure_ascii=ensure_ascii, indent=indent,
                          default=default)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    try:  # make the rename itself durable
        dir_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:  # pragma: no cover - not supported everywhere
        pass


def write_state_artifact(
    target: Any,
    payload: Any,
    *,
    artifact: Optional[str] = None,
    force: bool = False,
    indent: Optional[int] = 2,
    ensure_ascii: bool = False,
    default: Any = None,
    operation: str = "save",
) -> WriteOutcome:
    """The only sanctioned write path for a registered sidecar artifact.

    ``target`` may be a registered artifact *name* (production layout, path
    resolved here) or an explicit path — the stores resolve their own
    ``data_dir``/``file_name``, and the gate is applied *after* resolution, never
    assuming the production layout.

    ``artifact`` names the logical sidecar (name or sidecar_id). It is required
    when the caller owns several artifacts and the target is a variant path;
    without it such a write is refused as ``unclassified_target`` rather than
    guessing.

    ``ensure_ascii`` / ``default`` / ``indent`` are forwarded verbatim to
    ``json.dump``: the migration changes only the authorisation path, never the
    serialisation semantics of the writer it replaces.
    """
    module = caller_module(2)
    mode = "maintenance" if maintenance_mode() else "normal"
    if isinstance(target, (bytes, os.PathLike)):
        target = os.fspath(target)
    if not isinstance(target, str):
        return _refuse("invalid_target", str(target), writer=module, mode=mode)

    path = state_artifact_path(target) if target in _BY_ID or target in SIDECAR_REGISTRY \
        else target

    spec, _variant = classify_target(path, module)
    if spec is None and artifact:
        spec = _BY_ID.get(artifact) or SIDECAR_REGISTRY.get(artifact)
    if spec is None:
        reason = ("canonical_reserved"
                  if os.path.basename(path) == CANONICAL_ARTIFACT
                  or any(os.path.basename(path).endswith(s)
                         for s in CANONICAL_RECOVERY_SUFFIXES)
                  else "unregistered_artifact")
        return _refuse(reason, path, writer=module, mode=mode)

    allowed, reason, category = authorize(spec, module, force=force, mode=mode)
    if not allowed:
        return _refuse(reason, path, sidecar_id=spec.sidecar_id, writer=module,
                       mode=mode)

    with _lock_for(path):  # writer+writer and writer+reader on the SAME artifact
        try:
            if spec.atomic:
                _atomic_write(spec, path, payload, indent=indent,
                              ensure_ascii=ensure_ascii, default=default)
            else:  # pragma: no cover - all specs are atomic today
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=ensure_ascii, indent=indent,
                              default=default)
        except Exception:
            log.exception("sidecar write failed: %s", path)
            return _refuse("write_failed", path, sidecar_id=spec.sidecar_id,
                           writer=module, mode=mode)

    _record_trace(spec, module, operation, mode)
    return WriteOutcome(written=True, reason="ok", path=path,
                        sidecar_id=spec.sidecar_id, writer=module,
                        category=category, mode=mode)


def write_exported_artifact(path: Any, payload: Any, *, indent: Optional[int] = 2,
                            default: Any = None, operation: str = "export") -> WriteOutcome:
    """Authorise an operator/admin *export* to a caller-supplied path.

    An export is not a sidecar: it has no canonical location and is not
    maintenance-gated. It is still persistent, so it is made explicit and
    traceable here instead of being a raw ``open()`` in the caller.
    """
    if isinstance(path, (bytes, os.PathLike)):
        path = os.fspath(path)
    if not isinstance(path, str):
        return _refuse("invalid_target", str(path),
                       writer=caller_module(2), mode="export")
    module = caller_module(2)
    directory = os.path.dirname(os.path.abspath(path)) or "."
    try:
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".export-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=indent, default=default)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, _umask_default_mode())
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except Exception:
        log.exception("export write failed: %s", path)
        return _refuse("write_failed", path, writer=module, mode="export")
    log.info("sidecar export written: path=%s writer=%s operation=%s",
             path, module, operation)
    return WriteOutcome(written=True, reason="ok", path=path, writer=module,
                        category=WriterCategory.AUTHORIZED_RUNTIME_WRITER,
                        mode="export")


def registry_report() -> Dict[str, Any]:
    """The manifest as data, for the audit and the gate."""
    by_class: Dict[str, int] = {}
    for spec in SIDECAR_REGISTRY.values():
        by_class[spec.cls.value] = by_class.get(spec.cls.value, 0) + 1
    return {
        "total": len(SIDECAR_REGISTRY),
        "by_class": by_class,
        "unmigrated": list(KNOWN_UNMIGRATED_SIDECARS),
        "non_sidecar_classes": dict(NON_SIDECAR_CLASSES),
        "artifacts": [
            {
                "sidecar_id": s.sidecar_id, "path": s.name, "type": s.cls.value,
                "writer": list(s.writers), "atomic": s.atomic,
                "maintenance_required": s.maintenance_required,
                "write_allowed_in_normal_runtime": s.write_allowed_in_normal_runtime,
                "file_mode": (oct(s.file_mode) if s.file_mode is not None
                              else "umask-default"),
                "advisory_lock": s.advisory_lock,
                "maintenance_writers": list(s.maintenance_writers),
                "owner": s.owner, "status": s.status, "note": s.note,
            }
            for s in sorted(SIDECAR_REGISTRY.values(), key=lambda s: s.sidecar_id)
        ],
    }
