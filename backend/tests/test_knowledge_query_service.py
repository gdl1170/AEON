"""KnowledgeQueryService tests — single source of truth for knowledge.

The service is a read-only adapter: every consumer must read the state of a
domain through it, and each domain resolves to exactly ONE status.

Guarantees tested here:
  - the 6 statuses (UNKNOWN → CONSOLIDATED) map correctly;
  - decisions never depend on KnowledgeProfile.consolidation;
  - identical requests always return the same state (determinism);
  - the view never leaks writer state (no mixed statuses).
"""

from core.knowledge_query_service import (
    KnowledgeQueryService,
    KnowledgeStatus,
)


class _Node:
    def __init__(self, label, verified=False):
        self.label = label
        self.verified = verified
        self.sources = []
        self.access_count = 0
        self.conversation_uses = 0


class _FakeKG:
    def __init__(self):
        self.nodes = {}
        self._node_index = {}
        self.edges = []

    def add_node(self, label, verified=False):
        nid = label.lower().strip()
        node = _Node(label, verified)
        self.nodes[nid] = node
        self._node_index[label.lower().strip()] = nid
        return nid


class _Candidate:
    def __init__(self, subject, object="", state="pending"):
        self.subject = subject
        self.object = object
        self.state = state
        self.sources = 1


class _FakeCandidates:
    def __init__(self, items=None):
        self.items = list(items or [])

    def all(self):
        return self.items

    def count(self, state=None):
        if state is None:
            return len(self.items)
        return sum(1 for c in self.items if c.state == state)


def _profile(consolidation=0.0, related_concepts=None):
    class P:
        pass
    p = P()
    p.consolidation = consolidation
    p.related_concepts = list(related_concepts or [])
    return p


# ── statuses ──────────────────────────────────────────────────────


def test_unknown_when_no_signal():
    svc = KnowledgeQueryService()
    v = svc.query("python")
    assert v.status == KnowledgeStatus.UNKNOWN
    assert v.status_value == "UNKNOWN"
    assert v.candidate_count == 0
    assert v.consolidated_count == 0


def test_semantic_signal_only_concepts():
    kg = _FakeKG()
    kg.add_node("Python", verified=False)
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python", profile=_profile(related_concepts=["Programmazione"]))
    assert v.status == KnowledgeStatus.SEMANTIC_SIGNAL
    assert v.signal_count >= 1
    assert v.candidate_count == 0
    assert v.validated_count == 0


def test_candidate_available():
    cs = _FakeCandidates([_Candidate("Python", "linguaggio", "pending")])
    svc = KnowledgeQueryService(candidate_store=cs)
    v = svc.query("python")
    assert v.status == KnowledgeStatus.CANDIDATE_AVAILABLE
    assert v.candidate_count >= 1
    assert v.validated_count == 0


def test_validated_status():
    cs = _FakeCandidates([
        _Candidate("Python", "linguaggio", "validated"),
    ])
    svc = KnowledgeQueryService(candidate_store=cs)
    v = svc.query("python")
    assert v.status == KnowledgeStatus.VALIDATED
    assert v.validated_count >= 1


def test_consolidated_when_kg_verified():
    kg = _FakeKG()
    kg.add_node("Python", verified=True)
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python")
    assert v.status == KnowledgeStatus.CONSOLIDATED
    assert v.consolidation > 0


def test_acquired_when_kg_node_not_verified():
    """A domain node learned into the graph (provenance) but not yet verified
    is ACQUIRED, never CONSOLIDATED and never resolved via global state."""
    kg = _FakeKG()
    node = kg.add_node("Python", verified=False)
    kg.nodes[node].access_count = 3
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python")
    assert v.status == KnowledgeStatus.ACQUIRED
    assert v.acquired_count >= 1
    assert v.consolidated_count == 0


def test_exactly_one_status_always():
    cases = [
        (KnowledgeQueryService(), KnowledgeStatus.UNKNOWN),
        (KnowledgeQueryService(knowledge_graph=_kg_signal()),
         KnowledgeStatus.SEMANTIC_SIGNAL),
        (KnowledgeQueryService(candidate_store=_FakeCandidates(
            [_Candidate("Python", state="pending")])),
         KnowledgeStatus.CANDIDATE_AVAILABLE),
        (KnowledgeQueryService(candidate_store=_FakeCandidates(
            [_Candidate("Python", state="validated")])),
         KnowledgeStatus.VALIDATED),
        (KnowledgeQueryService(knowledge_graph=_kg_verified()),
         KnowledgeStatus.CONSOLIDATED),
    ]
    for svc, expected in cases:
        v = svc.query("python")
        assert v.status == expected, (v.status, expected)


