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

import html
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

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
        "claude",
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
    (r"\b(ha partecipato a|partecipa a)\b", "part_of", "partecipa a"),
    (r"\b(ha annunciato|annuncia|annunciano)\b", "produces", "annuncia"),
    (r"\b(ha lanciato|ha presentato)\b", "produces", "ha lanciato"),
    (r"\b(ha firmato|ha sottoscritto|sottoscrive)\b", "produces", "ha firmato"),
    (r"\b(ha incontrato|ha visitato)\b", "associated_with", "ha incontrato"),
    (r"\b(ha vinto|vince|vincono)\b", "produces", "ha vinto"),
    (r"\b(ha raggiunto)\b", "produces", "ha raggiunto"),
    (r"\b(ha proposto|propone|proporrà)\b", "produces", "propone"),
    (r"\b(ha|hanno|possiede)\b", "has", "ha"),
    (r"\b(contiene|include|includono)\b", "contains", "contiene"),
    (r"\b(causa|provoca|porta a)\b", "causes", "causa"),
    (r"\b(richiede|richiedono)\b", "requires", "richiede"),
    (r"\b(dipende da)\b", "depends_on", "dipende da"),
    (r"\b(sostiene|sostengono)\b", "supports", "sostiene"),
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
    (r"\buses\b|\buse\b|\bused (?:by|for)?\b|\butilizes?\b", "uses", "uses"),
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
    r"al|ai|allo|alla|agli|alle|dal|dai|dall|dalla|dalle|un')\s+",
    re.IGNORECASE,
)


def _sentence_window(text: str, pos: int, back: int = 120, ahead: int = 160) -> str:
    """Lowercased window around ``pos`` bounded by sentence boundaries so a
    token is never typed by prose that belongs to another sentence."""
    start = max(0, pos - back)
    end = min(len(text), pos + ahead)
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.rfind(sep, 0, pos)
        if idx >= start:
            start = idx + 1
            break
    for sep in (".", ";", "!", "?", "…", "\n"):
        idx = text.find(sep, pos)
        if idx != -1 and idx < end:
            end = idx
            break
    return text[start:end].lower()


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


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
    " who ", " which ", " that ", " to ", " for ", " such as ",
    " while ", " because ", " in order to ", " so that ", " and ",
)


def _tighten_label(label: str) -> str:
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
            label = label[:cut].rstrip()
            break
    label = label.strip(" \t.,;:—–-'\"()[]")
    words = label.split()
    while words and _norm(words[0]) in _LEAD_WORDS:
        words = words[1:]
    if len(words) > 6:
        words = words[:6]
    while words and _norm(words[-1]) in _TRAILING_FUNCTION_WORDS:
        words = words[:-1]
    label = " ".join(words)
    if is_noise_label(label) or len(label) < 3:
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
                existing["occurrences"] = int(existing.get("occurrences", 1)) + 1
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
        _conn_alt = r"\s+(?:" + conn + r")(?:['’][A-ZÀ-Ü][\w’'’-]*|\s+[A-ZÀ-Ü][\w’'’-]*)"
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
        if any(s in window for s in _LOCATION_HINTS):
            return "luogo", 0.75
        if any(s in window for s in _EVENT_HINTS):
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


# ── Relation extraction ──────────────────────────────────────────────────────

