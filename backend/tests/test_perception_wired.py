"""The perception manager runs the background scan loop and health sees it.

Probe 2026-11-07: /health reported perception "degraded: perception manager
not available" on every boot. PerceptionManager was never created; main.py
ran a duplicate copy of its loop instead.
"""
import asyncio

from fastapi.testclient import TestClient

import main
from core.perception import PerceptionManager


def test_health_reports_the_running_perception_loop():
    with TestClient(main.app) as c:
        perception = c.get("/health").json()["components"]["perception"]
        assert perception["status"] == "healthy"
        assert perception["running"] is True
        assert main.gs.perception.is_running()
    assert not main.gs.perception.is_running()


class _Schedule:
    active = True
    interval_seconds = 3600
    next_scan = 1e18


class _Scanner:
    def __init__(self):
        self.schedule = _Schedule()
        self.stopped = False

    def stop_schedule(self):
        self.stopped = True
        self.schedule.active = False


def test_cancel_loop_keeps_the_restored_schedule():
    scanner = _Scanner()
    m = PerceptionManager(scanner_provider=lambda: scanner, loop_interval=1.0, autostart=False)

    async def run():
        await m.start()
        await asyncio.sleep(0)
        await m.cancel_loop()

    asyncio.run(run())
    assert not m.is_running()
    assert scanner.stopped is False and scanner.schedule.active is True


def test_the_inv15_entry_point_is_the_manager_loop():
    import inspect
    assert "_perception_manager()._scan_loop()" in inspect.getsource(main.scheduled_scan_loop)
