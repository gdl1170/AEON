"""Maintenance mode policy — single source of truth (leaf module, no AEON imports).

Maintenance mode (``AEON_MAINTENANCE_MODE=1``) freezes canonical persistence and
every *maintenance-governed* sidecar so the certified artifacts stay byte-stable
while audit / recertification work is in progress.

The freeze is per-artifact, not global: ``core.state_artifacts`` owns the
decision, and a rebuildable cache (``telemetry_cache.json``) is registered with
``maintenance_required=False`` so freezing the audited artifacts never blinds
the observability that reports the refusals.

Why a leaf module
-----------------
``core.state_manager`` already exposed the primitives, but it is a heavy
module that lazily imports ``core.acos``; importing it from the write paths of
the sidecar stores (e.g. ``core.acos.acos``) would create a circular import
and drag the whole cognitive stack into every save. The policy therefore lives
here, dependency-free, and ``core.state_manager`` re-exports the public names
so the documented API (``core.state_manager.maintenance_mode``) is unchanged.

Default is SAFELY OFF: an absent or unrecognised variable leaves maintenance
disabled, same principle as ``KG_AUTHORITY_ENABLED``.

``force`` is not an authorisation
--------------------------------
A forced persist used to bypass the freeze unconditionally, so an automatic
shutdown flush rewrote the certified canonical on every exit even with the
freeze on. ``force=True`` now only escalates the requirement: to write while
maintenance mode is ON, a :class:`MaintenanceCapability` issued by
:func:`maintenance_write` is required. See :func:`authorize_canonical_write`.
"""

from __future__ import annotations

import logging
import os
import sys
import time
import weakref
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

_TRUTHY = {"1", "true", "yes", "on"}


def _env_flag() -> bool:
    for var in ("AEON_MAINTENANCE_MODE", "MAINTENANCE_MODE"):
        if os.environ.get(var, "").strip().lower() in _TRUTHY:
            return True
    return False


_MAINTENANCE_MODE = _env_flag()
_MAINTENANCE_ACTIVATED_AT = time.time() if _MAINTENANCE_MODE else None


def set_maintenance_mode(on: bool) -> None:
    global _MAINTENANCE_MODE, _MAINTENANCE_ACTIVATED_AT
    on = bool(on)
    if on and not _MAINTENANCE_MODE:
        _MAINTENANCE_ACTIVATED_AT = time.time()
    elif not on:
        _MAINTENANCE_ACTIVATED_AT = None
    _MAINTENANCE_MODE = on


def maintenance_mode() -> bool:
    return _MAINTENANCE_MODE


def maintenance_active_for() -> float:
    """Seconds maintenance mode has been continuously active, or 0.0 if off."""
    if not _MAINTENANCE_MODE or _MAINTENANCE_ACTIVATED_AT is None:
        return 0.0
    return time.time() - _MAINTENANCE_ACTIVATED_AT


def allow_write(*, force: bool) -> bool:
    """Runtime autosave decision shared by every persistence path.

    A non-forced runtime autosave is permitted only while maintenance mode is
    OFF. ``force=True`` is *not* an authorisation: it only means "the caller
    believes it has something that must reach disk". Whether that is enough is
    decided by :func:`authorize_canonical_write`, which requires a capability.

    The policy is read from :func:`maintenance_mode` at call time, never from a
    module-level snapshot, so a runtime toggle is observed immediately.
    """
    return not maintenance_mode()


# ── maintenance write capability ─────────────────────────────────────────
#
# Why a capability instead of a boolean
# ------------------------------------
# ``force=True`` used to be a universal bypass: the automatic shutdown flush in
# ``main.py`` passed it, so a maintenance-mode runtime rewrote the certified
# canonical on every exit (measured: -4,796,216 bytes on an isolated copy). The
# governance needed to tell apart two very different intents:
#
#   * automatic shutdown persistence  -> NO capability -> never writes
#   * explicit authorized maintenance -> valid capability -> writes
#
# ``force=True`` on its own now authorises nothing. The capability is issued by
# :func:`maintenance_write`, which derives the caller from the *call stack*
# (never from a parameter, so no caller can claim to be authorised) and checks it
# against an explicit allowlist, mirroring ``core.state_artifacts``' per-artifact
# ``maintenance_writers``. Every issue and every refusal is traced.

CANONICAL_ARTIFACT = "state.json"

