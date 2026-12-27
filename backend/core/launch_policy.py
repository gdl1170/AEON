"""Launch policy — who may be a canonical writer, decided once, at launch.

The residual risk after the canonical write governance epic
---------------------------------------------------------
``core.maintenance`` made the *freeze* authoritative: while maintenance mode is
ON, nothing rewrites the canonical. But the freeze is OFF by default, and the
default was silent. So the historical incident was not "AEON writes" — it was
"executing a script silently produced a canonical writer", and a certification
was invalidated by a plain restart:

    run.sh -> uvicorn -> maintenance_mode=False -> periodic_save_loop -> drift

The operator had to *remember* ``AEON_MAINTENANCE_MODE=1``. Memory is not a
control. This module is the launch-time half of the write governance: the
runtime must declare its persistence intent, and an undeclared runtime is **not**
a writer.

The contract
------------
``AEON_PERSISTENCE_POLICY`` (values, aliases in :data:`_ALIASES`):

``read_only``  the runtime serves, reasons and reads, and never writes the
               canonical: autosave and the shutdown flush are refused.
``authorised`` the runtime is a canonical writer, exactly as before.

Fail-closed, twice over:

* **undefined** -> ``read_only`` (absent is not consent);
* **unrecognised** -> ``read_only`` and the reason is reported
  (``launch_policy_unrecognised``). A typo can never escalate to writer.

Unlike ``maintenance``, this policy is resolved from the environment **at call
time**, never snapshotted at import: a stale module-level copy of the policy is
the exact defect class this epic exists to remove (see ``core.state_manager``,
whose import-time ``_MAINTENANCE_MODE`` snapshot used to disagree with the
policy). ``set_persistence_policy`` provides the same explicit programmatic
override the operator has for maintenance, for in-process control and tests.

Single stack guarantee
----------------------
Two live runtimes writing one canonical is the incident's other half: a second
``uvicorn`` on another port keeps rewriting the blob while the operator believes
there is one stack. So an authorised writer takes an **exclusive, non-blocking
``flock`` on ``<canonical>.writer.lock`` for the whole process lifetime** and a
process that cannot take it refuses the writer role
(``canonical_writer_contended``) instead of racing the incumbent.

Mechanics, and why they are what they are:

* *a lock file*, not a lock on the canonical itself: the canonical is written by
  atomic replace, so its inode changes on every save and an ``flock`` on it
  would be released by the very write it was meant to guard.
* *a distinct lock file*, not ``<canonical>.lock``: that inode belongs to
  ``core.persistence_safety.state_lock``, acquired blocking around each save
  transaction. Holding it for the process lifetime would deadlock the saves it
  authorises (same process, different open file description, blocking ``flock``).
* *not* a lock on the containing directory: measured on this filesystem,
  ``flock`` on a directory fd is **not** mutually exclusive (a forked second
  process acquires it), so it would have been a lock that does not lock.

``flock`` is released by the kernel when the process dies, so a crashed runtime
never leaves a stale lock behind — nothing to clean up, and a restart is safe.

Where this sits in the write path
---------------------------------
``core.state_manager.AEONState.persist`` consults :func:`authorize_launch_write`
*before* the maintenance gate, so the two compose: the launch policy decides
whether the process may write at all, maintenance mode decides whether it may
write right now. Neither can be bypassed by the other, and ``force=True``
authorises nothing (unchanged).
"""

from __future__ import annotations

import fcntl
import logging
import os
import sys
import threading
from collections import Counter
from typing import Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

POLICY_ENV = "AEON_PERSISTENCE_POLICY"

READ_ONLY = "read_only"
AUTHORISED = "authorised"

#: Accepted spellings. Anything else is unrecognised, which is fail-closed.
_ALIASES: Dict[str, str] = {
    "read_only": READ_ONLY, "readonly": READ_ONLY, "read-only": READ_ONLY,
    "ro": READ_ONLY, "off": READ_ONLY, "none": READ_ONLY, "no": READ_ONLY,
    "authorised": AUTHORISED, "authorized": AUTHORISED, "authorised_writer": AUTHORISED,
    "authorized_writer": AUTHORISED, "auth": AUTHORISED, "writer": AUTHORISED,
    "write": AUTHORISED, "on": AUTHORISED, "yes": AUTHORISED,
}

WRITER_LOCK_SUFFIX = ".writer.lock"
"""Sidecar of the canonical holding the process-lifetime writer ``flock``.

Declared here, not in ``core.state_artifacts``: it is a *coordination* primitive,
not AEON state. It must not go through ``write_state_artifact`` — that path
atomically replaces the file, which would destroy the inode the lock lives on.
It is gitignored (``.gitignore``) and created only by an authorised writer.
"""

