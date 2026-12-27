"""Fixtures condivisi per la suite R12 (Answer Intelligence Engine).

Costruisce un universe KG deterministico in memoria (EnhancedKnowledgeGraph)
con enable_write via guard esplicito — nessuna scrittura su state canonico,
nessun IO, nessuna rete. Le golden questions (spec R12 §40) sono in questo
stesso universe.
"""

import numpy as np
import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph


def _node(kg, label, node_type, description="", confidence=0.5, aliases=None):
    return kg.add_node(
        label, node_type, np.zeros(384),
        description=description, confidence=confidence, aliases=aliases or [],
    )


@pytest.fixture
def sample_kg():
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)

    ur = _node(
        kg, "Ultimate Raspberry", "dispositivo",
        description="Microcomputer evoluto, alimentato ad energia rinnovabile e "
                    "programmato in Python.",
        confidence=0.85, aliases=["raspberry ultimate"],
    )
    pyn = _node(
        kg, "Python", "tecnologia",
        description="Linguaggio di programmazione interpretato.",
        confidence=0.95, aliases=["linguaggio python"],
    )
    lp = _node(kg, "Linguaggio di programmazione", "concetto", confidence=0.9)
    li = _node(kg, "Linguaggio interpretato", "concetto", confidence=0.8)
    mem = _node(kg, "Microcomputer", "concetto", confidence=0.9)
    embedded = _node(kg, "Sistema embedded", "concetto", confidence=0.85)
    eco = _node(kg, "Eco-scudo", "prodotto",
                confidence=0.85, aliases=["eco scudo"])
    energia = _node(kg, "Energia", "risorsa", confidence=0.75)
    alimentazione = _node(kg, "Alimentazione", "risorsa", confidence=0.8)
    studi = _node(kg, "Studi", "ricerca", confidence=0.9)
    dato_a = _node(kg, "Dato A", "dato", confidence=0.8)
    dato_b = _node(kg, "Dato B", "dato", confidence=0.8)
    debian = _node(kg, "Debian", "software", confidence=0.85)
    vecchio = _node(kg, "Vecchio driver", "software", confidence=0.6)
    guasto = _node(kg, "Guasto", "condizione", confidence=0.7)
    sistema = _node(kg, "Sistema", "concetto", confidence=0.8)

    kg.add_edge(ur, eco, "supports", weight=0.9, confidence=0.9)
    kg.add_edge(ur, pyn, "written_in", weight=0.85, confidence=0.85)
    kg.add_edge(ur, energia, "consumes", weight=0.7, confidence=0.7)
    kg.add_edge(eco, energia, "requires", weight=0.6, confidence=0.6)
    kg.add_edge(pyn, lp, "is_a", weight=0.95, confidence=0.95)
    kg.add_edge(pyn, li, "is_a", weight=0.8, confidence=0.8)
    kg.add_edge(ur, mem, "is_a", weight=0.9, confidence=0.9)
    kg.add_edge(mem, embedded, "part_of", weight=0.7, confidence=0.7)
    kg.add_edge(alimentazione, energia, "causes", weight=0.8, confidence=0.8)
    kg.add_edge(sistema, guasto, "caused_by", weight=0.6, confidence=0.6)
    kg.add_edge(studi, dato_a, "supports", weight=0.9, confidence=0.9)
    kg.add_edge(studi, dato_b, "supports", weight=0.9, confidence=0.9)
    kg.add_edge(debian, vecchio, "requires", weight=0.6, confidence=0.6)

    # Edge obsoleto (temporal): oggi escluso, "storicamente" incluso.
    for e in kg.edges:
        if e.source_id == debian and e.target_id == vecchio:
            e.obsolete = True

    return kg


SAMPLE_KG_LABELS = [
    "Ultimate Raspberry", "Python", "Linguaggio di programmazione",
    "Linguaggio interpretato", "Microcomputer", "Sistema embedded",
    "Eco-scudo", "Energia", "Alimentazione", "Studi", "Dato A", "Dato B",
    "Debian", "Vecchio driver", "Guasto", "Sistema",
]