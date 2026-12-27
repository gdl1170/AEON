"""The API of the linguistic engine: reading changes nothing, decisions are for powerusers."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from core.linguistic.gate import FLAG
from core.state_manager import get_state

BASE = "/api/v1/linguistic"


@pytest.fixture(scope="module")
def client():
    import main

    with TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as c:
        body = {"origin": "parole.txt", "source_type": "file", "units": ["La Tabella Rotazione Kappa (TRK) contiene i dati della rete.", "Zorblax è un linguaggio di programmazione."]}
        assert c.post("/api/v1/source-continuum/register", json=body).status_code == 200
        yield c


def test_a_text_is_read_step_by_step(client):
    out = client.post(f"{BASE}/analyze", json={"text": "Microsoft ha sviluppato Excel. Access non è un foglio elettronico."})
    assert out.status_code == 200, out.text
    d = out.json()
    assert d["relations"][0]["predicate"] == "DEVELOPED_BY" and d["original_text"][slice(*d["relations"][0]["span"])]
    first = d["steps"][0]
    assert set(first) == {"original", "span", "grammar", "normalized", "terms", "meanings", "propositions", "relations", "validation"}
    assert first["original"] == "Microsoft ha sviluppato Excel." and first["validation"][0]["decision"] == "READY"
    assert d["steps"][1]["validation"][0]["reasons"] == ["negato"]


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "a" * 20001}, {}])
def test_a_wrong_text_is_refused(client, body):
    assert client.post(f"{BASE}/analyze", json=body).status_code == 422


def test_a_term_with_its_meanings(client):
    d = client.get(f"{BASE}/terms/CPU", params={"other": "computer"}).json()
    assert d["meanings"][0]["terms"] and d["relation"]["relation"] == "PART_OF" and not d["relation"]["same_meaning"]
    assert client.get(f"{BASE}/terms/xyzzy").json()["meanings"] == []


def test_the_vocabulary_and_the_overview(client, monkeypatch):
    assert len(client.get(f"{BASE}/predicates").json()["items"]) >= 22
    monkeypatch.delenv(FLAG, raising=False)
    d = client.get(f"{BASE}/overview").json()
    assert d["gate_enabled"] is False and d["dictionary"]["senses"] > 300 and d["problems"] == [] and "persistence_policy" in d
    monkeypatch.setenv(FLAG, "1")
    assert client.get(f"{BASE}/overview").json()["gate_enabled"] is True


def test_studying_the_documents_teaches_words_and_leaves_the_graph_alone(client):
    graph = get_state().knowledge_graph
    before = len(graph.nodes), len(graph.edges)
    assert client.post(f"{BASE}/study").json()["started"]
    for _ in range(100):
        study = client.get(f"{BASE}/overview").json()["study"]
        if not study["running"]:
            break
        time.sleep(0.05)
    assert study["done"] == study["total"] >= 1 and not study["error"]
    assert (len(graph.nodes), len(graph.edges)) == before
    found = client.get(f"{BASE}/records").json()
    assert {"TRK", "Zorblax"} <= {r["term"] for r in found["items"]} and found["total"] == len(found["items"])
    words = client.get(f"{BASE}/overview").json()["totals"]["analyses"]["words"]
    client.post(f"{BASE}/study")                                                       # each document is read once
    time.sleep(0.2)
    assert client.get(f"{BASE}/overview").json()["totals"]["analyses"]["words"] == words


def test_a_person_decides_and_can_go_back(client):
    r = next(r for r in client.get(f"{BASE}/records", params={"query": "TRK"}).json()["items"])
    url = f"{BASE}/records/{r['id']}/review"
    assert client.post(url, json={"state": "INVENTATO"}).status_code == 409
    done = client.post(url, json={"state": "LEXICAL_VERIFIED", "note": "giusto"})
    assert done.status_code == 200 and done.json()["lexicon_version"] == 1
    assert client.get(f"{BASE}/terms/TRK").json()["meanings"]
    assert client.post(f"{BASE}/rollback", json={"number": 0}).json()["moved"] == 1
    assert not client.get(f"{BASE}/terms/TRK").json()["meanings"]
    assert client.post(f"{BASE}/rollback", json={"number": 99}).status_code == 404
    assert client.post(f"{BASE}/records/lx_missing/review", json={"state": "LEXICAL_VERIFIED"}).status_code == 404


def test_the_report_changes_nothing(client):
    d = client.get(f"{BASE}/report").json()
    assert d["applied"] == 0 and set(d["groups"]) == {"same_thing", "several_meanings", "says_other", "cut_terms", "better_name", "not_read"}
    assert client.get(f"{BASE}/readings").json()["total"] == 0


def test_a_stranger_cannot_decide(client):
    import main

    stranger = TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50001), headers={"Origin": "http://altrove.example"})
    for method, path in (("post", "analyze"), ("post", "study"), ("post", "rollback"), ("post", "records/x/review"), ("get", "overview")):
        assert getattr(stranger, method)(f"{BASE}/{path}").status_code in (401, 403), path
