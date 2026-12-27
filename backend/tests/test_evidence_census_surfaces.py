"""RC-8 / FASE 2 — the census is consumed, never recomputed.

Two surfaces read evidence numbers: the ``COSA HO APPRESO`` renderer
(``KnowledgeSummaryBuilder.build_cognitive``) and the JSON endpoint
(``GET /api/v1/knowledge/what-i-learned`` → ``_what_i_learned_payload``).
Before RC-8 each computed its own counts and they diverged.

What this module pins:

1. the renderer FORMATS ``state_axes['evidence']`` and renders the measured
   split (36 no-template / 153 generated / 0 absent / 6 no-rule) together with
   the four disjoint node levels — it never recounts;
2. the endpoint publishes the same census object and its additive keys equal
   the census numbers (identity, not a parallel formula);
3. every rate has its numerator inside its denominator, so it can never exceed
   1.0 (the pre-RC-8 yield reached 133%/167%);
4. a rate with an empty denominator is ``non_misurato``, never a fabricated 0;
5. the "extracted" class never renders as "verified extracted" — the source
   comparison limitation is stated;
6. legacy axes without a census render no evidence section at all (no
   invented numbers).

Isolation: in-memory fakes only. No KG, store, sidecar or canonical is touched.
"""

from __future__ import annotations

from api.routes.knowledge import _what_i_learned_payload
from core import evidence_census as ec
from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)

# ── in-memory fakes ────────────────────────────────────────────────────────


class _Node:
    def __init__(self, label, *, verified=False, sources=None, source=""):
        self.id = label.lower().strip()
        self.label = label
        self.verified = verified
        self.sources = list(sources or [])
        self.access_count = 0
        self.evidence_ids = []
        self.facts = []
        self.source = source
        self.node_type = "concept"
        self.conversation_uses = 0


class _Edge:
    def __init__(self, source_id, target_id, *, evidence=None, rules=None,
                 origin="file:doc.pdf"):
        self.id = f"e-{source_id}-{target_id}"
        self.source_id = source_id
        self.target_id = target_id
        self.source = origin
        self.evidence = list(evidence or [])
        self.rules = list(rules or [])
        self.weight = 1.0


class _KG:
    def __init__(self):
        self.nodes = {}
        self._order = []
        self.edges = []

    def add_node(self, label, **kwargs):
        node = _Node(label, **kwargs)
        self.nodes[node.id] = node
        self._order.append(node.id)
        return node.id

    def add_edge(self, source_id, target_id, **kwargs):
        edge = _Edge(source_id, target_id, **kwargs)
        self.edges.append(edge)
        return edge


class _Cand:
    def __init__(self, cid, state="pending", evidence=None):
        self.id = cid
        self.subject = cid
        self.state = state
        self.evidence = list(evidence or [])
        self.source_hits = 1
        self.access_count = 1


class _Store:
    def __init__(self, items=None):
        self.items = list(items or [])

    def all(self):
        return self.items

    def stats(self):
        by_state: dict = {}
        for c in self.items:
            by_state[c.state] = by_state.get(c.state, 0) + 1
        return {"total": len(self.items), "by_state": by_state}


def _kg():
    """6 nodes / 5 edges with DISTINCT per-class counts.

    The counts are deliberately all different (2/1/1/1 edges, 1/2/1/2 nodes) so
    a canary that swaps two of them cannot hide behind equal values.
    """
    kg = _KG()
    kg.add_node("Own", verified=True, sources=["file:doc.pdf"])   # own
    kg.add_node("ViaExtA", source="file:doc.pdf")                  # via_extracted
    kg.add_node("ViaExtB", source="file:doc.pdf")                  # via_extracted
    kg.add_node("ViaGen", source="file:doc.pdf")                   # via_generated
    kg.add_node("Lone1", source="file:doc.pdf")                    # none
    kg.add_node("Lone2")                                           # none
    kg.add_edge("viaexta", "own", evidence=["Own is a ViaExtA."],
                rules=["validated:c1"])
    kg.add_edge("viaextb", "own", evidence=["Own is a ViaExtB."],
                rules=["validated:c2"])
    kg.add_edge("viagen", "own", evidence=[ec_generated_sentence()],
                rules=["validated:c3"])
    kg.add_edge("lone1", "own", evidence=[], rules=["validated:c4"])
    # No validated rule at all: not a consolidated relation.
    kg.add_edge("own", "lone2", evidence=["Own relates to Lone2."])
    return kg


