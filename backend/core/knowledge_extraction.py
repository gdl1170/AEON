"""Semantic Knowledge Extraction pipeline (web → entities/concepts → relations).

Canonical extraction and normalization stage of the acquisition pipeline:

    Page Web
      → pulizia HTML
      → estrazione del contenuto principale
      → suddivisione in frasi
      → estrazione di entità e concetti (con categoria)
      → estrazione delle relazioni (SPO con predicato canonico)
      → normalizzazione semantica (equivalenze + deduplicazione)
      → CandidateKnowledge (con provenienza)

This module replaces the previous raw-text acquisition: web content is no
longer stored as an opaque fragment but is distilled into real entities,
concepts, facts and relations that can feed the Knowledge Acquisition
Engine through ``submit_candidate`` (SPO triples with provenance).

The pipeline is deterministic and dependency-light: it reuses the existing
``ConceptValidationLayer`` (noise gate) and ``RelationValidator`` (canonical
predicates), so it stays compatible with the Knowledge Graph and the
Candidate lifecycle without modifying them.
"""
from __future__ import annotations

import functools
import hashlib
import html
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Tuple

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.knowledge_extraction")

EXTRACTOR_VERSION = "2.0.0"

# ── Noise / boilerplate (shared with core.cognitive.knowledge_cleaning) ─────
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML_RE = re.compile(r"<[^>]+>")
_COOKIE_RE = re.compile(
    r"cookie|informativa\s+(?:sulla\s+)?privacy|privacy\s+policy|accetta",
    re.IGNORECASE,
)
_SOCIAL_RE = re.compile(r"instagram|telegram|youtube|facebook|@\w+", re.IGNORECASE)
_LEGAL_RE = re.compile(
    r"©|copyright|tutti i diritti riservati|"
    r"\bp\.?\s*\.?\s*i?\s*\.?\s*v?\s*\.?\s*a\b",
    re.IGNORECASE,
)
_SITE_HEADER_RE = re.compile(
    r"^\s*[\wà-ÿ'’.,&()/-]{1,60}?(?:\.it|\.com|\.net|\.org|\.info|\.eu)\s*[:\-–—]",
    re.IGNORECASE,
)
_MENU_RE = re.compile(
    r"^(?:home|menu|sezioni|rubriche|ultim'?ora|primo piano|archivio|"
    r"abbonati|fai il login|registrati|iscriviti|newsletter|categorie|"
    r"gestisci)\s*$",
    re.IGNORECASE,
)

# ── Entity typing (heuristic, deterministic) ─────────────────────────────────
_HONORIFICS = (
    "sig", "signor", "signore", "prof", "professore", "professoressa",
    "dott", "dottore", "dottoressa", "ing", "avv", "on", "sen", "mons",
    "cardinale", "papa", "presidente", "ministro", "premier", "sindaco",
    "governatore", "capitano", "allenatore", "commissario", "segretario",
    "ambasciatore", "don", "mister", "mr", "mrs", "dr", "sir", "lady",
    "lord", "re", "regina", "principe", "principessa", "san", "santa",
)

_PERSON_VERBS = (
    "ha partecipato", "partecipa", "ha annunciato", "annuncia", "ha firmato",
    "ha incontrato", "ha visitato", "ha vinto", "ha raggiunto", "ha proposto",
    "ha lanciato", "ha presentato", "ha detto", "ha dichiarato", "ha spiegato",
    "ha rivelato", "ha aggiunto", "ha concluso", "guida", "dirige", "presiede",
    "sostiene", "promuove", "racconta", "ha chiesto", "ha sottolineato",
    "ha ricordato", "ha promesso", "ha inaugurato", "firma",
)

_ORG_SUFFIXES = (
    "s.p.a.", "spa", "s.r.l.", "srl", "inc.", "inc", "ltd.", "ltd", "llc",
    "group", "gruppo", "foundation", "fondazione", "institute", "istituto",
    "university", "università", "universita", "agenzia", "agency", "authority",
    "autorità", "commission", "commissione", "parliament", "parlamento",
    "government", "governo", "ministero", "department", "dipartimento",
    "banca", "bank", "associazione", "association", "ong", "ngo", "ufficio",
    "consiglio", "council", "club", "squadra", "team", "azienda", "società",
    "compagnia", "company", "organizzazione", "organization", "polizia",
    "procura", "tribunale", "corte", "accademia", "osservatorio", "centro",
    "center", "borsa", "camera", "senato", "istituto",
)

_ORG_ACRONYMS = {
    "ue", "onu", "nato", "fao", "oms", "bce", "fmi", "g7", "g20", "opec",
    "wwf", "greenpeace", "amnesty", "unesco", "unicef", "fbi", "cia",
    "wto", "oim", "aifa", "cnh", "kkr", "rfi",
}

# Institution heads that mark a compound as an organization when followed by
# a name ("Banca d'Italia", "Ministero dell'Interno", "Comune di Modena").
_ORG_PREFIXES = {
    "banca", "banche", "ministero", "comune", "comuni", "regione",
    "provincia", "prefettura", "questura", "camera", "senato", "parlamento",
    "governo", "presidenza", "consiglio", "corte", "tribunale", "procura",
    "guardia", "polizia", "agenzia", "autorità", "società", "associazione",
    "fondazione", "istituto", "istituzione", "scuola", "università",
    "ospedale", "azienda", "centro", "osservatorio", "amministrazione",
    "direzione", "dipartimento", "servizio", "ufficio", "ditta",
}

# Well-known companies/brands (single-word proper names that would otherwise
# be dropped by the "bare capitalized word" guard).
_KNOWN_BRANDS = {
    "dior", "gucci", "prada", "chanel", "armani", "versace", "valentino",
    "ferrari", "lamborghini", "tesla", "openai", "anthropic", "google",
    "microsoft", "amazon", "meta", "apple", "nvidia", "qualcomm", "samsung",
    "huawei", "xiaomi", "spotify", "netflix", "tiktok", "intel", "amd",
    "sap", "oracle", "salesforce", "boeing", "airbus", "stellantis",
    "enel", "eni", "snam", "terna", "telecom", "vodafone", "sky", "rakuten",
}

# Programming languages and frameworks are TECHNOLOGIES, not companies: they
# must never be typed "azienda" (a brand) just because the token is
# capitalized in prose. Kept separate from _KNOWN_BRANDS so _type_for and the
# step-4 entity loop classify them as "tecnologia". Extensible at runtime.
_KNOWN_LANGUAGES = {
    "python", "javascript", "typescript", "java", "rust", "golang", "ruby",
    "php", "swift", "kotlin", "scala", "perl", "lua", "dart", "elixir",
    "c++", "c#", "c", "go", "haskell", "clojure", "erlang", "f#", "vb.net",
    "sql", "html", "css", "bash", "shell script", "objective-c", "assembly",
    "react", "angular", "vue", "django", "flask", "spring", "fastapi",
    "pytorch", "tensorflow", "keras", "docker", "kubernetes", "git",
    "postgresql", "postgres", "sqlite", "mysql", "mongodb", "mariadb",
    "redis", "neo4j", "elasticsearch", "kafka", "nginx", "rabbitmq",
    "graphql", "rest", "websocket",
}

_KNOWN_PLACES = {
    "ceuta", "melilla", "bruxelles", "brussels", "milano", "roma", "parigi",
    "paris", "londra", "london", "berlino", "berlin", "washington", "new york",
    "mosca", "moscow", "pechino", "beijing", "tokyo", "madrid", "barcellona",
    "barcelona", "lisbona", "lisbon", "amsterdam", "vienna", "praga",
    "varsavia", "warsaw", "stoccolma", "stockholm", "oslo", "copenaghen",
    "aten", "atene", "istanbul", "dubai", "gerusalemme", "jerusalem",
    "tel aviv", "cairo", "il cairo", "lugano", "cina", "china", "india",
    "giappone", "japan", "francia", "france", "germania", "germany",
    "spagna", "spain", "italia", "italy", "russia", "ucraina", "ukraine",
    "polonia", "poland", "israele", "israel", "iran", "usa", "stati uniti",
    "regno unito", "united kingdom", "casa bianca", "white house",
    "brescia", "torino", "napoli",
    "bologna", "firenze", "venezia", "palermo", "genova", "trento",
    "bolzano", "trieste", "bari", "catania", "cagliari", "miami",
    "los angeles", "chicago", "san paolo", "são paulo", "bogota",
    "città del messico", "canada", "australia", "brasile", "brazil",
    "argentina", "messico", "mexico", "egitto", "egypt", "marocco",
    "marocco", "tunisia", "algeria", "libia", "libya", "siria", "syria",
    "afghanistan", "pakistan", "bangladesh", "somalia", "sudan", "niger",
    "malia", "libano", "lebanon", "arabia saudita", "qatar", "turchia",
}

_LOCATION_HINTS = (
    "città", "capitale", "enclave", "isola", "regione", "provincia", "stato",
    "paese", "confine", "frontiera", "fiume", "lago", "montagna", "porto",
    "aeroporto", "valle", "costa", "deserto", "foresta", "metropoli",
    "territorio", "province",
)

_EVENT_HINTS = (
    "vertice", "elezioni", "gala", "festival", "summit", "mostra", "partita",
    "campionato", "mondiale", "olimpiadi", "conferenza", "forum", "assemblea",
    "sessione", "seduta", "funerali", "diretta", "dibattito", "congresso",
    "udienza", "voto", "referendum", "convegno", "salone", "sfilata", "premio",
    "cerimonia", "gara", "corsa", "torneo",
)

_TECH_HINTS = (
    "chip", "software", "algoritmo", "modello", "sistema", "piattaforma",
    "rete", "dispositivo", "sensore", "batteria", "veicolo", "satellite",
    "razzo", "vaccino", "farmaco", "smartphone", "server", "database",
    "protocollo", "framework", "linguaggio", "crittografia", "fusione",
    "reattore", "turbina", "pannello", "stoccaggio",
    "programmazione", "compilatore", "interprete", "runtime", "libreria",
    "modulo", "pacchetto", "repository", "script", "code", "coding",
)

# ── Concept categories (domain buckets) ──────────────────────────────────────
_CATEGORY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "Climatologia": (
        "clima", "climatic", "ondata di calore", "temperatura", "ghiaccia",
        "siccità", "alluvion", "uragan", "emission", "carbonio", "serra",
        "riscaldamento", "rinnovabili", "anidride", "caldo", "bollino rosso",
    ),
    "Scienza": (
        "scienza", "scientific", "esperimento", "teoria", "laboratorio",
        "fisica", "biologia", "chimica", "gene", "dna", "ricerca", "università",
        "universita", "studio", "nobel", "particella", "atomo", "molecola",
    ),
    "Tecnologia": (
        "software", "hardware", "chip", "intelligenza artificiale", "algoritmo",
        "computer", "smartphone", "cloud", "quantistic", "cybersicurezza",
        "zero day", "crittografia", "robot", "satellite", "modello", "ai",
        "tecnologia", "digitale", "rete neurale", "machine learning",
        "deep learning", "llm", "dati", "openai", "anthropic", "chatgpt",
        "claude", "python", "javascript", "typescript", "java", "rust",
        "golang", "ruby", "php", "swift", "kotlin", "programmazione",
        "sviluppo", "developer", "devops", "linux", "open source",
    ),
    "Politica": (
        "politica", "governo", "parlamento", "elezioni", "presidente",
        "ministro", "vertic", "unione europea", "nato", "legge", "riforma",
        "coalizione", "voto", "senato", "camera", "sindaco", "negoziati",
        "sanzioni", "trump",
    ),
    "Economia": (
        "economia", "mercato", "inflazione", "borsa", "azienda", "finanza",
        "banche", "debito", "crescita", "export", "utile", "fatturato",
        "investimenti", "bce", "fmi", "tasso", "stipendio", "fisco",
    ),
    "Cultura": (
        "mostra", "museo", "arte", "film", "cinema", "musica", "libri",
        "letteratura", "moda", "dior", "gala", "costume", "galleria",
        "esposizione", "design", "fotografia", "met", "metropolitan",
    ),
    "Sport": (
        "calcio", "serie a", "partita", "gol", "campione", "squadra",
        "olimpiadi", "tennis", "basket", "allenatore", "stadio", "campionato",
        "mondiale", "inter", "milan", "juventus", "roma", "napoli",
    ),
    "Sanità": (
        "salute", "vaccino", "farmaco", "ospedale", "malattia", "virus",
        "medicina", "sperimentazione", "longevità", "paziente", "clinica",
        "terapia",
    ),
    "Migrazione": (
        "migrazion", "profughi", "rifugiati", "frontiera", "sbarchi", "asilo",
        "clandestin", "flussi migratori", "enclave",
    ),
    "Spazio": (
        "spazio", "marte", "luna", "esopianeta", "astronaut", "razzo",
        "base lunare", "asteroidi", "nasa", "esa", "galassia", "telescopio",
    ),
}

_DOMAIN_PHRASES: Dict[str, Tuple[str, ...]] = {
    "Scienza": ("metodo scientifico", "rigore scientifico", "revisione tra pari"),
    "Climatologia": (
        "ondata di calore", "riscaldamento globale", "cambiamento climatico",
        "effetto serra", "cattura del carbonio", "energia rinnovabile",
        "picco termico", "bollino rosso", "temperature record",
    ),
    "Tecnologia": (
        "intelligenza artificiale", "machine learning", "deep learning",
        "reti neurali", "grandi modelli linguistici", "supremazia quantistica",
        "correzione degli errori", "internet quantistico",
        "crittografia quantistica", "vulnerabilità zero day",
        "sicurezza informatica", "modelli di intelligenza artificiale",
        "intelligenza artificiale generativa", "realtà virtuale",
        "realtà aumentata", "metaverso",
        "programmazione orientata agli oggetti", "programmazione a oggetti",
        "orientamento agli oggetti", "object-oriented programming",
        "programmazione funzionale", "programmazione procedurale",
        "ambiente di sviluppo", "linguaggio di programmazione",
    ),
    "Migrazione": ("flussi migratori", "politica migratoria"),
    "Politica": (
        "unione europea", "vertice europeo", "negoziati nucleari",
        "piano di pace", "sanzioni economiche", "cessate il fuoco",
        "ripresa dei negoziati",
    ),
    "Spazio": ("esplorazione spaziale", "base lunare", "mining degli asteroidi", "missione su marte"),
    "Economia": ("economia circolare", "catena di approvvigionamento", "crisi energetica"),
    "Sport": ("campionato del mondo", "supercoppa", "serie a"),
    "Sanità": ("sperimentazione clinica", "interfaccia cervello computer"),
}

# ── Relations: verb markers → canonical taxonomy predicate ──────────────────
# The canonical predicates are a subset of RELATION_TAXONOMY, so every
# produced triple passes RelationValidator without touching the KG module.
_VERB_PREDICATES: List[Tuple[str, str, str]] = [
    (r"\b(direttore creativo|creative director)\s+(?:di|del|della|dello)\b",
     "associated_with", "direttore creativo di"),
    (r"\b(a capo|al comando)\s+(?:di|del|della)\b", "associated_with", "a capo di"),
    (r"\bguida\b", "associated_with", "guida"),
    (r"\bdirige\b", "associated_with", "dirige"),
    (r"\bpresiede\b", "associated_with", "presiede"),
    (r"\b(utilizza|usa|impiega)\b", "uses", "utilizza"),
    (r"\b(developed|created|invented|founded|designed|wrote|painted)\b", "created", "created"),
    (r"\b(ha partecipato a|partecipa a)\b", "part_of", "partecipa a"),
    (r"\b(ha annunciato|annuncia|annunciano)\b", "associated_with", "annuncia"),
    (r"\b(ha lanciato|ha presentato)\b", "produces", "ha lanciato"),
    (r"\b(ha firmato|ha sottoscritto|sottoscrive)\b", "associated_with", "ha firmato"),
    (r"\b(ha incontrato|ha visitato)\b", "associated_with", "ha incontrato"),
    (r"\b(ha vinto|vince|vincono)\b", "associated_with", "ha vinto"),
    (r"\b(ha raggiunto)\b", "associated_with", "ha raggiunto"),
    (r"\b(ha proposto|propone|proporrà)\b", "associated_with", "propone"),
    (r"\b(ha|hanno|possiede)\b", "has", "ha"),
    (r"\b(contiene|include|includono)\b", "contains", "contiene"),
    (r"\b(causa|provoca|porta a)\b", "causes", "causa"),
    (r"\b(richiede|richiedono)\b", "requires", "richiede"),
    (r"\b(dipende da)\b", "depends_on", "dipende da"),
    (r"\b(sostiene|sostengono)\b", "supports", "sostiene"),
    (r"\b(supporta|supportano)\b", "supports", "supporta"),
    (r"\b(scritto in|scritta in|scritti in|scritte in)\b", "written_in", "scritto in"),
    (r"\b(implementat[oaie]\s+(?:in|nel|nello|nella|nei|negli|nelle)"
     r"(?:\s+linguaggio(?:\s+di\s+programmazione)?)?)\b",
     "implemented_in", "implementato in"),
    (r"\b(si basa su|basato su|basata su|basati su|basate su)\b", "based_on", "si basa su"),
    (r"\b(derivato da|derivata da|derivati da|derivate da)\b", "derived_from", "derivato da"),
    (r"\b(promuove|promuovono)\b", "supports", "promuove"),
    (r"\b(migliora|migliorano)\b", "improves", "migliora"),
    (r"\b(permette|permettono|consente|consentono)\b", "enables", "permette"),
    (r"\b(produce|producono|genera|crea)\b", "produces", "produce"),
    (r"\b(trasforma|converte)\b", "affects", "trasforma"),
    (r"\b(analizza|studia)\b", "associated_with", "studia"),
    (r"\b(fa parte di|appartiene a)\b", "part_of", "fa parte di"),
    # ── English verb patterns (docs ingested are largely EN) ──
    # Mapped to the SAME canonical predicates already allowed by the
    # RelationValidator, so relations survive validation + KG restore.
    (r"\buses\b|\buse\b|\bused (?:for)?\b|\butilizes?\b", "uses", "uses"),
    (r"\b(?:is|are|was|were)\s+written\s+in\b", "written_in", "written in"),
    (r"\b(?:is|are|was|were)\s+implemented\s+in\b", "implemented_in", "implemented in"),
    (r"\b(?:is|are|was|were)\s+based\s+on\b|\bbased\s+on\b", "based_on", "based on"),
    (r"\bderived\s+from\b", "derived_from", "derived from"),
    (r"\b(has|have|owns?|possesses?)\b", "has", "has"),
    (r"\b(contains?|includes?|comprises?|encompasses?)\b", "contains", "contains"),
    (r"\b(produces?|creates?|generates?|offers?|provides?)\b",
     "produces", "produces"),
    (r"\b(requires?|needs?|demands?)\b", "requires", "requires"),
    (r"\b(enables?|allows?|lets?|permits?|empowers?)\b", "enables", "enables"),
    (r"\b(improves?|enhances?|strengthens?|boosts?|increases?)\b",
     "improves", "improves"),
    (r"\b(causes?|leads? to|results? in|drives?|triggers?)\b",
     "causes", "causes"),
    (r"\bdepends?\s+on\b|\brelies?\s+on\b", "depends_on", "depends on"),
    (r"\b(supports?|promotes?|cultivates?|fosters?)\b", "supports", "supports"),
    (r"\b(is part of|are part of|belongs? to|is a member of)\b",
     "part_of", "part of"),
    (r"\b(founder of|co-founder of|CEO of|directs?|leads?|heads?|works at|"
     r"works for|based at)\b", "associated_with", "associated with"),
    (r"\b(is|are|was|were)\b", "is_a", "is"),
]

_LEAD_ARTICLE_RE = re.compile(
    r"^(?:un|uno|una|il|lo|la|i|gli|le|del|della|dei|delle|degli|"
    r"al|ai|allo|alla|agli|alle|dal|dai|dall|dalla|dalle|un'|"
    r"altro|altra|altri|altre)\s+",
    re.IGNORECASE,
)


def _strip_lead_determiners(text: str, max_passes: int = 3) -> str:
    """Strip stacked leading articles/determiners from a noun phrase.

    A single pass only removes the first token, so "un altro linguaggio"
    would keep the filler determiner as the head of the phrase. A filler must
    never become the head of a taxonomic object: without this, "Java e' un
    altro linguaggio" produced the junk class `altro linguaggio` instead of
    `linguaggio`. Bounded passes keep the normalization deterministic.
    """
    out = text
    for _ in range(max_passes):
        stripped = _LEAD_ARTICLE_RE.sub("", out)
        if stripped == out:
            break
        out = stripped
    return out


def _sentence_window(text: str, pos: int, back: int = 120, ahead: int = 160) -> str:
    """Lowercased window around ``pos`` bounded by sentence boundaries so a
    token is never typed by prose that belongs to another sentence."""
    start = max(0, pos - back)
    end = min(len(text), pos + ahead)
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.rfind(sep, start, pos)
        if idx != -1:
            start = idx + 1
            break
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.find(sep, pos, end)
        if idx != -1:
            end = idx
            break
    return text[start:end].lower()


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


# Determiners/prepositions that signal a following NOUN reading of an
# ambiguous Italian word (verb/noun homographs such as "mostra", "stato",
# "porto", "corsa"). The hint-by-itself is never enough: "la ricerca mostra
# che …" (verb) must not type a near-by fragment as an event any more than
# "il porto di Genova" (noun) should be lost. A token is typed by a hint only
# when the hint is immediately preceded by one of these nominal selectors.
_HINT_NOMINAL_PRECEDERS = {
    # articles
    "il", "lo", "la", "i", "gli", "le", "l'", "l’", "un", "uno", "una",
    # preposed adjectives / determiners
    "questo", "questa", "questi", "queste", "quel", "quella", "quelli",
    "quelle", "tale", "tali", "altro", "altra", "altri", "altre", "ogni",
    "tutto", "tutta", "tutti", "tutte", "alcuni", "alcune", "such", "the",
    "a", "an", "this", "these", "those", "that",
    # prepositions governing a nominal
    "di", "del", "della", "dei", "delle", "degli", "dall", "dalla",
    "dallo", "dai", "dagli", "in", "nel", "nella", "nei", "nelle",
    "negli", "con", "senza", "su", "sul", "sulla", "sui", "sulle",
    "per", "tra", "fra", "al", "alla", "allo", "ai", "agli", "alle",
    "da", "dal", "dai", "chiesa", "statale", "arco", "parte", "olio",
}


def _hint_is_nominal(text: str, pos: int, hint: str,
                     back: int = 120, ahead: int = 160) -> bool:
    """True when ``hint`` occurs as a NOUN in the window around ``pos``.

    Ambiguous Italian verb/noun forms ("mostra", "stato", "porto", "corsa",
    "regione"…) are matched only when preceded by a determiner/preposition,
    so a sentence like "la ricerca mostra che …" never emits an event hint.
    Word boundaries keep "dimostra"/"statalista" from leaking a false hint.
    """
    start = max(0, pos - back)
    end = min(len(text), pos + ahead)
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.rfind(sep, start, pos)
        if idx != -1:
            start = idx + 1
            break
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.find(sep, pos, end)
        if idx != -1:
            end = idx
            break
    window = text[start:end]
    for m in re.finditer(
        r"(?i)(?<![’'\w])" + re.escape(hint) + r"(?![’'\w])", window
    ):
        prefix = window[:m.start()].rstrip()
        prev = re.split(r"\s+", prefix)[-1].lower() if prefix else ""
        if prev in _HINT_NOMINAL_PRECEDERS:
            return True
    return False


def _register_document_provenance(summary: Dict[str, Any], source: str) -> None:
    """Wire the DocumentProvenanceRegistry (M3/G3): record the concepts
    produced by a document ingestion so provenance survives restart. Fully
    guarded: a registry failure never affects the acquisition pipeline."""
    try:
        if not source:
            return
        from core.state_manager import get_state
        state = get_state()
        registry = getattr(state, "document_provenance", None)
        if registry is None:
            return
        concepts = list(summary.get("document_concepts") or [])
        concepts.extend(
            str(cid) for cid in (summary.get("candidate_ids") or [])[:200]
        )
        registry.record_many(
            concepts,
            source=str(source),
            location="knowledge_extraction.submit_extracted_knowledge",
            source_type="document_ingest",
        )
        summary["document_provenance_records"] = len(concepts)
    except Exception:
        log_silent_error("knowledge_extraction", "registry", exc=True)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().strip()


_LEAD_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "un'",
    "del", "della", "dei", "delle", "degli", "al", "allo", "alla", "agli",
    "alle", "dal", "dai", "dalla", "dalle", "the", "a", "an", "one", "of",
}
_TRAILING_FUNCTION_WORDS = {
    "di", "da", "in", "con", "per", "tra", "fra", "su", "del", "della",
    "dei", "delle", "degli", "che", "of", "with", "for", "to", "by",
    "on", "at", "from", "that", "who", "which", "whose", "and", "or",
    "the", "a", "an", "your", "their", "our", "his", "her", "its", "into",
    "onto", "towards", "through", "about", "during", "after", "before",
}
_CLAUSE_MARKERS = (
    ",", ";", ":", "—", "–", " - ",
    " a causa ", " che ", " il cui ", " la cui ", " i cui ", " le cui ",
    " who ", " which ", " that ", " to ", " for ", " such as ",
    " while ", " because ", " in order to ", " so that ", " and ",
)


def _tighten_label(label: str, min_length: int = 3) -> str:
    """Reduce a raw SPO capture to a compact, meaningful noun phrase.

    Fallback used when a subject/object does not map to a known concept or
    entity, so real-prose sentences still yield relations instead of being
    silently dropped (fix for the near-zero coverage of the acquisition path).
    """
    label = _norm_ws(label or "")
    if not label:
        return ""
    for sep in _CLAUSE_MARKERS:
        cut = label.find(sep)
        if cut > 0:
            if sep == " che " and re.fullmatch(r"\w+(?:are|ere|ire)", label[:cut].strip()):
                return ""  # "assicurare che…": the verb alone names nothing
            label = label[:cut].rstrip()
            break
    label = label.strip(" \t.,;:—–-'\"()[]")
    words = label.split()
    while words and _norm(words[0]) in _LEAD_WORDS:
        words = words[1:]
    # "un'insegnante": the indefinite article is elided onto the noun, so it is
    # one token. It never belongs to the label ("L'Aquila" keeps its article:
    # only the indefinite form is removed here).
    if words:
        bare = re.sub(r"^un['’]", "", words[0], flags=re.IGNORECASE)
        if bare and bare != words[0]:
            words[0] = bare
    if len(words) > 6:
        words = words[:6]
    while words and _norm(words[-1]) in _TRAILING_FUNCTION_WORDS:
        words = words[:-1]
    label = " ".join(words)
    if is_noise_label(label) or len(label) < min_length:
        return ""
    return label


