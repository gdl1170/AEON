"""Producer-level determinism guards for the neural subsystem.

Origin
------
`test_i_acv_5_learning_changes_only_with_evidence` was flaky because the answer
confidence that feeds the knowledge-reuse event -- and therefore the recorded
strategy outcome -- was not reproducible. Two independent causes were measured:

1. `CognitiveEngine` and `Neuron` drew their numeric state from the
   **process-global** NumPy legacy RNG (`np.random.randn/choice/uniform`), so
   identical state plus identical input produced different neuron
   `internal_state`, hence a different `neuron_agreement`, hence a different
   confidence. `PYTHONHASHSEED` has no effect on `np.random`, which is why
   fixing the hash seed did not remove the jitter.
2. The vocabulary projections were seeded with `hash(<str>)`. Builtin string
   hashing is randomized per process by `PYTHONHASHSEED`, so the unigram/bigram
   vectors -- and every embedding derived from them -- changed per process.

Both are now content-addressed via `models.neural_determinism`.

These tests are producer-level on purpose: they fail if a global-RNG draw or a
`hash()`-seeded projection is reintroduced on the confidence path, independently
of whether any particular downstream experiment happens to notice.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent

NUMERIC_PATH_FILES = (
    BACKEND / "core" / "cognitive_engine.py",
    BACKEND / "models" / "neuron.py",
)


# ── static guards ────────────────────────────────────────────────────────────


def _dotted(node: ast.AST) -> str:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _global_rng_draws(path: Path) -> list[int]:
    """Line numbers of `np.random.<draw>()` calls (comments/strings excluded)."""
    hits: list[int] = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _dotted(node.func).startswith("np.random."):
            hits.append(node.lineno)
    return hits


def _hash_calls(path: Path) -> list[int]:
    hits: list[int] = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _dotted(node.func) == "hash":
            hits.append(node.lineno)
    return hits


@pytest.mark.parametrize("path", NUMERIC_PATH_FILES, ids=lambda p: p.name)
def test_no_process_global_rng_draws_on_the_numeric_path(path: Path):
    """No `np.random.<draw>` call may survive on the numeric path.

    Explicitly seeded constructors (`RandomState(seed)`, `default_rng(seed)`)
    and the content-addressed `models.neural_determinism` helper are allowed;
    this asserts on the *process-global unseeded* namespace only.
    """
    offenders = [
        f"{path.name}:{lineno}: {path.read_text(encoding='utf-8').splitlines()[lineno - 1].strip()}"
        for lineno in _global_rng_draws(path)
    ]
    assert offenders == [], "unseeded global RNG draw(s):\n" + "\n".join(offenders)


@pytest.mark.parametrize("path", NUMERIC_PATH_FILES, ids=lambda p: p.name)
def test_no_builtin_hash_seeds_a_numeric_projection(path: Path):
    """`hash()` on a str is per-process randomized; it must not seed numbers."""
    offenders = [f"{path.name}:{lineno}" for lineno in _hash_calls(path)]
    assert offenders == [], f"hash()-seeded projection(s): {offenders}"


def test_determinism_helper_is_content_addressed():
    from models import neural_determinism as nd

    a = nd.vector(6, "ctx", np.arange(4.0))
    b = nd.vector(6, "ctx", np.arange(4.0))
    c = nd.vector(6, "ctx", np.arange(5.0))
    assert np.array_equal(a, b), "same context must yield the same draw"
    assert not np.array_equal(a, c), "different context must yield a different draw"
    # order sensitivity
    assert nd.seed_bytes("x", "y") != nd.seed_bytes("y", "x")
    # ordinals are distinct but reproducible per sequence
    assert nd.next_ordinal() + 1 == nd.next_ordinal()


def test_neuron_create_is_deterministic_given_a_seed():
    from models.neuron import Neuron

    emb = np.arange(8.0)
    n1 = Neuron.create(16, seed=("experience", emb))
    n2 = Neuron.create(16, seed=("experience", emb))
    n3 = Neuron.create(16, seed=("other", emb))
    assert np.array_equal(n1.internal_state, n2.internal_state)
    assert n1.weight == n2.weight
    assert not np.array_equal(n1.internal_state, n3.internal_state)
    # without an explicit seed, fresh neurons must still be distinct
    assert not np.array_equal(Neuron.create(16).internal_state, Neuron.create(16).internal_state)


# ── producer determinism across processes ────────────────────────────────────

_PROBE = r"""
import hashlib, json, sys
import numpy as np
sys.path.insert(0, %(backend)r)
from core.cognitive_engine import CognitiveEngine

