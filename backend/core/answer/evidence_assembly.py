"""Evidence assembly — deterministico, zero-LLM (spec R12-I01/I03).

Aggrega l'output del retrieval in un insieme ordinato di evidence con il
loro confidence e provenance. L'ordine è byte-deterministico (sorted con
chiave completa), mai casuale. Non aggiunge fatti: assembla solo cio che il
retrieval ha recuperato.

Estensione R12: dedup per claim_id (stessa fonte mai emessa due volte),
cap per max_evidence (>= MAX_EVIDENCE=8) e selezione deterministico —
nothing else cambia la semantica.
"""

from typing import Dict, List

from .models import MAX_EVIDENCE, Evidence


def _cf(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def _ev_key(e: Dict) -> tuple:
    return (
        -_cf(e.get("confidence")),
        str(e.get("claim_id", "")),
        str(e.get("source", "")),
        str(e.get("relation", "")),
        str(e.get("target", "")),
    )


def _key_confidence(ev: Evidence) -> float:
    return _cf(ev.confidence)


def assemble(
    retrieved: List[Dict],
    max_evidence: int = 8,
) -> List[Dict]:
    ordered = sorted(retrieved, key=_ev_key)
    return ordered[: int(max_evidence)]


def assemble_evidence(
    retrieved: List[Evidence],
    max_evidence: int = MAX_EVIDENCE,
    trust: Optional[Dict[str, float]] = None,
) -> List[Evidence]:
    """Assemblaggio strutturato: dedup per claim_id + cap deterministico.

    `trust` (spec R12 §30): mappa opzionale `source_type -> trust in [0,1]`
    (es. da core.knowledge_quality.TrustRegistry). Se fornita, la confidence
    di ogni evidence viene influenzata dal trust del suo source_type
    (effettiva = conf * trust). NON elimina MAI una fonte: un source_type
    senza voce nel registry resta neutrale (fattore 1.0). Deterministico.
    """
    effective = []
    for e in sorted(retrieved, key=lambda ev: (
        -_key_confidence(ev),
        str(ev.claim_id),
        str(ev.source),
        str(ev.relation),
        str(ev.target),
    )):
        if trust:
            factor = _cf(trust.get(getattr(e, "source_type", ""), 1.0))
            if factor != 1.0:
                import copy
                e = copy.copy(e)
                e.confidence = _cf(min(1.0, _cf(e.confidence) * factor))
        effective.append(e)
    seen = set()
    out = []
    for ev in effective:
        if ev.claim_id in seen:
            continue
        seen.add(ev.claim_id)
        out.append(ev)
        if len(out) >= int(max_evidence):
            break
    return out


def select_top(evidence: List[Evidence], n: int = 1) -> List[Evidence]:
    """Seleziona le n evidenze migliori (ordine gia stabile da assemble)."""
    return sorted(evidence, key=lambda e: (
        -_key_confidence(e),
        str(e.claim_id),
        str(e.source),
        str(e.relation),
        str(e.target),
    ))[: int(n)]