"""Roundtrip tests for FASE 36 lossless outcome persistence (GP-01..GP-12).

Verifies that already-produced runtime data (premises, supporting evidence,
knowledge gaps, full conclusions, query text, confidence, strategy identity,
comparison linkage) survives serialization and process-restart recovery with
CONTENT equality — not just field presence.

Isolation: every store is rooted in a per-test tmp dir so the certified
backend/data files are never touched.
"""
from core.reasoning_engine import Inference, ReasoningTrace, ReasoningType
from core.strategy_comparison import StrategyComparison, StrategyComparisonStore, StrategyOutcome
from models.state import ReasoningOutput


def _long_conclusion(n=600):
    return "X is_a nazione nordica | " * n


def _md_output():
    return ReasoningOutput(
        reasoning_type="MEMORY_DEDUCTION",
        premises=[
            "La Norvegia è una nazione nordica e questo dato viene dalla memoria.",
            "La Svezia è una nazione nordica.",
        ],
        conclusion=("La Norvegia è una nazione nordica. | La Svezia è una nazione nordica. " * 10).strip(),
        confidence=0.7,
        supporting_evidence=[
            "From memory: La Norvegia è una nazione nordica",
            "From memory: La Svezia è una nazione nordica",
        ],
        knowledge_gaps=[
            "No direct knowledge linking: Norvegia a nazione baltica",
        ],
    )


def _re_trace():
    return ReasoningTrace(
        id="abcdef12",
        query="Perché la Norvegia è una nazione nordica?",
        inferences=[
            Inference(
                id="inf1",
                conclusion="La Norvegia è is_a nazione nordica.",
                reasoning_type=ReasoningType.DEDUCTIVE.value,
                premises=[
                    "La Norvegia è una nazione della Scandinavia.",
                    "Le nazioni della Scandinavia sono nazioni nordiche.",
                ],
                confidence=0.85,
                justification_level="likely",
                source_ids=["mem_001", "kg_node_42"],
                explanation="Deduzione da ontologia geografica.",
            ),
            Inference(
                id="inf2",
                conclusion="Svezia is_a nazione nordica.",
                reasoning_type=ReasoningType.ANALOGICAL.value,
                premises=["Nessuna analogia diretta trovata."],
                confidence=0.5,
                justification_level="speculative",
                source_ids=[],
                explanation="",
            ),
        ],
        final_conclusion="La Norvegia is_a nazione nordica. | Svezia is_a nazione nordica. " * 8,
        overall_confidence=0.64,
        duration=0.03,
        inference_available=True,
        status="completed",
    )


def _outcome(prefix="s0", strategy="REASONING_ENGINE", confidence=0.7,
             premises=None, supporting_evidence=None, knowledge_gaps=None,
             source_ids=None, structured_output=None, conclusion=None):
    return StrategyOutcome(
        event_id=f"evt_{prefix}",
        strategy=strategy,
        reasoning_path=[],
        outcome=conclusion if conclusion is not None else "outcome",
        confidence_before=confidence,
        confidence_after=confidence,
        error_before=0.2,
        error_after=0.2,
        doubt_before=0.3,
        doubt_after=0.3,
        quality=0.6,
        premises=premises,
        supporting_evidence=supporting_evidence,
        knowledge_gaps=knowledge_gaps,
        source_ids=source_ids,
        structured_output=structured_output,
    )


