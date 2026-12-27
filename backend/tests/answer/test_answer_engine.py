"""R12 — Answer Intelligence Engine: orchestrazione end-to-end + golden questions.

Golden questions (spec R12 §40) eseguite sulla fixture `sample_kg`:
factual, relation-implementation, relation, multi-hop, causal, diagnostic,
unknown, conflict, temporal, conversational. Ogni test e deterministico e
non tocca lo stato canonico (KG in memoria).
"""

import numpy as np

from core.answer.models import AnswerStatus, ConversationContext
from core.answer.orchestrator import answer_sync

def _resolve_entities(kg):
    return [n.label for n in kg.nodes.values()]


def test_golden_factual(sample_kg):
    r = answer_sync("cos'è la Ultimate Raspberry?", kg=sample_kg)
    assert r.intent == "factual"
    assert r.status == AnswerStatus.VERIFIED.value
    assert len(r.claims) > 0
    assert "Ultimate Raspberry" in r.answer or "Microcomputer" in r.answer
    # mai inventa: lo statement deve essere contenuto (non generato)
    for c in r.claims:
        assert c.verification == "VERIFIED"
    assert r.confidence > 0


def test_golden_relation_implementation(sample_kg):
    r = answer_sync("in che linguaggio è scritta la Ultimate Raspberry?", kg=sample_kg)
    assert r.intent in ("factual", "relational")
    assert "Python" in r.answer
    # anti-conflitto semantico critico: MAI "Ultimate Raspberry is_a Python"
    assert "Ultimate Raspberry is_a Python" not in r.answer
    for c in r.claims:
        assert "Ultimate Raspberry is_a Python" not in c.statement


def test_golden_relation(sample_kg):
    r = answer_sync("qual è la relazione tra Ultimate Raspberry e Eco-scudo?", kg=sample_kg)
    assert r.status == AnswerStatus.VERIFIED.value
    assert any("supports" in c.statement for c in r.claims)


def test_golden_multi_hop(sample_kg):
    r = answer_sync(
        "come sono collegati la Ultimate Raspberry e il Sistema embedded?",
        kg=sample_kg,
    )
    assert r.intent in ("multi_hop", "relational")
    assert r.status == AnswerStatus.VERIFIED.value
    # un percorso di >=2 edge deve comparire (derived/multihop)
    assert any(c.type == "DERIVED_FACT" for c in r.claims)


def test_golden_multi_hop_chain_explicit(sample_kg):
    r = answer_sync(
        "in che modo la Ultimate Raspberry e collegata al Sistema embedded?",
        kg=sample_kg,
    )
    assert r.intent == "multi_hop"
    assert r.status == AnswerStatus.VERIFIED.value
    assert any(c.type == "DERIVED_FACT" for c in r.claims)


def test_golden_causal(sample_kg):
    r = answer_sync("qual è la causa dell'energia?", kg=sample_kg)
    assert r.status == AnswerStatus.VERIFIED.value
    causal = [c for c in r.claims if c.type == "CAUSE"]
    assert any("causes" in c.statement for c in causal)


def test_golden_diagnostic(sample_kg):
    r = answer_sync("qual è il problema del sistema?", kg=sample_kg)
    assert r.intent == "diagnostic"
    assert r.answer_mode == "diagnostic"
    assert r.status == AnswerStatus.VERIFIED.value
    assert "Guasto" in r.answer


def test_golden_unknown(sample_kg):
    r = answer_sync("che cos'è il quasiconcetto inesistente?", kg=sample_kg)
    assert r.intent in ("factual", "unknown")
    assert r.status == AnswerStatus.UNKNOWN.value
    assert "abstention" in r.abstention.get("explanation", "") or \
        "Non esiste evidenza" in r.answer
    assert set(r.abstention.get("reasons", [])) & {
        "insufficient_evidence", "unknown", "low_confidence",
    }


def test_golden_conflict(sample_kg):
    r = answer_sync("c'è una contraddizione negli studi?", kg=sample_kg)
    assert r.intent == "contradiction"
    assert r.status == AnswerStatus.CONFLICTING.value
    assert len(r.conflicts) > 0
    assert "contraddizione" in r.answer.lower() or "CONTRADDIZIONE" in r.answer


