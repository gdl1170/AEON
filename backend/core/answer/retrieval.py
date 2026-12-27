"""Retrieval deterministico — zero-LLM (spec R12-I01/I03).

Recupera SOLO claim/edge/fatti dal KG la cui confidence >= soglia minima.
Mai inventa: l'evidence e SOLO cio che il KG fornisce. Risolve la
provenance (claim -> edge -> KG) in modo byte-deterministico.
Se non c'è evidenza sufficiente -> lista vuota -> abstention a valle.

Due ingressi:
- retrieve(): API storica su struct pre-serializzate (dict edges/claims),
  mantenuta per back-compat.
- retrieve_from_kg(): ingresso R12 su istanza EnhancedKnowledgeGraph SOLO
  read (nessuna mutazione: solo get_node/find_node/get_edges in lettura).
"""

import hashlib
from typing import Dict, List, Optional

# Consentito dal contratto R12: questo package legge il KG (SOLO read).
# Import locale (dentro la funzione) per mantenere l'import del modulo
# leggero e senza side-effetti (gate R12-I02).
from .models import Evidence


def _to_float(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0


def _canon_str(value) -> str:
    """Normalizzazione canonica per etichette/relazioni (ordine stabile)."""
    return " ".join(str(value).lower().strip().split())


def _canon_num(value) -> str:
    """Serializzazione canonica di un numero (nessun artefatto float)."""
    f = float(value)
    if f == int(f) and abs(f) < 1e15:
        return "%d" % int(f)
    return ("%.6f" % f).rstrip("0").rstrip(".")


def _sha8(*parts) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:8]


def _min_confidence() -> float:
    return 0.5


def _sort_key(e: Dict) -> tuple:
    return (
        _to_float(e.get("confidence")),
        str(e.get("claim_id", "")),
        str(e.get("source", "")),
        str(e.get("target", "")),
        str(e.get("relation", "")),
    )


def retrieve(
    entities: List[str],
    kg_edges: Optional[List[Dict]] = None,
    kg_claims: Optional[List[Dict]] = None,
) -> List[Dict]:
    if not entities:
        return []
    ents = {e.lower().strip() for e in entities if e}
    thresh = _min_confidence()
    out = []
    for e in kg_edges or []:
        if not isinstance(e, dict):
            continue
        if _to_float(e.get("confidence")) < thresh:
            continue
        src = str(e.get("source", "")).lower().strip()
        dst = str(e.get("target", "")).lower().strip()
        if src in ents or dst in ents:
            out.append({
                "claim_id": str(e.get("id", "")),
                "source": str(e.get("source", "")),
                "relation": str(e.get("relation", "")),
                "target": str(e.get("target", "")),
                "confidence": _to_float(e.get("confidence")),
                "provenance": [str(x) for x in (e.get("kg", []) or [])],
                "origin": "kg_edge",
            })
    for c in kg_claims or []:
        if not isinstance(c, dict):
            continue
        if _to_float(c.get("confidence")) < thresh:
            continue
        text = str(c.get("claim", c.get("text", ""))).lower().strip()
        if any(en and en in text for en in ents):
            out.append({
                "claim_id": str(c.get("id", "")),
                "source": str(c.get("subject", "")),
                "relation": str(c.get("predicate", c.get("relation", ""))),
                "target": str(c.get("object", "")),
                "confidence": _to_float(c.get("confidence")),
                "provenance": [str(x) for x in (c.get("provenance", []) or [])],
                "origin": "kg_claim",
            })
    out.sort(key=_sort_key, reverse=True)
    return out


