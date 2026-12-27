"""Abstention, causal chains, stage events, yes/no predicates and upload hygiene.

Real objects throughout: a real KnowledgeGraph, the real census classifier, the
real KAE for CSV. The end-to-end /ask behaviour needs the real encoder and is
measured separately; here each contract is pinned where it is decided.
"""
from __future__ import annotations

import ast
import json
from types import SimpleNamespace

import pytest

from core.answer_stage_events import STAGES, StageContext, StageEmitter, question_id
from core.causal_chain import COMPLETE, INCOMPLETE, build_causal_chain, parse_why_question
from core.cognitive_router import (
    CognitiveRouter,
    _restore_truncated_terms,
    _topic_named_in_query,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.event_bus import EventBus
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_explanation import (
    ABSTENTION_LEAD,
    KnowledgeState,
    KnowledgeStatus,
    build_refusal_answer,
)
from core.knowledge_extraction import (
    clean_evidence_sentence,
    extract_knowledge,
    read_structured_csv,
    structured_triple_columns,
)
from core.knowledge_intent_classifier import (
    find_node_by_number_variant,
    italian_number_variants,
    resolve_bare_concept,
    resolve_question_entity,
)
from core.relation_verbalizer import (
    NOT_CONFIRMED_LEAD,
    focus_predicates,
    relations_sentence,
    verb_from_evidence,
    yes_no_lead,
)
from core.source_continuum import source_label


def _graph(*triples):
    """Edges as the consolidation path leaves them: rule marker plus sentence."""
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(triples):
            source = kg.add_node(subject)
            target = kg.add_node(obj)
            assert kg.add_edge(source, target, predicate, confidence=0.6, source="file:doc.txt",
                               evidence=[evidence], rules=[f"validated:c{index}"]) is not None
    return kg


LEAF = (
    ("foglia", "contains", "clorofilla", "La foglia contiene la clorofilla."),
    ("clorofilla", "operates_on", "luce verde", "La clorofilla riflette la luce verde."),
)


# ── Abstention ─────────────────────────────────────────────────────────────

def test_the_lead_is_the_promised_sentence():
    assert ABSTENTION_LEAD == (
        "Non lo so. Non ho evidenze sufficienti nel mio grafo per rispondere, e non invento.")


@pytest.mark.parametrize("state", [
    KnowledgeState.UNKNOWN, KnowledgeState.SEMANTIC_SIGNAL, KnowledgeState.INFORMATION])
def test_refusal_opens_with_the_lead_and_keeps_the_diagnosis(state):
    status = KnowledgeStatus(state=state.value)
    answer = build_refusal_answer(status, topic="X")
    assert answer.startswith(ABSTENTION_LEAD)
    assert "Stato della conoscenza su X" in answer
    assert "Evidenze:" in answer


def test_a_conflict_is_declared_not_turned_into_ignorance():
    status = KnowledgeStatus(state=KnowledgeState.CONFLICT.value, conflicting_candidates=1)
    answer = build_refusal_answer(status, topic="X")
    assert ABSTENTION_LEAD not in answer
    assert "in conflitto" in answer


def _router():
    return CognitiveRouter.__new__(CognitiveRouter)


@pytest.mark.parametrize("kwargs", [
    {"missing": ["campionato"], "entities": []},
    {"missing": [], "entities": []},
    {"missing": ["campionato"], "entities": [], "partial_signals": True},
    {"missing": ["pane"], "entities": [], "resolved_concepts": ["pane"]},
])
def test_every_router_abstention_opens_with_the_lead(kwargs):
    assert _router()._build_clean_insufficient_answer(**kwargs).startswith(ABSTENTION_LEAD)


def test_an_abstention_keeps_the_marker_the_benchmark_scores():
    answer = _router()._build_clean_insufficient_answer(["campionato"], [])
    assert "non possiedo ancora conoscenza consolidata" in answer.lower()


def test_a_neighbour_the_question_does_not_name_is_not_claimed_as_known():
    answer = _router()._build_clean_insufficient_answer(
        ["pane"], [], resolved_concepts=["Marina Montanelli"], unresolved_terms=["pane"],
        query="Quanto costerà il pane nel 2090?")
    assert "Marina Montanelli" not in answer
    assert "pane" in answer


def test_a_concept_the_question_names_is_still_declared_known():
    answer = _router()._build_clean_insufficient_answer(
        ["prezzo"], [], resolved_concepts=["Python"], unresolved_terms=["prezzo"],
        query="Qual è il prezzo di Python?")
    assert "Conosco il concetto Python" in answer


def test_graceful_answer_promises_nothing_it_does_not_deliver():
    answer = _router()._build_graceful_no_knowledge_answer(["x"], [], None)
    assert answer.startswith(ABSTENTION_LEAD)
    assert "Ecco cosa ho trovato" not in answer


# ── Tokenising and morphology ──────────────────────────────────────────────

def test_a_word_cut_at_its_accent_is_restored():
    query = "Perché le foglie sono verdi?"
    assert _restore_truncated_terms(["Perch", "foglie", "sono verdi?"], query) == [
        "Perché", "foglie", "sono verdi?"]


def test_a_real_shorter_word_is_not_stretched():
    assert _restore_truncated_terms(["foglia"], "la foglia e il foglietto") == ["foglia"]
    assert _restore_truncated_terms(["fog"], "foglia e foglie") == ["fog"]


@pytest.mark.parametrize("word, expected", [
    ("foglie", "foglia"), ("verdi", "verde"), ("amici", "amico"),
    ("banche", "banca"), ("fiumi", "fiume"), ("casa", "case"),
])
def test_number_variants(word, expected):
    assert expected in italian_number_variants(word)


@pytest.mark.parametrize("word", ["sul", "per", "le", "2090", "web3"])
def test_short_or_non_alphabetic_words_have_no_variant(word):
    assert italian_number_variants(word) == ()


def test_plural_resolves_to_the_existing_singular_node():
    kg = _graph(*LEAF)
    assert resolve_bare_concept("le foglie", kg) == "foglia"
    assert resolve_question_entity("Cosa contengono le foglie?", kg) == "foglia"
    assert _topic_named_in_query("foglia", "Cosa contengono le foglie?")


def test_a_variant_never_invents_a_node():
    kg = _graph(*LEAF)
    assert find_node_by_number_variant(kg, ["alberi"]) is None
    assert resolve_bare_concept("alberi", kg) == ""


def test_two_nodes_for_one_variant_resolve_to_nothing():
    kg = _graph(("casa", "has", "porta", "La casa ha una porta."),
                ("caso", "has", "giudice", "Il caso ha un giudice."))
    assert find_node_by_number_variant(kg, ["case"]) is not None
    assert find_node_by_number_variant(kg, ["casi"]) is not None
    kg2 = _graph(("fiore", "has", "petalo", "Il fiore ha un petalo."),
                 ("fioro", "has", "stelo", "Il fioro ha uno stelo."))
    assert find_node_by_number_variant(kg2, ["fiori"]) is None
    assert resolve_question_entity("Cosa hanno i fiori?", kg2) == ""


def test_the_exact_form_wins_over_a_variant():
    kg = _graph(("foglie", "has", "colore", "Le foglie hanno un colore."),
                ("foglia", "has", "picciolo", "La foglia ha un picciolo."))
    assert resolve_bare_concept("foglie", kg) == "foglie"


# ── Causal chain ───────────────────────────────────────────────────────────

def test_why_question_parsing():
    assert parse_why_question("Perché le foglie sono verdi?") == ("foglie", "verdi")
    assert parse_why_question("perche' l'acqua è blu") == ("acqua", "blu")
    assert parse_why_question("Perché Ultimate Raspberry usa Linux?") is None
    assert parse_why_question("Cosa contiene la foglia?") is None


def test_a_complete_chain_states_only_real_steps():
    chain = build_causal_chain("Perché le foglie sono verdi?", _graph(*LEAF))
    assert chain.status == COMPLETE
    assert chain.hops == 2
    assert [s.sentence() for s in chain.steps] == [
        "foglia contiene clorofilla", "clorofilla riflette luce verde"]
    text = chain.answer()
    assert "2 relazioni con evidenza estratta" in text
    assert "«La foglia contiene la clorofilla.»" in text
    assert "«La clorofilla riflette la luce verde.»" in text


def test_no_step_exists_outside_the_graph():
    kg = _graph(*LEAF)
    held = {(kg.nodes[e.source_id].label, kg.nodes[e.target_id].label) for e in kg.edges}
    chain = build_causal_chain("Perché le foglie sono verdi?", kg)
    assert {(s.subject, s.obj) for s in chain.steps} <= held


def test_an_incomplete_chain_says_so_and_claims_no_link():
    chain = build_causal_chain("Perché la foglia è verde?", _graph(LEAF[0]))
    assert chain.status == INCOMPLETE
    assert chain.hops == 0
    text = chain.answer()
    assert text.startswith(ABSTENTION_LEAD)
    assert "Catena incompleta" in text
    assert "«verde»" in text
    assert text.count("foglia contiene clorofilla") == 1


def test_a_repeated_fact_is_listed_once():
    kg = _graph(LEAF[0], LEAF[0], LEAF[0])
    chain = build_causal_chain("Perché la foglia è verde?", kg)
    assert chain.answer().count("foglia contiene clorofilla") == 1


def test_generated_or_unmarked_edges_never_join_a_chain():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_edge(kg.add_node("foglia"), kg.add_node("luce verde"), "contains",
                    source="x", evidence=["frase"])
    assert build_causal_chain("Perché la foglia è verde?", kg) is None


def test_an_unknown_subject_is_left_to_the_abstention():
    assert build_causal_chain("Perché il cielo è blu?", _graph(*LEAF)) is None


def test_a_mere_association_is_not_an_explanation():
    kg = _graph(("foglia", "associated_with", "luce verde", "Foglia e luce verde."),
                LEAF[0])
    assert build_causal_chain("Perché la foglia è verde?", kg).status == INCOMPLETE


def test_a_chain_is_as_strong_as_its_weakest_step():
    chain = build_causal_chain("Perché le foglie sono verdi?", _graph(*LEAF))
    assert chain.confidence() == min(s.confidence for s in chain.steps)


def test_causes_is_followed_against_the_edge():
    kg = _graph(("gelo", "causes", "ghiaccio", "Il gelo causa il ghiaccio."),
                ("gelo", "is_a", "fenomeno freddo", "Il gelo è un fenomeno freddo."))
    chain = build_causal_chain("Perché il ghiaccio è freddo?", kg)
    assert chain.status == COMPLETE
    assert [s.subject for s in chain.steps] == ["gelo", "gelo"]


def test_the_extractor_reads_the_verb_of_the_example():
    relations = extract_knowledge("La clorofilla riflette la luce verde.").relations
    assert [(r.subject.lower(), r.predicate, r.object.lower()) for r in relations] == [
        ("clorofilla", "operates_on", "luce verde")]


# ── Verbalising a neutral edge ─────────────────────────────────────────────

def _op(evidence, direction="out", target="luce verde"):
    return {"relation_type": "operates_on", "direction": direction, "target": target,
            "evidence": evidence, "evidence_class": "extracted"}


def test_a_neutral_edge_uses_the_source_verb():
    relation = _op("La clorofilla riflette la luce verde.")
    assert verb_from_evidence(relation, "clorofilla") == "riflette"
    assert "riflette luce verde" in relations_sentence("clorofilla", [relation])


@pytest.mark.parametrize("relation", [
    _op("La clorofilla presto riflette la luce verde."),
    _op("Luce verde e clorofilla."),
    _op(""),
    _op("La clorofilla riflette la luce verde.", direction="in"),
])
def test_an_unclear_sentence_keeps_the_table_phrase(relation):
    assert verb_from_evidence(relation, "clorofilla") == ""


def test_other_predicates_never_take_a_verb_from_evidence():
    relation = dict(_op("La clorofilla riflette la luce verde."), relation_type="uses")
    assert verb_from_evidence(relation, "clorofilla") == ""


# ── Yes/no ─────────────────────────────────────────────────────────────────

RUST = {"relation_type": "written_in", "direction": "out", "target": "Rust",
        "evidence_class": "extracted", "evidence": "Velmora è scritto in Rust."}


def test_written_questions_ask_about_written_in():
    focus = focus_predicates("Velmora è scritto in Rust?")
    assert {"written_in", "implemented_in"} <= focus
    assert "created" in focus


def test_a_question_about_a_part_is_not_confirmed_by_the_whole():
    query = "Il compilatore di Velmora è scritto in Rust?"
    assert yes_no_lead("Velmora", [RUST], query, "extracted") == NOT_CONFIRMED_LEAD


def test_yes_no_confirms_written_in():
    assert yes_no_lead("Velmora", [RUST], "Velmora è scritto in Rust?", "extracted") == (
        "Sì: Velmora è scritto in Rust.")


def test_yes_no_confirms_implemented_in():
    relation = dict(RUST, relation_type="implemented_in")
    assert yes_no_lead("Velmora", [relation], "Velmora è implementato in Rust?", "extracted") == (
        "Sì: Velmora è implementato in Rust.")


def test_yes_no_never_confirms_another_language():
    assert yes_no_lead("Velmora", [RUST], "Velmora è scritto in Go?", "extracted") == NOT_CONFIRMED_LEAD


# ── Stage events ───────────────────────────────────────────────────────────

class _Bus:
    def __init__(self):
        self.events = []

    def publish(self, event_type, data, source="system"):
        self.events.append((event_type, data, source))


def test_qid_is_fnv1a_32_of_the_stripped_utf8_question():
    assert question_id("") == "811c9dc5"
    assert question_id("a") == "e40c292c"
    assert question_id("  foobar \n") == "bf9cf968"
    assert question_id("perché") == question_id(" perché ")
    assert len(question_id("Chi vincerà il prossimo campionato?")) == 8


def test_payload_contract():
    bus = _Bus()
    StageEmitter(bus, "domanda segreta").emit("comprensione", "done", "concepts=2")
    event_type, data, _source = bus.events[0]
    assert event_type == "answer.stage"
    assert data == {"qid": question_id("domanda segreta"), "stage": "comprensione",
                    "status": "done", "order": 1, "detail": "concepts=2"}
    assert "domanda" not in json.dumps(data)


def test_stages_not_run_are_published_as_skipped_in_order():
    bus = _Bus()
    emitter = StageEmitter(bus, "q")
    emitter.emit("comprensione")
    emitter.emit("composizione")
    assert [(d["stage"], d["status"], d["order"]) for _t, d, _s in bus.events] == [
        ("comprensione", "done", 1), ("retrieval", "skipped", 2), ("multihop", "skipped", 3),
        ("verifica", "skipped", 4), ("confidenza", "skipped", 5), ("composizione", "done", 6)]


def test_a_stage_is_published_once_and_never_backwards():
    bus = _Bus()
    emitter = StageEmitter(bus, "q")
    emitter.emit("verifica")
    emitter.emit("retrieval")
    emitter.emit("verifica")
    assert [d["stage"] for _t, d, _s in bus.events] == list(STAGES[:4])


def test_a_failing_bus_never_reaches_the_answer():
    class Broken:
        def publish(self, *_a, **_k):
            raise RuntimeError("bus down")
    StageEmitter(Broken(), "q").emit("composizione")
    StageEmitter(None, "q").emit("composizione")


def test_no_emitter_outside_a_question():
    StageContext().emit("comprensione")


def test_the_real_bus_reaches_the_sse_bridge():
    seen = []
    bus = EventBus()
    bus.add_bridge(seen.append)
    StageEmitter(bus, "q").emit("comprensione")
    assert seen[0].type == "answer.stage"
    assert seen[0].data["stage"] == "comprensione"


def test_multihop_is_done_only_where_a_chain_is_known():
    source = open("core/cognitive_router.py", encoding="utf-8").read()
    tree = ast.parse(source)
    done = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "emit"
        and node.args and getattr(node.args[0], "value", "") == "multihop"
        and getattr(node.args[1], "id", "") == "STAGE_DONE"
    ]
    assert len(done) == 1
    assert "hops={causal_chain.hops}" in source


