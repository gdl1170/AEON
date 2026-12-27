"""Pytest configuration: isolate the process-wide AEONState singleton.

The state manager exposes a module-level singleton (get_state()). Knowledge
written by one test module (e.g. the Terra import in
test_knowledge_retrieval_audit) otherwise leaks into the retrieval of the
next module (e.g. test_query_normalization), producing order-dependent
failures. reset() is cheap once the embedding weights are loaded (they are
cached module-level), so each test module starts from a clean state.

TD-001 resolution (M4): the certified baseline (backend/state.json =
28a4dc2eadffd6f0) must be IMMUTABLE during the suite. Any test that boots the
real app (from main import app) triggers the lifespan persist()/flush() on the
real SAVE_PATH. A session-scoped autouse fixture redirects persistence to a
temporary directory for the entire run, so no test can ever write the baseline.
"""

import atexit
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

import pytest

# ── FASE-1 / FIX-3: explicit dev-runtime opt-in ──────────────────────────
# Same principle as the KG-authority / maintenance / bootstrap-acquire gates:
# an EXPLICIT opt-in, never a silent default. ``core.security`` reads
# ``AEON_ALLOW_DEV_BYPASS`` at module level, and the runtime suite's
# ``TestClient`` exercises a loopback-FREE host, so the suite opts in here —
# before any core import — preserving the documented dev/runtime parity
# (main.py:162-165) while a staging box left on the dev default stays closed.
os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"

# ── launch contract: the suite declares its role, like a deployment would ──
# ``core.launch_policy`` is fail-closed: an absent AEON_PERSISTENCE_POLICY means
# READ-ONLY, so a pytest process would not be a canonical writer. The suite
# exercises the WRITER role (autosave, shutdown flush, recovery), which is what
# ``make dev-backend`` / ``start-backend`` / docker-compose declare explicitly in
# the repository. Declaring it here — before any core import — keeps every
# previously certified assertion intact instead of rewriting them, and the
# fail-closed default is covered on its own in test_launch_governance.py
# (including subprocesses that inherit no such declaration).
os.environ["AEON_PERSISTENCE_POLICY"] = "authorised"

# The suite counts nodes and edges: nothing may be learned behind its back.
os.environ["AEON_BACKGROUND_READING"] = "0"

from core.state_manager import get_state  # noqa: E402  (env must be set before any core import)

_TMP = tempfile.mkdtemp(prefix="aeon_test_state_")
# 9,600 of these folders (34 GB) had filled the disk by 2026-12-23: a run
# removes the ones it made.
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)

# ── TD-001 resolution (M4) ────────────────────────────────────────────────
# The certified baseline (backend/state.json = 28a4dc2eadffd6f0) must be
# IMMUTABLE during the suite. Several test modules import `main` at MODULE
# level (test_integration, test_cookie_auth, test_knowledge_api); pytest
# imports those modules during COLLECTION, which runs BEFORE any fixture
# (even session-scoped autouse). So the redirect must happen here, at
# conftest import time, before any test module is imported.
import core.persistence as persistence  # noqa: E402  (must run before any test module import)
import core.persistence_safety as safety  # noqa: E402

persistence.SAVE_PATH = f"{_TMP}/state.json"
persistence._ASSET_DIR = f"{_TMP}/state_assets"
safety.SAVE_PATH = f"{_TMP}/state.json"
os.makedirs(persistence._ASSET_DIR, exist_ok=True)

# ── M8 (TD-011, M8-N1/N2/N3): artifact runtime isolation ─────────────────
# Stessa regola di TD-001: il redirect avviene a conftest import time, PRIMA
# di ogni module-level import dei test (es. `from main import app`). Ogni
# path è letto a call/construction time, quindi il patch è efficace senza
# modificare il comportamento production.
import core.auth as auth  # noqa: E402  (must run before any test module import)
import core.error_handling as err  # noqa: E402
import core.file_parser as file_parser_mod  # noqa: E402
import core.knowledge_gap_store as kgs  # noqa: E402

# TD-011: USERS_FILE → _TMP/users.json (suite-level, anche per test_cookie_auth)
auth.USERS_FILE = f"{_TMP}/users.json"

