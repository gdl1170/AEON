"""Confidence multidimensionale — determinismo byte, zero-LLM (spec R12).

Due livelli, entrambi solo da misure reali della pipeline (mai inventati):

1. `breakdown` / `composite` (5 dimensioni) — il vocabolario gia esposto da
   /ask in confidence_breakdown (semantic / validation / evidence /
   acquisition / consolidation). Usato come view di coerenza interna.

2. `nine_signal_breakdown` / `composite_nine` (spec R12 §31) — riusa la
   FORMALIZZAZIONE ESISTENTE della confidence risposta: la media geometrica
   pesata di `core.cognitive.confidence_engine.ConfidenceEngine` sui segnali
   canonici (voce _geometric_combine, pesi DEFAULT_WEIGHTS). I segnali che
   questa pipeline diagnostica produce realmente sono calcolati; quelli che
   appartengono al router (neuroni, memoria episodica, novelty) sono `None`
   = esclusi dal prodotto (non zero/azzerati, per non collassare la media).
   E la stessa matematica del codebase, NON una formula arbitraria.
"""

from typing import Any, Dict, List, Optional

from .models import Claim, Evidence

DEFAULT_DIMS = (
    "semantic",
    "validation",
    "evidence",
    "acquisition",
    "consolidation",
)

# Segnali canonici della confidence risposta (ConfidenceEngine.DEFAULT_WEIGHTS):
# semantic_similarity 0.20, retrieval_quality 0.18, source_count 0.08,
# source_quality 0.12, neuron_agreement 0.10, memory_strength 0.08,
# novelty_factor 0.04, context_coverage 0.08, kg_evidence 0.12.
CANONICAL_9_SIGNALS = (
    "semantic_similarity",
    "retrieval_quality",
    "source_count",
    "source_quality",
    "neuron_agreement",
    "memory_strength",
    "novelty_factor",
    "context_coverage",
    "kg_evidence",
)

# Segnali del router che questa pipeline diagnostica NON produce (niente
# embedding/neuroni/memoria episodica qui): esclusi, mai azzerati.
ROUTER_ONLY_SIGNALS = ("neuron_agreement", "memory_strength", "novelty_factor")


def _cf(v) -> float:
    if isinstance(v, (int, float)):
        return float(max(0.0, min(1.0, v)))
    return 0.0


def _clip01(v) -> float:
    return max(0.0, min(1.0, float(v)))


def breakdown(
    claims: List[Dict],
    evidence: List[Dict],
    derived: List[Dict],
) -> Dict[str, float]:
    ev = _cf(max([c.get("confidence", 0.0) for c in evidence], default=0.0))
    sem = _cf(max([c.get("confidence", 0.0) for c in claims], default=0.0))
    val = _cf(max(
        [c.get("confidence", 0.0) for c in claims if c.get("type") != "DERIVED_FACT"],
        default=ev,
    ))
    acq = _cf(max([c.get("confidence", 0.0) for c in derived], default=ev))
    con = _cf(sum(_cf(c.get("confidence")) for c in claims) / max(1, len(claims)))
    raw = {
        "semantic": sem,
        "validation": val,
        "evidence": ev,
        "acquisition": acq,
        "consolidation": con,
    }
    return {k: round(v, 4) for k, v in raw.items()}


def composite(
    breakdown: Dict[str, float],
    weights: Dict[str, float] = None,
) -> float:
    w = weights or {
        "semantic": 0.30,
        "validation": 0.20,
        "evidence": 0.25,
        "acquisition": 0.15,
        "consolidation": 0.10,
    }
    total = sum(_cf(w.get(k)) for k in DEFAULT_DIMS)
    if total <= 0:
        total = 1.0
    return round(
        sum(_cf(breakdown.get(k)) * _cf(w.get(k)) for k in DEFAULT_DIMS) / total,
        4,
    )


