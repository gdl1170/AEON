from core.explanation_engine import ExplanationEngine
from core.user_cognitive_interface import (
    ConversationContext,
    IntentType,
    InteractionMode,
    UserCognitiveInterface,
)
from core.user_model import InteractionRecord, UserState


def test_user_model_initial_state():
    u = UserState()
    state = u.get_state()
    assert state["user_id"] == "default"
    assert state["total_interactions"] == 0
    assert state["knowledge_level"] == 0.5
    assert state["preferences"]["verbosity"] == "normal"


def test_user_model_record_interaction():
    u = UserState()
    rec = InteractionRecord(input="hello", intent="informational", result="world")
    u.record_interaction(rec)
    assert u.total_interactions == 1
    assert len(u.interaction_history) == 1


def test_user_model_update_preferences():
    u = UserState()
    u.update_preferences({"verbosity": "high", "response_style": "technical"})
    assert u.preferences["verbosity"] == "high"
    assert u.communication_style == "technical"


def test_user_model_add_interest():
    u = UserState()
    u.add_interest("AI")
    u.add_interest("AI")
    assert len(u.interests) == 1
    u.add_interest("Robotics")
    assert len(u.interests) == 2


def test_user_model_add_project():
    u = UserState()
    u.add_project({"name": "AEON", "type": "evolution"})
    assert len(u.active_projects) == 1
    assert u.active_projects[0]["name"] == "AEON"


def test_user_model_adjust_knowledge():
    u = UserState()
    u.adjust_knowledge(0.2)
    assert u.knowledge_level == 0.7
    u.adjust_knowledge(-0.5)
    assert abs(u.knowledge_level - 0.2) < 0.001
    u.adjust_knowledge(-1.0)
    assert u.knowledge_level == 0.0
    u.adjust_knowledge(2.0)
    assert u.knowledge_level == 1.0


def test_uci_initial_state():
    uci = UserCognitiveInterface()
    state = uci.get_state()
    assert "context" in state
    assert state["current_mode"] == "conversation"
    assert len(state["available_modes"]) == 4


def test_uci_understand_intent_informational():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("What is AEON?")
    assert result.intent == IntentType.INFORMATIONAL
    assert result.confidence > 0


def test_uci_understand_intent_analytical():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("Why does this happen?")
    assert result.intent == IntentType.ANALYTICAL
    assert result.confidence > 0


def test_uci_understand_intent_creative():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("Create a poem about AI")
    assert result.intent == IntentType.CREATIVE


def test_uci_understand_intent_decisional():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("Which is the best option?")
    assert result.intent == IntentType.DECISIONAL


def test_uci_understand_intent_simulation():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("What if we tried a different approach?")
    assert result.intent == IntentType.SIMULATION


def test_uci_understand_intent_learning():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("Teach me about neural networks")
    assert result.intent == IntentType.LEARNING


def test_uci_understand_intent_correction():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("That's wrong, the answer is incorrect")
    assert result.intent == IntentType.CORRECTION


def test_uci_understand_intent_feedback():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("That was very useful")
    assert result.intent == IntentType.FEEDBACK


def test_uci_understand_intent_unknown():
    uci = UserCognitiveInterface()
    result = uci.understand_intent("")
    assert result.confidence < 0.5


def test_uci_process_input_creates_context():
    uci = UserCognitiveInterface()
    result = uci.process_input("Analyze this data set")
    assert result.intent == IntentType.ANALYTICAL
    ctx = uci.context_manager.get_or_create()
    assert ctx.turn_count == 1


def test_uci_set_mode():
    uci = UserCognitiveInterface()
    assert uci.set_mode("collaboration")
    assert uci.context_manager.get_or_create().mode == InteractionMode.COLLABORATION
    assert not uci.set_mode("invalid_mode")


def test_uci_receive_feedback():
    uci = UserCognitiveInterface()
    result = uci.receive_feedback("That was great!")
    assert result["rating"] == 0.8
    assert result["analysis"] == "positive"


def test_uci_receive_feedback_negative():
    uci = UserCognitiveInterface()
    result = uci.receive_feedback("That was bad")
    assert result["rating"] == 0.3
    assert result["analysis"] == "negative"


def test_uci_conversation_context_update():
    ctx = ConversationContext()
    ctx.update("hello world", "hi there", ["concept1", "concept2"])
    assert ctx.turn_count == 1
    assert "concept1" in ctx.active_concepts
    assert ctx.last_input == "hello world"


def test_uci_conversation_context_add_goal():
    ctx = ConversationContext()
    ctx.add_goal("Test goal")
    assert "Test goal" in ctx.goals


def test_uci_conversation_context_add_decision():
    ctx = ConversationContext()
    ctx.add_decision({"choice": "A"})
    assert len(ctx.previous_decisions) == 1


def test_uci_conversation_context_manager():
    mgr = UserCognitiveInterface().context_manager
    ctx = mgr.get_or_create("session1")
    ctx.add_goal("Goal 1")
    ctx2 = mgr.get_or_create("session1")
    assert "Goal 1" in ctx2.goals
    ctx3 = mgr.get_or_create("session2")
    assert ctx3.turn_count == 0


def test_uci_conversation_context_manager_reset():
    mgr = UserCognitiveInterface().context_manager
    ctx = mgr.get_or_create("test")
    ctx.update("input", "output", [])
    mgr.reset("test")
    assert mgr.get_or_create("test").turn_count == 0


def test_explanation_engine_initial_state():
    ee = ExplanationEngine()
    state = ee.get_state()
    assert state["total_explanations"] == 0
    assert state["last_explanation"] is None


def test_explanation_engine_build():
    ee = ExplanationEngine()
    exp = ee.build_explanation(
        conclusion="AEON is evolving",
        confidence=0.85,
        concepts_used=["emergence", "learning"],
        relevant_memories=["mem1", "mem2"],
        reasoning_types=["deductive", "causal"],
        alternatives=["Option B"],
        uncertainty_areas=["data incomplete"],
    )
    assert exp.conclusion == "AEON is evolving"
    assert exp.confidence == 0.85
    assert len(exp.steps) == 2
    assert "emergence" in exp.concepts_used
    assert "Option B" in exp.alternatives


def test_explanation_engine_explain_last():
    ee = ExplanationEngine()
    assert ee.explain_last() is None
    ee.build_explanation("test", 0.5)
    assert ee.explain_last() is not None


def test_explanation_engine_to_dict():
    ee = ExplanationEngine()
    exp = ee.build_explanation("Conclusion", 0.9, reasoning_types=["deductive"])
    d = exp.to_dict()
    assert d["conclusion"] == "Conclusion"
    assert d["confidence"] == 0.9
    assert len(d["steps"]) == 1


def test_explanation_engine_reset():
    ee = ExplanationEngine()
    ee.build_explanation("test", 0.5)
    ee.reset()
    assert ee.get_state()["total_explanations"] == 0


def test_explanation_engine_multiple_explanations():
    ee = ExplanationEngine()
    for i in range(3):
        ee.build_explanation(f"Conclusion {i}", 0.5 + i * 0.1)
    assert ee.get_state()["total_explanations"] == 3
    last = ee.explain_last()
    assert last is not None
    assert "Conclusion 2" in last.conclusion
