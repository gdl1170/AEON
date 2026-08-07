"""PerceptionManager lifecycle tests.

Invariants verified here:
  1. BOOT is independent from PERCEPTION: with AEON_PERCEPTION_AUTOSTART
     unset/false the manager never starts the scan loop by itself.
  2. start()/stop()/status() control the perception loop explicitly.
  3. stop() deactivates the scanner schedule and leaves no running task.
  4. The scanner is resolved lazily through the provider (survives resets).
  5. start()/stop() emit PERCEPTION_STARTED/PERCEPTION_STOPPED events.
"""
import asyncio

import pytest

from core.perception import PerceptionManager, _autostart_enabled


class FakeSchedule:
    def __init__(self, active=False):
        self.active = active
        self.interval_seconds = 0
        self.next_scan = 0.0
        self.last_scan = 0.0
        self.total_scans = 0
        self.countries = ["IT"]
        self.queries = ["test"]
        self.custom_urls = []


class FakeScanner:
    def __init__(self):
        self.schedule = FakeSchedule()
        self.scan_history = []
        self.custom_urls = []
        self._scan_offset = 0
        self.schedule_stopped = False

    def stop_schedule(self):
        self.schedule_stopped = True
        self.schedule.active = False

    async def scan(self, **kwargs):
        self.scan_history.append(kwargs)

    async def scan_custom_urls(self, country="US", urls=None):
        return []


class FakeObservatory:
    def __init__(self):
        self.events = []

    def record_event(self, **kwargs):
        self.events.append(kwargs)


@pytest.mark.asyncio
async def test_default_autostart_disabled():
    manager = PerceptionManager(
        scanner_provider=lambda: FakeScanner(), autostart=False
    )
    assert manager.is_running() is False
    assert manager.status()["running"] is False
    assert manager.status()["autostart"] is False


@pytest.mark.asyncio
async def test_start_runs_loop_and_status_reflects_it():
    manager = PerceptionManager(
        scanner_provider=lambda: FakeScanner(), autostart=False,
        loop_interval=0.5,
    )
    await manager.start()
    assert manager.is_running() is True
    status = manager.status()
    assert status["running"] is True
    assert status["total_scans"] == 0

    await manager.stop()
    assert manager.is_running() is False


@pytest.mark.asyncio
async def test_stop_deactivates_schedule_and_cleans_task():
    scanner = FakeScanner()
    scanner.schedule.active = True
    scanner.schedule.interval_seconds = 120
    manager = PerceptionManager(
        scanner_provider=lambda: scanner, autostart=False,
        loop_interval=0.5,
    )
    await manager.start()
    assert manager.is_running() is True

    await manager.stop()

    assert manager.is_running() is False
    assert scanner.schedule_stopped is True
    assert scanner.schedule.active is False
    # No zombie task: stop() awaited it.
    pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    assert not any(t.get_name() == "perception-scan-loop" for t in pending)


@pytest.mark.asyncio
async def test_stop_without_start_is_noop():
    manager = PerceptionManager(
        scanner_provider=lambda: FakeScanner(), autostart=False
    )
    await manager.stop()
    assert manager.is_running() is False
    assert manager.status()["running"] is False


@pytest.mark.asyncio
async def test_scanner_resolved_lazily_through_provider():
    first = FakeScanner()
    second = FakeScanner()
    holder = {"scanner": first}
    manager = PerceptionManager(
        scanner_provider=lambda: holder["scanner"], autostart=False,
        loop_interval=0.5,
    )

    holder["scanner"] = second
    status = manager.status()
    assert status["custom_urls"] == second.custom_urls


def test_autostart_env_parsing(monkeypatch):
    for value, expected in {
        "true": True, "TRUE": True, "1": True, "yes": True, "on": True,
        "false": False, "0": False, "no": False, "": False,
    }.items():
        monkeypatch.setenv("AEON_PERCEPTION_AUTOSTART", value)
        assert _autostart_enabled() is expected


def test_autostart_defaults_to_false(monkeypatch):
    monkeypatch.delenv("AEON_PERCEPTION_AUTOSTART", raising=False)
    assert _autostart_enabled() is False


@pytest.mark.asyncio
async def test_start_emits_observatory_events():
    observatory = FakeObservatory()
    manager = PerceptionManager(
        scanner_provider=lambda: FakeScanner(),
        observatory=observatory,
        autostart=False, loop_interval=0.5,
    )
    await manager.start()
    await manager.stop()

    types = [e["event_type"] for e in observatory.events]
    assert types == ["PERCEPTION_STARTED", "PERCEPTION_STOPPED"]


@pytest.mark.asyncio
async def test_autostart_manager_still_waits_for_explicit_start():
    manager = PerceptionManager(
        scanner_provider=lambda: FakeScanner(), autostart=True,
        loop_interval=0.5,
    )
    # autostart=True is the consent to start, not an implicit task:
    # the runtime loop only exists after start().
    assert manager.is_running() is False
    assert manager.status()["autostart"] is True
    await manager.start()
    assert manager.is_running() is True
    await manager.stop()
