"""RC-10 FASE 0 — run the frozen benchmark on a FRESH, ISOLATED node.

Why a fresh node and not a copy of the canonical
------------------------------------------------
The canonical is a certified artifact (GATE1).  Copying it would import a KG
built from *other* corpora, which would (a) inflate precision by mixing
unrelated edges into the denominator and (b) make the measurement depend on a
blob that has drifted nine times.  So the node starts EMPTY: ``SAVE_PATH``
points at a path that does not exist yet, the boot is a genuine cold boot, and
every edge in the resulting graph comes from the RC-10 corpus.  Precision is
then fair by construction.

Isolation (measured, not assumed)
---------------------------------
``core.persistence.SAVE_PATH`` **and** ``core.persistence_safety.SAVE_PATH``
are re-pointed BEFORE ``import main`` (main resolves the symbol at call time,
so a re-point before boot is authoritative).  ``AEON_DATA_DIR`` sends the
sidecars elsewhere.  The policy is ``authorised`` — the node must be able to
persist its OWN state at its OWN path.  The protection comes from the re-point,
never from the policy: ``read_only`` was measured to produce a spurious
"Shutdown could not durably persist state" ERROR that is unrelated to
cognition.  The script prints the live canonical hash before and after and
fails loudly if it moved.

Determinism also requires quiescing the autonomous background runtime before
ingestion: its 30 s ACTIVE cycle mutates neuron internal states that an
in-flight answer's confidence reads, so wall-clock scheduling would otherwise
flip the run digest across runs.

Usage (from ``backend/``)::

    ./.venv/bin/python3 tests/rc10_benchmark/run_node.py --out /path/to/dir

Artifacts written to ``--out``::

    artifact.json   ingestion report + KG edge list + every /ask response
    score.json      the pure-function score of that artifact
    node/           the isolated state + data dirs (kept for inspection)

This module is NOT collected by pytest (its filename does not match
``test_*.py``); the gate test drives it in a subprocess instead.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
REPO = os.path.dirname(BACKEND)
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USERS_LIVE = os.path.join(BACKEND, "data", "users.json")

# ``tests`` and ``core``/``aeon_core`` must both resolve; nothing from ``core``
# is imported at module scope (the SAVE_PATH re-point must happen first).
for _p in (BACKEND, REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ---------------------------------------------------------------------------
# integrity helpers
# ---------------------------------------------------------------------------
def sha256_file(path: str) -> Optional[str]:
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _stamp() -> Dict[str, Any]:
    return {
        "state": sha256_file(CANONICAL_LIVE),
        "users": sha256_file(USERS_LIVE),
    }


# ---------------------------------------------------------------------------
# the four corpus sources, declared
# ---------------------------------------------------------------------------
def _source_plan() -> List[Dict[str, Any]]:
    """The four declared source types of the benchmark, as ingestion requests.

    ``structured`` is registered as ``source_type="file"`` because the CSV is
    physically a file: feeding it to the *text* pipeline is exactly what the
    system does today, and FASE 0 must measure that honestly (today it should
    extract ~nothing from it; FASE 2 adds a real structured reader).
    """
    from tests.rc10_benchmark import benchmark as b

    units = b.load_units()
    prose = [u.text for u in units if u.source_kind == "file"]
    tech = [u.text for u in units if u.source_kind == "document"]
    web = [u.text for u in units if u.source_kind == "web"]

    csv_path = b.STRUCTURED_CSV
    with open(csv_path, "r", encoding="utf-8") as fh:
        csv_text = fh.read()

    return [
        {
            "benchmark_kind": "file",
            "source_type": "file",
            "origin": "RC10 prose corpus (Italian free text)",
            "units": prose,
        },
        {
            "benchmark_kind": "document",
            "source_type": "document",
            "origin": "RC10 technical documentation",
            "units": tech,
        },
        {
            "benchmark_kind": "web",
            "source_type": "web",
            "origin": "https://rc10.example.org/web-corpus",
            "units": web,
        },
        {
            "benchmark_kind": "structured",
            "source_type": "file",
            "origin": "rc10_structured_triples.csv",
            "units": [csv_text],
        },
    ]


# ---------------------------------------------------------------------------
# runtime wiring
# ---------------------------------------------------------------------------
def _prepare_isolation(out_dir: str) -> Dict[str, str]:
    node = os.path.join(out_dir, "node")
    data = os.path.join(node, "data")
    os.makedirs(data, exist_ok=True)
    state_path = os.path.join(node, "state.json")

    # ``authorised`` (not ``read_only``) because the node must be able to
    # persist its OWN state at ``state_path``; the protection comes from the
    # re-point, not from the policy.  No maintenance mode: it would freeze the
    # sidecars this node legitimately owns.
    os.environ["AEON_PERSISTENCE_POLICY"] = "authorised"
    os.environ.pop("AEON_MAINTENANCE_MODE", None)
    os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
    os.environ["AEON_DATA_DIR"] = data
    os.environ.setdefault("AEON_ENV", "test")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    # The benchmark asks 75 questions back-to-back from one client address;
    # the default per-IP budget (60/min) would turn the tail into HTTP 429 and
    # the measurement would report transport noise as cognition.  Declared,
    # not hidden: this is a harness knob of the isolated node only, and the
    # production default is untouched.
    os.environ["AEON_RATE_LIMIT"] = "1000000"
    os.environ["AEON_ANON_IP_RATE_LIMIT"] = "1000000"

    sys.path.insert(0, BACKEND)
    sys.path.insert(0, REPO)

    import core.persistence as persistence
    import core.persistence_safety as psafety

    persistence.SAVE_PATH = state_path
    psafety.SAVE_PATH = state_path
    persistence._ASSET_DIR = os.path.join(node, "assets")
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    return {"node": node, "data": data, "state": state_path}


def _ingest_structured(state: Any) -> Dict[str, Any]:
    """FASE D: read the frozen CSV as RECORDS and submit them through the KAE.

    The CSV is still fed to the *text* pipeline above (that is the
    pre-registered baseline and it extracts ~nothing from it), so this step
    only ADDS record-backed knowledge; it never replaces a prose edge.

    A row is not a sentence: its evidence is the reference to the row it came
    from (``[record:<origin>#row:<n>#sha256:<digest>]``), which flows through
    the same ``submit_candidate`` path as prose.  Nothing here writes the KG
    directly.  ``validate=True`` drives the validator for each submitted
    candidate, exactly as ``SourceContinuum`` does — the KAE never validates on
    its own.  Every refusal is published; nothing is silently dropped.
    """
    from core.knowledge_extraction import (
        read_structured_csv,
        submit_structured_records,
    )
    from tests.rc10_benchmark import benchmark as b

    origin = "rc10_structured_triples.csv"
    acquisition = getattr(state, "acquisition", None)
    started = time.time()
    records, reader = read_structured_csv(b.STRUCTURED_CSV)
    summary = submit_structured_records(
        acquisition,
        records,
        origin,
        validate=True,
        reader_stats=reader,
    )
    # ``candidate_ids`` / ``duplicate_ids`` are per-run identities: publishing
    # them would make the artifact non-deterministic.  Counts and refusals stay.
    published = {
        k: v for k, v in summary.items()
        if k not in ("candidate_ids", "duplicate_ids")
    }
    return {
        "origin": origin,
        "seconds": round(time.time() - started, 3),
        "reader": reader,
        "summary": published,
    }


def _kg_view(graph: Any) -> Dict[str, Any]:
    """Deterministic projection of the live graph (no runtime mutation)."""
    from core.evidence_census import edge_evidence_class

    labels: Dict[str, str] = {}
    for node in graph.nodes.values():
        labels[str(node.id)] = str(node.label)

    edges: List[Dict[str, Any]] = []
    for edge in graph.edges:
        subject = labels.get(str(edge.source_id), "")
        obj = labels.get(str(edge.target_id), "")
        if not subject or not obj:
            continue
        try:
            evidence_class = edge_evidence_class(edge)
        except Exception:
            evidence_class = "unclassified"
        edges.append(
            {
                "subject": subject,
                "predicate": str(edge.relation_type or ""),
                "object": obj,
                # ``edge_evidence_class`` returns a tuple; emit a list so the
                # published artifact and the digest see the SAME container
                # type.  A tuple serialised by ``json`` becomes a list, and a
                # digest that used ``str()`` on each would differ between the
                # in-memory run and the re-scored file.
                "evidence_class": (
                    list(evidence_class)
                    if isinstance(evidence_class, (list, tuple))
                    else str(evidence_class)
                ),
                "rules": sorted(str(r) for r in (edge.rules or [])),
            }
        )
    edges.sort(key=lambda e: (e["subject"], e["predicate"], e["object"]))
    return {
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "node_labels": sorted(labels.values()),
        "edge_list": edges,
    }


def _quiesce_background_runtime(client: Any) -> None:
    """Stop the autonomous 30 s cycle before the measurement starts.

    The ACTIVE runtime tick calls ``Neuron.activate`` on live memory items,
    mutating ``internal_state`` while an answer's ``ConfidenceEngine`` reads
    it. A tick landing before vs after the last questions changed
    ``neuron_agreement`` and flipped the frozen run digest depending on wall
    clock (observed: b25e42bf vs 0d1d21f3). The fresh node's autonomous life
    is not part of the measured pipeline, so the cycle is stopped before
    ingestion; the TestClient still shuts down normally.
    """
    import asyncio

    from core import state_manager

    state = state_manager.get_state()
    # Let the lifespan-created runtime.start() task run before stopping it.
    client.portal.call(asyncio.sleep, 0.1)
    client.portal.call(state.runtime.stop)


# ---------------------------------------------------------------------------
# main run
# ---------------------------------------------------------------------------
def run(
    out_dir: str,
    ask: bool = True,
    keep: bool = True,
    dev_only: bool = False,
) -> Dict[str, Any]:
    """Ingest the frozen corpus into an isolated node and (optionally) ask.

    ``dev_only`` exists because a dev-only iteration is legitimate and does NOT
    consume a hidden evaluation: HIDDEN is reserved for the single official
    after-run of a phase.  Its answer metrics are computed here over the DEV
    questions only; the extraction metrics are unaffected (they are a function
    of the KG, not of the questions).
    """
    from tests.rc10_benchmark import benchmark as b

    os.makedirs(out_dir, exist_ok=True)
    paths = _prepare_isolation(out_dir)

    before = _stamp()
    t0 = time.time()

    from fastapi.testclient import TestClient

    import main as app_main  # noqa: E402 — boot AFTER the SAVE_PATH re-point

    plan = _source_plan()
    ingest: Dict[str, Any] = {}
    extraction_seconds = 0.0

    with TestClient(app_main.app) as client:
        _quiesce_background_runtime(client)
        for source in plan:
            kind = source["benchmark_kind"]
            started = time.time()
            reg = client.post(
                "/api/v1/source-continuum/register",
                json={
                    "content": "\n\n".join(source["units"]),
                    "origin": source["origin"],
                    "source_type": source["source_type"],
                    "units": source["units"],
                },
            )
            if reg.status_code != 200:
                ingest[kind] = {"error": "register", "http": reg.status_code,
                                "detail": reg.text[:400]}
                continue
            body = reg.json()
            source_id = body["source_id"]
            proc = client.post(
                "/api/v1/source-continuum/sources/%s/process" % source_id,
                json={"max_units": len(source["units"]),
                      "reason": "rc10_benchmark"},
            )
            took = round(time.time() - started, 3)
            extraction_seconds += took
            if proc.status_code != 200:
                ingest[kind] = {"error": "process", "http": proc.status_code,
                                "detail": proc.text[:400], "seconds": took}
                continue
            out = proc.json()
            ingest[kind] = {
                "source_id": source_id,
                "source_type": source["source_type"],
                "origin": source["origin"],
                "total_units": body.get("total_units"),
                "requested_units": len(source["units"]),
                "seconds": took,
                "validated": out.get("validated"),
                "rejected": out.get("rejected"),
                "conflicting": out.get("conflicting"),
                "nodes_delta": out.get("nodes_delta"),
                "knowledge_delta": out.get("knowledge_delta"),
                "pending": out.get("pending"),
                "units_processed": out.get("units_processed"),
                "processing_coverage": out.get("processing_coverage"),
            }

        from core import state_manager

        state = state_manager.get_state()
        structured = _ingest_structured(state)
        graph = _kg_view(state.knowledge_graph)

        answers: List[Dict[str, Any]] = []
        ask_seconds = 0.0
        if ask:
            questions = b.load_questions()
            if dev_only:
                questions = [q for q in questions if q.split != "hidden"]
            for q in questions:
                started = time.time()
                resp = client.post("/api/v1/ask", json={"question": q.question})
                took = round(time.time() - started, 3)
                ask_seconds += took
                if resp.status_code == 200:
                    payload = resp.json()
                else:
                    payload = {
                        "answer": "",
                        "response_mode": "pipeline_error",
                        "http": resp.status_code,
                        "detail": resp.text[:300],
                    }
                answers.append(
                    {
                        "qid": q.qid,
                        "question": q.question,
                        "category": q.category,
                        "expect": q.expect,
                        "http": resp.status_code,
                        "answer": payload.get("answer") or "",
                        "response_mode": payload.get("response_mode"),
                        "confidence": payload.get("confidence"),
                        "external_sources": payload.get("external_sources"),
                        "processing_path": (payload.get("transparency") or {}).get(
                            "processing_path"
                        ),
                        "knowledge_status": payload.get("knowledge_status"),
                    }
                )

    after = _stamp()
    total = round(time.time() - t0, 3)

    artifact: Dict[str, Any] = {
        "schema": "rc10-artifact/1",
        "dev_only": bool(dev_only),
        "manifest_sha256": b.manifest_digest(),
        "ingest": ingest,
        "structured": structured,
        "timing": {
            "extraction_seconds": round(extraction_seconds, 3),
            "structured_seconds": structured.get("seconds"),
            "ask_seconds": round(ask_seconds, 3),
            "total_seconds": total,
            "questions": len(answers),
            "seconds_per_question": round(ask_seconds / len(answers), 4)
            if answers
            else None,
        },
        "kg": graph,
        "answers": answers,
        "integrity": {"before": before, "after": after,
                      "canonical_untouched": before == after},
    }

    with open(os.path.join(out_dir, "artifact.json"), "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, ensure_ascii=False, indent=2, sort_keys=True)

    from tests.rc10_benchmark import scoring as s

    report = s.score(artifact)
    report["integrity"] = artifact["integrity"]
    if dev_only:
        # The hidden answer bucket is meaningless in a dev-only run (those
        # questions were never asked), so the scorer's answer section is moved
        # aside rather than published under the official key: a reader must not
        # be able to quote a partial run as an official answer metric.  The
        # extraction metrics stay in place — they are a function of the KG, not
        # of which questions were asked.
        report["answers_partial_dev_only"] = report.pop("answers", None)
        # Publish an explicit DEV answer block so no reader can mistake a
        # partial artifact for an official one.
        dev_pass = 0
        dev_n = 0
        answers_by_qid = {str(a.get("qid")): a for a in answers}
        for q in b.load_questions():
            if q.split == "hidden":
                continue
            ans = answers_by_qid.get(q.qid)
            if ans is None:
                continue
            dev_n += 1
            if q.expect == "answer":
                ok = (not s.is_abstention(ans)) and s._all_terms_present(
                    s._answer_text(ans), q.expect_terms
                )
            elif q.expect == "abstain":
                ok = s.is_abstention(ans)
            elif q.expect == "declare_conflict":
                ok = s.has_conflict_declaration(ans)
            else:
                if q.forbid_terms:
                    text = s._answer_text(ans)
                    ok = not any(s._contains(text, t) for t in q.forbid_terms)
                else:
                    ok = True
            dev_pass += 1 if ok else 0
        report["dev_only"] = {
            "n": dev_n,
            "pass": dev_pass,
            "accuracy": round(dev_pass / dev_n, 6) if dev_n else None,
            "note": "DEV questions only; the hidden answer bucket is not measured",
        }
    with open(os.path.join(out_dir, "score.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)

    if not keep:
        shutil.rmtree(paths["node"], ignore_errors=True)

    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="RC-10 benchmark runner (isolated node)")
    ap.add_argument("--out", default=os.environ.get("RC10_OUT") or os.path.join(
        os.environ.get("TMPDIR", "/tmp"), "rc10_fase0"))
    ap.add_argument("--no-ask", action="store_true", help="extraction only")
    ap.add_argument("--discard-node", action="store_true")
    ap.add_argument(
        "--dev-only",
        action="store_true",
        help="ask DEV questions only (does not consume a hidden evaluation)",
    )
    args = ap.parse_args(argv)

    report = run(
        args.out,
        ask=not args.no_ask,
        keep=not args.discard_node,
        dev_only=args.dev_only,
    )
    from tests.rc10_benchmark import scoring as s

    summary = s.headline(report)
    summary["integrity"] = report.get("integrity")
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    print("artifacts:", args.out)
    return 0 if (report.get("integrity") or {}).get("canonical_untouched") else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
