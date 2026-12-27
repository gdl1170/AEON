"""RC-8 / FASE G — historical cleanup manifest (READ-ONLY, prepare-only).

Purpose
-------
The cleanup epic (FASE G execution, NOT authorised) must operate on a *frozen,
verifiable* population list. This probe is that list. It:

  * reads ``backend/state.json`` as JSON — it NEVER boots ``main``, never
    imports the runtime app, never touches ``SAVE_PATH``;
  * calls the REAL census (``core.evidence_census.census``) on the serialized
    shape, so it cannot disagree with the panel or the endpoint — there is no
    second classifier here;
  * prints, for every population the cleanup would touch, the exact counts AND
    the exact identifiers (bounded: big sets are summarised by a digest);
  * prints a single ``MANIFEST_SHA256`` over the whole manifest dict, so a
    future epic can prove the canonical did not drift before it acts.

It is deliberately NOT named ``test_*.py``: pytest does not collect it. It is a
governance artifact, re-runnable, with no side effects (never writes anything).

Run:
    cd backend && AEON_PERSISTENCE_POLICY=read_only \\
        .venv/bin/python3 tests/probe_rc8_g_cleanup_manifest.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Dict

_REPO = Path(__file__).resolve().parents[2]
_BACKEND = _REPO / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from core import evidence_census as ec  # noqa: E402  (single classifier, reused)


class _CandidateListShim:
    """Minimal ``CandidateKnowledgeStore`` surface the census consumes."""

    def __init__(self, items):
        self._items = list(items)

    def all(self):
        return list(self._items)


def _state_path() -> Path:
    # Resolve from the module location, never the cwd (a probe run from the repo
    # root must read the same file as one run from backend/).
    env = os.environ.get("AEON_DATA_DIR", "").strip()
    if env:
        candidate = Path(env) / "state.json"
        if candidate.exists():
            return candidate
    return _BACKEND / "state.json"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _digest(items) -> str:
    payload = "\n".join(sorted(str(x) for x in items))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_manifest(state_file: Path) -> dict:
    raw = state_file.read_text(encoding="utf-8")
    data = json.loads(raw)
    kg = data.get("knowledge_graph") or {}
    cands = ((data.get("candidate_knowledge") or {}).get("candidates")) or []

    full = ec.census(kg, _CandidateListShim(cands), source_resolver=None)
    summ = ec.summary(kg, _CandidateListShim(cands), source_resolver=None)

    # ── edges: the synthetic ones are the primary cleanup target ────────────
    edges = list(kg.get("edges") or [])
    generated_ids, extracted_ids, norule_ids, absent_ids = [], [], [], []
    for e in edges:
        cls, _rule = ec.classify_edge(e)
        eid = str(e.get("id", ""))
        if cls == ec.GENERATED:
            generated_ids.append(eid)
        elif cls == ec.EXTRACTED:
            extracted_ids.append(eid)
        elif cls == ec.ABSENT:
            absent_ids.append(eid)
        else:
            norule_ids.append(eid)

    # ── nodes: admission vs acquisition, per producer (FASE D contract) ─────
    producers = summ["producers"]

    # ── linkage: validated-without-edge + orphan rule ids ───────────────────
    linkage = summ["linkage"]
    _without_edge = [d for d in full["candidates_detail"]
                    if d["state"] == "validated"]
    # orphan rule ids = edge rules naming a candidate that is no longer validated
    validated_ids = {d["id"] for d in full["candidates_detail"]
                     if d["state"] == "validated"}
    orphan_rule_ids = []
    for e in edges:
        cid = ec._rule_candidate_id(e)
        if cid and cid not in validated_ids:
            orphan_rule_ids.append(cid)

    dup = summ["duplicates"]

    # ── admission origins behind the nodes that carry no recorded evidence ──
    # This is the actionable list for O2-recover: the ORIGINS whose documents can
    # be re-ingested through the KAE so that a node's provenance is
    # re-established from a real source — instead of being FABRICATED by copying
    # the admission stamp into ``sources`` (explicitly forbidden).
    signal_origins: Dict[str, int] = {}
    for node in (kg.get("nodes") or []):
        if ec.node_has_provenance(node):
            continue
        stamp = str(ec._get(node, "source", "") or "(none)")
        signal_origins[stamp] = signal_origins.get(stamp, 0) + 1

    manifest = {
        "probe": "rc8_g_cleanup_manifest",
        "read_only": True,
        "source": str(state_file),
        "source_sha256": _sha256_file(state_file),
        "kg": {
            "nodes": len(kg.get("nodes") or []),
            "edges": len(edges),
            "edges_by_class": {
                ec.EXTRACTED: len(extracted_ids),
                ec.GENERATED: len(generated_ids),
                ec.ABSENT: len(absent_ids),
                ec.NO_RULE: len(norule_ids),
            },
            "generated_edge_ids_sha256": _digest(generated_ids),
            "generated_edge_count": len(generated_ids),
            "no_rule_edge_ids": sorted(norule_ids),
            "absent_edge_ids": sorted(absent_ids),
        },
        "nodes_by_level": dict(full["kg"].get("nodes_by_level", {})),
        "producers": producers,
        "admission_origins_no_recorded_evidence": dict(
            sorted(signal_origins.items(), key=lambda kv: (-kv[1], kv[0]))),
        "candidates": summ["candidates"],
        "linkage": linkage,
        "duplicates": dup,
        "orphan_rule_candidate_ids": sorted(set(orphan_rule_ids)),
        "validated_without_consolidated_relation": {
            "count": linkage.get("validated_without_consolidated_relation"),
            "by_reason": linkage.get(
                "validated_without_consolidated_relation_by_reason"),
            "by_evidence_class": linkage.get(
                "validated_without_consolidated_relation_by_evidence_class"),
            "ids": linkage.get("validated_without_consolidated_relation_ids"),
        },
        "edges_referencing_nonvalidated_candidates": {
            "count": linkage.get("edges_referencing_nonvalidated_candidates"),
            "by_state": linkage.get(
                "edges_referencing_nonvalidated_candidates_by_state"),
            "ids": linkage.get("edges_referencing_nonvalidated_candidate_ids"),
        },
    }
    manifest["MANIFEST_SHA256"] = hashlib.sha256(
        json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return manifest


def main() -> int:
    state_file = _state_path()
    if not state_file.exists():
        print(f"FATAL: no state file at {state_file}")
        return 2
    manifest = build_manifest(state_file)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
