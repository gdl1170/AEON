"""Answer-text determinism: no ``set`` order and no iteration order may leak.

Why this file exists
--------------------
RC-10 FASE 0 requires the frozen benchmark to produce the *same* artifact on
every process (Gate 0).  The first six-seed run failed it, and the diff pointed
at three genuine defects — all in non-protected files, all on the answer path:

1. ``core/relevance/retrieval_validator.py`` rendered the knowledge-gap reason
   with ``", ".join(set(retrieved_domains))``, so the *text of an answer*
   depended on ``PYTHONHASHSEED`` (measured on ``q010``).
2. ``core/relevance/semantic_relevance_validator.py`` published the same
   collection as ``list(set(all_domains))`` inside the gap payload.
3. ``core/semantic_query_understanding.py`` picked the best concept with a
   strict ``score > best`` comparison, so an *equipotent* tie was resolved by
   the graph's iteration order (and by ~1e-12 wall-clock noise inside
   ``node.confidence``): ``"Quanto fa due più due?"`` resolved to a different
   node per process (measured on ``q075``).

The invariants below are stated as properties, not as output strings, so a
future change that re-introduces any of the three defects fails here first —
before a six-seed benchmark run has to be paid for.

Nothing here touches the KG, the canonical state or any threshold.
"""
from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from core.relevance.models import RetrievalValidationReport
from core.relevance.retrieval_validator import RetrievalValidator
from core.semantic_query_understanding import SemanticQueryUnderstanding

_BACKEND = Path(__file__).resolve().parents[1]


# ── helpers ──────────────────────────────────────────────────────────────


class _FakeNode:
    __slots__ = ("label", "confidence", "consolidation_score")

    def __init__(self, label: str, confidence: float = 0.5,
                 consolidation_score: float = 0.0) -> None:
        self.label = label
        self.confidence = confidence
        self.consolidation_score = consolidation_score


class _FakeGraph:
    """Minimal KG surface used by ``SemanticQueryUnderstanding``.

    ``nodes`` is a *dict* on purpose: the real graph is a dict too, and dict
    insertion order is what made the tie-break observable.
    """

    def __init__(self, labels, confidence_overrides=None):
        self.nodes = {
            f"id{i}": _FakeNode(lbl, **(confidence_overrides or {}).get(lbl, {}))
            for i, lbl in enumerate(labels)
        }

    def find_node(self, term):  # noqa: D401 - exact lookups are not the point
        return None


def _resolver(graph=None):
    return SemanticQueryUnderstanding(knowledge_graph=graph)


def _all_rejected_report() -> RetrievalValidationReport:
    return RetrievalValidationReport(
        validated_documents=[],
        rejected_documents=[],
        average_score=0.0,
        retrieval_quality=0.0,
        recommended_action="retry",
    )


# ── 1. knowledge-gap reason: first-occurrence order, no set ──────────────


def test_gap_reason_renders_domains_in_the_order_the_data_arrived():
    v = RetrievalValidator(threshold=0.35)
    gap = v.build_knowledge_gap(
        query="q",
        query_domain="geography",
        retrieved_domains=["astronomy", "technology", "unknown"],
        report=_all_rejected_report(),
    )
    # Domains are rendered with their Italian names, in arrival order.
    assert "(astronomia, tecnologia, dominio non classificato)" in gap.reason
    assert "(tecnologia, astronomia" not in gap.reason
    assert "astronomy" not in gap.reason


def test_gap_reason_is_not_the_lexicographic_nor_the_set_order():
    """Two different inputs must render two different strings.

    A ``set`` collapses both to the same arbitrary order, so this is what
    distinguishes "order comes from the data" from "order comes from hashing".
    """
    v = RetrievalValidator(threshold=0.35)
    a = v.build_knowledge_gap(
        query="q", query_domain="d",
        retrieved_domains=["zeta", "alpha", "mu"],
        report=_all_rejected_report(),
    )
    b = v.build_knowledge_gap(
        query="q", query_domain="d",
        retrieved_domains=["mu", "zeta", "alpha"],
        report=_all_rejected_report(),
    )
    assert a.reason != b.reason
    assert a.reason.index("zeta") < a.reason.index("alpha") < a.reason.index("mu")
    assert b.reason.index("mu") < b.reason.index("zeta") < b.reason.index("alpha")


def test_gap_reason_order_holds_for_many_domains():
    """A ``set`` of 12 items keeps insertion order with probability 1/12!.

    Three-element cases can pass by accident; twelve cannot (measured: a
    re-introduced ``set`` produced a different order in this exact assertion).
    """
    domains = [f"dominio{i:02d}" for i in range(12)]
    v = RetrievalValidator(threshold=0.35)
    gap = v.build_knowledge_gap(
        query="q", query_domain="d", retrieved_domains=domains,
        report=_all_rejected_report(),
    )
    assert "(" + ", ".join(domains) + ")" in gap.reason
    assert gap.retrieved_domains == domains


