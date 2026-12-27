"""Every HTTP request is recorded by the telemetry collector.

record_request existed but nothing called it, so /metrics always reported zero
requests, and the cache hit rate was forced to 0 whenever no request was
recorded.
"""
from core.error_handling import MetricsCollector


def test_hit_rate_without_requests_is_the_measured_rate():
    c = MetricsCollector.__new__(MetricsCollector)
    MetricsCollector.__init__(c)
    c.requests = []
    c.cache_hits, c.cache_misses = 3, 1
    c._cached_stats = None
    assert c._compute_stats()["cache"]["hit_rate"] == 0.75


def test_the_middleware_records_requests():
    from fastapi.testclient import TestClient

    import main
    from core.error_handling import metrics_collector

    before = len(metrics_collector.requests)
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
    recorded = metrics_collector.requests[before:]
    assert any(r.path == "/health" and r.status_code == 200 and r.duration_ms >= 0 for r in recorded)
