from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

from .models import CausalDomain, DomainResult

log = logging.getLogger("aeon")

_DOMAIN_KEYWORDS: Dict[CausalDomain, List[str]] = {
    CausalDomain.EARTH_SCIENCE: [
        "terremoto", "terremoti", "sisma", "sismico", "placche", "tettonica",
        "faglia", "faglie", "eruzione", "vulcano", "tsunami", "geologia",
        "crosta terrestre", "mantello", "litosfera", "deriva continentale",
        "earthquake", "tectonic", "plate", "fault", "volcano", "eruption",
        "geology", "seismic", "magma", "lava", "richter",
    ],
    CausalDomain.PHYSICS: [
        "fisica", "forza", "energia", "moto", "gravità", "gravita",
        "atomo", "particella", "luce", "onda", "scattering", "raggio",
        "densità", "massa", "volume", "galleggia", "galleggiamento",
        "spinta", "archimede", "pressione", "temperatura", "calore",
        "blu", "cielo", "atmosfera",
        "physics", "force", "energy", "motion", "gravity", "light",
        "wave", "scattering", "density", "buoyancy", "archimedes",
        "refraction", "reflection", "absorption",
        "blue", "sky", "atmosphere",
    ],
    CausalDomain.BIOLOGY: [
        "cellula", "dna", "gene", "proteina", "organismo", "specie",
        "evoluzione", "fotosintesi", "respirazione", "ecosistema",
        "biology", "cell", "dna", "gene", "protein", "organism",
        "photosynthesis", "respiration", "evolution",
    ],
    CausalDomain.TECHNOLOGY: [
        "computer", "rete", "wifi", "wi-fi", "internet", "router",
        "pacchetto", "collisione", "protocollo", "banda", "latenza",
        "segnale", "interferenza", "canale", "contesa", "dispositivo",
        "ethernet", "aloha", "broadcast", "tcp", "ip", "server",
        "technology", "network", "wireless", "signal", "channel",
        "latency", "bandwidth", "packet", "collision", "protocol",
        "device", "user", "slow", "rallenta", "rallentamento",
    ],
    CausalDomain.SOCIAL: [
        "società", "sociale", "cultura", "politica", "economia",
        "popolazione", "migrazione", "guerra", "conflitto",
        "society", "social", "cultural", "political", "economic",
    ],
    CausalDomain.ECONOMICS: [
        "economia", "inflazione", "mercato", "prezzo", "domanda",
        "offerta", "investimento", "capitale", "interesse",
        "economy", "inflation", "market", "price", "demand",
        "supply", "investment", "capital", "interest",
    ],
    CausalDomain.MEDICINE: [
        "malattia", "sintomo", "virus", "batterio", "infezione",
        "farmaco", "cura", "trattamento", "diagnosi",
        "disease", "symptom", "virus", "bacteria", "infection",
        "drug", "treatment", "diagnosis", "fever", "cough",
    ],
    CausalDomain.PSYCHOLOGY: [
        "psicologia", "mente", "cervello", "emozione", "comportamento",
        "apprendimento", "memoria", "percezione", "cognizione",
        "psychology", "mind", "brain", "emotion", "behavior",
        "learning", "memory", "perception", "cognition",
    ],
}


class DomainAlignmentEngine:
    """Identifies the correct causal domain for a query.

    Uses keyword signatures and optional ontology lookup to determine
    the domain and extract relevant causal concepts.
    """

    def __init__(self, ontology: Optional[Any] = None,
                 semantic_graph: Optional[Any] = None,
                 world_model: Optional[Any] = None):
        self._ontology = ontology
        self._semantic_graph = semantic_graph
        self._world_model = world_model

    def align_domain(self, query: str,
                     entities: Optional[List[str]] = None,
                     context: Optional[Dict[str, Any]] = None) -> DomainResult:
        """Identify the domain from a query string."""
        q_lower = query.lower().strip()
        best_domain = CausalDomain.UNKNOWN
        best_score = 0
        matched_concepts: List[str] = []

        for domain, keywords in _DOMAIN_KEYWORDS.items():
            score = 0
            for kw in keywords:
                if kw in q_lower:
                    score += 1
                    matched_concepts.append(kw)
            if score > best_score:
                best_score = score
                best_domain = domain

        if entities:
            for ent in entities:
                ent_lower = ent.lower()
                for domain, keywords in _DOMAIN_KEYWORDS.items():
                    for kw in keywords:
                        if kw in ent_lower:
                            this_score = _DOMAIN_KEYWORDS[domain].count(kw)
                            if this_score > best_score:
                                best_score = this_score
                                best_domain = domain

        if self._ontology and best_domain == CausalDomain.UNKNOWN:
            try:
                ontology_result = self._ontology.search_by_name(q_lower)
                if ontology_result:
                    best_domain = CausalDomain.GENERAL
                    best_score = 0.5
            except Exception as exc:
                log_silent_error("domain_alignment", "internal", exc=exc)

        if best_domain == CausalDomain.UNKNOWN and entities:
            best_domain = CausalDomain.GENERAL
            best_score = 0.3

        confidence = min(0.95, 0.5 + best_score * 0.15)
        if best_domain == CausalDomain.UNKNOWN:
            confidence = 0.0
            reason = "no domain matched"
        else:
            reason = f"matched {best_score} keyword(s) for domain '{best_domain.value}'"

        deduped = list(dict.fromkeys(matched_concepts))[:10]

        return DomainResult(
            domain=best_domain.value,
            confidence=round(confidence, 2),
            concepts=deduped,
            reason=reason,
        )
