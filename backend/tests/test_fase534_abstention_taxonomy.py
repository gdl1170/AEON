"""Abstention says *why* (Task 4).

``doubt_reasons`` were opaque strings: the same "Dubbio elevato" line appeared
whether AEON lacked the knowledge or the operation the request asked for. The
taxonomy adds a machine-usable ``kind`` at the place the reasons are decided,
and keeps the existing strings untouched for the consumers that already read
them.

The five kinds are a closed set, checked here: a typo in the mapper must fail
the test, not reach the API.
"""
from __future__ import annotations

from core.application.deterministic_answer import build_deterministic_result
from core.cognitive_query_router import CognitiveQueryRouter
from core.knowledge_explanation import ABSTENTION_LEAD
from core.synthesis_orchestrator import DOUBT_REASON_KINDS, classify_doubt_reasons
from models.state import EvidenceItem

T14 = (
    "Come si progetta una startup tecnologica? Analizza il modello di "
    "business, i costi iniziali e i principali rischi."
)
T2 = (
    "Ho 120 clienti attivi ma mancano i dati sugli ordini. Analizza la "
    "redditività del negozio e dimmi cosa posso concludere."
)

T14_ANSWER = (
    f"{ABSTENTION_LEAD} Non possiedo ancora conoscenza consolidata su "
    "modello, business, startup tecnologica."
)
T2_ANSWER = (
    f"{ABSTENTION_LEAD} Non possiedo ancora conoscenza consolidata su "
    "Analizza, mancano, redditività."
)


def _kinds(question: str, answer: str) -> list:
    route = CognitiveQueryRouter().route(question)
    reasons = classify_doubt_reasons(
        answer=answer,
        question=question,
        confidence=0.39,
        doubt=0.61,
        evidence=[],
        knowledge_gaps=["Nessuna informazione trovata su: " + question[:40]],
        response_mode="low_confidence",
        knowledge_status="observation",
        matched_pattern=route.matched_pattern,
        route_reason=route.reason,
    )
    assert reasons, "an abstention must always explain itself"
    for entry in reasons:
        assert set(entry) == {"kind", "detail"}, entry
        assert isinstance(entry["kind"], str) and isinstance(entry["detail"], str)
        assert entry["detail"].strip()
        assert entry["kind"] in DOUBT_REASON_KINDS, entry
    return [entry["kind"] for entry in reasons]


def test_t14_reports_capability_unavailable_not_no_knowledge_alone():
    kinds = _kinds(T14, T14_ANSWER)
    assert "capability_unavailable" in kinds
    assert kinds != ["no_knowledge"]


def test_t2_reports_missing_knowledge_not_missing_capability():
    kinds = _kinds(T2, T2_ANSWER)
    assert "no_knowledge" in kinds
    assert "capability_unavailable" not in kinds


def test_mapping_is_deterministic_and_kind_unique():
    route = CognitiveQueryRouter().route(T14)
    kwargs = dict(
        answer=T14_ANSWER,
        question=T14,
        confidence=0.39,
        doubt=0.61,
        evidence=[],
        knowledge_gaps=[],
        response_mode="low_confidence",
        knowledge_status="observation",
        matched_pattern=route.matched_pattern,
        route_reason=route.reason,
    )
    first = classify_doubt_reasons(**kwargs)
    second = classify_doubt_reasons(**kwargs)
    assert first == second
    assert len({entry["kind"] for entry in first}) == len(first)


def test_degraded_retrieval_is_reported_as_retrieval_failed():
    reasons = classify_doubt_reasons(
        answer="Risposta parziale sulla domanda.",
        question="Che cos'è un router?",
        confidence=0.8,
        doubt=0.2,
        evidence=[],
        knowledge_gaps=[],
        response_mode="knowledge_gap",
        knowledge_status="knowledge_gap",
        degraded_phases=["knowledge_retrieval"],
    )
    assert [entry["kind"] for entry in reasons] == ["retrieval_failed"]


