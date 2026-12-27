"""English copula and verb frames: the article is not a place."""
import pytest

from core.knowledge_extraction import _classify_copula
from core.security import is_power_only


def test_english_article_is_not_a_location():
    assert _classify_copula("Marie Curie was a Polish physicist.")[0] != "part_of"
    assert _classify_copula("Flask is a web framework.")[0] != "part_of"


def test_english_location_still_resolves():
    frame = _classify_copula("The Colosseum is located in Rome.")
    assert frame[0] == "part_of" and frame[2] == "Rome"


def test_italian_location_still_resolves():
    frame = _classify_copula("Il Colosseo è a Roma.")
    assert frame[0] == "part_of" and frame[2] == "Roma"


def test_english_capital_direction():
    assert _classify_copula("Paris is the capital of France.") == ("capital_of", "Paris", "France")


@pytest.mark.parametrize("path", [
    "/api/v1/evolution/self-train", "/api/v1/dcf/aeml/export/delete", "/api/v1/algebra/run",
    "/api/v1/some/future/route",
])
def test_writes_are_closed_by_default(path):
    assert is_power_only(path, "POST") is True
    assert is_power_only(path, "GET") is False


@pytest.mark.parametrize("path", [
    "/api/v1/ask", "/api/v1/auth/login", "/api/v1/feedback", "/api/v1/conversation/new",
    "/api/v1/user/mode", "/api/v1/ethics/nudge/acknowledge",
])
def test_the_user_keeps_the_chat_and_the_session(path):
    assert is_power_only(path, "POST") is False
