
from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import EvolutionaryMemory
from core.file_parser import FileParser
from core.synthesis_orchestrator import SynthesisOrchestrator
from models.state import QuestionAnalysis


def test_orchestrator_initialization():
    engine = CognitiveEngine(5)
    memory = EvolutionaryMemory()
    file_parser = FileParser()
    orch = SynthesisOrchestrator(engine, memory, file_parser)
    assert orch.engine is engine
    assert orch.memory is memory


def test_orchestrator_synthesize_empty():
    engine = CognitiveEngine(5)
    memory = EvolutionaryMemory()
    file_parser = FileParser()
    orch = SynthesisOrchestrator(engine, memory, file_parser)

    emb = engine.embed_text("test question")
    analysis = QuestionAnalysis.from_text("test question", emb)
    result = orch.synthesize(analysis, "I don't know", 0.5, 0.4)
    assert result.answer is not None
    assert isinstance(result.evidence, list)
    assert isinstance(result.doubt_reasons, list)
    assert isinstance(result.knowledge_gaps, list)
    assert result.processing_path in ("memory_only", "neural_only")


def test_orchestrator_retrieve_memory():
    engine = CognitiveEngine(5)
    memory = EvolutionaryMemory()
    file_parser = FileParser()
    orch = SynthesisOrchestrator(engine, memory, file_parser)

    from core.evolutionary_memory import KnowledgeItem
    emb = engine.embed_text("stored knowledge")
    memory.consolidated.add(KnowledgeItem(
        id="test1", content="Q: stored knowledge A: this is stored data",
        embedding=emb, confidence=0.9,
        creation_time=0, last_access=0, access_count=5,
        source="test", verified=True,
    ))

    items = orch._retrieve_relevant_memory(emb, top_k=5)
    assert len(items) >= 1
    assert items[0]["source_type"] == "memory_consolidated"


def test_orchestrator_deduplicate():
    engine = CognitiveEngine(5)
    memory = EvolutionaryMemory()
    file_parser = FileParser()
    orch = SynthesisOrchestrator(engine, memory, file_parser)

    items = [
        {"content": "same content abc", "score": 0.9, "source_type": "memory_ephemeral",
         "confidence": 0.8, "reason": "test", "source_name": "t1"},
        {"content": "same content abc", "score": 0.8, "source_type": "memory_consolidated",
         "confidence": 0.9, "reason": "test", "source_name": "t2"},
        {"content": "different content", "score": 0.7, "source_type": "web",
         "confidence": 0.7, "reason": "test", "source_name": "t3"},
    ]
    deduped = orch._deduplicate(items)
    assert len(deduped) == 2  # two unique texts


def test_orchestrator_processing_path():
    engine = CognitiveEngine(5)
    memory = EvolutionaryMemory()
    file_parser = FileParser()
    orch = SynthesisOrchestrator(engine, memory, file_parser)

    path = orch._determine_processing_path([], None)
    assert path == "neural_only"

    path2 = orch._determine_processing_path(
        [type('obj', (object,), {"source_type": "memory_consolidated"})()],
        None,
    )
    assert path2 == "memory_only"


def test_extract_answer_part():
    from core.synthesis_orchestrator import _extract_answer_part
    result = _extract_answer_part("Q: hello A: world")
    assert result == "world"

    result2 = _extract_answer_part("just text")
    assert result2 == "just text"

    result3 = _extract_answer_part("Q: hello A: Based on my sources: found info")
    assert result3 == "found info"
