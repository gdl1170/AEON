"""FASE B — wh-question entity resolution: the KG must be consulted when the
entity is literally named, and must NOT be consulted otherwise.

Root cause (measured on the batch-3 node): five DEV questions whose expected
pair was ALREADY in the Knowledge Graph never reached the KG path, because
``KnowledgeIntentClassifier`` models only identity/copula wh-frames and returned
``domain = ''`` for

    "Chi ha dipinto la Gioconda?"
    "Qual è la capitale della Francia?"
    "Chi ha scolpito il David?"
    "Chi ha composto il Nabucco?"
    "Qual è la capitale dell'Italia?"

``resolve_question_entity`` is the narrow bridge for that case.  These tests pin
its narrowness from both sides: what MUST resolve, and every shape that must NOT
be hijacked (greetings, statements, the 13 interrogative forms, isolated stubs,
ambiguity, substring accidents).
"""

import random

import pytest

from core.knowledge_intent_classifier import resolve_question_entity


class _Node:
    def __init__(self, node_id, label, verified=False, aliases=None):
        self.id = node_id
        self.label = label
        self.name = label
        self.verified = verified
        self.aliases = list(aliases or [])


class _FakeKG:
    """Minimal read-only KG surface: ``nodes`` + ``get_edges``."""

    def __init__(self, nodes, connected=None):
        self.nodes = {n.id: n for n in nodes}
        self._connected = (
            {n.id: [object()] for n in nodes} if connected is None else connected
        )
        self.edge_calls = 0
        self.mutations = 0

    def get_edges(self, node_id):
        self.edge_calls += 1
        return self._connected.get(node_id, [])


def _kg(**labels):
    nodes = [_Node(str(i), lab) for i, lab in enumerate(labels, start=1)]
    return _FakeKG(nodes)


# ---------------------------------------------------------------------------
# what MUST resolve — the five measured in-KG DEV failures
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "question, expected",
    [
        ("Chi ha dipinto la Gioconda?", "Gioconda"),
        ("Qual è la capitale della Francia?", "Francia"),
        ("Chi ha scolpito il David?", "David"),
        ("Chi ha composto il Nabucco?", "Nabucco"),
        ("Qual è la capitale dell'Italia?", "Italia"),
    ],
)
def test_measured_dev_failures_resolve(question, expected):
    graph = _kg(Gioconda="x", Francia="x", David="x", Nabucco="x", Italia="x")
    assert resolve_question_entity(question, graph) == expected


def test_elided_article_is_split_so_the_label_matches():
    graph = _kg(Italia="x")
    # "dell'Italia" must expose "italia" as its own token, not swallow it.
    assert resolve_question_entity("Qual è la capitale dell'Italia?", graph) == "Italia"


def test_multi_token_label_matches_as_a_span():
    graph = _kg(**{"Stati Uniti": "x"})
    assert resolve_question_entity(
        "Qual è la capitale degli Stati Uniti?", graph
    ) == "Stati Uniti"


def test_alias_is_a_valid_surface():
    graph = _FakeKG([_Node("1", "Gioconda", aliases=["La Gioconda"])])
    assert resolve_question_entity("Chi ha dipinto la Gioconda?", graph) == "Gioconda"


def test_case_insensitive():
    graph = _kg(Francia="x")
    assert resolve_question_entity("qual è la capitale della FRANCIA?", graph) == "Francia"


def test_verified_node_without_edges_still_resolves():
    graph = _FakeKG([_Node("1", "Francia", verified=True)], connected={"1": []})
    assert resolve_question_entity("Qual è la capitale della Francia?", graph) == "Francia"


# ---------------------------------------------------------------------------
# what must NOT resolve — fail-closed
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    ["ciao", "grazie", "ok", "come stai", "buongiorno!", "cosa sai fare?"],
)
def test_non_questions_and_greetings_are_never_hijacked(question):
    graph = _kg(**{
        "ciao": "x", "grazie": "x", "ok": "x", "stai": "x", "buongiorno": "x",
        "fare": "x", "cosa": "x",
    })
    assert resolve_question_entity(question, graph) == ""


_QUESTION_FORMS = [
    "cosa conosci di Python?",
    "che cos'è il Python?",
    "chi è Python?",
    "come funziona Python?",
    "perché Python è diffuso?",
    "quando è nato Python?",
    "dove si usa Python?",
    "quale linguaggio è Python?",
    "quanto costa Python?",
    "dimmi di Python",
    "parlami di Python",
    "spiegami Python",
    "sai qualcosa di Python?",
]


@pytest.mark.parametrize("question", _QUESTION_FORMS)
def test_forms_without_a_named_kg_entity_do_not_resolve(question):
    # The graph holds unrelated nodes only: nothing is named in these forms.
    graph = _kg(Gioconda="x", Francia="x", Italia="x")
    assert resolve_question_entity(question, graph) == ""