def breakdown_claims(
    claims: List[Claim],
    evidence: List[Evidence],
    derived: List[Evidence],
) -> Dict[str, float]:
    """Breakdown strutturato R12 sugli oggetti Claim/Evidence (5 dimi canoniche).

    Stesso vocabolario esposto da /ask (confidence_breakdown): ogni valore
    deriva da misure REALI della pipeline, mai inventato:
    - semantic:      max confidence dei claim (adesione della risposta);
    - validation:    max confidence dei claim non-derivati (fatti verificati);
    - evidence:      max confidence delle evidenze assemblate;
    - acquisition:   max confidence predelle derivazioni (catene);
    - consolidation: media delle confidence dei claim (coerenza interna).
    """
    sem = _cf(max([c.confidence for c in claims], default=0.0))
    val = _cf(max(
        [c.confidence for c in claims if c.type != "DERIVED_FACT"],
        default=sem,
    ))
    ev = _cf(max([e.confidence for e in evidence], default=0.0))
    acq = _cf(max([e.confidence for e in derived], default=ev))
    con = _cf(sum(_cf(c.confidence) for c in claims) / max(1, len(claims)))
    raw = {
        "semantic": sem,
        "validation": val,
        "evidence": ev,
        "acquisition": acq,
        "consolidation": con,
    }
    return {k: round(v, 4) for k, v in raw.items()}


def composite_geo(
    breakdown: Dict[str, float],
    weights: Dict[str, float] = None,
) -> float:
    """Media geometrica pesata delle 5 dimensioni (spec R12 §31).

    Complemento del composite lineare: prodotto potenziale dei valori
    pesati, radice n-esima (n = norma L1 dei pesi). E deterministica e
    deriva solo da misure reali.
    """
    w = weights or {
        "semantic": 0.30,
        "validation": 0.20,
        "evidence": 0.25,
        "acquisition": 0.15,
        "consolidation": 0.10,
    }
    values = [_cf(breakdown.get(k)) for k in DEFAULT_DIMS]
    if not values or any(v == 0.0 for v in values):
        return round(0.0, 4)
    total = sum(_cf(w.get(k)) for k in DEFAULT_DIMS)
    if total <= 0:
        total = 1.0
    prod = 1.0
    for k in DEFAULT_DIMS:
        prod *= (_cf(breakdown.get(k))) ** (_cf(w.get(k)) / total)
    return round(prod, 4)


def _is_verified_evidence(e: Evidence) -> bool:
    """Evidence canonica consolidata (fonte diretta nel KG, non derivata)."""
    return getattr(e, "origin", "") in ("kg_edge", "kg_claim", "kg_node")


def _mean(seq) -> float:
    vals = [v for v in seq if v is not None]
    if not vals:
        return 0.0
    return sum(vals) / len(vals)


