"""Audit F6-01 (FASE 3 · security) — mutating stream route must not ride the
read-only stream exemption.

The old blanket prefix rule exempted every `/api/v1/stream/*` path for EVERY
method, leaving POST /stream/inject (a concept-fabrication test injector on
the cognitive event bus) unauthenticated.

Guarantee: auth requirement is now an explicit allowlist of read-only stream
paths; any other stream path (and any mutating one) requires auth.
"""
from __future__ import annotations

import pytest

from core.security import is_auth_required


def test_inject_post_requires_auth():
    assert is_auth_required("/api/v1/stream/inject") is True


def test_read_streams_stay_public():
    for p in ("/api/v1/stream/cognitive", "/api/v1/stream/state",
              "/api/v1/stream/statistics"):
        assert is_auth_required(p) is False


@pytest.mark.parametrize("path", [
    "/api/v1/state/reset",
    "/api/v1/knowledge",
    "/api/v1/ask",
    "/api/v1/system/process-info",
])
def test_mutating_and_unknown_paths_require_auth(path):
    assert is_auth_required(path) is True


def test_auth_prefix_still_exempt():
    assert is_auth_required("/api/v1/auth/login") is False


def test_health_exempt():
    assert is_auth_required("/health") is False