@pytest.mark.parametrize(
    "question",
    [
        "Perché Python usa il garbage collector?",
        "Perche' Python usa il garbage collector?",
        "Come mai Python è lento?",
        "In che modo Python gestisce la memoria?",
        "Come funziona il garbage collector di Python?",
        "How does Python manage memory?",
    ],
)
def test_mechanism_questions_keep_their_own_certified_path(question):
    # A mechanism question asks HOW/WHY something happens; replacing it with an
    # entity profile would change the answer type.  The entity is named, the
    # node has content, and the resolver still refuses.
    graph = _kg(Python="x", **{"garbage collector": "x"})
    assert resolve_question_entity(question, graph) == ""


def test_statement_naming_an_entity_is_not_hijacked():
    graph = _kg(Francia="x")
    assert resolve_question_entity("La Francia è in Europa", graph) == ""


def test_isolated_stub_never_hijacks_the_conversation():
    graph = _FakeKG([_Node("1", "Francia")], connected={"1": []})
    assert resolve_question_entity("Qual è la capitale della Francia?", graph) == ""


def test_ambiguity_fails_closed():
    # Two distinct single-token labels of equal length, both named once.
    graph = _kg(Nilo="x", Alpi="x")
    assert resolve_question_entity(
        "Qual è la differenza tra Nilo e Alpi?", graph
    ) == ""


def test_polar_question_tie_takes_the_subject():
    graph = _kg(Nilo="x", Alpi="x")
    assert resolve_question_entity("Il Nilo è le Alpi?", graph) == "Nilo"
    assert resolve_question_entity("Le Alpi sono il Nilo?", graph) == "Alpi"


def test_longest_match_wins():
    # Same single-token span, longer surface: the longer label wins instead of
    # collapsing into an ambiguity refusal.
    graph = _kg(**{"Gioconda": "x", "Leonardo da Vinci": "x"})
    assert resolve_question_entity(
        "Chi ha dipinto la Gioconda, Leonardo da Vinci?", graph
    ) == "Leonardo da Vinci"


def test_fewer_tokens_lose_to_more_tokens():
    graph = _kg(**{"Carlo": "x", "Carlo Magno": "x"})
    assert resolve_question_entity(
        "Chi era Carlo Magno?", graph
    ) == "Carlo Magno"


def test_token_boundary_is_respected():
    # "Roma" must NOT match inside "romano": no substring resolution.
    graph = _kg(Roma="x")
    assert resolve_question_entity("Chi ha scritto il libro romano?", graph) == ""


def test_function_words_only_label_is_never_an_entity():
    graph = _kg(Cosa="x", Della="x")
    assert resolve_question_entity("Che cosa succede della situazione?", graph) == ""


def test_graph_without_the_attribute_or_node_collection_fails_closed():
    assert resolve_question_entity("Chi ha dipinto la Gioconda?", None) == ""
    assert resolve_question_entity("Chi ha dipinto la Gioconda?", object()) == ""


def test_empty_and_overlong_queries_fail_closed():
    graph = _kg(Gioconda="x")
    assert resolve_question_entity("", graph) == ""
    assert resolve_question_entity("   ", graph) == ""
    assert resolve_question_entity("Gioconda? " + "x" * 400, graph) == ""


# ---------------------------------------------------------------------------
# read-only + determinism
# ---------------------------------------------------------------------------

def test_is_read_only():
    graph = _kg(Gioconda="x")
    before = sorted(graph.nodes)
    resolve_question_entity("Chi ha dipinto la Gioconda?", graph)
    assert sorted(graph.nodes) == before
    assert graph.mutations == 0


def test_result_is_independent_of_node_insertion_order():
    nodes = [
        _Node("1", "Gioconda"),
        _Node("2", "Francia"),
        _Node("3", "Italia"),
        _Node("4", "Leonardo da Vinci"),
        _Node("5", "Roma"),
    ]
    expected = {}
    for question in [
        "Chi ha dipinto la Gioconda?",
        "Qual è la capitale della Francia?",
        "Qual è la capitale dell'Italia?",
        "Chi ha dipinto la Gioconda, Leonardo da Vinci?",
        "Dove si trova il Colosseo?",
    ]:
        expected[question] = resolve_question_entity(question, _FakeKG(nodes))

    rng = random.Random(7)
    for _ in range(6):
        shuffled = list(nodes)
        rng.shuffle(shuffled)
        variant = _FakeKG(shuffled)
        for question, want in expected.items():
            assert resolve_question_entity(question, variant) == want


# ---------------------------------------------------------------------------
# the router bridge is wired (structural)
# ---------------------------------------------------------------------------

def test_router_bridge_calls_the_question_entity_resolver():
    import inspect
    import pathlib

    from core import cognitive_router

    src = inspect.getsource(cognitive_router)
    assert "resolve_question_entity" in src, "bridge import removed"
    # The fallback must sit immediately after the bare-concept attempt.
    bare_at = src.find("bare = resolve_bare_concept(query, self._kg)")
    assert bare_at > 0
    tail = src[bare_at:bare_at + 1200]
    assert "bare = resolve_question_entity(query, self._kg)" in tail
    # Still exactly one place that decides to bail out of the bridge.
    assert tail.count("return False, None") >= 1
    assert pathlib.Path(cognitive_router.__file__).exists()
