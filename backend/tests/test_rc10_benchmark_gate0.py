"""RC-10 FASE 0 — Gate 0: the frozen benchmark is reproducible.

What "Gate 0" means
-------------------
Before any capability may be claimed, the *instrument* must be still.  A
benchmark that returns different artifacts in different processes cannot be
used to argue that a change improved something, because the difference could
be the process.  Gate 0 therefore requires:

1. the same ``run_digest`` from six independent processes, each with a
   different ``PYTHONHASHSEED``;
2. ``pipeline_errors == 0`` (a scorer tripwire, not a tolerance);
3. the live canonical and ``users.json`` byte-identical before and after
   every run — the benchmark runs on a *fresh* node, never on the canonical;
4. the frozen manifest, the metric contract and the corpus shape unchanged.

Why six seeds and not two
-------------------------
The two defects Gate 0 actually found were both invisible to a single run:
``\", \".join(set(...))`` and "the first node that reached the top score".
With two seeds a 50/50 flip is detected half the time.  Six seeds make a
residual defect of that class a 1/6 event, and the regression suite
``test_answer_text_determinism.py`` pins each of them directly so the cost is
paid once, not on every run.

The benchmark is executed in a subprocess on purpose
----------------------------------------------------
``run_node.py`` re-points ``core.persistence.SAVE_PATH`` before importing
``main``.  Doing that inside the pytest process would poison every later test,
so the runner is invoked as a child process and only its JSON artifacts are
read back.

Cost: ~11 s per seed (ingest + 75 questions), so ~66 s for the module.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1]
_BENCH = _BACKEND / "tests" / "rc10_benchmark"
_RUNNER = _BENCH / "run_node.py"

# The benchmark runner asserts the live canonical is untouched across the
# six-seed run (~66 s), which an always-on dev writer invalidates mid-run:
# F-09 opt-in live_canonical module.
pytestmark = pytest.mark.live_canonical

#: Six independent processes.  Two are not enough (see module docstring).
SEEDS = ("0", "1", "42", "7", "123", "987654")

#: Frozen at FASE 0.  Changing any corpus/question/ontology/benchmark file
#: changes this value: that is the point, and it must be an explicit act.
FROZEN_MANIFEST = (
    "0e165bb2427e1e4892960640dfb3e8dfe83b6ff89b72e50d05f9410468fb813f"
)

#: The digest measured at FASE 0.  Kept as history: it is the value the
#: instrument produced before any extraction phase existed.  It is *not* the
#: live expectation, because ``run_digest`` covers the whole pipeline output
#: (KG + answers), and every deliberate, measured pipeline phase moves it.
FASE0_RUN_DIGEST = (
    "5b6f20555c3fd18bec5229e8124c5a926111b5ac34a255ba57538effcfd5f053"
)

#: The one digest six processes agree on *now*.  It is also reproducible from
#: the published ``artifact.json`` alone (asserted below): the record must
#: verify itself, not only the process that produced it.
#:
#: Re-frozen explicitly at the end of RC-10 FASE D (2026-10-20).  The pin had
#: been stale since batch L: it still carried the FASE 0 digest while batches
#: L / 2 / 3, FASE B and FASE C each changed the pipeline.  The determinism
#: gate itself — one digest across six ``PYTHONHASHSEED`` processes — never
#: failed; only the change-detector value lagged.  Measured history:
#:
#:   FASE 0   5b6f2055…   batch L  6778c6e5…   batch 2  06e1c882…
#:   batch 3  231dc966…   FASE B   e2c10bcf…   FASE C   e4eb63ec…
#:   FASE D   f5e5bd36…   2026-10-31 (batch-4 + B0/B5 answer text) f9e158c8…
#:   2026-10-31 (copula class and identity contractions) cee61a4d…
#:   2026-10-31 (hedges, negation, auxiliary "ha") 912eaeb0…
#:   2026-10-31 (chat turns, unrelated near-miss, English frames, verb predicates) 866e27b3…
#:   2026-11-06 (deck claims: answer card, stages, runtime wiring, causal chains) aa5d517f…
#:   2026-11-07 (abstention topic terms: no duplicates, no verbs, query spelling) 75805c8d…
#:   2026-11-07 (abstention topic is the query's noun phrase) 30b9c573…
#:   2026-11-07 (question subject before the asked category; pipeline fixes) fd397a03…
#:   2026-11-12 (answer coherence, commit 039ddd00; Gate 0 was not re-measured
#:               then — measured on HEAD 05896624 on 2026-11-14) 4ac92cac…
#:   2026-11-14 (chat turns declare processing_path conversational_turn: only
#:               q074 changes, memory_only -> conversational_turn; every
#:               extraction and answer score identical) 494265717c3d…
#:   2026-11-27 (definite descriptions -> capital_of, unique-holder role
#:               conflict: the two false structured rows Parigi/Italia and
#:               Roma/Francia become conflicting, not KG edges; answers
#:               identical; seeds 0/1/2 agree) 1903b6ff…
#:   2026-12-04 (coordinated clauses/objects, short nouns admitted by the
#:               concept gate, used_for, direct wh-answer lead: dev M1 198 ->
#:               208 pairs, P 0.896 -> 0.901, dev answers 34/35 -> 35/35;
#:               seeds 0/1/42 agree) a5e558aa…
#:   2026-12-17 (F-01..F-15/F-07 session pipeline changes; six-seed gate run
#:               on the frozen canonical 6d73bc9c, seeds 0/1/42/7/123/987654
#:               agree) b25e42bf…
#:
#: Measured with the real encoder available: without it the node runs on the
#: local 64-dim embedding and the digest differs.
#:
#: Changing the corpus/questions/ontology/benchmark/scoring files still
#: changes this value, and so does any deliberate pipeline change: re-freezing
#: is an explicit act, recorded in the phase report and the quality matrix.
# 2026-12-22: b25e42bf25d8143a -> 9a5ed2545d18d2e2. The extractor fix of 2026-12-20 moved
# it first (209 -> 210 pairs, not re-frozen then); today 8 dev answers lost a
# fact repeated from the other end. Dev scores and extraction unchanged by the latter.
# 2026-12-22 (b): 9a5ed2545d18d2e2 -> d82a5a143fa08e51. The extractor reads English
# definitions and refuses fragments: dev pairs 210 -> 226, precision 0.917 -> 0.908,
# dev scores unchanged. One digest on six seeds.
# 2026-12-23: d82a5a143fa08e51 -> 806dcf07ae4513d8. Answers quote whole sentences of
# the sources instead of recomposing relations. Scores and extraction unchanged
# (answers 51/53, conflicts 3/3, abstentions 11/11). One digest on six seeds.
# 2026-12-23 (b): 806dcf07ae4513d8 -> 3253f5762ca82915. A question gets what it asks
# or "Non lo so"; "Che rapporto c'è tra X e Y?" gets the sentence linking them.
# Scores and extraction unchanged. One digest on six seeds.
# 2026-12-24: 3253f5762ca82915 -> 4f326371e17bef71. A question in other words finds
# the sentence that answers it: one answer changed ("Dove è nato Dante Alighieri?",
# now right; answers 51/53 -> 52/53). Extraction unchanged. One digest on six seeds.
FROZEN_RUN_DIGEST = (
    "4f326371e17bef710bb5422bf1b7e4a310269a86a68b48c24d1953173d1d74de"
)

#: The canonical and the auth store are certified artifacts (GATE1).
CANONICAL = _BACKEND / "state.json"
USERS = _BACKEND / "data" / "users.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_once(seed: str, out_dir: Path) -> dict:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = seed
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("AEON_MAINTENANCE_MODE", None)
    proc = subprocess.run(
        [sys.executable, str(_RUNNER), "--out", str(out_dir), "--discard-node"],
        cwd=str(_BACKEND),
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )
    score_path = out_dir / "score.json"
    assert score_path.exists(), (
        f"runner produced no score.json for seed {seed}\n"
        f"stdout:\n{proc.stdout[-3000:]}\nstderr:\n{proc.stderr[-3000:]}"
    )
    payload = json.loads(score_path.read_text(encoding="utf-8"))
    assert proc.returncode == 0, (
        f"runner exited {proc.returncode} for seed {seed}: "
        f"{payload.get('integrity')}"
    )
    payload["_out"] = str(out_dir)
    return payload


@pytest.fixture(scope="module")
def benchmark_runs(tmp_path_factory):
    """One full benchmark run per hash seed (module-scoped: paid once)."""
    root = tmp_path_factory.mktemp("rc10_gate0")
    canonical_before = _sha256(CANONICAL)
    users_before = _sha256(USERS)

    runs = {seed: _run_once(seed, root / f"seed_{seed}") for seed in SEEDS}

    # GATE1 is asserted here, at the boundary of the whole measurement, so a
    # leak in any single seed fails the module rather than one parametrised
    # case.
    assert _sha256(CANONICAL) == canonical_before, "canonical state.json moved"
    assert _sha256(USERS) == users_before, "users.json moved"
    return runs


# ── the gate itself ──────────────────────────────────────────────────────


def test_gate0_runner_quiesces_background_runtime_before_ingest(monkeypatch):
    """The 30 s autonomous tick mutates neurons a concurrent answer reads.

    Gate 0 must not depend on whether that wall-clock cycle fires before or
    after the last questions (observed digests b25e42bf vs 0d1d21f3). The
    runner therefore stops the background runtime before ingestion.
    """
    import asyncio
    from types import SimpleNamespace

    from core import state_manager as state_manager_mod
    from tests.rc10_benchmark import run_node as rn

    calls = []

    class _Runtime:
        async def stop(self):
            calls.append("stopped")

    state = SimpleNamespace(runtime=_Runtime())
    monkeypatch.setattr(state_manager_mod, "get_state", lambda: state)

    class _Portal:
        def call(self, fn, *args):
            calls.append(getattr(fn, "__name__", str(fn)))
            return asyncio.run(fn(*args))

    client = SimpleNamespace(portal=_Portal())
    rn._quiesce_background_runtime(client)
    assert calls == ["sleep", "stop", "stopped"]


def test_gate0_one_run_digest_across_six_hash_seeds(benchmark_runs):
    digests = {seed: run["run_digest"] for seed, run in benchmark_runs.items()}
    distinct = set(digests.values())
    assert len(distinct) == 1, (
        "Gate 0 FAILED: the benchmark is not reproducible across processes.\n"
        + "\n".join(f"  seed {s:>7}: {d}" for s, d in digests.items())
    )
    assert next(iter(distinct)) == FROZEN_RUN_DIGEST, (
        "the digest moved without the corpus/contract changing"
    )


def test_gate0_runner_reports_no_pipeline_errors(benchmark_runs):
    for seed, run in benchmark_runs.items():
        assert run["answering"]["pipeline_errors"] == 0, (
            f"seed {seed}: a question raised inside the pipeline"
        )
        tripwire = run["answering"]["buckets"]["tripwire"]
        assert tripwire["pass"] == tripwire["n"], f"seed {seed}: tripwire failed"


def test_gate0_canonical_is_untouched_on_every_seed(benchmark_runs):
    for seed, run in benchmark_runs.items():
        integrity = run["integrity"]
        assert integrity["canonical_untouched"] is True, f"seed {seed} wrote the canonical"
        assert integrity["before"] == integrity["after"], f"seed {seed} moved a hash"


def test_gate0_manifest_is_the_frozen_one(benchmark_runs):
    for seed, run in benchmark_runs.items():
        assert run["manifest_sha256"] == FROZEN_MANIFEST, (
            f"seed {seed}: corpus/questions/ontology/benchmark changed"
        )


def test_gate0_metric_contract_is_declared_and_pinned(benchmark_runs):
    from tests.rc10_benchmark import scoring

    declared = benchmark_runs[SEEDS[0]]["metric_contract"]
    assert declared == scoring.METRIC_CONTRACT
    assert set(declared) == {"M1", "M2", "M3", "P"}

    contract = benchmark_runs[SEEDS[0]]["contract"]
    from tests.rc10_benchmark import benchmark as B

    assert contract["split_rule"] == B.SPLIT_RULE
    # The instrument is pinned by content, not by name.
    assert contract["scoring_sha256"] == _sha256(_BENCH / "scoring.py")
    assert contract["benchmark_sha256"] == _sha256(_BENCH / "benchmark.py")
    assert contract["questions_sha256"] == _sha256(_BENCH / "questions.jsonl")
    assert contract["corpus_py_sha256"] == _sha256(_BENCH / "corpus.py")
    assert contract["corpus_csv_sha256"] == _sha256(_BENCH / "corpus_structured.csv")
    assert contract["ontology_sha256"] == _sha256(_BENCH / "ontology.py")


# ── the benchmark itself must be the declared shape ──────────────────────


def test_benchmark_shape_is_the_frozen_one():
    from tests.rc10_benchmark import benchmark as B

    manifest = B.manifest()
    corpus = manifest["corpus"]
    assert corpus["units_total"] == 202
    assert corpus["facts_total"] == 401
    assert manifest["questions"]["total"] == 75
    assert manifest["split"]["questions"]["dev"] == 50
    assert manifest["split"]["questions"]["hidden"] == 25
    # K1 requirements: >= 3 source kinds, >= 300 sentences/records, >= 60
    # questions, and a hidden subset that is at least a quarter of the set.
    assert {"document", "file", "web"} <= set(corpus["source_kinds"])
    assert corpus["units_total"] + corpus["structured_records"] >= 300
    assert manifest["questions"]["total"] >= 60
    assert manifest["split"]["questions"]["hidden"] / manifest["questions"]["total"] >= 0.25
    # The split is a declared function of the id, never a curated partition.
    assert "digits" in B.SPLIT_RULE and "% 3" in B.SPLIT_RULE


def test_benchmark_contains_out_of_corpus_and_conflict_material():
    from tests.rc10_benchmark import benchmark as B

    questions = B.load_questions()
    categories = {}
    expects = {}
    for q in questions:
        categories[q.category] = categories.get(q.category, 0) + 1
        expects[q.expect] = expects.get(q.expect, 0) + 1
    # Adversarial + abstention coverage is part of the frozen contract.
    for required in ("out_of_corpus", "near_miss", "conflict"):
        assert categories.get(required, 0) > 0, f"missing category {required}"
    assert expects.get("abstain", 0) > 0
    assert expects.get("declare_conflict", 0) > 0
    assert categories["out_of_corpus"] >= 5
    assert categories["near_miss"] >= 3


# ── the digest must be able to move (capability, not tautology) ──────────


def test_run_digest_changes_when_an_answer_changes(benchmark_runs):
    from tests.rc10_benchmark import scoring

    payload = benchmark_runs[SEEDS[0]]
    artifact = json.loads(
        (Path(payload["_out"]) / "artifact.json").read_text(encoding="utf-8")
    )
    assert artifact["answers"], "the artifact carries no answers to perturb"

    before = scoring.run_digest(artifact)
    artifact["answers"][0]["answer"] = "testo alterato"
    assert scoring.run_digest(artifact) != before


_SYNTHETIC = {
    "manifest_sha256": "m",
    "timing": {"total_seconds": 1.0},
    "kg": {
        "nodes": 2,
        "node_labels": ["A", "B"],
        "edge_list": [
            {
                "subject": "A",
                "predicate": "is_a",
                "object": "B",
                "evidence_class": ["extracted", "no_generated_template"],
                "rules": ["validated:deadbeefdeadbeef"],
            }
        ],
    },
    "answers": [
        {
            "qid": "q1",
            "response_mode": "domain_knowledge",
            "processing_path": "knowledge_graph",
            "confidence": 0.41,
            "external_sources": 1,
            "answer": "ok",
        }
    ],
}


def test_run_digest_ignores_only_timing_and_per_run_identity():
    """The exclusion list is exactly what the docstring declares.

    Timing and the uuid part of an edge rule must not move the digest; the
    rule *family* must, because it says whether the edge went through the KAE.
    """
    from tests.rc10_benchmark import scoring

    base = scoring.run_digest(_SYNTHETIC)

    moved_time = json.loads(json.dumps(_SYNTHETIC))
    moved_time["timing"] = {"total_seconds": 999.0}
    assert scoring.run_digest(moved_time) == base

    moved_uuid = json.loads(json.dumps(_SYNTHETIC))
    moved_uuid["kg"]["edge_list"][0]["rules"] = ["validated:0123456789abcdef"]
    assert scoring.run_digest(moved_uuid) == base

    # ... but the rule family is visible.
    moved_family = json.loads(json.dumps(_SYNTHETIC))
    moved_family["kg"]["edge_list"][0]["rules"] = []
    assert scoring.run_digest(moved_family) != base

    # A different answer text is cognition, not timing.
    moved_answer = json.loads(json.dumps(_SYNTHETIC))
    moved_answer["answers"][0]["answer"] = "ok, ma diverso"
    assert scoring.run_digest(moved_answer) != base


def test_run_digest_treats_evidence_class_as_content_not_as_a_container():
    """A tuple and a list with the same content must hash identically.

    This is the defect Gate 0 found last: the producer returns a tuple, JSON
    has only lists, and ``str()`` on each gave two different digests for the
    same artifact — the runner reported one value and re-scoring its own
    published file reported another.
    """
    from tests.rc10_benchmark import scoring

    as_tuple = json.loads(json.dumps(_SYNTHETIC))
    as_tuple["kg"]["edge_list"][0]["evidence_class"] = (
        "extracted",
        "no_generated_template",
    )
    as_list = json.loads(json.dumps(_SYNTHETIC))
    assert scoring.run_digest(as_tuple) == scoring.run_digest(as_list)

    # Order inside the field is not content: it is a set of classes.
    reversed_list = json.loads(json.dumps(as_list))
    reversed_list["kg"]["edge_list"][0]["evidence_class"] = [
        "no_generated_template",
        "extracted",
    ]
    assert scoring.run_digest(reversed_list) == scoring.run_digest(as_list)

    # But the content itself matters.
    changed = json.loads(json.dumps(as_list))
    changed["kg"]["edge_list"][0]["evidence_class"] = ["generated"]
    assert scoring.run_digest(changed) != scoring.run_digest(as_list)


def test_scoring_is_a_pure_function_of_the_artifact(benchmark_runs):
    """Scoring the same artifact twice must be byte-identical.

    Run on a REAL artifact produced by the runner, not a hand-built one, so a
    hidden dependence on the clock, on the live graph or on the filesystem
    would show up.
    """
    from tests.rc10_benchmark import scoring

    payload = benchmark_runs[SEEDS[0]]
    artifact = json.loads(
        (Path(payload["_out"]) / "artifact.json").read_text(encoding="utf-8")
    )
    first = json.dumps(scoring.score(artifact), sort_keys=True, ensure_ascii=False)
    second = json.dumps(scoring.score(artifact), sort_keys=True, ensure_ascii=False)
    assert first == second
    # And it must agree with what the runner itself reported.
    assert scoring.score(artifact)["run_digest"] == payload["run_digest"]