class RelationExtractor:
    """Extracts significant SPO relations between known concepts/entities
    using canonical predicates. Never produces fragment relations."""

    def __init__(self) -> None:
        self._validator = None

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

        def best(label: str) -> str:
            low = _norm(label)
            if low in known:
                return label
            best_label = ""
            best_len = 0
            for c in concepts:
                low_c = _norm(c.label)
                if low_c in low or low in low_c:
                    if len(low_c) > best_len:
                        best_label, best_len = c.label, len(low_c)
            for e in entities:
                low_e = _norm(e.name)
                if low_e in low or low in low_e:
                    if len(low_e) > best_len:
                        best_label, best_len = e.name, len(low_e)
            return best_label

        relations: List[ExtractedRelation] = []
        seen: set = set()
        sentence_hits: set = set()

        def record(subj: str, pred: str, obj: str, conf: float, sent: str,
                   specific: bool = False) -> None:
            subj = best(subj) or _tighten_label(subj)
            obj = best(obj) or _tighten_label(obj)
            if not subj or not obj:
                return
            if is_noise_label(subj) or is_noise_label(obj):
                return
            if _norm(subj) == _norm(obj):
                return
            key = (subj.lower(), pred, obj.lower())
            if key in seen:
                return
            seen.add(key)
            relations.append(ExtractedRelation(
                subject=subj, predicate=pred, object=obj,
                confidence=conf, evidence=sent, source_sentence=sent,
            ))
            if specific:
                sentence_hits.add(sent)

        for sentence in sentences:
            for pattern, predicate, label in _VERB_PREDICATES:
                if predicate == "is_a" and sentence in sentence_hits:
                    continue
                if not _contains_verb_marker(sentence, pattern, predicate):
                    continue
                for m in _match_triple(sentence, pattern, predicate):
                    record(m[0], predicate, m[1], 0.65, sentence,
                           specific=(predicate != "is_a"))
                    break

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
            # rescue: narrow the object to a valid head noun so real-prose
            # list objects ("molti musei e importanti gallerie") still yield
            # a relation instead of being dropped (FASE D, extraction layer only).
            narrowed = self._narrow_valid_object(
                rv, r.subject, r.predicate, r.object, r.source_sentence
            )
            if narrowed:
                r.object = narrowed
                r.predicate = canonical
                valid.append(r)
        return valid[:40]


def _contains_verb_marker(sentence: str, pattern: str, predicate: str) -> bool:
    if predicate == "is_a":
        return bool(re.search(
            r"\b(?:è|sono|era|erano|is|are|was|were)\b", sentence))
    return bool(re.search(pattern, sentence))


def _match_triple(sentence: str, pattern: str, predicate: str):
    """Return (subject, object) candidates around a verb marker."""
    if predicate == "is_a":
        m = re.search(
            r"\b([A-ZÀ-Ü][\w’'’-]*(?:\s+[A-ZÀ-Ü][\w’'’-]*)*)\s+"
            r"(?:è|sono|era|erano|is|are|was|were)\s+(.+?)[.!?]?\s*$",
            sentence, re.IGNORECASE,
        )
        if m:
            obj = _norm_ws(m.group(2))
            obj = _LEAD_ARTICLE_RE.sub("", obj)
            obj = obj.split(",")[0].strip()
            yield m.group(1).strip(), obj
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
        obj = _LEAD_ARTICLE_RE.sub("", obj)
        obj = obj.split(",")[0].strip()
        yield m.group(1).strip(), obj


# ── Description generation ───────────────────────────────────────────────────

class DescriptionGenerator:
    """Generates a synthetic 1-2 sentence definition, never the first
    paragraph of the source page."""

    @classmethod
    def describe(cls, label: str, category: str, sentences: List[str]) -> str:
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
                    return f"{label} è {complement}."
        if category and category != "conoscenza generale":
            return (f"«{label}» è un elemento relativo alla categoria "
                    f"{category}, rilevato dalla pagina sorgente.")
        base = f"«{label}» è un concetto emergente rilevato nel contenuto analizzato."
        support = cls._support(sentences, label)
        if support:
            return f"{base} Rilevato in: {support[:110]}."
        return base

    @staticmethod
    def _support(sentences: List[str], label: str) -> str:
        low = label.lower()
        for s in sentences:
            if low in s.lower() and not _is_nav_sentence(s):
                return _norm_ws(s)[:120]
        return ""


# ── Public orchestration ─────────────────────────────────────────────────────

