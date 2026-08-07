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
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

log = logging.getLogger("aeon.knowledge_summarizer")

DEFAULT_WINDOW_SECONDS = 7 * 24 * 3600.0

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML_RE = re.compile(r"<[^>]+>|\.(?:html?|css|js)(?:\s|$)", re.IGNORECASE)
_LEGAL_RE = re.compile(
    r"©|copyright|tutti i diritti riservati|"
    r"\bp\.?\s*\.?\s*i\.?\s*v\.?\s*a\b|"
    r"\b(?:s\.?\s*\.?\s*r\.?\s*\.?\s*l|s\.?\s*\.?\s*p\.?\s*\.?\s*a)\b",
    re.IGNORECASE,
)
_COOKIE_RE = re.compile(
    r"cookie|informativa\s+(?:sulla\s+)?privacy|privacy\s+policy|accetta",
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

NEWS_MARKERS = (
    "ansa", "repubblica", "la stampa", "tuttosport", "mediaset",
    "giornale", "articolo", "notizie sportive", "risultati live",
    "calciomercato", "esclusiva",
)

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
    re.IGNORECASE,
)
_COPULA_RE = re.compile(
    r"\b([A-Z][\w’'’-]+(?:\s+[A-Z][\w’'’-]+)*)\s+"
    r"(?:è stato|è stata|sono stati|sono state|è stata|era|è)\s+"
    r"(.+?)[.!?]?\s*$",
    re.IGNORECASE,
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

    def acquisition_axes(self) -> Dict[str, int]:
        """Distinct acquisition axes of the report (never a merged number).

        Maps onto the single-source-of-truth status ladder:
            signal       -> semantic signals (emergent, unproven concepts)
            candidate    -> in-flight candidates (all emergent concepts)
            validated    -> concepts that passed validation (non-emergent)
            acquired     -> knowledge learned into the graph, not consolidated
            consolidated -> consolidated knowledge statements (KG-verified set)
            duplicates   -> duplicated items removed during synthesis
            discarded    -> documents/artifacts discarded as noise
        """
        emergent = [c for c in self.new_concepts if c.get("is_emergent")]
        stable = [c for c in self.new_concepts if not c.get("is_emergent")]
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
            "candidate": len(emergent),
            "validated": len(stable),
            "acquired": len(graph_concepts) + len(verified_statements),
            "consolidated": len(self.consolidated_knowledge),
            "duplicates": int(evolution.get("duplicates_removed", 0) or 0),
            "discarded": int(self.documents_discarded or 0),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "new_concepts": self.new_concepts,
            "new_relations": self.new_relations,
            "consolidated_knowledge": self.consolidated_knowledge,
            "acquisition": self.acquisition_axes(),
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
        concepts = summary.new_concepts
        relations = summary.new_relations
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
                "discarded": int(state_axes.get("discarded", 0)),
            }

        if not concepts and not relations and not knowledge:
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

        # Canonical concept section: always rendered when concepts exist.
        if concepts:
            lines.append("## Nuovi concetti")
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

        # Terminology-correct separation of the acquisition axes.
        if signal_labels:
            lines.append("## Segnali semantici")
            lines.append("")
            for label in signal_labels[:8]:
                lines.append(f"• {label}")
            lines.append("")

        if candidate_labels:
            lines.append("## Candidati estratti")
            lines.append("")
            for stmt in candidate_labels[:8]:
                lines.append(f"• {stmt}")
            lines.append("")

        if validated_labels:
            lines.append("## Conoscenze validate")
            lines.append("")
            for label in validated_labels[:8]:
                lines.append(f"• {label}")
            lines.append("")

        if acquired_labels:
            lines.append("## Conoscenze acquisite")
            lines.append("")
            for label in acquired_labels[:8]:
                lines.append(f"• {label}")
            lines.append("")

        # Only KG-verified knowledge is consolidated; rendered only when the
        # state actually backs it (coherence guard above).
        if consolidated_labels:
            lines.append("## Conoscenze consolidate")
            lines.append("")
            for stmt in consolidated_labels[:8]:
                lines.append(f"• {stmt}")
            lines.append("")

        if relations:
            lines.append("## Nuove relazioni scoperte")
            lines.append("")
            for r in relations[:8]:
                lines.append(
                    f"Relazione: {KnowledgeSummaryBuilder._render_relation(r)}"
                )
            lines.append("")

        lines.append("## Assi di acquisizione")
        lines.append("")
        lines.append(f"• Segnali: {acquisition_axes['signal']}")
        lines.append(f"• Candidati: {acquisition_axes['candidate']}")
        lines.append(f"• Validati: {acquisition_axes['validated']}")
        lines.append(f"• Acquisiti: {acquisition_axes['acquired']}")
        lines.append(f"• Consolidati: {acquisition_axes['consolidated']}")
        lines.append(f"• Duplicati: {acquisition_axes['duplicates']}")
        lines.append(f"• Scartati: {acquisition_axes['discarded']}")
        lines.append("")

        lines.append("## Evoluzione cognitiva")
        lines.append("")
        lines.append(f"Concetti aggiunti: {evolution.get('new_concepts', len(concepts))}")
        lines.append(f"Relazioni create: {evolution.get('relations_created', len(relations))}")
        lines.append(f"Categorie sviluppate: {len(summary.categories)}")
        lines.append(
            f"Livello consolidamento: {int(round(summary.consolidation_level * 100))}%"
        )
        lines.append("")

        lines.append("## Limiti attuali")
        lines.append("")
        lines.append(f"• Concetti non ancora consolidati: {evolution.get('incomplete_concepts', 0)}")
        lines.append(f"• Ipotesi aperte: {evolution.get('hypotheses_open', 0)}")
        lines.append(f"• Informazioni duplicate: {evolution.get('duplicates_removed', 0)}")
        if hypotheses:
            for h in hypotheses[:2]:
                lines.append(f"• Ipotesi: {h['content']}")
        return "\n".join(lines)

    @staticmethod
    def _render_relation(r: Dict[str, Any]) -> str:
        source = r.get("source", "")
        relation = r.get("relation", "")
        target = r.get("target", "")
        style = r.get("style", "link")
        if style == "verb" and target:
            return f"{source} → {relation} → {target}"
        if style == "link" and target:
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
        self.time_window_seconds = time_window_seconds
        self.max_concepts = max_concepts
        self.max_relations = max_relations
        self.max_knowledge = max_knowledge
        self.validator = KnowledgeSummaryValidator()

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
        items = self._collect_experiences(window)
        artifacts, usable = self._split_artifacts(items)
        concepts = self._extract_concepts(usable, relax)
        relations = self._extract_relations(usable, concepts, relax)
        knowledge = self._consolidate_knowledge(usable, relations, relax)
        self._enrich_concepts(concepts, usable)
        patterns = self._detect_patterns(concepts, knowledge)
        categories = self._categories(concepts)
        vocab = self._vocabulary()
        hypotheses = self._hypotheses()
        evolution = self._evolution(items, concepts, relations, knowledge)
        last_evolution = _relative_time(items[0].creation_time if items else 0.0)
        id_resolved, resolutions = self._resolve_identifiers(concepts, relations, knowledge)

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
            except Exception:
                pass
            try:
                consolidated = getattr(self.memory, "consolidated", None)
                if consolidated is not None:
                    store = getattr(consolidated, "items", None) or {}
                    iterable = store.values() if isinstance(store, dict) else list(store)
                    for i in iterable:
                        if not cutoff or (getattr(i, "creation_time", 0) or 0) >= cutoff:
                            items.append(i)
            except Exception:
                pass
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
                usable.append(i)
        return artifacts, usable

    @staticmethod
    def _is_artifact(content: str) -> bool:
        if not content or len(content) < 20:
            return True
        if _URL_RE.search(content):
            return True
        if _HTML_RE.search(content):
            return True
        if _LEGAL_RE.search(content):
            return True
        if _COOKIE_RE.search(content):
            return True
        if _SOCIAL_RE.search(content):
            return True
        if _QA_RE.match(content):
            return True
        if _SELFREQ_RE.search(content):
            return True
        if _INTERNAL_RE.search(content):
            return True
        if _SITE_HEADER_RE.match(content):
            return True
        if any(m in content.lower() for m in NEWS_MARKERS):
            return True
        if content.count("|") >= 2:
            return True
        return False

    # ── phase 2+4: extract concepts and compute frequency ─────────

    def _extract_concepts(self, items: List[Any], relax: bool) -> List[Dict[str, Any]]:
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

        concepts: List[Dict[str, Any]] = []
        for key, meta in pool.items():
            occ = 0
            sources = set()
            conf_sum = 0.0
            newest = 0.0
            for item, text in zip(items, contents):
                if key in text.lower():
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
        except Exception:
            pass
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
            if len(low) < 3 or low in _PROPRIETY or low in seen:
                continue
            prev = text[:m.start()].rstrip()
            if not prev or prev[-1] in ".!?;:":
                continue
            seen.add(low)
            nouns.append(tok)
        return nouns[:8]

    def _domain_keywords(self, text: str) -> List[str]:
        low = text.lower()
        found: List[str] = []
        for kw in self._all_bucket_keywords():
            if kw in low and kw not in found:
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
            key = (source.lower(), target.lower(), relation.lower())
            entry = agg.get(key)
            if entry is None:
                agg[key] = {
                    "source": best(source),
                    "relation": relation,
                    "target": best(target) if target else "",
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
            content = _norm_ws(getattr(item, "content", "") or "")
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
            #  - graph links need both endpoints validated as concepts
            #  - statement-parsed relations (verb/copula) carry semantic
            #    context by construction, only weight is required
            both_known = (entry["source"].lower() in label_map
                          and entry["target"].lower() in label_map)
            from_statement = entry.get("style") in ("verb", "copula")
            if weight < (0.22 if relax else 0.30):
                continue
            if from_statement or both_known or entry["sources"] >= 2:
                relations.append(entry)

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
        except Exception:
            pass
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
        except Exception:
            pass
        return out

    def _verb_relations(self, content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = _VERB_RE.search(content)
        if m:
            subject = m.group(1).strip()
            if not self._valid_subject(subject):
                return out
            verb = m.group(2).strip()
            target = m.group(3).strip()
            target = _cut_sentence(target)
            target = _LEAD_ARTICLE_RE.sub("", target)
            if len(target) >= 3:
                out.append((subject, {
                    "relation": verb,
                    "target": target[:60],
                    "strength": 0.7,
                }))
        return out

    def _copula_relations(self, content: str) -> List[Tuple[str, Dict[str, Any]]]:
        out: List[Tuple[str, Dict[str, Any]]] = []
        m = _COPULA_RE.search(content)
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
                "relation": predicate[:60],
                "target": _norm_ws(target)[:60],
                "strength": 0.6,
            }))
            return out
        out.append((subject, {
            "relation": predicate[:60],
            "target": "",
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
        return first not in _PROPRIETY

    # ── concept enrichment (definition / category / examples) ─────

    def _enrich_concepts(self, concepts: List[Dict[str, Any]],
                         items: List[Any]) -> None:
        statements = [_norm_ws(getattr(i, "content", "") or "") for i in items]
        for c in concepts:
            low = re.escape(c["label"].lower())
            pattern = re.compile(rf"\b{low}\b")
            definition = ""
            examples: List[str] = []
            for s in statements:
                if pattern.search(s.lower()):
                    if not definition:
                        definition = s
                    examples.append(s[:120])
            c["definition"] = definition[:200]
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
                relation = r.get("relation", "")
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
            except Exception:
                pass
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
            except Exception:
                pass
        if self.language_cognition is not None:
            try:
                v = getattr(self.language_cognition, "vocabulary", None) or {}
                keys = v.keys() if isinstance(v, dict) else list(v)
                words.extend(keys)
            except Exception:
                pass
        seen: List[str] = []
        for w in words:
            w = str(w)
            if w and w not in seen:
                seen.append(w)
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
            except Exception:
                pass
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
            except Exception:
                pass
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
            except Exception:
                pass
        hypotheses_open = 0
        if self.thought_engine is not None:
            try:
                hypotheses_open = sum(
                    1 for t in (getattr(self.thought_engine, "thoughts", None) or [])
                    if not getattr(t, "resolved", False)
                )
            except Exception:
                pass
        return {
            "new_concepts": len(concepts),
            "knowledge_consolidated": len(knowledge),
            "relations_created": sum(1 for r in relations if r.get("sources", 1) <= 1),
            "relations_strengthened": sum(
                1 for r in relations if r.get("sources", 0) >= 2 or r.get("weight", 0) >= 0.7),
            "beliefs_updated": beliefs_updated,
            "hypotheses_open": hypotheses_open,
            "incomplete_concepts": sum(
                1 for c in concepts if c.get("confidence", 0) < 0.5 or c.get("is_emergent")),
            "duplicates_removed": self._duplicates_count(items),
        }

    @staticmethod
    def _duplicates_count(items: List[Any]) -> int:
        keys: set = set()
        duplicates = 0
        for i in items:
            content = _norm_ws(getattr(i, "content", "") or "")
            if not content:
                continue
            key = content[:80].lower()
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
            except Exception:
                pass
        kg = self._kg()
        if kg is not None:
            try:
                for nid, n in (getattr(kg, "nodes", None) or {}).items():
                    if getattr(n, "label", ""):
                        lookup[str(nid)] = str(n.label)
            except Exception:
                pass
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
            extra={"discarded": ks.documents_discarded,
                   "covered_experiences": ks.covered_experiences},
        )
        log.info(
            "SummaryConfidence",
            extra={"confidence_cognitive": ks.confidence,
                   "valid": ks.valid},
        )
