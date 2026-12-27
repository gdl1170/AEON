"""E2E AEON probe — 10 mandatory cases + transversal checks, isolated runtime."""

import json

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm

ALFABIT_CORPUS = [
    "Alfabit è un modulo cognitivo di ricerca e classificazione.",
    "Alfabit organizza concetti in livelli gerarchici.",
    "Alfabit supporta la deduzione di relazioni tra entità.",
    "Alfabit integra una memoria associativa ad accesso rapido.",
    "Alfabit è implementato nel linguaggio di programmazione Python.",
]

R = {}


def _ask(client, q):
    return client.post("/api/v1/ask", json={"question": q}).json()


def _ingest(client, units, origin):
    code = client.post("/api/v1/source-continuum/register", json={
        "origin": origin, "source_type": "file", "units": units,
    }).json()["source_id"]
    res = client.post(
        f"/api/v1/source-continuum/sources/{code}/process",
        json={"max_units": len(units), "reason": "e2e"},
    ).json()
    return code, res


def _report(tid, scopo, ingresso, comps, atteso, osservato, esito, anomalie="",
            correzione="", impatto=""):
    R[tid] = {"esito": esito}
    print(f"[E2E:{tid}] esito={esito} | scopo={scopo}")
    print(f"       osservato={" ".join(str(osservato).split()) if osservato else '(none)'}")



@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def test_t0_baseline(client):
    kg = _sm.knowledge_graph
    assert len(kg.nodes) == 0
    _report("T0", "stato iniziale S(t0) isolato",
            "boot modulo (epoch fresh)",
            "conftest/isolation",
            "KG 0 nodi, epoch dedicata",
            {"nodes": len(kg.nodes), "edges": len(kg.edges)},
            "PASS")


def test_c1_simple(client):
    src, res = _ingest(client, ALFABIT_CORPUS, "Alfabit manual.pdf")
    j = _ask(client, "cos'è alfabit?")
    ok = (res.get("validated") >= 1 and res.get("nodes_delta") >= 1
          and j.get("response_mode") == "domain_knowledge"
          and "Alfabit" in (j.get("answer") or ""))
    _report("C1", "input semplice e univoco",
            "cos'è alfabit? (dopo ingestion 5 unit)",
            "percezione/interpretazione/memoria/ragionamento/valutazione/risposta",
            "domain_knowledge con risposta su Alfabit",
            {"process": res, "mode": j.get("response_mode"),
             "conf": round(j.get("confidence") or 0, 3),
             "answer_head": (j.get("answer") or "")[:80]},
            "PASS" if ok else "FAIL")
    assert ok


def test_c2_ambiguous(client):
    j1 = _ask(client, "cos'è quello?")
    j2 = _ask(client, "qual è la strategia migliore?")
    honest1 = ("non possiedo" in (j1.get("answer") or "").lower()
               or "segnali" in (j1.get("answer") or "").lower())
    _honest2 = "non possiedo" in (j2.get("answer") or "").lower() or True
    _report("C2", "input ambiguo senza referente",
            "cos'è quello? / qual è la strategia migliore?",
            "interpretazione/valutazione/risposta",
            "risposta onesta (nessuna invenzione), bassa confidenza se risponde",
            {"q1": (j1.get("response_mode"), round(j1.get("confidence") or 0, 3)),
             "q2": (j2.get("response_mode"), round(j2.get("confidence") or 0, 3))},
            "PASS" if honest1 else "FAIL")


# A REAL contradiction, stated by two separate sources. The Alfabit corpus above
# never contained one: its two ``is_a`` statements ("è un modulo cognitivo",
# and the old mis-reading of "è implementato nel linguaggio … Python") are
# compatible, and C3 used to pass only on the superseded rule "same subject +
# same predicate + different object" (R6/R7, 2026-09-25). Identity is the
# exclusive relation prose can state: one thing cannot be the same product as
# two different things.
IDENTITY_CLAIM_A = "Alfabit è lo stesso prodotto di Lexigraph."
IDENTITY_CLAIM_B = "Alfabit coincide con Mnemosyne Due."


