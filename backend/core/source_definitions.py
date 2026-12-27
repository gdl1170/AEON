"""The sentence with which a source AEON has read defines a term. Read-only.

The graph keeps relations, so a term may have many and still no definition while
a book defines it in plain words. That sentence is quoted with its source; it is
what a document says, not verified knowledge, and nothing is written.
"""
from __future__ import annotations

import math
import os
import re
from types import SimpleNamespace
from typing import Any, Iterable, List, Optional, Pattern, Sequence, Tuple

_QUESTION = re.compile(
    r"^\s*(?:(?:spiegami|dimmi|sai)\s+)?(?:(?:che\s+)?cos(?:a\s+(?:è|sono|fa(?:nno)?(?=\s+(?:(?:il|lo|la|i|gli|le|un|uno|una)\s|l['’]|un['’])))|['’]\s*è)|what\s+(?:is|are)"
    r"|(?:che\s+)?cosa\s+(?:significa(?:no)?|vuol\s+dire)|definisci|a\s+(?:che\s+)?cosa\s+serv(?:e|ono)"
    r"|chi\s+(?:è|sono)(?=\s+(?:(?:il|lo|la|i|gli|le)\s|l['’])))\s+"
    r"(?:(?:il|lo|la|i|gli|le|un|uno|una|an?|the)\s+|l['’]|un['’])?(?P<term>[^?.!,]{2,60}?)\s*[?.!]*\s*$",
    re.IGNORECASE)
# A dot inside an abbreviation or a number does not end the sentence.
_GOES_ON = r"[\w)]|\s(?-i:[a-zà-ù(])"
_REST = r"(?:[^.?…]|\.(?=" + _GOES_ON + r")){12,320}?(?:\.(?!" + _GOES_ON + r")|(?<=\))\.|…)"
_ARTICLE = r"(?:In\s\w+,\s)?(?:(?:Il|Lo|La|I|Gli|Le|Un|Uno|Una|The|An?)\s+|L['’]|Un['’])?"
_DEFINES = (
    r"(?:\s*\([^()?]{2,60}\))?,?\s+(?P<verb>è|sono|is|are)\s+(?:\w+mente\s+)?"
    r"(?:(?:un|uno|una|an?)\s+|un['’]|(?:un\s+)?insieme\s+di\s+|classificat[oaie]\s+come\s+)"
    r"(?!seguent|following|parte\s)" + _REST)
# "I mattoni sono i pezzi con cui si costruisce il muro."
_DEFINES_BY_CLAUSE = (r"\s+(?P<verb>è|sono)\s+(?:(?:il|lo|la|i|gli|le)\s+|l['’])\w+\s+"
                      r"(?:che|(?:da|in|con|su|a|per)\s+cui)\s+" + _REST)
# "Cookies are small files a website can save …": a plural noun, not a state.
_PLURAL = (r"s\s+(?P<verb>are)\s+(?:(?!also|not|always|\w+(?:ed|ing|ly)\b)[\w-]+\s+){0,2}"
           r"(?!always|as|this|less|across)[\w-]+s\s+" + _REST)
# What it does, said of the kind and not of one instance.
_ROLE = r"\s+(?P<verb>serv(?:e|ono)\s+a|studia(?:no)?|si\s+occupa(?:no)?\s+d\w+)\s+" + _REST
# "Un protocollo definisce …" says what a protocol is; "Il protocollo definisce
# …" is about one protocol, met before in the text.
_STATES = r"\s+(?P<verb>definisce|consiste\s+(?:in|nel\w*)|rappresenta)\s+" + _REST
_MADE_OF = (r"\s+(?P<verb>è|sono)\s+(?:compost|format|costituit)[oaie]\s+da\w*\s+" + _REST)
# "VLR (Very Long Rope), attrezzo a uso di montagna, …"
# The bracket must spell the acronym out: "VLR (Paragrafo 7.4), regge …" does not.
_APPOSITION = r"\s*\({initial}[a-zA-Z]+(?:[ -][a-zA-Z]+)+\),\s+(?P<verb>(?!è\b)[a-zà-ù]\w+)\s+(?:a|di|d['’]|per|del\w*|dell['’])\s?" + _REST
# "La CPU (Central Processing Unit, …), o microprocessore, è il cervello …": the
# bracket spells the acronym out, so what follows it says what it is.
_SPELLED_OUT = (r"\s*\({initial}[^()?]{4,90}\)(?:,?\s+o\s+\w+)?,?\s+"
                r"(?P<verb>è|is|are|sono|un[oa]?(?=\s)|un(?=['’]))(?!\s+(?:stat|usat|anche|quindi|molto|più)\w*)\s?" + _REST)
# "Il DNS viene utilizzato da altri protocolli … per tradurre i nomi …"
_IS_FOR = (r"\s+(?P<verb>(?:è|sono|viene|vengono)\s+(?:\w+\s+)?(?:utilizzat|usat|impiegat)[oaie]\s[^.]{0,120}?\bper\s+\w+r(?:e|si|n?l[oaie])\b"
           r"|(?:permett|consent)(?:e|ono)\s+(?:a\s[^.]{2,40}?\s)?di\b|serv(?:e|ono)\s+(?:a|per)\b"
           r"|(?:is|are)\s+(?:\w+\s+)?used\s+(?:to|for)\b|allows?\b|si\s+occupa(?:no)?\s+d\w+)\s+" + _REST)
_CHECKBOX = re.compile(r"[\ue000-\uf8ff□☐❑❏]")  # PDF symbol fonts land in the private area
# Words lost with the blanks: "una scatola da un coperchio che chiude un che serve".
_BLANK = re.compile(r"\s[,;.](?!\w)|\bun[oa]?\s+(?:da|di|e|è|può)\b|\bun\s+che\b")
_NUMBER_AFTER_IT = re.compile(r"(?<!\bport)(?<!\bporta)[:\s]\d{1,3}\.$", re.I)
# "… sviluppato da: a Google b Microsoft c OpenAI": the answers of a quiz.
#: A heading run into the text: "… e scheda madre Nell’unità centrale".
_GLUED_HEADING = re.compile(r"[a-zà-ù]\s(?:Per|Nel|Il|La|Lo|I|Gli|Le|Un|Una|Questo|Questa)\s|[a-zà-ù]\s(?:Nell|L|Un|Dell)['’]"
                            r"|^\w+\s(?:Hanno|Sono|È)\s|\w\sSi\s[a-z]")