_REASONS: Dict[str, str] = {
    "ok": "this process is an authorised canonical writer",
    "launch_read_only": "launch policy is read_only: this runtime never writes the canonical",
    "launch_policy_unrecognised": (
        f"{POLICY_ENV} carries an unrecognised value; refusing to treat a typo "
        "as consent, so this runtime is read_only"
    ),
    "launch_read_only_pending_writer_lock": (
        "canonical writer lock not yet acquired for this process"
    ),
    "canonical_writer_contended": (
        "another live runtime already holds the canonical writer lock"
    ),
    "writer_lock_unavailable": (
        "canonical writer lock could not be acquired (filesystem refused)"
    ),
}

_TRACE_LIMIT = 256
_GUARD = threading.RLock()

# Programmatic override (None = resolve from the environment at call time).
_POLICY_OVERRIDE: Optional[str] = None
_POLICY_RECOGNISED = True

_WRITER_LOCK_FD: Optional[int] = None
_WRITER_LOCK_PATH: Optional[str] = None
_WRITER_LOCK_OWNER: Optional[Dict[str, object]] = None

_REFUSALS: "Counter[str]" = Counter()
_TRACE: List[Dict[str, object]] = []


# ── policy resolution ──────────────────────────────────────────────────────


def _normalise(raw: str) -> Optional[str]:
    return _ALIASES.get(raw.strip().lower().replace(" ", "_"))


def resolve_policy(env: Optional[Dict[str, str]] = None
                   ) -> Tuple[str, bool]:
    """The effective ``(policy, recognised)`` without touching any state.

    Reads the environment at call time, so it cannot go stale, and never
    escalates: an absent or unknown value resolves to ``read_only``.
    """
    environ = os.environ if env is None else env
    raw = environ.get(POLICY_ENV, "")
    if not raw.strip():
        return READ_ONLY, True
    resolved = _normalise(raw)
    if resolved is None:
        return READ_ONLY, False
    return resolved, True


def persistence_policy(env: Optional[Dict[str, str]] = None) -> str:
    """The effective launch policy: ``read_only`` or ``authorised``."""
    with _GUARD:
        if _POLICY_OVERRIDE is not None:
            return _POLICY_OVERRIDE
    return resolve_policy(env)[0]


def policy_recognised(env: Optional[Dict[str, str]] = None) -> bool:
    """False when the environment carries an unrecognised policy value."""
    with _GUARD:
        if _POLICY_OVERRIDE is not None:
            return True
    return resolve_policy(env)[1]


def is_canonical_writer(env: Optional[Dict[str, str]] = None) -> bool:
    """Whether the *launch* contract permits this process to write at all.

    Independent of the writer lock: this is the operator's declaration. The lock
    is the runtime's claim (see :func:`writer_lock`).
    """
    return persistence_policy(env) == AUTHORISED


def set_persistence_policy(policy: Optional[str]) -> str:
    """Bind (or, with ``None``, unbind) the programmatic policy override.

    The in-process counterpart of ``maintenance.set_maintenance_mode`` and the
    seam the runtime uses for an operator decision made after boot. ``None``
    returns authority to the environment. An unknown value raises, because
    silently coercing it to ``read_only`` would hide a mistake in an *explicit*
    act; the *environment* path stays fail-closed and quiet instead.
    """
    global _POLICY_OVERRIDE
    with _GUARD:
        if policy is None:
            _POLICY_OVERRIDE = None
        else:
            resolved = _normalise(str(policy))
            if resolved is None:
                raise ValueError(
                    f"unknown persistence policy {policy!r}; "
                    f"accepted: {sorted(set(_ALIASES))}"
                )
            _POLICY_OVERRIDE = resolved
        return _POLICY_OVERRIDE or persistence_policy()


# ── canonical writer lock ──────────────────────────────────────────────────


def writer_lock_path(save_path: str) -> str:
    return save_path + WRITER_LOCK_SUFFIX


class _WriterLock:
    """Exclusive, non-blocking ``flock`` held for the process lifetime."""

    __slots__ = ("fd", "path", "owner", "held")

    def __init__(self, fd: int, path: str, owner: Dict[str, object]):
        self.fd = fd
        self.path = path
        self.owner = owner
        self.held = True

    def release(self) -> None:
        if not self.held:
            return
        self.held = False
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        except OSError:
            log.warning("writer lock release failed: path=%s", self.path,
                        exc_info=True)
        finally:
            try:
                os.close(self.fd)
            except OSError:  # pragma: no cover - defensive
                log.warning("writer lock fd close failed: path=%s", self.path,
                            exc_info=True)


