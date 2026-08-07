"""Document Provenance — tracciabilità di ogni documento nel ciclo cognitivo.

Ogni documento caricato (File Upload) registra la propria provenienza:
concept a cui si riferisce, tipo di fonte, file di origine, posizione nel
documento, stato di trasformazione e validazione.

Esempio di record:

    {
        "concept": "reti",
        "source_type": "file_upload",
        "source": "documento.pdf",
        "location": "pagina 12",
        "state": "candidate",
        "validation": "pending"
    }

Il registro è DI SOLA LETTURA per il livello cognitivo: la knowledge
explanation lo consulta per dichiarare che esistono documenti potenzialmente
pertinenti che non sono ancora stati trasformati in conoscenza acquisita.
Non modifica né Knowledge Acquisition Engine, né Knowledge Graph, né il
ciclo cognitivo.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class DocumentProvenance:
    """Provenienza di un documento rispetto a un concetto."""

    concept: str
    source_type: str = "file_upload"
    source: str = ""
    location: str = ""
    state: str = "candidate"
    validation: str = "pending"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept": self.concept,
            "source_type": self.source_type,
            "source": self.source,
            "location": self.location,
            "state": self.state,
            "validation": self.validation,
            "timestamp": round(self.timestamp, 3),
        }


def _normalize(text: str) -> str:
    return (text or "").strip().lower()


class DocumentProvenanceRegistry:
    """Registro di provenienza dei documenti caricati (persistibile)."""

    def __init__(self, max_records: int = 5000) -> None:
        self.max_records = max_records
        self._records: List[DocumentProvenance] = []

    # ── scrittura ─────────────────────────────────────────────────────────

    def record(self, concept: str, source: str = "", location: str = "",
               source_type: str = "file_upload", state: str = "candidate",
               validation: str = "pending") -> None:
        concept = _normalize(concept)
        if not concept or not source:
            return
        self._records.append(DocumentProvenance(
            concept=concept,
            source_type=source_type,
            source=source,
            location=location,
            state=state,
            validation=validation,
        ))
        if len(self._records) > self.max_records:
            self._records = self._records[-self.max_records:]

    def record_many(self, concepts: List[str], source: str = "",
                    location: str = "", source_type: str = "file_upload",
                    state: str = "candidate", validation: str = "pending") -> int:
        count = 0
        for concept in concepts:
            concept = _normalize(concept)
            if not concept:
                continue
            self.record(concept, source=source, location=location,
                        source_type=source_type, state=state, validation=validation)
            count += 1
        return count

    # ── lettura ───────────────────────────────────────────────────────────

    def all(self) -> List[DocumentProvenance]:
        return list(self._records)

    def sources_for_concepts(self, concepts: List[str]) -> List[DocumentProvenance]:
        """Record che menzionano almeno uno dei concetti dati."""
        if not concepts:
            return []
        tokens = [_normalize(c) for c in concepts if str(c).strip()]
        if not tokens:
            return []
        out: List[DocumentProvenance] = []
        seen: set = set()
        for rec in self._records:
            key = (rec.concept, rec.source, rec.location)
            if key in seen:
                continue
            if any(t in rec.concept for t in tokens) or any(
                rec.concept in t for t in tokens
            ):
                seen.add(key)
                out.append(rec)
        return out[:50]

    def sources_for_document(self, source: str) -> List[DocumentProvenance]:
        source = _normalize(source)
        return [r for r in self._records if r.source == source]

    # ── persistenza ───────────────────────────────────────────────────────

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_records": self.max_records,
            "records": [r.to_dict() for r in self._records],
        }

    def restore(self, data: Dict[str, Any]) -> bool:
        if not isinstance(data, dict):
            return False
        try:
            self.max_records = max(1, int(data.get("max_records", 5000)))
            self._records.clear()
            for rec in data.get("records") or []:
                if not isinstance(rec, dict):
                    continue
                concept = _normalize(rec.get("concept", ""))
                source = str(rec.get("source", "") or "")
                if not concept or not source:
                    continue
                self._records.append(DocumentProvenance(
                    concept=concept,
                    source_type=str(rec.get("source_type", "file_upload")),
                    source=source,
                    location=str(rec.get("location", "") or ""),
                    state=str(rec.get("state", "candidate")),
                    validation=str(rec.get("validation", "pending")),
                    timestamp=float(rec.get("timestamp", time.time()) or time.time()),
                ))
            return True
        except Exception:
            return False
