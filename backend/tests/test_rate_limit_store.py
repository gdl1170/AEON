"""Tests for the persistent reset rate-limit store."""

import os
import tempfile

from core.rate_limit_store import RateLimitStore


def test_prune_and_count_expires_hits():
    with tempfile.TemporaryDirectory() as tmp:
        store = RateLimitStore(db_path=os.path.join(tmp, "rate_limit.db"))
        t0 = 1_000_000.0
        store.record("1.2.3.4", now=t0)
        store.record("1.2.3.4", now=t0 + 60)
        store.record("1.2.3.4", now=t0 + 120)
        assert store.prune_and_count("1.2.3.4", window=300, now=t0 + 300) == 3
        # Old hits (before window) are pruned: cutoff = t0+300-200 = t0+100.
        assert store.prune_and_count("1.2.3.4", window=200, now=t0 + 300) == 1
        assert store.prune_and_count("other", window=300, now=t0 + 300) == 0


def test_hits_shared_across_instances():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "shared.db")
        first = RateLimitStore(db_path=path)
        second = RateLimitStore(db_path=path)
        first.record("reset-ip")
        assert second.prune_and_count("reset-ip", window=300) == 1


def test_survives_store_reopen():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "persist.db")
        store = RateLimitStore(db_path=path)
        store.record("10.0.0.1")
        reopened = RateLimitStore(db_path=path)
        assert reopened.prune_and_count("10.0.0.1", window=300) == 1
