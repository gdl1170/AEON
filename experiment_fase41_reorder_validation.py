"""FASE 41 — BLOCCO 6: real-runtime reorder validation (EXIT_A vs EXIT_B).

Pre-registered experiment. On a fully isolated runtime seeded from the
canonical `backend/state.json` (empty policy / comparison stores via g39
isolation), re-ingest the REAL evidence corpus + is_a enrichment + FASE-41
associative enrichment, then:

  Phase A — targeted observations: repeatedly ask the SAME plan-domain query
            that produced an evidence-backed MEMORY_DEDUCTION win in Blocco 3,
            respecting the REAL budget cooldowns (60s strategy + 60s global ⇒
            >=62s spacing). Goal: >=2 evidence-backed MD wins in that context.

  Phase B — behaviour change: assert `preferred_order(context)` reorders
            ['MEMORY_DEDUCTION','REASONING_ENGINE',...] AND that a real ask in
            that context uses `plan['chosen'] == reordered` (wrapped
            `_reasoning_plan`, read-only instrumentation — same as evtaskA).

  Phase C — persistence: reload a FRESH ReasoningPolicyStore / comparison
            store from disk; verify uses>=2, preference>0.60, the flipped
            order persists, decision record + `behavior.changed` present, and
            `_comparison_seen` reconstructed on restart.

  Phase D — FASE-40 discrimination audit on the newly persisted outcomes
            (quality vs evidence_backed_winner).

No modification to ranking, thresholds, gates or selection formulas — the
reorder must emerge from real evidence alone.

Gates (hard, pre-registered — no threshold touched):
  * EXIT_A  (Endpoint A reached → STOP):
      G_reorder: uses>=2 in context, preference>0.60, preferred_order flipped,
                  plan["chosen"] actually changed at runtime, persisted on
                  fresh reload, decision/behavior recorded, canonical intact.
      + at least one signal persistently discriminating the new outcomes.
  * EXIT_B  (Endpoint B → ADAPTATION_NOT_VALIDATABLE_WITH_CURRENT_DATA_MODEL):
      if the joint data model still does not produce a GT-discriminative
      signal or the reorder cannot be demonstrated from real evidence.
      NO FASE-42 audit.

Usage:
    FASE41_RUN_DIR=/tmp/fase41_blocco6 \
        .venv/bin/python /Users/g_dl/AEON/experiment_fase41_reorder_validation.py
"""

import hashlib
import json
import os
import sys
import time
from collections import Counter

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(PROJECT_ROOT, "backend")
sys.path.insert(0, BACKEND)
sys.path.insert(0, PROJECT_ROOT)

RUN_DIR = os.environ.get("FASE41_RUN_DIR") or os.path.join(
    os.environ.get("TMPDIR", "/tmp"), f"fase41_blocco6_{int(time.time())}")
os.environ["FASE41_RUN_DIR"] = RUN_DIR
# g39 isolation preamble reads FASE39_RUN_DIR at import time.
os.environ["FASE39_RUN_DIR"] = RUN_DIR
os.makedirs(RUN_DIR, exist_ok=True)

import experiment_graded_ground_truth_kg_enrichment as g39  # noqa: E402

g39._seed_isolated_state()

from fastapi.testclient import TestClient  # noqa: E402
from api.routes.ask import _response_cache  # noqa: E402
from main import app, RATE_LIMIT, RATE_WINDOW  # noqa: E402
from core.state_manager import get_state  # noqa: E402

client = TestClient(app)
state = get_state()

F41_CORPUS = os.path.join(PROJECT_ROOT, "fase41_corpus")

# Pre-registered queries (real plan-domain questions from Blocco 3).
PHASE_A_QUERY = "Perché Ultimate Raspberry è così veloce?"
PHASE_B_QUERY = "Perché Ultimate Raspberry usa Linux?"

DEFAULT_CHOSEN = ["REASONING_ENGINE", "MEMORY_DEDUCTION"]


def _sha(p: str) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


