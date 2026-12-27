"""Whether a sentence gives what a question asks, not only its words. Read-only.

``source_definitions`` finds sentences that hold the words of a question. "La
talpa si nutre di lombrichi" holds those of "di cosa si nutrono i lombrichi?" and
says the opposite. Here each word must also play the part it has in the question.
The rules only refuse; a question none of them knows is left alone.
"""
from __future__ import annotations

import re
from typing import Iterator, List, Optional, Tuple

from core.knowledge_intent_classifier import italian_number_variants
from core.math_functions import _NUMERATORS
from core.question_wordings import in_english as english_for
from core.relation_verbalizer import is_yes_no_question
from core.source_definitions import _BORN, _MADE, _NUMBERS, _any_wording, _making, _replacements

_ARTICLES = frozenset("il lo la l i gli le un uno una the a an".split())
_PREPOSITIONS = frozenset(
    "di del dello della dell dei degli delle d a al allo alla all ai agli alle da dal dallo dalla dall dai dagli dalle "
    "in nel nello nella nell nei negli nelle su sul sullo sulla sull sui sugli sulle con per tra fra "
    "of to for by with from on at".split())
_WORD = r"[^\W\d_]"
_THE = r"(?:(?:il|lo|la|i|gli|le|un|uno|una|the|an?|que(?:l|llo|lla|sto|sta))\s+|l'|un'|que(?:ll|st)')"
_OF = r"(?:(?:di|del|dello|della|dei|degli|delle)\s+|dell'|d')"
_BY = r"\s+(?:(?:da|dal|dallo|dalla|dai|dagli|dalle|by)\s+|(?:da|dall)')"
_CAN = r"(?:può|possono|deve|devono|riesc\w+\s+a|permett\w+\s+di|consent\w+\s+di|can|may|will)\s+(?:\w+\s+)?"
_IS = r"(?:è|sono|era|erano|fu|furono|viene|vengono|venne|vennero|is|are|was|were)\s+(?:\w+\s+)?"
#: Not done by a subject: "nutrirsi", "rilevata", "controllo", "gestione".
_NOT_DONE = (r"(?!\w*(?:[aei]re|\w{2}[aei]r(?:si|l[oaie]|ne)|(?:at|ut|it|ss|rt|st)[oaie]|zion[ei]|ment[oi]|tor[ei]|tur[ae]"
             r"|[^n\s]o|ing|tions?|ments?)\b)")
_PARTICIPLE = r"(?:nat|" + _WORD + r"{2,}(?:[aiu]t|[^aiu\W]t|s))[oaie]"
#: An aside, which the sentence does not say of its subject. An acronym or "ossia …" names it.
_ASIDE = re.compile(r"\((?!(?:ossia|cioè|ovvero)\s|\w{2,6}\))[^()]*\)")
#: "[IETF 2016]", "(Rossi 2004)": where it was read, not when it happened.
_REFERENCE = re.compile(r"\s*\[[^\]]*\]|\s*\([A-ZÀ-Ü][\w.]+(?:\s(?:e|and|et)\s[\w.]+)?,?\s\d{4}[a-z]?\)")

_ASKS_WHEN = r"^\W*(?:quando|in\s+(?:che|quale)\s+(?:anno|secolo)|when)\b"
_WHEN = re.compile(_ASKS_WHEN, re.I)
A_TIME = re.compile(r"\b\d{4}\b|\bsecolo\b|\banni\s+fa\b", re.I)
#: "in che anno è nato Internet?", "chi ha inventato Internet?".
_WHEN_MADE = re.compile(_ASKS_WHEN + r"\s+(?:è|fu|sono|furono|venne)\s+(?:stat[oaie]\s+)?(" + _PARTICIPLE + r")\s+" + _THE + r"?([^?]+)", re.I)
_WHO_MADE = re.compile(r"^\W*(?:da\s+)?(?:chi|(?:quale|che)\s+\w+)\s+(?:ha|hanno|fu|è\s+stat[oa])\s+(" + _PARTICIPLE + r")\s+" + _THE + r"?([^?]+)", re.I)
#: "di cosa si nutrono i lombrichi?", "quale organo pompa il sangue?", "dove vivono le talpe?".
#: "cosa può mangiare il ragno?", "da chi vengono mangiati gli insetti?".
_HELPS = r"(?:(?:si|ha|hanno|può|possono|poteva|potevano|deve|devono|sa|sanno|(?:riesc|serv)(?:e|ono)\s+a)\s+){0,2}"
_BEING = r"(?P<being>(?:viene|vengono|veniva|venivano|venne|vennero|è|sono|era|erano|fu|furono)\s+(?:stat[oaie]\s+)?|essere\s+)?"
_VERB_AND_TOPIC = re.compile(
    r"^\W*(?P<from>da\s+)?(?:\w{1,3}\s+)?(?P<wh>(?:che\s+)?cosa|chi|dove|quando|come|quanto(?:\s+tempo)?|(?:quale|quali|che)\s+\w{3,}(?:\s+" + _OF + r"\w+)?)\s+"
    + _HELPS + _BEING + r"(?P<verb>" + _WORD + r"{4,})\s+(?P<by>(?:da|dal|dallo|dalla|dai|dagli|dalle)\s+|dall')?" + _THE
    + r"?(?P<topic>" + _WORD + r"{2,})", re.I)