def extract_knowledge(
    content: str,
    source: str = "",
    url: str = "",
) -> ExtractionResult:
    """Full pipeline: clean → paragraphs → entities → concepts → relations
    → normalization."""
    if not content:
        return ExtractionResult(source=source, url=url)
    clean, paragraphs = clean_web_content(content)
    if not paragraphs:
        sentences = _split_sentences(_norm_ws(str(content)))
        paragraphs = [s for s in sentences if len(s) >= 15][:60]
        clean = " ".join(paragraphs)

    entities = EntityExtractor().extract(clean, paragraphs)
    concepts = ConceptExtractor().extract(clean, paragraphs, entities)
    relations = RelationExtractor().extract(paragraphs, concepts, entities)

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
) -> Dict[str, Any]:
    """Provenance payload (requirement 7): source, url, timestamp,
    extractor_version, evidence."""
    from core.knowledge_facts import Provenance
    return Provenance(
        source=source or "web",
        url=url or "",
        date=time.time(),
        excerpt=(excerpt or "")[:300],
        document_version=EXTRACTOR_VERSION,
        learned_at=time.time(),
    )


def _existing_candidate(store: Any, subject: str, predicate: str, obj: str) -> Optional[Any]:
    """Deduplication against the candidate store (requirement 6): look for an
    equivalent subject-predicate-object before creating a duplicate."""
    if store is None:
        return None
    try:
        def n(s: str) -> str:
            return re.sub(r"[^a-z0-9]+", "", (s or "").lower())
        target = n(obj)
        for c in store.all():
            if n(c.subject) == n(subject) and n(c.predicate) == n(predicate) \
                    and n(c.object) == target:
                return c
    except Exception:
        return None
    return None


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
) -> None:
    """Submit an unlinked concept/entity as a pending `is_a` candidate instead
    of writing it directly to the Knowledge Graph.

    Cognitive invariant: nothing enters the Knowledge Graph before the
    CandidateKnowledgeStore and the ValidationPipeline. The candidate stays
    `pending` until the KAE (via the ValidationPipeline) accepts it; only then
    is the knowledge consolidated. Equivalent candidates already present are
    reinforced (independent source) rather than duplicated.
    """
    if acquisition is None or not hasattr(acquisition, "submit_candidate"):
        return
    dup = _existing_candidate(store, subject, "is_a", object)
    if dup is not None:
        try:
            store.confirm_source(dup.id)
            store.touch(dup.id, source_hit=True)
            summary["candidates_duplicated"] += 1
        except Exception:
            pass
        return
    provenance = build_provenance(source=source or "default")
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
    if candidate is not None:
        summary["candidates_submitted"] += 1
        summary["candidate_ids"].append(candidate.id)


def submit_extracted_knowledge(
    acquisition: Any,
    result: ExtractionResult,
    source: str = "",
    context: str = "",
    confidence_bonus: float = 0.0,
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
        "nodes_ingested": 0,
        "candidate_ids": [],
    }
    if acquisition is None:
        return summary
    try:
        store = getattr(acquisition, "candidates", None)
        for r in result.relations:
            dup = _existing_candidate(store, r.subject, r.predicate, r.object)
            if dup is not None:
                summary["candidates_duplicated"] += 1
                try:
                    store.confirm_source(dup.id)
                    store.touch(dup.id, source_hit=True)
                except Exception:
                    pass
                continue
            provenance = build_provenance(
                source=source or result.source,
                url=result.url,
                excerpt=r.source_sentence,
            )
            candidate = acquisition.submit_candidate(
                subject=r.subject,
                predicate=r.predicate,
                object=r.object,
                source=source or result.source,
                extraction_confidence=min(0.95, r.confidence + confidence_bonus),
                evidence=[r.source_sentence] if r.source_sentence else None,
                context=context,
                provenance=[provenance],
            )
            if candidate is not None:
                summary["candidates_submitted"] += 1
                summary["candidate_ids"].append(candidate.id)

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
                evidence=[DescriptionGenerator.describe(
                    e.name, e.type, result.paragraphs)],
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
                evidence=[DescriptionGenerator.describe(
                    c.label, c.category, result.paragraphs)],
            )
    except Exception:
        log.exception("submit_extracted_knowledge failed")
    return summary
