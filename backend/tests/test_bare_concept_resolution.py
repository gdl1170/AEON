"""Bare-concept resolution: "python" must reach the KG, "ciao" must not.

A concept name on its own is a natural way to ask about a concept, but it
carries no interrogative for ``KnowledgeIntentClassifier``.  The resolver is
the narrow bridge: the WHOLE query must be a short noun phrase that matches an
existing node with content.  These tests pin that narrowness from both sides —
what must resolve, and every shape that must NOT be hijacked.
"""

import pytest

from core.knowledge_intent_classifier import resolve_bare_concept


class _Node:
    def __init__(self, node_id, label, verified=False):
        self.id = node_id
        self.label = label
        self.name = label
        self.verified = verified


class _FakeKG:
    """Minimal read-only KG surface: find_node + get_edges."""

    def __init__(self, nodes, edges=None, aliases=None):
        self.nodes = {n.id: n for n in nodes}
        self._edges = edges or {}
        self.aliases = aliases or {}
        self.writes = 0

    def find_node(self, label):
        low = (label or "").lower().strip()
        for node in self.nodes.values():
            if node.label.lower() == low:
                return node
        alias = self.aliases.get(low)
        return self.nodes.get(alias) if alias else None

    def get_edges(self, node_id):
        return list(self._edges.get(node_id, []))

    # Any write attempt would be a bug in a read-only resolver.
    def add_node(self, *a, **k):
        self.writes += 1
        raise AssertionError("resolve_bare_concept must never write to the KG")

    def add_edge(self, *a, **k):
        self.writes += 1
        raise AssertionError("resolve_bare_concept must never write to the KG")


@pytest.fixture()
def kg():
    python = _Node("n1", "Python", verified=True)
    ur = _Node("n2", "Ultimate Raspberry", verified=False)
    linux = _Node("n3", "basato su Linux", verified=False)
    lonely = _Node("n4", "Nodo Isolato", verified=False)      # no edges, unverified
    stub_ok = _Node("n5", "Nodo Verificato", verified=True)   # verified, no edges
    return _FakeKG(
        nodes=[python, ur, linux, lonely, stub_ok],
        edges={
            "n1": [object(), object()],
            "n2": [object()],
            "n3": [object()],
        },
        aliases={"py": "n1"},
    )


# ── what MUST resolve ─────────────────────────────────────────────────────


def test_single_token_concept_resolves(kg):
    assert resolve_bare_concept("python", kg) == "Python"


def test_multi_token_concept_resolves(kg):
    assert resolve_bare_concept("Ultimate Raspberry", kg) == "Ultimate Raspberry"


def test_resolution_is_case_insensitive(kg):
    assert resolve_bare_concept("PYTHON", kg) == "Python"
    assert resolve_bare_concept("ultimate raspberry", kg) == "Ultimate Raspberry"


def test_alias_resolves_to_the_canonical_label(kg):
    assert resolve_bare_concept("py", kg) == "Python"


def test_trailing_punctuation_is_not_a_question_marker(kg):
    assert resolve_bare_concept("python?", kg) == "Python"
    assert resolve_bare_concept("  python.  ", kg) == "Python"


def test_leading_article_is_stripped_for_the_lookup(kg):
    assert resolve_bare_concept("il python", kg) == "Python"
    assert resolve_bare_concept("the python", kg) == "Python"


def test_verified_node_without_edges_still_resolves(kg):
    assert resolve_bare_concept("Nodo Verificato", kg) == "Nodo Verificato"


# ── what must NOT resolve ─────────────────────────────────────────────────


def test_unknown_concept_stays_unresolved(kg):
    assert resolve_bare_concept("quantinia", kg) == ""


def test_isolated_stub_node_does_not_hijack_the_conversation(kg):
    assert resolve_bare_concept("Nodo Isolato", kg) == ""


def test_long_phrase_is_not_a_bare_concept(kg):
    assert resolve_bare_concept("piccolo computer a scheda singola", kg) == ""


@pytest.mark.parametrize("query", [
    "cos'è python",
    "cos'e' python",
    "cosa e python",
    "che cos'è python",
    "chi è python",
    "come funziona python",
    "perché python",
    "quando python",
    "dove python",
    "spiega python",
    "parlami di python",
    "dimmi python",
    "cosa sai di python",
])
def test_interrogative_never_takes_the_bare_path(kg, query):
    assert resolve_bare_concept(query, kg) == "", query


def test_technical_shapes_are_rejected(kg):
    assert resolve_bare_concept("http://example.com/python", kg) == ""
    assert resolve_bare_concept("python=3.11", kg) == ""
    assert resolve_bare_concept("user@host", kg) == ""
    assert resolve_bare_concept("python\npython", kg) == ""


def test_missing_graph_is_safe():
    assert resolve_bare_concept("python", None) == ""


def test_empty_query_is_safe(kg):
    assert resolve_bare_concept("", kg) == ""
    assert resolve_bare_concept("   ", kg) == ""
    assert resolve_bare_concept("?!", kg) == ""


def test_resolver_is_read_only(kg):
    resolve_bare_concept("python", kg)
    resolve_bare_concept("quantinia", kg)
    resolve_bare_concept("cos'è python", kg)
    assert kg.writes == 0


def test_resolution_is_deterministic(kg):
    assert len({resolve_bare_concept("python", kg) for _ in range(10)}) == 1
