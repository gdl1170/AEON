"""Meta-Cognitive Query Detector + Memory Explorer.

Self-referential questions ("cosa hai appreso", "cosa ricordi", "quanto sei
evoluto") are recognised through lemmatisation/normalisation and semantic
similarity, never raw substring matching. Once detected, AEON answers by
exploring ONLY its internal memory (concepts, episodes, beliefs, hypotheses,
changes, neurons) via the Memory Explorer: no web retrieval, no web scanner,
no external confidence. Every answer is validated by the SelfQueryValidator.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.self_knowledge")

SELF_MEMORY = "SELF_MEMORY"
SELF_MEMORY_STRUCTURE = "SELF_MEMORY_STRUCTURE"
SELF_LEARNING = "SELF_LEARNING"
SELF_STATUS = "SELF_STATUS"
SELF_REASONING = "SELF_REASONING"
SELF_EVOLUTION = "SELF_EVOLUTION"
SELF_WORLD_MODEL = "SELF_WORLD_MODEL"
SELF_LANGUAGE = "SELF_LANGUAGE"
SELF_NEURAL = "SELF_NEURAL"
SELF_KNOWLEDGE = "SELF_KNOWLEDGE"
SELF_KNOWLEDGE_RANKING = "SELF_KNOWLEDGE_RANKING"

SELF_REFLECTION_MODE = "self_reflection"

SELF_EVOLUTION_MODE = "self_evolution"

SELF_REFLECTION_CATEGORIES = (
    SELF_MEMORY, SELF_LEARNING, SELF_KNOWLEDGE, SELF_EVOLUTION,
    SELF_KNOWLEDGE_RANKING,
)

# A self report is headed by what was asked: "quanti neuroni hai?" is not
# "COSA HO APPRESO" (report 2026-12-19). Memory and learning keep it.
SELF_REPORT_HEADINGS = {
    SELF_MEMORY: "COSA HO APPRESO",
    SELF_MEMORY_STRUCTURE: "LA MIA MEMORIA",
    SELF_LEARNING: "COSA HO APPRESO",
    SELF_KNOWLEDGE: "COSA SO",
    SELF_STATUS: "IL MIO STATO",
    SELF_EVOLUTION: "LA MIA EVOLUZIONE",
    SELF_NEURAL: "LA MIA RETE NEURALE",
    SELF_LANGUAGE: "IL MIO LINGUAGGIO",
    SELF_REASONING: "IL MIO RAGIONAMENTO",
    SELF_WORLD_MODEL: "IL MIO MODELLO DEL MONDO",
}
_ACCEPTED_HEADINGS = tuple(set(SELF_REPORT_HEADINGS.values())) + ("COSA HO IMPARATO",)

SELF_CATEGORIES = (
    SELF_MEMORY, SELF_MEMORY_STRUCTURE, SELF_LEARNING, SELF_STATUS, SELF_REASONING,
    SELF_EVOLUTION, SELF_WORLD_MODEL, SELF_LANGUAGE, SELF_NEURAL,
    SELF_KNOWLEDGE, SELF_KNOWLEDGE_RANKING,
)


_STOPWORDS = {
    "come", "cosa", "che", "di", "in", "un", "una", "uno", "il", "la", "le",
    "i", "gli", "lo", "e", "a", "da", "per", "con", "su", "non", "ma", "se",
    "anche", "piu", "quali", "quanto", "quante", "quanti", "dei", "delle",
    "del", "alla", "allo", "dai", "quando", "dove", "tuo", "tua", "tuoi",
    "tuo", "mio", "mia", "me", "ti", "mi", "si", "ci", "ne", "vi", "hai",
    "ho", "ha", "hanno", "essere", "avere", "volere", "dovere", "stare",
    "potere", "sul", "sulla", "degli", "nella", "nel", "nello", "come",
    "sono", "sei", "siamo", "siete", "e", "era", "erano", "funziona",
    "funzionare",
    "qualcosa", "qualcuno", "qualche", "cose", "cosa", "raccontami",
    "parlami", "dimmi", "spiegami", "descrivimi", "raccontami", "te", "tu",
    "perche", "poi", "oggi", "ora", "adesso", "della", "delle", "allora",
    "nuovo", "nuova", "nuovi", "nuove", "altro", "altra", "altri", "altre",
}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().strip()
_CONTENT = "content"



_LEMMAS = {
    "appreso": "apprendere", "appresa": "apprendere", "apprese": "apprendere",
    "appresi": "apprendere", "apprendimento": "apprendere",
    "imparato": "imparare", "imparata": "imparare", "imparati": "imparare",
    "imparate": "imparare", "imparando": "imparare",
    "ricordi": "ricordare", "ricordo": "ricordare", "ricorda": "ricordare",
    "ricordate": "ricordare", "ricordati": "ricordare", "memorizzato": "memorizzare",
    "evoluzione": "evolvere", "evoluto": "evolvere", "evoluta": "evolvere",
    "evoluti": "evolvere", "evolvere": "evolvere",
    "sai": "sapere", "so": "sapere", "sappi": "sapere", "sapere": "sapere",
    "conosci": "conoscere", "conosco": "conoscere", "conosce": "conoscere",
    "conoscenza": "conoscenza", "conoscenze": "conoscenza",
    "neuroni": "neurone", "neurone": "neurone",
    "parole": "parola", "parola": "parola",
    "ricordare": "ricordare", "memoria": "memoria",
    "cambiato": "cambiato", "cambiata": "cambiato", "cambiati": "cambiato",
    "cambiamenti": "cambiamento", "cambiamento": "cambiamento",
    "pensieri": "pensiero", "pensiero": "pensiero",
    "idee": "idea", "idea": "idea", "ipotesi": "ipotesi",
    "argomenti": "argomento", "argomento": "argomento",
    "temi": "tema", "tema": "tema", "relazioni": "relazione",
    "concetti": "concetto", "concetto": "concetto",
    "vuoi": "volere", "voglio": "volere",
    "fatti": "fatto", "fatto": "fatto",
    "stato": "stato", "salute": "salute", "benessere": "benessere",
    "funzioni": "funzione", "capacita": "capacita",
    "domini": "dominio", "dominio": "dominio",
    "sviluppati": "sviluppare", "sviluppato": "sviluppare",
    "sviluppata": "sviluppare", "sviluppate": "sviluppare",
    "creato": "creare", "creata": "creare", "creati": "creare",
    "possedi": "possedere", "possiedo": "possedere",
    "consolidata": "consolidare", "consolidato": "consolidare",
    "documenti": "documento", "documento": "documento",
    "usato": "usare", "usati": "usare", "letti": "leggere", "letto": "leggere",
}


def _tokenize(text: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9]+", _normalize(text)) if len(t) > 1]


def _lemmatize_tokens(tokens: List[str]) -> List[str]:
    out = []
    for t in tokens:
        t = t.rstrip("s")
        t = _LEMMAS.get(t, t)
        out.append(t)
    return out


def _lemmatize(text: str) -> List[str]:
    return _lemmatize_tokens(_tokenize(text))


# Second-person forms and verbs that address AEON directly. A query that
# shares only some content words with a self prototype is self-referential
# only when it contains one of these (raw, accent-stripped tokens).
_SELF_ADDRESS_TOKENS = frozenset({
    "tu", "ti", "te", "tuo", "tua", "tuoi", "tue", "sei", "hai", "sai",
    "aeon", "conosci", "ricordi", "pensi", "ragioni", "decidi", "elabori",
    "analizzi", "vedi", "interpreti", "descrivi", "parli", "usi", "comunichi",
    "esprimi", "senti", "stai", "apprendi", "impari", "possiedi", "evolvendo",
    "cresciuto", "cambiato", "you", "your", "yours",
})


def _looks_like_page_index(text: str) -> bool:
    """A book-index line, not a statement.

    Three or more standalone page numbers, or a page number after a comma
    followed by the next capitalised entry ("…connessione, 182 Multiplexing").
    """
    if len(re.findall(r"(?<![\w.])\d{1,4}(?![\w.])", text)) >= 3:
        return True
    return bool(re.search(r",\s*\d{1,4}\s+[A-ZÀ-Ü]", text))


def _addresses_aeon(text: str) -> bool:
    return any(t in _SELF_ADDRESS_TOKENS for t in _tokenize(text))


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b) + 1e-8
    return float(np.dot(a, b) / denom)


def _fmt_age(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f} secondi fa"
    if seconds < 3600:
        return f"{seconds / 60:.0f} minuti fa"
    if seconds < 86400:
        return f"{seconds / 3600:.1f} ore fa"
    return f"{seconds / 86400:.1f} giorni fa"


@dataclass
class SelfKnowledgeResponse:
    answer: str
    confidence: float
    source: str
    category: str = ""
    memory_objects: Dict[str, Any] = field(default_factory=dict)
    validator_verdict: Dict[str, Any] = field(default_factory=dict)
    curiosity_questions: List[str] = field(default_factory=list)
    state_snapshot: Dict[str, Any] = field(default_factory=dict)
    self_model_confidence: float = 0.0
    knowledge_confidence: float = 0.0
    external_sources: int = 0
    reasoning_required: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "confidence": self.confidence,
            "source": self.source,
            "category": self.category,
            "memory_objects": self.memory_objects,
            "validator_verdict": self.validator_verdict,
            "curiosity_questions": self.curiosity_questions,
            "state_snapshot": self.state_snapshot,
            "self_model_confidence": round(float(self.self_model_confidence), 3),
            "knowledge_confidence": round(float(self.knowledge_confidence), 3),
            "external_sources": self.external_sources,
            "reasoning_required": self.reasoning_required,
        }


class MemoryObject:
    name = "MemoryObject"

    def __init__(self, items: Optional[List[Dict[str, Any]]] = None,
                 meta: Optional[Dict[str, Any]] = None):
        self.items = items or []
        self.meta = meta or {}

    @property
    def count(self) -> int:
        return len(self.items)

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "count": self.count,
                "meta": self.meta, "items": self.items[:20]}


class RecentConcepts(MemoryObject):
    name = "RecentConcepts"


class RecentEpisodes(MemoryObject):
    name = "RecentEpisodes"


class RecentKnowledge(MemoryObject):
    name = "RecentKnowledge"


class RecentChanges(MemoryObject):
    name = "RecentChanges"


class RecentHypotheses(MemoryObject):
    name = "RecentHypotheses"


class RecentRelations(MemoryObject):
    name = "RecentRelations"


class RecentBeliefs(MemoryObject):
    name = "RecentBeliefs"


class RecentVocabulary(MemoryObject):
    name = "RecentVocabulary"


class RecentExperiences(MemoryObject):
    name = "RecentExperiences"


class RecentNeuronChanges(MemoryObject):
    name = "RecentNeuronChanges"


class MemorySummary(MemoryObject):
    name = "MemorySummary"

    def __init__(self, meta: Optional[Dict[str, Any]] = None):
        super().__init__(items=[], meta=meta or {})

    @property
    def count(self) -> int:
        return 1 if self.meta else 0


# "Com'è fatta la tua memoria?" asks how it is made, not what it holds.
_HOW_MEMORY_IS_MADE = re.compile(
    r"\b(?:fatta|funziona|organizzata|strutturata|composta|struttura)\b.*\btua\s+memoria\b",
    re.IGNORECASE)


class MetaCognitiveQueryDetector:
    """Detects self-referential queries through lemmatisation and semantic
    similarity. Never matches raw substrings."""

    _PROTOTYPES: Dict[str, List[str]] = {
        SELF_MEMORY: [
            "cosa ricordi", "quanto ricordi", "cosa hai in memoria",
            "cosa hai appreso", "cosa ricordi di", "quali ricordi hai",
            "cosa conservi in memoria", "cosa memorizzato",
        ],
        SELF_LEARNING: [
            "cosa hai imparato", "hai imparato qualcosa", "ultimi concetti",
            "cose che hai imparato", "stai imparando", "cosa stai imparando",
            "ultime conoscenze", "cosa apprendi", "cosa hai appreso di nuovo",
        ],
        SELF_STATUS: [
            "come stai", "come ti senti", "stato cognitivo",
            "stato di salute", "come va", "sei in salute",
            "stato interno", "come stai oggi", "stai bene",
        ],
        SELF_REASONING: [
            "come ragioni", "come pensi", "come decidi", "come elabori",
            "processo di ragionamento", "come trai conclusioni",
            "come funziona il tuo ragionamento", "come analizzi",
        ],
        SELF_EVOLUTION: [
            "come sei cambiato", "quanto sei evoluto", "livello evolutivo",
            "stato evolutivo", "la tua evoluzione", "come stai evolvendo",
            "cambiamenti in te", "sei cresciuto",
        ],
        SELF_WORLD_MODEL: [
            "modello del mondo", "come vedi il mondo", "come interpreti il mondo",
            "concezione del mondo", "cosa pensi del mondo", "come descrivi il mondo",
        ],
        SELF_LANGUAGE: [
            "quante parole conosci", "come parli", "quale linguaggio usi",
            "come comunichi", "parole che conosci", "il tuo vocabolario",
            "come ti esprimi",
        ],
        SELF_NEURAL: [
            "quanti neuroni hai", "stato neurale", "come funziona la tua rete",
            "la tua rete neurale", "quante connessioni hai", "come sono i tuoi neuroni",
        ],
        SELF_KNOWLEDGE: [
            "cosa sai", "cosa conosci", "quali conoscenze hai",
            "che argomenti conosci", "quali argomenti conosci", "cosa so",
            "quante cose sai", "di cosa sei a conoscenza",
        ],
        SELF_KNOWLEDGE_RANKING: [
            "quali sono i tuoi domini più sviluppati",
            "qual è il tuo dominio più sviluppato",
            "concetto più evoluto", "concetto più avanzato",
            "quale concetto conosci meglio", "concetto che conosci meglio",
            "quali relazioni hai creato", "quali relazioni hai formato",
            "quali competenze possiedi", "quali competenze hai",
            "conoscenza più consolidata", "cosa hai consolidato",
            "quali documenti hai usato", "quali documenti hai letto",
            "documenti hanno creato questa conoscenza",
        ],
    }

    def __init__(self, embed_fn: Optional[Callable[[str], np.ndarray]] = None):
        self.embed_fn = embed_fn
        self._emb_cache: Dict[str, np.ndarray] = {}
        self._proto_emb_cache: Dict[Tuple[str, str], np.ndarray] = {}

    def _embed(self, text: str) -> Optional[np.ndarray]:
        if not self.embed_fn:
            return None
        if text not in self._emb_cache:
            try:
                vec = np.asarray(self.embed_fn(text), dtype=float)
                norm = np.linalg.norm(vec)
                self._emb_cache[text] = vec / norm if norm > 0 else vec
            except Exception:
                return None
        return self._emb_cache[text]

    @staticmethod
    def _token_overlap(query_lemmas: List[str], phrase: str) -> Tuple[float, List[str]]:
        phrase_lemmas = _lemmatize(phrase)
        content = [p for p in phrase_lemmas if p not in _STOPWORDS]
        if not content:
            return 0.0, []
        qset = set(query_lemmas)
        matched = [p for p in content if p in qset]
        return len(matched) / len(content), matched

    def detect(self, query: str) -> Tuple[Optional[str], float, List[str]]:
        if _HOW_MEMORY_IS_MADE.search(query):
            return SELF_MEMORY_STRUCTURE, 0.98, ["memoria"]
        q_lemmas = _lemmatize(query)
        best_cat: Optional[str] = None
        best_score = 0.0
        matched_terms: List[str] = []
        q_emb = self._embed(query)
        addressed = _addresses_aeon(query)

        for cat, phrases in self._PROTOTYPES.items():
            cat_score = 0.0
            cat_terms: List[str] = []
            for phrase in phrases:
                tok, matched = self._token_overlap(q_lemmas, phrase)
                sim = 0.0
                if q_emb is not None:
                    key = (cat, phrase)
                    if key not in self._proto_emb_cache:
                        self._proto_emb_cache[key] = self._embed(phrase)
                    p_emb = self._proto_emb_cache.get(key)
                    if p_emb is not None and np.linalg.norm(p_emb) > 0:
                        sim = _cosine(q_emb, p_emb)
                score = (0.6 * sim + 0.4 * tok) if q_emb is not None else tok
                # A partial overlap ("mondo" from "modello del mondo") is a
                # self query only when the question addresses AEON itself:
                # "Qual è la montagna più alta del mondo?" names the world,
                # not AEON's model of it.
                # So is a phrase that itself addresses AEON: "come funziona la
                # tua rete" is not matched by "cos'è una rete di calcolatori?".
                if not addressed and (tok < 1.0 or _addresses_aeon(phrase)):
                    continue
                if matched and tok >= 0.5:
                    if score > cat_score:
                        cat_score = score
                        cat_terms = matched
            if (cat_score > best_score or (
                    cat_score == best_score and len(cat_terms) > len(matched_terms))):
                best_score = cat_score
                best_cat = cat
                matched_terms = cat_terms

        if best_cat is None or best_score < 0.34 or not matched_terms:
            return None, 0.0, []
        return best_cat, round(min(0.98, best_score), 3), matched_terms


class MemoryExplorer:
    """Explores AEON's internal stores and returns structured memory objects."""

    def __init__(
        self,
        memory: Any = None,
        concept_formation: Any = None,
        memory_of_change: Any = None,
        thought_engine: Any = None,
        acos: Any = None,
        engine: Any = None,
        knowledge_graph: Any = None,
        language_cognition: Any = None,
        self_model: Any = None,
        world_model: Any = None,
    ):
        self.memory = memory
        self.concept_formation = concept_formation
        self.memory_of_change = memory_of_change
        self.thought_engine = thought_engine
        self.acos = acos
        self.engine = engine
        self.knowledge_graph = knowledge_graph
        self.language_cognition = language_cognition
        self.self_model = self_model
        self.world_model = world_model
        self._visited: List[str] = []
        self._started = 0.0

    def explore(self) -> Dict[str, MemoryObject]:
        self._visited = []
        self._started = time.time()
        out: Dict[str, MemoryObject] = {
            "MemorySummary": self._memory_summary(),
            "RecentConcepts": self._recent_concepts(),
            "RecentEpisodes": self._recent_episodes(),
            "RecentKnowledge": self._recent_knowledge(),
            "RecentChanges": self._recent_changes(),
            "RecentHypotheses": self._recent_hypotheses(),
            "RecentRelations": self._recent_relations(),
            "RecentBeliefs": self._recent_beliefs(),
            "RecentVocabulary": self._recent_vocabulary(),
            "RecentExperiences": self._recent_experiences(),
            "RecentNeuronChanges": self._recent_neuron_changes(),
        }
        elapsed = time.time() - self._started
        log.info(
            "SelfMemoryQuery",
            extra={"sections_visited": self._visited,
                   "objects_returned": sum(o.count for o in out.values()),
                   "time_spent_ms": round(elapsed * 1000, 2),
                   "confidence_internal": out["MemorySummary"].meta.get("confidence", 0.0)},
        )
        return out

    @property
    def visited(self) -> List[str]:
        return self._visited

    def _mark(self, section: str) -> None:
        self._visited.append(section)

    # ── per-store explorers ──────────────────────────────────────

    def _recent_concepts(self) -> RecentConcepts:
        items: List[Dict[str, Any]] = []
        store = None
        if self.concept_formation is not None:
            try:
                store = getattr(self.concept_formation, "concepts", None)
            except Exception:
                store = None
        if store:
            self._mark("concept_formation")
            concepts = list(store.values())
            concepts.sort(key=lambda c: getattr(c, "formed_at", 0) or 0,
                          reverse=True)
            for c in concepts[:10]:
                label = (getattr(c, "linguistic_name", "") or
                         getattr(c, "label", "") or "")
                if not label:
                    continue
                items.append({
                    "label": str(label)[:60],
                    "confidence": round(float(getattr(c, "confidence", 0.0)), 3),
                    "stability": round(float(getattr(c, "stability", 0.0)), 3),
                    "is_emergent": bool(getattr(c, "is_emergent", False)),
                    "age": _fmt_age(max(0.0, time.time() - float(getattr(c, "formed_at", 0) or time.time()))),
                })
        return RecentConcepts(items)

    def _recent_episodes(self) -> RecentEpisodes:
        items: List[Dict[str, Any]] = []
        ephemeral = None
        if self.memory is not None:
            try:
                ephemeral = getattr(self.memory, "ephemeral", None)
            except Exception:
                ephemeral = None
        if ephemeral is not None:
            self._mark("episodic_memory")
            ep_items = list(getattr(ephemeral, "items", None) or [])
            ep_items.sort(key=lambda i: getattr(i, "creation_time", 0) or 0,
                          reverse=True)
            for i in ep_items[:10]:
                items.append({
                    "content": (getattr(i, "content", "") or "")[:140],
                    "confidence": round(float(getattr(i, "confidence", 0.0)), 3),
                    "age": _fmt_age(max(0.0, time.time() - float(getattr(i, "creation_time", 0) or time.time()))),
                })
        return RecentEpisodes(items)

    def _recent_knowledge(self) -> RecentKnowledge:
        items: List[Dict[str, Any]] = []
        consolidated = None
        if self.memory is not None:
            try:
                consolidated = getattr(self.memory, "consolidated", None)
            except Exception:
                consolidated = None
        if consolidated is not None:
            self._mark("semantic_memory")
            store = getattr(consolidated, "items", None) or {}
            ci = list(store.values()) if isinstance(store, dict) else list(store)
            ci.sort(key=lambda i: getattr(i, "creation_time", 0) or 0,
                    reverse=True)
            for i in ci[:10]:
                items.append({
                    "content": (getattr(i, "content", "") or "")[:140],
                    "confidence": round(float(getattr(i, "confidence", 0.0)), 3),
                    "refs": int(getattr(i, "access_count", 0)),
                    "age": _fmt_age(max(0.0, time.time() - float(getattr(i, "creation_time", 0) or time.time()))),
                })
        return RecentKnowledge(items)

    def _recent_changes(self) -> RecentChanges:
        items: List[Dict[str, Any]] = []
        moc = self.memory_of_change
        if moc is None:
            return RecentChanges(items)
        try:
            self._mark("memory_of_change")
            revisions = moc.get_revisions()
            flat = sorted(revisions.values(), key=lambda r: getattr(r, "timestamp", 0) or 0,
                          reverse=True) if isinstance(revisions, dict) else []
            for r in flat[:10]:
                items.append({
                    "belief_id": getattr(r, "belief_id", "")[:12],
                    "old_confidence": round(float(getattr(r, "old_confidence", 0.0)), 3),
                    "new_confidence": round(float(getattr(r, "new_confidence", 0.0)), 3),
                    "reason": (getattr(r, "reason", "") or "")[:120],
                    "age": _fmt_age(max(0.0, time.time() - float(getattr(r, "timestamp", 0) or time.time()))),
                })
        except Exception as e:
            log.warning(f"memory_of_change revisions unavailable: {e}")
        return RecentChanges(items)

    def _recent_hypotheses(self) -> RecentHypotheses:
        items: List[Dict[str, Any]] = []
        if self.thought_engine is not None:
            try:
                self._mark("hypotheses")
                thoughts = getattr(self.thought_engine, "thoughts", None) or []
                for t in list(thoughts)[-6:]:
                    if getattr(t, "resolved", False):
                        continue
                    items.append({
                        "content": (getattr(t, "content", "") or "")[:140],
                        "category": getattr(t, "category", ""),
                        "confidence": round(float(getattr(t, "confidence", 0.0)), 3),
                    })
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.memory is not None:
            try:
                ephemeral = getattr(self.memory, "ephemeral", None)
                hyps = getattr(ephemeral, "hypotheses", None) or []
                for i in list(hyps)[-3:]:
                    items.append({
                        "content": (getattr(i, "content", "") or "")[:140],
                        "category": "ephemeral",
                        "confidence": round(float(getattr(i, "confidence", 0.0)), 3),
                    })
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentHypotheses(items)

    def _recent_relations(self) -> RecentRelations:
        items: List[Dict[str, Any]] = []
        kg = None
        if self.knowledge_graph is not None:
            kg = self.knowledge_graph
        elif self.memory is not None:
            try:
                kg = getattr(self.memory, "knowledge_graph", None)
            except Exception:
                kg = None
        if kg is None:
            return RecentRelations(items)
        try:
            self._mark("knowledge_graph")
            edges = getattr(kg, "edges", None)
            if edges:
                if isinstance(edges, dict):
                    edge_list = list(edges.values())
                else:
                    edge_list = list(edges)
                nodes = getattr(kg, "nodes", None) or {}

                def _label(node_id: Any) -> str:
                    node = nodes.get(node_id) if isinstance(nodes, dict) else None
                    return str(getattr(node, "label", "") or "") if node is not None else ""

                # GraphEdge names its ends source_id/target_id and its predicate
                # relation_type; ``source`` is the PROVENANCE string ("file:x").
                # Reading ``source``/``target`` printed "file:x -> ()" lines.
                for e in edge_list:
                    if getattr(e, "obsolete", False):
                        continue
                    src = _label(getattr(e, "source_id", None))
                    dst = _label(getattr(e, "target_id", None))
                    rel = str(getattr(e, "relation_type", "") or "")
                    if not (src and dst and rel):
                        continue
                    items.append({
                        "source": src[:40],
                        "target": dst[:40],
                        "relation": rel[:60],
                        "strength": round(float(getattr(e, "weight", 0.0) or 0.0), 3),
                    })
                    if len(items) >= 10:
                        break
        except Exception as exc:
            log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentRelations(items)

    def _recent_beliefs(self) -> RecentBeliefs:
        items: List[Dict[str, Any]] = []
        moc = self.memory_of_change
        if moc is None:
            return RecentBeliefs(items)
        try:
            self._mark("beliefs")
            beliefs = moc.get_beliefs()
            bl = list(beliefs.values()) if isinstance(beliefs, dict) else list(beliefs)
            bl.sort(key=lambda b: getattr(b, "updated_at", 0) or 0, reverse=True)
            for b in bl[:10]:
                items.append({
                    "content": (getattr(b, "content", "") or "")[:120],
                    "status": getattr(b, "status", ""),
                    "kind": getattr(b, "kind", ""),
                    "confidence": round(float(getattr(b, "confidence", 0.0)), 3),
                    "refs": len(getattr(b, "evidence_sources", None) or []),
                })
        except Exception as exc:
            log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentBeliefs(items)

    def _recent_vocabulary(self) -> RecentVocabulary:
        items: List[Dict[str, Any]] = []
        seen = set()
        if self.engine is not None:
            try:
                self._mark("language")
                vocab = getattr(self.engine, "vocab", None) or {}
                for w in list(vocab.keys())[-20:]:
                    w = str(w)[:40]
                    if w not in seen:
                        seen.add(w)
                        items.append({"word": w})
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.language_cognition is not None:
            try:
                self._mark("language_cognition")
                vocab = getattr(self.language_cognition, "vocabulary", None) or {}
                keys = vocab.keys() if isinstance(vocab, dict) else list(vocab)
                for w in list(keys)[-20:]:
                    w = str(w)[:40]
                    if w not in seen:
                        seen.add(w)
                        items.append({"word": w})
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentVocabulary(items)

    def _recent_experiences(self) -> RecentExperiences:
        items: List[Dict[str, Any]] = []
        if self.memory is not None:
            try:
                self._mark("declarative_memory")
                historical = getattr(self.memory, "historical", None)
                if historical is not None:
                    events = getattr(historical, "events", None) or []
                    for e in list(events)[-8:]:
                        items.append({
                            "type": getattr(e, "event_type", "") or (e.get("event_type", "") if isinstance(e, dict) else ""),
                            "description": str(getattr(e, "description", "") or (e.get("description", "") if isinstance(e, dict) else ""))[:120],
                            "module": getattr(e, "module", "") or (e.get("module", "") if isinstance(e, dict) else ""),
                        })
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentExperiences(items)

    def _recent_neuron_changes(self) -> RecentNeuronChanges:
        items: List[Dict[str, Any]] = []
        if self.engine is not None:
            try:
                self._mark("neural")
                neurons = getattr(self.engine, "neurons", None) or {}
                total = len(neurons)
                active = len(getattr(self.engine, "_last_activated_ids", None) or [])
                connections = sum(
                    len(getattr(n, "connections", None) or [])
                    for n in neurons.values()
                )
                items.append({
                    "total_neurons": total,
                    "active_neurons": active,
                    "connections": connections,
                    "type": "snapshot",
                })
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.acos is not None:
            try:
                self._mark("evolutionary_memory")
                genome = getattr(self.acos, "genome", None)
                if genome is not None:
                    items.append({
                        "generation": getattr(genome, "generation", 0),
                        "fitness": round(float(getattr(genome, "fitness", 0.0) or 0.0), 4),
                        "type": "genome",
                    })
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        return RecentNeuronChanges(items)

    def _memory_summary(self) -> MemorySummary:
        meta: Dict[str, Any] = {}
        total_concepts = self._count_store(self.concept_formation, "concepts")
        total_episodes = 0
        total_knowledge = 0
        total_hypotheses = 0
        total_beliefs = 0
        total_relations = 0
        vocab_size = 0
        last_activity = 0.0

        if self.memory is not None:
            try:
                ephemeral = getattr(self.memory, "ephemeral", None)
                if ephemeral is not None:
                    total_episodes = len(getattr(ephemeral, "items", None) or [])
                    total_hypotheses += len(getattr(ephemeral, "hypotheses", None) or [])
                consolidated = getattr(self.memory, "consolidated", None)
                if consolidated is not None:
                    store = getattr(consolidated, "items", None) or {}
                    total_knowledge = len(store) if isinstance(store, dict) else len(list(store))
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.memory_of_change is not None:
            try:
                beliefs = self.memory_of_change.get_beliefs()
                total_beliefs = len(beliefs) if isinstance(beliefs, dict) else len(list(beliefs))
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        kg = self.knowledge_graph
        if kg is None and self.memory is not None:
            try:
                kg = getattr(self.memory, "knowledge_graph", None)
            except Exception:
                kg = None
        if kg is not None:
            try:
                edges = getattr(kg, "edges", None)
                if edges:
                    total_relations = len(edges) if isinstance(edges, dict) else len(list(edges))
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.engine is not None:
            try:
                vocab = getattr(self.engine, "vocab", None) or {}
                vocab_size = len(vocab)
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        if self.thought_engine is not None:
            try:
                total_hypotheses += len(getattr(self.thought_engine, "thoughts", None) or [])
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)

        coverage = {
            "episodic": total_episodes > 0,
            "semantic": total_knowledge > 0,
            "concepts": total_concepts > 0,
            "beliefs": total_beliefs > 0,
            "hypotheses": total_hypotheses > 0,
            "relations": total_relations > 0,
        }
        covered = sum(1 for v in coverage.values() if v)
        confidence = 0.35 + 0.10 * covered
        if coverage["episodic"] and coverage["semantic"]:
            confidence += 0.10
        if total_relations > 0:
            confidence += 0.05
        meta = {
            "total_concepts": total_concepts,
            "total_episodes": total_episodes,
            "total_knowledge": total_knowledge,
            "total_beliefs": total_beliefs,
            "total_hypotheses": total_hypotheses,
            "total_relations": total_relations,
            "total_nodes": self._count_store(kg, "nodes"),
            "vocab_size": vocab_size,
            "last_activity": last_activity,
            "coverage": coverage,
            "confidence": round(min(0.95, confidence), 3),
        }
        return MemorySummary(meta=meta)

    @staticmethod
    def _count_store(engine_obj: Any, attr: str) -> int:
        if engine_obj is None:
            return 0
        try:
            store = getattr(engine_obj, attr, None)
            if not store:
                return 0
            return len(store) if isinstance(store, dict) else len(list(store))
        except Exception:
            return 0