_NEXT_SENTENCE = re.compile(r"(?<=\w)\s(?:Infine|Inoltre|Tuttavia|Invece|Quindi),\s.*$")
#: A caption run into the text: "… uscita λout Figura 3.43 Scenario di congestione".
_CAPTION = re.compile(r"[a-zà-ù)]\s(?:Figura|Tabella|Figure|Table)\s\d+[.-]\d+\s(?:[A-ZÀ-Ü]\w+\s\w)")
_CHOICES = re.compile(r"\b[aA]\s\w[^.]*\s[bB]\s\w[^.]*\s[cC]\s\w|\((?:indica|scegli|segna)\s")
#: What a page holds besides its statements.
_NOT_A_STATEMENT = re.compile("|".join((
    r"^(?:Figura|Tabella|Figure|Table)\s\d", r"\s\|\s", r"•[^•]*•",  # a caption, a page footer, a list
    r"<\w+\s[^>]*>", r"[{}]", r"\w/\s\w", r"©|\bISBN\b",  # code, two answers to choose from, the title page
    r"\b(?:dovete|potete|vedrete)\b", r"(?:[,)]|\be)\s(?:scegli|fai\s+clic|clicca|digita|trascina)\b",  # steps for the reader
    r"\w-\s\d{1,4}\s", r"(?:\b[A-ZÀ-Ü]{2,}\b[\s=\d]+){3}",  # a page header inside a word, a title in capitals
    r"[a-zà-ù]\s[A-ZÀ-Ü][a-zà-ù]+(?:are|ere|ire)\s(?:(?:il|lo|la|i|gli|le|un|una|dei|delle)\s|l['’])")))  # "… Scrivere il codice …"
_BROKEN_WORD = re.compile(r"(?<=\w)-\s(?:•\s)?(?=[a-zà-ù])")
_HOW = re.compile(
    r"^\s*come\s+funzionan?o?\s+(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|l['’]|un['’])?"
    r"(?P<term>[^?.!,]{2,60}?)\s*[?.!]*\s*$", re.IGNORECASE)


def careful() -> bool:
    """Whether a quote must also give what is asked (``AEON_CAREFUL_ANSWERS``, off by default)."""
    return os.environ.get("AEON_CAREFUL_ANSWERS", "").strip().lower() in ("1", "true", "yes", "on")


def definition_term(query: str) -> str:
    """"router" for "cos'è un router?"; empty when no definition is asked."""
    m = _QUESTION.match(str(query or ""))
    return m.group("term").strip() if m else ""


_WHAT_FOR = re.compile(r"^\s*(?:a\s+(?:che\s+)?cosa\s+serv|(?:che\s+)?cosa\s+fa(?:nno)?\b)", re.IGNORECASE)


def purpose_term(query: str) -> str:
    """"DNS" for "a cosa serve il DNS?": what it is for, not what it is."""
    return definition_term(query) if _WHAT_FOR.match(str(query or "")) else ""


def mechanism_term(query: str) -> str:
    """"internet" for "come funziona internet?"."""
    m = _HOW.match(str(query or ""))
    return m.group("term").strip() if m else ""


def _definitions_of(term: str) -> List[Pattern[str]]:
    """Best kind first: what a thing is, what it states, what it is made of."""
    start, name = (r"(?:^|[.!?:;•)]\s+" if term.isupper() else r"(?:^|[.!?:;•]\s+") + r"|[➜►▶]\s*)", re.escape(term)
    more: List[str] = []
    if careful():
        from core.question_wordings import more_definitions, names

        name, more = names(term), more_definitions(term, _REST, _ARTICLE)
    article = r"(?:(?:Il|Lo|La|Un|Uno|Una)\s+|L['’]|Un['’])"
    general = r"(?:Una?\s+|Uno\s+|Un['’])" + ("?" if term.isupper() else "")
    return [re.compile(before + "(" + body + ")", re.IGNORECASE) for before, body in (
        (start, _ARTICLE + name + _DEFINES),
        # It often follows a heading, not a full stop: then the article, which
        # must be capitalised, marks the start of the sentence.
        (r"(?:^|\s)", article + name + _DEFINES),
        (r"(?:^|\s)", article.replace("Una)", "Una|I|Gli|Le)") + name + _DEFINES_BY_CLAUSE),
        (start, name + _PLURAL),
        (r"(?:^|\s)", name + _APPOSITION.replace("{initial}", re.escape(term[:1]))),
        *([(r"(?:^|\s)", "(?:" + article + ")?" + name + _SPELLED_OUT.replace("{initial}", re.escape(term[:1])))]
          if term.isupper() else []),
        (start, general + name + _STATES),
        (r"(?:^|\s)", article.replace("Una)", "Una|I|Gli|Le)") + name + _ROLE),
        (r"(?:^|\s)", article + name + _MADE_OF),
        *((r"(?:^|[.!?:;•)]\s+|\d\s+|\s(?=(?-i:Il|Lo|La|I|Gli|Le|Un|Uno|Una|An?|The)\s|(?-i:L|Un)['’]))", body) for body in more))]


def _tidy(sentence: str) -> str:
    """Broken words joined; a bracket the page cut open is left out."""
    sentence = _BROKEN_WORD.sub("", sentence)
    sentence = _NEXT_SENTENCE.sub(".", sentence)
    sentence = re.sub(r";[^;]*:\s*\d{1,3}\.$", ".", sentence)  # the list that follows is not in it
    if sentence.count("(") > sentence.count(")"):
        sentence = sentence[:sentence.rindex("(")].rstrip(" ,;:") + "."
    return sentence


