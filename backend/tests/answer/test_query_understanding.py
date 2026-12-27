"""R12 — query understanding: normalizzazione, intent, relazioni, negazione,
temporalita, entita. Tutto deterministico, zero-LLM (spec R12 §5-6)."""

from core.answer import query_understanding as qu
from core.answer.models import MAX_BRANCHING, MAX_EVIDENCE, MAX_HOPS, MAX_INFERENCE_STEPS


def test_default_plan_fields():
    p = qu.understand("")
    assert p.intent == "factual"
    assert p.normalized == ""
    assert p.negation is False
    assert p.relations == []
    assert p.answer_mode == "direct"


def test_intent_factual():
    assert qu._intent_of("cos'è X?") == "factual"
    assert qu._intent_of("qualcosa di assolutamente ignoto?") == "factual"


def test_intent_causal_wins_over_diagnostic():
    assert qu._intent_of("perché c'è un errore?") == "causal"


def test_intent_diagnostic_not_causal():
    assert qu._intent_of("qual è il problema del sistema?") == "diagnostic"
    assert qu._intent_of("come trovo il bug?") == "diagnostic"


def test_intent_multi_hop_over_relational():
    assert qu._intent_of("in che modo X è collegato a Y?") == "multi_hop"


def test_intent_contradiction():
    assert qu._intent_of("c'è una contraddizione tra i dati?") == "contradiction"


def test_entity_resolution_dedup_order():
    entities = qu._resolve_entities(
        "Flask e Python", ["Flask", "Python", "Flask", "Linguaggio"]
    )
    # ordine deterministico per lunghezza desc (specifici prima), dedup
    assert entities == ["Python", "Flask"]
    assert entities.count("Flask") == 1  # dedup: una sola occorrenza


def test_relation_alias_word_boundary():
    # "usato da" non deve matchare "usa" (word boundary rispetta le forme)
    assert qu._resolve_relations("quale driver usa debian?") == ["uses"]
    # "collegato a" non deve matchare "legato a"
    assert qu._resolve_relations("X è collegato a Y") == []


def test_relation_scritto_in():
    assert qu._resolve_relations("cos'è scritto in python?") == ["written_in"]


def test_relation_direct_canonical_mention():
    assert qu._resolve_relations("what is written in python") == ["written_in"]


def test_negation_detection():
    assert qu._detect_negation("che cosa non è python?") is True
    assert qu._detect_negation("cos'è python?") is False


def test_temporal_detection():
    assert qu._detect_temporal("python storicamente è nato quando?") == "storicamente"
    assert qu._detect_temporal("cosa usa debian oggi?") == "oggi"
    assert qu._detect_temporal("cos'è python?") is None


def test_concepts_extraction():
    # con entita risolta e niente altro, i concetti residui spariscono
    # (stopwords rimosse -> nessun inventato)
    p = qu.understand("cos'è la Ultimate Raspberry?", ["Ultimate Raspberry"])
    assert p.concepts == []
    # contenuto reale residuo (non-stopword) resta nei concepts
    p2 = qu.understand("la Ultimate Raspberry produce energia verde",
                       ["Ultimate Raspberry"])
    assert "produce" in p2.concepts
    assert "energia" in p2.concepts


def test_understand_rich_plan():
    plan = qu.understand(
        "perché l'eco-scudo richiede energia?",
        ["Eco-scudo", "Energia"],
    )
    assert plan.intent == "causal"
    assert plan.answer_mode == "causal"
    assert plan.entities == ["Eco-scudo", "Energia"]  # length desc, dedup
    assert "requires" in plan.relations
    assert plan.raw == "perché l'eco-scudo richiede energia?"


def test_query_plan_to_dict_roundtrip():
    p = qu.understand("cos'è X?", ["X"])
    d = p.to_dict()
    assert set(d) >= {"intent", "entities", "relations", "temporal", "raw",
                      "tokens", "normalized", "concepts", "attributes",
                      "negation", "constraints", "resolved_entities",
                      "unresolved_entities", "answer_mode"}


def test_limits_constants():
    assert (MAX_HOPS, MAX_BRANCHING, MAX_EVIDENCE, MAX_INFERENCE_STEPS) == (3, 4, 8, 4)