def _expected_census():
    return {
        "nodes": 6,
        "edges": 5,
        "edges_by_class": {"extracted": 2, "generated": 1, "absent": 1,
                           "no_rule": 1},
        "edges_consolidated": 4,
        "nodes_by_level": {"own": 1, "via_extracted_edge": 2,
                           "via_generated_edge": 1, "none": 2},
        "nodes_with_real_evidence": 3,
    }


def ec_generated_sentence():
    from core.knowledge_extraction import DESCRIPTION_TEMPLATE_CATEGORY
    return DESCRIPTION_TEMPLATE_CATEGORY.format(label="ViaGen", category="Test")


def _store():
    return _Store([
        _Cand("c1", "validated", ["Own is a ViaExtA."]),
        _Cand("c2", "validated", ["Own is a ViaExtB."]),
        _Cand("c3", "validated", [ec_generated_sentence()]),
        _Cand("c4", "pending"),
        _Cand("c5", "rejected"),
    ])


def _payload(kg=None, store=None):
    return _what_i_learned_payload(kg=kg, store=store)


def _aggregate_evidence(kg, store):
    from core.knowledge_query_service import KnowledgeQueryService
    return KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=store,
    ).aggregate()["evidence"]


def _render(axes, summary=None):
    return KnowledgeSummaryBuilder.build_cognitive(
        summary if summary is not None else KnowledgeSummary(),
        state_axes=axes,
    )


def _axes_with_evidence(kg=None, store=None):
    """A renderable axes block (real producer, non-empty) + the census.

    The census alone is NOT sufficient to render: ``build_cognitive`` abstains
    when the state axes carry no knowledge, so the evidence section must be
    attached to axes the report actually renders.
    """
    from tests.test_cosa_ho_appreso_semantic_closure import _non_empty_axes

    axes = _non_empty_axes()
    axes["evidence"] = _aggregate_evidence(kg if kg is not None else _kg(),
                                          store if store is not None else _store())
    return axes


def _line(text, needle):
    return next((ln for ln in text.splitlines() if needle in ln), None)


def _value_after(line, marker):
    """The integer rendered right after ``marker`` (``...: 36 (archi)``)."""
    tail = line.split(marker, 1)[1]
    digits = ""
    for ch in tail.lstrip():
        if ch.isdigit():
            digits += ch
        else:
            break
    assert digits, f"no number after {marker!r} in {line!r}"
    return int(digits)


# ── 1. the endpoint publishes the SAME census the module produces ───────────


def test_endpoint_publishes_the_census_object_verbatim():
    kg, store = _kg(), _store()
    expected = _aggregate_evidence(kg, store)
    p = _payload(kg=kg, store=store)
    assert p["evidenza"]["census"] == expected


def test_endpoint_counters_equal_the_census_numbers():
    kg, store = _kg(), _store()
    census = _aggregate_evidence(kg, store)
    p = _payload(kg=kg, store=store)

    by_class = census["kg"]["edges_by_class"]
    by_level = census["kg"]["nodes_by_level"]
    assert p["archi_con_descrizione_generata"] == by_class[ec.GENERATED]
    assert p["archi_senza_template_generato"] == by_class[ec.EXTRACTED]
    assert p["archi_senza_evidenza_registrata"] == by_class[ec.ABSENT]
    assert p["archi_senza_regola_validazione"] == by_class[ec.NO_RULE]
    assert p["nodi_evidenza_propria"] == by_level[ec.LEVEL_OWN]
    assert p["nodi_evidenza_da_arco_senza_template"] == by_level[
        ec.LEVEL_VIA_EXTRACTED_EDGE
    ]
    assert p["nodi_evidenza_da_arco_con_descrizione_generata"] == by_level[
        ec.LEVEL_VIA_GENERATED_EDGE
    ]
    assert p["nodi_senza_alcuna_evidenza"] == by_level[ec.LEVEL_NONE]