def test_gap_deduplicates_domains_but_the_document_count_stays_a_document_count():
    v = RetrievalValidator(threshold=0.35)
    gap = v.build_knowledge_gap(
        query="q",
        query_domain="d",
        retrieved_domains=["a", "b", "a", "b", "a"],
        report=_all_rejected_report(),
    )
    # Dedup applies to the *domain labels* only.
    assert gap.retrieved_domains == ["a", "b"]
    # `10 documenti` in the benchmark counted retrieved documents, not distinct
    # domains; that quantity must not silently become a distinct-domain count.
    assert "nessuno dei 5 documenti recuperati" in gap.reason
    assert "(a, b)" in gap.reason


# ── 2. semantic relevance: gap payload keeps arrival order ───────────────


class _FixedDomainAlignment:
    """Deterministic domain assignment keyed on the chunk text."""

    def __init__(self, domains):
        self._by_text = {f"chunk {i}": d for i, d in enumerate(domains)}

    def classify(self, text):
        return self._by_text.get(text, "unknown"), 1.0

    def align(self, _q, _d):
        return types.SimpleNamespace(score=0.0)


class _ZeroSimilarity:
    def compute(self, _q, _c):
        return 0.0


def test_semantic_relevance_gap_domains_keep_arrival_order():
    from core.relevance.relevance_score import RelevanceScoreEngine
    from core.relevance.semantic_relevance_validator import (
        SemanticRelevanceValidator,
    )

    domains = [f"dominio{i:02d}" for i in range(12)]
    chunks = [f"chunk {i}" for i in range(12)]
    validator = SemanticRelevanceValidator(
        embed_fn=lambda _x: [0.0] * 384,
        domain_alignment=_FixedDomainAlignment(domains),
        topic_similarity=_ZeroSimilarity(),
        score_engine=RelevanceScoreEngine(),
        retrieval_validator=RetrievalValidator(threshold=2.0),  # all rejected
    )
    report, gap = validator.validate("q", ["concetto"], chunks)
    assert report.all_rejected
    assert gap is not None
    assert gap.retrieved_domains == domains


def test_semantic_relevance_trace_domains_keep_arrival_order():
    """The trace is an observable artifact, not a debug dump.

    It is published by the observatory API, so its domain list must follow the
    data.  A ``set`` here is the same defect as the gap payload, one surface
    further out.
    """
    from core.relevance.relevance_score import RelevanceScoreEngine
    from core.relevance.semantic_relevance_validator import (
        SemanticRelevanceValidator,
    )

    domains = [f"dominio{i:02d}" for i in range(12)]
    validator = SemanticRelevanceValidator(
        embed_fn=lambda _x: [0.0] * 384,
        domain_alignment=_FixedDomainAlignment(domains),
        topic_similarity=_ZeroSimilarity(),
        score_engine=RelevanceScoreEngine(),
        retrieval_validator=RetrievalValidator(threshold=2.0),
    )
    validator.validate("q", ["concetto"], [f"chunk {i}" for i in range(12)])
    assert validator.traces[-1].retrieved_domains == domains


class _StampScore:
    """Score engine stub: ``high`` leading results score 1.0, the rest 0.7.

    Used only to reach the ``proceed_with_caution`` branch, whose gap payload
    carries its own copy of the domain list.
    """

    def __init__(self, high: int) -> None:
        self._high = high
        self._seen = 0

    def finalize_result(self, result):
        result.overall_score = 1.0 if self._seen < self._high else 0.7
        self._seen += 1
        return result


def test_semantic_relevance_caution_gap_domains_keep_arrival_order():
    from core.relevance.semantic_relevance_validator import (
        SemanticRelevanceValidator,
    )

    domains = [f"dominio{i:02d}" for i in range(8)]
    validator = SemanticRelevanceValidator(
        embed_fn=lambda _x: [0.0] * 384,
        domain_alignment=_FixedDomainAlignment(domains),
        topic_similarity=_ZeroSimilarity(),
        score_engine=_StampScore(high=3),
        retrieval_validator=RetrievalValidator(threshold=0.8),
    )
    report, gap = validator.validate("q", ["concetto"],
                                      [f"chunk {i}" for i in range(8)])
    assert report.recommended_action == "proceed_with_caution", report.recommended_action
    assert gap is not None
    assert gap.retrieved_domains == domains
    # Capability check: this really is the partial-acceptance branch.
    assert 0 < len(report.validated_documents) < len(report.rejected_documents)


# ── 3. best-match tie-break ──────────────────────────────────────────────


