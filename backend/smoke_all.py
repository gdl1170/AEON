"""End-to-end component smoke test: exercises every AEON component
through the API and reports pass/fail per component."""
import json
import time

from fastapi.testclient import TestClient

from main import app

client = TestClient(app, raise_server_exceptions=True)

RESULTS = []


def check(name, fn):
    t0 = time.time()
    try:
        r = fn()
        dt = time.time() - t0
        ok = r.status_code in (200, 201, 204)
        RESULTS.append((name, "OK" if ok else f"FAIL({r.status_code})", dt))
        if not ok:
            print(f"  body: {str(r.text)[:200]}")
    except Exception as e:
        RESULTS.append((name, f"ERROR({e})", time.time() - t0))


def get(path, **kw):
    return client.get(path, **kw)


def post(path, **kw):
    return client.post(path, json=kw)


# ── 1. Core cognitive ──
check("health", lambda: get("/health"))
check("ask: general", lambda: post("/api/v1/ask", question="che cosa sai di python?"))
check("ask: domain", lambda: post("/api/v1/ask", question="cosa conosci di python?"))
check("ask: self", lambda: post("/api/v1/ask", question="come ti chiami e cosa sei?"))
check("ask: unknown", lambda: post("/api/v1/ask", question="cos'è la calibrazione quantistica rmi?"))
check("ask: count", lambda: post("/api/v1/ask", question="quanti pianeti conosci?"))

# ── 2. Language ──
check("language: analyze", lambda: post("/api/v1/language/analyze", text="python è un linguaggio"))

# ── 3. Learning ──
check("learning: process", lambda: post("/api/v1/learning/process", content="Python è un linguaggio di programmazione interpretato e versatile, progettato per la leggibilità del codice.", source="document", source_quality=0.8))
check("learning: record", lambda: post("/api/v1/experience/record", event_type="question_answer", question="cos'è python", answer="un linguaggio", success=True))
check("experience: replay", lambda: post("/api/v1/experience/replay"))

# ── 4. Memory ──
check("memory: states", lambda: get("/api/v1/memory/states"))
check("memory: store", lambda: post("/api/v1/memory/store?content=La memoria episodica conserva eventi temporali del sistema&memory_type=semantic&confidence=0.8"))

# ── 5. Knowledge ──
check("knowledge: domain", lambda: get("/api/v1/knowledge/domain/python"))


# ── 6. Conversation ──
check("conversation: start", lambda: post("/api/v1/conversation/start", user_id="tester"))

# ── 7. Observatories ──
check("observatory: state", lambda: get("/api/v1/observatory/state"))
check("observatory: health", lambda: get("/api/v1/observatory/health"))
check("observatory_v2: state", lambda: get("/api/v1/observatory/v2/state"))
check("evolution-lens: timeline", lambda: get("/api/v1/cognitive/explorer/timeline"))

# ── 8. Advanced / cognitive internals ──
check("advanced: reasoning traces", lambda: get("/api/v1/reasoning/traces"))
check("advanced: attention summary", lambda: get("/api/v1/attention/summary"))
check("advanced: goals active", lambda: get("/api/v1/goals/active"))
check("advanced: meta-cognition health", lambda: get("/api/v1/meta-cognition/health"))
check("advanced: workspace state", lambda: get("/api/v1/workspace/state"))
check("advanced: decisions summary", lambda: get("/api/v1/decisions/summary"))
check("advanced: value-system", lambda: get("/api/v1/value-system/state"))
check("advanced: social state", lambda: get("/api/v1/social/state"))
check("advanced: identity summary", lambda: get("/api/v1/identity/summary"))

# ── 9. State ──
check("state: memory", lambda: get("/api/v1/memory"))
check("state: reasoning", lambda: get("/api/v1/reasoning/state"))

# ── 10. Ontology ──
check("ontology: summary", lambda: get("/api/v1/ontology/summary"))
check("ontology: search", lambda: get("/api/v1/ontology/search?q=python"))

# ── 11. Validation ──
check("validation: report", lambda: get("/api/v1/validation/report"))

# ── 12. Fabric ──
check("fabric: status", lambda: get("/api/v1/fabric/status"))

# ── 13. DCF ──
check("dcf: status", lambda: get("/api/v1/dcf/status"))

# ── 14. Adaptive ──
check("adaptive: state", lambda: get("/api/v1/adaptive/state"))
check("adaptive: genome", lambda: get("/api/v1/adaptive/genome"))
check("adaptive: diagnostics", lambda: get("/api/v1/adaptive/diagnostics"))

# ── 15. ACCF ──
check("accf: statistics", lambda: get("/api/v1/accf/statistics"))
check("accf: thinking reflections", lambda: get("/api/v1/accf/thinking/reflections"))
check("accf: telling feed", lambda: get("/api/v1/accf/telling/feed"))

# ── 16. CCSF / AEML / LIL / KACF ──
check("ccsf: status", lambda: get("/api/v1/dcf/ccsf/status"))
check("aeml: status", lambda: get("/api/v1/dcf/aeml/status"))
check("aeml: evolution", lambda: get("/api/v1/dcf/aeml/evolution/status"))
check("lil: state", lambda: get("/api/v1/lil/state"))
check("kacf: acquire", lambda: post("/api/v1/kacf/acquire", content="Il protocollo HTTP definisce i metodi GET, POST, PUT e DELETE per le risorse.", source="document", extraction_confidence=0.8))

# ── 17. Education ──
check("education: profile", lambda: get("/api/v1/education/profile"))
check("education: gaps", lambda: get("/api/v1/education/gaps"))

# ── 18. Ethics ──
check("ethics: stats", lambda: get("/api/v1/ethics/stats"))

# ── 19. Snapshots ──
check("snapshots: list", lambda: get("/api/v1/snapshots"))

# ── 20. Lineage / Bootstrap / Capabilities ──
check("lineage: tree", lambda: get("/api/v1/lineage/tree"))
check("bootstrap: status", lambda: get("/api/v1/bootstrap/status"))
check("capabilities: list", lambda: get("/api/v1/capabilities"))

# ── 21. Cognitive cycle ──
check("cognitive-cycle: status", lambda: get("/api/v1/cognitive-cycle/status"))
check("cognitive-cycle: step", lambda: post("/api/v1/cognitive-cycle/step", text="La memoria episodica conserva eventi temporali del sistema"))

# ── 22. Web files ──
check("web-files: list", lambda: get("/api/v1/files"))

# ── 23. Algebra ──
check("algebra: state", lambda: get("/api/v1/algebra/state"))

# ── 24. Stream (SSE) ──
check("stream: state", lambda: get("/api/v1/stream/state"))
check("stream: stats", lambda: get("/api/v1/stream/statistics"))

# ── Report ──
print("\n=== REPORT PER COMPONENTE ===")
fails = 0
for name, status, dt in RESULTS:
    flag = "OK " if status == "OK" else "FAIL"
    if status != "OK":
        fails += 1
    print(f"[{flag}] {name:35s} {dt:6.2f}s  {status}")
print(f"\n{len(RESULTS)-fails}/{len(RESULTS)} componenti OK")
