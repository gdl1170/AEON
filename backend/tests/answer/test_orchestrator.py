"""R12 — Orchestrator: contratto della pipeline completa (spec §20/§26/§30/§48).

Verifica: interfaccia async/sync equivalenti, trust (§30), provenance con
counts (§48), limit overrides, decisioni di status, ceiling canonico (§18).
Nessun IO, KG solo in memoria.
"""

import asyncio

from core.answer.models import AnswerStatus, ConversationContext
from core.answer.orchestrator import answer, answer_sync


def _golden_question():
    return "cos'è la Ultimate Raspberry?"


def test_async_matches_sync(sample_kg):
    q = _golden_question()
    sync = answer_sync(q, kg=sample_kg).to_dict()
    sync.pop("timings", None)
    async_ = asyncio.run(answer(q, kg=sample_kg)).to_dict()
    async_.pop("timings", None)
    assert async_ == sync


def test_provenance_has_traceability(sample_kg):
    r = answer_sync(_golden_question(), kg=sample_kg)
    assert r.provenance["query_id"] == r.query_id
    assert r.provenance["plan_id"] == r.plan_id
    assert r.provenance["intent"] == r.intent
    assert r.provenance["evidence_ids"]
    assert r.provenance["claim_ids"]
    assert len(r.provenance["claim_ids"]) == len(r.claims)
    # spec R12-I05: claim -> evidence -> KG copertura esplicita.
    assert "claim -> evidence -> KG" in r.provenance["coverage"]


def test_counts_observability(sample_kg):
    r = answer_sync(_golden_question(), kg=sample_kg)
    assert r.counts["claims"] == len(r.claims)
    assert r.counts["assembled"] == len(r.assembled)
    assert r.counts["verified"] == r.verification["verified"]
    assert set(r.counts) == {
        "retrieved", "assembled", "derived", "conflicts", "claims",
        "verified", "unsupported", "unresolved_entities",
    }
    # counts sono replicati in provenance (misurabili sul json /ask).
    assert r.provenance["counts"] == dict(r.counts)


def test_trust_blends_confidence_not_sources(sample_kg):
    untrusted = answer_sync(_golden_question(), kg=sample_kg, trust=None)
    assert untrusted.status == AnswerStatus.VERIFIED.value
    # source_type con trust basso: la confidence cala, MAI elimina la fonte.
    low = answer_sync(
        _golden_question(),
        kg=sample_kg,
        trust={"knowledge_graph": 0.3},
    )
    assert low.status == AnswerStatus.VERIFIED.value
    assert len(low.assembled) == len(untrusted.assembled)
    assert low.confidence <= untrusted.confidence
    # source_type non coperto: neutrale (conferma via solo edge UnityEngine).
    neutral = answer_sync(
        _golden_question(),
        kg=sample_kg,
        trust={"document": 0.001},
    )
    assert neutral.to_dict() == untrusted.to_dict()


def test_limit_overrides_bounded(sample_kg):
    r = answer_sync(
        "come sono collegati la Ultimate Raspberry e il Sistema embedded?",
        kg=sample_kg,
        limit_overrides={"max_evidence": 1, "max_hops": 1},
    )
    assert len(r.assembled) >= 1
    for d in r.derived:
        # max_hops=1: nessuna catena con provenance piu lunga di 2 id.
        assert len(d.provenance) <= 2


def test_ceiling_no_evidence(sample_kg):
    r = answer_sync("che cos'è il quasiconcetto inesistente?", kg=sample_kg)
    assert r.status == AnswerStatus.UNKNOWN.value
    assert r.abstention_ceiling <= 0.15  # NO_EVIDENCE_CEILING canonico
    # confidence_class calcolata sulla confidence effettiva (cap inclusa).
    assert r.confidence <= r.abstention_ceiling


def test_status_decision_matrix(sample_kg):
    verified = answer_sync("cos'è la Ultimate Raspberry?", kg=sample_kg)
    assert verified.status == AnswerStatus.VERIFIED.value
    unknown = answer_sync("che cos'è il quasiconcetto inesistente?", kg=sample_kg)
    assert unknown.status == AnswerStatus.UNKNOWN.value
    conflicting = answer_sync("c'è una contraddizione negli studi?", kg=sample_kg)
    assert conflicting.status == AnswerStatus.CONFLICTING.value


def test_fragment_context_instrumented(sample_kg):
    r = answer_sync(
        "in che modo la Ultimate Raspberry e collegata al Sistema embedded?",
        kg=sample_kg,
    )
    assert r.status != AnswerStatus.UNKNOWN.value
    ctx = ConversationContext(previous_question=r.question)
    r2 = answer_sync("e come?", kg=sample_kg, context=ctx)
    assert r2.conversation_note == "fragment resolved against previous topic"
    assert r2.status != AnswerStatus.UNKNOWN.value