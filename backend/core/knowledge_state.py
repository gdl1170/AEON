"""KnowledgeState builder (AEON Controlled Migration — Phase 2).

Adapter SOLO-ADDITIVO che produce una rappresentazione coerente dello stato
della conoscenza di un dominio, separando le metriche che oggi sono fuse in
`KnowledgeObject.consolidation`.

Principio: "Consolidata" esiste SOLO dopo la catena

    Extraction -> CandidateStore -> ValidationPipeline -> KAE -> KG verified

Quindi qui NON si usa memoria/access_count/source_documents basati sulla
familiarità, né l'attuale `KnowledgeObject.consolidation`. Il builder legge
esclusivamente:

  * KnowledgeProfile            -> familiarity (esposizione/uso)
  * CandidateKnowledgeStore     -> validation (stato processo)
  * EnhancedKnowledgeGraph      -> acquisition + consolidation (KG verified)

È read-only: non scrive né sul grafo né sulla store dei candidati.
Nessun consumer esistente usa ancora questo modulo (FASE 3+).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


# Soglia di saturazione della scala di normalizzazione (0..1).
_SCALE = 4.0
_VALIDATED_PREFIX = "validated:"


def _saturate(count: float) -> float:
    """Normalizza un conteggio in [0,1] con saturazione fluida."""
    if count <= 0:
        return 0.0
    return max(0.0, min(1.0, 1.0 - math.exp(-count / _SCALE)))


@dataclass
class KnowledgeState:
    """Stato di conoscenza coerente per un dominio (representation mirror)."""

    domain: str

    familiarity: float = 0.0
    acquisition: float = 0.0
    validation: float = 0.0
    consolidation: float = 0.0

    competence: Any = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.competence, bool):
            self.competence = {
                "spiegare": self.competence,
                "scrivere_codice": self.competence,
                "creare_esercizi": self.competence,
            }
        if not self.metadata:
            self.metadata = {"source": "KnowledgeStateBuilder", "phase": 2}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "familiarity": round(float(self.familiarity), 4),
            "acquisition": round(float(self.acquisition), 4),
            "validation": round(float(self.validation), 4),
            "consolidation": round(float(self.consolidation), 4),
            "competence": self.competence,
            "metadata": self.metadata,
        }

    def consolidation_write_allowed(
        self,
        *,
        candidate_id: Optional[str] = None,
        candidate_state: Optional[str] = None,
        has_provenance: bool = False,
        kg_verified: bool = False,
    ) -> bool:
        """Safety gate (FASE 5.4.E): consolidation is written ONLY when the
        full chain is proven.

        Requires ALL of:
          * candidate_id
          * candidate_state == VALIDATED
          * provenance present
          * KG verified

        If any element is missing → deny (False). KnowledgeState remains the
        single authority for consolidation.
        """
        if not candidate_id:
            return False
        if candidate_state != "validated":
            return False
        if not has_provenance:
            return False
        if not kg_verified:
            return False
        return True


class KnowledgeStateBuilder:
    """Builds a KnowledgeState from read-only sources (adapter)."""

    # ── 1. Familiarity: esposizione/uso dal profilo ──

    @staticmethod
    def _familiarity(profile: Any) -> float:
        """Esposizione e utilizzo: documenti, fonti, esempi."""
        data = getattr(profile, "to_dict", lambda: {})()
        if not data:
            return 0.0
        counts = data.get("counts") or {}

        def _num(key: str) -> float:
            value = counts.get(key, 0) or 0
            return float(value)

        evidence = (
            _num("documenti")
            + _num("competenze")
            + float(len(data.get("sources") or []))
            + float(len(data.get("examples") or []))
            + float(len(data.get("source_documents") or []))
        )
        return _saturate(evidence)

    # ── 2. Validation: stato del processo (CandidateStore) ──

    @staticmethod
    def _validation(candidate_store: Any) -> float:
        if candidate_store is None:
            return 0.0
        try:
            total = int(candidate_store.count(None))
        except Exception:
            total = 0
        if total <= 0:
            return 0.0
        try:
            validated = int(candidate_store.count("validated"))
        except Exception:
            validated = 0
        if validated <= 0:
            return 0.0
        return _saturate(validated / float(total) * _SCALE)

    # ── 3. Acquisition / Consolidation: solo KG verified ──

    @staticmethod
    def _n_verified_nodes(kg: Any) -> int:
        try:
            if kg is None:
                return 0
            nodes = getattr(kg, "nodes", None) or {}
            return sum(1 for n in nodes.values() if getattr(n, "verified", False))
        except Exception:
            return 0

    @staticmethod
    def _n_obsolete_relations(kg: Any) -> int:
        """Relazioni marcate obsolete (F3 guided obsolescence)."""
        if kg is None:
            return 0
        try:
            edges = getattr(kg, "edges", None) or []
            return sum(
                1 for e in edges if getattr(e, "obsolete", False)
            )
        except Exception:
            return 0

    @staticmethod
    def _n_active_relations(kg: Any) -> int:
        """Relazioni totali NON obsolete (F3 dimension)."""
        if kg is None:
            return 0
        try:
            edges = getattr(kg, "edges", None) or []
            return sum(
                1 for e in edges if not getattr(e, "obsolete", False)
            )
        except Exception:
            return 0

    @staticmethod
    def _n_validated_relations(kg: Any) -> int:
        """Relazioni validate: entrambi gli estremi sono nodi verified OPPURE
        taggate dalla KAE via rules 'validated:<id>'. Le relazioni marcate
        obsolete (F3) non contano come attive (safe default: edge senza campo
        `obsolete` resta valido, retrocompatibilità)."""
        if kg is None:
            return 0
        nodes = getattr(kg, "nodes", None) or {}
        verified_ids = {
            nid for nid, n in nodes.items() if getattr(n, "verified", False)
        }
        edges = getattr(kg, "edges", None) or []
        count = 0
        for e in edges:
            if getattr(e, "obsolete", False):
                continue
            by_endpoints = (
                getattr(e, "source_id", None) in verified_ids
                and getattr(e, "target_id", None) in verified_ids
            )
            by_tag = any(
                isinstance(r, str) and r.startswith(_VALIDATED_PREFIX)
                for r in (getattr(e, "rules", None) or [])
            )
            if by_endpoints or by_tag:
                count += 1
        return count

    @staticmethod
    def _n_provenance(kg: Any) -> int:
        """Sorgenti con provenienza presenti su nodi/relazioni del KG."""
        if kg is None:
            return 0
        total = 0
        for container in ("nodes", "edges"):
            items = getattr(kg, container, None) or {}
            coll = items.values() if isinstance(items, dict) else items
            for item in coll:
                total += len(getattr(item, "sources", None) or [])
        return total

    @classmethod
    def _acquisition(cls, kg: Any) -> float:
        count = (
            cls._n_validated_relations(kg)
            + cls._n_provenance(kg)
        )
        if count <= 0:
            return 0.0
        return _saturate(count)

    @classmethod
    def _consolidation(cls, kg: Any) -> float:
        """Metrica di consolidamento: solo nodi/relazioni verified +
        provenance. Mai la familiarità/confidence di memoria."""
        count = (
            cls._n_verified_nodes(kg)
            + cls._n_validated_relations(kg)
            + cls._n_provenance(kg)
        )
        if count <= 0:
            return 0.0
        return _saturate(count)

    # ── build ──

    @classmethod
    def build(cls, domain: str,
              profile: Optional[Any] = None,
              candidate_store: Optional[Any] = None,
              knowledge_graph: Optional[Any] = None) -> KnowledgeState:
        """Costruisce il KnowledgeState del dominio, in sola lettura."""
        familiarity = cls._familiarity(profile)
        validation = cls._validation(candidate_store)
        acquisition = cls._acquisition(knowledge_graph)
        consolidation = cls._consolidation(knowledge_graph)

        realized = acquisition > 0 and validation >= 0.5
        competence = {
            "spiegare": realized,
            "scrivere_codice": realized,
            "creare_esercizi": realized,
        }

        return KnowledgeState(
            domain=domain,
            familiarity=familiarity,
            acquisition=acquisition,
            validation=validation,
            consolidation=consolidation,
            competence=competence,
            metadata={
                "source": "KnowledgeStateBuilder",
                "phase": 2,
                "familiarity_sources": "profile",
                "kg_read_only": True,
                "obsolete_relations": cls._n_obsolete_relations(knowledge_graph),
                "active_relations": cls._n_active_relations(knowledge_graph),
            },
        )