"""What ALIE learns about words: candidates, decisions, versions, and a file nobody can break."""
import json
import os

import pytest

from core.linguistic.engine import ALIE
from core.linguistic.learning import LexicalLearningEngine
from core.linguistic.registry import (
    ARTIFACT,
    CANDIDATE,
    DEPRECATED,
    DISPUTED,
    RECORD_TYPES,
    VERIFIED,
    LinguisticRegistry,
    RegistryError,
)
from core.state_artifacts import SIDECAR_REGISTRY, state_artifact_path


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path))
    return LinguisticRegistry()


def learn(registry, text, source="file:libro.pdf"):
    alie = ALIE(extra=registry.senses(), expressions=registry.expressions())
    LexicalLearningEngine(registry).learn(alie, alie.process(text), source)
    return alie


def acronym(registry):
    learn(registry, "Il protocollo usa la Tabella Rotazione Kappa (TRK) per i dati.")
    return registry.records("SYNONYM_RELATION")[0]


# ── what is found ────────────────────────────────────────────────────────────────

def test_an_explained_acronym_is_a_candidate_with_its_sentence(registry):
    r = acronym(registry)
    assert (r["term"], r["data"]["other"], r["data"]["relation"], r["state"]) == ("TRK", "Tabella Rotazione Kappa", "ACRONYM", CANDIDATE)
    assert r["documents"] == ["file:libro.pdf"] and "Rotazione" in r["examples"][0]["sentence"] and r["confidence"] is None
    learn(registry, "Il protocollo usa la Tabella Rotazione Kappa (TRK) per i dati.", "file:altro.pdf")
    again = registry.records("SYNONYM_RELATION")
    assert len(again) == 1 and again[0]["times"] == 2 and len(again[0]["documents"]) == 2


def test_another_name_said_by_the_text(registry):
    learn(registry, "Il World Wide Web, detto anche ragnatela mondiale, collega i siti.")
    r = next(r for r in registry.records() if r["data"].get("relation") == "ALIAS")
    assert (r["term"], r["data"]["other"]) == ("ragnatela mondiale", "World Wide Web")


@pytest.mark.parametrize("text", [
    "Create un file chiamato prova.", "Il server esegue un software chiamato Norvik.", "Il nodo mantiene un database detto Tessar.",
    "Il vaso in cui cresce una sola pianta è chiamato vaso riuscito.", "Il robot era stato chiamato Zeb.", "I robot chiamati veicoli autonomi seguono un percorso.",
])
def test_giving_something_a_name_is_not_a_synonym(registry, text):
    learn(registry, text)
    assert not [r for r in registry.records() if r["data"].get("relation") == "ALIAS"]


@pytest.mark.parametrize("text,pair", [
    ("Il Monte Alto, chiamato Pizzo Nero, domina la valle.", ("Pizzo Nero", "Monte Alto")),
    ("The Norvik Protocol is also called Tessar Protocol.", ("Tessar Protocol", "Norvik Protocol")),
])
def test_a_second_name_of_the_same_thing_is(registry, text, pair):
    learn(registry, text)
    assert pair in {(r["term"], r["data"]["other"]) for r in registry.records() if r["data"].get("relation") == "ALIAS"}


@pytest.mark.parametrize("text", [
    "Il blorfo è la sede del governo.", "La presentazione del progetto è nota in tutto il mondo.", "Il blorfo è frutto di una distrazione.", "Il blorfo è un insieme di ____ e di ____.",
])
def test_which_one_it_is_does_not_say_what_a_word_means(registry, text):
    learn(registry, text)
    assert not registry.records("LEXICAL_ENTRY")


def test_what_the_dictionary_knows_is_not_learned_again(registry):
    learn(registry, "La Central Processing Unit (CPU) esegue i programmi.")
    assert not registry.records()


def test_an_acronym_with_another_meaning_is_disputed(registry):
    learn(registry, "Il Corso Pratico Unico (CPU) comincia lunedì.")
    r = registry.records("SYNONYM_RELATION")[0]
    assert r["state"] == DISPUTED and "CPU" in r["history"][0]["reason"]


def test_a_definition_gives_a_new_term(registry):
    learn(registry, "Zorblax è un linguaggio di programmazione.")
    r = registry.records("LEXICAL_ENTRY")[0]
    assert (r["term"], r["data"]["definition"], r["data"]["category"]) == ("Zorblax", "linguaggio di programmazione", "PROGRAMMING_LANGUAGE")


def test_a_similar_context_never_makes_a_synonym(registry):
    for text in ("Il router invia i pacchetti nella rete.", "Il gateway invia i pacchetti nella rete.") * 5:
        learn(registry, text)
    assert not registry.records("SYNONYM_RELATION") and not registry.records("ENTITY_ALIAS")


