"""The words of ALIE: synonyms, meanings, names of the graph, relations of the vocabulary."""
import pytest

from core.linguistic.engine import ALIE
from core.linguistic.lexicon import RELATION_TEXTS, SAME_MEANING
from core.linguistic.linking import CREATE, MATCH, REVIEW
from core.linguistic.morphology import MorphologyEngine
from core.linguistic.predicates import vocabulary


@pytest.fixture(scope="module")
def alie():
    return ALIE()


@pytest.mark.parametrize("a,b,relation", [
    ("PC", "Personal Computer", "ACRONYM"), ("CPU", "Central Processing Unit", "ACRONYM"), ("elaboratore", "computer", "EXACT_SYNONYM"),
    ("calcolatore", "computer", "EXACT_SYNONYM"), ("unità centrale di elaborazione", "CPU", None), ("scheda Arduino", "Arduino Board", None),
    ("programmi", "programma", "MORPHOLOGICAL_VARIANT"), ("foglio di calcolo", "foglio elettronico", "EXACT_SYNONYM"),
])
def test_terms_with_one_meaning(alie, a, b, relation):
    how = alie.synonyms.relation(a, b)
    assert how["same_meaning"], how
    assert relation is None or how["relation"] == relation, how


@pytest.mark.parametrize("a,b", [
    ("CPU", "computer"), ("RAM", "computer"), ("Linux", "sistema operativo"), ("Excel", "Microsoft Office"), ("Access", "Excel"),
    ("Arduino", "Raspberry Pi"), ("Microsoft", "Microsoft Designer"), ("sistema operativo", "file system"),
])
def test_linked_is_not_the_same(alie, a, b):
    how = alie.synonyms.relation(a, b)
    assert not how["same_meaning"] and how["reason"]


def test_looking_alike_proves_nothing(alie):
    how = alie.synonyms.relation("Rete neurale", "Rete fognaria")
    assert how["relation"] == "UNRELATED" and "in modo simile" in how["reason"]


def test_every_entry_of_the_dictionary_is_sound(alie):
    lexicon = alie.lexicon
    for s in lexicon.senses.values():
        assert s.definition and s.type and s.domain and s.source and s.state == "LEXICAL_VERIFIED", s.id
        assert {r for _, r in s.links} | set() and all(x in lexicon.senses for _, x in s.links) or not s.links, s.id
        assert all(kind in SAME_MEANING | {"CONTEXTUAL_SYNONYM"} for terms in s.terms.values() for _, kind in terms), s.id
        assert s not in lexicon.wider(s.id), f"{s.id} rientra in sé stesso"
    assert set(RELATION_TEXTS) >= SAME_MEANING


def test_the_original_term_is_kept(alie):
    n = alie.normalizer.normalize("fogli di calcolo", "it")
    assert (n.original, n.canonical) == ("fogli di calcolo", "foglio elettronico") and n.reason
    assert alie.normalizer.normalize("porta", "it").ambiguous
    assert alie.normalizer.normalize("xyzzy", "it").canonical == "xyzzy"


# ── the vocabulary of relations ──────────────────────────────────────────────────

ASKED = """IS_A INSTANCE_OF PART_OF HAS_PART DEVELOPED_BY CREATES USES USED_FOR RUNS_ON IMPLEMENTS BELONGS_TO_CATEGORY LOCATED_IN REQUIRES SUPPORTS
DEPENDS_ON DERIVED_FROM PRODUCES CONTAINS MANAGES CONTROLS CONNECTS_TO RELATED_TO""".split()


def test_the_vocabulary_is_complete():
    predicates = {p["id"]: p for p in vocabulary()["predicates"]}
    assert not set(ASKED) - set(predicates)
    for p in predicates.values():
        for field in ("definition", "domain", "kind", "direction", "expressions", "positive", "negative", "source", "version"):
            assert p.get(field), (p["id"], field)
        assert isinstance(p["swapped"], bool)
        assert {"it", "en"} <= set(p["expressions"])


def test_the_examples_of_each_relation_are_read_as_such(alie):
    wrong = []
    for p in vocabulary()["predicates"]:
        for text in p["positive"]:
            if p["id"] not in {r.predicate for r in alie.process(text).relations}:
                wrong.append((p["id"], text))
        for note in p["negative"]:                                   # "La CPU è un componente del computer. (PART_OF)"
            text = note.split(" (")[0]
            if p["id"] in {v["predicate"] for v in alie.process(text).for_validation if v["decision"] == "READY"}:
                wrong.append((p["id"], text))
    assert not wrong


