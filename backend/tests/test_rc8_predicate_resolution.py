"""RC-8 / FASE C — predicate resolution (P4) and code-constant labels (P3).

Two measured defects, both in the canonical extraction producer:

P4 — the relation subject capture absorbed the copula. ``AEON è basato su
Python`` produced ``AEON is_a Python`` because the captured subject was
``"AEON è"``; ``is_noise_label`` rejected that malformed subject (a label
ending in a function word), ``record()`` returned before marking the sentence
as hit, and the sentence then fell through to the copula branch, which stored
the WHOLE predicate phrase as an ``is_a`` class. Measured on the canonical:
``Ultimate Raspberry is_a basato su Linux`` (2 edges) and ``AEON is_a Python``.

P3 — a program constant (``AEON_JWT_SECRET``, ``AEON_ENV``) became a concept.
A constant NAME is an identifier, never a natural-language concept.

Every assertion below states a property. None of them enumerates a sentence
that must survive: the corpus is built to exercise the rule, not to freeze
the data.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from core.knowledge_extraction import (
    _LOCATION_RE,
    _is_code_constant_label,
    _strip_trailing_copula,
    extract_knowledge,
    is_noise_label,
)

BACKEND = Path(__file__).resolve().parents[1]
PRODUCER = BACKEND / "core" / "knowledge_extraction.py"


def _relations(sentence: str, source: str = "file:probe.txt"):
    result = extract_knowledge(sentence, source=source)
    return [(r.subject, r.predicate, r.object) for r in result.relations]


def _predicates(sentence: str):
    return [pred for _, pred, _ in _relations(sentence)]


def _labels(sentence: str):
    result = extract_knowledge(sentence, source="file:probe.txt")
    return [e.name for e in result.entities] + [c.label for c in result.concepts]


# ── P4: the passive frame resolves to its real predicate ────────────────────


@pytest.mark.parametrize(
    "sentence, subject, predicate, obj",
    [
        ("AEON è basato su Python", "AEON", "based_on", "Python"),
        ("Ultimate Raspberry è basato su Linux", "Ultimate Raspberry", "based_on", "Linux"),
        ("AEON è scritto in Python", "AEON", "written_in", "Python"),
        ("AEON è implementato in Python", "AEON", "implemented_in", "Python"),
        ("Il framework è derivato da Flask", "framework", "derived_from", "Flask"),
    ],
)
def test_the_passive_frame_resolves_to_its_real_predicate(
    sentence, subject, predicate, obj
):
    assert _relations(sentence) == [(subject, predicate, obj)], sentence


def test_a_passive_frame_is_never_stored_as_a_class_membership():
    """Structural invariant: an ``is_a`` object is a noun phrase, not a frame."""
    corpus = [
        "AEON è basato su Python",
        "Ultimate Raspberry è basato su Linux",
        "AEON è scritto in Python",
        "AEON è implementato in Python",
        "Il framework è derivato da Flask",
        "Il sistema operativo di Ultimate Raspberry è basato su Linux",
    ]
    passive_head = re.compile(
        r"^(?:basat[oaie]|scritt[oaie]|implementat[oaie]|derivat[oaie]|"
        r"situat[oaie]|locat[oaie]|realizzat[oaie]|sviluppat[oaie])\b"
    )
    for sentence in corpus:
        for _, predicate, obj in _relations(sentence):
            if predicate == "is_a":
                assert not passive_head.match(obj), (sentence, obj)


def test_the_subject_keeps_its_true_head_after_the_frame():
    assert _relations("Il sistema operativo di Ultimate Raspberry è basato su Linux") == [
        ("Ultimate Raspberry", "based_on", "Linux")
    ]


def test_a_capitalised_subject_is_not_mistaken_for_a_copula():
    assert _relations("Uberto è basato su Linux") == [("Uberto", "based_on", "Linux")]


# ── P4: the location pattern must stay case-sensitive ───────────────────────


def test_the_location_pattern_requires_a_proper_noun_target():
    """With ``re.IGNORECASE`` the English article ``a`` matched the Italian
    preposition and ``Flask is a web framework`` became ``Flask part_of web``."""
    assert _LOCATION_RE.search("Flask is a web framework") is None
    assert _LOCATION_RE.search("Python is a programming language") is None


def test_a_real_location_still_resolves():
    assert _LOCATION_RE.search("L'ufficio è situato a Milano")
    assert _relations("L'ufficio è situato a Milano") == [
        ("L'ufficio", "part_of", "Milano")
    ]


def test_the_english_indefinite_article_never_becomes_a_part_of_edge():
    assert "part_of" not in _predicates("Flask is a web framework")
    assert _relations("Flask is a web framework") == [("Flask", "is_a", "web framework")]


# ── No regression: the frames that already worked keep working ──────────────


@pytest.mark.parametrize(
    "sentence, predicate",
    [
        ("Python è un linguaggio di programmazione", "is_a"),
        ("Java è un linguaggio di programmazione", "is_a"),
        ("Python supporta la programmazione orientata agli oggetti", "supports"),
        ("Flask utilizza Python", "uses"),
        ("Ultimate Raspberry contiene Python", "contains"),
        # Was "has" (Norvegia has Oslo): a multi-valued reading that let two
        # sources name two capitals without a conflict (cluster
        # definite-description-contradiction, closed 2026-11-27). The
        # definite description is now the canonical "Oslo capital_of Norvegia".
        ("La capitale della Norvegia è Oslo", "capital_of"),
    ],
)
def test_previously_correct_frames_are_unchanged(sentence, predicate):
    predicates = _predicates(sentence)
    assert predicates == [predicate], (sentence, predicates)


@pytest.mark.parametrize(
    "subject, expected",
    [
        ("AEON è", "AEON"),
        ("AEON è stato", "AEON"),
        ("Il sistema è stato", "Il sistema"),
        ("Il framework era", "Il framework"),
        ("Lo Stato", "Lo Stato"),
        ("Uberto", "Uberto"),
        ("", ""),
    ],
)
def test_strip_trailing_copula_only_removes_the_auxiliary(subject, expected):
    assert _strip_trailing_copula(subject) == expected


# ── P3: a program constant is an identifier, not a concept ──────────────────


@pytest.mark.parametrize(
    "label",
    [
        "AEON_ENV",
        "AEON_JWT_SECRET",
        "IS_PRODUCTION",
        "JWT_SECRET",
        "ZETA_FEATURE_ENABLED",  # never seen before: proves it is not a blacklist
    ],
)
def test_a_code_constant_is_detected_structurally(label):
    assert _is_code_constant_label(label)
    assert is_noise_label(label)


@pytest.mark.parametrize(
    "label",
    [
        "NASA",
        "OpenAI",
        "Python",
        "Ultimate Raspberry",
        "aeon_env",
        "Knowledge Graph",
        "https",  # no underscore
        "A_B",  # too short to be a name, too short to be a constant worth a rule
    ],
)
def test_a_natural_label_is_never_mistaken_for_a_constant(label):
    assert not _is_code_constant_label(label)


def test_the_rule_is_declared_and_narrow():
    """Documented cost: an ALL-CAPS label with an underscore is an identifier
    shape, so ``ISO_9001``/``HTTP_2`` are declined too. That is the
    conservative direction (a smaller but true graph), measured as 0 canonical
    nodes; a standard designation can be re-admitted by a known-name list, a
    fabricated concept cannot be un-invented."""
    assert _is_code_constant_label("ISO_9001")
    assert _is_code_constant_label("HTTP_2")
    assert PRODUCER.read_text().count("_CODE_CONSTANT_RE = re.compile") == 1


def test_a_constant_does_not_become_a_concept_or_an_entity():
    labels = _labels("IS_PRODUCTION = True  # AEON_ENV controlla la modalità")
    assert "IS_PRODUCTION" not in labels
    assert "AEON_ENV" not in labels


def test_a_constant_is_not_a_relation_subject():
    assert _relations("AEON_JWT_SECRET viene usato per firmare i token") == []
    assert _relations("IS_PRODUCTION abilita la modalità") == []


def test_a_code_module_emits_no_identifier_labels():
    """Measured property, not a sentence list: real Python source must not
    produce ``snake_case`` / dunder / dotted labels."""
    identifier = re.compile(r"^__?\w+__?$|^[a-z]+_[a-z0-9_]+$|^\w+\.\w+$")
    for name in ("auth.py", "state_manager.py", "candidate_knowledge.py"):
        text = (BACKEND / "core" / name).read_text(encoding="utf-8")[:20000]
        result = extract_knowledge(text, source=f"file:core/{name}")
        labels = [e.name for e in result.entities] + [c.label for c in result.concepts]
        assert [label for label in labels if identifier.match(label)] == [], name


def test_the_producer_file_is_syntactically_valid():
    ast.parse(PRODUCER.read_text(encoding="utf-8"))
