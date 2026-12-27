"""`KnowledgeGapStore.match_document` must get faster without getting different.

The hot path measured on the live state: 9,843 calls per weak `/ask` request,
678 waiting gaps, 4,049,606 temporary token lists and ~6.7M `split`/`lower`/
`strip` calls — 10.2 s of a 14.8 s request (`knowledge_gap_store.py:176`).

The refactor caches the per-gap normalised topic and its token list, so the
Python-level tokenisation happens once per gap (and again only when the topic
string actually changes) instead of once per (gap, document) pair.

These tests pin both halves:

* semantics: the new implementation is compared call-for-call against the
  original linear algorithm over a table of awkward inputs (statuses, one-token
  topics, punctuation, case, unicode, `min_tokens`, `related_to`, the 10-hit
  cap and insertion order);
* the cache: preparation happens once per gap across many calls, is invalidated
  by a topic change, and never makes a stale match survive.
"""

import random

import pytest

from core.knowledge_gap_store import (
    GAP_ADDRESSED,
    GAP_CANCELLED,
    GAP_WAITING,
    KnowledgeGap,
    KnowledgeGapStore,
)


def _store(tmp_path, gaps):
    """A store whose gaps are injected directly (no sidecar writes)."""
    store = KnowledgeGapStore(data_dir=str(tmp_path))
    store._gaps = {}
    for i, (topic, related, status) in enumerate(gaps):
        gap = KnowledgeGap(topic=topic, related_to=related, status=status,
                           gap_id=f"g{i}")
        store._gaps[gap.gap_id] = gap
    return store


def _reference_match_document(store, text, related_to="", min_tokens=2):
    """The pre-refactor algorithm, kept verbatim as the oracle."""
    t = (text or "").lower()
    hits = []
    for gap in store._gaps.values():
        if gap.status != GAP_WAITING:
            continue
        topic_l = gap.topic.lower().strip()
        tokens = [tok for tok in topic_l.split() if len(tok) > 2]
        whole_match = topic_l in t and len(topic_l) > 2
        token_match = (len(tokens) >= min_tokens
                       and all(tok in t for tok in tokens))
        if not (whole_match or token_match):
            continue
        hits.append(gap)
    if related_to:
        rl = related_to.lower()
        hits = [g for g in hits if not g.related_to or g.related_to.lower() == rl]
    return hits[:10]


GAP_FIXTURE = [
    ("quantum computing", "", GAP_WAITING),
    ("quantum", "", GAP_WAITING),
    ("fotosintesi clorofilliana", "", GAP_WAITING),
    ("catalizzatore", "chimica", GAP_WAITING),
    ("il", "", GAP_WAITING),
    ("ab", "", GAP_WAITING),
    ("a b c", "", GAP_WAITING),
    ("cos'è un buco nero", "", GAP_WAITING),
    ("  spaced   topic  ", "", GAP_WAITING),
    ("Maiuscole E minuscole", "", GAP_WAITING),
    ("già risolto", "", GAP_ADDRESSED),
    ("annullato", "", GAP_CANCELLED),
    ("catalizzatore", "fisica", GAP_WAITING),
    ("perché il cielo è blu", "", GAP_WAITING),
]

DOCS = [
    "",
    "Quantum computing uses qubits.",
    "La fotosintesi clorofilliana avviene nei cloroplasti.",
    "Un catalizzatore accelera la reazione chimica.",
    "Il catalizzatore non partecipa alla reazione.",
    "maiuscole e MINUSCOLE sono uguali",
    "spaced topic con spazi",
    "il cielo è blu perché la luce si diffonde",
    "già risolto ma non conta",
    "a b c",
    "parole a caso senza tema",
    "cos'è un buco nero?",
    "č un testo unicode con già dentro",
]


@pytest.mark.parametrize("min_tokens", [1, 2, 3])
def test_match_document_is_equivalent_to_the_original_algorithm(tmp_path, min_tokens):
    store = _store(tmp_path, GAP_FIXTURE)
    for doc in DOCS:
        for related in ("", "chimica", "fisica", "inesistente"):
            expected = [g.gap_id for g in
                        _reference_match_document(store, doc, related, min_tokens)]
            got = [g.gap_id for g in
                   store.match_document(doc, related_to=related, min_tokens=min_tokens)]
            assert got == expected, (doc, related, min_tokens)


def test_cap_and_order_are_identical_to_the_original(tmp_path):
    gaps = [(f"topic number {i}", "", GAP_WAITING) for i in range(15)]
    store = _store(tmp_path, gaps)
    doc = " ".join(t for t, _, _ in gaps)
    expected = [g.gap_id for g in _reference_match_document(store, doc)]
    got = [g.gap_id for g in store.match_document(doc)]
    assert got == expected
    assert len(got) == 10, "the 10-hit cap is part of the contract"


