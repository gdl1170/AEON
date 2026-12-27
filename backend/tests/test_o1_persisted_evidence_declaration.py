# -*- coding: utf-8 -*-
"""RED contract test for O1-declare (RC-8 FASE G).

The persisted declaration lives in ``edge.metadata["evidence_class"]`` +
``edge.metadata["classifier_rule"]``. Contract (from the approved plan):

1. a COMPLETE persisted stamp WINS over read-time re-derivation (values that
   would re-derive as ``extracted`` keep their persisted class);
2. a read-time DETECTED ``generated`` ALWAYS wins — the persistence can never
   DOWNGRADE prose positively identified as generated (GEN-1 guard);
3. a PARTIAL stamp (class without rule, or rule without class) is fail-closed:
   the census re-derives;
4. UNKNOWN class / rule values are fail-closed: re-derives;
5. NO declaration → behavior byte-identical to classify_evidence, as before;
6. structural classes are NEVER persisted: an edge without a ``validated:``
   rule stays ``no_rule`` even when a stamp claims otherwise;
7. the same contract holds on the serialized dict shape (state.json).
"""


from core import evidence_census as ec


def _edge(rules, evidence, metadata=None):
    """Serialized dict shape (the state.json edge)."""
    return {
        "rules": list(rules),
        "evidence": list(evidence),
        "metadata": (metadata.copy() if metadata else None) or {},
    }


# a real DescriptionGenerator category template sentence (the generated prose)
GEN_SENTENCE = (
    "«Prova» è un concetto emergente rilevato nel contenuto analizzato. "
    "Rilevato in: il sistema gestisce prova."
)

ok_rule = ("validated:abc123def456",)


class TestPersistedWins:
    def test_persisted_generated_wins_over_reevaluated_extracted(self):
        # prose without a template → re-derives extracted; stamp says generated
        edge = _edge(
            ok_rule,
            ["il sistema gestisce prova"],
            {"evidence_class": "generated",
             "classifier_rule": "template:DescriptionGenerator.category"},
        )
        assert ec.classify_edge(edge) == (
            ec.GENERATED, "template:DescriptionGenerator.category")

    # a generated sentence CANNOT be downgraded to persisted extracted (GEN-1)
    def test_read_detected_generated_always_wins(self):
        edge = _edge(
            ok_rule,
            [GEN_SENTENCE],
            {"evidence_class": "extracted",
             "classifier_rule": ec.RULE_NO_TEMPLATE},
        )
        cls, rule = ec.classify_edge(edge)
        assert cls == ec.GENERATED
        assert rule != ec.RULE_NO_TEMPLATE

    def test_persisted_extracted_kept_when_source_has_no_text(self):
        # without source text the read-time would say extracted/no template;
        # the stamp froze source_comparison:verbatim and must be honored
        edge = _edge(
            ok_rule,
            ["la capitale della Norvegia è Oslo"],
            {"evidence_class": "extracted", "classifier_rule": "source_comparison:verbatim"},
        )
        assert ec.classify_edge(edge) == ("extracted", "source_comparison:verbatim")


class TestFailClosed:
    def test_class_without_rule_is_ignored(self):
        edge = _edge(
            ok_rule, ["il sistema gestisce prova"],
            {"evidence_class": "generated"},
        )
        cls, rule = ec.classify_edge(edge)
        assert cls == ec.EXTRACTED          # re-derived by the sole classifier
        assert rule == ec.RULE_NO_TEMPLATE  # not the persisted value

    def test_rule_without_class_is_ignored(self):
        edge = _edge(
            ok_rule, ["il sistema gestisce prova"],
            {"classifier_rule": "template:DescriptionGenerator.category"},
        )
        assert ec.classify_edge(edge) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)

    def test_unknown_class_is_ignored(self):
        edge = _edge(
            ok_rule, ["il sistema gestisce prova"],
            {"evidence_class": "made_up_class",
             "classifier_rule": "template:DescriptionGenerator.category"},
        )
        assert ec.classify_edge(edge)[0] == ec.EXTRACTED

    def test_class_not_in_edge_classes_must_be_seen_as_extracted(self):
        # absences and rule-shape are structural, never persisted
        edge = _edge(
            ok_rule, ["il sistema gestisce prova"],
            {"evidence_class": "no_rule",
             "classifier_rule": "no_generated_template"},
        )
        cls, rule = ec.classify_edge(edge)
        assert cls == ec.EXTRACTED
        assert rule == ec.RULE_NO_TEMPLATE


class TestNoDeclarationUnchanged:
    def test_no_metadata_classifies_as_before(self):
        edge = _edge(ok_rule, ["il sistema gestisce prova"], None)
        assert ec.classify_edge(edge) == (ec.EXTRACTED, ec.RULE_NO_TEMPLATE)

    def test_absent_evidence_stays_absent(self):
        edge = _edge(ok_rule, [], None)
        assert ec.classify_edge(edge) == (ec.ABSENT, ec.RULE_NO_EVIDENCE)


class TestStructuralNoRule:
    def test_no_rule_ignores_any_stamp(self):
        edge = _edge(
            ("maintenance:some_op",), ["il sistema gestisce prova"],
            {"evidence_class": "extracted", "classifier_rule": "no_generated_template"},
        )
        assert ec.classify_edge(edge) == (ec.NO_RULE, ec.RULE_NO_EVIDENCE)


class TestUnmodifiedEvidence:
    def test_the_stamp_never_fabricates_evidence(self):
        edge = _edge(
            ok_rule, [],
            {"evidence_class": "extracted", "classifier_rule": "source_comparison:verbatim"},
        )
        cls, rule = ec.classify_edge(edge)
        assert cls == ec.ABSENT
        assert rule == ec.RULE_NO_EVIDENCE


class TestDeterminism:
    def test_two_calls_identical(self):
        st = _edge(ok_rule, ["il sistema gestisce prova"],
                   {"evidence_class": "generated",
                    "classifier_rule": "template:DescriptionGenerator.category"})
        assert ec.classify_edge(st) == ec.classify_edge(st)
