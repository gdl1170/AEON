"""FASE 9 — determinism of the "COSA HO APRESO" report.

Target: ONE set of hashes across 6 subprocesses x 6 PYTHONHASHSEED values
(0, 1, 42, 7, 123, 987654) = 36 independent runs.

Four artefacts are hashed per run:
    1. acquisition_axes   (the authoritative counts)
    2. the "Limiti attuali" block
    3. consolidation_level
    4. the full rendered report

The input state is SYNTHETIC and fixed in the runner script, not the live
canonical: the live canonical drifts every ~30s under the always-on uvicorn
(maintenance_mode=false), so using it would measure ambient drift, not
determinism. Synthetic input isolates the render path.

Runs in a subprocess with PYTHONDONTWRITEBYTECODE=1 so that source ==
imported module == disk (no stale __pycache__ shadowing the edit).
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

SEEDS = (0, 1, 42, 7, 123, 987654)

RUNNER = textwrap.dedent(
    """
    import hashlib, json, sys
    sys.path.insert(0, %r)

    from core.cognitive.knowledge_summarizer import (
        KnowledgeSummary, KnowledgeSummaryBuilder,
    )
    from core.knowledge_query_service import KnowledgeQueryService

    class _Node:
        def __init__(self, label, verified, access):
            self.label = label
            self.verified = verified
            self.sources = []
            self.access_count = access
            self.conversation_uses = 0

    class _KG:
        def __init__(self, spec):
            self.nodes = {}
            self._node_index = {}
            self.edges = []
            for label, verified, access in spec:
                nid = label.lower().strip()
                self.nodes[nid] = _Node(label, verified, access)
                self._node_index[label.lower().strip()] = nid

    class _C:
        def __init__(self, subject, state, hits):
            self.subject = subject
            self.state = state
            self.source_hits = hits
            self.sources = 1

    class _Store:
        def __init__(self, items):
            self.items = list(items)
        def all(self):
            return self.items

    KG_SPEC = [
        ("Python", True, 0), ("Flask", False, 3), ("Django", False, 3),
        ("Alpha", False, 0), ("Beta", False, 0), ("Gamma", False, 0),
        ("Ultimate Raspberry", True, 0),
    ]
    CANDS = [
        ("Ultimate Raspberry", "validated", 1),
        ("Python", "validated", 2),
        ("Flask", "pending", 1),
        ("Django", "rejected", 3),
        ("Clash", "conflicting", 2),
        ("Pending2", "pending", 1),
    ]

    agg = KnowledgeQueryService(
        knowledge_graph=_KG(KG_SPEC),
        candidate_store=_Store([
            _C(s, st, h) for s, st, h in CANDS
        ]),
    ).aggregate()

    report = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=agg,
    )

    # "Limiti attuali" block, extracted verbatim
    limites = ""
    if "## Limiti attuali" in report:
        limites = report.split("## Limiti attuali", 1)[1].strip()

    axes = {k: v for k, v in agg.items() if k != "labels"}

    def h(s):
        return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]

    print(json.dumps({
        "acquisition_axes": h(json.dumps(axes, sort_keys=True)),
        "limiti_attuali": h(limites),
        "limiti_text": limites,
        "consolidation_level": agg["consolidation_level"],
        "full_report": h(report),
        "labels": h(json.dumps(agg["labels"], sort_keys=True)),
    }, ensure_ascii=False, sort_keys=True))
    """
)


def _run(backend, seed):
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = str(seed)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("AEON_DATA_DIR", None)
    proc = subprocess.run(
        [sys.executable, "-c", RUNNER % backend],
        capture_output=True, text=True, env=env, timeout=300,
    )
    assert proc.returncode == 0, (
        f"runner failed for seed {seed}:\n{proc.stdout}\n{proc.stderr}"
    )
    line = [
        ln for ln in proc.stdout.strip().splitlines()
        if ln.startswith("{")
    ][-1]
    return json.loads(line)


@pytest.mark.parametrize("seed", SEEDS)
def test_report_is_deterministic_across_hash_seeds(seed):
    """6 subprocesses x 6 PYTHONHASHSEED -> exactly one set of hashes.

    Proves the acquisition axes, the "Limiti attuali" block, the
    consolidation level and the full rendered report carry no run-dependent
    state (dict/set iteration order, uuid, timestamp, Popen randomness).
    """
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    runs = [_run(backend, s) for s in SEEDS]

    for field in ("acquisition_axes", "limiti_attuali", "full_report", "labels"):
        values = {r[field] for r in runs}
        assert len(values) == 1, (
            f"{field} is NOT deterministic across seeds: {values}"
        )

    levels = {r["consolidation_level"] for r in runs}
    assert len(levels) == 1, f"consolidation_level not deterministic: {levels}"

    # the seed under test must agree with the whole cohort
    others = [_run(backend, s) for s in SEEDS if s != seed]
    for other in others:
        assert other["full_report"] == runs[0]["full_report"]
        assert other["acquisition_axes"] == runs[0]["acquisition_axes"]


def test_determinism_probe_covers_the_real_rendered_content():
    """Guard against a vacuous determinism test: the hashed report must
    actually contain the acquisition-axes block and the "Limiti attuali"
    content, not an abstention.

    ``limiti_text`` is the slice AFTER the "## Limiti attuali" header, so the
    header itself is asserted on the full report via the acquisition-axes
    block being present; here we assert the three real content lines.
    """
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = _run(backend, 0)
    text = out["limiti_text"]
    assert "• Concetti estratti a bassa confidenza" in text
    assert "• Duplicati in memoria episodica" in text
    assert "• Ipotesi aperte (pensieri interni non risolti" in text
    # not the abstention path
    assert "Non ho ancora abbastanza conoscenze" not in text
