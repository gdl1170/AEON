from __future__ import annotations

import numpy as np

from core.air import AIRRepresentationEngine
from core.communication_intent import CommunicationIntentPlanner
from core.contradiction_object import ContradictionObjectEngine
from core.feedback_learner import FeedbackLearner
from core.lil_interface import LILInterface
from core.uncertainty_realizer import UncertaintyRealizer
from models.lil_models import (
    AirProposition,
    CommunicationGoal,
    LinguisticFeedbackType,
    SupportStatus,
    UncertaintyCategory,
)


class _Concept:
    def __init__(self, label):
        self.label = label


class _Node:
    def __init__(self, label, aliases=None):
        self.label = label
        self.aliases = aliases or []


class _Relation:
    # Mirrors ``core.semantic_graph.Relation`` (``source_id``/``target_id``).
    def __init__(self, source, target, relation_type="related"):
        self.source_id = source
        self.target_id = target
        self.relation_type = relation_type


def _make_air(conflicts=()):
    air = AIRRepresentationEngine(embed_fn=lambda x: np.zeros(384))
    graph = type("SG", (), {
        "concepts": {
            "c1": _Concept("La Terra"),
            "c2": _Concept("sferica"),
        },
        "relations": [
            _Relation("c1", "c2", "related"),
        ],
    })()
    kg = type("KG", (), {
        "nodes": {
            "n1": _Node("L'acqua"),
            "n2": _Node("H2O", aliases=["acqua"]),
        },
    })()
    ontology = type("O", (), {"nodes": {}})()
    cmc = type("CMC", (), {"get_conflicts": lambda *a, **kw: list(conflicts)})()
    mapper = type("MM", (), {
        "get_word": lambda *a, **kw: None,
    })()
    air.bind(semantic_graph=graph, knowledge_graph=kg, ontology=ontology,
             cmc=cmc, multilingual_mapper=mapper)
    return air


def _make_planner():
    air = _make_air()
    uncertainty = UncertaintyRealizer()
    feedback = FeedbackLearner()
    planner = CommunicationIntentPlanner(
        air=air,
        uncertainty_realizer=uncertainty,
        feedback_learner=feedback,
    )
    return planner, air, uncertainty, feedback


def _prop(subject, predicate, obj, confidence=0.5, status=None):
    return AirProposition(
        proposition_id=f"p_{subject}",
        subject=subject,
        predicate=predicate,
        obj=obj,
        confidence=confidence,
        status=status or SupportStatus.UNKNOWN,
    )


# ── AIR anti-hallucination gate ─────────────────────────────

def test_air_unknown_without_known_concepts():
    air = _make_air()
    prop = air.register_proposition("Materia oscura", "interagisce con", "gravità")
    assert prop.status == SupportStatus.UNKNOWN
    assert prop.confidence <= 0.25


def test_air_hypothesis_when_concepts_known():
    air = _make_air()
    prop = air.register_proposition("La Terra", "orbita intorno", "acqua")
    assert prop.status == SupportStatus.HYPOTHESIS
    assert prop.confidence <= 0.5


def test_air_supported_when_graph_relation_exists():
    air = _make_air()
    prop = air.register_proposition("La Terra", "è", "sferica")
    assert prop.status == SupportStatus.SUPPORTED
    assert prop.confidence >= 0.6


def test_air_conflict_from_cmc():
    conflict = {
        "conflict_id": "conf_1",
        "entry_a_content": "La Terra è piatta",
        "entry_b_content": "La Terra è sferica",
    }
    air = _make_air(conflicts=[conflict])
    prop = air.register_proposition("La Terra", "è", "piatta")
    assert prop.status == SupportStatus.CONFLICT
    assert prop.alternatives == ["conf_1"]
    assert prop.confidence <= 0.4


def test_air_represent_extracts_triple_it():
    air = _make_air()
    result = air.represent("La Terra è sferica e ruota.", language="it")
    assert len(result["entities"]) >= 1
    assert len(result["propositions"]) >= 1
    props = air.get_propositions()
    assert any("Terra" in p["subject"] for p in props)


def test_air_represent_extracts_triple_en():
    air = _make_air()
    result = air.represent("The Earth is round.", language="en")
    assert len(result["propositions"]) >= 1
    assert result["propositions"][0]["predicate"] == "is"


# ── Uncertainty realizer ────────────────────────────────────

def test_uncertainty_categorize_thresholds():
    ur = UncertaintyRealizer()
    assert ur.categorize(0.95) == UncertaintyCategory.CERTAIN
    assert ur.categorize(0.8) == UncertaintyCategory.CONFIDENT
    assert ur.categorize(0.7) == UncertaintyCategory.PROBABLE
    assert ur.categorize(0.5) == UncertaintyCategory.UNCERTAIN
    assert ur.categorize(0.3) == UncertaintyCategory.DOUBTFUL
    assert ur.categorize(0.1) == UncertaintyCategory.IGNORANT
    assert ur.categorize(0.0) == UncertaintyCategory.IGNORANT