def test_a_verb_alone_does_not_decide(alie):
    def read(text):
        return [(r.subject, r.predicate, r.object, r.status) for r in alie.process(text).relations]

    assert read("Linus Torvalds ha creato Linux.") == [("Linux", "DEVELOPED_BY", "Linus Torvalds", "FACT")]
    assert "DEVELOPED_BY" not in {r[1] for r in read("Mario ha creato confusione.")}
    assert "DEVELOPED_BY" not in {r[1] for r in read("Il gruppo ha realizzato di aver sbagliato.")}


def test_no_one_of_a_class_is_a_fact_about_the_class(alie):
    r = alie.process("Nessun pesce è un mammifero.").relations[0]
    assert (r.subject, r.predicate, r.object, r.status) == ("pesce", "DISJOINT_WITH", "mammifero", "FACT")
    one = alie.process("Il salmone non è un mammifero.").relations[0]
    assert (one.predicate, one.status) == ("IS_A", "NEGATED")


def test_the_graph_has_a_name_for_every_relation():
    from core.enhanced_knowledge_graph import RELATION_TAXONOMY
    from core.quality.taxonomy import CANONICAL
    from core.relation_verbalizer import RELATION_PHRASES

    for p in vocabulary()["predicates"]:
        assert p["graph"] in RELATION_TAXONOMY and p["graph"] in RELATION_PHRASES and p["graph"] in CANONICAL, p["id"]


# ── the graph ───────────────────────────────────────────────────────────────────

class Node:
    def __init__(self, label, aliases=()):
        self.id, self.label, self.aliases = label.lower(), label, list(aliases)


class Graph:
    def __init__(self, *nodes):
        self.nodes, self.edges = {n.id: n for n in nodes}, []

    def find_node(self, label):
        low = label.lower()
        return next((n for n in self.nodes.values() if low == n.label.lower() or low in [a.lower() for a in n.aliases]), None)


def linked(graph, text, mention):
    a = ALIE(graph=graph).process(text)
    return next(e["link"] for e in a.entities if e["mention"] == mention)


def test_a_name_is_linked_only_to_itself():
    graph = Graph(Node("Microsoft"), Node("Microsoft Designer"), Node("foglio elettronico"), Node("data-base"))
    text = "Microsoft ha sviluppato Excel."
    assert linked(graph, text, "Microsoft")["node"] == "Microsoft"
    assert linked(graph, text, "Microsoft")["result"] == MATCH
    assert linked(graph, text, "Excel")["result"] == CREATE
    same = linked(graph, "Il foglio di calcolo contiene celle.", "foglio di calcolo")
    assert (same["result"], same["node"], same["method"]) == (MATCH, "foglio elettronico", "synonym")
    only_designer = Graph(Node("Microsoft Designer"))
    assert linked(only_designer, text, "Microsoft")["result"] == CREATE


def test_a_noun_before_a_name_says_what_it_is():
    find = ALIE().lexicon.name_in
    assert [find(x) for x in ("protocollo HTTP", "robot Vantor", "linguaggio Python", "sistema operativo Linux")] == ["HTTP", "Vantor", "Python", "Linux"]
    assert [find(x) for x in ("programma Python", "kernel di Linux", "porta USB", "Python", "memoria del computer")] == [""] * 5
    link = ALIE(graph=Graph(Node("HTTP"))).linker.link("protocollo HTTP")
    assert (link.result, link.node) == (MATCH, "HTTP") and "che cosa è" in link.reason


def test_a_close_spelling_waits_for_a_person():
    graph = Graph(Node("Rete-Neurale"))
    link = ALIE(graph=graph).linker.link("rete neurale")
    assert link.result == REVIEW and link.candidates == ["Rete-Neurale"] and link.reason


@pytest.mark.parametrize("node,mention,sense", [
    ("smartphone", "telefono cellulare", "smartphone.hardware"),   # some phones are not smartphones
    ("smartphone", "telefoni cellulari", "smartphone.hardware"),
    ("file", "archivio", "file.data"), ("browser", "Navigatore", "browser.software"),
    ("Calc", "calcoli", "calc.verb"),                              # that node is LibreOffice Calc
])
def test_a_word_that_means_the_same_only_sometimes_waits_for_a_person(node, mention, sense):
    link = ALIE(graph=Graph(Node(node))).linker.link(mention, sense)
    assert (link.result, link.node) == (REVIEW, node) and link.reason


def test_the_mark_of_an_apostrophe_does_not_make_another_name():
    link = ALIE(graph=Graph(Node("chiave pubblica dell’entità"))).linker.link("chiave pubblica dell'entità")
    assert (link.result, link.node) == (MATCH, "chiave pubblica dell’entità")


def test_millilitres_are_not_machine_learning(alie):
    meant = {r.term: r.selected for r in alie.process("Un litro contiene 1000 ml di acqua.").senses}
    assert meant.get("ml") == "millilitre.unit"
    assert {r.term: r.selected for r in alie.process("Il modello di ML impara dai dati.").senses}.get("ML") == "ml.field"


