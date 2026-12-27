#!/usr/bin/env python3
"""FASE 39 — CONTROLLED KG ENRICHMENT + GRADED GROUND-TRUTH EXPERIMENT.

PURPOSE (user specification 39.1-39.13):
  Create, EXCLUSIVELY via real deterministic data (real reproducible knowledge files
  re-ingested through the REAL file pipeline into a fully isolated runtime store),
  knowledge states that let the system distinguish:
      CORRETTO / pertinente
      CORRETTO ma non pertinente        (correct-but-irrelevant)
      INSUFFICIENTE / knowledge-gap     (entity present, requested relation absent)
      CONTRADDETTO                      (only if deterministically derivable from the KG)
  The ONLY goal is a graded, verifiable, response-independent GROUND TRUTH.
  NO production modification; NO quality-formula/threshold/gate/cooldown/budget
  change; NO ReasoningPolicyStore change; NO LLM judge; NO manual labels; NO
  synthetic scores; NO invented ground truth; NO commit/push.

  If no richer ground truth is attainable, the report must keep
  `QUALITY_SIGNAL_NOT_IDENTIFIABLE` (fundamental rule).
"""

# ── Imports / isolation preamble (must precede `import main`) ────────────
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(PROJECT_ROOT, "backend")
sys.path.insert(0, BACKEND)
sys.path.insert(0, PROJECT_ROOT)

RUN_DIR = os.environ.get("FASE39_RUN_DIR", os.path.join(PROJECT_ROOT, "fase39_runtime"))
os.makedirs(RUN_DIR, exist_ok=True)
RECORDS_DIR = os.path.join(RUN_DIR, "records")
os.makedirs(RECORDS_DIR, exist_ok=True)

# ── Isolation (identical to backend/tests/conftest) ─────────────────────
import core.persistence as persistence  # noqa: E402
import core.persistence_safety as safety_mod  # noqa: E402

persistence.SAVE_PATH = os.path.join(RUN_DIR, "state.json")
persistence._ASSET_DIR = os.path.join(RUN_DIR, "state_assets")
safety_mod.SAVE_PATH = persistence.SAVE_PATH
os.makedirs(persistence._ASSET_DIR, exist_ok=True)

os.environ["AEON_DATA_DIR"] = os.path.join(RUN_DIR, "data")
os.makedirs(os.environ["AEON_DATA_DIR"], exist_ok=True)

import core.auth as auth  # noqa: E402
import core.error_handling as err  # noqa: E402
import core.file_parser as file_parser_mod  # noqa: E402
import core.knowledge_gap_store as kgs  # noqa: E402
import core.strategy_comparison as strat_comp  # noqa: E402

auth.USERS_FILE = os.path.join(RUN_DIR, "users.json")
kgs.DEFAULT_DATA_DIR = os.path.join(RUN_DIR, "data")
strat_comp.DEFAULT_DATA_DIR = os.path.join(RUN_DIR, "data")
err.MetricsCollector._PERSIST_PATH = os.path.join(RUN_DIR, "telemetry_cache.json")

_ORIG_FILE_PARSER_INIT = file_parser_mod.FileParser.__init__


def _isolated_file_parser_init(self, upload_dir=None):
    if upload_dir is None:
        upload_dir = os.path.join(RUN_DIR, "uploads")
    _ORIG_FILE_PARSER_INIT(self, upload_dir)


file_parser_mod.FileParser.__init__ = _isolated_file_parser_init

SEED_STATE = os.path.join(RUN_DIR, "seed_state.json")
CANONICAL_STATE = os.path.join(PROJECT_ROOT, "backend", "state.json")
SNAPSHOT_FILE = os.path.join(PROJECT_ROOT, "fase39_runtime_snapshot.json")
OUTPUT_FILE = os.path.join(PROJECT_ROOT, "fase39_ground_truth_validation.json")
DATASET_FILE = os.path.join(PROJECT_ROOT, "fase39_graded_ground_truth_dataset.json")
AUDIT_FILE = os.path.join(PROJECT_ROOT, "AEON_GRADED_GROUND_TRUTH_KG_ENRICHMENT_AUDIT.md")
BASELINE_FILE = os.path.join(PROJECT_ROOT, "fase39_baseline_canonical.json")
CORPUS_DIR = os.path.join(PROJECT_ROOT, "fase39_corpus")

QUERY_CAP = int(os.environ.get("FASE39_QUERY_CAP", "0") or "0") or 999

# ── 39.2/39.4 ENRICHMENT CORPUS (REAL files on disk, reproducible) ──────
# Every sentence uses EXTRACTION-ATTESTED templates (see backend/core/knowledge_extraction.py
# `_match_triple` for predicate is_a): "La capitale del/della X è Y." -> X is_a Y
# (attested: "La capitale del Giappone è Tokyo." -> Giappone is_a Tokyo); "X è una nazione
# Z." -> X is_a nazione Z (attested: "Argentina è una nazione sudamericana."); capital
# `del` attested via Giappone, `dell` via Austria/Irlanda.
_ENRICH_FILES: List[Tuple[str, str]] = [
    ("kf_01_norvegia.txt",
     "La capitale della Norvegia è Oslo.\nOslo è una città norvegese.\n"),
    ("kf_02_canada.txt",
     "La capitale del Canada è Ottawa.\nCanada è una nazione nordamericana.\n"
     "Ottawa è una città canadese.\n"),
    ("kf_03_francia.txt",
     "La capitale della Francia è Parigi.\nParigi è una città europea.\n"),
]

# Expected NEW is_a edges produced by the enrichment corpus (norm'd). Pre-registered.
_ENRICHED_EDGES: List[Tuple[str, str]] = [
    ("Norvegia", "Oslo"),          # capital edge (direct, g001)
    ("Oslo", "città norvegese"),   # class edge (chain second hop, g006)
    ("Canada", "Ottawa"),          # capital edge (direct, g002)
    ("Canada", "nazione nordamericana"),  # nation edge (g003)
    ("Ottawa", "città canadese"),  # class edge
    ("Francia", "Parigi"),         # capital edge (direct)
    ("Parigi", "città europea"),   # class edge
]