def test_best_match_tie_is_independent_of_graph_insertion_order():
    labels = ["pianeta più grande del sistema solare",
              "vetta più alta degli Appennini",
              "altro concetto qualsiasi"]
    forward = _resolver(_FakeGraph(labels))._best_match("più")
    backward = _resolver(_FakeGraph(list(reversed(labels))))._best_match("più")
    assert forward is not None and backward is not None
    assert forward[0] == backward[0]


def test_best_match_tie_is_independent_of_sub_quantum_confidence_noise():
    """Equal-quality candidates differ only by ~1e-12 of recency noise.

    ``node.confidence`` carries a wall-clock recency offset; the winner must
    not be a function of it at the granularity the score is published with.
    """
    labels = ["vetta più alta degli Appennini",
              "pianeta più grande del sistema solare"]
    noisy = {
        labels[0]: {"confidence": 0.5 + 1e-12},
        labels[1]: {"confidence": 0.5},
    }
    a = _resolver(_FakeGraph(labels, noisy))._best_match("più")
    b = _resolver(_FakeGraph(list(reversed(labels)), noisy))._best_match("più")
    assert a is not None and b is not None
    assert a[0] == b[0]


def test_best_match_still_prefers_a_genuinely_better_match():
    """Determinism must not flatten a real quality difference."""
    graph = _FakeGraph(["concetto generico", "concetto"])
    best = _resolver(graph)._best_match("concetto")
    assert best is not None
    # "concetto" matches the exact label; the resolver short-circuits on exact.
    assert best[0] == "concetto"
    assert best[2] == "exact"


def test_best_match_lexicographic_tie_break_is_the_declared_rule():
    """Among equipotent candidates the smaller label wins — and wins alone."""
    # Patch quality so every candidate is equipotent: this isolates the
    # tie-break from the scoring formula (which is not under test here).
    graph = _FakeGraph(["zeta", "alpha", "mu"])
    r = _resolver(graph)
    r._match_quality = types.MethodType(  # type: ignore[method-assign]
        lambda self, term, label: ("token", 0.6), r
    )
    best = r._best_match("qualunque")
    assert best is not None
    assert best[0] == "alpha"

    r2 = _resolver(_FakeGraph(["mu", "alpha", "zeta"]))
    r2._match_quality = types.MethodType(  # type: ignore[method-assign]
        lambda self, term, label: ("token", 0.6), r2
    )
    assert r2._best_match("qualunque")[0] == "alpha"


# ── 3. cross-process proof (the failure Gate 0 actually measured) ────────

_PROBE = r"""
import json
from core.relevance.models import RetrievalValidationReport
from core.relevance.retrieval_validator import RetrievalValidator
from core.semantic_query_understanding import SemanticQueryUnderstanding

class N:
    __slots__ = ("label", "confidence", "consolidation_score")
    def __init__(self, label, conf=0.5, cons=0.0):
        self.label, self.confidence, self.consolidation_score = label, conf, cons

class G:
    def __init__(self, labels):
        self.nodes = {f"n{i}": N(l) for i, l in enumerate(labels)}
    def find_node(self, term):
        return None

report = RetrievalValidationReport(
    validated_documents=[], rejected_documents=[], average_score=0.0,
    retrieval_quality=0.0, recommended_action="retry",
)
gap = RetrievalValidator(threshold=0.35).build_knowledge_gap(
    query="q", query_domain="geography",
    retrieved_domains=["astronomy", "technology", "unknown",
                       "geography", "astronomy", "technology"],
    report=report,
)
best = SemanticQueryUnderstanding(
    knowledge_graph=G(["pianeta più grande del sistema solare",
                       "vetta più alta degli Appennini",
                       "altro concetto"])
)._best_match("più")
print(json.dumps({
    "reason": gap.reason,
    "domains": gap.retrieved_domains,
    "best": "" if best is None else best[0],
}, ensure_ascii=False, sort_keys=True))
"""


def _probe(seed: str) -> str:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = seed
    env["PYTHONPATH"] = str(_BACKEND)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = subprocess.run(
        [sys.executable, "-c", _PROBE],
        cwd=str(_BACKEND), env=env, capture_output=True, text=True, timeout=120,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout.strip()


@pytest.mark.parametrize("seeds", [("0", "1"), ("0", "42"), ("7", "987654")])
def test_answer_text_helpers_are_byte_identical_across_hash_seeds(seeds):
    a, b = seeds
    first = _probe(a)
    second = _probe(b)
    assert first == second, f"PYTHONHASHSEED {a} vs {b} disagreed:\n{first}\n{second}"
    # Capability check: the probe must actually exercise the three surfaces.
    assert "(astronomia, tecnologia, dominio non classificato, geografia)" in first
    assert '"best": "pianeta più grande del sistema solare"' in first
