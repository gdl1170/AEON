"""Thread-safe fan-out of SSE messages to asyncio.Queue clients.

EventBus bridges run synchronously in whichever thread published the event
(async request handlers or ThreadPoolExecutor workers). ``asyncio.Queue`` is
not thread-safe, so every ``put_nowait`` is marshalled onto the owning event
loop via ``loop.call_soon_threadsafe``.
"""
from __future__ import annotations

import asyncio
from typing import Dict

_loop: asyncio.AbstractEventLoop | None = None


def bind_loop() -> None:
    """Capture the running event loop (call from SSE stream generators)."""
    global _loop
    try:
        _loop = asyncio.get_running_loop()
    except RuntimeError:
        pass


def get_loop() -> asyncio.AbstractEventLoop | None:
    global _loop
    if _loop is None or _loop.is_closed():
        bind_loop()
    return _loop


def fanout(queues: Dict[str, asyncio.Queue], msg: str) -> None:
    """Enqueue ``msg`` to every non-full queue, dropping full clients.

    Safe to call from any thread (EventBus bridges may run in workers).
    When no event loop is bound or running (e.g. unit tests draining the
    queue synchronously), the put runs in the calling thread directly.
    """
    loop = get_loop()
    if loop is not None and loop.is_running():
        loop.call_soon_threadsafe(_do_fanout, queues, msg)
    else:
        _do_fanout(queues, msg)


def _do_fanout(queues: Dict[str, asyncio.Queue], msg: str) -> None:
    dead: list[str] = []
    for cid, queue in list(queues.items()):
        try:
            queue.put_nowait(msg)
        except asyncio.QueueFull:
            dead.append(cid)
    for cid in dead:
        queues.pop(cid, None)
