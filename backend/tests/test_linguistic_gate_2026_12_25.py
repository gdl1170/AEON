"""With AEON_LINGUISTIC_ENGINE on, AEON learns what the sentences say. Off, nothing changes.

Real extractor, acquisition engine, candidate store and graph; the sentences were
written for this file.
"""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from core.knowledge_extraction import build_provenance, extract_knowledge, record_evidence, submit_extracted_knowledge
from core.linguistic.confidence import LinguisticConfidenceEngine
from core.linguistic.gate import FLAG, LinguisticGate, read_along
from core.state_manager import get_state

TEXT = "Il telaio Orvex è composto da legno. Il kernel Vexil gestisce la memoria del computer."


@pytest.fixture
def linguistic(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


def learn(text, source):
    state = get_state()
    summary = submit_extracted_knowledge(state.acquisition, extract_knowledge(text, source=source), source=source, context=text, confidence_bonus=0.2)
    for cid in summary["candidate_ids"]:
        state.acquisition.validate_candidate(cid)
    return [state.candidate_store.get(cid) for cid in summary["candidate_ids"]]


def submit(subject, predicate, obj, sentence, source="file:held.txt"):
    state = get_state()
    c = state.acquisition.submit_candidate(subject=subject, predicate=predicate, object=obj, source=source, extraction_confidence=0.9, evidence=[sentence],
                                           context=sentence, provenance=[build_provenance(source, excerpt=sentence)])
    return state, c


def edges():
    graph = get_state().knowledge_graph
    return {(graph.nodes[e.source_id].label, e.relation_type, graph.nodes[e.target_id].label) for e in graph.edges}


def test_off_by_default_and_nothing_changes(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    state = get_state()
    assert "LinguisticInterpretation" in state.acquisition.validation_pipeline.names()
    result = extract_knowledge(TEXT, source="file:off.txt")
    assert read_along(state.acquisition, result, "file:off.txt") is result
    _, c = submit("rete Orvex", "uses", "porta 21", "La rete Orvex non usa la porta 21.", "file:off.txt")
    assert "lettura da rivedere" not in (state.candidate_store.get(c.id).state_reason or "")
    assert LinguisticGate(None).validate(c, None).status == "pass"
    assert not state.linguistic.registry.documents()


def test_a_negated_relation_waits_and_says_why(linguistic):
    state, c = submit("rete Telko", "uses", "porta 21", "La rete Telko non usa la porta 21.")
    before = edges()
    assert state.acquisition.validate_candidate(c.id) == "pending"
    assert edges() == before and state.candidate_store.get(c.id) is not None
    shown = next(a for a in state.quality.anomalies(category="waiting", status="open", limit=500)["items"] if a["item"] == c.id)
    assert "negato" in shown["reason"], "a person sees why in the quality panel"


def test_a_cut_relation_is_shown_with_its_whole_version(linguistic):
    state, c = submit("kernel Orvex", "controls", "memoria", "Il kernel Orvex gestisce la memoria del computer.")
    assert state.acquisition.validate_candidate(c.id) == "pending"
    shown = next(a for a in state.quality.anomalies(category="waiting", status="open", limit=500)["items"] if a["item"] == c.id)
    assert shown["proposal"]["object"] == "memoria del computer"
    assert state.quality.correct(c.id, "anna")["corrected"]
    assert any(s == "kernel Orvex" and o == "memoria del computer" for s, _, o in edges())


@pytest.mark.parametrize("subject,predicate,obj,sentence", [
    ("Orvex", "uses", "rete", "Orvex potrebbe usare la rete."),
    ("Orvex", "created", "Quillan", "Orvex è stato creato da Quillan."),
    ("Orvex", "uses", "rete", "Orvex e la rete dei Quillan"),
    ("driver", "uses", "protocollo", "Il driver usa il protocollo."),        # said plainly, but which protocol?
])
def test_what_the_sentence_does_not_say_whole_and_as_a_fact_waits(linguistic, subject, predicate, obj, sentence):
    candidate = submit(subject, predicate, obj, sentence)[1]
    judged = get_state().linguistic.judge(candidate)
    assert candidate and not judged["passes"] and judged["reason"]


def test_what_it_says_plainly_enters(linguistic):
    state, c = submit("telaio Brisk", "composed_of", "legno", "Il telaio Brisk è composto da legno.")
    assert state.acquisition.validate_candidate(c.id) == "validated"
    assert ("telaio Brisk", "composed_of", "legno") in edges()


def test_a_vague_relation_is_not_a_false_one(linguistic):
    """"trasporta" has no relation in the vocabulary: that something acts on something is said, and enters; its negation does not."""
    judge = get_state().linguistic.judge
    said = judge(submit("nastro Orvex", "operates_on", "pacchi", "Il nastro Orvex trasporta i pacchi.")[1])
    assert said["passes"] and said["verdict"] == "generic" and "trasportare" in said["reason"]
    assert not judge(submit("nastro Quill", "operates_on", "pacchi", "Il nastro Quill non trasporta i pacchi.")[1])["passes"]


def test_a_vague_relation_takes_the_name_the_sentence_gives_it(linguistic):
    state = get_state()
    result = extract_knowledge("La pirateria Orvex danneggia le aziende.", source="file:z.txt")
    vague = result.relations[0].__class__("pirateria Orvex", "operates_on", "aziende", 0.6, "", "La pirateria Orvex danneggia le aziende.")
    from dataclasses import replace
    read = read_along(state.acquisition, replace(result, relations=[vague]), "file:z.txt").relations
    assert [(r.subject, r.predicate, r.object) for r in read] == [("pirateria Orvex", "affects", "aziende")]


def test_a_yes_of_a_person_counts_more(linguistic):
    state, c = submit("rete Kappa", "uses", "porta 21", "La rete Kappa non usa la porta 21.")
    assert state.acquisition.validate_candidate(c.id) == "pending"
    state.quality.ledger.review(c.id, "confirmed", "anna")
    assert state.acquisition.validate_candidate(c.id) == "validated"


def test_a_row_of_a_table_is_not_a_sentence_to_read(linguistic):
    c = SimpleNamespace(id="riga", subject="Quillan", predicate="uses", object="rete", evidence=[record_evidence("tabella.csv", 1, "Quillan", "uses", "rete")])
    assert get_state().linguistic.judge(c)["passes"]


def test_unable_to_read_is_not_a_yes(linguistic):
    class Broken:
        def judge(self, candidate):
            raise RuntimeError("no")

    assert LinguisticGate(Broken()).validate(None, None).status == "pending"


def test_alie_completes_what_was_cut_and_adds_what_was_missed(linguistic):
    learned = {(c.subject, c.predicate, c.object): c for c in learn("Il driver Velmar implementa il protocollo Orvex. Il kernel Velmar gestisce la memoria del computer.", "file:nuovo.txt")}
    assert ("Velmar", "implements", "Orvex") in learned, "a relation the old reader has no name for"
    assert ("kernel Velmar", "manages", "memoria del computer") in learned
    assert not [k for k in learned if k[2] == "memoria"]
    c = learned[("Velmar", "implements", "Orvex")]
    assert c.evidence == ["Il driver Velmar implementa il protocollo Orvex."] and "nuovo.txt" in c.source


@pytest.mark.parametrize("text,relation", [
    ("Il motore Velmar determina la velocità del nastro.", ("motore Velmar", "affects", "velocità del nastro")),
    ("Il forno Norvik dispone di un timer digitale.", ("forno Norvik", "has", "timer digitale")),
    ("Il pistone Kaplan è un componente del motore Velmar.", ("pistone Kaplan", "part_of", "motore Velmar")),
    ("Il forno Norvik fa uso di una pietra refrattaria.", ("forno Norvik", "uses", "pietra refrattaria")),
])
def test_the_quality_engine_knows_the_verbs_alie_reads(linguistic, text, relation):
    assert relation in {(c.subject, c.predicate, c.object) for c in learn(text, "file:verbi.txt") if c.state == "validated"}


def test_alie_proposes_nothing_it_has_a_doubt_on(linguistic, monkeypatch):
    state = get_state()
    monkeypatch.setattr(state.linguistic, "_accepts", lambda *relation: True)
    result = extract_knowledge("Il programma implementa il protocollo Tessar.", source="file:dubbio.txt")
    assert not [r for r in read_along(state.acquisition, result, "file:dubbio.txt").relations if r.predicate == "implements"]


def test_the_quality_engine_has_the_last_word_on_what_alie_proposes(linguistic, monkeypatch):
    state = get_state()
    text = "Il driver Norvik implementa il protocollo Tessar."
    result = extract_knowledge(text, source="file:y.txt")

    def refused():
        return state.linguistic.registry.totals()["proposals"].get("non accettate dalla qualità", 0)

    before = refused()
    monkeypatch.setattr(state.linguistic, "_accepts", lambda *relation: False)
    assert not [r for r in read_along(state.acquisition, result, "file:y.txt").relations if r.predicate == "implements"]
    assert refused() == before + 1, "it is counted, not hidden"


def test_every_relation_still_goes_through_the_candidates(linguistic):
    before = len(get_state().candidate_store.all())
    learned = learn("Il driver Tessel implementa il protocollo Brisk.", "file:canale.txt")
    assert learned and len(get_state().candidate_store.all()) >= before + len(learned)
    graph = get_state().knowledge_graph
    entered = [e for e in graph.edges if graph.nodes[e.source_id].label == "driver Tessel"]
    assert all(any(str(r).startswith("validated:") for r in e.rules) for e in entered)


def test_a_way_of_reading_nobody_measured_proposes_nothing(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    monkeypatch.setattr(LinguisticConfidenceEngine, "value", lambda self, component, way: (None, 0))
    result = extract_knowledge("Il driver Zelko implementa il protocollo Brisk.", source="file:x.txt")
    out = read_along(get_state().acquisition, result, "file:x.txt")
    assert not [r for r in out.relations if r.predicate == "implements"]


def test_another_reading_is_kept_with_the_first(linguistic):
    state, c = submit("Vantor", "uses", "rete locale", "Il robot Vantor usa la rete locale.")
    service = state.linguistic
    history = len(state.memory.historical.records)
    assert service.judge(c)["passes"]
    c.evidence = ["Il robot Vantor non usa la rete locale."]
    assert not service.judge(c)["passes"]
    kept = service.registry.interpretations(c.id)
    assert [k["verdict"] for k in kept] == ["confirmed", "refuted"] and all(k["engine"] for k in kept)
    record = state.memory.historical.records[-1]
    assert len(state.memory.historical.records) == history + 1 and record["event_type"] == "linguistic_reinterpretation" and "prima" in record["description"]


def test_the_meaning_given_to_a_word_is_kept_with_its_reading_and_so_is_its_correction(linguistic, monkeypatch):
    from core.linguistic.context import ContextDisambiguationEngine

    state, c = submit("Access", "uses", "tabella", "Il docente usa una tabella con Access.")
    service, resolve = state.linguistic, ContextDisambiguationEngine.resolve

    def wrong(self, *args, **more):                                # the first reading takes the plain word
        r = resolve(self, *args, **more)
        if r.term == "Access":
            r.selected, r.reason = "access.entry", "letto come parola comune"
        return r

    monkeypatch.setattr(ContextDisambiguationEngine, "resolve", wrong)
    service.judge(c)
    monkeypatch.setattr(ContextDisambiguationEngine, "resolve", resolve)
    service.alie.forget()
    service.judge(c)
    first, then = service.registry.interpretations(c.id)
    assert (first["meanings"]["Access"], then["meanings"]["Access"]) == ("access.entry", "access.software") and first["why"]["Access"] and then["why"]["Access"]
    said = state.memory.historical.records[-1]["description"]
    assert "«Access»" in said and "access.entry" in said and "access.software" in said


def test_reading_teaches_words_without_touching_the_graph(linguistic):
    state = get_state()
    result = extract_knowledge("La Tabella Rotazione Kappa (TRK) contiene i dati della rete. Il telaio Sigma usa la Tabella Rotazione Kappa (TRK).", source="file:parole.txt")
    before = edges()
    read_along(state.acquisition, result, "file:Parole.txt")
    assert edges() == before
    r = next(r for r in state.linguistic.registry.records("SYNONYM_RELATION") if r["term"] == "TRK")
    assert r["state"] == "LEXICAL_CANDIDATE" and r["documents"] == ["file:parole.txt"]


def test_the_report_on_old_knowledge_changes_nothing(linguistic):
    state = get_state()
    for subject, predicate, obj, sentence in (("motore Orvex", "uses", "rete", "Il motore Orvex usa la rete."), ("foglio elettronico", "uses", "memoria", "Il foglio elettronico usa la memoria."),
                                              ("foglio di calcolo", "uses", "memoria", "Il foglio di calcolo usa la memoria.")):
        _, c = submit(subject, predicate, obj, sentence, "file:vecchio.txt")
        state.acquisition.validate_candidate(c.id)
    graph = state.knowledge_graph
    before = [(e.id, e.relation_type, list(e.evidence), e.obsolete) for e in graph.edges], sorted(n.label for n in graph.nodes.values())
    out = state.linguistic.report()
    assert out["applied"] == 0 and out["relations_read"] >= 3 and sum(out["verdicts"].values()) == out["relations_read"]
    assert ["foglio di calcolo", "foglio elettronico"] in [i["nodes"] for i in out["groups"]["same_thing"]["items"]]
    assert ([(e.id, e.relation_type, list(e.evidence), e.obsolete) for e in graph.edges], sorted(n.label for n in graph.nodes.values())) == before
    assert state.linguistic.report() is out, "made once per state of the graph"


def test_a_verified_word_changes_the_next_reading(linguistic):
    state = get_state()
    r = state.linguistic.registry.propose("SYNONYM_RELATION", "macinino", "it", {"other": "computer", "relation": "ALIAS"}, source="person")
    assert not state.linguistic.alie.lexicon.find("macinino")
    state.linguistic.registry.decide(r["id"], "LEXICAL_VERIFIED", "anna")
    assert state.linguistic.alie.synonyms.relation("macinino", "computer")["same_meaning"]


@pytest.mark.parametrize("switch,wanted", [("0", ("", "")), ("1", ("born_in", ""))])
def test_a_table_uses_the_new_relations_only_with_the_switch_on(monkeypatch, switch, wanted):
    from core.knowledge_extraction import _resolve_record_predicate
    from core.relation_validator import RelationValidator

    monkeypatch.setenv("AEON_LINGUISTIC_ENGINE", switch)
    predicate, reason = _resolve_record_predicate("born in", RelationValidator())
    assert predicate == wanted[0] and bool(reason) is not bool(predicate)


@pytest.mark.parametrize("panel", ["alie", "study"])
def test_the_two_engines_never_wait_for_each_other(linguistic, panel):
    """The quality engine asks ALIE to read while it judges; the panel asks ALIE, that looks at the sources of the quality engine."""
    state, judging, done = get_state(), threading.Event(), []

    def judge():
        with state.quality._lock:
            judging.set()
            time.sleep(0.3)
            done.append(state.linguistic.statements("Il router usa la rete locale."))

    first = threading.Thread(target=judge, daemon=True)
    first.start()
    judging.wait(5)
    threading.Thread(target=(lambda: state.linguistic.alie) if panel == "alie" else state.linguistic.study_documents, daemon=True).start()
    first.join(10)
    assert done, "each holds what the other waits for: AEON would stop answering"


def test_a_question_and_a_new_fact_can_meet_in_the_semantic_memory():
    """Under load a search met a concept being added and failed: "dictionary changed size during iteration"."""
    from core.semantic_graph import SemanticGraph

    class Growing(SimpleNamespace):
        @property
        def embedding(self):
            graph.concepts.setdefault("new", first)
            return np.ones(4)

    graph = SemanticGraph()
    first = Growing(label="router", confidence=0.5)
    graph.concepts["first"] = first
    assert graph.search(np.ones(4)) == [first] and graph.find_concept("router") is first


@pytest.mark.parametrize("fact,question,said,never", [
    ("Il Lago Verdino si trova vicino a Siena.", "Dove si trova il Lago Verdino?", "vicino a Siena", "collocazione"),
    ("Marta Zeni nacque a Lucca.", "Dove è nata Marta Zeni?", "nascita Lucca", "Non lo so"),
    ("Il programma Norvik gira su Linux.", "Su cosa gira Norvik?", "su Linux", "Non lo so"),
])
def test_what_is_learned_is_also_what_is_answered(linguistic, monkeypatch, fact, question, said, never):
    """An answer reads the sentence again before it trusts a relation: it must read it as it was learned."""
    from fastapi.testclient import TestClient

    import main

    monkeypatch.setenv("AEON_KNOWLEDGE_QUALITY", "1")
    client = TestClient(main.app, base_url="http://127.0.0.1")
    client.post("/api/v1/knowledge/learn", json={"text": fact, "source": "prova.txt"})
    answer = client.post("/api/v1/ask", json={"question": question}).json()["answer"]
    assert said in answer and never not in answer, answer


def test_a_relation_the_sentence_denies_is_no_longer_answered(linguistic):
    from core.relation_verbalizer import is_affirmed, normalize_relation

    edge = {"relation_type": "located_in", "direction": "out", "target": "Siena", "evidence": "Il Lago Orlano si trova vicino a Siena."}
    now = normalize_relation(edge, "Lago Orlano")
    assert is_affirmed(now, "Lago Orlano") and now["relation_type"] == "near", "what an older reader wrote is said as the sentence says it"


def test_the_new_fact_goes_to_the_thing_and_not_to_its_description(linguistic):
    learn("Il programma Zentar gestisce la memoria del computer.", "file:nomi.txt")
    assert ("Zentar", "manages", "memoria del computer") in edges() and not [e for e in edges() if e[0] == "programma Zentar"]


def test_two_verbs_of_one_subject_are_two_facts(linguistic, monkeypatch):
    """The quality checks look at where the words stand; who does what is for the grammar to say."""
    monkeypatch.setenv("AEON_KNOWLEDGE_QUALITY", "1")
    learn("Paolo Zerbi nacque a Lucca e morì a Siena.", "file:vite.txt")
    learn("La cartella Zentar è un contenitore che permette di ordinare i documenti.", "file:cartelle.txt")
    assert {("Paolo Zerbi", "born_in", "Lucca"), ("Paolo Zerbi", "died_in", "Siena")} <= set(edges())
    assert get_state().quality.assess("Paolo Zerbi", "died_in", "Siena", ["Paolo Zerbi nacque a Lucca e morì a Siena."]).verdict == "valid"
    monkeypatch.setenv(FLAG, "0")
    assert get_state().quality.assess("Paolo Zerbi", "died_in", "Siena", ["Paolo Zerbi nacque a Lucca e morì a Siena.", ""]).verdict != "valid"


@pytest.mark.parametrize("fact,question,said", [
    ("La libreria Velmar implementa il protocollo Orvex.", "Cosa implementa Velmar?", "implementa"),
    ("Il router Kelvar è collegato al modem Trixal.", "A cosa è collegato Kelvar?", "collegato a Trixal"),
    ("Il farmaco Morvax previene la febbre gialla.", "Cosa previene Morvax?", "febbre gialla"),
    ("Tessar runs on Linux.", "Su cosa gira Tessar?", "Linux"),
    ("Il paese di Orlago si trova vicino a Pisa.", "Dov'è Orlago?", "vicino a Pisa"),
])
def test_a_question_finds_the_relation_whose_verb_it_uses(linguistic, monkeypatch, fact, question, said):
    from fastapi.testclient import TestClient

    import main

    monkeypatch.setenv("AEON_KNOWLEDGE_QUALITY", "1")
    client = TestClient(main.app, base_url="http://127.0.0.1")
    client.post("/api/v1/knowledge/learn", json={"text": fact, "source": "prova.txt"})
    answer = client.post("/api/v1/ask", json={"question": question}).json()["answer"]
    assert said in answer and "Non lo so" not in answer, answer


def test_a_question_is_not_an_order(linguistic):
    from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory

    asked = {q: CognitiveQueryRouter().route(q).category == QueryCategory.GENERATION for q in ("Cos'è un prototipo?", "Chi implementa Orvex?", "Scrivi un prototipo in Python")}
    assert list(asked.values()) == [False, False, True]