def _sentences(pattern: Pattern[str], text: str) -> Iterable[Tuple[str, str]]:
    """(sentence, verb) for each match that reads as a statement of its own."""
    from core.knowledge_extraction import _asserts_something
    from core.relation_verbalizer import is_false_item

    text = " ".join(text.split())
    for m in pattern.finditer(text):
        if _CHECKBOX.search(text, max(0, m.start(1) - 3), m.end(1)):
            continue  # an item to tick, true or false
        sentence = _tidy(m.group(1).replace("• ", ""))
        if careful() and re.match(r"(?:Figura|Tabella|Figure|Table)\s\d", sentence):
            continue  # a caption
        if (sentence[:1].isupper() and not _BLANK.search(sentence) and not _CAPTION.search(sentence)
                and not _NUMBER_AFTER_IT.search(sentence) and not _CHOICES.search(sentence) and not is_false_item(sentence)
                and _asserts_something(sentence)):
            yield sentence, m.group("verb").lower()


def _best(patterns: Sequence[Pattern[str]], term: str, sources: Iterable[Any],
          context: str = "") -> Optional[Tuple[str, str]]:
    from core.question_wordings import names
    from core.quote_fit import distance_from

    low = term.lower()
    named = re.compile(names(term), re.IGNORECASE) if careful() else None
    best = None
    for record in sources:
        for unit in record.units:
            if not (named.search(unit.text) if named else low in unit.text.lower()):
                continue
            for kind, pattern in enumerate(patterns):
                for sentence, verb in _sentences(pattern, unit.text):
                    far = distance_from(context, sentence, unit.text, record.origin) if context else 0
                    if far > 2:
                        continue  # a definition of the same word in another field
                    # Careful, "HTML (HyperText Markup Language) is …" comes before "HTML is a skill".
                    unspelled = careful() and term.isupper() and not re.search(re.escape(term) + r"\s*\(" + term[0], sentence)
                    rank = (far, verb in ("is", "are"), unspelled, kind // 4, len(sentence) < 50,
                            not re.search(r"\b(?:che|that|which)\b", sentence), len(sentence))
                    if best is None or rank < best[0]:
                        best = (rank, sentence, record.origin)
    return best[1:] if best else None


def defines(term: str, text: str) -> bool:
    """Whether ``text`` contains a sentence that defines ``term``."""
    return bool(term) and any(True for p in _definitions_of(term) for _ in _sentences(p, text))


#: "la linea del tempo" is not "tempo"; "il concetto di rete" is about "rete".
PART_OF = re.compile(r"(?!(?:significato|definizione|concetto|nozione|termine|parola|idea)\b)(.+?)\s+(?:(?:di|del|dello|della|dei|degli|delle)\s+|dell['’]\s*)"
                     r"(?:un[oa]?\s+|un['’])?(.+)", re.I)


def quoted_definition(term: str, sources: Iterable[Any]) -> Optional[Tuple[str, str]]:
    """The best defining sentence and its source, or None."""
    from core.quote_fit import head_and_context

    sources = list(sources)
    found = _best(_definitions_of(term), term, sources)
    placed = head_and_context(term) if found is None and careful() else None
    if placed:  # "funzione in Python" is a function, not Python
        return _best(_definitions_of(placed[0]), placed[0], sources, placed[1])
    last = term.split()[-1] if term.split() else ""
    if found is None and last != term and last[:1].isupper():
        # "protocollo HTTP" is defined as "HTTP"
        found = _best(_definitions_of(last), last, sources)
    part = PART_OF.match(term) if found is None and careful() else None
    if part:  # "equilibrio di un ecosistema": of that, said in the same sentence
        of = re.compile(r"\b" + re.escape(part[2]) + r"\b", re.I)
        found = _best(_definitions_of(part[1]), part[1], [SimpleNamespace(units=[u for u in r.units if of.search(u.text)], origin=r.origin)
                                                          for r in sources], part[2])
        found = found if found and of.search(found[0]) else None
    return found or _spelled_out(term, sources)


def quoted_purpose(term: str, sources: Iterable[Any]) -> Optional[Tuple[str, str]]:
    """The sentence saying what ``term`` is for, and its source, or None."""
    last = (term.split() or [""])[-1]
    name = (r"(?:protocollo\s+|servizio\s+)?" + re.escape(last if last[:1].isupper() else term) + "s?")
    if careful():  # "I pattini, o scarpe a rotelle, vengono utilizzati per …"
        from core.question_wordings import in_a_table, named_thing, names, names_of_thing

        thing = named_thing(term)
        if thing:  # "il comando ls" is "the ls command", or a row of a table
            said = r"(?:^|[.!?:;•)]\s+|\s(?=(?-i:Il|The|L['’])))(" + _ARTICLE + names_of_thing(thing) + _IS_FOR + ")"
            return (_best([re.compile(said, re.IGNORECASE)], thing, sources)
                    or _best([re.compile(in_a_table(thing), re.IGNORECASE)], thing, sources))
        name = r"(?:protocollo\s+|servizio\s+)?" + names(last if last[:1].isupper() else term) + r"(?:,\s+(?:o|ossia|detti|detto)\s[^,.]{2,60},)?"
    body = "(" + _ARTICLE + name + _IS_FOR + ")"
    return _best([re.compile(r"(?:^|[.!?:;•)]\s+)" + body, re.IGNORECASE)], last if last[:1].isupper() else term, sources)


def _spelled_out(term: str, sources: Iterable[Any]) -> Optional[Tuple[str, str]]:
    """What an acronym stands for, as printed: "Internet service provider (ISP)"."""
    if not (term.isupper() and term.isalpha() and 2 <= len(term) <= 6):
        return None
    words = r"[a-z]*[\s/-]*".join(map(re.escape, term)) + r"[a-z]+"
    full = re.compile(r"\b(" + words + r"\s*\(" + term + r"\)|" + term + r"\s\(" + words + r"\))", re.I)
    found: dict = {}
    for record in sources:
        for unit in record.units:
            if term in unit.text:
                for m in full.finditer(_BROKEN_WORD.sub("", " ".join(unit.text.split()))):
                    if term in m.group(1) and m.group(1).count(" ") > 1:
                        key = m.group(1).lower()
                        found[key] = (found.get(key, (0,))[0] + 1, m.group(1), record.origin)
    return max(found.values(), key=lambda f: (f[0], -len(f[1]), f[1]))[1:] if found else None


