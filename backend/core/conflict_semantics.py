"""R6/R7 — semantic conflict resolution for knowledge propositions.

Why this module exists
----------------------
The previous detector declared a conflict whenever a candidate shared subject
and predicate with a consolidated KG edge and differed in the object label:

    same subject + same predicate + different object  =>  CONFLICTING

That is a *string* test, not a *semantic* one. It produced false conflicts on
perfectly compatible multi-valued knowledge — e.g.::

    Ultimate Raspberry is_a small single-board computer
    Ultimate Raspberry is_a Linux-based system

both true, yet the detector called them contradictory and blocked consolidation
of legitimate knowledge. The user's rule:

    same subject + same predicate + different object
    is NOT sufficient to declare a conflict; the conflict must be
    SEMANTICALLY DEMONSTRATED, never merely deduced from string difference.

Design principles
-----------------
1. **Reuse, don't reinvent.** Relation vocabulary comes from
   ``core.ontology_engine.RelationType`` and
   ``core.relation_validator.PREDICATE_ALIASES``; hierarchy and disjointness
   come from the live ``OntologyEngine`` singleton the KAE already holds.
2. **Deterministic, zero-LLM.** Pure function of its arguments; no embeddings,
   no model, no network. Same inputs -> same verdict, same reason, same order.
3. **Conservative on ignorance.** When the ontology does not establish
   compatibility *or* incompatibility the verdict is ``UNKNOWN``, and
   ``UNKNOWN`` is never promoted to ``CONFLICTING``. Absence of proof must not
   manufacture a contradiction (that is what made the old rule unsafe).
4. **Evidence is symmetric.** Every ``CONFLICTING`` verdict carries both sides:
   claim A / claim B, evidence A / evidence B, provenance A / provenance B.
5. **Trust is not truth.** Confidence never decides a conflict; it is only
   reported. High trust is not ``TRUE`` and low trust is not ``REJECTED``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.ontology_engine import RelationType
from core.relation_validator import PREDICATE_ALIASES

__all__ = [
    "ConflictVerdict",
    "Exclusivity",
    "ObjectRelation",
    "TemporalOverlap",
    "Proposition",
    "ConflictAssessment",
    "ConflictMetrics",
    "assess_pair",
    "assess_role_pair",
    "is_unique_holder_predicate",
    "holder_proposition_from_candidate",
    "holder_proposition_from_edge",
    "relation_exclusivity",
    "is_disjoint",
    "is_opposed",
    "is_time_scoped_predicate",
]


# ──────────────────────────────────────────────────────────────────────────
# Vocabulary
# ──────────────────────────────────────────────────────────────────────────


class ConflictVerdict(str, Enum):
    """Outcome of the detector. Only CONFLICTING may block consolidation."""

    NO_CONFLICT = "no_conflict"          # same claim, or non-overlapping in time
    COMPATIBLE = "compatible"            # both can be true at once
    POTENTIAL_CONFLICT = "potential_conflict"  # exclusive, but not disproven
    CONFLICTING = "conflicting"          # semantically demonstrated
    UNKNOWN = "unknown"                  # ontology does not decide


class Exclusivity(str, Enum):
    EXCLUSIVE = "exclusive"
    NON_EXCLUSIVE = "non_exclusive"
    UNKNOWN = "unknown"


class ObjectRelation(str, Enum):
    SAME = "same"
    SUBCLASS = "subclass"        # one is-a the other -> compatible
    DISJOINT = "disjoint"        # provably mutually exclusive classes
    OPPOSED = "opposed"          # provably opposite states
    DISTINCT = "distinct"        # different labels, no ontological relation known
    UNKNOWN = "unknown"


class TemporalOverlap(str, Enum):
    DISJOINT = "disjoint"        # intervals do not overlap -> valid succession
    OVERLAP = "overlap"
    UNKNOWN = "unknown"


# ──────────────────────────────────────────────────────────────────────────
# Exclusivity vocabulary (reused keys, not an invented taxonomy)
# ──────────────────────────────────────────────────────────────────────────

# Normalized-predicate groups taken verbatim from the AEON predicate
# vocabulary. Membership is documented, never inferred at runtime.

_IDENTITY_PREDICATES = frozenset({
    "stesso_di",                    # same_as — definitional identity
    PREDICATE_ALIASES.get("same_as", "same_as"),
})

# Type / taxonomy / structural relations: inherently MULTI-VALUED. A subject
# legitimately has several types and several parts.
_MULTI_VALUED_PREDICATES = frozenset({
    # canonical RelationType vocabulary: structurally multi-valued
    RelationType.IS_A.value, RelationType.PART_OF.value,
    RelationType.CONTAINS.value, RelationType.HAS_PROPERTY.value,
    RelationType.SPECIALIZES.value, RelationType.ASSOCIATED_WITH.value,
    RelationType.RELATED.value,
    # normalized-predicate aliases
    "è", "è_un", "è_una", "e", "e_un", "e_una", "tipo_di",
    "parte_di", "fa_parte_di", "e_parte_di", "contiene", "include",
    "composed_of", "composta_da", "composto_da", "sottoinsieme_di",
    "sovrainsieme_di", "subset_of", "superset_di", "superset_of",
    "support", "supporta", "supports", "usa", "uses", "utilizza",
    "scritto_in", "scritte_in", "scritti_in", "written_in",
    "implementata_in", "implementate_in", "implementati_in", "implemented_in",
    "scritto_con", "scritte_con", "scritti_con", "written_with",
    "implementata_con", "implementato_con", "implemented_with",
    "basata_su", "basate_su", "basati_su", "basato_su", "based_on",
    "si_basa_su", "derivata_da", "derivato_da", "derived_from",
    "ha", "has", "possiede", "proprieta", "proprieta_di",
    "caratteristica_di", "caratterizzato_da",
    "dipende", "dipende_da", "richiede", "richiedono", "needs",
    "produce", "produces", "genera", "crea", "provoca", "causa",
    "affects", "affect", "influenza", "influenzato_da",
    "precede", "segue", "consente", "permette", "enables", "permits",
    "migliora", "improves", "trasforma", "transforms",
    "evidenza_di", "evidenza_contro", "simile_a", "simile", "related",
    "associato_a", "associata_a", "associated", "cooccurring", "co_occurring",
    "consiste_in", "include", "opposto", "opposto_a",
})

# RelationType values that are definitional single-valued identity.
_EXCLUSIVE_RELATION_TYPES = frozenset({RelationType.SAME_AS.value})

# Unique-holder roles (inverse-functional predicates). The definite article
# in "la capitale della Spagna" / "il capoluogo della Toscana" names ONE
# holder of the role for the object: for a given object there is at most one
# subject at a time. The extractor emits both word orders ("Madrid è la
# capitale della Spagna", "La capitale della Spagna è Madrid") as
# ``capital_of`` (holder -> object), so the role is compared on the OBJECT
# side, not on the subject side like every other predicate. Membership is
# documented, never inferred: a predicate enters this set only when the
# language that produces it asserts uniqueness.
_UNIQUE_HOLDER_PREDICATES = frozenset({"capital_of"})


def _normalize(text: Any) -> str:
    """Deterministic label normalisation (case/space/punctuation insensitive)."""
    return re.sub(r"[\s_\-]+", " ", str(text or "").strip().lower()).strip()


def _normalize_predicate(predicate: Any) -> str:
    raw = str(predicate or "").strip().lower()
    return PREDICATE_ALIASES.get(raw, raw)


def relation_exclusivity(predicate: Any, ontology: Any = None) -> Exclusivity:
    """EXCLUSIVE / NON_EXCLUSIVE / UNKNOWN for a predicate.

    Resolution order (deterministic):
      1. explicit metadata declared in the ontology;
      2. AEON's own relation vocabulary (identity vs multi-valued groups);
      3. UNKNOWN — never guessed.
    """
    norm = _normalize(_normalize_predicate(predicate))

    declared = _declared_exclusivity(ontology, predicate)
    if declared is not None:
        return declared

    if norm in _normalize_set(_IDENTITY_PREDICATES):
        return Exclusivity.EXCLUSIVE
    if norm in _normalize_set(_MULTI_VALUED_PREDICATES):
        return Exclusivity.NON_EXCLUSIVE
    if str(predicate or "").strip().lower() in _EXCLUSIVE_RELATION_TYPES:
        return Exclusivity.EXCLUSIVE
    # A RelationType that is structurally multi-valued.
    try:
        if RelationType(str(predicate).strip().lower()) in {
            RelationType.IS_A, RelationType.PART_OF, RelationType.CONTAINS,
            RelationType.SPECIALIZES, RelationType.HAS_PROPERTY,
            RelationType.ASSOCIATED_WITH, RelationType.RELATED,
        }:
            return Exclusivity.NON_EXCLUSIVE
    except ValueError:
        pass
    return Exclusivity.UNKNOWN


def _normalize_set(values: Sequence[str]) -> frozenset:
    return frozenset(_normalize(v) for v in values)


def _declared_exclusivity(ontology: Any, predicate: Any) -> Optional[Exclusivity]:
    """Read an exclusivity declaration from the ontology, if one exists."""
    if ontology is None:
        return None
    norm = _normalize(predicate)
    for container_name in ("relations", "nodes"):
        container = getattr(ontology, container_name, None) or {}
        iterable = container.values() if hasattr(container, "values") else container
        try:
            for item in iterable:
                props = getattr(item, "properties", None)
                if not isinstance(props, dict):
                    continue
                rel = props.get("exclusivity") or props.get("cardinality")
                name = _normalize(
                    getattr(item, "relation_type", None)
                    or getattr(item, "name", None)
                    or ""
                )
                if name and name != norm:
                    continue
                if not rel:
                    continue
                token = str(rel).strip().lower()
                if token in {"exclusive", "single_valued", "single-valued", "1"}:
                    return Exclusivity.EXCLUSIVE
                if token in {"non_exclusive", "multi_valued", "multi-valued", "n"}:
                    return Exclusivity.NON_EXCLUSIVE
                return Exclusivity.UNKNOWN
        except Exception:
            continue
    return None


# ──────────────────────────────────────────────────────────────────────────
# Ontological object relations
# ──────────────────────────────────────────────────────────────────────────

# Canonical polar opposites: a small, auditable rule table (a "logical rule"
# per the R6/R7 spec) for canonical state values. The ontology may declare
# further oppositions through node properties (``opposed_to``).
_OPPOSITE_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("active", "archived"), ("attivo", "archiviato"),
    ("enabled", "disabled"), ("abilitato", "disabilitato"),
    ("true", "false"), ("vero", "falso"),
    ("open", "closed"), ("aperto", "chiuso"),
    ("alive", "dead"), ("vivo", "morto"),
)


def is_opposed(object_a: str, object_b: str, ontology: Any = None) -> bool:
    """Provable opposition: declared in the ontology or a canonical polar pair."""
    a, b = _normalize(object_a), _normalize(object_b)
    if a == b:
        return False
    if _ontology_declares_opposition(ontology, a, b):
        return True
    return (a, b) in _OPPOSITE_PAIRS or (b, a) in _OPPOSITE_PAIRS


def _ontology_declares_opposition(ontology: Any, a: str, b: str) -> bool:
    if ontology is None:
        return False
    for obj in (a, b):
        node = _ontology_node(ontology, obj)
        props = getattr(node, "properties", None)
        if not isinstance(props, dict):
            continue
        declared = props.get("opposed_to") or props.get("opposed") or props.get("disjoint_with")
        if not declared:
            continue
        if isinstance(declared, str):
            declared = [declared]
        for item in declared:
            if _normalize(item) in (a, b):
                return True
    return False


def _ontology_node(ontology: Any, label: str) -> Any:
    finder = getattr(ontology, "find_node", None)
    if not callable(finder):
        return None
    try:
        return finder(label)
    except Exception:
        return None


def is_disjoint(object_a: str, object_b: str, ontology: Any = None) -> bool:
    """DISJOINT(A, B) — only ever TRUE when the ontology proves it.

    Never inferred from ``A != B``: that is precisely the unsound rule this
    module replaces.
    """
    a, b = _normalize(object_a), _normalize(object_b)
    if a == b or ontology is None:
        return False

    for left, right in ((a, b), (b, a)):
        node = _ontology_node(ontology, left)
        props = getattr(node, "properties", None)
        if not isinstance(props, dict):
            continue
        declared = props.get("disjoint_with")
        if not declared:
            continue
        if isinstance(declared, str):
            declared = [declared]
        if any(_normalize(item) == right for item in declared):
            return True
    return False


def is_subclass(child: str, parent: str, ontology: Any = None) -> bool:
    """True when the ontology places ``child`` under ``parent``."""
    if ontology is None:
        return False
    child_node = _ontology_node(ontology, _normalize(child))
    parent_node = _ontology_node(ontology, _normalize(parent))
    if child_node is None or parent_node is None:
        return False
    return _reachable(child_node, parent_node, ontology)


_SUBCLASS_RELATIONS = frozenset({
    RelationType.IS_A.value, RelationType.SPECIALIZES.value,
})


def _reachable(src: Any, dst: Any, ontology: Any,
                _seen: Optional[set] = None) -> bool:
    """Walk the subclass closure. The ontology is an explicit argument so the
    traversal holds no module-level state (no cross-call contamination, safe
    under concurrency)."""
    seen = _seen or set()
    if src is None or dst is None:
        return False
    src_id, dst_id = getattr(src, "id", None), getattr(dst, "id", None)
    if src_id is None or dst_id is None or src_id == dst_id:
        return False
    if src_id in seen:
        return False
    seen.add(src_id)
    relations = getattr(ontology, "relations", {}) or {}
    nodes = getattr(ontology, "nodes", {}) or {}
    for rel in relations.values():
        if str(getattr(rel, "relation_type", "")) not in _SUBCLASS_RELATIONS:
            continue
        if str(getattr(rel, "source_id", "")) != src_id:
            continue
        target = nodes.get(str(getattr(rel, "target_id", "")))
        if target is None:
            continue
        if target.id == dst_id or _reachable(target, dst, ontology, seen):
            return True
    return False


def object_relation(object_a: str, object_b: str, ontology: Any = None) -> ObjectRelation:
    """Classify the relation between two objects, conservatively."""
    a, b = _normalize(object_a), _normalize(object_b)
    if a == b:
        return ObjectRelation.SAME
    if is_disjoint(object_a, object_b, ontology):
        return ObjectRelation.DISJOINT
    if is_opposed(object_a, object_b, ontology):
        return ObjectRelation.OPPOSED
    if is_subclass(object_a, object_b, ontology) or is_subclass(object_b, object_a, ontology):
        return ObjectRelation.SUBCLASS
    if ontology is None:
        return ObjectRelation.UNKNOWN
    na, nb = _ontology_node(ontology, a), _ontology_node(ontology, b)
    if na is None or nb is None:
        return ObjectRelation.DISTINCT
    return ObjectRelation.DISTINCT


# ──────────────────────────────────────────────────────────────────────────
# Temporal compatibility
# ──────────────────────────────────────────────────────────────────────────


def _interval(source: Any, created_key: str = "created_at") -> Tuple[Optional[float], Optional[float]]:
    """Extract (valid_from, valid_to) from an edge/candidate-like object."""
    if source is None:
        return None, None
    meta = getattr(source, "metadata", None)
    if isinstance(meta, dict):
        start = meta.get("valid_from")
        end = meta.get("valid_to")
    else:
        start = end = None
    if start is None:
        start = getattr(source, "valid_from", None)
    if end is None:
        end = getattr(source, "valid_to", None)
    if start is None:
        start = getattr(source, created_key, None)
    if getattr(source, "obsolete", False) and end is None:
        end = getattr(source, "updated_at", None) or getattr(source, "created_at", None)
    return (_as_float(start), _as_float(end))


def _as_float(value: Any) -> Optional[float]:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def temporal_overlap(
    existing: Any, candidate: Any, *, time_scoped: bool = False
) -> Tuple[TemporalOverlap, str]:
    """Compare validity intervals.

    Two distinct notions, because conflating them was the source of the false
    conflicts:

    * **Belief predicates** (``is_a``, ``supports``, ``uses`` …) persist: a
      newer contradictory belief does *not* retire the older one, so distinct
      creation times do not resolve a contradiction.
    * **State predicates** (``status``, ``current_owner``, ``attuale`` …)
      describe a valid-time value that *succeeds*: ACTIVE at t1 followed by
      ARCHIVED at t2 is a valid succession, not a contradiction.
    """
    a_start, a_end = _interval(existing)
    b_start, b_end = _interval(candidate)
    if a_start is None and a_end is None and b_start is None and b_end is None:
        return TemporalOverlap.UNKNOWN, "no temporal information on either side"

    # Explicit validity windows always win.
    if a_end is not None and b_start is not None and a_end < b_start:
        return TemporalOverlap.DISJOINT, "existing validity ends before candidate starts"
    if b_end is not None and a_start is not None and b_end < a_start:
        return TemporalOverlap.DISJOINT, "candidate validity ends before existing starts"

    # Point-in-time state assertions: a strictly later observation supersedes.
    if time_scoped and a_end is None and b_end is None:
        if a_start is not None and b_start is not None and a_start != b_start:
            return (
                TemporalOverlap.DISJOINT,
                f"valid succession: state value superseded (t={a_start!r} -> t={b_start!r})",
            )
        return TemporalOverlap.OVERLAP, "state values asserted at the same instant"

    if a_end is None or b_end is None:
        return TemporalOverlap.OVERLAP, "at least one interval is open-ended"
    return TemporalOverlap.OVERLAP, "intervals overlap"


# Narrow, auditable lexical rule for state/valid-time predicates. Not an
# invented taxonomy: it recognises the temporal markers AEON already uses
# (``attuale``) plus the canonical English/Italian state words.
_STATE_PREDICATE_MARKERS = (
    "status", "state", "current", "corrente", "attuale", "stato",
    "version", "owner", "proprietar", "phase", "fase",
)


def is_time_scoped_predicate(predicate: Any) -> bool:
    """True for predicates whose value is superseded over time."""
    norm = _normalize_predicate(predicate)
    return any(marker in norm for marker in _STATE_PREDICATE_MARKERS)


# ──────────────────────────────────────────────────────────────────────────
# Propositions and assessment
# ──────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Proposition:
    """One side of a comparison, with its evidence and provenance."""

    subject: str
    predicate: str
    object: str
    label: str = ""
    source: str = ""
    evidence: Any = None
    provenance: Any = None
    confidence: float = 0.0
    ref_id: str = ""
    valid_from: Optional[float] = None
    valid_to: Optional[float] = None
    obsolete: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "label": self.label or self.object,
            "source": self.source,
            "ref_id": self.ref_id,
            "confidence": self.confidence,
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
        }


@dataclass(frozen=True)
class ConflictAssessment:
    """Verdict plus the full, symmetric justification."""

    verdict: ConflictVerdict
    reason: str
    subject: str = ""
    predicate: str = ""
    claim_a: Optional[Proposition] = None
    claim_b: Optional[Proposition] = None
    evidence_a: Any = None
    evidence_b: Any = None
    provenance_a: Any = None
    provenance_b: Any = None
    exclusivity: Exclusivity = Exclusivity.UNKNOWN
    object_relation: ObjectRelation = ObjectRelation.UNKNOWN
    temporal: TemporalOverlap = TemporalOverlap.UNKNOWN
    blocks_consolidation: bool = False

    @property
    def conflicting(self) -> bool:
        return self.verdict is ConflictVerdict.CONFLICTING

    def as_dict(self) -> Dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "reason": self.reason,
            "subject": self.subject,
            "predicate": self.predicate,
            "exclusivity": self.exclusivity.value,
            "object_relation": self.object_relation.value,
            "temporal": self.temporal.value,
            "blocks_consolidation": self.blocks_consolidation,
            "claim_a": self.claim_a.as_dict() if self.claim_a else None,
            "claim_b": self.claim_b.as_dict() if self.claim_b else None,
            "evidence_a": self.evidence_a,
            "evidence_b": self.evidence_b,
            "provenance_a": self.provenance_a,
            "provenance_b": self.provenance_b,
        }

    def contradiction_record(self) -> Dict[str, Any]:
        """Shape consumed by ``CandidateKnowledge.contradictions`` (R6)."""
        return {
            "classification": "contradict",
            "verdict": self.verdict.value,
            "reason": self.reason,
            "exclusivity": self.exclusivity.value,
            "object_relation": self.object_relation.value,
            "temporal": self.temporal.value,
            "existing_label": self.claim_a.label if self.claim_a else "",
            "consolidated_label": self.claim_a.label if self.claim_a else "",
            "candidate_label": self.claim_b.label if self.claim_b else "",
            "existing_evidence": self.evidence_a,
            "candidate_evidence": self.evidence_b,
            "existing_provenance": self.provenance_a,
            "candidate_provenance": self.provenance_b,
        }


def proposition_from_candidate(candidate: Any) -> Proposition:    return Proposition(
        subject=str(getattr(candidate, "subject", "") or ""),
        predicate=str(getattr(candidate, "predicate", "") or ""),
        object=str(getattr(candidate, "object", "") or ""),
        label=str(getattr(candidate, "object", "") or ""),
        source=str(getattr(candidate, "source", "") or ""),
        evidence=getattr(candidate, "evidence", None),
        provenance=getattr(candidate, "provenance", None),
        confidence=float(getattr(candidate, "confidence", 0.0) or 0.0),
        ref_id=str(getattr(candidate, "id", "") or ""),
        valid_from=_as_float(getattr(candidate, "created_at", None)),
        obsolete=bool(getattr(candidate, "obsolete", False)),
    )


def proposition_from_edge(edge: Any, subject: str, predicate: str, label: str) -> Proposition:
    return Proposition(
        subject=subject,
        predicate=predicate,
        object=label,
        label=label,
        source=str(getattr(edge, "source", "") or ""),
        evidence=getattr(edge, "evidence", None),
        provenance=getattr(edge, "sources", None) or getattr(edge, "source", None),
        confidence=float(getattr(edge, "confidence", 0.0) or 0.0),
        ref_id=str(getattr(edge, "id", "") or ""),
        valid_from=_as_float(getattr(edge, "created_at", None)),
        valid_to=_as_float((getattr(edge, "metadata", None) or {}).get("valid_to")),
        obsolete=bool(getattr(edge, "obsolete", False)),
    )


# ──────────────────────────────────────────────────────────────────────────
# The detector
# ──────────────────────────────────────────────────────────────────────────


def assess_pair(
    subject: str,
    predicate: str,
    existing: Proposition,
    candidate: Proposition,
    *,
    ontology: Any = None,
) -> ConflictAssessment:
    """Compare a candidate proposition against consolidated knowledge.

    The verdict is a function of the inputs alone. ``CONFLICTING`` requires a
    *demonstration* — ontology disjointness, a definitional identity
    contradiction, a canonical polar opposition, or an explicit ontology
    declaration — never mere string difference.
    """

    obj_existing = existing.object or existing.label
    obj_candidate = candidate.object or candidate.label

    def _out(verdict: ConflictVerdict, reason: str, **kw: Any) -> ConflictAssessment:
        return ConflictAssessment(
            verdict=verdict,
            reason=reason,
            subject=subject,
            predicate=predicate,
            claim_a=existing,
            claim_b=candidate,
            evidence_a=existing.evidence,
            evidence_b=candidate.evidence,
            provenance_a=existing.provenance,
            provenance_b=candidate.provenance,
            exclusivity=kw.get("exclusivity", Exclusivity.UNKNOWN),
            object_relation=kw.get("object_relation", ObjectRelation.UNKNOWN),
            temporal=kw.get("temporal", TemporalOverlap.UNKNOWN),
            blocks_consolidation=verdict is ConflictVerdict.CONFLICTING,
        )

    # 1. Identity of the claim itself.
    if _normalize(obj_existing) == _normalize(obj_candidate):
        return _out(ConflictVerdict.NO_CONFLICT, "identical object label")

    # 2. Temporal compatibility — a later state does not contradict an earlier one.
    overlap, temporal_reason = temporal_overlap(
        _edge_view(existing),
        _edge_view(candidate),
        time_scoped=is_time_scoped_predicate(predicate),
    )
    if overlap is TemporalOverlap.DISJOINT:
        return _out(
            ConflictVerdict.NO_CONFLICT,
            f"valid succession: {temporal_reason}",
            temporal=overlap,
        )

    # 3. Ontological relation between the two objects.
    rel = object_relation(obj_existing, obj_candidate, ontology)
    exclusivity = relation_exclusivity(predicate, ontology)

    # 3a. Provable disjointness / opposition => demonstrated contradiction.
    if rel in (ObjectRelation.DISJOINT, ObjectRelation.OPPOSED):
        return _out(
            ConflictVerdict.CONFLICTING,
            f"provably {rel.value} objects ({obj_existing!r} vs {obj_candidate!r})",
            exclusivity=exclusivity,
            object_relation=rel,
            temporal=overlap,
        )

    # 3b. One is a subclass of the other => both true, not a contradiction.
    if rel is ObjectRelation.SUBCLASS:
        return _out(
            ConflictVerdict.COMPATIBLE,
            f"{obj_candidate!r} specialises {obj_existing!r}",
            exclusivity=exclusivity,
            object_relation=rel,
            temporal=overlap,
        )

    # 4. Multi-valued relations are compatible by construction.
    if exclusivity is Exclusivity.NON_EXCLUSIVE:
        return _out(
            ConflictVerdict.COMPATIBLE,
            f"predicate {predicate!r} is multi-valued; both objects may hold",
            exclusivity=exclusivity,
            object_relation=rel,
            temporal=overlap,
        )

    # 5. Definitional single-valued identity: differing objects contradict.
    if (
        exclusivity is Exclusivity.EXCLUSIVE
        and _normalize(_normalize_predicate(predicate)) in _normalize_set(_IDENTITY_PREDICATES)
    ):
        return _out(
            ConflictVerdict.CONFLICTING,
            f"{predicate!r} is an identity relation: {obj_existing!r} and "
            f"{obj_candidate!r} cannot both be the same entity",
            exclusivity=exclusivity,
            object_relation=rel,
            temporal=overlap,
        )

    # 6. Exclusive but not disproven: flag for review, never block.
    if exclusivity is Exclusivity.EXCLUSIVE:
        return _out(
            ConflictVerdict.POTENTIAL_CONFLICT,
            f"predicate {predicate!r} is exclusive but no incompatibility was "
            f"demonstrated between {obj_existing!r} and {obj_candidate!r}",
            exclusivity=exclusivity,
            object_relation=rel,
            temporal=overlap,
        )

    # 7. The ontology does not decide. Ignorance is not a contradiction.
    return _out(
        ConflictVerdict.UNKNOWN,
        f"ontology does not establish compatibility nor incompatibility between "
        f"{obj_existing!r} and {obj_candidate!r}",
        exclusivity=exclusivity,
        object_relation=rel,
        temporal=overlap,
    )


def is_unique_holder_predicate(predicate: Any) -> bool:
    """True when *predicate* is a role with one holder per object."""
    return _normalize(_normalize_predicate(predicate)) in _normalize_set(
        _UNIQUE_HOLDER_PREDICATES)


def holder_proposition_from_candidate(candidate: Any) -> Proposition:
    """A candidate seen from its role: the label is the HOLDER (subject)."""
    prop = proposition_from_candidate(candidate)
    return replace(prop, label=prop.subject)


def holder_proposition_from_edge(
    edge: Any, holder: str, predicate: str, role_object: str,
) -> Proposition:
    """A consolidated edge seen from its role: the label is the HOLDER."""
    prop = proposition_from_edge(edge, holder, predicate, role_object)
    return replace(prop, object=role_object, label=holder)


def assess_role_pair(
    role_object: str,
    predicate: str,
    existing: Proposition,
    candidate: Proposition,
    *,
    ontology: Any = None,
) -> ConflictAssessment:
    """Compare two holders of the same unique role on *role_object*.

    ``existing.subject`` and ``candidate.subject`` both claim the role
    *predicate* on *role_object* ("Madrid capital_of Spagna" vs "Barcellona
    capital_of Spagna"). The role has one holder at a time, so the verdict is:

    * NO_CONFLICT — the same holder, or a valid succession in time (an
      explicit validity window closes before the other one opens);
    * CONFLICTING — two distinct named holders over overlapping time. This is
      a demonstration, not a string difference: the role admits exactly one
      holder, and two different proper names are two individuals unless the
      ontology says one specialises the other;
    * COMPATIBLE — the ontology relates the two holders as subclass;
    * UNKNOWN — *predicate* is not a unique-holder role (never blocks).
    """
    holder_a = existing.subject or existing.label
    holder_b = candidate.subject or candidate.label

    def _out(verdict: ConflictVerdict, reason: str, **kw: Any) -> ConflictAssessment:
        return ConflictAssessment(
            verdict=verdict,
            reason=reason,
            subject=role_object,
            predicate=predicate,
            claim_a=existing,
            claim_b=candidate,
            evidence_a=existing.evidence,
            evidence_b=candidate.evidence,
            provenance_a=existing.provenance,
            provenance_b=candidate.provenance,
            exclusivity=kw.get("exclusivity", Exclusivity.UNKNOWN),
            object_relation=kw.get("object_relation", ObjectRelation.UNKNOWN),
            temporal=kw.get("temporal", TemporalOverlap.UNKNOWN),
            blocks_consolidation=verdict is ConflictVerdict.CONFLICTING,
        )

    if not is_unique_holder_predicate(predicate):
        return _out(ConflictVerdict.UNKNOWN,
                    f"{predicate!r} is not a unique-holder role")
    if _normalize(holder_a) == _normalize(holder_b):
        return _out(ConflictVerdict.NO_CONFLICT, "same holder of the role",
                    exclusivity=Exclusivity.EXCLUSIVE,
                    object_relation=ObjectRelation.SAME)
    overlap, temporal_reason = temporal_overlap(
        _edge_view(existing), _edge_view(candidate),
        time_scoped=is_time_scoped_predicate(predicate))
    if overlap is TemporalOverlap.DISJOINT:
        return _out(ConflictVerdict.NO_CONFLICT,
                    f"valid succession: {temporal_reason}",
                    exclusivity=Exclusivity.EXCLUSIVE, temporal=overlap)
    rel = object_relation(holder_a, holder_b, ontology)
    if rel is ObjectRelation.SUBCLASS:
        return _out(ConflictVerdict.COMPATIBLE,
                    f"{holder_b!r} specialises {holder_a!r}",
                    exclusivity=Exclusivity.EXCLUSIVE, object_relation=rel,
                    temporal=overlap)
    return _out(
        ConflictVerdict.CONFLICTING,
        f"{predicate!r} of {role_object!r} has one holder: {holder_a!r} and "
        f"{holder_b!r} cannot both hold it",
        exclusivity=Exclusivity.EXCLUSIVE,
        object_relation=rel,
        temporal=overlap,
    )


class _EdgeView:
    """Adapter so a Proposition exposes the shape ``_interval`` expects."""

    __slots__ = ("created_at", "metadata", "valid_from", "valid_to", "obsolete")

    def __init__(self, prop: Proposition) -> None:
        self.valid_from = prop.valid_from
        self.valid_to = prop.valid_to
        self.created_at = prop.valid_from
        self.obsolete = prop.obsolete
        self.metadata = None


def _edge_view(prop: Proposition) -> _EdgeView:
    return _EdgeView(prop)


# ──────────────────────────────────────────────────────────────────────────
# Conflict metrics (§30)
# ──────────────────────────────────────────────────────────────────────────


@dataclass
class ConflictMetrics:
    """Aggregate conflict quality counters.

    ``false_conflict_rate`` is the headline number to drive down;
    ``conflict_recall`` must not be traded away for it.
    """

    comparisons: int = 0
    true_conflicts: int = 0
    false_conflicts: int = 0
    potential_conflicts: int = 0
    compatible: int = 0
    no_conflict: int = 0
    unknown: int = 0

    # Optional ground truth: when the caller knows the expected verdict, feed
    # it in and precision/recall become computable.
    _tp: int = 0
    _fp: int = 0
    _fn: int = 0

    def record(self, assessment: "ConflictAssessment", expected: Optional[ConflictVerdict] = None) -> None:
        self.comparisons += 1
        bucket = {
            ConflictVerdict.CONFLICTING: "true_conflicts",
            ConflictVerdict.POTENTIAL_CONFLICT: "potential_conflicts",
            ConflictVerdict.COMPATIBLE: "compatible",
            ConflictVerdict.NO_CONFLICT: "no_conflict",
            ConflictVerdict.UNKNOWN: "unknown",
        }[assessment.verdict]
        setattr(self, bucket, getattr(self, bucket) + 1)
        if expected is None:
            return
        if expected is ConflictVerdict.CONFLICTING:
            if assessment.conflicting:
                self._tp += 1
            else:
                self._fn += 1
        elif assessment.conflicting:
            self._fp += 1

    # ── derived rates ──
    @property
    def true_conflict_rate(self) -> float:
        return _ratio(self.true_conflicts, self.comparisons)

    @property
    def false_conflict_rate(self) -> float:
        return _ratio(self.false_conflicts, self.comparisons)

    @property
    def compatibility_rate(self) -> float:
        return _ratio(self.compatible, self.comparisons)

    @property
    def conflict_precision(self) -> float:
        return _ratio(self._tp, self._tp + self._fp)

    @property
    def conflict_recall(self) -> float:
        return _ratio(self._tp, self._tp + self._fn)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "comparisons": self.comparisons,
            "true_conflicts": self.true_conflicts,
            "false_conflicts": self.false_conflicts,
            "potential_conflicts": self.potential_conflicts,
            "compatible": self.compatible,
            "no_conflict": self.no_conflict,
            "unknown": self.unknown,
            "true_conflict_rate": round(self.true_conflict_rate, 6),
            "false_conflict_rate": round(self.false_conflict_rate, 6),
            "compatibility_rate": round(self.compatibility_rate, 6),
            "conflict_precision": round(self.conflict_precision, 6),
            "conflict_recall": round(self.conflict_recall, 6),
        }


def _ratio(numerator: int, denominator: int) -> float:
    return 0.0 if denominator <= 0 else numerator / denominator
