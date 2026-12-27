"""Answers that assert nothing must say so; abstentions name what was asked.

Measured 2026-12-19 on the live stack (current code):

* "cos'è un numero primo?" -> medium_confidence 0.45 with only an
  unverified relation to "Persone": nothing was asserted, yet it read as an
  answer;
* "Qual è la capitale della Francia?" -> domain_knowledge 0.446 with
  "Il grafo non contiene questa informazione": an abstention labelled as
  domain knowledge;
* "Perché Ultimate Raspberry usa Linux?" -> "Il grafo non contiene questa
  informazione ... Inoltre Ultimate Raspberry è ... basato su Linux": an
  "inoltre" after a statement of absence;
* abstentions named "montagna più", "Secondo", "l'ossigeno";
* "quanti neuroni hai?" was headed "COSA HO APPRESO".
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

from fastapi.testclient import TestClient

from core.cognitive.self_knowledge import (
    SELF_LEARNING,
    SELF_MEMORY,
    SELF_NEURAL,
    SelfKnowledgeLayer,
    SelfQueryValidator,
)
from core.cognitive_router import CognitiveRouter
from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX, authorized_write
from core.knowledge_explanation import ABSTENTION_LEAD
from core.state_manager import get_state
from tests.test_self_queries import SELF_QUERIES, _mock_state

CAUTION = "senza una frase estratta a supporto e quindi non verificat"


def _build(subject: str, edges: Sequence[Tuple[str, str, List[str], List[str]]]):
    router = get_state().cognitive_router
    kg = router._kg
    with authorized_write("knowledge_acquisition_engine"):
        sid = kg.add_node(subject, node_type="concept")
        for rel, target, evidence, rules in edges:
            tid = kg.add_node(target, node_type="concept")
            kg.add_edge(sid, tid, rel, confidence=0.8,
                        evidence=list(evidence), rules=list(rules))
    return router


# ── an answer that asserts nothing is an abstention ─────────────────────────

def test_only_unverified_relations_is_an_abstention():
    router = _build("Quorvalia", [("associated_with", "Persone", [], [])])
    out = router._graph_concept_answer("Quorvalia", "cos'è Quorvalia?")
    assert out is not None
    assert out[0].startswith(ABSTENTION_LEAD), out[0]
    assert "Il grafo non contiene informazioni verificate su Quorvalia" in out[0]
    assert CAUTION in out[0]


def test_wh_absence_with_only_unverified_relations_is_an_abstention():
    router = _build("Brevandia", [("associated_with", "Geografia", [], [])])
    out = router._graph_concept_answer("Brevandia", "Qual è la capitale della Brevandia?")
    assert out is not None
    assert out[0].startswith(f"{ABSTENTION_LEAD} Il grafo non contiene questa informazione"), out[0]


def test_absence_lead_followed_by_a_fact_is_not_inoltre():
    router = _build("Torvexa", [
        ("based_on", "Linux", ["Torvexa è basato su Linux."],
         [f"{VALIDATED_RULE_PREFIX}honesty_torvexa"]),
    ])
    out = router._graph_concept_answer("Torvexa", "Perché Torvexa usa Linux?")
    assert out is not None
    text = out[0]
    assert text.startswith("Il grafo non contiene questa informazione su Torvexa."), text
    assert "Inoltre" not in text
    assert "Registra però che Torvexa" in text
    assert not text.startswith(ABSTENTION_LEAD)


def test_backed_answer_is_unchanged():
    router = _build("Velmaro", [
        ("supports", "Protocollo Beta", ["Velmaro supporta il protocollo Beta."],
         [f"{VALIDATED_RULE_PREFIX}honesty_velmaro"]),
    ])
    out = router._graph_concept_answer("Velmaro", "cos'è Velmaro?")
    assert out is not None
    assert not out[0].startswith(ABSTENTION_LEAD)
    assert "Velmaro supporta Protocollo Beta" in out[0]


def test_domain_path_reports_an_abstaining_graph_answer_as_low_confidence():
    router = _build("Pellandria", [("associated_with", "Geografia", [], [])])
    q = "Qual è la capitale della Pellandria?"
    res = router.process(q, get_state().engine.embed_text(q))
    assert res["answer"].startswith(ABSTENTION_LEAD), res["answer"]
    assert res["response_mode"] == "low_confidence"
    assert res["confidence"] <= 0.39


# ── abstentions name the noun phrase of the question ────────────────────────

def test_abstention_names_the_noun_not_a_comparative():
    q = "Qual è la montagna più alta del mondo?"
    ans = CognitiveRouter._build_clean_insufficient_answer(
        None, ["montagna più"], ["montagna", "più", "alta", "mondo"],
        unresolved_terms=["montagna più"], query=q)
    assert "su montagna." in ans, ans
    assert "più" not in ans


def test_abstention_never_names_a_sentence_opening_preposition():
    q = "Secondo te qual è il senso della vita?"
    ans = CognitiveRouter._build_clean_insufficient_answer(
        None, ["Secondo"], ["Secondo", "secondo", "senso", "vita"],
        unresolved_terms=["Secondo"], query=q)
    assert "senso della vita" in ans, ans
    assert "Secondo" not in ans


def test_graceful_abstention_names_the_noun_phrase():
    q = "Qual è la montagna più alta del mondo?"
    ans = CognitiveRouter._build_graceful_no_knowledge_answer(
        None, ["montagna più"], ["montagna", "più", "alta", "mondo"], None, query=q)
    assert ans.endswith("su montagna."), ans


def test_refusal_topic_drops_the_elided_article():
    import main
    with TestClient(main.app) as c:
        r = c.post("/api/v1/ask", json={"question": "Cos'è l'ozzqxwvat?"})
    assert r.status_code == 200
    answer = r.json()["answer"]
    assert "l'ozzqxwvat" not in answer, answer


# ── a self report is headed by what was asked ───────────────────────────────

def test_neural_self_report_is_not_headed_cosa_ho_appreso():
    layer = SelfKnowledgeLayer(**_mock_state())
    resp = layer.answer(SELF_QUERIES[SELF_NEURAL][0])
    assert resp is not None and resp.category == SELF_NEURAL
    assert resp.answer.startswith("LA MIA RETE NEURALE"), resp.answer
    assert "COSA HO APPRESO" not in resp.answer
    assert resp.validator_verdict["issues"] == []


def test_memory_and_learning_reports_keep_cosa_ho_appreso():
    layer = SelfKnowledgeLayer(**_mock_state())
    for category in (SELF_MEMORY, SELF_LEARNING):
        resp = layer.answer(SELF_QUERIES[category][0])
        assert resp.answer.startswith("COSA HO APPRESO"), category


def test_validator_flags_a_missing_heading():
    issues = SelfQueryValidator().validate(SELF_NEURAL, "• Rete neurale: 3 neuroni", [], 0.8)[2]
    assert any("header" in i for i in issues)