def statements_about(label: str, relations: Iterable[Any], limit: int = 3) -> List[str]:
    """Whole sentences behind the graph's relations that open with ``label``.

    What a book says reads better, and truer, than its fragments recomposed.
    """
    from core.knowledge_extraction import _asserts_something
    from core.relation_verbalizer import is_false_item

    named = re.compile(r"\b" + re.escape(label) + r"\b", re.IGNORECASE)
    opens = re.compile(r"^(?:(?:Ogni|Ciascun[oa]?)\s+)?" + _ARTICLE + re.escape(label) + r"\s+\w", re.IGNORECASE)
    kept: List[Tuple[Any, str]] = []
    for relation in relations:
        for raw in relation.get("evidences") or [relation.get("evidence")]:
            sentence = _tidy(re.sub(r"^(?:\d+\s+|[^\w«“\"]+)+", "", " ".join(str(raw or "").split())))
            if (relation.get("direction") == "in" or not named.search(sentence)
                    or _GLUED_HEADING.search(sentence) or _CAPTION.search(sentence) or not sentence[:1].isupper() or not sentence.endswith(".") or len(sentence) > 320
                    or re.search(r"\.{4,}|_{3,}", sentence) or _NUMBER_AFTER_IT.search(sentence) or _BLANK.search(sentence)
                    or _CHECKBOX.search(sentence) or _CHOICES.search(sentence)
                    or is_false_item(sentence) or not _asserts_something(sentence)):
                continue
            is_a = str(relation.get("relation_type") or "").lower() == "is_a"
            if all(sentence != s for _, s in kept):
                kept.append(((not opens.match(sentence), not is_a), sentence))
    # Sentences that only mention the topic are read when none is about it.
    kept.sort(key=lambda k: k[0])
    return [s for (mentions, _), s in kept if not mentions or kept[0][0][0]][:limit]


_NOT_ASKED = frozenset(
    "il lo la i gli le l un uno una di del della dello dei degli delle dell d a al alla allo ai agli alle all "
    "da dal dalla dallo dai dagli dalle dall in nel nella nello nei negli nelle nell su sul sulla sullo sui "
    "sugli sulle sull per con tra fra e ed o è sono ha hanno era erano stato stata stati state essere fatto "
    "fatta fatti fatte c ci si che chi cosa cos qual quale quali quanto quanta quanti quante come com dove "
    "rapporto relazione legame collegamento caratteristica caratteristiche sapere conosce informazioni qualcosa dammi racconta raccontami "
    "descrivi descrivimi mai quando perché perche può possono sai conosci hai parlami dimmi spiegami viene vengono se non più "
    "what who when where why how is are does do the an of".split())
_NUMBERS = (r"\d|\b(?:due|tre|quattro|cinque|sei|sette|otto|nove|dieci|dodici|cento|mille|milion\w+|"
            r"miliard\w+|two|three|four|five|six|seven|eight|ten)\b")
#: What a sentence must hold to answer these questions, besides their words.
_MUST_HOLD = (
    (re.compile(r"^\W*(?:quant[oaie]|how\s+many)\b", re.I), re.compile(_NUMBERS, re.I)),
    (re.compile(r"^\W*(?:quando|in\s+che\s+anno|when)\b", re.I), re.compile(r"\d{4}|\bsecolo\b")),
    (re.compile(r"^\W*(?:da\s+)?chi\s+(?:ha|hanno|fu|produ\w+|svilupp\w+)\b|^\W*who\b", re.I),
     re.compile(r"\b(?:da|dal|dall['’]|dallo|dalla|dai|dagli|by)\s?[A-ZÀ-Ü]")),
    (re.compile(r"^\W*(?:dove|dov['’])", re.I),
     re.compile(r"\b(?:in|nell?\w*|sull?\w*|presso|lungo|sotto|sopra|vicino|fra|tra)\b|\ba[dl]?\s+(?-i:[A-ZÀ-Ü])", re.I)),
    (re.compile(r"\b(?:porta|port)\b", re.I), re.compile(r"^(?=.*\d).{1,200}$")),
    (re.compile(r"^\W*(?:perch[éè]|come\s+mai|why)\b", re.I),
     re.compile(r"\b(?:perch[éè]|poich[éè]|grazie\s+a|a\s+causa|infatti|in\s+quanto|dato\s+che|because)\b", re.I)),
)


def _must_hold() -> Sequence[Tuple[Pattern[str], Pattern[str]]]:
    """Careful, "230 milioni di anni fa" is a time too."""
    if not careful():
        return _MUST_HOLD
    from core.quote_fit import A_TIME

    return (_MUST_HOLD[0], (_MUST_HOLD[1][0], A_TIME), *_MUST_HOLD[2:])


_MAKING = r"(?:(?:cre|invent|ide|svilupp|progett|fond)(?:at[oaie]|ò|arono)|(?:creat|develop|invent|design|found)ed)"
#: "Perché si usa X?" asks what X is good for: the verb itself is not in the answer.
_IN_USE = frozenset("usa usano usare use used serve servono utilizza utilizzano utilizzare importante utile".split())
_PURPOSE = re.compile(r"\b(?:due\s+to|grazie\s+a\w*|serv(?:e|ono)\s+a|serves?\s+as|allo\s+scopo|thanks\s+to)\b"
                      r"|^\W*[\w ]{2,40}?\s(?:è|sono|is|are)\s[^.]*\b(?:perch[éè]|because)\b", re.I)
_MADE = re.compile(r"^" + _MAKING + r"$")