#: "a che temperatura bolle l'acqua?": only a number answers.
_A_QUANTITY = re.compile(r"^\W*(?:(?:a|di|in|con|per)\s+)?(?:che|quale)\s+(?:temperatura|velocità|altezza|lunghezza|larghezza|profondità"
                         r"|distanza|età|ora|frequenza|percentuale|peso|data|giorno|prezzo|costo|potenza|tensione|durata|capacità)\b"
                         r"|^\W*(?:(?:per|da|in|a|di|ogni)\s+)?quant[oaie]\b", re.I)
#: "dove vivono i pesci?": a place, next to the verb.
_PLACE = (r"(?:in|ne[il]|nel(?:l\w*|lo)|negli|su|su[il]|sul(?:l\w*|lo)|sugli|presso|lungo|sotto|sopra|vicino|dentro|fuori|davanti|dietro|fra|tra|ad?|al|allo|alla|ai|agli|alle"
          r"|on|at|inside|under|within)\b")
#: "come comunicano le api?": with what, through what, doing what.
_A_WAY = re.compile(r"\b(?:con|col|coi|senza|tramite|attraverso|mediante|grazie\s+a\w*|per\s+mezzo|sotto\s+forma|in\s+modo|in\s+forma"
                    r"|(?!\w*comando)\w{3,}(?:ando|endo)|\w{3,}mente|si\s+(?:usa|utilizz)\w*|basta|occorr\w+|bisogna|by|using|through|via|with)\b", re.I)
_FROM = re.compile(r"\b(?:da|dal|dallo|dalla|dai|dagli|dalle|quando|from|when)\b|\bdall'", re.I)
_COMES_TO_BE = re.compile(r"^(?:nasc|form|ottien|deriv|crea|produc)", re.I)
#: Not a deed, or a question with rules of its own.
_NO_DEED = frozenset("sono erano fanno stato stata stati state viene vengono possono devono serve servono significa significano succede accade avviene bisogna occorre conviene "
                     "cambia chiama chiamano chiamava funziona funzionano".split())
#: "di che colore è il cielo?": the sky itself, or "il colore del cielo".
_WHAT_KIND_OF = re.compile(r"^\W*(?:di\s+)?(?:che|quale)\s+(" + _WORD + r"{4,})(?:\s+\w+)?\s+(?:è|sono|ha|hanno|usa|usano|utilizza|utilizzano)\s+" + _THE + r"?((?!più|meno)" + _WORD + r"{3,})", re.I)
_COLOURS = re.compile(r"\b(?:ross|giall|azzurr|bianc|ner|grig|dorat)\w{1,3}\b|\b(?:verd[ei]|blu|celest[ei]|marron[ei]|arancion[ei]|viola|rosa)\b", re.I)
_MADE_OF = re.compile(r"^\W*(?:di|da|con)\s+(?:che\s+)?cosa\s+(?:è|sono|era|erano)\s+(?:fatt|compost|format|costituit)[oaie]\s+" + _THE + r"?(" + _WORD + r"{3,})", re.I)
_IS_MADE_OF = r"\b(?:fatt|compost|format|costituit)[oaie]\s+(?:di|da)|\bconten\w+|\bcontien\w+|\bcompren\w+|\binsieme\s+di\b|\b(?:utilizz|us)ando\b|\bricavat[oaie]\s+da|\bmade\s+(?:of|up)\b|\bconsists?\b"
_HOW_MANY = re.compile(r"^\W*quant[ie]\s+(?:(?:sono|erano)\s+(?:i|gli|le)\s+)?(" + _WORD + r"{3,})"
                       r"(?:\s+(?:ha|hanno|contiene|contengono|ci\s+sono)\s+(?:in\s+|nel\w*\s+|nell')?" + _THE + r"?(" + _WORD + r"{2,}))?", re.I)