def test_uncertainty_realize_unknown_is_ignorant():
    ur = UncertaintyRealizer()
    realized = ur.realize(0.3, "it", status=SupportStatus.UNKNOWN)
    assert realized["category"] == UncertaintyCategory.IGNORANT.value


def test_uncertainty_realize_proposition_unknown_without_verb():
    ur = UncertaintyRealizer()
    prop = _prop("Materia oscura", "esiste", "nell'universo", confidence=0.2,
                 status=SupportStatus.UNKNOWN)
    realized = ur.realize_proposition(prop, "it")
    assert "esiste" not in realized["sentence"]
    assert "Materia oscura" in realized["sentence"]


def test_uncertainty_realize_proposition_conflict_template():
    ur = UncertaintyRealizer()
    prop = _prop("La Terra", "è", "piatta", confidence=0.5,
                 status=SupportStatus.CONFLICT)
    realized = ur.realize_proposition(prop, "it")
    assert "contrastanti" in realized["sentence"]


# ── Communication intent planner ────────────────────────────

def test_planner_build_intent_certainty():
    planner, _, _, _ = _make_planner()
    props = [
        _prop("La Terra", "è", "sferica", confidence=0.9),
        _prop("La Terra", "è", "rotonda", confidence=0.7),
    ]
    intent = planner.build_intent(CommunicationGoal.INFORM, propositions=props)
    assert round(intent.certainty, 4) == round(0.8, 4)
    assert len(intent.evidence) == 0


def test_planner_choose_generator_unknown():
    planner, air, _, _ = _make_planner()
    prop = air.register_proposition("Glisil", "esiste", "su Keplero")
    assert prop.status == SupportStatus.UNKNOWN
    response = planner.generate_response(
        CommunicationGoal.INFORM, propositions=[prop], language="it",
    )
    assert response["strategy"]["goal"] == "express_ignorance"
    assert "informazioni sufficienti" in response["text"].lower()


def test_planner_choose_generator_conflict():
    conflict = {
        "conflict_id": "conf_2",
        "entry_a_content": "La Terra è piatta",
        "entry_b_content": "La Terra è sferica",
    }
    air = _make_air(conflicts=[conflict])
    planner = CommunicationIntentPlanner(air=air, uncertainty_realizer=UncertaintyRealizer())
    prop = air.register_proposition("La Terra", "è", "piatta")
    assert prop.status == SupportStatus.CONFLICT
    response = planner.generate_response(
        CommunicationGoal.INFORM, propositions=[prop], language="it",
    )
    assert response["strategy"]["goal"] == "present_alternatives"


def test_planner_assembly_orders_unknown_first():
    planner, air, _, _ = _make_planner()
    unknown = air.register_proposition("Glisil", "esiste", "su Keplero")
    supported = air.register_proposition("La Terra", "è", "sferica")
    response = planner.generate_response(
        CommunicationGoal.INFORM, propositions=[supported, unknown], language="it",
    )
    text = response["text"].lower()
    assert "esprimermi" in text or "informazioni sufficienti" in text or "non ho" in text
    assert "sferica" in text


def test_planner_ask_goal_appends_question():
    planner, air, _, _ = _make_planner()
    prop = air.register_proposition("Glisil", "esiste", "su Keplero")
    response = planner.generate_response(
        CommunicationGoal.ASK, propositions=[prop], concepts=["Glisil"], language="it",
    )
    assert "approfondire" in response["text"].lower()


# ── Feedback learner ────────────────────────────────────────

def test_feedback_learner_updates_effectiveness():
    fl = FeedbackLearner()
    fl.register_response("r1", {"goal": "inform", "statuses": ["unknown"]})
    fl.record_feedback("r1", LinguisticFeedbackType.GOOD, 1.0, "it")
    fl.record_feedback("r1", LinguisticFeedbackType.GOOD, 0.0, "it")
    best = fl.get_best_strategies("it")
    assert len(best) == 1
    assert best[0]["feedback_type"] == "good"
    assert best[0]["times_used"] == 2
    assert best[0]["effectiveness"] < 1.0


def test_feedback_learner_action_mapping():
    fl = FeedbackLearner()
    strategy = fl.select_strategy(LinguisticFeedbackType.HALLUCINATED, "it")
    assert strategy["action"] == "reduce_assertion_confidence"


def test_feedback_learner_persist_restore():
    fl = FeedbackLearner()
    fl.record_feedback("r1", LinguisticFeedbackType.MISUNDERSTOOD, 0.3, "it")
    data = fl.persist()
    fl2 = FeedbackLearner()
    fl2.restore(data)
    assert len(fl2.get_best_strategies("it")) == 1
    restored = fl2.get_best_strategies("it")[0]
    assert restored["action"] == "rephrase_with_clearer_terms"


