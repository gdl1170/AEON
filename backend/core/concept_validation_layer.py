from __future__ import annotations

import logging
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.concept_validation")


_NOISE_TOKENS = {
    "tim", "sie", "mostra", "interni", "durante", "nuovo", "nuova", "nuovi",
    "post", "per", "con", "senza", "oltre", "verso", "sotto", "sopra",
    "dopo", "prima", "quindi", "inoltre", "tuttavia", "perché", "perche",
    "anche", "solo", "ogni", "ogni", "molto", "poco", "troppo", "più", "piu",
    "meno", "ecco", "così", "cosi", "allora", "quello", "questa", "questo",
    "questi", "queste", "quelli", "quelle", "when", "while", "then", "also",
    "with", "from", "into", "after", "before", "under", "over", "through",
    "about", "because", "however", "therefore", "always", "never", "often",
    "sometimes", "already", "still", "again", "show", "shows", "display",
    "click", "press", "enter", "select", "open", "close", "page", "click",
    "button", "menu", "toolbar", "tab", "window",
    "della", "dello", "delle", "dei", "degli", "del", "dal", "dalla",
    "dallo", "dalle", "dai", "dagli", "al", "alla", "allo", "alle", "ai",
    "agli", "nel", "nella", "nello", "nelle", "nei", "negli", "sul",
    "sulla", "sullo", "sulle", "sui", "sugli", "non", "si", "ci", "vi",
    "ne", "che", "se", "tra", "fra", "a", "ad", "da", "di", "in", "su",
    "una", "un", "uno", "un'", "alcuni", "alcune", "ogni", "tutti", "tutte",
    "questo", "questi",
    # Italian definite/indefinite articles (the root cause of "La" becoming
    # a node) and pronouns: a capitalized article is still an article.
    "il", "lo", "la", "i", "gli", "le", "l'", "the", "an",
    "io", "tu", "lui", "lei", "noi", "voi", "loro", "egli", "ella",
    "esso", "essa", "essi", "esse", "you", "he", "she", "we", "they",
    "me", "him", "her", "us", "them",
    # Interrogative/relative pronouns and adverbs: a function word alone
    # ("Qual", "Come", "Cosa", "Dove") can never denote a concept, even when
    # capitalized at sentence start (it would otherwise become a KG node when
    # a question frame like "Qual è X?" is mined as a fact).
    "qual", "quale", "quali", "qual'", "cosa", "cose", "come", "dove",
    "quando", "chi", "quanto", "quanti", "quante", "perche", "perché",
    "which", "whatever", "whose", "whoever",
    # Short adverbs and auxiliaries that end in a vowel: never a concept.
    "poi", "qui", "qua", "ora", "mai", "sia", "già", "gia", "pure", "tale",
    "sono", "era", "ero", "fui", "fosse", "ieri", "oggi", "fino", "bene",
    "dunque", "ossia", "ovvero",
}

_GENERIC_NOUNS = {
    "cosa", "parte", "modo", "caso", "punto", "tipo", "stato", "processo",
    "sistema", "elemento", "componente", "oggetto", "valore", "dato", "dati",
    "informazione", "informazioni", "contenuto", "attività", "attivita",
    "area", "campo", "contesto", "struttura", "thing", "stuff",
    "item", "way", "kind", "type", "part", "case", "point", "data", "info",
}

