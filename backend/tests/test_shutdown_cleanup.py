"""Ordered shutdown and resource-cleanup tests.

Invariants verified here:
  1. close_executors() shuts down every registered thread-pool executor
     (module-level pools and pools held by the state object).
  2. The tqdm / loky semaphore leak is fixed: a lock registered with the
     resource tracker under a /loky-* name is unregistered, and a process
     that performs the cleanup exits WITHOUT the "leaked semaphore objects"
     warning (verified end-to-end in a subprocess).
  3. cancel_pending_tasks() cancels background asyncio tasks.
  4. ordered_shutdown() performs the steps in order and returns a report.
  5. verify_no_residuals() reports leftover processes/threads/tasks.
"""
import asyncio
import subprocess
import sys
import textwrap
import types
from pathlib import Path

import pytest

from core import shutdown

BACKEND_ROOT = Path(__file__).resolve().parent.parent


# ── helpers ──────────────────────────────────────────────────────────────────

def _run_subprocess(source: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True, text=True, cwd=str(BACKEND_ROOT), timeout=60,
    )


_LEAK_SCRIPT = textwrap.dedent("""
    import joblib.externals.loky.backend  # patches SemLock._make_name
    from multiprocessing import RLock
    from multiprocessing import resource_tracker as rt

    class Holder:
        mp_lock = RLock()

    assert Holder.mp_lock._semlock.name.startswith('/loky-'), Holder.mp_lock._semlock.name
    print('leaked lock:', Holder.mp_lock._semlock.name)
    # EOF on the tracker pipe forces the shutdown warning deterministically.
    rt._resource_tracker._stop(use_blocking_lock=False)
""")

_CLEAN_SCRIPT = textwrap.dedent("""
    import sys
    sys.path.insert(0, '.')
    import joblib.externals.loky.backend  # patches SemLock._make_name
    from multiprocessing import RLock
    from multiprocessing import resource_tracker as rt

    from core.shutdown import _close_lock_object

    class Holder:
        mp_lock = RLock()

    name = Holder.mp_lock._semlock.name
    assert name.startswith('/loky-'), name
    assert _close_lock_object(Holder) is True
    assert Holder.mp_lock is None
    print('cleaned lock:', name)
    rt._resource_tracker._stop(use_blocking_lock=False)
""")


# ── tqdm / loky semaphore leak ───────────────────────────────────────────────

def test_loky_semaphore_leak_reproduced_in_subprocess():
    result = _run_subprocess(_LEAK_SCRIPT)
    assert "leaked lock:" in result.stdout
    assert "leaked semaphore" in result.stderr


def test_close_lock_object_prevents_leaked_semaphore_warning():
    result = _run_subprocess(_CLEAN_SCRIPT)
    assert "cleaned lock:" in result.stdout
    assert "leaked semaphore" not in result.stderr
    assert "Exception ignored" not in result.stderr


def test_close_lock_object_noop_without_lock():
    class Holder:
        pass
    assert shutdown._close_lock_object(Holder) is False


# ── executors ────────────────────────────────────────────────────────────────

def test_close_executors_shuts_down_module_pools(monkeypatch):
    class FakePool:
        def __init__(self):
            self.closed = False

        def shutdown(self, wait=False, cancel_futures=False):
            self.closed = True

    pool = FakePool()
    fake_mod = types.ModuleType("fake.mod")
    fake_mod._POOL = pool

    def fake_import(name):
        if name == "fake.mod":
            return fake_mod
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(shutdown, "_EXECUTOR_MODULES", [("fake.mod", "_POOL")])
    monkeypatch.setattr(shutdown.importlib, "import_module", fake_import)

    report = shutdown.close_executors(state=None)

    assert pool.closed is True
    assert fake_mod._POOL is None
    assert report["closed"] == ["fake.mod._POOL"]


def test_close_executors_shuts_down_state_pools():
    class FakeExec:
        def __init__(self):
            self.closed = False

        def shutdown(self, wait=False, cancel_futures=False):
            self.closed = True

    class FakeScheduler:
        def __init__(self):
            self._executor = FakeExec()
            self._worker_pool = FakeExec()

    class FakeAdaptiveScheduler:
        def __init__(self):
            self.closed = False

        def shutdown(self):
            self.closed = True

    class FakeEngine:
        def __init__(self):
            self.scheduler = FakeAdaptiveScheduler()

    class FakeAdaptive:
        def __init__(self):
            self.engine = FakeEngine()

    class FakeAcos:
        def __init__(self):
            self.adaptive = FakeAdaptive()

    class FakeState:
        def __init__(self):
            self.scheduler = FakeScheduler()
            self.acos = FakeAcos()

    report = shutdown.close_executors(state=FakeState())

    assert "state.scheduler._executor" in report["closed"]
    assert "state.scheduler._worker_pool" in report["closed"]
    assert "acos.adaptive.engine.scheduler" in report["closed"]