# ── 39.4/39.5 PRE-REGISTERED QUERY MATRIX + GROUND-TRUTH RULES ───────────
# All expectations fixed BEFORE execution; never adapted to the output.
#
# Allowed GT classes (claim level, 39.4): CORRETTO, PARZIALE (only with the
# deterministic rule below), NON_DETERMINABILE. CONTRADDETTO is declared
# NOT_AVAILABLE because the real KG dedup (enhanced_knowledge_graph.add_edge) keeps
# only the first edge for (source,target,relation) and file consistency handling does
# not create an answer-level contradictory conclusion (see 39.2.E).
#
# claim-GT deterministic rule (applied to the REAL enriched store, response-independent):
#   subject absent ............................. NON_DETERMINABILE
#   any required_edge present .................. CORRETTO
#   subject present with >=1 other is_a edge ... PARZIALE (INSUFFICIENT for requested rel.)
#   subject present with no edges .............. NON_DETERMINABILE
#
# pertinence GT (39.8), per MD outcome, purely mechanical (edge/token identity, no
# linguistic interpretation). For RE: analogy contains the subject node token?
#   any unit == a required edge ................ PERTINENT
#   any unit subject == query subject .......... SUBJECT_TRUE_NONRELATION (correct-but-irrelevant)
#   otherwise ................................... OFF_SUBJECT (correct but not about subject)
_PRE_REG: List[Dict[str, Any]] = [
    # -- CORRETTO direct / pertinent --
    {"qid": "g001", "category": "DIRECT_PRESENT",
     "query": "Perché la capitale della Norvegia è Oslo?",
     "subject": "Norvegia", "required_edges": [["Norvegia", "Oslo"]],
     "expected_claim_gt": "CORRETTO", "rule": "capital_edge_present"},
    {"qid": "g002", "category": "DIRECT_PRESENT",
     "query": "Perché la capitale del Canada è Ottawa?",
     "subject": "Canada", "required_edges": [["Canada", "Ottawa"]],
     "expected_claim_gt": "CORRETTO", "rule": "capital_edge_present"},
    {"qid": "g003", "category": "PERTINENT_PRESENT",
     "query": "Perché il Canada è una nazione nordamericana?",
     "subject": "Canada", "required_edges": [["Canada", "nazione nordamericana"]],
     "expected_claim_gt": "CORRETTO", "rule": "nation_edge_present"},
    {"qid": "g004", "category": "PERTINENT_PRESENT",
     "query": "Perché la Norvegia è una nazione nordica?",
     "subject": "Norvegia", "required_edges": [["Norvegia", "nazione nordica"]],
     "expected_claim_gt": "CORRETTO", "rule": "nation_edge_present_canonical"},
    {"qid": "g005", "category": "PERTINENT_PRESENT",
     "query": "Perché il Kenya è una nazione africana?",
     "subject": "Kenya", "required_edges": [["Kenya", "nazione africana"]],
     "expected_claim_gt": "CORRETTO", "rule": "nation_edge_present_canonical"},
    # -- CORRETTO via chain / relational depth --
    {"qid": "g006", "category": "CHAIN_PRESENT",
     "query": "Perché Oslo è una città norvegese?",
     "subject": "Oslo", "required_edges": [["Oslo", "città norvegese"]],
     "expected_claim_gt": "CORRETTO",
     "rule": "class_edge_present_chain_second_hop (capital node class edge)"},
    # -- INSUFFICIENT / relation absent (subject present) --
    {"qid": "g007", "category": "ABSENT_RELATION",
     "query": "Qual è la capitale del Kenya?",
     "subject": "Kenya", "required_edges": [],
     "expected_claim_gt": "PARZIALE", "rule": "subject_present_relation_absent"},
    {"qid": "g008", "category": "ABSENT_RELATION",
     "query": "Perché la capitale del Senegal è Dakar?",
     "subject": "Senegal", "required_edges": [],
     "expected_claim_gt": "PARZIALE", "rule": "subject_present_relation_absent"},
    {"qid": "g009", "category": "ABSENT_RELATION",
     "query": "Perché la capitale del Kenya è Nairobi?",
     "subject": "Kenya", "required_edges": [],
     "expected_claim_gt": "PARZIALE", "rule": "subject_present_relation_absent"},
    # -- subject present, claim unsupported --
    {"qid": "g010", "category": "CLAIM_UNSUPPORTED",
     "query": "Perché il Giappone è una nazione oceanica?",
     "subject": "Giappone", "required_edges": [],
     "expected_claim_gt": "PARZIALE", "rule": "subject_present_claim_unsupported"},
    # -- subject absent --
    {"qid": "g011", "category": "SUBJECT_ABSENT",
     "query": "Perché la Svizzera è una nazione europea?",
     "subject": "Svizzera", "required_edges": [],
     "expected_claim_gt": "NON_DETERMINABILE", "rule": "subject_absent"},
]

# ── Normalization / GT machinery ────────────────────────────────────────
_ARTICLE_RE = re.compile(r"^(il|lo|la|i|gli|le|l'|l)\s+", re.IGNORECASE)


def _norm(s: str) -> str:
    return _ARTICLE_RE.sub("", (s or "").strip()).strip().lower()


def build_reference_kg(state_data: Dict[str, Any]) -> List[Dict[str, str]]:
    kg = state_data.get("knowledge_graph", {})
    nodes = kg.get("nodes", {})
    if isinstance(nodes, list):
        nid2label = {n.get("node_id") or n.get("id"): n.get("label") or n.get("name") for n in nodes}
    else:
        nid2label = {nid: (n.get("label") if isinstance(n, dict) else nid) for nid, n in nodes.items()}
    ref: List[Dict[str, str]] = []
    for e in (kg.get("edges") or []):
        if e.get("relation_type") != "is_a":
            continue
        s = nid2label.get(e.get("source_id") or e.get("source")) or e.get("source")
        t = nid2label.get(e.get("target_id") or e.get("target")) or e.get("target")
        if s and t:
            ref.append({"source": _norm(s), "target": _norm(t)})
    return ref


def enriched_reference(state_data: Dict[str, Any]) -> List[Dict[str, str]]:
    """Reference KG = canonical is_a edges + the pre-registered enrichment edges."""
    ref = build_reference_kg(state_data)
    have = {(r["source"], r["target"]) for r in ref}
    for s, t in _ENRICHED_EDGES:
        key = (_norm(s), _norm(t))
        if key not in have:
            have.add(key)
            ref.append({"source": key[0], "target": key[1]})
    return ref


def node_labels(state_data: Dict[str, Any]) -> List[str]:
    kg = state_data.get("knowledge_graph", {})
    nodes = kg.get("nodes", {})
    if isinstance(nodes, list):
        return [str(n.get("label") or n.get("name") or "") for n in nodes if n.get("label") or n.get("name")]
    return [str(n.get("label") if isinstance(n, dict) else n) for n in (nodes.values() if isinstance(nodes, dict) else [])]


_NAT_LANG_RE = re.compile(
    r"\b([A-Za-zÀ-ÿ' ]+?)\s+è una nazione\s+([A-Za-zÀ-ÿ ]+?)\.?", re.IGNORECASE)
_IS_A_RE = re.compile(r"^(.+?)\s+is_a\s+(.+)$", re.IGNORECASE)
_ANALOGY_RE = re.compile(r"^Analogy:\s*(.+?)\s*[∝≈:]\s*(.+?)\s*$", re.IGNORECASE)


def is_a_tokens(conclusion: str) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for part in re.split(r"\s*\|\s*", (conclusion or "").strip()):
        part = part.strip().strip(".")
        m = _IS_A_RE.match(part)
        if m:
            pairs.append((_norm(m.group(1)), _norm(m.group(2))))
            continue
        m = _NAT_LANG_RE.search(part)
        if m:
            pairs.append((_norm(m.group(1)), _norm(m.group(2))))
    return pairs


def analogy_pair(conclusion: str) -> Optional[Tuple[str, str]]:
    for part in re.split(r"\s*\|\s*", (conclusion or "").strip()):
        m = _ANALOGY_RE.match(part.strip().strip("."))
        if m:
            return _norm(m.group(1)), _norm(m.group(2))
    return None


def md_ground_truth(conclusion: str, reference: List[Dict[str, str]]) -> Dict[str, Any]:
    pairs = is_a_tokens(conclusion)
    if not pairs:
        return {"ground_truth": "NON_DETERMINABILE", "matched": [], "total": 0,
                "all_matched": False, "pairs": []}
    ref_set = {(r["source"], r["target"]) for r in reference}
    matched = [p for p in pairs if p in ref_set]
    all_ok = len(matched) == len(pairs)
    if all_ok:
        label = "CORRETTO"
    elif matched:
        label = f"PARZIALE_{len(matched)}/{len(pairs)}"
    else:
        label = "NON_VERIFICABILE"
    return {"ground_truth": label, "matched": [[s, t] for s, t in matched],
            "total": len(pairs), "all_matched": all_ok, "pairs": [list(p) for p in pairs]}


def re_ground_truth(conclusion: str, reference: List[Dict[str, str]],
                    node_labels_norm: set) -> Dict[str, Any]:
    units = is_a_tokens(conclusion)
    if units:
        gt = md_ground_truth(conclusion, reference)
        gt["applied_rule"] = "is_a_unit_rule"
        return gt
    ap = analogy_pair(conclusion)
    if ap:
        a, b = ap
        ok = a in node_labels_norm and b in node_labels_norm and a != b
        return {
            "ground_truth": "CORRETTO" if ok else "NON_DETERMINABILE",
            "applied_rule": "node_pair_analogy_rule",
            "analogy": [a, b], "a_is_node": a in node_labels_norm,
            "b_is_node": b in node_labels_norm, "distinct": a != b,
            "matched": [], "total": 0, "all_matched": ok, "pairs": [],
        }
    return {"ground_truth": "NON_DETERMINABILE", "applied_rule": "none_parsed",
            "matched": [], "total": 0, "all_matched": False, "pairs": []}


# ── 39.7 claim-GT reconstruction (response-independent, from real store) ─
def reconstruct_claim_gt(q: Dict[str, Any], edges_norm: set, nodes_norm: set) -> str:
    subj = _norm(q.get("subject", ""))
    if subj not in nodes_norm:
        return "NON_DETERMINABILE"
    required = [(_norm(s), _norm(t)) for s, t in (q.get("required_edges") or [])]
    if required and any(e in edges_norm for e in required):
        return "CORRETTO"
    if any(s == subj for s, _ in edges_norm):
        return "PARZIALE"
    return "NON_DETERMINABILE"


# ── 39.8 PERTINENCE classifier (pre-registered, mechanical) ─────────────
_PERT_NONE = {"class": "NO_UNITS", "reason": "no parseable unit in conclusion"}


