from __future__ import annotations
import re
import numpy as np
from typing import Optional
from .base_network import BaseNetwork, NetworkOutput
from ..models.cognitive_object import CognitiveObject, ObjectType


class ConceptNetwork(BaseNetwork):

    def __init__(self, n_dims: int = 64):
        super().__init__("concept_network", n_dims)
        self.similarity_threshold: float = 0.5

    def forward(self, workspace, objects, graph, memory) -> NetworkOutput:
        output = NetworkOutput()
        active_objs = workspace.get_active(objects)

        if not active_objs:
            return output

        query_vec = self._compute_context_vector(active_objs)

        candidates = graph.search(query_vec, top_k=10)
        for obj, sim in candidates:
            if sim >= self.similarity_threshold:
                output.activations[obj.object_id] = float(sim)
                output.add_proposal(
                    "activate_object",
                    obj.object_id,
                    {"similarity": float(sim), "label": obj.label},
                    confidence=float(sim),
                    source=self.name,
                )

        for obj in active_objs:
            related = graph.get_related(obj.object_id)
            for rel_obj in related:
                rel_sim = obj.similarity(rel_obj)
                if rel_sim > self.activation_threshold:
                    output.activations[rel_obj.object_id] = max(
                        output.activations.get(rel_obj.object_id, 0), float(rel_sim)
                    )

        return output

    def _compute_context_vector(self, objects: list[CognitiveObject]) -> list[float]:
        vectors = [o.vector for o in objects if o.vector]
        if not vectors:
            return [0.0] * self.n_dims
        avg = np.mean(vectors, axis=0)
        norm = np.linalg.norm(avg)
        if norm > 0:
            avg = avg / norm
        return avg.tolist()

    # ── Naive flat extraction (used by protocol_v2) ───────────────────

    _ARTICLES = ["l'", "lo ", "la ", "il ", "le ", "gli ", "gl'", "un ", "una ", "uno ", "degli ", "delle ", "dei ", "del "]
    _STOP_WORDS = {
        "l", "il", "lo", "la", "le", "gli", "un", "uno", "una", "e", "ed", "o", "od",
        "a", "ad", "da", "di", "del", "della", "delle", "dei", "degli", "che", "come",
        "con", "per", "in", "su", "oltre", "piu", "più", "non", "ma", "c", "f", "k",
        "gradi", "grado", "detto", "dice", "essere", "stato", "è", "sono",
    }

    def extract(self, tokens, entities, existing=None):
        from ..cognitive_object import (
            CognitiveObject as FCognitiveObject,
            ObjectType as FObjectType,
            Relation,
            SourceInfo,
        )

        existing = existing or []
        seen_ids = {o.concept.lower(): o for o in existing}

        objects: dict[str, FCognitiveObject] = {}
        instances: dict[str, FCognitiveObject] = dict(seen_ids)

        def normalize_subject(value: str) -> str:
            s = str(value).strip().lower()
            for art in self._ARTICLES:
                if s.startswith(art):
                    return s[len(art):].strip()
            return s

        def make_concept(name: str) -> FCognitiveObject:
            return FCognitiveObject(
                concept=name,
                type=FObjectType.CONCEPT,
                source=SourceInfo(origin="text_input"),
                confidence=0.5,
                importance=0.4,
                properties={"language": "it"},
            )

        for tok in tokens or []:
            t = normalize_subject(str(tok).strip(".,!?;:()[]"))
            if (not t or len(t) < 3 or t.isdigit() or t in self._STOP_WORDS
                    or t in seen_ids or t in instances):
                continue
            if t not in objects:
                obj = make_concept(t)
                objects[t] = obj
                instances[t] = obj

        sentence = re.sub(r"\s+", " ", " ".join(tokens or [])).strip()
        sentence = sentence.lower()

        facts: list[FCognitiveObject] = []

        def link_subject(fact: FCognitiveObject, subject: str) -> None:
            target = instances.get(subject)
            if target is not None:
                fact.relations.append(Relation(
                    predicate="property_of", target_id=target.id,
                    confidence=0.7, source="concept_extractor",
                ))

        freezing = re.search(r"([a-zàèéìòù']+) (?:congela|freezes|fonde|melts) (?:a )?(-?\d+(?:\.\d+)?) gradi", sentence)
        if freezing:
            subj = normalize_subject(freezing.group(1))
            key = subj.replace(" ", "_")
            fact = FCognitiveObject(
                concept=f"{key}_freezing_point",
                type=FObjectType.FACT,
                source=SourceInfo(origin="text_input"),
                confidence=0.7,
                importance=0.6,
                properties={"subject": key, "predicate": "freezing_point",
                            "property": "freezing_point",
                            "value": float(freezing.group(2)), "unit": "°C"},
            )
            link_subject(fact, key)
            facts.append(fact)

        boiling = re.search(r"([a-zàèéìòù']+) (?:bolle|boils|evapora|evaporates) (?:a )?(-?\d+(?:\.\d+)?) gradi", sentence)
        if boiling:
            subj = normalize_subject(boiling.group(1))
            key = subj.replace(" ", "_")
            fact = FCognitiveObject(
                concept=f"{key}_boiling_point",
                type=FObjectType.FACT,
                source=SourceInfo(origin="text_input"),
                confidence=0.7,
                importance=0.6,
                properties={"subject": key, "predicate": "boiling_point",
                            "property": "boiling_point",
                            "value": float(boiling.group(2)), "unit": "°C"},
            )
            link_subject(fact, key)
            facts.append(fact)

        is_a = re.search(r"([a-zàèéìòù']+) (?:è|e'|sono|son) (?:un|una|uno|il|lo|la|le|gli|dei|delle) ([a-zàèéìòù']+)", sentence)
        if is_a:
            subj = normalize_subject(is_a.group(1))
            tgt_raw = is_a.group(2).strip(".,!?;:")
            tgt = normalize_subject(tgt_raw)
            if subj and tgt and subj != tgt:
                if tgt not in objects and tgt not in seen_ids:
                    target_obj = make_concept(tgt)
                    objects[tgt] = target_obj
                    instances[tgt] = target_obj
                subject_obj = instances.get(subj)
                target_obj = instances.get(tgt)
                if subject_obj is not None and target_obj is not None:
                    subject_obj.relations.append(Relation(
                        predicate="is_a", target_id=target_obj.id,
                        confidence=0.8, source="concept_extractor",
                    ))

        return list(objects.values()) + facts
