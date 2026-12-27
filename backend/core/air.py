from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error
from models.epistemic_models import EpistemicKind, ProvenanceSource
from models.lil_models import (
    AirEntity,
    AirEvent,
    AirProposition,
    AirRelation,
    SupportStatus,
)

log = logging.getLogger("aeon.air")

_VERBS = {
    "it": [
        "è", "sono", "era", "erano", "ha", "hanno", "può", "possono",
        "fa", "fanno", "causa", "producono", "produce", "influenza",
        "rende", "sta", "sarà", "viene", "diventa", "sembra", "comporta",
        "determina", "consente", "permette", "porta",
    ],
    "en": [
        "is", "are", "was", "were", "has", "have", "had", "can", "could",
        "causes", "produces", "influences", "makes", "becomes", "seems",
        "will", "does", "leads", "enables", "allows", "results",
    ],
}

_TEMPORAL_MARKERS = {
    "it": ["durante", "prima", "dopo", "nel", "nel 202", "nel 199", "nel 200", "oggi", "ieri", "recentemente"],
    "en": ["during", "before", "after", "in 202", "in 199", "in 200", "today", "yesterday", "recently"],
}

# Same provenance -> epistemic-kind mapping as MemoryOfChange so AIR and the
# belief store agree on how a source is classified (anti-self-confirmation:
# INTERNAL_* propositions can never become FACT on their own).
AIR_SOURCE_TO_KIND = {
    ProvenanceSource.USER: EpistemicKind.OBSERVATION,
    ProvenanceSource.WEB: EpistemicKind.CLAIM,
    ProvenanceSource.FILE: EpistemicKind.CLAIM,
    ProvenanceSource.SENSOR: EpistemicKind.OBSERVATION,
    ProvenanceSource.INTERNAL_INFERENCE: EpistemicKind.INFERENCE,
    ProvenanceSource.INTERNAL_HYPOTHESIS: EpistemicKind.HYPOTHESIS,
}


def _epistemic_meta(source: str) -> Dict[str, str]:
    """Epistemic kind + provenance tag attached to every AIR proposition."""
    try:
        kind = AIR_SOURCE_TO_KIND.get(ProvenanceSource(source), EpistemicKind.UNKNOWN)
    except Exception:
        kind = EpistemicKind.UNKNOWN
    return {"epistemic_kind": kind.value, "provenance": source or "unknown"}