def _is_boilerplate(text: str) -> bool:
    low = (text or "").lower()
    if _URL_RE.search(text) or _HTML_RE.search(text):
        return True
    if _COOKIE_RE.search(low) or _SOCIAL_RE.search(low) or _LEGAL_RE.search(low):
        return True
    if _SITE_HEADER_RE.match(text) or _MENU_RE.match(text):
        return True
    return False


# ── UI / navigation / menu noise (extraction layer only) ─────────────────────
# Menu, footer, breadcrumb and SEO-action labels ("Home", "Live", "Class",
# "App", "News", "Leggi Altro", ...) must never become concepts, entities or
# relation subjects/objects. These tokens are intentionally NOT added to
# core.concept_validation_layer, which must keep accepting capitalized Italian
# nouns such as "Classe"; the filter lives here where the page structure
# (menus, navigation, breadcrumbs) is known.
_UI_NOISE_WORDS = {
    "home", "news", "leggi", "leggilo", "scopri", "esplora", "altro", "altri",
    "login", "accedi", "registrati", "iscriviti", "esci", "logout", "menu",
    "sezioni", "sezione", "archivio", "ultim'ora", "ultimora", "rubriche",
    "newsletter", "cookie", "accetta", "accettare", "condividi", "commenta",
    "commenti", "seguici", "segui", "definizione", "programma", "live", "app",
    "class", "pagina", "mostra", "resta", "aggiornato", "aggiorna", "canale",
    "continua", "gestisci", "notifiche", "preferenze", "homepage", "cerca",
    "ricerca", "ordina", "acquista", "compra", "vedi", "guarda", "ascolta",
    "indietro", "avanti", "prossimo", "precedente", "torna", "tutte le news",
    "leggi tutto", "leggi altro", "scopri di più", "per saperne di più",
    "vai al", "vai alla", "vai a", "mostra altro", "mostra meno", "più info",
    "comune", "comuni", "istituzionale", "istituzionali",
    "sito", "portale", "pagina", "servizi", "servizio", "uffici", "ufficio",
}

_UI_NOISE_NORM = frozenset(_norm(w) for w in _UI_NOISE_WORDS)

# Structural HTML/navigation tokens that are noise ONLY when they appear as
# an isolated label (menu item, page title, breadcrumb). They must NOT be
# added to _UI_NOISE_WORDS: that global set drives the "head" rule, which
# would drop legitimate compound labels ending in these tokens (e.g. an
# English "Page" inside a real multi-word concept). The standalone gate is
# intentionally narrower and conservative: it never touches multi-word
# labels or already-validated concepts.
_STANDALONE_UI_TOKENS = {
    "page", "pages", "site", "sites", "homepage", "home", "news",
    "navbar", "breadcrumb", "footer", "sidebar", "header", "menu",
    "sito", "siti", "pagina", "pagine", "homepage", "servizi",
    "uffici", "comune", "web", "blog",
}

_STANDALONE_UI_NORM = frozenset(_norm(w) for w in _STANDALONE_UI_TOKENS)

# ── Code-fragment detection (generalised, non-blacklist) ───────────────────
# Bare literals that are never real concepts in any language.
_CODE_LITERAL_NORM = frozenset({
    "none", "true", "false", "self", "null", "undefined",
    "void", "nil", "nan",
})
# Pure-control openers that have no natural-language meaning as a concept head.
_CODE_HEAD_TOKENS = frozenset({"if", "elif", "def"})
# Code-operator patterns embedded in a label.
_CODE_OPERATOR_RE = re.compile(
    r"\bis not none\b|\bis none\b|\bnot none\b|\bnot true\b|\bnot false\b"
    r"|==|!=|<=|>=|:=|\+\+|\-\-|\*\*|[\(\[\{]",
)


def _is_code_fragment_label(low: str) -> bool:
    """Structural code-fragment detection (generalised, non-blacklist).

    Returns True when *low* (already normalised) is structurally a code
    fragment: bare literals, control-head + identifier context, or
    operator patterns such as ``is None``, ``==``, ``!=``, brackets.
    """
    if not low:
        return False
    if low in _CODE_LITERAL_NORM:
        return True
    tokens = re.findall(r"[a-zà-ü'’]+", low)
    if not tokens:
        return False
    if _CODE_OPERATOR_RE.search(low):
        return True
    if tokens[0] in _CODE_HEAD_TOKENS and len(tokens) >= 2 and len(low) <= 80:
        return True
    return False


#: An ALL-CAPS identifier with at least one underscore: ``AEON_JWT_SECRET``,
#: ``AEON_ENV``, ``IS_PRODUCTION``. RC-8 / P3.
_CODE_CONSTANT_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")


def _is_code_constant_label(label: str) -> bool:
    """True when *label* is a program constant (env var / macro / #define).

    RC-8 / P3, measured on the canonical: ``AEON_JWT_SECRET`` and
    ``AEON_ENV`` reached the KG as concepts from ``file:auth.py``. A constant
    NAME is a program identifier, not a natural-language concept, and it can
    never be a relation subject either.

    The rule is deliberately narrow and structural — ALL CAPS, one token, at
    least one underscore, at least three letters. Natural-language labels do
    not have that shape (measured: 0 of the 257 canonical labels other than
    those two code constants). It is NOT a blacklist: no name is enumerated.
    """
    if not label:
        return False
    text = label.strip().strip("`")
    if not text or " " in text or "_" not in text:
        return False
    if not _CODE_CONSTANT_RE.match(text):
        return False
    return sum(1 for ch in text if ch.isalpha()) >= 3


_SHOUTED_PHRASE_RE = re.compile(r"^[A-ZÀ-Ü]{2,}(?:\s+[A-ZÀ-Ü0-9]{2,})+$")


def _is_shouted_heading_label(label: str) -> bool:
    """True when *label* is several words all in capitals ("JWT MUST").

    Measured 2026-11-07: "COGNITIVE PROFILE ANALYSIS", "JWT MUST" and "FUTURE
    REUSE" reached the validated candidates from comment headings and emphasis
    in ingested Python files. Prose writes a multi-word name in title case, so
    an all-capitals phrase is a heading or emphasis, not a concept name. A
    single capitalised token (an acronym such as "NATO") is not affected.
    Structural, like the constant rule above: no word is enumerated.
    """
    if not label:
        return False
    return _SHOUTED_PHRASE_RE.match(label.strip().strip("`")) is not None


def _is_standalone_ui_token(label: str) -> bool:
    """True only when the label is a single isolated structural token."""
    tokens = re.findall(r"[a-zà-ü'’]+", _norm(label))
    return len(tokens) == 1 and tokens[0] in _STANDALONE_UI_NORM


def _is_noise_word(word: str) -> bool:
    return _norm(word) in _UI_NOISE_NORM


def _is_nav_sentence(text: str) -> bool:
    """True for menu/SEO/breadcrumb lines that are not real prose."""
    if not text:
        return True
    if "|" in text or "\u2022" in text:
        return True
    low = _norm(text)
    if re.match(
        r"^(?:home|menu|sezioni|rubriche|ultim'?ora|news|login|registrati|"
        r"iscriviti|archivio|categorie|newsletter|cerca|homepage)\b",
        low,
    ):
        return True
    return is_noise_label(text)


def is_noise_label(label: str) -> bool:
    """Return True when a label is a pure UI/menu/boilerplate string that
    should never become a concept or entity.

    Handles single tokens ("Live", "Class", "App"), all-boilerplate phrases
    ("Home News Leggi Altro") and bare fragments that end in a function word.
    """
    low = _norm(label)
    if not low:
        return True
    # RC-8 / P3: a program constant (AEON_ENV, IS_PRODUCTION) is an
    # identifier, never a concept. Checked on the ORIGINAL casing because
    # the discriminator is the ALL-CAPS shape.
    if _is_code_constant_label(label) or _is_shouted_heading_label(label):
        return True
    if _is_code_fragment_label(low):
        return True
    if _is_standalone_ui_token(label):
        return True
    if low in _UI_NOISE_NORM:
        return True
    tokens = re.findall(r"[a-zà-ü'’]+", low)
    if not tokens:
        return True
    if all(_is_noise_word(t) or t in _STOPWORDS for t in tokens):
        return True
    head = tokens[-1]
    if _is_noise_word(head) or head in _STOPWORDS:
        return True
    return False


# ── Semantic normalization (equivalences + deduplication) ───────────────────

_ALIAS_TO_CANONICAL: Dict[str, str] = {}
for _canonical, _aliases in {
    "Artificial Intelligence": (
        "ia", "ai", "intelligenza artificiale", "intelligenze artificiali",
        "artificial intelligence",
    ),
    "Stati Uniti": ("usa", "us", "united states", "stati uniti", "america", "u.s.a."),
    "Regno Unito": ("uk", "united kingdom", "regno unito", "gran bretagna"),
    "Unione Europea": ("ue", "unione europea", "european union"),
    "Metropolitan Museum of Art": ("met", "il met"),
    "Energia Rinnovabile": ("rinnovabile", "rinnovabili", "energie rinnovabili"),
    "Cambiamento Climatico": ("cambiamento climatico", "climate change"),
    "Intelligenza Artificiale Generativa": ("intelligenza artificiale generativa", "generative ai"),
}.items():
    for _a in _aliases:
        _ALIAS_TO_CANONICAL[_a.strip()] = _canonical


class SemanticNormalizer:
    """Unifies equivalent concepts and de-duplicates candidate items."""

    def canonical(self, label: str) -> str:
        """Resolve an alias to its canonical label (case-insensitive)."""
        low = _norm(label)
        if not low:
            return label
        if low in _ALIAS_TO_CANONICAL:
            return _ALIAS_TO_CANONICAL[low]
        for alias, canonical in _ALIAS_TO_CANONICAL.items():
            if low == alias or low.endswith(" " + alias):
                return canonical
        return label

    @staticmethod
    def key(label: str) -> str:
        """Normalized hash key for equivalence detection.

        Collapses case, whitespace, apostrophes and common connector
        particles so equivalent names unify regardless of surface form:
        "BANCA DA ITALIA" == "banca d'Italia" == "Banca D'Italia".
        """
        label = html.unescape(label)
        low = _norm(label)
        low = _LEAD_ARTICLE_RE.sub("", low)
        # connector particles and elided apostrophes -> a neutral separator
        low = re.sub(r"(?<![\w])[’'']+|[\u2019]+", " ", low)
        # connector particles (longest first so "d" doesn't eat "da")
        conn = "|".join(sorted(_NER_CONNECTORS, key=len, reverse=True))
        low = re.sub(rf"(?:{conn})|['’]+", " ", low)
        low = re.sub(r"\s+", " ", low).strip(" .,;:!?\"'")
        return low

    def deduplicate(
        self,
        items: List[Dict[str, Any]],
        key_field: str = "label",
    ) -> List[Dict[str, Any]]:
        """Merge items with equivalent keys: keep the highest confidence and
        union the evidence; this implements requirement 6 (no duplicates)."""
        merged: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for item in items:
            raw = str(item.get(key_field, "") or "").strip()
            if not raw:
                continue
            canonical_label = self.canonical(raw)
            item = dict(item)
            item[key_field] = canonical_label
            key = self.key(canonical_label)
            if key in merged:
                existing = merged[key]
                if float(item.get("confidence", 0.0) or 0.0) > float(
                    existing.get("confidence", 0.0) or 0.0
                ):
                    existing[key_field] = canonical_label
                    existing["confidence"] = item["confidence"]
                    if item.get("category"):
                        existing["category"] = item["category"]
                    if item.get("type"):
                        existing["type"] = item["type"]
                ev = existing.setdefault("evidence", [])
                for e in item.get("evidence", []):
                    if e and e not in ev:
                        ev.append(e)
                # Only records that carry a count (concepts) keep counting:
                # an entity has no such field, and adding one made
                # ExtractedEntity(**merged) raise and abort the whole unit.
                if "occurrences" in existing:
                    existing["occurrences"] = int(existing["occurrences"]) + 1
            else:
                merged[key] = item
                order.append(key)
        return [merged[k] for k in order]


# ── Data containers ──────────────────────────────────────────────────────────

@dataclass
class ExtractedConcept:
    label: str
    category: str = "conoscenza generale"
    confidence: float = 0.5
    occurrences: int = 1
    evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "label": self.label,
            "category": self.category,
            "confidence": round(float(self.confidence), 3),
            "occurrences": self.occurrences,
            "evidence": list(self.evidence)[:3],
        }


@dataclass
class ExtractedEntity:
    name: str
    type: str = "entità"
    confidence: float = 0.5
    evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "confidence": round(float(self.confidence), 3),
            "evidence": list(self.evidence)[:3],
        }


@dataclass
class ExtractedRelation:
    subject: str
    predicate: str
    object: str
    confidence: float = 0.5
    evidence: str = ""
    source_sentence: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "confidence": round(float(self.confidence), 3),
            "evidence": self.evidence[:200],
        }


@dataclass
class ExtractionResult:
    concepts: List[ExtractedConcept] = field(default_factory=list)
    entities: List[ExtractedEntity] = field(default_factory=list)
    relations: List[ExtractedRelation] = field(default_factory=list)
    paragraphs: List[str] = field(default_factory=list)
    source: str = ""
    url: str = ""
    timestamp: float = field(default_factory=time.time)
    extractor_version: str = EXTRACTOR_VERSION
    cleaned_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concepts": [c.to_dict() for c in self.concepts],
            "entities": [e.to_dict() for e in self.entities],
            "relations": [r.to_dict() for r in self.relations],
            "paragraph_count": len(self.paragraphs),
            "source": self.source,
            "url": self.url,
            "timestamp": self.timestamp,
            "extractor_version": self.extractor_version,
        }


# ── HTML cleaning / main-content extraction ──────────────────────────────────

def clean_web_content(content: str) -> Tuple[str, List[str]]:
    """Strip HTML/boilerplate and return (clean_text, paragraphs)."""
    text = (content or "")
    if "<" in text and ">" in text:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(text, "html.parser")
            for tag in soup.find_all(["script", "style", "nav", "footer",
                                      "header", "aside", "iframe", "form",
                                      "button", "label"]):
                tag.decompose()
            for tag in soup.find_all(True):
                if tag.get("aria-label") or tag.get("role") in ("navigation",
                                                                "menu", "search"):
                    tag.decompose()
            main = soup.find("article") or soup.find("main")
            if main is not None:
                text = main.get_text(separator="\n")
            else:
                text = soup.get_text(separator="\n")
        except Exception:
            text = _HTML_RE.sub(" ", text)
    # IMPORTANT: do NOT collapse newlines before splitting lines. If the whole
    # document is normalized into a single line, a single URL/copyright/legal
    # marker anywhere makes _is_boilerplate() drop the ENTIRE document. Keep
    # physical line boundaries so boilerplate filtering stays per-line.
    lines: List[str] = []
    for raw_line in re.split(r"\n+", (text or "")):
        line = _norm_ws(raw_line)
        if not line or len(line) < 20:
            continue
        if _is_boilerplate(line) or is_noise_label(line):
            continue
        lines.append(line)
    paragraphs: List[str] = []
    for line in lines:
        paragraphs.extend(_split_sentences(line))
    paragraphs = [p for p in paragraphs if len(p) >= 15 and not is_noise_label(p)]
    clean = " ".join(paragraphs)
    return clean, paragraphs[:60]


def _split_sentences(text: str) -> List[str]:
    raw = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [s.strip() for s in raw if len(s.strip()) > 5]


# ── Entity extraction ────────────────────────────────────────────────────────

class EntityExtractor:
    """Recognizes persons, organizations, companies, places, products,
    technologies and events; never a bare capitalized fragment."""

    def extract(self, text: str, sentences: List[str]) -> List[ExtractedEntity]:
        entities: List[ExtractedEntity] = []
        seen: Dict[str, str] = {}
        multiword_keys: set = set()

        # 1) multi-word capitalized sequences (proper names), allowing
        #    lower-case connectors and elided forms between capitalized
        #    tokens so compound institutions stay whole ("Banca d'Italia",
        #    "Comune di Modena", "Ministero dell'Interno").
        conn = "|".join(re.escape(c) for c in sorted(_NER_CONNECTORS))
        _conn_alt = r"\s+(?:" + conn + r")(?:['’][A-ZÀ-Ü][\w’'’-]*|['’][a-zà-ü][\w’'’-]*|\s+[A-ZÀ-Ü][\w’'’-]*)"
        _COMPOUND_RE = re.compile(
            r"\b[A-ZÀ-Ü][\w’'’-]*"
            r"(?:\s+[A-ZÀ-Ü][\w’'’-]*|" + _conn_alt + r")*",
        )
        for m in _COMPOUND_RE.finditer(text):
            phrase = m.group(0).strip()
            if len(phrase) < 4:
                continue
            if is_noise_label(phrase):
                continue
            if self._is_fragment(phrase, text, m.start()):
                # strip a leading article ("La Casa Bianca" → "Casa Bianca")
                words = phrase.split()
                if len(words) >= 3 and _norm(words[0]) in _LEAD_ARTICLES:
                    phrase = " ".join(words[1:])
                    if len(phrase) < 4:
                        continue
                elif _norm(phrase) in _KNOWN_LANGUAGES or \
                        _norm(phrase) in _KNOWN_BRANDS or \
                        _norm(phrase) in _KNOWN_PLACES or \
                        _norm(phrase) in _ORG_ACRONYMS:
                    # a single known technology/brand/place is a real entity
                    # even at sentence start ("Python è …", "PostgreSQL usa…")
                    pass
                elif _ELIDED_ARTICLE_RE.match(phrase) is not None and \
                        _ELIDED_ARTICLE_RE.sub("", phrase, count=1)[:1].islower():
                    # Elided-article token ("L'ossigeno", "l'acqua"): the
                    # fragment guard above skips lowercase continuations, so
                    # the tolerance exists ONLY on this branch — strip the
                    # article and fall through to the normal entity-typing
                    # path below (never re-introducing the article).
                    phrase = _ELIDED_ARTICLE_RE.sub("", phrase, count=1)
                else:
                    continue
            etype, conf = self._type_for(phrase, text, m.start())
            if etype is None:
                continue
            self._add(entities, seen, phrase, etype, conf,
                      self._evidence(text, m.start()))
            for w in phrase.split():
                multiword_keys.add(_norm(w))
                # "d'Italia" -> also mark "italia" so the trailing token is
                # not re-extracted as a standalone place/entity.
                multiword_keys.add(_norm(w).replace("'", "").replace("\u2019", ""))
                multiword_keys.add(_norm(w).split("'")[-1].split("\u2019")[-1])

        # 2) honorific / role → following proper noun (person)
        hon = r"\b(?:%s)\s+([A-ZÀ-Ü][\w’'’-]*)\b" % "|".join(_HONORIFICS)
        for m in re.finditer(hon, text, re.IGNORECASE):
            name = m.group(1)
            low_name = _norm(name)
            if not name or not name[0].isupper() or low_name in multiword_keys:
                continue
            # never a bare article/preposition that follows the honorific
            # ("il prof. La …" must not extract "La" as a person)
            if low_name in _LEAD_ARTICLES or low_name in _STOPWORDS:
                continue
            if low_name not in seen:
                self._add(entities, seen, name, "persona", 0.9,
                          self._evidence(text, m.start()))

        # 3) person role-verbs: preceding capitalized name
        verbs = r"\b([A-ZÀ-Ü][\w’'’-]*)\s+(?:%s)\b" % "|".join(_PERSON_VERBS)
        for m in re.finditer(verbs, text, re.IGNORECASE):
            name = m.group(1)
            prev = text[:m.start()].rstrip()
            if prev and prev[-1] in ".!?;:":
                continue
            low_name = _norm(name)
            if not name or not name[0].isupper() or low_name in multiword_keys:
                continue
            if low_name in _LEAD_ARTICLES or low_name in _STOPWORDS:
                continue
            if low_name in _KNOWN_BRANDS or low_name in _KNOWN_PLACES \
                    or low_name in _ORG_ACRONYMS:
                continue
            if name and len(name) > 2 and low_name not in seen:
                self._add(entities, seen, name, "persona", 0.8,
                          self._evidence(text, m.start()))

        # 4) single capitalized tokens with entity context
        for m in re.finditer(r"\b[A-ZÀ-Ü][\w’'’-]*\b", text):
            tok = m.group(0)
            if len(tok) <= 2:
                continue
            low_tok = _norm(tok)
            if low_tok in seen:
                continue
            # never a bare UI/menu token that happens to be capitalized
            if _is_noise_word(tok):
                continue
            # never a bare article/preposition that happens to be capitalized
            if low_tok in _LEAD_ARTICLES or low_tok in _STOPWORDS:
                continue
            # already part of a recognized multi-word entity
            if low_tok in multiword_keys:
                continue
            prev = text[:m.start()].rstrip()
            if not prev or prev[-1] in ".!?;:":
                continue
            if low_tok in _KNOWN_PLACES:
                self._add(entities, seen, tok, "luogo", 0.85,
                          self._evidence(text, m.start()))
                continue
            if low_tok in _KNOWN_LANGUAGES:
                self._add(entities, seen, tok, "tecnologia", 0.8,
                          self._evidence(text, m.start()))
                continue
            if low_tok in _KNOWN_BRANDS:
                self._add(entities, seen, tok, "azienda", 0.8,
                          self._evidence(text, m.start()))
                continue
            if low_tok in _ORG_ACRONYMS:
                self._add(entities, seen, tok, "organizzazione", 0.8,
                          self._evidence(text, m.start()))
                continue
            etype, conf = self._type_for(tok, text, m.start())
            if etype in ("organizzazione", "azienda", "evento") and conf >= 0.6:
                self._add(entities, seen, tok, etype, conf,
                          self._evidence(text, m.start()))

        return entities[:40]

    @staticmethod
    def _add(entities, seen, name, etype, conf, evidence) -> None:
        key = _norm(name)
        if key in seen:
            return
        seen[key] = etype
        entities.append(ExtractedEntity(
            name=_norm_ws(name),
            type=etype,
            confidence=max(0.4, min(0.95, conf)),
            evidence=[evidence] if evidence else [],
        ))

    @staticmethod
    def _evidence(text: str, pos: int) -> str:
        start = max(0, pos - 60)
        return _norm_ws(text[start:pos + 90])

    @staticmethod
    def _is_fragment(phrase: str, text: str, pos: int) -> bool:
        words = phrase.lower().split()
        if words and words[0] in _LEAD_ARTICLES:
            return True
        prev = text[:pos].rstrip()
        if not prev or prev[-1] in ".!?;:":
            return len(words) < 2
        return False

    @classmethod
    def _type_for(cls, phrase: str, text: str, pos: int) -> Tuple[Optional[str], float]:
        low = _norm(phrase)
        window = _sentence_window(text, pos)

        if low in _KNOWN_PLACES:
            return "luogo", 0.85
        if low in _KNOWN_LANGUAGES:
            return "tecnologia", 0.8
        if low in _KNOWN_BRANDS:
            return "azienda", 0.8
        if low in _ORG_ACRONYMS:
            return "organizzazione", 0.8
        if any(low.endswith(s) for s in ("s.p.a.", "spa", "s.r.l.", "srl",
                                         "inc.", "ltd.", "llc", "group",
                                         "foundation", "institute",
                                         "university", "università",
                                         "agency", "authority", "governo")):
            return "organizzazione", 0.85
        # compound institution names: "Banca d'Italia", "Ministero
        # dell'Interno", "Comune di Modena", "Prefettura di ..." are
        # organizations even though the trailing word alone is a place.
        if " " in low and any(
            low.startswith(prefix + " ") or low.startswith(prefix + "'")
            or low.startswith(prefix + "\u2019")
            for prefix in _ORG_PREFIXES
        ):
            return "organizzazione", 0.85
        if any(s in window for s in ("ha partecipato", "ha annunciato",
                                     "ha firmato", "guida", "dirige",
                                     "presiede", "sostiene", "presidente",
                                     "ministro", "capitano", "allenatore",
                                     "commissario", "sindaco", "premier",
                                     "papa", "re ", "regina", "signor",
                                     "prof", "dott", "direttore")):
            return "persona", 0.75
        if any(_hint_is_nominal(text, pos, s) for s in _LOCATION_HINTS):
            return "luogo", 0.75
        if any(_hint_is_nominal(text, pos, s) for s in _EVENT_HINTS):
            return "evento", 0.7
        if any(s in low for s in _TECH_HINTS):
            return "tecnologia", 0.6
        return None, 0.0


_LEAD_ARTICLES = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "un'",
    "al", "alla", "ai", "alle", "agli", "del", "della", "dei", "delle",
    "degli", "dal", "dalla", "dai", "dalle", "dall", "the", "a", "an",
    "oltre", "ma", "e", "o", "in", "di", "su", "per", "con", "che",
    "questo", "questa", "questi", "queste", "quello", "quella",
}


# ── Concept extraction ───────────────────────────────────────────────────────