def test_endpoint_rate_metrics_keep_numerator_inside_denominator():
    p = _payload(kg=_kg(), store=_store())
    rel = p["copertura_evidenza_relazioni"]
    nodes = p["copertura_evidenza_nodi"]
    assert 0.0 <= rel <= 1.0
    assert 0.0 <= nodes <= 1.0
    m = p["metriche"]
    assert m["copertura_evidenza_relazioni"]["stato"] == "misurato"
    assert m["copertura_evidenza_relazioni"]["valore"] == rel
    assert m["copertura_evidenza_nodi"]["valore"] == nodes


def test_empty_denominator_makes_the_rate_non_misurato_not_zero():
    p = _payload(kg=_KG(), store=_Store())
    assert p["copertura_evidenza_relazioni"] is None
    assert p["copertura_evidenza_nodi"] is None
    for name in ("copertura_evidenza_relazioni", "copertura_evidenza_nodi"):
        entry = p["metriche"][name]
        assert entry["stato"] == "non_misurato"
        assert entry["valore"] is None


def test_endpoint_declares_the_source_comparison_limitation():
    p = _payload(kg=_kg(), store=_store())
    assert p["verifica_contro_la_fonte_disponibile"] is False
    assert p["evidenza"]["census"]["verification"]["source_comparison_available"] is False
    assert "NOT a proof" in p["evidenza"]["census"]["verification"][
        "extracted_class_means"
    ]


# ── 2. the renderer formats the census, it never recounts ──────────────────


def test_renderer_renders_the_measured_edge_split():
    expected = _expected_census()
    text = _render(_axes_with_evidence())

    assert "## Qualità dell'evidenza" in text
    assert _line(text, f"Archi nel KG: {expected['edges']}") is not None
    # Each value is asserted against the CENSUS number, so swapping two classes
    # in the renderer is detected even when the fixture is small.
    assert _value_after(
        _line(text, "con descrizione generata dal sistema"),
        "DescriptionGenerator): ",
    ) == expected["edges_by_class"]["generated"]
    assert _value_after(
        _line(text, "senza traccia di descrizione generata: "), "generata: "
    ) == expected["edges_by_class"]["extracted"]
    assert _value_after(
        _line(text, "senza alcuna evidenza registrata: "), "registrata: "
    ) == expected["edges_by_class"]["absent"]
    assert _value_after(
        _line(text, "senza regola validated:<candidato>: "), "<candidato>: "
    ) == expected["edges_by_class"]["no_rule"]


def test_renderer_renders_the_four_disjoint_node_levels():
    expected = _expected_census()
    text = _render(_axes_with_evidence())

    assert _value_after(
        _line(text, "con evidenza propria sul nodo: "), "sul nodo: "
    ) == expected["nodes_by_level"]["own"]
    assert _value_after(
        _line(text, "archi senza template generato: "), "generato: "
    ) == expected["nodes_by_level"]["via_extracted_edge"]
    assert _value_after(
        _line(text, "archi con descrizione generata: "), "generata: "
    ) == expected["nodes_by_level"]["via_generated_edge"]
    assert _value_after(
        _line(text, "senza alcuna evidenza (né propria né da archi): "),
        "da archi): ",
    ) == expected["nodes_by_level"]["none"]
    assert _line(text, f"sommano ai nodi, {expected['nodes']}") is not None
    assert sum(expected["nodes_by_level"].values()) == expected["nodes"]


def test_renderer_never_presents_extracted_as_verified_extraction():
    text = _render(_axes_with_evidence())

    extracted_line = _line(text, "senza traccia di descrizione generata")
    assert "NON è una prova di estrazione" in extracted_line
    # The limitation is stated in its own line too, because on this corpus the
    # source text is not retained.
    limit_line = _line(text, "Verifica contro la fonte")
    assert limit_line is not None
    assert "non disponibile" in limit_line
    assert "non equivale a" in limit_line


