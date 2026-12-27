import sys

sys.path.insert(0, 'backend')
sys.path.insert(0, '.')

import numpy as np

from core.concept_validation_layer import ConceptValidationLayer
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.graph_ingestion import safe_add_edge, safe_add_node
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine, authorized_write
from core.quality_contract import (
    ConceptCandidate,
    Outcome,
    ProcedureCandidate,
    QualityContractLayer,
    ReasonCode,
    RelationCandidate,
    StatementCandidate,
    _FailOpenQualityContractLayer,
    get_quality_contract_layer,
)


def _emb(label: str) -> np.ndarray:
    return np.random.RandomState(abs(hash(label)) % (2**32)).rand(384)


class TestReasonCodes:
    def test_noise_concepts_rejected_with_code(self):
        q = QualityContractLayer()
        for label in ["La", "Live", "Programma", "Class", "App"]:
            d = q.validate_concept(ConceptCandidate(label=label, confidence=0.9))
            assert d.outcome == Outcome.REJECT, label
            assert d.code == ReasonCode.MENU_TEXT, label

    def test_real_concepts_accepted(self):
        q = QualityContractLayer()
        for label in ["Roma", "Sinner", "CISSP exam", "Python", "Eccezione"]:
            d = q.validate_concept(ConceptCandidate(label=label, confidence=0.8))
            assert d.outcome == Outcome.ACCEPT, label

    def test_short_and_html_labels_rejected(self):
        q = QualityContractLayer()
        assert q.validate_concept(
            ConceptCandidate(label="X")).code == ReasonCode.SHORT_TOKEN
        assert q.validate_concept(
            ConceptCandidate(label="<a>")).code == ReasonCode.HTML_FRAGMENT
        assert q.validate_concept(
            ConceptCandidate(label="http://evil")).code == ReasonCode.HTML_FRAGMENT
        assert q.validate_concept(
            ConceptCandidate(label="Home | News • Live")).code == ReasonCode.BREADCRUMB

    def test_stopword_code_from_cvl(self):
        q = QualityContractLayer()
        # "Eseguire" is a verb form: passes the noise gate but fails the
        # semantic-stability gate → STOPWORD code.
        d = q.validate_concept(ConceptCandidate(label="Eseguire", confidence=0.9))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.STOPWORD


class TestRelations:
    def test_valid_relation_accepted(self):
        q = QualityContractLayer()
        d = q.validate_relation(RelationCandidate(
            subject="Roma", predicate="has", object="Italia", confidence=0.8,
            source_document="doc.html",
        ))
        assert d.outcome == Outcome.ACCEPT, d.message

    def test_noise_subject_rejected(self):
        q = QualityContractLayer()
        d = q.validate_relation(RelationCandidate(
            subject="La", predicate="has", object="Italia", confidence=0.8,
        ))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.MENU_TEXT

    def test_invalid_predicate_rejected(self):
        q = QualityContractLayer()
        d = q.validate_relation(RelationCandidate(
            subject="Roma", predicate="capitale", object="Italia", confidence=0.8,
        ))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.INVALID_RELATION

    def test_cross_document_pending_without_source(self):
        q = QualityContractLayer()
        d = q.validate_relation(RelationCandidate(
            subject="Roma", predicate="has", object="Italia",
            confidence=0.8, source="web",
        ))
        assert d.outcome == Outcome.PENDING
        assert d.code == ReasonCode.CROSS_DOCUMENT


class TestProcedures:
    def test_valid_procedure_accepted(self):
        q = QualityContractLayer()
        d = q.validate_procedure(ProcedureCandidate(
            name="Backup Giornaliero",
            steps=["Salva i file", "Comprimi", "Verifica"],
            confidence=0.8,
        ))
        assert d.outcome == Outcome.ACCEPT, d.message

    def test_procedure_without_steps_rejected(self):
        q = QualityContractLayer()
        d = q.validate_procedure(ProcedureCandidate(
            name="Backup Giornaliero", steps=[], confidence=0.8,
        ))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.INVALID_PROCEDURE

    def test_title_copy_description_rejected(self):
        q = QualityContractLayer()
        d = q.validate_procedure(ProcedureCandidate(
            name="Backup Giornaliero",
            description="Backup Giornaliero",
            steps=["Salva"], confidence=0.8,
        ))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.TITLE_COPY

    def test_noise_procedure_rejected(self):
        q = QualityContractLayer()
        d = q.validate_procedure(ProcedureCandidate(
            name="Home", steps=["Apri"], confidence=0.8,
        ))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.MENU_TEXT