#: "quali sono i cinque gruppi di vertebrati?": all five, not that they are five.
_WHICH_ONES = re.compile(r"^\W*quali\s+(?:sono|erano)\s+(?:i|gli|le)\s+(?:(" + _NUMBERS + r"|\d+)\s+)?(?:\w+\s+){0,1}?(" + _WORD + r"{4,})\b", re.I)
_ONE_MORE = re.compile(r"[,;]|\s(?:e|ed|o|and|or)\s", re.I)
#: Beyond this many characters a number counts something else.
_COUNTED_NEAR = 60
_ITS_NAME = re.compile(r"^\W*come\s+si\s+chiama(?:no)?\s+(?:il|lo|la|l'|i|gli|le)\s*(?:(?:[nv]ostr|[mts]i|[ts]u)[oaie]\s+)?(" + _WORD + r"{3,})(?:\s+" + _OF + r"(" + _WORD + r"{4,}))?", re.I)
#: "il pianeta più grande", "quale animale corre più veloce": one of them. "le savane più grandi": several.
_THE_MOST = re.compile(r"^\W*(?:\w+\s+)?(qual[ei]?|chi|che|dove|come)\b(?:.*\b(il|lo|la|i|gli|le)\s|.*\b(l)')?.*?\b(più|meno)\s+(" + _WORD + r"{3,})", re.I)
_MOST_OF = re.compile(r"\b(?:qual[ei]|che)\s+(?!è\b|sono\b)(" + _WORD + r"{3,})|\b(?:il|lo|la|i|gli|le)\s+(?!più|meno)(" + _WORD
                      + r"{3,})|\bl'(" + _WORD + r"{3,})", re.I)
_THE_FIRST = re.compile(r"\b(?:il|la|l')\s*(prim|ultim)[oa]\s+(" + _WORD + r"{3,})", re.I)
#: "Il Sole è una stella?", "Linux è gratuito?", "La Terra gira intorno al Sole?".
_IS_IT = re.compile(r"^\W*" + _THE + r"?(.+?)\s+(?:è|sono|era|erano)\s+(?:stat[oaie]\s+)?(" + _THE + r")?(.+?)\W*$", re.I)
_IT_DOES = re.compile(r"^\W*" + _THE + r"?(?P<who>" + _WORD + r"{3,})\s+" + _HELPS + _BEING + r"(?P<verb>" + _WORD + r"{4,})(?:\s+(?P<other>" + _WORD + r"{4,}))?", re.I)


#: "con cosa si misura la febbre?": the thermometer measures it.
_WITH_WHAT = re.compile(r"^\W*con\s", re.I)
#: "alle loro interfacce che …": what follows is about the interfaces.
_ANOTHERS = re.compile(r"\b(?:a|ad|al|allo|alla|ai|agli|alle|da|dal|dallo|dalla|dai|dagli|dalle|con|su|sul|sullo|sulla|sui|sugli|sulle|per|in|nel|nello"
                       r"|nella|nei|negli|nelle)\s+(?:(?!(?:è|sono|un|uno|una|is|are)\b)\w+\s+){1,3}(?:che|that|which)\s+$", re.I)
#: "cookies stored on a computer", "found by the system": it is done to them.
_DONE_TO_IT = re.compile(r"(?:\w+ed|sent|held|kept|found|written|stolen|made|built)\s+(?:on|by|in|at|from|with|for|to|as|inside|within|into)\b", re.I)
#: Between who does it and the verb.
_BETWEEN = frozenset("che si lo la li le ne ci può possono anche also can may would will could that which".split())
_NOBODY = frozenset("dobbiamo dovete dovrete potete possiamo bisogna occorre basta quando se e ed o ma poi quindi dove come non cui "
                    "you we they it i to and or if when where how not".split())
_NO_NAME = frozenset("the a an this that these those each any every one two your our its his my some same other following single first new of to "
                     "with in on and or by for is are".split())
_ANY_KIND = frozenset("cosa tipo tipi genere generi modo modi parte parti".split())


def _depends(said: str, start: int) -> bool:
    """Whether the noun at ``start`` hangs on a preposition: "la comunità di Internet"."""
    before = re.findall(r"[^\W_]+|[^\w\s']", said[:start].lower())
    if before and before[-1] in _ARTICLES:
        before.pop()
    elif (len(before) > 1 and before[-1].isalpha() and before[-2] in _PREPOSITIONS
            and not before[-1].endswith(("are", "ere", "ire", "rre"))):
        before.pop()  # "di piccoli lombrichi", but not "a produrre ami"
    if len(before) > 1 and re.match(r"quell[oaie]$", before[-2]):
        return False  # "una funzione simile a quella del NAT" is the NAT's
    return bool(before) and before[-1] in _PREPOSITIONS


def _on_its_own(word: str, said: str) -> Iterator[re.Match]:
    """Where ``word`` is not the complement of another noun."""
    return (m for m in re.finditer(r"\b" + word, said, re.I) if not _depends(said, m.start()))


