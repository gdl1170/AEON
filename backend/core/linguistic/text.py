"""TextPreprocessingEngine: sentences and words, with their place in the original.

Nothing is rewritten: every segment and token keeps its offsets in the text it
was given. What is normalised (accents, ligatures, a word split at the end of a
line) is kept beside the original form, never instead of it.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from keyword import kwlist
from typing import Any, List, Optional

from core.linguistic.languages import PROFILES

TEXT_VERSION = "text/2"
SENTENCE, HEADING, LIST_ITEM, FRAGMENT, QUESTION, CODE = "sentence", "heading", "list_item", "fragment", "question", "code"
EXERCISE = "exercise"             # a statement to mark, a story problem: it may be false on purpose

_FILE = r"\w[\w-]*\.(?:py|html?|css|js|jsp|txt|pdf|docx?|xlsx?|odt|ods|pptx?|sh|conf|cfg|json|xml|php|exe|jpe?g|png|gif|svg|csv|zip|gz|tar|iso|java|cpp|org|com|net|it|edu|gov|eu)\b"
_TOKEN = re.compile(
    r"https?://\S+[^\s.,;:!?)\]»”\"']|www\.\S+[^\s.,;:!?)\]»”\"']"
    r"|[\w.+-]+@[\w-]+\.[\w.-]*\w"
    r"|" + _FILE +
    r"|(?<![\w.])\.[a-z]\w{1,5}\b"
    r"|(?<![\w/<.])/[A-Za-z][\w.*-]*(?:/[\w.*-]+)*(?<!\.)"      # /etc/passwd
    r"|\d+(?:[.,:/]\d+)+[%°]?|\d+(?:[%°ªº]|(?![\w]))"
    r"|(?:[A-Za-z]\.){2,}"
    r"|[^\W\d]\w+(?:\.[a-z_]\w+)+\b"                     # req.cookies, javax.servlet.http
    r"|[A-Za-z]\+\+|[A-Z]#"
    r"|[^\W_][\w]*(?:[-‐‑/&][^\W_][\w]*)*"
    r"|\.\.\.|…|[^\w\s]|_+"
)
_LETTERS = re.compile(r"[^\W\d_]")
#: Elided words of Italian: what stands before the apostrophe is a word of its own.
_ELIDED = frozenset("""l un d c s m t v n gl dell all dall nell sull coll quest quell bell sant nessun ciascun alcun qualcun buon com dov cos
quand anch mezz tutt quant degl negl agl dagl sugl pover grand senz neanch nient altr vent trent quart ov ch dev tutt""".split())
_ENGLISH_CLITICS = frozenset("s re ve ll d m t".split())
_ABBREVIATIONS = frozenset("""es ecc sig sigg dott prof ing avv arch geom rag fig figg cap capp pag pagg art artt n nr num vol voll ed cfr vd
tel fax ca max min sec av dc ss p pp par sez tab all op cit etc eg ie vs mr mrs ms dr st jr sr inc ltd co corp no approx dept est gen
lt col sgt rev hon univ e.g i.e a.c d.c u.s u.k""".split())
_END = re.compile(r"\s\|\s|[.!?…]+[»”\"')\]]*(?=\s+|$)|\n\s*\n|\n(?=\s*[A-ZÀ-Ü0-9•])|(?<=[^\s])\s*(?=[•▪◦■□❑✓➢►▶●○]\s)|\s+(?=º\s)")
_BULLET = re.compile(r"\s*(?:[•▪◦■□❑✓➢►▶●○º*–—-]|\(?\d{1,2}[.)]|\(?[a-zA-Z]\))\s+")
#: The tags of a web page around its text. One that has no pair is part of what is said: "the tag <p> opens a paragraph".
_TAG = r"</?(?:html|head|body|main|header|footer|section|article|nav|div|span|p|a|b|i|u|em|strong|small|sup|sub|h[1-6]|ul|ol|li|table|thead|tbody|tr|td|th|br|hr)\b[^<>]*>"
_LEADING_TAGS, _TRAILING_TAGS = re.compile(rf"(?:\s*{_TAG})+\s*", re.I), re.compile(rf"(?:\s*{_TAG})+\s*$", re.I)
_PAIRED_TAG = re.compile(r"<(a|b|i|u|em|strong|small|sup|sub|span)\b[^<>]*>([^<>]*)</\1>", re.I)
#: The mark of an answer: "X Rome is the capital of Spain".
_MARKED = re.compile(r"[XxVF✓✔✗✘]\s+(?=[A-ZÀ-Ü][^\W\d_])")
#: Signs of a program, for a text that is too long to be one line of code.
_PROGRAM = re.compile(r"[;{}]|\s[=<>]=?\s|//|\(\)")
#: A word printed before a box: "NOTE Social engineering is…".
_CALLOUT = re.compile(r"(?:NOTE?|NOTA|TIP|WARNING|IMPORTANT|ATTENZIONE|IMPORTANTE|SUGGERIMENTO|CURIOSITÀ)\s*[:.]?\s+(?=[A-ZÀ-Ü][\w'’]*\s+[^\W\d_])")
_LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "œ": "oe", "æ": "ae"}
_HYPHEN = r"[-\xad‐]\s+(?:[•▪]\s+)?"                 # some books print a bullet in the margin
_BROKEN = re.compile(r"[^\W\d_]{2,}" + _HYPHEN + r"(?!(?:e|ed|o|od|and|or)\b)[a-zà-ü]{2,}")
#: The options of a test printed in a row: "a Sessione b Presentazione c Applicazione".
_OPTIONS = re.compile(r"(?<!\w)[aA1][.)]?\s+[A-ZÀ-Ü0-9«“].{2,120}?(?<!\w)[bB2][.)]?\s+[A-ZÀ-Ü0-9«“].{2,120}?(?<!\w)[cC3][.)]?\s+[A-ZÀ-Ü0-9«“]")
#: Small words that no program is written with: "TCP è un protocollo di trasporto;" is an item of a list, not code.
_PROSE = {w for code in ("it", "en") for w in PROFILES[code].function_words if len(w) > 1 or w == "è"} - {*kwlist, "all", "any", "at", "by", "do", "into", "on", "this", "to", "when", "where"}
_CODEY = re.compile(r"(?:[{}]\s*$|(?:^|\s)[$#]\s+[a-z][\w./-]*(?:\s|$)|\$[A-Z_]{2,}|(?:^|\s)--?[a-z][\w-]*=?\S*\s+[/~.]\S+|\w+\(.*\)\s*[;:{]?$|^\s*[$#>]\s+\w|==|!=|:=|\+=|&&|\|\||</?\w+[^>]*>|^\s*(?:def|import|from|for|while|if|else|elif|print|return|class|public|private|var|let|const|sudo|apt)\b.*[():=]|\w+=\S)")


@dataclass
class Piece:
    """A word or a sign, before anybody says what it is."""

    text: str
    start: int
    end: int
    norm: str


@dataclass
class Segment:
    i: int
    start: int
    end: int
    text: str
    kind: str = SENTENCE
    language: str = ""
    language_confidence: float = 0.0
    language_reason: str = ""
    pieces: List[Piece] = field(default_factory=list)
    first: int = 0                # index of its first token in the analysis
    last: int = -1


def normalize_word(form: str) -> str:
    form = unicodedata.normalize("NFC", form)
    for ligature, plain in _LIGATURES.items():
        form = form.replace(ligature, plain)
    return form.replace("’", "'").replace("‘", "'").replace("\xad", "").replace("‐", "-").replace("‑", "-")


class TextPreprocessingEngine:
    """``knows(word)`` tells whether a joined word exists, to mend "elabo- razione"."""

    def __init__(self, knows: Optional[Any] = None) -> None:
        self._knows = knows or (lambda word: False)

    def segments(self, text: str) -> List[Segment]:
        """The sentences, titles and list items of a text, in order."""
        out: List[Segment] = []
        start = 0
        for m in _END.finditer(text):
            if m.group().strip() and self._is_abbreviation(text, m):
                continue
            if m.group() == "\n" and not self._title_line(text, start, m.start()):
                continue
            if not m.group().strip() and text[m.end():m.end() + 1] in "•▪" and text[:m.start()].rstrip().endswith(("-", "\xad", "‐")):
                continue                                          # "ese- • gue": the word goes on after the margin
            end = m.end() if m.group().strip() else m.start()
            self._add(out, text, start, end)
            start = m.end()
        self._add(out, text, start, len(text))
        return out

    def _add(self, out: List[Segment], text: str, start: int, end: int) -> None:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start >= end:
            return
        if text[max(0, start - 3):start].strip() == "|":             # "| Titolo del libro | 19 Il motore…": the number is the page
            page = re.match(r"\d{1,4}\s+(?=[^\W\d_])", text[start:end])
            start += page.end() if page else 0
        opening, closing = _LEADING_TAGS.match(text, start, end), _TRAILING_TAGS.search(text, start, end)
        if (opening or closing) and (opening.end() if opening else start) < (closing.start() if closing else end):
            start, end = opening.end() if opening else start, closing.start() if closing else end
        kind = SENTENCE
        bullet = _BULLET.match(text, start, end)
        if bullet and bullet.end() < end:
            kind, start = LIST_ITEM, bullet.end()
        callout = _CALLOUT.match(text, start, end)
        start = callout.end() if callout else start
        body = text[start:end]
        if body.endswith("?"):
            kind = QUESTION
        elif _MARKED.match(body):
            kind = EXERCISE
        elif len(_PROGRAM.findall(body)) > 5:
            kind = CODE
        elif _OPTIONS.search(body) or body.endswith(";") and _PROSE.isdisjoint(re.findall(r"[^\W\d_]+", body.lower())) or _CODEY.search(_PAIRED_TAG.sub(r"\2", body)) and (len(body) < 400 and not body.endswith((". ", ".")) or "$ " in body):
            kind = CODE
        out.append(Segment(len(out), start, end, body, kind))

    @staticmethod
    def _title_line(text: str, start: int, end: int) -> bool:
        """A short line that ends without a sign, before a line with a capital: a title."""
        line = text[start:end].strip()
        last = line.rsplit(None, 1)[-1].lower() if line else ""
        return 0 < len(line) < 70 and line[-1] not in ",;:-(" and len(last) > 3 and line[0].isupper() | line[0].isdigit()

    @staticmethod
    def _is_abbreviation(text: str, m: "re.Match[str]") -> bool:
        if text[m.start()] != ".":
            return False
        after = text[m.end():m.end() + 3].lstrip()
        if after and (after[0].islower() or after[0] in ",;)"):
            return True
        before = re.search(r"[\w.]+$", text[max(0, m.start() - 12):m.start()])
        word = before.group().lower() if before else ""
        if len(word) == 1 and word.isalpha():
            return text[m.start() - 1].isupper() and after[:1].isupper() or after[:1].isdigit()  # "J. Kurose", "v. 3.14"
        return word in _ABBREVIATIONS and not word.isdigit()

    def pieces(self, segment: Segment) -> List[Piece]:
        """Words and signs of a segment, with offsets in the whole text."""
        text, base = segment.text, segment.start
        broken = {m.start(): m for m in _BROKEN.finditer(text)}
        out: List[Piece] = []
        position = 0
        marks = [span for m in _PAIRED_TAG.finditer(text) for span in ((m.start(), m.start(2)), (m.end(2), m.end()))]
        while position < len(text):
            m = _TOKEN.search(text, position)
            if not m:
                break
            start, end = m.span()
            mark = next((b for a, b in marks if a <= start < b), 0)
            if mark:                                              # "<b>Linux</b> è…"
                position = mark
                continue
            split = broken.get(start)
            if split:
                joined = re.sub(_HYPHEN, "", split.group())
                if self._knows(joined.lower()) or not self._knows(re.split(r"[-\xad‐]", split.group())[0].lower()):
                    out.append(Piece(split.group(), base + start, base + split.end(), normalize_word(joined)))
                    position = split.end()
                    continue
            end = self._apostrophe(text, start, end, out, base)
            if end is None:
                position = out[-1].end - base
                continue
            form = text[start:end]
            out.append(Piece(form, base + start, base + end, normalize_word(form)))
            position = end
        return out

    @staticmethod
    def _apostrophe(text: str, start: int, end: int, out: List[Piece], base: int) -> Optional[int]:
        """Where a word ends when an apostrophe follows it; ``None`` when it was split here."""
        form = text[start:end]
        if end >= len(text) or text[end] not in "'’‘" or not _LETTERS.match(form):
            return end
        following = re.match(r"[^\W\d_]+", text[end + 1:])
        if form.lower() in _ELIDED and following:
            return end + 1
        if following and following.group().lower() in _ENGLISH_CLITICS:
            tail_end = end + 1 + following.end()
            cut = end
            if following.group().lower() == "t" and form[-1:] in "nN" and len(form) > 2:
                cut = end - 1                              # don't -> do + n't
            for a, b in ((start, cut), (cut, tail_end)):
                out.append(Piece(text[a:b], base + a, base + b, normalize_word(text[a:b])))
            return None
        if following:
            return end + 1 + following.end()               # O'Brien
        if form.lower() in ("po", "mo", "e") or form[-1:] in "aeiouAEIOU" and len(form) > 2 and not text[end + 1:end + 2].strip():
            # "un po'", "perche'" and "citta'" — not the end of a quotation
            opened = text[:start].count("'") + text[:start].count("‘")
            if form.lower() in ("po", "mo", "e") or opened % 2 == 0 or text[start - 1:start] not in "'‘":
                return end + 1
        return end


def normalized_text(pieces: List[Piece]) -> str:
    """The segment with single spaces, whole words and plain apostrophes."""
    out = ""
    for piece in pieces:
        glue = not out or out.endswith("'") or piece.norm in ",.;:!?)]»”…" or out[-1:] in "([«“" or piece.norm.startswith("'") or piece.norm == "n't"
        out += ("" if glue else " ") + piece.norm
    return out