_LOCK_HANDLE: Optional[_WriterLock] = None
_ATTEMPTED_PATH: Optional[str] = None
#: ``(lock_path, reason)`` of the last *failed* acquisition, so a refusal can name
#: why the process holds no lock. Without it, "this process is authorised but has
#: no lock" would be reported for a lock it actively lost to a live incumbent —
#: the operator would be told to restart when the real situation is a second
#: stack already writing the canonical.
_LAST_LOCK_REFUSAL: Optional[Tuple[str, str]] = None


def _read_lock_owner(path: str) -> Optional[Dict[str, object]]:
    """Best-effort identification of the incumbent writer, for the refusal."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(512)
        if not raw.strip():
            return None
        return {"pid": int(raw.split(b" ", 1)[0]), "raw": raw.decode("utf-8", "replace")}
    except (OSError, ValueError):
        return None


def acquire_canonical_writer_lock(save_path: str, *,
                                  owner: Optional[str] = None) -> Tuple[bool, str]:
    """Claim the process-lifetime writer role for ``save_path``.

    Idempotent per process and per path: re-acquiring the same path is a no-op,
    and re-pointing the canonical releases the previous claim first.
    """
    global _LOCK_HANDLE, _ATTEMPTED_PATH, _LAST_LOCK_REFUSAL
    path = writer_lock_path(save_path)
    with _GUARD:
        _ATTEMPTED_PATH = path
        if _LOCK_HANDLE is not None and _LOCK_HANDLE.held:
            if _LOCK_HANDLE.path == path:
                return True, "ok"
            _LOCK_HANDLE.release()
            _LOCK_HANDLE = None
        try:
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o644)
        except OSError:
            log.error("canonical writer lock unavailable: path=%s", path,
                      exc_info=True)
            _LAST_LOCK_REFUSAL = (path, "writer_lock_unavailable")
            return False, "writer_lock_unavailable"
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            incumbent = _read_lock_owner(path)
            os.close(fd)
            detail = (f" (held by pid {incumbent['pid']})" if incumbent else "")
            log.error(
                "canonical writer lock refused: path=%s errno=%s%s", path,
                exc.errno, detail)
            _LAST_LOCK_REFUSAL = (path, "canonical_writer_contended")
            return False, "canonical_writer_contended"
        identity: Dict[str, object] = {
            "pid": os.getpid(),
            "argv0": sys.argv[0] if sys.argv else "",
            "policy": persistence_policy(),
            "maintenance_mode": _maintenance_mode(),
        }
        if owner:
            identity["owner"] = owner
        # The lock file carries the incumbent's identity for diagnostics only.
        # It is a coordination primitive, never read back as state.
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"{identity['pid']} {identity['argv0']}\n".encode("utf-8"))
        except OSError:  # pragma: no cover - best effort
            log.warning("writer lock identity not recorded: path=%s", path,
                        exc_info=True)
        _LOCK_HANDLE = _WriterLock(fd, path, identity)
        _LAST_LOCK_REFUSAL = None
        log.info("canonical writer lock acquired: path=%s pid=%s", path, identity["pid"])
        return True, "ok"


def release_canonical_writer_lock() -> None:
    """Give up the writer role (shutdown, or a policy change)."""
    global _LOCK_HANDLE
    with _GUARD:
        if _LOCK_HANDLE is None:
            return
        log.info("canonical writer lock released: path=%s", _LOCK_HANDLE.path)
        _LOCK_HANDLE.release()
        _LOCK_HANDLE = None


def writer_lock_held() -> bool:
    """Whether *this* process currently holds the canonical writer lock."""
    with _GUARD:
        return _LOCK_HANDLE is not None and _LOCK_HANDLE.held


def last_lock_refusal() -> Optional[Dict[str, object]]:
    """The most recent failed acquisition, for ``/health`` and diagnostics."""
    with _GUARD:
        if _LAST_LOCK_REFUSAL is None:
            return None
        path, reason = _LAST_LOCK_REFUSAL
        incumbent = _read_lock_owner(path)
        return {
            "path_basename": os.path.basename(path),
            "reason": reason,
            "incumbent_pid": incumbent["pid"] if incumbent else None,
        }


def writer_lock_report() -> Dict[str, object]:
    """Observability for ``/health`` and the launch canary.

    ``incumbent_pid`` names the live writer of *this* canonical when it is not
    this process, which is what turns "the save was refused" into "pid 1234
    already owns the canonical".
    """
    with _GUARD:
        held = _LOCK_HANDLE is not None and _LOCK_HANDLE.held
        path = _LOCK_HANDLE.path if held and _LOCK_HANDLE else _ATTEMPTED_PATH
        owner = dict(_LOCK_HANDLE.owner) if held and _LOCK_HANDLE else None
    incumbent = None
    if path and not held:
        found = _read_lock_owner(path)
        if found:
            incumbent = found["pid"]
    return {
        "held": held,
        "path_basename": os.path.basename(path) if path else None,
        "owner": owner,
        "incumbent_pid": incumbent,
    }


def durability_report(env: Optional[Dict[str, str]] = None) -> Dict[str, object]:
    """Whether what this runtime learns will survive a restart."""
    return {
        "durable": is_canonical_writer(env) and not _maintenance_mode(),
        "persistence_policy": persistence_policy(env),
    }


def _maintenance_mode() -> bool:
    from core import maintenance

    return maintenance.maintenance_mode()


# ── the gate ───────────────────────────────────────────────────────────────


def authorize_launch_write(*, writer: str) -> Tuple[bool, str]:
    """The launch-time half of the canonical write decision.

    Order mirrors ``core.maintenance.authorize_canonical_write`` and shares its
    vocabulary, so the two gates cannot disagree: the launch policy answers
    "may this process write?", maintenance answers "may it write right now?".

    ==============================  ==========================
    condition                       reason
    ==============================  ==========================
    policy ``authorised`` + lock    ``ok``
    policy ``authorised``, no lock   ``launch_read_only_pending_writer_lock``
    policy ``authorised``, contended ``canonical_writer_contended``
    policy ``authorised``, fs error  ``writer_lock_unavailable``
    policy ``read_only``             ``launch_read_only``
    unrecognised value               ``launch_policy_unrecognised``
    ==============================  ==========================
    """
    if not is_canonical_writer():
        recognised = policy_recognised()
        reason = "launch_read_only" if recognised else "launch_policy_unrecognised"
        if not recognised:
            log.error("%s: %s=%r", reason, POLICY_ENV,
                      os.environ.get(POLICY_ENV, ""))
        _refuse(reason, writer)
        return False, reason
    if not writer_lock_held():
        # Distinguish "not claimed yet" from "claimed and lost": both refuse, but
        # only one of them is an incident, and the operator must be told which.
        with _GUARD:
            refusal = _LAST_LOCK_REFUSAL
        if refusal is not None and refusal[0] == (_ATTEMPTED_PATH or ""):
            reason = refusal[1]
        else:
            reason = "launch_read_only_pending_writer_lock"
        log.error(
            "canonical write refused: %s (%s) is authorised but holds no "
            "canonical writer lock (%s)", writer, POLICY_ENV, reason)
        _refuse(reason, writer)
        return False, reason
    return True, "ok"


def _refuse(reason: str, writer: str) -> None:
    _REFUSALS[reason] += 1
    _TRACE.append({"reason": reason, "writer": writer, "at": _now()})
    del _TRACE[:-_TRACE_LIMIT]


def _now() -> float:
    import time

    return time.time()


def refusal_counts() -> Dict[str, int]:
    with _GUARD:
        return dict(_REFUSALS)


def reset_refusal_counts() -> None:
    with _GUARD:
        _REFUSALS.clear()
        del _TRACE[:]


def launch_report() -> Dict[str, object]:
    """The whole launch contract in one dict, for ``/health`` and canaries."""
    with _GUARD:
        override = _POLICY_OVERRIDE
    policy, recognised = resolve_policy()
    effective = override or policy
    return {
        "policy": effective,
        "policy_env": os.environ.get(POLICY_ENV, "") or None,
        "policy_recognised": recognised,
        "policy_override": override,
        "canonical_write_capability": effective == AUTHORISED,
        "writer_lock": writer_lock_report(),
        "last_lock_refusal": last_lock_refusal(),
        "maintenance_mode": _maintenance_mode(),
        "refusals": refusal_counts(),
        "reasons": dict(_REASONS),
    }


def reset_launch_policy() -> None:
    """Test/boot seam: drop the override, the lock, the counters and the trace."""
    global _POLICY_OVERRIDE, _POLICY_RECOGNISED, _ATTEMPTED_PATH, _LAST_LOCK_REFUSAL
    release_canonical_writer_lock()
    with _GUARD:
        _POLICY_OVERRIDE = None
        _POLICY_RECOGNISED = True
        _ATTEMPTED_PATH = None
        _LAST_LOCK_REFUSAL = None
    reset_refusal_counts()