engine = CognitiveEngine(n_dims=32, n_neurons=6, embedding_mode="legacy")
texts = [
    "Spiega cos'e Ultimate Raspberry.",
    "Quali sono le caratteristiche di Ultimate Raspberry?",
]
emb = [engine.embed_text(t) for t in texts]
digest = hashlib.sha256()
for v in emb:
    digest.update(np.ascontiguousarray(v, dtype=np.float64).tobytes())
states = sorted(
    hashlib.sha256(np.ascontiguousarray(n.internal_state, dtype=np.float64).tobytes()).hexdigest()
    for n in engine.neurons.values()
)
wiring = sorted(
    (c.target_id, round(c.weight, 12)) for n in engine.neurons.values() for c in n.connections
)
print(json.dumps({
    "hashseed": __import__("os").environ.get("PYTHONHASHSEED"),
    "embedding_digest": digest.hexdigest(),
    "neuron_states": states,
    "wiring_weight_sum": round(sum(w for _, w in wiring), 9),
    "wiring_degree": len(wiring),
}))
"""


def _run_probe(hashseed: str) -> dict:
    env = dict(os.environ, PYTHONHASHSEED=hashseed, PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"] = str(BACKEND)
    proc = subprocess.run(
        [sys.executable, "-c", _PROBE % {"backend": str(BACKEND)}],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
        timeout=300,
    )
    assert proc.returncode == 0, f"probe failed (seed={hashseed}):\n{proc.stderr[-2000:]}"
    line = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")][-1]
    return json.loads(line)


def test_embeddings_and_neuron_state_are_identical_across_processes_and_hash_seeds():
    runs = [_run_probe(seed) for seed in ("0", "1", "42", "7", "123")]
    digests = {r["embedding_digest"] for r in runs}
    assert len(digests) == 1, f"embedding digest diverged across processes/seeds: {digests}"
    # neuron ids are opaque uuid keys, so compare the state multiset
    state_sets = {tuple(r["neuron_states"]) for r in runs}
    assert len(state_sets) == 1, "neuron internal_state diverged across processes/seeds"
    weights = {r["wiring_weight_sum"] for r in runs}
    assert len(weights) == 1, f"wiring weights diverged: {weights}"
    assert len({r["wiring_degree"] for r in runs}) == 1, "wiring degree diverged"


def test_neuron_agreement_is_reproducible_for_the_same_state():
    """The confidence component that carried the nondeterminism."""
    from core.cognitive.confidence_engine import ConfidenceEngine
    from core.cognitive_engine import CognitiveEngine

    def once() -> float:
        engine = CognitiveEngine(n_dims=32, n_neurons=6, embedding_mode="legacy")
        emb = engine.embed_text("Spiega cos'e Ultimate Raspberry.")
        engine.process_question(emb)
        ce = ConfidenceEngine()
        out = ce.compute(
            query_embedding=emb,
            memory_items=[],
            activated_neuron_ids=list(engine._last_activated_ids),
            engine=engine,
        )
        return float(out.neuron_agreement)

    values = [once() for _ in range(3)]
    assert len(set(values)) == 1, f"neuron_agreement not reproducible in-process: {values}"
