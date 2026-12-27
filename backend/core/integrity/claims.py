"""An answer taken apart: what it states, one thing at a time, and what holds each statement up."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core.integrity import context as ctx
from core.integrity import noise

EXPLICIT_FACT, CONTEXTUAL_FACT, DEDUCED_FACT, INFERRED_INFORMATION, GENERAL_KNOWLEDGE, UNKNOWN, DISPUTED = (
    "EXPLICIT_FACT", "CONTEXTUAL_FACT", "DEDUCED_FACT", "INFERRED_INFORMATION", "GENERAL_KNOWLEDGE", "UNKNOWN", "DISPUTED")

#: A sentence quoted from a source. A single word in «» only names something.
QUOTE = re.compile(r"«([^«»\s]+(?:\s+[^«»\s]+){2,})»")
#: A row of a table, with the file and the line it comes from (``SourceRecordEvidence``).
RECORD = re.compile(r"\[record:[^\]]+#row:\d+#sha256:[0-9a-f]+\]")
_DISPUTED = re.compile(r"^\W*attenzione, le fonti sono in conflitto", re.IGNORECASE)
CITED = re.compile(r"\s*\((?:fonte|fonti):\s*((?:[^()]|\([^()]*\))*)\)")
_HEADING = re.compile(r"^\s*(?:#+\s.*|\*\*[^*\n]+\*\*)\s*$", re.MULTILINE)
#: What an answer says of itself, not of the world.
_ABOUT_ITSELF = re.compile(r"""^\W*(?:una\ fonte\ che\ ho\ letto|ho\ letto\ anche|ecco\ cosa\ dicono|non\ lo\ so|(?:quello\ che\ so:\ )?non\ ho\b|non\ possiedo|nessuna\ fonte|nelle\ fonti\ che|
di\ ciascuno\ so|su\ [^:]{1,60}:?$|il\ grafo\ non\ contiene|per\ non\ inventare|per\ consolidare|questa\ relazione\ è\ registrata|è\ registrata\ anche|sono\ (?:inoltre\ )?registrate|
stato\ della\ conoscenza|informazioni\ recuperate|evidenze:?|candidati|fatti\ validati|fonti:|nessuna\ corrispondenza|per\ questa\ domanda|simulazione\ non|confronto:?$|premesse:?$|
la\ fonte\ non\ dice|«?[^«»]{2,40}»?\ rimanda|nota:|registra\ però\ che$|ho\ documenti|non\ so\b|confidenza)""", re.IGNORECASE | re.VERBOSE)
_DEDUCED = re.compile(r"\bper deduzione\b", re.IGNORECASE)
#: AEON says it does not know: what follows explains why, and states nothing about the world.
_SILENT = re.compile(r"\W*non lo so\b", re.IGNORECASE)
_LEADS = re.compile(r"^\W*(?:sì|no|inoltre|registra però che|il grafo registra però che)\b[\s:,]*", re.IGNORECASE)
_SMALL = frozenset("""il lo la i gli le l un uno una di del della dello dei degli delle dell d a al alla allo ai agli alle all da dal dalla dallo dai dagli dalle dall in nel nella nello nei
negli nelle nell su sul sulla sullo sui sugli sulle sull per con tra fra e ed o od è sono ha hanno che anche inoltre si non come the an of and to is are it sì no serve""".split())
_WORDS = re.compile(r"[^\W_]+")


def words(text: str) -> List[str]:
    return [w for w in _WORDS.findall(str(text).casefold()) if w not in _SMALL]


def source_id(name: str, text: str = "") -> str:
    """Stable for a document: its text when AEON keeps it, else its name. Two copies of a book share it."""
    return "src_" + hashlib.sha1((ctx.plain(text) if text else str(name).strip().casefold()).encode("utf-8", "replace")).hexdigest()[:12]


@dataclass
class Evidence:
    id: str
    source_id: str
    source: str
    sentence: str
    support: str                      # DIRECT_QUOTE, DIRECT_EVIDENCE, UNRESOLVED_CONTEXT…
    in_document: bool
    position: Optional[int] = None    # characters from the beginning of the document
    section: str = ""
    page: Optional[int] = None        # AEON does not keep pages
    noise: str = noise.VALID_TEXT
    references: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class Claim:
    id: str
    text: str
    kind: str
    supported: bool
    evidence_ids: List[str]
    reason: str
    subject: str = ""
    predicate: str = ""
    object: str = ""
    relation_ok: Optional[bool] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class Library:
    """The documents AEON keeps, looked up by a sentence. ``texts``: name -> text."""

    def __init__(self, texts: Mapping[str, str], names: Mapping[str, str] = {}) -> None:      # noqa: B006 — read only
        """``names``: normalised name -> the name of the file as it was uploaded."""
        self.texts = {_key(k): v for k, v in texts.items() if v}
        self.names = {_key(k): _name(k) for k in texts} | {_key(k): v for k, v in names.items()}
        self.ids = {k: source_id(k, v) for k, v in self.texts.items()}

    def find(self, sentence: str, cited: Sequence[str] = ()) -> Tuple[str, Optional[ctx.Place]]:
        """The document that holds the sentence, under the name the answer uses for it when it cites one."""
        first = {_key(c): _name(c) for c in cited if _key(c) in self.texts}
        for key in [*first, *(k for k in self.texts if k not in first)]:
            place = ctx.locate(sentence, self.texts[key])
            if place is not None:
                same = next((n for k, n in first.items() if self.ids[k] == self.ids[key]), "")
                return same or self.names[key], place
        return "", None

    def id_of(self, name: str) -> str:
        return self.ids.get(_key(name)) or source_id(_key(name))


def _key(source: str) -> str:
    """One key for a file name whatever its spaces and capitals."""
    return "".join(_name(source).split()).casefold()


def _name(source: str) -> str:
    s = str(source).strip()
    return s.split(":", 1)[1] if s.split(":", 1)[0] in ("file", "document", "web") and ":" in s else s


def split_sources(cited: str) -> List[str]:
    """"file:A, vol. 1.pdf, file:B.pdf": a comma may be part of a name."""
    return [x.strip(" ,") for x in re.split(r",\s*(?=(?:file|document|web|knowledge_graph):)", cited) if x.strip(" ,")]


def evidence_of(sentence: str, cited: Sequence[str], library: Library, exercise: Callable[[str], bool]) -> Evidence:
    if RECORD.search(sentence):
        source = _name(cited[0]) if cited else ""
        return Evidence("ev_" + hashlib.sha1(f"{source}|{sentence}".encode()).hexdigest()[:12], library.id_of(source), source, sentence, ctx.DIRECT_EVIDENCE, True)
    name, place = library.find(sentence, cited)
    source = name or (_name(cited[0]) if cited else "")
    kind, _ = noise.judge(sentence)
    if exercise(sentence):
        kind = noise.EXERCISE
    refs = ctx.references(sentence, place.before if place else ())
    unresolved = any(r.kind == ctx.UNRESOLVED_CONTEXT for r in refs)
    support = ctx.UNRESOLVED_CONTEXT if unresolved else ctx.DIRECT_QUOTE if place else ctx.DIRECT_EVIDENCE
    return Evidence("ev_" + hashlib.sha1(f"{source}|{ctx.plain(sentence)}".encode()).hexdigest()[:12], library.id_of(source) if source else "", source, sentence, support,
                    place is not None, place.position if place else None, place.section if place else "", None, kind, [r.to_dict() for r in refs])


@dataclass
class Reading:
    """The claims and the evidence of one answer."""

    claims: List[Claim]
    evidence: Dict[str, Evidence]
    cited: List[str]                  # the names the answer writes, in order
    sentences: List[Tuple[Tuple[int, int], List[str]]]      # where each sentence outside the quotes stands in the answer, with its claims


def read(answer: str, relations: Sequence[Mapping[str, Any]], library: Library, exercise: Callable[[str], bool] = lambda s: False,
         says: Callable[[Mapping[str, Any]], bool] = lambda r: True, own_premises: bool = False) -> Reading:
    """Take an answer apart.

    ``relations``: those of the graph the answer may be using (subject, predicate, phrase, object, evidence, source, affirmed).
    ``says``: does the sentence of a relation state it? ``own_premises``: the answer reasons on what the question says.
    """
    claims: List[Claim] = []
    evidence: Dict[str, Evidence] = {}
    body = _HEADING.sub(_blank, answer)
    cited = [s for m in CITED.finditer(body) for s in split_sources(m.group(1))]

    def claim(text: str, kind: str, supported: bool, found: Sequence[Evidence], reason: str, **more: Any) -> str:
        for e in found:
            evidence.setdefault(e.id, e)
        claims.append(Claim(f"c{len(claims) + 1}", text, kind, supported, [e.id for e in found], reason, **more))
        return claims[-1].id

    deduced, silent = bool(_DEDUCED.search(body)), bool(_SILENT.match(body.strip()))
    for m in QUOTE.finditer(body):
        after = CITED.search(body, m.end())
        e = evidence_of(m.group(1), split_sources(after.group(1)) if after else [], library, exercise)
        if own_premises:
            claim(m.group(1), EXPLICIT_FACT, True, [], "premessa data nella domanda")
        elif e.noise == noise.EXERCISE:
            claim(m.group(1), UNKNOWN, False, [e], "è la voce di un esercizio: può essere falsa apposta")
        elif e.noise == noise.POTENTIAL_NOISE:
            claim(m.group(1), UNKNOWN, False, [e], "è un frammento di pagina, non un'affermazione")
        elif e.in_document or not library.texts:
            open_ = e.support == ctx.UNRESOLVED_CONTEXT
            claim(m.group(1), CONTEXTUAL_FACT if e.references and not open_ else EXPLICIT_FACT, True, [e],
                "la frase è nel documento, ma rimanda a qualcosa che non si riesce a stabilire" if open_ else "la frase è nel documento")
        else:
            claim(m.group(1), UNKNOWN, False, [e], "la frase non si trova nei documenti conservati")
    out: List[Tuple[Tuple[int, int], List[str]]] = []
    for sentence, span in _outside(body):
        if _ABOUT_ITSELF.search(sentence) or not words(_LEADS.sub("", sentence)):
            continue
        if deduced and (own_premises or _DEDUCED.search(sentence)):
            held = all(c.supported for c in claims) and bool(claims)
            out.append((span, [claim(sentence, DEDUCED_FACT, held, [], "segue dalle premesse citate" if held else "una premessa non è sostenuta")]))
            continue
        if _DISPUTED.search(sentence):
            out.append((span, [claim(sentence, DISPUTED, True, [], "le fonti non sono d'accordo: la risposta le riporta entrambe")]))
            continue
        out.append((span, _stated(sentence, relations, library, exercise, says, claim, silent)))
    return Reading(claims, evidence, list(dict.fromkeys(cited)), out)


def _blank(m: "re.Match[str]") -> str:
    return " " * len(m.group())


def _outside(body: str) -> List[Tuple[str, Tuple[int, int]]]:
    """The sentences of the answer without its quotes and its sources, each with its place in the answer.

    A quote in brackets belongs to the sentence it explains; a quote on its own ends the sentence before it.
    """
    left = re.sub(r"\(\s*«[^«»]+»\s*\)", _blank, CITED.sub(_blank, body))
    left = QUOTE.sub(lambda m: "\n" * len(m.group()), left)
    out, at = [], 0
    for m in [*re.finditer(r"(?<=[^\W\d]{2}[.!?;])\s+|\n+", left), None]:
        part, start = left[at:m.start() if m else len(left)], at
        text = " ".join(part.split()).strip(" -•,.()")
        if len(text) > 1:
            out.append((text, (start, start + len(part))))
        at = m.end() if m else at
    return out


def _low(text: Any) -> str:
    return " ".join(_WORDS.findall(str(text).casefold()))


def _stated(sentence: str, relations: Sequence[Mapping[str, Any]], library: Library, exercise: Callable[[str], bool], says: Callable[[Mapping[str, Any]], bool],
            claim: Callable[..., str], silent: bool = False) -> List[str]:
    """The relations of the graph a sentence puts into words, and the words no relation explains."""
    ids: List[str] = []
    left = set(words(_LEADS.sub("", sentence)))
    low = " " + " ".join(_WORDS.findall(sentence.casefold())) + " "
    named = [r for r in relations if all(f" {_low(r[k])} " in low for k in ("subject", "object"))]
    worded = [r for r in named if f" {_low(r.get('phrase') or r['predicate'])} " in low]
    named = [r for r in named if not any(o is not r and o["subject"] == r["subject"] and _low(r["object"]) != _low(o["object"]) and f" {_low(r['object'])} " in f" {_low(o['object'])} "
                                         for o in named)]             # "linguaggio" inside "linguaggio interpretato" is not said on its own
    told = {(r["subject"], r["object"]) for r in worded}
    for r in named:
        if r not in worded and (r["subject"], r["object"]) in told:
            continue                                                  # another relation between the two is the one put into words
        quotes = [str(x) for x in r.get("evidence") or () if str(x).strip()]
        found = [evidence_of(q, [str(r.get("source", ""))], library, exercise) for q in quotes[:1]]
        clean = bool(found) and found[0].noise not in (noise.EXERCISE, noise.POTENTIAL_NOISE)
        ok = bool(r.get("affirmed")) and says(r)
        add_reason = ("la frase della fonte la dice" if ok and clean else "la frase della fonte non dice questa relazione" if found and not ok
                      else "nessuna frase estratta la sostiene" if not found else "la frase viene da un esercizio o da un frammento di pagina")
        ids.append(claim(f"{r['subject']} {r.get('phrase') or r['predicate']} {r['object']}", EXPLICIT_FACT if ok and clean else INFERRED_INFORMATION, ok and clean, found, add_reason,
                       subject=str(r["subject"]), predicate=str(r["predicate"]), object=str(r["object"]), relation_ok=ok))
        left -= {*words(r["subject"]), *words(r["object"]), *words(r.get("phrase") or "")}
    if left and not silent and (not ids or len(left) > 2):
        ids.append(claim(sentence, UNKNOWN, False, [], "nessuna relazione del grafo e nessuna frase citata la sostiene: " + ", ".join(sorted(left)[:6])))
    return ids