def test_renderer_rates_are_subsets_and_never_exceed_one():
    text = _render(_axes_with_evidence())

    expected = _expected_census()
    rel = _line(text, "Copertura dell'evidenza sulle relazioni consolidate")
    nodes = _line(text, "Copertura dell'evidenza sui nodi")
    assert rel is not None and nodes is not None
    # The rendered fraction IS the census fraction, numerator and denominator.
    assert (
        f"{expected['edges_by_class']['extracted']}/"
        f"{expected['edges_consolidated']}"
    ) in rel
    assert (
        f"{expected['nodes_with_real_evidence']}/{expected['nodes']}"
    ) in nodes
    for line in (rel, nodes):
        pct = float(line.split("=")[-1].split("%")[0].strip())
        assert 0.0 <= pct <= 100.0
    assert "il numeratore è un sottoinsieme del denominatore" in rel


def test_renderer_declares_edge_and_node_populations_are_not_summed():
    text = _render(_axes_with_evidence())
    header = _line(text, "## Qualità dell'evidenza")
    assert "livelli distinti" in header
    assert "non si sommano" in header


def test_legacy_axes_without_a_census_render_no_evidence_section():
    """No census in the axes means no evidence numbers — never a fabricated
    zero set."""
    text = _render({"signal": 1, "acquired": 0, "consolidated": 0})
    assert "Qualità dell'evidenza" not in text
    assert "Copertura dell'evidenza" not in text


# ── 3. D6 / D7 — the two heuristics are named for what they are ────────────


def test_d6_consolidation_level_states_its_formula_and_denominator():
    """D6: 25% must never be read as "25% of knowledge is consolidated"."""
    axes = {
        "signal": 5, "acquired": 9, "consolidated": 3,
        "consolidation_level": 0.25,
    }
    text = _render(axes)
    line = _line(text, "Livello consolidamento")
    assert line is not None
    assert line.startswith("Livello consolidamento: 25%")
    assert "consolidati / (acquisiti + consolidati)" in line
    assert "sui NODI del KG" in line
    assert "non è la quota di relazioni consolidate" in line


def test_d7_answer_score_is_declared_as_not_an_evidence_judgment():
    class _Eval:
        error_history = [0.4, 0.4, 0.4, 0.4, 0.3]

    text = _render(
        {"signal": 1, "acquired": 0, "consolidated": 0},
        summary=KnowledgeSummary(evaluator=_Eval()),
    )
    line = _line(text, "Punteggio euristico della risposta")
    assert line is not None
    assert "lunghezza e confidenza" in line
    assert "NON è un giudizio sull'evidenza" in line
    assert "Copertura dell'evidenza" in line


# ── 4. render determinism ──────────────────────────────────────────────────


def test_render_is_deterministic_for_the_same_census():
    axes = _axes_with_evidence()
    assert _render(axes) == _render(axes)


# ── 5. G1 — ONE census function, consumed, never re-implemented ─────────────
#
# The panel/API divergence this epic closes (D1–D12) came from surfaces that
# each derived an "evidence" number of their own. Identity assertions on today's
# numbers cannot catch a second implementation that happens to agree: it agrees
# until the next producer change. The guards below are structural.


_CLASSIFIER_DEFINITIONS = (
    "def classify_evidence(",
    "def classify_text(",
    "def _edge_evidence_class(",
    "def _node_evidence_level(",
    "def _classify_edge(",
    "def _classify_node(",
)


def _backend_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[1]


def test_only_the_census_module_defines_an_evidence_classifier():
    root = _backend_root()
    offenders = []
    for sub in ("core", "api"):
        for path in (root / sub).rglob("*.py"):
            if path.name == "evidence_census.py":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for needle in _CLASSIFIER_DEFINITIONS:
                if needle in text:
                    offenders.append(f"{path.relative_to(root)}:{needle}")
    assert offenders == [], (
        "evidence classification re-implemented outside core/evidence_census.py: "
        + ", ".join(offenders)
    )