def test_an_acronym_is_not_a_preposition(alie):
    """The basic form of "ai" is "a": "ad" and "alla" became artificial intelligence."""
    assert [alie.lexicon.find(x) for x in ("ad", "alla", "a")] == [[], [], []]
    assert [{m.sense.id for m in alie.lexicon.find(x)} for x in ("CPUs", "AI", "ai")] == [{"cpu.hardware"}, {"ai.field"}, {"ai.field"}]


def test_a_piece_of_a_name_is_not_the_name(alie):
    names = {e["mention"] for e in alie.process("Linux Mint è una distribuzione basata su Ubuntu.").entities}
    assert {"Linux Mint", "Ubuntu"} <= names and "Linux" not in names


@pytest.mark.parametrize("text,mention,place", [
    ("Later pages and notes have larger letters.", "later pages", "Later pages"),
    ("Il nome dell’host contiene il dominio.", "nome dell'host", "nome dell’host"),
])
def test_an_entity_keeps_its_exact_place(alie, text, mention, place):
    e = next(e for e in alie.process(text).entities if e["mention"] == mention)
    assert text[slice(*e["span"])].endswith(place) and len(text[slice(*e["span"])]) <= len(place) + 4


def test_the_same_name_of_another_kind_of_thing_waits_for_a_person():
    linker = ALIE(graph=Graph(Node("Ada"))).linker
    linker._type_of = lambda label: ("PERSON", "stated")
    link = linker.link("Ada", kind=("PROGRAMMING_LANGUAGE", "stated"))
    assert link.result == REVIEW and "di tipo" in link.reason
    assert linker.link("Ada", kind=("PERSON", "stated")).result == MATCH


def test_an_alias_of_the_node_is_enough():
    graph = Graph(Node("Unix-like system", ["sistema Unix"]))
    link = ALIE(graph=graph).linker.link("sistema Unix")
    assert (link.result, link.method) == (MATCH, "alias")


def test_a_same_name_with_several_meanings_is_reviewed():
    graph = Graph(Node("porta"))
    link = linked(graph, "La porta è aperta.", "porta")
    assert link["result"] == REVIEW and "più significati" in link["reason"]


# ── what goes wrong in a relation ────────────────────────────────────────────────

@pytest.mark.parametrize("subject,predicate,obj,sentence,code", [
    ("Excel", "created", "Microsoft", "Excel è stato sviluppato da Microsoft.", "INVERTED_RELATION"),
    ("scheda madre", "is_a", "computer", "La scheda madre è una parte del computer.", None),
    ("Python", "is_a", "Guido van Rossum", "Python è stato creato da Guido van Rossum.", None),
    ("Excel", "is_a", "Microsoft", "Excel è Microsoft.", "PRODUCT_PRODUCER_CONFUSION"),
    ("Excel", "same_as", "Access", "Excel e Access sono programmi.", "IMPROPER_SYNONYM"),
    ("programma", "uses", "memoria", "Il programma non usa la memoria.", "NEGATION_IGNORED"),
])
def test_a_wrong_relation_is_named(alie, subject, predicate, obj, sentence, code):
    v = alie.check(subject, predicate, obj, sentence)
    assert v.verdict in ("refuted", "not_found")
    assert code is None or code in {p["code"] for p in v.problems}


def test_a_name_without_its_noun_is_whole(alie):
    assert alie.check("Vantor", "uses", "rete locale", "Il robot Vantor usa la rete locale.").verdict == "confirmed"
    assert alie.check("Python", "uses", "rete locale", "Il programma Python usa la rete locale.").verdict == "incomplete"


def test_a_cut_term_is_incomplete(alie):
    v = alie.check("kernel", "manages", "memoria", "Il kernel gestisce la memoria del computer.")
    assert v.verdict == "incomplete" and "memoria del computer" in v.problems[0]["detail"]


@pytest.mark.parametrize("form,lemma", [
    ("antichi", "antico"), ("greci", "greco"), ("terzi", "terzo"), ("quinte", "quinto"), ("superfici", "superficie"), ("armi", "arma"),
    ("princìpi", "principio"), ("àmbito", "ambito"),              # an accent some publishers print inside the word
    ("rustiche", "rustico"), ("analoghi", "analogo"), ("sciatiche", "sciatico"),
])
def test_the_base_form_of_words_that_change_their_ending(form, lemma):
    assert lemma in {r.lemma for r in MorphologyEngine().readings(form, "it")}
    assert not {r.lemma for r in MorphologyEngine().readings(form, "it")} & {form[:-1] + "o"} - {lemma}, "«anticho» is not a word"