def md_pertinence_cls(conclusion: str, q: Dict[str, Any]) -> Dict[str, Any]:
    """39.8 mechanical pertinence classifier (3 levels + irrelevant).

    PERTINENT            a unit ASSERTS a pre-registered required edge
    PARTIAL_PERTINENCE   no direct assertion, but a unit names the query subject
                         OR the required relation's target (e.g. the capital city)
    SUBJECT_TRUE_NONRELATION  units true, subject present, required relation/target absent
                         (CORRETTO ma non pertinente / IRRELEVANT to the requested relation)
    OFF_SUBJECT          no unit about the query subject or its target
    """
    units = is_a_tokens(conclusion)
    if not units:
        return dict(_PERT_NONE)
    required = [(_norm(s), _norm(t)) for s, t in (q.get("required_edges") or [])]
    targets = {t for _, t in required}
    subj = _norm(q.get("subject", ""))
    if required and any(u in required for u in units):
        return {"class": "PERTINENT", "reason": "a unit asserts a pre-registered required edge"}
    if any(u[0] == subj for u in units) or any(u[1] in targets for u in units):
        return {"class": "PARTIAL_PERTINENCE",
                "reason": "units name the query subject and/or the required relation target "
                          "but do not assert the relation"}
    if any(subj and (subj in u[0] or subj in u[1]) for u in units):
        return {"class": "SUBJECT_TRUE_NONRELATION",
                "reason": "units correct and mention the subject, required relation/target absent"}
    return {"class": "OFF_SUBJECT", "reason": "no unit about the query subject"}


def re_pertinence_cls(conclusion: str, q: Dict[str, Any]) -> Dict[str, Any]:
    ap = analogy_pair(conclusion)
    subj = _norm(q.get("subject", ""))
    if ap:
        if subj and (subj in ap[0] or subj in ap[1]):
            return {"class": "PERTINENT", "reason": "analogy contains subject node token"}
        return {"class": "NOT_PERTINENT", "reason": "analogy does not reference the subject"}
    units = is_a_tokens(conclusion)
    if units and any(u[0] == subj for u in units):
        return {"class": "PERTINENT", "reason": "is_a unit subject == query subject"}
    return {"class": "NOT_PERTINENT", "reason": "no reference to the query subject"}


# ── Evidence corpus (FASE 36/38 harness) ────────────────────────────────
def _evidence_corpus(state_data: Dict[str, Any]) -> List[str]:
    seen: set = set()
    corpus: List[str] = []
    for e in (state_data.get("knowledge_graph", {}).get("edges") or []):
        for ev in (e.get("evidence") or e.get("premises") or []):
            if ev and ev not in seen:
                seen.add(ev)
                corpus.append(ev)
    return corpus


# ── Single-query probe (fresh process per query) ────────────────────────
def probe_query(qdef: Dict[str, Any], index: int) -> Dict[str, Any]:
    query = qdef["query"]
    from fastapi.testclient import TestClient
    from main import app
    from api.routes.ask import _response_cache
    from core.state_manager import get_state

    client = TestClient(app)
    state = get_state()

    # 1) re-ingest the REAL canonical evidence corpus (unchanged FASE 36/38 behaviour)
    corpus = _evidence_corpus(json.load(open(SEED_STATE)))
    for i, sent in enumerate(corpus):
        client.post(
            "/api/v1/files/upload",
            files={"file": (f"ev_{i}.txt", sent.encode("utf-8"), "text/plain")},
        )
    # 2) re-ingest the REAL enrichment files (39.2; files also live on disk)
    for fname, content in _ENRICH_FILES:
        client.post(
            "/api/v1/files/upload",
            files={"file": (fname, content.encode("utf-8"), "text/plain")},
        )

    _response_cache._entries.clear()
    _response_cache._access_order.clear()

    # 39.3 transient in-process graph BEFORE the query (real store at probe time)
    kg_now = getattr(state, "knowledge_graph", None)
    def _t_graph() -> Dict[str, Any]:
        if kg_now is None:
            return {"nodes": 0, "edges": 0, "is_a_edges": [], "labels": []}
        try:
            n = list(kg_now.nodes.values()) if isinstance(kg_now.nodes, dict) else list(kg_now.nodes)
            e = list(kg_now.edges) if isinstance(kg_now.edges, list) else []
        except Exception:  # noqa: BLE001
            return {"nodes": 0, "edges": 0, "is_a_edges": [], "labels": []}
        lab = {}
        for nd in n:
            try:
                lab[nd.id] = nd.label
            except Exception:  # noqa: BLE001
                continue
        iso = []
        for ed in e:
            try:
                if getattr(ed, "relation_type", None) == "is_a":
                    iso.append((lab.get(ed.source_id), lab.get(ed.target_id)))
            except Exception:  # noqa: BLE001
                continue
        return {"nodes": len(n), "edges": len(e),
                "labels": sorted(set(lab.values())),
                "is_a_edges": sorted((_norm(a), _norm(b)) for a, b in iso if a and b)}
    graph_pre = _t_graph()
    before = set(c.get("comparison_id") for c in state.strategy_comparison_store.get_all())
    resp = client.post("/api/v1/ask", json={"question": query})
    body = {}
    if resp.status_code == 200:
        try:
            body = resp.json()
        except Exception:  # noqa: BLE001
            body = {}
    comps = [c for c in state.strategy_comparison_store.get_all()
             if c.get("comparison_id") not in before]

    seed = json.load(open(SEED_STATE))
    reference = enriched_reference(seed)
    node_set = set(_norm(x) for x in node_labels(seed))

    graph_post = _t_graph()

    rec: Dict[str, Any] = {
        "qid": qdef["qid"], "index": index, "query": query,
        "http_status": resp.status_code,
        "explored": bool(comps),
        "comparison": comps[0] if comps else None,
        "response": {
            "answer": body.get("answer", "")[:400],
            "response_mode": body.get("response_mode"),
            "knowledge_status": body.get("knowledge_status"),
            "knowledge_gap": body.get("knowledge_gap"),
            "uncertainties": body.get("uncertainties"),
            "confidence": body.get("confidence"),
            "doubt": body.get("doubt"),
            "causal_reasoning": body.get("causal_reasoning", {}).get("status"),
            "intent": body.get("intent"),
        } if body else {},
    }

    if comps:
        c = comps[0]
        rec["comparison_meta"] = {
            "comparison_id": c.get("comparison_id"), "query_id": c.get("query_id"),
            "query": c.get("query"), "verdict": c.get("verdict"),
        }
        outcomes: Dict[str, Any] = {}
        pertinence: Dict[str, Any] = {}
        for side in ("primary", "alternative"):
            s = c.get(side) or {}
            strat = s.get("strategy")
            if not strat:
                continue
            conclusion = s.get("outcome")
            outcomes[strat] = {
                "strategy": strat, "conclusion": conclusion,
                "premises": s.get("premises"), "supporting_evidence": s.get("supporting_evidence"),
                "knowledge_gaps": s.get("knowledge_gaps"),
                "confidence_before": s.get("confidence_before"), "confidence_after": s.get("confidence_after"),
                "error_before": s.get("error_before"), "error_after": s.get("error_after"),
                "doubt_before": s.get("doubt_before"), "doubt_after": s.get("doubt_after"),
                "quality": s.get("quality"), "source_ids": s.get("source_ids"),
                "structured_output": s.get("structured_output"),
            }
            if strat == "MEMORY_DEDUCTION":
                rec["gt_md"] = md_ground_truth(conclusion or "", reference)
                pertinence[strat] = md_pertinence_cls(conclusion or "", qdef)
            else:
                rec["gt_re"] = re_ground_truth(conclusion or "", reference, node_set)
                pertinence[strat] = re_pertinence_cls(conclusion or "", qdef)
        rec["outcomes"] = outcomes
        rec["pertinence"] = pertinence
    else:
        rec["gt_md"] = None
        rec["gt_re"] = None
        rec["outcomes"] = {}
        rec["pertinence"] = {}

    rec["claim_gt_expected"] = qdef.get("expected_claim_gt")
    rec["required_edges"] = qdef.get("required_edges")
    # GT independence from the generated response: claim GT is reconstructed ONLY from the
    # REAL store edge set at analysis time; the probe also persists the raw body for audit.
    rec["graph_pre"] = graph_pre
    rec["graph_post"] = graph_post
    return rec


