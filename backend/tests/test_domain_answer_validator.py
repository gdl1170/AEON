"""Domain answer validation tests — rule-based relevance checks."""

import pytest

from core.domain_answer_validator import DomainAnswerValidator


@pytest.fixture()
def validator():
    return DomainAnswerValidator()


class TestDomainContainment:
    def test_relevant_answer_accepted(self, validator):
        res = validator.validate(
            "cosa conosci di Python?",
            "# Conoscenza su python\nPython è un linguaggio di programmazione",
            "python",
        )
        assert res["valid"] is True
        assert res["contains_domain"] is True

    def test_off_domain_answer_blocked(self, validator):
        res = validator.validate(
            "cosa conosci di Python?",
            "Oggi il meteo è soleggiato con cielo sereno",
            "python",
        )
        assert res["valid"] is False
        assert res["off_domain"] is True

    def test_ram_blocked(self, validator):
        res = validator.validate(
            "cosa conosci di Python?",
            "RAM 16GB consigliata",
            "python",
        )
        assert res["valid"] is False

    def test_ansa_blocked(self, validator):
        res = validator.validate(
            "cosa conosci di Python?",
            "ansa.it riporta le ultime notizie",
            "python",
        )
        assert res["valid"] is False

    def test_missing_domain_blocked(self, validator):
        res = validator.validate(
            "cosa conosci di Python?",
            "Conosco solo la teoria dei gatti e dei cani",
            "python",
        )
        assert res["valid"] is False
        assert res["contains_domain"] is False


class TestRelatedConceptBridge:
    def test_related_concepts_allow_bridge(self, validator):
        res = validator.validate(
            "quanto conosci il linguaggio Go",
            "Discussione su goroutine e canali nel runtime",
            "go",
            related=["goroutine", "canali"],
        )
        # "go" non compare letteralmente; il bridge avviene solo se un token
        # del dominio appare nei related: qui fallisce volutamente senza bridge
        assert res["valid"] is False


class TestEdgeCases:
    def test_empty_answer_blocked(self, validator):
        res = validator.validate("cosa conosci di X?", "", "x")
        assert res["valid"] is False

    def test_no_domain_blocks(self, validator):
        res = validator.validate("ciao", "risposta generica", "")
        assert res["valid"] is False