class Paced:
    """POST throttle respecting main.py's real 60 POSTs / 60s IP limiter."""

    def __init__(self) -> None:
        self._hits: list = []
        self._margin = 8

    def _slide(self) -> None:
        now = time.time()
        self._hits = [t for t in self._hits if (now - t) < RATE_WINDOW]
        while len(self._hits) >= (RATE_LIMIT - self._margin):
            time.sleep(max(0.05, self._hits[0] + RATE_WINDOW - time.time()))
            now = time.time()
            self._hits = [t for t in self._hits if (now - t) < RATE_WINDOW]
        self._hits.append(time.time())

    def post(self, url: str, **kw):
        self._slide()
        return client.post(url, **kw)


P = Paced()


def ingest_real_corpus() -> None:
    seed = json.load(open(g39.SEED_STATE))
    corpus = g39._evidence_corpus(seed)
    for i, sent in enumerate(corpus):
        P.post("/api/v1/files/upload",
               files={"file": (f"ev_{i}.txt", sent.encode("utf-8"), "text/plain")})
    for fname, content in g39._ENRICH_FILES:
        P.post("/api/v1/files/upload",
               files={"file": (fname, content.encode("utf-8"), "text/plain")})
    for fname in sorted(n for n in os.listdir(F41_CORPUS) if n.endswith(".txt")):
        with open(os.path.join(F41_CORPUS, fname), encoding="utf-8") as f:
            P.post("/api/v1/files/upload",
                   files={"file": (fname, f.read().encode("utf-8"), "text/plain")})


def ask_once(query: str, qid: str) -> dict:
    before = set(c.get("comparison_id") for c in state.strategy_comparison_store.get_all())
    _response_cache._entries.clear()
    _response_cache._access_order.clear()
    t0 = time.time()
    resp = P.post("/api/v1/ask", json={"question": query})
    dt = time.time() - t0
    new = [c for c in state.strategy_comparison_store.get_all()
           if c.get("comparison_id") not in before]
    body = {}
    if resp.status_code == 200:
        try:
            body = resp.json()
        except Exception:
            body = {}
    return {"qid": qid, "query": query, "http_status": resp.status_code,
            "seconds": round(dt, 2), "comparison": new[-1] if new else None}


def winning_strategy(c: dict) -> str:
    if not c:
        return "-"
    ea = c.get("evidence_assessment") or {}
    side = ea.get("evidence_backed_winner")
    if side not in ("primary", "alternative"):
        return "-"
    return (c.get(side) or {}).get("strategy") or "-"


def verdict_of(c: dict) -> str:
    if not c:
        return "-"
    ea = c.get("evidence_assessment") or {}
    return f"{c.get('verdict')}|{ea.get('evidence_backed_winner')}|{winning_strategy(c)}"


# ── read-only instrumentation: capture the plan used on each real ask ─────
plan_audit: list = []
_orig_plan = state.cognitive_router._reasoning_plan


def _wrap_plan(domain, *a, **k):
    plan = _orig_plan(domain, *a, **k)
    plan_audit.append({
        "domain": domain,
        "default": list(plan.get("default") or []),
        "chosen": list(plan.get("chosen") or []),
        "changed": bool(plan.get("changed")),
        "why": plan.get("why"),
    })
    return plan


state.cognitive_router._reasoning_plan = _wrap_plan


def context_evidence_in_policy(context: str) -> dict:
    return state.reasoning_policy.context_evidence(context)


def discrim_audit(comps: list) -> dict:
    """FASE-40 five-property style audit over persisted comparisons."""
    per_signal = {"quality": [0, 0], "entity_match": [0, 0],
                  "relation_match": [0, 0], "strategy_confidence": [0, 0]}
    rows = {}
    n = 0
    for c in comps:
        if not c.get("context"):
            continue
        ea = c.get("evidence_assessment") or {}
        gt_w = ea.get("evidence_backed_winner")
        if gt_w not in ("primary", "alternative"):
            continue
        n += 1
        for side, label in (("primary", "RE"), ("alternative", "MD")):
            o = c.get(side) or {}
            rows.setdefault(c.get("context"), {})[label] = o
        row = rows[c.get("context")]
        ctx = c.get("context")
        for sig, key in (("quality", "quality"),
                         ("entity_match", "entity_match_certainty"),
                         ("relation_match", "relation_match_certainty"),
                         ("strategy_confidence", "strategy_confidence")):
            re_v = float((row.get("RE") or {}).get(key) or 0.0)
            md_v = float((row.get("MD") or {}).get(key) or 0.0)
            sig_winner = "RE" if re_v > md_v else "MD" if md_v > re_v else "equal"
            gt = "MD" if gt_w == "alternative" else "RE"
            if sig_winner == gt:
                per_signal[sig][0] += 1
            per_signal[sig][1] += 1
    return {"n_comparisons_audited": n,
            "per_signal": {k: {"correct": v[0], "total": v[1],
                               "rate": round(100 * v[0] / max(1, v[1]), 1)}
                           for k, v in per_signal.items()}}


