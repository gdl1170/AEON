"""ACOS — AEON Cognitive Operating System facade.

Composes the twelve ACOS layers into one object AEON can boot and query:

1. Immutable Kernel          4. Dynamic Plugins        7. Thought Engine      10. Hardware Adaptation
2. Evolutionary Cortex       5. Global Attention       8. Immune System       11. Self Diagnostics
3. Cognitive Genome          6. Concept Workspace      9. Reality Loop        12. Response Architecture
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from core.acos.attention import GlobalCognitiveAttention
from core.acos.cortex import EvolutionaryCortex
from core.acos.diagnostics import SelfDiagnosticEngine
from core.acos.genome import CognitiveGenome
from core.acos.hardware import HardwareAdaptationLayer
from core.acos.immune import CognitiveImmuneSystem
from core.acos.kernel import AcosKernel
from core.acos.output import ResponseArchitecture
from core.acos.plugins import PluginRegistry
from core.acos.reality_loop import RealityLearningLoop
from core.acos.thought import ThoughtGenerationEngine
from core.acos.workspace import ConceptWorkspace
from core.state_artifacts import state_artifact_path, write_state_artifact

log = logging.getLogger(__name__)


def _acos_state_path() -> str:
    """Resolved via the governance gate (AEON_DATA_DIR / ACOS_STATE_PATH aware)."""
    return state_artifact_path("acos_state.json")


class ACOS:
    def __init__(self, context: Optional[Dict[str, Any]] = None):
        context = context or {}
        self.engine = context.get("engine")
        self.memory = context.get("memory")

        embed_fn = context.get("embed_fn") or (
            self.engine.embed_text if self.engine is not None else None
        )
        retrieval_fn = context.get("retrieval_fn") or (
            self.memory.retrieve if self.memory is not None else None
        )
        concept_fn = context.get("concept_fn")
        hypothesis_fn = context.get("hypothesis_fn")
        world_model = context.get("world_model")
        self.evaluator = context.get("evaluator")
        self.internal_thought_engine = context.get("internal_thought_engine")
        self.registry = context.get("registry") or PluginRegistry()
        self.scheduler = context.get("scheduler")

        self.adaptive = HardwareAdaptationLayer(
            profile_key=context.get("profile_key"), hardware=context.get("hardware")
        )
        self.kernel = AcosKernel(
            plugins=self.registry,
            load_manager=self.adaptive.engine.load_manager,
            scheduler=self.scheduler or self.adaptive.engine.scheduler,
        )
        self.genome = CognitiveGenome()
        self.cortex = EvolutionaryCortex()
        self.attention = GlobalCognitiveAttention(
            embed_fn=embed_fn,
            retrieval_fn=retrieval_fn,
            concept_fn=concept_fn,
        )
        self.workspace = ConceptWorkspace()
        self.thought_engine = ThoughtGenerationEngine(hypothesis_fn=hypothesis_fn)
        self.immune = CognitiveImmuneSystem(
            retrieval_fn=retrieval_fn, verify_fn=context.get("verify_fn")
        )
        self.reality_loop = RealityLearningLoop(
            evaluate_fn=context.get("evaluate_fn"), world_model=world_model,
            genome=self.genome,
        )
        self.diagnostics = SelfDiagnosticEngine()
        self.output = ResponseArchitecture()
        self.attach_memory(self.memory)
        self._booted = False

    def attach_memory(self, memory) -> None:
        self.memory = memory
        self.adaptive.engine.attach_memory(memory)

    # ── lifecycle ──────────────────────────────────────────────────────

    def boot(self) -> bool:
        self.adaptive.apply()
        self._apply_genome_to_runtime()
        ok = self.kernel.boot()
        self.cortex.seed(self.genome)
        self.kernel.snapshot(self.genome, reason="boot")
        self.load_state()
        self._booted = True
        return ok

    def _apply_genome_to_runtime(self) -> None:
        thresholds = self.genome.thresholds
        self.attention.set_thresholds(
            thresholds.get("attention", 0.3),
            thresholds.get("noise_inhibition", 0.25),
        )

    def _sync_plugin_capabilities(self) -> None:
        enabled: Dict[str, bool] = {}
        for name, capability in self.genome.capabilities.items():
            enabled[name] = float(capability) >= 0.5
        self.adaptive.engine.profile.enabled_modules = enabled

    def pre_process(self, query: str, query_embedding) -> Dict[str, Any]:
        attention = self.attention.process(query, query_embedding)
        workspace = self.workspace.construct(
            query, attention["concepts"], attention["activated_knowledge"]
        )
        return {
            "attention": attention,
            "workspace": workspace,
            "concepts": attention["concepts"],
            "knowledge": attention["activated_knowledge"],
        }

    def generate_thought(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]:
        return self.thought_engine.generate_internal(
            query,
            context.get("concepts", []),
            context.get("knowledge", []),
            context.get("workspace", {}).get("relations"),
        )

    def post_process(self, query: str, context: Dict[str, Any],
                     thought: Dict[str, Any], answer: str, confidence: float,
                     limitations: Optional[List[str]] = None,
                     sources: Optional[List[Dict[str, Any]]] = None,
                     related_questions: Optional[List[str]] = None) -> Dict[str, Any]:
        return self.output.build(
            query=query,
            attention=context.get("attention", {}),
            workspace=context.get("workspace", {}),
            thought=thought,
            answer=answer,
            confidence=confidence,
            limitations=limitations or [],
            sources=sources,
            related_questions=related_questions,
        )

    def immune_check(self, content: str, source: str = "user",
                     embedding: Any = None) -> Dict[str, Any]:
        return self.immune.protect_memory(content, source=source, embedding=embedding)

    def learn(self, prompt: str, observation: Any, context: Any = None) -> Dict[str, Any]:
        return self.reality_loop.step(prompt, observation, context)

    def evaluate_answer(self, question_embedding, answer: str, confidence: float) -> Dict[str, Any]:
        if self.evaluator is None:
            return {}
        try:
            if hasattr(self.evaluator, "evaluate_full"):
                return self.evaluator.evaluate_full(
                    question_embedding, answer, confidence
                )
            return self.evaluator.evaluate(question_embedding, answer, confidence)
        except Exception:
            log.exception("evaluator failed")
            return {}

    # ── evolution & rollback ───────────────────────────────────────────

    def evolve(self, metrics: Optional[Dict[str, float]] = None) -> dict:
        metrics = metrics or self._default_metrics()
        proposal = self.cortex.propose(self.genome, metrics)
        if proposal.get("better"):
            self.kernel.snapshot(self.genome, reason="pre_evolution")
            self.genome = self.cortex.apply(proposal)
            self._sync_plugin_capabilities()
            self._apply_genome_to_runtime()
        self.save_state()
        return {
            "fitness_current": proposal.get("fitness_current"),
            "fitness_best_child": proposal.get("fitness_best_child"),
            "applied": proposal.get("applied"),
            "genome_fingerprint": self.genome.fingerprint(),
        }

    def _default_metrics(self) -> Dict[str, float]:
        diagnostics = self.diagnostics.last_report or {}
        return {
            "answer_quality": 0.6,
            "resource_efficiency": self._resource_efficiency(),
            "reliability": self._reliability(),
            "unused_modules": len(diagnostics.get("unused_modules", [])),
        }

    def _resource_efficiency(self) -> float:
        cache = self.adaptive.engine.cache.get_state()
        load = self.adaptive.engine.load_manager.get_state()
        hit = cache.get("hit_rate", 0.0)
        suspended_penalty = 0.1 * len(load.get("suspended", []))
        return max(0.0, min(1.0, 0.5 + hit - suspended_penalty))

    def _reliability(self) -> float:
        state = self.registry.get_state()
        errors = sum(state.get("errors", {}).values())
        total = max(1, len(state.get("plugins", {})))
        return max(0.0, min(1.0, 1.0 - errors / max(1, total * 5)))

    def rollback(self, fingerprint: Optional[str] = None) -> dict:
        genome = self.kernel.rollback(fingerprint)
        if genome is None:
            return {"ok": False, "reason": "no_snapshot"}
        self.genome = genome
        self._apply_genome_to_runtime()
        self.save_state()
        return {"ok": True, "genome_fingerprint": genome.fingerprint()}

    # ── persistence ────────────────────────────────────────────────────

    def save_state(self) -> bool:
        """Persist the ACOS genome through the single governance write gate.

        Previously a raw ``open(_acos_state_path(), "w")`` bypassed the
        maintenance choke-point, so the live dev server re-stamped
        ``acos_state.json`` every save cycle even with maintenance mode ON
        (gap g39). All sidecar writes now go through core.state_artifacts.
        """
        try:
            payload = {
                "genome": self.genome.to_dict(),
                "snapshots": self.kernel.snapshots,
                "evolution_history": self.cortex.history,
                "profile": self.adaptive.profile_key,
                "saved_at": time.time(),
            }
            return write_state_artifact("acos_state.json", payload, artifact="acos_state.json").written
        except Exception:
            log.exception("ACOS state save failed")
            return False

    def load_state(self) -> bool:
        try:
            path = state_artifact_path("acos_state.json")
            if not os.path.exists(path):
                return False
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if payload.get("genome"):
                self.genome = CognitiveGenome.from_dict(payload["genome"])
            if payload.get("snapshots"):
                self.kernel.snapshots = payload["snapshots"][-self.kernel.max_snapshots:]
            if payload.get("evolution_history"):
                self.cortex.history = payload["evolution_history"]
            if payload.get("profile"):
                self.adaptive.apply(payload["profile"])
            return True
        except Exception:
            log.exception("ACOS state load failed")
            return False

    # ── introspection ──────────────────────────────────────────────────

    def run_diagnostics(self) -> dict:
        report = self.diagnostics.scan(self)
        self.save_state()
        return report

    def get_state(self) -> Dict[str, Any]:
        return {
            "booted": self._booted,
            "kernel": self.kernel.get_state(),
            "genome": self.genome.get_state(),
            "cortex": self.cortex.get_state(),
            "plugins": self.registry.get_state(),
            "attention": self.attention.get_state(),
            "workspace": self.workspace.get_state(),
            "thought": self.thought_engine.get_state(),
            "immune": self.immune.get_state(),
            "reality_loop": self.reality_loop.get_state(),
            "diagnostics": self.diagnostics.get_report(),
            "hardware": self.adaptive.get_state(),
        }