class ConceptExtractor:
    """Extracts real concepts (with category) from text, never the first
    words of a title and never bare fragments like 'Live' or 'Programma'."""

    def __init__(self) -> None:
        self._validation = None

    def _validator(self):
        if self._validation is None:
            from core.concept_validation_layer import ConceptValidationLayer
            self._validation = ConceptValidationLayer()
        return self._validation

    def extract(
        self,
        text: str,
        sentences: List[str],
        entities: List[ExtractedEntity],
    ) -> List[ExtractedConcept]:
        low = text.lower()
        pool: Dict[str, Dict[str, Any]] = {}

        def add(label: str, category: str, conf: float, sent: str) -> None:
            label = _norm_ws(label)
            if not label or len(label) < 3:
                return
            if is_noise_label(label):
                return
            if self._validator().is_valid(label, text):
                key = _norm(label)
                entry = pool.setdefault(key, {
                    "label": label,
                    "category": category,
                    "confidence": conf,
                    "occurrences": 0,
                    "evidence": [],
                })
                entry["occurrences"] += 1
                if sent and sent not in entry["evidence"]:
                    entry["evidence"].append(sent)

        # 1) typed entities are concepts too
        for e in entities:
            add(e.name, self._entity_category(e.type), e.confidence,
                e.evidence[0] if e.evidence else "")

        # 2) curated domain phrases (multi-word, real concepts)
        for category, phrases in _DOMAIN_PHRASES.items():
            for phrase in phrases:
                if phrase in low:
                    add(phrase, category, 0.7, self._sentence_with(sentences, phrase))

        # 3) open noun phrases: only when they recur or are visibly named
        for sent in sentences:
            for m in re.finditer(
                r"\b([a-zà-ü’']+\s+)+[a-zà-ü’']+\b", sent, re.IGNORECASE
            ):
                phrase = _norm_ws(m.group(0))
                words = phrase.split()
                if not (2 <= len(words) <= 4):
                    continue
                if any(w in _LEAD_ARTICLES or w in _STOPWORDS for w in words):
                    continue
                head = words[-1]
                if len(head) < 3 or head in _GENERIC_HEADS:
                    continue
                if self._recurring_or_named(phrase, sentences, words):
                    add(phrase, self._category(phrase, sent), 0.55, sent)

        concepts = []
        for key, entry in pool.items():
            entry["confidence"] = min(
                0.95, entry["confidence"] + 0.03 * entry["occurrences"])
            concepts.append(ExtractedConcept(
                label=entry["label"],
                category=entry["category"],
                confidence=entry["confidence"],
                occurrences=entry["occurrences"],
                evidence=entry["evidence"][:3],
            ))
        concepts.sort(key=lambda c: (c.occurrences, c.confidence), reverse=True)
        return concepts[:40]

    @staticmethod
    def _sentence_with(sentences: List[str], phrase: str) -> str:
        low = phrase.lower()
        for s in sentences:
            if low in s.lower():
                return s
        return ""

    @staticmethod
    def _recurring_or_named(phrase: str, sentences: List[str], words: List[str]) -> bool:
        low = phrase.lower()
        hits = sum(1 for s in sentences if low in s.lower())
        if hits >= 2:
            return True
        # multi-word capitalized variant anywhere in the text
        cap = " ".join(w.capitalize() for w in words)
        return any(cap in s for s in sentences)

    @staticmethod
    def _entity_category(etype: str) -> str:
        mapping = {
            "persona": "Persone",
            "organizzazione": "Organizzazioni",
            "azienda": "Organizzazioni",
            "luogo": "Geografia",
            "evento": "Eventi",
            "tecnologia": "Tecnologia",
        }
        return mapping.get(etype, "conoscenza generale")

    def _category(self, phrase: str, sentence: str) -> str:
        low = (phrase + " " + sentence).lower()
        best = "conoscenza generale"
        best_score = 0
        for category, keywords in _CATEGORY_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in low)
            if score > best_score:
                best_score = score
                best = category
        return best


# Parts of a proper noun that are lower-case connectors (Italian orgs,
# institutions, places, companies). Allowing these between capitalized tokens
# keeps compound entities whole ("Banca d'Italia", "Comune di Modena",
# "Ministero dell'Interno") instead of splitting at the lowercase particle.
# Apostrophe is handled separately by the compound regex (with connectors
# like "d", "dell", "dall", "l" before "'Italia").
_NER_CONNECTORS = {
    "d", "de", "di", "da", "del", "dello", "della", "dei", "delle",
    "dell", "dall", "della", "nella", "nel", "in", "van", "von",
    "of", "the", "and", "for", "at", "los", "las", "la", "el",
    "du", "le", "per", "della",
}

_GENERIC_HEADS = {
    "cosa", "parte", "modo", "caso", "punto", "tipo", "stato", "processo",
    "sistema", "elemento", "componente", "oggetto", "valore", "dato", "dati",
    "informazione", "contenuto", "attività", "area", "campo", "contesto",
    "struttura", "thing", "stuff", "item", "way", "kind", "type", "part",
    "case", "point", "info", "anno", "anni", "giorno", "giorni", "volta",
    "volte", "persona", "persone", "problema", "problemi", "nuovo", "nuova",
    "nuovi", "nuove", "grande", "grandi", "piccolo", "piccola", "piccoli",
    "dopo", "prima", "oggi", "ieri", "solo", "anche", "ancora",
}

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "un'", "l'",
    "di", "del", "della", "dei", "delle", "degli", "da", "dal", "dalla",
    "e", "ed", "o", "a", "ad", "in", "con", "per", "su", "che", "come",
    "cosa", "se", "ma", "anche", "più", "non", "tra", "fra", "era", "erano",
    "sono", "è", "sta", "stava", "stato", "stata", "stati", "state", "tutto",
    "tutti", "tutte", "tutta", "questo", "questa", "questi", "queste",
    "quello", "quella", "quelli", "quelle", "oltre", "verso", "durante",
    "dopo", "prima", "ogni", "nessun", "molto", "molta", "molti", "molte",
    "poco", "poca", "pochi", "poche", "quindi", "allora", "perciò", "invece",
    "ecco", "ancora", "sempre", "già", "poi", "appena", "quasi", "the", "and",
    "for", "with", "that", "this", "these", "those", "from", "into", "after",
    "sul", "sulla", "sullo", "sulle", "sui", "sugli", "nel", "nella",
    "nello", "nelle", "nei", "negli", "dall", "sull",
}


# ── Definitional identity frames → `same_as` ──────────────────────────────────
# `same_as` is a canonical logical relation (RelationType.SAME_AS) and the only
# AEON predicate that is EXCLUSIVE by definition: for one subject, two
# different objects cannot both be "the same entity". That is what makes a
# contradiction *provable* (core.conflict_semantics rule 5) rather than a mere
# string difference. These frames only let the prose EXPRESS that relation; the
# verdict is always decided by the ontology/conflict layer, never here.
# `is_a` stays NON_EXCLUSIVE: a multi-valued type is not a contradiction.
_IDENTITY_FRAMES: Tuple[re.Pattern, ...] = (
    re.compile(r"^(?P<subj>.+?)\s+(?:è|e|sono|is|are|was|were)\s+"
               r"(?:(?:il|lo|la|l'|the)\s+)?"
               r"(?:stess[oa]|same|the\s+very\s+same)\s+"
               r"(?:prodotto|software|sistema|dispositivo|strumento|entità|"
               r"product|software|system|device|tool|entity)?\s*"
               r"(?:(?:di|del|dello|della|dei|degli|delle|as|of)\s+|dell['’]\s*)"
               r"(?P<obj>.+?)\s*[.!?]?\s*$",
               re.IGNORECASE),
    re.compile(r"^(?P<subj>.+?)\s+(?:è|e|sono|is|are|was|were)\s+"
               r"(?:un|uno|una|an|a|the)\s+"
               r"(?:alias|sinonimo|equivalent[ea])\s+"
               r"(?:di|della|of|for|to)\s+(?P<obj>.+?)\s*[.!?]?\s*$",
               re.IGNORECASE),
    re.compile(r"^(?P<subj>.+?)\s+(?:coincide\s+con|coincides\s+with|"
               r"equivale\s+a|equivalent\s+to|coincide)\s+"
               r"(?P<obj>.+?)\s*[.!?]?\s*$",
               re.IGNORECASE),
)


# ── Spatial / locative frames → explicit location predicates (RC-10 F1.1) ────
# FASE 1.0 measured 86 of 117 non-recovered DEV facts as `no_applicable_schema`,
# sub-split `frame_missing` 58 / `predicate_class_missing_from_system` 28. The
# largest measured family is `location` (28 DEV facts): the extractor had no
# frame for the Italian locative predicates at all, so the facts were never
# emitted (and the copula branch then read "Parigi è la capitale della Francia"
# as `is_a`).
#
# Everything here is a GENERAL grammar rule over a locative predicate: no
# benchmark sentence, no corpus-specific lexicon, no per-entity exception. Each
# frame asserts a pair that the predicate itself expresses; the class of the
# assertion (M3) is carried by the declared predicate.
#
# The subject group is non-greedy on purpose: it expands only as far as needed
# for the predicate to match, which keeps "La Basilica di San Pietro è in
# Vaticano" together instead of splitting at the first capitalised token.
_FRAME_SUBJECT = r"(?P<subj>[A-ZÀ-Ü][\w’'’-]*(?:\s+[\w’'’-]+){0,8}?)"

# Locative prepositions, longest-first so `all'` never loses to `al` and
# `nella` never loses to `nel`. Italian elides the article on the preposition,
# so every family has an apostrophe form.
_LOC_PREP = (
    r"(?:(?:vicino\s+a|nei\s+pressi\s+di|accanto\s+a|a\s+fianco\s+di|"
    r"alla|alle|agli|allo|ai|al|ad|a|"
    r"nella|nelle|negli|nello|nei|nel|"
    r"sulla|sulle|sugli|sullo|sui|sul|"
    r"dentro|presso|in)\s+|(?:all|nell|sull)['’])"
)

#: Elided article on a noun phrase ("L'Etna" → "Etna"). The shared
#: ``_LEAD_ARTICLE_RE`` handles only space-separated articles, so the frame
#: normaliser resolves the apostrophe form locally instead of changing the
#: global normaliser that every other extraction path depends on.
_ELIDED_ARTICLE_RE = re.compile(r"^(?:l|un|d)['’]", re.IGNORECASE)


def _strip_elided_article(text: str) -> str:
    out = text
    for _ in range(2):
        stripped = _ELIDED_ARTICLE_RE.sub("", out)
        if stripped == out:
            break
        out = stripped
    return out


#: (compiled frame, predicate). The frame must expose `subj` and `obj`.
_FACT_FRAMES: Tuple[Tuple[re.Pattern, str], ...] = (
    # X si trova / si trovano / si trovava + locative
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+si\s+trov(?:a|ano|ava|avano|erano)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X è/sono situato|locato|collocato + locative
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:è|sono|era|erano)\s+"
                r"(?:situat[oaie]|locat[oaie]|collocat[oaie])\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X ha/hanno sede + locative
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:ha|hanno|aveva|avevano)\s+sede\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X nasce/nascono + locative (river source, institution origin)
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:nasce|nascono|nacquero|nasceva)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X avviene/avvengono + locative (a process taking place somewhere)
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:avviene|avvengono|avvenne|"
                r"avvenivano)\s+" + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$",
                re.IGNORECASE),
     "located_in"),
    # X scorre/scorrono + locative (a flow through a medium)
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:scorre|scorrono|scorreva)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X è/sono in|a <Proper noun> — narrow copula locative. The object must be
    # capitalised: "è in grado di", "è in uso", "è in corso", "è in riunione"
    # are not places. The inline ``(?-i:…)`` keeps THAT character case-sensitive
    # inside an otherwise case-insensitive pattern.
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:è|sono|era|erano)\s+"
                r"(?:nel|nella|nello|nei|negli|nelle|in|a|ad)\s+"
                r"(?P<obj>(?-i:[A-ZÀ-Ü]).+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X sovrasta/domina Y — spatial dominance; the annotated class is location
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:sovrasta|sovrastano)\s+"
                r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
    # X attraversa/taglia Y — a path crossing a place
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:attraversa|attraversano|"
                r"attraversava|taglia|tagliano)\s+(?P<obj>.+?)[.!?]?\s*$",
                re.IGNORECASE),
     "crosses"),
    # X bagna Y — a watercourse touching a place
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:bagna|bagnano|bagnava)\s+"
                r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "crosses"),
    # X è usato / utilizzato / impiegato per Y; X serve a/per Y — purpose
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:(?:è|sono|viene|vengono|era|erano)\s+"
                r"(?:usat[oaie]|utilizzat[oaie]|impiegat[oaie])\s+per|"
                r"serv(?:e|ono|iva|ivano)\s+(?:a|per))\s+"
                r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "used_for"),
    # X sfocia + locative — a river mouth
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:sfocia|sfociano|sfociava)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "flows_into"),
    # X è la capitale / il capoluogo di Y. ``dell`` without an apostrophe is
    # the same article after ASCII normalisation ("dell Italia").
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:è|era|sono|erano)\s+"
                r"(?:la|il)\s+(?:capitale|capoluogo)\s+"
                r"(?:(?:della|dello|delle|degli|dei|del|di)\s+|(?:dell|d)['’]\s*|dell\s+)"
                r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "capital_of"),
    # La capitale / il capoluogo di Y è X — the definite description. Same
    # fact as the frame above, so the same predicate and direction
    # (holder X -> Y): one fact, one representation in the graph. It was
    # read by the copula branch as ``Y has X``, a multi-valued predicate, so a
    # second source naming another capital was never a conflict. Both names
    # must be capitalised (proper nouns); the inline ``(?-i:…)`` keeps that
    # check case-sensitive inside the case-insensitive pattern.
    (re.compile(r"^(?:la|il)\s+(?:capitale|capoluogo)\s+"
                r"(?:(?:della|dello|delle|degli|dei|del|di)\s+|(?:dell|d)['’]\s*|dell\s+)"
                r"(?P<obj>(?-i:[A-ZÀ-Ü]).+?)\s+(?:è|era|è\s+stata|fu)\s+"
                r"(?P<subj>(?-i:[A-ZÀ-Ü])[\w’'’-]*(?:\s+(?-i:[A-ZÀ-Ü])[\w’'’-]*){0,4})"
                r"[.!?]?\s*$", re.IGNORECASE),
     "capital_of"),
    # X ospita/ospitavano Y — a venue hosting an event
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:ospita|ospitano|ospitava|"
                r"ospitavano|ha\s+ospitato|hanno\s+ospitato)\s+"
                r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "hosts"),
    # X si svolge / si sono tenute + locative — an event taking place
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+si\s+(?:svolge|svolgono|svolse|"
                r"tenne|tennero|sono\s+tenut[ie]|è\s+tenut[oa]|tiene|tengono)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "held_in"),
    # X lavora/lavorò/insegna + locative — a role based at an institution
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:lavora|lavorò|lavorava|"
                r"lavoravano|insegna|insegnò|insegnava)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)[.!?]?\s*$", re.IGNORECASE),
     "works_at"),
    # X morì/morirono/morto/fu morto + locative — a death taking place at an
    # optional trailing temporal modifier (e.g. "nel 1642") is consumed so
    # that the location stays the object of the frame.
    (re.compile(r"^" + _FRAME_SUBJECT + r"\s+(?:morì|morirono|morto|"
                r"fu\s+morto|fu\s+morta|morita|morta)\s+"
                + _LOC_PREP + r"(?P<obj>.+?)"
                r"(?:\s+(?:nel|nell'|anno)\s+\d{3,4})?[.!?]?\s*$", re.IGNORECASE),
     "located_in"),
)

# A frame asserts only when the sentence is assertive. A conditional premise, a
# question or reported speech state nothing about the world.
_FRAME_NONASSERTIVE = re.compile(
    r"^(?:se|qualora|quando|ove|if|unless|whether|benché|sebbene|purché)\b",
    re.IGNORECASE,
)
_FRAME_REPORTED = re.compile(
    r"\b(?:afferma|affermano|affermava|sostiene|sostengono|sosteneva|dichiara|"
    r"dichiarano|riporta|riportano|racconta|raccontano|secondo|says|said|"
    r"claims|claimed|according\s+to)\b",
    re.IGNORECASE,
)
#: A hedge or a reported belief states no fact: "Forse la Terra è piatta" must
#: never become ``Terra is_a piatta``. "secondo" alone is not listed here because
#: it is also an ordinal ("il secondo pianeta").
_HEDGED_CLAIM = re.compile(
    r"\b(?:forse|probabilmente|presumibilmente|possibilmente|"
    r"pare\s+che|sembra\s+che|sembrerebbe|parrebbe|"
    r"si\s+(?:dice|ritiene|crede|pensa|racconta|narra|presume|suppone)|"
    r"(?:dicono|credono|pensano|ritengono|narrano)\s+che|"
    r"secondo\s+(?:alcuni|alcune|molti|molte|certi|certe|taluni|qualcuno|"
    r"la\s+leggenda|la\s+tradizione|voci)|"
    r"potrebbe|potrebbero|dovrebbe|dovrebbero|sarebbe|sarebbero|"
    r"perhaps|maybe|probably|possibly|allegedly|reportedly|supposedly|"
    r"(?:might|may|could)\s+be)\b",
    re.IGNORECASE,
)
_FRAME_NEGATION = re.compile(
    r"\b(?:non|né|neppure|nemmeno|mai|nessun|nessuna|nessuno|"
    r"not|never|no)\b", re.IGNORECASE)

#: Container heads that carry the location in the genitive ("bagna il centro di
#: Roma" asserts Roma, not "il centro di Roma"). The genitive may be elided
#: ("la catena dell'Himalaya"), so the apostrophe forms are accepted here; a
#: bare ``di`` still requires its own word boundary so "dintorni" is never
#: split into "di" + "ntorni".
_SPATIAL_CONTAINER = re.compile(
    r"^(?:centro|cuore|parte|territorio|periferia|sobborghi|dintorni|"
    r"catena|massiccio|gruppo|sistema)\s+"
    r"(?:di\s+|dell['’]\s*|della\s+|delle\s+|degli\s+|dello\s+|dei\s+|del\s+)"
    r"(.+)$",
    re.IGNORECASE)


#: Category apposition: a common-noun category followed by the proper name it
#: classifies ("il fiume Arno", "il lago di Garda", "la città di Roma"). The
#: fact is about the named entity, so the category is not part of the label.
#: The capital lookahead is case-sensitive on purpose: "il teatro alla Scala"
#: and "la città vecchia" are not appositions.
#: Case-SENSITIVE on the class noun on purpose. ``il fiume Arno`` names the
#: river Arno, but ``Monte Rosa`` is a proper name whose first token happens to
#: be a class noun — stripping it would turn the entity into ``Rosa`` and
#: silently move the fact to a different subject. A lowercase class noun is an
#: apposition; a capitalised one is part of the name.
_CATEGORY_APPOSITION = re.compile(
    r"^(?:fiume|lago|monte|monti|città|regione|isola|mare|valle|deserto|"
    r"vulcano|penisola|arcipelago|provincia|comune|quartiere|borgo)\s+"
    r"(?:(?:di|del|della|delle|degli|dei|dello)\s+|(?:dell|d)['’]\s*)?"
    r"(?=(?-i:[A-ZÀ-Ü]))")


def _strip_category_apposition(label: str) -> str:
    """``il fiume Arno`` → ``Arno``; ``il lago di Garda`` → ``Garda``."""
    stripped = _CATEGORY_APPOSITION.sub("", label, count=1).strip()
    return stripped or label


#: A trailing "a/ad/in <Proper Name>" after a head noun names a place.
_TRAILING_PLACE = re.compile(
    r"^(?P<head>.+?)\s+(?:a|ad|in)\s+(?-i:[A-ZÀ-Ü])[\w’'-]*"
    r"(?:\s+(?-i:[A-ZÀ-Ü])[\w’'-]*)*$")


def _spatial_object(raw: str) -> str:
    """Normalise a locative object: drop the article and resolve a container
    genitive to the place it names."""
    obj = _norm_ws(raw or "")
    obj = obj.strip(" \t.,;:—–-'\"()[]")
    obj = _strip_elided_article(obj)
    obj = _strip_lead_determiners(obj)
    m = _SPATIAL_CONTAINER.match(obj)
    if m:
        obj = m.group(1).strip()
    obj = _strip_category_apposition(obj)
    # "attraversa il fiume a Firenze": the place where it happens is not part
    # of what is crossed.
    tail = _TRAILING_PLACE.match(obj)
    if tail:
        obj = _strip_lead_determiners(tail.group("head").strip())
    return obj


def _collapse_repeated_tokens(text: str) -> str:
    """Collapse a token repeated by HTML flattening.

    Stripping tags from ``<h1>Milano</h1><p>Milano è …`` yields
    ``Milano Milano è …``: the heading and the paragraph start with the same
    word. The repeat is an artefact of the flattening, not of the prose, and it
    would otherwise bind the subject as ``Milano Milano``. Only *matching* uses
    this text; the stored evidence is always the raw sentence.
    """
    out: List[str] = []
    for word in text.split():
        if out and out[-1].lower() == word.lower():
            continue
        out.append(word)
    return " ".join(out)


def _frame_ready_text(sentence: str) -> str:
    """Return the sentence if it can assert a fact, else ``""``.

    A frame asserts only when the sentence is assertive and not reported
    speech: a question, a conditional premise or a quotation states nothing
    about the world. Shared by every frame table so the four guards cannot
    drift apart.
    """
    text = _HTML_RE.sub(" ", sentence)
    text = _collapse_repeated_tokens(_norm_ws(text)).strip()
    if not text or text.endswith("?"):
        return ""
    if _FRAME_NONASSERTIVE.match(text) or _INTERROGATIVE_OPENERS.match(text):
        return ""
    if _FRAME_REPORTED.search(text) or _HEDGED_CLAIM.search(text):
        return ""
    return text


def _match_fact_frames(sentence: str) -> List[Tuple[str, str, str]]:
    """Return ``(subject, predicate, object)`` asserted by a locative frame.

    Empty when the sentence is non-assertive (conditional, question, reported
    speech) or when a negation governs the predicate. The returned subject and
    object are raw captures: the caller maps them to known labels.
    """
    stripped = _frame_ready_text(sentence)
    if not stripped:
        return []
    out: List[Tuple[str, str, str]] = []
    for frame, predicate in _FACT_FRAMES:
        m = frame.match(stripped)
        if not m:
            continue
        # A negation anywhere before the object governs the predicate:
        # "Il Danubio non attraversa Vienna" asserts nothing. Checking the
        # prefix (not the whole sentence) keeps "i test non verdi" affirmative,
        # because there the marker lies inside the object. The prefix ends at
        # the LATER argument: in a definite description ("La capitale della
        # Spagna non è Barcellona") the subject follows the object.
        cut = max(m.start("obj"), m.start("subj"))
        if _FRAME_NEGATION.search(stripped[:cut]):
            continue
        subj = _strip_lead_determiners(
            _strip_elided_article(_norm_ws(m.group("subj"))))
        subj = _strip_category_apposition(subj)
        obj = _spatial_object(m.group("obj"))
        if subj and obj:
            out.append((subj, predicate, obj))
        break  # one spatial assertion per sentence: never stack frames
    return out


# ── Creation frames → explicit ``created`` predicate (RC-10 F1.1 batch 2) ────
# FASE 1.0 measured 11 DEV facts in the ``creation`` class, 9 of them recovered
# by no schema at all: the extractor had no rule for the Italian verbs of
# making and none for the passive construction, which inverts the arguments
# ("La Gioconda fu dipinta da Leonardo" = Leonardo created the Gioconda).
#
# Everything below is a general grammar rule — no benchmark sentence, no
# per-entity exception, no corpus lexicon. Two shapes only, because Italian
# marks the voice morphologically:
#
#   active  : <creator> <verb>            <work>  → created(creator, work)
#   passive : <work> <aux> <participle> da <agent> → created(agent, work)
#
# ``compost[oaie]`` is deliberately absent from the participle list: "è composto
# da" names the parts of a whole (composition/meronymy), not its maker. Reading
# it as creation would fabricate a maker out of a partitive phrase — the exact
# failure mode RC-7 exists to prevent.
_CREATION_VERBS = (
    r"(?:"
    r"dipinse|dipinsero|dipingeva|dipingevano|"
    r"scrisse|scrissero|scriveva|scrivevano|"
    r"scolpì|scolpirono|scolpiva|scolpivano|"
    r"compose|composero|componeva|componevano|"
    r"inventò|inventarono|inventava|inventavano|"
    r"costruì|costruirono|costruiva|costruivano|"
    r"fondò|fondarono|fondava|fondavano|"
    r"creò|crearono|creava|creavano|"
    r"progettò|progettarono|progettava|progettavano|"
    r"realizzò|realizzarono|realizzava|realizzavano|"
    r"disegnò|disegnarono|disegnava|disegnavano|"
    r"firmò|firmarono|firmava|firmavano|"
    r"pubblicò|pubblicarono|pubblicava|pubblicavano"
    r")"
)

#: Compound past: "ha dipinto", "hanno costruito". The auxiliary must be
#: followed by a participle of the same families, so a possessive or an
#: existential "ha" ("ha un sorriso") can never pass.
_CREATION_HAVE = (
    r"(?:ho|hai|ha|abbiamo|avete|hanno|aveva|avevano)\s+"
    r"(?:dipinto|scritto|scolpito|composto|inventato|costruito|fondato|"
    r"creato|progettato|realizzato|disegnato|firmato|pubblicato)"
)

#: Passive auxiliaries, longest-first so "è stata" never loses to bare "è".
_CREATION_AUX = (
    r"(?:furono\s+stat[ie]|fu\s+stat[oa]|è\s+stat[oa]|sono\s+stat[ie]|"
    r"erano\s+stat[ie]|era\s+stat[oa]|venne\s+stat[oa]|"
    r"vennero\s+stat[ie]|furono|fu|vennero|venne|sono|è|erano|era)"
)

#: Participles of the same verbs (``compost-`` excluded, see above).
_CREATION_PARTICIPLE = (
    r"(?:dipint[oaie]|scritt[oaie]|scolpit[oaie]|inventat[oaie]|"
    r"costruit[oaie]|fondat[oaie]|creat[oaie]|progettat[oaie]|"
    r"realizzat[oaie]|disegnat[oaie]|firmat[oaie]|pubblicat[oaie])"
)

#: Agent prepositions of the passive frame, elided form first.
_CREATION_AGENT_PREP = r"(?:dall['’]\s*|dalle|dagli|dalla|dallo|dai|dal|da)"