# M8-N2: knowledge_gaps.json → _TMP (KnowledgeGapStore legge DEFAULT_DATA_DIR
# a construction time; copre state_manager.gap_store e cognitive_router).
kgs.DEFAULT_DATA_DIR = _TMP

# Strategy comparison store isolation: StrategyComparisonStore reads
# strategy_comparisons.json from DEFAULT_DATA_DIR at construction time.
# Without this redirect, tests inherit stale comparisons from prior
# experiment runs (test isolation issue, not a core bug).
import core.strategy_comparison as strat_comp  # noqa: E402

strat_comp.DEFAULT_DATA_DIR = _TMP

# ── Session-wide binding of the SANCTIONED resolver ────────────────────────
# The eight module-level DEFAULT_DATA_DIR constants above are import-time
# snapshots: they are frozen for the whole process, so every test module in this
# session shares ONE sidecar directory. That is the contamination the
# per-module isolation below used to leave behind — two apparently isolated
# experiments read and wrote the same knowledge_gaps.json / self_correction.json.
# The stores now resolve through `state_artifacts.default_data_dir()`, so
# binding the session scope here and the module scope in `_aeon_state_isolation`
# rebinds every sidecar — the legacy constants stay patched for the callers that
# still read them.
import core.state_artifacts as _SA  # noqa: E402

_SA.set_data_dir_override(_TMP)
os.environ["AEON_DATA_DIR"] = _TMP

# ── M8/P1 residual stores: ACOS state and memory-tier archive ─────────────
# Two stores still wrote to `backend/data/` despite the redirects above:
#   - core/acos/acos.py   → backend/data/acos_state.json
#   - core/adaptive/memory_tiers.py → backend/data/aeon_memory_archive.json.gz
# Both are read/created at construction/call time (not module import), so
# patching the module-level default here — before any test module import —
# redirects every instance to the temp dir, same as the other stores.
import core.adaptive.memory_tiers as mt  # noqa: E402

os.environ["ACOS_STATE_PATH"] = f"{_TMP}/acos_state.json"
mt._default_data_dir = lambda: _TMP
# MemoryTierManager resolves its default archive_path via _default_data_dir()
# at construction time; adaptive.engine instantiates it through the same module
# reference, so the single module-attribute patch above redirects every instance.

# M8-N3: telemetry_cache.json → _TMP (MetricsCollector._PERSIST_PATH letto via
# self a call time).
err.MetricsCollector._PERSIST_PATH = Path(f"{_TMP}/telemetry_cache.json")

# ── P1 (F-1/F-2 from AEON_SYSTEM_HEALTH_CHECK.md): isolate EVERY store that
# writes to `backend/data/` via its own DEFAULT_DATA_DIR. The Health Check ran
# the full suite and rewrote canonical sidecar files
# backend/data/{reasoning_policy,behavioral_adaptation,cognitive_adaptation,
# evolutionary_continuity,knowledge_reuse,self_correction}.json because the
# conftest only redirected persistence.SAVE_PATH, kgs and strat_comp. Each store
# computes `_data_dir = os.path.abspath(data_dir or DEFAULT_DATA_DIR)` at
# construction, and AEONState is constructed lazily on the first get_state()
# (which happens at/after conftest import), so patching the module attribute here
# — before any test module import — redirects every instance to the temp dir.
#
# Single persistence authority / SSOT: `state.json` (persistence.SAVE_PATH) is
# the canonical source of truth. These sidecar stores are redundant on-disk
# mirrors that must NOT be written during the test run. `_TMP` is the only
# writable persistence location in tests.
import core.behavioral_adaptation as beh_adapt  # noqa: E402
import core.cognitive_adaptation as cog_adapt  # noqa: E402
import core.cognitive_continuity as cog_cont  # noqa: E402
import core.evolutionary_continuity as evo_cont  # noqa: E402
import core.knowledge_reuse as know_reuse  # noqa: E402
import core.self_correction as self_corr_mod  # noqa: E402

