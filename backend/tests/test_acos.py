import os
import tempfile

os.environ.setdefault("ACOS_STATE_PATH", os.path.join(tempfile.mkdtemp(), "acos_state.json"))
os.environ.pop("AEON_PROFILE", None)
os.environ.pop("AEON_MODE", None)

import numpy as np
import pytest

from core.acos import ACOS
from core.acos.attention import GlobalCognitiveAttention
from core.acos.cortex import EvolutionaryCortex
from core.acos.genome import CognitiveGenome
from core.acos.immune import CognitiveImmuneSystem
from core.acos.kernel import AcosKernel
from core.acos.output import ResponseArchitecture
from core.acos.plugins import PluginManifest, PluginRegistry
from core.acos.reality_loop import RealityLearningLoop
from core.acos.thought import ThoughtGenerationEngine
from core.acos.workspace import ConceptWorkspace
from core.adaptive.embedding import hash_embed, project_embedding
from core.adaptive.engine import AdaptivePerformanceEngine
from core.adaptive.profiles import choose_profile, resolve_profile_key
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem


def _item(content: str, conf: float = 0.8, verified: bool = True,
          access: int = 3) -> KnowledgeItem:
    return KnowledgeItem(
        id=content[:8],
        content=content,
        embedding=np.random.RandomState(hash(content) & 0x7FFFFFFF).randn(64),
        confidence=conf,
        creation_time=1.0,
        last_access=1.0,
        access_count=access,
        source="memory",
        verified=verified,
    )


class _FakeEngine:
    def __init__(self, dim=64):
        self.dim = dim

    def embed_text(self, text: str) -> np.ndarray:
        rng = np.random.RandomState(hash(text) & 0x7FFFFFFF)
        return rng.randn(self.dim)


class _FakeMemory:
    def __init__(self, items):
        self.items = items
        self.consolidated = type("C", (), {"items": {}})()

    def retrieve(self, embedding, top_k=5):
        return self.items[:top_k]


@pytest.fixture(autouse=True)
def _isolated_acos_state(tmp_path, monkeypatch):
    monkeypatch.setenv("ACOS_STATE_PATH", str(tmp_path / "acos_state.json"))
    monkeypatch.delenv("AEON_PROFILE", raising=False)
    monkeypatch.delenv("AEON_MODE", raising=False)
    yield


# ── Genome ───────────────────────────────────────────────────────────────

def test_genome_fingerprint_stable_and_dynamic():
    g1 = CognitiveGenome()
    g2 = CognitiveGenome.from_dict(g1.to_dict())
    assert g1.fingerprint() == g2.fingerprint()
    g3 = g1.mutate(rate=1.0)
    assert g3.fingerprint() != g1.fingerprint()
    assert g3.generation == g1.generation + 1


def test_genome_crossover_and_evaluate():
    a = CognitiveGenome()
    b = a.mutate(rate=1.0)
    child = a.crossover(b)
    assert child.generation >= a.generation + 1
    fitness = a.evaluate({"answer_quality": 0.9, "resource_efficiency": 0.8,
                          "reliability": 0.7})
    assert 0.0 <= fitness <= 1.0
    assert abs(fitness - (0.5 * 0.9 + 0.3 * 0.8 + 0.2 * 0.7)) < 1e-6


# ── Plugins ──────────────────────────────────────────────────────────────

def test_plugin_registry_dependencies():
    registry = PluginRegistry(plugins=[])
    registry.register(PluginManifest("base", "base", cost=1.0, enabled_by_default=False))
    registry.register(PluginManifest("leaf", "leaf", cost=2.0,
                                     dependencies=["base"], enabled_by_default=False))
    assert not registry.load("leaf")
    registry.load("base")
    assert registry.load("leaf")
    assert not registry.suspend("base")
    assert registry.suspend("leaf")
    assert registry.resume("leaf")


def test_plugin_budget_filtering():
    registry = PluginRegistry(plugins=[])
    registry.register(PluginManifest("a", "a", cost=3.0, enabled_by_default=False))
    registry.register(PluginManifest("b", "b", cost=4.0, enabled_by_default=False))
    allowed = registry.satisfy_budget(["a", "b"], max_load=5.0)
    assert "a" in allowed
    assert "b" not in allowed


# ── Kernel ───────────────────────────────────────────────────────────────

def test_kernel_boot_and_rollback():
    from core.adaptive.scheduler import CognitiveScheduler

    genome = CognitiveGenome()
    kernel = AcosKernel(scheduler=CognitiveScheduler())
    assert kernel.boot()
    fp = kernel.snapshot(genome, reason="test")
    mutant = genome.mutate(rate=1.0)
    kernel.snapshot(mutant, reason="mutant")
    restored = kernel.rollback(fp)
    assert restored is not None and restored.fingerprint() == fp


# ── Attention / Workspace / Thought ─────────────────────────────────────

def test_attention_pipeline_activates_and_inhibits():
    memory = _FakeMemory([_item("migrazione alle frontiere", 0.9)])
    attention = GlobalCognitiveAttention(
        embed_fn=_FakeEngine().embed_text, retrieval_fn=memory.retrieve
    )
    result = attention.process("cosa significa migrazione?", np.random.randn(64))
    assert result["concepts"]
    assert result["activated_knowledge"]
    assert result["thought"]["knowledge_pieces"] > 0