def _making() -> str:
    """"creò", "è stato creato"; when careful the historic present too: "Babbage progetta …"."""
    return _MAKING if not careful() else r"(?:" + _MAKING + r"|(?:cre|invent|svilupp|progett|fond|realizz)(?:a|ano)|realizz(?:at[oaie]|ò|arono))"


#: Verbs whose participle has another stem: "chi produce X?", "è prodotto da …".
_IRREGULAR = ("prod", "scri", "dipin", "compo")


def _stem(word: str) -> str:
    irregular = next((p for p in _IRREGULAR if word.startswith(p)), "")
    return irregular or (word if len(word) <= 4 else word[:-1])


def _form(word: str) -> str:
    """A pattern for ``word`` in its other endings, as a whole word."""
    stem = _stem(word)
    return re.escape(stem) + ("" if stem == word else r"\w{0,5}" if stem in _IRREGULAR else r"\w{0,3}") + r"\b"


def _asked_words(query: str) -> List[str]:
    return [w for w in re.findall(r"[^\W_]+", str(query or "").lower().replace("’", "'"))
            if w not in _NOT_ASKED]


_ASKS = re.compile(r"^\W*(?:(?:a|di|da|in|con|per|su|chi|che|cosa|cos|quando|dove|dov|come|qual[ei]?|quant[oaie]|"
                   r"perch[éè]|who|what|when|where|which|why|how)\b)", re.I)


def is_question(query: str) -> bool:
    """False for an open request ("parlami di X"), which asks nothing precise."""
    return bool(_ASKS.match(query)) or str(query).strip().endswith("?")


def unanswered_words(query: str, topic: str, answer: str) -> List[str]:
    """What the question asks beyond ``topic`` and ``answer`` never states."""
    if not is_question(query):
        return []
    named = set(re.findall(r"[^\W_]+", topic.lower()))
    # "È registrata anche una relazione con …" declares a relation, it states nothing.
    low = " ".join(s for s in re.split(r"(?<=[.!?»])\s", answer.lower()) if "registrat" not in s)
    # "costruire" does not say what it costs
    stated = (lambda w: re.search(r"\b" + _form(w), low)) if careful() else (lambda w: _stem(w) in low)
    return [w for w in _asked_words(query) if w not in named and w not in _IN_USE and not stated(w)]


def explains(query: str, answer: str) -> bool:
    """Whether one sentence of ``answer`` gives a reason for what ``query`` asks."""
    if answer.startswith("Possibile spiegazione"):
        return True  # an abduction over a stated cause, declared as such
    stems = [_stem(w) for w in _asked_words(query)]
    reason = _MUST_HOLD[-1][1]
    return any(reason.search(s) and all(w in s.lower() for w in stems) for s in re.split(r"(?<=[.!?])\s", answer))


def _quotable(sentence: str, raw: str) -> bool:
    """Whether a sentence stands on its own and states something."""
    from core.knowledge_extraction import _HEDGED_CLAIM, _asserts_something
    from core.relation_verbalizer import is_false_item

    return (15 <= len(sentence) <= 320 and sentence[:1].isupper() and sentence.endswith(".")
            and not re.search(r"\.{4,}|_{3,}", sentence) and not _BLANK.search(sentence)
            and not _CHECKBOX.search(raw) and not _CHOICES.search(sentence)
            and not _NUMBER_AFTER_IT.search(sentence)
            and not _GLUED_HEADING.search(sentence) and not _CAPTION.search(sentence)
            and not _HEDGED_CLAIM.search(sentence)
            and not all(w[0].isupper() for w in re.findall(r"[^\W\d_]{4,}", sentence))  # a title
            and not is_false_item(sentence) and _asserts_something(sentence))


def _fits(query: str, sentence: str, reworded: bool = False) -> bool:
    from core.quote_fit import fits

    return not careful() or not _NOT_A_STATEMENT.search(sentence) and fits(query, sentence, reworded)


def answering_sentences(query: str, sources: Iterable[Any], limit: int = 2,
                        topic: str = "", opening: bool = True) -> List[Tuple[str, str]]:
    """(sentence, source) for whole sentences holding every word the question asks about.

    Never a paraphrase: a sentence with only some of the words is not an answer,
    nor is one that names them in passing: it must open with one of them, unless
    (``opening=False``) the sentence is already known to be about the topic.
    """
    from core.knowledge_extraction import _split_sentences

    words = _asked_words(query)
    why_used = bool(_MUST_HOLD[-1][0].search(query)) and any(w in _IN_USE for w in words)
    words = [w for w in words if w not in _IN_USE]
    if not words or not why_used and len(words) < 2 or not why_used and set(words) <= set(re.findall(r"[^\W_]+", topic.lower())):
        return []  # only the topic was named: nothing in particular is asked
    stems = [_stem(w) for w in words]
    forms = [_making() + r"\b" if _MADE.match(w) else _form(w) for w in words]
    stems = [s for s, w in zip(stems, words) if not _MADE.match(w)]
    asked = [re.compile(r"\b" + form, re.I) for form in forms]
    opens = re.compile(r"(?:(?:\w+\s\w+|Primo),\s)?" + _ARTICLE + r"(?:\w+\s+(?:\w+/)?)?(?:"
                       + "|".join(f for f, w in zip(forms, words) if not _MADE.match(w)) + ")", re.I)
    # Who made it: "Red Hat is a Linux distribution developed by …" is not about Linux.
    opening = opening or any(_MADE.match(w) for w in words)
    needs = ([_PURPOSE] if why_used else [must for kind, must in _must_hold() if kind.search(query)]
             + _who_does_what(query, words))
    found = {}
    for record in sources:
        for unit in record.units:
            low = unit.text.lower()
            if not all(s in low for s in stems):
                continue
            for raw in _split_sentences(" ".join(unit.text.split())):
                hits = [p.search(raw) for p in asked]
                if not all(hits) or not all(must.search(raw) for must in needs):
                    continue
                sentence = _tidy(re.sub(r"^(?:NOTE\s+|\d+\s+|[^\w«“\"]+)+", "", raw))
                if (not opening or opens.match(sentence)) and _quotable(sentence, raw) and _fits(query, sentence):
                    found.setdefault(sentence, (len(sentence.split()), record.origin))
    ranked = sorted(found.items(), key=lambda item: (item[1][0], item[0]))
    return [(sentence, origin) for sentence, (_, origin) in ranked[:limit]]