CANONICAL_MAINTENANCE_WRITERS = frozenset({
    "core.state_manager",
})
"""Modules allowed to hold a maintenance-write capability for the canonical.

Exactly one production caller is declared: ``core.state_manager``, and only
through its ``maintenance_admin`` context manager. Any other module — including
``main`` and the automatic shutdown path — is refused, so installing this
governance cannot itself enable a write.
"""

_TRACE: List["MaintenanceCapability"] = []
_TRACE_LIMIT = 512

# Canonical-write audit trail (process-global, append-only, never reset).
#
# ``_TRACE`` records *issuance* only. The auditability gap in the forgery RCA
# (finding F4) was that the gate's *use* branch — an authentic or forged
# capability being presented — left no trace at all: "was a capability ever
# used, and was it accepted?" was unanswerable. This ring buffer records every
# non-routine gate decision. The two routine states are deliberately excluded so
# the buffer is not flooded by normal operation:
#   * ``ok`` (maintenance OFF, ordinary runtime autosave) — not a gate event;
#   * ``maintenance_freeze`` (maintenance ON, non-forced autosave) — the expected
#     frozen state, already observable via ``maintenance_mode()``.
# Everything else (an authorised maintenance write, a forced write with no
# capability, a rebuilt/duck-typed/mis-scoped/never-issued capability) is
# recorded, so the gate is auditable on both the allow and the deny branch.
_WRITE_AUDIT: List[Dict[str, Any]] = []
_WRITE_AUDIT_LIMIT = 512
_WRITE_AUDIT_SEQ = 0


_INFRASTRUCTURE_MODULES = frozenset({
    __name__,          # this module
    "contextlib",      # the @contextmanager generator wrapper
    "functools",
})


def caller_module(depth: int = 3) -> str:
    """Identity of the module that asked for a capability, from the call stack.

    Walks up from this frame skipping the governance's own plumbing (this module
    and the standard-library context-manager wrappers), so a decorator in
    between cannot change who is deemed the caller. Deliberately NOT a
    parameter: a caller cannot declare itself authorised.
    """
    try:
        frame = sys._getframe(1)
    except ValueError:  # pragma: no cover - defensive
        return "<unknown>"
    for _ in range(max(1, depth) + 8):
        module = frame.f_globals.get("__name__", "<unknown>")
        if module not in _INFRASTRUCTURE_MODULES:
            return module
        frame = frame.f_back
        if frame is None:
            return "<unknown>"
    return "<unknown>"


@dataclass(frozen=True)
class MaintenanceCapability:
    """Proof that a *deliberate* maintenance write was authorised.

    Verifiable (``valid_for``), traceable (``purpose``/``writer``/``issued_at``,
    and every instance lands in :func:`capability_trace`) and unforgeable *as an
    instance*: only :func:`maintenance_write` constructs one, and only after the
    caller's module is checked against ``CANONICAL_MAINTENANCE_WRITERS``.

    Publicly constructible, therefore. The class is not the authority — the
    issuance registry below is: the gate accepts a capability only when the
    object it is handed **is** an instance previously issued by
    :func:`maintenance_write`, never because its fields look right. A rebuilt
    copy is ``==`` and shares the ``hash()`` of the authentic instance, which is
    exactly why value semantics cannot be the test.
    """

    purpose: str
    artifact: str
    writer: str
    issued_at: float

    def valid_for(self, artifact: str) -> bool:
        return self.artifact == artifact

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (f"<MaintenanceCapability {self.artifact} writer={self.writer} "
                f"purpose={self.purpose!r}>")


# ── issuance registry: identity, not equality ──────────────────────────────
#
# Why an explicit registry
# ------------------------
# The dataclass compares by value and hashes by value, so both ``==`` and
# ``hash()`` are forgeable: a rebuilt capability is indistinguishable from an
# issued one by any value-based check, and ``valid_for()`` is a duck-typed
# method any object can answer True. Authority therefore has to be a property
# of the *object*, not of its fields: the gate accepts a capability only if
# ``maintenance_write`` emitted that very instance.
#
# ``id()`` alone would be unsafe (CPython recycles addresses), so every entry is
# ``id() -> weakref`` and verification resolves the reference and compares it
# with ``is``. The weakref callback prunes the entry as soon as the instance is
# reclaimed, so a recycled address can never inherit a dead capability's
# authority and the registry cannot grow without bound. While a holder keeps the
# capability alive, the entry survives and the capability stays reusable — no
# TTL, no single-use semantics, by design.

