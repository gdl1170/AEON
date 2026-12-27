"""Conflict-verdict coherence — a persisted verdict is HISTORICAL.

A candidate in state ``conflicting`` carries the verdict of the semantics that
was in force when it was judged. Before the R6/R7 epic (2026-09-25) *any* same
predicate with a different object was a contradiction, so a multi-valued
predicate such as ``is_a`` produced conflicts that the certified detector
(:mod:`core.conflict_semantics`) explicitly declares COMPATIBLE.

Observed on the real canonical (measured 2026-10-18): 11 candidates in state
``conflicting``, **all** carrying a legacy record (``CONTRADICT``/``CORRECT``/
``EXTEND``, no ``verdict`` field) and **all** reassessed as ``compatible``
(9 × ``is_a`` + 2 × ``contains``, ``blocks_consolidation=False``). ``/ask``
therefore answered "Conoscenza in conflitto" for claims the certified detector
says can both hold, while the §29 report — which reassesses against the current
KG — already listed no conflict.

Contract pinned here:

  1. a legacy verdict is re-assessed with the certified detector; ``compatible``
     and ``no_conflict`` do NOT count as a conflict;
  2. a demonstrated conflict (``same_as`` with distinct objects, or a recorded
     post-R6/R7 ``conflicting`` verdict) is PRESERVED;
  3. fail-safe: a missing contradiction record, a missing consolidated claim or
     a re-assessment error KEEPS the persisted verdict — never silently erased;
  4. the lifecycle axis ``conflicting`` is unchanged (the state partition must
     still reconcile with the CandidateStore); the derived
     ``conflicting_effective`` / ``conflicting_superseded`` say what holds today;
  5. the report discloses the superseded sub-population instead of showing a
     bare number;
  6. read-only: no candidate-store mutation, no KG write, no persistence.

The module uses in-memory fakes only; no canonical file, sidecar or server is
touched.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from api.routes.knowledge import _what_i_learned_payload
from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_VALIDATED,
)
from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)
from core.conflict_semantics import ConflictVerdict
from core.conflict_verdicts import (
    CONFLICT_STATE_CONFLICTING,
    CONFLICT_STATE_SUPERSEDED,
    classify_candidate,
    effective_conflict,
)
from core.knowledge_explanation import (
    build_refusal_answer,
    detect_knowledge_state,
)
from core.knowledge_query_service import KnowledgeQueryService

CONCEPT = "python"


# ── fakes (no datastore) ────────────────────────────────────────────────────


@dataclass
class Cand:
    subject: str = CONCEPT
    predicate: str = "is_a"
    object: str = "linguaggio di programmazione"
    state: str = STATE_CONFLICTING
    confidence: float = 0.58
    source: str = "file:manual.pdf"
    id: str = "cand-1"
    evidence: list = field(default_factory=list)
    provenance: list = field(default_factory=list)
    contradictions: list = field(default_factory=list)
    state_reason: str = ""
    source_hits: int = 1
    access_count: int = 1
    created_at: float = 1_700_000_000.0
    obsolete: bool = False


@dataclass
class Store:
    items: list = field(default_factory=list)

    def all(self):
        return self.items

    def stats(self):
        by_state: dict = {}
        for c in self.items:
            by_state[c.state] = by_state.get(c.state, 0) + 1
        return {"total": len(self.items), "by_state": by_state}


@dataclass
class Acquisition:
    candidates: Store

    def get_facts(self):
        return []


@dataclass
class KG:
    nodes: dict = field(default_factory=dict)
    edges: list = field(default_factory=list)

    def find_node(self, label):
        return None


def legacy_record(predicate="is_a", subject=CONCEPT,
                  consolidated="linguaggio", candidate_object="Persone",
                  label="CONTRADICT", confidence=0.57):
    """A pre-R6/R7 contradiction record: no ``verdict`` field."""
    return {
        "classification": label.lower(),
        "label": label,
        "subject": subject,
        "predicate": predicate,
        "object": candidate_object,
        "consolidated_label": consolidated,
        "consolidated_confidence": confidence,
        "reason": "conflicting claim on the same relation",
        "created_at": 1_789_000_000.0,
        "auto": True,
    }


def real_kg():
    kg = KG()
    kg.nodes["linguaggio"] = object()
    kg.edges.append(object())
    return kg


# ── 1. legacy verdicts are re-assessed, not taken at face value ─────────────


def test_legacy_is_a_conflict_is_superseded_by_the_certified_semantics():
    cand = Cand(object="Persone", contradictions=[legacy_record()])
    outcome = classify_candidate(cand)

    assert outcome["state"] == CONFLICT_STATE_SUPERSEDED
    assert outcome["effective"] is False
    assert outcome["records"][0]["source"] == "reassessed"
    assert outcome["records"][0]["verdict"] == ConflictVerdict.COMPATIBLE.value
    assert outcome["records"][0]["blocks"] is False
    assert "multi-valued" in outcome["reason"]


def test_legacy_contains_conflict_is_superseded_too():
    cand = Cand(
        predicate="contains", object="un elemento",
        contradictions=[legacy_record(predicate="contains",
                                      consolidated="un altro elemento")],
    )
    assert effective_conflict(cand) is False


def test_legacy_label_variants_are_all_reassessed():
    for label in ("CONTRADICT", "CORRECT", "EXTEND"):
        cand = Cand(contradictions=[legacy_record(label=label)])
        assert effective_conflict(cand) is False, label


# ── 2. a demonstrated conflict is preserved ─────────────────────────────────


def test_identity_contradiction_is_still_a_conflict():
    cand = Cand(
        predicate="same_as", object="Raspberry Pi Zero",
        contradictions=[legacy_record(predicate="same_as",
                                      consolidated="Banana Pi 4")],
    )
    outcome = classify_candidate(cand)
    assert outcome["state"] == CONFLICT_STATE_CONFLICTING
    assert outcome["effective"] is True
    assert outcome["records"][0]["blocks"] is True


def test_recorded_post_r6r7_verdict_is_trusted():
    record = legacy_record()
    record["verdict"] = ConflictVerdict.CONFLICTING.value
    outcome = classify_candidate(Cand(contradictions=[record]))
    assert outcome["effective"] is True
    assert outcome["records"][0]["source"] == "recorded"


def test_recorded_compatible_verdict_does_not_count_as_conflict():
    record = legacy_record()
    record["verdict"] = ConflictVerdict.COMPATIBLE.value
    outcome = classify_candidate(Cand(contradictions=[record]))
    assert outcome["effective"] is False
    assert outcome["records"][0]["source"] == "recorded"


# ── 3. fail-safe: never erase a conflict on missing data or error ───────────


def test_candidate_without_contradiction_records_keeps_its_verdict():
    outcome = classify_candidate(Cand(contradictions=[]))
    assert outcome["effective"] is True
    assert outcome["undecided"] == 1
    assert "cannot be disproven" in outcome["reason"] or "without a preserved" in outcome["reason"]


def test_record_without_consolidated_claim_keeps_its_verdict():
    record = legacy_record()
    record.pop("consolidated_label")
    outcome = classify_candidate(Cand(contradictions=[record]))
    assert outcome["effective"] is True
    assert outcome["undecided"] == 1


def test_reassessment_error_keeps_its_verdict(monkeypatch):
    import core.conflict_verdicts as module

    def boom(*args, **kwargs):
        raise RuntimeError("detector exploded")

    monkeypatch.setattr(module, "assess_pair", boom)
    outcome = classify_candidate(Cand(contradictions=[legacy_record()]))
    assert outcome["effective"] is True
    assert outcome["undecided"] == 1
    assert "re-assessment failed" in outcome["reason"]


def test_classification_accepts_plain_mappings_too():
    payload = {
        "subject": CONCEPT, "predicate": "is_a", "object": "Persone",
        "confidence": 0.58, "source": "file:x.pdf", "id": "c1",
        "state": STATE_CONFLICTING, "contradictions": [legacy_record()],
    }
    assert classify_candidate(payload)["effective"] is False


# ── 4. the answer state uses the EFFECTIVE verdict ──────────────────────────


def _status(cands, kg=None, confidence=0.0):
    return detect_knowledge_state(
        router_result={"confidence": confidence},
        acquisition=Acquisition(Store(cands)),
        kg=kg,
        memory_items=None,
        concepts=[CONCEPT],
    )


def test_stale_conflict_does_not_produce_a_conflict_state():
    status = _status([Cand(contradictions=[legacy_record()])])

    assert status.state != "conflict"
    assert status.conflicting_candidates == 0
    assert status.superseded_conflict_candidates == 1
    assert status.block_reason != "fonti_in_conflitto"
    assert status.decision == "cannot_answer"

    text = build_refusal_answer(status, topic=CONCEPT)
    assert "Conoscenza in conflitto" not in text
    assert "Candidati in conflitto" not in text
    assert "verdetto di conflitto storico superato: 1" in text


def test_demonstrated_conflict_still_produces_a_conflict_state():
    cand = Cand(
        predicate="same_as", object="Raspberry Pi Zero",
        contradictions=[legacy_record(predicate="same_as",
                                      consolidated="Banana Pi 4")],
    )
    status = _status([cand])

    assert status.state == "conflict"
    assert status.conflicting_candidates == 1
    assert status.superseded_conflict_candidates == 0
    assert status.block_reason == "fonti_in_conflitto"
    assert "Conoscenza in conflitto" in build_refusal_answer(status, topic=CONCEPT)


def test_a_real_conflict_survives_next_to_stale_ones():
    stale = Cand(id="stale", contradictions=[legacy_record()])
    real = Cand(
        id="real", predicate="same_as", object="A",
        contradictions=[legacy_record(predicate="same_as", consolidated="B")],
    )
    status = _status([stale, real])

    assert status.state == "conflict"
    assert status.conflicting_candidates == 1
    assert status.superseded_conflict_candidates == 1
    text = build_refusal_answer(status, topic=CONCEPT)
    assert "Candidati in conflitto: 1" in text
    assert "verdetto di conflitto storico superato: 1" in text


def test_conflicting_candidates_without_records_keep_the_certified_behaviour():
    """Protects `test_knowledge_explanation::test_conflict_from_conflicting_candidates`."""
    status = _status([Cand(id="a", contradictions=[]), Cand(id="b", contradictions=[])])
    assert status.state == "conflict"
    assert status.conflicting_candidates == 2


# ── 5. aggregate(): lifecycle axis unchanged, verdict split derived ─────────


def test_aggregate_keeps_the_partition_and_splits_the_verdict():
    stale = Cand(id="stale", contradictions=[legacy_record()])
    real = Cand(
        id="real", predicate="same_as", object="A",
        contradictions=[legacy_record(predicate="same_as", consolidated="B")],
    )
    validated = Cand(id="val", state=STATE_VALIDATED, contradictions=[])
    store = Store([stale, real, validated])
    kg = real_kg()

    agg = KnowledgeQueryService(knowledge_graph=kg, candidate_store=store).aggregate()

    # Lifecycle axis untouched: the state partition must reconcile.
    assert agg["conflicting"] == 2
    assert agg["validated"] == 1
    assert agg["candidate"] == 3 == agg["validated"] + agg["conflicting"]

    # Derived verdict split.
    assert agg["conflicting_effective"] == 1
    assert agg["conflicting_superseded"] == 1


# ── 6. endpoint: legacy key preserved, derived keys declared ────────────────


def test_endpoint_keeps_legacy_count_and_declares_the_verdict_split():
    stale = Cand(id="stale", contradictions=[legacy_record()])
    store = Store([stale])
    kg = real_kg()

    payload = _what_i_learned_payload(kg=kg, store=store, episodic=None,
                                      memory=None, acquisition=None)

    assert payload["candidati_conflitti"] == 1          # lifecycle population
    assert payload["candidati_conflitti_verdetto_riproducibile"] == 0
    assert payload["candidati_conflitti_verdetto_superato"] == 1

    metriche = payload["metriche"]
    for key in (
        "candidati_conflitti",
        "candidati_conflitti_verdetto_riproducibile",
        "candidati_conflitti_verdetto_superato",
    ):
        assert key in metriche
        assert metriche[key]["unita"] == "candidati"
        assert metriche[key]["popolazione"]
    assert "lifecycle" in metriche["candidati_conflitti"]["popolazione"]
    assert "R6/R7" in metriche[
        "candidati_conflitti_verdetto_superato"
    ]["popolazione"]


# ── 7. renderer discloses the superseded sub-population ────────────────────


def _render(state_axes):
    axes = {
        # A non-empty state is required for the report to render at all
        # (the abstention gate), exactly like the live runtime (257 KG nodes).
        "signal": 245, "candidate": 251, "validated": 203,
        "pending": 6, "rejected": 31,
        "acquired": 9, "consolidated": 3,
        **state_axes,
    }
    body = KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(), state_axes=axes,
    )
    assert isinstance(body, str) and body, body
    return body


def test_renderer_discloses_superseded_verdicts_next_to_the_lifecycle_count():
    text = _render({"conflicting": 11, "conflicting_superseded": 11})

    # The lifecycle line is unchanged (tests pin it) ...
    assert "• In conflitto: 11 (candidati)" in text
    # ... and is immediately qualified.
    assert "di cui con verdetto storico superato: 11" in text
    assert "non contano come conflitto nella risposta" in text


def test_renderer_adds_no_line_when_every_verdict_still_holds():
    text = _render({"conflicting": 2, "conflicting_superseded": 0})
    assert "• In conflitto: 2 (candidati)" in text
    assert "verdetto storico superato" not in text


# ── 8. determinism ──────────────────────────────────────────────────────────


def test_classification_is_deterministic():
    cand = Cand(contradictions=[legacy_record()])
    outcomes = [classify_candidate(cand) for _ in range(20)]
    assert all(o == outcomes[0] for o in outcomes)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