def test_unknown_words_are_counted_not_defined(registry):
    learn(registry, "Il blorfo usa la memoria. Il blorfo usa la rete.")
    seen = registry.observations("it")
    assert {"word": "blorfo", "language": "it", "times": 2, "documents": 1} in seen


# ── what a person decides ─────────────────────────────────────────────────────────

def test_only_a_person_puts_a_word_in_the_dictionary(registry):
    r = acronym(registry)
    assert not ALIE(extra=registry.senses()).lexicon.find("TRK")
    out = registry.decide(r["id"], VERIFIED, "anna", "giusto")
    assert out["written"] and out["lexicon_version"] == 1
    alie = ALIE(extra=registry.senses())
    assert alie.synonyms.relation("TRK", "Tabella Rotazione Kappa")["relation"] == "ACRONYM"
    assert "+1" in alie.lexicon.version
    assert registry.get(r["id"])["history"][-1]["by"] == "anna"


def test_a_new_name_joins_a_known_meaning(registry):
    r = registry.propose("SYNONYM_RELATION", "macchina calcolante", "it", {"other": "computer", "relation": "ALIAS", "sense": "computer.device"}, source="person")
    sense = next(m.sense.id for m in ALIE().lexicon.find("computer", "it"))
    registry.decide(r["id"], VERIFIED, "anna", changes={"sense": sense})
    alie = ALIE(extra=registry.senses())
    assert alie.synonyms.relation("macchina calcolante", "computer")["same_meaning"]
    assert alie.synonyms.relation("elaboratore", "computer")["same_meaning"]          # the old names are still there


@pytest.mark.parametrize("kind,term,data,why", [
    ("SYNONYM_RELATION", "CPU", {"other": "computer", "relation": "PART_OF"}, "equivalenti"),
    ("SYNONYM_RELATION", "Zeta", {"other": "", "relation": "ALIAS"}, "altro termine"),
    ("SYNONYM_RELATION", "varco", {"other": "porta", "relation": "ALIAS"}, "più significati"),
    ("SYNONYM_RELATION", "Zeta", {"other": "zeta", "relation": "ALIAS"}, "sé stesso"),
    ("LEXICAL_ENTRY", "Zorblax", {"category": "SOFTWARE"}, "definizione"),
    ("LEXICAL_ENTRY", "Zorblax", {"definition": "una cosa"}, "categoria"),
    ("LEXICAL_ENTRY", "kernel", {"definition": "una cosa", "category": "SOFTWARE"}, "già nel dizionario"),
    ("LEXICAL_ENTRY", "Zorblax", {"definition": "una cosa", "category": "SOFTWARE", "wider": "non.esiste"}, "non esiste"),
    ("PREDICATE_DEFINITION", "zorblare", {"expression": "zorblare >", "predicate": "INVENTATA"}, "relazione del vocabolario"),
])
def test_a_wrong_record_cannot_enter(registry, kind, term, data, why):
    r = registry.propose(kind, term, "it", data, source="person")
    with pytest.raises(RegistryError, match=why):
        registry.decide(r["id"], VERIFIED, "anna")
    assert registry.get(r["id"])["state"] == CANDIDATE and registry.version == 0


def test_a_verb_linked_to_a_relation_is_then_read(registry):
    text = "Il gestore zorbla la memoria."
    r = registry.propose("PREDICATE_DEFINITION", "gestire", "it", {"expression": "coordinare >", "predicate": ""}, source="person")
    registry.decide(r["id"], VERIFIED, "anna", changes={"expression": "scandire >", "predicate": "CONTROLS"})
    before, after = ALIE().process("L'orologio scandisce il tempo."), ALIE(expressions=registry.expressions()).process("L'orologio scandisce il tempo.")
    assert not before.relations and after.relations[0].predicate == "CONTROLS", text


def test_nothing_is_deleted_and_a_decision_needs_a_name(registry):
    r = acronym(registry)
    with pytest.raises(RegistryError):
        registry.decide(r["id"], VERIFIED, "")
    registry.decide(r["id"], DEPRECATED, "anna", "sbagliato")
    with pytest.raises(RegistryError):
        registry.decide(r["id"], VERIFIED, "anna")                                   # a withdrawn record is first reopened
    registry.decide(r["id"], CANDIDATE, "anna", "ci ripenso")
    assert [h["state"] for h in registry.get(r["id"])["history"]] == [CANDIDATE, DEPRECATED, CANDIDATE]


def test_every_change_of_the_dictionary_can_be_undone(registry):
    r = acronym(registry)
    registry.decide(r["id"], VERIFIED, "anna")
    registry.decide(r["id"], DISPUTED, "anna", "dubbio")
    assert registry.version == 2 and not registry.senses()
    out = registry.rollback(1, "anna")
    assert out["moved"] == 1 and registry.version == 3 and registry.get(r["id"])["state"] == VERIFIED
    registry.rollback(0, "anna")
    assert not registry.senses() and len(registry.versions()) == 4 and not registry.problems()


