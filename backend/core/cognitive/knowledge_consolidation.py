"""Knowledge Consolidation Pipeline.

document
  -> term extraction
  -> entity extraction
  -> concept creation (ConceptAbstractionLayer)
  -> relation creation (only between validated concepts)
  -> validation (ConceptQualityValidator + KnowledgeCleaner)
  -> consolidated memory

The pipeline never stores raw documents: only validated concepts, relations
and statements pass to the consolidated store.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.cognitive.concept_abstraction import (
    ConceptAbstractionLayer,
    ConceptQualityValidator,
    ConceptRecord,
)
from core.cognitive.knowledge_cleaning import KnowledgeCleaner

log = logging.getLogger("aeon.knowledge_consolidation")

_PROPRIETY = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l", "d", "di",
    "del", "della", "dei", "delle", "degli", "da", "dal", "dalla", "e", "ed",
    "o", "a", "ad", "in", "con", "per", "su", "che", "come", "cosa", "se",
    "ma", "anche", "più", "non", "tra", "fra", "era", "erano", "sta", "stava",
    "stato", "stata", "stati", "state", "tutto", "tutti", "tutte", "tutta",
    "questo", "questa", "questi", "queste", "quello", "quella", "quelli",
    "quelle", "oltre", "verso", "durante", "dopo", "prima", "ogni", "nessun",
    "nessuno", "nessuna", "molto", "molta", "molti", "molte", "poco", "poca",
    "pochi", "poche", "quindi", "allora", "perciò", "pero", "ovvero", "cioè",
    "invece", "ecco", "ancora", "sempre", "già", "poi", "appena", "quasi",
    "soltanto", "insieme", "oppure", "ultimo", "ultima", "ultimi", "ultime",
    "home", "news", "cerca", "accedi", "login", "registrati", "categoria",
    "categorie",
}


@dataclass
class ConsolidationResult:
    documents_processed: int = 0
    terms_extracted: List[str] = field(default_factory=list)
    entities_extracted: List[Dict[str, str]] = field(default_factory=list)
    concepts: List[ConceptRecord] = field(default_factory=list)
    relations: List[Dict[str, Any]] = field(default_factory=list)
    validated: int = 0
    rejected: int = 0
    consolidated: int = 0
    noise_rejected: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "documents_processed": self.documents_processed,
            "terms_extracted": self.terms_extracted[:20],
            "entities_extracted": self.entities_extracted[:10],
            "concepts": [c.to_dict() for c in self.concepts[:12]],
            "relations": self.relations[:12],
            "validated": self.validated,
            "rejected": self.rejected,
            "consolidated": self.consolidated,
            "noise_rejected": self.noise_rejected[:5],
        }


class KnowledgeConsolidationPipeline:
    """Runs the full document -> consolidated knowledge pipeline."""

    MIN_RELATION_WEIGHT = 0.30
    MAX_CONCEPTS = 12
    MAX_RELATIONS = 10

    def __init__(
        self,
        cleaner: Optional[KnowledgeCleaner] = None,
        abstraction: Optional[ConceptAbstractionLayer] = None,
        concept_validator: Optional[ConceptQualityValidator] = None,
    ):
        self.cleaner = cleaner or KnowledgeCleaner()
        self.abstraction = abstraction or ConceptAbstractionLayer()
        self.validator = concept_validator or ConceptQualityValidator()

    def process(
        self,
        documents: List[Any],
        existing_relations: Optional[List[Dict[str, Any]]] = None,
        concept_pool: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> ConsolidationResult:
        started = time.time()
        result = ConsolidationResult(documents_processed=len(documents or []))

        cleaned, rejected = self.cleaner.clean_items(documents or [])
        result.rejected = len(rejected)
        result.noise_rejected = [
            str(getattr(i, "content", ""))[:100] for i in rejected[:5]
        ]

        for doc in cleaned:
            content = str(getattr(doc, "content", "") or "")
            result.terms_extracted.extend(self.extract_terms(content))
            result.entities_extracted.extend(self.extract_entities(content))

        result.terms_extracted = list(dict.fromkeys(result.terms_extracted))[:40]
        result.entities_extracted = list(
            {tuple(sorted(e.items())): e for e in result.entities_extracted}
            .values())[:10]

        concepts = self.abstraction.abstraction_from_items(
            cleaned, existing_relations, concept_pool)
        validated = self.validator.validate_batch(concepts)
        result.concepts = validated[: self.MAX_CONCEPTS]
        result.validated = len(validated)

        relations = self.create_relations(result.concepts, cleaned,
                                          existing_relations or [])
        result.relations = relations[: self.MAX_RELATIONS]

        result.consolidated = self.consolidate(result.concepts, result.relations)

        log.info(
            "KnowledgeConsolidationCompleted",
            extra={
                "documents": result.documents_processed,
                "terms": len(result.terms_extracted),
                "entities": len(result.entities_extracted),
                "concepts_validated": result.validated,
                "relations": len(result.relations),
                "consolidated": result.consolidated,
                "noise_rejected": result.rejected,
                "time_spent_ms": round((time.time() - started) * 1000, 2),
            },
        )
        return result

    # ── stage helpers ─────────────────────────────────────────────

    @staticmethod
    def extract_terms(text: str) -> List[str]:
        terms: List[str] = []
        seen: set = set()
        for m in re.finditer(r"[A-Za-zÀ-Üà-ü][\w’'-]{2,}", text):
            tok = m.group(0)
            low = tok.lower()
            if low in _PROPRIETY or low in seen:
                continue
            seen.add(low)
            terms.append(tok)
        return terms[:20]

    def extract_entities(self, text: str) -> List[Dict[str, str]]:
        return self.cleaner.extract_entities(text)

    def create_relations(
        self,
        concepts: List[ConceptRecord],
        documents: List[Any],
        existing_relations: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        labels = {c.name.lower(): c for c in concepts}
        agg: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

        def record(source: str, relation: str, target: str,
                   weight: float, src: str) -> None:
            if not source or not relation or not target:
                return
            if source.lower() == target.lower():
                return
            key = (source.lower(), target.lower(), relation.lower())
            entry = agg.get(key)
            if entry is None:
                entry = agg[key] = {
                    "source": source, "relation": relation, "target": target,
                    "count": 0, "sources": set(), "weight": 0.0,
                }
            entry["count"] += 1
            entry["sources"].add(src)
            entry["weight"] = max(entry["weight"], weight)

        # relations extracted from existing stores, only between known concepts
        for r in existing_relations:
            source = r.get("source", "")
            target = r.get("target", "")
            if source.lower() in labels and target.lower() in labels:
                record(source, r.get("relation", ""), target,
                       float(r.get("strength", 0.5) or 0.5), r.get("source", "kg"))

        for doc in documents:
            content = str(getattr(doc, "content", "") or "")
            for subj, pred in self._copula(content):
                record(subj, pred["relation"], pred.get("target", ""),
                       pred["strength"], "statement")
            for subj, pred in self._verb(content):
                record(subj, pred["relation"], pred.get("target", ""),
                       pred["strength"], "statement")

        relations: List[Dict[str, Any]] = []
        for entry in agg.values():
            entry["sources"] = len(entry["sources"])
            weight = (
                0.4 * min(1.0, entry["count"] / 3.0)
                + 0.3 * min(1.0, entry["sources"] / 2.0)
                + 0.3 * entry["weight"]
            )
            entry["weight"] = round(weight, 3)
            # real relations only: both endpoints validated concepts
            # OR strong multi-source evidence
            both_known = (entry["source"].lower() in labels
                          and entry["target"].lower() in labels)
            if weight >= self.MIN_RELATION_WEIGHT and (both_known or entry["sources"] >= 2):
                relations.append(entry)
        relations.sort(key=lambda r: (r["weight"], r["count"]), reverse=True)
        return relations

    def consolidate(self, concepts: List[ConceptRecord],
                    relations: List[Dict[str, Any]]) -> int:
        """Write consolidated knowledge into memory stores (if available)."""
        store = getattr(self, "consolidated_store", None)
        if store is None:
            return len(concepts) + len(relations)
        count = 0
        for concept in concepts:
            try:
                store.add({
                    "content": f"{concept.name}: {concept.definition}",
                    "confidence": concept.confidence,
                    "source": concept.source,
                    "verified": concept.confidence >= 0.6,
                })
                count += 1
            except Exception:
                continue
        return count

    # ── statement parsers ─────────────────────────────────────────

    @staticmethod
    def _copula(content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = re.search(
            r"\b([A-Z][\w’'’-]+(?:\s+[A-Z][\w’'’-]+)*)\s+"
            r"(?:è stato|è stata|sono stati|sono state|era|è)\s+"
            r"(.+?)[.!?]?\s*$",
            content, re.IGNORECASE,
        )
        if m:
            predicate = m.group(2).strip()
            comp = re.match(r"^(.+?)\s+(?:del|della|dell'|dei|delle|di|degli)\s+(.+?)$",
                            predicate, re.IGNORECASE)
            target = comp.group(2) if comp and len(comp.group(1)) >= 2 else ""
            out.append((m.group(1).strip(), {
                "relation": predicate[:60], "target": target[:60],
                "strength": 0.6,
            }))
        return out

    @staticmethod
    def _verb(content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = re.search(
            r"\b([A-Z][\w’'’-]+(?:\s+[A-Z][\w’'’-]+)*)\s+"
            r"(ha partecipato|ha chiesto|ha annunciato|ha firmato|"
            r"ha incontrato|ha visitato|ha vinto|ha raggiunto|ha proposto|"
            r"ha lanciato|ha presentato|partecipa a|guida|dirige|"
            r"sostiene|promuove)\s+(.+?)[.!?]?\s*$",
            content, re.IGNORECASE,
        )
        if m:
            out.append((m.group(1).strip(), {
                "relation": m.group(2).strip(), "target": m.group(3).strip()[:60],
                "strength": 0.7,
            }))
        return out
