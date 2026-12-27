"""Relation (RDF triple) validation for the Knowledge Graph (Problem 2).

Every edge entering the KG must be a valid RDF triple:
    (subject, predicate, target)
- subject/target must pass the ConceptValidationLayer (no fragments, no noise)
- predicate must be a known relation type (from RELATION_TAXONOMY), after
  normalization and Italian/English alias resolution.

Garbage predicates such as "UN LINGUAGGIO" (raw NLP fragments) are rejected.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.concept_validation_layer import ConceptValidationLayer
from core.enhanced_knowledge_graph import RELATION_TAXONOMY

# Partitive/sectional heads are NOT valid is_a targets: "X è un tema della
# Geografia" is a subject slot, never a class membership. Defense-in-depth
# gate for the INV-11 closed validation chain.
# NOTE: "concetto/concept" deliberately excluded — "X is_a concetto astratto"
# is a legitimate taxonomic assertion (abstraction level), not partitive.
_IS_A_PARTITIVE_HEAD_RE = re.compile(
    r"^(?:(?:un|una|il|la|lo|i|gli|le|the|a|an)\s+)?"
    r"(?:tema|temi|parte|parti|argomento|argomenti|aspetto|aspetti|ambito|"
    r"ambiti|contesto|contesti|esempio|esempi|componente|componenti|"
    r"sezione|sezioni|capitolo|capitoli|nozione|nozioni|"
    r"tipologia|tipologie|part|parts|example|examples|aspect|aspects|"
    r"topic|topics|component|components|section|sections|notion|notions)\b"
)

# Italian aliases for predicates extracted by NLP pipelines / SPO extractors.
PREDICATE_ALIASES = {
    "supporta": "supports",
    "supports": "supports",
    "support": "supports",
    "ha": "has",
    "has": "has",
    "possiede": "has_property",
    "utilizza": "uses",
    "uses": "uses",
    "usa": "uses",
    "migliora": "improves",
    "improves": "improves",
    "semplifica": "improves",
    "permette": "enables",
    "consente": "enables",
    "enables": "enables",
    "permits": "enables",
    "richiede": "requires",
    "richiedono": "requires",
    "needs": "requires",
    "dipende": "depends_on",
    "dipende_da": "depends_on",
    "contiene": "contains",
    "include": "contains",
    "fa_parte_di": "part_of",
    "e_parte_di": "part_of",
    "parte_di": "part_of",
    "causa": "causes",
    "causato_da": "caused_by",
    "produce": "produces",
    "produced_by": "produced_by",
    "precede": "precedes",
    "segue": "follows",
    "e": "is_a",
    "è": "is_a",
    "e_un": "is_a",
    "è_un": "is_a",
    "e_una": "is_a",
    "è_una": "is_a",
    "tipo_di": "is_a",
    "come": "related",
    "simile_a": "related",
    "simile": "related",
    "related": "related",
    "associato_a": "associated_with",
    "associata_a": "associated_with",
    "associated": "associated_with",
    "co_occurring": "associated_with",
    "cooccurring": "associated_with",
    "stesso_di": "same_as",
    "opposto_a": "opposes",
    "opposto": "opposes",
    "evidenza_di": "evidence_for",
    "evidenza_contro": "evidence_against",
    "proprieta_di": "has_property",
    "proprieta": "has_property",
    "caratteristica_di": "has_property",
    "caratterizzato_da": "has_property",
    "affect": "affects",
    "affects": "affects",
    "influenza": "affects",
    "influenzato_da": "affected_by",
    "affected_by": "affected_by",
    "composto_da": "contains",
    "composta_da": "contains",
    "consiste_in": "contains",
    "composed_of": "contains",
    "trasforma": "affects",
    "trasformato_in": "affects",
    "transforms": "affects",
    "genera": "produces",
    "crea": "produces",
    "provoca": "causes",
    "porta_a": "causes",
    "appartiene_a": "part_of",
    "scritto_in": "written_in",
    "scritta_in": "written_in",
    "scritti_in": "written_in",
    "scritte_in": "written_in",
    "written_in": "written_in",
    "implementato_in": "implemented_in",
    "implementata_in": "implemented_in",
    "implementati_in": "implemented_in",
    "implementate_in": "implemented_in",
    "implemented_in": "implemented_in",
    "scritto_con": "written_with",
    "scritta_con": "written_with",
    "scritti_con": "written_with",
    "written_with": "written_with",
    "implementato_con": "implemented_with",
    "implementata_con": "implemented_with",
    "implemented_with": "implemented_with",
    "si_basa_su": "based_on",
    "basato_su": "based_on",
    "basata_su": "based_on",
    "basati_su": "based_on",
    "basate_su": "based_on",
    "based_on": "based_on",
    "derivato_da": "derived_from",
    "derivata_da": "derived_from",
    "derivati_da": "derived_from",
    "derivate_da": "derived_from",
    "derived_from": "derived_from",
    "superset_di": "superset_of",
    "superset_of": "superset_of",
    "sovrainsieme_di": "superset_of",
    "sottoinsieme_di": "subset_of",
    "subset_of": "subset_of",
}

_ALIAS_KEYWORDS = {
    "support": "supports",
    "supporta": "supports",
    "migliora": "improves",
    "semplifica": "improves",
    "consente": "enables",
    "permette": "enables",
    "contiene": "contains",
    "include": "contains",
    "richiede": "requires",
    "utilizza": "uses",
    "usa": "uses",
    "scritto_in": "written_in",
    "scritta_in": "written_in",
    "scritti_in": "written_in",
    "scritte_in": "written_in",
    "written_in": "written_in",
    "implementato_in": "implemented_in",
    "implementata_in": "implemented_in",
    "implementati_in": "implemented_in",
    "implementate_in": "implemented_in",
    "implemented_in": "implemented_in",
    "scritto_con": "written_with",
    "scritta_con": "written_with",
    "scritti_con": "written_with",
    "written_with": "written_with",
    "si_basa_su": "based_on",
    "basato_su": "based_on",
    "basata_su": "based_on",
    "based_on": "based_on",
    "derivato_da": "derived_from",
    "derivata_da": "derived_from",
    "derived_from": "derived_from",
}


class RelationValidator:
    """Validates predicates and full triples before KG insertion."""

    def __init__(
        self,
        concept_validator: Optional[ConceptValidationLayer] = None,
        valid_predicates: Optional[Set[str]] = None,
        max_predicate_len: int = 32,
    ):
        self.concept_validator = concept_validator or ConceptValidationLayer()
        self.valid_predicates = set(valid_predicates or RELATION_TAXONOMY.keys())
        self.max_predicate_len = max_predicate_len
        self.alias_map = dict(PREDICATE_ALIASES)

    # ── Predicate handling ──

    def normalize_predicate(self, raw: Any) -> Optional[str]:
        """Return the canonical relation type or None if invalid.

        Accepts: canonical taxonomy names, aliases (multi-word Italian
        predicates such as "e_un" are joined for lookup), and English forms.
        Rejects: fragments ("UN LINGUAGGIO"), stopword runs, noise.
        """
        if raw is None:
            return None
        p = str(raw).strip().lower()
        if not p:
            return None
        p = re.sub(r"\s+", "_", p.strip().strip(".,;:!?\"'"))
        p = re.sub(r"[^a-zà-ùèéìòóü_]", "", p)
        if not p or len(p) > self.max_predicate_len:
            return None
        if p in self.valid_predicates:
            return p
        if p in self.alias_map:
            canonical = self.alias_map[p]
            if canonical in self.valid_predicates:
                return canonical
        words = p.split("_")
        if len(words) >= 2 and any(w in self.alias_map for w in words):
            for w in words:
                if w in self.alias_map:
                    return self.alias_map[w]
        return None

    def is_valid_predicate(self, raw: Any) -> bool:
        return self.normalize_predicate(raw) is not None

    # ── Triple validation ──

    def validate_triple(
        self,
        subject: str,
        predicate: Any,
        target: str,
        context: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[str]]:
        """Validate (subject, predicate, target). Returns (ok, reason, canonical_pred)."""
        subj = (subject or "").strip()
        tgt = (target or "").strip()
        if not subj or not tgt:
            return False, "soggetto o oggetto vuoto", None
        if subj.lower() == tgt.lower():
            return False, "auto-referenza (soggetto == oggetto)", None
        canonical = self.normalize_predicate(predicate)
        if canonical is None:
            return (
                False,
                f"predicato '{predicate}' non valido o non normalizzabile",
                None,
            )
        if not self.concept_validator.is_valid(subj, context):
            return False, f"soggetto '{subj}' non valido", canonical
        if not self.concept_validator.is_valid(tgt, context):
            return False, f"oggetto '{tgt}' non valido", canonical
        # is_a semantic gate (INV-11 closure): a taxonomic object must be a
        # class, never a partitive/sectional slot ("tema/parte/argomento della
        # X"). Defense-in-depth: `validate_triple` is the last gate before the
        # authorized KG write (safe_add_edge → validate_triple).
        if canonical == "is_a" and _IS_A_PARTITIVE_HEAD_RE.match(tgt.lower()):
            return False, f"oggetto '{tgt}' non è una classe (testa partitiva)", canonical
        return True, "ok", canonical

    def validate_edge(
        self,
        source_label: str,
        target_label: str,
        relation_type: Any,
        context: Optional[str] = None,
    ) -> Dict[str, Any]:
        ok, reason, canonical = self.validate_triple(
            source_label, relation_type, target_label, context
        )
        return {
            "accepted": ok,
            "reason": reason,
            "canonical_predicate": canonical,
            "subject": (source_label or "").strip(),
            "target": (target_label or "").strip(),
        }

    # ── Bulk ──

    def filter_relations(
        self,
        relations: List[Dict[str, Any]],
        context: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for r in relations:
            subj = r.get("subject", "") if isinstance(r, dict) else getattr(r, "subject", "")
            pred = r.get("predicate", "") if isinstance(r, dict) else getattr(r, "predicate", "")
            obj = r.get("object", "") if isinstance(r, dict) else getattr(r, "object", "")
            ok, _, canonical = self.validate_triple(str(subj), pred, str(obj), context)
            if ok:
                out.append({**r, "predicate": canonical})
        return out
