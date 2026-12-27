"""KnowledgeQueryService — single read-only source of truth for knowledge.

This is the ONLY point from which consumers read the state of acquired
knowledge. It is a pure adapter over the sanctioned stores:

    KnowledgeGraph   (verified/consolidated facts)
    CandidateStore   (in-flight candidates)
    KnowledgeStateBuilder (derives familiarity/validation/acquisition/
                           consolidation read-only from the stores above)

It NEVER writes, NEVER bypasses the pipeline, and NEVER uses
KnowledgeProfile.consolidation, KnowledgeObject.consolidation or
SemanticMemory as a decision criterion. SemanticMemory may only ever be used
by callers as diagnostic support, never to decide a status.

Every domain resolves to exactly one KnowledgeStatus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Optional, Tuple

from core.conflict_verdicts import classify_candidate
from core.error_handling import log_silent_error

_NOISE_LABEL_FN = None


def _noise_label(label: str) -> bool:
    """Noise labels (code fragments, common words, UI artefacts) are never
    presented as knowledge in the report labels.  Counters stay honest: a
    noise candidate/node is still counted, only its label is not shown."""
    global _NOISE_LABEL_FN
    if _NOISE_LABEL_FN is None:
        from core.knowledge_extraction import is_noise_label
        _NOISE_LABEL_FN = is_noise_label
    try:
        return bool(_NOISE_LABEL_FN(label))
    except Exception:
        return False


#: Provenance CLASS tokens that denote a REAL EXTERNAL SOURCE (documentary
#: provenance). A source string carries documentary provenance when it has an
#: explicit ``<class>:<origin>`` shape whose class token is one of these
#: (``"file:doc.pdf"``, ``"web:https://…"``, ``"document:origin"``). A BARE
#: identifier with no colon (``"concept_learning_engine"``) is the name of an
#: internal producer: the pipeline stamped the node, no document provided it.
#:
#: This is a GOVERNED DECISION (2026-10-17, H1 option A), not an inferred
#: heuristic — see ``quality_matrix.json::h1_documented_provenance_measurement_
#: 2026_10_17``. It was measured on the real canonical (``b32c9a2d…``), where
#: the whole graph carries exactly THREE distinct ``sources`` values:
#: ``concept_learning_engine`` (x9) and two ``file:`` origins (x3). The split is
#: therefore unambiguous there: the 9 acquired nodes are 100% technical, and the
#: only documentary nodes are the 3 verified/consolidated ones. The class list
#: is deliberately NARROW: an unknown class token is never claimed as
#: documentary, so the reading can only understate, never overstate.
# ── provenance / evidence authority (single implementation) ──────────────────
# RC-8 / FASE 1: the evidence and provenance classification lives in EXACTLY
# one module, ``core.evidence_census``. It is re-exported here under the
# historical private names because existing consumers and tests import them
# from this module; the implementation is never duplicated.
from core.evidence_census import (  # noqa: E402
    DOCUMENTARY_SOURCE_CLASSES as DOCUMENTARY_SOURCE_CLASSES,
)
from core.evidence_census import (  # noqa: E402
    node_has_documentary_provenance as _node_has_documentary_provenance,
)
from core.evidence_census import (  # noqa: E402
    node_has_provenance as _node_has_provenance,
)
from core.evidence_census import (  # noqa: E402
    node_provenance_sources as _node_provenance_sources,
)
from core.evidence_census import (  # noqa: E402
    source_class_token as _source_class_token,
)
from core.evidence_census import (  # noqa: E402
    summary as evidence_census_summary,
)


class KnowledgeStatus(Enum):
    UNKNOWN = "UNKNOWN"
    SEMANTIC_SIGNAL = "SEMANTIC_SIGNAL"
    CANDIDATE_AVAILABLE = "CANDIDATE_AVAILABLE"
    VALIDATED = "VALIDATED"
    ACQUIRED = "ACQUIRED"
    CONSOLIDATED = "CONSOLIDATED"


@dataclass
class KnowledgeView:
    """Uniform read model returned to every consumer."""

    domain: str
    signal_count: int = 0
    candidate_count: int = 0
    validated_count: int = 0
    acquired_count: int = 0
    consolidated_count: int = 0
    node_count: int = 0
    relation_count: int = 0
    familiarity: float = 0.0
    acquisition: float = 0.0
    validation: float = 0.0
    consolidation: float = 0.0
    competence: Dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    status: KnowledgeStatus = KnowledgeStatus.UNKNOWN

    @property
    def status_value(self) -> str:
        return self.status.value

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "signal_count": int(self.signal_count),
            "candidate_count": int(self.candidate_count),
            "validated_count": int(self.validated_count),
            "acquired_count": int(self.acquired_count),
            "consolidated_count": int(self.consolidated_count),
            "node_count": int(self.node_count),
            "relation_count": int(self.relation_count),
            "familiarity": round(float(self.familiarity), 4),
            "acquisition": round(float(self.acquisition), 4),
            "validation": round(float(self.validation), 4),
            "consolidation": round(float(self.consolidation), 4),
            "competence": dict(self.competence),
            "reason": self.reason,
            "status": self.status.value,
        }


_STATUS_BY_PRIORITY = (
    (KnowledgeStatus.CONSOLIDATED, "consolidation > 0"),
    (KnowledgeStatus.ACQUIRED, "acquisition > 0"),
    (KnowledgeStatus.VALIDATED, "validated_count > 0"),
    (KnowledgeStatus.CANDIDATE_AVAILABLE, "candidate_count > 0"),
    (KnowledgeStatus.SEMANTIC_SIGNAL, "signal_count > 0"),
    (KnowledgeStatus.UNKNOWN, "no signal"),
)


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split()).strip()


# name -> (revision, the stores it was computed from, value)
_memo: Dict[str, Tuple[Any, Tuple[Any, Any], Any]] = {}


def knowledge_revision(kg: Any, store: Any, source_resolver: Any) -> Optional[Tuple[Any, ...]]:
    """A key that changes whenever the graph, the candidates or the retained
    documents do (about 5 ms on 3,000 nodes). ``None`` = cannot tell, so the
    caller must compute."""
    documents = getattr(source_resolver, "documents", None)
    if kg is None or store is None or documents is None:
        return None
    nodes, edges, candidates = list(kg.nodes.values()), list(kg.edges), store.all()
    states: Dict[str, int] = {}
    for c in candidates:
        states[c.state] = states.get(c.state, 0) + 1
    return (
        documents(), len(nodes), sum(bool(n.verified) for n in nodes),
        sum(n.access_count for n in nodes), sum(len(n.sources or ()) for n in nodes),
        sum(len(n.evidence_ids or ()) for n in nodes),
        len(edges), sum(bool(e.obsolete) for e in edges),
        sum(len(e.rules or ()) + len(e.evidence or ()) for e in edges),
        tuple(sorted(states.items())), sum(c.source_hits for c in candidates),
        max((c.updated_at for c in candidates), default=0.0),
    )


def once_per(revision: Any, name: str, stores: Tuple[Any, Any], compute: Callable[[], Any]) -> Any:
    """``compute()``, or its last value if the knowledge has not changed since."""
    if revision is None:
        return compute()
    hit = _memo.get(name)
    if hit and hit[0] == revision and hit[1][0] is stores[0] and hit[1][1] is stores[1]:
        return hit[2]
    value = compute()
    _memo[name] = (revision, stores, value)
    return value


class KnowledgeQueryService:
    """Read-only adapter exposing a single KnowledgeView per domain."""

    def __init__(
        self,
        knowledge_graph: Optional[Any] = None,
        candidate_store: Optional[Any] = None,
        profile_factory: Optional[Any] = None,
    ):
        self._kg = knowledge_graph
        self._candidates = candidate_store
        # optional callable(domain) -> profile only used for semantic-signal
        # concept discovery; its consolidation value is NEVER read.
        self._profile_factory = profile_factory

    # ── public API ────────────────────────────────────────────────

    def query(self, domain: str, profile: Optional[Any] = None) -> KnowledgeView:
        """Return the single authoritative view for a domain."""
        domain = _norm(domain)
        state = self._build_state(domain, profile)

        graphs = self._graph_counts(domain)
        candidate_counts = self._candidate_counts(domain)

        signal = self._signal_count(domain, profile, graphs, candidate_counts)
        consolidated = graphs["consolidated"] or (
            1 if state.consolidation > 0 else 0
        )
        acquired = graphs["acquired"] or (1 if state.acquisition > 0 else 0)
        status, reason = self._decide_status(
            state, signal, candidate_counts, graphs
        )

        return KnowledgeView(
            domain=domain,
            signal_count=signal,
            candidate_count=candidate_counts["candidate"],
            validated_count=candidate_counts["validated"],
            acquired_count=acquired,
            consolidated_count=consolidated,
            node_count=graphs["nodes"],
            relation_count=graphs["relations"],
            familiarity=state.familiarity,
            acquisition=state.acquisition,
            validation=state.validation,
            consolidation=state.consolidation,
            competence=state.competence,
            reason=reason,
            status=status,
        )

    # ── state building ────────────────────────────────────────────

    def _build_state(self, domain: str, profile: Optional[Any]):
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            return KnowledgeStateBuilder.build(
                domain,
                profile=profile,
                candidate_store=self._candidates,
                knowledge_graph=self._kg,
            )
        except Exception:
            from core.knowledge_state import KnowledgeState

            return KnowledgeState(domain=domain)

    # ── read-only counts ──────────────────────────────────────────

    def _graph_counts(self, domain: str) -> Dict[str, int]:
        """Read-only KG structure around the domain (never writes)."""
        out = {"nodes": 0, "verified": 0, "relations": 0, "acquired": 0,
               "consolidated": 0}
        try:
            kg = self._kg
            if kg is None:
                return out
            nodes = getattr(kg, "nodes", None) or {}
            label_index = getattr(kg, "_node_index", None) or {}
            nid = label_index.get(domain)
            node_ids = set()
            if nid is not None:
                node = nodes.get(nid)
                if node is not None:
                    node_ids.add(nid)
            # semantic signals: any node directly related to the domain
            for cand_id, node in nodes.items():
                label = _norm(getattr(node, "label", ""))
                if label == domain or (domain and domain in label):
                    node_ids.add(cand_id)
            out["nodes"] = len(node_ids)
            verified = sum(
                1 for cid in node_ids
                if getattr(nodes.get(cid), "verified", False)
            )
            verified_ids = {
                cid for cid in node_ids
                if getattr(nodes.get(cid), "verified", False)
            }
            out["verified"] = verified
            # consolidated is domain-scoped: only verified nodes of THIS domain
            # may count (never global graph consolidation).
            out["consolidated"] = verified
            # acquired is domain-scoped: non-verified domain nodes that still
            # carry the domain-status provenance selectors (``sources`` /
            # ``access_count``). This is the domain-STATUS read path, not the
            # report: it is deliberately left on its historical contract to
            # avoid changing routing/refusal behaviour. The report path
            # (aggregate) applies the full provenance contract — see
            # _node_has_provenance.
            out["acquired"] = sum(
                1 for cid in node_ids if cid not in verified_ids
                and (
                    getattr(nodes.get(cid), "sources", None)
                    or getattr(nodes.get(cid), "access_count", 0) > 0
                )
            )
            # relations: any edge touching a domain node (read-only).
            try:
                edges = getattr(kg, "edges", None) or []
                out["relations"] = sum(
                    1 for e in edges
                    if (
                        getattr(e, "source_id", None) in node_ids
                        or getattr(e, "target_id", None) in node_ids
                    )
                )
            except Exception:
                out["relations"] = 0
        except Exception as exc:
            log_silent_error("knowledge_query_service", "internal", exc=exc)
        return out

    def _candidate_counts(self, domain: str) -> Dict[str, int]:
        out = {"candidate": 0, "validated": 0}
        try:
            store = self._candidates
            if store is None:
                return out
            for c in store.all():
                if domain and domain not in _norm(getattr(c, "subject", "")) \
                        and domain not in _norm(getattr(c, "object", "")):
                    continue
                st = getattr(c, "state", "") or ""
                if st == "validated":
                    out["validated"] += 1
                else:
                    out["candidate"] += 1
        except Exception as exc:
            log_silent_error("knowledge_query_service", "internal", exc=exc)
        return out

    def aggregate(
        self,
        source_resolver: Optional[Callable[[str], Optional[str]]] = None,
    ) -> Dict[str, Any]:
        """Read-only global acquisition overview (whole graph + candidate
        store). Used by the 'COSA HO APPRESO' report so that the consolidated
        axis reflects the Knowledge Graph alone — never SemanticMemory or
        KnowledgeObject.consolidation.

        ``source_resolver`` is an OPTIONAL, explicitly injected read-only
        callable that returns the retained text of a documentary origin. When
        supplied, the census positively verifies evidence strings
        (``source_comparison:verbatim``); when omitted the limitation is
        published, never hidden. Nothing is resolved implicitly from global
        state, so this method stays deterministic and testable.

        ``signal``/``acquired``/``consolidated`` are a mutually exclusive
        partition of the KG nodes, so they always sum to the node count.
        * ``consolidated`` — nodes flagged ``verified`` by consolidation;
        * ``acquired`` — unverified nodes that carry acquisition evidence
          (:func:`_node_has_provenance`: ``sources``, ``access_count``,
          ``evidence_ids`` or a fact-level source); the bare ``source`` origin
          stamp is admission metadata, not acquisition evidence;
        * ``signal`` — nodes with none of the above: merely recognised, never
          acquired (no source, no evidence, no use, no fact source).
        ``consolidation_level`` is the consolidated share of the learned KG
        subgraph (acquired + consolidated) and is therefore always in [0, 1].
        Candidate-state coherence is enforced by the renderer, which withholds
        consolidated labels without altering these counts.

        ``acquired`` is further READ (never re-bucketed) by provenance CLASS:
        ``acquired_documentary_provenance`` counts nodes whose recorded sources
        carry a real external-source prefix (``file:``/``web:``/…) and
        ``acquired_technical_provenance`` counts nodes stamped only by an
        internal producer (names collected in
        ``acquired_technical_producers``). The two sum to ``acquired`` by
        construction; they are a derived refinement, not members of the
        partition. See :data:`DOCUMENTARY_SOURCE_CLASSES` for the governed rule.

        There is deliberately NO ``discarded`` axis. A discard count lives in
        episodic memory, and this service is built from the knowledge graph and
        the CandidateStore only — it cannot observe that population. The key
        used to be present and permanently zero, which is a measurement of
        nothing; the episodic measurement that does exist is
        ``KnowledgeSummary.documents_discarded`` and it is rendered with its
        own declared population. See ``dead-acquisition-axis-discarded``.
        """
        out: Dict[str, Any] = {
            "signal": 0, "candidate": 0, "validated": 0,
            "acquired": 0, "consolidated": 0,
            "pending": 0, "rejected": 0, "conflicting": 0,
            # Sub-populations of ``conflicting`` (state population, unchanged):
            # a persisted conflict verdict is HISTORICAL. ``conflicting`` stays
            # the lifecycle count so the state partition reconciles with the
            # CandidateStore; ``conflicting_effective`` counts only the verdicts
            # the certified semantics still demonstrates, and
            # ``conflicting_superseded`` the pre-R6/R7 ones it does not.
            "conflicting_effective": 0,
            "conflicting_superseded": 0,
            "duplicates": 0,
            # D9 (FASE E) — the duplicate classification. A duplicate is a
            # RE-OBSERVATION of the same declaration (``source_hits > 1``), never
            # independent corroboration (that is ``independent_sources > 1``).
            # The two classes are disjoint and are never summed into one
            # "duplicates = quality" signal. Published by the census below.
            "duplicates_repeated_same_source": 0,
            "duplicates_corroborated_multiple_sources": 0,
            # EDGE-level acquisition outcome. Consolidation writes each KG edge
            # with a ``validated:<candidate_id>`` rule; these two counters expose
            # that linkage so the statement axis (``validated``: CandidateStore
            # entries) and the node axes (``acquired``/``consolidated``: KG nodes)
            # can be reconciled instead of looking contradictory (e.g. 203
            # validated statements vs 9 provenance-backed nodes). They are
            # cross-population DERIVED counters, never a new acquisition bucket.
            "consolidated_relations": 0,
            "validated_candidates_consolidated": 0,
            # Reconciliation of the statement axis against the node axes, by
            # candidate ID (never by label):
            #  * ``validated_without_consolidated_relation`` — validated
            #    candidates for which NO KG edge carries their ``validated:<id>``
            #    rule (a validated statement that never materialised an edge);
            #  * ``edges_referencing_nonvalidated_candidates`` — COUNTS EDGES
            #    (not candidates) whose ``validated:<id>`` rule points at a
            #    candidate that is no longer in the ``validated`` state. It is an
            #    edge count on purpose: the report must never present candidate
            #    and edge totals as the same number.
            "validated_without_consolidated_relation": 0,
            "edges_referencing_nonvalidated_candidates": 0,
            # H1 (governed decision 2026-10-17, option A): the ACQUIRED axis split
            # by the CLASS of its recorded provenance. This is a DERIVED reading
            # of the same nodes, NOT a new acquisition bucket — the partition
            # (signal/acquired/consolidated) is untouched, and by construction
            # ``acquired_documentary_provenance + acquired_technical_provenance
            # == acquired``. A node is documentary only when one of its sources
            # carries an explicit ``<class>:<origin>`` prefix from
            # :data:`DOCUMENTARY_SOURCE_CLASSES`; a bare producer identifier is
            # technical. On the measured canonical this reads 0 documentary / 9
            # technical and the producers are ``["concept_learning_engine"]``.
            "acquired_documentary_provenance": 0,
            "acquired_technical_provenance": 0,
            "acquired_technical_producers": [],
            # The same derived reading for the consolidated (verified) nodes:
            # documentary + technical == consolidated by construction.
            "consolidated_documentary_provenance": 0,
            "consolidated_technical_provenance": 0,
            # Derived only from authoritative KG counts.  This is deliberately
            # not a memory-confidence score.
            "consolidation_level": 0.0,
            # RC-8 / FASE 1 — the complete evidence/provenance census, produced
            # by ``core.evidence_census.summary()``. It is the ONLY place the
            # evidence numbers come from; every consumer (renderer, HTTP route,
            # report, tests) formats these values and never recomputes them.
            # Empty when the KG is not wired.
            "evidence": {},
            "labels": {
                "signal": [], "candidate": [], "validated": [],
                "acquired": [], "consolidated": [],
            },
        }
        try:
            store = self._candidates
            if store is not None:
                for c in store.all():
                    label = (
                        getattr(c, "subject", "") or
                        getattr(c, "statement", "") or
                        str(c.id)
                    )
                    # ``candidate`` is the total population in the authoritative
                    # CandidateStore. State-specific counters below explain its
                    # lifecycle and keep validated <= candidates invariant.
                    out["candidate"] += 1
                    if not _noise_label(label):
                        out["labels"]["candidate"].append(label)
                    # Preventive dedup: a candidate re-encountered from another
                    # source was reinforced (touch/confirm_source) instead of
                    # being inserted again — that reinforcement IS the
                    # duplicate event the report must surface.
                    if int(getattr(c, "source_hits", 1) or 1) > 1:
                        out["duplicates"] += 1
                    if (getattr(c, "state", "") or "") == "validated":
                        out["validated"] += 1
                        if not _noise_label(label):
                            out["labels"]["validated"].append(label)
                    state = (getattr(c, "state", "") or "").lower()
                    if state == "pending":
                        out["pending"] += 1
                    elif state == "rejected":
                        out["rejected"] += 1
                    elif state == "conflicting":
                        out["conflicting"] += 1
                        # A persisted conflict verdict is historical: only the
                        # certified detector decides whether it still holds.
                        verdict = classify_candidate(c, ontology=self._kg)
                        if verdict["effective"]:
                            out["conflicting_effective"] += 1
                        else:
                            out["conflicting_superseded"] += 1
        except Exception as exc:
            log_silent_error("knowledge_query_service", "internal", exc=exc)
        try:
            kg = self._kg
            if kg is not None:
                nodes = getattr(kg, "nodes", None) or {}
                technical_producers: set = set()
                for nid in getattr(kg, "_order", None) or list(nodes.keys()):
                    node = nodes.get(nid)
                    if node is None:
                        continue
                    label = getattr(node, "label", "") or ""
                    if not label:
                        continue
                    verified = bool(getattr(node, "verified", False))
                    has_provenance = _node_has_provenance(node)
                    # Buckets are mutually exclusive: verified -> consolidated,
                    # provenanced-but-unverified -> acquired, both-absent ->
                    # signal. A node can never land in two axes at once.
                    if verified:
                        out["consolidated"] += 1
                        if _node_has_documentary_provenance(node):
                            out["consolidated_documentary_provenance"] += 1
                        else:
                            out["consolidated_technical_provenance"] += 1
                        if not _noise_label(label):
                            out["labels"]["consolidated"].append(label)
                    elif has_provenance:
                        out["acquired"] += 1
                        # Derived refinement of THIS bucket, never a new one: a
                        # documentary source (``file:``/``web:``/…) or only a
                        # bare internal producer name. The producer names are
                        # collected so the report can name where the technical
                        # provenance came from instead of just counting it.
                        if _node_has_documentary_provenance(node):
                            out["acquired_documentary_provenance"] += 1
                        else:
                            out["acquired_technical_provenance"] += 1
                            for source in _node_provenance_sources(node):
                                if not _source_class_token(source):
                                    technical_producers.add(source)
                        if not _noise_label(label):
                            out["labels"]["acquired"].append(label)
                    else:
                        out["signal"] += 1
                        if not _noise_label(label):
                            out["labels"]["signal"].append(label)
                out["acquired_technical_producers"] = sorted(technical_producers)
        except Exception as exc:
            log_silent_error("knowledge_query_service", "internal", exc=exc)
        # Consolidated RELATIONS and the whole EVIDENCE classification come from
        # the single read-only census (``core.evidence_census``). RC-8 / FASE 1:
        # no surface may recompute these numbers, so this method only PUBLISHES
        # what the census measured. The candidate loop above owns the
        # CandidateStore axis; the census owns the edge/evidence axis and the
        # cross-population linkage.
        try:
            kg = self._kg
            if kg is not None:
                census = evidence_census_summary(
                    kg, self._candidates, source_resolver=source_resolver,
                )
                out["evidence"] = census
                out["consolidated_relations"] = census["kg"]["edges_consolidated"]
                out["validated_candidates_consolidated"] = (
                    census["linkage"]["validated_candidates_consolidated"]
                )
                out["edges_referencing_nonvalidated_candidates"] = (
                    census["linkage"]["edges_referencing_nonvalidated_candidates"]
                )
                # A validated candidate with no ``validated:<id>`` edge anywhere
                # is a statement that never materialised a relation. Bounded at
                # zero so a state change between the two measurements can never
                # emit a negative count.
                out["validated_without_consolidated_relation"] = max(
                    0,
                    out["validated"] - out["validated_candidates_consolidated"],
                )
                # D9 — the census is the single authority for the duplicate
                # classification. The total is normalised to the census so the
                # candidate loop above and the census can never disagree.
                out["duplicates"] = census["duplicates"]["total"]
                out["duplicates_repeated_same_source"] = (
                    census["duplicates"]["repeated_same_source"]
                )
                out["duplicates_corroborated_multiple_sources"] = (
                    census["duplicates"]["corroborated_multiple_sources"]
                )
        except Exception as exc:
            log_silent_error("knowledge_query_service", "internal", exc=exc)
        # The KG buckets above are a mutually exclusive partition of the graph,
        # so they are authoritative on their own. An earlier version zeroed
        # `consolidated` unless `validated` and `acquired` were both non-zero;
        # that made verified nodes disappear from the partition (2 verified +
        # 1 signal reported a total of 1) and made the level read 500%.
        # Candidate-state coherence is a PRESENTATION concern and is enforced
        # by the renderer (KnowledgeSummaryBuilder.build_cognitive), which
        # withholds the consolidated *labels* without falsifying the counts.
        out["consolidation_level"] = round(
            out["consolidated"] / (out["acquired"] + out["consolidated"])
            if (out["acquired"] + out["consolidated"]) else 0.0,
            3,
        )
        return out

    def _signal_count(self, domain, profile, graphs, candidates) -> int:
        """Recognised signals: graph nodes + profile.related_concepts +
        candidates. Never uses profile.consolidation."""
        n = graphs["nodes"]
        if profile is not None:
            n += len(getattr(profile, "related_concepts", None) or [])
        n += candidates["candidate"] + candidates["validated"]
        return n

    # ── status decision (single, deterministic) ───────────────────

    def _decide_status(self, state, signal, candidates, graphs):
        # Decisions are domain-scoped: the global KnowledgeState numbers may
        # reflect the whole graph, so they never gate a single-domain status.
        if graphs["consolidated"] > 0:
            return KnowledgeStatus.CONSOLIDATED, self._reason_consolidated(graphs, candidates)
        if graphs["acquired"] > 0:
            return KnowledgeStatus.ACQUIRED, self._reason_acquired(graphs, candidates)
        if candidates["validated"] > 0:
            return KnowledgeStatus.VALIDATED, self._reason_validated(candidates, graphs)
        if candidates["candidate"] > 0:
            return KnowledgeStatus.CANDIDATE_AVAILABLE, self._reason_candidate(candidates)
        if signal > 0:
            return KnowledgeStatus.SEMANTIC_SIGNAL, self._reason_signal(graphs)
        return KnowledgeStatus.UNKNOWN, "Nessun segnale rilevato per il dominio."

    # ── diagnostic reasons ────────────────────────────────────────

    def _reason_signal(self, graphs):
        return (
            "Il sistema riconosce il concetto, ma non sono presenti "
            "informazioni che hanno superato estrazione e validazione."
        )

    def _reason_candidate(self, candidates):
        return (
            "Esistono informazioni candidate non ancora validate.\n"
            "Esistono candidati in attesa di validazione."
        )

    def _reason_validated(self, candidates, graphs):
        return (
            "Esistono fatti validati in attesa di acquisizione nel "
            "Knowledge Graph."
        )

    def _reason_acquired(self, graphs, candidates):
        return (
            "La conoscenza è stata acquisita, ma non ancora consolidata "
            "nel Knowledge Graph."
        )

    def _reason_consolidated(self, graphs, candidates):
        return (
            "La conoscenza è stata acquisita e consolidata nel Knowledge "
            "Graph."
        )