def _deeds(verb: str, said: str) -> Iterator[re.Match]:
    """Where ``verb`` has a subject: "misura", "può misurare", "ha misurato"; not "una misura"."""
    act = _any_wording(verb, done=True)
    for m in re.finditer(r"\b(?:" + _CAN + act + r"|(?:ha|hanno|aveva|avevano)\s+(?:\w+\s+)?" + act + "|" + _NOT_DONE + act + ")", said, re.I):
        before = re.findall(r"[^\W_]+", said[:m.start()].lower())
        if _DONE_TO_IT.match(said, m.start()) or len(before) > 1 and before[-1].endswith("ly") and before[-2] in _ARTICLES:
            continue  # nor do "the newly created users" create
        if not before or before[-1] not in (_ARTICLES | _PREPOSITIONS) - {"lo"} and "non" not in before[-3:]:
            yield m


def _is_done(what: str, verb: str, said: str, by_whom: bool = True) -> bool:
    """"gli insetti sono mangiati da …", and not "senza essere mangiati"."""
    act = _any_wording(verb, done=True)
    passive = re.search(r"\b" + what + r"([^.;:]{0,25}?)\b" + ("" if by_whom else _IS) + act + (_BY if by_whom else ""), said, re.I)
    return bool(passive) and not re.search(r"\b(?:non|senza)\b", passive.group(0), re.I)


def _does(who: str, verb: str, said: str, to_itself: bool = False) -> bool:
    """"I ragni mangiano …", "… è mangiata dai ragni"; not when somebody else does it.

    ``to_itself``: "la febbre si misura" is not "la febbre misura".
    """
    by_it = re.search(r"([^.;:]{0,40})\b" + _any_wording(verb, done=True) + _BY + r"(?:\w+\s+)?" + who, said, re.I)
    if by_it and not re.search(r"\b(?:non|senza)\b", by_it.group(1), re.I):
        return True
    for doer in _on_its_own(who, said):
        rest = re.match(r"[^.;:]{0,120}", said[doer.end():]).group()
        for deed in _deeds(verb, rest):
            # "Le api volano, mentre gli orsi mangiano il miele": the bears do.
            # "Il router è un dispositivo che collega …": the router does.
            before = rest[:deed.start()]
            if _ANOTHERS.search(before) or re.search(r"\b(?:dove|cui|quando|mentre|perché|come)\s+$", before, re.I):
                continue  # "nei boschi dove vivono le api"
            if to_itself and deed.group().lower().startswith(verb[:-1]) and not re.search(r"\bsi\s+(?:\w+\s+)?$", before, re.I):
                continue
            other = re.search(r"([^\s\w]|\w+)\s+" + _THE + _WORD + r"+\s+(?:(?:che|si|ne)\s+)*$", rest[:deed.start()], re.I)
            if other is None or other.group(1).lower() in _PREPOSITIONS | {"e", "ed", "o", "è", "sono", "is", "are"}:
                return True
    return False


def _undergoes(what: str, verb: str, said: str, asked: str = "", purpose: bool = True) -> bool:
    """"… mangiano gli insetti", "… per misurare la luce", "gli insetti sono mangiati da …".

    Not "crea nella directory", nor done by a word of the question itself (``asked``).
    ``purpose``: "per misurare la luce" counts; it does not say who does it.
    """
    then = re.compile(r"\s+(?P<gap>(?:[\w']+,?\s+){0,4}?(?:l')?)(?P<what>" + what + ")", re.I)
    words = set(re.findall(r"[^\W_]+", asked.lower()))
    ends = [d.end() for d in _deeds(verb, said) if not words & set(re.findall(r"[^\W_]+", said[:d.start()].lower())[-1:])]
    ends += [m.end() for m in re.finditer(r"\b(?:per|a|to)\s+" + _any_wording(verb, done=True), said, re.I) if purpose]
    for m in filter(None, (then.match(said, end) for end in ends)):
        if re.match(r"(?:de(?:l|llo|lla|i|gli|lle)\s+(?:\w+\s+)?|dell')$", m["gap"], re.I) or not _depends(m["gap"], len(m["gap"])):
            return True
    return _is_done(what, verb, said)


