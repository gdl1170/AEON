import sys

sys.path.insert(0, 'backend')
sys.path.insert(0, '.')

from core.concept_validation_layer import ConceptValidationLayer


def _ctx():
    return ("Python è un linguaggio di programmazione che usa classi, funzioni, "
            "variabili e decoratori per la programmazione orientata agli oggetti")


class TestSpecExamples:
    def test_accepts_real_concepts(self):
        v = ConceptValidationLayer()
        ctx = _ctx()
        for label in ["Python", "Classe", "Funzione", "Eccezione", "Decoratore",
                      "Programmazione Orientata agli Oggetti", "Cache", "Performance"]:
            r = v.validate(label, ctx)
            assert r["accepted"], f"{label} deve essere accettato (score {r['score']})"

    def test_rejects_noise_tokens(self):
        v = ConceptValidationLayer()
        ctx = "Tim e Sie mostrano gli interni durante un nuovo post"
        for label in ["Tim", "Sie", "mostra", "interni", "durante", "nuovo", "post"]:
            r = v.validate(label, ctx)
            assert not r["accepted"], f"{label} deve essere rifiutato (score {r['score']})"

    def test_rejects_verbs_and_prepositions(self):
        v = ConceptValidationLayer()
        for label in ["essere", "mostrare", "analizzare", "per", "quindi", "click"]:
            assert not v.is_valid(label), label


class TestVeto:
    def test_low_stability_is_a_gate(self):
        v = ConceptValidationLayer()
        r = v.validate("per", "per creare un corso per imparare per sempre")
        assert not r["accepted"]
        assert "stabilità bassa" in r["flags"]

    def test_capitalized_noise_in_stopwords_rejected(self):
        v = ConceptValidationLayer()
        assert not v.is_valid("Sie", "Sie hanno mostrato il post")


class TestFilter:
    def test_filter_keeps_only_valid(self):
        v = ConceptValidationLayer()
        out = v.filter(["Python", "durante", "Classe", "Tim"], _ctx())
        labels = [r["label"] for r in out]
        assert labels == ["Python", "Classe"]

    def test_short_and_long_labels(self):
        v = ConceptValidationLayer()
        assert not v.is_valid("a")
        assert not v.is_valid("x" * 80)

    def test_forbidden_substrings(self):
        v = ConceptValidationLayer()
        assert not v.is_valid("http://evil.com")
        assert not v.is_valid("www.example.com")