def _node_evidence(
    kg,
    node,
    thresh: float,
    include_obsolete: bool,
) -> List[Evidence]:
    """Fatti/descrizioni del nodo risolto (evidence "kg_node").

    Emessi SOLO contenuto reale del KG: node.description e node.facts con
    kind in ("fact", "inference"). Mai testo inventato.
    """
    ev = []
    seen = set()
    facts = []
    desc = (node.description or "").strip()
    if desc:
        facts.append(desc)
    for fact in node.get_facts("fact") + node.get_facts("inference"):
        content = (getattr(fact, "content", "") or "").strip()
        if content:
            facts.append(content)
    conf = _to_float(getattr(node, "confidence", 0.5))
    if conf >= thresh:
        canon = _canon_str(getattr(node, "canonical_id", None) or node.label)
        for i, content in enumerate(sorted(facts, key=lambda c: _canon_str(c))):
            cid = "node:%s:%d" % (_sha8(canon), i)
            if cid in seen:
                continue
            seen.add(cid)
            provenance = []
            for evid in getattr(node, "evidence_ids", None) or []:
                if evid:
                    provenance.append(str(evid))
            for src in getattr(node, "sources", None) or []:
                if src and str(src).strip():
                    provenance.append(str(src))
            if not provenance:
                provenance.append(str(node.canonical_id or _canon_str(node.label)))
            ev.append(Evidence(
                claim_id=cid,
                source=node.label,
                relation="describes",
                target=content[:220],
                confidence=round(conf, 4),
                provenance=provenance,
                origin="kg_node",
                source_type="knowledge_graph",
                canonical_source=str(node.canonical_id or _canon_str(node.label)),
            ))
    return ev


def retrieve_from_kg(
    kg,
    entities: Optional[List[str]] = None,
    relations: Optional[List[str]] = None,
    min_confidence: float = 0.5,
    include_node_facts: bool = True,
    include_obsolete: bool = False,
) -> List[Evidence]:
    """Retrieval read-only da un EnhancedKnowledgeGraph (spec R12 §10).

    - Risolve le entita (find_node: label/alias/canonical, mai merge);
    - per ogni nodo risolto legge gli edge incidenti da entrambe le estremita
      (source o target), SOLO relazione attesa se fornita;
    - se richiesto (intento factual/definizione), include i fatti del nodo;
    - era obsoleta (edge.obsolete) esclusa salvo richiesta temporale storica;
    - ordine byte-deterministico: confidence desc, poi claim_id/source/...
    """
    entities = entities or []
    relations = set(r.lower().strip() for r in relations or [] if r)
    if not entities:
        return []
    thresh = _min_confidence() if min_confidence is None else min_confidence
    found = {}
    for ent in entities:
        node = kg.find_node(ent) if kg is not None else None
        if node is None:
            continue
        key = str(node.id)
        if key not in found:
            found[key] = node
    out: List[Evidence] = []
    seen_eids = set()
    if kg is not None:
        for node in sorted(found.values(), key=lambda n: str(n.id)):
            for e in kg.get_edges(node.id):
                eid = str(getattr(e, "id", ""))
                if eid in seen_eids:
                    continue
                seen_eids.add(eid)
                rel = str(getattr(e, "relation_type", "")).lower().strip()
                if relations and rel not in relations:
                    continue
                if getattr(e, "obsolete", False) and not include_obsolete:
                    continue
                conf = _to_float(getattr(e, "confidence", 0.5))
                if conf < thresh:
                    continue
                src_node = kg.nodes.get(getattr(e, "source_id", ""))
                dst_node = kg.nodes.get(getattr(e, "target_id", ""))
                src_label = src_node.label if src_node else str(getattr(e, "source_id", ""))
                dst_label = dst_node.label if dst_node else str(getattr(e, "target_id", ""))
                canonical_src = str(src_node.canonical_id) if src_node else _canon_str(src_label)
                canonical_dst = str(dst_node.canonical_id) if dst_node else _canon_str(dst_label)
                weight = _to_float(getattr(e, "weight", 0.0))
                cid = _sha8(
                    canonical_src, _canon_str(rel), canonical_dst,
                    _canon_num(conf), _canon_num(weight),
                )
                provenance = []
                for evid in getattr(e, "evidence", None) or []:
                    if evid:
                        provenance.append(str(evid))
                if not provenance:
                    provenance.append(cid)
                out.append(Evidence(
                    claim_id=cid,
                    source=src_label,
                    relation=rel,
                    target=dst_label,
                    confidence=conf,
                    provenance=provenance,
                    origin="kg_edge",
                    weight=weight,
                    category=str(getattr(e, "category", "")),
                    source_type="knowledge_graph",
                    canonical_source=canonical_src,
                    timestamp=getattr(e, "created_at", None),
                    obsolete=bool(getattr(e, "obsolete", False)),
                ))
            if include_node_facts:
                out.extend(_node_evidence(kg, node, thresh, include_obsolete))
    out.sort(key=lambda ev: (
        -_to_float(ev.confidence),
        str(ev.claim_id),
        str(ev.source),
        str(ev.relation),
        str(ev.target),
    ))
    return out