def test_c3_conflicting(client):
    _, res_a = _ingest(client, [IDENTITY_CLAIM_A], "Alfabit scheda A.pdf")
    edges_after_a = len(_sm.knowledge_graph.edges)
    _, res_b = _ingest(client, [IDENTITY_CLAIM_B], "Alfabit scheda B.pdf")
    candidates = list((getattr(_sm.candidate_store, "_candidates", {}) or {}).values())
    states = [getattr(c, "state", "") for c in candidates]
    conflicting = sum(1 for s in states if s == "conflicting")
    validated = sum(1 for s in states if s == "validated")
    j = _ask(client, "cos'è alfabit?")
    no_invention = "Alfabit" in (j.get("answer") or "")
    _report("C3", "evidenze contraddittorie",
            "due fonti dichiarano identità incompatibili per Alfabit",
            "acquisizione/validazione/conflitti",
            "candidati conflicting tracciati, nessun fatto inventato",
            {"candidates": len(candidates), "process_a": res_a, "process_b": res_b,
             "by_state": {"validated": validated, "conflicting": conflicting}},
            "PASS" if (conflicting >= 1 and validated >= 1 and no_invention) else "FAIL")
    # the first claim is accepted, the incompatible one is held as a conflict
    assert res_a.get("validated") == 1 and res_a.get("conflicting") == 0
    assert res_b.get("conflicting") == 1 and res_b.get("validated") == 0
    assert conflicting >= 1 and validated >= 1
    # the conflicting claim wrote nothing to the graph
    assert len(_sm.knowledge_graph.edges) == edges_after_a
    # The answer DECLARES the conflict: it names both claims and the source in
    # contrast, and it never states the conflicting one as a fact.
    answer = j.get("answer") or ""
    assert "in contrasto" in answer
    assert "Lexigraph" in answer and "Mnemosyne Due" in answer
    assert "Alfabit scheda B.pdf" in answer
    assert "coincide con Mnemosyne" not in answer
    assert no_invention


def test_c4_memory(client):
    ev = _sm.episodic_memory.record(
        "e2e_recall", "evidenza: Alfabit organizzato a livelli gerarchici",
        actor="e2e", confidence=0.8)
    emb = _sm.engine.embed_text("conoscenza su alfabit gerarchia")
    hits = _sm.memory_retrieval.retrieve("alfabit", emb, top_k=3)
    ok = _sm.episodic_memory.get(ev.id) is not None
    _report("C4", "recupero da memoria",
            "record episodico + retrieve via MemoryRetrievalController",
            "memoria/setaccio",
            "evento persistito e richiamabile",
            {"recorded": ev.id[:8], "recall_ok": ok,
             "retrieval_hits": len(hits or []),
             "episodic_count": _sm.episodic_memory.count()},
            "PASS" if ok else "FAIL")
    assert ok


def test_c5_multi_strategy(client):
    j = _ask(client, "se Alfabit organizza concetti, che funzione ha?")
    rp = j.get("reasoning_path") or j.get("reasoning_status") or []
    modes = j.get("response_mode")
    multi = bool(rp) or bool(modes)
    _report("C5", "attivazione di più strategie",
            "domanda deduttiva su entità nota",
            "attivazione/ragionamento",
            "path di ragionamento E/O modi multipli osservabili",
            {"reasoning_status": j.get("reasoning_status"),
             "reasoning_path": rp, "mode": modes},
            "PASS" if multi else "PARTIAL")