# ── Evidence and source hygiene ────────────────────────────────────────────

@pytest.mark.parametrize("raw, clean", [
    ('"""Mirvane è un modulo.', "Mirvane è un modulo."),
    ('Mirvane è un modulo."""', "Mirvane è un modulo."),
    ("# Mirvane usa Redis.", "Mirvane usa Redis."),
    ("// Mirvane usa Redis.", "Mirvane usa Redis."),
    ("Row 1: 1,Qualdor è un linguaggio.", "Qualdor è un linguaggio."),
    ("Row 12: Qualdor è un linguaggio.", "Qualdor è un linguaggio."),
    ("La riga 3 è corta.", "La riga 3 è corta."),
    ("#", "#"),
])
def test_format_markup_is_cut_from_the_evidence(raw, clean):
    assert clean_evidence_sentence(raw) == clean


def test_cleaned_evidence_is_verbatim_in_the_source_for_the_census():
    from core.evidence_census import classify_evidence
    source = '"""Mirvane è un modulo di orchestrazione.\n"""\n# Mirvane usa Redis.\n'
    relations = extract_knowledge(source).relations
    assert relations
    for relation in relations:
        assert not relation.source_sentence.startswith(('"', "#"))
        assert relation.source_sentence in source
        assert classify_evidence([relation.source_sentence], source_text=source)[1] == (
            "source_comparison:verbatim")


