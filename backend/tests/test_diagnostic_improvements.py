"""Diagnostic-response improvement tests (KnowledgeState/QueryService only).

The system must distinguish:
  - familiarity / semantic signal
  - extracted candidates
  - validated knowledge
  - knowledge acquired in the Knowledge Graph
  - consolidated knowledge

And NEVER claim "acquisita"/"consolidata" when the underlying state does not
support it. Writers are never touched: the read adapter must not modify
ValidationPipeline, CandidateStore, KAE, KnowledgeGraph, SemanticMemory or
Persistence.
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


class _Edge:
    def __init__(self, source_id, target_id):
        self.source_id = source_id
        self.target_id = target_id


class _FakeKG:
    def __init__(self):
        self.nodes = {}
        self._node_index = {}
        self.edges = []
        self.write_calls = []

    def add_node(self, label, verified=False):
        nid = label.lower().strip()
        self.nodes[nid] = _Node(label, verified)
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
        self.write_calls = []

    def all(self):
        return self.items


def _profile(consolidation=0.0, related_concepts=None):
    class P:
        pass
    p = P()
    p.consolidation = consolidation
    p.related_concepts = list(related_concepts or [])
    return p


# ── 1. semantic-signal only ───────────────────────────────────────


def test_semantic_signal_only_reports_signal_status():
    kg = _FakeKG()
    kg.add_node("Python", verified=False)
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python", profile=_profile(related_concepts=["Programmazione"]))
    assert v.status == KnowledgeStatus.SEMANTIC_SIGNAL
    assert v.signal_count >= 1
    assert v.candidate_count == 0
    assert v.validated_count == 0
    assert v.acquired_count == 0
    assert v.consolidated_count == 0


# ── 2. never claim "acquisita" without validated facts ────────────


def test_no_acquired_claim_without_validation():
    """A semantic-signal domain must never be described as 'conoscenza
    acquisita' because validated_count == 0."""
    kg = _FakeKG()
    kg.add_node("Python", verified=False)
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python", profile=_profile(related_concepts=["Programmazione"]))
    assert v.validated_count == 0
    assert v.status == KnowledgeStatus.SEMANTIC_SIGNAL
    # the diagnostic reason never claims acquisition/validation
    assert "conoscenza acquisita" not in v.reason.lower()
    assert "validata" in v.reason.lower() or "validazione" in v.reason.lower()


# ── 3. never claim "consolidato" without consolidation ────────────


def test_no_consolidated_claim_without_consolidation():
    """When KnowledgeState.consolidation == 0 the diagnostic must not claim
    any 'consolidat' knowledge."""
    kg = _FakeKG()
    kg.add_node("Python", verified=False)
    cs = _FakeCandidates([_Candidate("Python", "linguaggio", "pending")])
    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=cs)
    v = svc.query("python")
    assert v.consolidation == 0
    assert v.status == KnowledgeStatus.CANDIDATE_AVAILABLE
    assert "consolidato" not in v.reason.lower()
    assert "consolidat" not in v.reason.lower()


# ── 4. KnowledgeObject.consolidation never influences the answer ──


def test_stale_object_consolidation_does_not_influence():
    """A legacy high KnowledgeObject.consolidation value must not lift the
    status: the decision comes from the verified state only."""
    kg = _FakeKG()  # empty graph
    svc = KnowledgeQueryService(knowledge_graph=kg)
    v = svc.query("python", profile=_profile(consolidation=99.0))
    assert v.status == KnowledgeStatus.UNKNOWN
    assert v.consolidated_count == 0
    assert v.consolidation == 0.0


# ── 5. determinism ────────────────────────────────────────────────


def test_identical_requests_produce_identical_diagnosis():
    kg = _FakeKG()
    kg.add_node("Python", verified=True)
    cs = _FakeCandidates([_Candidate("Python", "linguaggio", "validated")])
    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=cs)
    a = svc.query("python")
    b = svc.query("python")
    assert a.status == b.status
    assert a.to_dict() == b.to_dict()


# ── 6. no writer side-effects (read-only adapter) ─────────────────


class _NoWriteKG(_FakeKG):
    """Any write attempt must explode: the service is a read-only consumer."""

    def add_node(self, *a, **k):
        raise AssertionError("read-only consumer must not write the KG")

    def add_edge(self, *a, **k):
        raise AssertionError("read-only consumer must not write the KG")


class _NoWriteCandidates(_FakeCandidates):
    def add(self, *a, **k):
        raise AssertionError("read-only consumer must not write candidates")

    def update(self, *a, **k):
        raise AssertionError("read-only consumer must not write candidates")


def test_service_never_writes():
    kg = _NoWriteKG()
    kg.nodes["python"] = _Node("Python", verified=False)
    kg._node_index["python"] = "python"
    cs = _NoWriteCandidates([_Candidate("Python", "linguaggio", "pending")])
    svc = KnowledgeQueryService(knowledge_graph=kg, candidate_store=cs)
    v = svc.query("python", profile=_profile(related_concepts=["Programmazione"]))
    assert v.status in (KnowledgeStatus.SEMANTIC_SIGNAL,
                        KnowledgeStatus.CANDIDATE_AVAILABLE)
    assert v.candidate_count == 1