def nine_signal_breakdown(
    claims: List[Claim],
    evidence: List[Evidence],
    derived: List[Evidence],
    resolved_entities: Optional[List[str]],
    grounding: float,
) -> Dict[str, Optional[float]]:
    """Breakdown canonico su 9 segnali (spec R12 §31), misure reali.

    Ritorna le 9 chiavi canoniche di ConfidenceEngine.DEFAULT_WEIGHTS; i
    segnali che questa pipeline non produce sono `None` (esclusi dal
    composite, mai azzerati). `reasoning_depth` e informativo (non e una
    chiave pesata nel codebase).
    """
    g = _cf(grounding)
    n = len(evidence)
    verified_claim_count = sum(
        1 for c in claims if getattr(c, "verification", "UNVERIFIED") == "VERIFIED"
    )
    total_claims = max(1, len(claims))

    if n == 0:
        ret_q = 0.0
        src_count = 0.0
        src_quality = 0.0
    else:
        avg_conf = _mean([_cf(e.confidence) for e in evidence])
        verified_ratio = len([e for e in evidence if _is_verified_evidence(e)]) / n
        count_score = min(n / 5.0, 1.0)
        ret_q = _clip01(count_score * 0.3 + avg_conf * 0.4 + verified_ratio * 0.3)
        src_count = 1.0 if n >= 10 else _clip01(0.1 + 0.09 * n)
        weights_sum = sum(max(0.0, min(1.0, _cf(e.weight))) for e in evidence)
        access = (weights_sum / n) if weights_sum > 0 else 0.5
        src_quality = _clip01(_mean([
            _clip01(_cf(e.confidence) * 0.5
                    + (1.0 if _is_verified_evidence(e) else 0.0) * 0.3
                    + access * 0.2)
            for e in evidence
        ]))

    # semantic_similarity non-embedding: adesione delle risposte alle
    # evidenze (la risposta e simmetrica al claim supportato).
    sem_sim = _clip01(verified_claim_count / total_claims)

    # kg_evidence (spec canonica): risoluzione entita + claim verificati.
    resolved = [r for r in (resolved_entities or []) if r]
    covered = 0
    for r in resolved:
        rl = str(r).lower()
        if any(
            str(getattr(e, "source", "")).lower() == rl
            or str(getattr(e, "target", "")).lower() == rl
            for e in evidence
        ):
            covered += 1
    resolution = covered / max(1, len(resolved)) if resolved else 0.0
    verified_claim_ratio = verified_claim_count / total_claims
    kg_ev = _clip01(resolution * 0.4 + verified_claim_ratio * 0.6)

    # context_coverage: quanta parte del contenuto emesso e supportato.
    ctx = _clip01(verified_claim_ratio)

    reasoning_depth = _clip01(min(1.0, max(0.0, len(derived)) / 3.0))

    raw: Dict[str, Optional[float]] = {
        "semantic_similarity": round(sem_sim, 4),
        "retrieval_quality": round(ret_q, 4),
        "source_count": round(src_count, 4),
        "source_quality": round(src_quality, 4),
        "neuron_agreement": None,
        "memory_strength": None,
        "novelty_factor": None,
        "context_coverage": round(ctx, 4),
        "kg_evidence": round(kg_ev, 4),
        "reasoning_depth": round(reasoning_depth, 4),
    }
    return raw


def _canonical_engine():
    """Riusa la matematica canonica (ConfidenceEngine), mai una copia arbitraria.

    Fallback: se il modulo canonico non e importabile in un ambiente isolato,
    usa un mirror documentato della stessa formula (media geometrica pesata
    con clamp a 0.01, pesi rinormalizzati sui soli segnali presenti).
    """
    try:
        from core.cognitive.confidence_engine import ConfidenceEngine
        return ConfidenceEngine()
    except Exception:  # pragma: no cover - fallback ambient-only
        return None


def _geo_mirror(measured: Dict[str, float], weights: Dict[str, float]) -> float:
    """Mirror documentato di _geometric_combine (solo se manca il canonico)."""
    import math
    log_product = 0.0
    weight_sum = 0.0
    for factor, score in measured.items():
        w = weights.get(factor, 0.0)
        if w <= 0:
            continue
        clamped = max(score, 0.01)
        log_product += w * math.log(clamped)
        weight_sum += w
    if weight_sum <= 0:
        return 0.0
    return math.exp(log_product / weight_sum)


def composite_nine(breakdown9: Dict[str, Optional[float]]) -> float:
    """Media geometrica pesata canonica sui segnali MISURATI (spec R12 §31).

    I segnali a `None` (router-only) sono esclusi; i pesi canonici vengono
    rinormalizzati automaticamente da `_geometric_combine` (divisione per la
    somma dei pesi dei segnali presenti). Nessuna formula arbitraria.
    """
    measured = {
        k: v for k, v in (breakdown9 or {}).items()
        if k in CANONICAL_9_SIGNALS and v is not None
    }
    if not measured:
        return round(0.0, 4)
    engine = _canonical_engine()
    if engine is not None:
        score = engine._geometric_combine(measured)
    else:  # pragma: no cover - fallback ambient-only
        try:
            from core.cognitive.confidence_engine import ConfidenceEngine as _CE
            weights = dict(_CE.DEFAULT_WEIGHTS)
        except Exception:
            weights = {k: 0.12 for k in measured}
        score = _geo_mirror(measured, weights)
    return round(float(_clip01(score)), 4)