@pytest.mark.parametrize("kind, origin, expected", [
    ("web", "web:https://a.org", "web:https://a.org"),
    ("web", "https://a.org", "web:https://a.org"),
    ("file", "a.txt", "file:a.txt"),
    ("file", "web:a.txt", "file:web:a.txt"),
])
def test_source_label_never_doubles_its_prefix(kind, origin, expected):
    assert source_label(kind, origin) == expected


def test_label_keeps_the_reliability_class():
    from core.candidate_knowledge import source_reliability
    assert source_reliability(source_label("web", "web:https://a.org")) == source_reliability("web:web:https://a.org")


# ── CSV header ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("header", [
    "subject,predicate,object", "Subject, Predicate, Object", "soggetto,predicato,oggetto",
    "soggetto,relazione,oggetto", "id,subject,predicate,object",
])
def test_triple_headers_are_recognised(header):
    assert structured_triple_columns(header + "\n") is not None


@pytest.mark.parametrize("text", [
    "id,frase\n1,Qualdor è un linguaggio.\n", "subject,object\n", "subject;predicate;object\n",
    "", "predicate,relation,subject,object\n",
])
def test_other_csv_keeps_the_text_path(text):
    assert structured_triple_columns(text) is None


def test_reader_from_memory_equals_reader_from_file(tmp_path):
    text = "subject,predicate,object\nA,uses,B\n,uses,C\n1,uses,D\nA,uses,B\n"
    path = tmp_path / "t.csv"
    path.write_text(text, encoding="utf-8")
    from_file = read_structured_csv(str(path))
    from_text = read_structured_csv("", text=text)
    assert [r.__dict__ for r in from_text[0]] == [r.__dict__ for r in from_file[0]]
    assert from_text[1] == from_file[1]