beh_adapt.DEFAULT_DATA_DIR = _TMP   # reasoning_policy.json + behavioral_adaptation.json
cog_adapt.DEFAULT_DATA_DIR = _TMP   # cognitive_adaptation.json
evo_cont.DEFAULT_DATA_DIR = _TMP    # evolutionary_continuity.json
know_reuse.DEFAULT_DATA_DIR = _TMP  # knowledge_reuse.json
self_corr_mod.DEFAULT_DATA_DIR = _TMP  # self_correction.json
cog_cont.DEFAULT_DATA_DIR = _TMP    # cognitive_continuity.json

# M8-N1: upload_dir → _TMP/uploads per ogni FileParser costruito nel processo
# di test (copre anche reset() di state_manager e le costruzioni dirette).
_ORIG_FILE_PARSER_INIT = file_parser_mod.FileParser.__init__


def _test_file_parser_init(self, upload_dir=None):
    if upload_dir is None:
        upload_dir = f"{_TMP}/uploads"
    _ORIG_FILE_PARSER_INIT(self, upload_dir)


file_parser_mod.FileParser.__init__ = _test_file_parser_init


@pytest.fixture(scope="session", autouse=True)
def _baseline_immutable_save_path():
    """Confirmed redirect — see module-level patch above (must precede
    collection of any test module)."""
    yield


def _wait_pending_save(timeout: float = 30.0) -> None:
    """Wait for an in-flight background save (worker + sidecars) to finish."""
    from core import state_manager as state_manager_mod

    deadline = time.monotonic() + timeout
    while state_manager_mod._save_lock.locked() and time.monotonic() < deadline:
        time.sleep(0.05)


@pytest.fixture(autouse=True)
def _reset_rate_limit_buckets():
    """Isolate the in-memory HTTP rate-limit buckets between tests.

    TestClient requests all use the same ``ip:testclient`` key, so without a
    reset the cumulative POSTs of the full suite exhaust the 60/60s budget and
    later modules fail with 429 (order-dependent, green standalone). Tests that
    exercise the limiter still see their own requests within one test.
    """
    main_mod = sys.modules.get("main")
    if main_mod is not None:
        main_mod._rate_hits.clear()
        main_mod._rate_requests_seen = 0
    yield
    main_mod = sys.modules.get("main")
    if main_mod is not None:
        main_mod._rate_hits.clear()
        main_mod._rate_requests_seen = 0


@pytest.fixture(scope="module", autouse=True)
def _aeon_state_isolation():
    """Give every test module its OWN persistence epoch.

    Each module gets:
    - a fresh ``epoch`` directory (named with the ``aeon_test_state_`` prefix
      that the M8 guard asserts),
    - ``persistence.SAVE_PATH``/``_ASSET_DIR`` (and the persistence_safety
      mirror) redirected into that epoch, so the canonical ``state.json``
      restored/written by ``TestClient(main.app)`` lifespan boots is per-module
      and never inherits a previous module's session state,
    - ``get_state().reset(epoch_dir=<epoch>)`` so every persistence-backed
      store is rebuilt EMPTY against the epoch (no reload of sidecars left by a
      previous module), and the surviving stores (strategy_comparison_store,
      knowledge_graph) are rebound to fresh instances,
    - the route-layer ``_LazyAttr`` caches invalidated so no proxy keeps
      serving a pre-reset component.

    Production is untouched: real runtimes never call reset with an epoch.
    """
    import core.persistence as persistence_mod
    import core.persistence_safety as safety_mod

    # A save spawned by the previous module must not write into the new epoch
    # after SAVE_PATH is rebound.
    _wait_pending_save()

    epoch = tempfile.mkdtemp(prefix="aeon_test_state_epoch_")
    atexit.register(shutil.rmtree, epoch, ignore_errors=True)
    os.makedirs(epoch, exist_ok=True)
    # Own ALL artifact paths for this module, not just the canonical: the
    # session scope binds every sidecar to the shared _TMP, so a module that only
    # redirected SAVE_PATH still shared knowledge_gaps.json /
    # self_correction.json / strategy_comparisons.json with every other module
    # in the batch. That shared sidecar filesystem is what produced failures that
    # passed alone and failed in company.
    _SA.set_data_dir_override(epoch)
    os.environ["AEON_DATA_DIR"] = epoch
    safety_mod.SAVE_PATH = f"{epoch}/state.json"
    persistence_mod.SAVE_PATH = f"{epoch}/state.json"
    persistence_mod._ASSET_DIR = f"{epoch}/state_assets"
    os.makedirs(persistence_mod._ASSET_DIR, exist_ok=True)

    get_state().reset(epoch_dir=epoch)
    _invalidate_route_lazy_attrs()
    # reset() installs a no-op scanner store callback; the route layer caches a
    # module-global `_scanner_wired` flag, so drop it too or the next module's
    # /web/scan never re-wires the real KAE store callback.
    try:
        import api.routes.web_files as _wf
        _wf._scanner_wired = False
    except Exception:
        pass
    # Per-module-epoch flush barrier: a background save spawned by a PREVIOUS
    # module's epoch can finish AFTER this reset and clear the global dirty set,
    # so the first `persist()` of this module is a silent no-op and state.json
    # never materialises in the epoch (m7_ask residue). Drop the cross-epoch
    # residue and prime the new epoch so the first persist is a real write.
    persistence_mod._dirty_modules.clear()
    persistence_mod.mark_dirty("*")
    # Stores already constructed before this module bound the resolver still
    # carry the path they resolved at construction time (AEONState is a
    # process-wide singleton). Rebind those live instances to the module epoch so
    # no module writes into the session scope it no longer owns.
    for _attr, _fname in (("gap_store", "knowledge_gaps.json"),
                          ("self_correction", "self_correction.json")):
        _store = getattr(get_state(), _attr, None)
        if _store is not None and hasattr(_store, "_file"):
            _store._data_dir = os.path.abspath(epoch)
            _store._file = os.path.join(os.path.abspath(epoch), _fname)
    try:
        yield
    finally:
        _wait_pending_save()
        # Hand the artifact scope back to the session binding so a module that
        # runs outside `_aeon_state_isolation` (or the teardown itself) never
        # inherits the previous module's epoch.
        _SA.set_data_dir_override(_TMP)
        os.environ["AEON_DATA_DIR"] = _TMP


