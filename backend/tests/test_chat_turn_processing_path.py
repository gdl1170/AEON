"""A chat turn must not report a knowledge path it never took.

Measured 2026-11-14 on an isolated runtime: "ciao", "grazie", "chi sei?" were
answered by ``core.conversational_turns`` (no retrieval, no reasoning) and the
response still carried ``processing_path: neural_only``. On a runtime with
memory it carried ``memory_only`` / ``file+memory`` and listed memory items as
evidence, because the orchestrator derives the path from whatever it retrieves
for the question, whoever produced the answer.

The producer (the router) now declares the origin, exactly as the Knowledge
Graph path does (P1 provenance contract), and the orchestrator honours it.
"""
from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

import main
from core.synthesis_orchestrator import (
    CONVERSATIONAL_ORIGIN,
    CONVERSATIONAL_PATH,
    SynthesisOrchestrator,
)

CHAT_TURNS = ["ciao", "grazie", "chi sei?", "come stai?", "cosa sai fare?"]


class _Q:
    def __init__(self):
        self.embedding = np.ones(8) / np.sqrt(8.0)
        self.content = "ciao"
        self.text = "ciao"
        self.topics = []
        self.key_terms = []


def _orchestrator_with_memory(monkeypatch):
    orch = SynthesisOrchestrator(engine=None, memory=None, file_parser=None)
    item = {
        "source_type": "memory_consolidated",
        "content": "Q: cos'è X? A: X è un esempio.",
        "confidence": 0.9,
        "reason": "memoria consolidata",
        "source_name": "memory:1",
    }
    monkeypatch.setattr(orch, "_retrieve_relevant_memory", lambda emb, top_k=10: [dict(item)])
    monkeypatch.setattr(orch, "_retrieve_file_knowledge", lambda emb: [])
    monkeypatch.setattr(orch, "_rank_and_fuse", lambda items, emb: list(items))
    monkeypatch.setattr(orch, "_deduplicate", lambda items: list(items))
    monkeypatch.setattr(orch, "_identify_knowledge_gaps", lambda q, ev: ["gap"])
    return orch


def test_declared_chat_turn_carries_no_evidence_and_its_own_path(monkeypatch):
    orch = _orchestrator_with_memory(monkeypatch)
    out = orch.synthesize(_Q(), "Ciao.", 1.0, 0.0,
                          kg_provenance={"origin": CONVERSATIONAL_ORIGIN, "kind": "greeting"})
    assert out.processing_path == CONVERSATIONAL_PATH
    assert out.evidence == []
    assert out.knowledge_gaps == []
    assert out.doubt_reasons == []
    assert out.answer == "Ciao."
    assert out.confidence_score == 1.0


def test_without_the_declaration_retrieval_still_drives_the_path(monkeypatch):
    """Control: the declaration is the only thing that changes the outcome."""
    orch = _orchestrator_with_memory(monkeypatch)
    out = orch.synthesize(_Q(), "Risposta.", 0.6, 0.2, kg_provenance=None)
    assert out.processing_path == "memory_only"
    assert [e.source_type for e in out.evidence] == ["memory_consolidated"]
    assert out.knowledge_gaps == ["gap"]


def test_an_unknown_origin_is_not_treated_as_a_chat_turn(monkeypatch):
    orch = _orchestrator_with_memory(monkeypatch)
    out = orch.synthesize(_Q(), "Risposta.", 0.6, 0.2,
                          kg_provenance={"origin": "something_else"})
    assert out.processing_path == "memory_only"
    assert len(out.evidence) == 1


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.mark.parametrize("question", CHAT_TURNS)
def test_real_chat_turns_declare_the_conversational_path(client, question):
    r = client.post("/api/v1/ask", json={"question": question})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["response_mode"] in ("conversational", "self_reflection")
    assert body["transparency"]["processing_path"] == CONVERSATIONAL_PATH
    assert body["structured_answer"]["processing_path"] == CONVERSATIONAL_PATH
    assert body["structured_answer"]["evidence"] == []
    assert body["provenance"]["origin"] == CONVERSATIONAL_ORIGIN
    assert body["external_sources"] == 0


def test_a_knowledge_question_is_not_labelled_conversational(client):
    r = client.post("/api/v1/ask", json={"question": "cos'è il Python?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transparency"]["processing_path"] != CONVERSATIONAL_PATH
    assert (body.get("provenance") or {}).get("origin") != CONVERSATIONAL_ORIGIN
