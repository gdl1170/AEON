"""Ordered shutdown for AEON.

Stops, in order: perception (external acquisition), DCF engine, ACCF
engines, CognitiveRuntime, thread-pool executors, pending AEON asyncio
tasks, loky/joblib reusable workers and tqdm's multiprocessing write lock,
then verifies that no residual AEON tasks, threads or processes remain.

Only tasks explicitly owned by AEON (created with a name starting with
``aeon:``) are cancelled: cancelling arbitrary tasks on the loop would
take down the server's own task (uvicorn's serve loop) and corrupt the
shutdown itself.

The tqdm lock is the source of the classic shutdown warning::

    resource_tracker: There appear to be 1 leaked semaphore objects to
    clean up at shutdown: {'/loky-<pid>-<random>'}

tqdm creates a ``multiprocessing.RLock`` (class attribute) the first time
a progress bar is rendered (e.g. transformer model loading). joblib's loky
backend monkey-patches ``multiprocessing.synchronize.SemLock._make_name``,
so that lock is registered with the resource tracker under a ``/loky-*``
name and, being held by the class forever, is never unregistered at exit.
``close_tqdm_mp_lock()`` unregisters it explicitly and releases the
reference so the interpreter exits without the warning.
"""
from __future__ import annotations

import asyncio
import importlib
import logging
import multiprocessing
import threading
from typing import Any, Dict, List

log = logging.getLogger("aeon.shutdown")

# Module-level executors held by the app (imported lazily at shutdown to
# avoid import cycles at boot).
_EXECUTOR_MODULES: List[str] = [
    ("core.cognitive_engine", "_EMBED_POOL"),
    ("api.routes.ask", "_ask_executor"),
    ("api.routes", "_ask_executor"),
    ("api._routes_legacy", "_ask_executor"),
]

# asyncio tasks owned by AEON carry this name prefix, so shutdown cancels
# only our own background work and never third-party/server tasks.
AEON_TASK_PREFIX = "aeon:"


def _is_aeon_task(task: asyncio.Task) -> bool:
    return task.get_name().startswith(AEON_TASK_PREFIX)


# ── executors ────────────────────────────────────────────────────────────────

def close_executors(state: Any = None) -> Dict[str, Any]:
    """Shut down every known thread-pool executor."""
    closed: List[str] = []
    for mod_name, attr in _EXECUTOR_MODULES:
        try:
            mod = importlib.import_module(mod_name)
            pool = getattr(mod, attr, None)
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)
                setattr(mod, attr, None)
                closed.append(f"{mod_name}.{attr}")
        except Exception:
            log.debug("shutdown: close %s.%s failed", mod_name, attr, exc_info=True)

    gs = state
    if gs is None:
        try:
            mod = importlib.import_module("core.state_manager")
            gs = mod.get_state()
        except Exception:
            gs = None
    if gs is not None:
        scheduler = getattr(gs, "scheduler", None)
        if scheduler is not None:
            executor = getattr(scheduler, "_executor", None)
            if executor is not None:
                try:
                    executor.shutdown(wait=False, cancel_futures=True)
                    closed.append("state.scheduler._executor")
                except Exception:
                    log.debug("shutdown: scheduler executor failed", exc_info=True)
            worker_pool = getattr(scheduler, "_worker_pool", None)
            if worker_pool is not None and hasattr(worker_pool, "shutdown"):
                try:
                    worker_pool.shutdown()
                    closed.append("state.scheduler._worker_pool")
                except Exception:
                    log.debug("shutdown: worker pool failed", exc_info=True)
        acos = getattr(gs, "acos", None)
        adaptive = getattr(acos, "adaptive", None) if acos is not None else None
        engine = getattr(adaptive, "engine", None)
        scheduler = getattr(engine, "scheduler", None)
        if scheduler is not None and hasattr(scheduler, "shutdown"):
            try:
                scheduler.shutdown()
                closed.append("acos.adaptive.engine.scheduler")
            except Exception:
                log.debug("shutdown: adaptive scheduler failed", exc_info=True)
    return {"closed": closed}


# ── tqdm / loky semaphore leak ───────────────────────────────────────────────

def close_tqdm_mp_lock() -> bool:
    """Unregister tqdm's multiprocessing write lock from the resource tracker."""
    try:
        from tqdm.std import TqdmDefaultWriteLock
    except Exception:
        return False
    return _close_lock_object(TqdmDefaultWriteLock)