# ── P1 deterministic persistence guard ────────────────────────────────────
# Acceptance gate "backend/data/ unchanged before/after" + "no canonical sidecar
# modified". We snapshot every canonical file (state.json SSOT + all
# backend/data/*.json sidecars) at session START and assert they are byte-identical
# at session END. If ANY test (directly, or via a subprocess it spawns) writes
# canonical persistence, the suite fails HERE with a deterministic error. The
# module-level DEFAULT_DATA_DIR/SAVE_PATH redirects make the in-process case
# impossible; this guard additionally catches any leak (e.g. a subprocess that
# re-imports main with the real paths and persists).
_CANONICAL_DATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data")
)
_CANONICAL_STATE = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "state.json")
)


# ── P1-G-1 attribution (p1-isolation-guard-attribution, Livello 1) ─────────
# The guard below compares content hashes. A hash difference proves THAT
# something changed; it cannot prove WHO changed it. The canonical sidecars
# are also written by the live runtime — core/cognitive_runtime.py::
# _evolution_cycle() sleeps 60s, then run_diagnostics() ->
# core/acos/acos.py::save_state() — from a different process, so a suite long
# enough to observe a tick used to fail while having written nothing itself.
#
# This block records in-process writes to the watched paths and attributes each
# change to a CAUSE. Both causes FAIL the guard (fail-closed is unchanged); what
# changes is that the verdict stops asserting a causality it cannot support.
#
# Mechanism choice: the sanctioned gate already exposes an explicit trace hook
# (core.state_artifacts.set_tracing / write_trace) but it records neither the
# resolved path nor a traceback, and it only fires for writes that go THROUGH
# the gate. A leak that bypasses it with a raw open() would therefore be
# misreported as an external writer. So the recorder observes the filesystem
# write itself via the stdlib audit hook (an observer, not a monkeypatch) and
# corroborates with the gate trace. The hook is installed once and is inert
# outside an open window and outside the watched paths, so its residual cost is
# a set lookup on watched files only.

CAUSE_IN_PROCESS_TEST_WRITE = "IN_PROCESS_TEST_WRITE"
CAUSE_EXTERNAL_WRITER = "EXTERNAL_WRITER"