# Whole forms only. The pattern used to end in ``\\w*``, so every noun that merely
# BEGINS like a verb was refused as one: "do" took "documento" and "Donatello",
# "go" took "Google", "use" took "user", "contain" took "container". English
# words that are nouns as often as verbs ("set", "function", "call", "import")
# are not listed.
_VERB_PATTERNS = [
    r"^(?:"
    r"essere|avere|fare|dire|andare|venire|potere|volere|dare|vedere|sapere|"
    r"stare|parlare|pensare|trovare|chiedere|portare|lasciare|mettere|"
    r"sembrare|prendere|uscire|chiamare|arrivare|passare|dovere|tornare|"
    r"cercare|capire|rendere|perdere|scrivere|leggere|creare|usare|"
    r"utilizzare|mostrare|produrre|fornire|ottenere|cambiare|sviluppare|"
    r"costruire|lavorare|studiare|imparare|insegnare|rispondere|guardare|"
    r"ascoltare|sentire|aprire|chiudere|iniziare|finire|continuare|rimanere|"
    r"diventare|succedere|esistere|seguire|ricordare|dimenticare|aiutare|"
    r"provare|aspettare|sperare|immaginare|supporre|aumentare|diminuire|"
    r"gestire|migliorare|funzionare|definire|rappresentare|contenere|"
    r"comporre|descrivere|identificare|misurare|calcolare|confrontare|"
    r"collegare|trasformare|convertire|valutare|analizzare|verificare|"
    r"controllare|installare|eseguire|compilare|interpretare|importare|"
    r"esportare|implementare|integrare|migrare|supportare|supporta|contiene|"
    r"contengono|migliora|migliorano|semplifica|semplificano|gestisce|"
    r"gestiscono|fornisce|forniscono|produce|producono|permette|permettono|"
    r"consente|consentono|mostra|mostrano|serve|servono|aiuta|aiutano|"
    r"richiede|richiedono|viene|vengono|consiste|costituisce"
    r")$",
    r"^(?:"
    r"deploy|render|get|add|remove|delete|create|make|use|have|be|do|say|go|"
    r"can|will|see|know|think|find|ask|put|take|come|give|tell|close|write|"
    r"read|learn|teach|try|wait|hope|manage|improve|define|represent|contain|"
    r"describe|identify|calculate|compare|connect|transform|convert|evaluate|"
    r"analyze|install|execute|compile|interpret|implement"
    r")(?:s|es|d|ed)?$",
    r"^(?:using|having|being|doing|making|getting|going|giving|taking|adding|"
    r"made|done|given|shown|known|found|taken|written)$",
]

_FORBIDDEN_SUBSTRINGS = [
    "www.", "http://", "https://", "href=", "lorem", "example.com",
    "javascript:", "function()", "{", "}", "nullptr",
]

# ── Closed-class verb-form gate (F-05 / FASE 533) ────────────────────────────
#
# A label mined out of a sentence can be a verb form rather than a name:
# "Mancano i dati…" yields "Mancano", "…sono stati progettati" yields
# "progettati". The rule is deliberately closed-class — a label is rejected
# only when it is a form *generated from a verb in this lexicon* — because an
# open-ended suffix rule would swallow nouns ("piano", "italiano", "Torino").
#
# Only endings that are uniquely verbal are generated:
#   - 3rd person plural present: -ano / -ono / -iscono
#   - 3rd person singular of -isc verbs: -isce ("finisce"; unique to verbs)
#   - past participle: -ato/-uto/-ito, all four agreements
# The plain -o/-a/-e 3rd-person singular is NOT generated: it collides with
# nouns ("progetto", "domanda", "ricerca") and would reject real concepts.
_ITALIAN_VERBS = frozenset("""
abbandonare abitare accettare accompagnare accumulare acquistare adattare
adottare affidare aggiungere aiutare alimentare allineare analizzare
annotare annullare applicare apprendere aprire archiviare argomentare
arricchire assegnare assumere attendere aumentare autenticare avanzare
avere calcolare cambiare camminare capire caricare catturare causare cercare
chiamare chiudere citare classificare cogliere collaborare combinare
commentare comparire compilare completare comportare comporre comprendere
comunicare concludere condividere confermare configurare connettere
conoscere conseguire conservare considerare consigliare consumare contenere
contribuire controllare convertire correggere correggere crescere creare
custodire dare decidere dedicare definire delegare descrivere desiderare
determinare dichiarare diffondere dimostrare diminuire dirigere discutere
disporre distribuire documentare domandare durare elaborare eliminare
emergere emigrare eseguire esistere espandere esporre esprimere essere
evitare evolvere favorire fermare fidare finire fornire funzionare garantire
gestire giocare girare garantire guidare illustrare immaginare impedire
impiegare implicare importare includere indicare influenzare informare
iniziare innovare inserire installare integrare intendere interessare
interpretare introdurre investire inviare ipotizzare leggere limitare
lavorare lottare mantenere mancare migliorare misurare modificare
moltiplicare monitorare mostrare motivare muovere nascere navigare
necessitare negoziare notare nutrire ottenere ottimizzare parlare partire
passare pensare perdere permettere pianificare porre portare possedere
potere praticare prevedere produrre progettare programmare prolungare
promuovere proporre proteggere provare pubblicare raccogliere rappresentare
reagire realizzare ricevere riconoscere ricordare ridurre riferire riflettere
registrare regolare rimanere rilevare ridurre risolvere rispondere risultare
riunire rivelare salvare sapere scegliere scrivere seguire sembrare sentire
separare servire significare semplicizzare sostenere sottolineare soddisfare
spiegare stabilire stampare studiare succedere suggerire supportare supporre
sviluppare tacere tenere terminare testare tradurre trasformare trasferire
trattare trovare unire usare utilizzare valutare verificare vedere vendere
vivere volere
""".split())