def test_classifier_default_route_is_reported_as_uncertain():
    reasons = classify_doubt_reasons(
        answer="Risposta normale.",
        question="Qualcosa di molto vago",
        confidence=0.8,
        doubt=0.2,
        evidence=[],
        knowledge_gaps=[],
        matched_pattern="knowledge:default",
        route_reason="Nessuna categoria specifica rilevata: trattata come conoscenza.",
    )
    assert [entry["kind"] for entry in reasons] == ["classifier_uncertain"]


def test_existing_doubt_strings_are_unchanged():
    """Compatibility: the strings stay exactly what the pipeline produced."""
    from core.synthesis_orchestrator import SynthesisOrchestrator

    orchestrator = SynthesisOrchestrator(None, None, None)
    evidence = [
        EvidenceItem(
            source_type="memory_consolidated",
            content="x",
            confidence=0.9,
            reason="r",
            source_name="s",
        )
    ]
    assert orchestrator._compute_doubt_reasons(0.61, 0.39, evidence) == [
        "Dubbio elevato (0.61) — risposta incerta",
        "Confidenza neurale bassa — pochi neuroni attivati correttamente",
        "Poche fonti consultate per supportare la risposta",
    ]


def test_deterministic_capability_route_carries_the_kind():
    route = CognitiveQueryRouter().route(
        "Genera un programma che ordina una lista"
    )
    deps = {
        "evaluator": None,
        "progression": None,
        "state": None,
        "response_cache": type(
            "Cache", (), {"put": lambda self, *a, **k: None}
        )(),
        "publish_request_metrics": lambda result: None,
        "query_router": CognitiveQueryRouter(),
        "autonomy": None,
    }
    from core.application.answer_composer import AnswerComposer

    result = build_deterministic_result(
        route,
        q="Genera un programma che ordina una lista",
        embedding=[0.0],
        fingerprint="fp",
        deps=deps,
        composer=AnswerComposer(lambda *a, **k: None),
    )
    assert result["structured"].doubt_reasons == []
    kinds = [entry["kind"] for entry in result["doubt_reasons_detailed"]]
    assert kinds == ["capability_unavailable"]


# The HTTP surface, checked on the real app in a subprocess: the process that
# boots ``main`` is disposable, the canonical state is never opened for writing
# (empty tmp dir + m8_isolation). The T14 answer is an abstention on an empty
# store, so the payload must carry the kinds and the old string list.
_HTTP_PROBE = r"""
import json, os, sys
tmp = sys.argv[1]
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)
os.environ["AEON_BOOTSTRAP_ADMIN_USER"] = "probe_admin"
os.environ["AEON_BOOTSTRAP_ADMIN_PASS"] = "probe_pass_123!"
import main
from fastapi.testclient import TestClient

T14 = (
    "Come si progetta una startup tecnologica? Analizza il modello di "
    "business, i costi iniziali e i principali rischi."
)
with TestClient(main.app) as client:
    login = client.post("/api/v1/auth/login", json={
        "username": "probe_admin", "password": "probe_pass_123!",
    })
    response = client.post("/api/v1/ask", json={"question": T14})
    body = response.json()
structured = body.get("structured_answer") or {}
print("PROBE" + json.dumps({
    "login": login.status_code,
    "http": response.status_code,
    "top": body.get("doubt_reasons_detailed"),
    "structured": structured.get("doubt_reasons_detailed"),
    "strings": structured.get("doubt_reasons"),
}))
"""


def test_http_payload_exposes_the_same_kinds_as_strings(tmp_path):
    import json
    import os
    import subprocess
    import sys

    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run = subprocess.run(
        [sys.executable, "-c", _HTTP_PROBE, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=backend,
    )
    assert run.returncode == 0, run.stderr[-4000:]
    start = run.stdout.rfind("PROBE")
    assert start != -1, run.stdout[-2000:]
    payload = json.loads(run.stdout[start + len("PROBE"):])
    assert payload["login"] == 200
    assert payload["http"] == 200
    top = payload["top"]
    structured = payload["structured"]
    assert top == structured
    kinds = [entry["kind"] for entry in structured]
    assert "capability_unavailable" in kinds
    assert kinds != ["no_knowledge"]
    assert all(isinstance(reason, str) for reason in payload["strings"])