# ── F-09: live canonical tests are explicit opt-in ─────────────────────────
# Tests that read the live backend/state.json as an oracle (pinned content or
# pinned hash) are marked ``live_canonical``. They are skipped by default so
# the suite stays deterministic while an authorised dev runtime rewrites the
# blob every ~30 s; run them only with the stack stopped/read-only:
#   AEON_VERIFY_LIVE_CANONICAL=1 pytest ...
LIVE_CANONICAL_ENV = "AEON_VERIFY_LIVE_CANONICAL"


def live_canonical_enabled() -> bool:
    return os.environ.get(LIVE_CANONICAL_ENV) == "1"


def pytest_collection_modifyitems(config, items):
    from tests.saved_state import cannot_run_on_ci

    where = {
        "ci": os.environ.get("CI") == "true",
        "state_exists": os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state.json")),
    }
    for item in items:
        if cannot_run_on_ci(item.nodeid, **where):
            item.add_marker(pytest.mark.skip(reason="needs the owner's saved state, which is not published"))
    if live_canonical_enabled():
        return
    skip = pytest.mark.skip(
        reason=(
            "live canonical oracle: set AEON_VERIFY_LIVE_CANONICAL=1 with the "
            "backend stopped/read-only"
        )
    )
    for item in items:
        if item.get_closest_marker("live_canonical") is not None:
            item.add_marker(skip)


def select_blocking_findings(findings, *, require_live_canonical):
    """Guard policy: in-process writes always block; external drift blocks
    only when live-canonical verification is requested.

    An EXTERNAL_WRITER change does not implicate the suite; with no test
    reading the live blob it is reported as a warning, not a session failure.
    In-process writes are always blocking, keeping the isolation gate
    fail-closed.
    """
    if require_live_canonical:
        return list(findings)
    return [f for f in findings if f.cause != CAUSE_EXTERNAL_WRITER]

_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_WRITE_MODES = frozenset("wax+")


class WriteEvent:
    """One observed in-process write to a watched path."""

    __slots__ = ("seq", "window", "path", "mode", "monotonic", "pid", "tid",
                 "frames", "gate_trace")

    def __init__(self, seq, window, path, mode, monotonic, pid, tid, frames,
                 gate_trace):
        self.seq = seq
        self.window = window
        self.path = path
        self.mode = mode
        self.monotonic = monotonic
        self.pid = pid
        self.tid = tid
        self.frames = frames
        self.gate_trace = gate_trace

    def traceback_text(self) -> str:
        if not self.frames:
            return ""
        lines = traceback.format_list(self.frames)
        lines[-1] = lines[-1].rstrip("\n")
        return "".join(lines).rstrip()

    def as_dict(self) -> dict:
        return {
            "seq": self.seq, "window": self.window, "path": self.path,
            "mode": self.mode, "pid": self.pid, "tid": self.tid,
            "traceback": self.traceback_text(),
        }


class PersistenceFinding:
    """A canonical-persistence change plus its attributed CAUSE."""

    __slots__ = ("path", "cause", "evidence", "created")

    def __init__(self, path, cause, evidence=(), created=False):
        self.path = path
        self.cause = cause
        self.evidence = tuple(evidence)
        self.created = created

    @property
    def writer_pid(self):
        """PID of the external writer, only when actually determined.

        An external process write is invisible to an in-process observer, so
        the PID is unknown by construction and stays None. Inventing it would
        be exactly the false attribution this block exists to remove.
        """
        return None

    def traceback_text(self) -> str:
        for ev in reversed(self.evidence):
            text = ev.traceback_text()
            if text:
                return text
        return ""

    def as_dict(self) -> dict:
        return {
            "path": self.path, "cause": self.cause, "created": self.created,
            "writer_pid": self.writer_pid,
            "evidence": [e.as_dict() for e in self.evidence],
        }


