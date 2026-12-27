"""PerceptionManager — separates BOOT (lifecycle) from PERCEPTION.

BOOT (always on):
    restore state, initialize engines, start runtime, internal loops.

PERCEPTION (gated by AEON_PERCEPTION_AUTOSTART, default false):
    web scanner and external observation loop.

The runtime can reason without any scanner active: memory is loaded and
reasoning is available even when perception is idle. The manager only
controls the scanner task lifecycle; it never modifies the Knowledge
Acquisition Engine or the Knowledge Graph.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any, Callable, Dict, Optional

log = logging.getLogger("aeon.perception")


def _autostart_enabled() -> bool:
    return os.getenv("AEON_PERCEPTION_AUTOSTART", "false").strip().lower() in ("1", "true", "yes", "on")


class PerceptionManager:
    """Owns the perception (web scanner) background loop.

    start()/stop()/status() provide explicit lifecycle control. By default
    the system boots with perception idle: no external acquisition happens
    until start() is invoked (either manually or via AEON_PERCEPTION_AUTOSTART).
    """

    def __init__(
        self,
        scanner_provider: Callable[[], Any],
        event_bus: Any = None,
        observatory: Any = None,
        autostart: Optional[bool] = None,
        loop_interval: float = 120.0,
    ) -> None:
        self._scanner_provider = scanner_provider
        self._event_bus = event_bus
        self._observatory = observatory
        self._autostart = _autostart_enabled() if autostart is None else bool(autostart)
        self._loop_interval = max(1.0, float(loop_interval))
        self._scan_task: Optional[asyncio.Task] = None

    # ── lifecycle ──

    @property
    def autostart(self) -> bool:
        return self._autostart

    def is_running(self) -> bool:
        return self._scan_task is not None and not self._scan_task.done()

    async def start(self) -> None:
        """Start the perception (web scanner) background loop."""
        if self.is_running():
            return
        self._scan_task = asyncio.create_task(self._scan_loop(), name="perception-scan-loop")
        self._record_event("PERCEPTION_STARTED")

    async def stop(self) -> None:
        """Stop the perception loop and deactivate the scanner schedule.

        Cancels and awaits the background task so no zombie task is left
        behind."""
        try:
            scanner = self._scanner_provider()
            if scanner is not None and hasattr(scanner, "stop_schedule"):
                scanner.stop_schedule()
        except Exception:
            log.debug("PerceptionManager: stop_schedule failed", exc_info=True)

        task = self._scan_task
        self._scan_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                log.exception("PerceptionManager: scan loop exit error")
        self._record_event("PERCEPTION_STOPPED")

    async def cancel_loop(self) -> None:
        """Cancel the background loop at process exit, leaving the schedule as is.

        stop() also deactivates the scanner schedule, which a shutdown must not
        do: the schedule is restored state and resumes on the next boot.
        """
        task = self._scan_task
        self._scan_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                log.exception("PerceptionManager: scan loop exit error")

    def status(self) -> Dict[str, Any]:
        """Current perception state (read-only)."""
        scanner = self._scanner_provider()
        schedule = getattr(scanner, "schedule", None) if scanner is not None else None
        return {
            "autostart": self._autostart,
            "running": self.is_running(),
            "schedule_active": bool(schedule is not None and getattr(schedule, "active", False)),
            "schedule_interval_seconds": int(getattr(schedule, "interval_seconds", 0) or 0) if schedule else 0,
            "total_scans": len(getattr(scanner, "scan_history", []) or []) if scanner is not None else 0,
            "custom_urls": list(getattr(scanner, "custom_urls", []) or []) if scanner is not None else [],
            "loop_interval_seconds": self._loop_interval,
        }

    # ── internals ──

    async def _scan_loop(self) -> None:
        while True:
            try:
                scanner = self._scanner_provider()
                if (
                    scanner is not None
                    and scanner.schedule
                    and scanner.schedule.active
                    and scanner.schedule.interval_seconds >= 60
                ):
                    now = time.time()
                    if now >= scanner.schedule.next_scan:
                        for country in scanner.schedule.countries:
                            for query in scanner.schedule.queries:
                                await scanner.scan(
                                    query=query, country=country,
                                    max_results=3, use_custom_urls=False,
                                )
                                await asyncio.sleep(0.5 if scanner.schedule.interval_seconds < 30 else 1)
                        if scanner.schedule.custom_urls:
                            urls = scanner.schedule.custom_urls
                            batch = urls[scanner._scan_offset:scanner._scan_offset + 10]
                            if batch:
                                dead = await scanner.scan_custom_urls(country="US", urls=batch)
                                for u in dead:
                                    if u in scanner.schedule.custom_urls:
                                        scanner.schedule.custom_urls.remove(u)
                                scanner._scan_offset = (scanner._scan_offset + 10) % len(urls) if len(urls) > 0 else 0
                        scanner.schedule.last_scan = now
                        scanner.schedule.next_scan = now + scanner.schedule.interval_seconds
                        scanner.schedule.total_scans += 1
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("Background scan failed")
                self._record_source_error("web_scanner", str(exc))
            await asyncio.sleep(self._loop_interval)

    def _record_event(self, event_type: str, status: str = "ok") -> None:
        if self._observatory is not None and hasattr(self._observatory, "record_event"):
            try:
                self._observatory.record_event(
                    component="perception",
                    event_type=event_type,
                    status=status,
                    after_state=self.status(),
                    impact_score=1.0 if event_type.endswith("STARTED") else 0.0,
                )
            except Exception:
                log.debug("PerceptionManager: observatory event failed", exc_info=True)

    def _record_source_error(self, adapter: str, error: str) -> None:
        if self._observatory is not None and hasattr(self._observatory, "record_source_adapter_error"):
            try:
                self._observatory.record_source_adapter_error(
                    adapter=adapter, error=error,
                    metadata={"running": self.is_running()},
                )
            except Exception:
                log.debug("PerceptionManager: observatory source error failed", exc_info=True)