class AIRRepresentationEngine:
    """AIR — AEON Internal Representation.

    Language-independent structured layer between cognition and language.
    Stores entities, relations, events and propositions with temporality,
    causality, uncertainty and provenance. The support classifier is the
    anti-hallucination gate: every proposition is labeled supported /
    hypothesis / conflict / unknown before it may be asserted.
    """

    def __init__(self, embed_fn: Optional[Callable] = None) -> None:
        self.embed_fn = embed_fn or (lambda x: [])
        self.entities: Dict[str, AirEntity] = {}
        self.relations: Dict[str, AirRelation] = {}
        self.events: Dict[str, AirEvent] = {}
        self.propositions: Dict[str, AirProposition] = {}
        self._semantic_graph = None
        self._knowledge_graph = None
        self._ontology = None
        self._cmc = None
        self._multilingual_mapper = None
        self._max_entities = 2000
        self._max_relations = 3000
        self._max_events = 1000
        self._max_propositions = 3000

    def bind(
        self,
        semantic_graph: Any = None,
        knowledge_graph: Any = None,
        ontology: Any = None,
        cmc: Any = None,
        multilingual_mapper: Any = None,
    ) -> None:
        self._semantic_graph = semantic_graph
        self._knowledge_graph = knowledge_graph
        self._ontology = ontology
        self._cmc = cmc
        self._multilingual_mapper = multilingual_mapper

    # ═══════════════════════════════════════════════════
    #  INTERPRETATION: experience → AIR
    # ═══════════════════════════════════════════════════

    def represent(
        self,
        text: str,
        language: str = "it",
        source: str = "",
    ) -> Dict[str, Any]:
        sentences = self._split_sentences(text)
        result: Dict[str, List[Dict[str, Any]]] = {
            "entities": [], "relations": [], "events": [], "propositions": [],
        }
        for sentence in sentences:
            subject, verb, obj = self._extract_triple(sentence, language)
            if subject:
                subj_id = self._get_or_create_entity(subject, provenance=source)
                result["entities"].append(self.entities[subj_id].to_dict())
            if obj:
                obj_id = self._get_or_create_entity(obj, provenance=source)
                result["entities"].append(self.entities[obj_id].to_dict())
            if subject and obj:
                relation = self._register_relation(
                    subj_id, verb or "related", obj_id, provenance=source,
                )
                result["relations"].append(relation.to_dict())
                prop = self.register_proposition(
                    subject=subject, predicate=verb or "è legato a",
                    obj=obj, confidence=0.5, sources=[source] if source else [],
                    context=sentence, temporal_validity=self._temporal_scope(sentence, language),
                )
                prop_dict = prop.to_dict()
                prop_dict.update(_epistemic_meta(source))
                result["propositions"].append(prop_dict)
                event = AirEvent(
                    event_id=str(uuid.uuid4())[:12],
                    action=verb or "experience",
                    agent=subject,
                    objects=[obj],
                    time_scope=self._temporal_scope(sentence, language),
                    confidence=0.4,
                    provenance=source,
                )
                self.events[event.event_id] = event
                result["events"].append(event.to_dict())
        self._enforce_cap("entities", self._max_entities)
        self._enforce_cap("relations", self._max_relations)
        self._enforce_cap("events", self._max_events)
        return result

    def _split_sentences(self, text: str) -> List[str]:
        for sep in (".", "!", "?", ";", "\n"):
            text = text.replace(sep, "|")
        return [s.strip() for s in text.split("|") if len(s.strip()) >= 3]

    def _extract_triple(self, sentence: str, language: str) -> tuple:
        tokens = sentence.split()
        verbs = _VERBS.get(language, _VERBS["en"])
        verb_idx = -1
        for i, tok in enumerate(tokens):
            if tok.strip(".,;:!?").lower() in verbs:
                verb_idx = i
                break
        if verb_idx <= 0 or verb_idx >= len(tokens):
            return (None, None, None)
        verb = tokens[verb_idx].strip(".,;:!?").lower()
        subject = self._clean_label(" ".join(tokens[:verb_idx]))
        obj = " ".join(tokens[verb_idx + 1:])
        obj = self._clean_label(obj)
        if not subject or not obj:
            return (None, None, None)
        return (subject, verb, obj)

    def _clean_label(self, label: str) -> str:
        cleaned = label.strip(" .,;:!?\"'()[]")
        cleaned = cleaned.strip()
        while "  " in cleaned:
            cleaned = cleaned.replace("  ", " ")
        if len(cleaned) > 120:
            cleaned = cleaned[:120]
        return cleaned

    def _temporal_scope(self, sentence: str, language: str) -> Optional[str]:
        markers = _TEMPORAL_MARKERS.get(language, _TEMPORAL_MARKERS["en"])
        lower = sentence.lower()
        for marker in markers:
            if marker in lower:
                idx = lower.find(marker)
                return sentence[idx:idx + 30]
        return None

    def _get_or_create_entity(self, label: str, provenance: str = "") -> str:
        key = label.strip().lower()
        for eid, ent in self.entities.items():
            if ent.label.strip().lower() == key:
                if provenance and provenance not in ent.provenance:
                    ent.provenance = f"{ent.provenance}; {provenance}".strip("; ")
                return ent.entity_id
        eid = str(uuid.uuid4())[:12]
        self.entities[eid] = AirEntity(
            entity_id=eid, label=label, provenance=provenance,
        )
        return eid

    def _register_relation(
        self,
        source_id: str,
        relation_type: str,
        target_id: str,
        provenance: str = "",
    ) -> AirRelation:
        for rel in self.relations.values():
            if rel.source == source_id and rel.target == target_id:
                return rel
        relation = AirRelation(
            relation_id=str(uuid.uuid4())[:12],
            source=source_id,
            relation_type=relation_type,
            target=target_id,
            strength=0.5,
            certainty=0.4,
            sources=[provenance] if provenance else [],
        )
        self.relations[relation.relation_id] = relation
        return relation

    # ═══════════════════════════════════════════════════
    #  PROPOSITIONS + ANTI-HALLUCINATION GATE
    # ═══════════════════════════════════════════════════

    def register_proposition(
        self,
        subject: str,
        predicate: str,
        obj: str,
        confidence: float = 0.5,
        sources: Optional[List[str]] = None,
        context: str = "",
        temporal_validity: Optional[str] = None,
    ) -> AirProposition:
        prop = AirProposition(
            proposition_id=str(uuid.uuid4())[:12],
            subject=self._clean_label(subject),
            predicate=self._clean_label(predicate),
            obj=self._clean_label(obj),
            confidence=max(0.0, min(1.0, confidence)),
            sources=sources or [],
            context=context,
            temporal_validity=temporal_validity,
            created_at=time.time(),
        )
        self._classify_support(prop)
        self.propositions[prop.proposition_id] = prop
        self._enforce_cap("propositions", self._max_propositions)
        return prop

    def classify(self, prop: AirProposition) -> SupportStatus:
        self._classify_support(prop)
        return prop.status

    def _classify_support(self, prop: AirProposition) -> None:
        conflict_id = self._find_conflict(prop)
        if conflict_id:
            prop.status = SupportStatus.CONFLICT
            prop.alternatives.append(conflict_id)
            prop.confidence = min(prop.confidence, 0.4)
            return
        if self._graph_support(prop):
            prop.status = SupportStatus.SUPPORTED
            prop.confidence = max(prop.confidence, 0.6)
            prop.uncertainty = "supported"
            return
        if self._concepts_known(prop.subject) and self._concepts_known(prop.obj):
            prop.status = SupportStatus.HYPOTHESIS
            prop.confidence = min(prop.confidence, 0.5)
            prop.uncertainty = "hypothesis"
            return
        prop.status = SupportStatus.UNKNOWN
        prop.confidence = min(prop.confidence, 0.25)
        prop.uncertainty = "unknown"

    def _concepts_known(self, label: str) -> bool:
        key = self._normalize_key(label)
        if not key:
            return False
        if self._semantic_graph is not None:
            try:
                for c in self._semantic_graph.concepts.values():
                    if self._normalize_key(str(getattr(c, "label", c))) == key:
                        return True
                    for alias in getattr(c, "aliases", []) or []:
                        if self._normalize_key(str(alias)) == key:
                            return True
            except Exception as exc:
                log_silent_error("air", "internal", exc=exc)
        if self._knowledge_graph is not None:
            try:
                for n in self._knowledge_graph.nodes.values():
                    if self._normalize_key(str(getattr(n, "label", n))) == key:
                        return True
                    for alias in getattr(n, "aliases", []) or []:
                        if self._normalize_key(str(alias)) == key:
                            return True
            except Exception as exc:
                log_silent_error("air", "internal", exc=exc)
        if self._ontology is not None:
            try:
                for n in self._ontology.nodes.values():
                    if self._normalize_key(str(getattr(n, "name", n))) == key:
                        return True
                    for alias in getattr(n, "aliases", []) or []:
                        if self._normalize_key(str(alias)) == key:
                            return True
            except Exception as exc:
                log_silent_error("air", "internal", exc=exc)
        if self._multilingual_mapper is not None:
            try:
                if self._multilingual_mapper.get_word(key, "it") or self._multilingual_mapper.get_word(key, "en"):
                    return True
            except Exception as exc:
                log_silent_error("air", "internal", exc=exc)
        return False

    def _normalize_key(self, label: str) -> str:
        key = label.strip().lower().strip(" .,;:!?\"'()[]")
        for article in ("il ", "lo ", "la ", "gli ", "i ", "le ", "the ", "a ", "an ", "un ", "una "):
            if key.startswith(article):
                key = key[len(article):]
                break
        return key.strip()

    def _graph_support(self, prop: AirProposition) -> bool:
        if self._semantic_graph is None:
            return False
        try:
            concepts = {
                cid: str(getattr(c, "label", cid)).strip().lower()
                for cid, c in self._semantic_graph.concepts.items()
            }
            subj_id = self._resolve_id(prop.subject, concepts)
            obj_id = self._resolve_id(prop.obj, concepts)
            if not subj_id or not obj_id:
                return False
            # ``SemanticGraph.Relation`` carries ``source_id``/``target_id``.
            for rel in self._semantic_graph.relations:
                src = getattr(rel, "source_id", None)
                dst = getattr(rel, "target_id", None)
                if src == subj_id and dst == obj_id:
                    return True
                if dst == subj_id and src == obj_id and rel.relation_type == "related":
                    return True
        except Exception as exc:
            log_silent_error("air", "internal", exc=exc)
        return False

    def _resolve_id(self, label: str, concepts: Dict[str, str]) -> Optional[str]:
        key = self._normalize_key(label)
        if not key:
            return None
        for cid, clabel in concepts.items():
            if self._normalize_key(clabel) == key:
                return cid
        return None

    def _find_conflict(self, prop: AirProposition) -> Optional[str]:
        if self._cmc is None:
            return None
        try:
            conflicts = self._cmc.get_conflicts()
        except Exception:
            return None
        text = prop.text.lower()
        if not text:
            return None
        for conflict in conflicts:
            a = str(conflict.get("entry_a_content", "")).lower()
            b = str(conflict.get("entry_b_content", "")).lower()
            if a and (text in a or a in text or self._token_overlap(prop, a)):
                return conflict.get("conflict_id")
            if b and (text in b or b in text or self._token_overlap(prop, b)):
                return conflict.get("conflict_id")
        return None

    def _token_overlap(self, prop: AirProposition, content: str) -> bool:
        prop_tokens = set(prop.text.lower().split())
        content_tokens = set(content.split())
        if not prop_tokens:
            return False
        return len(prop_tokens & content_tokens) / len(prop_tokens) >= 0.6

    # ═══════════════════════════════════════════════════
    #  QUERIES + STATE
    # ═══════════════════════════════════════════════════

    def get_entities(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.entities.values()]

    def get_relations(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.relations.values()]

    def get_events(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.events.values()]

    def get_propositions(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self.propositions.values()
        if status:
            items = [p for p in items if p.status.value == status]
        return [p.to_dict() for p in items]

    def _enforce_cap(self, store: str, limit: int) -> None:
        data: Dict[str, Any] = getattr(self, store, {})
        if len(data) > limit:
            excess = len(data) - limit
            for key in list(data.keys())[:excess]:
                del data[key]

    def get_state(self) -> Dict[str, Any]:
        counts = {status.value: 0 for status in SupportStatus}
        for prop in self.propositions.values():
            counts[prop.status.value] = counts.get(prop.status.value, 0) + 1
        return {
            "entities": len(self.entities),
            "relations": len(self.relations),
            "events": len(self.events),
            "propositions": len(self.propositions),
            "proposition_statuses": counts,
        }

    def persist(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self.entities.values()],
            "relations": [r.to_dict() for r in self.relations.values()],
            "events": [e.to_dict() for e in self.events.values()],
            "propositions": [p.to_dict() for p in self.propositions.values()],
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self.entities.clear()
        for ed in data.get("entities", []):
            self.entities[ed["entity_id"]] = AirEntity(
                entity_id=ed["entity_id"],
                label=ed["label"],
                kind=ed.get("kind", "entity"),
                attributes=ed.get("attributes", {}),
                created_at=ed.get("created_at", time.time()),
                provenance=ed.get("provenance", ""),
            )
        self.relations.clear()
        for rd in data.get("relations", []):
            self.relations[rd["relation_id"]] = AirRelation(
                relation_id=rd["relation_id"],
                source=rd["source"],
                relation_type=rd["relation_type"],
                target=rd["target"],
                strength=rd.get("strength", 0.5),
                certainty=rd.get("certainty", 0.5),
                temporal_scope=rd.get("temporal_scope"),
                sources=rd.get("sources", []),
                created_at=rd.get("created_at", time.time()),
            )
        self.events.clear()
        for ed in data.get("events", []):
            self.events[ed["event_id"]] = AirEvent(
                event_id=ed["event_id"],
                action=ed["action"],
                agent=ed.get("agent", ""),
                objects=ed.get("objects", []),
                place=ed.get("place", ""),
                time_scope=ed.get("time_scope"),
                causal_sources=ed.get("causal_sources", []),
                causal_targets=ed.get("causal_targets", []),
                confidence=ed.get("confidence", 0.5),
                created_at=ed.get("created_at", time.time()),
                provenance=ed.get("provenance", ""),
            )
        self.propositions.clear()
        for pd in data.get("propositions", []):
            try:
                status = SupportStatus(pd.get("status", "unknown"))
            except ValueError:
                status = SupportStatus.UNKNOWN
            self.propositions[pd["proposition_id"]] = AirProposition(
                proposition_id=pd["proposition_id"],
                subject=pd["subject"],
                predicate=pd["predicate"],
                obj=pd["object"],
                truth_value=pd.get("truth_value", 0.5),
                confidence=pd.get("confidence", 0.5),
                uncertainty=pd.get("uncertainty", "uncertain"),
                status=status,
                temporal_validity=pd.get("temporal_validity"),
                sources=pd.get("sources", []),
                context=pd.get("context", ""),
                alternatives=pd.get("alternatives", []),
                created_at=pd.get("created_at", time.time()),
            )