_ISSUED: Dict[int, Any] = {}
_NON_WEAKREF = object()  # sentinel for an instance that cannot be weak-referenced


def _prune_issued() -> None:
    """Drop entries whose instance has been reclaimed."""
    for key, ref in list(_ISSUED.items()):
        if ref is not _NON_WEAKREF and ref() is None:
            del _ISSUED[key]


def _reclaim(key: int, dead_ref: Any) -> None:
    """weakref callback: the instance is gone, its authority goes with it."""
    if _ISSUED.get(key) is dead_ref:
        del _ISSUED[key]


def _register_issued(cap: "MaintenanceCapability") -> None:
    """Record ``cap`` as genuinely issued by :func:`maintenance_write`."""
    _prune_issued()
    key = id(cap)
    try:
        _ISSUED[key] = weakref.ref(cap, lambda ref, k=key: _reclaim(k, ref))
    except TypeError:  # pragma: no cover - the class is weak-referenceable
        _ISSUED[key] = _NON_WEAKREF


def is_issued_capability(cap: object) -> bool:
    """True only for an instance emitted by :func:`maintenance_write`.

    The single authority test. Deliberately two checks: the declared type (so a
    duck-typed object with a ``valid_for`` method is refused before anything is
    asked of it) and then identity against the registry, which no reconstructed
    copy can satisfy.
    """
    if not isinstance(cap, MaintenanceCapability):
        return False
    ref = _ISSUED.get(id(cap))
    if ref is None:
        return False
    if ref is _NON_WEAKREF:  # pragma: no cover - defensive
        return True
    issued = ref()
    return issued is not None and issued is cap


def issued_capability_count() -> int:
    """How many issued capabilities are currently alive (registry size)."""
    _prune_issued()
    return len(_ISSUED)


@contextmanager
def maintenance_write(purpose: str, *, artifact: str = CANONICAL_ARTIFACT):
    """Issue a maintenance-write capability to the calling module.

    Raises ``PermissionError`` when the caller is not in
    ``CANONICAL_MAINTENANCE_WRITERS`` or when ``artifact`` is not the canonical.
    """
    writer = caller_module(2)
    if writer not in CANONICAL_MAINTENANCE_WRITERS:
        raise PermissionError(
            f"maintenance write refused: writer={writer!r} is not a declared "
            f"maintenance writer for {artifact!r} "
            f"(declared={sorted(CANONICAL_MAINTENANCE_WRITERS)})"
        )
    if artifact != CANONICAL_ARTIFACT:
        raise PermissionError(
            f"maintenance write refused: unknown artifact {artifact!r}"
        )
    if not maintenance_mode():
        raise PermissionError(
            "maintenance write refused: maintenance mode is OFF, the freeze is "
            "not in effect and no capability is required"
        )
    cap = MaintenanceCapability(purpose=purpose, artifact=artifact, writer=writer,
                                issued_at=time.time())
    # The instance, not its fields, is what the gate will accept: register it
    # after every existing check has passed, so a refusal issues nothing.
    _register_issued(cap)
    _TRACE.append(cap)
    del _TRACE[:-_TRACE_LIMIT]
    log.info("maintenance write capability issued: artifact=%s writer=%s purpose=%s",
             artifact, writer, purpose)
    try:
        yield cap
    finally:
        pass


def capability_trace() -> List[MaintenanceCapability]:
    """Every capability issued in this process (audit / observability)."""
    return list(_TRACE)


def _record_write_decision(decision: str, reason: str, *, writer: str,
                           force: bool, capability: object = None) -> None:
    """Append one gate decision to the canonical-write audit trail.

    Records the *use* side of the gate, not only issuance. ``capability`` is
    included (artifact / declared writer / purpose / issued_at) when it is a
    ``MaintenanceCapability`` — including a rebuilt one, which is exactly the
    forgery the trail must show was presented and refused.
    """
    global _WRITE_AUDIT_SEQ
    _WRITE_AUDIT_SEQ += 1
    entry: Dict[str, Any] = {
        "seq": _WRITE_AUDIT_SEQ,
        "ts": time.time(),
        "writer": writer,
        "force": bool(force),
        "decision": decision,
        "reason": reason,
        "capability": None,
    }
    if isinstance(capability, MaintenanceCapability):
        entry["capability"] = {
            "artifact": capability.artifact,
            "writer": capability.writer,
            "purpose": capability.purpose,
            "issued_at": capability.issued_at,
        }
    _WRITE_AUDIT.append(entry)
    del _WRITE_AUDIT[:-_WRITE_AUDIT_LIMIT]


