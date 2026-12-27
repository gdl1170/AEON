"""What in a text says something, and what is only the page around it.

Every piece keeps its class and the reason; nothing is deleted. Sentences, headings, code and
exercises are recognised by ALIE (``core.linguistic``); here come the traces a PDF leaves.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Sequence, Tuple

VALID_TEXT, POTENTIAL_NOISE, HEADER, FOOTER, PAGE_NUMBER, TABLE_CONTENT, CODE_BLOCK, EXERCISE, INCOMPLETE_FRAGMENT, DUPLICATE_TEXT = KINDS = (
    "VALID_TEXT", "POTENTIAL_NOISE", "HEADER", "FOOTER", "PAGE_NUMBER", "TABLE_CONTENT", "CODE_BLOCK", "EXERCISE",
    "INCOMPLETE_FRAGMENT", "DUPLICATE_TEXT")

#: "QQQQQQQQ", "* * * * *", "- - - -", "......": the filling of a page. "1000000" is a number.
_RUN = re.compile(r"([^\W\d_])\1{5,}|([*\-–—_=.·•|~#])(?:\s*\2){4,}")
_PAGE = re.compile(r"\W*(?:pag(?:ina|e|\.)?\s*)?(?:\d{1,4}|[ivxlc]{1,7})\W*", re.IGNORECASE)
#: "V F 7 Access è…", "Vero o falso": to be marked, so it may be false on purpose.
_TO_MARK = re.compile(r"^\W*(?:\d{1,3}\W+)?(?:V\W{0,3}F|T\W{0,3}F)\b|\bV\W{0,3}F\W*$|^\W*(?:vero o falso|true or false)\b|\b(?:vero o falso|true or false)\W*$", re.IGNORECASE)
_TASK = re.compile(r"\bverific(?:a|he) di fine\b|\b(?:ripeti|risolvi|completa|svolgi)\s+(?:l['’]|il|lo|la|le|gli|i)\s*\w+|\bpodio delle competenze\b|"
                   r"\bindividuare una regola che\b|\bscegli la risposta\b|\bchiedi al prof\b", re.IGNORECASE)
_CODE = re.compile(r"^\s*(?:def|class|import|from|print|return|for|while|if)\b.*[:()]\s*$|[{}]\s*$|[)\]]\s*;\s*$|\bprint\s*\(|^\s*[$#>]{1,3}\s\w|\w+\s*=\s*\w+\(")
#: "Il vettore 424 I vettori in C 427 Utilizzo delle funzioni 430": a table of contents.
_INDEX = re.compile(r"(?:[A-ZÀ-Ü][^\d.!?:,;]{3,80}\s\d{1,4}\s+){2,}")
_WORD = re.compile(r"[^\W\d_]{2,}")


@dataclass(frozen=True)
class Piece:
    kind: str
    text: str
    reason: str
    start: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@lru_cache(maxsize=1)
def reader() -> Any:
    """ALIE with its own dictionary: what a sentence is does not depend on the graph."""
    from core.linguistic.engine import ALIE
    return ALIE()


def judge(text: str, kind: str = "") -> Tuple[str, str]:
    """(class, reason) of one piece. ``kind``: what ALIE says it is."""
    t = " ".join(text.split())
    if _PAGE.fullmatch(t):
        return PAGE_NUMBER, "solo un numero di pagina"
    if _RUN.search(t):
        return POTENTIAL_NOISE, f"caratteri ripetuti: «{_RUN.search(t).group()[:12]}»"      # type: ignore[union-attr]
    if _TO_MARK.search(t):
        return EXERCISE, "voce da segnare vera o falsa: può essere falsa apposta"
    if kind == "exercise" or _TASK.search(t):
        return EXERCISE, "testo di un esercizio"
    if kind == "code" or _CODE.search(t):
        return CODE_BLOCK, "codice"
    letters = sum(c.isalpha() for c in t)
    if len(t) > 8 and letters < 0.55 * len(t.replace(" ", "")):
        return POTENTIAL_NOISE, "quasi solo numeri e segni"
    if _INDEX.search(t + " "):
        return TABLE_CONTENT, "titoli seguiti da numeri: un indice o una tabella"
    if kind == "heading":
        return HEADER, "un titolo, non una frase"
    if re.match(r"\W*\d{1,4}\s+[A-ZÀ-Ü]", t):
        return INCOMPLETE_FRAGMENT, "comincia con un numero di pagina o di elenco"
    if kind == "fragment" or len(_WORD.findall(t)) < 3 or t[:1].islower() or t[-1:] not in ".!?:;…»”\")":
        return INCOMPLETE_FRAGMENT, "non è una frase intera"
    return VALID_TEXT, "una frase intera"


@lru_cache(maxsize=2048)
def pieces(text: str) -> Tuple[Piece, ...]:
    """The text piece by piece, each with its class. A run of filling is cut out as a piece of its own."""
    out: List[Piece] = []
    seen = set()

    def piece_of(kind: str, piece: str, reason: str, start: int) -> None:
        key = " ".join(piece.split()).casefold()
        if kind == VALID_TEXT and key in seen:
            kind, reason = DUPLICATE_TEXT, "già letto in questo testo"
        seen.add(key)
        out.append(Piece(kind, piece.strip(), reason, start))

    at = 0
    for m in [*_RUN.finditer(text), None]:
        part = text[at:m.start() if m else len(text)]
        if part.strip():
            for s in reader().process(part).segments:
                kind, reason = judge(s.text, s.kind)
                piece_of(kind, s.text, reason, at + s.start)
        if m:
            piece_of(POTENTIAL_NOISE, m.group(), "caratteri ripetuti", m.start())
            at = m.end()
    return tuple(out)


def usable(text: str, about: Iterable[str] = (), limit: int = 3) -> List[str]:
    """The whole sentences of ``text`` that name what the question is about."""
    wanted = [w.casefold() for w in about if w]
    return [p.text for p in pieces(text) if p.kind == VALID_TEXT and not p.text.endswith(("?", ":")) and (
        not wanted or any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", p.text.casefold()) for w in wanted))][:limit]


def document(text: str) -> Dict[str, Any]:
    """The lines of a whole document by class, with the headers and footers its pages repeat. Read-only."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    shapes = Counter(re.sub(r"\d+", "#", line) for line in lines if 3 < len(line) < 90)
    counts: Counter = Counter()
    examples: Dict[str, str] = {}
    before: Counter = Counter()
    for n, line in enumerate(lines):
        if not line:
            continue
        around: Sequence[str] = [x for x in lines[max(0, n - 1):n] + lines[n + 1:n + 2] if x]
        if shapes[re.sub(r"\d+", "#", line)] > 4 and not line.endswith((".", ";", ":")) and len(_WORD.findall(line)) > 1:
            kind = FOOTER if re.search(r"\d+\W*$", line) or around and _PAGE.fullmatch(around[-1]) else HEADER
        elif _PAGE.fullmatch(line):
            kind = PAGE_NUMBER
        elif _RUN.search(line):
            kind = POTENTIAL_NOISE
        elif _TO_MARK.search(line) or _TASK.search(line):
            kind = EXERCISE
        elif _CODE.search(line):
            kind = CODE_BLOCK
        elif len(line) > 60 and before[line]:
            kind = DUPLICATE_TEXT
        else:
            continue
        before[line] += 1
        counts[kind] += 1
        examples.setdefault(kind, line[:80])
    return {"lines": sum(1 for x in lines if x), "by_kind": dict(counts), "examples": examples}
