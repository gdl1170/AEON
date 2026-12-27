"""RC-4B — label/explanation semantics of the "COSA HO APPRESO" renderer.

Locks the corrections A–G of the text report produced by
``KnowledgeSummaryBuilder.build_cognitive`` (the ``# COSA HO APPRESO`` renderer
reached from ``/ask`` via ``SelfKnowledge._answer_from_summarizer``). It is a
DIFFERENT consumer from the ``/api/v1/knowledge/what-i-learned`` JSON endpoint:
asserting here that the text distinguishes

    A. nodes with no RECORDED acquisition evidence (not "never encountered");
    B. acquired nodes as TECHNICAL producer provenance, not documented acquisition
       (no documentary predicate is introduced — that is a separate decision);
    C. ``verified=True`` nodes vs consolidated RELATIONS (edges);
    D. consolidated relations as KG edges with rule ``validated:<candidate_id>``,
       with the validated-without-relation candidates kept separate;
    E. the consolidation rate as NODES/(NODES) — not the share of relations;
    F. the evolutionary window as ``EvolutionaryMemory``'s CURRENT window, not
       "all of AEON's episodic memory";
    G. graph categories as a census of distinct ``node_type``;
    H. the list HEADINGS declare their class/population, so the sampled lists
       above the summary block cannot be read as a single "knowledge" ladder.

Only labels/explanations changed: no producer, threshold or count is altered.
"""

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
)


def _axes(**overrides):
    axes = {
        "signal": 245,
        "candidate": 251,
        "pending": 6,
        "rejected": 31,
        "conflicting": 11,
        "validated": 203,
        "acquired": 9,
        "consolidated": 3,
        "duplicates": 51,
        "consolidated_relations": 189,
        "validated_candidates_consolidated": 187,
        "validated_without_consolidated_relation": 16,
        "edges_referencing_nonvalidated_candidates": 2,
        "consolidation_level": 0.25,
        "labels": {
            "signal": ["nodo senza evidenza"],
            "acquired": ["language"],
            "consolidated": ["Python"],
        },
    }
    axes.update(overrides)
    return axes


def _render(axes, **summary_kwargs):
    return KnowledgeSummaryBuilder.build_cognitive(
        KnowledgeSummary(**summary_kwargs), state_axes=axes,
    )


def _line(text, prefix):
    return next((ln for ln in text.splitlines() if ln.startswith(prefix)), None)


# ── A — the missing evidence is named, not an assertion of "never met" ─────


def test_A_signal_axis_names_the_missing_evidence():
    line = _line(_render(_axes()), "• Nodi KG senza evidenza di acquisizione:")
    assert line, "signal axis line missing"
    assert line.startswith("• Nodi KG senza evidenza di acquisizione: 245")
    # it must NOT read as "knowledge never encountered"
    assert "non implica che la conoscenza non sia stata incontrata" in line
    # the criterion named is RECORDED EVIDENCE, not "no source at all"
    assert "nessuna evidenza registrata" in line
    assert "sources" in line and "evidence_ids" in line
    # a node may carry an admission stamp while having no evidence: the line
    # must say the stamp is not evidence, never that no source was recorded
    assert "stamp di ammissione" in line
    assert "NON è evidenza" in line
    assert "nessuna fonte" not in line


# ── B — acquired = technical producer provenance, not documented acquisition ─


def test_B_acquired_axis_is_technical_provenance_not_documentary():
    line = _line(_render(_axes()), "• Acquisiti:")
    assert line, "acquired axis line missing"
    assert "nodi KG" in line  # population declared
    assert "provenienza tecnica" in line
    assert "non un'acquisizione documentale" in line


def test_B_no_documentary_predicate_is_invented():
    """The renderer must not fabricate a 'documented acquisition' count."""
    text = _render(_axes())
    assert "acquisizione documentata" not in text
    assert "documentalmente acquisit" not in text


# ── C — verified NODES != consolidated RELATIONS ───────────────────────────


def test_C_consolidated_axis_distinguishes_nodes_from_relations():
    line = _line(_render(_axes()), "• Consolidati:")
    assert line, "consolidated axis line missing"
    assert "verified=True" in line
    assert "non è l'insieme delle relazioni consolidate" in line


# ── D — relations are edges with validated:<candidate_id>; no summing ──────


def test_D_relations_declare_the_edge_rule_and_keep_populations_apart():
    line = _line(_render(_axes()), "• Relazioni consolidate:")
    assert line, "relations line missing"
    assert "archi KG con evidenza di validazione, non nodi" in line
    assert "validated:<candidate_id>" in line
    assert "non si sommano ai nodi consolidati" in line
    assert "validati con relazione consolidata: 187 (candidati)" in line
    assert "validati senza relazione materializzata: 16 (candidati)" in line
    assert "archi con candidato non più validato: 2 (archi)" in line