def test_close_executors_survives_missing_pools():
    class FakeState:
        pass
    report = shutdown.close_executors(state=FakeState())
    assert isinstance(report["closed"], list)


# ── asyncio tasks ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_pending_tasks_only_aeon_tasks():
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def background():
        started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    aeon_task = asyncio.create_task(background(), name="aeon:test_background")
    foreign_task = asyncio.create_task(background())
    await started.wait()
    await asyncio.sleep(0.05)

    pending = shutdown.cancel_pending_tasks()

    assert aeon_task in pending
    assert foreign_task not in pending
    assert not foreign_task.cancelled()
    await asyncio.wait_for(cancelled.wait(), 2)
    assert aeon_task.cancelled()

    foreign_task.cancel()
    await asyncio.gather(foreign_task, return_exceptions=True)


@pytest.mark.asyncio
async def test_pending_tasks_lists_only_aeon_tasks():
    async def probe():
        return shutdown.pending_tasks()

    async def background():
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            raise

    aeon_task = asyncio.create_task(background(), name="aeon:test_probe")
    foreign_task = asyncio.create_task(background())
    await asyncio.sleep(0.05)

    pending = await probe()

    assert aeon_task in pending
    assert foreign_task not in pending

    aeon_task.cancel()
    foreign_task.cancel()
    await asyncio.gather(aeon_task, foreign_task, return_exceptions=True)


# ── residuals ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_verify_no_residuals_structure():
    report = shutdown.verify_no_residuals()
    assert isinstance(report["active_processes"], list)
    assert isinstance(report["thread_count"], int)
    assert isinstance(report["pending_tasks"], int)
    assert report["pending_tasks"] == len(shutdown.pending_tasks())


# ── ordered shutdown ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ordered_shutdown_sequence(monkeypatch):
    calls = []

    class FakePerception:
        async def stop(self):
            calls.append("perception")

    class FakeRuntime:
        async def stop(self):
            calls.append("runtime")

    class FakeAccf:
        async def stop(self):
            calls.append("accf")

    class FakeDcfEngine:
        _running = True

        async def stop(self):
            calls.append("dcf_stop")

        def save_state(self):
            calls.append("dcf_save")

    class FakeState:
        runtime = FakeRuntime()
        accf_thinking = FakeAccf()
        accf_telling = FakeAccf()

    fake_dcf = types.ModuleType("api.routes.dcf")
    fake_dcf._engine = FakeDcfEngine()
    fake_sm = types.ModuleType("core.state_manager")
    fake_sm.get_state = lambda: FakeState()
    real_import = shutdown.importlib.import_module

    def fake_import(name):
        if name == "api.routes.dcf":
            return fake_dcf
        if name == "core.state_manager":
            return fake_sm
        return real_import(name)

    monkeypatch.setattr(shutdown, "_EXECUTOR_MODULES", [])
    monkeypatch.setattr(shutdown.importlib, "import_module", fake_import)

    report = await shutdown.ordered_shutdown(perception=FakePerception())

    assert calls.index("perception") < calls.index("dcf_stop")
    assert calls.index("dcf_stop") < calls.index("dcf_save")
    assert calls.index("dcf_save") < calls.index("accf")
    assert calls.index("accf") < calls.index("runtime")
    assert report["perception"] == "stopped"
    assert report["dcf"] == "stopped"
    assert report["runtime"] == "stopped"
    assert "executors" in report
    assert isinstance(report["cancelled_tasks"], int)
    assert "loky_shutdown" in report
    assert "tqdm_lock_closed" in report
    assert "residuals" in report


@pytest.mark.asyncio
async def test_ordered_shutdown_survives_minimal_state(monkeypatch):
    class FakePerception:
        async def stop(self):
            pass

    def fake_import(name):
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(shutdown, "_EXECUTOR_MODULES", [])
    monkeypatch.setattr(shutdown.importlib, "import_module", fake_import)

    report = await shutdown.ordered_shutdown(state=None, perception=FakePerception())

    assert report["perception"] == "stopped"
    assert report["accf"] == "skipped (no state)"
    assert report["runtime"] == "skipped (no state)"