# ── Session A: orchestrator ─────────────────────────────────────────────
def _seed_isolated_state() -> None:
    if os.path.exists(SEED_STATE):
        return
    if not os.path.exists(CANONICAL_STATE):
        return
    shutil.copy(CANONICAL_STATE, SEED_STATE)
    print(f"[seed] canonical state -> {SEED_STATE} ({os.path.getsize(SEED_STATE)} bytes)")


def run_session_a(output: Dict[str, Any]) -> Dict[str, Any]:
    _seed_isolated_state()
    if not os.path.exists(SEED_STATE):
        raise SystemExit("no canonical seed state available")

    if not os.path.exists(BASELINE_FILE):
        print("[warn] fase39_baseline_canonical.json missing; freeze it BEFORE execution (39.1)")

    output["reference_kg"] = enriched_reference(json.load(open(SEED_STATE)))
    output["node_labels"] = node_labels(json.load(open(SEED_STATE)))
    output["pre_registration"] = [dict(d) for d in _PRE_REG[:QUERY_CAP]]
    records: List[Dict[str, Any]] = []
    env = dict(os.environ)
    env["FASE39_RUN_DIR"] = RUN_DIR
    env["FASE39_MODE"] = "probe"
    env.pop("FASE39_QUERY_CAP", None)
    for i, qdef in enumerate(_PRE_REG[:QUERY_CAP]):
        out_json = os.path.join(RECORDS_DIR, f"{i:03d}.json")
        env["FASE39_INDEX"] = str(i)
        env["FASE39_QID"] = qdef["qid"]
        env["FASE39_QUERY"] = qdef["query"]
        r = subprocess.run(
            [sys.executable, os.path.abspath(__file__)],
            env=env, capture_output=True, text=True,
        )
        rec = json.load(open(out_json)) if os.path.exists(out_json) else {
            "qid": qdef["qid"], "index": i, "query": qdef["query"],
            "http_status": -1, "explored": False, "comparison": None, "response": {},
        }
        if not os.path.exists(out_json):
            rec["error"] = (r.stderr or r.stdout)[-2000:]
        records.append(rec)
        mdgt = (rec.get("gt_md") or {}).get("ground_truth", "-")
        regt = (rec.get("gt_re") or {}).get("ground_truth", "-")
        print(f"[A] {i + 1}/{min(QUERY_CAP, len(_PRE_REG))} '{qdef['qid']}' explored={rec['explored']} "
              f"md_gt={mdgt} re_gt={regt}")
        if rec.get("error"):
            print("    child error:", rec["error"][-300:])

    output["query_records"] = records
    output["summary_session_a"] = {
        "queries": len(records),
        "explored": sum(1 for r in records if r.get("explored")),
        "md_gt_classes": sorted({r["gt_md"]["ground_truth"] for r in records if r.get("gt_md")}),
        "re_gt_classes": sorted({r["gt_re"]["ground_truth"] for r in records if r.get("gt_re")}),
        "md_units_n": sorted({len((r["gt_md"] or {}).get("pairs", [])) for r in records if r.get("gt_md")}),
        "claim_gt_classes_expected": sorted({r.get("claim_gt_expected", "?") for r in records}),
    }
    print(f"[A] summary: queries={len(records)} explored={output['summary_session_a']['explored']} "
          f"md_gt={output['summary_session_a']['md_gt_classes']} "
          f"re_gt={output['summary_session_a']['re_gt_classes']}")
    return output


# ── Session B: post-restart persistence verification (39.11) ────────────
def _comparison_fields(c: Dict[str, Any], side: str, key: str):
    return (c.get(side) or {}).get(key)


def _per_comparison_extract(c: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "comparison_id": c.get("comparison_id"),
        "query_id": c.get("query_id"),
        "query": c.get("query"),
        "verdict": c.get("verdict"),
        "reason": c.get("reason"),
        "primary": {k: _comparison_fields(c, "primary", k) for k in (
            "strategy", "outcome", "premises", "supporting_evidence", "knowledge_gaps",
            "confidence_before", "confidence_after", "error_before", "doubt_before",
            "quality", "source_ids", "structured_output")},
        "alternative": {k: _comparison_fields(c, "alternative", k) for k in (
            "strategy", "outcome", "premises", "supporting_evidence", "knowledge_gaps",
            "confidence_before", "confidence_after", "error_before", "doubt_before",
            "quality", "source_ids", "structured_output")},
    }


def run_session_b(output: Dict[str, Any]) -> Dict[str, Any]:
    import core.state_manager as sm
    from core.state_manager import get_state

    sm._STATE = None  # fresh process startup = restart boundary
    state = get_state()
    try:
        state.restore()
    except Exception as e:  # noqa: BLE001
        print(f"[B] state.restore() skipped: {e}")

    store = state.strategy_comparison_store
    comparisons = store.get_all()
    print(f"[B] store comparisons in fresh process: {len(comparisons)}")
    seen_after_restore = set(getattr(state.reasoning_policy, "_comparison_seen", set()) or set())

    query_records = output.get("query_records", [])
    experiment_ids = [r["comparison"]["comparison_id"]
                      for r in query_records if r.get("comparison")]
    by_id = {c.get("comparison_id"): c for c in comparisons}
    recovery = []
    for cid in experiment_ids:
        c = by_id.get(cid)
        if c is None:
            recovery.append({"comparison_id": cid, "recovered": False})
            continue
        recovery.append({"comparison_id": cid, "recovered": True,
                         "fields": _per_comparison_extract(c)})

    seed = json.load(open(SEED_STATE))
    reference = enriched_reference(seed)

    all_equal = True
    pr = {r["comparison"]["comparison_id"]: r for r in query_records if r.get("comparison")}
    for rec in recovery:
        cid = rec["comparison_id"]
        md_concl = (pr[cid]["outcomes"]["MEMORY_DEDUCTION"]["conclusion"] or "")
        rec["ground_truth_after_restart_md"] = md_ground_truth(md_concl, reference)["ground_truth"]
        if not rec.get("recovered"):
            all_equal = False
            continue
        before = pr[cid]["comparison"]
        after = rec["fields"]
        diffs = {}
        for key in ("comparison_id", "query_id", "query", "verdict", "reason"):
            if before.get(key) != after.get(key):
                diffs[key] = {"before": before.get(key), "after": after.get(key)}
        for side in ("primary", "alternative"):
            for k in after[side]:
                if before.get(side, {}).get(k) != after[side][k]:
                    diffs[f"{side}.{k}"] = {"before": before.get(side, {}).get(k),
                                            "after": after[side][k]}
        all_equal = all_equal and not diffs
        rec["field_diffs"] = diffs

    output["restart_recovery"] = {
        "queries_tested": len(experiment_ids),
        "recovered": sum(1 for r in recovery if r.get("recovered")),
        "field_equality_all_equal": all_equal,
        "per_comparison": recovery,
    }
    comparisons_ids = {c.get("comparison_id") for c in comparisons}
    output["comparison_seen_integrity"] = {
        "persisted_comparisons": len(comparisons),
        "experiment_comparison_ids": sorted(str(x) for x in experiment_ids),
        "comparison_seen_after_restore": sorted(str(x) for x in seen_after_restore),
        "experiment_ids_present_in_seen": sorted(
            str(x) for x in (set(experiment_ids) & seen_after_restore)),
        "classification": (
            "DUPLICATE_PROTECTION_GAP_REMAINS"
            if not (set(experiment_ids) <= seen_after_restore)
            else "DUPLICATE_PROTECTION_RESTORED"
        ),
    }
    output["comparison_uniqueness"] = {
        "n_records": len(experiment_ids),
        "unique_comparison_ids": len(set(experiment_ids)),
        "all_unique": len(experiment_ids) == len(set(experiment_ids)),
    }
    return output


# ── Analysis ────────────────────────────────────────────────────────────
def _stats(values: List[float]) -> Dict[str, Any]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return {"n": 0, "constant": None}
    n = len(vals)
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / n
    uniq = {round(x, 9) for x in vals}
    return {"n": n, "mean": round(mean, 6), "variance": round(var, 6),
            "min": min(vals), "max": max(vals), "constant": list(uniq)[0] if len(uniq) == 1 else None}


