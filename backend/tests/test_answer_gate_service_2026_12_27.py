"""The gate inside AEON: every section of the reply tells the same checked story, and OFF changes nothing."""
from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from core.integrity import gate as g
from core.integrity.census import census
from core.integrity.dimensions import MISSING, OPERATIONAL, dimensions
from core.integrity.service import IntegrityService
from core.reasoning_module import ReasoningModule
from models.state import CognitiveResponse, EvidenceItem, StructuredResponse

B = "Il Brisk è il linguaggio principale per programmare la scheda Norvik."
PAGE = "QQQQQQQQQQQQQQ Risolvi il problema seguente. Il Brisk è un linguaggio compilato. 466 Il coding dei programmi in Brisk e altro"


class Index:
    def __init__(self, **texts):
        self.texts = texts or {"schede.pdf": "Capitolo uno. " + B + " La scheda ha due porte."}

    @staticmethod
    def is_exercise(sentence):
        return "esercizio" in sentence


class Graph:
    def __init__(self, *edges):
        names = sorted({x for e in edges for x in (e[0], e[2])})
        self.nodes = {n: SimpleNamespace(id=n, label=n) for n in names}
        self.edges = [SimpleNamespace(id=f"e{i}", source_id=a, relation_type=p, target_id=b, evidence=[ev], source="file:Schede.pdf", obsolete=False) for i, (a, p, b, ev) in enumerate(edges)]

    def find_node(self, label):
        return next((n for n in self.nodes.values() if n.label.casefold() == label.casefold()), None)

    def get_edges(self, ident):
        return [e for e in self.edges if ident in (e.source_id, e.target_id)]


def service(*edges, index=None, says=lambda r: True):
    index = index or Index()
    return IntegrityService(lambda: Graph(*(edges or [("Brisk", "used_to_program", "Norvik", B)])), lambda: None, lambda: index, lambda: ["Schede.pdf"], says)


def reply(answer, mode="domain_knowledge"):
    return {"answer": answer, "confidence": 0.5, "response_mode": mode, "resolved_concepts": ["Brisk"], "cre_response_id": "r1", "reasoning_conclusion": PAGE, "external_sources": 7, "cognitive_synthesis": {"text": PAGE},
            "structured": StructuredResponse(answer=answer, evidence=[EvidenceItem("memory_consolidated", PAGE, 0.5, "memoria", "altro.pdf")], confidence_score=0.5, doubt_reasons=[], knowledge_gaps=[], processing_path="x"),
            "composition": {"summary": answer, "raw_answer": answer, "reasoning_explanation": [PAGE], "sources": [{"name": "altro.pdf", "content": PAGE, "confidence": 0.5}], "known_information": [{"fact": "la pasta è buona"}],
                            "validation": {"valid": True, "checks": {"supported_only": True}, "failure_reasons": []}, "confidence_explanation": ""},
            "domain_knowledge": {"name": "Brisk", "examples": [PAGE], "sources": [{"type": "memoria", "content": PAGE, "confidence": 0.8}], "source_documents": [{"title": PAGE}], "related_concepts": ["QQQQ"],
                                 "relations": [], "confidence": 0.8, "limits": []},
            "argumentation": {"main_claim": PAGE, "conclusion": PAGE, "inferences": [PAGE], "premises": [B]}}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(g.FLAG, "1")


def test_off_the_reply_is_untouched(monkeypatch):
    monkeypatch.delenv(g.FLAG, raising=False)
    result = reply(f"«{B}» (fonte: file:Schede.pdf).")
    before, s = copy.deepcopy(result), service()
    assert s.review(result, "cos'è il Brisk?") is None and result == before and s.overview()["answers"] == 0


def test_every_section_keeps_only_what_supports_the_answer(on):
    result, record = reply(f"Ho letto anche: «{B}» (fonte: file:Schede.pdf)."), CognitiveResponse()
    report = service().review(result, "cos'è il Brisk?", record)
    assert report.outcome == g.VERIFIED and "QQQQ" not in str(result) and "altro.pdf" not in str(result) and "pasta" not in str(result)
    assert [s["name"] for s in result["composition"]["sources"]] == [e.source_name for e in result["structured"].evidence] == [s.name for s in record.sources] == ["Schede.pdf"]
    assert result["external_sources"] == 1 and result["reasoning_conclusion"] is None and result["composition"]["validation"]["checks"]["supported_only"] is True
    card = result["domain_knowledge"]
    assert [s["content"] for s in card["sources"]] == [B] and card["confidence"] == result["confidence"] and any("operativa" in x for x in card["limits"])
    assert result["argumentation"]["conclusion"] == B and result["argumentation"]["inferences"] == []
    assert record.knowledge_state.label == "Risposta verificata" and record.reasoning_steps[0].rule == "Osservazione"