def canonical_write_audit() -> List[Dict[str, Any]]:
    """Every non-routine canonical-write gate decision (audit / observability).

    Returns deep-enough copies so a caller cannot mutate the trail (including the
    nested ``capability`` mapping). The ring buffer is process-global and never
    reset (see ``tests/trace_delta.py`` for the relative-attribution contract
    tests must follow).
    """
    return [
        {**entry,
         "capability": dict(entry["capability"]) if entry.get("capability") else None}
        for entry in _WRITE_AUDIT
    ]


def canonical_write_audit_count() -> int:
    """How many gate decisions are currently recorded (ring-buffer size)."""
    return len(_WRITE_AUDIT)


def last_canonical_write_decision() -> Optional[Dict[str, Any]]:
    """The most recent non-routine gate decision, or ``None``."""
    if not _WRITE_AUDIT:
        return None
    entry = _WRITE_AUDIT[-1]
    return {**entry,
            "capability": dict(entry["capability"]) if entry.get("capability") else None}


def authorize_canonical_write(*, force: bool, capability: Optional[MaintenanceCapability],
                              writer: str) -> Tuple[bool, str]:
    """The canonical-write decision, coherent with ``state_artifacts.authorize``.

    Mirrors its order and vocabulary so the two gates cannot disagree:

    ==========================  ==========  ==============================
    condition                   result      reason
    ==========================  ==========  ==============================
    maintenance OFF             allow       ``ok`` (normal runtime autosave)
    maintenance ON, not forced  deny        ``maintenance_freeze``
    maintenance ON, forced, no
    capability                  deny        ``maintenance_capability_required``
    maintenance ON, forced,
    object that is not a
    capability                  deny        ``capability_not_a_maintenance_capability``
    maintenance ON, forced,
    capability for another
    artifact                   deny        ``capability_artifact_mismatch``
    maintenance ON, forced,
    capability never issued    deny        ``capability_not_issued``
    maintenance ON, forced,
    issued capability           allow       ``authorized_maintenance_capability``
    ==========================  ==========  ==============================

    ``force`` is *not* a bypass here: it only escalates the requirement from
    "frozen" to "capability required".

    "Issued" means *this instance* was emitted by :func:`maintenance_write` —
    the declared type plus identity in the issuance registry. A capability
    rebuilt from the same four fields, a duck-typed object and a mock are all
    refused: equal-by-fields never implies authority.
    """
    if not maintenance_mode():
        return True, "ok"
    if not force:
        return False, "maintenance_freeze"
    if capability is None:
        _record_write_decision("deny", "maintenance_capability_required",
                               writer=writer, force=force)
        log.warning(
            "canonical write denied: maintenance mode ON and no capability "
            "(automatic shutdown persistence is not an authorised maintenance write)",
            extra={"reason": "maintenance_capability_required", "writer": writer},
        )
        return False, "maintenance_capability_required"
    if not isinstance(capability, MaintenanceCapability):
        _record_write_decision("deny", "capability_not_a_maintenance_capability",
                               writer=writer, force=force, capability=capability)
        log.warning("canonical write denied: capability is not a "
                    "MaintenanceCapability",
                    extra={"reason": "capability_not_a_maintenance_capability",
                           "writer": writer,
                           "type": type(capability).__name__})
        return False, "capability_not_a_maintenance_capability"
    if not capability.valid_for(CANONICAL_ARTIFACT):
        _record_write_decision("deny", "capability_artifact_mismatch",
                               writer=writer, force=force, capability=capability)
        log.warning("canonical write denied: capability for another artifact",
                    extra={"reason": "capability_artifact_mismatch",
                           "writer": writer, "artifact": capability.artifact})
        return False, "capability_artifact_mismatch"
    if not is_issued_capability(capability):
        _record_write_decision("deny", "capability_not_issued",
                               writer=writer, force=force, capability=capability)
        log.warning("canonical write denied: capability was never issued by "
                    "maintenance_write",
                    extra={"reason": "capability_not_issued",
                           "writer": writer,
                           "declared_writer": capability.writer,
                           "artifact": capability.artifact})
        return False, "capability_not_issued"
    _record_write_decision("allow", "authorized_maintenance_capability",
                           writer=writer, force=force, capability=capability)
    return True, "authorized_maintenance_capability"
