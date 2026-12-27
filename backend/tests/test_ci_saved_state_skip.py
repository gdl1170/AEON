"""On CI only, and only without a saved state, the tests that need it are skipped."""
import os

import pytest

from tests.saved_state import NEEDS_SAVED_STATE, cannot_run_on_ci

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("ci, state_exists, skipped", [
    (True, False, True), (True, True, False), (False, False, False), (False, True, False),
])
def test_skipped_only_on_ci_without_a_state(ci, state_exists, skipped):
    for node in NEEDS_SAVED_STATE:
        assert cannot_run_on_ci(node, ci=ci, state_exists=state_exists) is skipped


def test_other_tests_are_never_skipped():
    assert not cannot_run_on_ci("tests/test_commit_gate.py::test_x", ci=True, state_exists=False)


def test_every_name_in_the_list_still_exists():
    for node in NEEDS_SAVED_STATE:
        path, _, name = node.partition("::")
        with open(os.path.join(BACKEND, path), encoding="utf-8") as f:
            assert not name or f"def {name}(" in f.read(), node
