"""F-11 — a 3rd-singular/imperative verb and a sentence-crossing span are not topics.

Measured 2026-12-17 on an isolated empty store: the T2 abstention named
"dati sugli ordini Analizza" (the instruction verb "Analizza" and a span that
crossed the full stop) and concept resolution offered malformed bigrams such as
"ordini. analizza" / "startup tecnologica? Analizza".  The closed-class verb
gate covers generated 3rd-plural and participle forms; the plain -a 3rd
singular/imperative is not generated because it collides with nouns, so the
abstention filters it by question shape (clause-initial verb + article).
"""

from __future__ import annotations

from core.cognitive_router import _abstention_topic, _clean_topic_terms

T14 = (
    "Come si progetta una startup tecnologica? Analizza il modello di "
    "business, i costi iniziali e i principali rischi."
)
T2 = (
    "Ho 120 clienti attivi ma mancano i dati sugli ordini. Analizza la "
    "redditività del negozio e dimmi cosa posso concludere."
)

ENTITIES_T14 = [
    "Analizza", "progetta", "startup", "tecnologica", "analizza", "modello",
    "business", "costi", "iniziali", "principali",
]
CONCEPTS_T14 = [
    "Analizza", "progetta", "startup", "tecnologica", "analizza", "modello",
    "business", "costi", "iniziali", "principali", "rischi",
    "startup tecnologica?", "tecnologica? analizza", "costi iniziali",
    "principali rischi.",
]
ENTITIES_T2 = [
    "Analizza", "120", "clienti", "attivi", "mancano", "dati", "sugli",
    "ordini", "analizza", "redditività",
]
CONCEPTS_T2 = [
    "Analizza", "120", "clienti", "attivi", "mancano", "dati", "sugli",
    "ordini", "analizza", "redditività", "negozio", "posso", "concludere",
    "120 clienti", "clienti attivi", "dati sugli", "sugli ordini.",
    "ordini. analizza", "posso concludere.",
]


def _clean(topic: str) -> bool:
    low = topic.lower()
    return "analizza" not in low and "?" not in topic and "." not in topic


def test_t2_abstention_topic_is_a_clean_phrase_without_the_instruction_verb():
    topic = _abstention_topic(T2, ENTITIES_T2, CONCEPTS_T2)
    assert _clean(topic)
    assert topic == "dati sugli ordini"


def test_t14_abstention_topic_never_crosses_the_question_mark():
    topic = _abstention_topic(T14, ENTITIES_T14, CONCEPTS_T14)
    assert _clean(topic)
    assert topic == "costi iniziali"


def test_clean_topic_terms_drops_the_instruction_verb_and_malformed_spans():
    terms = [
        "tecnologica? analizza", "ordini. analizza", "Analizza",
        "startup tecnologica", "modello",
    ]
    assert _clean_topic_terms(terms, T14) == ["startup tecnologica", "modello"]
    assert _clean_topic_terms(
        ["ordini. analizza", "Analizza", "redditività"], T2
    ) == ["redditività"]


def test_instruction_verb_does_not_lead_the_fallback_span():
    # No article: the nominal phrase rule does not fire, the fallback run does.
    assert _abstention_topic(
        "Analizza startup", ["Analizza", "startup"], []
    ) == "startup"
