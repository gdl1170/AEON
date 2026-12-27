"""Error handling: silent-error instrumentation (scalability/correctness).

Verifies that swallowed failures (the 431+ `except Exception:` broad catches
documented as platform weakness #2) are no longer invisible: they emit a
WARNING log with traceback and increment an observable counter metric.
"""

import logging

from core.error_handling import MetricsCollector, log_silent_error


def _fresh():
    c = MetricsCollector()
    c._errors_by_component = {}
    c._cached_stats = None
    return c


class TestErrorMetrics:
    def test_record_error_increments_counter(self):
        c = _fresh()
        c.record_error("cognitive_router.confidence_breakdown", "pipeline")
        c.record_error("cognitive_router.confidence_breakdown", "pipeline")
        c.record_error("cognitive_engine.model_loadable", "embedding")
        stats = c.get_stats()
        assert stats["errors"]["total"] == 3
        assert stats["errors"]["by_component"]["pipeline:cognitive_router.confidence_breakdown"] == 2
        assert stats["errors"]["by_component"]["embedding:cognitive_engine.model_loadable"] == 1

    def test_errors_visible_even_without_requests(self):
        # early-return path (n == 0) must still expose errors
        c = _fresh()
        c.record_error("test.comp", "internal")
        stats = c.get_stats()
        assert stats["total_requests"] == 0
        assert "errors" in stats
        assert stats["errors"]["total"] >= 1


class TestLogSilentError:
    def test_emits_warning_and_records_metric(self, caplog: logging.LogCaptureFixture):
        try:
            raise ValueError("simulated embedding failure")
        except Exception as e:
            with caplog.at_level(logging.WARNING, logger="aeon"):
                log_silent_error(
                    "cognitive_engine.model_loadable", "embedding", exc=e
                )
        assert any(
            "cognitive_engine.model_loadable" in r.message and r.exc_info
            for r in caplog.records
        )
        assert MetricsCollector().get_stats()["errors"]["total"] >= 1

    def test_no_exc_still_logs(self, caplog: logging.LogCaptureFixture):
        with caplog.at_level(logging.WARNING, logger="aeon"):
            log_silent_error(
                "cognitive_memory_controller.retrieval", "memory", note="fallback path"
            )
        assert any("cognitive_memory_controller.retrieval" in r.message for r in caplog.records)
        assert MetricsCollector().get_stats()["errors"]["total"] >= 1