def _names_one(kind: str, verb: str, asked: str, said: str) -> bool:
    """"il comando dd crea …", "IANA è un organismo che assegna …"; "i sensori rileveranno …" names none."""
    itself, act = _thing(kind), _any_wording(verb, done=True)
    in_english = {m.lower() for m in re.findall(r"\b(?:" + (english_for(kind) or "(?!)") + r")\b", said, re.I)} - number_forms(kind)
    for m in re.finditer(r"\b" + itself, said, re.I):
        before = said[:m.start()]
        if (re.match(r"\s+(?!(?:che|per|da|dal|dalla|è|sono|ha|hanno|e|o|si|non|più|which|that|is|are|to|for|used|by|and|or|can|would)\b|" + act + r")\S*\w",
                     said[m.end():], re.I)
                or re.search(r"\b(?:è|is|era)\s+(?:un[oa]?|il|lo|la|the|an?)\s+(?:\w+\s+){0,4}$|\bsono\s+$|,\s+(?:un[oa]?|an?)\s+(?:\w+\s+){0,3}$", before, re.I)
                or re.match(r"[^.;:]{0,80}?\b(?:dett|chiamat|denominat)[oaie]\b|[^.;:]{0,80}?\b(?:si\s+chiama|called|known\s+as)\b", said[m.end():], re.I)
                or m.group().lower() in in_english and (re.findall(r"[\w.-]+", before.lower()) or ["the"])[-1] not in _NO_NAME):
            return True
    if any(not re.match(itself, m[1], re.I) for m in re.finditer(r"\b" + act + _BY + r"(\w+)", said, re.I)):
        return True  # "misurata dal termometro"
    taken = set(re.findall(r"[^\W_]+", asked.lower())) | _NOBODY
    for deed in _deeds(verb, said):
        before = re.findall(r"[^\W_]+", said[:deed.start()].lower())
        while before and before[-1] in _BETWEEN:
            before.pop()
        if before and before[-1] not in taken and not re.match(itself, before[-1], re.I) and not _ANOTHERS.search(said[:deed.start()]):
            return True
    return False


def _deed_asked(asked: str) -> Optional[re.Match]:
    """Who does what in ``asked``, when that can be told."""
    m = _VERB_AND_TOPIC.match(asked)
    if (not m or m["verb"].lower() in _NO_DEED or m["topic"].lower() in _PREPOSITIONS
            or m["being"] and not m["from"] and not m["by"] and m["wh"].lower() not in ("come", "dove", "quando")):
        return None  # "chi è considerato il padre di Internet?" asks who he is
    return m


def _kind_asked(asked: str) -> str:
    """"sensore" for "quale sensore misura …?"; empty for "che cosa …" and for a quantity."""
    m = re.match(r"\W*(?:quale|quali|che)\s+(\w+)", asked, re.I)
    return m[1].lower() if m and m[1].lower() not in _ANY_KIND and not _A_QUANTITY.match(asked) else ""


def _topic_does_it(asked: str, deed: re.Match, kind: str) -> Optional[bool]:
    """"quali compiti svolge il sistema?": the system does. "quale animale mangia gli
    insetti?": the insects do not. None when the numbers do not tell."""
    article = asked[deed.end("verb"):deed.start("topic")].strip().lower()
    several = bool(re.search(r"no\b", asked[deed.end("wh"):deed.end("verb")], re.I))
    if several != (article in ("i", "gli", "le")):
        return False
    return True if several != (asked.lower().startswith("quali") or kind.endswith("i")) or deed["topic"][0].isupper() else None


def _lists_them(which: re.Match, said: str) -> bool:
    """Whether "quali sono i tre stati?" gets three names, or at least not their number alone."""
    number, noun = which.groups()
    named = 1 + len(_ONE_MORE.findall(said))
    if number:
        return named >= (int(number) if number.isdigit() else _NUMERATORS.get(number.lower(), 2))
    return named > 1 or not re.search(r"(?:" + _NUMBERS + r")\s+(?:\w+\s+){0,2}?" + _thing(noun), said, re.I)


def _was_made(name: str, verb: str, said: str, by_whom: bool, itself_did: bool = False) -> bool:
    """Whether the sentence says that ``name`` was made (and by whom), not that it made something.

    ``itself_did``: "è morto" is also "morì"; "è stato inventato" is never "inventò".
    """
    act = r"(?:nat[oaie]|nasc\w+|nacqu\w+|" + _making() + ")" if _BORN.match(verb) else _any_wording(verb, done=True)
    itself = name + r"\b(?!\s+(?-i:[A-Z0-9]))"  # "Raspberry Pi Imager" is not Raspberry Pi
    born = r"nat[oaie]\b|nasc\w+|nacqu\w+|" if _BORN.match(verb) or _MADE.match(verb) else ""
    for m in _on_its_own(itself, said):
        if re.search(r"\b(?:an?\s+|un[oa]?\s+|un')$", said[:m.start()], re.I):
            continue  # "a Linux distribution" is not Linux
        rest = re.match(r"[^.;:]{0,110}", said[m.end():]).group()
        done = act + r"(?:\s+[\w']+){0,5}?" + _BY + ("" if by_whom else "|" + born + (act + r"\b|" if itself_did else "") + r"(?:è|fu|sono|venne|viene|was|were|been|is)\s+(?:\w+\s+){0,2}?" + act + r"\b")
        if re.search(r"(?<!\bha\s)(?<!\bhanno\s)(?<!\bhas\s)(?<!\bhave\s)\b(?:" + done + ")", rest, re.I):
            return True
    if by_whom and re.search(r"\b" + act + r"\s+(?:(?-i:[A-ZÀ-Ü])[\w']+\s+){1,4}(?:in|nel|nello|nella|nei|negli|nelle)\s+(?:su[oae]i?\s+)?" + itself, said, re.I):
        return True  # "come scrive Mastroianni nella sua Storia …"
    # "Torvalds creò Linux", "nasce il World Wide Web"; "la nascita di Internet" does not say by whom
    return bool(re.search(r"(?<!\bwas\s)(?<!\bis\s)\b" + act + r"\b\s+" + ("" if by_whom else _OF + "?") + _THE + "?" + itself, said, re.I))


