"""Claim construction — deterministica, zero-LLM (spec R12-I01).

Costruisce claim finali SOLO da evidence assemblate + derivazioni verificate.
Classificazione claim: FACT / DERIVED_FACT / CAUSE / CONTRADICTION / UNKNOWN.
L'abstention (UNKNOWN) è onesta quando la confidence composta resta sotto
soglia o manca l'evidenza. La risposta non introduce MAI fatti nuovi.

- build(): API storica su struct pre-serializzate (dict), back-compat.
- build_claims(): pipeline strutturata R12, da Evidence/Claim (models.py).

Il claim tiene SOLO cio che l'evidence dimostra: statement = testo della
relazione osservata. Nessuna generazione, nessun riempimento.
"""

from typing import Dict, List, Optional

from .models import Claim, Evidence

FACT = "FACT"
DERIVED_FACT = "DERIVED_FACT"
CAUSE = "CAUSE"
CONTRADICTION = "CONTRADICTION"
UNKNOWN = "UNKNOWN"

_CAUSAL_RELATIONS = {"causes", "caused_by", "causa", "provoca", "determina", "causa di"}


def _cf(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0


# Confidenza di ORDINAMENTO, distinta dalla confidenza emessa. Il valore in
# memoria puo' portare un'impronta wall-clock: ``dynamic_confidence`` mescola
# ``recency_factor(age_seconds)`` (confidence_model) e l'eta' e'
# ``time.time() - created_at`` (validation_pipeline), quindi due evidence uguali
# a 4 decimali possono differire di ~1e-12. Ordinare sul float grezzo rende
# l'ordine dei claim dipendente dall'orologio e rompe R12-I04 (stesso stato ->
# stesso output byte). Si ordina alla granularita' CERTIFICATA (4 decimali, la
# stessa con cui ``Evidence.to_dict()``/``Claim.to_dict()`` emettono): il valore
# emesso resta intatto e il pareggio va al tie-break deterministico
# (statement, tipo, id). Finding: ``claim_order_wallclock_nondeterminism``.
_ORDER_QUANTUM = 4


def _ck(v) -> float:
    """Chiave di ordinamento: confidenza alla granularita' certificata."""
    return round(_cf(v), _ORDER_QUANTUM)


def build(evidence: List[Dict], derived: List[Dict], conflicts: List[Dict]) -> List[Dict]:
    claims = []

    for e in evidence:
        rel = str(e.get("relation", ""))
        claim_type = FACT
        if rel in _CAUSAL_RELATIONS:
            claim_type = CAUSE
        claims.append({
            "claim": "%s %s %s" % (e.get("source", ""), rel, e.get("target", "")),
            "type": claim_type,
            "confidence": _cf(e.get("confidence")),
            "evidence": e,
            "provenance": list(e.get("provenance", [])),
        })

    for d in derived:
        if not d or d.get("origin") == "conflict":
            continue
        claims.append({
            "claim": "%s %s %s" % (d.get("source", ""), d.get("relation", ""), d.get("target", "")),
            "type": DERIVED_FACT,
            "confidence": _cf(d.get("confidence")),
            "evidence": d,
            "provenance": list(d.get("provenance", [])),
        })

    for c in conflicts:
        claims.append({
            "claim": "CONTRADDIZIONE su %s-%s" % (c.get("source", ""), c.get("target", "")),
            "type": CONTRADICTION,
            "confidence": _cf(c.get("confidence")),
            "evidence": c,
            "provenance": list(c.get("provenance", [])),
        })

    claims.sort(key=lambda c: (-_ck(c.get("confidence")), str(c.get("claim", "")), str(c.get("type", ""))))
    return claims


def _statement_for(ev: Evidence) -> str:
    if ev.relation == "describes":
        return str(ev.target) or ev.source
    return "%s %s %s" % (ev.source, ev.relation, ev.target)


def build_claims(
    evidence: List[Evidence],
    derived: Optional[List[Evidence]] = None,
    conflicts: Optional[List[Evidence]] = None,
    paths: Optional[List[Evidence]] = None,
    negation: bool = False,
) -> List[Claim]:
    """Costruzione claim strutturata R12 (mai inventa fatti).

    Ogni claim � formato da statement osservato + confidence dell'evidence.
    I claim derivati sono DERIVED_FACT e conservano la provenance dei padri.
    I conflitti sono claim di tipo CONTRADICTION. Tutto resta ordinato in
    modo deterministico (confidence desc, statement, tipo).
    """
    claims: List[Claim] = []

    for ev in evidence:
        claim_id = "claim:%s" % (ev.claim_id or "")
        claims.append(Claim(
            id=claim_id,
            statement=_statement_for(ev),
            type=CAUSE if str(ev.relation).lower() in _CAUSAL_RELATIONS else FACT,
            confidence=_cf(ev.confidence),
            evidence=[ev.claim_id],
            provenance=list(ev.provenance),
        ))

    for ev in derived or []:
        if not ev or ev.origin == "conflict":
            continue
        claims.append(Claim(
            id="claim:%s" % (ev.claim_id or ""),
            statement=_statement_for(ev),
            type=DERIVED_FACT,
            confidence=_cf(ev.confidence),
            evidence=list(ev.provenance or []),
            provenance=list(ev.provenance or []),
        ))

    for ev in paths or []:
        if not ev or ev.origin != "multihop":
            continue
        claims.append(Claim(
            id="claim:%s" % (ev.claim_id or ""),
            statement=_statement_for(ev),
            type=DERIVED_FACT,
            confidence=_cf(ev.confidence),
            evidence=list(ev.provenance or []),
            provenance=list(ev.provenance or []),
        ))

    for ev in conflicts or []:
        claims.append(Claim(
            id="claim:%s" % (ev.claim_id or ""),
            statement="CONTRADDIZIONE: %s (%s vs %s)" % (
                ev.source, str(ev.target).split(" vs ")[0],
                str(ev.target).split(" vs ")[-1] if " vs " in str(ev.target) else ev.target,
            ),
            type=CONTRADICTION,
            confidence=_cf(ev.confidence),
            evidence=list(ev.provenance or []),
            provenance=list(ev.provenance or []),
        ))

    # La negazione e un vincolo di QUERY, non un fatto: se la query e negata
    # la confidenza dei claim positivi viene abbassata (max-consistenza col
    # fatto osservato: l'evidenza resta quella reale, non la si inventa).
    # Ordine deterministico: confidenza alla granularita' certificata
    # (``_ck``, vedi finding claim_order_wallclock_nondeterminism), poi
    # statement/tipo/id come tie-break stabile.
    claims.sort(key=lambda c: (
        -_ck(c.confidence), str(c.statement), str(c.type), str(c.id)))
    if negation and not any(c.type == CONTRADICTION for c in claims):
        return []
    return claims


def is_unknown(claims: List[Dict]) -> bool:
    return not claims