def test_preparation_happens_once_per_gap_across_calls(tmp_path, monkeypatch):
    store = _store(tmp_path, GAP_FIXTURE)
    calls = []

    original = getattr(KnowledgeGapStore, "_prepare_topic", None)
    assert original is not None, "the cache seam `_prepare_topic` must exist"

    def counting(self, gap):
        calls.append(gap.gap_id)
        return original(self, gap)

    monkeypatch.setattr(KnowledgeGapStore, "_prepare_topic", counting)

    for _ in range(50):
        store.match_document("quantum computing and a catalyst")

    # One preparation per *waiting* gap, not one per (gap, call).
    waiting = sum(1 for _topic, _rel, status in GAP_FIXTURE if status == GAP_WAITING)
    assert len(calls) == waiting, calls
    assert len(set(calls)) == waiting


def test_a_changed_topic_is_re_prepared_and_matches_immediately(tmp_path):
    store = _store(tmp_path, [("vecchio argomento", "", GAP_WAITING)])
    gap = next(iter(store._gaps.values()))

    assert store.match_document("un testo sul vecchio argomento")
    gap.topic = "nuovo argomento"

    assert not store.match_document("un testo sul vecchio argomento")
    assert store.match_document("un testo sul nuovo argomento")


def test_no_waiting_gaps_returns_empty_without_preparing(tmp_path, monkeypatch):
    store = _store(tmp_path, [("uno", "", GAP_ADDRESSED), ("due", "", GAP_CANCELLED)])

    def boom(self, gap):
        raise AssertionError("no waiting gap should ever be prepared")

    monkeypatch.setattr(KnowledgeGapStore, "_prepare_topic", boom)
    assert store.match_document("qualunque testo") == []


def test_randomised_equivalence(tmp_path):
    rng = random.Random(20261211)
    words = ["alpha", "beta", "gamma", "delta", "è", "x", "yy", "zzz", "rosso", "blu"]
    gaps = []
    for _ in range(30):
        n = rng.randint(0, 3)
        topic = " ".join(rng.choice(words) for _ in range(n)) or "alpha"
        gaps.append((topic, rng.choice(["", "", "fisica"]),
                     rng.choice([GAP_WAITING, GAP_WAITING, GAP_ADDRESSED])))
    store = _store(tmp_path, gaps)
    for _ in range(60):
        doc = " ".join(rng.choice(words) for _ in range(rng.randint(0, 6)))
        expected = [g.gap_id for g in _reference_match_document(store, doc)]
        got = [g.gap_id for g in store.match_document(doc)]
        assert got == expected, doc


# ── the matching rule itself ───────────────────────────────────────────────
#
# Measured on the live state, `match_document` stayed the whole cost of a weak
# /ask after the call count was halved: 6.2 s for 4,939 documents against 678
# waiting gaps. Every document paid a full-topic search plus one search per
# significant token, per gap. The rule below removes the redundant search
# without changing a single decision:
#
#   whole_match  ⇒ every significant token is present
#
# so when the token rule is admissible (`len(tokens) >= min_tokens`) the token
# test alone is equivalent. Tokens are ordered longest-first so the `all()`
# short-circuits on the most selective probe.

def test_tokens_are_ordered_longest_first(tmp_path):
    store = _store(tmp_path, [("ab quantum cde", "", GAP_WAITING)])
    _topic_l, tokens = store._topic_of(next(iter(store._gaps.values())))
    assert list(tokens) == sorted(tokens, key=len, reverse=True)


@pytest.mark.parametrize("min_tokens", [0, 1, 2, 3])
def test_verify_match_agrees_with_the_original_rule(tmp_path, min_tokens):
    topics = ["quantum computing", "a b c", "ab", "", "  spaced  topic ",
              "è", "xx yy zz", "catalizzatore"]
    texts = ["", "quantum computing uses qubits", "a b c d",
             "ab", "spaced topic", "catalizzatore chimico", "xx yy"]
    for topic in topics:
        topic_l = topic.lower().strip()
        tokens = [tok for tok in topic_l.split() if len(tok) > 2]
        for text in texts:
            t = text.lower()
            whole = topic_l in t and len(topic_l) > 2
            token = len(tokens) >= min_tokens and all(tok in t for tok in tokens)
            expected = whole or token
            assert KnowledgeGapStore._matches(topic_l, tokens, t, min_tokens) == expected, (
                topic, text, min_tokens)
