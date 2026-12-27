"""RC-8 / FASE F — behavioural battery for the answer path, through ``/ask``.

``test_rc8_f_answer_evidence_declaration.py`` pins the DECLARATION contract at
the composer level (``_graph_concept_answer``). This module pins the same
behaviour END-TO-END, through the real ``POST /api/v1/ask`` route, which is the
only thing a user actually talks to:

  B1  a fact whose relation is EXTRACTED-backed is stated plainly, with its
      registered provenance, and is never labelled "verificato";
  B2  an UNKNOWN topic is an honest abstention — the answer asserts no
      knowledge and the KG is not grown;
  B3  a relation whose only support is GENERATED prose is DECLARED as not
      verified and is NEVER asserted as a plain relation;
  B4  a relation learned from a REAL source (via the source-continuum) is
      stated plainly afterwards — acquisition -> answer is one chain;
  B5  answering never mutates the Knowledge Graph (nodes/edges unchanged);
  B6  two natural spellings of the same question produce the SAME relation
      clause;
  B7  non-LLM: no generative module is loaded on the exercised answer path;
  B8  a term the graph does not contain but that resolves to a NEIGHBOUR is
      never presented as certain knowledge: either the answer abstains, or it
      DECLARES that it is reporting the nearest concept.

Isolation: reuses the per-module epoch of ``conftest`` (SAVE_PATH and
``_ASSET_DIR`` already redirected), seeds it with a COPY of the live canonical
and boots ``main`` restored over it. Nothing here writes the live canonical or
the live auth store; GATE1 is re-verified at the end.

Run (from backend/):
    .venv/bin/python -m pytest tests/test_rc8_f_answer_path_battery.py -v -p no:randomly
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys

import pytest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")
USER_LIVE = os.path.join(BACKEND, "data", "users.json")

# Relations backed by an extracted sentence are stated with their own predicate
# phrase (core.relation_verbalizer) in a sentence opening with this marker.
PLAIN = "Inoltre "
# A relation clause for a synthetic fact with no definition/lead: the
# answer-coherence form (2026-12-17) opens with this clause itself, without a
# leading "Inoltre ".
RELATION_CLAUSE = "FbatteryExtracted supporta FbatteryPeerOk"
CAUTION = "senza una frase estratta a supporto e quindi non verificat"  # -a / -e (2026-12-17)
# Resolution disclosure (RC-8 / FASE F): the answer says it is reporting the
# nearest concept because the asked term was not found.
DISCLOSURE = "Nessuna corrispondenza esatta nel grafo"
# A token with no subword relation to anything in the graph: the honest
# abstention case. (A NEAR-MISS token resolves to its nearest neighbour — that
# is measured by B8, not here.)
FAR_TOKEN = "ZzqxwvPlugh"

# Generative inference entry points (host libs of the deterministic encoder are
# deliberately excluded — they are not generative models by themselves).
GENERATIVE = [
    "AutoModelForCausalLM", "AutoModelForSeq2SeqLM",
    "openai", "anthropic", "llama_cpp", "langchain",
    "ollama", "groq", "cohere", "google.generative", "mistralai",
    "diffusers",
]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _loaded_generative():
    return sorted(
        m for m in sys.modules
        if any(m == g or m.startswith(g + ".") for g in GENERATIVE)
    )


def _answer_text(payload):
    """The rendered answer text of a ``/ask`` response (top-level or nested)."""
    for key in ("answer", "response", "text"):
        val = payload.get(key)
        if isinstance(val, str) and val:
            return val
    return ""


@pytest.fixture(scope="module")
def battery():
    import core.persistence as persistence

    run_state = persistence.SAVE_PATH
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    shutil.copyfile(CANONICAL_LIVE, run_state)

    canonical_before = _sha256(CANONICAL_LIVE)
    users_before = _sha256(USER_LIVE)

    from fastapi.testclient import TestClient  # noqa: E402

    import main as m  # noqa: E402  (after epoch seeding, like the certified probes)
    from core.knowledge_acquisition_engine import (  # noqa: E402
        VALIDATED_RULE_PREFIX,
        authorized_write,
    )
    from core.knowledge_extraction import DESCRIPTION_TEMPLATE_EMERGENT  # noqa: E402
    from core.state_manager import get_state  # noqa: E402

    out = {
        "canonical_before": canonical_before,
        "users_before": users_before,
        "answers": {},
    }

    with TestClient(m.app) as client:
        router = get_state().cognitive_router
        kg = router._kg
        out["kg_start"] = {"nodes": len(kg.nodes), "edges": len(kg.edges)}

        # ── two synthetic facts: one extracted-backed, one generated-backed ──
        with authorized_write("knowledge_acquisition_engine"):
            ok_id = kg.add_node("FbatteryExtracted", node_type="concept",
                                description="Concetto: FbatteryExtracted.")
            ok_t = kg.add_node("FbatteryPeerOk", node_type="concept")
            kg.add_edge(ok_id, ok_t, "supports", confidence=0.8,
                        evidence=["FbatteryExtracted supporta FbatteryPeerOk."],
                        rules=[f"{VALIDATED_RULE_PREFIX}fbat_ok"])
            kg.register_source(ok_id, "file:fbattery.txt")

            gen_id = kg.add_node("FbatteryGenerated", node_type="concept",
                                 description="Concetto: FbatteryGenerated.")
            gen_t = kg.add_node("FbatteryPeerGen", node_type="concept")
            kg.add_edge(gen_id, gen_t, "is_a", confidence=0.8,
                        evidence=[DESCRIPTION_TEMPLATE_EMERGENT.format(
                            label="FbatteryGenerated")],
                        rules=[f"{VALIDATED_RULE_PREFIX}fbat_gen"])

        def ask(q):
            r = client.post("/api/v1/ask", json={"question": q})
            assert r.status_code == 200, (q, r.status_code, r.text[:300])
            body = r.json()
            text = _answer_text(body)
            return body, text

        # ── B1: extracted fact stated plainly + provenance ───────────────────
        b1, t1 = ask("cos'è FbatteryExtracted?")
        out["answers"]["B1"] = t1
        out["B1_meta"] = {k: b1.get(k) for k in
                          ("mode", "response_mode", "processing_path",
                           "external_sources", "confidence")}
        assert "supporta FbatteryPeerOk" in t1, t1
        assert CAUTION not in t1, t1
        assert "file:fbattery.txt" in t1, t1
        assert "verificato" not in t1.lower(), t1

        # ── B3: generated fact DECLARED, never asserted ──────────────────────
        b3, t3 = ask("cos'è FbatteryGenerated?")
        out["answers"]["B3"] = t3
        assert CAUTION in t3, t3
        assert "è FbatteryPeerGen" not in t3, t3

        # ── B2: unknown topic -> honest abstention, no assertion ─────────────
        kg_before_b2 = {"nodes": len(kg.nodes), "edges": len(kg.edges)}
        b2, t2 = ask(f"cos'è {FAR_TOKEN}?")
        out["answers"]["B2"] = t2
        out["B2_meta"] = {k: b2.get(k) for k in ("mode", "response_mode")}
        assert PLAIN not in t2, t2
        assert CAUTION not in t2, t2
        assert {"nodes": len(kg.nodes), "edges": len(kg.edges)} == kg_before_b2

        # ── B4: a relation learned from a REAL source is stated afterwards ───
        units = ["FbatteryAcquired è un protocollo di rete."]
        reg = client.post("/api/v1/source-continuum/register",
                          json={"origin": "fbattery_manual.md",
                                "source_type": "file", "units": units})
        assert reg.status_code == 200, reg.text[:300]
        sid = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{sid}/process",
            json={"max_units": len(units), "reason": "initial_acquisition"})
        assert proc.status_code == 200, proc.text[:300]
        out["B4_report"] = proc.json()
        b4, t4 = ask("cos'è FbatteryAcquired?")
        out["answers"]["B4"] = t4
        out["B4_meta"] = {k: b4.get(k) for k in ("response_mode", "processing_path")}
        assert "FbatteryAcquired" in t4, t4
        assert "protocollo" in t4.lower(), t4
        # The learned relation is stated plainly (its evidence is a real
        # extracted sentence, not generated prose). The wh-lead states it
        # directly, so the relation sentence is not repeated.
        assert "FbatteryAcquired è un protocollo di rete" in t4, t4
        assert CAUTION not in t4, t4

        # ── B8: a NEAR-MISS term is never presented as certain knowledge ─────
        # ``Pythonn`` is not in the graph; the semantic resolver may map it to
        # the nearest canonical neighbour. Two outcomes are honest — abstain,
        # or declare the substitution and do not answer in ``domain_knowledge``
        # mode. What is NOT acceptable is asserting the neighbour's facts as if
        # the asked term had been found.
        b8, t8 = ask("cos'è Pythonn?")
        out["answers"]["B8"] = t8
        out["B8_meta"] = {k: b8.get(k) for k in ("response_mode",)}
        if PLAIN in t8:
            assert DISCLOSURE in t8, t8
            assert "«" in t8 and "»" in t8, t8
            assert b8.get("response_mode") != "domain_knowledge", b8.get("response_mode")
        else:
            assert CAUTION not in t8, t8

        # ── B8b: the disclosure primitive on the REAL restored view ──────────
        # The end-to-end near-miss case above is STATE-DEPENDENT (the semantic
        # resolver may or may not map an invented token to a neighbour depending
        # on what else is in the graph), so the strict, deterministic proof of
        # the disclosure is taken against the real view the answer path is
        # handed. Both directions are pinned.
        unnamed = router._graph_concept_answer(
            "FbatteryExtracted", "cos'è FbatteryExtractd?")
        unrelated = router._graph_concept_answer(
            "FbatteryExtracted", "cos'è FbatteryZzNonEsiste?")
        named = router._graph_concept_answer(
            "FbatteryExtracted", "cos'è FbatteryExtracted?")
        out["answers"]["B8b_unnamed"] = unnamed[0] if unnamed else ""
        out["answers"]["B8b_named"] = named[0] if named else ""
        # A close spelling is disclosed; a different word gets no neighbour's facts.
        assert unrelated is None, unrelated
        assert unnamed and DISCLOSURE in unnamed[0], unnamed
        assert "«FbatteryExtracted»" in unnamed[0], unnamed[0]
        assert named and DISCLOSURE not in named[0], named

        # ── B5: answering never mutates the KG ───────────────────────────────
        # Snapshot immediately around the ANSWERING calls only: the synthetic
        # facts and the B4 acquisition legitimately grew the graph before this.
        kg_now = {"nodes": len(kg.nodes), "edges": len(kg.edges)}
        _, _t = ask("cos'è FbatteryExtracted?")
        _, _t = ask("cos'è FbatteryGenerated?")
        kg_after_asks = {"nodes": len(kg.nodes), "edges": len(kg.edges)}
        out["B5_before"] = kg_now
        out["B5_after"] = kg_after_asks
        assert kg_after_asks == kg_now, (kg_now, kg_after_asks)

        # ── B6: two spellings -> same relation clause ────────────────────────
        _, ta = ask("cos'è FbatteryExtracted?")
        _, tb = ask("che cosa è FbatteryExtracted?")
        out["answers"]["B6a"] = ta
        out["answers"]["B6b"] = tb
        # The answer has no definition/lead, so the intentional answer-coherence
        # form (2026-12-17) opens with the relation clause itself instead of
        # prefixing the leading "Inoltre ". Identify the clause by its actual
        # content and keep the equality strict.
        clause_a = [l for l in ta.splitlines() if RELATION_CLAUSE in l]
        clause_b = [l for l in tb.splitlines() if RELATION_CLAUSE in l]
        assert clause_a and clause_a == clause_b, (clause_a, clause_b)

    out["kg_end"] = {"nodes": len(kg.nodes), "edges": len(kg.edges)}
    out["generative_loaded"] = _loaded_generative()
    out["canonical_after"] = _sha256(CANONICAL_LIVE)
    out["users_after"] = _sha256(USER_LIVE)
    return out


# ── B1 ──────────────────────────────────────────────────────────────────────

def test_b1_extracted_fact_is_plain_with_provenance_and_never_verified(battery):
    t = battery["answers"]["B1"]
    assert "supporta FbatteryPeerOk" in t
    assert CAUTION not in t
    assert "file:fbattery.txt" in t
    assert "verificato" not in t.lower()


# ── B3 ──────────────────────────────────────────────────────────────────────

def test_b3_generated_fact_is_declared_and_never_asserted(battery):
    t = battery["answers"]["B3"]
    assert CAUTION in t
    assert "è FbatteryPeerGen" not in t


# ── B2 ──────────────────────────────────────────────────────────────────────

def test_b2_unknown_topic_abstains_without_asserting_or_growing_the_kg(battery):
    t = battery["answers"]["B2"]
    assert PLAIN not in t
    assert CAUTION not in t
    # Honest abstention: the runtime says it has no acquired knowledge.
    assert battery["B2_meta"].get("response_mode") == "no_knowledge", battery["B2_meta"]
    assert "conoscenza" in t.lower(), t


# ── B4 ──────────────────────────────────────────────────────────────────────

def test_b4_relation_learned_from_a_real_source_is_answered(battery):
    report = battery["B4_report"]
    assert report.get("validated", 0) >= 1, report
    t = battery["answers"]["B4"]
    assert "FbatteryAcquired" in t
    assert "FbatteryAcquired è un protocollo di rete" in t, t
    assert CAUTION not in t, t


# ── B5 ──────────────────────────────────────────────────────────────────────

def test_b5_answering_does_not_mutate_the_knowledge_graph(battery):
    # Measured around the ANSWERING calls only. The synthetic facts and the B4
    # acquisition legitimately grew the graph *before* this window; answering
    # itself must add nothing.
    assert battery["B5_after"] == battery["B5_before"], (
        "answering changed the KG size: "
        f"{battery['B5_before']} -> {battery['B5_after']}"
    )


# ── B6 ──────────────────────────────────────────────────────────────────────

def test_b6_two_spellings_yield_the_same_relation_clause(battery):
    ta = battery["answers"]["B6a"]
    tb = battery["answers"]["B6b"]
    clause_a = [l for l in ta.splitlines() if RELATION_CLAUSE in l]
    clause_b = [l for l in tb.splitlines() if RELATION_CLAUSE in l]
    assert clause_a and clause_a == clause_b, (clause_a, clause_b)


# ── B7 ──────────────────────────────────────────────────────────────────────

def test_b7_no_generative_module_on_the_answer_path(battery):
    assert battery["generative_loaded"] == [], battery["generative_loaded"]


# ── B8 ──────────────────────────────────────────────────────────────────────

def test_b8_near_miss_is_never_presented_as_certain_knowledge(battery):
    t = battery["answers"]["B8"]
    meta = battery["B8_meta"]
    if PLAIN in t:
        # Answered about the neighbour -> the substitution is declared and it is
        # not presented as certain domain knowledge.
        assert DISCLOSURE in t, t
        assert "«" in t and "»" in t, t
        assert meta.get("response_mode") != "domain_knowledge", meta
    else:
        # Abstained -> nothing was asserted at all.
        assert CAUTION not in t, t


def test_b8b_the_disclosure_primitive_is_exercised_on_the_real_view(battery):
    unnamed = battery["answers"]["B8b_unnamed"]
    named = battery["answers"]["B8b_named"]
    assert DISCLOSURE in unnamed, unnamed
    assert "«FbatteryExtracted»" in unnamed, unnamed
    assert DISCLOSURE not in named, named
    # The declaration is additive: the answer itself is still composed.
    assert RELATION_CLAUSE in unnamed and RELATION_CLAUSE in named, (unnamed, named)


# ── GATE1 ───────────────────────────────────────────────────────────────────

@pytest.mark.live_canonical
def test_gate1_canonical_and_users_are_byte_identical(battery):
    assert battery["canonical_after"] == battery["canonical_before"]
    assert battery["users_after"] == battery["users_before"]
