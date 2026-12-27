"""English: closed classes, verb and noun inflection. Written by hand.

The open word list is ``data/words_en.txt``. A form is taken back to its lemma
only through a rule that would build it again, and only when the lemma exists.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Dict, Iterator, List, Tuple

from core.linguistic.contracts import Reading

_CLOSED = """
the the DET|a,an a DET s|this this DET,PRON s|that that DET,PRON,SCONJ s|these this DET,PRON p|those that DET,PRON p
my my DET|your your DET|his his DET,PRON|her her DET,PRON|its its DET|our our DET|their their DET|whose whose DET,PRON
each each DET,PRON s|every every DET s|either either DET s|neither neither DET s|some some DET,PRON|any any DET,PRON|no no DET,INTJ|all all DET,PRON p|both both DET,PRON p|another another DET,PRON s|such such ADJ,DET|what what PRON,DET|which which PRON,DET|whatever whatever PRON,DET
many many ADJ p|much much ADJ,ADV s|few few ADJ p|several several ADJ p|more more ADJ,ADV|most most ADJ,ADV|less less ADJ,ADV|least least ADJ,ADV|other other ADJ|own own ADJ|same same ADJ|others other NOUN p
i i PRON s1|you you PRON 2|he he PRON ms3|she she PRON fs3|it it PRON s3|we we PRON p1|they they PRON p3|me i PRON s1|him he PRON ms3|us we PRON p1|them they PRON p3|mine mine PRON|yours yours PRON|ours ours PRON|theirs theirs PRON
myself myself PRON|yourself yourself PRON|himself himself PRON|herself herself PRON|itself itself PRON|ourselves ourselves PRON|themselves themselves PRON
who who PRON|whom who PRON|someone,somebody someone PRON s|something something PRON s|anyone,anybody anyone PRON s|anything anything PRON s|everyone,everybody everyone PRON s|everything everything PRON s|nobody nobody PRON s|nothing nothing PRON s|none none PRON|one one NUM,PRON s|there there PRON,ADV
of of ADP|in in ADP|on on ADP|at at ADP|by by ADP|with with ADP|from from ADP|to to ADP,PART|for for ADP|about about ADP,ADV|into into ADP|onto onto ADP|over over ADP,ADV|under under ADP|between between ADP|among,amongst among ADP|through through ADP|during during ADP|against against ADP|without without ADP|within within ADP|across across ADP|behind behind ADP|beyond beyond ADP|toward,towards toward ADP|upon upon ADP|via via ADP|per per ADP|inside inside ADP,ADV|outside outside ADP,ADV|above above ADP,ADV|below below ADP,ADV|near near ADP|around around ADP,ADV|along along ADP|despite despite ADP|throughout throughout ADP|until,till until ADP,SCONJ|since since SCONJ,ADP|before before ADP,SCONJ,ADV|after after ADP,SCONJ|except except ADP|unlike unlike ADP|like like ADP,VERB|as as ADP,SCONJ,ADV|than than ADP,SCONJ|off off ADP,ADV|up up ADP,ADV|down down ADP,ADV|out out ADP,ADV
and and CCONJ|or or CCONJ|but but CCONJ|nor nor CCONJ|yet yet CCONJ,ADV|plus plus CCONJ
if if SCONJ|because because SCONJ|when when SCONJ,ADV|while while SCONJ|although although SCONJ|though though SCONJ,ADV|whether whether SCONJ|unless unless SCONJ|once once SCONJ,ADV|whereas whereas SCONJ|whenever whenever SCONJ|wherever wherever SCONJ|where where SCONJ,ADV|so so SCONJ,ADV|lest lest SCONJ
not not PART|n't not PART|to to PART|'s 's PART|' 's PART
be be AUX inf|am be AUX s1|is be AUX s3|are be AUX p|was be AUX s|were be AUX p|been be AUX part|being be AUX ger|'m be AUX s1|'re be AUX p
have have AUX,VERB p|has have AUX,VERB s3|had have AUX,VERB|having have AUX,VERB ger|'ve have AUX p|do do AUX,VERB p|does do AUX,VERB s3|did do AUX,VERB|done do VERB part|doing do VERB ger
can,ca can AUX|cannot can AUX|could could AUX|may may AUX|might might AUX|must must AUX|shall shall AUX|should should AUX|will,wo,'ll will AUX|would,'d would AUX|ought ought AUX
very very ADV|also also ADV|only only ADV,ADJ|just just ADV|then then ADV|now now ADV|here here ADV|too too ADV|again again ADV|always always ADV|never never ADV|often often ADV|sometimes sometimes ADV|usually usually ADV|already already ADV|still still ADV|even even ADV|however however ADV|therefore therefore ADV|thus thus ADV|instead instead ADV|perhaps perhaps ADV|maybe maybe ADV|quite quite ADV|rather rather ADV|almost almost ADV|together together ADV|away away ADV|back back ADV,NOUN|well well ADV|soon soon ADV|later later ADV,ADJ|today today NOUN,ADV|tomorrow tomorrow NOUN,ADV|yesterday yesterday NOUN,ADV|ever ever ADV|else else ADV|how how ADV|why why ADV|e.g.,eg e.g. ADV|i.e.,ie i.e. ADV|etc,etc. etc. ADV|longer longer ADV|otherwise otherwise ADV|moreover moreover ADV|furthermore furthermore ADV|nowadays nowadays ADV|anymore anymore ADV|mostly mostly ADV|first first ADJ,ADV|second second ADJ,NOUN|third third ADJ|last last ADJ,VERB|next next ADJ,ADV
two two NUM p|three three NUM p|four four NUM p|five five NUM p|six six NUM p|seven seven NUM p|eight eight NUM p|nine nine NUM p|ten ten NUM p|eleven eleven NUM p|twelve twelve NUM p|twenty twenty NUM p|thirty thirty NUM p|forty forty NUM p|fifty fifty NUM p|sixty sixty NUM p|seventy seventy NUM p|eighty eighty NUM p|ninety ninety NUM p|hundred hundred NUM|thousand thousand NUM|million million NUM|billion billion NUM|zero zero NUM
according accord VERB ger|yes yes INTJ|oh oh INTJ|hello hello INTJ|please please INTJ
"""
#: past and participle of the irregular verbs
_IRREGULAR = """
arise arose arisen|awake awoke awoken|bear bore borne,born|beat beat beaten|become became become|begin began begun|bend bent bent|bet bet bet|bind bound bound|bite bit bitten|bleed bled bled|blow blew blown|break broke broken|bring brought brought|broadcast broadcast broadcast|build built built|burn burnt burnt|buy bought bought|catch caught caught|choose chose chosen|come came come|cost cost cost|cut cut cut|deal dealt dealt|dig dug dug|draw drew drawn|dream dreamt dreamt|drink drank drunk|drive drove driven|eat ate eaten|fall fell fallen|feed fed fed|feel felt felt|fight fought fought|find found found|flee fled fled|fly flew flown|forbid forbade forbidden|forget forgot forgotten|forgive forgave forgiven|freeze froze frozen|get got got,gotten|give gave given|go went gone|grow grew grown|hang hung hung|hear heard heard|hide hid hidden|hit hit hit|hold held held|hurt hurt hurt|keep kept kept|know knew known|lay laid laid|lead led led|learn learnt learnt|leave left left|lend lent lent|let let let|lie lay lain|light lit lit|lose lost lost|make made made|mean meant meant|meet met met|override overrode overridden|overwrite overwrote overwritten|pay paid paid|put put put|quit quit quit|read read read|ride rode ridden|ring rang rung|rise rose risen|run ran run|say said said|see saw seen|seek sought sought|sell sold sold|send sent sent|set set set|shake shook shaken|shine shone shone|shoot shot shot|show showed shown|shrink shrank shrunk|shut shut shut|sing sang sung|sink sank sunk|sit sat sat|sleep slept slept|speak spoke spoken|spend spent spent|spin spun spun|split split split|spread spread spread|spring sprang sprung|stand stood stood|steal stole stolen|stick stuck stuck|strike struck struck|swim swam swum|swing swung swung|take took taken|teach taught taught|tear tore torn|tell told told|think thought thought|throw threw thrown|understand understood understood|undo undid undone|wake woke woken|wear wore worn|win won won|wind wound wound|withdraw withdrew withdrawn|write wrote written|rewrite rewrote rewritten|rebuild rebuilt rebuilt|reset reset reset|upset upset upset|foresee foresaw foreseen|undertake undertook undertaken|input input input
"""
_PLURALS = {"children": "child", "men": "man", "women": "woman", "people": "person", "mice": "mouse", "feet": "foot", "teeth": "tooth",
            "geese": "goose", "oxen": "ox", "lives": "life", "wives": "wife", "leaves": "leaf", "knives": "knife", "halves": "half",
            "shelves": "shelf", "wolves": "wolf", "loaves": "loaf", "selves": "self", "criteria": "criterion", "phenomena": "phenomenon",
            "analyses": "analysis", "bases": "basis", "crises": "crisis", "hypotheses": "hypothesis", "theses": "thesis", "indices": "index",
            "matrices": "matrix", "vertices": "vertex", "appendices": "appendix", "media": "medium", "bacteria": "bacterium", "syntheses": "synthesis"}
_SAME_PLURAL = frozenset("data series species fish sheep deer aircraft software hardware information equipment means headquarters".split())
AUXILIARIES = frozenset(("be", "have", "do"))
MODALS = {"can": "POSSIBILITY", "could": "POSSIBILITY", "may": "POSSIBILITY", "might": "POSSIBILITY", "must": "OBLIGATION",
          "shall": "OBLIGATION", "should": "OBLIGATION", "ought": "OBLIGATION", "will": "FUTURE", "would": "POSSIBILITY"}


@lru_cache(maxsize=1)
def closed_words() -> Dict[str, Tuple[Reading, ...]]:
    out: Dict[str, List[Reading]] = {}
    for entry in _CLOSED.replace("\n", "|").split("|"):
        if not entry.strip():
            continue
        forms, lemma, tags, *feats = entry.split()
        f = feats[0] if feats else ""
        mood = f if f in ("inf", "part", "ger") else ""
        f = "" if mood else f
        for form in forms.split(","):
            for pos in tags.split(","):
                verbal = pos in ("AUX", "VERB")
                past = form in ("was", "were", "had", "did", "been", "done")
                out.setdefault(form, []).append(Reading(
                    lemma, pos, next((c for c in f if c in "mf"), ""), next((c for c in f if c in "sp"), ""),
                    next((c for c in f if c in "123"), ""), mood or ("ind" if verbal else ""),
                    ("past" if past else "pres") if verbal else "", source="closed"))
    return {k: tuple(v) for k, v in out.items()}


@lru_cache(maxsize=1)
def irregular_forms() -> Dict[str, Tuple[Tuple[str, str, str], ...]]:
    """form -> (lemma, mood, tense)"""
    out: Dict[str, List[Tuple[str, str, str]]] = {}
    for entry in _IRREGULAR.replace("\n", "|").split("|"):
        if entry.strip():
            base, past, participle = entry.split()
            out.setdefault(past, []).append((base, "ind", "past"))
            for form in participle.split(","):
                out.setdefault(form, []).append((base, "part", "past"))
    return {k: tuple(v) for k, v in out.items()}


def irregular_verbs() -> frozenset:
    return frozenset(base for forms in irregular_forms().values() for base, _, _ in forms)


def _stems(rest: str) -> Iterator[str]:
    """What a verb could be before "-ed" or "-ing": stop(p), mak(e), play."""
    yield rest
    yield rest + "e"
    if len(rest) > 3 and rest[-1] == rest[-2] and rest[-1] not in "aeiouls":
        yield rest[:-1]
    elif len(rest) > 4 and rest[-1] == rest[-2] and rest[-1] in "ls":
        yield rest[:-1]


def verb_bases(form: str) -> Iterator[Tuple[str, str, str, str]]:
    """(base, mood, tense, person) a regular verb form can come from."""
    if form.endswith("ies") and len(form) > 4:
        yield form[:-3] + "y", "ind", "pres", "3"
    if form.endswith("es") and form[:-2].endswith(("s", "x", "z", "ch", "sh", "o")):
        yield form[:-2], "ind", "pres", "3"
    if form.endswith("s") and not form.endswith("ss"):
        yield form[:-1], "ind", "pres", "3"
    if form.endswith("ied") and len(form) > 4:
        yield form[:-3] + "y", "past", "past", ""
    elif form.endswith("ed") and len(form) > 3:
        for stem in _stems(form[:-2]):
            yield stem, "past", "past", ""
    if form.endswith("ying") and len(form) > 5:
        yield form[:-4] + "ie", "ger", "pres", ""
    if form.endswith("ing") and len(form) > 4:
        for stem in _stems(form[:-3]):
            yield stem, "ger", "pres", ""


def noun_bases(form: str) -> Iterator[Tuple[str, str]]:
    """(singular, number) a noun form can come from."""
    if form in _SAME_PLURAL:
        yield form, "" if form not in ("software", "hardware", "information", "equipment") else "s"
        return
    if form in _PLURALS:
        yield _PLURALS[form], "p"
        return
    if form.endswith("ies") and len(form) > 4:
        yield form[:-3] + "y", "p"
    elif form.endswith("es") and form[:-2].endswith(("s", "x", "z", "ch", "sh")):
        yield form[:-2], "p"
        yield form[:-1], "p"
    elif form.endswith("oes"):
        yield form[:-2], "p"
    if form.endswith("s") and not form.endswith(("ss", "us", "is")):
        yield form[:-1], "p"


def adjective_bases(form: str) -> Iterator[str]:
    for ending in ("er", "est"):
        if form.endswith(ending) and len(form) > len(ending) + 2:
            rest = form[: -len(ending)]
            if rest.endswith("i"):
                yield rest[:-1] + "y"
            yield from _stems(rest)


_COMPARED = {"better": "good", "best": "good", "worse": "bad", "worst": "bad", "further": "far", "farther": "far"}


def compared(form: str) -> str:
    return _COMPARED.get(form, "")


#: ending -> part of speech of words nobody has listed.
SUFFIXES: Tuple[Tuple[str, str], ...] = (
    ("tion", "NOUN"), ("sion", "NOUN"), ("ment", "NOUN"), ("ness", "NOUN"), ("ity", "NOUN"), ("ance", "NOUN"), ("ence", "NOUN"),
    ("ship", "NOUN"), ("ism", "NOUN"), ("ist", "NOUN"), ("or", "NOUN"), ("er", "NOUN"), ("ware", "NOUN"),
    ("able", "ADJ"), ("ible", "ADJ"), ("ous", "ADJ"), ("ful", "ADJ"), ("less", "ADJ"), ("ical", "ADJ"), ("ic", "ADJ"), ("ive", "ADJ"),
    ("al", "ADJ"), ("ary", "ADJ"), ("ly", "ADV"),
)