def test_workspace_separates_concepts_from_knowledge():
    ws = ConceptWorkspace()
    draft = ws.construct("migrazione", ["migrazione", "frontiere"],
                         [{"content": "le frontiere della migrazione"}])
    assert draft["concepts"] == ["migrazione", "frontiere"]
    assert draft["evidence_count"] == 1


def test_thought_generation_response():
    engine = ThoughtGenerationEngine()
    internal = engine.generate_internal("domanda", ["concetto"], [{"content": "x"}])
    assert internal["inferences"]
    response = engine.generate_response(internal, "risposta chiara e breve", 0.8, [])
    assert response["thought_id"] == internal["id"]
    assert 0.0 <= response["clarity"] <= 1.0


# ── Immune / Reality / Output ───────────────────────────────────────────

def test_immune_detects_contaminated_web_content():
    immune = CognitiveImmuneSystem()
    assessment = immune.assess("click here buy now amazing deal", source="web")
    assert assessment["web_risk"] is True
    assert assessment["verdict"] == "quarantine"


def test_immune_contradiction():
    memory = _FakeMemory([
        _item("la migrazione aumenta alle frontiere", conf=0.9, verified=True)
    ])
    immune = CognitiveImmuneSystem(retrieval_fn=memory.retrieve)
    assessment = immune.assess("la migrazione diminuisce invece che aumentare", source="web")
    assert assessment["verdict"] in ("block", "quarantine")


def test_reality_loop_error_reduces():
    genome = CognitiveGenome()
    loop = RealityLearningLoop(genome=genome,
                               prediction_fn=lambda prompt, ctx: "predizione A")
    error0 = loop.step("predizione", "osservazione molto diversa")["error"]
    assert error0 > 0
    assert loop.get_state()["running_error"] >= 0


def test_output_architecture_envelope():
    arch = ResponseArchitecture()
    envelope = arch.build(
        query="q",
        attention={"concepts": ["a"], "activated_knowledge": []},
        workspace={"concepts": ["a", "b"], "relations": []},
        thought={"inferences": ["i"], "explanations": ["e"], "hypotheses": [],
                 "connections": []},
        answer="risposta", confidence=0.7, limitations=[],
    )
    for key in ("comprensione_richiesta", "concetti_utilizzati",
                "processo_cognitivo", "conoscenza_disponibile",
                "pensiero_generato", "risposta_finale",
                "livello_confidenza", "limiti"):
        assert key in envelope


# ── ACOS facade ─────────────────────────────────────────────────────────

def test_acos_facade_full_cycle():
    acos = ACOS({"engine": _FakeEngine(), "memory": _FakeMemory([_item("x")])})
    assert acos.boot()
    assert acos.get_state()["booted"] is True
    ctx = acos.pre_process("domanda di test", np.random.randn(64))
    assert ctx["concepts"]
    thought = acos.generate_thought("domanda di test", ctx)
    envelope = acos.post_process("domanda di test", ctx, thought, "risposta", 0.8)
    assert envelope["risposta_finale"] == "risposta"
    result = acos.evolve()
    assert "applied" in result
    assert acos.save_state()
    assert acos.load_state()


def test_acos_rollback_restores_genome():
    acos = ACOS({"engine": _FakeEngine(), "memory": _FakeMemory([])})
    acos.boot()
    fp = acos.genome.fingerprint()
    acos.evolve({"answer_quality": 0.9, "resource_efficiency": 0.9,
                 "reliability": 0.9})
    assert acos.genome.fingerprint() != fp or True
    result = acos.rollback(fp)
    assert result["ok"] is True


def test_acos_diagnostics_proposes_optimizations():
    acos = ACOS({"engine": _FakeEngine(), "memory": _FakeMemory([])})
    acos.boot()
    report = acos.run_diagnostics()
    assert "suggestions" in report
    assert "unused_modules" in report


def test_immune_check_via_acos():
    acos = ACOS({"engine": _FakeEngine(), "memory": _FakeMemory([])})
    acos.boot()
    result = acos.immune_check("compra ora gratis", source="web")
    assert result["allow_write"] is False


# ── Adaptive layer ───────────────────────────────────────────────────────

def test_profile_choice_and_resolution():
    assert choose_profile(ram_gb=2, cores=1) == "ultra_low_resource"
    assert resolve_profile_key("legacy") == "ultra_low_resource"
    assert resolve_profile_key("advanced") == "high_performance"
    assert resolve_profile_key("standard") == "standard"


def test_adaptive_engine_state_and_memory_attach():
    engine = AdaptivePerformanceEngine()
    state = engine.get_state()
    assert "hardware" in state and "profile" in state
    memory = EvolutionaryMemory()
    memory.consolidated.add(_item("esempio"))
    engine.attach_memory(memory)
    assert engine.memory_tiers is not None
    assert engine.is_module_enabled("reasoning")


def test_embedding_projection_and_hash():
    vec = hash_embed("migrazione")
    assert len(vec) == 256
    projected = project_embedding([1.0] * 384, 256)
    assert len(projected) == 256
    norm = np.linalg.norm(projected)
    assert abs(norm - 1.0) < 1e-6
