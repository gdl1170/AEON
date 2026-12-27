"""F-07 — retrieval relevanza: merge per similarità + supporto lessicale + gate.

La retrieval di default dell'``EvolutionaryMemory`` concatenava gli hit
ephemeral davanti ai consolidated e troncava a ``top_k`` senza soglia di
rilevanza. Questi test fissano il contratto del fix:

* il pool è mergiato per punteggio (coseno + supporto lessicale quando il
  chiamante fornisce ``query_text``), non per appartenenza allo store;
* un item con coseno basso ma copertura lessicale della domanda viene
  recuperato e promosso sopra un item più simile ma non pertinente;
* una domanda fuori corpus non restituisce nulla (gate di rilevanza);
* un match semantico forte passa anche senza sovrapposizione lessicale;
* senza ``query_text`` l'ordine resta per similarità (compatibilità callers);
* la cache distingue ``query_text`` diversi sullo stesso embedding.
"""

from __future__ import annotations

import time

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem


def _unit(vec):
    arr = np.asarray(vec, dtype=float)
    return arr / np.linalg.norm(arr)


def _item(item_id, content, embedding, confidence=0.8):
    now = time.time()
    return KnowledgeItem(
        id=item_id,
        content=content,
        embedding=_unit(embedding),
        confidence=confidence,
        creation_time=now,
        last_access=now,
        access_count=1,
        source="test",
    )


def _memory(consolidated=(), ephemeral=()):
    memory = EvolutionaryMemory()
    for item in consolidated:
        memory.consolidated.items[item.id] = item
    for item in ephemeral:
        memory.ephemeral.items.append(item)
    return memory


def _at_cosine(cosine, dim=6, axis=1):
    """Unit vector with the given cosine against e0."""
    sine = float(np.sqrt(max(0.0, 1.0 - cosine * cosine)))
    vec = np.zeros(dim)
    vec[0] = cosine
    vec[axis] = sine
    return vec


def test_ephemeral_does_not_crowd_out_a_better_consolidated_hit():
    query = np.zeros(6)
    query[0] = 1.0
    cons = _item("c1", "Python è un linguaggio interpretato.", query)
    eph = _item("e1", "Internet is_a rete di calcolatori.", _at_cosine(0.8))
    memory = _memory(consolidated=[cons], ephemeral=[eph])

    hits = memory.retrieve(query, top_k=1, query_text="Che cos'è Python?")

    assert [h.id for h in hits] == ["c1"]


def test_lexical_support_promotes_relevant_low_cosine_item_and_gates_irrelevant():
    query = np.zeros(6)
    query[0] = 1.0
    relevant = _item(
        "relevant", "MySQL to XML conversion in PHP.", _at_cosine(0.33, axis=1))
    unrelated = _item(
        "unrelated", "A game of cards.", _at_cosine(0.50, axis=2))
    memory = _memory(consolidated=[relevant, unrelated])

    hits = memory.retrieve(
        query, top_k=5,
        query_text="Come si trasferiscono i dati da MySQL a XML con PHP?",
    )

    assert [h.id for h in hits] == ["relevant"]


def test_out_of_corpus_question_returns_no_memory():
    query = np.zeros(6)
    query[0] = 1.0
    item = _item("c1", "MySQL to XML conversion in PHP.", _at_cosine(0.50, axis=1))
    eph = _item("e1", "Internet is_a rete di calcolatori.", _at_cosine(0.45, axis=2))
    memory = _memory(consolidated=[item], ephemeral=[eph])

    assert memory.retrieve(
        query, top_k=5, query_text="Qual è la ricetta della carbonara?"
    ) == []


def test_strong_semantic_match_passes_without_lexical_overlap():
    query = np.zeros(6)
    query[0] = 1.0
    item = _item("c1", "contenuto senza termini della domanda", _at_cosine(0.9))
    memory = _memory(consolidated=[item])

    hits = memory.retrieve(query, top_k=5, query_text="concetto astratto")

    assert [h.id for h in hits] == ["c1"]


def test_without_query_text_orders_by_similarity_instead_of_store_order():
    query = np.zeros(6)
    query[0] = 1.0
    cons = _item("c1", "consolidated", _at_cosine(0.9, axis=1))
    eph = _item("e1", "ephemeral", _at_cosine(0.3, axis=2))
    memory = _memory(consolidated=[cons], ephemeral=[eph])

    hits = memory.retrieve(query, top_k=2)

    assert [h.id for h in hits] == ["c1", "e1"]


def test_cache_does_not_mix_different_query_texts_on_same_embedding():
    query = np.zeros(6)
    query[0] = 1.0
    python_item = _item("py", "Python language", _at_cosine(0.5, axis=1))
    mysql_item = _item("my", "MySQL database", _at_cosine(0.5, axis=2))
    memory = _memory(consolidated=[python_item, mysql_item])

    first = memory.retrieve(query, top_k=1, query_text="Python")
    second = memory.retrieve(query, top_k=1, query_text="MySQL")

    assert [h.id for h in first] == ["py"]
    assert [h.id for h in second] == ["my"]
