"""The same quantity must have the same value in every section of the UI.

Measured on the live runtime, 2026-11-14 (the owner reported "discordant
values across sections, and static"):

- ``total_answers`` 6360 against ``total_questions`` 60: every self-training
  cycle was counted as an answer, and its error was added to ``total_errors``.
  The running ``average_confidence`` uses ``total_answers`` as its denominator,
  so each real answer moved it by 1/6360: it looked frozen.
- Observatory: ``knowledge.objects`` = total_answers (6360), ``validated`` /
  ``belief.total`` / ``known_unknowns`` read state fields nobody writes (0),
  ``simulation.accuracy`` and ``fitness.overall`` = ``1 - total_errors``
  (-4896: a running SUM used as a rate), seven fitness bars always 0.
- ``/memory`` reported the Knowledge Graph as 0 concepts / 0 edges (an unused
  graph inside EvolutionaryMemory) while the real one had 743 / 479.
- ``/evolution`` reported neuron and connection counts from a snapshot that is
  only refreshed by an answer, while the engine grows on its own tick.

One producer (``core.live_metrics``) now measures these quantities and every
route formats what it returns.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.live_metrics import live_metrics, repair_answer_counters

UNITS = [
    "Zephyrion è un sistema di calcolo distribuito.",
    "Zephyrion supporta la replica dei dati.",
    "Zephyrion usa il protocollo Raft.",
]
QUESTIONS = ["cos'è Zephyrion?", "Zephyrion supporta la replica dei dati?",
             "cosa usa Zephyrion?"]


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        reg = c.post("/api/v1/source-continuum/register", json={
            "origin": "zephyrion.md", "source_type": "file", "units": UNITS})
        assert reg.status_code == 200, reg.text
        sid = reg.json()["source_id"]
        proc = c.post(f"/api/v1/source-continuum/sources/{sid}/process",
                      json={"max_units": len(UNITS), "reason": "test"})
        assert proc.status_code == 200, proc.text
        assert proc.json()["validated"] >= 1
        for q in QUESTIONS:
            assert c.post("/api/v1/ask", json={"question": q}).status_code == 200
        yield c


def _get(client, path):
    r = client.get(path)
    assert r.status_code == 200, f"{path}: {r.text[:200]}"
    return r.json()


# ── the producer ────────────────────────────────────────────────────────
def test_the_producer_reads_the_real_stores(client):
    m = live_metrics(_sm)
    kg = _sm.knowledge_graph
    assert m["kg_nodes"] == len(kg.nodes) > 0
    assert m["kg_edges"] == len(kg.edges) > 0
    assert m["verified_nodes"] == sum(1 for n in kg.nodes.values() if n.verified)
    assert m["neurons"] == len(_sm.engine.neurons)
    assert m["connections"] == sum(len(n.connections) for n in _sm.engine.neurons.values())
    c = m["candidates"]
    assert c["total"] == c["validated"] + c["pending"] + c["rejected"] + c["conflicting"] + c["other"]
    assert c["validated"] >= 1
    for key in ("questions", "answers", "accuracy", "knowledge_growth", "candidates"):
        assert key in m["definitions"], key


def test_rates_are_rates(client):
    m = live_metrics(_sm)
    assert m["answers"] >= len(QUESTIONS)
    assert 0.0 <= m["mean_error"] <= 1.0
    assert m["accuracy"] == pytest.approx(1.0 - m["mean_error"])
    assert 0.0 <= m["knowledge_growth"] <= 1.0


def test_unmeasured_is_none_never_a_number():
    class _Empty:
        pass
    m = live_metrics(_Empty())
    assert m["mean_error"] is None and m["accuracy"] is None
    assert m["knowledge_growth"] is None
    assert m["kg_nodes"] == 0 and m["answers"] == 0


# ── answers are answers ─────────────────────────────────────────────────
def test_every_question_is_one_answer(client):
    before = _get(client, "/api/v1/evolution")["system_state"]
    for q in ("Che cosa replica Zephyrion?", "grazie"):
        client.post("/api/v1/ask", json={"question": q})
    after = _get(client, "/api/v1/evolution")["system_state"]
    assert after["total_questions"] - before["total_questions"] == 2
    assert after["total_answers"] - before["total_answers"] == 2


def test_a_cached_reply_is_a_question_but_not_a_new_answer(client):
    """Declared in live_metrics.DEFINITIONS: ``answers`` counts answers
    COMPUTED. A question served from the response cache is a question."""
    q = "Zephyrion supporta la replica dei dati?"
    client.post("/api/v1/ask", json={"question": q})
    before = _sm.state.total_questions, _sm.state.total_answers
    body = client.post("/api/v1/ask", json={"question": q}).json()
    assert body.get("cache_hit") is True
    assert (_sm.state.total_questions, _sm.state.total_answers) == (before[0] + 1, before[1])
    assert "cache" in live_metrics(_sm)["definitions"]["answers"]


def test_a_training_cycle_is_not_an_answer(client):
    before = _sm.state.total_answers, _sm.state.total_errors, _sm.state.average_confidence
    r = client.post("/api/v1/evolution/self-train", json={"iterations": 2})
    assert r.status_code == 200, r.text
    assert len(r.json()) >= 1, "the training route ran no cycle"
    assert (_sm.state.total_answers, _sm.state.total_errors,
            _sm.state.average_confidence) == before


def test_an_answer_moves_the_average_confidence_by_its_real_weight(client):
    s = _sm.state
    n, avg = s.total_answers, s.average_confidence
    body = client.post("/api/v1/ask", json={"question": "Quale protocollo usa Zephyrion per il consenso?"}).json()
    assert not body.get("cache_hit")
    assert s.total_answers == n + 1
    expected = (avg * n + body["confidence"]) / (n + 1)
    assert s.average_confidence == pytest.approx(expected, abs=1e-6)


def test_repair_of_counters_inflated_by_training():
    class _S:
        total_questions, total_answers, total_errors = 60, 6360, 4896.14
    s = _S()
    out = repair_answer_counters(s)
    assert out["repaired"] is True
    assert s.total_answers == 60
    # the only measured quantity, the mean error, is preserved
    assert s.total_errors / s.total_answers == pytest.approx(4896.14 / 6360)
    assert out["before"] == {"total_answers": 6360, "total_errors": 4896.14}
    # idempotent, and a coherent state is left alone
    assert repair_answer_counters(s)["repaired"] is False
    ok = _S()
    ok.total_answers, ok.total_errors = 40, 12.0
    assert repair_answer_counters(ok)["repaired"] is False
    assert (ok.total_answers, ok.total_errors) == (40, 12.0)


# ── one value per quantity, in every section ────────────────────────────
def test_knowledge_graph_size_is_the_same_everywhere(client):
    nodes, edges = len(_sm.knowledge_graph.nodes), len(_sm.knowledge_graph.edges)
    assert _get(client, "/api/v1/knowledge-graph/summary")["total_nodes"] == nodes
    assert _get(client, "/api/v1/knowledge-graph/summary")["total_edges"] == edges
    learned = _get(client, "/api/v1/knowledge/what-i-learned")
    assert learned["nodi_kg"] == nodes and learned["archi_kg"] == edges
    assert _get(client, "/api/v1/aeon/cognitive_state")["total_concepts"] == nodes
    obs = _get(client, "/api/v1/observatory/v2/state")["observable"]
    assert obs["knowledge"]["objects"] == nodes
    assert obs["knowledge"]["validated"] == learned["nodi_verificati"]
    mem = _get(client, "/api/v1/memory")["knowledge_graph"]
    assert mem["concept_count"] == nodes and mem["edge_count"] == edges
    assert len(mem["recent_concepts"]) == min(nodes, 20)
    assert set(mem["recent_concepts"][0]) >= {"id", "label", "confidence"}
    dims = _get(client, "/api/v1/observatory/v2/metrics/dimensions")
    assert dims["knowledge_objects"] == nodes
    assert dims["knowledge_validated"] == learned["nodi_verificati"]


def test_candidates_are_the_same_everywhere(client):
    learned = _get(client, "/api/v1/knowledge/what-i-learned")
    obs = _get(client, "/api/v1/observatory/v2/state")["observable"]
    assert obs["belief"]["total"] == learned["candidati_totali"]
    assert obs["belief"]["supported"] == learned["candidati_validati"]
    assert obs["belief"]["uncertain"] == (
        learned["candidati_pending"] + learned["candidati_conflitti"])
    beliefs = _get(client, "/api/v1/observatory/v2/beliefs")
    assert beliefs["total"] == learned["candidati_totali"]
    assert beliefs["supported"] == learned["candidati_validati"]


def test_neurons_and_connections_are_the_live_engine_everywhere(client):
    engine = _sm.engine
    # the engine changes on its own tick, without any answer
    stale = _sm.state.neuron_count
    _sm.state.neuron_count = stale + 999
    try:
        neurons = len(engine.neurons)
        conns = sum(len(n.connections) for n in engine.neurons.values())
        evo = _get(client, "/api/v1/evolution")["system_state"]
        assert (evo["neuron_count"], evo["connection_count"]) == (neurons, conns)
        cog = _get(client, "/api/v1/aeon/cognitive_state")
        assert (cog["total_neurons"], cog["total_connections"]) == (neurons, conns)
        full = _get(client, "/api/v1/observatory/v2/state")["full"]
        assert (full["neuron_count"], full["connection_count"]) == (neurons, conns)
        sub = _get(client, "/api/v1/substrate/state")["engine_substrate"]
        assert (sub["neuron_count"], sub["connection_count"]) == (neurons, conns)
    finally:
        _sm.state.neuron_count = stale


def test_questions_and_answers_are_the_same_everywhere(client):
    evo = _get(client, "/api/v1/evolution")["system_state"]
    aeon = _get(client, "/api/v1/aeon/evolution")
    assert (aeon["total_questions"], aeon["total_answers"]) == (
        evo["total_questions"], evo["total_answers"])
    assert _get(client, "/api/v1/aeon/cognitive_state")["total_interactions"] == evo["total_questions"]
    assert _get(client, "/api/v1/observatory/v2/state")["full"]["total_questions"] == evo["total_questions"]
    assert evo["total_answers"] <= evo["total_questions"]


def test_observatory_never_shows_a_sum_as_a_rate(client):
    _sm.state.total_errors += 50.0          # a large running sum, as on the live state
    try:
        st = _get(client, "/api/v1/observatory/v2/state")
        # no store measures simulation accuracy: never a number
        assert st["observable"]["simulation"]["accuracy"] is None
        acc = st["observable"]["answers"]["accuracy"]
        assert acc is None or 0.0 <= acc <= 1.0
        for key, value in st["fitness"].items():
            if key == "definitions":
                continue
            assert value is None or 0.0 <= value <= 1.0, (key, value)
        dims = _get(client, "/api/v1/observatory/v2/metrics/dimensions")
        for key in ("prediction_accuracy", "fitness_overall"):
            assert dims[key] is None or 0.0 <= dims[key] <= 1.0, (key, dims[key])
        growth = _get(client, "/api/v1/observatory/v2/growth")
        assert growth["cgi"] is None or 0.0 <= growth["cgi"] <= 1.0
    finally:
        _sm.state.total_errors -= 50.0


def test_observatory_fitness_carries_measured_components_and_definitions(client):
    st = _get(client, "/api/v1/observatory/v2/state")
    m = live_metrics(_sm)
    fit = st["fitness"]
    assert fit["knowledge_quality"] == pytest.approx(m["knowledge_growth"], abs=1e-4)
    assert fit["understanding_depth"] == pytest.approx(1.0 - m["average_doubt"], abs=1e-4)
    assert fit["prediction_accuracy"] == pytest.approx(m["accuracy"], abs=1e-4)
    assert fit["identity_stability"] == pytest.approx(m["identity_stability"], abs=1e-4)
    # not measured by any producer: declared as such, never a zero
    assert fit["adaptation_rate"] is None
    for key in ("knowledge_quality", "belief_accuracy", "understanding_depth",
                "prediction_accuracy", "adaptation_rate", "identity_stability",
                "learning_efficiency", "overall"):
        assert key in fit["definitions"], key
    assert st["observable"]["understanding"]["gaps"] == m["open_gaps"]
    assert st["observable"]["metacognition"]["known_unknowns"] == m["open_gaps"]


def test_knowledge_share_is_the_same_in_the_chat_panel_and_the_dashboard(client):
    cog = _get(client, "/api/v1/aeon/cognitive_state")
    evo = _get(client, "/api/v1/aeon/evolution")
    m = live_metrics(_sm)
    assert cog["knowledge_growth"] == pytest.approx(m["knowledge_growth"], abs=1e-4)
    assert evo["knowledge_level"] == cog["knowledge_growth"]
    assert _get(client, "/api/v1/observatory/v2/state")["fitness"]["knowledge_quality"] == (
        pytest.approx(cog["knowledge_growth"], abs=1e-4))
    # not the constant default of the user model
    assert evo["knowledge_level"] != 0.5 or m["knowledge_growth"] == 0.5


def test_formed_concepts_are_counted_from_the_engine(client):
    evo = _get(client, "/api/v1/aeon/evolution")
    assert evo["new_concepts_formed"] == _sm.concept_formation._total_formations
    assert _get(client, "/api/v1/concept/state")["total_formations"] == evo["new_concepts_formed"]