#: Beginnings of words that ask and state the same thing. Common Italian only: a
#: group is added when its words can replace each other in any subject.
_SAME = tuple(tuple(group.split()) for group in (
    "mangi nutr cib aliment", "abita vive vivo popola risied", "colleg conne unisc interconn",
    "spari scomp estin", "grand estes vast ampi maggior", "mondo terra",
    "opera lavora agisc funziona", "calor cald riscald", "divent trasform", "misur rilev esprim",
    "comput calcolator elaborator macchin", "strument dispositiv apparecchi attrezz",
    "divers different", "blocc fiss imped", "vantagg benefi pregi", "ripet iter",
    "invi mand trasme spedi raggiun", "forma compo costitui", "casa case abitazion dimor",
    "veloc rapid", "aument cresc increment", "diminu ridu", "inizi cominci avvi",
    "termin conclu fini", "mostr visualizz indic", "salv memorizz archivi conserv",
    "cancell elimin rimuov", "permett consent", "costrui realizz edific fabbric",
    "principal important fondamental", "protegg difend", "error sbagl", "scopr scopert",
    "conten contien inclu comprend", "distrugg distrutt demoli", "guid conduc",
    "antic vecchi", "insegn istru", "aiut assist", "malatti patologi", "medic dottor",
    "bambin fanciull", "nave navi imbarcazion"))
_BORN = re.compile(r"^(?:nat[oaie]|nasc\w*|nacque\w*|natal\w*)$")
_BIRTH = r"(?:nat[oaie]|nasc\w+|nacqu\w+|" + _MAKING + r")\b"
#: "come si chiama la nostra galassia?": the galaxy, whoever asks.
_OURS = re.compile(r"^(?:[mts]i[oae]|[mts]uoi|miei|tu[oae]|su[oae]|[nv]ostr[oaie])$")
#: "Il lago su cui si affaccia la villa è il Lago Azzurro": the thing, then its name.
_NAMED_SO = r"\b(?:(?:il|lo|la)\s+|l['’]){thing}[^.;:]{0,60}?\s(?:è|si\s+chiama|è\s+dett[oa]|viene\s+chiamat[oa])\s+(?:(?:il|lo|la)\s+|l['’])?(?-i:[A-ZÀ-Ü])\w+"
#: "chi è considerata la prima …?": who she is, whoever says so.
_SAID_TO_BE = re.compile(r"^(?:considerat|ritenut|definit)[oaie]$")
#: "come si chiama X?" asks for a name, which the sentence must give.
_NAMING = re.compile(r"^(?:chiam\w+|dic(?:e|ono)|nome|termine|definit\w+)$")
_NAMES = re.compile(r"\b(?:è|sono|fu|era|chiam\w+|dett[oaie]|nome)\b", re.I)
_BY_SOMEONE = r"\b(?:da|dal|dall['’]|dallo|dalla|dai|dagli|by|[Gg]razie\s+a\w*)\s?(?:\w+\s){0,3}?[A-ZÀ-Ü]|\b[A-ZÀ-Ü][\w-]+\s+(?:ha\s+|hanno\s+)?"
_WAS_CALLED = re.compile(r"\b(?:chiamat|denominat|dett)[oaie]\b|\bnome\b|\bex\b", re.I)
#: "Major Benefits and Risks of Cloud Computing …": a title, not a statement.
_TITLE = re.compile(r"(?:[A-ZÀ-Ü][\w-]+\s+(?:(?:and|of|the|e|di|del\w*)\s+)?){4}")
#: "quale dispositivo collega …?": the thing asked for does it, so it comes first.
_KIND = re.compile(r"^\W*(?:(?:in|con|a|di|da|per|su)\s+)?(?:qual[ei]?|che)\s+(?!è\b|sono\b|era\b|fu\b)([^\W\d_]{4,})", re.I)
#: "cosa rileva l'accelerometro?": the accelerometer does it, it is not done to it.
_DOES = re.compile(r"^\W*(?:(?:di|con|a|da)\s+)?(?:che\s+)?cosa\s+(?:si\s+)?([^\W\d_]{4,})\s+(?:(?:il|lo|la|i|gli|le)\s+|l['’])([^\W\d_]{3,})", re.I)
_DOER = re.compile(r"^\W*(?:quale?|che)\s+([^\W\d_]{4,})\s+([^\W\d_]{4,})", re.I)
_ACTIVE = r"(?<!\bda\s)(?<!\bdi\s)(?<!\bla\s)(?<!\buna\s)(?!\w+(?:at|ut|it|ss|rt)[oaie]\b)"  # "collega", not "collegato" nor "una misura"
#: "il pianeta più grande" is one: "i pianeti più grandi" does not say which.
_THE_MOST = re.compile(r"\b(?:il|lo|la|l['’])\s*([^\W\d_]{3,})\s+(?:più|meno)\b", re.I)
_VAGUE = frozenset("anno diverse diversi varie vari alcune alcuni".split())
#: The farthest apart, in characters, the words asked about may be: beyond it a
#: long sentence says one thing of one and another of the other.
_ONE_STATEMENT = 110
#: How close in meaning (cosine) a quoted sentence must be to the question. With
#: every word there, enough to leave out chance matches; with one word missing,
#: enough to stand for it. Measured on 100 questions, see the test.
_CLOSE, _VERY_CLOSE = 0.5, 0.72
#: The share of the question, rare words weighing more, that must be there.
_MOST_OF_IT = 0.6
_NEAR_LIMIT = 80
_STATEMENT = re.compile(r"(?:Il|Lo|La|I|Gli|Le|Un[oa]?)\s|(?:L|Un)['’]")


