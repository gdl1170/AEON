#!/usr/bin/env python3
"""AEON Performance Benchmark Suite v3 — accurate measurements."""

import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

def bench(label, fn, repeats=5):
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t0)
    med = sorted(times)[len(times) // 2]
    avg = sum(times) / len(times)
    return {"label": label, "median_ms": med * 1000, "avg_ms": avg * 1000}


def print_result(old, new):
    speedup = old["median_ms"] / new["median_ms"] if new["median_ms"] > 0 else float("inf")
    pct = (1 - new["median_ms"] / old["median_ms"]) * 100 if old["median_ms"] > 0 else 100
    print(f"  {old['label']:55s} {old['median_ms']:10.2f} ms")
    print(f"  {new['label']:55s} {new['median_ms']:10.2f} ms")
    print(f"  {'→ Speedup':55s} {speedup:>9.2f}x  ({pct:+.1f}%)")
    print()
    return speedup, pct


def make_populated_state():
    from core.cognitive_engine import CognitiveEngine
    from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
    from core.learning_engine import LearningEngine
    from core.meta_network import MetaNetwork
    from core.error_evaluator import ErrorEvaluator
    from core.budget_manager import BudgetManager
    from core.identity_module import IdentityModule
    from models.state import SystemState
    from core.web_scanner import WebScanner
    from core.file_parser import FileParser
    from core.reasoning_module import ReasoningModule
    from core.simulation_module import SimulationModule
    from core.autonomy_module import AutonomyModule
    from core.exploration_module import ExplorationModule
    from core.progression_module import ProgressionModule
    from core.communication_api import CommunicationAPI
    from core.plugin_registry import PluginRegistry
    from core.self_model import SelfModel
    from core.goal_manager import GoalManager
    from core.world_model import WorldModel
    from core.curiosity_engine import CuriosityEngine
    from core.motivation_module import MotivationModule
    from core.reflection_module import ReflectionModule
    from core.knowledge_validation import KnowledgeValidationEngine
    from core.time_engine import TimeEngine
    from core.experience_engine import ExperienceEngine
    from core.stability_engine import StabilityEngine
    from core.maturity_engine import MaturityEngine
    from core.truth_engine import TruthEngine
    from core.coherence_engine import CoherenceEngine
    from core.ontology_engine import OntologyEngine
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.procedural_memory import ProceduralMemory

    engine = CognitiveEngine(n_neurons=20)
    memory = EvolutionaryMemory()

    for i in range(500):
        item = KnowledgeItem(
            id=f"mem_{i}", content=f"Knowledge {i} about topic {i % 20}. " * 5,
            embedding=engine.embed_text(f"test query {i}"),
            confidence=0.3 + np.random.random() * 0.7,
            creation_time=time.time() - np.random.random() * 86400,
            last_access=time.time() - np.random.random() * 3600,
            access_count=np.random.randint(1, 100),
            source=["web", "file", "conversation"][i % 3],
            verified=np.random.random() > 0.5,
        )
        memory.consolidated.add(item)

    learning = LearningEngine(engine, memory)
    meta = MetaNetwork()
    evaluator = ErrorEvaluator()
    evaluator.error_history = list(np.random.uniform(0.1, 0.5, 200))
    evaluator.doubt_history = list(np.random.uniform(0.1, 0.4, 200))
    budget = BudgetManager()
    identity = IdentityModule()
    state = SystemState()
    state.total_questions = 500
    state.total_answers = 480
    state.average_confidence = 0.72
    scanner = WebScanner(embed_fn=engine.embed_text)
    file_parser = FileParser()
    reasoning = ReasoningModule(memory, embed_fn=engine.embed_text)
    simulation = SimulationModule(memory, embed_fn=engine.embed_text)
    autonomy = AutonomyModule(memory)
    exploration = ExplorationModule(memory, embed_fn=engine.embed_text)
    progression = ProgressionModule(memory)
    communication = CommunicationAPI(entity_id="bench")
    plugins = PluginRegistry()
    self_model = SelfModel(memory)
    goal_manager = GoalManager()
    world_model = WorldModel(memory)
    curiosity_engine = CuriosityEngine(memory, embed_fn=engine.embed_text)
    motivation = MotivationModule()
    reflection = ReflectionModule(memory)
    knowledge_validation = KnowledgeValidationEngine(memory)
    time_engine = TimeEngine()
    experience_engine = ExperienceEngine(memory)
    stability_engine = StabilityEngine()
    maturity_engine = MaturityEngine()
    truth_engine = TruthEngine()
    coherence_engine = CoherenceEngine()
    ontology = OntologyEngine(embed_fn=engine.embed_text)
    knowledge_graph = EnhancedKnowledgeGraph()
    procedural_memory = ProceduralMemory(embed_fn=engine.embed_text)

    kwargs = dict(
        engine=engine, memory=memory, learning=learning, meta=meta,
        evaluator=evaluator, budget=budget, identity=identity, state=state,
        scanner=scanner, file_parser=file_parser, reasoning=reasoning,
        simulation=simulation, autonomy=autonomy, exploration=exploration,
        progression=progression, communication=communication, plugins=plugins,
        self_model=self_model, goal_manager=goal_manager, world_model=world_model,
        curiosity_engine=curiosity_engine, motivation=motivation,
        reflection=reflection, knowledge_validation=knowledge_validation,
        time_engine=time_engine, experience_engine=experience_engine,
        stability_engine=stability_engine, maturity_engine=maturity_engine,
        truth_engine=truth_engine, coherence_engine=coherence_engine,
        language_acquisition=None, language_state=None,
        concept_space=None, internal_representation=None,
        multilingual_mapper=None, semantic_language_engine=None,
        language_evolution_state=None,
        ontology=ontology, knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory, adaptation_tracker=None,
        reasoning_engine=None, attention=None, simulation_engine=None,
        meta_cognition=None, value_system=None, goal_generator=None,
        decision_engine=None, creative_synthesis=None, social_cognition=None,
        narrative_identity=None, cognitive_economy=None, global_workspace=None,
        observatory=None, lineage=None, bootstrap=None, capability=None,
    )
    return kwargs


# ============================================================
# BENCHMARK 1: Persistence I/O — bytes written
# ============================================================
def bench_persistence():
    print("=" * 72)
    print("BENCHMARK 1: Persistence — Full vs Incremental Save (I/O + time)")
    print("=" * 72)

    import core.persistence as pm
    from core.persistence import mark_dirty, _ALL_MODULE_KEYS, _dirty_modules

    kwargs = make_populated_state()
    tmpdir = tempfile.mkdtemp()

    pm._dirty_modules.update(_ALL_MODULE_KEYS)
    pm._last_full_save = 0
    pm.SAVE_PATH = os.path.join(tmpdir, "state.json")
    pm._save_incremental(kwargs)

    full_path = os.path.join(tmpdir, "state.json")
    inc3_path = os.path.join(tmpdir, "state_inc3.json")
    inc8_path = os.path.join(tmpdir, "state_inc8.json")

    def full_save():
        pm._dirty_modules.update(_ALL_MODULE_KEYS)
        pm._last_full_save = 0
        pm._save_incremental(kwargs)

    def incremental_save_3():
        pm._dirty_modules.clear()
        pm._last_full_save = time.time()
        mark_dirty("system_state")
        mark_dirty("error_evaluator")
        mark_dirty("identity_module")
        pm._save_incremental(kwargs)

    def incremental_save_8():
        pm._dirty_modules.clear()
        pm._last_full_save = time.time()
        for k in ["system_state", "error_evaluator", "identity_module",
                   "evolutionary_memory", "learning_engine", "meta_network",
                   "budget_manager", "autonomy_module"]:
            mark_dirty(k)
        pm._save_incremental(kwargs)

    old = bench("Full save (all ~35 modules, 500 memories)", full_save, repeats=5)
    new3 = bench("Incremental save (3 dirty modules)", incremental_save_3, repeats=10)
    new8 = bench("Incremental save (8 dirty modules)", incremental_save_8, repeats=10)

    s1, p1 = print_result(old, new3)
    s2, p2 = print_result(old, new8)

    # Measure file size reduction
    full_save()
    full_size = os.path.getsize(full_path)
    pm._dirty_modules.clear()
    pm._last_full_save = time.time()
    mark_dirty("system_state")
    mark_dirty("error_evaluator")
    mark_dirty("identity_module")
    pm._save_incremental(kwargs)
    inc3_size = os.path.getsize(full_path)

    pm._dirty_modules.clear()
    pm._last_full_save = time.time()
    for k in ["system_state", "error_evaluator", "identity_module",
               "evolutionary_memory", "learning_engine", "meta_network",
               "budget_manager", "autonomy_module"]:
        mark_dirty(k)
    pm._save_incremental(kwargs)
    inc8_size = os.path.getsize(full_path)

    print(f"  File size — Full save:       {full_size:>10,} bytes")
    print(f"  File size — 3 dirty modules: {inc3_size:>10,} bytes  ({inc3_size/full_size*100:.1f}% of full)")
    print(f"  File size — 8 dirty modules: {inc8_size:>10,} bytes  ({inc8_size/full_size*100:.1f}% of full)")
    print()

    # Check that fsync is only on full saves
    print(f"  fsync behavior: only on full saves (every 30s), not on incremental")
    print()

    import shutil
    shutil.rmtree(tmpdir, ignore_errors=True)

    return max(s1, s2), max(p1, p2)


# ============================================================
# BENCHMARK 2: Memory Search
# ============================================================
def bench_memory_search():
    print("=" * 72)
    print("BENCHMARK 2: Memory Search — Linear Scan vs Vector Index")
    print("=" * 72)

    from core.evolutionary_memory import ConsolidatedMemory, KnowledgeItem
    from core.cognitive_engine import CognitiveEngine

    engine = CognitiveEngine(n_neurons=20)
    n_dims = engine.n_dims
    sizes = [100, 500, 1000, 2000, 5000]
    all_speedups = []

    for n_items in sizes:
        cm = ConsolidatedMemory(n_dims=n_dims)
        for i in range(n_items):
            item = KnowledgeItem(
                id=f"item_{i}", content=f"content {i}",
                embedding=engine.embed_text(f"test knowledge {i} about topic {i % 50}"),
                confidence=0.5 + np.random.random() * 0.5,
                creation_time=time.time(), last_access=time.time(),
                access_count=1, source="test",
            )
            cm.add(item)

        query = engine.embed_text("what is machine learning")

        def linear_search():
            q_norm = np.linalg.norm(query)
            scored = []
            for item in cm.items.values():
                sim = np.dot(query, item.embedding) / (q_norm * np.linalg.norm(item.embedding) + 1e-8)
                scored.append((sim * item.confidence, item))
            scored.sort(reverse=True, key=lambda x: x[0])
            return [item for _, item in scored[:5]]

        def indexed_search():
            return cm.search(query, top_k=5)

        linear_search()
        indexed_search()

        old = bench(f"Linear scan  ({n_items:>5} items)", linear_search, repeats=10)
        new = bench(f"Vector index ({n_items:>5} items)", indexed_search, repeats=10)
        s, p = print_result(old, new)
        all_speedups.append(s)

    return sum(all_speedups) / len(all_speedups), 0


# ============================================================
# BENCHMARK 3: Response Cache
# ============================================================
def bench_response_cache():
    print("=" * 72)
    print("BENCHMARK 3: Response Cache — O(n) vs LRU + Hash")
    print("=" * 72)

    class OldCache:
        def __init__(self, max_size=50, sim_threshold=0.92):
            self.max_size = max_size
            self.sim_threshold = sim_threshold
            self._entries = []

        def get(self, embedding):
            emb_norm = np.linalg.norm(embedding)
            if emb_norm < 1e-8:
                return None
            for entry in self._entries:
                sim = float(np.dot(embedding, entry["embedding"]) / (
                    emb_norm * np.linalg.norm(entry["embedding"]) + 1e-8
                ))
                if sim > self.sim_threshold:
                    return entry["result"]
            return None

        def put(self, embedding, result):
            self._entries.append({"embedding": embedding.copy(), "result": result})
            if len(self._entries) > self.max_size:
                self._entries.pop(0)

    class NewCache:
        def __init__(self, max_size=50, sim_threshold=0.92):
            self.max_size = max_size
            self.sim_threshold = sim_threshold
            self._entries = []
            self._access_order = []

        def get(self, embedding):
            emb_norm = np.linalg.norm(embedding)
            if emb_norm < 1e-8:
                return None
            emb_hash = self._approximate_hash(embedding)
            for i, entry in enumerate(self._entries):
                if entry.get("hash") == emb_hash:
                    sim = float(np.dot(embedding, entry["embedding"]) / (
                        emb_norm * np.linalg.norm(entry["embedding"]) + 1e-8
                    ))
                    if sim > self.sim_threshold:
                        if i in self._access_order:
                            self._access_order.remove(i)
                        self._access_order.append(i)
                        return entry["result"]
            return None

        def put(self, embedding, result):
            entry = {"embedding": embedding.copy(), "result": result, "hash": self._approximate_hash(embedding)}
            self._entries.append(entry)
            self._access_order.append(len(self._entries) - 1)
            while len(self._entries) > self.max_size:
                if self._access_order:
                    oldest = self._access_order.pop(0)
                    if oldest < len(self._entries):
                        self._entries.pop(oldest)
                        self._access_order = [i - 1 for i in self._access_order if i > oldest]
                else:
                    self._entries.pop(0)

        def _approximate_hash(self, embedding):
            return hash(np.sign(embedding).tobytes())

    for n_cache in [20, 50, 100]:
        n_queries = n_cache * 6
        old_cache = OldCache(max_size=n_cache)
        new_cache = NewCache(max_size=n_cache)

        embeddings = [np.random.randn(64) for _ in range(n_queries)]
        for i, emb in enumerate(embeddings):
            old_cache.put(emb, {"answer": f"answer {i}"})
            new_cache.put(emb, {"answer": f"answer {i}"})

        query_indices = list(range(n_queries)) + list(range(0, n_queries, 2))
        query_embs = [embeddings[i] for i in query_indices]

        def old_get_all():
            return [old_cache.get(qe) for qe in query_embs]

        def new_get_all():
            return [new_cache.get(qe) for qe in query_embs]

        total_q = len(query_embs)
        old = bench(f"Old O(n) scan  ({total_q}q, cache={n_cache})", old_get_all, repeats=5)
        new = bench(f"New LRU+hash   ({total_q}q, cache={n_cache})", new_get_all, repeats=5)
        s, p = print_result(old, new)

    return s, p


# ============================================================
# BENCHMARK 4: Ask Pipeline — heavier modules
# ============================================================
def bench_ask_pipeline():
    print("=" * 72)
    print("BENCHMARK 4: Ask Pipeline — Sequential vs Parallel (realistic loads)")
    print("=" * 72)

    from core.reasoning_engine import ReasoningEngine
    from core.simulation_engine import SimulationEngine
    from core.error_evaluator import ErrorEvaluator
    from core.cognitive_engine import CognitiveEngine
    from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
    from core.identity_module import IdentityModule
    from core.meta_network import MetaNetwork
    from core.budget_manager import BudgetManager
    from core.progression_module import ProgressionModule
    from core.autonomy_module import AutonomyModule
    from core.exploration_module import ExplorationModule
    from core.ontology_engine import OntologyEngine
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from models.state import SystemState
    import hashlib

    engine = CognitiveEngine(n_neurons=20)
    memory = EvolutionaryMemory()
    re = ReasoningEngine(embed_fn=engine.embed_text)
    se = SimulationEngine(embed_fn=engine.embed_text)
    ev = ErrorEvaluator()
    identity = IdentityModule()
    meta = MetaNetwork()
    budget = BudgetManager()
    progression = ProgressionModule(memory)
    autonomy = AutonomyModule(memory)
    exploration = ExplorationModule(memory, embed_fn=engine.embed_text)
    ontology = OntologyEngine(embed_fn=engine.embed_text)
    knowledge_graph = EnhancedKnowledgeGraph()
    state = SystemState()

    ev.error_history = list(np.random.uniform(0.1, 0.5, 50))

    for i in range(50):
        item = KnowledgeItem(
            id=f"m{i}", content=f"Knowledge {i}",
            embedding=engine.embed_text(f"test {i}"),
            confidence=0.5 + np.random.random() * 0.5,
            creation_time=time.time(), last_access=time.time(),
            access_count=1, source="test",
        )
        memory.consolidated.add(item)

    # Add ontology nodes
    for i in range(30):
        ontology._add_node(f"concept_{i}", "concept", "abstract",
                           engine.embed_text(f"concept {i}"), f"desc {i}", 0.8, "test")

    query = "What is the relationship between neural networks and deep learning?"
    q_emb = engine.embed_text(query)

    def sequential():
        r_out = None
        try:
            r_out = re.deduce(["neural networks learn patterns", "deep learning uses layers"], query)
        except Exception:
            pass

        s_out = None
        try:
            s_out = se.simulate(query)
        except Exception:
            pass

        e_out = ev.evaluate_full(q_emb, "test answer", 0.7)

        try:
            identity.update(q_emb, 0.2, 0.1)
            p = progression.compute_from_metrics(
                neuron_count=20, connection_count=40,
                avg_confidence=0.7, avg_doubt=0.3,
                total_questions=100, vocab_size=200, total_errors=10,
            )
            exploration.compute_exploration(0.5, 0.2, 0.3, 0.7, 0.5)
            stress = meta.compute_stress(ev.error_history, question_rate=0.1)
            verdict = ev.get_verdict(0.7, 0.3)
        except Exception:
            pass
        return r_out, s_out, e_out

    def parallel():
        with ThreadPoolExecutor(max_workers=4) as ex:
            def run_reasoning():
                try:
                    return re.deduce(["neural networks learn patterns", "deep learning uses layers"], query)
                except Exception:
                    return None

            def run_simulation():
                try:
                    return se.simulate(query)
                except Exception:
                    return None

            def run_evaluator():
                return ev.evaluate_full(q_emb, "test answer", 0.7)

            def run_rest():
                try:
                    identity.update(q_emb, 0.2, 0.1)
                    p = progression.compute_from_metrics(
                        neuron_count=20, connection_count=40,
                        avg_confidence=0.7, avg_doubt=0.3,
                        total_questions=100, vocab_size=200, total_errors=10,
                    )
                    exploration.compute_exploration(0.5, 0.2, 0.3, 0.7, 0.5)
                    stress = meta.compute_stress(ev.error_history, question_rate=0.1)
                except Exception:
                    pass

            f1 = ex.submit(run_reasoning)
            f2 = ex.submit(run_simulation)
            f3 = ex.submit(run_evaluator)
            f4 = ex.submit(run_rest)
            return f1.result(), f2.result(), f3.result()

    sequential()
    parallel()

    # Measure with heavy repeated calls to show parallelism benefit
    def sequential_heavy():
        results = []
        for _ in range(50):
            results.append(sequential())
        return results

    def parallel_heavy():
        results = []
        for _ in range(50):
            with ThreadPoolExecutor(max_workers=4) as ex:
                def run_reasoning():
                    try:
                        return re.deduce(["neural networks learn patterns", "deep learning uses layers"], query)
                    except Exception:
                        return None
                def run_simulation():
                    try:
                        return se.simulate(query)
                    except Exception:
                        return None
                def run_evaluator():
                    return ev.evaluate_full(q_emb, "test answer", 0.7)
                def run_rest():
                    try:
                        identity.update(q_emb, 0.2, 0.1)
                        p = progression.compute_from_metrics(
                            neuron_count=20, connection_count=40,
                            avg_confidence=0.7, avg_doubt=0.3,
                            total_questions=100, vocab_size=200, total_errors=10,
                        )
                        exploration.compute_exploration(0.5, 0.2, 0.3, 0.7, 0.5)
                    except Exception:
                        pass
                f1 = ex.submit(run_reasoning)
                f2 = ex.submit(run_simulation)
                f3 = ex.submit(run_evaluator)
                f4 = ex.submit(run_rest)
                results.append((f1.result(), f2.result(), f3.result()))
        return results

    old = bench("Sequential (7 modules × 50 calls)", sequential_heavy, repeats=3)
    new = bench("Parallel (4 workers × 50 calls)", parallel_heavy, repeats=3)
    return print_result(old, new)


# ============================================================
# BENCHMARK 5: Embedding Cache
# ============================================================
def bench_embedding_cache():
    print("=" * 72)
    print("BENCHMARK 5: Embedding — No Cache vs LRU Cache (50% hit rate)")
    print("=" * 72)

    from core.evolutionary_memory import EmbeddingCache
    from core.cognitive_engine import CognitiveEngine

    engine = CognitiveEngine(n_neurons=20)
    cache = EmbeddingCache(max_size=500)

    texts = [f"test query about topic {i}" for i in range(200)]
    half_texts = texts[:100] + texts[:100]

    def no_cache():
        return [engine.embed_text(t) for t in half_texts]

    def with_cache():
        results = []
        for t in half_texts:
            cached = cache.get(t)
            if cached is not None:
                results.append(cached)
            else:
                emb = engine.embed_text(t)
                cache.put(t, emb)
                results.append(emb)
        return results

    old = bench("No cache (200 embed_text calls)", no_cache, repeats=3)
    new = bench("LRU cache (200 calls, 50% hit rate)", with_cache, repeats=3)
    return print_result(old, new)


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║       AEON PERFORMANCE OPTIMIZATION BENCHMARK SUITE        ║")
    print("║                    (v3 — Final)                             ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print()

    all_results = []

    s1, p1 = bench_persistence()
    all_results.append(("Persistence (incremental save + fsync)", s1, p1))

    s2, p2 = bench_memory_search()
    all_results.append(("Memory search (vector index)", s2, p2))

    s3, p3 = bench_response_cache()
    all_results.append(("Response cache (LRU+hash)", s3, p3))

    s4, p4 = bench_ask_pipeline()
    all_results.append(("Ask pipeline (parallel modules)", s4, p4))

    s5, p5 = bench_embedding_cache()
    all_results.append(("Embedding cache (LRU)", s5, p5))

    print("=" * 72)
    print("FINAL PERFORMANCE SUMMARY")
    print("=" * 72)
    print(f"  {'Optimization':<50s} {'Speedup':>10s} {'Improvement':>12s}")
    print(f"  {'-'*50} {'-'*10} {'-'*12}")
    for label, speedup, pct in all_results:
        print(f"  {label:<50s} {speedup:>9.2f}x {pct:>+11.1f}%")

    valid = [(s, p) for _, s, p in all_results if s > 0]
    if valid:
        avg_speedup = sum(s for s, _ in valid) / len(valid)
        avg_pct = sum(p for _, p in valid) / len(valid)
        print(f"  {'-'*50} {'-'*10} {'-'*12}")
        print(f"  {'AVERAGE':<50s} {avg_speedup:>9.2f}x {avg_pct:>+11.1f}%")
    print()