def test_the_census_is_published_from_exactly_one_call_site():
    root = _backend_root()
    call_sites = []
    for sub in ("core", "api"):
        for path in (root / sub).rglob("*.py"):
            if path.name == "evidence_census.py":
                continue
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
            ):
                if "evidence_census_summary(" in line or "evidence_census.census(" in line:
                    call_sites.append(f"{path.relative_to(root)}:{lineno}")
    # The pin is on the SINGLE call site, not on a line number for its own
    # sake: it moved from 491 to 501 when FASE B threaded ``source_resolver``
    # through ``aggregate()`` and to 508 when FASE E added the linkage/duplicate
    # defaults above it. The invariant the guard declares is
    # ``len(call_sites) == 1`` and that the single site is the service (any
    # second call site, anywhere under core/ or api/, still fails).
    assert len(call_sites) == 1, call_sites
    assert call_sites[0].startswith(
        "core/knowledge_query_service.py:"
    ), call_sites


def test_consuming_surfaces_read_the_published_census_and_nothing_else():
    import inspect

    from api.routes import knowledge as knowledge_routes
    from core.cognitive import knowledge_summarizer

    forbidden = (
        "classify_evidence(",
        "classify_text(",
        "_edge_evidence_class(",
        "_node_evidence_level(",
        "census(",
        "DESCRIPTION_TEMPLATE_",
    )
    for module in (knowledge_summarizer, knowledge_routes):
        src = inspect.getsource(module)
        for needle in forbidden:
            assert needle not in src, (
                f"{module.__name__} re-derives evidence ({needle!r}); it must "
                "consume the block published by aggregate()['evidence']"
            )
        assert "evidence" in src, module.__name__


def test_per_relation_consumers_read_the_single_edge_classifier():
    """The per-relation answer surfaces must ask the SINGLE edge classifier.

    These two modules (RC-8 / FASE F) intentionally do NOT consume the whole
    published block: they need the class of ONE edge at the moment they render
    it — ``semantic_memory`` attaches it to every relation dict, and
    ``domain_knowledge`` decides whether a connected-concept label may be
    stated plainly. The sanctioned entry point is
    ``core.evidence_census.edge_evidence_class``. Re-deriving the class from a
    template list, from the rule text, or from a private copy is exactly what
    this guard forbids — so adding a second classifier here turns it red.

    The scan is TOKEN-BASED on purpose: a guard reading raw text can be
    satisfied by a comment that merely mentions the classifier, and tripped by
    a docstring that quotes a forbidden needle. Only real code tokens count, so
    the positive anchor cannot be faked by prose.
    """
    import inspect
    import io
    import tokenize

    from core import domain_knowledge, semantic_memory

    def _names_and_ops(src):
        try:
            toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
        except (tokenize.TokenError, IndentationError, SyntaxError):
            return []
        return [(t.type, t.string) for t in toks
                if t.type in (tokenize.NAME, tokenize.OP)]

    # Forbidden: naming the private/derivation helpers in code, or rebuilding a
    # template prefix of the generator.
    forbidden_names = (
        "classify_evidence",
        "classify_text",
        "_edge_evidence_class",
        "_node_evidence_level",
    )
    for module in (semantic_memory, domain_knowledge):
        toks = _names_and_ops(inspect.getsource(module))
        names = {s for (ty, s) in toks if ty == tokenize.NAME}
        for needle in forbidden_names:
            assert needle not in names, (
                f"{module.__name__} re-derives evidence ({needle!r}); it must "
                "read the class from core.evidence_census.edge_evidence_class"
            )
        assert not any(n.startswith("DESCRIPTION_TEMPLATE_") for n in names), (
            f"{module.__name__} re-derives the generated template list"
        )
        # ``census(...)`` as a call — a private re-census, not the shared block.
        assert not any(
            toks[i][1] == "census" and toks[i + 1][1] == "("
            for i in range(len(toks) - 1)
            if toks[i][0] == tokenize.NAME
        ), f"{module.__name__} calls the census directly instead of the block"
        # Positive side of the contract: the module really does READ the single
        # classifier. A private copy would drop this code reference (a mere
        # comment mentioning it does not count — comments are not tokens here).
        assert "edge_evidence_class" in names, (
            f"{module.__name__} presents a relation without reading the single "
            "edge classifier"
        )