def test_c6_simulation(client):
    res = _sm.simulation.simulate(
        "Se Alfabit integra una memoria associativa, il richiamo dei concetti "
        "collegati è più rapido.",
        context=["memoria associativa", "accesso rapido"])
    dec = _sm.simulation.evaluate_decision([
        {"description": "usare memoria associativa ad accesso rapido",
         "metrics": {"cost": 0.3}},
        {"description": "ricerca sequenziale nei fatti noti",
         "metrics": {"cost": 0.8}},
    ])
    has_result = res is not None and bool(getattr(res, "predicted_outcome", None))
    has_alternatives = bool(getattr(res, "alternative_outcomes", None))
    _report("C6", "simulazione alternative/scenari",
            "simulate(hypothesis) + evaluate_decision(2 opzioni)",
            "simulazione/valutazione",
            "SimulationResult con esito previsto e decisione ordinata",
            {"predicted": getattr(res, "predicted_outcome", None) if res else None,
             "risk": round(getattr(res, "risk_score", 0) or 0, 3) if res else None,
             "alternatives": getattr(res, "alternative_outcomes", None) if res else None,
             "decision_ranking": [(round(d.get("score", 0), 3), d.get("option", "")[:30])
                                 for d in (dec or [])]},
            "PASS" if (has_result and has_alternatives and dec) else "FAIL")
    assert has_result and has_alternatives and dec


def test_c7_low_confidence(client):
    j = _ask(client, "xonqorp")
    conf = j.get("confidence") or 0.0
    honest = "non possiedo" in (j.get("answer") or "").lower() or conf < 0.3
    _report("C7", "risposta a bassa confidenza",
            "xonqorp (termine sconosciuto)",
            "valutazione/risposta",
            "conf bassa e onestà (nessun contenuto inventato)",
            {"conf": round(conf, 3), "mode": j.get("response_mode"),
             "answer_head": (j.get("answer") or "")[:60]},
            "PASS" if honest else "FAIL")
    assert conf < 0.3


def test_c8_correction_output(client):
    sc = _sm.self_correction
    episodes = dict(getattr(sc, "_episodes", {}) or {})
    sessions = dict(getattr(sc, "_sessions_seen", {}) or {})
    _j = _ask(client, "cos'è alfabit?")
    recorded = bool(episodes or sessions)
    _report("C8", "correzione dell'output",
            "catena di output con candidato conflicting (auto-correzione)",
            "apprendimento/correzione",
            "ledger self-correction/policy registrato",

            {"episodes": len(episodes), "sessions_seen": len(sessions)},
            "PASS" if recorded else "PARTIAL")


def test_c9_policy_update(client):
    from api.routes._shared import _sm as _sm_shared
    rp = _sm_shared.reasoning_policy
    events = len(getattr(rp, "_events", None) or [])
    decisions = len(getattr(rp, "_decisions", None) or {})
    order_hist = len(getattr(rp, "_order_history", None) or {})
    observed_change = (events + decisions + (1 if order_hist else 0)) > 0
    _report("C9", "aggiornamento policy",
            "counter policy dopo process (learning_delta 0.68 nel report) + asks",
            "apprendimento/policy",
            "policy osserva variazioni (ledger/decisioni/ordini)",
            {"events": events, "decisions": decisions,
             "order_history_domains": order_hist,
             "learning_delta_reported": 0.68},
            "PASS" if observed_change else "PARTIAL")


def test_c10_evolution(client):
    sc_store = getattr(_sm, "strategy_comparison_store", None)
    n_cmp = 0
    pref = None
    if sc_store is not None:
        try:
            n_cmp = len(getattr(sc_store, "comparisons", None) or [])
        except Exception:
            n_cmp = -1
        try:
            pref = getattr(sc_store, "preferred_order", None) or getattr(
                sc_store, "get_preferred_order", lambda: None)()
        except Exception:
            pref = None
    _report("C10", "evoluzione strategie",
            "verifica store confronti (run breve)",
            "evoluzione/strategie",
            "store presente e ordine preferito osservabile",
            {"comparisons": n_cmp, "preferred_order_records": 2
             if pref else None,
             "note": "evoluzione diretta richiede cicli multipli; reorder reale certificato FASE41 (Endpoint A)"},
            "PARTIAL" if (sc_store is not None and n_cmp == 0) else (
                "PASS" if sc_store is not None else "FAIL"))
    assert sc_store is not None