def number_forms(word: str, feminine: bool = False) -> set:
    """``word`` in the singular and in the plural: "fogli" is no form of "foglie"."""
    forms = {word, *italian_number_variants(word), word + "s", word.removesuffix("s")}
    if word.endswith("io"):
        forms.add(word[:-1])
    if word.endswith("i"):
        forms |= {word + "o"} | (set() if feminine else {word[:-1] + "a"})
    if word.endswith("a") and not feminine:  # "il sistema", "i sistemi"
        forms.add(word[:-1] + "i")
    return forms


def _equivalents(noun: str) -> str:
    """The words that can replace ``noun``, or a pattern that matches nothing."""
    others = _replacements(noun)
    return r"\b(?:" + others + ")" if others else r"(?!)"


def _thing(noun: str) -> str:
    """A pattern for ``noun``, its plural or singular, or a word that replaces it: not "regionale" for "regione"."""
    noun = noun.lower()
    return "(?:(?:" + "|".join(sorted(map(re.escape, number_forms(noun, False)))) + r")\b|" + _equivalents(noun) + ")"


def _same_things(asked: str, said: str) -> bool:
    """A word that only looks like the one asked about is another thing."""
    words = re.findall(r"[^\W_]+", asked.lower())
    for before, noun in zip(words, words[1:]):
        if len(noun) < 4 or before not in _ARTICLES and (before not in _PREPOSITIONS or len(before) < 3):
            continue
        alike = {w.lower() for w in re.findall(r"\b" + re.escape(noun[:-1]) + r"\w{0,2}\b", said, re.I)}
        if alike and not alike & number_forms(noun, before.endswith(("la", "le", "una"))) and not re.search(_equivalents(noun), said, re.I):
            return False
    return True


def _name(phrase: str) -> str:
    """"World Wide Web" as a pattern; a longer phrase stops at its first preposition."""
    words: List[str] = []
    for word in re.findall(r"[^\W_]+", phrase):
        if words and word.lower() in _PREPOSITIONS:
            break
        words.append(re.escape(word))
    return r"\W+".join(words)


def _says_the_most(asked: str, most: re.Match, said: str) -> bool:
    """"il lago più esteso" answers "il lago più grande"; "i laghi più grandi" does not."""
    which, article, elided, more, what = most.groups()
    several = (article or which).lower() in ("i", "gli", "le", "quali") and not elided
    the = r"\b(?:i|gli|le)\s+" if several else r"\b(?:(?:il|lo|la)\s+|l')"
    word = r"(?!(?:i|gli|le|dei|degli|delle|e|che|è|sono)\b)" + _WORD + r"+\s+"
    named = _MOST_OF.search(asked)
    noun = _thing(next(g for g in named.groups() if g)) if named else _WORD + "+"
    degree = more + r"\s+(?=\w+" + ("[ie]" if several else "[aeo]") + r"\b)" + _any_wording(what.lower())
    return bool(re.search(the + "(?:" + word + r"){0,1}?" + noun + r"\s+(?:" + word + r"){0,2}?" + degree
                          + "|" + the + degree + r"\s+(?:\w+\s+){0,2}?" + noun
                          # "gli errori logici sono i più difficili"
                          + r"|\b" + noun + r"[^.;:]{0,40}?\b(?:è|sono|era|erano)\s+" + the.removeprefix(r"\b") + degree, said, re.I))


