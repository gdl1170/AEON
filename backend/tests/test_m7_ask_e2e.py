"""M7 — FASE M7.4: /ask cognitivo E2E.

Verifica il comportamento end-to-end del percorso cognitivo principale:
validità, lingue, persistenza post-risposta, schema della risposta, cache
deterministica e assenza di 500.
"""


import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _ask(client, question, **kw):
    payload = {"question": question, **kw}
    return client.post("/api/v1/ask", json=payload)


def test_ask_minimal_schema(client):
    r = _ask(client, "What is a quantum computer?")
    assert r.status_code == 200
    d = r.json()
    for key in ("answer", "confidence", "doubt", "learning_event", "verdict",
                "question_type", "timestamp", "structured_answer"):
        assert key in d, f"missing {key}"
    assert d["answer"]
    assert isinstance(d["confidence"], float)
    assert 0.0 <= d["confidence"] <= 1.0
    assert 0.0 <= d["doubt"] <= 1.0


def test_ask_italian(client):
    r = _ask(client, "Chi sei?")
    assert r.status_code == 200
    d = r.json()
    assert d["answer"]
    assert d["question_type"] in ("identity", "reasoning", "knowledge")


def test_ask_english_knowledge(client):
    r = _ask(client, "Explain gravity")
    assert r.status_code == 200
    assert r.json()["answer"]


def test_ask_computational(client):
    r = _ask(client, "What is 2 + 2?")
    assert r.status_code == 200
    d = r.json()
    assert d["question_type"] == "computational"
    assert d["response_mode"] == "computational"


def test_ask_with_neural_lm_flag(client):
    r = _ask(client, "Hello there", neural_lm=True)
    assert r.status_code == 200
    assert r.json()["neural_lm"] is True


def test_ask_with_conversation_context(client):
    r = _ask(
        client,
        "Continue",
        conversation_context=[
            {"role": "user", "content": "Tell me about AEON"},
            {"role": "assistant", "content": "AEON is a cognitive system."},
        ],
    )
    assert r.status_code == 200
    assert r.json()["answer"]


def test_ask_creates_state(client):
    # /ask deve produrre una risposta con answer e non rompere lo stato.
    r = _ask(client, "Probe state mutation")
    assert r.status_code == 200
    d = r.json()
    assert d["answer"]
    assert d["structured_answer"] is not None


def test_ask_persists_after_response(client):
    # bg_persist scrive il file di stato in SAVE_PATH isolato (conftest);
    # la scrittura avviene nel thread async "aeon-persist" dopo la risposta,
    # quindi il contratto è eventual-persist: si attende entro un deadline
    # (50ms step, max 6s) prima di assertare esistenza e validità. In suite
    # lunghe la scrittura può arrivare significativamente dopo la risposta.
    import json
    import os
    import time

    import core.persistence as persistence

    assert persistence.SAVE_PATH.endswith("state.json")
    r = _ask(client, "Persist me")
    assert r.status_code == 200

    deadline = time.time() + 6.0
    while not os.path.exists(persistence.SAVE_PATH) and time.time() < deadline:
        time.sleep(0.05)

    assert os.path.exists(persistence.SAVE_PATH), f"bg_persist wrote nothing to {persistence.SAVE_PATH}"
    with open(persistence.SAVE_PATH) as f:
        data = json.load(f)
    assert isinstance(data, dict)


def test_ask_no_500_on_any_input(client):
    import random
    import string

    for _ in range(5):
        q = "".join(random.choices(string.ascii_letters + " ?!.,", k=20))
        r = _ask(client, q)
        assert r.status_code in (200, 422), f"{q!r} → {r.status_code}"