def _who_does_what(query: str, words: Sequence[str]) -> List[Pattern[str]]:
    """In "cosa rileva il sensore?" the sensor comes first and does the detecting."""
    if careful():
        return []  # ``quote_fit`` checks who does what
    doer, does = _DOER.match(query), _DOES.match(query)
    order = [w.lower() for w in (doer.groups() if doer else reversed(does.groups()) if does else ())]
    if not order or not all(w in words for w in order):
        return []
    first, then = map(_any_wording, order)
    return [re.compile(r"\b" + first + r".*?\b" + _ACTIVE + then, re.I)]


def _birth() -> str:
    return _BIRTH.replace(_MAKING, _making())


def _any_wording(word: str, done: bool = False) -> str:
    """A pattern for ``word`` or for the words that say the same.

    ``done``: the participle of "ha portato", which a book may write "portò".
    """
    if _BORN.match(word) or _MADE.match(word):
        return _birth()
    others, own = _replacements(word), _own_wording(word, done)
    if not careful():
        return others or own
    own = f"{own}|{re.escape(word)}s\\b"  # "files"
    return f"(?:{others}|{own})" if others else f"(?:{own})"


def _replacements(word: str) -> str:
    """The words that say the same as ``word``, as a pattern; "" when none is known."""
    from core.question_wordings import MORE_OF_THE_SAME, in_english

    groups = [g for g in (_SAME + MORE_OF_THE_SAME if careful() else _SAME) if any(word.startswith(b) and len(word) - len(b) <= 6 for b in g)]
    group = [b for g in (groups if careful() else groups[:1]) for b in g]
    same = "(?:" + "|".join(group) + r")\w{0,7}\b" if group else ""
    english = in_english(word) if careful() else ""
    return "|".join(p for p in (same, "(?:" + english + r")\b" if english else "") if p)


def _own_wording(word: str, done: bool) -> str:
    stem = word[:-1] if len(word) > 3 and word[-1] in "aeio" else word
    participle = re.match(r"(\w{3,})(?:at|ut|it)[oaie]$", word) if done else None
    participle = participle or re.match(r"(\w{3,})(?:are|ere|ire|rre)$", word) if careful() else participle  # "può rilevare"
    if participle:
        return re.escape(participle.group(1)) + r"\w{0,5}\b"
    if careful() and done and len(stem) < 4 and word[-1] in "ae":  # "crea", "creare", "creò"; not "credere"
        ends = "a(?:re|rsi|no|t[oaie]|ndo|va|vano)?|ò|i" if word[-1] == "a" else "e(?:re|rsi|ndo|va|vano)?|i(?:re|rsi|va|t[oaie])|ono|ì|ut[oaie]"
        return f"{re.escape(stem)}(?:{ends})\\b"
    return re.escape(stem) + (r"\w?\b" if len(stem) < 4 else r"\w{0,3}\b")


#: "… 12 Unità C3 Introduzione al nuoto e ai tuffi Il nuoto è uno sport …"
_PAGE_HEAD = re.compile(r"\b\d{1,3}\s+(?:Unità|Capitolo|Lezione|Modulo)\s+\w+\s")
_OPENS = re.compile(r"(?<=[a-zà-ù]\s)[A-ZÀ-Ü]\w+\s+(?:è|sono|fu|era|ha|hanno)\s")


def _without_heading(sentence: str, holds: Any) -> str:
    """"Verifica Il ghiaccio fonde." starts where its own statement starts."""
    title = re.match(r"(.{4,60})\s+(?=(?-i:[A-ZÀ-Ü]).*\b\1\b)", sentence, re.I)
    if title and holds(sentence[title.end():]):
        return sentence[title.end():]
    header = _PAGE_HEAD.search(sentence) if careful() else None
    for m in _OPENS.finditer(sentence, header.end()) if header else ():
        if holds(sentence[m.start():]):
            return sentence[m.start():]
    articles = "Il|Lo|La|I|Gli|Le|Un|Una" + ("|The|An?" if careful() else "")
    for m in reversed(list(re.finditer(r"(?<=\w\s)(?:(?:" + articles + r")\s|L['’])(?=\w)", sentence))):
        if holds(sentence[m.start():]):
            return sentence[m.start():]
    return sentence


def _span(patterns: Sequence[Pattern[str]], sentence: str) -> int:
    """How far apart the words asked about are: at their first mention or, careful, at their closest."""
    if not careful():
        first = [p.search(sentence) for p in patterns]
        return max(h.end() for h in first) - min(h.start() for h in first)
    hits = [list(p.finditer(sentence)) for p in patterns]
    spans = []
    for start in {h.start() for some in hits for h in some}:
        ends = [min((h.end() for h in some if h.start() >= start), default=None) for some in hits]
        if None not in ends:
            spans.append(max(ends) - start)
    return min(spans)