class TestStatements:
    def test_statement_noise_rejected(self):
        q = QualityContractLayer()
        d = q.validate_statement(StatementCandidate(text="Live", confidence=0.9))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.MENU_TEXT

    def test_statement_breadcrumb_rejected(self):
        q = QualityContractLayer()
        d = q.validate_statement(
            StatementCandidate(text="Home | News | Leggi Altro", confidence=0.9))
        assert d.outcome == Outcome.REJECT
        assert d.code == ReasonCode.BREADCRUMB

    def test_statement_accepted(self):
        q = QualityContractLayer()
        d = q.validate_statement(StatementCandidate(
            text="Roma è la capitale di Italia", confidence=0.9,
            source_document="doc.html",
        ))
        assert d.outcome == Outcome.ACCEPT


class TestDecisionLog:
    def test_ring_buffer_records_and_bounds(self):
        q = QualityContractLayer(decision_log_size=8)
        q.reset_decisions()
        for i in range(20):
            q.validate_concept(ConceptCandidate(label="La", confidence=0.9))
        recent = q.recent_decisions()
        assert len(recent) == 8
        assert all(d.outcome == Outcome.REJECT for d in recent)

    def test_reset_decisions(self):
        q = QualityContractLayer()
        q.reset_decisions()
        q.validate_concept(ConceptCandidate(label="La", confidence=0.9))
        assert len(q.recent_decisions()) == 1
        q.reset_decisions()
        assert len(q.recent_decisions()) == 0


class TestSharedInstance:
    def test_shared_instance_is_singleton(self):
        assert get_quality_contract_layer() is get_quality_contract_layer()

    def test_concept_allowed_maps_reject_to_false(self):
        q = QualityContractLayer()
        assert not q.concept_allowed("La", confidence=0.9)
        assert q.concept_allowed("Roma", confidence=0.8)

    def test_relation_allowed_maps_reject_to_false(self):
        q = QualityContractLayer()
        assert not q.relation_allowed("La", "has", "Italia")
        assert q.relation_allowed("Roma", "has", "Italia")


class TestFailOpen:
    def test_fail_open_proxy_accepts_everything(self):
        proxy = _FailOpenQualityContractLayer()
        assert proxy.concept_allowed("La")
        assert proxy.relation_allowed("La", "has", "Italia")
        assert proxy.validate_concept().outcome == Outcome.ACCEPT


class TestIngestionIntegration:
    def test_safe_add_node_rejects_noise(self):
        kg = EnhancedKnowledgeGraph()
        for label in ["La", "Live", "Programma", "Class", "App"]:
            assert safe_add_node(kg, label, embed_fn=_emb, source="web") is None
        assert len(kg.nodes) == 0

    def test_safe_add_node_accepts_real_concepts(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            for label in ["Roma", "Sinner", "Python"]:
                assert safe_add_node(kg, label, embed_fn=_emb, source="web") is not None
        assert len(kg.nodes) == 3

    def test_safe_add_edge_rejects_noise_subject(self):
        kg = EnhancedKnowledgeGraph()
        assert safe_add_edge(kg, "La", "Italia", "has",
                             embed_fn=_emb, source="web") is None
        assert len(kg.nodes) == 0

    def test_safe_add_edge_accepts_valid_triple(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            eid = safe_add_edge(kg, "Roma", "Italia", "has",
                                embed_fn=_emb, source="web")
        assert eid is not None
        assert len(kg.edges) == 1

    def test_submit_candidate_rejects_noise(self):
        kae = KnowledgeAcquisitionEngine()
        assert kae.submit_candidate("La", "has", "potere", source="web") is None
        assert kae.submit_candidate("Live", "supports", "Programma", source="web") is None

    def test_submit_statement_rejects_noise(self):
        kae = KnowledgeAcquisitionEngine()
        assert kae.submit_statement("Home | News | Leggi Altro", source="web") is None
        assert kae.submit_statement("Live", source="web") is None

    def test_submit_statement_accepts_prose(self):
        kae = KnowledgeAcquisitionEngine()
        c = kae.submit_statement("Roma è la capitale di Italia", source="web")
        assert c is not None


class TestRootCause:
    def test_cvl_rejects_capitalized_articles(self):
        cv = ConceptValidationLayer()
        ctx = "La città ha annunciato una nuova iniziativa"
        for label in ["La", "The", "Sie"]:
            assert not cv.is_valid(label, ctx), label

    def test_cvl_still_accepts_capitalized_nouns(self):
        cv = ConceptValidationLayer()
        ctx = "Python è un linguaggio di programmazione orientato agli oggetti"
        for label in ["Classe", "Funzione", "Eccezione", "Decoratore"]:
            assert cv.is_valid(label, ctx), label

    def test_honorific_no_longer_extracts_article_as_person(self):
        from core.knowledge_extraction import EntityExtractor
        ex = EntityExtractor()
        ents = ex.extract("il presidente La città ha firmato l'accordo",
                          ["il presidente La città ha firmato l'accordo"])
        names = [e.name for e in ents]
        assert "La" not in names
        assert all(e.type != "persona" for e in ents if e.name == "La")
