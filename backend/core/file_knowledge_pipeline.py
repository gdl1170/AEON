"""File Upload Knowledge Pipeline — integra i documenti nel ciclo cognitivo.

Percorso canonico (spec §4):

    File Upload → Document Parser → Concept Extraction → Information Store
        → CandidateKnowledgeStore → Validation → Knowledge Graph
        → Retrieval → Knowledge Explanation

Questo modulo aggancia il File Upload ai livelli cognitivi esistenti SENZA
modificare Knowledge Acquisition Engine, Knowledge Graph, Candidate
Validation, Reasoning Engine o Neural Plasticity:

  1. estrae concetti ed entità dal contenuto (knowledge_extraction);
  2. registra la provenienza del documento per ogni concetto
     (DocumentProvenanceRegistry);
  3. sottopone le relazioni estratte come candidati in attesa di validazione
     tramite l'API pubblica della KAE (submit_extracted_knowledge).

È di sola scrittura per la registrazione della provenienza e l'invio dei
candidati; non altera il comportamento interno dei moduli vincolati.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

log = logging.getLogger("aeon")


def _concept_labels(result: Any, limit: int = 12) -> List[str]:
    labels: List[str] = []
    for c in getattr(result, "concepts", []) or []:
        try:
            label = c.label if hasattr(c, "label") else (c.get("label") if isinstance(c, dict) else str(c))
        except Exception:
            continue
        if label and str(label).strip() and str(label) not in labels:
            labels.append(str(label).strip())
        if len(labels) >= limit:
            break
    return labels


def _entity_labels(result: Any, limit: int = 6) -> List[str]:
    labels: List[str] = []
    for e in getattr(result, "entities", []) or []:
        try:
            name = e.name if hasattr(e, "name") else (e.get("name") if isinstance(e, dict) else str(e))
        except Exception:
            continue
        if name and str(name).strip() and str(name) not in labels:
            labels.append(str(name).strip())
        if len(labels) >= limit:
            break
    return labels


def process_file_into_knowledge(
    content: str,
    filename: str,
    provenance_registry: Any,
    acquisition: Any = None,
    submit_candidates: bool = True,
) -> Dict[str, Any]:
    """Esegue l'integrazione cognitiva di un documento caricato.

    Registra la provenienza (sempre) e, se la KAE è disponibile, sottopone
    le relazioni estratte come candidati in attesa di validazione (comporta
    il passaggio allo stato "candidate" del modello cognitivo).

    Non solleva mai eccezioni: eventuali errori vengono registrati e il
    risultato riporta success=False.
    """
    summary: Dict[str, Any] = {
        "success": False,
        "concepts_extracted": 0,
        "entities_extracted": 0,
        "provenance_records": 0,
        "candidates_submitted": 0,
        "candidates_validated": 0,
        "candidates_duplicated": 0,
        "nodes_ingested": 0,
        "error": "",
    }
    if not content or not content.strip():
        summary["error"] = "empty_content"
        return summary

    try:
        from core.knowledge_extraction import (
            extract_knowledge,
            submit_extracted_knowledge,
        )

        result = extract_knowledge(content, source=f"file:{filename}")
        concepts = _concept_labels(result)
        entities = _entity_labels(result)

        if provenance_registry is not None and hasattr(provenance_registry, "record_many"):
            summary["provenance_records"] = provenance_registry.record_many(
                concepts + entities,
                source=filename,
                location="documento intero",
                source_type="file_upload",
                state="candidate",
                validation="pending",
            )

        if acquisition is not None and submit_candidates:
            submission = submit_extracted_knowledge(
                acquisition=acquisition,
                result=result,
                source=f"file:{filename}",
                context=f"Documento caricato: {filename}",
                confidence_bonus=0.2,
            )
            summary["candidates_submitted"] = submission.get("candidates_submitted", 0)
            summary["candidates_duplicated"] = submission.get("candidates_duplicated", 0)
            summary["nodes_ingested"] = submission.get("nodes_ingested", 0)

            # Fix "Validated=0": submitted candidates must be routed through the
            # ValidationPipeline by the KAE, exactly like the web path does
            # (see web_ingestion.py). Without this, uploads stay `pending`
            # forever and never reach the Knowledge Graph.
            if summary["candidates_submitted"] > 0 and hasattr(acquisition, "validate_candidate"):
                for cid in submission.get("candidate_ids", []):
                    if not cid:
                        continue
                    try:
                        state = acquisition.validate_candidate(cid)
                        log.info(
                            "File knowledge: candidate %s → %s (doc %s)",
                            cid, state, filename,
                        )
                        summary.setdefault("candidates_validated", 0)
                        if state == "validated":
                            summary["candidates_validated"] += 1
                    except Exception:
                        log.debug("validate_candidate(%s) failed for '%s'", cid, filename,
                                  exc_info=True)
            summary.setdefault("candidates_validated", 0)

            log.info(
                "File knowledge: '%s' → concepts=%s entities=%s candidates=%s "
                "validated=%s duplicated=%s",
                filename,
                len(concepts),
                len(entities),
                summary["candidates_submitted"],
                summary["candidates_validated"],
                summary["candidates_duplicated"],
            )

        summary["concepts_extracted"] = len(concepts)
        summary["entities_extracted"] = len(entities)
        summary["success"] = True

        # Register the ingested document as a persistent SourceRecord in the
        # Source Continuum so it becomes re-elaborable (coverage/revisit/
        # reprocessing), instead of being processed once and abandoned.
        if summary.get("success"):
            try:
                from core.source_continuum import register_ingested_source
                registered = register_ingested_source(
                    content=content,
                    origin=filename,
                    source_type="file",
                    provenance={
                        "pipeline": "file_knowledge_pipeline",
                        "filename": filename,
                    },
                    initial_process=True,
                )
                if registered:
                    summary["source_registered"] = registered.get("source_id")
            except Exception:
                log.debug("file_knowledge_pipeline: continuum registration skipped",
                          exc_info=True)
    except Exception as exc:
        log.warning("File knowledge pipeline failed for '%s': %s", filename, exc)
        summary["error"] = str(exc)[:300]
    return summary