def test_golden_temporal_today_excludes_obsolete(sample_kg):
    r = answer_sync("quali driver richiede debian oggi?", kg=sample_kg)
    assert r.status == AnswerStatus.UNKNOWN.value or \
        all("Vecchio driver" not in c.statement for c in r.claims)


def test_golden_temporal_historical_includes_obsolete(sample_kg):
    r = answer_sync("quali driver richiedeva debian storicamente?", kg=sample_kg)
    historical = [c for c in r.claims if "Vecchio driver" in c.statement]
    assert any(c.status if hasattr(c, "status") else True for c in historical)


def test_golden_conversational_fragment(sample_kg):
    r = answer_sync(
        "come sono collegati la Ultimate Raspberry e il Sistema embedded?",
        kg=sample_kg,
    )
    assert r.status != AnswerStatus.UNKNOWN.value
    ctx = ConversationContext(previous_question=r.question)
    r2 = answer_sync("e come?", kg=sample_kg, context=ctx)
    assert r2.conversation_note == "fragment resolved against previous topic"
    assert r2.status != AnswerStatus.UNKNOWN.value


def test_determinism_5x(sample_kg):
    q = "in che modo la Ultimate Raspberry e collegata al Sistema embedded?"
    first = answer_sync(q, kg=sample_kg).to_dict()
    for _ in range(5):
        again = answer_sync(q, kg=sample_kg).to_dict()
        assert again == first


def test_query_id_stable(sample_kg):
    q = "cos'è la Ultimate Raspberry?"
    ids = {answer_sync(q, kg=sample_kg).query_id for _ in range(3)}
    assert len(ids) == 1


def test_entity_resolution_via_alias(sample_kg):
    # "raspberry ultimate" e alias di "Ultimate Raspberry"
    r = answer_sync("cos'è la raspberry ultimate?", kg=sample_kg)
    assert r.resolved_entities or any(
        "Ultimate Raspberry" in c.statement for c in r.claims
    )
    plan = answer_sync("cos'è la raspberry ultimate?", kg=sample_kg)
    assert plan.entities  # risolto (non vuoto)


def test_no_side_effect_on_shared_kg(sample_kg):
    n0 = len(sample_kg.nodes)
    e0 = len(sample_kg.edges)
    answer_sync("cos'è la Ultimate Raspberry?", kg=sample_kg)
    answer_sync("c'è una contraddizione negli studi?", kg=sample_kg)
    assert len(sample_kg.nodes) == n0
    assert len(sample_kg.edges) == e0


def test_retrieval_relation_filter_no_faux_is_a(sample_kg):
    r = answer_sync("in che cosa è scritta la Ultimate Raspberry?", kg=sample_kg)
    # nessuna confusione tra written_in e is_a sulla stessa entita
    assert "Ultimate Raspberry is_a Python" not in r.answer


def test_multihop_limit_bounds_claims(sample_kg):
    kg = sample_kg
    # catena A->B->C->D->E di `part_of`: la chiusura non deve superare max_hops
    ids = []
    labels = ["N%d" % i for i in range(6)]
    for lab in labels:
        ids.append(kg.add_node(lab, "concetto", np.zeros(384)))
    for a, b in zip(ids, ids[1:]):
        kg.add_edge(a, b, "part_of", weight=0.5, confidence=0.5)
    from core.answer.models import MAX_HOPS
    from core.answer.inference import transitive_closure
    from core.answer.retrieval import retrieve_from_kg

    ev = retrieve_from_kg(kg, [labels[0]])
    derived = transitive_closure(ev, max_hops=MAX_HOPS)
    for d in derived:
        # ogni chain: len(provenance) sopravvive al bound di hop
        assert len(d.provenance) <= MAX_HOPS + 1


def test_question_with_negation_abstains(sample_kg):
    r = answer_sync("che cos'è la non-esistente svuota?", kg=sample_kg)
    assert r.status == AnswerStatus.UNKNOWN.value


def test_answer_contains_no_llm_marker(sample_kg):
    r = answer_sync("cos'è la Ultimate Raspberry?", kg=sample_kg)
    assert "neural" not in r.answer.lower()
    assert "LM" not in r.answer