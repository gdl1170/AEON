"""A question is neither a concept nor a relation endpoint.

Report 2026-12-12 showed, under "Nuovi concetti osservati":

    Concetto: How would            (confidenza 88%, nessuna descrizione)
    Concetto: What are
    Concetto: What is the possible → causes → Error

All three came from ingested Q/A text ("Q: What is the possible cause for this
error? A: ..."): a bigram of a question was admitted as a concept, an existing
question node in the KG anchored a relation, and the gloss of a concept was a
mid-sentence window ("reliable access … Error handling enables programs").

The guards are structural (question opener / trailing ``?``): no list of
forbidden concepts is introduced, an unseen question is rejected the same way,
and a name that merely starts with a question word is hidden from the sample
rather than shown as knowledge (understate, never overstate).
"""
from core.cognitive.knowledge_summarizer import (
    KnowledgeSummarizer,
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
    _definition_gloss,
    _is_nonassertive_label,
)


def _render(**kw):
    return KnowledgeSummaryBuilder.build_cognitive(KnowledgeSummary(**kw))


# ── the structural guard ─────────────────────────────────────────


def test_question_fragments_are_not_labels():
    for label in ("What are", "How would", "What", "What is the possible",
                  "Quali sono", "Come vedremo", "How does stability contribute "
                  "to trust and predictability?", "Chi era?"):
        assert _is_nonassertive_label(label) is True, label


def test_ordinary_labels_stay_admitted():
    for label in ("Python", "Error handling", "Availability guarantees",
                  "sistema operativo", "Ultimate Raspberry"):
        assert _is_nonassertive_label(label) is False, label


# ── concepts ─────────────────────────────────────────────────────


def test_a_question_is_never_rendered_as_a_concept():
    summary = KnowledgeSummary(new_concepts=[
        {"label": "What are", "confidence": 0.6},
        {"label": "How would", "confidence": 0.88},
        {"label": "Python", "confidence": 0.7, "definition": "Un linguaggio."},
    ])
    text = _render(new_concepts=summary.new_concepts)
    assert "Concetto: Python" in text
    assert "Concetto: What are" not in text
    assert "Concetto: How would" not in text


def test_extraction_drops_question_concepts_before_the_count():
    """The count of observed concepts must not include a question either."""

    class _Item:
        def __init__(self, content):
            self.content = content
            self.source = "file:q.txt"
            self.confidence = 0.9
            self.creation_time = 1.0
            self.verified = False

    class _Formation:
        concepts = {
            "c1": type("C", (), {
                "linguistic_name": "What are", "confidence": 0.9,
                "stability": 0.5, "is_emergent": False,
            })(),
            "c2": type("C", (), {
                "linguistic_name": "Error handling", "confidence": 0.8,
                "stability": 0.5, "is_emergent": False,
            })(),
        }

    items = [_Item("What are the cognitive mechanisms of autonomous planning? "
                   "Error handling enables programs.")]
    summarizer = KnowledgeSummarizer(concept_formation=_Formation())
    concepts = summarizer._extract_concepts(items, relax=False, all_items=items)
    labels = [c["label"] for c in concepts]
    assert "Error handling" in labels
    assert "What are" not in labels


# ── relations ────────────────────────────────────────────────────


def test_a_relation_with_a_question_endpoint_is_not_rendered():
    text = _render(new_relations=[
        {"source": "What is the possible", "relation": "causes",
         "target": "Error", "style": "link"},
        {"source": "Error handling", "relation": "protects",
         "target": "Availability", "style": "verb"},
    ])
    assert "What is the possible" not in text
    assert "Error handling → protects → Availability" in text


def test_extraction_drops_a_graph_link_anchored_on_a_question_node():
    class _Node:
        def __init__(self, label):
            self.label = label

    class _KG:
        nodes = {"n1": _Node("What is the possible"), "n2": _Node("Error")}

        def edges_for(self, node_id):
            return []

        def all_edges(self):
            return [{"source": "n1", "target": "n2", "relation": "causes",
                     "strength": 0.9}]

    summarizer = KnowledgeSummarizer(knowledge_graph=_KG())
    relations = summarizer._extract_relations(
        [], [{"label": "What is the possible"},
             {"label": "Error"}], relax=False,
    )
    assert all(r["source"] != "What is the possible" for r in relations)
    assert relations == []


# ── definitions ──────────────────────────────────────────────────


def test_a_cut_gloss_declares_the_cut_instead_of_reading_as_complete():
    text = ("Q: What are the cognitive mechanisms of autonomous planning? "
            "A: I found relevant information: reliable access Availability "
            "guarantees has reliable access Error handling enables programs")
    gloss = _definition_gloss(text, "Error handling")
    assert "Error handling" in gloss
    assert gloss.startswith("…")
    # The stored text is itself cut: the cut is declared, never silent.
    assert gloss.endswith("…")


def test_a_complete_sentence_is_published_without_markers():
    gloss = _definition_gloss(
        "Python è un linguaggio. È usato molto nel web.", "Python",
    )
    assert gloss == "Python è un linguaggio"
    assert "…" not in gloss


def test_a_long_clause_is_cut_on_a_word_boundary_and_marked():
    sentence = ("Error handling " + "parola " * 60 + "chiude la frase.")
    gloss = _definition_gloss(sentence, "Error handling")
    assert gloss.startswith("Error handling")
    assert gloss.endswith("…")
    assert "parol…" not in gloss


# ── candidate / validated samples ────────────────────────────────


def _axes(**labels):
    return {
        "signal": 0, "candidate": 20, "pending": 5, "rejected": 3,
        "conflicting": 0, "validated": 4, "acquired": 0, "consolidated": 0,
        "duplicates": 0, "consolidation_level": 0.0,
        "labels": {"signal": [], "candidate": [], "validated": [], "acquired": [],
                   "consolidated": [], **labels},
    }


def test_a_validated_subject_is_not_repeated_in_the_candidate_sample():
    validated = ["Python", "Error handling", "Availability guarantees"]
    candidates = validated + ["Mancano", "Carica"]
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=_axes(candidate=candidates,
                                             validated=validated),
    )
    candidate_section = text.split("## Candidati estratti", 1)[1].split(
        "\n## ", 1)[0]
    validated_section = text.split("## Conoscenze validate", 1)[1].split(
        "\n## ", 1)[0]
    for subject in validated:
        assert f"• {subject}" not in candidate_section
        assert f"• {subject}" in validated_section
    assert "• Mancano" in candidate_section
    assert "• Carica" in candidate_section
    # The heading still counts the WHOLE population (validated included).
    assert "mostrate 2 di 20" in candidate_section
    # And it names where the excluded subjects are shown.
    assert "«Conoscenze validate»" in candidate_section


def test_candidate_sample_falls_back_when_every_subject_is_validated():
    text = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=_axes(candidate=["Python"],
                                             validated=["Python"]),
    )
    candidate_section = text.split("## Candidati estratti", 1)[1].split(
        "\n## ", 1)[0]
    assert "• Python" in candidate_section