class TestLosslessRoundtrip:

    def _store(self, tmp_path):
        return StrategyComparisonStore(data_dir=str(tmp_path))

    def _comp(self, out_md=None, out_re=None, query_text="Perché la Norvegia è una nazione nordica?"):
        md = out_md if out_md is not None else _md_output()
        re_t = out_re if out_re is not None else _re_trace()
        from core.cognitive_router import (
            _lossless_output_blob,
            _outcome_knowledge_gaps,
            _outcome_premises,
            _outcome_source_ids,
            _outcome_supporting_evidence,
        )
        s0 = _outcome(
            "s0", "MEMORY_DEDUCTION", confidence=md.confidence,
            conclusion=md.conclusion,
            premises=_outcome_premises(md),
            supporting_evidence=_outcome_supporting_evidence(md),
            knowledge_gaps=_outcome_knowledge_gaps(md),
            structured_output=_lossless_output_blob(md),
        )
        s1 = _outcome(
            "s1", "REASONING_ENGINE", confidence=re_t.overall_confidence,
            conclusion=re_t.final_conclusion,
            premises=_outcome_premises(re_t),
            supporting_evidence=_outcome_supporting_evidence(re_t),
            knowledge_gaps=_outcome_knowledge_gaps(re_t),
            source_ids=_outcome_source_ids(re_t),
            structured_output=_lossless_output_blob(re_t),
        )
        comp = StrategyComparison(
            query_id="q_abcd1234",
            primary=s0,
            alternative=s1,
            reason="policy:UNDER_EXPLORED",
            query=query_text,
        )
        return comp

    def _roundtrip_file(self, tmp_path, comps):
        store = self._store(tmp_path)
        for c in comps:
            store.add(c)
        before = store.get_all()
        reloaded = self._store(tmp_path)
        return before, reloaded.get_all()

    def test_gp01_premises_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.primary.premises == [
            "La Norvegia è una nazione nordica e questo dato viene dalla memoria.",
            "La Svezia è una nazione nordica.",
        ]
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert before[0]["primary"]["premises"] == after[0]["primary"]["premises"]
        assert after[0]["primary"]["premises"] == comp.primary.premises

    def test_gp02_supporting_evidence_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.primary.supporting_evidence == [
            "From memory: La Norvegia è una nazione nordica",
            "From memory: La Svezia è una nazione nordica",
        ]
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert before[0]["primary"]["supporting_evidence"] == after[0]["primary"]["supporting_evidence"]
        assert after[0]["primary"]["supporting_evidence"] == comp.primary.supporting_evidence

    def test_gp03_knowledge_gaps_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.primary.knowledge_gaps == [
            "No direct knowledge linking: Norvegia a nazione baltica",
        ]
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert before[0]["primary"]["knowledge_gaps"] == after[0]["primary"]["knowledge_gaps"]
        assert after[0]["primary"]["knowledge_gaps"] == comp.primary.knowledge_gaps

    def test_gp04_complete_outcome_roundtrip(self, tmp_path):
        long = _long_conclusion()
        comp = self._comp(out_md=ReasoningOutput(
            reasoning_type="MEMORY_DEDUCTION",
            premises=["p1"],
            conclusion=long,
            confidence=0.8,
            supporting_evidence=["ev1"],
            knowledge_gaps=[],
        ))
        assert len(comp.primary.outcome) > 200
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert before[0]["primary"]["outcome"] == long
        assert after[0]["primary"]["outcome"] == long
        assert len(after[0]["primary"]["outcome"]) > 200

    def test_gp05_query_and_query_id_provenance_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.query == "Perché la Norvegia è una nazione nordica?"
        assert comp.query_id == "q_abcd1234"
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert before[0]["query"] == comp.query
        assert before[0]["query_id"] == "q_abcd1234"
        assert after[0]["query"] == comp.query
        assert after[0]["query_id"] == "q_abcd1234"
        assert after[0]["primary"]["event_id"] == after[0]["primary"]["event_id"]

    def test_gp06_confidence_before_after_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.primary.confidence_before == 0.7
        assert comp.primary.confidence_after == 0.7
        assert comp.alternative.confidence_before == comp.alternative.confidence_after
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert after[0]["primary"]["confidence_before"] == 0.7
        assert after[0]["primary"]["confidence_after"] == 0.7
        assert after[0]["alternative"]["confidence_before"] == after[0]["alternative"]["confidence_after"]

    def test_gp07_strategy_identity_roundtrip(self, tmp_path):
        comp = self._comp()
        assert comp.primary.strategy == "MEMORY_DEDUCTION"
        assert comp.alternative.strategy == "REASONING_ENGINE"
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert after[0]["primary"]["strategy"] == "MEMORY_DEDUCTION"
        assert after[0]["alternative"]["strategy"] == "REASONING_ENGINE"

    def test_gp08_comparison_linkage_roundtrip(self, tmp_path):
        comp = self._comp()
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert after[0]["comparison_id"] == before[0]["comparison_id"]
        assert after[0]["primary"]["event_id"] == "evt_s0"
        assert after[0]["alternative"]["event_id"] == "evt_s1"
        assert len(after[0]["alternative"]["structured_output"]["inferences"]) == 2

    def test_gp09_no_truncation(self, tmp_path):
        md = _md_output()
        re_t = _re_trace()
        comp = self._comp()
        assert comp.alternative.outcome == re_t.final_conclusion
        assert len(comp.alternative.outcome) > 200
        blob = comp.primary.structured_output
        assert blob["kind"] == "ReasoningOutput"
        assert blob["premises"] == md.premises
        assert blob["supporting_evidence"] == md.supporting_evidence
        assert blob["knowledge_gaps"] == md.knowledge_gaps
        re_blob = comp.alternative.structured_output
        assert re_blob["kind"] == "ReasoningTrace"
        assert re_blob["conclusion"] == re_t.final_conclusion
        assert re_blob["inferences"][0]["explanation"] == "Deduzione da ontologia geografica."
        assert re_blob["inferences"][0]["source_ids"] == ["mem_001", "kg_node_42"]
        assert len(re_blob["inferences"]) == 2
        before, after = self._roundtrip_file(tmp_path, [comp])
        assert after[0]["primary"]["structured_output"] == before[0]["primary"]["structured_output"]
        assert after[0]["alternative"]["structured_output"] == before[0]["alternative"]["structured_output"]

    def test_gp10_backward_compatibility(self, tmp_path):
        s0 = _outcome("legacy0", "REASONING_ENGINE")
        s1 = _outcome("legacy1", "MEMORY_DEDUCTION")
        comp = StrategyComparison(query_id="q_legacy", primary=s0, alternative=s1, query=None)
        d = comp.to_dict()
        assert d["primary"]["premises"] is None
        assert d["primary"]["supporting_evidence"] is None
        assert d["primary"]["structured_output"] is None
        legacy = {"comparisons": [{
            "comparison_id": "old1",
            "query_id": "q_old",
            "reason": "",
            "primary": s0.to_dict(),
            "alternative": s1.to_dict(),
            "deltas": {"quality_delta": 0.0},
            "verdict": "inconclusive",
            "evidence_quality": 0.0,
            "created_at": 1.0,
        }]}
        store = self._store(tmp_path)
        store.restore(legacy)
        assert len(store.get_all()) == 1
        assert store.get_all()[0]["primary"]["outcome"] == "outcome"

    def test_gp11_duplicate_idempotency_preserved(self, tmp_path):
        store = self._store(tmp_path)
        comp = self._comp()
        assert store.add(comp) is True
        assert store.add(comp) is False
        assert len(store.get_all()) == 1
        twin = self._comp()
        assert store.add(twin) is False
        restored = self._store(tmp_path)
        assert len(restored.get_all()) == 1
        assert restored.get_all()[0]["comparison_id"] == comp.comparison_id

    def test_gp12_restart_recovery(self, tmp_path):
        comp = self._comp()
        store = self._store(tmp_path)
        store.add(comp)
        before = store.get_all()
        reloaded = self._store(tmp_path)
        for key in ("query", "query_id", "comparison_id", "verdict", "deltas"):
            assert before[0][key] == reloaded.get_all()[0][key]
        for side in ("primary", "alternative"):
            for field in ("event_id", "strategy", "outcome", "confidence_before",
                          "confidence_after", "quality", "premises",
                          "supporting_evidence", "knowledge_gaps", "source_ids",
                          "structured_output"):
                assert before[0][side][field] == reloaded.get_all()[0][side][field]
        store3 = StrategyComparisonStore(data_dir=str(tmp_path))
        store3.restore(store3.to_dict())
        assert store3.get_all()[0]["query"] == "Perché la Norvegia è una nazione nordica?"