def _close_lock_object(lock_holder: Any) -> bool:
    """Unregister the lock held on ``lock_holder.mp_lock``.

    ``lock_holder`` exposes a class attribute ``mp_lock`` (a
    ``multiprocessing.RLock``). The name is removed from the resource
    tracker so no leaked-semaphore warning is emitted at interpreter exit,
    and the attribute is nulled so the lock becomes collectable and its own
    finalizer can unlink the semaphore name.
    """
    lock = getattr(lock_holder, "mp_lock", None)
    if lock is None:
        return False
    try:
        name = lock._semlock.name
        if name:
            from multiprocessing import resource_tracker

            resource_tracker.unregister(name, "semaphore")
        lock_holder.mp_lock = None
        return True
    except Exception:
        log.debug("shutdown: tqdm mp_lock cleanup failed", exc_info=True)
        return False


# ── loky reusable workers ────────────────────────────────────────────────────

def shutdown_loky() -> bool:
    """Shut down the loky reusable executor if a pool is actually running."""
    try:
        from joblib.externals.loky.backend import reusable_executor
    except Exception:
        return False
    executor = getattr(reusable_executor, "_executor", None)
    if executor is None or not getattr(executor, "_running", False):
        return False
    try:
        executor.shutdown(wait=True, kill_workers=True)
        return True
    except Exception:
        log.debug("shutdown: loky executor shutdown failed", exc_info=True)
        return False


# ── asyncio tasks ────────────────────────────────────────────────────────────

def pending_tasks() -> List[asyncio.Task]:
    """AEON-owned asyncio tasks still running (server tasks excluded)."""
    return [t for t in asyncio.all_tasks() if _is_aeon_task(t) and not t.done()]


def cancel_pending_tasks() -> List[asyncio.Task]:
    """Cancel every pending AEON-owned asyncio task."""
    pending = pending_tasks()
    for task in pending:
        task.cancel()
    return pending


# ── residual verification ────────────────────────────────────────────────────

def verify_no_residuals() -> Dict[str, Any]:
    """Report any leftover processes, threads or AEON asyncio tasks."""
    return {
        "active_processes": [p.name for p in multiprocessing.active_children()],
        "thread_count": threading.active_count(),
        "pending_tasks": len(pending_tasks()),
    }


# ── ordered shutdown ─────────────────────────────────────────────────────────

async def ordered_shutdown(state: Any = None, perception: Any = None) -> Dict[str, Any]:
    """Perform the full ordered shutdown and report the result.

    Steps, in order:
      1. perception (external acquisition loop)
      2. DCF engine (if running)
      3. ACCF engines
      4. CognitiveRuntime (internal life cycle)
      5. thread-pool executors
      6. pending AEON asyncio tasks (cancelled and awaited)
      7. loky reusable workers
      8. tqdm multiprocessing lock (loky semaphore leak)
      9. residual verification
    """
    report: Dict[str, Any] = {}

    gs = state
    if gs is None:
        try:
            mod = importlib.import_module("core.state_manager")
            gs = mod.get_state()
        except Exception:
            gs = None

    if perception is not None:
        try:
            await perception.stop()
            report["perception"] = "stopped"
        except Exception as exc:
            report["perception"] = f"error: {exc}"

    try:
        mod = importlib.import_module("api.routes.dcf")
        engine = getattr(mod, "_engine", None)
        if engine is not None and getattr(engine, "_running", False):
            await engine.stop()
            engine.save_state()
            report["dcf"] = "stopped"
    except Exception as exc:
        report["dcf"] = f"error: {exc}"

    if gs is not None:
        accf_stopped = 0
        for attr in ("accf_thinking", "accf_telling"):
            engine = getattr(gs, attr, None)
            if engine is not None and hasattr(engine, "stop"):
                try:
                    await engine.stop()
                    accf_stopped += 1
                except Exception:
                    log.debug("shutdown: accf %s stop failed", attr, exc_info=True)
        report["accf"] = f"stopped {accf_stopped}"

        runtime = getattr(gs, "runtime", None)
        if runtime is not None:
            try:
                await runtime.stop()
                report["runtime"] = "stopped"
            except Exception as exc:
                report["runtime"] = f"error: {exc}"
    else:
        report["accf"] = "skipped (no state)"
        report["runtime"] = "skipped (no state)"

    report["executors"] = close_executors(state=gs)

    pending = cancel_pending_tasks()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    report["cancelled_tasks"] = len(pending)

    report["loky_shutdown"] = shutdown_loky()
    report["tqdm_lock_closed"] = close_tqdm_mp_lock()
    report["residuals"] = verify_no_residuals()

    if gs is not None:
        observatory = getattr(gs, "observatory", None)
        if observatory is not None and hasattr(observatory, "record_shutdown_complete"):
            try:
                shutdown_status = "ok"
                for value in report.values():
                    if isinstance(value, str) and value.startswith("error"):
                        shutdown_status = "degraded"
                observatory.record_shutdown_complete(
                    status=shutdown_status,
                    **report,
                )
            except Exception:
                log.debug("shutdown: observatory event failed", exc_info=True)
    return report