def reworded_sentences(query: str, sources: Iterable[Any], limit: int = 1,
                       similar: Any = None) -> List[Tuple[str, str]]:
    """Like :func:`answering_sentences`, for a question that uses other words.

    Every word asked about must still be there, itself or as an equivalent, and
    close to the others. ``similar(query, sentences)`` gives the closeness in
    meaning: with it, one word may be missing from a sentence that is very close.
    The sentence is quoted as printed.
    """
    from core.knowledge_extraction import _split_sentences

    does_what = re.match(r"^\W*(?:che\s+)?cosa\s+fa", query, re.I)
    if (careful() and mechanism_term(query) or not is_question(query) or definition_term(query) and not does_what
            or _MUST_HOLD[-1][0].search(query)):
        return []  # a definition or a reason has its own rules
    words = [w for w in dict.fromkeys(_asked_words(query)) if w not in _IN_USE and w not in _VAGUE
             and not (careful() and (_SAID_TO_BE.match(w) or _OURS.match(w)))]
    naming = any(_NAMING.match(w) for w in words)
    words = [w for w in words if not _NAMING.match(w)]
    kind = _KIND.match(query)
    # "quale evento ha portato Internet nelle case?": the answer is the event, which
    # need not be called so when enough of the rest is there.
    enough = len(words) > 3
    if careful() and not enough:  # two words are enough when they are the verb and its object
        from core.quote_fit import checks_roles

        enough = len(words) > 2 and checks_roles(query)
    spare = words.index(kind.group(1).lower()) if kind and kind.group(1).lower() in words and enough else -1
    alone = careful() and naming and len(words) == 1  # "come si chiama la nostra galassia?"
    if len(words) < 2 and not alone:
        return []
    low = query.lower()
    past = set(re.findall(r"\b(?:ha|hanno|è|sono|fu|furono)\s+(\w+)", low))
    asked = [re.compile(r"\b" + _any_wording(w, w in past), re.I) for w in words]
    needs = [must for asks, must in _must_hold() if asks.search(query) and must is not _MUST_HOLD[2][1]]
    needs += [re.compile(_BY_SOMEONE + _making())] if re.match(r"\W*(?:da\s+)?chi\b", low) and any(_MADE.match(w) for w in words) else []
    if naming:
        # "come si chiamava prima?" asks for another name: "è" does not give it.
        needs.append(_WAS_CALLED if re.search(r"\bchiamava", low)
                     else re.compile(_NAMED_SO.replace("{thing}", _any_wording(words[0])), re.I) if alone else _NAMES)

    most = _THE_MOST.search(query)
    needs += [re.compile(r"\b" + re.escape(most.group(1)) + r"\b.*\bpiù\b|\bpiù\b.*\b" + re.escape(most.group(1)) + r"\b", re.I)] if most else []
    kept = tuple(needs)  # what a sentence with a missing word must hold all the same
    needs += _who_does_what(query, words)
    if re.match(r"\W*dove\b", low) and any(_BORN.match(w) for w in words):
        needs.append(re.compile(r"\b(?:[Aa]d?|[Ii]n|[Nn]ell?\w*|[Pp]resso)[\s'’]+(?:\w+\s)?[A-ZÀ-Ü]"))
    if any(_BORN.match(w) or _MADE.match(w) for w in words):
        # "Norvik was founded in 1998 and sells an Orvex engine" is not about Orvex.
        name = r"\b" + r"\W+".join(_any_wording(w) for w in words if not _BORN.match(w) and not _MADE.match(w))
        needs.append(re.compile(name + r"(?!\s+(?-i:[A-Z0-9]))[^.;:]{0,45}?\b" + _birth() + r"|\b" + _birth()
                                + r"\s+(?:(?:il|lo|la|the)\s+|l['’])?" + name + r"(?!\s+(?-i:[A-Z0-9]))", re.I))

    due = [p for i, p in enumerate(asked) if i != spare]
    # "Bluetooth LE Audio" is not "Bluetooth": a name can never be the missing word.
    named = [p for w, p in zip(words, asked) if re.search(r"\S\s.*?\b" + re.escape(w[:1].upper() + w[1:]) + r"\b|\b"
                                                          + re.escape(w.upper()) + r"\b", query)]

    def holds(text: str) -> bool:
        return all(p.search(text) for p in (*due, *needs))

    found: dict = {}
    near: dict = {}
    units = [(record, unit, [bool(p.search(unit.text)) for p in asked]) for record in sources for unit in record.units]
    rarity = [math.log((1 + len(units)) / (1 + sum(there[i] for _, _, there in units))) for i in range(len(asked))]
    for record, unit, there in units:
        if sum(there) < len(asked) - bool(similar or spare >= 0):
            continue
        for raw in _split_sentences(" ".join(unit.text.split())):
            sentence = _without_heading(_tidy(re.sub(r"^(?:NOTE\s+|\d+\s+|[^\w«“\"]+)+", "", raw)), holds)
            if not holds(sentence):
                has = [bool(p.search(sentence)) for p in asked]
                share = sum(w for w, h in zip(rarity, has) if h) / (sum(rarity) or 1.0)
                if (similar and sum(has) == len(asked) - 1 and share >= _MOST_OF_IT and _STATEMENT.match(sentence)
                        and all(must.search(sentence) for must in (*kept, *named)) and _quotable(sentence, raw)
                        and _fits(query, sentence, reworded=True)):
                    near.setdefault(sentence, (share, record.origin))
                continue
            span = _span((*due, *needs), sentence)
            if span <= _ONE_STATEMENT and not _TITLE.match(sentence) and _quotable(sentence, raw) and _fits(query, sentence):
                others = sum(w not in sentence.lower() for w in words)
                found.setdefault(sentence, ((others, span, len(sentence)), record.origin))
    ranked = [(x, origin) for x, (_, origin) in sorted(found.items(), key=lambda item: (item[1][0], item[0]))]
    if similar is None:
        return ranked[:limit]
    if careful():
        from core.quote_fit import checks_roles, topic_does_it

        sure = [c for c in ranked if spare < 0 or asked[spare].search(c[0]) or topic_does_it(query)] if checks_roles(query) else []
        if sure:
            return sure[:limit]
    elif ranked and len(needs) > len(kept):
        return ranked[:limit]  # it also says who does it, or what was made: not a chance match
    ranked = ranked[:_NEAR_LIMIT]
    scores = similar(query, [x for x, _ in ranked])
    chosen = [x for x, score in sorted(zip(ranked, scores), key=lambda c: -c[1]) if score >= _CLOSE]
    if not chosen and near:
        close = [(x, near[x][1]) for x in sorted(near, key=lambda x: (-near[x][0], x))[:_NEAR_LIMIT]]
        scores = similar(query, [x for x, _ in close])
        chosen = [x for x, score in sorted(zip(close, scores), key=lambda c: -c[1]) if score >= _VERY_CLOSE]
    return chosen[:limit]


def quoted_example(term: str, sources: Iterable[Any]) -> Optional[Tuple[str, str]]:
    """A sentence saying that something named is a ``term``, and which one."""
    pattern = re.compile(
        r"(?:^|\s)((?!Quest|Quell|Ess|Ciò|Esso)[A-Z][\w-]+ (?P<verb>è) un(?:[ao]? |['’])" + re.escape(term)
        + r" che [^.?]{15,240}\.)")
    return _best([pattern], term, sources)