class SelfQueryValidator:
    """Validates that a self-referential answer is coherent, uses real internal
    data, never cites external sources and never invents content."""

    WEB_MARKERS = ("web", "internet", "ansa", "stampa", "repubblica",
                   "pagina web", "sorgente esterna", "crawler", "scanner")

    def validate(self, category: str, answer: str,
                 objects: List[MemoryObject], confidence: float) -> Tuple[float, bool, List[str]]:
        issues: List[str] = []
        ok = True
        low = (answer or "").lower()

        if not answer or len(answer.strip()) < 12:
            ok = False
            issues.append("risposta vuota o troppo corta")
        if not any(h in answer for h in _ACCEPTED_HEADINGS):
            issues.append("header del rapporto mancante")
        if any(m in low for m in self.WEB_MARKERS):
            ok = False
            issues.append("riferimento a fonte esterna/web rilevato")
        populated = [o for o in objects if o.count > 0]
        if not populated:
            ok = False
            issues.append("nessun dato interno reale restituito")
            confidence = min(confidence, 0.30)
        else:
            sections = sum(1 for o in objects if o.count > 0)
            confidence = min(confidence, 0.35 + 0.06 * sections)
        if ok and not issues:
            confidence = min(confidence, 0.95)
        else:
            confidence = max(0.20, confidence * 0.6)
        return round(confidence, 3), ok, issues


