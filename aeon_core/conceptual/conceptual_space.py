from __future__ import annotations
import math
from typing import Optional
from .representation import Representation


class ConceptualSpace:

    def __init__(self):
        self.representations: dict[str, Representation] = {}
        self.patterns: list[dict] = []
        self.causal_links: list[dict] = []
        self.spatial_models: list[dict] = []
        self.temporal_models: list[dict] = []

    def create_representation(self, label: str, rtype: str, properties: dict = None) -> Representation:
        rep = Representation(label=label, rtype=rtype, properties=properties or {})
        self.representations[rep.representation_id] = rep
        return rep

    def link_representations(self, from_id: str, to_id: str, relation: str):
        if from_id in self.representations and to_id in self.representations:
            self.representations[from_id].relations.append(relation)

    def find_by_label(self, label: str) -> Optional[Representation]:
        for rep in self.representations.values():
            if rep.label == label:
                return rep
        return None

    def find_by_type(self, rtype: str) -> list[Representation]:
        return [r for r in self.representations.values() if r.rtype == rtype]

    def register_pattern(self, pattern: dict):
        self.patterns.append(pattern)
        if len(self.patterns) > 500:
            self.patterns.pop(0)

    def register_causal_link(self, cause_id: str, effect_id: str, strength: float):
        self.causal_links.append({
            "cause": cause_id,
            "effect": effect_id,
            "strength": strength,
        })
        if len(self.causal_links) > 500:
            self.causal_links.pop(0)

    def register_spatial(self, model: dict):
        self.spatial_models.append(model)

    def register_temporal(self, model: dict):
        self.temporal_models.append(model)

    def encode_to_language(self, representation_id: str) -> str:
        rep = self.representations.get(representation_id)
        if not rep:
            return ""
        parts = [rep.label, f"({rep.rtype})"]
        if rep.properties:
            for k, v in list(rep.properties.items())[:3]:
                parts.append(f"{k}={v}")
        return " ".join(parts)

    def decode_from_language(self, text: str) -> Optional[Representation]:
        label = text.split()[0] if text else ""
        return self.find_by_label(label)

    def stats(self) -> dict:
        return {
            "total_representations": len(self.representations),
            "by_type": {t: len(self.find_by_type(t)) for t in ["object", "relation", "pattern", "causal", "spatial", "temporal"]},
            "patterns": len(self.patterns),
            "causal_links": len(self.causal_links),
        }