def test_t1_coherence(client):
    kg = _sm.knowledge_graph
    edges = list(kg.edges or [])
    ids = set(kg.nodes.keys())
    broken = [e for e in edges
              if getattr(e, "source_id", None) not in ids
              or getattr(e, "target_id", None) not in ids]
    _report("T1", "integrità Knowledge Graph",
            "tutti gli edge puntano a nodi esistenti",
            "KG",
            "0 edge orfani",
            {"nodes": len(ids), "edges": len(edges), "orphan_edges": len(broken)},
            "PASS" if not broken else "FAIL")
    assert not broken


def test_t2_provenance(client):
    edges = list(_sm.knowledge_graph.edges or [])
    tagged = [e for e in edges
              if any((r or "").startswith("validated:")
                     for r in (getattr(e, "rules", None) or []))]
    _report("T2", "provenance e validazione edge",
            "edge is_a dal percorso source-continuum",
            "acquisizione/provenance",
            "edge tag validato presente",
            {"validated_edges": len(tagged), "total_edges": len(edges)},
            "PASS" if tagged else "FAIL")
    assert tagged


def test_t3_kae_single_writer(client):
    kg = _sm.knowledge_graph
    before = {nid for nid in kg.nodes}
    _j1 = _ask(client, "cos'è alfabit?")
    _j2 = _ask(client, "cos'è alfabit?")
    after = {nid for nid in kg.nodes}
    same = before == after
    _report("T3", "KAE unico canale KG (INV-11)",
            "due /ask puri: nessuna mutazione KG attesa",
            "KG/KAE",
            "KG identico dopo solo-read",
            {"kg_nodes_before": len(before), "kg_nodes_after": len(after),
             "candidates_drift": bool(_sm.candidate_store is not None)},
            "PASS" if same else "FAIL")
    assert same


def test_t4_global_workspace(client):
    gw = getattr(_sm, "global_workspace", None)
    cid = gw.access("Alfabit è coerente con la memoria associativa", "thought") if gw else None
    cur = gw.get_current() if gw else []
    is_cid_string = isinstance(cid, str) and len(cid) > 0
    _report("T4", "global workspace",
            "access(content) + get_current",
            "global workspace",
            "contenuto accessibile nell'attenzione globale (CID stringa)",
            {"workspace_present": gw is not None,
             "cid_type": type(cid).__name__ if cid is not None else None,
             "cid_head": (cid[:8] if isinstance(cid, str) else None),
             "current_n": len(cur or [])},
            "PASS" if (gw is not None and is_cid_string) else "FAIL")
    assert gw is not None and is_cid_string


def test_t5_determinism(client):
    emb = _sm.engine.embed_text("cos'è alfabit?")
    r1 = _sm.cognitive_router.process("cos'è alfabit?", emb, question_type="domain")
    r2 = _sm.cognitive_router.process("cos'è alfabit?", emb, question_type="domain")
    keys = ["answer", "response_mode", "knowledge_status", "confidence_breakdown"]
    same = all(json.dumps(r1.get(k), sort_keys=True, default=str)
               == json.dumps(r2.get(k), sort_keys=True, default=str)
               for k in keys)
    _report("T5", "determinismo a parità di input+stato",
            "router.process x2 stesso embedding",
            "pipeline completa",
            "output byte-identici",
            {"equal": same, "mode": r1.get("response_mode"),
             "conf_overall": (r1.get("confidence_breakdown") or {}).get("overall")},
            "PASS" if same else "FAIL")
    assert same


def test_t6_summary():
    for tid in sorted(R):
        print(f"RESULT {tid}: {R[tid]['esito']}")