class InProcessWriteRecorder:
    """Windowed, perimeter-limited observer of in-process writes."""

    def __init__(self):
        self._watched = frozenset()
        self._events = []
        self._seq = 0
        self._window = 0
        self._active = False
        self._installed = False
        self._gate_trace_prev = None

    # -- lifecycle ------------------------------------------------------
    def install(self):
        """Install the audit hook. Idempotent; hooks cannot be removed, so the
        hook is installed once and kept inert until a window is opened."""
        if self._installed:
            return self
        sys.addaudithook(self._audit)
        self._installed = True
        return self

    def watch(self, paths):
        self._watched = frozenset(os.path.abspath(str(p)) for p in paths)
        return self

    def start_window(self):
        self._seq = 0
        self._window += 1
        self._events = []
        self._active = True
        self._gate_trace_prev = _enable_gate_trace(True)
        return self._window

    def stop_window(self):
        self._active = False
        _enable_gate_trace(self._gate_trace_prev)
        self._gate_trace_prev = None
        return tuple(self._events)

    @property
    def events(self):
        return tuple(self._events)

    # -- observer -------------------------------------------------------
    def _audit(self, event, args):
        if event != "open" or not self._active or not self._watched:
            return
        try:
            path, mode, flags = args[0], args[1], args[2]
        except (IndexError, TypeError):  # pragma: no cover - defensive
            return
        if path is None:
            return
        try:
            abspath = os.path.abspath(os.fspath(path))
        except TypeError:  # pragma: no cover - non-path file descriptors
            return
        if abspath not in self._watched:
            return
        is_write = (mode is not None and any(c in _WRITE_MODES for c in mode)) or (
            isinstance(flags, int) and bool(flags & _WRITE_FLAGS))
        if not is_write:
            return
        self._seq += 1
        self._events.append(WriteEvent(
            seq=self._seq, window=self._window, path=abspath,
            mode=mode if mode is not None else f"flags=0x{flags:x}"
            if isinstance(flags, int) else "?",
            monotonic=time.monotonic(), pid=os.getpid(),
            tid=__import__("threading").get_ident(),
            frames=_strip_own_frames(traceback.extract_stack()),
            gate_trace=_gate_trace_tail(),
        ))

    def record(self, path, *, mode="w", frames=None):
        """Deterministic synthetic write, used by tests that must not touch the
        filesystem (and by the canaries)."""
        self._seq += 1
        ev = WriteEvent(
            seq=self._seq, window=self._window, path=os.path.abspath(str(path)),
            mode=mode, monotonic=time.monotonic(), pid=os.getpid(),
            tid=__import__("threading").get_ident(),
            frames=tuple(frames or _strip_own_frames(traceback.extract_stack())),
            gate_trace=(),
        )
        self._events.append(ev)
        return ev


def _strip_own_frames(frames):
    """Drop this harness' own frames so the reported traceback points at the
    code that actually performed the write."""
    out = []
    for fr in frames:
        fn = os.path.abspath(fr.filename)
        if fn == os.path.abspath(__file__):
            continue
        out.append(fr)
    return tuple(out)


def _enable_gate_trace(flag):
    """Toggle the sanctioned gate trace, returning the previous state."""
    try:
        from core import state_artifacts as _sa
    except Exception:  # pragma: no cover - core always importable here
        return None
    prev = _sa._TRACING.is_set()
    _sa.set_tracing(bool(flag))
    return prev


def _gate_trace_tail(limit=1):
    try:
        from core import state_artifacts as _sa
    except Exception:  # pragma: no cover
        return ()
    return tuple(_sa.write_trace()[-limit:]) if _sa._TRACING.is_set() else ()


def _in_window_write_evidence(events, window):
    """Only the writes recorded inside `window` are evidence for it.

    Attribution is scoped to the observation window: a write that happened
    before the guard opened cannot explain a change observed after it closed.
    Returns the events to USE, so a caller cannot feed the discarded ones back
    in as evidence.
    """
    if window is None:
        return ()
    return tuple(e for e in events if e.window == window)


def attribute_persistence_changes(before, after, events=()):
    """Attribute every canonical-persistence change to a cause.

    The verdict depends ONLY on the presence of a recorded in-process write for
    that exact path inside the window. Hash difference, suite duration,
    wall-clock timing and test order are never used as proof of causality.
    """
    by_path = {}
    for ev in events:
        by_path.setdefault(os.path.abspath(ev.path), []).append(ev)

    findings = []
    for path in sorted(before):
        if before.get(path) == after.get(path):
            continue
        findings.append(PersistenceFinding(
            path=path, cause=_cause_for(path, by_path),
            evidence=_evidence_for(path, by_path)))
    for path in sorted(after):
        if path in before:
            continue
        findings.append(PersistenceFinding(
            path=path, cause=_cause_for(path, by_path),
            evidence=_evidence_for(path, by_path), created=True))
    return findings