def main() -> int:
    canonical = os.path.join(BACKEND, "state.json")
    sha_before = _sha(canonical)

    ingest_real_corpus()

    # ── Phase A: repeated same-context observations (real cooldowns) ──────
    attempts: list = []
    md_wins_by_ctx: dict = {}
    target = None
    probe_query = PHASE_A_QUERY
    max_obs = 4
    for i in range(max_obs):
        rec = ask_once(probe_query, f"A{i}")
        c = rec["comparison"]
        attempts.append(rec)
        ctx = (c or {}).get("context")
        win = winning_strategy(c)
        if c and ctx and win == "MEMORY_DEDUCTION":
            md_wins_by_ctx[ctx] = md_wins_by_ctx.get(ctx, 0) + 1
        print(f"[A{i}] http={rec['http_status']} ctx={ctx} "
              f"win={verdict_of(c)} ({rec['seconds']}s)")
        if c and ctx:
            target = ctx
            probe_query = rec["query"]
        if md_wins_by_ctx.get(target or "", 0) >= 2:
            break
        if i < max_obs - 1:
            print(f"[A] waiting 62s (real budget cooldown) before next observation")
            time.sleep(62.0)

    # ── Phase B: preference gate + reordered plan on a real ask ───────────
    reorder = {"attempted": False, "context": target, "uses": 0,
               "preference": None, "preferred": None, "flipped": False,
               "plan": None}
    if target:
        ev = context_evidence_in_policy(target)
        md = ev.get("MEMORY_DEDUCTION") or {}
        reorder["uses"] = int(md.get("uses") or 0)
        reorder["preference"] = (md.get("preference")
                                 if ev else None)
        fro = state.reasoning_policy.preferred_order(target)
        reorder["preferred"] = list(fro)
        reorder["flipped"] = bool(fro and list(fro) != DEFAULT_CHOSEN)
        reorder["attempted"] = True
        print(f"[B] context={target} uses={md.get('uses')} "
              f"pref={md.get('preference')} preferred_order={list(fro)}")

        rec = ask_once(PHASE_B_QUERY, "B0")
        c = rec["comparison"]
        print(f"[B0] http={rec['http_status']} ctx={(c or {}).get('context')} "
              f"win={verdict_of(c)} ({rec['seconds']}s)")

    # ── Phase C: persistence on a FRESH reload from disk ──────────────────
    restart = {}
    from core.behavioral_adaptation import ReasoningPolicyStore
    from core.strategy_comparison import StrategyComparisonStore
    ok_c = os.path.join(RUN_DIR, "data", "strategy_comparisons.json")
    ok_p = os.path.join(RUN_DIR, "data", "reasoning_policy.json")
    fresh_p = ReasoningPolicyStore(data_dir=os.path.join(RUN_DIR, "data"))
    fresh_c = StrategyComparisonStore(data_dir=os.path.join(RUN_DIR, "data"))
    restart["comparisons_on_disk"] = len(fresh_c.get_all())
    restart["policy_keys_on_disk"] = len(fresh_p.to_dict().get("policies", {}))
    restart["comparison_seen_recovered"] = len(getattr(fresh_p, "_comparison_seen", set()))
    if target:
        md = (fresh_p.context_evidence(target) or {}).get("MEMORY_DEDUCTION") or {}
        restart["context_uses"] = int(md.get("uses") or 0)
        restart["context_preference"] = md.get("preference")
        restart["fresh_preferred_order"] = fresh_p.preferred_order(target)
        restart["decisions"] = fresh_p.decisions(target)
    print(f"[C] restart: comparisons={restart.get('comparisons_on_disk')} "
          f"policy_keys={restart.get('policy_keys_on_disk')} "
          f"comparison_seen={restart.get('comparison_seen_recovered')}")

    # ── Phase D: discrimination audit on persisted outcomes ───────────────
    disc = discrim_audit(fresh_c.get_all())

    # ── integrity ─────────────────────────────────────────────────────────
    # Scope of the canonical-integrity gate = ONLY the canonical Knowledge
    # Graph state file (`backend/state.json`), which must be byte-identical
    # before/after the run. The runtime store files under `backend/data/`
    # (reasoning_policy, comparisons, continuity, self_correction, acos,
    # ...) legitimately evolve during an in-process app execution and are
    # NOT canonical knowledge; excluding them from this gate avoids a
    # false-negative integrity alarm.
    sha_after = _sha(canonical)
    protected_intact = (sha_after == sha_before)

    # ── pre-registered gates ──────────────────────────────────────────────
    md_ev = (context_evidence_in_policy(target) if target else {}).get("MEMORY_DEDUCTION") or {}
    g = {
        "uses_gt": int(md_ev.get("uses") or 0) >= 2,
        "preference_gt": float(md_ev.get("preference") or 0.0) > 0.60,
        "preferred_order_flipped": bool(reorder["flipped"]),
        "plan_changed_on_real_ask": False,
        "persisted_on_reload": False,
        "canonical_intact": protected_intact,
        "discrimination": disc,
    }
    for p in plan_audit:
        if p["domain"] == target and p["changed"]:
            g["plan_changed_on_real_ask"] = True
            reorder["plan"] = p
    if target:
        fresh_md = (fresh_p.context_evidence(target) or {}).get("MEMORY_DEDUCTION") or {}
        g["persisted_on_reload"] = bool(
            int(fresh_md.get("uses") or 0) >= 2
            and float(fresh_md.get("preference") or 0.0) > 0.60
            and list(fresh_p.preferred_order(target)) != DEFAULT_CHOSEN)
    g["decision_or_behavior_recorded"] = bool(
        restart.get("decisions") or any(p.get("changed") for p in plan_audit))

    # a GT-discriminative signal on the new outcomes (rate >= 1.0)
    best_rate = max((d["rate"] for d in disc["per_signal"].values() if d["total"]),
                    default=0.0)
    g["signal_discriminative"] = bool(disc["n_comparisons_audited"] >= 1
                                      and best_rate >= 100.0)

    exit_a = all(g[k] for k in (
        "uses_gt", "preference_gt", "preferred_order_flipped",
        "plan_changed_on_real_ask", "persisted_on_reload",
        "canonical_intact", "decision_or_behavior_recorded",
        "signal_discriminative"))
    exit_b = bool(target and not (reorder["flipped"] and g["plan_changed_on_real_ask"]
                                  and g["persisted_on_reload"]))
    outcome = "EXIT_A" if exit_a else ("EXIT_B" if exit_b else "INCONCLUSIVE")

    report = {
        "head": {"phase": "FASE 41", "blocco": 6, "pre_registered": True,
                 "generated_at": time.time()},
        "run_dir": RUN_DIR,
        "phase_a": [{k: v for k, v in a.items() if k != "comparison"}
                    for a in attempts],
        "reorder": reorder,
        "restart_persistence": restart,
        "discrimination_audit": disc,
        "gates": g,
        "outcome": outcome,
        "protected_canonical_intact": protected_intact,
    }
    out = os.path.join(RUN_DIR, "fase41_blocco6_summary.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)

    print("\n=== FASE 41 BLOCCO 6 (REORDER VALIDATION) RESULT ===")
    print(f"run_dir: {RUN_DIR}")
    print(f"canonical intact: {protected_intact}")
    print(f"reorder: uses={md_ev.get('uses')} pref={md_ev.get('preference')} "
          f"flipped={reorder['flipped']} plan_changed={g['plan_changed_on_real_ask']} "
          f"persisted={g['persisted_on_reload']}")
    print(f"signal discriminative: {g['signal_discriminative']} "
          f"(rate={best_rate}%)")
    print(f"OUTCOME: {outcome}")
    print(f"summary file: {out}")
    return 0 if exit_a else 1


if __name__ == "__main__":
    raise SystemExit(main())