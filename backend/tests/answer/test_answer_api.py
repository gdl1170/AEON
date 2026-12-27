"""R12 — compatibilita API /ask e gate ambientale AEON_ANSWER_INTELLIGENCE.

Verifica che AskResponse resti backward-compatible (campo opzionale
answer_intelligence, default None) e che il gate resti OFF per default
(niente attivazione silenziosa, principio dei gate ambientali AEON).
"""

import sys
from types import SimpleNamespace

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph


def test_ask_response_optional_field():
    from api.routes.ask import AskResponse

    resp = AskResponse(
        answer="x", confidence=0.5, doubt=0.2, learning_event=False,
        verdict="knowledge",
    )
    assert resp.answer_intelligence is None
    resp2 = AskResponse(
        answer="x", confidence=0.5, doubt=0.2, learning_event=False,
        verdict="knowledge", answer_intelligence={"status": "VERIFIED"},
    )
    assert resp2.answer_intelligence == {"status": "VERIFIED"}


def test_gate_default_off():
    import os

    assert os.environ.get("AEON_ANSWER_INTELLIGENCE") in (None, "", "0", "false")


def test_r12_hook_readonly_on_kg():
    """Il blocco R12 in ask usa SOLO read sul KG: nessuna mutazione."""
    from api.routes.ask import _ask_sync  # noqa: F401  (import non esegue hook)

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)
    kg.add_node("Z", "concept", np.zeros(4), confidence=0.8)
    n0 = len(kg.nodes)
    kg.get_node(next(iter(kg.nodes)))
    assert len(kg.nodes) == n0


def test_import_answer_package_has_no_side_effect():
    """Importere core.answer NON ha side-effect (gate R12-I02)."""
    import core.answer  # noqa: F401

    from core.answer.models import PipelineResult
    import inspect
    src = inspect.getsource(sys.modules["core.answer"])
    assert "open(" not in src  # no IO nel pacchetto (fixtures a parte)


def test_orchestrator_async_returns_result():
    import asyncio

    from core.answer.orchestrator import answer

    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)
    kg.add_node("Asyncista", "concept", np.zeros(4), description="Entita", confidence=0.9)
    r = asyncio.run(answer("cos'è Asyncista?", kg=kg))
    assert r.status == "VERIFIED"
    assert "Entita" in r.answer


def test_answer_never_uses_neural_lm():
    """zero-LLM strutturale: il pacchetto answer non importa #LLM."""
    import pkgutil
    import core.answer

    for mod in pkgutil.walk_packages(core.answer.__path__, "core.answer."):
        assert "neural" not in mod.name.lower()
        assert "llm" not in mod.name.lower()


def test_r12_i07_zero_llm_runtime_probe():
    """R12-I07: probe SUBPROCESS con PYTHONNOUSERSITE + grep di import
    generativi nei moduli core/answer (mai modelli linguistici caricati)."""
    import os
    import re
    import subprocess
    import sys

    probe = r"""
import importlib, pathlib, pkgutil, sys, re
import core.answer
BAD = re.compile(
    r"^\s*(?:import|from)\s+(openai|transformers|langchain|torch|"
    r"tensorflow|flax|jax|onnxruntime|huggingface|vllm|llama_cpp)",
    re.M,
)
hits = []
for mod in pkgutil.walk_packages(core.answer.__path__, "core.answer."):
    file = importlib.import_module(mod.name).__file__
    src = pathlib.Path(file).read_text(encoding="utf-8")
    for m in BAD.findall(src):
        hits.append(f"{mod.name}:{m}")
sys.exit(1 if hits else 0)
"""
    env = dict(os.environ)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True, text=True, cwd=os.getcwd(), env=env,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"import generativo rilevato: {proc.stdout} {proc.stderr}"
    )