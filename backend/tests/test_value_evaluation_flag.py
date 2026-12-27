"""``value_evaluation`` in /ask is computed when its flag is on.

``api/routes/ask.py`` built the value outcome with ``change_decision`` (assigned
about 60 lines later) and ``curiosity_score`` (assigned about 170 lines later).
Both raised ``UnboundLocalError`` inside a ``try``, so ``value_evaluation`` was
always ``None``.

The fix is behind ``AEON_VALUE_EVALUATION`` (default OFF): with the flag off
the response is unchanged (``None``). With the flag on, the other eight
dimensions keep the values they had at the original point, and ``growth`` and
``curiosity`` are added once they exist.

``AskResponse`` does not declare ``value_evaluation``: the HTTP response never
carried it and still does not (pinned below). The value is checked on the
``_ask_sync`` result, where it is produced.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.routes.ask as ask_route
import main

FLAG = "AEON_VALUE_EVALUATION"
DIMENSIONS = ["truth", "utility", "coherence", "novelty", "simplicity", "complexity",
              "fairness", "growth", "stability", "curiosity"]


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _ask(client, q="cos'è il Python?"):
    """The ``_ask_sync`` result, where value_evaluation is produced."""
    return ask_route._ask_sync(q, None, False)


@pytest.mark.parametrize("value", ["1", ""])
def test_http_response_shape_is_unchanged(client, monkeypatch, value):
    monkeypatch.setenv(FLAG, value)
    r = client.post("/api/v1/ask", json={"question": "cos'è la Terra?"})
    assert r.status_code == 200, r.text
    assert "value_evaluation" not in r.json()


def test_flag_off_keeps_value_evaluation_none(client, monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    assert _ask(client).get("value_evaluation") is None


def test_flag_on_computes_every_dimension(client, monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    ve = _ask(client, "che cos'è la fotosintesi?").get("value_evaluation")
    assert isinstance(ve, dict), ve
    assert list(ve["dimensions"]) == DIMENSIONS
    for name, d in ve["dimensions"].items():
        assert 0.0 <= d["raw"] <= 1.0, (name, d)
    assert ve["dimensions"]["growth"]["raw"] in (1.0, 0.3)
    assert ve["dimensions"]["fairness"]["raw"] == 0.7
    assert 0.0 <= ve["overall"] <= 1.0


@pytest.mark.parametrize("value", ["", "0", "no", "off", "2"])
def test_unrecognised_values_leave_the_flag_off(client, monkeypatch, value):
    monkeypatch.setenv(FLAG, value)
    assert _ask(client, "cos'è la Luna?").get("value_evaluation") is None
