"""G4 — MEMORY_DEDUCTION is emitted only after a REAL deduction.

``test_definition_proof.py`` proves the public ``/ask`` acquisition chain. This
module proves the reasoning PRIMITIVE behind the ``MEMORY_DEDUCTION`` strategy's
conclusion, using real objects (a real ``EvolutionaryMemory`` + a real
``ReasoningModule``; no monkeypatch, no fabricated path):

  positive  with evidence   real memory item sharing a meaningful token with the
                             query and confidence > 0.5 -> non-empty conclusion
                             + supporting_evidence + evidence_units, and the
                             router's own attribution predicate credits it.
  negative  without evidence no relevant memory -> empty conclusion, confidence
                             0.0, empty evidence; the predicate credits nobody
                             (the caller falls back, it never invents).
  relevance threshold        a low-confidence item is NOT matched.
  deterministic repetition   same inputs -> identical conclusion/confidence/
                             evidence.
  structure survives         a fresh module over the same persistent memory
                             reproduces the deduction (post-restart analogue).

Honest scope (declared, NOT hidden): this proves the primitive and the
attribution rule. On the current public corpus the public ``/ask`` path still
routes real outcomes to ``DOMAIN_COMPOSITION`` and does not reach
``MEMORY_DEDUCTION`` — that reachability residue remains OPEN (cluster
``rc-c-attribution-residue``); this test neither claims nor closes it.
"""

import numpy as np

from core.cognitive_router import CognitiveRouter
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.reasoning_module import ReasoningModule, _meaningful_tokens

QUERY = "come funziona quantinia?"


def _stable_hash(s):
    return sum(ord(c) for c in s)


def _embed(text):
    """Deterministic local embedding: no model, same text -> same vector."""
    v = np.zeros(4)
    for tok in _meaningful_tokens(text):
        v[_stable_hash(tok) % 4] += 1.0
    if not v.any():
        v[0] = 1.0
    return v


def _item(content, confidence, *, source="experience"):
    return KnowledgeItem(
        id=f"it_{_stable_hash(content) % 10**8}",
        content=content,
        embedding=_embed(content),
        confidence=confidence,
        creation_time=0.0,
        last_access=0.0,
        access_count=1,
        source=source,
    )


def _memory_with(*items):
    mem = EvolutionaryMemory()
    for it in items:
        mem.store_experience_raw(it)
    return mem


def _credited(output):
    """The exact predicate the router uses to credit a strategy's conclusion."""
    return bool(CognitiveRouter._reasoning_conclusion_text(None, output))


# ── positive: a real deduction, with evidence ─────────────────────────────

def test_positive_deduction_produces_conclusion_and_evidence():
    mem = _memory_with(
        _item("Quantinia supporta la deduzione distribuita.", 0.6),
        _item("Il meteo di domani resta incerto.", 0.6),
    )
    rm = ReasoningModule(memory=mem, embed_fn=_embed)
    res = rm.deduce(["quantinia"], QUERY)

    assert res.reasoning_type == "deduction"
    assert res.conclusion, "a relevant memory item must yield a conclusion"
    assert res.confidence > 0.0
    assert res.supporting_evidence, "conclusion must carry supporting evidence"
    assert res.evidence_units, "conclusion must carry structured evidence"
    assert _credited(res), "the router must credit MEMORY_DEDUCTION here"


def test_positive_deduction_matches_only_query_relevant_item():
    mem = _memory_with(
        _item("Quantinia supporta la deduzione distribuita.", 0.6),
        _item("Il meteo di domani resta incerto.", 0.6),
    )
    rm = ReasoningModule(memory=mem, embed_fn=_embed)
    res = rm.deduce(["quantinia"], QUERY)
    # only the Quantinia item shares a meaningful token with the query
    assert "Quantinia" in res.conclusion
    assert "meteo" not in res.conclusion


# ── negative: no evidence -> no conclusion, nobody credited ───────────────

def test_negative_deduction_invents_nothing():
    rm = ReasoningModule(memory=EvolutionaryMemory(), embed_fn=_embed)
    res = rm.deduce(["quantinia"], QUERY)
    assert res.conclusion == ""
    assert res.confidence == 0.0
    assert res.supporting_evidence == []
    assert res.evidence_units == []
    assert not _credited(res), "no deduction must never be credited"


def test_low_confidence_item_is_not_a_match():
    mem = _memory_with(_item("Quantinia supporta la deduzione.", 0.5))
    rm = ReasoningModule(memory=mem, embed_fn=_embed)
    res = rm.deduce(["quantinia"], QUERY)
    # confidence must be strictly > 0.5 to count as knowledge
    assert res.conclusion == ""
    assert res.confidence == 0.0
    assert not _credited(res)


def test_irrelevant_item_does_not_match():
    mem = _memory_with(_item("Il meteo di domani resta incerto.", 0.9))
    rm = ReasoningModule(memory=mem, embed_fn=_embed)
    res = rm.deduce(["quantinia"], QUERY)
    assert res.conclusion == ""
    assert not _credited(res)


# ── determinism + structure survival ──────────────────────────────────────

def test_deduction_is_deterministic_across_repetition():
    mem = _memory_with(_item("Quantinia supporta la deduzione distribuita.", 0.6))
    rm = ReasoningModule(memory=mem, embed_fn=_embed)
    first = rm.deduce(["quantinia"], QUERY)
    second = rm.deduce(["quantinia"], QUERY)
    assert first.conclusion == second.conclusion
    assert first.confidence == second.confidence
    assert first.supporting_evidence == second.supporting_evidence
    assert first.evidence_units == second.evidence_units


def test_structure_survives_a_fresh_module_over_the_same_memory():
    """A freshly built module (post-restart analogue) over the SAME persistent
    memory reproduces the deduction: the result is a function of the stored
    structure, not of mutable module state."""
    mem = _memory_with(_item("Quantinia supporta la deduzione distribuita.", 0.6))
    a = ReasoningModule(memory=mem, embed_fn=_embed).deduce(["quantinia"], QUERY)
    b = ReasoningModule(memory=mem, embed_fn=_embed).deduce(["quantinia"], QUERY)
    assert a.conclusion == b.conclusion
    assert a.confidence == b.confidence
    assert _credited(a) and _credited(b)
