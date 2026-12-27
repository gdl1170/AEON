"""Inference deterministica — zero-LLM (spec R12-I01/I05).

Applica SOLO regole logiche esplicite sui fatti recuperati (NON genera fatti
nuovi): transitivita (A->B, B->C => A->C), conflitto (contraddizione) e
aggregazione multi-hop. Ogni claim derivato conserva la provenance delle
fonti (A, B, ...): tracciabile claim->evidence->KG. Zero modelli
linguistici/generativi: pura funzione deterministica.

Correttezza R12 (contestualizzata al taxonomo RELATION_TAXONOMY):
- Transitivita SAGGIA: si compone SOLO quando la relazione e marcata
  transitive nel taxonomo E e la STESSA relazione lungo la catena
  (A -R-> B, B -R-> C => A -R-> C). Niente composizione "MISTA invitata"
  (es. A is_a B, B part_of C NON sfora mai un nuovo is_a/part_of).
  Quindi il bug del tipo "Flask is_a Python" non puo ripresentarsi.
- Conflitto secondo semantica KAE: STESSO soggetto + STESSA relazione con
  OGGETTI DIVERSI => CONTRADDIZIONE (es. "Alpha supports X" vs
  "Alpha supports Y"). In piu: evidence_for vs evidence_against sullo
  stesso (source, target) e una contraddizione evidentiale.
- Bounded: max_hops / max_branching / max_inference_steps (R12 §45).
"""

from typing import Dict, List, Optional, Sequence

from .models import (
    MAX_BRANCHING,
    MAX_HOPS,
    MAX_INFERENCE_STEPS,
    Evidence,
)

_TRANSITIVE_RELATIONS = {
    "is_a", "subclass_of", "part_of", "instance_of", "type_of",
}