# Participles and 3rd plurals that are established nouns in Italian. They are
# passed through unchanged: "i dati", "gli stati", "il risultato", "il formato".
# The feminine singular/plural participles collide with a large noun class
# ("-ata/-ita": partita, portata, durata, chiamata, camminata, fermata,
# trovata, passata, giocata, parlata), so those nouns are listed explicitly:
# the alternative (not generating the feminine forms at all) would admit
# fragments like "progettata".
_SUBSTANTIVISED_FORMS = frozenset({
    "dato", "dati", "stato", "stati", "potere", "poteri", "risultato",
    "risultati", "prodotto", "prodotti", "contratto", "contratti",
    "contenuto", "contenuti", "formato", "formati", "partito", "partiti",
    "candidato", "candidati", "laureato", "laureati", "impiegato", "impiegati",
    "avvocato", "avvocati", "deputato", "deputati", "delegato", "delegati",
    "aggregato", "aggregati", "fermato", "fermati",
    # feminine nouns that a participle rule would otherwise swallow
    "partita", "partite", "portata", "portate", "durata", "durate",
    "chiamata", "chiamate", "camminata", "camminate", "fermata", "fermate",
    "trovata", "trovate", "passata", "passate", "giocata", "giocate",
    "parlata", "parlate", "dormita",
})

_VERB_ENDINGS = {
    "are": ("ano", "ato", "ata", "ati", "ate"),
    "ere": ("ono", "uto", "uta", "uti", "ute"),
    "ire": ("iscono", "isce", "ito", "ita", "iti", "ite"),
}


def _build_verb_forms() -> Dict[str, str]:
    forms: Dict[str, str] = {}
    for verb in _ITALIAN_VERBS:
        paradigm = verb[-3:]
        endings = _VERB_ENDINGS.get(paradigm)
        if not endings:
            continue
        stem = verb[:-3]
        if len(stem) < 3:
            continue
        for ending in endings:
            forms.setdefault(stem + ending, verb)
    return forms


_VERB_FORMS: Dict[str, str] = _build_verb_forms()


# 2nd-singular imperative / 3rd-singular present forms. Unlike the generated
# forms above, the -a class collides with nouns ("domanda", "ricerca", "porta"),
# so this table is only used where the query shape disambiguates an instruction
# ("Analizza la ..."), never as a general concept gate.
_THIRD_PERSON_OR_IMPERATIVE_ENDINGS = {
    "are": ("a",),
    "ere": ("e", "i"),
    "ire": ("e", "i", "isce", "isci"),
}


def _build_imperative_forms() -> Dict[str, str]:
    forms: Dict[str, str] = {}
    for verb in _ITALIAN_VERBS:
        paradigm = verb[-3:]
        endings = _THIRD_PERSON_OR_IMPERATIVE_ENDINGS.get(paradigm)
        if not endings:
            continue
        stem = verb[:-3]
        if len(stem) < 3:
            continue
        for ending in endings:
            forms.setdefault(stem + ending, verb)
    return forms


_IMPERATIVE_FORMS: Dict[str, str] = _build_imperative_forms()


def verb_imperative_or_third_person_of(label: str) -> Optional[str]:
    """Return the infinitive when *label* is an imperative / 3rd-singular form."""
    return _IMPERATIVE_FORMS.get(str(label or "").strip().lower())


def verb_form_of(label: str) -> Optional[str]:
    """Return the infinitive when *label* is a form generated from it."""
    return _VERB_FORMS.get(label.lower())


def is_verb_form(label: str) -> bool:
    """True when the whole label is a verb form that is not substantivised.

    The allow-list keeps participles Italian uses as nouns ("stati",
    "poteri"); everything else the lexicon generates is a verb, and a verb is
    never a concept name nor the topic of an abstention. Closed class: a
    multi-word label is never a verb form here, and "dati" stays admissible.
    """
    low = str(label or "").strip().lower()
    if not low or low in _SUBSTANTIVISED_FORMS:
        return False
    if len(re.findall(r"[A-Za-zÀ-ÿ']+", low)) != 1:
        return False
    return verb_form_of(low) is not None




