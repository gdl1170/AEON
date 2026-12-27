"""F-07 retrieval evaluation on a read-only copy of the canonical state.

Isolation contract:
  * the canonical ``backend/state.json`` is never opened for writing; its
    sha256 is measured before and after and the run fails if it moved;
  * the harness works on a temporary copy of the state, redirects every
    runtime artifact via ``tests.m8_isolation.isolate(tmp)`` and discards the
    temporary directory at the end;
  * retrieval is exercised through the production method
    ``EvolutionaryMemory.retrieve(embedding, top_k, query_text=question)``
    after the restore-time index rebuild
    (``core.state_manager._rebuild_consolidated_index``).

The query set (``backend/tests/retrieval_eval_queries.json``) lists, for every
question, the consolidated KnowledgeItem ids that answer it; an empty list
marks an out-of-corpus question where every returned item is a false positive.

Usage (from ``backend/``)::

    .venv/bin/python scripts/retrieval_eval.py --out /tmp/retrieval_eval.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.path.dirname(BACKEND)
DEFAULT_STATE = os.path.join(BACKEND, "state.json")
DEFAULT_QUERIES = os.path.join(BACKEND, "tests", "retrieval_eval_queries.json")


def compute_metrics(
    retrieved_ids: List[str], relevant_ids: List[str], k: int = 5
) -> Dict[str, Any]:
    """Precision@k, recall@k, hit@k, MRR; empty labels mark out-of-corpus."""
    top = list(retrieved_ids)[:k]
    relevant = set(relevant_ids or [])
    if not relevant:
        return {
            "precision_at_k": None,
            "recall_at_k": None,
            "hit_at_k": None,
            "mrr": None,
            "leaked": len(top) > 0,
        }
    hits = [item_id for item_id in top if item_id in relevant]
    first_rank = next(
        (rank for rank, item_id in enumerate(top, start=1) if item_id in relevant),
        None,
    )
    return {
        "precision_at_k": round(len(hits) / k, 4) if k else 0.0,
        "recall_at_k": round(len(hits) / len(relevant), 4),
        "hit_at_k": bool(hits),
        "mrr": round(1.0 / first_rank, 4) if first_rank else 0.0,
        "leaked": None,
    }


def _sha256(path: str) -> Optional[str]:
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_queries(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _build_memory(state_path: str):
    from core.evolutionary_memory import EvolutionaryMemory
    from core.persistence import _knowledge_from_dict
    from core.state_manager import _rebuild_consolidated_index

    with open(state_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    em_data = data.get("evolutionary_memory", {})
    memory = EvolutionaryMemory()
    ephemeral_ids = set()
    for item in em_data.get("ephemeral", []):
        ki = _knowledge_from_dict(item)
        memory.ephemeral.items.append(ki)
        ephemeral_ids.add(ki.id)
    for iid, item in em_data.get("consolidated", {}).items():
        ki = _knowledge_from_dict(item)
        memory.consolidated.items[iid] = ki

    # Persistence restore assigns items without index.add(); the product fix
    # lives in state_manager.restore(). Reproduce it here on the copy.
    rebuilt = _rebuild_consolidated_index(memory)
    return memory, ephemeral_ids, rebuilt


def run(state_path: str, queries_path: str, top_k: int = 5) -> Dict[str, Any]:
    for p in (BACKEND, REPO):
        if p not in sys.path:
            sys.path.insert(0, p)

    canonical_hash_before = _sha256(state_path)
    query_doc = _load_queries(queries_path)
    queries = query_doc.get("queries", [])

    tmp = tempfile.mkdtemp(prefix="aeon_retrieval_eval_")
    try:
        from tests.m8_isolation import isolate

        isolate(tmp)
        copy_path = os.path.join(tmp, "state.json")
        shutil.copyfile(state_path, copy_path)
        memory, ephemeral_ids, rebuilt = _build_memory(copy_path)

        from core.cognitive_engine import CognitiveEngine

        engine = CognitiveEngine()

        details = []
        ephemeral_hits = 0
        total_hits = 0
        for q in queries:
            question = q["question"]
            relevant = list(q.get("relevant_ids") or [])
            embedding = engine.embed_text(question)
            hits = memory.retrieve(
                embedding, top_k=top_k, query_text=question)
            retrieved_ids = [h.id for h in hits]
            metrics = compute_metrics(retrieved_ids, relevant, k=top_k)
            eph = sum(1 for i in retrieved_ids if i in ephemeral_ids)
            ephemeral_hits += eph
            total_hits += len(retrieved_ids)
            details.append(
                {
                    "id": q["id"],
                    "question": question,
                    "relevant_ids": relevant,
                    "retrieved_ids": retrieved_ids,
                    "ephemeral_in_top_k": eph,
                    "metrics": metrics,
                }
            )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    canonical_hash_after = _sha256(state_path)
    if canonical_hash_before != canonical_hash_after:
        raise RuntimeError(
            "canonical state.json changed during retrieval evaluation: "
            f"{canonical_hash_before} -> {canonical_hash_after}"
        )

    labeled = [d for d in details if d["metrics"]["precision_at_k"] is not None]
    ooc = [d for d in details if d["metrics"]["precision_at_k"] is None]

    def _mean(values: List[float]) -> Optional[float]:
        return round(sum(values) / len(values), 4) if values else None

    summary = {
        "k": top_k,
        "queries_total": len(details),
        "queries_labeled": len(labeled),
        "queries_out_of_corpus": len(ooc),
        "precision_at_k": _mean([d["metrics"]["precision_at_k"] for d in labeled]),
        "recall_at_k": _mean([d["metrics"]["recall_at_k"] for d in labeled]),
        "hit_rate_at_k": _mean(
            [1.0 if d["metrics"]["hit_at_k"] else 0.0 for d in labeled]
        ),
        "mrr": _mean([d["metrics"]["mrr"] for d in labeled]),
        "out_of_corpus_leakage_rate": _mean(
            [1.0 if d["metrics"]["leaked"] else 0.0 for d in ooc]
        ),
        "ephemeral_share_top_k": round(ephemeral_hits / total_hits, 4)
        if total_hits
        else None,
    }

    return {
        "schema": "aeon-retrieval-eval-report/1",
        "generated_at": __import__("time").time(),
        "canonical_state": {
            "path": state_path,
            "sha256_before": canonical_hash_before,
            "sha256_after": canonical_hash_after,
            "unchanged": canonical_hash_before == canonical_hash_after,
        },
        "queries_file": queries_path,
        "queries_sha256": _sha256(queries_path),
        "memory": {
            "consolidated_items": len(memory.consolidated.items),
            "ephemeral_items": len(memory.ephemeral.items),
            "index_rebuilt": rebuilt,
        },
        "summary": summary,
        "queries": details,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--queries", default=DEFAULT_QUERIES)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    report = run(args.state, args.queries, top_k=args.top_k)
    s = report["summary"]
    print("F-07 retrieval evaluation")
    print(f"  queries: {s['queries_total']} ({s['queries_labeled']} labeled, {s['queries_out_of_corpus']} out-of-corpus)")
    print(f"  precision@{s['k']}: {s['precision_at_k']}  recall@{s['k']}: {s['recall_at_k']}  hit@{s['k']}: {s['hit_rate_at_k']}  MRR: {s['mrr']}")
    print(f"  out-of-corpus leakage: {s['out_of_corpus_leakage_rate']}  ephemeral share of top-k: {s['ephemeral_share_top_k']}")
    print(f"  canonical unchanged: {report['canonical_state']['unchanged']}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f"  report: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
