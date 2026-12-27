"""Composer deterministico — zero-LLM (spec R12-I01, §23).

RIORDINA e AGGREGA l'output verificato; NON inventa, NON genera fatti nuovi,
NON ha accesso al KG direttamente. Riceve SOLO cio che l'orchestratore ha
gia verificato (claims VERIFIED + evidence + derivations + conflicts +
abstention + status + answer_mode + provenance) e compone il testo finale.

Il testo usa template fissi (senza generazione) e mette i claim verificati
nel loro ordine deterministico. Ogni claim mantenuto conserva la provenance
(claim -> evidence -> KG) cosi la risposta e tracciabile.
"""

from typing import Dict, List

from .models import (
    AbstentionReason,
    AnswerStatus,
    Claim,
    Evidence,
    PipelineResult,
)


def _headline(status: AnswerStatus, mode: str) -> str:
    if status == AnswerStatus.CONFLICTING:
        return "Nella conoscenza corrente esiste una contraddizione:"
    if mode == "causal":
        return "Relazione causale determinata:"
    if mode == "procedural":
        return "Procedura (passi ordinati in modo deterministico):"
    if mode == "diagnostic":
        return "Diagnosi determinata:"
    if mode == "comparative":
        return "Confronto:"
    if mode == "explanatory":
        return "Spiegazione multi-hop:"
    return "Risposta:"


def _compose_verified(
    claims: List[Claim],
    mode: str,
    evidence_by_id: Dict[str, Evidence],
    answer_mode: str,
) -> str:
    verified = [c for c in claims if c.verification == "VERIFIED"]
    if not verified:
        return ""
    # Il composer ORDINA/AGGREGA/EVIDENZIA, non inventa: dedup di statement
    # identici (stessa facts, ruoli diversi) mantenendo il primo in ordine.
    seen = set()
    unique = []
    for c in verified:
        key = c.statement.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    if not unique:
        return ""
    if mode == "procedural":
        lines = []
        for i, c in enumerate(unique, start=1):
            lines.append("%d) %s" % (i, c.statement))
        return "\n".join(lines)
    parts = [c.statement for c in unique]
    if mode == "explanatory" and len(parts) > 1:
        return " | ".join(parts)
    return " ".join(parts)


def _compose_conflicting(conflicts: List[Evidence]) -> str:
    parts = []
    for c in conflicts:
        left, _, right = c.target.partition(" vs ")
        parts.append(
            "%s: %s (fonte 1: %s) contro %s (fonte 2: %s)"
            % (
                c.source,
                left.strip() or "A",
                c.provenance[0] if c.provenance else "?",
                right.strip() or "B",
                c.provenance[-1] if len(c.provenance) > 1 else (c.provenance[0] if c.provenance else "?"),
            )
        )
    return " | ".join(parts)


def compose(result: PipelineResult) -> str:
    """Composizione del testo finale (mai inventa fatti; template fissi)."""
    status = result.status
    mode = result.answer_mode

    if status == AnswerStatus.UNKNOWN:
        reason = result.abstention.get("reasons", [])
        reason_txt = ", ".join(reason) if reason else "unknown"
        return (
            "Non esiste evidenza sufficiente nella conoscenza attualmente "
            "disponibile per determinare questo elemento. (abstention: %s)"
            % reason_txt
        )

    if status == AnswerStatus.CONFLICTING:
        body = _compose_conflicting(result.conflicts)
        return "%s %s" % (_headline(status, mode), body)

    # VERIFIED
    headline = _headline(status, mode)
    evidence_by_id = {e.claim_id: e for e in result.assembled}
    body = _compose_verified(result.claims, mode, evidence_by_id, mode)
    if not body:
        return (
            "Non esiste evidenza sufficiente nella conoscenza attualmente "
            "disponibile per determinare questo elemento. (nessun claim "
            "verificato)"
        )
    return "%s %s" % (headline, body)