# ── Contradiction objects ───────────────────────────────────

def test_contradiction_classify_types():
    engine = ContradictionObjectEngine()
    assert engine._classify_type("Nel 1990 il mare era alto", "Oggi il mare è basso") == "temporal"
    assert engine._classify_type("Quando piove la strada è bagnata", "Se non piove è asciutta") == "contextual"
    assert engine._classify_type("Forse il gatto è in casa", "Il gatto è fuori") == "apparent"
    assert engine._classify_type("Il colore è blu", "Il colore è rosso") == "unresolved"


def test_contradiction_create_explain_resolve():
    engine = ContradictionObjectEngine()
    created = engine.create_from_claims(
        claim_a="Il colore è blu", claim_b="Il colore è rosso",
        source_a="src_a", source_b="src_b",
    )
    cid = created["contradiction_id"]
    assert created["contradiction_type"] == "unresolved"
    assert created["severity"] == "high"
    explanation = engine.explain(cid, "it")
    assert "contraddizione" in explanation
    assert engine.resolve(cid, "documented")
    objs = engine.get_contradictions(status="resolved")
    assert objs[0]["contradiction_id"] == cid


def test_contradiction_sync_from_cmc():
    conflicts = [{"conflict_id": "cc1", "entry_a_content": "a", "entry_b_content": "b"}]
    cmc = type("CMC", (), {"get_conflicts": lambda *a, **kw: conflicts})()
    engine = ContradictionObjectEngine(cmc=cmc)
    assert engine.sync_from_cmc() == 1
    assert engine.sync_from_cmc() == 0
    assert engine.get_state()["synced_from_cmc"] == 1


def test_contradiction_persist_restore():
    engine = ContradictionObjectEngine()
    created = engine.create_from_claims("X è 1", "X è 2")
    data = engine.persist()
    engine2 = ContradictionObjectEngine()
    engine2.restore(data)
    restored = engine2.get_contradictions()
    assert len(restored) == 1
    assert restored[0]["contradiction_id"] == created["contradiction_id"]


# ── LIL interface end-to-end ────────────────────────────────

def test_lil_interface_respond():
    air = _make_air()
    uncertainty = UncertaintyRealizer()
    feedback = FeedbackLearner()
    planner = CommunicationIntentPlanner(
        air=air, uncertainty_realizer=uncertainty, feedback_learner=feedback,
    )
    turns = []
    conversation_learning = type("CL", (), {
        "add_turn": lambda self, role, content: turns.append((role, content)),
    })()
    lil = LILInterface(
        air=air,
        uncertainty_realizer=uncertainty,
        planner=planner,
        feedback_learner=feedback,
        conversation_learning=conversation_learning,
        embed_fn=lambda x: np.zeros(384),
    )
    response = lil.respond("Il gatto è sul tavolo", "it")
    assert response["response_id"]
    assert response["text"]
    assert response["understanding"]["proposition_count"] >= 1
    assert len(turns) == 2
    assert turns[0][0] == "user"
    assert turns[1][0] == "assistant"


def test_lil_interface_feedback_roundtrip():
    air = _make_air()
    uncertainty = UncertaintyRealizer()
    feedback = FeedbackLearner()
    planner = CommunicationIntentPlanner(
        air=air, uncertainty_realizer=uncertainty, feedback_learner=feedback,
    )
    lil = LILInterface(
        air=air, uncertainty_realizer=uncertainty,
        planner=planner, feedback_learner=feedback,
    )
    response = lil.express(goal=CommunicationGoal.INFORM, language="it")
    fb = lil.feedback(response["response_id"], LinguisticFeedbackType.GOOD, 0.9, "it")
    assert fb["strategy"]["times_used"] == 1
    assert len(lil.get_best_strategies("it")) == 1


def test_lil_interface_persist_restore():
    air = _make_air()
    air.register_proposition("La Terra", "è", "sferica")
    uncertainty = UncertaintyRealizer()
    feedback = FeedbackLearner()
    planner = CommunicationIntentPlanner(air=air, uncertainty_realizer=uncertainty)
    lil = LILInterface(
        air=air, uncertainty_realizer=uncertainty,
        planner=planner, feedback_learner=feedback,
    )
    data = lil.persist()
    assert data["air"]["propositions"]
    air2 = _make_air()
    feedback2 = FeedbackLearner()
    planner2 = CommunicationIntentPlanner(air=air2, uncertainty_realizer=UncertaintyRealizer())
    lil2 = LILInterface(
        air=air2, uncertainty_realizer=UncertaintyRealizer(),
        planner=planner2, feedback_learner=feedback2,
    )
    lil2.restore(data)
    assert len(air2.propositions) == 1
    assert air2.get_propositions()[0]["status"] == "supported"
