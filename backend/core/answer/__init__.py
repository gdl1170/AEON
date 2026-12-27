"""Answer Intelligence Engine — deterministico, zero-LLM, byte-stabile.

Package governato (PRE-REGISTRO R12, AGENTS.md): costruisce risposte a /ask
SOLO da claim verificati + evidence + provenance + KG. Mai inventa fatti.
Abstention onesta = UNKNOWN quando la confidence non supera soglia.

Dipendenze ESCLUSIVE (zero god-object, zero cicli):
    questo package -> core.enhanced_knowledge_graph (SOLO read),
                     core.persistence (SOLO read via funzione esplicita)
Importare questo package NON ha side-effetti (gate R12-I02): nessun IO,
nessun bootstrap, nessuna scrittura. Il determinismo e byte-stabile a parita
di stato KG (R12-I04).
"""

__all__ = [
    "models",
    "query_understanding",
    "planner",
    "retrieval",
    "evidence_assembly",
    "inference",
    "claims",
    "confidence",
    "verifier",
    "abstention",
    "composer",
    "orchestrator",
]