def _counts(noun: str, owner: Optional[str], said: str) -> bool:
    """"otto zampe", "le lettere … sono 21", close to whose they are; not "500 anni fa"."""
    counted = (r"(?:" + _NUMBERS + r")[\d.,]*\s*%?\s+" + _OF + r"?(?:(?!divers|vari|altr)" + _WORD + r"+\s+){0,2}?\b" + noun + r"(?!\s+fa\b)|\b" + noun
               + r"[^.;]{0,60}?(?:\bsono\b|\bè\b|:|=)\s*(?:\w+\s+){0,2}?(?:l')?(?:" + _NUMBERS + ")")
    whose = re.compile(r"\b" + _thing(owner), re.I) if owner else None

    def near(m: re.Match) -> bool:
        if whose is None or whose.search(said, max(0, m.start() - _COUNTED_NEAR), m.end()):
            return True
        after = whose.search(said, m.end(), m.end() + _COUNTED_NEAR)  # "otto zampe del ragno", not "sei zampe e il ragno …"
        return bool(after) and _depends(said, after.start())

    return any(map(near, re.finditer(counted, said, re.I)))


def _confirms(asked: str, said: str) -> bool:
    """Whether a sentence speaks to "X è Y?" or "X fa Y?": X first, then what is asked of it."""
    is_it = _IS_IT.match(asked)
    if is_it:
        topic, article, rest = is_it.groups()
        wanted = [_any_wording(w.lower()) for w in re.findall(_WORD + r"{3,}", rest) if w.lower() not in _PREPOSITIONS]
        link = r"[^.;:]{0,60}?\b(?:è|sono|era|erano|is|are)\b[^.;:]{0,90}?\b" if article else r"[^.;:,]{0,90}?\b"
        return all(any(re.match(link + w, said[m.end():], re.I) for m in _on_its_own(_name(topic) + r"\b", said)) for w in wanted)
    it_does = _IT_DOES.match(asked)
    if not it_does:
        return True
    itself, verbs = _thing(it_does["who"]), [v.lower() for v in (it_does["verb"], it_does["other"]) if v]
    return any(_undergoes(itself, verb, said) or _is_done(itself, verb, said, by_whom=False) if it_does["being"]
               else _does(itself, verb, re.sub(r"\bnon\s+", "", said)) for verb in verbs)


def fits(query: str, sentence: str, reworded: bool = False) -> bool:
    """False when ``sentence`` holds the words of ``query`` in other parts.

    ``reworded``: chosen for its meaning, it may say the verb in words unknown here.
    """
    asked = " ".join(str(query or "").replace("’", "'").split())
    said = _REFERENCE.sub("", sentence.replace("’", "'"))
    if (_WHEN.match(asked) and not A_TIME.search(said) or _A_QUANTITY.match(asked) and not re.search(_NUMBERS, said)
            or not _same_things(asked, said)):
        return False
    first = _THE_FIRST.search(asked)
    if first and not re.search(r"\b" + first.group(1) + r"[oa]\s+(?:\w+\s+){0,2}?" + _any_wording(first.group(2).lower()), said, re.I):
        return False
    most = _THE_MOST.match(asked)
    if most and not _says_the_most(asked, most, said):
        return False
    many = _HOW_MANY.match(asked)
    if many:
        return _counts(_any_wording(many.group(1).lower()), many.group(2), said)
    which = _WHICH_ONES.match(asked)
    if which and not _lists_them(which, said):
        return False
    named = _ITS_NAME.match(asked)
    if named:
        thing, of = named.groups()
        # "l'insieme dei programmi" is not "un insieme di istruzioni"
        others = re.findall(r"\b" + re.escape(thing) + r"\s+" + _OF + r"((?:\w+\s+){0,2}\w+)", said, re.I) if of else []
        if others and not any(re.search(r"\b" + _thing(of), other, re.I) for other in others):
            return False
        return bool(re.search(r"\b" + re.escape(thing) + r"\b|" + _equivalents(thing.lower()), said, re.I))
    outside = re.sub(r"[()]", " ", _ASIDE.sub(" ", said))
    if is_yes_no_question(query):
        return _confirms(asked, outside)
    who_made = _WHO_MADE.match(asked)
    made = who_made or _WHEN_MADE.match(asked)
    if made:
        return _was_made(_name(made.group(2)), made.group(1).lower(), said, by_whom=bool(who_made),
                         itself_did=not re.search(r"\bstat[oaie]\b", asked, re.I))
    made_of = _MADE_OF.match(asked)
    if made_of:
        return any(re.match(r"[^.;:]{0,60}?" + "(?:" + _IS_MADE_OF + ")", outside[m.end():], re.I)
                   for m in _on_its_own(_thing(made_of.group(1)), outside))
    kind = _WHAT_KIND_OF.match(asked)
    if kind:
        noun, topic = map(_thing, kind.groups())
        return ((not kind.group(1).lower().startswith("color") or bool(_COLOURS.search(said)))
                and (any(_on_its_own(topic, said)) or bool(re.search(r"\b" + noun + r"\s+(?:\w+\s+)?" + _OF + topic, said, re.I))))
    deed = _deed_asked(asked)
    if deed is None:
        return True
    topic, verb, who = _thing(deed["topic"]), deed["verb"].lower(), deed["wh"].lower()
    if re.search(r"\b(?:come|cosa|(?<!in\s)quanto)\s+(?:si\s+)?" + _any_wording(verb), outside, re.I):
        return False  # "dopo aver visto come si muove il robot": the question again
    if not re.search(r"\b" + _any_wording(verb, done=True), outside, re.I):
        return reworded and any(_on_its_own(topic, outside))
    act = r"\b" + _any_wording(verb, done=True)
    if who == "dove" and not re.search(act + r"[^.;:]{0,40}?\b" + _PLACE + r"|\b" + _PLACE + r"[^.;:]{0,60}?" + act, outside, re.I):
        return False
    if who == "come" and not any(_A_WAY.search(part) or re.search(act + r"\s+(?:\w+\s+)?(?:in|come|a)\b", part, re.I) or _COMES_TO_BE.match(verb) and _FROM.search(part)
                                 for part in re.split(r"[;:]", outside) if re.search(act, part, re.I)):
        return False
    if deed["by"]:  # "cosa viene mangiato dal ragno?"
        return _does(topic, verb, outside)
    if deed["from"] and deed["being"]:  # "da cosa vengono mangiati gli insetti?"
        return _undergoes(topic, verb, outside, asked[deed.start("topic"):], purpose=False)
    kind = _kind_asked(asked)
    to_itself = bool(re.search(r"\bsi\b", asked[deed.end("wh"):deed.start("verb")], re.I))
    itself = _topic_does_it(asked, deed, kind) if kind else False
    if itself or itself is None and _undergoes(_thing(kind), verb, outside):
        return _does(topic, verb, outside, to_itself)
    if kind and not _names_one(kind, verb, asked, outside):
        return False
    purpose = who != "chi" and (not kind or bool(re.search(r"\b" + _thing(kind), outside, re.I)))
    return ((who != "chi" and _does(topic, verb, outside, to_itself))
            or ((not who.endswith("cosa") or _WITH_WHAT.match(asked)) and _undergoes(topic, verb, outside, asked[deed.start("topic"):], purpose))
            or (who in ("come", "dove", "quando")  # "l'estinzione dei dinosauri" too
                and (_is_done(topic, verb, outside, by_whom=False) or bool(re.search(act + r"\s+" + _OF + topic, outside, re.I)))))


