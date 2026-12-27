"""ALIE, the AEON Linguistic Intelligence Engine: from a text to its meaning.

    analysis = ALIE().process("Microsoft ha sviluppato Excel.")

Each engine has one job: the text engine cuts, the language engine recognises,
the grammar engine builds, the lexicon and the context engine choose the meaning,
the parser rebuilds who does what, the predicate engine names the relation. ALIE
only passes the work along and keeps every position in the original text.

An analysis is an interpretation, not evidence. Nothing here writes the Knowledge
Graph: the relations go to ``core.quality`` and to the acquisition pipeline,
which verify them.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
from collections import Counter, OrderedDict
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.knowledge_extraction import _REFERENCE_RE
from core.linguistic import context, errors, languages, linking, morphology, parsing, references, tagging, text
from core.linguistic.confidence import (
    ENTITY,
    GRAMMAR,
    LANGUAGE,
    LEMMA,
    MEANING,
    PREDICATE,
    REFERENCE,
    LinguisticConfidenceEngine,
    grammar_way,
    language_way,
    lemma_way,
)
from core.linguistic.context import (
    ContextDisambiguationEngine,
    DisambiguationResult,
    Mention,
    subject_domains,
    words_of,
)
from core.linguistic.contracts import (
    AMBIGUOUS,
    LOW_CONFIDENCE,
    SCHEMA,
    UNKNOWN_TERM,
    Phrase,
    ProposedRelation,
    Proposition,
    Token,
)
from core.linguistic.control import CONTROL_VERSION, LinguisticQualityController
from core.linguistic.errors import SemanticErrorDetectionEngine, Verdict
from core.linguistic.grammar import GRAMMAR_VERSION, VG, GrammarEngine, Unit
from core.linguistic.languages import PROFILES, UNDETERMINED, LanguageDetectionEngine, LanguageGuess
from core.linguistic.lexicon import LexicalNormalizationEngine, NormalizedTerm, SemanticLexicon, Sense, SynonymEngine
from core.linguistic.linking import EntityLinkingEngine
from core.linguistic.morphology import MorphologyEngine
from core.linguistic.parsing import SemanticParsingEngine
from core.linguistic.predicates import PredicateNormalizationEngine
from core.linguistic.references import CoreferenceResolutionEngine, Reference
from core.linguistic.text import (
    CODE,
    EXERCISE,
    FRAGMENT,
    HEADING,
    LIST_ITEM,
    SENTENCE,
    Segment,
    TextPreprocessingEngine,
    normalized_text,
)
from core.quality.taxonomy import classify
from core.relation_verbalizer import _is_exercise

ALIE_VERSION = "alie/2"
#: The boxes beside a statement to mark true or false.
#: A reference to a work: its title states nothing. The first part is the rule of the extractor.
_CITATION = re.compile(_REFERENCE_RE.pattern + r"|[“\"][^”\"]{12,}[,.]?[”\"],?\s+(?:[A-Z]|in\s).{3,160}\b(?:19|20)\d{2}\)?\s*[.,]?\s*$")
_ARTICLES = frozenset("il lo la i gli le un uno una l' un' the a an".split())
_BOXES = re.compile(r"(?<!\w)(?:V\s+F|VERO\s+FALSO|T\s+F)(?!\w)")


@dataclass
class Analysis:
    """Everything ALIE understood of a text. ``to_dict`` is what the API returns."""

    id: str
    version: str
    original: str
    language: str = UNDETERMINED
    language_guess: Optional[LanguageGuess] = None
    normalized: str = ""
    segments: List[Segment] = field(default_factory=list)
    tokens: List[Token] = field(default_factory=list)
    units: Dict[int, List[Unit]] = field(default_factory=dict)
    propositions: List[Proposition] = field(default_factory=list)
    relations: List[ProposedRelation] = field(default_factory=list)
    senses: List[DisambiguationResult] = field(default_factory=list)
    terms: List[NormalizedTerm] = field(default_factory=list)
    synonyms: List[Dict[str, Any]] = field(default_factory=list)
    entities: List[Dict[str, Any]] = field(default_factory=list)
    references: List[Reference] = field(default_factory=list)
    acronyms: List[Dict[str, Any]] = field(default_factory=list)
    problems: List[Dict[str, Any]] = field(default_factory=list)
    for_validation: List[Dict[str, Any]] = field(default_factory=list)
    confidence: Dict[str, Any] = field(default_factory=dict)
    quality: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    timings: Dict[str, float] = field(default_factory=dict)

    def tokens_of(self, segment: Segment) -> List[Token]:
        return self.tokens[segment.first:segment.last + 1]

    def to_dict(self) -> Dict[str, Any]:
        def phrase(p: Optional[Phrase]) -> Optional[Dict[str, Any]]:
            return None if p is None else {**asdict(p), "span": [self.tokens[p.first].start, self.tokens[p.last].end]}

        return {
            "schema": SCHEMA, "id": self.id, "version": self.version, "language": self.language,
            "language_confidence": self.language_guess.confidence if self.language_guess else 0.0,
            "language_reason": self.language_guess.reason if self.language_guess else "",
            "original_text": self.original, "normalized_text": self.normalized,
            "segments": [{"i": s.i, "span": [s.start, s.end], "text": s.text, "kind": s.kind, "language": s.language,
                          "language_confidence": s.language_confidence, "language_reason": s.language_reason, "tokens": [s.first, s.last]} for s in self.segments],
            "tokens": [t.to_dict() for t in self.tokens],
            "structures": [{"segment": n, "kind": u.kind, "preposition": u.preposition, "marker": u.marker,
                            "span": [self.tokens[self.segments[n].first + u.first].start, self.tokens[self.segments[n].first + u.last].end],
                            "phrases": [phrase(p) for p in u.phrases], "verb": asdict(u.verb) if u.verb else None}
                           for n, units in self.units.items() for u in units],
            "propositions": [{**asdict(p), "subject": phrase(p.subject), "object": phrase(p.object),
                              "arguments": [{"preposition": k, "phrase": phrase(v)} for k, v in p.arguments],
                              "span": list(p.span), "verb_span": list(p.verb_span)} for p in self.propositions],
            "relations": [r.to_dict() for r in self.relations],
            "senses": [r.to_dict() for r in self.senses], "terms": [asdict(t) for t in self.terms], "synonyms": self.synonyms,
            "entities": self.entities, "references": [r.to_dict() for r in self.references], "acronyms": self.acronyms,
            "ambiguities": [p for p in self.problems if p["code"] in ("UNRESOLVED_HOMONYM", "UNRESOLVED_PRONOUN")],
            "problems": self.problems, "for_validation": self.for_validation, "confidence": self.confidence, "quality": self.quality,
            "metadata": self.metadata, "timings_ms": self.timings,
        }


class ALIE:
    """The interface of the linguistic engine.

    ``graph`` is anything with ``find_node(label)`` and ``nodes``; ``sources`` a
    ``core.quality.sources.SourceIndex``; ``extra`` and ``expressions`` the entries
    a person verified. All are optional: without them ALIE reads with its own lexicon.
    """

    #: Analyses kept ready. Each belongs to a text, a language and the exact versions.
    CACHE = 512

    def __init__(self, graph: Any = None, sources: Any = None, extra: Iterable[Sense] = (), expressions: Iterable[Tuple[str, str, str]] = (),
                 cache: int = CACHE) -> None:
        self._graph, self._sources = graph, sources
        self.usual = ""                                            # the language of most documents: it settles a tie, never the opposite
        self.morphology = MorphologyEngine(self._times)
        self.lexicon = SemanticLexicon(self.morphology, extra)
        self.synonyms = SynonymEngine(self.lexicon)
        self.normalizer = LexicalNormalizationEngine(self.lexicon)
        self.detector = LanguageDetectionEngine(self.morphology.known)
        self.text = TextPreprocessingEngine(lambda word: self.morphology.known(word, "it") or self.morphology.known(word, "en"))
        self.predicates = PredicateNormalizationEngine(self.type_of, self.is_name, expressions)
        self.grammar = GrammarEngine(self.morphology, self.is_name, self.predicates.governs)
        self.context = ContextDisambiguationEngine(self.lexicon, self._neighbours)
        self.parser = SemanticParsingEngine(self.predicates)
        self.coreference = CoreferenceResolutionEngine(self.type_of, self.is_name)
        self.linker = EntityLinkingEngine(self.lexicon, self._node, self._labels, self.type_of)
        self.confidence = LinguisticConfidenceEngine()
        self.errors = SemanticErrorDetectionEngine(self.lexicon, self.synonyms)
        self.control = LinguisticQualityController(self.confidence)
        self.version = "+".join((ALIE_VERSION, self.lexicon.version, self.predicates.version, text.TEXT_VERSION, languages.LANGUAGE_VERSION,
                                 morphology.MORPHOLOGY_VERSION, tagging.TAGGING_VERSION, GRAMMAR_VERSION, context.CONTEXT_VERSION, parsing.PARSING_VERSION,
                                 references.REFERENCE_VERSION, linking.LINKING_VERSION, errors.ERRORS_VERSION, CONTROL_VERSION))
        self._cache: "OrderedDict[str, Analysis]" = OrderedDict()
        self._size = cache
        self._lock = threading.Lock()
        self.stats: Counter = Counter()
        self.spent: Counter = Counter()

    # ── what the rest of AEON knows ───────────────────────────────────────────────
    def connect(self, graph: Any, sources: Any) -> None:
        """AEON replaces its graph when a state is restored and its index when a document arrives."""
        if graph is not self._graph or sources is not self._sources:
            self._graph, self._sources = graph, sources
            self.morphology.forget()
            self.forget()

    def _times(self, word: str) -> int:
        """How often the sources use a word: it tells "principi" of "principio" from "principe"."""
        ask = getattr(self._sources, "times", None)
        return ask(word) if ask else 0

    def _known(self) -> str:
        """What the graph holds now: an analysis made with another graph is not reused."""
        return f"{len(getattr(self._graph, 'nodes', None) or ())}.{len(getattr(self._graph, 'edges', None) or ())}"

    def _node(self, label: str) -> Any:
        find = getattr(self._graph, "find_node", None)
        return find(label) if find else None

    def _labels(self) -> Sequence[str]:
        nodes = getattr(self._graph, "nodes", None) or {}
        return [str(n.label) for n in list(nodes.values())]

    def _neighbours(self, label: str) -> Sequence[str]:
        node, get = self._node(label), getattr(self._graph, "get_edges", None)
        if node is None or get is None:
            return ()
        nodes = self._graph.nodes
        out = []
        for e in get(node.id):
            other = nodes.get(e.target_id if e.source_id == node.id else e.source_id)
            if other is not None:
                out.append(str(other.label))
        return out

    def is_name(self, label: str) -> bool:
        """A name of the lexicon, or a word the sources write with a capital inside their sentences."""
        ask = getattr(self._sources, "is_name", None)
        return self.lexicon.is_name(label) or bool(ask and " " not in label and label[:1].isupper() and ask(label))

    def is_exercise(self, sentence: str) -> bool:
        ask = getattr(self._sources, "is_exercise", None)
        return bool(ask(sentence)) if ask else _is_exercise(sentence)

    def type_of(self, label: str) -> Tuple[str, str]:
        """(type, how sure), from the lexicon first and then as the quality engine reads it."""
        kind, sure = self.lexicon.type_of(label)
        if sure != "unknown":
            return kind, sure
        found = classify(label)
        return found.type, found.certainty

    # ── the interface ─────────────────────────────────────────────────────────────
    def process(self, text: str, metadata: Optional[Dict[str, Any]] = None, language: Optional[str] = None) -> Analysis:
        """Read a text. ``metadata``: title, domain, document; ``language`` only when it is already known."""
        metadata = dict(metadata or {})
        key = hashlib.sha256("\x1f".join((self.version, self._known(), self.usual, language or "", str(metadata.get("domain", "")), str(metadata.get("title", "")), text)).encode()).hexdigest()
        with self._lock:
            found = self._cache.get(key)
            if found is not None:
                self._cache.move_to_end(key)
                self.stats["cache_hits"] += 1
                return found
        analysis = self._read(key[:16], text, metadata, language)
        with self._lock:
            self.stats["analyses"] += 1
            self.stats["words"] += analysis.quality["words"]
            for step, ms in analysis.timings.items():
                self.spent[step] += ms
            if self._size:
                self._cache[key] = analysis
                while len(self._cache) > self._size:
                    self._cache.popitem(last=False)
        return analysis

    def process_batch(self, texts: Iterable[str], metadata: Optional[Dict[str, Any]] = None, language: Optional[str] = None) -> List[Analysis]:
        """Many texts; the same text is read once."""
        return [self.process(t, metadata, language) for t in texts]

    def check(self, subject: str, predicate: str, obj: str, sentence: str, metadata: Optional[Dict[str, Any]] = None) -> Verdict:
        """Does the sentence say this relation? For what others have read."""
        return self.errors.check(subject, predicate, obj, self.process(sentence, metadata))

    def decision(self, analysis: Analysis, reading: ProposedRelation) -> Dict[str, Any]:
        """What the controller decided on a relation of the analysis; it judges now one that only the check has read."""
        return next((c for c, r in zip(analysis.for_validation, analysis.relations) if r is reading), None) or self.control.judge(reading, (), {})

    def forget(self) -> None:
        with self._lock:
            self._cache.clear()

    def performance(self) -> Dict[str, Any]:
        with self._lock:
            n = self.stats["analyses"]
            asked = n + self.stats["cache_hits"]
            return {"analyses": n, "cache_hits": self.stats["cache_hits"], "cache_share": round(self.stats["cache_hits"] / asked, 3) if asked else None,
                    "words": self.stats["words"], "cached_now": len(self._cache), "cache_limit": self._size,
                    "average_ms": {k: round(v / n, 3) for k, v in self.spent.items()} if n else {},
                    "words_per_second": round(self.stats["words"] / (self.spent["total"] / 1000)) if self.spent["total"] else None}

    # ── the steps ─────────────────────────────────────────────────────────────────
    def _read(self, ident: str, source: str, metadata: Dict[str, Any], language: Optional[str]) -> Analysis:
        clock = [time.perf_counter()]
        a = Analysis(ident, self.version, source, metadata=metadata)

        def step(name: str) -> None:
            now = time.perf_counter()
            a.timings[name] = round((now - clock[0]) * 1000, 3)
            clock[0] = now

        a.segments = self.text.segments(source)
        for s in a.segments:
            s.pieces = self.text.pieces(s)
        step("text")
        self._languages(a, language)
        self._unglue(a)
        step("language")
        self._words(a)
        step("grammar")
        parsed = []
        for s in a.segments:
            units = a.units.get(s.i)
            if units is None:
                continue
            said = self.parser.parse(units, a.tokens_of(s), s.language, s.i, s.kind) if s.kind != HEADING else parsing.Parsed()
            parsed.append((s.i, said.propositions, said.relatives))
            if not said.propositions and s.kind == SENTENCE and not any(u.kind == VG and u.verb and u.verb.finite for u in units):
                s.kind = FRAGMENT if s.text[-1:] in ".!…" else HEADING
        step("parsing")
        self._meanings(a)
        step("meaning")
        a.references = self.coreference.resolve(parsed, a.tokens, [(s.i, s.first, s.last) for s in a.segments])
        a.propositions = [p for _, propositions, _ in parsed for p in propositions]
        step("references")
        self._relations(a)
        step("predicates")
        self._entities(a)
        step("entities")
        a.problems = self.errors.inspect(a)
        self._control(a)
        step("control")
        a.timings["total"] = round(sum(a.timings.values()), 3)
        return a

    def _languages(self, a: Analysis, language: Optional[str]) -> None:
        every = [p.norm for s in a.segments if s.kind != CODE for p in s.pieces]
        a.language_guess = LanguageGuess(language, 1.0, (), "indicata da chi ha dato il testo") if language else self.detector.detect_words(every[:4000], self.usual)
        a.language = a.language_guess.language
        for s in a.segments:
            guess = self.detector.detect_words([p.norm for p in s.pieces], a.language)
            if guess.certain or a.language not in PROFILES:
                s.language, s.language_confidence, s.language_reason = guess.language, guess.confidence, guess.reason
            else:                                                # a short title takes the language of the document, and says so
                s.language, s.language_confidence = a.language, guess.confidence
                s.language_reason = "troppo breve per dirlo: è la lingua del documento"

    def _unglue(self, a: Analysis) -> None:
        """A title printed on the same line as its text: "Le mele Le mele sono frutti…" is a title and a sentence."""
        out: List[Segment] = []
        for s in a.segments:
            at = self._title_end(s) if s.kind in (SENTENCE, LIST_ITEM) and s.language in ("it", "en") else 0
            if at:
                head, rest = s.pieces[:at], s.pieces[at:]
                shared = {"language": s.language, "language_confidence": s.language_confidence, "language_reason": s.language_reason}
                out.append(Segment(len(out), s.start, head[-1].end, a.original[s.start:head[-1].end], HEADING, pieces=head, **shared))
                s = Segment(0, rest[0].start, s.end, a.original[rest[0].start:s.end], s.kind, pieces=rest, **shared)
            s.i = len(out)
            out.append(s)
            if s.kind in (SENTENCE, LIST_ITEM) and self._all_capitals(s):
                s.kind = HEADING
            if len(out) > 1 and out[-2].kind in (SENTENCE, LIST_ITEM) and _BOXES.match(s.text.strip()):
                out[-2].kind = EXERCISE                              # "Linux è un browser. V F"
            if s.kind in (SENTENCE, LIST_ITEM) and (_BOXES.search(s.text) or self.is_exercise(s.text)):
                s.kind = EXERCISE
            if s.kind in (SENTENCE, LIST_ITEM) and _CITATION.search(s.text):
                s.kind = HEADING                                     # "Jain, “A congestion control scheme…”, IEEE Journal, 7 (1986)"
        a.segments = out

    def _all_capitals(self, s: Segment) -> bool:
        """"4.3 Where Data is Stored": every word that counts has its capital, and they are common words."""
        words = [p.norm for p in s.pieces if p.norm[:1].isalpha() and p.norm.lower() not in PROFILES[s.language].function_words] if s.language in PROFILES else []
        common = [w for w in words if w[:1].isupper() and self.morphology.known(w.lower(), s.language) and not self.lexicon.is_name(w)]
        return len(words) > 2 and len(common) > 1 and all(w[:1].isupper() for w in words)

    def _in_title(self, s: Segment, label: str) -> bool:
        """Does the sentence open with a row of capitals that is not a name: "Red Lamps and Blue Lamps Lamps mounted…"?"""
        row = []
        for p in s.pieces:
            if p.norm[:1].islower() and p.norm.lower() not in PROFILES[s.language].function_words:
                break
            row.append(p.norm)
        common = [w for w in row if w[:1].isupper() and self.morphology.known(w.lower(), s.language) and not self.lexicon.is_name(w)]
        # "The Sources List APT uses…": common words with a capital, and then the real subject
        led = len(common) > 1 and len(row) > len(common) and (row[-1].isupper() or self.lexicon.is_name(row[-1])) and row[-1] not in common
        return (len(common) > 3 or led) and len(s.pieces) > len(row) + 2 and any(w in row for w in label.split())

    def _title_end(self, s: Segment) -> int:
        """Where the title ends, 0 when there is none."""
        words, function = [p.norm for p in s.pieces], PROFILES[s.language].function_words
        read = [self.morphology.readings(w, s.language) if w[:1].islower() else () for w in words]
        verb = [any(r.mood in ("ind", "sub", "cnd") and r.person in ("", "3") for r in rs) and not any(r.source == "closed" and r.pos not in ("AUX", "VERB") for r in rs)
                and not (n and words[n - 1].lower() in _ARTICLES) for n, rs in enumerate(read)]      # "aggiungere la ruota": not the verb
        low = [w.lower() for w in words]
        twice = next((k for k in range(2, min(len(words) // 2, 8)) if low[:k] == low[k:2 * k] and words[k][:1].isupper()), 0)
        if twice and not any(verb[:twice]):
            return twice                                             # "Rafting and Canyoning Rafting and canyoning are…"
        for i in range(1, min(len(words) - 2, 14)):
            w, before = words[i], words[i - 1]
            if not (w[:1].isupper() and before[:1].isalpha()):
                continue
            closed = any(r.source == "closed" for r in self.morphology.readings(w.lower(), s.language))
            opens = w.lower() == before.lower() and len(w) > 1 or (w.lower() in function or closed) and not w.isupper() or len(w) == 1 and w in "ILA" and words[i + 1][:1].islower() and words.count(before) < 2
            listed = i >= 3 and all(x[:1].isupper() and self.morphology.known(x.lower(), s.language) and not self.is_name(x) for x in words[:i + 1]) and words[i + 1][:1].islower() and not verb[i + 1]
            if (opens or listed) and any(verb[i + 1:]) and not any(verb[:i]):
                return i
        return 0

    def _words(self, a: Analysis) -> None:
        shown = []
        for s in a.segments:
            s.first = len(a.tokens)
            profile = PROFILES.get(s.language)
            if s.kind == CODE or profile is None or not profile.analysed:
                a.tokens += [Token(s.first + n, p.text, p.start, p.end, p.norm, s.language, lemma=p.norm) for n, p in enumerate(s.pieces)]
            else:
                foreign = self.detector.foreign_words([p.norm for p in s.pieces], s.language)
                for n in range(1, len(s.pieces)):                    # "sleep mode": the second word is foreign too, not the plural of "moda"
                    word, code = s.pieces[n].norm, foreign.get(n - 1, "")
                    if code and n not in foreign and word.islower() and word not in profile.function_words:
                        known = [r for r in self.morphology.readings(word, code) if r.source != "guess"]
                        if known and all(r.pos == "NOUN" for r in known):
                            foreign[n] = code
                found = self.grammar.tag(s.pieces, s.language, foreign, s.first)
                a.tokens += found
                if found:
                    a.units[s.i] = self.grammar.units(found, s.language)
            s.last = len(a.tokens) - 1
            shown.append(normalized_text(s.pieces))
        a.normalized = "\n".join(shown)

    def _meanings(self, a: Analysis) -> None:
        mentions: Dict[int, List[Mention]] = {s.i: self.context.mentions(a.tokens_of(s), s.language, s.i) for s in a.segments if s.i in a.units}
        words = {s.i: words_of(a.tokens_of(s)) for s in a.segments}
        every = set().union(*words.values()) if words else set()
        every |= {w.lower() for w in str(a.metadata.get("title", "")).split()}
        subjects = subject_domains([m for ms in mentions.values() for m in ms])
        for s in a.segments:
            near = set().union(*(words.get(s.i + k, set()) for k in (-2, -1, 1, 2)))
            sure = [m.matches[0].sense for m in mentions.get(s.i, ()) if len(m.matches) == 1]
            for m in mentions.get(s.i, ()):
                r = self.context.resolve(m, a.tokens_of(s), near, every, subjects, str(a.metadata.get("domain", "")), sure)
                r.confidence, _ = self.confidence.value(MEANING, r.level)
                a.senses.append(r)
                term = self.normalizer.normalize(m.text, s.language, r.selected)
                if term.canonical.lower() != m.text.lower():
                    a.terms.append(term)
        for sense in dict.fromkeys(r.selected for r in a.senses if r.selected):
            found = self.lexicon.senses[sense]
            a.synonyms.append({"sense": sense, "canonical": found.label, "definition": found.definition, "domain": found.domain,
                               "terms": found.to_dict()["terms"], "state": found.state, "source": found.source})

    def _relations(self, a: Analysis) -> None:
        names = {r.span: r for r in a.references if r.antecedent}
        for p in a.propositions:
            s = a.segments[p.segment]
            for r in self.predicates.normalize(p, a.tokens_of(s)):
                r.evidence, r.span = s.text, p.span
                if self._in_title(s, r.subject):
                    r.issues.append({"code": "GLUED_TITLE", "message": f"«{r.subject}» può contenere un titolo stampato prima della frase"})
                if s.text.rstrip("»”\"')").endswith("!"):
                    r.issues.append({"code": "EXCLAMATION", "message": "è un'esclamazione: può essere un modo di dire"})
                if s.kind == EXERCISE:
                    r.issues.append({"code": "EXERCISE", "message": "è il testo di un esercizio: può essere falso apposta"})
                r.confidence, _ = self.confidence.value(PREDICATE, r.way)
                for role, phrase in (("subject", p.subject), ("object", p.object)):
                    if phrase is not None and phrase.refers_to is not None:
                        ref = names.get((a.tokens[phrase.first].start, a.tokens[phrase.last].end))
                        named = ref.antecedent if ref else phrase.label
                        for side in ("subject", "object"):
                            if getattr(r, side) == phrase.label and not getattr(r, f"{side}_refers_to"):
                                setattr(r, f"{side}_refers_to", named)
                                break
                a.relations.append(r)

    def _entities(self, a: Analysis) -> None:
        """Names, terms of the lexicon and the two ends of every relation, each once."""
        found: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

        def add(label: str, span: Tuple[int, int], sense: str = "", ambiguous: Sequence[str] = (), named: bool = False) -> None:
            if label in found:
                found[label]["times"] += 1
                return
            meant = self.lexicon.senses.get(sense)
            kind = (meant.type, "named") if meant else stated.get(label) or self.type_of(label)
            link = self.linker.link(label, sense, kind, ambiguous)
            way = "lessico" if meant else {"stated": "detto dal testo", "named": "noto", "provisional": "dalla parola"}.get(kind[1], "sconosciuto")
            value, cases = self.confidence.value(ENTITY, way)
            found[label] = {"mention": label, "span": list(span), "type": kind[0], "certainty": kind[1], "way": way, "sense": sense, "name": named or bool(meant and meant.name),
                            "link": link.to_dict(), "times": 1, "confidence": value, "cases": cases}

        stated: Dict[str, Tuple[str, str]] = {}
        for r in a.relations:                                    # "X è un linguaggio di programmazione" gives X its type
            if r.predicate in ("IS_A", "INSTANCE_OF") and r.asserted and self.type_of(r.subject)[1] == "unknown":
                kind = classify(r.subject, [(r.object, r.evidence)])
                if kind.certainty == "stated":
                    stated[r.subject] = (kind.type, "stated")
        names = self._names(a)
        for m in a.senses:
            if any(first <= m.span[0] and m.span[1] <= last and last - first > m.span[1] - m.span[0] for (first, last), _ in names):
                continue                                         # "Linux" in "Linux Mint": the name is the whole
            add(m.term, m.span, m.selected, [x["label"] for x in m.alternatives] if not m.selected else ())
        for t, group in names:
            add(group, t)
        by_id = {p.id: p for p in a.propositions}
        for r in a.relations:
            p = by_id[r.proposition]
            actions = {x.label for x in (p.subject, p.object) if x is not None and a.tokens[x.head].pos in ("VERB", "AUX")}
            written = {x.label: (a.tokens[x.first].start, a.tokens[x.last].end) for x in (p.subject_whole, p.object_whole, p.subject, p.object) if x is not None}
            for label in (r.subject, r.object):
                if label and label not in found and label not in actions:   # "elaborare fogli elettronici" is something one does
                    at = a.original.find(label, r.span[0], r.span[1] + 1)
                    add(label, (at, at + len(label)) if at >= 0 else written.get(label, r.span))
        a.entities = list(found.values())

    @staticmethod
    def _names(a: Analysis) -> List[Tuple[Tuple[int, int], str]]:
        """Runs of proper names: "Guido van Rossum"."""
        out = []
        for s in a.segments:
            run: List[Token] = []
            for t in [*a.tokens_of(s), None]:
                if t is not None and t.pos == "PROPN":
                    run.append(t)
                    continue
                if run:
                    out.append(((run[0].start, run[-1].end), " ".join(x.norm for x in run).replace("' ", "'")))
                    run = []
        return out

    def _control(self, a: Analysis) -> None:
        unsure = {r.term: [x["label"] for x in r.alternatives] for r in a.senses if r.state != "CLEAR"}
        for n, r in enumerate(a.relations):
            words = [t for t in a.tokens if r.span[0] <= t.start and t.end <= r.span[1] and t.pos in ("NOUN", "PROPN", "VERB", "ADJ")
                     and (t.norm in r.subject.split() or t.norm in r.object.split())]
            verdict = self.control.judge(r, words, unsure)
            a.for_validation.append({"relation": n, "subject": r.subject, "predicate": r.predicate, "object": r.object, "evidence": r.evidence, "span": list(r.span), **verdict})
        ways = {
            LANGUAGE: [language_way(s.language_confidence) for s in a.segments],
            LEMMA: [lemma_way(t) for t in a.tokens if t.pos not in ("PUNCT", "SYM", "X")],
            GRAMMAR: [grammar_way(t) for t in a.tokens if t.pos not in ("PUNCT", "SYM", "X")],
            MEANING: [r.level for r in a.senses if r.level], ENTITY: [e["way"] for e in a.entities],
            PREDICATE: [r.way for r in a.relations], REFERENCE: [r.kind for r in a.references if r.antecedent],
        }
        for component, seen in ways.items():
            a.confidence[component] = [{**self.confidence.describe(component, way), "times": n} for way, n in sorted(Counter(seen).items())]
        a.quality = self.control.assess(a)
        states = []
        if any(w["state"] == LOW_CONFIDENCE for group in a.confidence.values() for w in group):
            states.append(LOW_CONFIDENCE)
        if a.quality["ambiguous_meanings"]:
            states.append(AMBIGUOUS)
        if any(t.source == "guess" and t.pos not in ("PROPN", "X") for t in a.tokens):
            states.append(UNKNOWN_TERM)
        if a.quality["unresolved_references"]:
            states.append("UNRESOLVED_REFERENCE")
        a.quality["states"] = states

    def explain(self, a: Analysis, segment: int) -> Dict[str, Any]:
        """One sentence step by step, for the inspector of the dashboard."""
        s = a.segments[segment]
        inside = [r for r in a.relations if s.start <= r.span[0] < s.end]
        return {
            "original": s.text, "span": [s.start, s.end],
            "grammar": [t.to_dict() for t in a.tokens_of(s)],
            "normalized": normalized_text(s.pieces),
            "terms": [asdict(t) for t in a.terms if t.original in s.text],
            "meanings": [r.to_dict() for r in a.senses if s.start <= r.span[0] < s.end],
            "propositions": [asdict(p) for p in a.propositions if p.segment == segment],
            "relations": [r.to_dict() for r in inside],
            "validation": [v for v in a.for_validation if s.start <= v["span"][0] < s.end],
        }