def test_D_legacy_axes_without_counters_render_no_relations_line():
    text = _render(
        {
            "signal": 1, "candidate": 1, "validated": 1,
            "acquired": 1, "consolidated": 1,
            "labels": {"signal": ["Sigma"]},
        }
    )
    assert "Relazioni consolidate" not in text


# ── E — the rate is over NODES and is not the relation share ───────────────


def test_E_consolidation_level_declares_the_node_denominator():
    line = _line(_render(_axes()), "Livello consolidamento")
    assert line, "consolidation level line missing"
    assert line.startswith("Livello consolidamento: 25%")
    assert "consolidati / (acquisiti + consolidati)" in line
    assert "sui NODI del KG" in line
    assert "il denominatore include nodi con provenienza tecnica" in line
    assert "non è la quota di relazioni consolidate" in line


# ── F — the window belongs to EvolutionaryMemory, not all episodic memory ──


def test_F_evolutionary_window_is_named_as_evolutionary_memory():
    text = _render(_axes())
    head = next(
        (ln for ln in text.splitlines() if ln.startswith("## Evoluzione cognitiva")),
        None,
    )
    assert head, "evolution heading missing"
    assert "Memoria evolutiva" in head
    assert "EvolutionaryMemory" in head
    # the per-run fields name their store explicitly too
    assert "Concetti osservati nella finestra episodica corrente di EvolutionaryMemory" in text
    assert "Relazioni osservate nella finestra episodica corrente di EvolutionaryMemory" in text


# ── G — categories are a census of distinct node_type ─────────────────────


def test_G_categories_declare_the_node_type_census_and_breakdown():
    text = _render(
        _axes(),
        categories=[{"label": "concept", "count": 257}],
    )
    line = next((ln for ln in text.splitlines() if "Categorie" in ln), None)
    assert line, "categories line missing"
    assert "census dei tipi di nodo per node_type" in line
    assert "non un delta" in line
    assert line.rstrip().endswith("1 [tipi: concept=257]")


def test_G_categories_omit_breakdown_when_empty():
    line = next(
        (ln for ln in _render(_axes()).splitlines() if "Categorie" in ln), None,
    )
    assert line, "categories line missing"
    assert "census dei tipi di nodo per node_type" in line
    assert "[tipi:" not in line


# ── determinism / no cross-population summing ─────────────────────────────


def test_render_is_deterministic_and_counts_are_untouched():
    a = _render(_axes(), categories=[{"label": "concept", "count": 257}])
    b = _render(_axes(), categories=[{"label": "concept", "count": 257}])
    assert a == b
    # 3 verified nodes are reported as nodes, 189 relations as edges, 16 as
    # candidates: they are never summed into one number.
    assert "• Consolidati: 3" in a
    assert "• Relazioni consolidate: 189" in a
    assert "validati senza relazione materializzata: 16" in a
    assert "192" not in a.split("## Assi di acquisizione", 1)[1]


# ── H — the list HEADINGS name their class/population ─────────────────────
# RC-4B corrected the BULLETS of the summary block; the sampled list headings
# above it still carried the bare names, so a reader who only skims the
# headings could still read "Conoscenze validate" as KG knowledge and
# "Conoscenze acquisite" as a documentary acquisition.


def _axes_with_lists():
    return _axes(labels={
        "signal": ["nodo senza evidenza"],
        "candidate": ["Un candidato"],
        "validated": ["Un candidato validato"],
        "acquired": ["language"],
        "consolidated": ["Python"],
    })


def _heading(text, title):
    return next(
        (ln for ln in text.splitlines() if ln.startswith(f"## {title}")), None,
    )


def test_H_validated_heading_declares_candidates_not_kg_nodes():
    head = _heading(_render(_axes_with_lists()), "Conoscenze validate")
    assert head, "validated heading missing"
    assert "candidati del CandidateStore" in head
    assert "non nodi del KG" in head


def test_H_acquired_heading_declares_technical_provenance():
    head = _heading(_render(_axes_with_lists()), "Conoscenze acquisite")
    assert head, "acquired heading missing"
    assert "nodi KG con provenienza tecnica" in head
    assert "non un'acquisizione documentale" in head


def test_H_consolidated_heading_declares_verified_true():
    head = _heading(_render(_axes_with_lists()), "Conoscenze consolidate")
    assert head, "consolidated heading missing"
    assert "verified=True" in head


def test_H_population_correct_headings_stay_byte_compatible():
    """The headings that were already population-correct keep their exact
    prefix, so consumers keying on them are not broken."""
    text = _render(_axes_with_lists())
    assert "## Nodi KG senza evidenza di acquisizione" in text
    assert "## Candidati estratti" in text


def test_H_open_hypotheses_line_names_its_store():
    """``hypotheses_open`` reads the internal thought engine, not the KG: a
    node literally named "Ipotesi" is a different population."""
    text = _render(_axes())
    line = next((ln for ln in text.splitlines() if "Ipotesi aperte" in ln), None)
    assert line, "open hypotheses line missing"
    assert "InternalThoughtEngine" in line