class _Acquisition:
    def __init__(self):
        self.candidates = None
        self.submitted = []

    def submit_candidate(self, **kwargs):
        self.submitted.append(kwargs)
        return SimpleNamespace(id=f"c{len(self.submitted)}")

    def validate_candidate(self, _id):
        return "validated"


def _parser(tmp_path, acquisition):
    from core.file_parser import FileParser
    parser = FileParser(upload_dir=str(tmp_path))
    calls = []
    parser.set_semantic_learning(SimpleNamespace(
        _acquisition=acquisition,
        submit_candidates=lambda content, source="": calls.append(source) or {"source": source},
    ))
    return parser, calls


def test_upload_routes_a_triple_csv_to_the_importer(tmp_path):
    acquisition = _Acquisition()
    parser, text_calls = _parser(tmp_path, acquisition)
    data = "subject,predicate,object\nZentari,uses,Python\nZentari,pumps_foo,Bar\n".encode()
    info = parser.save_and_parse(data, "z.csv", save_to_disk=False)
    report = info.semantic_report
    assert report["candidates_submitted"] == 1
    assert report["candidates_validated"] == 1
    assert report["structured_import"]["records_refused"] == 1
    assert report["structured_import"]["refusal_reasons"] == {"predicate_not_in_inventory": 1}
    assert acquisition.submitted[0]["evidence"][0].startswith("[record:z.csv#row:1#sha256:")
    assert text_calls == []


@pytest.mark.parametrize("name, data", [
    ("q.csv", b"id,frase\n1,Qualdor e un linguaggio.\n"),
    ("t.txt", b"subject,predicate,object\nA,uses,B\n"),
])
def test_other_uploads_keep_the_text_path(tmp_path, name, data):
    acquisition = _Acquisition()
    parser, text_calls = _parser(tmp_path, acquisition)
    parser.save_and_parse(data, name, save_to_disk=False)
    assert acquisition.submitted == []
    assert text_calls == [name]


def test_without_an_acquisition_nothing_is_imported(tmp_path):
    parser, text_calls = _parser(tmp_path, None)
    parser.save_and_parse(b"subject,predicate,object\nA,uses,B\n", "z.csv", save_to_disk=False)
    assert text_calls == ["z.csv"]


def test_undecodable_csv_falls_back_to_the_text_path(tmp_path):
    acquisition = _Acquisition()
    parser, text_calls = _parser(tmp_path, acquisition)
    parser.save_and_parse(b"subject,predicate,object\nA,uses,\xff\n", "z.csv", save_to_disk=False)
    assert acquisition.submitted == []
    assert text_calls == ["z.csv"]
