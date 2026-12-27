"""With AEON_KNOWLEDGE_QUALITY on, a doubtful relation waits for a person.

Real extractor, acquisition engine, candidate store and graph; the sentences
were written for this file.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.candidate_knowledge import CandidateKnowledge, CandidateKnowledgeStore
from core.knowledge_extraction import build_provenance, extract_knowledge, submit_extracted_knowledge
from core.quality import gate
from core.quality.gate import FLAG, SemanticGate, make_room, met_again
from core.state_manager import get_state

GOOD = "Il telaio Orvex è composto da legno. Quillan è un linguaggio di programmazione."
BAD = "Condividere le password Brisk è una pessima pratica di sicurezza."


def learn(text, source):
    state = get_state()
    result = extract_knowledge(text, source=source)
    # The bonus is the one the reading of files uses.
    summary = submit_extracted_knowledge(state.acquisition, result, source=source, context=text, confidence_bonus=0.2)
    for cid in summary["candidate_ids"]:
        state.acquisition.validate_candidate(cid)
    return [state.candidate_store.get(cid) for cid in summary["candidate_ids"]]


def edges():
    graph = get_state().knowledge_graph
    return {(graph.nodes[e.source_id].label, e.relation_type, graph.nodes[e.target_id].label) for e in graph.edges}


@pytest.fixture
def quality(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


def test_the_gate_is_connected_and_off_by_default(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    assert "RelationValidationEngine" in get_state().acquisition.validation_pipeline.names()
    learned = learn("Zorvio è un linguaggio di programmazione?  La rete Telko non usa la porta 21.", "file:off.txt")
    assert all("da rivedere" not in (c.state_reason or "") for c in learned)


def test_a_plain_relation_still_becomes_knowledge(quality):
    states = {(c.subject, c.predicate): c.state for c in learn(GOOD, "file:good.txt")}
    assert states and "validated" in states.values()
    assert any(p == "is_a" and o == "linguaggio di programmazione" for _, p, o in edges())


def test_a_doubtful_relation_waits_and_says_why(quality):
    state = get_state()
    candidate = state.acquisition.submit_candidate(
        subject="Condividere le password Brisk", predicate="is_a", object="pratica di sicurezza", source="file:bad.txt",
        extraction_confidence=0.9, evidence=[BAD], context=BAD, provenance=[build_provenance("file:bad.txt", excerpt=BAD)])
    before = edges()
    assert state.acquisition.validate_candidate(candidate.id) == "pending"
    assert edges() == before, "nothing enters the graph"
    assert state.candidate_store.get(candidate.id) is not None, "and nothing is thrown away"
    assert not state.quality.assess_candidate(candidate).verdict == "valid"
    # A person says it is right: the same candidate can now become knowledge.
    assert state.quality.ledger.review(candidate.id, "confirmed", "anna")["decision"] == "confirmed"
    assert state.acquisition.validate_candidate(candidate.id) == "validated"


def held(subject, sentence):
    """A relation the gate keeps waiting, as the panel shows it."""
    state = get_state()
    candidate = state.acquisition.submit_candidate(
        subject=subject, predicate="is_a", object="pratica di sicurezza", source="file:held.txt",
        extraction_confidence=0.9, evidence=[sentence], context=sentence,
        provenance=[build_provenance("file:held.txt", excerpt=sentence)])
    assert state.acquisition.validate_candidate(candidate.id) == "pending"
    shown = {a["item"]: a for a in state.quality.anomalies(category="waiting", status="open", limit=500)["items"]}
    assert candidate.id in shown and shown[candidate.id]["reason"] and shown[candidate.id]["evidence"] == sentence
    return state, candidate


def test_what_waits_is_shown_and_a_yes_lets_it_in(quality):
    state, candidate = held("Condividere le password Orvex", "Condividere le password Orvex è una pessima pratica di sicurezza.")
    done = state.quality.review(candidate.id, "confirmed", "anna")
    assert done["state"] == "validated" and ("Condividere le password Orvex", "is_a", "pratica di sicurezza") in edges()
    assert not [a for a in state.quality.anomalies(category="waiting", limit=500)["items"] if a["item"] == candidate.id]


def test_a_corrected_one_enters_in_place_of_the_one_that_waits(quality):
    sentence = "La telematica Orvex si basa sulla convergenza tra informatica e telecomunicazioni."
    state = get_state()
    candidate = state.acquisition.submit_candidate(
        subject="telematica Orvex", predicate="based_on", object="convergenza", source="file:held.txt",
        extraction_confidence=0.9, evidence=[sentence], context=sentence,
        provenance=[build_provenance("file:held.txt", excerpt=sentence)])
    assert state.acquisition.validate_candidate(candidate.id) == "pending"
    assert state.quality.correct(candidate.id, "anna")["corrected"]
    assert ("telematica Orvex", "based_on", "convergenza tra informatica e telecomunicazioni") in edges()
    left = state.candidate_store.get(candidate.id)
    assert left.state == "rejected" and left.state_reason.startswith("sostituita")


def test_a_no_keeps_it_out_and_on_record(quality):
    state, candidate = held("Condividere le password Telko", "Condividere le password Telko è una pessima pratica di sicurezza.")
    before = edges()
    assert state.quality.review(candidate.id, "rejected", "anna")["state"] == "rejected"
    assert edges() == before and state.candidate_store.get(candidate.id).state_reason == "respinta da una persona"
    assert state.quality.ledger.history(candidate.id)[-1]["by"] == "anna"


def test_a_description_written_by_aeon_never_lets_a_relation_in(quality):
    written = "«Orvex» è un concetto emergente rilevato nel contenuto analizzato."
    candidate = SimpleNamespace(id="g1", subject="Orvex", predicate="is_a", object="concetto emergente", evidence=[written])
    report = get_state().quality.assess_candidate(candidate)
    assert report.verdict != "valid" and "generata" in " ".join(f.reason for f in report.findings)


def full_archive(size=5):
    store = CandidateKnowledgeStore(max_size=size)
    for i in range(size):
        known = CandidateKnowledge(subject=f"s{i}", predicate="is_a", object="cosa")
        store.add(known)
        store.update_state(known.id, "validated")
    return store


def test_a_full_archive_still_takes_new_candidates(quality):
    """The archive never drops a validated candidate: once they filled it, every new
    one was dropped on arrival and nothing more was learned."""
    store = full_archive()
    make_room(store)
    newcomers = [CandidateKnowledge(subject=f"nuovo {i}", predicate="is_a", object="cosa") for i in range(20)]
    for new in newcomers:
        store.add(new)
    assert all(store.get(n.id) for n in newcomers) and store.validated() == 5


def test_the_limit_still_holds_for_what_can_be_dropped(quality, monkeypatch):
    monkeypatch.setattr(gate, "ROOM", 3)
    store = full_archive()
    make_room(store)
    for i in range(20):
        store.add(CandidateKnowledge(subject=f"nuovo {i}", predicate="is_a", object="cosa"))
    assert len(store.all()) == 8 and store.validated() == 5


def test_every_validation_and_every_start_make_room(quality):
    store = full_archive()
    SemanticGate(get_state().quality).validate(store.all()[0], SimpleNamespace(store=store))
    assert store.max_size > 5
    state = get_state()
    state.candidate_store.max_size = 1
    state.restore()
    assert state.candidate_store.max_size > 1


def test_off_the_archive_keeps_its_old_limit(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    store = full_archive()
    make_room(store)
    assert store.max_size == 5


def test_a_check_that_breaks_is_not_a_yes(quality):
    class Broken:
        def assess_candidate(self, candidate):
            raise RuntimeError("no index")

    result = SemanticGate(Broken()).validate(object(), None)
    assert result.status == "pending" and "non riuscito" in result.reason


@pytest.mark.parametrize("source,sentence,counted", [
    ("file:one.txt", "Il telaio Orvex è composto da legno.", False),
    ("file:two.txt", "Il telaio Orvex è composto da legno.", False),
    ("file:two.txt", "Secondo gli artigiani il telaio Orvex è composto da legno.", True),
    ("concept_learning_engine", "Un telaio Orvex è composto da legno.", False),
])
def test_only_a_different_document_counts_as_a_confirmation(quality, source, sentence, counted):
    store = get_state().candidate_store
    first = "Il telaio Orvex è composto da legno."
    candidate = get_state().acquisition.submit_candidate(
        subject=f"telaio {source} {counted} {len(sentence)}", predicate="composed_of", object="legno", source="file:one.txt",
        extraction_confidence=0.9, evidence=[first], provenance=[build_provenance("file:one.txt", excerpt=first)])
    hits, before = candidate.source_hits, candidate.independent_sources
    met_again(store, candidate, build_provenance(source, excerpt=sentence), sentence)
    assert candidate.independent_sources == before + (1 if counted else 0)
    assert candidate.source_hits == hits + 1, "every encounter is still recorded"
    assert [p.source for p in candidate.provenance] == ["file:one.txt"] + ([source] if source != "file:one.txt" else [])


def test_reading_the_same_file_twice_confirms_nothing(quality):
    text = "Il tornio Velda è composto da ghisa."
    first = learn(text, "file:velda.txt")
    again = submit_extracted_knowledge(get_state().acquisition, extract_knowledge(text), source="file:velda.txt")
    assert first and again["candidates_duplicated"] >= 1
    assert all(c.independent_sources == 1 for c in first)


def test_off_the_old_count_is_unchanged(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    state = get_state()
    candidate = state.acquisition.submit_candidate(subject="tornio vecchio", predicate="composed_of", object="ghisa",
                                                   source="file:one.txt", extraction_confidence=0.9, evidence=["x"])
    before = candidate.independent_sources
    met_again(state.candidate_store, candidate, build_provenance("file:one.txt"), "x")
    assert candidate.independent_sources == before + 1


def test_the_launcher_turns_the_checks_on_and_can_turn_them_off():
    from pathlib import Path

    script = (Path(__file__).resolve().parents[2] / "run.sh").read_text(encoding="utf-8")
    assert 'export AEON_KNOWLEDGE_QUALITY="${AEON_KNOWLEDGE_QUALITY:-1}"' in script


@pytest.mark.parametrize("writer,expected", [(True, "record"), (False, "census")])
def test_the_background_check_writes_only_when_it_may(monkeypatch, writer, expected):
    import asyncio

    import main

    done = []
    monkeypatch.setattr(main, "_QUALITY_FIRST_SECONDS", 0.0)
    monkeypatch.setattr(main, "is_canonical_writer", lambda: writer)
    monkeypatch.setattr(main, "maintenance_mode", lambda: False)
    monkeypatch.setattr(main.gs, "quality", SimpleNamespace(
        record=lambda: done.append("record"), census=lambda: done.append("census")), raising=False)

    async def once():
        task = asyncio.create_task(main.quality_loop())
        for _ in range(100):
            await asyncio.sleep(0.01)
            if done:
                break
        task.cancel()

    asyncio.run(once())
    assert done == [expected]