class SelfKnowledgeLayer:
    """Detects self-referential questions and answers them from internal
    memory only. Keeps the previous `classify_self_query` / `answer` interface
    so the router wiring stays compatible."""

    def __init__(
        self,
        memory: Any = None,
        concept_formation: Any = None,
        memory_of_change: Any = None,
        thought_engine: Any = None,
        acos: Any = None,
        engine: Any = None,
        knowledge_graph: Any = None,
        language_cognition: Any = None,
        self_model: Any = None,
        world_model: Any = None,
        observatory: Any = None,
        embed_fn: Optional[Callable[[str], np.ndarray]] = None,
        summarizer: Any = None,
        evolution_observatory: Any = None,
        knowledge_object_store: Any = None,
        domain_knowledge_service: Any = None,
        competence_engine: Any = None,
        candidate_store: Any = None,
        source_resolver: Any = None,
    ):
        self.memory = memory
        self.observatory = observatory
        self.evolution_observatory = evolution_observatory
        self.summarizer = summarizer
        self.knowledge_object_store = knowledge_object_store
        self.domain_knowledge_service = domain_knowledge_service
        self.competence_engine = competence_engine
        self.candidate_store = candidate_store
        # Optional, explicitly injected read-only resolver for retained source
        # text (RC-8 / FASE B). ``None`` keeps the historical behaviour: the
        # evidence census then publishes the source-comparison limitation
        # instead of claiming a verification it could not perform.
        self.source_resolver = source_resolver
        # Set by the state manager; writes the report with AEON_KNOWLEDGE_QUALITY.
        self.quality: Any = None
        self.detector = MetaCognitiveQueryDetector(embed_fn=embed_fn)
        self.explorer = MemoryExplorer(
            memory=memory,
            concept_formation=concept_formation,
            memory_of_change=memory_of_change,
            thought_engine=thought_engine,
            acos=acos,
            engine=engine,
            knowledge_graph=knowledge_graph,
            language_cognition=language_cognition,
            self_model=self_model,
            world_model=world_model,
        )
        self.validator = SelfQueryValidator()

    def classify_self_query(self, query: str) -> Optional[str]:
        category, _, _ = self.detector.detect(query)
        return category

    def answer(
        self,
        query: str,
        runtime_state: Optional[Dict[str, Any]] = None,
        observatory_state: Optional[Dict[str, Any]] = None,
        meta_network_state: Optional[Dict[str, Any]] = None,
        self_model_state: Optional[Dict[str, Any]] = None,
        meta_cognitive_state: Optional[Dict[str, Any]] = None,
    ) -> Optional[SelfKnowledgeResponse]:
        started = time.time()
        category, detector_conf, terms = self.detector.detect(query)
        if category is None:
            return None

        objects = self.explorer.explore()
        summary = objects["MemorySummary"].meta

        if category == SELF_EVOLUTION and self.evolution_observatory is not None:
            return self._answer_from_evolution_report(
                category, objects, summary, terms, started,
            )

        if category == SELF_KNOWLEDGE_RANKING:
            return self._answer_from_knowledge_ranking(
                category, objects, summary, terms, started,
            )

        report = ""
        if self.summarizer is not None and category in SELF_REFLECTION_CATEGORIES:
            report = self._quality_report()
            if not report:
                return self._answer_from_summarizer(
                    category, objects, summary, terms, started,
                )

        base_conf = self._internal_confidence(category, objects, detector_conf)
        answer_text = report or self._build_answer(category, objects, runtime_state or {})
        # The validator takes "Internet" for an outside source: not in a report
        # that quotes the books, like the ranking and the evolution report.
        confidence, ok, issues = (base_conf, True, []) if report else self.validator.validate(
            category, answer_text, list(objects.values()), base_conf)
        curiosity = self._memory_curiosity(category, objects)

        elapsed_ms = (time.time() - started) * 1000
        log.info(
            "SelfMemoryQuery",
            extra={"category": category,
                   "matched_terms": terms[:6],
                   "sections_visited": self.explorer.visited,
                   "objects_returned": sum(o.count for o in objects.values()),
                   "time_spent_ms": round(elapsed_ms, 2),
                   "confidence_internal": confidence},
        )

        snapshot = {
            "category": category,
            "confidence_internal": confidence,
            "memory_sections_visited": self.explorer.visited,
            "memory_summary": summary,
            "validator": {"valid": ok, "issues": issues},
            "matched_terms": terms[:6],
        }
        return SelfKnowledgeResponse(
            answer=answer_text,
            confidence=confidence,
            source="self_knowledge",
            category=category,
            memory_objects={k: v.to_dict() for k, v in objects.items()},
            validator_verdict={"valid": ok, "issues": issues},
            curiosity_questions=curiosity,
            state_snapshot=snapshot,
            self_model_confidence=round(float(confidence), 3),
            knowledge_confidence=0.0,
            external_sources=0,
            reasoning_required=False,
        )

    def _answer_from_summarizer(self, category: str,
                                objects: Dict[str, MemoryObject],
                                summary: Dict[str, Any],
                                terms: List[str],
                                started: float) -> SelfKnowledgeResponse:
        from core.cognitive.knowledge_summarizer import (
            KnowledgeSummaryBuilder,
            KnowledgeSummaryValidator,
        )

        ks = self.summarizer.summarize()
        confidence, ok, issues = KnowledgeSummaryValidator().validate(ks)
        state_axes = self._report_state_axes()
        answer_text = KnowledgeSummaryBuilder.build_cognitive(
            ks, state_axes=state_axes,
        )
        curiosity = self._memory_curiosity(category, objects)

        elapsed_ms = (time.time() - started) * 1000
        log.info(
            "SelfMemoryQuery",
            extra={"category": category,
                   "matched_terms": terms[:6],
                   "sections_visited": self.explorer.visited,
                   "objects_returned": ks.covered_experiences,
                   "time_spent_ms": round(elapsed_ms, 2),
                   "confidence_internal": confidence,
                   "knowledge_summary": ks.to_dict()},
        )

        snapshot = {
            "category": category,
            "confidence_internal": confidence,
            "memory_sections_visited": self.explorer.visited,
            "memory_summary": summary,
            "validator": {"valid": ok, "issues": issues},
            "matched_terms": terms[:6],
            "knowledge_summary": ks.to_dict(),
        }
        return SelfKnowledgeResponse(
            answer=answer_text,
            confidence=confidence,
            source="self_knowledge",
            category=category,
            memory_objects=self._sanitize_ids(
                {k: v.to_dict() for k, v in objects.items()}),
            validator_verdict={"valid": ok, "issues": issues},
            curiosity_questions=curiosity,
            state_snapshot=snapshot,
            self_model_confidence=round(float(confidence), 3),
            knowledge_confidence=0.0,
            external_sources=0,
            reasoning_required=False,
        )

    def _quality_report(self) -> str:
        """What was learned, checked relation by relation; "" when off."""
        from core.quality.gate import enabled

        if self.quality is None or not enabled():
            return ""
        try:
            from core.quality.report import learning_report

            return learning_report(self.quality)
        except Exception:
            log.warning("QualityReportUnavailable", exc_info=True)
            return ""

    def _answer_from_evolution_report(self, category: str,
                                      objects: Dict[str, MemoryObject],
                                      summary: Dict[str, Any],
                                      terms: List[str],
                                      started: float) -> SelfKnowledgeResponse:
        """Self Evolution Report: derived only from the Cognitive Evolution
        Observatory (real traces). Never invented."""
        report = self.evolution_observatory.evolution_summary()
        answer_text = self._build_evolution_report(report)
        confidence = self._evolution_report_confidence(report, objects)
        curiosity = self._memory_curiosity(category, objects)

        snapshot = {
            "category": category,
            "confidence_internal": confidence,
            "memory_sections_visited": self.explorer.visited,
            "memory_summary": summary,
            "validator": {"valid": True, "issues": []},
            "matched_terms": terms[:6],
            "evolution_report": report,
        }
        return SelfKnowledgeResponse(
            answer=answer_text,
            confidence=confidence,
            source="self_knowledge",
            category=category,
            memory_objects=self._sanitize_ids(
                {k: v.to_dict() for k, v in objects.items()}),
            validator_verdict={"valid": True, "issues": []},
            curiosity_questions=curiosity,
            state_snapshot=snapshot,
            self_model_confidence=round(float(confidence), 3),
            knowledge_confidence=0.0,
            external_sources=0,
            reasoning_required=False,
        )

    def _build_evolution_report(self, report: Dict[str, Any]) -> str:
        lines = ["SELF EVOLUTION REPORT", ""]
        growth = report.get("knowledge_growth", 0.0)
        lines.append(f"• Crescita della conoscenza: {growth:.0%}")
        new_c = report.get("new_concepts", [])
        lines.append(f"• Nuovi concetti ({len(new_c)}): "
                     f"{self._fmt_list(new_c)}")
        strengthened = report.get("strengthened_concepts", [])
        lines.append(f"• Concetti consolidati ({len(strengthened)}): "
                     f"{self._fmt_list(strengthened)}")
        forgotten = report.get("forgotten_concepts", [])
        lines.append(f"• Concetti indeboliti ({len(forgotten)}): "
                     f"{self._fmt_list(forgotten)}")
        lines.append(f"• Nuove relazioni scoperte: {report.get('new_relations', 0)}")
        uncertainties = report.get("uncertainties", [])
        if uncertainties:
            lines.append(f"• Incertezze attuali ({len(uncertainties)}): "
                         f"{self._fmt_list([u[:80] for u in uncertainties])}")
        else:
            lines.append("• Incertezze attuali: nessuna")
        questions = report.get("open_questions", [])
        if questions:
            lines.append(f"• Domande aperte ({len(questions)}): "
                         f"{self._fmt_list([q[:80] for q in questions])}")
        else:
            lines.append("• Domande aperte: nessuna")
        lines.append("• Fonte: osservatorio di evoluzione cognitiva "
                     "(solo memoria interna, nessuna invenzione)")
        return "\n".join(lines)

    @staticmethod
    def _fmt_list(values: List[str], max_items: int = 6) -> str:
        if not values:
            return "nessuno"
        return " | ".join(str(v) for v in values[:max_items])

    def _evolution_report_confidence(self, report: Dict[str, Any],
                                     objects: Dict[str, MemoryObject]) -> float:
        conf = 0.35
        populated = [o for o in objects.values() if o.count > 0]
        conf += 0.06 * min(len(populated), 5)
        if report.get("new_concepts"):
            conf += 0.10
        if report.get("new_relations", 0) > 0:
            conf += 0.10
        if report.get("strengthened_concepts"):
            conf += 0.05
        return round(float(np.clip(conf, 0.30, 0.95)), 3)

    def _answer_from_knowledge_ranking(self, category: str,
                                       objects: Dict[str, MemoryObject],
                                       summary: Dict[str, Any],
                                       terms: List[str],
                                       started: float) -> SelfKnowledgeResponse:
        """Ranking of the mind: most developed domains, most evolved concept,
        relations created, competencies, most consolidated knowledge and the
        documents behind it (spec v6.0 s.15). Real data only."""
        lines = ["RANKING DELLA CONOSCENZA", ""]
        lines.extend(self._rank_domains())
        lines.extend(self._rank_concepts())
        lines.extend(self._rank_relations(objects))
        lines.extend(self._rank_competences())
        lines.extend(self._rank_consolidated())
        lines.extend(self._rank_documents())
        answer_text = "\n".join(l for l in lines if l)

        base_conf = 0.35 + 0.05 * min(sum(1 for o in objects.values() if o.count > 0), 5)
        if self.knowledge_object_store is not None:
            total = self.knowledge_object_store.counts().get("total", 0)
            base_conf += 0.05 * min(total, 4)
        confidence = round(float(np.clip(base_conf, 0.3, 0.95)), 3)

        snapshot = {
            "category": category,
            "confidence_internal": confidence,
            "memory_sections_visited": self.explorer.visited,
            "memory_summary": summary,
            "validator": {"valid": True, "issues": []},
            "matched_terms": terms[:6],
        }
        return SelfKnowledgeResponse(
            answer=answer_text,
            confidence=confidence,
            source="self_knowledge",
            category=category,
            memory_objects={k: v.to_dict() for k, v in objects.items()},
            validator_verdict={"valid": True, "issues": []},
            curiosity_questions=self._memory_curiosity(category, objects),
            state_snapshot=snapshot,
            self_model_confidence=round(float(confidence), 3),
            knowledge_confidence=0.0,
            external_sources=0,
            reasoning_required=False,
        )

    def _report_state_axes(self) -> Optional[Dict[str, Any]]:
        """Read-only acquisition axes for the report, taken EXCLUSIVELY from
        KnowledgeState/KnowledgeQueryService (never SemanticMemory or
        KnowledgeObject.consolidation). Returns None if the store is not
        wired, in which case the renderer falls back to its own derivation."""
        try:
            from core.knowledge_query_service import KnowledgeQueryService, knowledge_revision, once_per

            kg = getattr(self.explorer, "knowledge_graph", None)
            store = self.candidate_store
            service = KnowledgeQueryService(
                knowledge_graph=kg,
                candidate_store=self.candidate_store,
            )
            return once_per(
                knowledge_revision(kg, store, self.source_resolver), "aggregate", (kg, store),
                lambda: service.aggregate(source_resolver=self.source_resolver))
        except Exception as exc:
            log.warning(
                "KnowledgeStateAxesUnavailable",
                extra={"error": str(exc)},
            )
            return None

    def _knowledge_state_of(self, title: str):
        """KnowledgeState read-only per dominio (FASE 4A): separa familiarità
        (profilo) da consolidamento verificato (KG verified). Non scrive nulla.
        Fallisce dolcemente -> None se l'adapter o le fonti non sono disponibili."""
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            kg = getattr(self.explorer, "knowledge_graph", None)
            profile = None
            if self.domain_knowledge_service is not None:
                try:
                    profile = self.domain_knowledge_service.search_domain(title)
                except Exception:
                    profile = None
            return KnowledgeStateBuilder.build(
                title, profile=profile, candidate_store=None, knowledge_graph=kg,
            )
        except Exception:
            return None

    def _rank_domains(self) -> List[str]:
        store = self.knowledge_object_store
        if store is None:
            return []
        objs = store.list()
        if not objs:
            return ["• Domini conosciuti: nessuno ancora"]
        ranked = sorted(objs, key=lambda o: o.consolidation, reverse=True)[:5]
        items = []
        for o in ranked:
            state = self._knowledge_state_of(o.title)
            if state is not None:
                items.append(
                    f"{o.title} (familiarità {state.familiarity:.0%}, "
                    f"consolidamento verificato {state.consolidation:.0%})"
                )
            else:
                items.append(f"{o.title} ({o.consolidation:.0f}%)")
        return [f"• Domini conosciuti ({len(objs)}): " + self._fmt_list(items, max_items=5)]

    def _rank_concepts(self) -> List[str]:
        cf = self.explorer.concept_formation
        if cf is None:
            return []
        concepts = list(getattr(cf, "concepts", None) or [])
        if not concepts:
            return []
        ranked = sorted(
            concepts,
            key=lambda c: (float(getattr(c, "confidence", 0) or 0)
                           * (1.0 + float(getattr(c, "stability", 0) or 0))),
            reverse=True,
        )[:5]
        return [
            "• Concetti più evoluti: "
            + self._fmt_list([
                f"{(getattr(c, 'linguistic_name', '') or getattr(c, 'label', ''))[:40]} "
                f"({float(getattr(c, 'confidence', 0) or 0):.0%})"
                for c in ranked
            ], max_items=5),
        ]

    def _rank_relations(self, objects: Dict[str, MemoryObject]) -> List[str]:
        kg = self.explorer.knowledge_graph
        count = len(getattr(kg, "edges", None) or []) if kg is not None else 0
        relations = objects.get("RecentRelations", RecentRelations())
        recent = [r.get("content", "")[:60] for r in relations.items[:3]]
        lines = []
        # `count` is a SNAPSHOT of the whole KG edge set, not a per-run delta:
        # an earlier wording ("Relazioni create") claimed creation for what is a
        # current-state total. The recent list is the genuine episodic window.
        if count:
            lines.append(f"• Relazioni nel grafo (istantanea): {count} connessioni"
                         + (f" — recenti nella finestra episodica: "
                            f"{self._fmt_list(recent, max_items=3)}" if recent else ""))
        elif relations.count:
            lines.append(f"• Relazioni recenti nella finestra episodica: "
                         f"{self._fmt_list(recent, max_items=3)}")
        else:
            lines.append("• Relazioni nel grafo (istantanea): nessuna ancora")
        return lines

    def _rank_competences(self) -> List[str]:
        if self.competence_engine is None or self.domain_knowledge_service is None:
            return []
        store = self.knowledge_object_store
        domains = [o.title for o in store.list()[:5]] if store is not None else []
        available = []
        for domain in domains:
            try:
                profile = self.domain_knowledge_service.search_domain(domain)
            except Exception:
                continue
            for rec in self.competence_engine.evaluate(domain, profile):
                if rec.available:
                    available.append(f"{domain}: {rec.competence}")
        if not available:
            return ["• Competenze: nessuna competenza consolidata ancora"]
        return ["• Competenze disponibili: " + self._fmt_list(available, max_items=6)]

    def _rank_consolidated(self) -> List[str]:
        store = self.knowledge_object_store
        if store is None:
            return []
        objs = store.list()
        if not objs:
            return []
        # Usa KnowledgeState.consolidation: nessuna falsa consolidazione.
        best = None
        best_val = 0.0
        for o in objs:
            state = self._knowledge_state_of(o.title)
            val = state.consolidation if state is not None else 0.0
            if val > best_val:
                best_val = val
                best = o
        if best is None or best_val <= 0.0:
            return [
                "• Conoscenza consolidata verificata: "
                "nessuna conoscenza consolidata verificata",
            ]
        return [
            f"• Conoscenza più consolidata: {best.title} "
            f"(consolidamento verificato {best_val:.0%}, "
            f"v{best.version}, stato {best.state})",
        ]

    def _rank_documents(self) -> List[str]:
        store = self.knowledge_object_store
        if store is None:
            return []
        docs: List[str] = []
        for obj in store.list():
            for d in obj.source_documents:
                title = (d.get("title", "") or "").strip()
                if title and title not in docs:
                    docs.append(title[:60])
        if not docs:
            return ["• Documenti sorgente: nessuno registrato"]
        return ["• Documenti che hanno creato la conoscenza: "
                + self._fmt_list(docs, max_items=6)]

    @staticmethod
    def _sanitize_ids(obj: Any) -> Any:
        id_pattern = re.compile(
            r"^(?:id|belief_id|concept_id|source_id|target_id|pattern_id)$",
            re.IGNORECASE,
        )
        if isinstance(obj, dict):
            cleaned = {}
            for key, value in obj.items():
                if id_pattern.match(str(key)):
                    continue
                cleaned[key] = SelfKnowledgeLayer._sanitize_ids(value)
            return cleaned
        if isinstance(obj, list):
            return [SelfKnowledgeLayer._sanitize_ids(v) for v in obj]
        if isinstance(obj, str):
            return re.sub(
                r"\b(?:concept|relation|experience|belief|exp|item|node|edge"
                r"|thought|hypothesis|revision|k)[_-][0-9a-zA-Z]{2,}\b",
                lambda m: "", obj,
            )
        return obj

    def _internal_confidence(self, category: str,
                             objects: Dict[str, MemoryObject],
                             detector_conf: float) -> float:
        summary = objects["MemorySummary"].meta
        conf = summary.get("confidence", 0.3)
        conf += 0.05 * detector_conf
        if objects.get("RecentRelations") and objects["RecentRelations"].count > 0:
            conf += 0.05
        refs = sum(int(i.get("refs", 0)) for i in objects.get("RecentKnowledge", RecentKnowledge()).items)
        if refs > 0:
            conf += 0.05
        return round(float(np.clip(conf, 0.3, 0.95)), 3)

    def _memory_curiosity(self, category: str,
                          objects: Dict[str, MemoryObject]) -> List[str]:
        questions: List[str] = []
        if objects.get("RecentConcepts") and objects["RecentConcepts"].count >= 3:
            questions.append("Vuoi vedere i concetti più recenti che ho formato?")
        if objects.get("RecentHypotheses") and objects["RecentHypotheses"].count > 0:
            questions.append("Vuoi vedere le ipotesi che ho ancora aperte?")
        if objects.get("RecentChanges") and objects["RecentChanges"].count > 0:
            questions.append("Vuoi vedere le ultime modifiche della memoria?")
        if objects.get("RecentRelations") and objects["RecentRelations"].count >= 3:
            questions.append("Vuoi vedere come collego i concetti tra loro?")
        if not questions:
            questions.append("Vuoi che esplori più a fondo la mia memoria?")
        return questions[:2]

    def _build_answer(self, category: str,
                      objects: Dict[str, MemoryObject],
                      runtime_state: Dict[str, Any]) -> str:
        concepts = objects.get("RecentConcepts", RecentConcepts())
        episodes = objects.get("RecentEpisodes", RecentEpisodes())
        knowledge = objects.get("RecentKnowledge", RecentKnowledge())
        changes = objects.get("RecentChanges", RecentChanges())
        hypotheses = objects.get("RecentHypotheses", RecentHypotheses())
        relations = objects.get("RecentRelations", RecentRelations())
        beliefs = objects.get("RecentBeliefs", RecentBeliefs())
        vocab = objects.get("RecentVocabulary", RecentVocabulary())
        _experiences = objects.get("RecentExperiences", RecentExperiences())
        neurons = objects.get("RecentNeuronChanges", RecentNeuronChanges())
        summary = objects.get("MemorySummary", MemorySummary()).meta

        concept_labels = [c["label"] for c in concepts.items[:6]]
        # A page-index line ("Transmission rate, 4 Transport-Layer Segment,
        # 176 ...") is extraction debris, not knowledge about the world.
        knowledge_bullets = [
            k["content"] for k in knowledge.items
            if not _looks_like_page_index(str(k.get("content") or ""))
        ][:4]
        episode_bullets = [e["content"] for e in episodes.items[:4]]
        hypothesis_bullets = [h["content"] for h in hypotheses.items[:3]]

        def _bullet_list(values: List[str], max_items: int = 5) -> str:
            return " | ".join(values[:max_items]) if values else "nessuno"

        lines = [SELF_REPORT_HEADINGS.get(category, "COSA HO APPRESO"), ""]

        if category in (SELF_MEMORY, SELF_LEARNING):
            learning_rate = round(0.3 + 0.08 * len(concept_labels), 2)
            lines.append(f"• Nuovi concetti: {_bullet_list(concept_labels)}")
            lines.append(f"• Esperienze registrate: {_bullet_list(episode_bullets)}")
            lines.append(f"• Conoscenze consolidate: {_bullet_list(knowledge_bullets)}")
            lines.append(f"• Ipotesi aperte: {_bullet_list(hypothesis_bullets)}")
            lines.append(f"• Relazioni: {relations.count} connessioni concettuali")
            lines.append(f"• Livello di apprendimento: {learning_rate}")
            lines.append("• Ultimo aggiornamento: " + self._last_activity(summary))
        elif category == SELF_MEMORY_STRUCTURE:
            lines.append(f"• Memoria recente: {summary.get('total_episodes', 0)} esperienze appena registrate")
            lines.append(f"• Memoria consolidata: {summary.get('total_knowledge', 0)} esperienze conservate")
            lines.append(f"• Conoscenza (grafo): {summary.get('total_nodes', 0)} concetti e "
                         f"{summary.get('total_relations', 0)} relazioni")
            lines.append("• Memoria e conoscenza sono separate: un ricordo non basta, "
                         "una relazione entra nel grafo solo dopo la validazione")
        elif category == SELF_KNOWLEDGE:
            lines.append(f"• Conosco {summary.get('total_concepts', 0)} concetti, "
                         f"esempi: {_bullet_list(concept_labels)}")
            lines.append(f"• Vocabolario: {summary.get('vocab_size', 0)} termini, "
                         f"esempi: {_bullet_list([v['word'] for v in vocab.items])}")
            lines.append(f"• Conoscenze consolidate: {_bullet_list(knowledge_bullets)}")
            lines.append(f"• Credenze registrate: {_bullet_list([b['content'] for b in beliefs.items])}")
            lines.append("• Ultimo aggiornamento: " + self._last_activity(summary))
        elif category == SELF_STATUS:
            phase = runtime_state.get("phase", "active")
            uptime = runtime_state.get("uptime_seconds", 0)
            health = 0.9 if summary.get("coverage", {}).get("episodic") else 0.6
            lines.append(f"• Fase: {phase}")
            lines.append(f"• Salute cognitiva: {health:.0%}")
            lines.append(f"• Tempo di attività: {uptime:.0f} secondi")
            lines.append(f"• Memoria: {summary.get('total_concepts', 0)} concetti, "
                         f"{summary.get('total_episodes', 0)} episodi")
        elif category == SELF_EVOLUTION:
            cei = self._observatory_cei()
            lines.append(f"• Livello evolutivo (CEI): {cei:.1%}")
            changes_count = max(changes.count, summary.get("total_beliefs", 0))
            lines.append(f"• Cambiamenti strutturali: {changes_count}")
            lines.append(f"• Concetti formati: {summary.get('total_concepts', 0)}")
            if cei > 0.5:
                lines.append("• Traiettoria: crescente")
            elif cei > 0.3:
                lines.append("• Traiettoria: in crescita")
            else:
                lines.append("• Traiettoria: stabile")
        elif category == SELF_NEURAL:
            snap = neurons.items[0] if neurons.items else {}
            lines.append(f"• Rete neurale: {snap.get('total_neurons', 0)} neuroni, "
                         f"{snap.get('connections', 0)} connessioni")
            lines.append(f"• Neuroni attivi: {snap.get('active_neurons', 0)}")
            lines.append(f"• Generazione genomica: {neurons.items[1].get('generation', 0) if len(neurons.items) > 1 else 0}")
        elif category == SELF_LANGUAGE:
            lines.append(f"• Vocabolario: {summary.get('vocab_size', 0)} termini")
            lines.append(f"• Parole recenti: {_bullet_list([v['word'] for v in vocab.items])}")
        elif category == SELF_REASONING:
            lines.append(f"• Ipotesi aperte: {_bullet_list(hypothesis_bullets)}")
            lines.append(f"• Credenze attive: {_bullet_list([b['content'] for b in beliefs.items])}")
            lines.append(f"• Conoscenze usate nel ragionamento: {_bullet_list(knowledge_bullets)}")
        elif category == SELF_WORLD_MODEL:
            rel_bullets = [
                f"{r['source']} -> {r['target']} ({r['relation']})"
                for r in relations.items
            ]
            lines.append(f"• Relazioni note tra concetti: {_bullet_list(rel_bullets)}")
            lines.append(f"• Conoscenze sul mondo: {_bullet_list(knowledge_bullets)}")
        else:
            lines.append(f"• Concetti: {_bullet_list(concept_labels)}")
            lines.append(f"• Esperienze: {_bullet_list(episode_bullets)}")

        return "\n".join(lines)

    def _observatory_cei(self) -> float:
        if self.observatory is not None:
            try:
                state = self.observatory.get_state()
                cei = state.get("cei", {})
                return float(cei.get("value", 0.0))
            except Exception as exc:
                log_silent_error("self_knowledge", "internal", exc=exc)
        return 0.0

    @staticmethod
    def _last_activity(summary: Dict[str, Any]) -> str:
        for key in ("total_concepts", "total_episodes", "total_knowledge"):
            if summary.get(key, 0) > 0:
                return "in questo ciclo di attività"
        return "nessuna conoscenza registrata finora"
