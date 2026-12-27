"""Italian verbalisation of typed Knowledge Graph relations.

One table maps every ``RELATION_TAXONOMY`` predicate to the phrase that states
it from each end of the edge, so an answer can say what the graph knows instead
of a generic "è in relazione con". A predicate without an entry, or a relation
without a known direction, falls back to the generic phrase: the fallback never
claims more than the edge says.

Deterministic: no model, no I/O, no KG access; an edge is re-read from its own
sentence with the extractor (``normalize_relation``). The yes/no lead only
ever confirms a direct, evidence-backed edge in the direction the question
states; everything else is declared as not confirmed.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Sequence, Tuple

GENERIC_PHRASE = "è in relazione con"

# predicate -> (phrase with the node as edge source, phrase with it as target).
# Phrases avoid articulated prepositions and gendered participles: labels are
# inserted verbatim, so "a Roma" / "creata da" cannot be derived reliably.
RELATION_PHRASES: Dict[str, Tuple[str, str]] = {
    "affects": ("influisce su", "è influenzato da"),
    "associated_with": (GENERIC_PHRASE, GENERIC_PHRASE),
    "based_on": ("si basa su", "è la base di"),
    "basis_for": ("è la base di", "si basa su"),
    "capital_of": ("è la capitale di", "ha come capitale"),
    "caused_by": ("è causato da", "causa"),
    "causes": ("causa", "è causato da"),
    "co_occurring": ("compare insieme a", "compare insieme a"),
    "composed_of": ("è composto da", "è un componente di"),
    "contains": ("contiene", "è contenuto in"),
    "contradicts": ("contraddice", "è contraddetto da"),
    "connects_to": ("è collegato a", "è collegato a"),
    "analyzes": ("analizza", "è analizzato da"),
    "near": ("si trova vicino a", "si trova vicino a"),
    "born_in": ("ha come luogo di nascita", "è il luogo di nascita di"),
    "died_in": ("ha come luogo di morte", "è il luogo di morte di"),
    "controls": ("controlla", "è controllato da"),
    "created": ("ha creato", "è opera di"),
    "crosses": ("attraversa", "è attraversato da"),
    "depends_on": ("dipende da", "è un requisito di"),
    "derived_from": ("deriva da", "è l'origine di"),
    "derives": ("è l'origine di", "deriva da"),
    "enabled_by": ("è reso possibile da", "rende possibile"),
    "enables": ("rende possibile", "è reso possibile da"),
    "evidence_against": ("è un'evidenza contro", "ha come evidenza contraria"),
    "evidence_for": ("è un'evidenza a favore di", "ha come evidenza a favore"),
    "flows_into": ("sfocia in", "riceve le acque di"),
    "follows": ("segue", "precede"),
    "has": ("ha", "appartiene a"),
    "has_property": ("ha la proprietà", "è una proprietà di"),
    "held_in": ("si è svolto in", "ha ospitato"),
    "hosts": ("ospita", "è ospitato in"),
    "implemented_in": ("è implementato in", "è usato per implementare"),
    "implemented_with": ("è implementato con", "è usato per implementare"),
    "implements": ("implementa", "è implementato da"),
    "improved_by": ("è migliorato da", "migliora"),
    "improves": ("migliora", "è migliorato da"),
    "is_a": ("è", "ha come esempio"),
    "located_in": ("ha come collocazione", "è la collocazione di"),
    "manages": ("gestisce", "è gestito da"),
    "operates_on": ("opera su", "è l'oggetto di"),
    "opposes": ("si oppone a", "si oppone a"),
    "disjoint_with": ("è disgiunto da", "è disgiunto da"),
    "orbits": ("orbita attorno a", "ha in orbita"),
    "part_of": ("fa parte di", "comprende"),
    "participates_in": ("partecipa a", "ha come partecipante"),
    "precedes": ("precede", "segue"),
    "prevents": ("impedisce", "è impedito da"),
    "produced_by": ("è prodotto da", "produce"),
    "produces": ("produce", "è prodotto da"),
    "protects": ("protegge", "è protetto da"),
    "pumps": ("pompa", "è pompato da"),
    "reads": ("legge", "è letto da"),
    "related": (GENERIC_PHRASE, GENERIC_PHRASE),
    "requires": ("richiede", "è richiesto da"),
    "runs_on": ("funziona su", "esegue"),
    "same_as": ("coincide con", "coincide con"),
    "specializes": ("è una specializzazione di", "ha come specializzazione"),
    "subset_of": ("è un sottoinsieme di", "include il sottoinsieme"),
    "superset_of": ("include il sottoinsieme", "è un sottoinsieme di"),
    "supported_by": ("è supportato da", "supporta"),
    "supports": ("supporta", "è supportato da"),
    "used_by": ("è usato da", "usa"),
    "used_for": ("serve per", "si ottiene con"),
    "used_to_program": ("serve per programmare", "si programma con"),
    "developed_for": ("è fatto per", "è la destinazione di"),
    "has_execution_model": ("è un linguaggio", "è il modo di esecuzione di"),
    "uses": ("usa", "è usato da"),
    "works_at": ("lavora presso", "è il luogo di lavoro di"),
    "writes": ("scrive", "è scritto da"),
    "written_in": ("è scritto in", "è usato per scrivere"),
    "written_with": ("è scritto con", "è usato per scrivere"),
}

_LOCATION = frozenset({
    "located_in", "held_in", "hosts", "works_at", "part_of", "flows_into",
    "crosses", "near",
})
_BIRTH, _DEATH = _LOCATION | {"born_in"}, _LOCATION | {"died_in"}
_MAKER = frozenset({"created", "produces", "produced_by"})

# Question cue -> the predicates it asks about. The cue only reorders relations
# and qualifies a yes/no: it never adds a claim the graph does not hold.
_QUESTION_CUES: Sequence[Tuple[re.Pattern, frozenset]] = (
    (re.compile(r"\bcapital[ei]\b"), frozenset({"capital_of"})),
    (re.compile(r"\b(?:dipint|dipins|scritt|scriss|scolpit|scolp|compost|"
                r"compos|invent|costruit|costru|progettat|progett|fondat|fond|"
                r"realizzat|realizz|creat|cre[oò]|autore|chi\s+ha)\w*"),
     _MAKER),
    (re.compile(r"\b(?:scritt|implementat|sviluppat)\w*"),
     frozenset({"written_in", "written_with", "implemented_in", "implemented_with"})),
    (re.compile(r"\b(?:nat[oaie]|nacque|nasc\w+)\b"), _BIRTH),
    (re.compile(r"\b(?:mort[oaie]|mor[iì]|muore)\b"), _DEATH),
    (re.compile(r"\b(?:dove|lavor\w*)\b"), _LOCATION),
    (re.compile(r"\b(?:attravers\w*)\b"), frozenset({"crosses"})),
    (re.compile(r"\b(?:sfoci\w*|affluente)\b"), frozenset({"flows_into"})),
    (re.compile(r"\b(?:causa\w*|provoc\w*|perch[eé']\w*)\b"),
     frozenset({"causes", "caused_by"})),
    (re.compile(r"\b(?:compost[oaie]|component\w*)\b"),
     frozenset({"composed_of", "contains"})),
    (re.compile(r"\b(?:support\w*)\b"), frozenset({"supports", "supported_by"})),
    (re.compile(r"\b(?:serv[eio]\w*|scopo|a\s+cosa\s+(?:è|e')\s+(?:usat|utilizzat)\w*)\b"),
     frozenset({"used_for"})),
    (re.compile(r"\b(?:us[aoi]\w*|utilizz\w*)\b"), frozenset({"uses", "used_by"})),
    (re.compile(r"\b(?:produc\w*|produz\w*)\b"),
     frozenset({"produces", "produced_by"})),
    (re.compile(r"\b(?:contien\w*|contenut\w*)\b"), frozenset({"contains"})),
    (re.compile(r"\b(?:basat\w*|bas[ae])\b"), frozenset({"based_on", "basis_for"})),
    (re.compile(r"\b(?:orbit\w*)\b"), frozenset({"orbits"})),
    (re.compile(r"\b(?:parte)\b"), frozenset({"part_of"})),
)
#: The words that ask for the relations only ALIE reads: used when it is on.
_LINGUISTIC_CUES: Sequence[Tuple[re.Pattern, frozenset]] = (
    (re.compile(r"\b(?:gira(?:no)?|funziona(?:no)?\s+su\w*|runs?\s+on)\b"), frozenset({"runs_on"})),
    (re.compile(r"\b(?:gest(?:isc|it|ir)\w*|manage\w*)\b"), frozenset({"manages"})),
    (re.compile(r"\b(?:implementa(?:no)?|implements?)\b"), frozenset({"implements"})),
    (re.compile(r"\b(?:colleg\w*|conness\w*|connett\w*|connect\w*)\b"), frozenset({"connects_to"})),
    (re.compile(r"\b(?:previen\w*|preven\w*|impedi\w*|evita\w*)\b"), frozenset({"prevents"})),
    (re.compile(r"\b(?:analizz\w*|analy[sz]e\w*)\b"), frozenset({"analyzes"})),
    (re.compile(r"\b(?:vicin[oaie]|near)\b"), frozenset({"near"})),
    (re.compile(r"\b(?:programma(?:re|no|to|ta)?|programs?)\b"), frozenset({"used_to_program"})),
    (re.compile(r"\b(?:interpretat[oa]|compilat[oa]|interpreted|compiled)\b"), frozenset({"has_execution_model", "is_a"})),
)
_IDENTITY = frozenset({"is_a", "same_as", "specializes", "subset_of"})
_COPULA = re.compile(r"\b(?:è|e'|sono|is|are)\b")
_NON_YES_NO_START = frozenset({
    "chi", "cosa", "cos", "che", "qual", "quale", "quali", "quanto", "quanta",
    "quanti", "quante", "dove", "quando", "come", "perché", "perche", "parlami",
    "spiegami", "descrivi", "dimmi", "what", "who", "where", "when", "why", "how",
    "which",
})
_FUNCTION_TOKENS = frozenset({
    "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "un'", "di", "del",
    "della", "dello", "dei", "degli", "delle", "dell", "a", "al", "alla", "allo", "ai",
    "agli", "alle", "all", "da", "dal", "dalla", "dallo", "dai", "dagli", "dalle",
    "dall", "in", "nel", "nella", "nello", "nei", "negli", "nelle", "nell", "su",
    "sul", "sulla", "sullo", "sui", "sugli", "sulle", "sull", "per", "con", "tra",
    "fra", "e", "ed", "o", "è", "sono", "ha", "hanno", "the", "a", "an", "is", "are",
})

_GENITIVE_TOKENS = frozenset({"di", "del", "dello", "della", "dei", "degli", "delle", "dell"})

NOT_VERIFIED_LEAD = (
    "Questa relazione è registrata, ma senza una frase estratta che la sostenga: "
    "non posso confermarla."
)
NOT_CONFIRMED_LEAD = "Il grafo non contiene una relazione diretta che confermi questa affermazione."
NOT_SUPPORTED_LEAD = (
    "Questa relazione è registrata, ma la frase della fonte non la afferma: "
    "non posso confermarla."
)

#: "Concetto: Python" is what the KG writers used to synthesize when a node had
#: no definition. It restates the label, it does not define it, so the answer
#: path must treat it as "no definition" instead of presenting it as knowledge.
_PLACEHOLDER_DEFINITION = re.compile(
    r"^\s*concetto\s*:\s*(?P<label>.+?)\s*\.?\s*$", re.IGNORECASE)


def is_placeholder_definition(text: str, label: str = "") -> bool:
    """True when ``text`` only restates ``label`` behind a "Concetto:" tag.

    Presentation-only: the historical rows stay in the graph untouched, but a
    placeholder is never shown as if it were a definition. A real sentence that
    happens to start with the word "concetto" is not matched unless it has the
    ``Concetto:`` tag and only the label after it.
    """
    match = _PLACEHOLDER_DEFINITION.match(str(text or ""))
    if not match:
        return False
    if not label:
        return True
    return match.group("label").strip().casefold() == str(label).strip().casefold()


#: Passive "used for/by" frames. English documents are the main source, but
#: the Italian frame is accepted too because the same legacy extractor ran on
#: both languages. The preposition decides the real direction.
_PASSIVE_USE = re.compile(
    r"\b(?:is|are|was|were|be)\s+(?:often\s+|also\s+|widely\s+|commonly\s+)?"
    r"used\s+(?P<en>for|to|as|in|by)\b"
    r"|\b(?:è|sono|viene|vengono|era|erano)\s+(?:spesso\s+)?"
    r"(?:usat[oaie]|utilizzat[oaie]|impiegat[oaie])\s+(?P<it>per|da|in|come)\b",
    re.IGNORECASE,
)

_ANAPHORIC_DETERMINERS = r"(?:il|lo|la|i|gli|le|un|uno|una|the|a|an)"


def normalize_relation(relation: Dict[str, Any], topic: str) -> Dict[str, Any]:
    """Return the relation as the *evidence* states it, never reversed.

    Older extraction mapped the passive "Python is often used for scientific
    computing" to the active ``Python uses scientific computing``. The graph
    keeps that edge, but the answer cannot repeat the inversion: the passive
    preposition says whether the topic is used for the object (``used_for``) or
    used by an agent (``used_by``). Only an unambiguous passive frame whose
    subject is the topic is rewritten; every other relation is re-read from its
    sentence (``_reread``).
    """
    predicate = str(relation.get("relation_type") or "").strip().lower()
    if predicate != "uses" or relation.get("direction") != "out":
        return _reread(relation, topic)
    evidence = str(relation.get("evidence") or "")
    if not evidence:
        return relation
    match = _PASSIVE_USE.search(evidence)
    if not match:
        return _reread(relation, topic)
    occurrence = re.search(rf"\b{re.escape(str(topic))}\b", evidence, re.IGNORECASE)
    if occurrence is None or occurrence.start() > match.start():
        return _reread(relation, topic)
    # The topic must still be the passive subject: a sentence boundary between
    # the name and the verb means they belong to different clauses.
    if re.search(r"[.!?;]", evidence[occurrence.end():match.start()]):
        return _reread(relation, topic)
    preposition = (match.group("en") or match.group("it") or "").lower()
    normalized = dict(relation)
    normalized["relation_type"] = (
        "used_by" if preposition in ("by", "da") else "used_for")
    return normalized


@lru_cache(maxsize=4096)
def _extracted(sentence: str) -> Tuple[Tuple[str, str, str], ...]:
    """What the current extractor reads in ``sentence``."""
    from core.knowledge_extraction import read_statements
    return tuple((r.subject, r.predicate, r.object) for r in read_statements(sentence))


#: ``(sentence, what the extractor reads) -> what it says``: ALIE, while ``_reader_on()``.
_second_reader: Any = None
_reader_on: Callable[[], bool] = bool                  # bool() is False: nobody yet


def set_second_reader(reader: Any, on: Callable[[], bool] = lambda: True) -> None:
    global _second_reader, _reader_on
    _second_reader, _reader_on = reader, on if reader is not None else bool


def _statements(sentence: str) -> Tuple[Tuple[str, str, str], ...]:
    """What AEON reads in ``sentence`` now, with every reader that is on."""
    read = _extracted(sentence)
    return _second_reader(sentence, read) if _reader_on() else read


#: Sentences the sources print only as exercises ("La balena è un pesce. V F").
#: Filled when the state is restored.
_exercises: set = set()
#: Those among them to mark true or false: never even quoted.
_false_items: set = set()


def set_exercise_sentences(texts: Iterable[str]) -> int:
    from core.knowledge_extraction import exercise_sentences, false_on_purpose
    found: set = set()
    _false_items.clear()
    for text in texts:
        found |= exercise_sentences(text)
        _false_items.update(false_on_purpose(text))
    _exercises.clear()
    _exercises.update(found)
    without_exercise_items.cache_clear()
    return len(found)


def _exercise_key(sentence: str) -> str:
    return " ".join(re.sub(r"^\W*\d{1,3}\s*[.)]?\s+", "", sentence).split()).lower()


def _is_exercise(sentence: str) -> bool:
    return _exercise_key(sentence) in _exercises


@lru_cache(maxsize=4096)
def without_exercise_items(text: str) -> str:
    """``text`` without what it only asks to mark or fill in, which states nothing."""
    from core.knowledge_extraction import _split_sentences, _without_exercises
    return " ".join(s for s in _split_sentences(_without_exercises(text)) if not _is_exercise(s))


def is_false_item(sentence: str) -> bool:
    return _exercise_key(sentence) in _false_items


def _name_key(label: Any) -> Tuple[str, ...]:
    return tuple(t for t in _tokens(label) if t not in _FUNCTION_TOKENS)


def _same_end(stored: Tuple[str, ...], read: Tuple[str, ...]) -> str:
    """How a stored label relates to the one read now: "same", "tail" or ""."""
    if not stored or not read:
        return ""
    if read[:len(stored)] == stored:
        return "same"  # the sentence only says more ("ARM processors in every model")
    if len(stored) - len(read) in (1, 2) and stored[-len(read):] == read:
        return "tail"  # the old label swallowed the verb ("basato su" + "Linux")
    if stored[:len(read)] == read:
        return "tail"  # the old label ran into a relative clause ("rete … che interconnette")
    return ""


def _reread(relation: Dict[str, Any], topic: str) -> Dict[str, Any]:
    """The relation as its own sentence states it now, or marked not affirmed.

    Edges written by older extractors stay in the graph, but one that the
    current extractor no longer reads in its sentence must not be stated as a
    fact (2026-12-22: 158 of 313 extracted edges, "Star Trek is_a Stati
    Uniti"). When the sentence states another predicate between the same two
    names, that one is used. A structured record has no sentence to read.
    """
    sentences = [str(s) for s in (relation.get("evidences") or [relation.get("evidence")])
                 if s and "[record:" not in str(s)]
    direction = relation.get("direction")
    if not sentences or direction not in ("out", "in"):
        return relation
    if _exercises:
        sentences = [s for s in sentences if not _is_exercise(s)]
        if not sentences:
            return {**relation, "affirmed": False}
    here, there = _name_key(topic), _name_key(relation.get("target"))
    wanted = str(relation.get("relation_type") or "").strip().lower()
    found: List[Tuple[str, str, str]] = []
    for sentence in sentences:
        for subject, predicate, obj in _statements(sentence):
            left, right = _name_key(subject), _name_key(obj)
            for side, topic_end, other_end, name in (
                    ("out", left, right, obj), ("in", right, left, subject)):
                match = _same_end(there, other_end) if topic_end == here else ""
                if match:
                    found.append((predicate, side,
                                  str(relation.get("target")) if match == "same" else name))
    if (wanted, direction, str(relation.get("target"))) in found:
        return {**relation, "affirmed": True}
    if not found:
        return {**relation, "affirmed": False}
    predicate, direction, target = found[0]
    return {**relation, "relation_type": predicate, "direction": direction, "target": target,
            "affirmed": True}


def is_affirmed(relation: Dict[str, Any], topic: str) -> bool:
    """Whether a relation from ``normalize_relation`` may be stated as a fact."""
    if "affirmed" in relation:
        return relation["affirmed"]
    return (str(relation.get("relation_type") or "").strip().lower() != "is_a"
            or is_a_supported(relation, topic))


def is_anaphoric_subject(relation: Dict[str, Any], topic: str) -> bool:
    """True when an in-edge's other end is a determiner phrase, not a concept.

    "Il libro usa il linguaggio Python" is a document's own example, not a
    fact about Python: the source is "il libro", an anaphoric common noun. A
    capitalized label is a name and is never suppressed; an in-edge whose
    other end is lowercase and appears after a determiner is.
    """
    if relation.get("direction") != "in":
        return False
    label = str(relation.get("target") or "").strip()
    if not label or label[:1].isupper():
        return False
    evidence = str(relation.get("evidence") or "")
    if not evidence:
        return False
    return re.search(
        rf"\b{_ANAPHORIC_DETERMINERS}\s+{re.escape(label)}\b",
        evidence, re.IGNORECASE,
    ) is not None


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-zà-ÿ0-9]+", str(text or "").lower().replace("’", "'"))


def _position(label: str, tokens: Sequence[str]) -> int:
    """First index of ``label``'s tokens as a contiguous run, or -1.

    The label is matched as written first. Otherwise its content words are
    matched against the question's content words, so "il Sole" is found in
    "Sole" and "linguaggio di programmazione" in "un linguaggio di
    programmazione": function words are dropped on BOTH sides, never on one
    only (dropping "di" from the label alone made every "X di Y" label
    unfindable).
    """
    full = _tokens(label)
    if not full:
        return -1
    for i in range(len(tokens) - len(full) + 1):
        if list(tokens[i:i + len(full)]) == full:
            return i
    wanted = [t for t in full if t not in _FUNCTION_TOKENS]
    if not wanted:
        return -1
    content = [(i, t) for i, t in enumerate(tokens) if t not in _FUNCTION_TOKENS]
    words = [t for _, t in content]
    for k in range(len(words) - len(wanted) + 1):
        if words[k:k + len(wanted)] == wanted:
            return content[k][0]
    return -1


def passage_is_about(query: str, passage: str) -> bool:
    """Whether a sentence of ``passage`` opens with what ``query`` asks about.

    "Il sistema solare è composto da …" answers a question on the sistema
    solare; a page that merely contains the word "database" does not define it.
    The opening must cover the whole phrase of the question: "Il sistema
    operativo …" is not about the "sistema solare".
    """
    asked = _tokens(query)
    for sentence in re.split(r"[.!?;:]\s+|\n", str(passage or "")):
        if not sentence[:1].isupper():
            continue  # the middle of a list or of a broken line
        words = _tokens(sentence)
        while words and words[0] in _FUNCTION_TOKENS:
            words = words[1:]
        for start, token in enumerate(asked):
            if not words or token != words[0] or token in _NON_YES_NO_START:
                continue
            size = 1
            while asked[start + size:start + size + 1] == words[size:size + 1] != []:
                size += 1
            rest = asked[start + size:]
            if not rest or rest[0] in _FUNCTION_TOKENS:
                return True
    return False


def is_a_supported(relation: Dict[str, Any], topic: str) -> bool:
    """Whether the evidence sentence really says "subject is <target>".

    Older extractions turned "Python è il linguaggio principale per programmare
    X" into ``Python is_a X``. Stating that as "Python è X" would assert
    something the source never said, so such an edge keeps the generic phrase.
    A structured record, or an edge with no sentence to read, is left as is.
    """
    evidence = str(relation.get("evidence") or "")
    if not evidence or "[record:" in evidence:
        return True
    tokens = _tokens(evidence)
    target = _tokens(topic if relation.get("direction") == "in" else relation.get("target"))
    for i, token in enumerate(tokens):
        if not _COPULA.fullmatch(token):
            continue
        j = i + 1
        while j < len(tokens) and tokens[j] in _FUNCTION_TOKENS and tokens[j:j + len(target)] != target:
            j += 1
        return tokens[j:j + len(target)] == target
    return False


# An ``is_a`` class keeps the indefinite article its source implies: "Python è
# il linguaggio di programmazione" gives "un linguaggio di programmazione". The
# gender comes from the source's own article; an elided "l'" (either gender) or
# no article leaves the class bare (report 2026-12-17).
_INDEFINITE = {"il": "un ", "lo": "uno ", "la": "una ", "un": "un ",
               "uno": "uno ", "una": "una "}


_CUT_CLASS_TAIL = re.compile(
    r"^\s+(?:di|del|dello|della|dei|degli|delle|dell['’]|d['’]|of)\b[^.;:!?]*", re.IGNORECASE)
_ENGLISH_COPULA = re.compile(r"\b(?:is|are)\s+(?:an?|the)\b", re.IGNORECASE)
_QUOTE_MAX_CHARS = 240


def _complete_class(target: str, evidence: str) -> str:
    """The class with the complement its label was cut before ("miliardi" → "miliardi di dispositivi…")."""
    at = evidence.find(target)
    if at < 0:
        return target
    tail = _CUT_CLASS_TAIL.match(evidence[at + len(target):])
    if not tail:
        return target
    text = tail.group(0).split(",")[0].rstrip()
    return target + text if len(text.split()) <= 20 else target


def class_with_article(relation: Dict[str, Any], target: str) -> str:
    """``target`` with the indefinite article read from the evidence, or bare."""
    words = _tokens(target)
    if not words:
        return target
    evidence = str(relation.get("evidence") or "")
    target = _complete_class(target, evidence)
    # The source's definite article governing exactly the target ("Marte è il
    # quarto pianeta del sistema solare.") is a unique description: kept as is.
    whole = re.search(r"(?<!\w)(?:è|e'|é)\s+(?:(il|lo|la)\s+|(l['’]))"
                      + re.escape(target) + r"\s*[.!?;]?\s*$", evidence, re.IGNORECASE)
    if whole:
        return (f"{whole.group(1).lower()} " if whole.group(1) else "l'") + target
    m = re.search(r"(?<!\w)(?:è|e'|é)\s+(?:(il|lo|la|uno|una|un)\s+|(un['’]))"
                  + re.escape(words[0]) + r"(?!\w)", evidence, re.IGNORECASE)
    if not m:
        # An English source has no Italian article to borrow: quote it.
        if _ENGLISH_COPULA.search(evidence) and len(evidence) <= _QUOTE_MAX_CHARS:
            return f"{target} («{evidence.strip()}»)"
        return target
    return (_INDEFINITE[m.group(1).lower()] if m.group(1) else "un'") + target


def _stated_object(relation: Dict[str, Any], predicate: str, target: str) -> str:
    if predicate == "is_a" and relation.get("direction") == "out":
        return class_with_article(relation, target)
    return target


def _relation_phrase(relation: Dict[str, Any], topic: str) -> str:
    predicate = str(relation.get("relation_type") or "").strip().lower()
    if not is_affirmed(relation, topic):
        return GENERIC_PHRASE
    return verb_from_evidence(relation, topic) or phrase_for(predicate, relation.get("direction"))


def verb_from_evidence(relation: Dict[str, Any], topic: str) -> str:
    """The source's own verb for a neutral ``operates_on`` edge, or "".

    ``operates_on`` records that a verb acts on an object without naming which
    one, so "opera su" says less than the sentence does. When exactly one word
    stands between the two ends in the evidence, that word is the verb the
    source used. Anything less clear returns "" and the table phrase is used.
    """
    if str(relation.get("relation_type") or "").strip().lower() != "operates_on":
        return ""
    if relation.get("direction") != "out":
        return ""
    tokens = _tokens(relation.get("evidence"))
    subject_at = _position(topic, tokens)
    object_at = _position(str(relation.get("target") or ""), tokens)
    if subject_at < 0 or object_at <= subject_at:
        return ""
    subject = [t for t in _tokens(topic) if t not in _FUNCTION_TOKENS] or _tokens(topic)
    between = [t for t in tokens[subject_at + len(subject):object_at] if t not in _FUNCTION_TOKENS]
    return between[0] if len(between) == 1 else ""


def phrase_for(predicate: Any, direction: Any) -> str:
    """The phrase stating ``predicate`` from one end; generic when unknown."""
    entry = RELATION_PHRASES.get(str(predicate or "").strip().lower())
    if entry is None or direction not in ("out", "in"):
        return GENERIC_PHRASE
    return entry[0] if direction == "out" else entry[1]


def verbalize_conclusion(text: str) -> str:
    """Render a symbolic ``Subject predicate Object`` triple in Italian.

    The reasoning engine states what it concluded as ``Norvalia part_of
    Europa``; that form is useful inside the pipeline but is not an answer.
    Only a token that is a known relation predicate is replaced, and only when
    it sits between a subject and an object, so ordinary prose is returned
    unchanged.
    """
    words = str(text or "").split()
    for i in range(1, len(words) - 1):
        predicate = words[i].strip(",;:()[]")
        if predicate not in RELATION_PHRASES:
            continue
        subject = " ".join(words[:i]).strip()
        obj = " ".join(words[i + 1:]).strip()
        if not subject or not obj:
            return text
        return f"{subject} {phrase_for(predicate, 'out')} {obj}"
    return text


def unmapped_predicates(relations: Iterable[Dict[str, Any]]) -> List[str]:
    """Predicates that had to fall back to the generic phrase, sorted."""
    return sorted({
        str(r.get("relation_type") or "") for r in relations
        if str(r.get("relation_type") or "").strip().lower() not in RELATION_PHRASES
    })


def _cues() -> Sequence[Tuple[re.Pattern, frozenset]]:
    return (*_QUESTION_CUES, *_LINGUISTIC_CUES) if _reader_on() else _QUESTION_CUES


def focus_predicates(query: str) -> frozenset:
    """Predicates the question asks about; empty when it names none."""
    low = str(query or "").lower().replace("’", "'")
    found: set = set()
    for pattern, predicates in _cues():
        if pattern.search(low):
            found |= predicates
    return frozenset(found)


def order_relations(relations: Sequence[Dict[str, Any]], query: str = "") -> List[Dict[str, Any]]:
    """Relations the question asks about first; the original order otherwise."""
    focus = focus_predicates(query)
    if not focus:
        # What a thing is comes before what it does.
        return sorted(relations, key=lambda r: not (
            str(r.get("relation_type") or "").lower() == "is_a" and r.get("direction") != "in"))
    first = [r for r in relations if str(r.get("relation_type") or "").lower() in focus]
    rest = [r for r in relations if str(r.get("relation_type") or "").lower() not in focus]
    return first + rest


def relations_sentence(topic: str, relations: Sequence[Dict[str, Any]], query: str = "",
                       limit: int = 8) -> str:
    """One sentence stating ``relations``, same phrase grouped; "" when none."""
    groups: Dict[str, List[str]] = {}
    for rel in order_relations(relations, query)[:limit]:
        # An anaphoric source ("il libro") is not a concept of the answer.
        if is_anaphoric_subject(rel, topic):
            continue
        phrase = _relation_phrase(rel, topic)
        if not phrase:
            continue
        targets = groups.setdefault(phrase, [])
        target = str(rel.get("target") or "")
        if target and phrase != GENERIC_PHRASE:
            target = _stated_object(rel, str(rel.get("relation_type") or "").lower(), target)
        # "filesystem" and "molti filesystem" are said once, in the fuller form.
        words = set(target.casefold().split())
        if target and not any(words <= set(t.casefold().split()) for t in targets):
            targets[:] = [t for t in targets if not set(t.casefold().split()) <= words]
            targets.append(target)
    clauses = [f"{phrase} {', '.join(targets[:3])}"
               for phrase, targets in groups.items() if targets]
    if not clauses:
        return ""
    sentence = clauses[0]
    for clause in clauses[1:]:
        sentence += f", {'ed' if clause.startswith('è') else 'e'} {clause}"
    return f"Inoltre {topic} {sentence}."


# A wh-word may follow a preposition: "Su cosa si basa X?", "Di chi è Y?".
_PREPOSITIONS_BEFORE_WH = frozenset({
    "su", "di", "a", "da", "in", "con", "per", "tra", "fra", "del", "della",
    "dal", "dalla", "al", "alla", "on", "of", "in", "to", "from", "with", "by",
})

# "Python è usato dal libro?" puts the edge's OBJECT first: the agent after
# "da" is the edge source.
_PASSIVE = re.compile(
    r"\b(?:è|e'|sono|viene|vengono|era|erano|fu|furono)\s+(?:stat[oaie]\s+)?"
    r"\w+(?:at|ut|it|ss|tt|ci)[oaie]\s+(?:da|dal|dallo|dalla|dai|dagli|dalle|dall)\b")

NEAR_LEAD = "Il grafo non contiene esattamente questa relazione; contiene: {statement}."
WH_ABSENT_LEAD = "Il grafo non contiene questa informazione su {topic}."


_DEFINITION_QUESTION = re.compile(
    r"^(?:(?:che\s+)?cos(?:a\s+)?['’ ]?\s*(?:è|e['’]?|sono)\b|what\s+(?:is|are)\b)", re.IGNORECASE)
NO_DEFINITION_LEAD = "Il grafo non contiene una definizione di {topic}."


def no_definition_lead(topic: str, relations: Sequence[Dict[str, Any]], query: str) -> str:
    """"cos'è un firewall?" is not answered by "ha tre obiettivi": say so first."""
    if not _DEFINITION_QUESTION.match(str(query or "").strip()):
        return ""
    if any(str(r.get("relation_type") or "").lower() == "is_a" and r.get("direction") != "in"
           and is_affirmed(r, topic) for r in relations):
        return ""
    return NO_DEFINITION_LEAD.format(topic=topic)


def is_yes_no_question(query: str) -> bool:
    text = str(query or "").strip().lower()
    if not text.endswith("?"):
        return False
    tokens = _tokens(text)
    if not tokens or tokens[0] in _NON_YES_NO_START:
        return False
    if len(tokens) > 1 and tokens[0] in _PREPOSITIONS_BEFORE_WH and tokens[1] in _NON_YES_NO_START:
        return False
    return True


def is_passive_question(query: str) -> bool:
    return bool(_PASSIVE.search(str(query or "").lower().replace("’", "'")))


def wh_absence_lead(topic: str, relations: Sequence[Dict[str, Any]], query: str) -> str:
    """Lead for a wh-question whose asked relation the topic does not have.

    "Qual è la capitale della Francia?" with no ``capital_of`` edge must not be
    answered with whatever else is known about Francia as if it were the
    answer: the absence is stated first. Returns "" whenever the question names
    no relation, is a yes/no question, or an edge of the asked kind exists.
    """
    if is_yes_no_question(query):
        return ""
    tokens = _tokens(query)
    if not tokens:
        return ""
    wh = tokens[0] in _NON_YES_NO_START or (
        len(tokens) > 1 and tokens[0] in _PREPOSITIONS_BEFORE_WH
        and tokens[1] in _NON_YES_NO_START)
    if not wh:
        return ""
    asked = _DEFINITION_QUESTION.match(str(query or "").strip())
    if asked and ([t for t in _tokens(query.strip()[asked.end():]) if t not in _FUNCTION_TOKENS]
                  == [t for t in _tokens(topic) if t not in _FUNCTION_TOKENS]):
        return ""  # "cos'è un server?": the name is not the verb "serve"
    focus = focus_predicates(query)
    if not focus:
        return ""
    if any(str(r.get("relation_type") or "").lower() in focus for r in relations
           if r.get("affirmed") is not False):
        return ""
    return WH_ABSENT_LEAD.format(topic=topic)


#: Classes the English books state in English.
CLASS_IN_ENGLISH = {
    "linguagg programmazion": "programming language", "linguagg": "language",
    "sistem operativ": "operating system", "protocoll": "protocol",
    "protocoll rete": "network protocol", "distribuzion": "distribution",
    "algoritm": "algorithm", "strument": "tool", "comand": "command",
}


def _english_class_position(target: str, tokens: Sequence[str]) -> int:
    """Where the question names in Italian the class ``target`` names in English.

    Only the most specific class of the question counts: a "standard language"
    does not answer "è un linguaggio di programmazione?".
    """
    named = []
    for stems, english in CLASS_IN_ENGLISH.items():
        at = [next((i for i, t in enumerate(tokens) if t.startswith(stem)), -1)
              for stem in stems.split()]
        if -1 not in at:
            named.append((len(at), at[0], english))
    if not named:
        return -1
    _, position, english = max(named)
    return position if re.search(rf"\b{english}s?$", target.casefold()) else -1


def _is_qualified(target: str, at: int, tokens: Sequence[str]) -> bool:
    """Whether the question asks for more than the class ``target`` found at ``at``."""
    known = set(_tokens(target)) | _FUNCTION_TOKENS
    stems = [s for stems, english in CLASS_IN_ENGLISH.items()
             if re.search(rf"\b{english}s?$", target.casefold()) for s in stems.split()]
    return any(t not in known and not any(t.startswith(s) for s in stems) for t in tokens[at:])


def yes_no_lead(topic: str, relations: Sequence[Dict[str, Any]], query: str,
                extracted_class: Any, careful: bool = False) -> str:
    """Answer lead for a yes/no question; "" when the question asserts nothing.

    "Sì" needs a direct edge whose class is ``extracted_class``, whose
    predicate is the one asked, and whose source comes first in the question.
    Missing evidence or a missing edge is declared; AEON never answers "no"
    from the absence of an edge. ``careful``: a class does not confirm more
    than itself.
    """
    if not is_yes_no_question(query):
        return ""
    tokens = _tokens(query)
    topic_at = _position(topic, tokens)
    if topic_at < 0:
        return ""
    # "Il compilatore di Velmora è scritto in Rust?" is about the compiler: an
    # edge whose subject is Velmora does not confirm it.
    about_a_part = (
        topic_at >= 2 and tokens[topic_at - 1] in _GENITIVE_TOKENS
        and tokens[topic_at - 2] not in _FUNCTION_TOKENS)
    focus = focus_predicates(query)
    passive = is_passive_question(query)
    asked = focus or (
        _IDENTITY if (_COPULA.search(str(query).lower()) and not passive) else frozenset())
    unverified = False
    unsupported = False
    for rel in relations:
        target = str(rel.get("target") or "")
        target_at = _position(target, tokens)
        direction = rel.get("direction")
        if target_at < 0 and direction == "out" and rel.get("relation_type") == "is_a":
            target_at = _english_class_position(target, tokens)
        if target_at < 0 or direction not in ("out", "in"):
            continue
        source_at, object_at = (
            (topic_at, target_at) if direction == "out" else (target_at, topic_at))
        if passive:
            # In the passive the edge object is named first, the agent last.
            source_at, object_at = object_at, source_at
        if source_at >= object_at:
            continue
        predicate = str(rel.get("relation_type") or "").lower()
        if predicate not in asked:
            continue
        if about_a_part and direction == "out":
            continue
        if careful and predicate == "is_a" and _is_qualified(target, target_at, tokens):
            continue  # "un linguaggio compilato" is more than "un linguaggio"
        if extracted_class is not None and rel.get("evidence_class") == extracted_class:
            if is_affirmed(rel, topic):
                source, obj = ((topic, _stated_object(rel, predicate, target))
                               if direction == "out" else (target, topic))
                return f"Sì: {source} {phrase_for(predicate, 'out')} {obj}."
            # The sentence exists but does not say "subject is target".
            unsupported = True
            continue
        unverified = True
    if unverified:
        return NOT_VERIFIED_LEAD
    if unsupported:
        return NOT_SUPPORTED_LEAD
    # A question about a part ("Il compilatore di Velmora…") is not answered
    # by quoting the whole, not even as a near relation.
    near = "" if about_a_part else _near_statement(
        topic, relations, tokens, asked, extracted_class, passive)
    if near:
        return NEAR_LEAD.format(statement=near)
    named = set(_tokens(topic)) | _FUNCTION_TOKENS
    if not [t for t in tokens if t not in named]:
        return ""
    return NOT_CONFIRMED_LEAD


def _near_statement(topic: str, relations: Sequence[Dict[str, Any]], tokens: Sequence[str],
                    asked: frozenset, extracted_class: Any, passive: bool) -> str:
    """A related extracted edge the question almost names, stated as it is.

    "Raspberry Pi OS si basa su Debian?" with the edge "si basa su
    distribuzione Debian di Linux": the asked object is part of the edge's
    object, so the edge is quoted verbatim instead of being declared absent.
    Never answers "Sì": the reader judges whether the two coincide.
    """
    if extracted_class is None or not asked or passive:
        return ""
    topic_words = set(_tokens(topic))
    question_words = {t for t in tokens if t not in _FUNCTION_TOKENS and t not in topic_words}
    if not question_words:
        return ""
    for rel in relations:
        predicate = str(rel.get("relation_type") or "").lower()
        if rel.get("direction") != "out" or predicate not in asked:
            continue
        if rel.get("evidence_class") != extracted_class:
            continue
        if not is_affirmed(rel, topic):
            continue
        target = str(rel.get("target") or "")
        target_words = {t for t in _tokens(target) if t not in _FUNCTION_TOKENS}
        if target_words & question_words:
            return f"{topic} {phrase_for(predicate, 'out')} {_stated_object(rel, predicate, target)}"
    return ""


def verbalises_relation(answer: str, predicate: str, direction: str, target: str) -> bool:
    """True when ``answer`` states ``target`` under the predicate's own phrase."""
    phrase = phrase_for(predicate, direction)
    if phrase == GENERIC_PHRASE:
        return False
    # The generic phrase contains "è": remove it so it cannot pass for ``is_a``.
    text = str(answer or "").replace(GENERIC_PHRASE, " ")
    pattern = (r"(?<!\w)" + re.escape(phrase) + r"\s+(?:[^.,]*,\s*)*?"
               + r"(?:(?:un|uno|una|il|lo|la)\s+|un['’]|l['’])?" + re.escape(target))
    return re.search(pattern, text, re.IGNORECASE) is not None


# ── Direct answer to a wh-question (2026-12-04) ─────────────────────────────
# "Qual è la capitale della Norvalia?" was answered with every relation of
# Norvalia, the asked one somewhere in the list. The lead now states only the
# extracted edges of the asked kind, each from its own source end. A date is
# not a relation in the graph: "quando" is answered by quoting the source
# sentence that contains one, or declared absent.
_WHEN = re.compile(r"^\s*(?:quando|in\s+(?:che|quale)\s+anno|when|what\s+year)\b",
                   re.IGNORECASE)
_DATE = re.compile(
    r"\b(?:1\d{3}|20\d{2}|\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|"
    r"luglio|agosto|settembre|ottobre|novembre|dicembre)|"
    r"(?:XI{0,3}|XIV|XV|XVI{0,3}|XIX|XX|XXI)\s+secolo)\b", re.IGNORECASE)
_IDENTITY_QUESTION = re.compile(
    r"^\s*(?:chi\s+(?:è|e'|era|sono)|(?:che\s+)?cos['’]?\s*(?:è|e')|"
    r"(?:che\s+)?cosa\s+(?:è|e'|sono)|who\s+(?:is|was)|what\s+(?:is|are))\b",
    re.IGNORECASE)
_WHO_MADE = re.compile(r"^\W*(?:da\s+)?(?:chi|quale\s+\w+)\s+(?:ha|hanno|fu|è\s+stat[oa])\b", re.IGNORECASE)
WH_DATE_LEAD = "Il grafo non registra date come relazioni; la fonte dice: «{sentence}»"
WH_NO_DATE_LEAD = "Il grafo non contiene la data per {topic}."


def _is_wh_question(query: str) -> bool:
    if is_yes_no_question(query):
        return False
    tokens = _tokens(query)
    if not tokens:
        return False
    return tokens[0] in _NON_YES_NO_START or (
        len(tokens) > 1 and tokens[0] in _PREPOSITIONS_BEFORE_WH
        and tokens[1] in _NON_YES_NO_START)


def _backed(rel: Dict[str, Any], topic: str, extracted_class: Any) -> bool:
    if extracted_class is None or rel.get("evidence_class") != extracted_class:
        return False
    return is_affirmed(rel, topic)


def wh_answer_lead(topic: str, relations: Sequence[Dict[str, Any]], query: str,
                   extracted_class: Any, careful: bool = False) -> str:
    """Lead stating the relation a wh-question asks about; "" when none.

    Absence of the asked relation is left to ``wh_absence_lead``. An edge of
    the asked kind without extracted evidence is declared, never stated.
    ``careful``: "chi ha fatto X?" is not answered by what X made.
    """
    if not _is_wh_question(query):
        return ""
    focus = _specific_focus(query)
    if _WHEN.match(str(query or "")):
        pool = [r for r in relations if _backed(r, topic, extracted_class)
                and (not focus or str(r.get("relation_type") or "").lower() in focus)]
        for r in pool:
            sentence = str(r.get("evidence") or "").strip()
            if _DATE.search(sentence) and "[record:" not in sentence:
                return WH_DATE_LEAD.format(sentence=sentence)
        return WH_NO_DATE_LEAD.format(topic=topic)
    if not focus and _IDENTITY_QUESTION.match(str(query or "")):
        focus = frozenset({"is_a"})
    if not focus:
        return ""
    # A misread edge is not "the asked relation, unverified": it is not there.
    asked = [r for r in relations if str(r.get("relation_type") or "").lower() in focus
             and r.get("affirmed") is not False
             and r.get("direction") in ("out", "in")]
    if focus == _LOCATION:
        # "Dove si trova X?": where X is, not what crosses X or what X holds.
        asked = [r for r in asked if r.get("direction") == "out"
                 or str(r.get("relation_type") or "").lower() == "hosts"]
    if careful and _WHO_MADE.match(query):
        asked = [r for r in asked if r.get("direction") == "in" or str(r.get("relation_type") or "").endswith("_by")]
    if not asked:
        return ""
    backed = [r for r in asked if _backed(r, topic, extracted_class)]
    if not backed:
        # Identity questions fall back to the usual description.
        return "" if focus == frozenset({"is_a"}) else NOT_VERIFIED_LEAD
    groups: Dict[Tuple[str, str], List[str]] = {}
    for r in backed:
        predicate = str(r.get("relation_type") or "").lower()
        target = str(r.get("target") or "")
        if not target:
            continue
        source, obj = ((topic, _stated_object(r, predicate, target))
                       if r.get("direction") == "out" else (target, topic))
        objects = groups.setdefault((source, phrase_for(predicate, "out")), [])
        if obj not in objects:
            objects.append(obj)
    return " ".join(_sentence_case(f"{source} {phrase} {', '.join(objs)}.")
                    for (source, phrase), objs in groups.items())


def _sentence_case(text: str) -> str:
    return text[:1].upper() + text[1:]


def _specific_focus(query: str) -> frozenset:
    """Asked predicates; "dove" yields to a more specific cue ("dove sfocia")."""
    low = str(query or "").lower().replace("’", "'")
    groups = [preds for pattern, preds in _cues() if pattern.search(low)]
    if len(groups) > 1 and _LOCATION in groups:
        groups = [g for g in groups if g != _LOCATION]
    found: set = set()
    for g in groups:
        found |= g
    return frozenset(found)
