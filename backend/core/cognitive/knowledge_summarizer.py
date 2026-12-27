"""Knowledge Summarizer + Cognitive Memory Synthesis.

Transforms raw internal memory (documents, web scraps, question/answer
artifacts) into knowledge. The summarizer never exposes raw documents,
URLs, HTML, cookie banners or internal identifiers: it extracts concepts,
builds relations, computes epistemic frequencies and consolidates only the
items that pass the epistemic thresholds.

Pipeline:
    collect experiences -> extract concepts -> build relations
    -> compute frequency -> consolidate -> detect patterns
    -> build cognitive synthesis (COSA HO IMPARATO layout)

Every summary is validated by KnowledgeSummaryValidator: if it still leaks
an internal ID, a document marker or lacks a real concept/relation/
consolidated statement, the summary is regenerated with a wider window and
softer thresholds before being returned.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.error_handling import log_silent_error
from core.relation_verbalizer import without_exercise_items

log = logging.getLogger("aeon.knowledge_summarizer")

DEFAULT_WINDOW_SECONDS = 7 * 24 * 3600.0
# Window (in evaluated asks) used for the internal-consistency measurement.
# Matches the window the learning cycle already uses for its own error trend
# (``error_history[-5:]``), so the report and the runtime agree on what
# "the last evaluated asks" means.
INTERNAL_CONSISTENCY_WINDOW = 5

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML_RE = re.compile(r"<[^>]+>|\.(?:html?|css|js)(?:\s|$)", re.IGNORECASE)
_LEGAL_RE = re.compile(
    r"©|copyright|tutti i diritti riservati|"
    r"\bp\.?\s*\.?\s*i\.?\s*v\.?\s*a\b|"
    r"\b(?:s\.?\s*\.?\s*r\.?\s*\.?\s*l|s\.?\s*\.?\s*p\.?\s*\.?\s*a)\b",
    re.IGNORECASE,
)
_COOKIE_RE = re.compile(
    r"cookie|informativa\s+(?:sulla\s+)?privacy|privacy\s+policy|"
    r"accetta\s+(?:e\s+(?:continua|chiudi)|tutto|tutti)\b",
    re.IGNORECASE,
)
_SOCIAL_RE = re.compile(
    r"instagram|telegram|youtube|facebook|@\w+", re.IGNORECASE
)
_QA_RE = re.compile(
    r"^\s*(?:q|a|user|assistant|domanda|risposta|prompt)\s*[:：]"
)
_SELFREQ_RE = re.compile(
    r"cosa hai (?:imparato|appreso|in memoria|ricordi)|"
    r"cosa (?:sai|conosci|ricordi)|concetti (?:hai )?imparati|"
    r"quali concetti|che cosa (?:hai|sai)",
    re.IGNORECASE,
)
# Question words never act as assertion subjects: "Qual è il tuo standard…"
# must not yield a relation whose source is the interrogative word itself.
# The English forms are listed too: an ingested question ("What is the possible
# cause for this error") mined as a statement produced a relation whose source
# was the interrogative fragment "What is the possible" (report 2026-12-12).
_INTERROGATIVE_OPENER_RE = re.compile(
    r"^(?:qual|quale|quali|quando|come|dove|dov'|perché|perche|"
    r"quanto|quanti|quante|chi|che|cui|cosa|"
    r"what|which|who|whom|whose|when|where|why|how)\b",
    re.IGNORECASE,
)


def _is_nonassertive_label(label: str) -> bool:
    """True when ``label`` is a question, never a concept or an endpoint.

    A question asserts nothing: an interrogative fragment ("What are", "How
    would", "Quali sono") is text mined from a question, not knowledge. The
    check is structural (the opener, or a trailing question mark), so unseen
    questions are rejected too and no word list of forbidden concepts is
    introduced.
    """
    text = _norm_ws(label or "").strip()
    if not text:
        return True
    if text.endswith("?"):
        return True
    return bool(_INTERROGATIVE_OPENER_RE.match(text))


_ID_PATTERN = re.compile(
    r"\b(?:concept|relation|experience|belief|exp|item|node|edge|thought|"
    r"hypothesis|revision|k|id)[_-][0-9a-zA-Z]{2,}\b"
)
_INTERNAL_RE = re.compile(
    r"\bnew\s+pattern(?:\s+from)?\b|"
    r"\bpattern\s+detected\b|"
    r"^\s*(?:nota interna|analisi interna|riflessione interna)\b",
    re.IGNORECASE,
)
_SITE_HEADER_RE = re.compile(
    r"^\s*[\wà-ÿ'’.,&()/-]{1,60}?(?:\.it|\.com|\.net|\.org|\.info|\.eu)"
    r"\s*[:\-–—]",
    re.IGNORECASE,
)

# Functional tokens skipped when detecting proper-noun name evidence in
# concept labels.  These appear at sentence start (→ capital) and cannot
# discriminate between a real entity name and an article/preposition.
_CORPUS_ARTICLES = frozenset({
    # Italian articles / prepositions / demonstratives
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l",
    "di", "del", "della", "dei", "delle", "degli", "da", "dal", "dalla",
    "a", "al", "allo", "alla", "agli", "alle", "in", "con", "per", "su",
    "all", "dall", "dell", "nell", "sull", "nel", "nello", "nella", "nei",
    "negli", "nelle", "sul", "sullo", "sulla", "sui", "sugli", "sulle",
    "col", "coi", "tra", "fra", "dallo", "dai", "dagli", "dalle", "ai",
    "che", "come", "e", "ed", "o",
    "questo", "questa", "questi", "queste", "quello", "quella",
    "quelli", "quelle",
    # English articles / conjunctions / prepositions
    "the", "a", "an", "of", "with", "for", "to", "by", "on", "at",
    "from", "that", "which", "who", "and", "or",
    # Days / months (appear capitalised in bibliography, not entity names)
    "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica",
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
})

# Structural markers that reveal a propositional complement (full clause
# reproduction) instead of a short nominal object in statement-parsed
# relations.  Generalised, non-blacklist: they test the grammatical SHAPE of
# the captured span, so they also reject unseen clause fragments.
_ADJUNCT_OPEN_RE = re.compile(
    r"^\s*(?:che|di|per|da|con|in|su|tra|fra|a|dove|poi|allora|invece|"
    r"quindi|perché|cioè|così)\b",
    re.IGNORECASE,
)
_CLAUSE_MARKER_RE = re.compile(
    r"\bche\b|\bcui\b|\bil quale\b|\bla quale\b|\bi quali\b|\ble quali\b|"
    r"[:;«»\"“”]|(?<![\d.])(?:18|19|20)\d{2}(?!\d)",
)

#: A real markup tag, not a comparison in sample code ("a < b … >").
_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>")
#: Index dot leaders: "Capitolo 1 ........ 12", ". . . . . 7".
# Two or more words in capitals: a heading ("METTITI ALLA PROVA").
_SHOUTED_RUN_RE = re.compile(r"\b[A-ZÀ-Ü]{2,}(?:\s+[A-ZÀ-Ü]{2,})+\b")
_DOT_LEADER_RE = re.compile(r"(?:\.\s?){4,}")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
#: Remaining text of this length is a passage, whatever a marker in it says.
_SUBSTANTIAL_BODY = 160


class _FramelessItem:
    """Read-only view of a memory item whose ``content`` has no page frame."""

    __slots__ = ("_item", "content")

    def __init__(self, item: Any, content: str) -> None:
        self._item = item
        self.content = content

    def __getattr__(self, name: str) -> Any:
        return getattr(self._item, name)


def _strip_page_frame(content: str) -> str:
    """The text of an item without the frame of the page it came from."""
    text = _URL_RE.sub(" ", content)
    text = _EMAIL_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = _DOT_LEADER_RE.sub(" ", text)
    if "|" in text:
        # Header/footer cells are short; a passage is a long cell.
        text = " ".join(cell for cell in text.split("|") if len(cell.split()) >= 8)
    return re.sub(r"\s+", " ", text).strip()


NEWS_MARKERS = (
    "ansa", "repubblica", "la stampa", "tuttosport", "mediaset",
    "giornale", "articolo", "notizie sportive", "risultati live",
    "calciomercato", "esclusiva",
)
#: Whole words: "ansa" must not match inside "Transaction".
_NEWS_RE = re.compile(r"\b(?:" + "|".join(re.escape(m) for m in NEWS_MARKERS) + r")\b",
                      re.IGNORECASE)

_PROPRIETY = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l", "d", "di",
    "del", "della", "dei", "delle", "degli", "da", "dal", "dalla", "e", "ed",
    "o", "a", "ad", "in", "con", "per", "su", "che", "come", "cosa", "se",
    "ma", "anche", "più", "non", "lunedì", "martedì", "mercoledì", "giovedì",
    "venerdì", "sabato", "domenica", "gennaio", "febbraio", "marzo", "aprile",
    "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
    "novembre", "dicembre", "copyright",
    "tra", "fra", "era", "erano", "sta", "stava", "stavano", "stato", "stata",
    "stati", "state", "tutto", "tutti", "tutte", "tutta", "questo", "questa",
    "questi", "queste", "quello", "quella", "quelli", "quelle", "oltre",
    "verso", "durante", "dopo", "prima", "ogni", "nessun", "nessuno",
    "nessuna", "molto", "molta", "molti", "molte", "poco", "poca", "pochi",
    "poche", "quindi", "allora", "perciò", "però", "ovvero", "cioè", "invece",
    "ecco", "ancora", "sempre", "già", "neanche", "nemmeno", "poi", "appena",
    "quasi", "soltanto", "insieme", "oppure", "ultimo", "ultima", "ultimi",
    "ultime", "home", "news", "cerca", "accedi", "login", "registrati",
    "categoria", "categorie",
}

_VERB_RE = re.compile(
    r"\b([A-Z][\w’'’-]+(?:\s+[A-Z][\w’'’-]+)*)\s+"
    r"(ha partecipato|ha partecipato a|ha chiesto|ha annunciato|ha firmato|"
    r"ha incontrato|ha visitato|ha vinto|ha raggiunto|ha proposto|ha aperto|"
    r"ha lanciato|ha presentato|partecipa a|partecipa|firma|guida|dirige|"
    r"sostiene|promuove|racconta|spiega)\s+"
    r"(.+?)[.!?]?\s*$",
)
_ID_VERB_RE = re.compile(
    r"^\s*((?:concept|relation|experience|belief|exp|item|node|edge|thought|"
    r"hypothesis|revision|k|id)[_-][0-9a-zA-Z]{2,})\s+"
    r"(ha partecipato|ha partecipato a|ha chiesto|ha annunciato|ha firmato|"
    r"ha incontrato|ha visitato|ha vinto|ha raggiunto|ha proposto|ha aperto|"
    r"ha lanciato|ha presentato|partecipa a|partecipa|firma|guida|dirige|"
    r"sostiene|promuove|racconta|spiega)\s+"
    r"(.+?)[.!?]?\s*$",
)
_COPULA_RE = re.compile(
    r"\b([A-Z][\w’'’-]+(?:\s+[A-Z][\w’'’-]+)*)\s+"
    r"(?:è stato|è stata|sono stati|sono state|è stata|era|è)\s+"
    r"(.+?)[.!?]?\s*$",
)
_ID_COPULA_RE = re.compile(
    r"^\s*((?:concept|relation|experience|belief|exp|item|node|edge|thought|"
    r"hypothesis|revision|k|id)[_-][0-9a-zA-Z]{2,})\s+"
    r"(?:è stato|è stata|sono stati|sono state|è stata|era|è)\s+"
    r"(.+?)[.!?]?\s*$",
)
_COMPLEMENT_RE = re.compile(
    r"^(.+?)\s+(?:del|della|dell'|dei|delle|di|degli)\s+(.+?)$",
    re.IGNORECASE,
)
_LEAD_ARTICLE_RE = re.compile(
    r"^(?:un|uno|una|il|lo|la|i|gli|le|del|della|dei|delle|degli|"
    r"al|ai|allo|alla|agli|alle|dal|dai|dall|dalla|dalle)\s+",
    re.IGNORECASE,
)

_PATTERN_BUCKETS: Dict[str, List[str]] = {
    "politica europea": ["politica", "vertice", "governo", "elezioni",
                          "presidente", "parlamento", "unione europea",
                          "commissione", "europeo", "consiglio", "meloni",
                          "schlein", "tajani", "salvini", "lega", "pd"],
    "calcio": ["calcio", "milan", "inter", "juventus", "serie a", "coppa",
               "capitano", "gol", "stadio", "partita", "baresi", "allenatore",
               "roma", "napoli", "sportmediaset", "supercoppa"],
    "cronaca": ["cronaca", "incidente", "omicidio", "furto", "tribunale",
                "polizia", "indagine", "procura", "sentenza", "reato"],
    "migrazione": ["migrazion", "ceuta", "melilla", "profughi", "rifugiati",
                   "frontiera", "sbarchi", "clandestin", "asilo", "flussi"],
    "economia": ["economia", "mercato", "inflazione", "borsa", "azienda",
                 "finanza", "banche", "debito", "crescita", "export"],
    "scienza e tecnologia": ["scienza", "tecnologia", "software", "app",
                             "internet", "intelligenza artificiale", "fisica",
                             "biologia", "ricerca", "tutorial", "android",
                             "e-mail", "web", "video"],
    "cultura": ["cultura", "arte", "libri", "film", "musica", "cinema",
                "mostra", "letteratura", "autore"],
    "sport": ["sport", "olimpiadi", "tennis", "basket", "f1", "motogp",
              "ciclismo", "atletica"],
    "attualità italiana": ["italia", "milano", "roma", "napoli", "torino",
                           "governo italiano", "parlamento italiano"],
}


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


_SENT_END_RE = re.compile(r"[.!?]\s+[A-ZÀ-Ü]")


def _cut_sentence(text: str) -> str:
    """Never let a predicate/target capture span multiple sentences."""
    m = _SENT_END_RE.search(text)
    if m:
        return text[: m.start() + 1]
    return text


def _first_sentence(text: str, max_len: int = 180) -> str:
    text = _norm_ws(text).strip(" .;:") or ""
    for sep in (". ", "? ", "! "):
        idx = text.find(sep)
        if idx != -1:
            cand = text[:idx].strip()
            if 25 <= len(cand) <= max_len:
                return cand
    if len(text) <= max_len:
        return text
    cut = text.rfind(",", 0, max_len)
    cut = cut if cut > 40 else max_len
    return text[:cut].strip(" ,;") or text[:max_len]


_HYPHEN_BREAK = re.compile(r"([a-zà-ù])- ([a-zà-ù])")
_ONE_LETTER_WORDS = frozenset({"a", "e", "è", "o", "i", "y"})


def _definition_gloss(text: str, label: str, max_len: int = 110,
                      mark_cuts: bool = True) -> str:
    """The LOCAL clause that contains ``label``, with cuts declared.

    The gloss is a window around the FIRST character offset of the label,
    widened to the surrounding sentence boundaries only when they are close:
    a label that occurs in the middle/end of a long item never borrows the
    item's opening sentence, and labels that co-occur far apart in the same
    item get distinct local glosses instead of one shared (unrelated) sentence.

    When the window misses a clause boundary, that cut is declared with an
    ellipsis: "… reliable access … Error handling enables programs" was
    published as the definition of "Error handling" (report 2026-12-12) with
    no sign that anything was missing. A fragment is never presented as a
    complete statement, and a clause that ends where the stored text itself is
    truncated is marked the same way. ``mark_cuts=False`` keeps the historical
    plain-window form for callers that only need the span.
    """
    text = _norm_ws(text) or ""
    # PDF line breaks split words with a hyphen: "transi- zione".
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    if not text or len(label) < 3:
        return ""
    pos = text.lower().find(label.lower())
    if pos == -1:
        return ""
    end = pos + len(label)
    span = max_len // 2
    left = max(0, pos - span)
    right = min(len(text), end + span)
    cut_left = left > 0
    cut_right = right < len(text)
    for sep in (". ", "? ", "! "):
        idx = text.rfind(sep, 0, pos)
        if idx != -1 and pos - (idx + len(sep)) <= span:
            left = max(left, idx + len(sep))
            cut_left = False
    for sep in (". ", "? ", "! "):
        idx = text.find(sep, end)
        if idx != -1 and (idx - end) <= span:
            right = min(right, idx)
            cut_right = False
    if right >= len(text) and text[-1] not in ".!?":
        # The stored text ends mid-sentence: the clause has no missing middle,
        # but its end is genuinely absent.
        cut_right = True
    if left > 0 and not text[left - 1].isspace():
        prev = text.rfind(" ", 0, left)
        if prev != -1:
            left = prev + 1
    if right < len(text) and not text[right].isspace():
        nxt = text.find(" ", right)
        if nxt != -1:
            right = nxt
    gloss = _norm_ws(text[left:right].strip(" .,;:?!"))
    # A lone letter left at the start is the tail of a broken word ("ù avanti"
    # from "pi ù avanti"), not a word: drop it.
    head, _, rest = gloss.partition(" ")
    if rest and len(head) == 1 and head.lower() not in _ONE_LETTER_WORDS:
        gloss = rest
    if not gloss:
        return ""
    if not mark_cuts:
        return gloss[: max_len + 20]
    prefix = "… " if cut_left else ""
    suffix = " …" if cut_right else ""
    return (prefix + gloss[: max_len + 20] + suffix).strip()


def _local_sentence(text: str, label: str, max_len: int = 110) -> str:
    """Minimal local syntagm that actually contains ``label``.

    Concept-gloss variant of ``_first_sentence``: the gloss is a window around
    the FIRST character offset of the label, widened to the surrounding
    sentence boundaries only when they are close. See ``_definition_gloss``,
    which owns the implementation and the cut markers used by definitions.
    """
    return _definition_gloss(text, label, max_len, mark_cuts=False)


def _relative_time(ts: float) -> str:
    if not ts:
        return "mai"
    delta = max(0.0, time.time() - ts)
    if delta < 60:
        return "proprio ora"
    if delta < 3600:
        return f"{int(delta // 60)} minuti fa"
    if delta < 86400:
        return f"{int(delta // 3600)} ore fa"
    if delta < 2 * 86400:
        return "ieri"
    return f"{int(delta // 86400)} giorni fa"


@dataclass
class KnowledgeSummary:
    new_concepts: List[Dict[str, Any]] = field(default_factory=list)
    new_relations: List[Dict[str, Any]] = field(default_factory=list)
    consolidated_knowledge: List[Dict[str, Any]] = field(default_factory=list)
    patterns: List[Dict[str, Any]] = field(default_factory=list)
    hypotheses: List[Dict[str, Any]] = field(default_factory=list)
    vocabulary: Dict[str, Any] = field(default_factory=dict)
    categories: List[Dict[str, Any]] = field(default_factory=list)
    evolution: Dict[str, Any] = field(default_factory=dict)
    consolidation_level: float = 0.0
    last_evolution: str = "mai"
    internal_ids_resolved: int = 0
    documents_discarded: int = 0
    id_resolutions: Dict[str, str] = field(default_factory=dict)
    confidence: float = 0.3
    covered_experiences: int = 0
    sources_distinct: int = 0
    time_window_seconds: Optional[float] = None
    valid: bool = True
    validation_issues: List[str] = field(default_factory=list)
    generated_at: float = field(default_factory=time.time)
    # Internal consistency of the recent evaluated asks, as
    # 1 - mean(error_history[-INTERNAL_CONSISTENCY_WINDOW:]) where each entry
    # is one ask. None when no ask has been evaluated yet: an absent
    # measurement, never a 0.
    internal_consistency: Optional[float] = None
    # Read-only dependency used by internal_consistency_score(). Never
    # serialized: to_dict() exposes the derived value, not the producer.
    evaluator: Any = field(default=None, repr=False, compare=False)

    def internal_consistency_score(self) -> Optional[float]:
        """Pure derivation from the persisted evaluator history.

        Returns None when there is no history — the report must not turn a
        missing measurement into a confident-looking number.
        """
        if self.evaluator is None:
            return None
        history = list(getattr(self.evaluator, "error_history", None) or [])
        if not history:
            return None
        window = history[-INTERNAL_CONSISTENCY_WINDOW:]
        return float(1.0 - np.mean(window))

    def __post_init__(self) -> None:
        if self.internal_consistency is None:
            self.internal_consistency = self.internal_consistency_score()

    def acquisition_axes(self) -> Dict[str, int]:
        """Distinct acquisition axes of the report (never a merged number).

        Maps onto the single-source-of-truth status ladder:
            signal       -> KG nodes with no acquisition evidence (structural
                            bucket of the partition, NOT a cognitive claim)
            candidate    -> candidates in CandidateKnowledgeStore
            validated    -> candidates in CandidateKnowledgeStore with state VALIDATED
            acquired     -> knowledge learned into the graph, not consolidated
            consolidated -> consolidated knowledge statements (KG-verified set)
            duplicates   -> duplicated items removed during synthesis

        No ``discarded`` key: a discard count is an EPISODIC measure, not one
        of the acquisition axes above, and publishing it under that name is
        what let it collide with a dead ``aggregate()`` axis. The datum stays
        available as ``documents_discarded`` (see ``to_dict()``) and is
        rendered only with its population declared.
        """
        # Extractor output is not authority evidence.  Without an injected
        # KnowledgeQueryService snapshot, this summary can safely report only
        # signals and KG-backed facts.  Candidate/validated counts belong to
        # CandidateKnowledgeStore and must not be inferred from concept flags.
        emergent = [c for c in self.new_concepts if c.get("is_emergent")]
        graph_concepts = [
            c for c in self.new_concepts
            if c.get("origin") == "knowledge_graph"
        ]
        verified_statements = [
            k for k in self.consolidated_knowledge if k.get("verified")
        ]
        evolution = self.evolution or {}
        return {
            "signal": sum(
                1 for c in emergent
                if c.get("origin") != "knowledge_graph"
            ),
            "candidate": 0,
            "validated": 0,
            "acquired": len(graph_concepts) + len(verified_statements),
            "consolidated": len(verified_statements),
            "duplicates": int(evolution.get("duplicates_removed", 0) or 0),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "new_concepts": self.new_concepts,
            "new_relations": self.new_relations,
            "consolidated_knowledge": self.consolidated_knowledge,
            "acquisition": self.acquisition_axes(),
            "internal_consistency": self.internal_consistency,
            "patterns": self.patterns,
            "hypotheses": self.hypotheses,
            "vocabulary": self.vocabulary,
            "categories": self.categories,
            "evolution": self.evolution,
            "consolidation_level": round(self.consolidation_level, 3),
            "last_evolution": self.last_evolution,
            "internal_ids_resolved": self.internal_ids_resolved,
            "documents_discarded": self.documents_discarded,
            "confidence": self.confidence,
            "covered_experiences": self.covered_experiences,
            "sources_distinct": self.sources_distinct,
            "valid": self.valid,
            "validation_issues": self.validation_issues,
            "generated_at": self.generated_at,
        }


class KnowledgeSummaryValidator:
    """Ensures a summary is real knowledge and never leaks raw material:
    no internal IDs, no documents, no HTML, no URLs, no newspaper titles,
    no cookie banners; at least one real concept, one relation and one
    consolidated statement are required."""

    def validate(self, summary: KnowledgeSummary) -> Tuple[float, bool, List[str]]:
        text = KnowledgeSummaryBuilder.build(summary)
        low = (text or "").lower()
        issues: List[str] = []

        if _ID_PATTERN.search(text):
            issues.append("identificatori interni rilevati")
        if _URL_RE.search(text):
            issues.append("URL rilevati")
        if _HTML_RE.search(text) or "cookie banner" in low:
            issues.append("marker HTML/cookie rilevati")
        if any(m in low for m in NEWS_MARKERS):
            issues.append("riferimento a documento/giornale rilevato")
        for stmt in summary.consolidated_knowledge:
            s = stmt.get("statement", "")
            if _URL_RE.search(s) or _HTML_RE.search(s) or _ID_PATTERN.search(s):
                issues.append("conoscenza consolidata non pulita")
                break
        if not summary.new_concepts:
            issues.append("nessun concetto reale")
        if not summary.new_relations:
            issues.append("nessuna relazione")
        if not summary.consolidated_knowledge:
            issues.append("nessuna conoscenza consolidata")

        ok = not issues
        conf = summary.confidence if ok else min(0.30, summary.confidence * 0.6)
        return round(float(np.clip(conf, 0.20, 0.95)), 3), ok, issues


class KnowledgeSummaryBuilder:
    """Renders a KnowledgeSummary into the COSA HO IMPARATO cognitive
    synthesis. Deterministic, never generates raw memory content."""

    @staticmethod
    def build(summary: KnowledgeSummary) -> str:
        lines = ["COSA HO IMPARATO", ""]
        concepts = summary.new_concepts
        relations = summary.new_relations
        knowledge = summary.consolidated_knowledge
        patterns = summary.patterns
        hypotheses = summary.hypotheses

        if not concepts and not relations and not knowledge:
            lines.append(
                "Non ho ancora abbastanza conoscenze consolidate per "
                "costruire una sintesi affidabile."
            )
            return "\n".join(lines)

        if concepts:
            lines.append("Nuovi concetti")
            for c in concepts[:8]:
                lines.append(f"• {c['label']}")
            lines.append("")

        if relations:
            lines.append("Nuove relazioni")
            for r in relations[:8]:
                lines.append(f"• {KnowledgeSummaryBuilder._render_relation(r)}")
            lines.append("")

        if knowledge:
            lines.append("Conoscenze consolidate")
            for k in knowledge[:8]:
                lines.append(f"• {k['statement']}")
            lines.append("")

        if patterns:
            lines.append("Pattern osservati")
            for p in patterns[:4]:
                label = p.get("label", "")
                count = int(p.get("count", 0))
                share = int(round(p.get("share", 0.0) * 100))
                suffix = f" · {share}% degli apprendimenti" if share else ""
                lines.append(f"• {label} ({count} occorrenze){suffix}")
            lines.append("")

        if hypotheses:
            lines.append("Ipotesi ancora aperte")
            for h in hypotheses[:3]:
                lines.append(f"• {h['content']}")
            lines.append("")

        vocab = summary.vocabulary or {}
        if vocab.get("size", 0):
            lines.append("Vocabolario arricchito")
            lines.append(f"+{vocab['size']} termini")
            examples = vocab.get("examples", [])
            if examples:
                lines.append("(" + ", ".join(examples[:6]) + ")")
            lines.append("")

        if summary.categories:
            lines.append("Nuove categorie")
            for cat in summary.categories[:4]:
                lines.append(f"• {cat['label']}")
            lines.append("")

        if summary.consolidation_level > 0:
            lines.append("Livello di consolidamento")
            lines.append(f"{int(round(summary.consolidation_level * 100))}%")
            lines.append("")

        lines.append("Ultima evoluzione")
        lines.append(summary.last_evolution)
        return "\n".join(lines)

    @staticmethod
    def build_cognitive(
        summary: KnowledgeSummary,
        state_axes: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Render the introspection answer in the canonical cognitive format:

        # COSA HO APPRESO — concetti con descrizione/categoria/confidenza,
        conoscenze consolidate, relazioni scoperte, evoluzione cognitiva e
        limiti attuali. Never leaks documents, URLs, HTML or internal IDs.

        When ``state_axes`` (from KnowledgeState/KnowledgeQueryService) is
        provided, the consolidation/validation/acquisition sections and the
        acquisition axes are rendered EXCLUSIVELY from it — never from
        SemanticMemory or KnowledgeObject.consolidation. Coherence is enforced
        (no consolidated without validated and acquired).
        """
        lines = ["# COSA HO APPRESO", ""]
        # Presentation guard (same rule as the extraction gates): a question can
        # never be shown as a concept or as a relation endpoint, even when a
        # caller hands over a summary built elsewhere (2026-12-12).
        concepts = [
            c for c in summary.new_concepts
            if not _is_nonassertive_label(c.get("label", ""))
        ]
        relations = [
            r for r in summary.new_relations
            if not _is_nonassertive_label(r.get("source", ""))
            and not (
                r.get("target")
                and _is_nonassertive_label(r.get("target", ""))
            )
        ]
        knowledge = summary.consolidated_knowledge
        hypotheses = summary.hypotheses
        evolution = summary.evolution or {}

        if state_axes is None:
            acquisition_axes = summary.acquisition_axes()
            state_axes = {}
        else:
            acquisition_axes = {
                "signal": int(state_axes.get("signal", 0)),
                "candidate": int(state_axes.get("candidate", 0)),
                "validated": int(state_axes.get("validated", 0)),
                "acquired": int(state_axes.get("acquired", 0)),
                "consolidated": int(state_axes.get("consolidated", 0)),
                "duplicates": int(state_axes.get("duplicates", 0)),
                # Edge-level reconciliation counters (derived, see
                # KnowledgeQueryService.aggregate). ``None`` when the caller's
                # axes dict predates them, so nothing is rendered.
                "consolidated_relations": (
                    None if state_axes.get("consolidated_relations") is None
                    else int(state_axes.get("consolidated_relations"))
                ),
                "validated_candidates_consolidated": (
                    None
                    if state_axes.get("validated_candidates_consolidated") is None
                    else int(state_axes.get("validated_candidates_consolidated"))
                ),
                # Validated candidates with NO materialised consolidated edge,
                # and edges whose ``validated:<id>`` rule references a
                # candidate that is no longer validated. ``None`` when the
                # caller's axes dict predates them (nothing is rendered).
                "validated_without_consolidated_relation": (
                    None
                    if state_axes.get("validated_without_consolidated_relation")
                    is None
                    else int(
                        state_axes.get("validated_without_consolidated_relation")
                    )
                ),
                "edges_referencing_nonvalidated_candidates": (
                    None
                    if state_axes.get("edges_referencing_nonvalidated_candidates")
                    is None
                    else int(
                        state_axes.get("edges_referencing_nonvalidated_candidates")
                    )
                ),
                # H1 (governed decision 2026-10-17, option A): the acquired axis
                # read by provenance CLASS. ``None`` when the caller's axes dict
                # predates them (nothing is rendered), so legacy hand-built dicts
                # keep rendering exactly as before.
                "acquired_documentary_provenance": (
                    None
                    if state_axes.get("acquired_documentary_provenance") is None
                    else int(state_axes.get("acquired_documentary_provenance"))
                ),
                "acquired_technical_provenance": (
                    None
                    if state_axes.get("acquired_technical_provenance") is None
                    else int(state_axes.get("acquired_technical_provenance"))
                ),
                "consolidated_documentary_provenance": (
                    None
                    if state_axes.get("consolidated_documentary_provenance") is None
                    else int(state_axes.get("consolidated_documentary_provenance"))
                ),
                "consolidated_technical_provenance": (
                    None
                    if state_axes.get("consolidated_technical_provenance") is None
                    else int(state_axes.get("consolidated_technical_provenance"))
                ),
                "acquired_technical_producers": (
                    None
                    if state_axes.get("acquired_technical_producers") is None
                    else [
                        str(p)
                        for p in (state_axes.get("acquired_technical_producers") or [])
                    ]
                ),
        }

        # Authoritative gate (P0 read-path fix): the acquisition state resolved
        # by KnowledgeQueryService.aggregate() is authoritative and its counts
        # are what render knowledge — even when the episodic-memory summary
        # (concepts/relations/knowledge) is structurally empty. Labels are
        # presentation-only and can never gate a render: by the aggregate()
        # invariant labels[X] ⊆ counts[X], so a render driven by labels alone
        # would signal fabricated knowledge.
        state_has_knowledge = any(
            acquisition_axes.get(axis, 0) > 0
            for axis in ("signal", "candidate", "validated", "acquired", "consolidated")
        )
        labels_dict = state_axes.get("labels") or {}
        if labels_dict and not state_has_knowledge:
            log.warning(
                "StateAxesIncoherent",
                extra={
                    "axes": acquisition_axes,
                    "labels_axis_sizes": {k: len(v) for k, v in labels_dict.items()},
                },
            )

        if (
            not concepts and not relations and not knowledge
            and not state_has_knowledge
        ):
            lines.append(
                "Non ho ancora abbastanza conoscenze consolidate per "
                "costruire una sintesi affidabile."
            )
            lines.append("")
            lines.append("## Limiti attuali")
            lines.append("")
            lines.append("• Nessuna conoscenza ancora consolidata.")
            return "\n".join(lines)

        # Split concepts and knowledge onto the sanctioned acquisition axes.
        # A concept is a semantic signal unless it already lives in the
        # Knowledge Graph; an item is "consolidata" only if it passed the
        # validation pipeline (verified). Memory/ingest-derived knowledge that
        # is not verified is never labelled as consolidated.
        # State-driven labels take precedence (single source of truth);
        # otherwise fall back to concept/knowledge derivation for callers that
        # do not resolve the KnowledgeState (e.g. pure standalone rendering).
        signal_labels: List[str] = (
            list(state_axes.get("labels", {}).get("signal", []))
            if state_axes else []
        )
        candidate_labels: List[str] = (
            list(state_axes.get("labels", {}).get("candidate", []))
            if state_axes else []
        )
        validated_labels: List[str] = (
            list(state_axes.get("labels", {}).get("validated", []))
            if state_axes else []
        )
        acquired_labels: List[str] = (
            list(state_axes.get("labels", {}).get("acquired", []))
            if state_axes else []
        )
        consolidated_labels: List[str] = (
            list(state_axes.get("labels", {}).get("consolidated", []))
            if state_axes else []
        )

        if not state_axes:
            signal_labels = [
                c["label"] for c in concepts
                if c.get("origin") != "knowledge_graph" and c.get("is_emergent")
            ]
            validated_labels = [
                c["label"] for c in concepts
                if c.get("origin") != "knowledge_graph" and not c.get("is_emergent")
            ]
            acquired_labels = [
                c["label"] for c in concepts
                if c.get("origin") == "knowledge_graph"
            ]
            consolidated_labels = [
                k["statement"] for k in knowledge if k.get("verified")
            ]
            candidate_labels = [
                k["statement"] for k in knowledge if not k.get("verified")
            ]

        # Coherence guard (mirrors KnowledgeQueryService.aggregate): never
        # display consolidated without validation and acquisition backing.
        if not validated_labels or not acquired_labels:
            consolidated_labels = []

        # When the authoritative state snapshot is present, extractor concepts
        # are observations only. Keep the historical heading prefix for API
        # compatibility, but make the epistemic status explicit to consumers.
        if concepts:
            concept_heading = (
                "## Nuovi concetti osservati (non validati)"
                if state_axes
                else "## Nuovi concetti"
            )
            lines.append(concept_heading)
            lines.append("")
            for c in concepts[:8]:
                lines.append(f"Concetto: {c['label']}")
                if c.get("definition"):
                    lines.append(f"Descrizione: {c['definition']}")
                if c.get("category"):
                    lines.append(f"Categoria: {c['category']}")
                lines.append(
                    f"Confidenza: {int(round(float(c.get('confidence', 0.0)) * 100))}%"
                )
                lines.append("")

        # Terminology-correct separation of the acquisition axes. Each list is
        # a bounded SAMPLE (first 8) of its authoritative axis count: when the
        # axis total exceeds the sample, the heading declares "mostrate N di T"
        # so a truncated list can never read as incompatible with the count.
        def _axis_section(title: str, labels: List[str], total: int,
                          population: str = "") -> None:
            if not labels:
                return
            # One line per distinct label: three candidates about the same
            # subject are one subject in the sample, not three equal lines.
            seen: set = set()
            distinct: List[str] = []
            for label in labels:
                key = str(label).strip().casefold()
                if key and key not in seen:
                    seen.add(key)
                    distinct.append(label)
            shown = distinct[:8]
            # The population qualifier names the axis store, so a title such as
            # "Conoscenze validate" can never be read as the validated nodes of
            # the KG when it is in fact the validated CANDIDATES of the
            # CandidateStore. It sits between the title and the sample-size
            # suffix, and the title prefix stays byte-compatible for consumers.
            qualifier = f" — {population}" if population else ""
            if total and total > len(shown):
                size = f"mostrate {len(shown)} di {total}"
            elif total:
                size = f"{total}"
            else:
                size = ""
            head = f"## {title}{qualifier}" + (f" ({size})" if size else "")
            lines.append(head)
            lines.append("")
            for label in shown:
                lines.append(f"• {label}")
            lines.append("")

        # The `signal` axis is a STRUCTURAL bucket of the KG partition: nodes
        # with no acquisition evidence (no `sources`, no `access_count`, no
        # `evidence_ids`, no fact-level source, not `verified`). It is NOT a
        # claim that they are "semantic signals" in a cognitive sense, so the
        # heading names the population, not an interpretation of it.
        _axis_section("Nodi KG senza evidenza di acquisizione", signal_labels,
                      acquisition_axes.get("signal", 0))
        # A validated candidate IS a candidate, so the total in the heading
        # stays the whole population (validated included); the SAMPLE, however,
        # must not repeat the subjects already listed under "Conoscenze
        # validate". Both lists used to take the same head of the store, so the
        # two sections rendered byte-identical subjects (report 2026-12-12).
        _validated_keys = {
            str(label).strip().casefold() for label in validated_labels
        }
        _candidate_sample = [
            label for label in candidate_labels
            if str(label).strip().casefold() not in _validated_keys
        ] if _validated_keys else list(candidate_labels)
        _candidate_population = (
            "candidati del CandidateStore, elencati per soggetto distinto"
        )
        if _candidate_sample != list(candidate_labels):
            _candidate_population += (
                "; i soggetti già validati sono nella sezione «Conoscenze "
                "validate»"
            )
        _axis_section("Candidati estratti", _candidate_sample or candidate_labels,
                      acquisition_axes.get("candidate", 0),
                      population=_candidate_population)
        _axis_section("Conoscenze validate", validated_labels,
                      acquisition_axes.get("validated", 0),
                      population="candidati del CandidateStore, non nodi del KG; "
                                 "elencati per soggetto distinto")
        _axis_section("Conoscenze acquisite", acquired_labels,
                      acquisition_axes.get("acquired", 0),
                      population="nodi KG con provenienza tecnica del produttore, "
                                 "non un'acquisizione documentale")
        # Only KG-verified knowledge is consolidated; rendered only when the
        # state actually backs it (coherence guard above).
        _axis_section("Conoscenze consolidate", consolidated_labels,
                      acquisition_axes.get("consolidated", 0),
                      population="nodi KG con verified=True")

        if relations:
            lines.append("## Nuove relazioni scoperte")
            lines.append("")
            for r in relations[:8]:
                lines.append(
                    f"Relazione: {KnowledgeSummaryBuilder._render_relation(r)}"
                )
            lines.append("")

        # Every axis below is a SNAPSHOT of the current authoritative state
        # (KG nodes / CandidateStore), never a per-report delta: the two
        # populations are declared per line so the numbers can never be read
        # as a single ladder that must reconcile arithmetically.
        lines.append("## Assi di acquisizione (istantanea corrente, non un delta)")
        lines.append("")
        # A — The `signal` bucket counts nodes with no RECORDED acquisition
        # evidence (no `sources`, no `access_count`, no `evidence_ids`, no
        # fact-level source, not `verified`). It is NOT a count of knowledge
        # that was never encountered: a node can sit in the graph while failing
        # the recorded-acquisition criterion, so the missing evidence is named
        # rather than the count left to imply "mai incontrata".
        # It is also NOT a claim that no source was ever recorded: an admitted
        # node may carry an admission stamp (`source`, e.g. `file:<origin>`)
        # while having recorded no EVIDENCE (`sources`/access/`evidence_ids`).
        # Naming the criterion (evidence) keeps the admission stamp from being
        # read as a source that the count denies.
        lines.append(
            f"• Nodi KG senza evidenza di acquisizione: "
            f"{acquisition_axes['signal']} "
            "(nessuna evidenza registrata: niente sources, accessi o "
            "evidence_ids; lo stamp di ammissione del nodo (es. file:origine), "
            "quando presente, NON è evidenza; la presenza nel grafo non implica "
            "che la conoscenza non sia stata incontrata)"
        )
        lines.append(
            f"• Candidati: {acquisition_axes['candidate']} "
            "(CandidateStore, popolazione totale)"
        )
        if state_axes:
            lines.append(
                f"• In attesa di validazione: "
                f"{int(state_axes.get('pending', 0))} (candidati)"
            )
            lines.append(f"• Rifiutati: {int(state_axes.get('rejected', 0))} (candidati)")
            lines.append(
                f"• In conflitto: {int(state_axes.get('conflicting', 0))} (candidati)"
            )
            # The line above is the LIFECYCLE population (state partition). A
            # persisted conflict verdict is historical: the certified detector
            # decides whether it still holds. Without this disclosure a stale
            # pre-R6/R7 verdict would be read as a current conflict.
            superseded_conflicts = int(
                state_axes.get('conflicting_superseded', 0) or 0
            )
            if superseded_conflicts > 0:
                lines.append(
                    f"• di cui con verdetto storico superato: {superseded_conflicts} "
                    "(registrati prima della semantica R6/R7: il detector "
                    "certificato non li riproduce, quindi non contano come "
                    "conflitto nella risposta)"
                )
        lines.append(f"• Validati: {acquisition_axes['validated']} (candidati)")
        # B — "Acquired" = KG nodes carrying a RECORDED provenance stamp. In
        # this graph the nine nodes are technical fragments stamped by the
        # producer (``concept_learning_engine``), with no documentary source:
        # the stamp is provenance, not proof of a documented acquisition.
        lines.append(
            f"• Acquisiti: {acquisition_axes['acquired']} "
            "(nodi KG con provenienza registrata dal produttore: provenienza "
            "tecnica, non un'acquisizione documentale)"
        )
        # B2 — H1 disclosure (governed decision 2026-10-17, option A). The
        # acquired axis above is now READ by provenance CLASS instead of being
        # left to inference: a documentary source carries an explicit
        # ``<class>:<origin>`` prefix (``file:``/``web:``/…, see
        # ``knowledge_query_service.DOCUMENTARY_SOURCE_CLASSES``), while a bare
        # identifier with no colon is the name of an internal producer. These
        # are DERIVED readings, never a new bucket: documentary + technical ==
        # acquired by construction. The line renders only when the caller's axes
        # carry the counters (a legacy hand-built dict renders nothing), and only
        # when there is an acquired node to split (a bare "0 of 0" is noise).
        if (
            acquisition_axes.get("acquired_documentary_provenance") is not None
            and acquisition_axes.get("acquired", 0) > 0
        ):
            _n_doc = acquisition_axes["acquired_documentary_provenance"]
            _n_tec = acquisition_axes.get("acquired_technical_provenance")
            _suffix = ""
            if _n_tec is not None:
                _suffix += f"; provenienza solo tecnica: {_n_tec}"
            _producers = acquisition_axes.get("acquired_technical_producers") or []
            if _producers:
                _suffix += f" [produttori: {', '.join(_producers)}]"
            lines.append(
                f"• di cui da fonte documentale: {_n_doc}{_suffix} "
                "(fonte documentale = sorgente con classe esplicita "
                "file:/web:/document:, non un identificatore nudo di produttore)"
            )
        # C — The consolidated axis counts NODES with ``verified=True``, a
        # different population from the consolidated RELATIONS (KG edges, see
        # below). The count must not be read as the whole set of consolidated
        # knowledge of the system, and no historical node is re-marked.
        lines.append(
            f"• Consolidati: {acquisition_axes['consolidated']} "
            "(nodi KG con verified=True: non è l'insieme delle relazioni "
            "consolidate)"
        )
        # A node with documentary evidence is verified on consolidation and
        # never sits in "Acquisiti", so the documentary reading must also be
        # given here, or the report reads as "0 documentary acquisitions".
        if (
            acquisition_axes.get("consolidated_documentary_provenance") is not None
            and acquisition_axes.get("consolidated", 0) > 0
        ):
            _c_doc = acquisition_axes["consolidated_documentary_provenance"]
            _c_tec = acquisition_axes.get("consolidated_technical_provenance")
            lines.append(
                f"• tra i consolidati, da fonte documentale: {_c_doc}"
                + (f"; provenienza solo tecnica: {_c_tec}" if _c_tec is not None else "")
                + " (nodi consolidati: un nodo con evidenza documentale diventa "
                "consolidato e non passa da «Acquisiti»)"
            )
        # D — Consolidated RELATIONS (edge-level outcome). Consolidation writes
        # each KG edge with a ``validated:<candidate_id>`` rule; this counter
        # exposes that linkage so the statement axis ("Validati", CandidateStore)
        # and the node axes ("Acquisiti"/"Consolidati", KG nodes) are reconcilable
        # rather than contradictory. The validated candidates WITHOUT a
        # materialised edge and the edges whose rule references a candidate that
        # is no longer validated are kept on their own clauses: three different
        # populations that must never be summed (3 nodes + 189 edges is not a
        # quantity). Rendered only when the caller's axes carry the derived
        # counter (older hand-built dicts omit it -> no line).
        if acquisition_axes.get("consolidated_relations") is not None:
            _n_rel = acquisition_axes["consolidated_relations"]
            _pop = (
                "archi KG con evidenza di validazione, non nodi; regola "
                "validated:<candidate_id>; non si sommano ai nodi consolidati"
            )
            _n_cnd = acquisition_axes.get("validated_candidates_consolidated")
            _line = f"• Relazioni consolidate: {_n_rel} ({_pop})"
            if _n_cnd is not None:
                _line += (
                    f"; validati con relazione consolidata: {_n_cnd} "
                    "(candidati)"
                )
            _n_without = acquisition_axes.get(
                "validated_without_consolidated_relation"
            )
            if _n_without is not None:
                _line += (
                    f"; validati senza relazione materializzata: {_n_without} "
                    "(candidati)"
                )
            _n_orphan = acquisition_axes.get(
                "edges_referencing_nonvalidated_candidates"
            )
            if _n_orphan is not None:
                _line += (
                    f"; archi con candidato non più validato: {_n_orphan} "
                    "(archi)"
                )
            lines.append(_line)
            # RC-8 / FASE E — P5: the validated DECLARATION/RELATION gap is not
            # left as a bare subtraction. The census proves WHY no relation was
            # materialised (which endpoint is not a node), so the reason is
            # published instead of left to the reader to guess.
            _link = ((state_axes or {}).get("evidence") or {}).get("linkage") or {}
            _by_reason = (
                _link.get("validated_without_consolidated_relation_by_reason")
                or {}
            )
            if _by_reason:
                _subj = int(_by_reason.get("subject_not_in_graph", 0) or 0)
                _obj = int(_by_reason.get("object_not_in_graph", 0) or 0)
                _end = int(
                    _by_reason.get(
                        "endpoints_present_edge_not_materialised", 0
                    ) or 0
                )
                lines.append(
                    "  - di cui senza relazione materializzata perché: soggetto "
                    f"non nel grafo {_subj}, oggetto non nel grafo {_obj}, "
                    f"estremi presenti e arco non creato {_end} (candidati; una "
                    "relazione si materializza solo se ENTRAMBI gli estremi "
                    "esistono come nodi)"
                )
        # Two different populations, two different names: `duplicates` counts
        # CandidateStore candidates reinforced from >1 source, while
        # `evolution['duplicates_removed']` counts episodic-memory items
        # removed by the content-dedupe in _duplicates_count. Presenting both
        # under the word "duplicate" made the same number look like the same
        # measurement.
        lines.append(
            f"• Duplicati fra candidati (CandidateStore): "
            f"{acquisition_axes['duplicates']}"
        )
        # RC-8 / FASE E — D9: a duplicate is a RE-OBSERVATION, not corroboration.
        # `source_hits > 1` counts re-observations of one source; independent
        # agreement is `independent_sources > 1`. The two classes are disjoint
        # and are never summed into one "duplicates = quality" signal.
        _dups = ((state_axes or {}).get("evidence") or {}).get("duplicates") or {}
        if _dups.get("total") is not None:
            _rep = int(_dups.get("repeated_same_source", 0) or 0)
            _cor = int(_dups.get("corroborated_multiple_sources", 0) or 0)
            _mx = int(_dups.get("max_source_hits", 0) or 0)
            lines.append(
                "  - un duplicato è una RI-OSSERVAZIONE, non una conferma "
                f"(stessa fonte: {_rep}; fonti indipendenti: {_cor}; "
                f"source_hits massimo: {_mx})"
            )
        lines.append("")

        # ── RC-8 / FASE 2 — EVIDENCE CENSUS ──────────────────────────────────
        # Every number below comes from ``aggregate()["evidence"]``, produced by
        # ``core.evidence_census`` — the ONLY classifier of evidence in the
        # system. This block only FORMATS it: no count is recomputed here, so
        # the panel cannot drift from the report/API again (the divergence that
        # opened RC-8: "Relazioni consolidate: 189" next to a producer audit
        # saying 153 of those edges were backed by generated prose).
        evidence = (state_axes or {}).get("evidence") or {}
        kg_ev = evidence.get("kg") or {}
        if kg_ev:
            def _pct(num: int, den: int) -> str:
                return "n/d" if den <= 0 else f"{100.0 * num / den:.1f}%"

            by_class = kg_ev.get("edges_by_class") or {}
            by_level = kg_ev.get("nodes_by_level") or {}
            edges_total = int(kg_ev.get("edges", 0))
            edges_consolidated = int(kg_ev.get("edges_consolidated", 0))
            nodes_total = int(kg_ev.get("nodes", 0))
            nodes_with_real = int(kg_ev.get("nodes_with_real_evidence", 0))
            n_extracted = int(by_class.get("extracted", 0))
            n_generated = int(by_class.get("generated", 0))
            n_absent = int(by_class.get("absent", 0))
            n_no_rule = int(by_class.get("no_rule", 0))

            lines.append(
                "## Qualità dell'evidenza (censimento read-only; archi e nodi "
                "sono livelli distinti, non si sommano)"
            )
            lines.append("")
            lines.append(
                f"• Archi nel KG: {edges_total}, classificati per l'evidenza "
                "registrata sull'arco:"
            )
            lines.append(
                f"  – con descrizione generata dal sistema (template "
                f"DescriptionGenerator): {n_generated} (archi) — non "
                "ammissibili come conoscenza validata"
            )
            _verification = evidence.get("verification") or {}
            _source_available = bool(
                _verification.get("source_comparison_available")
            )
            lines.append(
                f"  – senza traccia di descrizione generata: {n_extracted} "
                "(archi) — classificazione per ASSENZA di template; "
                + (
                    "la prova positiva è pubblicata nella riga di verifica "
                    "contro la fonte qui sotto"
                    if _source_available
                    else "il testo sorgente non è disponibile per queste "
                         "origini, quindi NON è una prova di estrazione"
                )
            )
            lines.append(
                f"  – senza alcuna evidenza registrata: {n_absent} (archi)"
            )
            lines.append(
                f"  – senza regola validated:<candidato>: {n_no_rule} (archi) "
                "— non sono relazioni consolidate"
            )
            lines.append(
                f"• Nodi KG per livello di evidenza (sommano ai nodi, "
                f"{nodes_total}):"
            )
            lines.append(
                f"  – con evidenza propria sul nodo: "
                f"{int(by_level.get('own', 0))}"
            )
            lines.append(
                f"  – con evidenza solo tramite archi senza template "
                f"generato: {int(by_level.get('via_extracted_edge', 0))} "
                "(non propagata al nodo)"
            )
            lines.append(
                f"  – con evidenza solo tramite archi con descrizione "
                f"generata: {int(by_level.get('via_generated_edge', 0))}"
            )
            lines.append(
                f"  – senza alcuna evidenza (né propria né da archi): "
                f"{int(by_level.get('none', 0))}"
            )
            # D — ADMISSION ≠ ACQUISITION. A producer stamps ``GraphNode.source``
            # when it admits a node; that stamp is NOT evidence. Reporting only
            # the acquired bucket made the same producer look like it had
            # contributed 9 nodes while an audit counted 29 stamped by it: both
            # numbers were true and nothing explained the difference. Both
            # populations are therefore printed for every producer, with the
            # residue named — it is the ``signal`` population, not a loss.
            producers = (evidence.get("producers") or {})
            producer_rows = producers.get("by_producer") or []
            if producer_rows:
                lines.append(
                    "• Nodi per producer di AMMISSIONE (GraphNode.source è "
                    "metadato di ammissione, NON evidenza; ammessi ≥ con "
                    "evidenza registrata per costruzione):"
                )
                for row in producer_rows:
                    name = row.get("producer") or "(senza stamp)"
                    admitted = int(row.get("nodes_admitted", 0))
                    with_prov = int(row.get("nodes_with_recorded_provenance", 0))
                    without_prov = int(
                        row.get("nodes_admitted_without_recorded_provenance", 0)
                    )
                    lines.append(
                        f"  – {name}: {admitted} ammessi, di cui "
                        f"{with_prov} con evidenza registrata (acquisiti) e "
                        f"{without_prov} senza alcuna evidenza registrata "
                        "(restano nell'asse signal)"
                    )
                lines.append(
                    "  l'ammissione non è acquisizione: un producer può "
                    "ammettere nodi che non portano alcuna prova"
                )
            # D11 — the yield metric had the wrong shape upstream (a numerator
            # of validated candidates over a denominator of extracted
            # relations, reaching 133%/167%). Here the numerator is a SUBSET of
            # the denominator by construction, so the rate can never exceed 1.
            lines.append(
                f"• Copertura dell'evidenza sulle relazioni consolidate: "
                f"{n_extracted}/{edges_consolidated} = "
                f"{_pct(n_extracted, edges_consolidated)} (archi senza "
                "descrizione generata / archi con regola validated; il "
                "numeratore è un sottoinsieme del denominatore)"
            )
            lines.append(
                f"• Copertura dell'evidenza sui nodi: {nodes_with_real}/"
                f"{nodes_total} = {_pct(nodes_with_real, nodes_total)} "
                "(evidenza propria o da arco senza template / nodi del KG)"
            )
            verification = evidence.get("verification") or {}
            if _source_available:
                # FASE B — POSITIVE verification. Every number below is a
                # subset of the edges actually checked against retained text;
                # an edge with no retained text is never counted as verified
                # and never counted as false.
                lines.append(
                    "• Verifica positiva contro la fonte: "
                    f"{int(verification.get('edges_verified_against_source', 0) or 0)} "
                    "archi con evidenza presente nel testo conservato "
                    f"(di cui {int(verification.get('edges_verified_exact', 0) or 0)} "
                    "esatti e "
                    f"{int(verification.get('edges_verified_normalized', 0) or 0)} "
                    "dopo la normalizzazione dichiarata: spazi collassati, "
                    "maiuscole ignorate), su "
                    f"{int(verification.get('edges_checked_against_source', 0) or 0)} "
                    "archi confrontati e "
                    f"{int(verification.get('retained_sources', 0) or 0)} "
                    "origin(i) con testo conservato"
                )
                lines.append(
                    "• Archi senza template e NON verificabili (nessun testo "
                    "conservato per la loro origine): "
                    f"{int(verification.get('extracted_unverifiable', 0) or 0)} "
                    "(archi) — non significa che l'evidenza sia falsa, né che "
                    "sia stata estratta"
                )
                lines.append(
                    "• Prosa generata trovata nel testo conservato: "
                    f"{int(verification.get('generated_found_in_source', 0) or 0)} "
                    "(archi) — deve essere 0; confrontati "
                    f"{int(verification.get('generated_checked', 0) or 0)} "
                    "archi classificati come generati"
                )
            elif verification.get("source_comparison_available") is False:
                lines.append(
                    "• Verifica contro la fonte: non disponibile sul corpus "
                    "persistito (il testo sorgente non è conservato); la classe "
                    "\"senza template\" non equivale a \"estratto verificato\""
                )
            lines.append("")

        # This section measures the EPISODIC window processed by this run, not
        # a growth delta of the Knowledge Graph. The acquisition axes above are
        # the graph snapshot; an earlier wording ("Concetti aggiunti" /
        # "Relazioni create") let a per-run episodic 0 look like a
        # contradiction of the graph's "Acquisiti" snapshot. The population is
        # now named in the heading and per line.
        # F — These values come from EvolutionaryMemory's CURRENT window (its
        # ``ephemeral`` + ``consolidated`` stores), NOT from all of AEON's
        # episodic memory: an all-zero window must not read as "the whole
        # episodic memory is empty". The store is therefore named explicitly.
        lines.append(
            "## Evoluzione cognitiva (Memoria evolutiva — EvolutionaryMemory: "
            "finestra episodica corrente, non delta del grafo)"
        )
        lines.append("")
        lines.append(
            "Concetti osservati nella finestra episodica corrente di "
            "EvolutionaryMemory: "
            f"{evolution.get('new_concepts', len(concepts))}"
        )
        lines.append(
            "Relazioni osservate nella finestra episodica corrente di "
            "EvolutionaryMemory: "
            f"{evolution.get('relations_created', len(relations))}"
        )
        # G — A CENSUS of the distinct node types (``node_type``) present in the
        # graph, NOT an evolutionary delta: it is constant for a graph that
        # never grew, so calling it "sviluppate" claimed development that had
        # not happened. ``summary.categories`` is a bounded sample (top 4 by
        # count); the breakdown (e.g. ``concept=257``) makes the unit explicit
        # and explains a count of 1: every node shares the same node_type.
        _cat_breakdown = ", ".join(
            f"{c.get('label', '?')}={c.get('count', 0)}"
            for c in (summary.categories or [])
        )
        lines.append(
            "Categorie presenti nel grafo (census dei tipi di nodo per "
            "node_type, fino a 4 mostrati, non un delta): "
            f"{len(summary.categories)}"
            + (f" [tipi: {_cat_breakdown}]" if _cat_breakdown else "")
        )
        consolidation_level = (
            float(state_axes.get("consolidation_level", 0.0))
            if state_axes else summary.consolidation_level
        )
        # RATE: consolidated / (acquired + consolidated) over the KG snapshot.
        # The `Livello consolidamento: X%` prefix is kept byte-compatible for
        # consumers; the formula is declared after it. E — The denominator is
        # made explicit: it is NODES (including the technical-provenance
        # "acquired" nodes), so the rate is NOT the share of consolidated
        # relations. The denominator is deliberately NOT changed.
        lines.append(
            f"Livello consolidamento: {int(round(consolidation_level * 100))}% "
            "[tasso = consolidati / (acquisiti + consolidati) sui NODI del KG; "
            "il denominatore include nodi con provenienza tecnica e non è la "
            "quota di relazioni consolidate]"
        )
        lines.append("")

        lines.append("## Limiti attuali")
        lines.append("")
        # The two episodic measures below are computed on the EvolutionaryMemory
        # window. With an empty window their 0 is vacuous (nothing was there to
        # judge), so the line says so instead of presenting a measured zero.
        _window_empty = (int(summary.documents_discarded or 0)
                         + int(summary.covered_experiences or 0)) == 0
        _vacuous = " (finestra vuota: nessun elemento da valutare)" if _window_empty else ""
        # `incomplete_concepts` counts extractor output below 0.5 confidence on
        # episodic memory — it never inspected consolidation, so the old label
        # "non ancora consolidati" claimed a metric it did not compute. The
        # producer is kept; the label now names its real population.
        lines.append(
            "• Concetti estratti a bassa confidenza (<50%, memoria episodica): "
            f"{evolution.get('incomplete_concepts', 0)}{_vacuous}"
        )
        if evolution.get("emergent_concepts"):
            lines.append(
                "• Concetti emergenti (nomi visti nei passaggi della memoria "
                "episodica, non ancora nel grafo): "
                f"{evolution.get('emergent_concepts', 0)}"
            )
        # `hypotheses_open` reads the INTERNAL THOUGHT ENGINE's unresolved
        # thoughts, not the KG: a node literally named "Ipotesi" in the graph is
        # a different population, so the store is named here to prevent the two
        # from being compared as if they were the same axis.
        lines.append(
            "• Ipotesi aperte (pensieri interni non risolti "
            f"dell'InternalThoughtEngine): {evolution.get('hypotheses_open', 0)}"
        )
        lines.append(
            "• Duplicati in memoria episodica (dedupe dei contenuti): "
            f"{evolution.get('duplicates_removed', 0)}{_vacuous}"
        )
        # The episodic discard measurement, gated on its own population.
        # `documents_discarded` counts items `_split_artifacts()` separated as
        # noise; the denominator is the whole episodic population it was drawn
        # from (discarded + kept). Rendering the numerator alone would present
        # an absent population as a measured "0 discarded" — the same vacuous
        # zero that `incomplete_concepts` used to produce — so the line appears
        # only when there was raw material to classify, and it names the
        # population so it can never be read as a ladder axis.
        episodic_population = (
            int(summary.documents_discarded or 0)
            + int(summary.covered_experiences or 0)
        )
        if episodic_population > 0:
            lines.append(
                "• Scartati come rumore dalla memoria episodica "
                f"({int(summary.documents_discarded or 0)} "
                f"su {episodic_population} esperienze nella finestra): "
                f"{int(summary.documents_discarded or 0)}"
            )
        # Measurement, not hypothesis: derived from the persisted evaluator
        # history. Rendered on its own axis and only when a measurement
        # exists — an absent history is not a 0. The value is a length/
        # confidence HEURISTIC per answer (see ErrorEvaluator), averaged over
        # the last window; the label says so instead of implying a validated
        # semantic-coherence score. D7 — it is explicitly NOT the epistemic
        # judgment: that one is the evidence census above ("Copertura
        # dell'evidenza"), which depends on recorded evidence and provenance
        # and never on answer length.
        if summary.internal_consistency is not None:
            lines.append(
                "• Punteggio euristico della risposta (basato su lunghezza e "
                "confidenza; NON è un giudizio sull'evidenza — quello è la "
                "Copertura dell'evidenza; ultime "
                f"{INTERNAL_CONSISTENCY_WINDOW} risposte valutate): "
                f"{int(round(float(summary.internal_consistency) * 100))}%"
            )
        if hypotheses:
            for h in hypotheses[:2]:
                lines.append(f"• Ipotesi: {h['content']}")
        return "\n".join(lines)

    @staticmethod
    def _render_relation(r: Dict[str, Any]) -> str:
        source = r.get("source", "")
        relation = r.get("relation", "")
        target = r.get("target", "")
        if target and target.lower() not in relation.lower():
            return f"{source} → {relation} → {target}"
        return f"{source} → {relation}"


class KnowledgeSummarizer:
    """Transforms internal memory into a cognitive knowledge summary."""

    def __init__(
        self,
        memory: Any = None,
        concept_formation: Any = None,
        memory_of_change: Any = None,
        thought_engine: Any = None,
        knowledge_graph: Any = None,
        engine: Any = None,
        language_cognition: Any = None,
        embed_fn: Optional[Callable[[str], np.ndarray]] = None,
        evaluator: Any = None,
        time_window_seconds: float = DEFAULT_WINDOW_SECONDS,
        max_concepts: int = 12,
        max_relations: int = 10,
        max_knowledge: int = 8,
    ):
        self.memory = memory
        self.concept_formation = concept_formation
        self.memory_of_change = memory_of_change
        self.thought_engine = thought_engine
        self.knowledge_graph = knowledge_graph
        self.engine = engine
        self.language_cognition = language_cognition
        self.embed_fn = embed_fn
        self.evaluator = evaluator
        self.time_window_seconds = time_window_seconds
        self.max_concepts = max_concepts
        self.max_relations = max_relations
        self.max_knowledge = max_knowledge
        self.validator = KnowledgeSummaryValidator()
        self._internal_id_stripped = 0

    # ── public API ────────────────────────────────────────────────

    def summarize(self, time_window_seconds: Optional[float] = None) -> KnowledgeSummary:
        windows: List[Optional[float]] = [
            time_window_seconds or self.time_window_seconds,
            (time_window_seconds or self.time_window_seconds) * 4,
            None,
        ]
        for window in windows:
            ks = self._build(window, relax=False)
            conf, ok, issues = self.validator.validate(ks)
            ks.confidence = conf
            ks.valid = ok
            ks.validation_issues = issues
            if ok:
                self._log_events(ks)
                return ks
        ks = self._build(None, relax=True)
        conf, ok, issues = self.validator.validate(ks)
        ks.confidence = conf
        ks.valid = ok
        ks.validation_issues = issues
        self._log_events(ks)
        return ks

    # ── pipeline ──────────────────────────────────────────────────

    def _build(self, window: Optional[float], relax: bool) -> KnowledgeSummary:
        started = time.time()
        self._internal_id_stripped = 0
        items = self._collect_experiences(window)
        artifacts, usable = self._split_artifacts(items)
        concepts = self._extract_concepts(usable, relax, all_items=items)
        relations = self._extract_relations(usable, concepts, relax)
        knowledge = self._consolidate_knowledge(usable, relations, relax)
        self._enrich_concepts(concepts, usable)
        # A concept mined from the episodic window exists only if at least one
        # declarative clause states it. A label found exclusively in running
        # headers/indexes ("Guided Exercises 1", "Weight 2 Key knowledge
        # areas", "Complementi di PHP") passed extraction but no gloss: it was
        # published as an observed concept with no description (report
        # 2026-12-12). Those are page framing, not knowledge, so they are not
        # presented. Formed/KG concepts keep their own provenance and are not
        # subject to this test.
        concepts = [
            c for c in concepts
            if c.get("definition") or c.get("origin") != "experience"
        ]
        patterns = self._detect_patterns(concepts, knowledge)
        categories = self._categories(concepts)
        vocab = self._vocabulary()
        hypotheses = self._hypotheses()
        evolution = self._evolution(items, concepts, relations, knowledge)
        last_evolution = _relative_time(items[0].creation_time if items else 0.0)
        id_resolved, resolutions = self._resolve_identifiers(concepts, relations, knowledge)
        id_resolved += self._internal_id_stripped

        confidence = self._cognitive_confidence(
            items, usable, concepts, relations, knowledge, patterns,
        )
        n_sources = self._distinct_sources(items)
        consolidation_level = self._consolidation_level(
            items, usable, concepts, knowledge,
        )

        log.info(
            "KnowledgeSummaryCreated",
            extra={
                "window_seconds": window,
                "relaxed": relax,
                "experiences_collected": len(items),
                "usable": len(usable),
                "documents_discarded": len(artifacts),
                "sources_distinct": n_sources,
                "time_spent_ms": round((time.time() - started) * 1000, 2),
            },
        )
        return KnowledgeSummary(
            new_concepts=concepts,
            new_relations=relations,
            consolidated_knowledge=knowledge,
            patterns=patterns,
            hypotheses=hypotheses,
            vocabulary=vocab,
            categories=categories,
            evolution=evolution,
            consolidation_level=round(float(np.clip(consolidation_level, 0.0, 1.0)), 3),
            last_evolution=last_evolution,
            internal_ids_resolved=id_resolved,
            documents_discarded=len(artifacts),
            id_resolutions=resolutions,
            confidence=round(float(np.clip(confidence, 0.30, 0.95)), 3),
covered_experiences=len(usable),
                sources_distinct=n_sources,
                time_window_seconds=window,
                evaluator=self.evaluator,
            )

    # ── phase 1: collect experiences ──────────────────────────────

    def _collect_experiences(self, window: Optional[float]) -> List[Any]:
        items: List[Any] = []
        cutoff = (time.time() - window) if window else 0.0
        if self.memory is not None:
            try:
                ephemeral = getattr(self.memory, "ephemeral", None)
                if ephemeral is not None:
                    for i in getattr(ephemeral, "items", None) or []:
                        if not cutoff or (getattr(i, "creation_time", 0) or 0) >= cutoff:
                            items.append(i)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
            try:
                consolidated = getattr(self.memory, "consolidated", None)
                if consolidated is not None:
                    store = getattr(consolidated, "items", None) or {}
                    iterable = store.values() if isinstance(store, dict) else list(store)
                    for i in iterable:
                        if not cutoff or (getattr(i, "creation_time", 0) or 0) >= cutoff:
                            items.append(i)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        items.sort(key=lambda i: getattr(i, "creation_time", 0) or 0, reverse=True)
        return items

    def _split_artifacts(self, items: List[Any]) -> Tuple[List[Any], List[Any]]:
        artifacts: List[Any] = []
        usable: List[Any] = []
        for i in items:
            content = _norm_ws(getattr(i, "content", "") or "")
            if self._is_artifact(content):
                artifacts.append(i)
            else:
                # Extraction reads the passage without its page frame, so a
                # PDF footer ("| learning.lpi.org | Licensed under …") never
                # becomes part of a concept description. Memory is not changed.
                usable.append(_FramelessItem(i, _strip_page_frame(content)))
        return artifacts, usable

    @staticmethod
    def _is_artifact(content: str) -> bool:
        """Whether an episodic item is noise rather than content.

        The text is judged after removing what frames a page (URLs, e-mail
        addresses, markup tags, index dot leaders, short "|" header/footer
        cells). A passage whose remaining text is substantial is content even
        if a footer, a cited URL or a sample of code sits inside it: measured
        2026-12-04, the old rule threw away 790 of 1050 book passages for one
        marker each. The web markers still decide for short text.
        """
        if not content or len(content) < 20:
            return True
        if _QA_RE.match(content) or _SELFREQ_RE.search(content):
            return True
        if _INTERNAL_RE.search(content) or _SITE_HEADER_RE.match(content):
            return True
        body = _strip_page_frame(content)
        if len(body) < 20 or len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", body)) < 4:
            return True
        if len(body) >= _SUBSTANTIAL_BODY:
            return False
        if _URL_RE.search(content) or _TAG_RE.search(content):
            return True
        if _LEGAL_RE.search(body) or _COOKIE_RE.search(body) or _SOCIAL_RE.search(body):
            return True
        if _NEWS_RE.search(body):
            return True
        if content.count("|") >= 2:
            return True
        return False

    # ── phase 2+4: extract concepts and compute frequency ─────────

    def _extract_concepts(self, items: List[Any], relax: bool,
                        all_items: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        pool: Dict[str, Dict[str, Any]] = {}
        formed = self._formed_concepts()
        for label, meta in formed.items():
            pool[label.lower()] = {
                "label": meta["label"],
                "confidence": meta["confidence"],
                "stability": meta["stability"],
                "is_emergent": meta["is_emergent"],
                "origin": "concept_formation",
            }
        node_labels = self._kg_node_labels()
        for label in node_labels:
            key = label.lower()
            if key not in pool:
                pool[key] = {
                    "label": label,
                    "confidence": 0.6,
                    "stability": 0.5,
                    "is_emergent": False,
                    "origin": "knowledge_graph",
                }

        contents = [_norm_ws(getattr(i, "content", "") or "") for i in items]
        # Compute corpus evidence from ALL collected items (before artifact
        # filtering) so the gate can see lowercase occurrences that only
        # appear in content discarded as bibliographic/boilerplate artifacts.
        _all_contents = [_norm_ws(getattr(i, "content", "") or "")
                         for i in (all_items if all_items is not None else items)]
        lower_occ: Dict[str, int] = {}
        title_occ: Dict[str, int] = {}
        shouted: Dict[str, int] = {}
        for text in _all_contents:
            for phrase in _SHOUTED_RUN_RE.findall(text):
                for tok in phrase.lower().split():
                    shouted[tok] = shouted.get(tok, 0) + 1
            for tok in re.findall(r"[a-zà-ù][\w'’-]{2,}", text):
                lower_occ[tok] = lower_occ.get(tok, 0) + 1
            for tok in re.findall(r"[A-ZÀ-Ü][\w'’-]{2,}", text):
                title_occ[tok.lower()] = title_occ.get(tok.lower(), 0) + 1
        for text in contents:
            for noun in self._proper_nouns(text):
                key = noun.lower()
                if key not in pool:
                    pool[key] = {
                        "label": noun,
                        "confidence": 0.5,
                        "stability": 0.3,
                        "is_emergent": True,
                        "origin": "experience",
                    }
            for kw in self._domain_keywords(text):
                key = kw.lower()
                if key not in pool:
                    pool[key] = {
                        "label": kw,
                        "confidence": 0.45,
                        "stability": 0.3,
                        "is_emergent": True,
                        "origin": "experience",
                    }

        # Lowercased once: the occurrence scan below runs once per candidate
        # concept over every item (measured 2026-12-04: ~650k regex searches
        # and lower() calls, 10 s per "cosa hai appreso?").
        lowered = [text.lower() for text in contents]
        # word -> items holding it: a label can only occur where its first word does.
        by_word: Dict[str, List[int]] = {}
        for index, low_text in enumerate(lowered):
            for word in set(re.findall(r"\w+", low_text)):
                by_word.setdefault(word, []).append(index)
        concepts: List[Dict[str, Any]] = []
        for key, meta in pool.items():
            # A question is not a concept: "What are", "How would" were mined
            # from ingested Q/A text and reported as observed concepts
            # (2026-12-12).  Rejected structurally, before any weight is
            # computed, so a question can never enter the concept count.
            if _is_nonassertive_label(meta["label"]):
                continue
            # ── Name-evidence gate (all origins, generalised) ──────────
            # A concept must show corpus evidence that it is a real name
            # entity, not a common-word fragment, code debris or boilerplate.
            # All-lowercase labels: require title evidence and no standalone
            # lowercase usage (replaces the old experience-only gate).
            # Labels with capitals: require at least one content token
            # (not an article/preposition) that appears in the corpus only
            # in capitalised form (lower_occ == 0, title_occ > 0) — the
            # structural signature of a proper-noun entity.
            _tokens_label = re.findall(
                r"[a-zA-Zà-üÀ-Ü][\w'’-]*", meta["label"],
            )
            # "METTITI ALLA PROVA": a word printed mostly inside all-capitals
            # headings is a heading, not a name (an acronym is written "CPU").
            if (len(_tokens_label) == 1 and not meta["label"].isupper()
                    and 2 * shouted.get(key, 0) > title_occ.get(key, 0)):
                continue
            _has_capital = any(t[0].isupper() for t in _tokens_label if t)
            if not _has_capital:
                if lower_occ.get(key, 0) > 0 or title_occ.get(key, 0) == 0:
                    continue
            else:
                _content_tokens = [
                    t for t in _tokens_label
                    if t.lower().rstrip("'’") not in _CORPUS_ARTICLES and len(t) > 1
                ]
                # A capitalised article or preposition ("Alla", "Nell’") is a
                # sentence start, not an entity: with no content word left
                # there is nothing to name.
                if not _content_tokens:
                    continue
                if not any(
                    lower_occ.get(t.lower(), 0) == 0
                    and title_occ.get(t.lower(), 0) > 0
                    for t in _content_tokens
                ):
                    continue
            occ = 0
            sources = set()
            conf_sum = 0.0
            newest = 0.0
            key_pattern = re.compile(rf"\b{re.escape(key)}\b")
            first = re.match(r"\w+", key)
            for index in by_word.get(first.group(), ()) if first else range(len(items)):
                item, low_text = items[index], lowered[index]
                if key in low_text and key_pattern.search(low_text):
                    occ += 1
                    src = self._normalize_source(getattr(item, "source", ""))
                    if src:
                        sources.add(src)
                    conf_sum += float(getattr(item, "confidence", 0.0) or 0.0)
                    newest = max(newest, float(getattr(item, "creation_time", 0) or 0.0))
            n_sources = len(sources)
            avg_conf = (conf_sum / occ) if occ else meta["confidence"]
            confidence = max(meta["confidence"], avg_conf)
            recency = min(1.0, newest / max(1.0, time.time())) if newest else 0.0
            weight = (
                0.35 * min(1.0, occ / 3.0)
                + 0.25 * min(1.0, n_sources / 2.0)
                + 0.25 * confidence
                + 0.15 * recency
            )
            threshold = 0.30 if relax else 0.35
            if occ == 0 and meta["origin"] == "experience":
                continue
            if occ == 0 and meta["origin"] != "experience":
                weight = max(weight, 0.5)
            if weight < threshold and occ == 0:
                continue
            if occ and confidence < (0.45 if relax else 0.55) and occ < 2:
                continue
            concepts.append({
                "label": meta["label"],
                "occurrences": occ,
                "sources": n_sources,
                "weight": round(weight, 3),
                "confidence": round(min(0.95, confidence), 3),
                "stability": round(min(0.95, meta["stability"]), 3),
                "is_emergent": meta["is_emergent"],
                "recency": recency,
                "origin": meta["origin"],
            })

        concepts.sort(key=lambda c: (c["weight"], c["occurrences"]), reverse=True)
        return concepts[: self.max_concepts]

    def _formed_concepts(self) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        if self.concept_formation is None:
            return out
        try:
            store = getattr(self.concept_formation, "concepts", None) or {}
            for cid, c in store.items():
                label = (getattr(c, "linguistic_name", "") or
                         getattr(c, "label", "") or "")
                if not label:
                    continue
                out[cid] = {
                    "label": str(label),
                    "confidence": float(getattr(c, "confidence", 0.0) or 0.0),
                    "stability": float(getattr(c, "stability", 0.0) or 0.0),
                    "is_emergent": bool(getattr(c, "is_emergent", False)),
                }
        except Exception as exc:
            log_silent_error("knowledge_summarizer", "internal", exc=exc)
        return out

    def _kg_node_labels(self) -> List[str]:
        kg = self._kg()
        if kg is None:
            return []
        try:
            nodes = getattr(kg, "nodes", None) or {}
            return [str(n.label) for n in nodes.values()
                    if getattr(n, "label", "")]
        except Exception:
            return []

    def _proper_nouns(self, text: str) -> List[str]:
        nouns: List[str] = []
        seen = set()
        for m in re.finditer(r"[A-ZÀ-Ü][\w’'’-]*", text):
            tok = m.group(0)
            low = tok.lower()
            if len(low) < 4 or low in _PROPRIETY or low in seen:
                continue
            if tok.isupper():
                continue
            prev = text[:m.start()].rstrip()
            if not prev or prev[-1] in ".!?;:«»\"'()[],":
                continue
            seen.add(low)
            nouns.append(tok)
        return nouns[:8]

    def _domain_keywords(self, text: str) -> List[str]:
        low = text.lower()
        found: List[str] = []
        for kw in self._all_bucket_keywords():
            # Necessary for every rule below, and far cheaper than the regexes.
            if kw in found or kw not in low:
                continue
            if " " in kw:
                # Multi-word phrase: whole-phrase match only.
                if re.search(rf"\b{re.escape(kw)}\b", low):
                    found.append(kw)
            elif len(kw) >= 6:
                # Long keyword: accept as word/prefix stem (migrazion →
                # migrazione/migrazioni) but never inside another token.
                if re.search(rf"(?<![a-zà-ü]){re.escape(kw)}[a-zà-ü]*", low):
                    found.append(kw)
            else:
                # Short keyword (lega, app, pd...): whole-token match only,
                # never inside another word (collega/delega must not hit lega).
                if re.search(rf"(?<![a-zà-ü]){re.escape(kw)}(?![a-zà-ü])", low):
                    found.append(kw)
        return found[:6]

    @staticmethod
    def _all_bucket_keywords() -> List[str]:
        keys: List[str] = []
        for words in _PATTERN_BUCKETS.values():
            for w in words:
                if w not in keys:
                    keys.append(w)
        return keys

    @staticmethod
    def _normalize_source(source: str) -> str:
        s = (source or "").lower().strip()
        if not s:
            return "sconosciuto"
        if "web" in s:
            return "web"
        if "file" in s:
            return "file"
        if "experience" in s or "conversation" in s or "user" in s:
            return "conversazione"
        return s[:24]

    # ── phase 3: build relations ──────────────────────────────────

    def _extract_relations(
        self,
        items: List[Any],
        concepts: List[Dict[str, Any]],
        relax: bool,
    ) -> List[Dict[str, Any]]:
        agg: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        label_map = {c["label"].lower(): c["label"] for c in concepts}

        def best(label: str) -> str:
            low = label.lower()
            if low in label_map:
                return label_map[low]
            best_lab = ""
            best_pos = -1
            for key, value in label_map.items():
                if not key:
                    continue
                pos = low.find(key)
                if pos == -1:
                    continue
                if len(key) > len(best_lab) or (len(key) == len(best_lab) and pos > best_pos):
                    best_lab = key
                    best_pos = pos
            return label_map[best_lab] if best_lab else label

        def record(source: str, relation: str, target: str, style: str,
                   strength: float, src: str) -> None:
            source = _norm_ws(source).strip(".,;:!?")
            relation = _norm_ws(relation).strip(".,;:!?")
            target = _norm_ws(target).strip(".,;:!?")
            if not source or not relation:
                return
            if style in ("verb", "link") and not target:
                return
            if source.lower() == target.lower():
                return
            mapped_source = best(source)
            mapped_target = best(target) if target else ""
            # ``best`` maps a capture to a known label when the label occurs
            # anywhere inside it. A long clause that merely mentions a concept
            # ("database … SQLite incorporato …") therefore looked like a
            # known endpoint and bypassed the "short nominal capture" filter,
            # producing the self-loop "SQLite → è → SQLite". The mapped form
            # is for display; the RAW capture is what the filter must judge.
            if mapped_source.lower() == mapped_target.lower():
                return
            key = (source.lower(), target.lower(), relation.lower())
            entry = agg.get(key)
            if entry is None:
                agg[key] = {
                    "source": mapped_source,
                    "raw_source": source,
                    "relation": relation,
                    "target": mapped_target,
                    "raw_target": target,
                    "style": style,
                    "count": 0,
                    "sources": set(),
                    "strength_sum": 0.0,
                    "newest": 0.0,
                }
            entry = agg[key]
            entry["count"] += 1
            entry["sources"].add(src)
            entry["strength_sum"] += strength

        concept_labels = {c["label"].lower(): c["label"] for c in concepts}
        for r in self._kg_relations():
            source = concept_labels.get(r["source"].lower(), r["source"])
            target = concept_labels.get(r["target"].lower(), r["target"])
            record(source, r["relation"], target, "link", r["strength"], "knowledge_graph")

        for r in self._concept_relations():
            source = concept_labels.get(r["source"].lower(), r["source"])
            target = concept_labels.get(r["target"].lower(), r["target"])
            record(source, r["relation"], target, "link", r["strength"], "concept_formation")

        for item in items:
            # An item to mark true or false states nothing: "7 La balena è un
            # pesce della famiglia degli squali. V F".
            content = without_exercise_items(_norm_ws(getattr(item, "content", "") or ""))
            src = self._normalize_source(getattr(item, "source", ""))
            for verb, pred in self._verb_relations(content):
                source = label_map.get(verb.lower(), verb)
                record(source, pred["relation"], pred["target"], "verb",
                       pred["strength"], src)
            for subj, pred in self._copula_relations(content):
                source = label_map.get(subj.lower(), subj)
                record(source, pred["relation"], pred.get("target", ""), "copula",
                       pred["strength"], src)

        relations: List[Dict[str, Any]] = []
        for entry in agg.values():
            entry["sources"] = len(entry["sources"])
            entry["strength_sum"] = round(
                entry["strength_sum"] / max(1, entry["count"]), 3)
            weight = (
                0.4 * min(1.0, entry["count"] / 3.0)
                + 0.3 * min(1.0, entry["sources"] / 2.0)
                + 0.3 * entry["strength_sum"]
            )
            entry["weight"] = round(weight, 3)
            # real relations only, never from random co-occurrence:
            #  - graph links (link style) need both endpoints as concepts
            #  - statement-parsed relations (verb/copula) need a known
            #    subject AND a short nominal capture — never a prepositional
            #    adjunct, a relative clause, a bibliography year or a
            #    quote/dialog reproduction
            source_low = entry["source"].lower()
            raw_target = entry.get("raw_target", entry["target"])
            target_low = raw_target.lower()
            both_known = (source_low in label_map
                          and target_low in label_map)
            from_statement = entry.get("style") in ("verb", "copula")
            if weight < (0.22 if relax else 0.30):
                continue
            # A question is not an endpoint either: the link "What is the
            # possible → causes → Error" came from a question node that already
            # exists in the KG, so the endpoint check must run on every style,
            # not only on statement-parsed relations (2026-12-12).
            if _is_nonassertive_label(entry["source"]):
                continue
            if entry["target"] and _is_nonassertive_label(entry["target"]):
                continue
            if from_statement:
                # Subject must be a real concept (a fragment subject is noise,
                # even when the verb captures a valid-looking predicate).
                if source_low not in label_map:
                    continue
                # Free-text captures are admissible ONLY as short nominal
                # objects; clause-shaped spans are never real knowledge.
                if not both_known and (
                    _ADJUNCT_OPEN_RE.match(entry["relation"])
                    or _ADJUNCT_OPEN_RE.match(raw_target)
                    or _CLAUSE_MARKER_RE.search(entry["relation"])
                    or _CLAUSE_MARKER_RE.search(raw_target)
                    or len(entry["relation"]) > 60
                    or len(raw_target) > 48
                    or len(entry["relation"]) + len(raw_target) + 1 > 96
                ):
                    continue
                relations.append(
                    {k: v for k, v in entry.items()
                     if not k.startswith("raw_")})
            elif both_known or entry["sources"] >= 2:
                relations.append(
                    {k: v for k, v in entry.items()
                     if not k.startswith("raw_")})

        relations.sort(key=lambda r: (r["weight"], r["count"]), reverse=True)
        return relations[: self.max_relations]

    def _kg(self) -> Any:
        if self.knowledge_graph is not None:
            return self.knowledge_graph
        if self.memory is not None:
            try:
                return getattr(self.memory, "knowledge_graph", None)
            except Exception:
                return None
        return None

    def _kg_relations(self) -> List[Dict[str, Any]]:
        kg = self._kg()
        if kg is None:
            return []
        out: List[Dict[str, Any]] = []
        try:
            nodes = getattr(kg, "nodes", None) or {}
            label_by_id = {nid: getattr(n, "label", "") or ""
                           for nid, n in nodes.items()}
            edges = getattr(kg, "edges", None) or []
            for e in edges:
                source = label_by_id.get(getattr(e, "source_id", ""), "")
                target = label_by_id.get(getattr(e, "target_id", ""), "")
                rtype = getattr(e, "relation_type", "") or ""
                if source and target and rtype:
                    out.append({
                        "source": source,
                        "target": target,
                        "relation": rtype.replace("_", " "),
                        "strength": float(getattr(e, "weight", 0.5) or 0.5),
                    })
        except Exception as exc:
            log_silent_error("knowledge_summarizer", "internal", exc=exc)
        return out

    def _concept_relations(self) -> List[Dict[str, Any]]:
        if self.concept_formation is None:
            return []
        out: List[Dict[str, Any]] = []
        try:
            store = getattr(self.concept_formation, "concepts", None) or {}
            label_by_id = {}
            for cid, c in store.items():
                label_by_id[cid] = (getattr(c, "linguistic_name", "") or
                                    getattr(c, "label", "") or "")
            for cid, c in store.items():
                source = label_by_id.get(cid, "")
                if not source:
                    continue
                for r in getattr(c, "relations", None) or []:
                    target_id = r.get("target", "") if isinstance(r, dict) else ""
                    target = label_by_id.get(target_id, "")
                    rtype = r.get("type", "") if isinstance(r, dict) else ""
                    if target and rtype:
                        out.append({
                            "source": source,
                            "target": target,
                            "relation": rtype.replace("_", " "),
                            "strength": float(r.get("strength", 0.5) or 0.5),
                        })
        except Exception as exc:
            log_silent_error("knowledge_summarizer", "internal", exc=exc)
        return out

    def _verb_relations(self, content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = _VERB_RE.search(content)
        if not m:
            m = _ID_VERB_RE.match(content)
        if m:
            subject = m.group(1).strip()
            if not self._valid_subject(subject):
                return out
            verb = m.group(2).strip()
            target = m.group(3).strip()
            target = _cut_sentence(target)
            target = _LEAD_ARTICLE_RE.sub("", target)
            if len(target) >= 3:
                # No pre-validation clip: the filter below must see the real
                # capture length. Clipping here made a 60-char fragment pass
                # as "short" and hid the overflow (2026-12-12).
                out.append((subject, {
                    "relation": verb,
                    "target": target,
                    "strength": 0.7,
                }))
        return out

    def _copula_relations(self, content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = _COPULA_RE.search(content)
        if not m:
            m = _ID_COPULA_RE.match(content)
        if not m:
            return out
        subject = m.group(1).strip()
        if not self._valid_subject(subject):
            return out
        predicate = m.group(2).strip()
        predicate = _cut_sentence(predicate)
        predicate = _LEAD_ARTICLE_RE.sub("", predicate)
        if len(predicate) < 3:
            return out
        complement = _COMPLEMENT_RE.match(predicate)
        if complement and len(complement.group(1)) >= 2:
            target = _cut_sentence(_norm_ws(complement.group(2)))
            out.append((subject, {
                # The relation keeps its real length: a 60-char clip here
                # published a 96-char participial phrase as a predicate,
                # truncated mid-word ("… una pagina web o", report 2026-12-12).
                # The filter in _extract_relations rejects the overflow.
                "relation": predicate,
                "target": _norm_ws(target),
                "strength": 0.6,
            }))
            return out
        # No prepositional complement: the copula itself is the relation and
        # the nominal predicate is its object ("Ceuta è una enclave spagnola").
        # Publishing the whole predicate as the relation with an empty target
        # produced a fact-shaped line with no object (report 2026-12-12).
        out.append((subject, {
            "relation": "è",
            "target": predicate,
            "strength": 0.6,
        }))
        return out

    @staticmethod
    def _valid_subject(subject: str) -> bool:
        first = subject.split()[0].lower()
        if len(first) < 3:
            return False
        if _LEAD_ARTICLE_RE.match(first + " "):
            return False
        if _INTERROGATIVE_OPENER_RE.match(first):
            return False
        return first not in _PROPRIETY

    # ── concept enrichment (definition / category / examples) ─────

    @staticmethod
    def _is_bibliography_line(text: str) -> bool:
        """Structural detection of bibliographic references and page indexes:
        'a cura di', volume/page markers, ISBN, author-initial patterns,
        multi-digit page runs.  Generalised, not a site blacklist."""
        if not text:
            return False
        low = text.lower()
        if "a cura di" in low or "vol." in low or "isbn" in low:
            return True
        if re.search(r"\bp\.?\s*\d+|\bpp\.?\s*\d+|\bvol\.\s*\d+", low):
            return True
        if re.search(r"\b[A-ZÀ-Ü]\.\s+[A-ZÀ-Ü]\.", text):
            return True
        # Page-index lines (indice dei nomi): several standalone page numbers
        # interleaved with capitalized entries, e.g. "14 Rossi, Anna,
        # 27 Verdi, Ugo, 31, 58 Bianchi, Lia".
        digits = re.findall(r"\b\d{1,4}\b", text)
        if len(digits) >= 3 and re.search(r"\d{1,4}[,)]?\s+[A-ZÀ-Ü]", text):
            return True
        return False

    def _enrich_concepts(self, concepts: List[Dict[str, Any]],
                         items: List[Any]) -> None:
        statements = [_norm_ws(getattr(i, "content", "") or "") for i in items]
        for c in concepts:
            low = re.escape(c["label"].lower())
            pattern = re.compile(rf"\b{low}\b")
            definition = ""
            gloss_candidates: List[str] = []
            examples: List[str] = []
            for s in statements:
                if pattern.search(s.lower()):
                    examples.append(s[:120])
                    if not self._is_bibliography_line(s):
                        gloss_candidates.append(s)
            # Local gloss: the minimal COMPLETE clause that actually contains
            # the label. The label may occur mid-item; using the head of the
            # whole item (old ``_first_sentence(best, 110)``) made every
            # co-occurring label in one item share the same unrelated opening
            # sentence (shared-window bug). A mid-sentence window is not a
            # gloss either (report 2026-12-12: "reliable access … Error
            # handling enables programs"), so the window is widened to the
            # sentence boundaries when they are close and every remaining cut
            # is declared with an ellipsis.
            # Each label gets its own local context, or nothing (no invented
            # or borrowed description).
            local = [_definition_gloss(s, c["label"]) for s in gloss_candidates]
            local = [g for g in local if g and pattern.search(g.lower())]
            if local:
                definition = min(local, key=len)
            else:
                for s in statements:
                    if pattern.search(s.lower()) and not self._is_bibliography_line(s):
                        g = _definition_gloss(s, c["label"])
                        if g and pattern.search(g.lower()):
                            definition = g
                            break
            c["definition"] = definition
            c["category"] = self._concept_category(c["label"])
            c["examples"] = examples[:3]

    @staticmethod
    def _concept_category(label: str) -> str:
        low = label.lower()
        for bucket, kws in _PATTERN_BUCKETS.items():
            if any(kw in low for kw in kws):
                return bucket
        return "conoscenza generale"

    # ── phase 5: consolidate ──────────────────────────────────────

    def _consolidate_knowledge(
        self,
        items: List[Any],
        relations: List[Dict[str, Any]],
        relax: bool,
    ) -> List[Dict[str, Any]]:
        statements: List[Dict[str, Any]] = []
        seen = set()
        for item in items:
            content = _norm_ws(getattr(item, "content", "") or "")
            if self._is_artifact(content) or len(content) < 25:
                continue
            conf = float(getattr(item, "confidence", 0.0) or 0.0)
            verified = bool(getattr(item, "verified", False))
            if not relax and conf < 0.6 and not verified:
                continue
            if relax and conf < 0.45:
                continue
            reaped = len(_ID_PATTERN.findall(content))
            if reaped:
                self._internal_id_stripped += reaped
            statement = self._resolve_text(content)
            statement = _first_sentence(statement)
            key = statement[:80].lower()
            if key in seen or not statement:
                continue
            seen.add(key)
            statements.append({
                "statement": statement[:300],
                "confidence": round(min(0.95, max(conf, 0.5)), 3),
                "sources": self._normalize_source(getattr(item, "source", "")),
                "verified": verified,
                "generated": False,
            })
            if len(statements) >= self.max_knowledge:
                break

        if not statements and relations:
            for r in relations[:3]:
                source = r.get("source", "")
                _relation = r.get("relation", "")
                target = r.get("target", "")
                if not source or not target:
                    continue
                statements.append({
                    "statement": f"{source} è associato a {target}.",
                    "confidence": round(min(0.7, r.get("weight", 0.5) + 0.2), 3),
                    "sources": "derivata",
                    "verified": False,
                    "generated": True,
                })
        return statements

    # ── patterns / categories / vocabulary / hypotheses ───────────

    def _detect_patterns(
        self,
        concepts: List[Dict[str, Any]],
        knowledge: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        counts: Dict[str, int] = {}
        for c in concepts:
            label = c["label"].lower()
            for bucket, kws in _PATTERN_BUCKETS.items():
                if any(kw in label for kw in kws):
                    counts[bucket] = counts.get(bucket, 0) + 1
                    break
        for k in knowledge:
            low = k["statement"].lower()
            for bucket, kws in _PATTERN_BUCKETS.items():
                if any(kw in low for kw in kws):
                    counts[bucket] = counts.get(bucket, 0) + 1
                    break
        total = sum(counts.values()) or 1
        patterns = [
            {"label": b, "count": c, "share": round(c / total, 3)}
            for b, c in sorted(counts.items(), key=lambda kv: -kv[1])
        ]
        return patterns[:5]

    def _categories(self, concepts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kg = self._kg()
        type_counts: Dict[str, int] = {}
        if kg is not None:
            try:
                for n in (getattr(kg, "nodes", None) or {}).values():
                    t = getattr(n, "node_type", "") or "concept"
                    type_counts[t] = type_counts.get(t, 0) + 1
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        if not type_counts:
            for p in self._detect_patterns(concepts, []):
                type_counts[p["label"]] = p["count"]
        return [
            {"label": t, "count": c}
            for t, c in sorted(type_counts.items(), key=lambda kv: -kv[1])[:4]
        ]

    def _vocabulary(self) -> Dict[str, Any]:
        words: List[str] = []
        if self.engine is not None:
            try:
                words.extend((getattr(self.engine, "vocab", None) or {}).keys())
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        if self.language_cognition is not None:
            try:
                v = getattr(self.language_cognition, "vocabulary", None) or {}
                keys = v.keys() if isinstance(v, dict) else list(v)
                words.extend(keys)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        seen = [w for w in dict.fromkeys(map(str, words)) if w]
        return {
            "size": len(seen),
            "examples": seen[-8:],
        }

    def _hypotheses(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if self.thought_engine is not None:
            try:
                for t in list(getattr(self.thought_engine, "thoughts", None) or [])[-6:]:
                    if getattr(t, "resolved", False):
                        continue
                    content = _norm_ws(getattr(t, "content", "") or "")
                    if content and not self._is_artifact(content):
                        out.append({
                            "content": self._resolve_text(content)[:140],
                            "category": getattr(t, "category", ""),
                            "confidence": round(float(getattr(t, "confidence", 0.0) or 0.0), 3),
                        })
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        if self.memory is not None:
            try:
                hyps = getattr(getattr(self.memory, "ephemeral", None),
                               "hypotheses", None) or []
                for i in list(hyps)[-3:]:
                    content = _norm_ws(getattr(i, "content", "") or "")
                    if content and not self._is_artifact(content):
                        out.append({
                            "content": self._resolve_text(content)[:140],
                            "category": "ephemeral",
                            "confidence": round(float(getattr(i, "confidence", 0.0) or 0.0), 3),
                        })
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        return out[:3]

    # ── evolution / confidence / consolidation ────────────────────

    def _evolution(
        self,
        items: List[Any],
        concepts: List[Dict[str, Any]],
        relations: List[Dict[str, Any]],
        knowledge: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        beliefs_updated = 0
        if self.memory_of_change is not None:
            try:
                revisions = self.memory_of_change.get_revisions() or {}
                if isinstance(revisions, dict):
                    beliefs_updated = len(revisions)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        hypotheses_open = 0
        if self.thought_engine is not None:
            try:
                hypotheses_open = sum(
                    1 for t in (getattr(self.thought_engine, "thoughts", None) or [])
                    if not getattr(t, "resolved", False)
                )
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        return {
            "new_concepts": len(concepts),
            "knowledge_consolidated": len(knowledge),
            "relations_created": sum(1 for r in relations if r.get("sources", 1) <= 1),
            "relations_strengthened": sum(
                1 for r in relations if r.get("sources", 0) >= 2 or r.get("weight", 0) >= 0.7),
            "beliefs_updated": beliefs_updated,
            "hypotheses_open": hypotheses_open,
            # Two populations, counted apart (2026-12-04): the label of the
            # first says "<50%", and on the live state all 11 it counted were
            # emergent concepts at 80% — names seen in a passage, not in the KG.
            "incomplete_concepts": sum(
                1 for c in concepts if c.get("confidence", 0) < 0.5),
            "emergent_concepts": sum(
                1 for c in concepts
                if c.get("is_emergent") and c.get("confidence", 0) >= 0.5),
            "duplicates_removed": self._duplicates_count(items),
        }

    @staticmethod
    def _duplicates_count(items: List[Any]) -> int:
        # The whole content is the identity: two different index pages that
        # share 80 characters of dot leaders are not duplicates.
        keys: set = set()
        duplicates = 0
        for i in items:
            content = _norm_ws(getattr(i, "content", "") or "")
            if not content:
                continue
            key = content.casefold()
            if key in keys:
                duplicates += 1
            else:
                keys.add(key)
        return duplicates

    def _cognitive_confidence(
        self,
        items: List[Any],
        usable: List[Any],
        concepts: List[Dict[str, Any]],
        relations: List[Dict[str, Any]],
        knowledge: List[Dict[str, Any]],
        patterns: List[Dict[str, Any]],
    ) -> float:
        n = len(items)
        n_sources = self._distinct_sources(items)
        coverage = sum(bool(x) for x in (
            concepts, relations, knowledge, patterns, self._hypotheses(),
            self._vocabulary().get("size", 0),
        )) / 6.0
        stability = 0.0
        if concepts:
            stability = sum(c.get("stability", 0.0) for c in concepts) / len(concepts)
        consistency = 0.0
        if usable:
            consistency = sum(
                1 for i in usable
                if getattr(i, "verified", False) or (getattr(i, "confidence", 0.0) or 0.0) >= 0.7
            ) / len(usable)
        newest = items[0].creation_time if items else 0.0
        age = (time.time() - newest) if newest else 3600 * 24 * 7
        freshness = 0.2 if age < 3600 else (0.1 if age < 86400 else 0.05)
        conf = (
            0.25 * min(1.0, n / 20.0)
            + 0.20 * min(1.0, n_sources / 3.0)
            + 0.15 * stability
            + 0.15 * coverage
            + 0.10 * consistency
            + 0.10 * freshness
            + 0.05
        )
        return round(float(np.clip(conf, 0.30, 0.95)), 3)

    def _consolidation_level(
        self,
        items: List[Any],
        usable: List[Any],
        concepts: List[Dict[str, Any]],
        knowledge: List[Dict[str, Any]],
    ) -> float:
        total = len(items)
        if total == 0:
            return 0.0
        kept = len(usable) / total
        consolidated = len(knowledge) / max(1, len(usable))
        concepts_level = len(concepts) / max(1, self.max_concepts)
        return float(np.clip(0.5 * kept + 0.3 * consolidated + 0.2 * concepts_level, 0.0, 1.0))

    @staticmethod
    def _distinct_sources(items: List[Any]) -> int:
        return len({KnowledgeSummarizer._normalize_source(getattr(i, "source", ""))
                    for i in items})

    # ── identifier resolution ─────────────────────────────────────

    def _resolve_identifiers(
        self,
        concepts: List[Dict[str, Any]],
        relations: List[Dict[str, Any]],
        knowledge: List[Dict[str, Any]],
    ) -> Tuple[int, Dict[str, str]]:
        lookup: Dict[str, str] = {}
        if self.concept_formation is not None:
            try:
                for cid, c in (getattr(self.concept_formation, "concepts", None) or {}).items():
                    label = (getattr(c, "linguistic_name", "") or
                             getattr(c, "label", "") or "")
                    if label:
                        lookup[str(cid)] = str(label)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        kg = self._kg()
        if kg is not None:
            try:
                for nid, n in (getattr(kg, "nodes", None) or {}).items():
                    if getattr(n, "label", ""):
                        lookup[str(nid)] = str(n.label)
            except Exception as exc:
                log_silent_error("knowledge_summarizer", "internal", exc=exc)
        resolved = 0
        for c in concepts:
            label, n = self._resolve_text_with_count(c.get("label", ""), lookup)
            c["label"] = label
            resolved += n
        for r in relations:
            for key in ("source", "target"):
                val, n = self._resolve_text_with_count(r.get(key, ""), lookup)
                r[key] = val
                resolved += n
        for k in knowledge:
            stmt, n = self._resolve_text_with_count(k.get("statement", ""), lookup)
            k["statement"] = stmt
            resolved += n
        return resolved, lookup

    def _resolve_text(self, text: str) -> str:
        return re.sub(_ID_PATTERN, lambda m: "", text)

    def _resolve_text_with_count(self, text: str, lookup: Dict[str, str]) -> Tuple[str, int]:
        count = 0

        def repl(m: re.Match) -> str:
            nonlocal count
            token = m.group(0)
            count += 1
            resolved = lookup.get(token) or lookup.get(token.lower())
            if resolved:
                return resolved
            for key, value in lookup.items():
                if token.startswith(key):
                    return value
            return ""

        cleaned = re.sub(_ID_PATTERN, repl, text)
        return _norm_ws(cleaned), count

    # ── events ────────────────────────────────────────────────────

    def _log_events(self, ks: KnowledgeSummary) -> None:
        log.info(
            "ConceptsExtracted",
            extra={"concepts": len(ks.new_concepts),
                   "labels": [c["label"] for c in ks.new_concepts[:6]]},
        )
        log.info(
            "RelationsCreated",
            extra={"relations": len(ks.new_relations)},
        )
        log.info(
            "KnowledgeConsolidated",
            extra={"statements": len(ks.consolidated_knowledge),
                   "level": ks.consolidation_level},
        )
        log.info(
            "PatternsDetected",
            extra={"patterns": [p["label"] for p in ks.patterns]},
        )
        log.info(
            "InternalIDsResolved",
            extra={"resolved": ks.internal_ids_resolved},
        )
        log.info(
            "DocumentsDiscarded",
            extra={"documents_discarded": ks.documents_discarded,
                   "covered_experiences": ks.covered_experiences},
        )
        log.info(
            "SummaryConfidence",
            extra={"confidence_cognitive": ks.confidence,
                   "valid": ks.valid},
        )