#: A trailing temporal modifier names *when*, never *who*: strip it from the
#: captured phrase instead of binding it into the label ("Magna Carta nel 1215").
_CREATION_TRAIL = re.compile(
    r"\s+(?:nel|nello|nella|nei|negli|nelle|durante\s+il|intorno\s+al|"
    r"verso\s+il|a\s+partire\s+dal|il\s+giorno)\s+"
    r"(?:\d+|I{1,3}|IV|VI{0,3}|IX|XI{1,3}|XII|XIII|XIV|XV|XVI|XVII|XVIII|"
    r"XIX|XX|Quattrocento|Cinquecento|Seicento|Settecento|Ottocento|"
    r"Novecento)\b.*$",
    re.IGNORECASE,
)

#: ``(frame, inverts_arguments)``. The passive frame's agent must start with a
#: capital letter: "da tempo", "da sempre", "da allora" are not agents.
_CREATION_FRAMES: Tuple[Tuple[re.Pattern, bool], ...] = (
    (
        re.compile(
            r"^" + _FRAME_SUBJECT + r"\s+(?:" + _CREATION_VERBS + r"|"
            + _CREATION_HAVE + r")\s+(?P<obj>.+?)[.!?]?\s*$",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        re.compile(
            r"^(?P<obj>.+?)\s+" + _CREATION_AUX + r"\s+"
            + _CREATION_PARTICIPLE + r"\s+" + _CREATION_AGENT_PREP
            + r"\s*(?P<subj>(?-i:[A-ZÀ-Ü]).+?)[.!?]?\s*$",
            re.IGNORECASE,
        ),
        True,
    ),
)

_CREATION_TRIM = " \t.,;:—–-'\"()[]"


def _creation_label(raw: str) -> str:
    """Normalise a captured creator/work phrase for the creation frame.

    Local by design: the shared normalisers are used unchanged, and the two
    frame-only rules (elided article, trailing temporal modifier) do not leak
    into any other extraction path.
    """
    text = _norm_ws(raw or "").strip(_CREATION_TRIM)
    text = _CREATION_TRAIL.sub("", text).strip(_CREATION_TRIM)
    text = _strip_elided_article(text)
    text = _strip_lead_determiners(text)
    text = _strip_category_apposition(text)
    return text


def _match_creation_frames(sentence: str) -> List[Tuple[str, str, str]]:
    """Return ``(creator, "created", work)`` asserted by a creation frame.

    The direction is always creator → work, including in the passive voice: the
    grammar is inverted, the fact is not. Empty when the sentence is
    non-assertive or a negation governs the predicate.
    """
    stripped = _frame_ready_text(sentence)
    if not stripped:
        return []
    for frame, inverts in _CREATION_FRAMES:
        m = frame.match(stripped)
        if not m:
            continue
        # In the active frame the negation precedes the object; in the passive
        # one it precedes the agent ("non fu dipinta"). Anchoring on the second
        # argument covers both without scanning text that belongs to the first.
        if _FRAME_NEGATION.search(stripped[: m.start("obj") if not inverts
                                       else m.start("subj")]):
            continue
        subj = _creation_label(m.group("subj"))
        obj = _creation_label(m.group("obj"))
        if not subj or not obj or _norm(subj) == _norm(obj):
            return []
        return [(subj, "created", obj)]
    return []


# ── Meronymy frames → ``part_of`` / ``composed_of`` (RC-10 F1.1 batch 3a) ───
# FASE 1.0 attributed most of the remaining DEV gap to families that had no
# rule at all. Meronymy is one of them: the extractor read every partitive
# sentence through the copula branch and emitted the *whole predicate phrase*
# as a class name — "Il Monte Bianco è la vetta più alta delle Alpi" became
# ``Monte Bianco is_a "vetta più alta delle Alpi"`` and the true pair
# (Monte Bianco, Alpi) was lost.
#
# Three shapes, all general Italian grammar:
#
#   superlative : <part> è <art> <head> più <adj> <genitive> <Whole>
#                 the genitive head is the WHOLE, the subject is the PART;
#   geographic  : <place> è <art> <geo-head> <genitive> <Whole>
#                 only when the head noun names a geographic class;
#   membership  : <part> fa/fanno parte <genitive> <Whole>
#
# The genitive head must be **capitalised** to count as a whole. A lowercase
# head ("del sistema solare", "della storia moderna") is a property/superlative
# comparison, not a partitive: emitting ``part_of`` there would fabricate a
# meronymy fact out of an intensity claim. That single rule is what keeps
# "Giove è il pianeta più grande del sistema solare" out of the KG as a
# meronymy edge.
_GENITIVE_PREP = (
    r"(?:dell['’]\s*|delle|degli|della|dello|dei|del|d['’]\s*|di)"
)

#: Geographic head nouns. A *class* lexicon (general geography), never a list
#: of corpus entities: "un dipinto di Leonardo" and "uno strumento di legno"
#: are not partitives, "una regione dell'Italia" is. Closing the class keeps
#: the creator-genitive false positive (``part_of Leonardo``) impossible.
_GEO_HEAD_NOUNS = (
    r"(?:arcipelago|isola|penisola|regione|provincia|città|comune|paese|stato|"
    r"nazione|continente|catena|massiccio|gruppo|sistema|valle|pianura|"
    r"altopiano|deserto|mare|oceano|lago|fiume|monte|montagna|vulcano|golfo|"
    r"baia|stretto|canale|foresta|parco|territorio|distretto|contea|"
    r"repubblica|impero|regno|ducato|capoluogo|frazione|quartiere|sobborgo)"
)

_ELIDED_ARTICLE = r"(?:(?:il|lo|la|i|gli|le)\s+|l['’]\s*)"

#: ``<part> è <art> <head> più <adj> <genitive> <Whole>``. The middle is
#: bounded (at most a three-token head and a three-token adjective) so the
#: frame can never swallow an unrelated clause to reach a distant genitive.
_SUPERLATIVE_GENITIVE = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+(?:è|sono|era|erano|fu|furono)\s+"
    + _ELIDED_ARTICLE +
    r"[\wÀ-ÿ’'’-]+(?:\s+[\wÀ-ÿ’'’-]+){0,2}?\s+più\s+"
    r"[\wÀ-ÿ’'’-]+(?:\s+[\wÀ-ÿ’'’-]+){0,2}?\s+"
    + _GENITIVE_PREP + r"\s*(?P<obj>(?-i:[A-ZÀ-Ü]).+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<place> è <art> <geo-head> <genitive> <Whole>``. The whole is the leading
#: capitalised run: "dell'Asia orientale" asserts ``Asia``, not the adjective
#: that follows it. A lowercase tail ("Italia meridionale") is a modifier of the
#: whole, never part of its name.
_GEO_GENITIVE = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+(?:è|sono|era|erano|fu|furono)\s+"
    r"(?:(?:un|uno|una)\s+|" + _ELIDED_ARTICLE + r")"
    r"(?:" + _GEO_HEAD_NOUNS + r")\s+" + _GENITIVE_PREP + r"\s*"
    r"(?P<obj>(?-i:[A-ZÀ-Ü])[\wÀ-ÿ’'’-]*"
    r"(?:\s+(?-i:[A-ZÀ-Ü])[\wÀ-ÿ’'’-]*){0,2})"
    r"(?:\s+[\wÀ-ÿ’'’-]+){0,4}[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<part> fa/fanno parte <genitive> <Whole>``. The object keeps its whole
#: phrase ("apparato respiratorio"), never only the last token.
_MEMBERSHIP = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+"
    r"(?:fa|fanno|faceva|facevano|fece|fecero)\s+parte\s+"
    + _GENITIVE_PREP + r"\s*(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<whole> è compost[oaie] da <part> (e|,) <part>`` — composition, not
#: creation: ``compost-`` names the parts of a whole, never a maker.
_COMPOSITION = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+(?:è|sono|era|erano|fu|furono)\s+"
    r"compost[oaie]\s+da\s+(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

_MERONYMY_TRIM = " \t.,;:—–-'\"()[]"

#: Coordinating separators of a composition list. Longest first, so " e " is
#: never split before the elided form " ed ".
_COMPOSITION_SEP = re.compile(r"\s*,\s*|\s+(?:e|ed|et)\s+", re.IGNORECASE)


def _meronymy_label(raw: str) -> str:
    """Normalise a captured meronymy phrase (frame-local rules only)."""
    text = _norm_ws(raw or "").strip(_MERONYMY_TRIM)
    text = _strip_elided_article(text)
    text = _strip_lead_determiners(text)
    text = _strip_category_apposition(text)
    return text


def _match_meronymy_frames(sentence: str) -> List[Tuple[str, str, str]]:
    """Return ``(subject, predicate, object)`` asserted by a meronymy frame.

    The direction is always grammatical: ``part_of`` reads part→whole (the
    genitive head is the whole), ``composed_of`` reads whole→part (the subject
    is the material, each coordinated item is one of its parts).

    Empty when the sentence is non-assertive or a negation governs the
    predicate. Composition may return more than one triple (one per listed
    part); every other frame returns at most one.
    """
    stripped = _frame_ready_text(sentence)
    if not stripped:
        return []

    def asserted(m: "re.Match[str]") -> bool:
        # A negation anywhere before the second argument governs the predicate.
        return not _FRAME_NEGATION.search(stripped[: m.start("obj")])

    m = _COMPOSITION.match(stripped)
    if m and asserted(m):
        whole = _meronymy_label(m.group("subj"))
        parts = [
            _meronymy_label(part)
            for part in _COMPOSITION_SEP.split(m.group("obj"))
        ]
        out = [
            (whole, "composed_of", part)
            for part in parts
            if whole and part and _norm(part) != _norm(whole)
        ]
        if out:
            return out

    for frame in (_SUPERLATIVE_GENITIVE, _GEO_GENITIVE, _MEMBERSHIP):
        m = frame.match(stripped)
        if not m or not asserted(m):
            continue
        subj = _meronymy_label(m.group("subj"))
        obj = _meronymy_label(m.group("obj"))
        if not subj or not obj or _norm(subj) == _norm(obj):
            return []
        # One meronymy assertion per sentence: never stack frames.
        return [(subj, "part_of", obj)]
    return []


# ── Action frames → general verb predicates (RC-10 F1.1 batch 3b) ───────────
#
# The third family of schemas answers a different question from the first two.
# Batch L and batch 2 read *specialised* predicates (location, creation) that
# Italian marks with a preposition or a participle. Most prose, however, states
# a general action: ``<actor> <verb> <thing affected>``. The legacy verb table
# only reads that shape when the subject starts with a capital letter
# (``_match_triple`` anchors on ``[A-ZÀ-Ü]``) and when the exact verb form is
# listed, so "la clorofilla causa il colore verde delle foglie" produced
# nothing at all.
#
# Everything below is a general grammar rule over Italian verb morphology: a
# semantic family per canonical predicate, every unmapped general verb mapped
# to the neutral ``operates_on``, and no benchmark sentence or per-entity
# exception anywhere. The direction is always grammatical (subject before the
# verb, object after it); a passive construction is read by its own frame,
# because there the grammatical subject is the thing affected.
#
# Coexistence with the legacy table: the action frames run **after** it and
# only on sentences it produced nothing for. Two reasons. (1) Every emission
# already certified (``Java supporta …`` → ``supports``) must not change shape
# because a second reader now exists; the legacy table keeps precedence. (2) M1
# and precision are pair-level, so consuming a sentence earlier can only remove
# a correct pair, never add one. Filling the gaps is the whole capacity gain.

#: Verb form (3rd person singular/plural, plus the common past forms) → the
#: canonical predicate the verb expresses. Organised by semantic family so the
#: mapping is auditable: ``causes`` cannot silently grow an ``affects`` verb.
_ACTION_VERB_FAMILIES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("causes", (
        "causa", "causano", "causò", "causarono", "provoca", "provocano",
        "provocò", "genera", "generano", "generò", "origina", "originano",
        "comporta", "comportano", "innesca", "innescano", "determina",
        "determinano", "induce", "inducono",
    )),
    ("produces", (
        "produce", "producono", "produsse", "fabbrica", "fabbricano",
        "emette", "emettono", "rilascia", "rilasciano", "secerne",
        "secernono", "sintetizza", "sintetizzano",
    )),
    ("affects", (
        "danneggia", "danneggiano", "influenza", "influenzano", "modifica",
        "modificano", "altera", "alterano", "riduce", "riducono", "aumenta",
        "aumentano", "accelera", "accelerano", "rallenta", "rallentano",
        "attenua", "attenuano", "indebolisce", "indeboliscono", "rafforza",
        "rafforzano",
    )),
    ("improves", (
        "migliora", "migliorano", "favorisce", "favoriscono", "peggiora",
        "peggiorano", "potenzia", "potenziano", "ottimizza", "ottimizzano",
        "corregge", "correggono", "aiuta", "aiutano",
    )),
    ("enables", (
        "permette", "permettono", "consente", "consentono", "abilita",
        "abilitano", "attiva", "attivano", "sblocca", "sbloccano", "facilita",
        "facilitano",
    )),
    ("requires", (
        "richiede", "richiedono", "necessita", "necessitano", "esige",
        "esigono",
    )),
    ("protects", (
        "protegge", "proteggono", "difende", "difendono", "mantiene",
        "mantengono", "conserva", "conservano", "previene", "prevengono",
    )),
    ("reads", (
        "legge", "leggono", "lesse", "osserva", "osservano", "analizza",
        "analizzano", "esamina", "esaminano", "scansiona", "scansionano",
        "recupera", "recuperano", "consulta", "consultano", "interpreta",
        "interpretano", "decodifica", "decodificano", "rilegge", "rileggono",
    )),
    ("writes", (
        "scrive", "scrivono", "scrisse", "firma", "firmano", "registra",
        "registrano", "memorizza",
        "memorizzano", "salva", "salvano", "archivia", "archiviano", "pubblica",
        "pubblicano", "stampa", "stampano", "serializza", "serializzano",
        "codifica", "codificano", "indicizza", "indicizzano",
    )),
    ("controls", (
        "controlla", "controllano", "governa", "governano", "gestisce",
        "gestiscono", "guida", "guidano", "regola", "regolano", "coordina",
        "coordinano", "dirige", "dirigono", "supervisiona", "supervisionano",
        "amministra", "amministrano",
    )),
    ("supports", (
        "supporta", "supportano", "sostiene", "sostengono",
    )),
    ("uses", (
        "usa", "usano", "utilizza", "utilizzano", "impiega", "impiegano",
        "adopera", "adoperano", "sfrutta", "sfruttano",
    )),
    ("contains", (
        "contiene", "contengono", "include", "includono", "racchiude",
        "racchiudono", "comprende", "comprendono", "ospita", "ospitano",
    )),
    ("has", (
        "possiede", "possiedono",
    )),
    ("orbits", (
        "orbita", "orbitano",
    )),
    ("pumps", (
        "pompa", "pompano",
    )),
    # Neutral fallback family: a general verb that states an operation on its
    # object without naming a causal/creative relation. ``operates_on`` is a
    # declared predicate, never an invented one, so the edge stays auditable.
    ("operates_on", (
        "riflette", "riflettono", "assorbe", "assorbono",
        "scopre", "scoprono", "scoprì", "scoprirono", "assegna",
        "assegnano", "traccia", "tracciano", "modella", "modellano",
        "calcola", "calcolano", "applica",
        "applicano", "esegue", "eseguono", "elabora", "elaborano",
        "trasporta", "trasportano", "sposta", "spostano", "raccoglie",
        "raccolgono", "acquisisce", "acquisiscono", "verifica", "verificano",
        "valuta", "valutano", "misura", "misurano", "classifica",
        "classificano", "descrive", "descrivono", "risponde", "rispondono",
        "estrae", "estraggono", "cerca", "cercano", "trova", "trovano",
        "trasforma", "trasformano", "converte",
        "convertono", "confronta", "confrontano", "ordina", "ordinano",
        "filtra", "filtrano", "seleziona", "selezionano", "aggrega",
        "aggregano", "somma", "sommano", "conta", "contano", "mappa",
        "mappano", "risolve", "risolvono", "associa", "associano", "collega",
        "collegano", "unisce", "uniscono", "separa", "separano", "divide",
        "dividono", "monta", "montano", "costruisce", "costruiscono",
        "installa", "installano", "avvia", "avviano", "ferma", "fermano",
        "riavvia", "riavviano", "aggiorna", "aggiornano", "migra", "migrano",
        "sincronizza", "sincronizzano", "replica", "replicano",
        "distribuisce", "distribuiscono", "congela", "congelano",
    )),
)


def _build_action_predicates(
    families: Tuple[Tuple[str, Tuple[str, ...]], ...],
) -> Dict[str, str]:
    """Flatten the semantic families into one verb → predicate mapping.

    Deterministic and order-stable: a verb may belong to exactly one family
    (asserted by the suite), so flattening cannot depend on iteration order.
    """
    out: Dict[str, str] = {}
    for predicate, verbs in families:
        for verb in verbs:
            out[_norm(verb)] = predicate
    return out


_ACTION_VERB_PREDICATES: Dict[str, str] = _build_action_predicates(
    _ACTION_VERB_FAMILIES)

#: Neutral predicate for a general verb outside the inventory. Italian marks
#: the 3rd person of the ``-ire`` class with ``-isce``/``-iscono``; requiring
#: at least six characters keeps short words ("cresce", "conosce") from being
#: read as verbs of this class.
_ACTION_VERB_FALLBACK = "operates_on"
_ACTION_FALLBACK_SUFFIX = ("isce", "iscono")
_ACTION_FALLBACK_MIN = 6

#: Temporal adjunct in the tail ("America nel 1492", "nel 1890"). Years and
#: decades only: stripping a capitalised period ("nel Regno") would remove a
#: genuine complement, so the rule stays narrower than the general PP strip.
_ACTION_TEMPORAL = re.compile(
    r"\s+(?:nel|nello|nella|nei|negli|nelle|il|del|dello|della|dei|degli|"
    r"delle|negli\s+anni)\s+\d{1,4}\s*$",
    re.IGNORECASE,
)

#: Trailing prepositional adjunct ("la sessione tra i riavvii", "le prestazioni
#: su un nodo isolato"). Stripped only when a head remains, and never for the
#: ``di`` family: "la crescita delle piante" and "evidenza degli archi" are
#: genitive *complements* of the noun, not removable adjuncts. Removing them
#: would change the fact instead of normalising it.
_ACTION_TRAILING_PP = re.compile(
    r"\s+(?:dall['’]|dalla|dalle|dallo|dagli|dai|dal|da|"
    r"nell['’]|nella|nelle|nello|negli|nei|nel|in|"
    r"sull['’]|sulla|sulle|sullo|sugli|sui|sul|su|"
    r"accanto|vicino|presso|durante|verso|dentro|sotto|sopra|tra|fra|con|"
    r"per)\s+[\wÀ-ÿ’'’-]+(?:\s+[\wÀ-ÿ’'’-]+){0,3}\s*$",
    re.IGNORECASE,
)

#: Quantifier that opens a bare noun phrase ("molti rifiuti", "ogni richiesta").
_ACTION_LEAD_QUANTIFIER = re.compile(
    r"^(?:molti|molte|tutti|tutte|ogni|alcuni|alcune|qualche|diversi|"
    r"diverse|numerosi|numerose|pochi|poche|svariati|svariate)\s+",
    re.IGNORECASE,
)

#: Fused preposition+article opening a noun phrase ("nel sistema", "sulla
#: cache"). The simple prepositions are handled by the next rule, which
#: requires a following determiner: a bare ``in`` in "in Python" is part of the
#: noun phrase, not an adjunct.
_ACTION_LEAD_FUSED = re.compile(
    r"^(?:nell['’]\s*|nella|nelle|nello|negli|nei|nel|"
    r"sull['’]\s*|sulla|sulle|sullo|sugli|sui|sul|"
    r"dall['’]\s*|dalla|dalle|dallo|dagli|dai|dal|"
    r"all['’]\s*|alla|alle|allo|agli|ai|al|"
    r"dell['’]\s*|della|delle|dello|degli|dei|del)",
    re.IGNORECASE,
)
_ACTION_LEAD_PREP_DET = re.compile(
    r"^(?:con|su|in|tra|fra|per|da|a|di)\s+"
    r"(?:un['’]\s*|l['’]\s*|una|uno|un|gli|le|lo|la|il|i)\s*",
    re.IGNORECASE,
)

#: Words that can never head or end a noun phrase. A label that starts or ends
#: with one of them is a mis-cut sentence fragment, not an argument.
_ACTION_FUNCTION_WORDS = frozenset({
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "di", "da", "in",
    "con", "su", "per", "tra", "fra", "che", "e", "o", "ma", "non", "piu",
    "meno", "molto", "poco", "questo", "questa", "questi", "queste", "quello",
    "quella", "quelli", "quelle", "suo", "sua", "loro", "cui", "quale",
    "quali", "come", "dove", "quando", "perche", "anche", "solo", "gia",
    "ancora", "sempre", "mai", "nessun", "nessuna", "nessuno", "tutti",
    "tutte", "ogni", "alcuni", "alcune", "si", "ci", "ne", "dell", "della",
    "delle", "degli", "dello", "dei", "del", "nell", "nella", "sull", "sulla",
})

#: Relative marker. A relative clause is an adjunct of the noun phrase, so the
#: subject cannot span one ("il tecnico che ha scritto il report descrive …")
#: and the object must be cut before one ("il sistema contiene i dati che
#: servono" asserts ``dati``, not the whole clause).
_ACTION_RELATIVE = re.compile(
    r"\b(?:che|cui|il\s+quale|la\s+quale|i\s+quali|le\s+quali)\b",
    re.IGNORECASE,
)

_ACTION_TRIM = " \t.,;:—–-'\"()[]"
_ACTION_MAX_WORDS = 8

#: Word tokeniser used for the generic frame. Apostrophes stay inside a token
#: so "l'accelerazione" is one word and never two.
_ACTION_WORD_RE = re.compile(r"[\wÀ-ÿ’'’-]+")


def _action_label(raw: str) -> str:
    """Normalise a captured action argument (frame-local rules only).

    Order matters: the temporal adjunct is removed before the general PP strip
    so "America nel 1492" loses the whole date, not only "1492"; the elided
    article is resolved before the determiner strip because the shared regex
    only understands the space-separated form.
    """
    text = _norm_ws(raw or "").strip(_ACTION_TRIM)
    text = _ACTION_TEMPORAL.sub("", text).strip(_ACTION_TRIM)
    for _ in range(2):
        m = _ACTION_TRAILING_PP.search(text)
        if not m or m.start() <= 0:
            break
        text = text[: m.start()].strip(_ACTION_TRIM)
    text = _strip_elided_article(text)
    text = _strip_lead_determiners(text)
    text = _ACTION_LEAD_QUANTIFIER.sub("", text).strip()
    for _ in range(2):
        stripped = _ACTION_LEAD_FUSED.sub("", text)
        if stripped == text:
            stripped = _ACTION_LEAD_PREP_DET.sub("", text)
        if stripped == text:
            break
        text = stripped.strip()
    text = _strip_category_apposition(text)
    return _norm_ws(text).strip(_ACTION_TRIM)


def _action_ok(label: str) -> bool:
    """True when a normalised label can be an argument of a fact."""
    if not label:
        return False
    words = label.split()
    if not words or len(words) > _ACTION_MAX_WORDS:
        return False
    if _norm(words[0]) in _ACTION_FUNCTION_WORDS:
        return False
    if _norm(words[-1]) in _ACTION_FUNCTION_WORDS:
        return False
    tail = _norm(words[-1])
    # An adverb is a manner adjunct, never the thing a verb acts on.
    if len(tail) > 6 and tail.endswith("mente"):
        return False
    # A pure date is a temporal adjunct that survived normalisation.
    if re.fullmatch(r"\d{1,4}", label):
        return False
    return True


def _action_predicate(token: str) -> str:
    """Return the canonical predicate a verb token expresses, else ``""``."""
    word = _norm(token)
    mapped = _ACTION_VERB_PREDICATES.get(word)
    if mapped:
        return mapped
    if len(word) >= _ACTION_FALLBACK_MIN and word.endswith(_ACTION_FALLBACK_SUFFIX):
        return _ACTION_VERB_FALLBACK
    return ""


def _action_arg_pair(stripped: str, verb_match: "re.Match[str]"):
    """Cut the raw subject/object around a verb and normalise both."""
    return (
        _action_label(stripped[: verb_match.start()]),
        _action_label(stripped[verb_match.end():]),
    )


def _generic_action_frame(stripped: str):
    """Read ``<subject> <verb> <object>`` from an assertive sentence.

    Returns ``(subject, predicate, object)`` or ``None``. The first inventory
    verb after the first token wins: a verb can never be the subject, and a
    sentence asserts one fact (the suite pins single emission).
    """
    tokens = list(_ACTION_WORD_RE.finditer(stripped))
    if len(tokens) < 3:
        return None
    for idx, tm in enumerate(tokens):
        if idx < 1:
            continue
        predicate = _action_predicate(tm.group(0))
        if not predicate:
            continue
        raw_subject = stripped[: tm.start()]
        # A negation anywhere before the object governs the whole assertion.
        if _FRAME_NEGATION.search(raw_subject):
            return None
        # A relative clause binds its own subject: "il tecnico che … usa …"
        # does not assert about the main subject, so try the next verb.
        if _ACTION_RELATIVE.search(raw_subject):
            continue
        raw_object = stripped[tm.end():]
        rel = _ACTION_RELATIVE.search(raw_object)
        if rel:
            raw_object = raw_object[: rel.start()]
        subject = _action_label(raw_subject)
        obj = _action_label(raw_object)
        if not _action_ok(subject) or not _action_ok(obj):
            continue
        if _norm(subject) == _norm(obj):
            continue
        return subject, predicate, obj
    return None


#: ``<subject> si basa/basano su <object>`` → ``based_on``.
_ACTION_BASED_ON = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+si\s+basa(?:no)?\s+"
    r"(?:sull['’]|sulla|sulle|sullo|sugli|sui|sul|su)\s*"
    r"(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<subject> dipende/dipendono da <object>`` → ``depends_on``.
_ACTION_DEPENDS = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+dipende(?:ono)?\s+"
    r"(?:dall['’]|dalla|dalle|dallo|dagli|dai|dal|da)\s*"
    r"(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<body> ruota/ruotano intorno|attorno a <object>`` → ``orbits``.