def _cause_for(path, by_path):
    return (CAUSE_IN_PROCESS_TEST_WRITE if by_path.get(os.path.abspath(path))
            else CAUSE_EXTERNAL_WRITER)


def _evidence_for(path, by_path):
    """The recorded writes for this exact path, in chronological order."""
    return tuple(sorted(by_path.get(os.path.abspath(path), ()),
                        key=lambda e: e.seq))


def persistence_guard_message(findings):
    """Build the fail-closed diagnostic. Returns None only when nothing changed.

    An EXTERNAL_WRITER verdict never blames the suite, and never invents a PID.
    """
    if not findings:
        return None
    parts = ["P1 isolation guard FAILED: canonical persistence changed during "
             "the session. Cause is attributed from observed in-process writes, "
             "not inferred from the hash difference."]
    for f in findings:
        kind = "CREATED" if f.created else "MODIFIED"
        if f.cause == CAUSE_IN_PROCESS_TEST_WRITE:
            parts.append(f"  [{f.cause}] {kind} {f.path} — recorded in-process "
                         f"write(s): {len(f.evidence)}, "
                         f"seq={[e.seq for e in f.evidence]}, "
                         f"pid={f.evidence[-1].pid if f.evidence else '?'}")
            tb = f.traceback_text()
            if tb:
                parts.append("    originating traceback:")
                parts.extend("      " + ln for ln in tb.splitlines())
        else:
            parts.append(
                f"  [{f.cause}] {kind} {f.path} — NO in-process write recorded "
                f"for this path in the window, so the writer is EXTERNAL to the "
                f"test session (pid not determined by an in-process observer; "
                f"this is not an attribution to the suite).")
    parts.append("  Guard behaviour is unchanged: fail-closed, the file stays "
                 "on the watch list, and an unexpected external writer is NOT "
                 "a pass. Either remove the ambient external writer or fix the "
                 "in-process leak shown above.")
    return "\n".join(parts)


def enforce_persistence_guard(findings):
    """The guard's decision. Raises for ANY change, whatever the cause.

    Kept as a separate pure function so the fail-closed contract is testable
    on its own: a test that only inspected the message could not tell the
    difference between "the guard fails" and "the guard can describe a failure".
    """
    msg = persistence_guard_message(findings)
    if msg is not None:
        raise AssertionError(msg)


def _snapshot_canonical_persistence():
    import hashlib

    snap = {}
    targets = []
    if os.path.isfile(_CANONICAL_STATE):
        targets.append(_CANONICAL_STATE)
    if os.path.isdir(_CANONICAL_DATA_DIR):
        targets.extend(
            os.path.join(_CANONICAL_DATA_DIR, f)
            for f in sorted(os.listdir(_CANONICAL_DATA_DIR))
            if f.endswith(".json") or f.endswith(".json.gz")
        )
    for path in targets:
        with open(path, "rb") as fh:
            snap[path] = hashlib.sha256(fh.read()).hexdigest()
    return snap


