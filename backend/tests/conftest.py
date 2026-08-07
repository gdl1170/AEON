"""Pytest configuration: isolate the process-wide AEONState singleton.

The state manager exposes a module-level singleton (get_state()). Knowledge
written by one test module (e.g. the Terra import in
test_knowledge_retrieval_audit) otherwise leaks into the retrieval of the
next module (e.g. test_query_normalization), producing order-dependent
failures. reset() is cheap once the embedding weights are loaded (they are
cached module-level), so each test module starts from a clean state.
"""

import pytest

from core.state_manager import get_state


@pytest.fixture(scope="module", autouse=True)
def _aeon_state_isolation():
    get_state().reset()
    yield