_ACTION_ORBITS = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+(?:ruota(?:no)?|orbita(?:no)?)\s+"
    r"(?:intorno|attorno)\s+"
    r"(?:all['’]|alla|alle|allo|agli|ai|al|ad|a)\s*"
    r"(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<event> portò/porta a <effect>`` → ``causes``. Only the motion-to-result
#: sense is taken: "porta" alone is far too common to map as a general verb.
_ACTION_CAUSES_TO = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+(?:portò|portarono|porta|portano)\s+"
    r"(?:all['’]|alla|alle|allo|agli|ai|al|ad|a)\s*"
    r"(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``Per <infinitive phrase> serve/occorre <object>`` → ``requires``. The
#: purpose clause is the subject here: "Per accendere il fuoco serve
#: l'ossigeno" asserts ``requires(accendere il fuoco, ossigeno)``.
_ACTION_PURPOSE = re.compile(
    r"^per\s+(?P<subj>.+?)\s+(?:serve|servono|occorre|occorrono|"
    r"è\s+necessario|sono\s+necessari)\s+(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: ``<patient> fu/venne <participle> <preposition> <place>`` → the place is the
#: event the patient took part in. The passive is read by its own frame because
#: the grammatical subject is the thing affected, not the actor.
_ACTION_PASSIVE = re.compile(
    r"^" + _FRAME_SUBJECT + r"\s+"
    r"(?:fu|furono|venne|vennero|è\s+stato|sono\s+stati|è\s+stata|"
    r"sono\s+state|era\s+stato|erano\s+stati)\s+"
    r"(?P<verb>[\wÀ-ÿ’'’-]{4,})\s+"
    r"(?:nell['’]|nella|nelle|nello|negli|nei|nel|in|"
    r"all['’]|alla|alle|allo|agli|ai|al|ad|a|"
    r"presso|durante|tra|fra)\s*"
    r"(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: Italian participle endings. A passive auxiliary followed by anything else
#: is not a passive verb ("fu il primo" is a copula with a noun phrase).
_PASSIVE_ENDINGS = ("to", "ta", "ti", "te", "so", "sa", "si", "se")


def _match_action_frames(sentence: str) -> List[Tuple[str, str, str]]:
    """Return ``(subject, predicate, object)`` asserted by an action frame.

    At most one triple per sentence: a sentence states one predicate, and
    stacking frames would let the same verb token be read twice with two
    different canonical predicates.
    """
    stripped = _frame_ready_text(sentence)
    if not stripped:
        return []

    def emitted(subject: str, predicate: str, obj: str):
        if not _action_ok(subject) or not _action_ok(obj):
            return None
        if _norm(subject) == _norm(obj):
            return None
        return [(subject, predicate, obj)]

    for frame, predicate in _ACTION_PREP_FRAMES:
        m = frame.match(stripped)
        if not m:
            continue
        if _FRAME_NEGATION.search(stripped[: m.start("obj")]):
            return []
        return emitted(_action_label(m.group("subj")),
                       predicate, _action_label(m.group("obj"))) or []

    m = _ACTION_PASSIVE.match(stripped)
    if m:
        if _FRAME_NEGATION.search(stripped[: m.start("obj")]):
            return []
        # "fu costruita nel 1296 a Firenze": the preposition binds a date, so
        # the tail is a temporal adjunct and there is no event to report.
        if re.match(r"\d", m.group("obj").lstrip()):
            return []
        verb = _norm(m.group("verb"))
        if len(verb) >= 4 and verb[-2:] in _PASSIVE_ENDINGS:
            return emitted(_action_label(m.group("subj")),
                           "participates_in",
                           _action_label(m.group("obj"))) or []
        return []

    generic = _generic_action_frame(stripped)
    return [generic] if generic else []


#: Prepositional action frames, tried before the generic verb scan. The
#: specialised reading wins because it is more precise: "La Terra ruota
#: intorno al Sole" is ``orbits``, not the neutral operation of a general verb.
_ACTION_PREP_FRAMES: Tuple[Tuple["re.Pattern[str]", str], ...] = (
    (_ACTION_PURPOSE, "requires"),
    (_ACTION_ORBITS, "orbits"),
    (_ACTION_BASED_ON, "based_on"),
    (_ACTION_DEPENDS, "depends_on"),
    (_ACTION_CAUSES_TO, "causes"),
)


# ── Relation extraction ──────────────────────────────────────────────────────

# ── Coordination (2026-12-04) ───────────────────────────────────────────────
# "Il Po attraversa Torino e sfocia nel mare Adriatico" states two facts about
# one subject. Read as one clause, the second verb phrase was swallowed into the
# first object ("Torino e sfocia nel mare Adriatico"), or nothing matched at
# all. The sentence is read as two clauses sharing the subject; each clause is
# kept only if a frame of its own asserts something, and every relation keeps
# the sentence as written as its evidence.
_COORD_SPLIT = re.compile(r"\s+(?:e|ed)\s+(?=[a-zà-ù])")
_LEAD_SUBJECT = re.compile(
    r"^(?P<subj>(?:(?:il|lo|la|i|gli|le)\s+|l['’]\s*)?"
    r"(?-i:[A-ZÀ-Ü])[\w’'-]*"
    r"(?:\s+(?:(?:di|del|della|dei|degli|delle|de)\s+)?(?-i:[A-ZÀ-Ü])[\w’'-]*)*)"
    r"(?=\s)")


def _clause_asserts(clause: str) -> bool:
    """True when some frame or a non-copula verb pattern reads ``clause``."""
    if (_match_fact_frames(clause) or _match_creation_frames(clause)
            or _match_meronymy_frames(clause) or _match_action_frames(clause)):
        return True
    for pattern, predicate, _ in _VERB_PREDICATES:
        if predicate == "is_a":
            continue
        if _contains_verb_marker(clause, pattern, predicate) and \
                _match_triple(clause, pattern, predicate):
            return True
    return False


def _coordinated_clauses(sentence: str) -> List[str]:
    """Split ``S V1 X e V2 Y`` into ``S V1 X`` and ``S V2 Y``; ``[]`` if not.

    The subject is the capitalised noun phrase the sentence opens with. A split
    is kept only when the second clause asserts something by itself, so a
    coordination of nouns ("produce vino e formaggio") is never split here.
    A negation in the first clause stays in the first clause.
    """
    text = _norm_ws(sentence or "").strip()
    if not text or text.endswith("?"):
        return []
    lead = _LEAD_SUBJECT.match(text)
    if not lead:
        return []
    subject = lead.group("subj")
    body = text.rstrip(".!;").rstrip()
    for m in _COORD_SPLIT.finditer(body, lead.end()):
        left = body[:m.start()].strip()
        tail = body[m.end():].strip()
        if not left or not tail or len(left) <= len(subject):
            continue
        right = f"{subject} {tail}."
        if _clause_asserts(right):
            return [left + ".", right]
    return []


#: Predicates whose object is a single value or a description, never a list.
_NO_OBJECT_SPLIT = frozenset({
    "is_a", "same_as", "has_property", "related", "associated_with",
    "composed_of", "co_occurring", "specializes", "subset_of",
})
_ARTICLE_LEAD = re.compile(
    r"^(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un|gli)['’]\s*)",
    re.IGNORECASE)


def _split_coordinated_object(obj: str, predicate: str) -> List[str]:
    """``"vino e formaggio"`` → ``["vino", "formaggio"]``; ``[obj]`` otherwise.

    A list is split only when every conjunct after the first opens with an
    article, or when all conjuncts are lowercase common nouns. "Guerra e Pace"
    (capitalised, no article) is a title and stays one object.
    """
    if predicate in _NO_OBJECT_SPLIT or not obj:
        return [obj]
    parts = [p.strip() for p in re.split(r"\s*,\s*|\s+(?:e|ed)\s+", obj) if p.strip()]
    if len(parts) < 2 or any(len(p.split()) > 4 for p in parts):
        return [obj]
    marked = all(_ARTICLE_LEAD.match(p) for p in parts[1:])
    lowercase = all(p[:1].islower() for p in parts)
    if not (marked or lowercase):
        return [obj]
    out = []
    for p in parts:
        p = _ARTICLE_LEAD.sub("", p).strip()
        if p and p not in out:
            out.append(p)
    return out if len(out) >= 2 else [obj]


class RelationExtractor:
    """Extracts significant SPO relations between known concepts/entities
    using canonical predicates. Never produces fragment relations."""

    def __init__(self, admission: bool = True) -> None:
        self._validator = None
        # Off only to re-read a sentence: see ``read_statements``.
        self._admission = admission

    def _rv(self):
        if self._validator is None:
            from core.relation_validator import RelationValidator
            self._validator = RelationValidator()
        return self._validator

    def _narrow_valid_object(
        self,
        rv: Any,
        subject: str,
        predicate: str,
        obj: str,
        context: Optional[str] = None,
    ) -> str:
        """Return a narrowed valid object (head noun) for a rejected triple,
        or "" if no narrowing yields a valid object (FASE D)."""
        candidates = self._object_candidates(obj)
        for cand in candidates:
            ok, _, _ = rv.validate_triple(subject, predicate, cand, context)
            if ok:
                return cand
        return ""

    @staticmethod
    def _object_candidates(obj: str) -> List[str]:
        """Progressive narrowings of a relation object, most specific first."""
        base = _tighten_label(obj)
        if not base:
            return []
        out: List[str] = []
        seen: set = set()

        def add(cand: str) -> None:
            cand = _tighten_label(cand)
            if cand and _norm(cand) not in seen and cand != base:
                seen.add(_norm(cand))
                out.append(cand)

        for sep in (" e ", " ed ", " et ", " and ", ",", ";", " + "):
            idx = base.find(sep)
            if idx > 0:
                add(base[:idx])
        for sep in (" e ", " ed ", " et ", " and "):
            idx = base.rfind(sep)
            if idx > 0:
                add(base[idx + len(sep):])
        return out

    def extract(
        self,
        sentences: List[str],
        concepts: List[ExtractedConcept],
        entities: List[ExtractedEntity],
    ) -> List[ExtractedRelation]:
        known = {_norm(c.label) for c in concepts}
        for e in entities:
            known.add(_norm(e.name))

        def best(label: str, reach: Optional[int] = None) -> str:
            low = _norm(label)
            if low in known:
                return label
            # Word-boundary match only: never collapse a longer label onto a
            # contained substring ("PostgreSQL" must not resolve to entity
            # "SQL", which would turn the triple into a self-loop).
            def _has_word(target: str, needle: str) -> bool:
                return bool(re.search(r"(?<![a-z0-9])" + re.escape(needle) +
                                      r"(?![a-z0-9])", target))
            best_label = ""
            best_len = 0
            for c in concepts:
                low_c = _norm(c.label)
                if _has_word(low, low_c) or _has_word(low_c, low):
                    if len(low_c) > best_len:
                        best_label, best_len = c.label, len(low_c)
            for e in entities:
                low_e = _norm(e.name)
                if _has_word(low, low_e) or _has_word(low_e, low):
                    if len(low_e) > best_len:
                        best_label, best_len = e.name, len(low_e)
            if best_label and (_label_is_a_modifier(low, _norm(best_label))
                               or (reach is not None and _is_buried(low, _norm(best_label), reach))):
                return ""
            return best_label

        relations: List[ExtractedRelation] = []
        seen: set = set()
        sentence_hits: set = set()

        def record(subj: str, pred: str, obj: str, conf: float, sent: str,
                   specific: bool = False, allow_short: bool = False,
                   trusted: bool = False) -> bool:
            if pred in ("enables", "causes", "produces", "operates_on") and re.match(
                    r"\s*(?:ad|al|allo|alla|ai|agli|alle)\s", obj or ""):
                return False  # "permette ad Alice di…": to whom, not what
            if pred in ("written_in", "created") and any(
                    w.lower() in _ACTION_VERB_PREDICATES for w in (subj or "").split()[1:]):
                return False  # "App Inventor genera applicazioni scritte in Java"
            conjuncts = _split_coordinated_object(_norm_ws(obj or ""), pred)
            if len(conjuncts) > 1:
                hit = False
                # "…e periodicamente vanno rinnovati e aggiornati"
                conjuncts = [conjuncts[0]] + [c for c in conjuncts[1:] if not re.fullmatch(
                    r"[a-zà-ü]{5,}(?:at|it|ut)[ie]", c)]
                for part in conjuncts:
                    hit = record(subj, pred, part, conf, sent, specific,
                                 allow_short, trusted) or hit
                return hit
            min_len = 2 if allow_short else 3
            subj = _DISCOURSE_LEAD.sub("", _norm_ws(subj or ""))
            subj = _strip_trailing_copula(_LEAD_QUANTIFIER.sub("", subj))
            subj = _TRAILING_ADVERB.sub("", subj)
            obj = _TRAILING_ADVERB.sub("", _norm_ws(obj or ""))
            # "Jonathan Anderson è il nuovo [direttore creativo di] Dior"
            subj = re.split(r"\s(?:è|sono)\s(?:il|lo|la|i|gli|le|un|uno|una)\b", subj, maxsplit=1)[0]
            if _NOT_A_NOUN_SUBJECT.search(subj) or not _stands_alone(
                    _strip_lead_determiners(subj), _strip_lead_determiners(_norm_ws(obj or ""))):
                return False
            subj = _drop_common_noun_elision(subj)
            obj = _drop_common_noun_elision(obj)
            if trusted:
                # A grammatical frame already bound the whole noun phrase with
                # an explicit preposition/marker. Re-resolving it through
                # ``best()`` would shorten it to any entity mentioned inside it
                # ("all'Università di Chicago" → "Chicago", "La Basilica di San
                # Pietro" → "Pietro"): that is a different fact, not a
                # normalisation. The captured phrase IS the label.
                subj = _tighten_label(subj, min_len)
                obj = _tighten_label(obj, min_len)
            else:
                subj = best(subj) or _tighten_label(subj, min_len)
                # A class is the head of its phrase: "oggetto Java" is no "Java".
                obj = best(_strip_lead_determiners(obj), 0 if pred == "is_a" else 2) or _tighten_label(obj, min_len)
            # ``best`` may answer with an entity that starts with the connective.
            subj = _DISCOURSE_LEAD.sub("", subj)
            obj = _TRAILING_PARTICIPLE.sub("", obj)
            if not subj or not obj:
                return False
            if is_noise_label(subj) or is_noise_label(obj):
                return False
            if _NOT_A_NOUN_SUBJECT.search(subj) or (pred == "is_a" and _names_no_class(obj)):
                return False
            if _norm(subj) == _norm(obj):
                return False
            if not _stands_alone(subj, obj) or re.search(
                    re.escape(obj) + r"\s+che\s+(?:abbiamo|avete|avrete)\b", sent, re.IGNORECASE):
                return False
            if _VAGUE_SUBJECT.search(subj) or _INNER_ARTICLE.search(subj) or _INNER_SENTENCE.search(obj) or _BROKEN_OBJECT.search(obj) or not _opens_the_sentence(sent, subj, obj):
                return False
            key = (subj.lower(), pred, obj.lower())
            if key in seen:
                return False
            seen.add(key)
            evidence = clause_origin.get(sent, sent)
            relations.append(ExtractedRelation(
                subject=subj, predicate=pred, object=obj,
                confidence=conf, evidence=evidence, source_sentence=evidence,
            ))
            if specific:
                sentence_hits.add(sent)
            return True

        # A coordinated sentence is read as its clauses; evidence stays the
        # sentence as written (``clause_origin``).
        clause_origin: Dict[str, str] = {}
        expanded: List[str] = []
        sentences = [part for s in sentences if _asserts_something(s)
                     for part in _prose_parts(s)]
        for sentence in sentences:
            clauses = _coordinated_clauses(sentence)
            if not clauses:
                expanded.append(sentence)
                continue
            for clause in clauses:
                clause_origin[clause] = sentence
                expanded.append(clause)
        sentences = expanded

        for sentence in sentences:
            # Definitional identity first: it is a *specific* relation, so the
            # sentence is marked as hit and the copula `is_a` below is skipped
            # for it. Without this, "X è lo stesso prodotto di Y" would also
            # emit a bogus "X is_a ..." triple (observed live: `is_a Persone`).
            for frame in _IDENTITY_FRAMES:
                fm = frame.match(sentence)
                if fm:
                    record(fm.group("subj"), "same_as", fm.group("obj"),
                           0.7, sentence, specific=True)
                    break
        # Locative / spatial frames (RC-10 F1.1 batch L). They are *specific*
        # relations as well: the sentence is marked as hit so the copula branch
        # cannot re-read it. Without this, "Parigi è la capitale della Francia"
        # is consumed as a generic `is_a`/`has` triple whose object is the whole
        # predicate phrase, and the true pair is lost.
        for sentence in sentences:
            if sentence in sentence_hits:
                continue
            for subj, pred, obj in _match_fact_frames(sentence):
                record(subj, pred, obj, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)
        # Creation frames (RC-10 F1.1 batch 2): the maker relation, including
        # the passive voice whose arguments are inverted. Specific as well, so a
        # sentence the frame consumed can never be re-read as `is_a` by the
        # copula branch ("La Primavera è dipinta da Botticelli" is not
        # "Primavera is_a Botticelli").
        for sentence in sentences:
            if sentence in sentence_hits:
                continue
            for subj, pred, obj in _match_creation_frames(sentence):
                record(subj, pred, obj, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)
        # Meronymy / composition frames (RC-10 F1.1 batch 3a): part→whole and
        # whole→parts. Specific as well, so a partitive sentence can never be
        # re-read by the copula branch as ``is_a`` on the whole predicate
        # phrase ("Monte Bianco is_a \"vetta più alta delle Alpi\"").
        for sentence in sentences:
            if sentence in sentence_hits:
                continue
            for subj, pred, obj in _match_meronymy_frames(sentence):
                record(subj, pred, obj, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)
        for sentence in sentences:
            if sentence in sentence_hits:
                continue
            definition = _english_definition(sentence)
            if definition:
                record(*definition, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)
        # Universal statements: possession every member inherits and disjoint
        # classes. Specific, so "Nessun pesce è un mammifero" is never re-read.
        for sentence in sentences:
            if sentence in sentence_hits:
                continue
            for subj, pred, obj in _match_universal_frames(sentence):
                record(subj, pred, obj, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)
        legacy_sentences: set = set()
        for sentence in sentences:
            emitted = False
            for pattern, predicate, label in _VERB_PREDICATES:
                if predicate == "is_a" and sentence in sentence_hits:
                    continue
                if not _contains_verb_marker(sentence, pattern, predicate):
                    continue
                for m in _match_triple(sentence, pattern, predicate):
                    subj, obj, pred = m
                    if subj is None:
                        # Its subject sits inside a complement: the sentence
                        # was read and asserts nothing about that name.
                        legacy_sentences.add(sentence)
                        break
                    if record(subj, pred, obj, 0.65, sentence,
                              specific=(pred != "is_a")):
                        emitted = True
                    break
            if emitted:
                legacy_sentences.add(sentence)
        # General action frames (RC-10 F1.1 batch 3b): the ``<actor> <verb>
        # <object>`` shape that most prose states. They run *after* the legacy
        # verb table and only on sentences it produced nothing for, because
        # (1) every already-certified emission must keep its exact shape and
        # (2) M1 and precision are pair-level, so consuming a sentence earlier
        # can only lose a correct pair, never add one. Filling the gaps is the
        # capacity gain: the legacy table anchors its subject on a capital
        # letter, so "la clorofilla causa il colore verde delle foglie" — and
        # every sentence whose verb form is outside its list — produced nothing.
        for sentence in sentences:
            if sentence in sentence_hits or sentence in legacy_sentences:
                continue
            for subj, pred, obj in _match_action_frames(sentence):
                record(subj, pred, obj, 0.7, sentence, specific=True,
                       allow_short=True, trusted=True)

        # validate via RelationValidator (canonical predicates only)
        rv = self._rv()
        valid: List[ExtractedRelation] = []
        for r in relations:
            ok, _, canonical = rv.validate_triple(
                r.subject, r.predicate, r.object, r.source_sentence
            )
            if ok:
                r.predicate = canonical
                valid.append(r)
                continue
            if not self._admission:
                valid.append(replace(r))
            # rescue: narrow the object to a valid head noun so real-prose
            # list objects ("molti musei e importanti gallerie") still yield
            # a relation instead of being dropped (FASE D, extraction layer only).
            narrowed = self._narrow_valid_object(
                rv, r.subject, r.predicate, r.object, r.source_sentence
            )
            if narrowed and _stands_alone(r.subject, narrowed):
                r.object = narrowed
                r.predicate = canonical
                valid.append(r)
        return valid[:40]


_COPULA_RE = re.compile(
    r"\b(?:è|sono|era|erano|is|are|was|were)\b", re.IGNORECASE)

# Interrogative pronouns/adverbs opening a sentence. A question frame
# ("Qual è la capitale…?", "Cosa sono i quark?") asserts nothing: it must
# never be mined as a fact, otherwise the interrogative word itself ("Qual")
# becomes a subject node with an is_a edge (observed live in the KB).
_INTERROGATIVE_OPENERS = re.compile(
    r"^(?:qual|quale|quali|cosa|quanto|quanti|quante|che\s+cos'?è|"
    r"come|dove|quando|chi|perché|perche|which|what|who|whom|whose|"
    r"where|when|how|why)\b",
    re.IGNORECASE,
)


def is_nonassertive_label(label: str) -> bool:
    """True when ``label`` is a question, never a concept.

    A question asserts nothing: an interrogative fragment ("What are", "How
    would", "Quali sono") is text mined from a question, not knowledge. The
    check is structural (an interrogative opener, or a trailing question
    mark), so unseen questions are rejected too and no word list of forbidden
    concepts is introduced. Shared by the producers so a question n-gram can
    never be formed upstream, not merely hidden by the report.
    """
    text = " ".join((label or "").split()).strip()
    if not text:
        return True
    if text.endswith("?"):
        return True
    return bool(_INTERROGATIVE_OPENERS.match(text))

# Frames that look like a copula ("X è Y") but are NOT taxonomic (subclass)
# relations. Mapping them to is_a would produce actively false KG facts
# (e.g. "la capitale della Spagna è Madrid" => Spagna is_a Madrid).
_CAPITAL_RE = re.compile(
    r"\b(?:capitale\s+(?:della|di|dello|dei|delle|d'|del)\s+([A-ZÀ-Ü][\w’'’-]*)|"  # IT: capitale di X
    r"(?:is|are|was|were)\s+the\s+capital\s+of\s+([A-Za-z][\w’'’-]*))",  # EN: X is the capital of Y
    re.IGNORECASE)
# NOTE (RC-8 / P4): this pattern must stay CASE-SENSITIVE. With
# ``re.IGNORECASE`` the capital-letter requirement on the location
# ``([A-ZÀ-Ü]…)`` is void, so the English indefinite article matched the
# Italian location preposition ``a``: "Flask is a web framework" resolved to
# ``Flask part_of web`` (measured live). A location target is a proper noun,
# so the capital requirement is the discriminator and cannot be relaxed.
# English "a" is an article, never a location: "Marie Curie was a Polish
# physicist" gave ``Marie Curie part_of Polish``.
_LOCATION_RE = re.compile(
    r"\b(?:(?:è|era|è\s+stata|è\s+stato)\s+(?:(?:situat[oa]|basat[oa])\s+)?"
    r"(?:a|in|nella|nel|nelle|nei|sotto|vicino\s+a)"
    r"|(?:is|was)\s+(?:(?:located|found)\s+)?(?:in|near))\s+([A-ZÀ-Ü][\w’'’-]*)")


#: "X è una branca/un ramo di Y" names a part of a discipline, not a class:
#: ``geometria part_of matematica``, never ``is_a "branca della matematica"``.
_BRANCH_OF_RE = re.compile(
    r"^(?:(?:un|uno|una)\s+)?(?:branca|ramo)\s+" + _GENITIVE_PREP
    + r"\s*(?P<whole>.+)$",
    re.IGNORECASE,
)


def _branch_whole(obj: str) -> str:
    m = _BRANCH_OF_RE.match(obj)
    if not m:
        return ""
    return _strip_lead_determiners(m.group("whole").split(",")[0].strip())


#: A definition whose subject is a common noun ("Il triangolo è un poligono",
#: "Ogni uomo è mortale"). The proper-noun branch below reads only capitalised
#: subjects, so these sentences produced nothing (9 of 10 sample definitions,
#: measured 2026-12-15). Narrow on purpose: the subject opens the sentence,
#: and the definiens starts with an indefinite article unless a universal
#: quantifier governs the subject.
_COMMON_NOUN_DEFINITION = re.compile(
    r"^(?:(?P<univ>ogni|ciascun[oa]?|qualsiasi|qualunque|tutt[ie]\s+(?:i|gli|le))\s+|"
    r"(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un)['’]\s*)?"
    r"(?P<subj>(?-i:[a-zà-ü])[\w’'-]*(?:\s+(?-i:[a-zà-ü])[\w’'-]*){0,3})\s+"
    r"(?:è|sono)\s+(?P<obj>.+?)[.!?]?\s*$",
    re.IGNORECASE,
)

#: A relative, negative, clitic or copula word means the "subject" is a
#: clause ("il libro che ho letto"), not a noun phrase.
_DEFINITION_SUBJECT_STOP = frozenset({
    "che", "cui", "non", "si", "ci", "ne", "mi", "ti", "vi", "lo", "è",
    "sono", "era", "erano", "ha", "hanno", "anche", "già", "più", "molto",
    "questo", "questa", "quello", "quella", "se", "quando", "come", "perché",
})


def _common_noun_definition(sentence: str):
    m = _COMMON_NOUN_DEFINITION.match(sentence.strip())
    if not m:
        return None
    subj = m.group("subj").strip()
    if any(w in _DEFINITION_SUBJECT_STOP for w in subj.lower().split()):
        return None
    obj = _norm_ws(m.group("obj"))
    whole = _branch_whole(obj)
    if whole:
        return "part_of", subj, whole
    if not m.group("univ") and not re.match(
            r"(?:(?:un|uno|una)\s+|un['’])", obj, re.IGNORECASE):
        return None
    obj = _strip_lead_determiners(obj).split(",")[0].strip()
    obj = _PURPOSE_CLAUSE_RE.split(obj, maxsplit=1)[0].strip()
    if not obj or not _nominal_is_a_object(obj):
        return None
    return "is_a", subj, obj


#: Universal statements: "Ogni uomo ha due gambe" (possession inherited by every
#: member) and "Nessun pesce è un mammifero" (two disjoint classes). The
#: quantifier opens the sentence; the subject is a common noun phrase.
_UNIVERSAL_SUBJECT = r"(?P<subj>(?-i:[a-zà-ü])[\w’'-]*(?:\s+(?-i:[a-zà-ü])[\w’'-]*){0,3}?)"
_UNIVERSAL_HAS = re.compile(
    r"^(?:ogni|ciascun[oa]?|qualsiasi|qualunque|tutt[ie]\s+(?:i|gli|le))\s+"
    + _UNIVERSAL_SUBJECT + r"\s+(?:ha|hanno|possiede|possiedono)\s+(?P<obj>.+?)[.!]?\s*$",
    re.IGNORECASE,
)
_NEGATIVE_UNIVERSAL = re.compile(
    r"^(?:nessun[oa]?|nessun['’])\s*" + _UNIVERSAL_SUBJECT
    + r"\s+(?:è|e'|sono)\s+(?P<obj>.+?)[.!]?\s*$",
    re.IGNORECASE,
)


#: An English definition: "A database is an organized set of information",
#: "HTTP is the most used protocol for …". Without an article the subject must
#: be a name (capitalised); with one it may be a common noun.
_ENGLISH_DEFINITION = re.compile(
    r"^(?:(?P<art>an?|the)\s+)?(?P<subj>[\w+#.-]+(?:\s+(?!(?:is|are)\b)[\w+#.-]+){0,3})\s+"
    r"(?:is|are)\s+(?:an?|the)\s+(?P<obj>.+?)[.!]?\s*$", re.IGNORECASE)
_ENGLISH_CLASS_END = re.compile(
    r"[,;:()]|\s(?:that|which|who|whose|where|when|while|because|since|if|used|"
    r"designed|intended|called|known|made|found|for|to|in|on|with|without|and|or|"
    r"but|by|from|as|at|so|than|between|among|through|via|it|they|you|we)\b",
    re.IGNORECASE)
_ENGLISH_CLASS_LEAD = re.compile(
    r"^(?:(?:most|least)\s+[\w-]+|(?:very|quite|really)\s+[\w-]+)\s+", re.IGNORECASE)
#: Heads that say nothing about what the subject is ("is the first step", "is a
#: good idea", "is the same").
_EMPTY_CLASS_HEADS = frozenset((
    "same", "one", "ones", "case", "way", "ways", "reason", "result", "idea",
    "thing", "things", "lot", "bit", "matter", "kind", "type", "sort", "step",
    "problem", "difference", "number", "following", "answer", "key", "point",
    "last", "first", "next", "best", "other", "only", "piece", "name", "value",
    "example", "option", "choice", "topic", "question", "part", "acronym", "abbreviation",
))
#: Words that cannot belong to a noun phrase used as a subject: the sentence
#: speaks about something said elsewhere, or the capture swallowed a verb.
_NOT_A_NOUN_SUBJECT = re.compile(
    r"^(?:it|this|that|these|those|there|here|he|she|they|we|you|i$|its|his|her|"
    r"their|our|your|my|such|both|following|don['’]t|another|other|others|some|many|most|all|one|"
    r"what|which|who|whose|how|why|when|where|if|as|in|on|at|for|with|by|from|to|"
    r"questo|questa|questi|queste|quello|quella|quelli|quelle|esso|essa|essi|esse|"
    r"ciò|che|chi|cosa|ci|si|io|tu|noi|voi|loro|suo|sua|nostro|vostro|è|sono|"
    r"entrambi|entrambe|alcuni|alcune|molti|molte|altri|altre)\b(?!['’])"
    r"|^\d+\s|[•#|/\\{}<>=]"
    r"|\s(?:is|are|was|were|should|would|might|may|must|can|could|will|shall|has|have|"
    r"require|requires|tend|tends|è|sono|può|possono|deve|devono)(?:\s|$)",
    re.IGNORECASE)
#: Exercises and instructions address the reader and assert nothing.
_INSTRUCTION = re.compile(
    r"^(?:\W|\d+[.)]?\s)*(?:aggiungi|sostituisci|scrivi|leggi|osserva|completa|"
    r"verifica|modifica|calcola|disegna|colora|collega|sottolinea|cerchia|rispondi|"
    r"inserisci|indica|segna|trova|scegli|copia|riscrivi|confronta|prova|esegui|"
    r"clicca|seleziona|apri|crea|realizza|considera|ricorda|immagina|utilizza|usa|"
    r"spiega|descrivi|elenca|provide|explain|describe|write|list|use|consider|note|"
    r"remember|click|select|choose|enter|type|open|create|add|run|try|check|see|"
    r"make\s+sure|let|verify|detach|notice|imagine|suppose|complete|indicate|identify|mark)\s+"
    r"(?:il|lo|la|i|gli|le|un|una|uno|the|an?|each|every|which|what|how|this|that|"
    r"these|those|se|che|quali?|come|your|all|some|two|to|us)\b",
    re.IGNORECASE)
#: Connectives and margin labels glued to the subject: "So a server", "NOTE X".
_DISCOURSE_LEAD = re.compile(
    r"^(?:(?-i:NOTE|TIP|WARNING|NOTA)\s+|(?:so|then|also|thus|therefore|however|"
    r"moreover|furthermore|note\s+that|quindi|dunque|inoltre|infatti)\b,?\s+)"
    r"(?:(?:an?|the)\s+)?", re.IGNORECASE)
_LEAD_QUANTIFIER = re.compile(
    r"^(?:each|every|any|ogni|ciascun[oa]?|qualsiasi)\s+", re.IGNORECASE)


#: Words allowed before the term a sentence opens with: determiners, connectives
#: and time adverbs. Anything else (a page header, a figure caption, a first
#: clause) means the relation was read out of the middle of the sentence.
_OPENING_WORDS = frozenset((
    "il lo la i gli le l un uno una dei degli delle ogni ciascun ciascuno ciascuna tutti tutte tutto "
    "qualsiasi quasi inoltre infatti quindi dunque oggi ora attualmente anche nessun nessuna nessuno "
    "the a an each every any all most some so also thus therefore however moreover "
    "furthermore today now note in fact effetti forse ed e and and").split())
_NOT_A_SUBJECT_OPENING = re.compile(
    r"^(?:figur[ae]|figure|tabella|table|capitolo|chapter|lesson|topic|poiché|pertanto|perché|"
    r"but|ma|once|only|hanno|ha|because|since|although|sebbene|mentre|while|per|to|if|se|it['’]s|that['’]s|"
    r"(?!(?:tele)?comand|orland|fernand|armand|band|mond)[a-zà-ü]{3,}[ae]ndo)\b", re.IGNORECASE)
_BROKEN_OBJECT = re.compile(
    r"^(?:to|for|been|e|ed|and|or|o|cioè|invece|innanzitutto|if|how|by|that|which|che)\s"
    r"|\s(?:how|may|if|this|that|which|by|the|other|whether|di|del|della|e|and)$|…", re.IGNORECASE)
_VAGUE_SUBJECT = re.compile(
    r"(?:^|\s)(?:example|result|examples|results|esempio|risultato|way)(?:\s+(?:above|below))?$",
    re.IGNORECASE)
#: "Command Behavior Types The shell": a heading glued to the real subject.
_INNER_ARTICLE = re.compile(r"\w\s(?:The|A|An|Il|Lo|La|I|Gli|Le|Un|Una)\s\w")
_INNER_SENTENCE = re.compile(r"\w\s(?:As|If|In|This|These|When|You|It|There)\s\w")
_LINE_BREAK_HYPHEN = re.compile(r"(?<=[a-zà-ü])-\s+(?:•\s*)?(?!(?:e|ed|o|and|or)\b)(?=[a-zà-ü])")


#: Not a thing a sentence can be about: an adverb, a bare quantifier or ordinal,
#: or a capture that swallowed a clause of its own.
_NOT_A_THING = re.compile(
    r"^(?:tal[ei]|costoro|tutto\s+ciò|inside|few|quasi|possono|essenziale|importante|"
    r"nell|nello|nella|nelle|nel|nei|negli|attraverso|and|include|tenete|stai|chiedi|fai|"
    r"due|tre|quattro|several|even|perfino|persino|public|ciascun[oa]?)\b|\b(?:there|where|how)\b"
    r"|\s(?:il|lo|la|i|gli|le)\s"
    r"|\s(?:su[oa]|suoi|sue|loro)\s|^[a-zà-ü]+\s\d+$"
    r"|^(?!clemente|semente)(?:\w{2,}mente|innanzitutto|molteplic[ie]|quest['’]ultim[oa]|just|"
    r"unfortunately|very|further|una\s+volta|volta)\b"
    r"|\b(?:do|does|did|is|are|ca|wo)n?['’]?n?['’]t\b"
    r"|^(?:prim|second|terz|quart|quint|sest|settim|ottav|non|decim|ultim)[oa]$|^(?:first|second|third|last)$"
    r"|\s(?:ha|hanno|offre|offrono|allows?|enables?|lets?|provides?|makes?|gives?)\s+\w"
    r"|\s(?:quest[oaie]|quell[oaie]|these|those)\b|\ssi\s", re.IGNORECASE)
#: "varie lingue hanno dimostrato il contrario": the main verb ended up in the object.
_VERB_IN_OBJECT = re.compile(
    r"\w(?<!\bche)(?<!\bcui)(?<!\bthat)(?<!\bwhich)(?<!\bwho)\s(?:ha|hanno|è|sono|is|are|has|have|was|were)\s"
    r"|^(?:relatively|very|quite|fully)\s\w+$", re.IGNORECASE)
#: "a web browser maintained [by …]": the cut left half a clause behind.
_TRAILING_PARTICIPLE = re.compile(
    r"\s+(?:based|maintained|named|used|located|available|assigned|sent|provided|"
    r"contenut[aoie]|basat[aoie]|fornit[aoie])$", re.IGNORECASE)
_TRAILING_ADVERB = re.compile(
    r"(?:\s+(?:commonly|usually|typically|often|generally|normally|periodically|frequently|"
    r"always|also|now|spesso|sempre|inoltre))+$", re.IGNORECASE)
#: A second sentence or a heading glued inside a label.
_GLUED = re.compile(r"\s(?:We|You|They|Let|L|Un|Dell|All)(?:['’]|\s|$)")
#: Said of the reader, or of something written elsewhere on the page.
_POINTS_ELSEWHERE = re.compile(
    r"\b(?:abbiamo|avete|avrete|possiamo|potete|dobbiamo|dovete|we|you)\b"
    r"|\b(?:nostr[oaie]|vostr[oaie]|pertanto)\b|\b(?:simil[ei]|divers[oaie])$"
    r"|\banni$|^\w+(?:ando|endo)\b|^such\b|^(?:propri[oae]?|seguent[ei]|following|successiv[oaei]|mi[oa]|miei|mie|tu[oa]|tuoi|tue|su[oa]|suoi|sue|"
    r"my|your|our|its|his|her|their|ma|non|but|not)\b", re.IGNORECASE)
_SUBJECT_ARTICLES = re.compile(
    r"^(?:il|lo|la|i|gli|le|un|uno|una|the|an?)$|^(?:l|un|all|dell|nell)['’]", re.IGNORECASE)


def _stands_alone(subject: str, obj: str) -> bool:
    """True when both terms name something without the rest of the page."""
    if (_NOT_A_THING.search(subject) or _VERB_IN_OBJECT.search(obj) or _GLUED.search(subject)
            or _POINTS_ELSEWHERE.search(subject) or _POINTS_ELSEWHERE.search(obj)):
        return False
    words = subject.split()
    # "client verifica il certificato": a verb and its object inside the subject.
    return not any(words[i].lower() in _ACTION_VERB_PREDICATES and _SUBJECT_ARTICLES.match(words[i + 1])
                   for i in range(1, len(words) - 1))


def _opens_the_sentence(sentence: str, subject: str, obj: str) -> bool:
    """True when one of the two terms opens ``sentence``.

    A classifier noun may stand before a name ("Il protocollo DNS usa UDP").
    """
    # Tags and a page header ("| site | 7 The …") are layout, not the opening.
    text = _norm_ws(re.sub(r"<[^>]+>", " ", sentence)).rpartition("|")[2]
    low = re.sub(r"^\W*(?:\d+\s+)?", "", text).lower().replace("’", "'")
    if _NOT_A_SUBJECT_OPENING.match(low):
        return False
    starts = [low.find(t.lower().replace("’", "'")) for t in (subject, obj)]
    starts = [i for i in starts if i >= 0]
    if not starts:
        return True  # labels rewritten by a frame: nothing to compare
    lead = re.findall(r"[^\W_]+", low[:min(starts)])
    if len(re.findall(r"[,;:.()]", low[:min(starts)])) > (1 if lead and lead[0] in _OPENING_WORDS else 0):
        return False
    rest = [w for w in lead if w not in _OPENING_WORDS]
    if not rest:
        return True
    if lead[0] not in _DETERMINERS:
        return False
    # "Il protocollo DNS", "Il sistema operativo di Ultimate Raspberry".
    return len(rest) == 1 or (len(rest) <= 4 and lead[-1] in _GENITIVES)


def _names_no_class(obj: str) -> bool:
    if re.match(r"(?:identificat|definit|compost|costituit|rappresentat)[oaie]\s", obj, re.IGNORECASE):
        return True
    if re.match(r"(?:\w+\s)?(?:acronimo|sigla|abbreviazione|parte|esempio)\b", obj, re.IGNORECASE):
        return True
    head = re.split(r"\s+of\s+", obj, maxsplit=1)[0].split()
    return (not head or head[0].lower() in ("another", "following")
            or (len(head) == 2 and head[0].lower() in ("most", "least"))
            or head[-1].lower() in _EMPTY_CLASS_HEADS)


#: Second-person imperatives of textbook exercises, also after a page heading.
_EXERCISE_VERB = re.compile(
    r"(?:^|\s)(?:Osserva|Completa|Descrivi|Raggruppa|Metti|Colora|Rispondi|Ritaglia|"
    r"Disegna|Circonda|Sottolinea|Notate|Usate|Apportate)\s")


#: The book talking about itself: "135 Summary This lesson covers how to…".
_ABOUT_THE_BOOK = re.compile(
    r"\b(?:this|the\s+(?:next|previous|following))\s+(?:lesson|chapter|section)\b|"
    r"\b(?:quest[oa]|(?:prossim|precedent|seguent)[oaie])\s+(?:capitolo|lezione|paragrafo|sezione)\b",
    re.IGNORECASE)


#: "Vediamo che…", "Osservate il…", "Assicuratevi di…": the author speaks to the
#: reader, whatever follows is not said of the world.
_ADDRESSES_READER = re.compile(
    r"^\W*(?!(?:Priamo|Richiamo|Reclamo)\b)(?:[A-ZÀ-Ü][a-zà-ü]+(?:iamo(?:ci|lo|la|li|le)?|atevi|etevi|itevi)\b"
    r"|[A-ZÀ-Ü][a-zà-ü]{2,}(?:ate|ete|ite)\s+(?:il|lo|la|i|gli|le|un|una|che)\b"
    r"|Just\s+[a-z])")
#: The same inside a sentence, a pointer to another part of the page, or a list
#: item whose letter lost its bracket ("b la cifratura sostituisce…").
_SAID_TO_READER = re.compile(
    r"\b(?:abbiamo|avete|avrete)\b|(?-i:^[b-df-hj-np-z]\s)|\bused\s+to\s+(?:have|be)\b"
    r"|\b(?:paragrafo|esempio|capitolo|figura|lezione)\s+(?:successiv|precedent|seguent)[aoe]\b"
    r"|\b(?:previous|next|following)\s+example\b"
    r"|^\W*(?:Utilizza|Ripeti|Trascina|Imagine)\s", re.IGNORECASE)
#: A story problem: exercise number, then a character or a "Una cassaforte…".
_NUMBERED_STORY = re.compile(
    r"^\W*\d{1,3}\s+(?:Un|Uno|Una|[A-ZÀ-Ü][a-zà-ü]+\s+(?:ha|è|scrive|compra|legge|va|vuole)\b)")
#: The answer boxes printed after a true/false statement.
_TRUE_FALSE_BOX = re.compile(r"(?<=[.!:;?»”)])\s*(?:V\s+F|F\s+V)\b(?!\w)")
#: A blank to fill in. Dots leading to a page number are a table of contents.
_FILL_IN_BLANK = re.compile(r"_{5,}|\.{8,}(?!\s*\d)")
_STATEMENT_START = re.compile(r"(?:^|(?<=\s))\d{1,3}\s*[.)]?\s+(?=[A-ZÀ-Ü])")
_WORKSHEET_REACH = 300


#: What opens a list of statements to mark, and the answers printed after it.
_MARK_THE_ITEMS = re.compile(
    r"\bV\s*\(vero\)|\bvero\s+o\s+falso\b|\b(?:segna|segnando|barra|indica)\s+(?:con\s+)?una\s+"
    r"(?:x|crocetta)\b|\bseguenti\s+affermazioni\s+sono\s+(?:ver|fals|corrett|errat)", re.IGNORECASE)
_ANSWER_BOXES = re.compile(r"\b[VF]\s+[VF]\b(?:\s+[VF]\b)*")


def _false_item_spans(content: str) -> List[Tuple[int, int]]:
    """Where ``content`` prints statements to mark: some are false on purpose."""
    spans: List[Tuple[int, int]] = []
    for head in _MARK_THE_ITEMS.finditer(content):
        boxes = _ANSWER_BOXES.search(content, head.end() + 20, head.end() + 1500)
        spans.append((head.end(), boxes.end() if boxes else head.end() + 1000))
    previous = 0
    for box in _TRUE_FALSE_BOX.finditer(content):
        start = previous
        if not previous or box.start() - previous > 400:
            # The first statement opens at its number, or at its own sentence.
            window = max(previous, box.start() - 400)
            before = content[window:box.start() - 1]
            numbers = list(_STATEMENT_START.finditer(before))
            start = window + (numbers[-1].start() if numbers
                              else max(before.rfind(c) for c in ".!?") + 1)
        spans.append((start, box.end()))
        previous = box.end()
    return spans


def _exercise_spans(content: str) -> List[Tuple[int, int]]:
    """Where ``content`` prints exercises: statements to mark and the text
    around blanks to fill in."""
    spans = _false_item_spans(content)
    for blank in _FILL_IN_BLANK.finditer(content):
        spans.append((max(0, blank.start() - _WORKSHEET_REACH), blank.end() + _WORKSHEET_REACH))
    merged: List[Tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _without_exercises(content: str) -> str:
    kept, at = [], 0
    for start, end in _exercise_spans(content):
        kept.append(content[at:start])
        at = end
    if not kept:
        return content
    # A sentence cut half way is dropped with the exercise next to it.
    pieces = [kept[0]] + [re.sub(r"^[^.!?]*[.!?]?", "", k, count=1) if k[:1].strip() or not
                          re.match(r"\s+[A-ZÀ-Ü]", k) else k for k in kept[1:] + [content[at:]]]
    return "\n".join(re.sub(r"(?<=[.!?])[^.!?]*$", "", k) for k in pieces[:-1]) + "\n" + pieces[-1]


def false_on_purpose(content: str) -> set:
    """The statements ``content`` asks to mark as true or false, normalised."""
    return _sentences_in(content, _false_item_spans(content))


def exercise_sentences(content: str) -> set:
    """The sentences ``content`` prints only inside exercises, normalised."""
    return _sentences_in(content, _exercise_spans(content))


def _sentences_in(content: str, spans: List[Tuple[int, int]]) -> set:
    return {_norm_ws(re.sub(r"^\W*\d{1,3}\s*[.)]?\s+", "", s)).lower()
            for start, end in spans
            for s in _split_sentences(_norm_ws(content[start:end])) if len(s) >= 15}


def _asserts_something(sentence: str) -> bool:
    """False for a question, an exercise or an instruction to the reader."""
    text = (sentence or "").strip()
    return (not text.endswith("?") and not _ADDRESSES_READER.match(text)
            and not _SAID_TO_READER.search(text)
            and not _NUMBERED_STORY.match(text) and not _INSTRUCTION.match(text)
            and not _EXERCISE_VERB.search(text) and not _ABOUT_THE_BOOK.search(text))


def _english_definition(sentence: str) -> Optional[Tuple[str, str, str]]:
    text = _DISCOURSE_LEAD.sub(
        lambda m: "a " if re.search(r"\b(?:an?|the)\s+$", m.group(0), re.I) else "",
        sentence.strip())
    if _HEDGED_CLAIM.search(text) or _FRAME_NONASSERTIVE.match(text):
        return None
    m = _ENGLISH_DEFINITION.match(text)
    if not m:
        return None
    subj = m.group("subj")
    if not m.group("art") and not subj[:1].isupper():
        return None
    if _NOT_A_NOUN_SUBJECT.search(subj) or _LEAD_QUANTIFIER.match(subj):
        return None
    obj = _ENGLISH_CLASS_LEAD.sub("", m.group("obj"))
    obj = _ENGLISH_CLASS_END.split(obj, maxsplit=1)[0].strip()
    if not obj or len(obj.split()) > 7 or _names_no_class(obj):
        return None
    if re.match(r"(?:capital|superset)\b", obj, re.IGNORECASE) or not _nominal_is_a_object(obj):
        return None
    return subj, "is_a", obj


def _match_universal_frames(sentence: str) -> List[Tuple[str, str, str]]:
    """``has`` for a universal possession, ``disjoint_with`` for a negative universal."""
    text = _frame_ready_text(sentence)
    if not text:
        return []
    for frame, predicate in ((_UNIVERSAL_HAS, "has"), (_NEGATIVE_UNIVERSAL, "disjoint_with")):
        m = frame.match(text)
        if not m:
            continue
        subj = m.group("subj").strip()
        if any(w in _DEFINITION_SUBJECT_STOP for w in subj.lower().split()):
            return []
        obj = _norm_ws(m.group("obj"))
        if predicate == "has" and _AUXILIARY_PARTICIPLE.match(obj):
            return []
        obj = _strip_lead_determiners(obj).split(",")[0].strip()
        obj = _PURPOSE_CLAUSE_RE.split(obj, maxsplit=1)[0].strip()
        if not obj or (predicate == "disjoint_with" and not _nominal_is_a_object(obj)):
            return []
        return [(subj, predicate, obj)]
    return []


#: "L'uomo" / "un'isola": an elided article before a common noun is not part of
#: the concept. Before a capital ("L'Aquila") it is part of a proper name.
_COMMON_NOUN_ELISION = re.compile(r"^(?i:l|un)['’]\s*(?=[a-zà-ü])")


def _drop_common_noun_elision(label: str) -> str:
    """"L'uomo" -> "uomo"; kept when the bare noun is a noise label ("L'ufficio")."""
    label = (label or "").strip()
    bare = _COMMON_NOUN_ELISION.sub("", label)
    return label if bare == label or is_noise_label(bare) else bare


def _classify_copula(sentence: str):
    """Distinguish a genuine subclass ('Spagna è una nazione') from copula
    frames that denote a capital-of or location/property relation, which must
    NOT be recorded as is_a.

    Returns (predicate, subject, object) or None when no copula frame applies.
    """
    if not _COPULA_RE.search(sentence):
        return None
    if sentence.strip().endswith("?") or _INTERROGATIVE_OPENERS.match(sentence.strip()):
        return None
    m = _CAPITAL_RE.search(sentence)
    if m:
        cap = m.group(1) or m.group(2)
        if m.group(1):  # IT "capitale di X è Y" -> subject=counterpart(Y)
            sub = re.search(
                r"\b([A-ZÀ-Ü][\w’'’-]*)\s+(?:è|era)\s+([A-ZÀ-Ü][\w’'’-]*(?:"
                r"\s+[A-ZÀ-Ü][\w’'’-]*)*)[.!?]?\s*$",
                sentence)
            if sub:
                return "has", sub.group(1).strip(), sub.group(2).strip()
            return "has", cap, ""
        sub = re.search(
            r"([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*)\s+(?:is|are|was|were)"
            r"\s+the capital of\b",
            sentence)
        if sub:
            return "capital_of", sub.group(1).strip(), cap
        return None
    # Superset frame: "X è un superset di Y". NOT a subclass ("X is_a Y"):
    # TypeScript is not a JavaScript instance, it is a strict superset — a
    # directional containment with its own canonical predicate. Checked BEFORE
    # the location frame, which would otherwise match "is a …" and mis-parse.
    m = re.search(
        r"\b([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*)\s+"
        r"(?:è|sono|era|erano|is|are|was|were)\s+"
        r"(?:(?:un|una|il|la|the|a|an)\s+)?superset\s+(?:di|of|della|del|dei|delle)\s+"
        r"([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*)",
        sentence, re.IGNORECASE)
    if m:
        return "superset_of", m.group(1).strip(), m.group(2).strip()
    m = _LOCATION_RE.search(sentence)
    if m:
        sub = re.search(
            r"\b([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*)\s+(?:è|era|is|was)"
            r"(?:\s+(?:situat[oa]|locat[oe]d?|basat[oa]|found))?"
            r"\s+(?:a|in|nella|nel|nelle|nei|sotto|vicino\s+a)\b",
            sentence)
        if sub:
            return "part_of", sub.group(1).strip(), m.group(1) or ""
    if re.search(r"\s(?:è|sono|era|erano)\s+a\s", sentence):
        return None  # "è a livello di applicazione" says where, not what
    res = _common_noun_definition(sentence)
    if res:
        return res
    # A proper name may join capitalised words with "di/alla/of" ("Reggia di
    # Caserta", "Teatro alla Scala"): its last word alone is another entity.
    m = re.search(
        r"\b([A-ZÀ-Ü][\w’'’-]*(?:(?:\s+(?:(?:di|del|della|dello|dei|degli|delle|"
        r"alla|al|allo|ai|agli|alle|of)\s+)?|\s+(?:d|dell)['’])[A-ZÀ-Ü][\w’'’-]*)*)\s+"
        r"(?:è|sono|era|erano|is|are|was|were)\s+(.+?)[.!?]?\s*$",
        sentence,
    )
    if m:
        if _subject_inside_complement(sentence, m.start(1)):
            return None
        obj = _norm_ws(m.group(2))
        whole = _branch_whole(obj)
        if whole:
            return "part_of", _strip_elided_article(m.group(1).strip()), whole
        unadorned = _COPULA_LEAD_ADVERB.sub("", obj)
        if not (_CLASS_DETERMINER.match(unadorned) or unadorned[:1].isupper()):
            return None
        obj = _strip_lead_determiners(obj)
        obj = obj.split(",")[0].strip()
        obj = _PURPOSE_CLAUSE_RE.split(obj, maxsplit=1)[0].strip()
        head = obj.split()[0].lower() if obj else ""
        if not obj or not head:
            return None
        if not _nominal_is_a_object(obj):
            return None
        return "is_a", _strip_elided_article(m.group(1).strip()), obj
    return None


# A genuine subclass definiens ("X è Y") must be a nominal phrase. Verbal
# tails ("analysed with", "stato creato", "no reuse evidence", "currently in
# effect") and locative/existential frames are NOT taxonomic objects: they
# describe a property/event, not a class. Rejecting them keeps the is_a edge
# a real class membership instead of a whole-sentence/junk subject.
def _nominal_is_a_object(obj: str) -> bool:
    low = obj.lower().lstrip()
    words = low.split()
    if not words:
        return False
    head = words[0]
    # Negation/quantifier-led clauses and filler determiners are not definiens.
    if head in ("no", "not", "non", "niente", "nulla", "nessuno", "nessuna",
                "nemmeno", "neanche", "mai", "never", "nothing", "nessun",
                "giammai",
                # "è di lunghezza L": a property, not a class.
                # (not "a": it is also the English article)
                "di", "of", "in", "da", "per", "con", "su", "from", "for", "to"):
        return False
    # Passive/participial/adverbial frames: "analysed with X", "stato creato",
    # "located in X", "currently in effect", "re-applied autonomously".
    if re.search(
            r"^(?:stato|stata|stati|state|essere|creat|fondat|fondat[oa]|"
            r"costruit[oa]|realizzat[oa]|utilizzat[oa]|analizzat[oa]|"
            r"pensat[oa]|offert[oa]|istitu[it]|scritt[oaie]|sviluppat[oa]|"
            r"dedicat[oaie]|situat[oaie]|conosciut[oaie]|"
            r"scriv[oaie]|anal\w*ed|found\w*ed|built|made|"
            r"released|developed|designed|defined|located|used|based|written|"
            r"introduced|created|considered|electroned)\b|"
            r"^\w+(?:ed|en)\b\s+(?:with|by|in|at|for|from|of|a|al|alla|alle|"
            r"ai|agli|con|da|dal|dalla|dalle|di|del|della|dei|delle|nel|nella)\b",
            low):
        return False
    # Adverbial/quantifier-headed objects ("currently in effect", "su" ...).
    if re.search(r"^(?:currently|now|thus|there|here|hence|so|therefore|"
                 r"attualmente|infatti|dunque|quindi|oggi)\b", low):
        return False
    # Partitive/sectional/qualifier heads are NOT taxonomic definiens: "un
    # tema della Geografia" is a subject slot, never a class membership. This
    # must be rejected here, BEFORE best() back-maps the object onto a concept
    # label ("tema della Geografia" -> "Geografia"), otherwise an incoherent
    # "X is_a Geografia" edge survives into the KG.
    if head in (
            "tema", "temi", "parte", "parti", "argomento", "argomenti",
            "aspetto", "aspetti", "ambito", "ambiti", "contesto", "contesti",
            "esempio", "esempi", "componente", "componenti", "sezione",
            "sezioni", "capitolo", "capitoli", "concetto", "concetti",
            "nozione", "nozioni", "tipologia", "tipologie",
            # Forme inglesi parallele del frame partitivo.
            "part", "parts", "example", "examples", "aspect", "aspects",
            "topic", "topics", "component", "components", "section",
            "sections", "notion", "notions", "concept", "concepts"):
        return False
    return True


def _contains_verb_marker(sentence: str, pattern: str, predicate: str) -> bool:
    if predicate == "is_a":
        return _COPULA_RE.search(sentence) is not None
    return bool(re.search(pattern, sentence))


#: Copula/auxiliary forms that the SUBJECT capture can absorb. The subject
#: group accepts lowercase continuation words, and the Italian copula ``è``
#: (U+00E8) lies inside ``[a-zà-ü]``, so "AEON è basato su Python" captured
#: "AEON è". That is never a noun phrase.
_TRAILING_COPULA = {
    "è", "e'", "e’", "sono", "era", "erano", "sia", "siano", "sarà", "fu",
    "is", "are", "was", "were", "be", "been", "being",
}
#: Past participles of the auxiliary "essere": they are part of the passive
#: frame ("è stato scritto in"), never of the subject. They are stripped ONLY
#: immediately after a copula, so a genuine noun ("Lo Stato") is untouched.
_TRAILING_AUX_PARTICIPLE = {"stato", "stata", "stati", "state"}


def _strip_trailing_copula(subject: str) -> str:
    """Drop a copula/auxiliary absorbed into a captured relation subject.

    RC-8 / P4. Without this repair the absorbed copula made
    ``is_noise_label`` reject the subject (a label ending in a function word),
    so ``record()`` returned before marking the sentence as hit; the sentence
    then fell through to the copula branch, which recorded the WHOLE predicate
    phrase as an ``is_a`` CLASS. Measured live on the canonical:
    "Ultimate Raspberry is_a basato su Linux" (2 edges) and
    "AEON is_a Python" for "AEON è basato su Python".

    The predicate itself is not changed here: the verb pattern already matched
    the right frame (``based_on``/``written_in``/…). Only the malformed capture
    is repaired.
    """
    words = (subject or "").split()
    while words:
        last = words[-1].lower()
        if last in _TRAILING_COPULA:
            words.pop()
            continue
        if (last in _TRAILING_AUX_PARTICIPLE and len(words) >= 2
                and words[-2].lower() in _TRAILING_COPULA):
            words.pop()  # participle
            words.pop()  # copula
            continue
        break
    return " ".join(words)


#: A purpose clause closes a copula definiens: in "il linguaggio principale per
#: programmare Ultimate Raspberry" the class is the language, and what follows
#: states what it is for.
_PURPOSE_CLAUSE_RE = re.compile(
    r"\s+(?:per\s+[a-zà-ü]+(?:are|ere|ire|arsi|ersi|irsi)|to\s+[a-z]+)\b.*$",
    re.IGNORECASE,
)

#: Prepositions that attach a phrase to the noun before them.
_GOVERNING_PREPOSITIONS = {
    "di", "del", "dello", "della", "dei", "degli", "delle", "dell",
    "per", "con", "su", "da", "dal", "dalla", "dai", "dalle", "in", "nel",
    "nella", "nei", "nelle", "a", "al", "alla", "ai", "alle", "tra", "fra",
    "of", "for", "with", "from", "on", "at", "to", "by",
}

def _is_buried(phrase: str, label: str, reach: int = 2) -> bool:
    """True when ``label`` is a name met well inside ``phrase``, or only the
    first word of a longer noun ("piano" in "piano di controllo")."""
    idx = phrase.find(label)
    if idx < 0:
        return False
    rest = phrase[idx + len(label):].split()
    if "(" in phrase[:idx]:
        reach = max(reach, 2)  # "un SBC (Single-Board Computer)" spells the class out
    return (len(re.findall(r"[^\W\d_]+", phrase[:idx])) > reach
            or (idx == 0 and bool(rest) and rest[0] in _GENITIVES | {"of"}))


def _label_is_a_modifier(phrase: str, label: str) -> bool:
    """Tell whether ``label`` only modifies the noun that heads ``phrase``.

    Both arguments are normalised. Resolving a phrase to a label found after a
    preposition states a different fact: "motore di Google" is not "Google".
    """
    idx = phrase.find(label)
    if idx <= 0:
        return False
    tokens = re.findall(r"[^\W\d_]+", phrase[:idx])
    # "part of any programming language", "l'interprete di un linguaggio".
    while len(tokens) > 2 and (tokens[-1] in _DETERMINERS or tokens[-1] in ("the", "any")):
        tokens.pop()
    return len(tokens) >= 2 and tokens[-1] in _GOVERNING_PREPOSITIONS


#: Words that may precede a subject inside its own clause: determiners and
#: sentence adverbs ("Oggi Python è…"). Any other word there (a noun, a
#: preposition, a relative pronoun) means the name sits inside a complement:
#: "I numeri che riguardano gli SMS sono…" is about the numbers.
_SUBJECT_LEAD_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una",
    "questo", "questa", "questi", "queste", "ogni", "tutti", "tutte",
    "oggi", "ora", "attualmente", "inoltre", "quindi", "infatti", "dunque",
    "già", "anche", "the", "a", "an", "this", "these", "today", "now",
    "also", "thus", "therefore", "hence",
}
_CLAUSE_BOUNDARY = re.compile(
    r"[,;:(«“\"•]|\b(?:mentre|while|whereas|but|ma|però|however|che|that|which|who)\b",
    re.IGNORECASE)


_DETERMINERS = {"il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "ogni"}
_GENITIVES = {"di", "del", "dello", "della", "dei", "degli", "delle", "dell"}


def _subject_inside_complement(sentence: str, start: int) -> bool:
    """True when the subject found at ``start`` does not head its clause.

    Two short frames keep the name as the subject: a classifier noun ("Il
    framework Flask", "il protocollo IKE") and a short genitive ("Il sistema
    operativo di Ultimate Raspberry", certified by RC-8). Longer complements
    and relative clauses ("I numeri che riguardano gli SMS") hide it.
    """
    head = sentence[:start]
    cut = 0
    for boundary in _CLAUSE_BOUNDARY.finditer(head):
        cut = boundary.end()
    words = re.findall(r"[^\W\d_]+", head[cut:].lower())
    if all(w in _SUBJECT_LEAD_WORDS for w in words):
        return False
    if len(words) == 2 and words[0] in _DETERMINERS:
        return False  # classifier noun
    if 3 <= len(words) <= 4 and words[0] in _DETERMINERS and words[-1] in _GENITIVES:
        return False  # short genitive
    return True


#: A class named after a copula opens with a determiner ("è un SBC", "is a
#: computer"), possibly after an adverb ("is mainly a mobile OS"). A bare
#: adjective, participle or adverb ("sono ormai in procinto di scomparire",
#: "is usually offered as…") describes the subject; it is not its class.
_COPULA_LEAD_ADVERB = re.compile(
    r"^(?:(?:[a-zà-ü]+mente|mainly|usually|often|typically|generally|also|"
    r"anche|ancora|sempre|spesso)\s+)+", re.IGNORECASE)
_CLASS_DETERMINER = re.compile(
    r"^(?:(?:un|uno|una|il|lo|la|i|gli|le|a|an|the|another|one)\s|"
    r"(?:un|l)['’])", re.IGNORECASE)

#: A bibliographic reference ("Autore, Titolo, «Rivista», 57, 2002, pp.")
#: cites a work; whatever its title says is not asserted by the text.
_REFERENCE_RE = re.compile(
    r"«[^»]{3,}»\s*,\s*\d|\b(?:1[5-9]|20)\d{2}\s*,\s*pp?\.|,\s*pp\.\s*[\d–-]*\s*\.?\s*$")


#: A heading glued to the sentence it introduces: "Gli ingranaggi di Internet
#: Internet è una rete …". The sentence starts at the repeated name.
_HEADING_ECHO = re.compile(
    r"^.*\b([A-ZÀ-Ü][\w-]*(?:\s+[A-ZÀ-Ü][\w-]*)*)\s+(?=\1\s+(?:è|sono|is|are)\b)")


def _prose_parts(sentence: str) -> List[str]:
    """The parts of ``sentence`` that are prose, each a verbatim substring.

    A page header/footer cell ("| learning.lpi.org | 9") is short and is
    dropped. In a list (two or more "•" items opening with a capital) an item
    counts only when it ends like a sentence, because a list entry ("• What
    distributions does Linux have") asserts nothing. A lone "•", or one before
    a lowercase word ("ser- • vizio"), is a PDF layout artefact: the sentence
    is kept whole.
    """
    if _REFERENCE_RE.search(sentence) or re.search(r"[a-zà-ü]-\s\d", sentence):
        return []
    sentence = _HEADING_ECHO.sub("", sentence)
    # A cell the footer interrupts ("used by routers to <footer>") is no
    # statement: only a long cell that ends like a sentence is kept.
    cells = ([c for c in sentence.split("|")
              if len(c.split()) >= 8 and c.strip().endswith((".", "!"))]
             if "|" in sentence else [sentence])
    parts: List[str] = []
    for cell in cells:
        pieces = _LIST_BULLET.split(cell)
        if len(pieces) < 3:
            parts.append(cell.strip())
            continue
        parts.extend(p.strip() for p in pieces if p.strip().endswith((".", "!")))
    return [p for p in parts if p]


_LIST_BULLET = re.compile(r"•\s*(?=[A-ZÀ-Ü])")


#: "ha" followed directly by a past participle is the auxiliary of a compound
#: tense ("ha chiuso il 2024"), not possession ("ha tre lati", "ha un motore").
_AUXILIARY_PARTICIPLE = re.compile(
    r"^(?:(?:così|già|anche|sempre|poi|also|recently|already|been)\s+)?(?:perso|introduced|published|"
    r"become|made|led|given|[a-z]{3,}(?:ated|ized|ished|duced|oped|ided)|[a-zà-ü]+(?:ato|uto|ito)|chiuso|aperto|scritto|fatto|detto|preso|messo|"
    r"vinto|scoperto|visto|posto|letto|rotto|dipinto|composto|prodotto|scelto|"
    r"tolto|condotto|introdotto|ridotto|tradotto|aggiunto|assunto|acceso|speso|"
    r"deciso|diviso|concesso|promesso|permesso|risolto|svolto|coinvolto|raccolto|"
    r"esteso|espresso|sostenuto)\b",
    re.IGNORECASE,
)


_PARTICIPLE_TAIL = re.compile(r"(?:by|and|or|for|to|in|on|with|as|at|from|through)\s", re.IGNORECASE)
_PASSIVE_MAKER = re.compile(r"[Bb]y\s+(?:the\s+)?([A-ZÀ-Ü][\w.’'-]*(?:\s+[A-ZÀ-Ü][\w’'-]*)*)")


def _match_triple(sentence: str, pattern: str, predicate: str):
    """Return (subject, object) candidates around a verb marker."""
    if _HEDGED_CLAIM.search(sentence) or _FRAME_NONASSERTIVE.match(sentence.strip()):
        return
    if predicate == "is_a":
        res = _classify_copula(sentence)
        if res:
            pred, subj, obj = res
            if pred and subj and obj:
                yield subj, obj, pred
        return
    m = re.search(
        r"\b([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*"
        r"(?:\s+[a-zà-ü][\w’'’-]*){0,5})"
        r"(?:\s+(?:è|è stata|è stato|stato|era|ex|storico))?"
        r"(?:\s+(?:il|lo|la|i|gli|le|un|uno|una|nuovo|nuova|nuovi|nuove|"
        r"grande|storico|ex)){0,3}"
        r"\s+(?i:" + pattern + r")\s+(.+?)[.!?]?\s*$",
        sentence,
    )
    if m:
        obj = _norm_ws(m.groups()[-1])
        if _FRAME_NEGATION.search(m.group(1)):
            return
        if _subject_inside_complement(sentence, m.start(1)):
            # Signal "read, nothing asserted" so no fallback frame re-reads it.
            yield None, None, predicate
            return
        if predicate == "has" and _AUXILIARY_PARTICIPLE.match(obj):
            return
        if predicate == "created" and _PARTICIPLE_TAIL.match(obj):
            # "Ubuntu was created by Mark Shuttleworth": the maker comes last;
            # any other tail ("designed and programmed to …") names no work.
            maker = _PASSIVE_MAKER.match(obj)
            yield ((maker.group(1), _strip_trailing_copula(m.group(1).strip()), predicate)
                   if maker else (None, None, predicate))
            return
        obj = _strip_lead_determiners(obj)
        # A comma usually opens a tail ("produce grano, che è …"), but in
        # "grano, lana e orzo" it separates the items of one list: that list
        # is kept whole and split into one relation per item by the caller.
        items = _split_coordinated_object(obj, predicate)
        is_list = len(items) == obj.count(",") + 2 and re.search(r"\s(?:e|ed)\s", obj)
        if not is_list:
            obj = obj.split(",")[0].strip()
        yield _strip_trailing_copula(m.group(1).strip()), obj, predicate


# ── Description generation ───────────────────────────────────────────────────

#: The synthetic description templates, as FORMAT STRINGS. They are module
#: constants so the read-only evidence census (``core.evidence_census``) can
#: recognise exactly the text this generator emits, instead of keeping a second
#: copy of the patterns that could drift. RC-8 / FASE 1.
DESCRIPTION_TEMPLATE_CATEGORY = (
    "«{label}» è un elemento relativo alla categoria {category}, "
    "rilevato dalla pagina sorgente."
)
DESCRIPTION_TEMPLATE_EMERGENT = (
    "«{label}» è un concetto emergente rilevato nel contenuto analizzato."
)
#: Prefix appended to the emergent template when a support sentence exists.
DESCRIPTION_TEMPLATE_SUPPORT_PREFIX = "Rilevato in:"


class GeneratedText(str):
    """Text produced by the system to describe or label a concept.

    It is deliberately a distinct type from extracted source text: a generated
    description is presentation, never proof. Keeping the distinction in the
    type (instead of inspecting the string) means a future caller cannot pass
    it as evidence by accident — ``_extracted_evidence()`` drops it
    structurally. RC-7 / P1.
    """


class DescriptionGenerator:
    """Generates a synthetic 1-2 sentence definition, never the first
    paragraph of the source page.

    Its output is ``GeneratedText``: usable for presentation, NEVER as
    evidence for validating a relation (P1 — a system-generated sentence is
    not a source excerpt, not even when it reuses words from the source).
    """

    @classmethod
    def describe(cls, label: str, category: str,
                 sentences: List[str]) -> GeneratedText:
        sentences = [s for s in sentences if not _is_nav_sentence(s)]
        for sent in sentences:
            m = re.search(
                rf"\b{re.escape(label.lower())}\b\s+(?:è|sono|era)\s+(.+?)[.!?]?\s*$",
                sent, re.IGNORECASE,
            )
            if m:
                complement = _norm_ws(m.group(1))
                complement = _LEAD_ARTICLE_RE.sub("", complement)
                if 3 <= len(complement) <= 140 and not is_noise_label(complement):
                    return GeneratedText(f"{label} è {complement}.")
        if category and category != "conoscenza generale":
            return GeneratedText(
                DESCRIPTION_TEMPLATE_CATEGORY.format(label=label, category=category))
        base = DESCRIPTION_TEMPLATE_EMERGENT.format(label=label)
        support = cls._support(sentences, label)
        if support:
            return GeneratedText(
                f"{base} {DESCRIPTION_TEMPLATE_SUPPORT_PREFIX} {support[:110]}.")
        return GeneratedText(base)

    @staticmethod
    def _support(sentences: List[str], label: str) -> str:
        low = label.lower()
        for s in sentences:
            if low in s.lower() and not _is_nav_sentence(s):
                return _norm_ws(s)[:120]
        return ""


# ── Public orchestration ─────────────────────────────────────────────────────

#: Markup a file format wraps around a sentence: docstring quotes, comment and
#: list markers, and the "Row N:" prefix the CSV text view adds, with the numeric
#: id cell that follows it. They are not part of what the source says.
_EVIDENCE_MARKUP_LEAD = re.compile(
    r"^(?:\s*(?:\"\"\"|\'\'\'|#+\s+|//+\s*|/\*+\s*|\*\s+|"
    r"Row\s+\d+:\s*(?:\d+\s*,\s*)?|CSV Columns:\s*))+"
)
_EVIDENCE_MARKUP_TRAIL = re.compile(r"\s*(?:\"\"\"|\'\'\'|\*/)\s*$")


def clean_evidence_sentence(sentence: str) -> str:
    """Remove format markup around a sentence, keeping a verbatim substring.

    Only the two ends are cut, so what remains still occurs word for word in the
    source. A sentence that is nothing but markup is returned unchanged.
    """
    text = str(sentence or "")
    cleaned = _EVIDENCE_MARKUP_TRAIL.sub("", _EVIDENCE_MARKUP_LEAD.sub("", text)).strip()
    return cleaned or text


def read_statements(sentence: str) -> List[ExtractedRelation]:
    """What one sentence says, without judging whether its concepts deserve a
    node: the admission gate already passed when the edge was written, and on a
    lone sentence it refuses names a whole document would support."""
    clean, paragraphs = clean_web_content(sentence)
    paragraphs = paragraphs or [_norm_ws(sentence)]
    entities = EntityExtractor().extract(clean, paragraphs)
    concepts = ConceptExtractor().extract(clean, paragraphs, entities)
    return RelationExtractor(admission=False).extract(paragraphs, concepts, entities)


def extract_knowledge(
    content: str,
    source: str = "",
    url: str = "",
) -> ExtractionResult:
    """Full pipeline: clean → paragraphs → entities → concepts → relations
    → normalization."""
    if not content:
        return ExtractionResult(source=source, url=url)
    # "pac- chetto": a word a PDF line break split in two.
    content = _LINE_BREAK_HYPHEN.sub("", _without_exercises(content))
    clean, paragraphs = clean_web_content(content)
    if not paragraphs:
        sentences = _split_sentences(_norm_ws(str(content)))
        paragraphs = [s for s in sentences if len(s) >= 15][:60]
        clean = " ".join(paragraphs)

    entities = EntityExtractor().extract(clean, paragraphs)
    concepts = ConceptExtractor().extract(clean, paragraphs, entities)
    relations = RelationExtractor().extract(paragraphs, concepts, entities)
    for relation in relations:
        relation.source_sentence = clean_evidence_sentence(relation.source_sentence)

    normalizer = SemanticNormalizer()
    concept_dicts = normalizer.deduplicate(
        [c.to_dict() for c in concepts], "label")
    entity_dicts = normalizer.deduplicate(
        [e.to_dict() for e in entities], "name")

    return ExtractionResult(
        concepts=[ExtractedConcept(**cd) for cd in concept_dicts],
        entities=[ExtractedEntity(**ed) for ed in entity_dicts],
        relations=relations,
        paragraphs=paragraphs,
        source=source,
        url=url or (source if source.startswith("http") else ""),
        cleaned_text=clean,
    )


def build_provenance(
    source: str,
    url: str = "",
    excerpt: str = "",
    author: str = "",
    source_id: str = "",
) -> Dict[str, Any]:
    """Provenance payload (requirement 7): source, url, timestamp,
    extractor_version, evidence."""
    from core.knowledge_facts import Provenance
    return Provenance(
        source=source or "web",
        url=url or "",
        author=author or "unknown",
        date=time.time(),
        excerpt=(excerpt or "")[:300],
        document_version=EXTRACTOR_VERSION,
        learned_at=time.time(),
        source_id=source_id or "",
    )


@functools.lru_cache(maxsize=65536)
def _candidate_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _existing_candidate(store: Any, subject: str, predicate: str, obj: str) -> Optional[Any]:
    """Deduplication against the candidate store (requirement 6): look for an
    equivalent subject-predicate-object before creating a duplicate."""
    if store is None:
        return None
    try:
        n = _candidate_key
        wanted, verb, target = n(subject), n(predicate), n(obj)
        for c in store.all():
            if n(c.subject) == wanted and n(c.predicate) == verb \
                    and n(c.object) == target:
                return c
    except Exception:
        return None
    return None


def _apply_source_class(candidate: Any, source: str) -> None:
    """Resolve a producer source label to its reliability class.

    Producers label their source as ``"<class>:<origin>"``: SourceContinuum
    emits ``document:<origin>`` (its ``source_type`` default), the file/web
    pipelines emit ``file:<name>`` / ``web:<url>``. The canonical reliability
    model keys on the source CLASS, so a label that is not itself a recognised
    class is resolved by its leading token. This never downgrades — the
    original resolution is kept when the class token is unknown.

    The candidate keeps the FULL label as ``source`` so provenance and KG edge
    attribution are untouched; only the reliability value is corrected. This
    runs before validation, so the ConfidenceAggregator and the quality score
    both read the corrected value.
    """
    if candidate is None:
        return
    label = source or getattr(candidate, "source", "") or "default"
    try:
        from core.candidate_knowledge import source_reliability
        rel = source_reliability(label)
        if ":" in label:
            head = label.split(":", 1)[0]
            rel = max(rel, source_reliability(head))
        if rel > float(getattr(candidate, "source_reliability", 0.0) or 0.0):
            candidate.source_reliability = rel
    except Exception as exc:
        log_silent_error("knowledge_extraction", "internal", exc=exc)


NO_EXTRACTED_EVIDENCE_REASON = "no_extracted_evidence"
"""Candidate rejection reason: the claim has no admissible extracted evidence.

Distinct from every validation rejection (confidence/conflict) and from a
materialisation failure: this is an *epistemic* refusal — the producer could not
point at a source sentence that supports the claim, so the claim cannot become
validated knowledge (RC-7 / P1).
"""


def _extracted_evidence(items: Optional[List[Any]]) -> List[str]:
    """Evidence admissible for validation: text actually retrieved from a source.

    Distinct from presentation text. A relation may be validated only on
    extracted evidence — a sentence that the source really contains. Generated
    descriptions are dropped here (structurally: they are ``GeneratedText``),
    so they can never promote a candidate on their own (RC-7 / P1).

    An empty result is meaningful: it is the signal that the candidate has no
    admissible evidence for its claim.
    """
    out: List[str] = []
    for item in items or []:
        if item is None or isinstance(item, GeneratedText):
            continue
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _reject_without_extracted_evidence(store: Any, candidate: Any,
                                       summary: Dict[str, Any]) -> bool:
    """Record an explicit epistemic failure: no extracted evidence, no knowledge.

    The candidate is kept in the CandidateKnowledgeStore for traceability but
    it can never be validated, so no ``validated:<candidate_id>`` KG edge can
    be created for it. The reason is distinguishable from a materialisation
    failure (that one keeps the candidate VALIDATED and logs a warning).

    Returns True when the rejection was actually recorded.
    """
    candidate_id = str(getattr(candidate, "id", "") or "")
    reason = NO_EXTRACTED_EVIDENCE_REASON
    rejected = False
    try:
        if store is not None and hasattr(store, "update_state"):
            rejected = bool(store.update_state(
                candidate_id, "rejected", reason=reason))
    except Exception as exc:
        log_silent_error("knowledge_extraction", "internal", exc=exc)
    if not rejected:
        # Fail closed: the store holds the instance returned by the KAE, so
        # the record is set here rather than leaving the candidate `pending`
        # (a pending candidate could still be validated by a batch run).
        try:
            candidate.state = "rejected"
            candidate.state_reason = reason
            rejected = True
        except Exception as exc:
            log_silent_error("knowledge_extraction", "internal", exc=exc)
    if rejected:
        log.debug("knowledge_extraction: candidate %s rejected (%s)",
                  candidate_id[:8] or "?", reason)
        summary["candidates_without_extracted_evidence"] = int(
            summary.get("candidates_without_extracted_evidence", 0)) + 1
        summary.setdefault("no_extracted_evidence_ids", []).append(candidate_id)
    return rejected


# ── Structured source records (RC-10 / FASE D) ──────────────────────────────
#
# A CSV row is a RECORD, not a sentence. Its evidence is the reference to that
# record (origin, 1-based row, content digest), never prose. The reference must
# be:
#   * structurally distinguishable while live (``SourceRecordEvidence``), so a
#     record can never be mistaken for a generated sentence (the RC-7 hole) nor
#     for an extracted prose sentence;
#   * self-describing once persisted, because JSON has no subclasses — hence
#     the bracketed marker below, parsed back by ``parse_record_evidence``.
# The census (``core.evidence_census``) is the ONLY classifier; this module
# only produces the value it classifies.

#: Rule reported by the census for a record-backed evidence value.
RECORD_EVIDENCE_RULE = "source_record:row_reference"

#: Explicit refusal reasons (published, never silent).
RECORD_REFUSAL_UNKNOWN_PREDICATE = "predicate_not_in_inventory"
RECORD_REFUSAL_AMBIGUOUS_PREDICATE = "predicate_ambiguous"
RECORD_REFUSAL_NUMERIC = "numeric_literal"
RECORD_REFUSAL_EMPTY = "empty_field"
RECORD_REFUSAL_MALFORMED = "malformed_row"

_RECORD_PREFIX = "[record:"
_RECORD_EVIDENCE_RE = re.compile(
    r"^\[record:(?P<origin>[^\]#]+)#row:(?P<row>\d+)#sha256:(?P<hash>[0-9a-f]{8,64})\]$"
)


class SourceRecordEvidence(str):
    """Evidence that POINTS AT a structured source record.

    A ``str`` subclass so it serialises exactly like every other evidence value,
    but structurally distinguishable while live (``isinstance``) and by marker
    once persisted (``parse_record_evidence``). It never asserts prose: it
    names the row it came from.
    """

    origin: str
    row: int
    digest: str
    row_text: str

    def __new__(cls, value: str, origin: str = "", row: int = 0,
                sha256: str = "", row_text: str = "") -> "SourceRecordEvidence":
        obj = super().__new__(cls, value)
        obj.origin = str(origin or "")
        obj.row = int(row or 0)
        obj.digest = str(sha256 or "")
        obj.row_text = str(row_text or "")
        return obj


def _record_origin_token(origin: str) -> str:
    """Origin as it appears in the marker: no separator characters.

    ``#`` and ``]`` delimit the marker, so they cannot appear inside it. The
    substitution is declared (and idempotent) rather than escaped, because the
    marker must stay parseable by one anchored regex.
    """
    text = str(origin or "").strip()
    return re.sub(r"[#\]]", "_", text)


def record_evidence(
    origin: str,
    row: int,
    subject: str,
    predicate: str,
    obj: str,
    row_text: str = "",
) -> "SourceRecordEvidence":
    """Build the evidence value for one structured record.

    The digest is over ``origin + "\\x1f" + row_text`` (first 16 hex chars), so
    two records of the same file are distinguishable while an edited row is
    detectable: the reference identifies the record, it does not assert its
    content.
    """
    token = _record_origin_token(origin)
    body = row_text or f"{subject} | {predicate} | {obj}"
    digest = hashlib.sha256(
        (token + "\x1f" + body).encode("utf-8")
    ).hexdigest()[:16]
    value = f"[record:{token}#row:{int(row)}#sha256:{digest}]"
    return SourceRecordEvidence(
        value, origin=token, row=int(row), sha256=digest, row_text=body)


def parse_record_evidence(value: Any) -> Optional[Dict[str, Any]]:
    """Parse a record marker (live object or persisted string). ``None`` if the
    value is not a record reference — never a guess."""
    try:
        text = str(value or "").strip()
    except Exception:
        return None
    match = _RECORD_EVIDENCE_RE.match(text)
    if match is None:
        return None
    return {
        "origin": match.group("origin"),
        "row": int(match.group("row")),
        "sha256": match.group("hash"),
    }


def _is_numeric_literal(text: str) -> bool:
    """A pure number is a value, not a concept: it can be an object, never a
    node. Declared, not heuristic: only digits, separators and a unit suffix."""
    token = re.sub(r"[\s.,_]", "", (text or ""))
    return bool(token) and bool(re.fullmatch(r"[+-]?\d+(?:[a-z]{1,3})?", token))


def _resolve_record_predicate(raw: str, rv: Any) -> Tuple[str, str]:
    """Resolve a declared predicate against the inventory.

    STRICT policy (pre-registered): a header is admitted only when it
    normalises to a predicate of ``RELATION_TAXONOMY`` / its aliases. There is
    no generic downgrade to ``associated_with`` — a lossy-but-true relation
    would let pair-based M1 pass without the extractor understanding anything.

    Returns ``(predicate, reason)``: ``("", reason)`` when refused.
    """
    declared = re.sub(r"\s+", "_", (raw or "").strip().lower())
    if not declared:
        return "", RECORD_REFUSAL_EMPTY
    # ``RelationValidator`` owns the inventory (``valid_predicates``, defaulting
    # to ``RELATION_TAXONOMY``); read it, never re-declare a second copy here.
    known_set = set(getattr(rv, "valid_predicates", None) or ())
    if not known_set:
        from core.relation_validator import RELATION_TAXONOMY

        known_set = set(RELATION_TAXONOMY.keys())
    from core.enhanced_knowledge_graph import LINGUISTIC_RELATIONS
    from core.linguistic.gate import enabled
    if not enabled():
        known_set -= LINGUISTIC_RELATIONS
    normalized = rv.normalize_predicate(declared) or ""
    if normalized and normalized in known_set:
        return normalized, ""
    # Not admitted. Classify the refusal for the record: a token that is a
    # component of more than one inventory predicate is AMBIGUOUS, otherwise
    # UNKNOWN. Neither is ever accepted — the distinction is reporting only.
    # The token is the DECLARED header: ``normalize_predicate`` returns ``None``
    # for unknown text, so using it would collapse every refusal to UNKNOWN and
    # make the AMBIGUOUS branch unreachable (measured, not assumed).
    token = str(normalized or declared)
    components = [p for p in known_set if token and token in p.split("_")]
    reason = (RECORD_REFUSAL_AMBIGUOUS_PREDICATE
              if len(components) > 1 else RECORD_REFUSAL_UNKNOWN_PREDICATE)
    return "", reason


@dataclass
class StructuredRecord:
    """One row of a structured source, with the text of the row it came from."""

    row: int
    subject: str
    predicate: str
    object: str
    row_text: str = ""


def read_structured_csv(
    path: str,
    *,
    subject_column: str = "subject",
    predicate_column: str = "predicate",
    object_column: str = "object",
    wide_predicates: Optional[Dict[str, str]] = None,
    encoding: str = "utf-8-sig",
    delimiter: str = ",",
    text: Optional[str] = None,
) -> Tuple[List[StructuredRecord], Dict[str, Any]]:
    """Read a general CSV into records. Returns ``(records, stats)``.

    TWO shapes, both general (the caller declares its headers; nothing here
    knows any domain):

    * **long** — one row is one triple: ``subject``/``predicate``/``object``
      columns (names overridable).
    * **wide** — each declared column is a predicate and the cell its object;
      ``wide_predicates`` maps *column name → declared predicate*. Several
      cells of the same row yield several records.

    Adversarial rows are REFUSED and COUNTED, never silently imported: a row
    with a different field count (``csv`` puts the extras under the ``None``
    key), an empty subject/predicate/object, a purely numeric subject/object,
    and an in-file duplicate triple.

    Counter contract, declared: in **long** format one row yields at most one
    record, so ``records_yielded + refusals == rows_total``; a caller can
    assert it. In **wide** format one row may yield several records and a
    refusal may concern a single cell, so the per-row identity is NOT
    asserted; what IS asserted is that every row either contributes at least
    one record or at least one refusal (no row disappears) and that every
    blank cell is published as ``empty_cells`` (a blank cell is an absent
    claim, not a malformed row, but it is never a silent drop either).

    Nothing is written: this is a reader.

    ``delimiter`` is the caller's declaration (default ``,``): a file that
    needs another separator must say so, it is never guessed from content —
    guessing would silently reinterpret decimal commas as separators.

    ``text`` reads the same rows from memory, for a file received as an upload;
    ``path`` is then ignored.
    """
    import csv as _csv
    import io as _io

    stats: Dict[str, Any] = {
        "rows_total": 0,
        "records_yielded": 0,
        "malformed_rows": 0,
        "empty_field": 0,
        "numeric_field": 0,
        "duplicate_records": 0,
        "duplicate_header_columns": 0,
        "ambiguous_column_mapping": 0,
        "missing_columns": 0,
        "empty_cells": 0,
        "refused_rows": [],
    }
    records: List[StructuredRecord] = []
    seen = set()

    def refuse(row: int, reason: str, counter: str) -> None:
        """Record a refusal: one counter, one entry, one reason."""
        stats[counter] = int(stats.get(counter, 0)) + 1
        stats["refused_rows"].append({"row": row, "reason": reason})

    try:
        handle = (
            _io.StringIO(text, newline="") if text is not None
            else open(path, "r", encoding=encoding, newline=""))
    except OSError as exc:
        stats["error"] = f"open_failed: {exc.__class__.__name__}"
        stats["missing_columns"] = 1
        return records, stats

    with handle:
        reader = _csv.DictReader(handle, delimiter=delimiter)
        fieldnames = list(reader.fieldnames or [])
        distinct = {f for f in fieldnames if f is not None}
        if len(distinct) != len([f for f in fieldnames if f is not None]):
            # csv keeps the LAST value of a repeated header: the earlier one
            # would be silently dropped, so the file is refused.
            stats["duplicate_header_columns"] = 1
            return records, stats

        wide = dict(wide_predicates or {})
        targets = [sc for sc in wide.values() if sc]
        if len(set(targets)) != len(targets):
            # Two columns declared as the same predicate: ambiguous mapping.
            stats["ambiguous_column_mapping"] = 1
            return records, stats

        required = [subject_column] if wide else [
            subject_column, predicate_column, object_column]
        missing = [c for c in required if c not in distinct]
        missing += [c for c in wide if c not in distinct]
        if missing:
            stats["missing_columns"] = len(set(missing))
            return records, stats

        for index, raw in enumerate(reader, start=1):
            stats["rows_total"] += 1
            if None in raw:  # extra cells => the row does not match the header
                refuse(index, RECORD_REFUSAL_MALFORMED, "malformed_rows")
                continue
            subject = str(raw.get(subject_column) or "").strip()
            row_text = " | ".join(
                str(raw.get(f) or "").strip() for f in fieldnames if f)
            if not subject:
                refuse(index, RECORD_REFUSAL_EMPTY, "empty_field")
                continue
            pairs: List[Tuple[str, str]] = []
            if wide:
                for column, declared in wide.items():
                    cell = str(raw.get(column) or "").strip()
                    if cell:
                        pairs.append((declared, cell))
                    else:
                        # A blank cell asserts nothing; counted, never dropped
                        # in silence (the row may still carry other claims).
                        stats["empty_cells"] += 1
                if not pairs:
                    refuse(index, RECORD_REFUSAL_EMPTY, "empty_field")
                    continue
            else:
                declared = str(raw.get(predicate_column) or "").strip()
                cell = str(raw.get(object_column) or "").strip()
                if not declared or not cell:
                    refuse(index, RECORD_REFUSAL_EMPTY, "empty_field")
                    continue
                pairs = [(declared, cell)]

            for declared, cell in pairs:
                if _is_numeric_literal(subject) or _is_numeric_literal(cell):
                    refuse(index, RECORD_REFUSAL_NUMERIC, "numeric_field")
                    continue
                key = (subject.casefold(), declared.lower(), cell.casefold())
                if key in seen:
                    refuse(index, "duplicate_record", "duplicate_records")
                    continue
                seen.add(key)
                records.append(StructuredRecord(
                    row=index,
                    subject=subject,
                    predicate=declared,
                    object=cell,
                    row_text=row_text,
                ))
                stats["records_yielded"] += 1

    return records, stats


#: Header names that declare a CSV as one triple per row, English or Italian.
_TRIPLE_HEADER_NAMES = (
    ("subject", "soggetto"),
    ("predicate", "predicato", "relation", "relazione"),
    ("object", "oggetto"),
)


def structured_triple_columns(text: str) -> Optional[Dict[str, str]]:
    """Reader column arguments when the first CSV row declares triples, else None.

    Only an explicit header qualifies, and only with a comma: a CSV of prose keeps
    the text path, and a separator is never guessed.
    """
    import csv as _csv
    import io as _io

    try:
        header = next(_csv.reader(_io.StringIO(str(text or ""), newline="")), None)
    except _csv.Error:
        return None
    by_name = {str(cell).strip().casefold(): str(cell) for cell in (header or [])}
    columns: List[str] = []
    for names in _TRIPLE_HEADER_NAMES:
        found = [by_name[n] for n in names if n in by_name]
        if len(found) != 1:
            return None
        columns.append(found[0])
    return {
        "subject_column": columns[0],
        "predicate_column": columns[1],
        "object_column": columns[2],
    }


def _submit_unlinked_node_candidate(
    acquisition: Any,
    store: Any,
    summary: Dict[str, Any],
    subject: str,
    object: str,
    conf: float,
    source: str,
    context: str,
    confidence_bonus: float,
    evidence: Optional[List[str]] = None,
    source_id: str = "",
) -> None:
    """Submit an unlinked concept/entity as an `is_a` candidate.

    Cognitive invariant: nothing enters the Knowledge Graph before the
    CandidateKnowledgeStore and the ValidationPipeline. A candidate backed by
    EXTRACTED evidence stays `pending` until the KAE (via the
    ValidationPipeline) accepts it; only then is the knowledge consolidated.
    Equivalent candidates already present are reinforced (independent source)
    rather than duplicated.

    An unlinked concept/entity has, by construction, no extracted sentence
    asserting its category: its `is_a` typing is system-inferred. Such a
    candidate is still recorded (traceability) but is rejected with
    ``no_extracted_evidence`` — a generated description is presentation, never
    proof (RC-7 / P1).
    """
    from core.quality.gate import met_again
    if acquisition is None or not hasattr(acquisition, "submit_candidate"):
        return
    dup = _existing_candidate(store, subject, "is_a", object)
    if dup is not None:
        try:
            met_again(store, dup, build_provenance(source=source or "default", source_id=source_id))
            summary["candidates_duplicated"] += 1
        except Exception as exc:
            log_silent_error("knowledge_extraction", "internal", exc=exc)
        return
    evidence = _extracted_evidence(evidence)
    provenance = build_provenance(source=source or "default",
                                  source_id=source_id)
    candidate = acquisition.submit_candidate(
        subject=subject,
        predicate="is_a",
        object=object,
        source=source or "default",
        extraction_confidence=min(0.95, conf + confidence_bonus),
        evidence=evidence or None,
        context=context,
        provenance=[provenance],
    )
    if candidate is None:
        return
    _apply_source_class(candidate, source or "default")
    if not evidence:
        # No source sentence supports this typing → cannot be knowledge.
        # Kept in the store for traceability, excluded from `candidate_ids`
        # so it is never handed to the validator.
        _reject_without_extracted_evidence(store, candidate, summary)
        return
    summary["candidates_submitted"] += 1
    summary["candidate_ids"].append(candidate.id)


def submit_extracted_knowledge(
    acquisition: Any,
    result: ExtractionResult,
    source: str = "",
    context: str = "",
    confidence_bonus: float = 0.0,
    source_id: str = "",
) -> Dict[str, Any]:
    """Submit the extraction result as CandidateKnowledge through the KAE.

    Every relation becomes a pending SPO candidate with provenance and
    evidence; equivalent candidates already in the store are reinforced
    (independent source) instead of duplicated. Concepts/entities without a
    relation are ingested as typed nodes.

    Returns a summary dict. Never raises: acquisition failures are logged.
    """
    summary = {
        "concepts": len(result.concepts),
        "entities": len(result.entities),
        "relations": len(result.relations),
        "candidates_submitted": 0,
        "candidates_duplicated": 0,
        "candidates_without_extracted_evidence": 0,
        "no_extracted_evidence_ids": [],
        "nodes_ingested": 0,
        "candidate_ids": [],
        "duplicate_ids": [],
    }
    if acquisition is None:
        return summary
    from core.linguistic.gate import read_along
    from core.quality.gate import met_again
    result = read_along(acquisition, result, source)
    try:
        store = getattr(acquisition, "candidates", None)
        for r in result.relations:
            dup = _existing_candidate(store, r.subject, r.predicate, r.object)
            if dup is not None:
                summary["candidates_duplicated"] += 1
                summary["duplicate_ids"].append(dup.id)
                try:
                    met_again(store, dup, build_provenance(
                        source=source or result.source, url=result.url, excerpt=r.source_sentence,
                        source_id=source_id), r.source_sentence)
                except Exception as exc:
                    log_silent_error("knowledge_extraction", "internal", exc=exc)
                continue
            provenance = build_provenance(
                source=source or result.source,
                url=result.url,
                excerpt=r.source_sentence,
                source_id=source_id,
            )
            candidate = acquisition.submit_candidate(
                subject=r.subject,
                predicate=r.predicate,
                object=r.object,
                source=source or result.source,
                extraction_confidence=min(0.95, r.confidence + confidence_bonus),
                evidence=_extracted_evidence([r.source_sentence]) or None,
                context=context,
                provenance=[provenance],
            )
            if candidate is not None:
                _apply_source_class(candidate, source or result.source)
                if not _extracted_evidence([r.source_sentence]):
                    # A relation without an extracted supporting sentence is
                    # not knowledge: record the refusal explicitly.
                    _reject_without_extracted_evidence(store, candidate, summary)
                    continue
                summary["candidates_submitted"] += 1
                summary["candidate_ids"].append(candidate.id)
                summary.setdefault("document_concepts", []).extend(
                    [r.subject, r.object]
                )

        # concepts/entities without a relation → pending `is_a` candidates.
        # Cognitive invariant: nothing enters the Knowledge Graph before the
        # CandidateKnowledgeStore and the ValidationPipeline. `ingest_*` is no
        # longer called here: every unlinked concept/entity becomes a candidate.
        linked = set()
        for r in result.relations:
            linked.add(_norm(r.subject))
            linked.add(_norm(r.object))
        for e in result.entities:
            if _norm(e.name) in linked:
                continue
            obj = e.type if e.type and _norm(e.type) != _norm("entità") else "entity"
            _submit_unlinked_node_candidate(
                acquisition, store, summary,
                subject=e.name, object=obj,
                conf=e.confidence, source=source or result.source,
                context=context, confidence_bonus=confidence_bonus,
                # No extracted sentence asserts this typing → no evidence.
                # (A generated description is never evidence: RC-7 / P1.)
                evidence=None,
                source_id=source_id,
            )
        for c in result.concepts:
            if _norm(c.label) in linked:
                continue
            obj = c.category if c.category and _norm(c.category) != _norm(
                "conoscenza generale") else "concept"
            _submit_unlinked_node_candidate(
                acquisition, store, summary,
                subject=c.label, object=obj,
                conf=c.confidence, source=source or result.source,
                context=context, confidence_bonus=confidence_bonus,
                # No extracted sentence asserts this typing → no evidence.
                # (A generated description is never evidence: RC-7 / P1.)
                evidence=None,
                source_id=source_id,
            )
    except Exception:
        log.exception("submit_extracted_knowledge failed")
    _register_document_provenance(summary, source)
    return summary


def submit_structured_records(
    acquisition: Any,
    records: List[StructuredRecord],
    origin: str,
    *,
    context: str = "",
    validate: bool = False,
    reader_stats: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Submit structured rows as candidates whose evidence is a RECORD.

    A CSV row is not a sentence. Its evidence is the *reference* to the row it
    came from — ``[record:<origin>#row:<n>#sha256:<digest>]`` — produced by
    ``record_evidence``. That reference flows through the same KAE path as
    prose (``submit_candidate`` → CandidateKnowledgeStore → ValidationPipeline),
    so nothing here writes the Knowledge Graph directly.

    STRICT predicate policy (pre-registered): a declared predicate is admitted
    only when it resolves to the certified inventory. There is no generic
    fallback — an unknown header is refused and counted, never downgraded to a
    relation that would make a pair match without the extractor understanding it.

    ``validate=True`` drives validation for every submitted candidate, mirroring
    ``SourceContinuum`` (the KAE does not validate on its own). Returns a summary
    with every refusal published: never a silent drop.

    Never raises: acquisition failures are logged and reported.
    """
    rows = list(records or [])
    summary: Dict[str, Any] = {
        "origin": str(origin or ""),
        "records_total": len(rows),
        "candidates_submitted": 0,
        "candidates_duplicated": 0,
        "records_refused": 0,
        "refusal_reasons": {},
        "refused": [],
        "submission_refusals": {},
        "candidate_ids": [],
        "duplicate_ids": [],
        "evidence_rule": RECORD_EVIDENCE_RULE,
        "records_without_evidence": 0,
        "validation_states": {
            "validated": 0, "pending": 0, "conflicting": 0, "rejected": 0},
    }
    if reader_stats is not None:
        summary["reader"] = {
            k: v for k, v in reader_stats.items() if k != "refused_rows"}
        summary["reader_refused"] = list(reader_stats.get("refused_rows") or [])

    def refuse_row(row: int, reason: str) -> None:
        summary["records_refused"] += 1
        summary["refusal_reasons"][reason] = int(
            summary["refusal_reasons"].get(reason, 0)) + 1
        summary["refused"].append({"row": int(row), "reason": reason})

    if acquisition is None:
        return summary

    from core.quality.gate import met_again
    try:
        from core.relation_validator import RelationValidator
        rv = RelationValidator()
    except Exception as exc:
        log_silent_error("knowledge_extraction", "internal", exc=exc)
        rv = None

    store = getattr(acquisition, "candidates", None)
    source_label = f"file:{origin}" if origin else "file"
    try:
        for rec in rows:
            if rv is None:
                refuse_row(rec.row, RECORD_REFUSAL_UNKNOWN_PREDICATE)
                continue
            predicate, reason = _resolve_record_predicate(rec.predicate, rv)
            if not predicate:
                refuse_row(rec.row, reason or RECORD_REFUSAL_UNKNOWN_PREDICATE)
                continue
            if not rec.subject.strip() or not rec.object.strip():
                refuse_row(rec.row, RECORD_REFUSAL_EMPTY)
                continue
            if _is_numeric_literal(rec.subject) or _is_numeric_literal(rec.object):
                refuse_row(rec.row, RECORD_REFUSAL_NUMERIC)
                continue

            evidence = record_evidence(
                origin, rec.row, rec.subject, predicate, rec.object,
                row_text=rec.row_text)
            if parse_record_evidence(evidence) is None:
                # Structural invariant: nothing is submitted without a
                # parseable record reference.
                summary["records_without_evidence"] += 1
                refuse_row(rec.row, RECORD_REFUSAL_MALFORMED)
                continue

            dup = _existing_candidate(store, rec.subject, predicate, rec.object)
            if dup is not None:
                summary["candidates_duplicated"] += 1
                summary["duplicate_ids"].append(dup.id)
                try:
                    if store is not None:
                        met_again(store, dup, build_provenance(source=source_label, excerpt=str(evidence)),
                                  str(evidence))
                except Exception as exc:
                    log_silent_error("knowledge_extraction", "internal", exc=exc)
                continue

            provenance = build_provenance(
                source=source_label,
                excerpt=str(evidence),
            )
            candidate = acquisition.submit_candidate(
                subject=rec.subject,
                predicate=predicate,
                object=rec.object,
                source=source_label,
                extraction_confidence=0.95,
                evidence=[evidence],
                context=context or rec.row_text,
                provenance=[provenance],
            )
            if candidate is None:
                # submit_candidate refused (validator / noise gate / QCL /
                # incomplete triple). Count it — the reason is not recoverable
                # from the API, so it is published as a distinct class rather
                # than folded into the row refusals.
                summary["submission_refusals"]["candidate_refused"] = int(
                    summary["submission_refusals"].get("candidate_refused", 0)) + 1
                continue
            _apply_source_class(candidate, source_label)
            summary["candidates_submitted"] += 1
            summary["candidate_ids"].append(candidate.id)

            if validate:
                try:
                    state = acquisition.validate_candidate(candidate.id)
                except Exception:
                    log.debug("submit_structured_records: validate %s failed",
                              candidate.id, exc_info=True)
                    state = "pending"
                key = state if state in summary["validation_states"] else "rejected"
                summary["validation_states"][key] += 1
    except Exception:
        log.exception("submit_structured_records failed")
    return summary