def test_a_whole_document_can_be_withdrawn(registry):
    learn(registry, "Il modulo usa la Tabella Rotazione Kappa (TRK) e la Lista Attesa Blu (LAB).", "file:sbagliato.pdf")
    learn(registry, "Il modulo usa la Lista Attesa Blu (LAB).", "file:buono.pdf")
    assert registry.withdraw("file:sbagliato.pdf", "anna") == 1
    assert {r["term"]: r["state"] for r in registry.records()} == {"TRK": DEPRECATED, "LAB": CANDIDATE}


# ── the file ────────────────────────────────────────────────────────────────────

def test_it_survives_a_restart(registry):
    r = acronym(registry)
    registry.decide(r["id"], VERIFIED, "anna")
    fresh = LinguisticRegistry()
    assert fresh.version == 1 and fresh.get(r["id"])["state"] == VERIFIED and not fresh.problems()


def test_an_unreadable_file_is_reported_and_never_overwritten(registry):
    path = state_artifact_path(ARTIFACT)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for broken in ("{ rotto", json.dumps({"schema": "linguistic-registry/99", "records": {}})):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(broken)
        fresh = LinguisticRegistry()
        fresh.propose("LEXICAL_ENTRY", "Zorblax", "it", {}, source="x")
        assert fresh.save() == {"written": False, "reason": "registry_unreadable"} and fresh.problems()
        with open(path, encoding="utf-8") as fh:
            assert fh.read() == broken


def test_only_the_registry_writes_its_file():
    assert SIDECAR_REGISTRY[ARTIFACT].writers == ("core.linguistic.registry",)


def test_counts_start_again_with_another_engine_and_decisions_stay(registry):
    registry.begin("alie/1")
    r = acronym(registry)
    registry.decide(r["id"], VERIFIED, "anna")
    registry.begin("alie/1")
    assert registry.totals()["analyses"]["texts"] == 1
    registry.begin("alie/2")
    assert registry.totals() == {} and registry.get(r["id"])["times"] == 0 and registry.get(r["id"])["state"] == VERIFIED


def test_both_readings_of_a_relation_are_kept(registry):
    first = {"verdict": "confirmed", "decision": "READY", "reading": "A | USES | B | FACT", "reason": ""}
    assert registry.interpret("c1", first) is None
    assert registry.interpret("c1", {**first, "engine": "altro"}) is None              # same reading: nothing new to say
    before = registry.interpret("c1", {**first, "verdict": "refuted", "reason": "negata"})
    assert before["verdict"] == "confirmed" and [x["verdict"] for x in registry.interpretations("c1")] == ["confirmed", "refuted"]
    assert [k for k, _ in registry.reread()] == ["c1"]


def test_the_kinds_of_record_of_the_specification():
    assert set(RECORD_TYPES) == set("""LEXICAL_ENTRY LEXICAL_SENSE LEMMA SYNONYM_RELATION LEXICAL_VARIANT SEMANTIC_RELATION GRAMMATICAL_RULE PREDICATE_DEFINITION
    ENTITY_ALIAS LANGUAGE_PROFILE LINGUISTIC_OBSERVATION LINGUISTIC_ANALYSIS DISAMBIGUATION_RESULT LEXICAL_SOURCE LEXICON_VERSION""".split())
    assert {layer for layer, _ in RECORD_TYPES.values()} == {"lexical", "interpretation"}


def test_the_usual_language_is_that_of_most_of_the_text(registry):
    registry = LinguisticRegistry()
    assert registry.usual_language() == ""
    registry.read("file:a.txt", 300, language="it")
    registry.read("file:b.txt", 100, language="en")
    registry.read("file:c.txt", 900)                       # a language it does not recognise is not counted
    assert registry.usual_language() == "it"
    assert registry.documents()["file:a.txt"]["languages"] == {"it": 300}


def test_a_text_that_breaks_the_reader_does_not_stop_the_others(registry, monkeypatch):
    from core.linguistic.service import LinguisticService

    service = LinguisticService(lambda: None, lambda: None, lambda: None, registry=registry)
    alie, read = service.alie, []

    def process(text, *rest, **more):
        if "guasto" in text:
            raise IndexError("list index out of range")
        read.append(text)
        return type(alie).process(alie, text, *rest, **more)

    monkeypatch.setattr(alie, "process", process)
    service._study = {"running": True, "done": 0, "total": 3, "error": ""}
    service._read_all({"a": "Il router usa la rete.", "b": "Questo è un guasto.", "c": "Python è un linguaggio."})
    assert read == ["Il router usa la rete.", "Python è un linguaggio."]
    assert service._study == {"running": False, "done": 3, "total": 3, "error": "1 pezzo di testo non è stato letto (IndexError)"}
