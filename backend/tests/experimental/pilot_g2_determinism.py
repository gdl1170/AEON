"""EPIC G.2 — determinism probe for the acquisition-quality chain.

Runs the SAME frozen pilot (real source-continuum path, default `document`
source) and digests a SEMANTIC projection of the outcome, excluding volatile
runtime identities (epoch dir, source ids, timing). Run across several
`PYTHONHASHSEED` values; the projection digest must be identical.

Usage (from backend/):
    PYTHONHASHSEED=<n> python3 tests/experimental/pilot_g2_determinism.py
"""
import hashlib
import json
import sys

sys.path.insert(0, "/Users/g_dl/AEON")
sys.path.insert(0, "/Users/g_dl/AEON/backend")
sys.path.insert(0, "/Users/g_dl/AEON/backend/tests/experimental")


def _proc(r):
    r = r or {}
    return {
        k: r.get(k)
        for k in ("validated", "rejected", "conflicting", "nodes_delta",
                  "knowledge_delta", "extracted", "units_processed")
    }


def _cur(r):
    return {
        "http": r.get("http"),
        "response_mode": r.get("response_mode"),
        "knowledge_status": r.get("knowledge_status"),
        "external_sources": r.get("external_sources"),
        "processing_path": r.get("processing_path"),
    }


def _exp(r):
    return {
        "http": r.get("http"),
        "status": r.get("status"),
        "answer_mode": r.get("answer_mode"),
        "n_claims": r.get("n_claims"),
        "n_supported_claims": r.get("n_supported_claims"),
        "abstained": r.get("abstained"),
        "abstention_reason": r.get("abstention_reason"),
        "claims": [
            {"statement": c.get("statement"), "type": c.get("type"),
             "verification": c.get("verification"),
             "confidence": c.get("confidence"),
             "evidence": c.get("evidence")}
            for c in (r.get("claims") or [])
        ],
        "evidence_sources": r.get("evidence_sources"),
    }


def projection(report):
    return {
        "kg_before": report.get("kg_before"),
        "kg_after": report.get("kg_after"),
        "verified_before": report.get("verified_before"),
        "verified_after": report.get("verified_after"),
        "concept_absent_before": report.get("concept_absent_before"),
        "process": _proc(report.get("process")),
        "pilot_node": report.get("pilot_node"),
        "pilot_candidates": [
            {k: c.get(k) for k in ("subject", "predicate", "object",
                                   "state", "reliability", "confidence")}
            for c in (report.get("pilot_candidates") or [])
        ],
        "cases": [
            {
                "id": c.get("id"),
                "before": {"current": _cur(c["before"]["current"]),
                           "experimental": _exp(c["before"]["experimental"])},
                "after": {"current": _cur(c["after"]["current"]),
                          "experimental": _exp(c["after"]["experimental"])},
            }
            for c in report.get("cases") or []
        ],
    }


def _semantic(rep):
    """Order-INDEPENDENT projection at the CERTIFIED resolution (round-4).

    The certified confidence contract is ``round(confidence, 4)`` (see
    tests/answer/test_determinism.py). The claim ORDER, however, is produced by
    sorting on the UNROUNDED float, which carries a wall-clock offset
    (`age_seconds` in core/confidence_model.dynamic_confidence). This projection
    therefore sorts claims by the same key the certified contract exposes
    (statement, type, rounded confidence), so a stable digest here proves the
    *semantic content* is deterministic; the strict digest above is the
    order-sensitive one (see the reported finding).
    """
    proj = projection(rep)
    for c in proj["cases"]:
        for phase in ("before", "after"):
            exp = c[phase]["experimental"]
            exp["claims"] = sorted(
                [
                    {"statement": cl.get("statement"), "type": cl.get("type"),
                     "verification": cl.get("verification"),
                     "confidence": round(float(cl.get("confidence") or 0.0), 4),
                     "evidence": sorted(cl.get("evidence") or [])}
                    for cl in (exp.get("claims") or [])
                ],
                key=lambda x: (x["statement"], x["type"],
                               x["confidence"], x["evidence"]),
            )
    return json.dumps(proj, ensure_ascii=False, sort_keys=True).encode("utf-8")


def main():
    import pilot_g2

    report = pilot_g2.run()
    strict = hashlib.sha256(
        json.dumps(projection(report), ensure_ascii=False,
                   sort_keys=True).encode("utf-8")).hexdigest()
    semantic = hashlib.sha256(_semantic(report)).hexdigest()
    print(f"\n[determinism] strict_sha256={strict}")
    print(f"[determinism] semantic_sha256={semantic}")
    return strict, semantic


if __name__ == "__main__":
    main()
