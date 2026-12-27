"""Cognitive evolution graph — real SOURCE → CANDIDATE → CONCEPT → RELATION
→ INFERENCE model derived exclusively from the live AEON state.

No mock data. Every node/edge is produced from the actual runtime:
    * Source Continuum   → SOURCE + CHUNK nodes, segment lifecycle states
    * Candidate store    → CANDIDATE nodes (with provenance to their source)
    * Knowledge Graph    → CONCEPT nodes + RELATION edges (candidate linked
                           via the ``validated:<candidate_id>`` rule)
    * Reasoning Memory   → INFERENCE nodes

Lineage is resolved by walking the real IDs backward to the original source.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set

NODE_SOURCE = "SOURCE"
NODE_CHUNK = "CHUNK"
NODE_CANDIDATE = "CANDIDATE"
NODE_CONCEPT = "CONCEPT"
NODE_INFERENCE = "INFERENCE"
NODE_RELATION = "RELATION"
NODE_REPROCESSING = "REPROCESSING"

EDGE_SEGMENTS = "SEGMENTS"
EDGE_YIELDS = "YIELDS"
EDGE_GROUNDS = "GROUNDS"
EDGE_RELATION = "RELATION"
EDGE_INFERS = "INFERS"

CANDIDATE_STATES = {"validated", "rejected", "conflicting", "pending"}


def _norm(s: Any) -> str:
    return "".join(ch.lower() for ch in str(s or "") if ch.isalnum())


def _conf(v: Any) -> float:
    try:
        c = float(v)
    except (TypeError, ValueError):
        return 0.0
    return round(max(0.0, min(1.0, c)), 3)


def _node_id(type_: str, entity_id: str) -> str:
    return f"{type_.lower()}:{entity_id}"


class CognitiveGraphBuilder:
    """Builds the canonical graph model from the live AEON state."""

    def __init__(
        self,
        continuum: Any,
        acquisition: Any,
        reasoning_memory: Any = None,
        source_filter: Optional[str] = None,
    ) -> None:
        self.continuum = continuum
        self.acquisition = acquisition
        self.reasoning_memory = reasoning_memory
        self.source_filter = source_filter or ""
        self.nodes: List[Dict[str, Any]] = []
        self.edges: List[Dict[str, Any]] = []
        self._node_seen: Set[str] = set()
        self._edge_seen: Set[str] = set()

    # ── helpers ──────────────────────────────────────────────────────────

    def _candidate_store(self):
        if self.acquisition is None:
            return None
        return getattr(self.acquisition, "candidates", None)

    def _kg(self):
        if self.acquisition is None:
            return None
        return getattr(self.acquisition, "_kg", None)

    def _add_node(self, node: Dict[str, Any]) -> None:
        key = node.get("id", "")
        if key in self._node_seen:
            return
        self._node_seen.add(key)
        self.nodes.append(node)

    def _add_edge(self, edge: Dict[str, Any]) -> None:
        key = edge.get("id", "")
        if key in self._edge_seen:
            return
        self._edge_seen.add(key)
        self.edges.append(edge)

    def _source_label_index(self) -> Dict[str, str]:
        """Map continuum source_str (``type:origin``) → source_id."""
        index: Dict[str, str] = {}
        recs = getattr(self.continuum, "_sources", {}) or {}
        for sid, rec in recs.items():
            origin = str(getattr(rec, "origin", "") or "")
            stype = str(getattr(rec, "source_type", "") or "document")
            index[_norm(f"{stype}:{origin}")] = sid
            index[_norm(origin)] = sid
            index[sid] = sid
        return index

    def _candidate_to_edges(self) -> Dict[str, List[Any]]:
        """Candidate id → KG edges validated with that candidate."""
        out: Dict[str, List[Any]] = {}
        kg = self._kg()
        if kg is None:
            return out
        for edge in list(getattr(kg, "edges", []) or []):
            for rule in list(getattr(edge, "rules", []) or []):
                rule = str(rule)
                if rule.startswith("validated:"):
                    out.setdefault(rule[len("validated:"):], []).append(edge)
        return out

    def _resolve_source_id(self, candidate: Any, label_index: Dict[str, str]) -> str:
        """Real source_id for a candidate: from provenance when propagated,
        else by matching the provenance/source label against the continuum."""
        if candidate is not None:
            prov = getattr(candidate, "provenance", None) or []
            if prov:
                try:
                    sid = str(getattr(prov[0], "source_id", "") or "")
                except Exception:
                    sid = ""
                if sid:
                    return sid
        src_label = str(getattr(candidate, "source", "") or "") if candidate else ""
        return label_index.get(_norm(src_label), "") or ""

    # ── builders ─────────────────────────────────────────────────────────

    def _build_sources(self, label_index: Dict[str, str]) -> None:
        recs = getattr(self.continuum, "_sources", {}) or {}
        for sid, rec in recs.items():
            if self.source_filter and sid != self.source_filter:
                continue
            origin = str(getattr(rec, "origin", "") or "")
            stype = str(getattr(rec, "source_type", "") or "document")
            lifecycle = str(getattr(rec, "lifecycle", "") or "")
            self._add_node({
                "id": _node_id(NODE_SOURCE, sid),
                "type": NODE_SOURCE,
                "label": origin or sid,
                "sourceId": sid,
                "entityId": sid,
                "lifecycleState": lifecycle,
                "confidence": _conf(getattr(rec, "confidence", 0.0)),
                "timestamp": float(getattr(rec, "acquisition_timestamp", time.time()) or time.time()),
                "provenance": {"source_type": stype, "origin": origin,
                               "reprocess_count": getattr(rec, "reprocess_count", 0),
                               "revisit_count": getattr(rec, "revisit_count", 0)},
                "metadata": {"status": getattr(rec, "status", ""),
                             "total_units": getattr(rec, "total_units", 0),
                             "processed_units": getattr(rec, "processed_units", 0)},
            })
            for unit in list(getattr(rec, "units", []) or []):
                seg_id = getattr(unit, "segment_id", None) or f"seg_{getattr(unit, 'index', 0)}"
                self._add_node({
                    "id": _node_id(NODE_CHUNK, f"{sid}:{seg_id}"),
                    "type": NODE_CHUNK,
                    "label": seg_id,
                    "sourceId": sid,
                    "entityId": seg_id,
                    "lifecycleState": str(getattr(unit, "state", "") or ""),
                    "confidence": _conf(getattr(unit, "confidence", 0.0)),
                    "timestamp": float(getattr(unit, "last_processed_at", time.time()) or time.time()),
                    "provenance": {"source": sid, "region": getattr(unit, "index", 0),
                                   "revisit_count": getattr(unit, "revisit_count", 0)},
                    "metadata": {"text": str(getattr(unit, "text", ""))[:160],
                                 "candidates": list(getattr(unit, "candidates", []) or [])},
                })
                self._add_edge({
                    "id": f"{NODE_SOURCE}:{sid}:{seg_id}",
                    "source": _node_id(NODE_SOURCE, sid),
                    "target": _node_id(NODE_CHUNK, f"{sid}:{seg_id}"),
                    "type": EDGE_SEGMENTS,
                    "weight": 1.0,
                    "confidence": _conf(getattr(unit, "confidence", 0.0)),
                    "provenance": {"source_id": sid},
                    "timestamp": float(getattr(unit, "last_processed_at", time.time()) or time.time()),
                })
                for cid in list(getattr(unit, "candidates", []) or []):
                    self._add_edge({
                        "id": f"CHUNK:{sid}:{seg_id}:{cid}",
                        "source": _node_id(NODE_CHUNK, f"{sid}:{seg_id}"),
                        "target": _node_id(NODE_CANDIDATE, cid),
                        "type": EDGE_YIELDS,
                        "weight": 1.0,
                        "confidence": 1.0,
                        "provenance": {"source_id": sid},
                        "timestamp": float(getattr(unit, "last_processed_at", time.time()) or time.time()),
                    })

    def _build_candidates_and_concepts(self, label_index: Dict[str, str]) -> None:
        store = self._candidate_store()
        cand_to_edges = self._candidate_to_edges()
        kg = self._kg()
        cands = list(store.all()) if store is not None else []

        # synthetic SOURCE nodes for provenance labels not registered in the
        # continuum (real provenance strings, never fabricated data).
        synthetic_sources: Dict[str, str] = {}
        for cand in cands:
            sid = self._resolve_source_id(cand, label_index)
            if sid:
                continue
            src_label = str(getattr(cand, "source", "") or "")
            if not src_label:
                continue
            key = _norm(src_label)
            if key in label_index:
                continue
            synthetic_sources.setdefault(src_label, src_label)
        for label in synthetic_sources:
            if self.source_filter:
                continue
            self._add_node({
                "id": _node_id(NODE_SOURCE, f"prov:{_norm(label)[:16]}"),
                "type": NODE_SOURCE,
                "label": label,
                "sourceId": "",
                "entityId": f"prov:{_norm(label)[:16]}",
                "lifecycleState": "registered:false",
                "confidence": 1.0,
                "timestamp": time.time(),
                "provenance": {"source": label, "registered": False},
                "metadata": {"registered": False},
            })

        for cand in cands:
            cid = str(getattr(cand, "id", "") or "")
            if not cid:
                continue
            state = str(getattr(cand, "state", "") or "pending")
            sid = self._resolve_source_id(cand, label_index)
            if self.source_filter and sid != self.source_filter:
                # a candidate only belongs to a filtered source through its
                # continuum units; synthetic/unlinked candidates are skipped.
                continue
            label = "%s %s %s" % (
                str(getattr(cand, "subject", "") or ""),
                str(getattr(cand, "predicate", "") or ""),
                str(getattr(cand, "object", "") or ""),
            )
            cand_node_id = _node_id(NODE_CANDIDATE, cid)
            self._add_node({
                "id": cand_node_id,
                "type": NODE_CANDIDATE,
                "label": label[:120],
                "sourceId": sid,
                "entityId": cid,
                "lifecycleState": state if state in CANDIDATE_STATES else "pending",
                "confidence": _conf(getattr(cand, "confidence", 0.0)),
                "timestamp": float(getattr(cand, "created_at", time.time()) or time.time()),
                "provenance": [p.to_dict() if hasattr(p, "to_dict") else dict(p)
                               for p in (getattr(cand, "provenance", None) or [])],
                "metadata": {"subject": getattr(cand, "subject", ""),
                             "predicate": getattr(cand, "predicate", ""),
                             "object": getattr(cand, "object", ""),
                             "evidence": list(getattr(cand, "evidence", []) or [])[:5]},
            })
            src_node_id = None
            if sid:
                src_node_id = _node_id(NODE_SOURCE, sid)
            else:
                src_label = str(getattr(cand, "source", "") or "")
                if src_label:
                    src_node_id = _node_id(NODE_SOURCE, f"prov:{_norm(src_label)[:16]}")
            if src_node_id:
                self._add_edge({
                    "id": f"SRC:{cid}:{src_node_id}",
                    "source": src_node_id,
                    "target": cand_node_id,
                    "type": EDGE_YIELDS,
                    "weight": 0.9,
                    "confidence": _conf(getattr(cand, "confidence", 0.0)),
                    "provenance": {"candidate_id": cid},
                    "timestamp": float(getattr(cand, "created_at", time.time()) or time.time()),
                })
            # candidate → concepts through the validating edges
            for edge in cand_to_edges.get(cid, []):
                s_nid = str(getattr(edge, "source_id", "") or "")
                t_nid = str(getattr(edge, "target_id", "") or "")
                if not s_nid or not t_nid:
                    continue
                if self.source_filter and sid != self.source_filter:
                    continue
                s_label = self._kg_label(kg, s_nid)
                t_label = self._kg_label(kg, t_nid)
                if not s_label and not t_label:
                    continue
                rel_id = _node_id(NODE_RELATION, str(getattr(edge, "id", "") or ""))
                rel_label = "%s -%s- %s" % (
                    s_label or s_nid,
                    str(getattr(edge, "relation_type", "") or "") or
                    str(getattr(edge, "predicate", "") or "") or "?",
                    t_label or t_nid,
                )
                self._add_node({
                    "id": rel_id,
                    "type": NODE_RELATION,
                    "label": rel_label[:140],
                    "sourceId": sid,
                    "entityId": str(getattr(edge, "id", "") or ""),
                    "lifecycleState": "created",
                    "confidence": _conf(getattr(edge, "confidence", 0.0)),
                    "timestamp": float(getattr(edge, "created_at", time.time()) or time.time()),
                    "provenance": {"edge_id": getattr(edge, "id", ""),
                                   "candidate_id": cid, "source_id": sid or ""},
                    "metadata": {"subject": s_label or s_nid,
                                 "predicate": getattr(edge, "relation_type", "") or "",
                                 "object": t_label or t_nid,
                                 "rules": list(getattr(edge, "rules", []) or [])},
                })
                self._add_edge({
                    "id": f"GROUNDS:{cid}:{rel_id}",
                    "source": cand_node_id,
                    "target": rel_id,
                    "type": EDGE_GROUNDS,
                    "weight": _conf(getattr(edge, "weight", 0.0)),
                    "confidence": _conf(getattr(edge, "confidence", 0.0)),
                    "provenance": {"candidate_id": cid, "source_id": sid or ""},
                    "timestamp": float(getattr(edge, "created_at", time.time()) or time.time()),
                })
                if s_nid in (kg.nodes or {}):
                    self._add_node({
                        "id": _node_id(NODE_CONCEPT, s_nid),
                        "type": NODE_CONCEPT,
                        "label": s_label or s_nid,
                        "sourceId": sid,
                        "entityId": s_nid,
                        "lifecycleState": "consolidated" if _conf(
                            getattr(kg.nodes[s_nid], "consolidation_score", 0.0)) > 0 else "concept",
                        "confidence": _conf(getattr(kg.nodes[s_nid], "confidence", 0.0)),
                        "timestamp": float(getattr(kg.nodes[s_nid], "created_at", time.time()) or time.time()),
                        "provenance": {"source": getattr(kg.nodes[s_nid], "source", ""),
                                       "sources": list(getattr(kg.nodes[s_nid], "sources", []) or [])},
                        "metadata": {"facts": len(getattr(kg.nodes[s_nid], "facts", []) or []),
                                     "consolidation_score": _conf(
                                         getattr(kg.nodes[s_nid], "consolidation_score", 0.0)),
                                     "conversation_uses": getattr(
                                         kg.nodes[s_nid], "conversation_uses", 0),
                                     "access_count": getattr(kg.nodes[s_nid], "access_count", 0)},
                    })
                    self._add_edge({
                        "id": f"REL:{rel_id}:{s_nid}",
                        "source": rel_id,
                        "target": _node_id(NODE_CONCEPT, s_nid),
                        "type": EDGE_RELATION,
                        "weight": _conf(getattr(edge, "weight", 0.0)),
                        "confidence": _conf(getattr(edge, "confidence", 0.0)),
                        "provenance": {"edge_id": getattr(edge, "id", "")},
                        "timestamp": float(getattr(edge, "created_at", time.time()) or time.time()),
                    })
                if t_nid in (kg.nodes or {}):
                    self._add_node({
                        "id": _node_id(NODE_CONCEPT, t_nid),
                        "type": NODE_CONCEPT,
                        "label": t_label or t_nid,
                        "sourceId": sid,
                        "entityId": t_nid,
                        "lifecycleState": "consolidated" if _conf(
                            getattr(kg.nodes[t_nid], "consolidation_score", 0.0)) > 0 else "concept",
                        "confidence": _conf(getattr(kg.nodes[t_nid], "confidence", 0.0)),
                        "timestamp": float(getattr(kg.nodes[t_nid], "created_at", time.time()) or time.time()),
                        "provenance": {"source": getattr(kg.nodes[t_nid], "source", ""),
                                       "sources": list(getattr(kg.nodes[t_nid], "sources", []) or [])},
                        "metadata": {"facts": len(getattr(kg.nodes[t_nid], "facts", []) or []),
                                     "consolidation_score": _conf(
                                         getattr(kg.nodes[t_nid], "consolidation_score", 0.0)),
                                     "conversation_uses": getattr(
                                         kg.nodes[t_nid], "conversation_uses", 0),
                                     "access_count": getattr(kg.nodes[t_nid], "access_count", 0)},
                    })
                    self._add_edge({
                        "id": f"REL:{rel_id}:{t_nid}",
                        "source": rel_id,
                        "target": _node_id(NODE_CONCEPT, t_nid),
                        "type": EDGE_RELATION,
                        "weight": _conf(getattr(edge, "weight", 0.0)),
                        "confidence": _conf(getattr(edge, "confidence", 0.0)),
                        "provenance": {"edge_id": getattr(edge, "id", "")},
                        "timestamp": float(getattr(edge, "created_at", time.time()) or time.time()),
                    })

    @staticmethod
    def _kg_label(kg: Any, nid: str) -> str:
        if kg is None:
            return ""
        node = (kg.nodes or {}).get(nid)
        if node is None:
            return ""
        return str(getattr(node, "label", "") or "")

    def _build_inferences(self) -> None:
        if self.reasoning_memory is None:
            return
        entries = []
        try:
            entries = list(self.reasoning_memory.all())
        except Exception:
            entries = []
        cand_to_edges = self._candidate_to_edges()
        for entry in entries:
            eid = str(getattr(entry, "id", "") or "")
            if not eid:
                continue
            content = str(getattr(entry, "content", "") or "")
            concept = str(getattr(entry, "concept", "") or "")
            src = str(getattr(entry, "source", "") or "")
            sid = ""
            if self.continuum is not None:
                recs = getattr(self.continuum, "_sources", {}) or {}
                for rec in recs.values():
                    origin = str(getattr(rec, "origin", "") or "")
                    stype = str(getattr(rec, "source_type", "") or "document")
                    if _norm(src) == _norm(f"{stype}:{origin}") or _norm(src) == _norm(origin):
                        sid = str(getattr(rec, "source_id", "") or "")
                        break
            if self.source_filter and sid != self.source_filter:
                continue
            inf_node_id = _node_id(NODE_INFERENCE, eid)
            self._add_node({
                "id": inf_node_id,
                "type": NODE_INFERENCE,
                "label": content[:140],
                "sourceId": sid,
                "entityId": eid,
                "lifecycleState": "inferred",
                "confidence": _conf(getattr(entry, "confidence", 0.0)),
                "timestamp": float(getattr(entry, "created_at", time.time()) or time.time()),
                "provenance": {"source": src, "kind": getattr(entry, "kind", "inference")},
                "metadata": {"conclusion": getattr(entry, "conclusion", ""),
                             "premises": list(getattr(entry, "premises", []) or [])[:3]},
            })
            # inference → concept (its subject) and → relation (candidate rule)
            kg = self._kg()
            if kg is not None:
                node = None
                try:
                    node = kg.find_node(concept)
                except Exception:
                    node = None
                if node is not None and (node.id in (kg.nodes or {})):
                    self._add_edge({
                        "id": f"INF:{eid}:{node.id}",
                        "source": inf_node_id,
                        "target": _node_id(NODE_CONCEPT, node.id),
                        "type": EDGE_INFERS,
                        "weight": 1.0,
                        "confidence": _conf(getattr(entry, "confidence", 0.0)),
                        "provenance": {"inference_id": eid},
                        "timestamp": float(getattr(entry, "created_at", time.time()) or time.time()),
                    })
            # parse "(candidate <cid>)" to link to the relation node
            import re as _re
            m = _re.search(r"\(candidate\s+([0-9a-fA-F]+)\)", content)
            if m:
                cid = m.group(1)
                edges = cand_to_edges.get(cid, [])
                for edge in edges:
                    rel_id = _node_id(NODE_RELATION, str(getattr(edge, "id", "") or ""))
                    self._add_edge({
                        "id": f"INFREL:{eid}:{getattr(edge, 'id', '')}",
                        "source": inf_node_id,
                        "target": rel_id,
                        "type": EDGE_INFERS,
                        "weight": 1.0,
                        "confidence": _conf(getattr(entry, "confidence", 0.0)),
                        "provenance": {"inference_id": eid, "candidate_id": cid},
                        "timestamp": float(getattr(entry, "created_at", time.time()) or time.time()),
                    })

    # ── main ─────────────────────────────────────────────────────────────

    def build(self) -> Dict[str, Any]:
        label_index = self._source_label_index()
        self._build_sources(label_index)
        self._build_candidates_and_concepts(label_index)
        self._build_inferences()

        types: Dict[str, int] = {}
        for n in self.nodes:
            types[n["type"]] = types.get(n["type"], 0) + 1
        states: Dict[str, int] = {}
        for n in self.nodes:
            st = n.get("lifecycleState") or ""
            states[st] = states.get(st, 0) + 1

        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "summary": {
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "by_type": types,
                "by_state": states,
                "generated_at": time.time(),
            },
        }

    # ── lineage ──────────────────────────────────────────────────────────

    def lineage(self, entity_id: str) -> Dict[str, Any]:
        """Resolve the real lineage chain for an entity back to its source.

        ``entity_id`` may be a source id (``src_*``), a candidate id, a
        concept node id/label, an inference id or a segment id. The result
        is the connected subgraph (real nodes/edges) plus an ordered
        ``path`` of {type,label,entity_id} entries from the entity upward.
        """
        entity_id = str(entity_id or "").strip()
        # build the graph first, then keep only targets that really exist
        self.build()
        node_by_id = {n["id"]: n for n in self.nodes}
        target_ids = {t for t in self._resolve_target_ids(entity_id)
                      if t in node_by_id}
        if not target_ids:
            return {"found": False, "entity_id": entity_id, "path": [],
                    "graph": {"nodes": [], "edges": []}}

        # extract the reachable subgraph
        edge_index: Dict[str, List[Dict[str, Any]]] = {}
        for e in self.edges:
            edge_index.setdefault(e["source"], []).append(e)
            edge_index.setdefault(e["target"], []).append(e)

        # BFS from the target toward sources
        visited_nodes: Set[str] = set()
        visited_edges: Set[str] = set()
        stack = list(target_ids)
        while stack:
            nid = stack.pop(0)
            if nid in visited_nodes:
                continue
            visited_nodes.add(nid)
            for e in edge_index.get(nid, []):
                if e["id"] in visited_edges:
                    continue
                visited_edges.add(e["id"])
                other = e["source"] if e["target"] == nid else e["target"]
                if other not in visited_nodes:
                    stack.append(other)

        path = self._path_to_source(target_ids, edge_index, node_by_id)
        sub_nodes = [n for n in self.nodes if n["id"] in visited_nodes]
        sub_edges = [e for e in self.edges if e["id"] in visited_edges]
        return {
            "found": True,
            "entity_id": entity_id,
            "path": path,
            "graph": {"nodes": sub_nodes, "edges": sub_edges},
        }

    def _resolve_target_ids(self, entity_id: str) -> Set[str]:
        """Map any entity identifier to canonical graph node ids."""
        out: Set[str] = set()
        direct = _node_id(NODE_SOURCE, entity_id)
        if direct in {n["id"] for n in self._pre_nodes()}:
            out.add(direct)
        out.add(direct)
        # candidate id
        out.add(_node_id(NODE_CANDIDATE, entity_id))
        # inference id
        out.add(_node_id(NODE_INFERENCE, entity_id))
        # concept node id (8-hex kg id)
        out.add(_node_id(NODE_CONCEPT, entity_id))
        # segment id
        recs = getattr(self.continuum, "_sources", {}) or {}
        for sid, rec in recs.items():
            for unit in list(getattr(rec, "units", []) or []):
                seg_id = getattr(unit, "segment_id", None) or f"seg_{getattr(unit, 'index', 0)}"
                if seg_id == entity_id:
                    out.add(_node_id(NODE_CHUNK, f"{sid}:{seg_id}"))
                if sid == entity_id:
                    out.add(_node_id(NODE_SOURCE, sid))
        # concept label → node ids
        kg = self._kg()
        if kg is not None:
            for nid, node in (kg.nodes or {}).items():
                if _norm(getattr(node, "label", "")) == _norm(entity_id):
                    out.add(_node_id(NODE_CONCEPT, nid))
        return out

    def _pre_nodes(self) -> List[Dict[str, Any]]:
        label_index = self._source_label_index()
        self._build_sources(label_index)
        return self.nodes

    def _path_to_source(
        self,
        targets: Set[str],
        edge_index: Dict[str, List[Dict[str, Any]]],
        node_by_id: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Ordered ancestry from the target entity upward to a SOURCE node."""
        # BFS parents map (we walk edges from target upward)
        parents: Dict[str, str] = {}
        visited: Set[str] = set()
        stack = list(targets)
        reached: Optional[str] = None
        while stack:
            nid = stack.pop(0)
            if nid in visited:
                continue
            visited.add(nid)
            node = node_by_id.get(nid)
            if node is not None and node.get("type") == NODE_SOURCE:
                reached = nid
                break
            for e in edge_index.get(nid, []):
                other = e["source"] if e["target"] == nid else e["target"]
                if other in visited:
                    continue
                parents.setdefault(other, nid)
                stack.append(other)
        if reached is None:
            return []
        chain: List[Dict[str, Any]] = []
        cur = reached
        guard = 0
        while cur is not None and guard < 200:
            node = node_by_id.get(cur)
            if node is None:
                break
            chain.append({
                "type": node.get("type"),
                "label": node.get("label"),
                "entity_id": node.get("entityId"),
                "state": node.get("lifecycleState"),
                "confidence": node.get("confidence"),
                "source_id": node.get("sourceId"),
            })
            cur = parents.get(cur)
            guard += 1
        return chain


def build_cognitive_graph(
    continuum: Any,
    acquisition: Any,
    reasoning_memory: Any = None,
    source_filter: Optional[str] = None,
) -> Dict[str, Any]:
    builder = CognitiveGraphBuilder(continuum, acquisition, reasoning_memory,
                                    source_filter)
    return builder.build()


def resolve_lineage(
    continuum: Any,
    acquisition: Any,
    reasoning_memory: Any = None,
    entity_id: str = "",
) -> Dict[str, Any]:
    builder = CognitiveGraphBuilder(continuum, acquisition, reasoning_memory)
    return builder.lineage(entity_id)