# ── never uses profile.consolidation ──────────────────────────────


def test_profile_consolidation_never_decides():
    """A terminated profile.consolidation value must NOT produce a verified
    status when no KG/candidate evidence exists."""
    kg = _FakeKG()  # empty graph
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python", profile=_profile(consolidation=95.0))
    assert v.status == KnowledgeStatus.UNKNOWN
    assert v.consolidation == 0.0


def test_profile_related_concepts_only_add_signal():
    """related_concepts are diagnostic signals, never proof of consolidation."""
    svc = KnowledgeQueryService()
    v = svc.query("python", profile=_profile(
        consolidation=90.0, related_concepts=["Flask", "Django"],
    ))
    assert v.status == KnowledgeStatus.SEMANTIC_SIGNAL
    assert v.consolidated_count == 0
    assert v.consolidation == 0.0


# ── determinism ───────────────────────────────────────────────────


def test_identical_requests_identical_state():
    kg = _FakeKG()
    kg.add_node("Python", verified=True)
    cs = _FakeCandidates([_Candidate("Python", state="validated")])
    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=cs)
    a = svc.query("python")
    b = svc.query("python")
    assert a.status == b.status
    assert a.to_dict() == b.to_dict()


def test_no_mixed_states():
    """Only one status: consolidated evidence cannot also report as signal."""
    kg = _FakeKG()
    kg.add_node("Python", verified=True)
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python")
    assert v.status == KnowledgeStatus.CONSOLIDATED
    # the signal/candidate counters must reflect the same single story
    assert v.candidate_count == 0


# ── model contract ────────────────────────────────────────────────


def test_view_has_all_fields():
    v = KnowledgeQueryService().query("python")
    d = v.to_dict()
    for k in ("domain", "signal_count", "candidate_count", "validated_count",
              "acquired_count", "consolidated_count", "familiarity",
              "acquisition", "validation", "consolidation", "competence",
              "reason", "status"):
        assert k in d, k


def test_reason_present_for_every_status():
    for svc in (
        KnowledgeQueryService(),
        KnowledgeQueryService(knowledge_graph=_kg_signal()),
        KnowledgeQueryService(candidate_store=_FakeCandidates(
            [_Candidate("Python", state="pending")])),
        KnowledgeQueryService(knowledge_graph=_kg_verified()),
    ):
        v = svc.query("python")
        assert isinstance(v.reason, str) and v.reason.strip(), v.status


# ── aggregate() noise-label filter ────────────────────────────────


def test_aggregate_counts_honest_while_noise_labels_hidden():
    cs = _FakeCandidates([
        _Candidate("Python", "linguaggio", "validated"),
        _Candidate("if a is None or b", "", "validated"),
    ])
    svc = KnowledgeQueryService(candidate_store=cs)
    agg = svc.aggregate()
    assert agg["validated"] == 2
    assert "Python" in agg["labels"]["validated"]
    assert "if a is None or b" not in agg["labels"]["validated"]


def test_aggregate_noise_filter_applies_to_all_label_buckets():
    kg = _FakeKG()
    acq = kg.add_node("AcquiredConcept", verified=False)
    kg.nodes[acq].access_count = 3
    kg.add_node("if a is None or b", verified=True)
    kg.add_node("Python", verified=True)
    cs = _FakeCandidates([_Candidate("Python", "linguaggio", "validated")])
    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=cs)
    agg = svc.aggregate()
    assert agg["acquired"] >= 1
    assert agg["validated"] >= 1
    assert agg["consolidated"] >= 1
    assert "if a is None or b" not in (
        agg["labels"]["signal"]
        + agg["labels"]["candidate"]
        + agg["labels"]["validated"]
        + agg["labels"]["acquired"]
        + agg["labels"]["consolidated"]
    )


# ── helpers ───────────────────────────────────────────────────────


def _kg_signal():
    kg = _FakeKG()
    kg.add_node("Python", verified=False)
    return kg


def _kg_verified():
    kg = _FakeKG()
    kg.add_node("Python", verified=True)
    return kg