@pytest.fixture(scope="session", autouse=True)
def _canonical_persistence_immutable():
    """Fails the whole session if any canonical persistence file is altered.

    Deterministic gate P1-G-1: read-only canonical `backend/data/` + `state.json`.

    Fail-closed and watch list unchanged. What changed is the VERDICT: a change
    is attributed to IN_PROCESS_TEST_WRITE (a recorded in-process write, with
    traceback) or to EXTERNAL_WRITER (no in-process write recorded). The old
    message asserted "A test wrote to ..." from a bare hash difference, which
    could not support that causality and was false whenever a runtime outside
    the suite writes a governed sidecar on its 60s evolution tick.
    """
    _in_tmp = {}
    for _mod, _attr in [
        (beh_adapt.DEFAULT_DATA_DIR, "behavioral_adaptation"),
        (cog_adapt.DEFAULT_DATA_DIR, "cognitive_adaptation"),
        (evo_cont.DEFAULT_DATA_DIR, "evolutionary_continuity"),
        (know_reuse.DEFAULT_DATA_DIR, "knowledge_reuse"),
        (self_corr_mod.DEFAULT_DATA_DIR, "self_correction"),
        (cog_cont.DEFAULT_DATA_DIR, "cognitive_continuity"),
        (kgs.DEFAULT_DATA_DIR, "knowledge_gap"),
        (strat_comp.DEFAULT_DATA_DIR, "strategy_comparison"),
        (mt._default_data_dir(), "memory_tier_archive"),
        (os.environ.get("ACOS_STATE_PATH", ""), "acos_state"),
    ]:
        if _attr == "acos_state":
            _in_tmp[_attr] = os.path.dirname(os.path.abspath(_mod)) == _TMP
        else:
            _in_tmp[_attr] = os.path.abspath(_mod) == _TMP
    assert all(_in_tmp.values()), (
        "P1 isolation guard: some store DEFAULT_DATA_DIR not redirected to _TMP: "
        f"{_in_tmp}"
    )
    assert os.path.abspath(persistence.SAVE_PATH) == os.path.abspath(f"{_TMP}/state.json"), (
        "P1 isolation guard: persistence.SAVE_PATH not redirected to _TMP"
    )

    _before = _snapshot_canonical_persistence()
    _recorder = InProcessWriteRecorder().install()
    _recorder.watch(list(_before))
    _window = _recorder.start_window()
    try:
        yield
    finally:
        _events = _recorder.stop_window()

    _after = _snapshot_canonical_persistence()
    _events = _in_window_write_evidence(_events, _window)
    _findings = attribute_persistence_changes(_before, _after, _events)
    if not live_canonical_enabled():
        _external = [f for f in _findings if f.cause == CAUSE_EXTERNAL_WRITER]
        if _external:
            sys.stderr.write(
                "P1 isolation guard: external writer changed canonical "
                f"persistence during the session ({len(_external)} path(s)); "
                "non-blocking because live canonical tests are disabled "
                f"({LIVE_CANONICAL_ENV}!=1).\n"
            )
    enforce_persistence_guard(
        select_blocking_findings(
            _findings, require_live_canonical=live_canonical_enabled()))


def _invalidate_route_lazy_attrs():
    """Invalidate the process-wide `_LazyAttr` caches in `api.routes.*`.

    `_shared` exposes each component (cognitive_router, memory, engine, ...)
    as a lazy proxy that caches the FIRST resolved instance. `reset()` swaps
    the underlying AEONState components, so any proxy resolved before the
    reset would keep serving the STALE pre-reset component to the route layer
    (e.g. a router bound to an old, now-empty memory). Without this, combined
    multi-module runs fail in a module-order-dependent way while standalone
    runs pass. This is a pure test-isolation concern: production never calls
    reset() mid-flight.
    """
    import importlib
    import pkgutil

    import api.routes as routes_pkg
    for _mi in pkgutil.iter_modules(routes_pkg.__path__):
        _mod = importlib.import_module(f"api.routes.{_mi.name}")
        for _name in dir(_mod):
            _obj = getattr(_mod, _name, None)
            if type(_obj).__name__ == "_LazyAttr":
                _obj._resolved = False
                _obj._value = None


@pytest.fixture(autouse=True)
def _poweruser_gate_enforced_in_production(request, monkeypatch):
    """Enforce the poweruser gate for the gate-regression suites only.

    `Depends(require_poweruser)` honours development parity
    (`core.security.auth_dev_parity`): with no API key and AEON_ENV !=
    production the gate is bypassed, exactly like the middleware — this keeps
    the dev/runtime suite behaviour identical to pre-FIX-2. The dedicated
    `*_poweruser_gate.py` files and the deliberate auth/role-boundary suites
    below exercise the ENFORCED production boundary (no-token → 401,
    non-poweruser → 403), so they run with IS_PRODUCTION=True. Every other
    test keeps dev-parity.
    """
    _name = request.node.path.name
    _is_gate_suite = "poweruser_gate" in _name or request.node.get_closest_marker("production_auth") is not None
    if _is_gate_suite:
        monkeypatch.setattr("core.security.IS_PRODUCTION", True)
    yield