def test_an_unsupported_answer_becomes_i_do_not_know_everywhere(on):
    result = reply("Il Brisk è un pianeta gassoso lontanissimo.")
    service().review(result, "cos'è il Brisk?")
    assert result["answer"].startswith("Non lo so") and result["response_mode"] == "no_knowledge" and result["composition"]["validation"]["valid"] is False
    assert result["structured"].evidence == [] and result["composition"]["sources"] == [] and result["composition"]["summary"] == result["answer"]


def test_the_checks_on_meaning_decide_on_a_relation(on):
    edge = ("Brisk", "uses", "scheda Norvik", "Il Brisk usa la scheda Norvik.")
    for accepted, expected in ((True, g.PASS), (False, g.FAIL)):
        report = service(edge, says=lambda r, a=accepted: a).review(reply("Brisk usa scheda Norvik."), "cos'è il Brisk?")
        assert next(c for c in report.first_checks if c.check_id == "RELATION_CORRECTNESS").result == expected


def test_a_gate_that_breaks_never_says_valid(on):
    s, result = service(), reply("Brisk.")
    s._documents = lambda: 1 / 0
    assert s.review(result, "x") is None
    assert result["composition"]["validation"] == {"valid": False, "checks": {}, "failure_reasons": ["il controllo finale della risposta non è riuscito"]} and s.overview()["failed"] == 1


def test_a_greeting_shows_neither_checks_nor_sources(on):
    result = reply("Ciao.", mode="conversational")
    service().review(result, "ciao")
    assert result["structured"].evidence == [] and result["cognitive_synthesis"] is None
    assert result["answer"] == "Ciao." and result["composition"]["validation"]["checks"] == {} and result["composition"]["sources"] == [] and result["reasoning_conclusion"] is None


def test_the_counts_say_over_what(on):
    s = service()
    s.review(reply(f"«{B}» (fonte: file:Schede.pdf)."), "cos'è il Brisk?")
    s.review(reply("Il Brisk è un pianeta gassoso lontanissimo."), "cos'è il Brisk?")
    o = s.overview()
    assert o["outcomes"][g.VERIFIED]["count"] == 1 and o["outcomes"][g.BLOCKED]["over"] == 2
    assert (o["claims"]["supported"]["count"], o["claims"]["supported"]["over"]) == (1, 2) and s.report("r1")["outcome"] == g.BLOCKED and s.report("no") is None


def test_knowing_what_a_thing_is_is_not_knowing_how_to_use_it():
    d = dimensions([{"subject": "Brisk", "predicate": "is_a", "phrase": "è", "object": "linguaggio"}])
    assert d["concettuale"]["known"] and not d[OPERATIONAL]["known"] and d[OPERATIONAL]["missing"] == MISSING[OPERATIONAL]


def test_the_census_reports_and_changes_nothing():
    edges = [("Brisk", "is_a", "software", "V F 7 Il Brisk è un software."), ("Norvik", "is_a", "via", "Norvik è una via di mezzo tra i due."), ("Brisk", "used_to_program", "Norvik", B)]
    graph, index = Graph(*edges), Index()
    before = copy.deepcopy(graph.edges)
    found = census(graph, index)
    assert found["by_category"] == {"EXERCISE_EVIDENCE": 1, "UNRESOLVED_REFERENCE": 1} and graph.edges == before
    assert {"id", "category", "severity", "source", "evidence", "relation", "problem", "proposal", "review_state"} <= set(found["anomalies"][0]) and found == census(graph, index)


def test_a_page_of_a_book_is_not_a_premise(monkeypatch):
    item = SimpleNamespace(content=PAGE, confidence=0.9)
    module = ReasoningModule(SimpleNamespace(retrieve=lambda emb, top_k: [item]))
    monkeypatch.delenv(g.FLAG, raising=False)
    assert "QQQQ" in module.deduce(["Brisk"], "cos'è il Brisk?").conclusion
    monkeypatch.setenv(g.FLAG, "1")
    assert module.deduce(["Brisk", "Brisk due"], "cos'è il Brisk?").conclusion == "Il Brisk è un linguaggio compilato."
    item.content = "QQQQQQQQQQQQQQ Risolvi il problema del Brisk."
    assert module.deduce(["Brisk"], "cos'è il Brisk?").conclusion == ""