def _cf(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0


def _transitive_allowed() -> set:
    """Insieme delle relazioni transitive NEL TAXONOMO (non inverse).

    Lettura della sola RELATION_TAXONOMY (SOLO read): si allinea al canonico
    invece di duplicare una lista privata. Fallback: set storico minimo.
    """
    try:
        from core.enhanced_knowledge_graph import RELATION_TAXONOMY

        return {
            rel for rel, info in RELATION_TAXONOMY.items()
            if bool(info.get("transitive"))
        }
    except Exception:  # import non disponibile (test isolati) -> fallback
        return set(_TRANSITIVE_RELATIONS)


def transitive_closure(
    edges: Sequence[Evidence],
    max_hops: int = MAX_HOPS,
    max_steps: int = MAX_INFERENCE_STEPS,
) -> List[Evidence]:
    """Chiusura transitiva SAGGIA (stessa relazione, taxonomo-aware).

    Bounded e cycle-safe: attraversa BFS il grafo delle catene della stessa
    relazione fino a `max_hops`, con un budget globale di step (`max_steps`).
    La confidence di una catena: min(confidenze dei padri) * 0.9 (identico
    al contratto originale); provenance = claim_id dei padri.
    """
    allowed = _transitive_allowed()
    by_src: Dict[str, List[Evidence]] = {}
    for e in edges:
        if not isinstance(e, Evidence):
            continue
        by_src.setdefault(str(getattr(e, "source", "")).lower(), []).append(e)
    derived: List[Evidence] = []
    seen = set()
    budget = max(int(max_steps), 1)

    def _emit(e_src: Evidence, road: List[Evidence]):
        """Estende una catena gia valida (stessa relazione) di un hop."""
        nonlocal budget
        if budget <= 0:
            return
        rel = str(getattr(e_src, "relation", ""))
        if rel not in allowed:
            return
        tail_label = str(getattr(e_src, "target", "")).lower()
        for nxt in by_src.get(tail_label, []):
            if nxt is e_src or any(nxt is p for p in road):
                continue
            if str(getattr(nxt, "relation", "")) != rel:
                continue
            nxt_key = (
                str(getattr(e_src, "source", "")) + "|" + rel + "|"
                + str(getattr(nxt, "target", ""))
            )
            if nxt_key in seen:
                continue
            seen.add(nxt_key)
            budget -= 1
            conf = min(_cf(getattr(e_src, "confidence", 0.0)),
                       _cf(getattr(nxt, "confidence", 0.0))) * 0.9
            parents = [p.claim_id for p in road] + [
                getattr(e_src, "claim_id", ""), getattr(nxt, "claim_id", "")
            ]
            prov = [p for p in parents if p]
            derived.append(Evidence(
                claim_id="derived:" + nxt_key,
                source=getattr(e_src, "source", ""),
                relation=rel,
                target=getattr(nxt, "target", ""),
                confidence=round(conf, 4),
                provenance=prov,
                origin="derived_transitive",
                source_type="knowledge_graph",
            ))
            if len(road) + 2 < int(max_hops):
                # Approfondisci la catena partendo dal nuovo capo.
                _emit(nxt, road + [e_src, nxt])

    for a in sorted(edges, key=lambda e: (str(getattr(e, "claim_id", "")),)):
        if not isinstance(a, Evidence):
            continue
        _emit(a, [])
    return derived


def detect_conflicts(edges: Sequence[Evidence]) -> List[Evidence]:
    """Contraddizioni secondo semantica KAE (noi non inventiamo oggetti).

    Regola 1 — contraddizione logica: stesso (source, relation) con TARGET
    DISTINTI  => claim CONTRADDIZIONE (e.g. "X supports A" vs "X supports B"
    quando A != B, relation support: una fonte non puo supportare due
    conclusioni opposte su un fatto singolo).
    Regola 2 — contraddizione evidentiale: evidence_for vs evidence_against
    sullo stesso (source, target).
    Deterministico: esempi ordinati per coppia (source, relation).
    """
    conflicts: List[Evidence] = []
    by_sr: Dict[tuple, List[Evidence]] = {}
    for e in edges:
        if not isinstance(e, Evidence):
            continue
        key = (str(e.source).lower(), str(e.relation).lower())
        by_sr.setdefault(key, []).append(e)

    for key in sorted(by_sr):
        group = by_sr[key]
        targets = {}
        for e in group:
            targets.setdefault(str(e.target).lower(), []).append(e)
        if len(targets) < 2:
            continue
        tlist = sorted(targets)
        for i in range(len(tlist)):
            for j in range(i + 1, len(tlist)):
                src, rel = key
                pair = (src, rel, tlist[i], tlist[j])
                conflicts.append(Evidence(
                    claim_id="conflict:logical:%s" % ("|".join(pair)),
                    source=src,
                    relation="CONTRADICTION",
                    target="%s vs %s" % (tlist[i], tlist[j]),
                    confidence=round(
                        min(_cf(group[0].confidence),
                            _cf(targets[tlist[j]][0].confidence)), 4),
                    provenance=[
                        targets[tlist[i]][0].claim_id,
                        targets[tlist[j]][0].claim_id,
                    ],
                    origin="conflict",
                    source_type="knowledge_graph",
                ))

    by_st: Dict[tuple, List[Evidence]] = {}
    for e in edges:
        if not isinstance(e, Evidence):
            continue
        if e.relation.lower() not in ("evidence_for", "evidence_against"):
            continue
        key = (str(e.source).lower(), str(e.target).lower())
        by_st.setdefault(key, []).append(e)
    for key in sorted(by_st):
        group = by_st[key]
        rels = {e.relation.lower() for e in group}
        if {"evidence_for", "evidence_against"} <= rels:
            conflicts.append(Evidence(
                claim_id="conflict:evidential:%s|%s" % key,
                source=key[0],
                relation="CONTRADICTION",
                target=key[1],
                confidence=round(min(_cf(e.confidence) for e in group), 4),
                provenance=[e.claim_id for e in sorted(
                    group, key=lambda x: str(x.claim_id))],
                origin="conflict",
                source_type="knowledge_graph",
            ))
    return conflicts


def derive_paths(
    edges: Sequence[Evidence],
    start_entities: Optional[Sequence[str]] = None,
    max_hops: int = MAX_HOPS,
    max_branching: int = MAX_BRANCHING,
) -> List[Evidence]:
    """Catene multi-hop astratte (spec R12 §15: aggregazione).

    Restituisce, come evidence derivate, i PERCORSI a partire dalle entita
    sorgente (o da tutte), esplorati in ordine deterministico
    (adjacency sorted), senza cicli, bounded da max_hops/max_branching.
    Ogni path conserva in provenance la sequenza dei claim_id attraversati.
    """
    neighbor: Dict[str, List[Evidence]] = {}
    for e in edges:
        if not isinstance(e, Evidence):
            continue
        neighbor.setdefault(str(e.source).lower(), []).append(e)
    for key in neighbor:
        neighbor[key].sort(key=lambda e: (
            str(e.claim_id), str(e.relation), str(e.target)))
    starts = [s.lower() for s in (start_entities or [])
              if s and str(s).lower() in neighbor]
    if not starts:
        starts = sorted(neighbor)
    paths: List[Evidence] = []

    def _walk(current: str, road: List[Evidence], visited: set):
        if len(road) >= int(max_hops):
            return
        for e in neighbor.get(current, [])[: int(max_branching)]:
            nxt = str(e.target).lower()
            if nxt in visited:
                continue
            visited.add(nxt)
            nxt_road = road + [e]
            # Emetti SOLO percorsi con almeno DUE edge: un path di un solo
            # edge e gia l'evidence diretta (niente duplicati nel claim set).
            if len(nxt_road) >= 2:
                claim_key = "|".join(
                    [str(getattr(x, "source", "")).lower() for x in nxt_road]
                    + [str(getattr(e, "target", "")).lower()]
                )
                conf = min(_cf(getattr(x, "confidence", 0.0)) for x in nxt_road)
                paths.append(Evidence(
                    claim_id="multihop:%s" % claim_key,
                    source=nxt_road[0].source if nxt_road else current,
                    relation=nxt_road[0].relation if nxt_road else "chain",
                    target=e.target,
                    confidence=conf * 0.9,
                    provenance=[x.claim_id for x in nxt_road],
                    origin="multihop",
                    source_type="knowledge_graph",
                ))
            _walk(nxt, nxt_road, set(visited))
            visited.discard(nxt)

    for start in sorted(starts):
        _walk(start, [], {start})
    return paths


def infer(
    edges: Sequence[Evidence],
    start_entities: Optional[Sequence[str]] = None,
    max_hops: int = MAX_HOPS,
    max_branching: int = MAX_BRANCHING,
    max_steps: int = MAX_INFERENCE_STEPS,
) -> Dict[str, List[Evidence]]:
    """Pipeline inferenziale completa: derive + conflicts, deterministico.

    Ritorna {derived, conflicts, paths} cosi il caller distingue i ruoli
    senza dover re-ispezionare l'origine degli evidence.
    """
    derived = transitive_closure(edges, max_hops=max_hops, max_steps=max_steps)
    conflicts = detect_conflicts(edges)
    paths = derive_paths(
        edges,
        start_entities=start_entities,
        max_hops=max_hops,
        max_branching=max_branching,
    )
    return {
        "derived": derived,
        "conflicts": conflicts,
        "paths": paths,
    }