class ConceptValidationLayer:
    """Semantic filter applied BEFORE a node enters the Knowledge Graph.

    Answers the question: "does this element really represent knowledge?"
    Five criteria (spec v6.x section 3): semantic stability, document
    independence, reusable meaning, possible relations, future utility.
    """

    def __init__(
        self,
        min_score: float = 0.55,
        min_length: int = 2,
        max_length: int = 60,
        stopwords: Optional[set] = None,
        known_types: Optional[List[str]] = None,
    ):
        self.min_score = min_score
        self.min_length = min_length
        self.max_length = max_length
        self.stopwords = set(stopwords or _NOISE_TOKENS)
        self.known_types = known_types or [
            "concept", "language", "library", "class", "function", "module",
            "framework", "protocol", "algorithm", "data_structure", "tool",
            "technology", "standard", "paradigm", "package", "object", "type",
        ]

    # ── Public API ──

    def validate(self, label: str, context: Optional[str] = None) -> Dict[str, Any]:
        """Validate a candidate concept label. Returns score + flags + decision."""
        label = self._clean(label)
        if not label:
            return self._result(label, 0.0, ["vuoto"])
        if len(label) < self.min_length:
            return self._result(label, 0.0, ["troppo corto"])
        if len(label) > self.max_length:
            return self._result(label, 0.2, ["troppo lungo"])
        if any(b in label.lower() for b in _FORBIDDEN_SUBSTRINGS):
            return self._result(label, 0.0, ["token di rumore"])

        flags: List[str] = []
        _scores: List[float] = []

        stability, stability_reason = self._semantic_stability_detail(label)
        independence = self._document_independence(label, context)
        reusability = self._reusable_meaning(label)
        relations = self._relation_potential(label)
        utility = self._future_utility(label)

        _scores = [stability, independence, reusability, relations, utility]
        if stability < 0.4:
            flags.append("stabilità bassa")
            if stability_reason:
                flags.append(stability_reason)
        if independence < 0.4:
            flags.append("dipendente dal documento")
        if reusability < 0.4:
            flags.append("significato non riutilizzabile")
        if relations < 0.4:
            flags.append("poche relazioni possibili")
        if utility < 0.4:
            flags.append("utilità futura incerta")

        score = 0.30 * stability + 0.20 * independence + 0.20 * reusability \
            + 0.15 * relations + 0.15 * utility
        result = self._result(label, round(score, 3), flags)
        # semantic stability is a gate: noise tokens can never become concepts
        if stability < 0.4:
            result["accepted"] = False
        return result

    def is_valid(self, label: str, context: Optional[str] = None) -> bool:
        return self.validate(label, context)["accepted"]

    def filter(self, candidates: List[str],
               context: Optional[str] = None) -> List[Dict[str, Any]]:
        out = []
        for c in candidates:
            v = self.validate(c, context)
            if v["accepted"]:
                out.append(v)
        return out

    # ── Criteria ──

    # Adjectives listed as noise that also open real proper names
    # ("Nuova Delhi", "Nuova Zelanda", "Nuovo Messico"). Articles and
    # prepositions are never in this set.
    _PROPER_NAME_ADJECTIVES = frozenset({"nuovo", "nuova", "nuovi", "nuove"})
    _PROPER_NAME_FLAG = "AEON_PROPER_NAME_ADJECTIVE_EXEMPT"

    @classmethod
    def _proper_name_opening_with_adjective(cls, label: str,
                                            tokens: List[str]) -> bool:
        """True for a capitalised multi-word name opened by a listed adjective.

        Behind ``AEON_PROPER_NAME_ADJECTIVE_EXEMPT`` (default OFF): with the
        flag off the first-token stopword rule applies unchanged."""
        flag = os.environ.get(cls._PROPER_NAME_FLAG, "").strip().lower()
        if flag not in ("1", "true", "yes", "on"):
            return False
        if len(tokens) < 2 or tokens[0] not in cls._PROPER_NAME_ADJECTIVES:
            return False
        words = re.findall(r"[A-Za-zÀ-ÿ']+", label)
        return len(words) == len(tokens) and all(w[0].isupper() for w in words)

    def _semantic_stability(self, label: str) -> float:
        """Criterio 1: the label is a stable lexical form, not a verb, not noise."""
        return self._semantic_stability_detail(label)[0]

    def _semantic_stability_detail(self, label: str) -> tuple:
        """Stability score plus the closed-class reason that produced it."""
        low = label.lower()
        tokens = [w for w in re.findall(r"[A-Za-zÀ-ÿ']+", low)]
        if len(tokens) >= 2 and len({t for t in tokens}) < 2:
            return 0.1, "ripetizione"
        if tokens and tokens[0] in self.stopwords \
                and not self._proper_name_opening_with_adjective(label, tokens):
            return 0.1, "frammento"
        if len(tokens) >= 2 and tokens[-1] in self.stopwords:
            return 0.1, "frammento"
        if tokens and any(re.search(p, t) for t in tokens for p in _VERB_PATTERNS):
            return 0.1, "forma verbale"
        if is_verb_form(low):
            # A verb form mined out of a sentence is not a name. The
            # allow-list keeps substantivised participles ("stati") and this
            # branch runs before the capital-letter bonus, so "Mancano" at
            # the start of a sentence is rejected too.
            return 0.1, "forma verbale"
        if low in self.stopwords:
            return 0.1, "frammento"
        if low in _GENERIC_NOUNS:
            return 0.1, "nome generico"
        if any(re.search(p, low) for p in _VERB_PATTERNS):
            return 0.15, "forma verbale"
        if label[0].islower() and len(label) <= 4:
            # A short Italian noun ends in a vowel and has a consonant
            # ("vino", "pila", "mare"); an abbreviation ("pag", "cfr") does not.
            if (len(low) >= 3 and low.isalpha() and low[-1] in "aeiouàèéìòù"
                    and re.search(r"[^aeiouàèéìòù]", low)):
                return 0.6, ""
            return 0.3, ""
        if label[0].isupper():
            # A capitalized article/pronoun is still noise: the uppercase
            # bonus must never override a stopword ("La", "The", "Sie").
            if low in self.stopwords:
                return 0.1, "frammento"
            return 0.9, ""
        return 0.6, ""

    def _document_independence(self, label: str,
                               context: Optional[str] = None) -> float:
        """Criterio 2: the meaning must not depend on a single document."""
        if not context:
            return 0.7
        n = self._count_in_context(label, context)
        if n >= 5:
            return 0.95
        if n >= 2:
            return 0.8
        if n == 1:
            return 0.55
        return 0.35

    _ELIDED_ARTICLE = re.compile(r"^(?:l|un|d)['\u2019]", re.IGNORECASE)

    @classmethod
    def _strip_elided(cls, token: str) -> str:
        """Drop a leading elided article so `l'ossigeno` counts as `ossigeno`."""
        return cls._ELIDED_ARTICLE.sub("", token)

    @classmethod
    def _count_in_context(cls, label: str, context: str) -> int:
        """Count occurrences including simple plural/verbal inflections.

        An elided article is not a different word: `L'ossigeno` in the source
        text is the same document occurrence as the label `ossigeno`, so both
        sides are compared without the leading article.
        """
        low = cls._strip_elided(label.lower())
        stem = low[:-1] if len(low) > 5 and low[-1] in ("i", "e") else low
        if len(stem) <= 3:
            return context.lower().count(low)
        return sum(
            1 for w in (
                cls._strip_elided(t)
                for t in re.findall(r"[A-Za-zÀ-ÿ']+", context.lower())
            )
            if w == low or (w.startswith(stem) and len(w) <= len(low) + 2)
        )

    def _reusable_meaning(self, label: str) -> float:
        """Criterio 3: the label denotes a reusable, generalizable meaning."""
        low = label.lower()
        if any(w in low for w in ("python", "java", "javascript", "c++", "rust",
                                  "sql", "html", "css", "linux", "docker")):
            return 0.95
        if re.search(r"^\w+ing$", low) and len(low) > 6:
            return 0.45
        if " " in label and all(w[0].isupper() for w in label.split()):
            return 0.85
        return 0.65

    def _relation_potential(self, label: str) -> float:
        """Criterio 4: the concept can participate in relations (has/has_a/supports...)."""
        low = label.lower()
        if label[0].isupper() and len(label) > 2:
            return 0.85
        if any(t in low for t in self.known_types):
            return 0.9
        return 0.55

    def _future_utility(self, label: str) -> float:
        """Criterio 5: expected to be queried again later."""
        if re.search(r"^[A-ZÀ-Ý][a-zà-öø-ÿ]+$", label):
            return 0.85
        if " " in label and len(label) > 6:
            return 0.8
        return 0.5

    # ── Helpers ──

    @staticmethod
    def _clean(label: str) -> str:
        label = unicodedata.normalize("NFKC", label or "")
        label = label.strip().strip(".,;:!?()\"'[]{}*_#-")
        label = re.sub(r"\s+", " ", label)
        return label

    @staticmethod
    def _result(label: str, score: float, flags: List[str]) -> Dict[str, Any]:
        return {
            "label": label,
            "score": round(float(score), 3),
            "accepted": score >= 0.55,
            "flags": list(flags),
        }
