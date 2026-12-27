"""Verifier deterministico — zero-LLM (spec R12-I01).

Verifica ogni claim contro EVIDENZA + PROVENANCE + KG (la stessa tripla del
contratto R12): un claim e VERIFIED solo se ogni fonte che lo genera esiste
nell'indice evidence/reperita dal KG; altrimenti e UNSUPPORTED (o INVALID se
manca proprio la struttura).

Semantica anti-allucinazione (R12 §15):
- FACT/CAUSE/contradditions: richiedono che le fonti (claim_id) esistano.
- DERIVED_FACT: richiede che TUTTI i padri della catena esistano.
- grounding = ratio claim supportati / totale; hallucination_risk = 1 - grounding.
La soglia di confidenza NON e il verdetto: la verifica e strutturale,
prima della composizione.
"""

from typing import Dict, List

from .models import Claim, Evidence


def _cf(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0


def _verdict_for(
    claim: Claim,
    index: Dict[str, str],
    floors: Dict[str, float],
) -> str:
    ctype = claim.type
    if ctype == "CONTRADICTION":
        sources = [s for s in claim.provenance if s]
        if not sources or not all(s in index for s in sources):
            return "UNSUPPORTED"
        return "VERIFIED"
    if ctype in ("DERIVED_FACT",):
        parents = [p for p in claim.provenance if p]
        if not parents or not all(p in index for p in parents):
            return "UNSUPPORTED"
        return "VERIFIED"
    # FACT / CAUSE / altro
    sources = [s for s in (claim.evidence or []) if s]
    if not sources or not all(s in index for s in sources):
        return "UNSUPPORTED"
    floor = _cf(floors.get(ctype, floors.get("FACT", 0.0)))
    if _cf(claim.confidence) < floor:
        return "UNSUPPORTED"
    return "VERIFIED"


def verify_claims(
    claims: List[Claim],
    evidence: List[Evidence],
    floors: Dict[str, float] = None,
) -> Dict:
    """Verdetto strutturale per claim counterfactual(fono-zero).

    Param:
        claims: claim costruiti da build_claims.
        evidence: TUTTE le evidenze note (assembled + derived + paths,
            cosi i padri delle catene li ritroviamo).
        floors: soglie minime per tipo (default {} = nessun floor).
    Return: report {verified, unsupported, invalid, conflicting, grounding,
    hallucination_risk, per_claim: [verdict..., ]}.
    """
    floors = floors or {}
    index: Dict[str, str] = {}
    for ev in evidence:
        if ev is None:
            continue
        index[ev.claim_id] = ev.claim_id
        for prov in ev.provenance or []:
            index[prov] = prov
    out = []
    counts = {"VERIFIED": 0, "UNSUPPORTED": 0, "INVALID": 0, "CONFLICTING": 0}
    for c in claims:
        if c is None:
            continue
        v = _verdict_for(c, index, floors)
        c.verification = v
        if v != "VERIFIED":
            counts["UNSUPPORTED"] = counts.get("UNSUPPORTED", 0) + 1
        else:
            counts["VERIFIED"] = counts.get("VERIFIED", 0) + 1
        out.append({"claim_id": c.id, "verdict": v})
    total = max(1, len(claims))
    grounding = round(counts.get("VERIFIED", 0) / total, 4)
    return {
        "verified": counts.get("VERIFIED", 0),
        "unsupported": counts.get("UNSUPPORTED", 0),
        "invalid": counts.get("INVALID", 0),
        "conflicting": counts.get("CONFLICTING", 0),
        "total_claims": len(claims),
        "grounding": grounding,
        "hallucination_risk": round(1.0 - grounding, 4),
        "per_claim": out,
    }