def lacks_a_number(query: str, answer: str) -> bool:
    """"da quante persone è composto …?" is not answered without a number."""
    asked = " ".join(str(query or "").replace("’", "'").split())
    return bool(_A_QUANTITY.match(asked)) and not re.search(_NUMBERS, answer)


def checks_roles(query: str) -> bool:
    """Whether ``fits`` knows who does what in ``query``: a sentence it accepts is no chance match."""
    asked = " ".join(str(query or "").replace("’", "'").split())
    return bool(_WHO_MADE.match(asked) or _WHEN_MADE.match(asked) or _deed_asked(asked))


def topic_does_it(query: str) -> bool:
    """"che materia insegna Giuseppe Antonelli?": he does, and the sentence need not say "materia"."""
    asked = " ".join(str(query or "").replace("’", "'").split())
    kind, deed = _kind_asked(asked), _deed_asked(asked)
    return bool(kind and deed and _topic_does_it(asked, deed, kind))


#: "funzione in Python", "nodo in un albero", "limite in matematica": the first
#: is asked, the rest is where. "Rete in fibra ottica" has no such place.
_IN = re.compile(r"^(?P<head>.+?)\s+(?:(?:nel|nello|nella|nei|negli|nelle|in\s+un[oa]?)\s+|(?:nell|in\s+un)'"
                 r"|in\s+(?=(?-i:[A-ZÀ-Ü])|\w+(?:ica|ia|ione)\s*$))(?P<where>.+)$", re.I)


def head_and_context(term: str) -> Optional[Tuple[str, str]]:
    """("funzione", "Python") for "funzione in Python"; None when no place is named."""
    m = _IN.match(str(term or "").replace("’", "'").strip())
    return (m.group("head"), m.group("where")) if m else None


def distance_from(context: str, sentence: str, page: str, title: str) -> int:
    """How loosely a definition belongs to ``context``: 0 the sentence says so, 1
    the book is about it, 2 the page is, 3 nothing ties them."""
    named = re.compile(r"\b" + re.escape(context) + r"\b", re.I)

    def outside(text: str) -> str:
        return re.sub(r"\([^()]*\)", "", text)  # "(…, un'applet Java, …)" is an example

    if named.search(outside(sentence)):
        return 0
    return 1 if named.search(title) else 2 if len(named.findall(outside(page))) > 1 else 3