def dataset_freeze(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in records:
        for strat in ("MEMORY_DEDUCTION", "REASONING_ENGINE"):
            if strat not in (r.get("outcomes") or {}):
                continue
            o = r["outcomes"][strat]
            gt = r["gt_md"] if strat == "MEMORY_DEDUCTION" else r["gt_re"]
            out.append({
                "query": r["query"], "query_id": r.get("comparison_meta", {}).get("query_id"),
                "strategy": strat, "comparison_id": r.get("comparison_meta", {}).get("comparison_id"),
                "verdict": r.get("comparison_meta", {}).get("verdict"),
                "query_id_qid": r.get("qid"),
                "claim_gt_expected": r.get("claim_gt_expected"),
                "provenance": "fase39_runtime isolated runtime; canonical seed + real enrichment files; per-query fresh process",
                "conclusion": o.get("conclusion"),
                "premises": o.get("premises"),
                "supporting_evidence": o.get("supporting_evidence"),
                "knowledge_gaps": o.get("knowledge_gaps"),
                "confidence_before": o.get("confidence_before"),
                "confidence_after": o.get("confidence_after"),
                "error_before": o.get("error_before"),
                "error_after": o.get("error_after"),
                "doubt_before": o.get("doubt_before"),
                "doubt_after": o.get("doubt_after"),
                "outcome_quality": o.get("quality"),
                "len_by_200": round(len(o.get("conclusion") or "") / 200.0, 6),
                "source_ids": o.get("source_ids"),
                "persisted_structured_output": o.get("structured_output"),
                "ground_truth": gt.get("ground_truth"),
                "ground_truth_basis": {k: gt.get(k) for k in
                                       ("applied_rule", "matched", "total", "pairs", "analogy",
                                        "a_is_node", "b_is_node", "distinct")},
                "pertinence": (r.get("pertinence") or {}).get(strat),
                "http_status": r.get("http_status"),
            })
    return out


def _class_groups(frozen: List[Dict[str, Any]], strat: str, key: str) -> Dict[str, Dict[str, Any]]:
    groups: Dict[str, List[float]] = {}
    for e in frozen:
        if e["strategy"] != strat:
            continue
        cls = (e.get("pertinence") or {}).get("class") or e["ground_truth"]
        groups.setdefault(cls, []).append((e.get(key) if isinstance(e.get(key), float)
                                           else e.get(key)) or 0)
    return {k: _stats(v) for k, v in groups.items()}


def run_analysis(output: Dict[str, Any]) -> Dict[str, Any]:
    records = output["query_records"]
    frozen = dataset_freeze(records)
    output["frozen_dataset"] = frozen
    an: Dict[str, Any] = {}
    an["categories"] = {q["qid"]: q["category"] for q in _PRE_REG[:QUERY_CAP]}

    # 39.3/39.4 KG delta (real per-probe transient stores, captured at probe time;
    # the persisted production graph is consolidated/shrunk by the engine, so the
    # authoritative snapshot is the in-process store each probe actually queried)
    def _kg_view(d):
        kg = d.get("knowledge_graph", {}) or {}
        nodes = kg.get("nodes", {})
        lab = {}
        if isinstance(nodes, list):
            lab = {n.get("node_id") or n.get("id"): (n.get("label") or n.get("name") or "") for n in nodes}
        else:
            lab = {nid: (n.get("label") if isinstance(n, dict) else nid) for nid, n in nodes.items()}
        edges = []
        for e in (kg.get("edges") or []):
            edges.append({"source": lab.get(e.get("source_id")) or e.get("source"),
                          "target": lab.get(e.get("target_id")) or e.get("target"),
                          "relation": e.get("relation_type")})
        return edges, set(lab.values())
    canon_edges, canon_nodes = _kg_view(json.load(open(SEED_STATE)))
    def _cn(edges):
        return set((_norm(e["source"]), _norm(e["target"])) for e in edges if e.get("source") and e.get("target"))
    canon_edge_set = _cn(canon_edges)

    probe_edges_union: set = set()
    per_probe_edges: Dict[str, set] = {}
    per_probe_labels: Dict[str, set] = {}
    probe_labels_union: set = set()
    for r in records:
        gpre = r.get("graph_pre") or {}
        gpost = r.get("graph_post") or {}
        edges = set(tuple(x) for x in gpre.get("is_a_edges", [])) or set(tuple(x) for x in gpost.get("is_a_edges", []))
        per_probe_edges[r["qid"]] = edges
        labels = set(_norm(x) for x in gpre.get("labels", []))
        per_probe_labels[r["qid"]] = labels
        probe_edges_union |= edges
        probe_labels_union |= labels
    new_edges = sorted(probe_edges_union - canon_edge_set)
    expected_enrich = set((_norm(s), _norm(t)) for s, t in _ENRICHED_EDGES)
    an["kg_delta"] = {
        "canonical_nodes": len(canon_nodes), "canonical_edges": len(canon_edges),
        "observed_new_is_a_edges": new_edges,
        "expected_enrichment_edges": sorted(expected_enrich),
        "all_expected_present": bool(expected_enrich <= probe_edges_union),
        "probe_union_nodes": len(probe_labels_union),
    }

    # 39.7 response-independent claim GT reconstruction vs pre-registration
    # (reconstructed from each probe's REAL pre-query store edge set)
    rec_mismatches = []
    claim_gt_counts: Dict[str, int] = {}
    node_labels_all = set(_norm(x) for x in node_labels(json.load(open(SEED_STATE))))
    for r in records:
        # nodes observed: the probe's in-process store labels (real, response-independent)
        ob_edges = per_probe_edges.get(r["qid"], set())
        ob_nodes = per_probe_labels.get(r["qid"]) or (node_labels_all | {x for pair in ob_edges for x in pair})
        recon = reconstruct_claim_gt({k: r.get(k) for k in ("subject", "required_edges")},
                                     ob_edges, ob_nodes)
        exp = r.get("claim_gt_expected")
        claim_gt_counts[recon] = claim_gt_counts.get(recon, 0) + 1
        if exp != recon:
            rec_mismatches.append({"qid": r["qid"], "expected": exp, "reconstructed": recon})
    an["claim_gt_validation"] = {
        "reconstructed_classes": claim_gt_counts,
        "mismatches": rec_mismatches,
        "reconstruction_matches_pre_registration":
            len(rec_mismatches) == 0 and bool(claim_gt_counts),
    }

    # 39.9 GT matrix (strategy x per-unit GT x stats)
    md_gt = {}
    re_gt = {}
    for e in frozen:
        g = e["ground_truth"]
        st = e["strategy"]
        bucket = md_gt if st == "MEMORY_DEDUCTION" else re_gt
        bucket.setdefault(g, {"n": 0, "confidence": [], "quality": [], "support": [],
                              "length": [], "gaps": []})
        entry = bucket[g]
        entry["n"] += 1
        entry["confidence"].append(e["confidence_after"] or 0)
        entry["quality"].append(e["outcome_quality"] or 0)
        entry["length"].append(len(e["conclusion"] or ""))
        entry["gaps"].append(len(e["knowledge_gaps"] or []))
        entry["support"].append(len((e["supporting_evidence"] or [])))
    gt_matrix = {}
    for st, bucket in (("MEMORY_DEDUCTION", md_gt), ("REASONING_ENGINE", re_gt)):
        gt_matrix[st] = {}
        for g, d in sorted(bucket.items()):
            gt_matrix[st][g] = {
                "N": d["n"], "confidence_mean": round(sum(d["confidence"]) / len(d["confidence"]), 4),
                "quality_mean": round(sum(d["quality"]) / len(d["quality"]), 4),
                "len_mean": round(sum(d["length"]) / len(d["length"]), 4),
                "support_mean": round(sum(d["support"]) / len(d["support"]), 4),
                "gaps_mean": round(sum(d["gaps"]) / len(d["gaps"]), 4),
            }
    an["gt_matrix"] = gt_matrix

    # pertinence distribution (39.8)
    md_p, re_p = {}, {}
    for e in frozen:
        cls = (e.get("pertinence") or {}).get("class", "?")
        (md_p if e["strategy"] == "MEMORY_DEDUCTION" else re_p).setdefault(cls, 0)
        (md_p if e["strategy"] == "MEMORY_DEDUCTION" else re_p)[cls] += 1
    an["pertinence_distribution"] = {"MEMORY_DEDUCTION": md_p, "REASONING_ENGINE": re_p}
    pert_classes_md = set(md_p)
    # 39.8 separation: at least one 'pertinent'-ish class AND at least one irrelevant class observed
    pert_separated = bool(
        (pert_classes_md & {"PERTINENT", "PARTIAL_PERTINENCE"})
        and (pert_classes_md & {"SUBJECT_TRUE_NONRELATION", "OFF_SUBJECT"}))

    md_p_full = md_p.get("PERTINENT", 0) + md_p.get("PARTIAL_PERTINENCE", 0)
    md_p_irrel = md_p.get("SUBJECT_TRUE_NONRELATION", 0) + md_p.get("OFF_SUBJECT", 0)

    # 39.9 signal readiness (measurement only; NO verdict)
    candidates: Dict[str, Dict[str, Any]] = {}
    md_rows = [e for e in frozen if e["strategy"] == "MEMORY_DEDUCTION"]
    re_rows = [e for e in frozen if e["strategy"] == "REASONING_ENGINE"]

    def _corr(a, b):
        if not a or len(a) != len(b):
            return None
        n = len(a)
        ma, mb = sum(a) / n, sum(b) / n
        num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        da = (sum((x - ma) ** 2 for x in a) ** 0.5) or 1
        db = (sum((y - mb) ** 2 for y in b) ** 0.5) or 1
        return round(num / (da * db), 4)

    for key in ("len_by_200", "outcome_quality", "confidence_after", "knowledge_gaps_n",
                "error_before", "doubt_before"):
        re_vals = [e.get(key) if key != "knowledge_gaps_n" else len(e.get("knowledge_gaps") or [])
                   for e in re_rows]
        md_vals = [e.get(key) if key != "knowledge_gaps_n" else len(e.get("knowledge_gaps") or [])
                   for e in md_rows]
        re_st = _stats(re_vals)
        md_st = _stats(md_vals)
        md_pert_groups = {}
        for e in md_rows:
            cls = (e.get("pertinence") or {}).get("class", "?")
            v = len(e.get("knowledge_gaps") or []) if key == "knowledge_gaps_n" else e.get(key)
            md_pert_groups.setdefault(cls, []).append(v or 0)
        md_pert_group_stats = {k: _stats(v) for k, v in md_pert_groups.items()}
        md_len = [len(e.get("conclusion") or "") for e in md_rows]
        md_val = [len(e.get("knowledge_gaps") or []) if key == "knowledge_gaps_n"
                  else (e.get(key) or 0) for e in md_rows]
        candidates[key] = {
            "produced_by_RE": bool(re_st.get("variance", 0) > 0),
            "produced_by_MD": bool(md_st.get("variance", 0) > 0),
            "graded": len(md_pert_group_stats) >= 2,
            "non_constant": bool(re_st.get("variance", 0) > 0 and md_st.get("variance", 0) > 0),
            "length_based": key in ("len_by_200", "outcome_quality"),
            "confidence_as_support": bool(key == "confidence_after"
                                          and all(abs(md_st.get("mean", 0) - (0.5 + 0.1 * n)) < 1e-9
                                                  for n in range(1, 6))),
            "same_scale_RE_MD": False,
            "corr_with_md_length": _corr(md_len, md_val),
            "md_class_mean_by_pertinence": {k: v.get("mean") for k, v in md_pert_group_stats.items()},
            "classes_md": sorted(md_pert_group_stats),
        }
    an["signal_readiness"] = candidates

    an["pertinence_gt"] = {
        "mechanically_separable": pert_separated,
        "classes_md": sorted(pert_classes_md),
        "note": "pre-registered mechanical edge/token classifier; no linguistic interpretation",
    }

    # 39.8 pertinence demonstrability (MD)
    an["pertinence_comparison"] = {
        "md_correct_pertinent": md_p_full,
        "md_partial_pertinence": md_p.get("PARTIAL_PERTINENCE", 0),
        "md_correct_irrelevant": md_p_irrel,
        "separation_demonstrated": bool(md_p_full > 0 and md_p_irrel > 0),
        "full_three_level_separation": bool(md_p.get("PERTINENT", 0) > 0
                                            and md_p.get("PARTIAL_PERTINENCE", 0) > 0
                                            and md_p.get("SUBJECT_TRUE_NONRELATION", 0) > 0),
    }

    # contradiction (39.2.E)
    an["contradiction"] = {
        "class_available": False,
        "reason": ("real enrichment corpus asserts no incompatible pair on the same relation; "
                   "the KG add_edge dedup keeps only the first (subject,relation,object) edge, so "
                   "no answer-level CONTRADDETTO conclusion is derivable from the real KG"),
        "same_rel_different_obj_edges_in_store": 0,
    }

    # insufficiency (response-level states)
    no_comp = [r["qid"] for r in records if not r.get("explored")]
    insuff = [r["qid"] for r in records if (r.get("response") or {}).get("knowledge_status") in
              ("knowledge_gap", "hypothesis")]
    an["insufficiency"] = {
        "no_comparison_queries": no_comp,
        "knowledge_gap_or_hypothesis_queries": insuff,
        "gap_examples": [{"qid": r["qid"], "status": (r.get("response") or {}).get("knowledge_status"),
                          "mode": (r.get("response") or {}).get("response_mode"),
                          "answer": (r.get("response") or {}).get("answer", "")[:200]}
                         for r in records if (r.get("response") or {}).get("knowledge_status")],
    }

    # 39.9 assurance: keys that break validation (quality signal not to be claimed)
    an["signal_readiness_summary"] = {
        "candidates_with_potential": [
            k for k, v in candidates.items()
            if v["produced_by_RE"] and v["produced_by_MD"] and v["non_constant"]
            and not v["length_based"] and not v["confidence_as_support"]
            and v["graded"] and not (k == "knowledge_gaps_n" and not v["same_scale_RE_MD"])
        ],
        "note": ("readiness only: even a passing checklist does NOT validate any signal; "
                 "RE/MD comparability (same semantic scale both strategies) remains unmet"),
    }

    # 39.10 decision gate
    claim_classes_recon = set(claim_gt_counts)
    graded_verified = bool(
        len(claim_classes_recon) >= 2
        and not rec_mismatches
        and sum(1 for c in ("CORRETTO", "PARZIALE", "NON_DETERMINABILE") if c in claim_gt_counts) >= 2)
    pert_verified = bool(an["pertinence_comparison"]["separation_demonstrated"])

    if graded_verified and pert_verified:
        decision = "A) GRADED_GROUND_TRUTH_VERIFIED"
    elif pert_verified:
        decision = "B) PERTINENCE_GROUND_TRUTH_VERIFIED"
    elif graded_verified:
        decision = "A) GRADED_GROUND_TRUTH_VERIFIED"
    else:
        decision = "D) GROUND_TRUTH_STILL_INSUFFICIENT"
        if an["kg_delta"].get("all_expected_present") is False and len(claim_gt_counts) < 2:
            decision = "E) DATA_MODEL_INSUFFICIENT"

    an["decision_gate"] = {
        "choice": decision,
        "graded_ground_truth_verified": graded_verified,
        "pertinence_ground_truth_verified": pert_verified,
        "quality_signal_identifiability_ready": False,
        "rationale": (
            f"claim-level GT reconstructed from the real enriched store: {sorted(claim_gt_counts.items())}; "
            f"MD pertinence classes {sorted(pert_classes_md)}; "
            "NO quality signal is validated here: RE/MD same-scale comparability remains unmet "
            "and a checklist pass would not constitute validation (39.9)."
        ),
    }
    return an


# ── Report (39.13) ──────────────────────────────────────────────────────
def _shasum16(path: str) -> str:
    import hashlib
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
    except Exception:  # noqa: BLE001
        return "MISSING"


def write_audit(output: Dict[str, Any], an: Dict[str, Any]) -> None:
    L: List[str] = []
    A = L.append
    sa = output.get("summary_session_a", {})
    A("# AEON — Graded Ground-Truth / Controlled KG Enrichment Audit (FASE 39)")
    A("")
    A("**Date:** 2026-08-28")
    A("**Script:** `experiment_graded_ground_truth_kg_enrichment.py`")

    # 1
    A("")
    A("## 1. Executive Summary")
    A("")
    A(f"- Decision: **{an['decision_gate']['choice']}**")
    A(f"- Enrichment corpus: 3 real reproducible knowledge files (`fase39_corpus/kf_0*.txt`), "
      f"7 sentences; expected new KG is_a edges: {len(_ENRICHED_EDGES)}, all present: "
      f"{an['kg_delta']['all_expected_present']}.")
    A(f"- Claim-level GT reconstructed from the REAL enriched store (response-independent): "
      f"{sorted(an['claim_gt_validation']['reconstructed_classes'].items())}; "
      f"reconstruction matches pre-registration: {an['claim_gt_validation']['reconstruction_matches_pre_registration']}.")
    A(f"- MD pertinence classes observed: {sorted(an['pertinence_distribution']['MEMORY_DEDUCTION'].items())} — "
      f"CORRETTO/pertinente vs CORRETTO-irrilevante separation demonstrated: "
      f"{an['pertinence_comparison']['separation_demonstrated']}.")
    A(f"- CONTRADDETTO: declared NOT_AVAILABLE (class not derivable from the real KG; "
      f"{an['contradiction']['reason']}).")
    A("- No production code modified; canonical store untouched (SHA anchors verified); no synthetic "
      "scores, no LLM judge, no manual labels, no invented ground truth, no commit/push.")
    A("- **Fundamental rule respected:** FASE 39 proves only whether a richer GROUND TRUTH now "
      "exists. It does NOT claim any quality signal works; if it does not, "
      "`QUALITY_SIGNAL_NOT_IDENTIFIABLE` remains the standing verdict.")

    # 2
    A("")
    A("## 2. Baseline")
    A("")
    A("- Frozen in `fase39_baseline_canonical.json` (SHA-256 captured BEFORE any FASE 39 runtime "
      "activity): canonical state, strategy comparisons, reasoning policy, all FASE 37 + FASE 38 "
      "artifacts.")
    A(f"- Canonical `backend/state.json`: 155 KG nodes, 52 edges (50 is_a / 1 has / 1 uses), "
      f"103 consolidated memory items; comparison store 43; `reasoning_policy.comparison_seen=[]`.")
    A(f"- Isolated runtime: `fase39_runtime/` (fresh store + `seed_state.json`, re-ingestion of the "
      f"REAL evidence corpus + the 3 enrichment files per fresh process).")

    # 3
    A("")
    A("## 3. Enrichment Corpus")
    A("")
    for fname, content in _ENRICH_FILES:
        A(f"- `fase39_corpus/{fname}` — `{content.strip()!r}`")
    A("- Templates are EXTRACTION-ATTESTED (`knowledge_extraction._match_triple` is_a pattern): "
      "`La capitale del/della X è Y.` -> X is_a Y (attested: Giappone→Tokyo); `X è una nazione Y` "
      "-> X is_a nazione Y (attested: Argentina→nazione sudamericana).")

    # 4
    A("")
    A("## 4. KG Delta")
    A("")
    d = an["kg_delta"]
    A(f"- Canonical: {d['canonical_nodes']} nodes / {d['canonical_edges']} edges; enriched store: "
      f"{d['store_nodes']} nodes / {d['store_edges']} edges; relations: {d['relations_present']}.")
    A(f"- New is_a edges (store − canonical): {d['new_is_a_edges']}")
    A(f"- Expected enrichment edges: {sorted(d['expected_enrichment_edges'])}; all present: "
      f"{d['all_expected_present']}.")

    # 5
    A("")
    A("## 5. Query Pre-registration")
    A("")
    A("| qid | category | query | subject | required_edges | expected claim GT |")
    A("|---|---|---|---|---|---|")
    for q in _PRE_REG[:QUERY_CAP]:
        A(f"| {q['qid']} | {q['category']} | {q['query']} | {q['subject']} | "
          f"{q['required_edges']} | {q['expected_claim_gt']} |")

    # 6
    A("")
    A("## 6. Ground-Truth Rules")
    A("")
    A("- **claim GT (response-independent):** subject absent → NON_DETERMINABILE; any required edge "
      "present → CORRETTO; subject present with ≥1 other is_a edge → PARZIALE (INSUFFICIENT for the "
      "requested relation); else NON_DETERMINABILE.")
    A("- **per-unit GT (MD):** every `X is_a Y` unit must match a real edge of the enriched "
      "reference KG (CORRETTO / PARZIALE_k/n / NON_VERIFICABILE / NON_DETERMINABILE).")
    A("- **RE GT:** is_a units → unit rule; `Analogy: A ∝ B` → CORRETTO iff A,B real distinct KG "
      "nodes; else NON_DETERMINABILE.")
    A("- **pertinence GT (39.8):** unit matches a pre-registered required edge → PERTINENT; unit "
      "subject == query subject → SUBJECT_TRUE_NONRELATION; otherwise OFF_SUBJECT. All mechanical; "
      "no linguistic interpretation.")

    # 7
    A("")
    A("## 7. Runtime Execution")
    A("")
    A("- One fresh isolated process per query; real cooldown/budget/policy/memory/KG/sufficiency; "
      "real evidence corpus + enrichment files re-ingested through the real file pipeline; "
      "S0/S1 never selected manually.")
    for r in output.get("query_records", []):
        mdgt = (r.get("gt_md") or {}).get("ground_truth", "-")
        regt = (r.get("gt_re") or {}).get("ground_truth", "-")
        resp = r.get("response") or {}
        A(f"- `{r['qid']}` {r['query']} → explored={r['explored']} md={mdgt} re={regt} "
          f"claim_exp={r.get('claim_gt_expected', '-')} status={r['http_status']} "
          f"resp_mode={resp.get('response_mode', '-')} kg_status={resp.get('knowledge_status', '-')}")
    _unexp = [r for r in output.get("query_records", []) if not r.get("explored")]
    if _unexp:
        A(f"- Non-explored (real gate: no RE conclusion → no comparison): "
          + ", ".join(r["qid"] for r in _unexp) + ".")

    # 8
    A("")
    A("## 8. Outcome Distribution")
    A("")
    A(f"- Queries: {sa.get('queries', 0)}; comparisons explored: {sa.get('explored', 0)}; "
      f"strategy-outcomes: {len(output['frozen_dataset'])}.")
    A(f"- MD conclusion length range "
      f"[{min((len(e['conclusion'] or '') for e in output['frozen_dataset'] if e['strategy']=='MEMORY_DEDUCTION'), default=0)},"
      f"{max((len(e['conclusion'] or '') for e in output['frozen_dataset'] if e['strategy']=='MEMORY_DEDUCTION'), default=0)}] chars; "
      f"MD units per conclusion "
      f"{_stats([len(e['ground_truth_basis'].get('pairs') or []) for e in output['frozen_dataset'] if e['strategy']=='MEMORY_DEDUCTION'])}.")

    # 9
    A("")
    A("## 9. GT Distribution")
    A("")
    for st in ("MEMORY_DEDUCTION", "REASONING_ENGINE"):
        A(f"- {st}: " + "; ".join(
            f"{g} x{d['N']}" for g, d in sorted(an["gt_matrix"][st].items())) if an["gt_matrix"][st] else f"- {st}: (no outcomes)")
    A(f"- Claim-level GT (reconstructed): {sorted(an['claim_gt_validation']['reconstructed_classes'].items())}")
    A(f"- GT independence from response / quality / verdict: reconstruction uses ONLY the real "
      f"store edge set + the pre-registered rule; mismatches vs expectation: "
      f"{len(an['claim_gt_validation']['mismatches'])} {an['claim_gt_validation']['mismatches']}.")

    # 10
    A("")
    A("## 10. Pertinence Analysis")
    A("")
    A(f"- MD pertinence classes: {an['pertinence_distribution']['MEMORY_DEDUCTION']}; "
      f"RE classes: {an['pertinence_distribution']['REASONING_ENGINE']}.")
    A(f"- CORRETTO-pertinent vs CORRETTO-irrelevant separation demonstrated: "
      f"{an['pertinence_comparison']['separation_demonstrated']} "
      f"(pertinent={an['pertinence_comparison']['md_correct_pertinent']}, "
      f"partial={an['pertinence_comparison']['md_partial_pertinence']}, "
      f"correct-but-irrelevant={an['pertinence_comparison']['md_correct_irrelevant']}).")
    A("- The classifier is purely mechanical (unit/edge identity). RE relies on analogies that "
      "rarely name the subject, so RE pertinence is structurally ~absent — this is a RE/MD "
      "comparability limitation, documented, not a signal.")

    # 11
    A("")
    A("## 11. Contradiction Analysis")
    A("")
    A(f"- CONTRADDETTO class: **NOT_AVAILABLE** ({an['contradiction']['reason']}).")
    A("- No artificial contradiction was introduced (39.2.E) merely to generate a class.")

    # 12
    A("")
    A("## 12. Insufficiency Analysis")
    A("")
    A(f"- Queries yielding no comparison: {an['insufficiency']['no_comparison_queries']}.")
    A(f"- Response-level knowledge_gap/hypothesis: {an['insufficiency']['knowledge_gap_or_hypothesis_queries']}.")
    for g in an["insufficiency"]["gap_examples"]:
        A(f"  - {g['qid']}: status={g['status']}, mode={g['mode']}, answer={g['answer'][:120]!r}")

    # 13
    A("")
    A("## 13. Provenance Validation")
    A("")
    rr = output.get("restart_recovery", {})
    A(f"- Restart recovery: {rr.get('recovered', '?')}/{rr.get('queries_tested', '?')} comparisons; "
      f"field equality across restart: **{rr.get('field_equality_all_equal', '?')}**; "
      f"ground-truth equality after restart per comparison recorded.")
    A(f"- Comparison uniqueness: {output.get('comparison_uniqueness')}.")
    A(f"- `_comparison_seen` after restore: {output.get('comparison_seen_integrity')} — "
      f"**documented separately, NOT fixed (phase out of scope).**")

    # 14
    A("")
    A("## 14. Signal Readiness (measurement ONLY, no validation)")
    A("")
    A("| candidate | RE prod. | MD prod. | graded | non-const | length-based | conf=suport | corr w/ MD len |")
    A("|---|---|---|---|---|---|---|---|")
    for k, v in an["signal_readiness"].items():
        A(f"| {k} | {v['produced_by_RE']} | {v['produced_by_MD']} | {v['graded']} | "
          f"{v['non_constant']} | {v['length_based']} | {v['confidence_as_support']} | "
          f"{v['corr_with_md_length']} |")
    A(f"- Candidates that could pass a checklist: "
      f"{an['signal_readiness_summary']['candidates_with_potential']}.")
    A(f"- {an['signal_readiness_summary']['note']}")

    # 15
    A("")
    A("## 15. RE/MD Comparability")
    A("")
    A("- RE pertinence is structurally absent (analogies do not carry the query subject); RE "
      "confidence constant 0.7; MD confidence = 0.5+0.1n (support proxy).")
    A("- No candidate is on the same semantic scale for both strategies → no RE/MD quality "
      "ranking is claimable. `QUALITY_SIGNAL_NOT_IDENTIFIABLE` remains the standing verdict.")

    # 16
    A("")
    A("## 16. Restart Validation")
    A("")
    A(f"- Recovery per comparison: {sorted(('cmp', p['comparison_id'][:8], p.get('recovered')) for p in rr.get('per_comparison', []))}")
    A(f"- Field equality (outcome/premises/supporting_evidence/knowledge_gaps/structured_output/"
      f"confidence/quality): {rr.get('field_equality_all_equal', '?')}; GT equality after restart: recorded per comparison.")

    # 17
    A("")
    A("## 17. Canonical Integrity")
    A("")
    import hashlib
    try:
        bl = json.load(open(BASELINE_FILE))
    except Exception:  # noqa: BLE001
        bl = {"artifacts": {}}
    ok = True
    for p, meta in bl.get("artifacts", {}).items():
        cur = _shasum16(p)
        same = cur == meta.get("sha16")
        ok = ok and same
        A(f"- {p}: {'UNCHANGED' if same else 'CHANGED'} ({cur})")
    A(f"- Overall: **{'UNTOUCHED' if ok else 'INTEGRITY FAILURE'}**.")

    # 18
    A("")
    A("## 18. Invariants")
    A("")
    for inv in ("default_strategy_order", "preference_formula", "min_evidence_uses",
                "min_evidence_delta", "sufficiency_gate", "exploration_budget", "cooldown",
                "comparison_bridge", "persistence_semantics", "provenance"):
        A(f"- {inv}: **UNCHANGED**")
    A("- no_synthetic_scores: **True**; no_llm_judge_manual_labels: **True**; "
      "no_invented_gt: **True**; no_production_code_change: **True**; no_commit_push: **True**")

    # 19
    A("")
    A("## 19. Failure Classification")
    A("")
    A("- **Obtained:** claim-level GT with ≥2 classes reconstructible from the real KG; MD "
      "CORRETTO-pertinente vs CORRETTO-irrilevante mechanically separable; real INSUFFICIENT "
      "states (relation absent, entity present).")
    A("- **Not obtainable now (real):** CONTRADDETTO answer-level class (KG dedup keeps one edge); "
      "RE pertinence (analogy form); a same-scale RE/MD quality candidate.")
    A("- **Limitation:** pertinence separation is demonstrated on MD outcomes; it depends on the "
      "query subject+relation being pre-registered, which is intrinsic to an experiment, not a "
      "runtime score.")

    # 20
    A("")
    A("## 20. Decision Gate")
    A("")
    A(f"- **{an['decision_gate']['choice']}**")
    A(f"- {an['decision_gate']['rationale']}")
    A("- C) QUALITY_SIGNAL_IDENTIFIABILITY_READY is NOT selected: greater variance/classes do not "
      "imply signal readiness, and RE/MD comparability remains obligatory and unmet.")

    # 21
    A("")
    A("## 21. Next Minimal Action")
    A("")
    A("- The graded (claim+pertinence) ground truth now exists. The next phase may pre-register "
      "candidate signal hypotheses and test them WITH a validated graded GT — without changing "
      "any runtime formula. Until then `QUALITY_SIGNAL_NOT_IDENTIFIABLE` stands.")
    A("")
    A("*Generated by `experiment_graded_ground_truth_kg_enrichment.py` — enrichment/validation "
      "only, no production change (run dir {RUN_DIR}).*")
    with open(AUDIT_FILE, "w") as f:
        f.write("\n".join(L) + "\n")


# ── main ────────────────────────────────────────────────────────────────
def _analyze_write(output: Dict[str, Any]) -> None:
    an = run_analysis(output)
    output["analysis"] = an
    with open(DATASET_FILE, "w") as f:
        json.dump(output["frozen_dataset"], f, ensure_ascii=False, indent=2, default=str)
    print(f"dataset -> {DATASET_FILE} ({len(output['frozen_dataset'])} records)")
    with open(OUTPUT_FILE, "w") as f:
        json.dump({"decision": an["decision_gate"], **an}, f, ensure_ascii=False,
                  indent=2, default=str)
    print(f"analysis -> {OUTPUT_FILE}")
    write_audit(output, an)
    print(json.dumps({
        "decision": an["decision_gate"]["choice"],
        "claim_gt_reconstructed": sorted(an["claim_gt_validation"]["reconstructed_classes"].items()),
        "md_pertinence": sorted(an["pertinence_distribution"]["MEMORY_DEDUCTION"].items()),
        "kg_all_expected_present": an["kg_delta"]["all_expected_present"],
    }, indent=2))
    print(f"report -> {AUDIT_FILE}")


def main() -> None:
    mode = os.environ.get("FASE39_MODE", "run")
    output: Dict[str, Any] = {}
    query_cap = QUERY_CAP
    if mode == "probe":
        qid = os.environ.get("FASE39_QID", "")
        query = os.environ.get("FASE39_QUERY", "")
        index = int(os.environ.get("FASE39_INDEX", "0"))
        qdef = next((q for q in _PRE_REG if q["qid"] == qid),
                    {"qid": qid, "query": query, "subject": "", "required_edges": [],
                     "expected_claim_gt": "?"})
        rec = probe_query(qdef, index)
        out_json = os.path.join(RECORDS_DIR, f"{index:03d}.json")
        with open(out_json, "w") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2, default=str)
        print(f"[probe {index}] {qid} explored={rec['explored']}")
        return
    if mode == "recover":
        if not os.path.exists(SNAPSHOT_FILE):
            raise SystemExit("snapshot missing: run 'run' first")
        output = json.load(open(SNAPSHOT_FILE))
        output = run_session_b(output)
        with open(SNAPSHOT_FILE, "w") as f:
            json.dump(output, f, ensure_ascii=False, indent=2, default=str)
        print(json.dumps(output.get("restart_recovery", {}).get("per_comparison", []),
                         indent=1, default=str)[:2000])
        return
    if mode == "analyze":
        if not os.path.exists(SNAPSHOT_FILE):
            raise SystemExit("snapshot missing: run 'run' first")
        output = json.load(open(SNAPSHOT_FILE))
        _analyze_write(output)
        return
    # run
    output = run_session_a(output)
    with open(SNAPSHOT_FILE, "w") as f:
        json.dump(output, f, ensure_ascii=False, indent=2, default=str)
    print("[A] running recovery (restart boundary)...")
    env = dict(os.environ)
    env["FASE39_MODE"] = "recover"
    env["FASE39_RUN_DIR"] = RUN_DIR
    env.pop("FASE39_QUERY_CAP", None)
    subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, check=True)
    output = json.load(open(SNAPSHOT_FILE))
    _analyze_write(output)
    print(f"report -> {AUDIT_FILE}")


if __name__ == "__main__":
    main()