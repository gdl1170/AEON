from __future__ import annotations

import logging
from typing import Any, List, Optional

from .models import CausalRelation

log = logging.getLogger("aeon")


class MechanismBuilder:
    """Extracts or constructs explanatory mechanisms for causal relations.

    The mechanism is the "how" — the process that connects cause to effect.
    """

    def __init__(self, ontology: Optional[Any] = None,
                 world_model: Optional[Any] = None):
        self._ontology = ontology
        self._world_model = world_model

    def enrich_mechanism(self, rel: CausalRelation) -> CausalRelation:
        """Enrich a causal relation with a detailed mechanism."""
        if rel.mechanism and len(rel.mechanism) > 10:
            return rel

        mechanism = self._build_mechanism(rel.cause, rel.effect, rel.domain)
        if mechanism:
            rel.mechanism = mechanism
        return rel

    def _build_mechanism(self, cause: str, effect: str,
                          domain: str) -> Optional[str]:
        cause_lower = cause.lower().strip()
        effect_lower = effect.lower().strip()

        templates = {
            ("earth_science", "terremoto", "placche"):
                "accumulo e rilascio improvviso di energia elastica",
            ("earth_science", "stress", "faglia"):
                "superamento della resistenza meccanica della roccia",
            ("physics", "ghiaccio", "galleggia"):
                "minore densità del ghiaccio genera spinta idrostatica maggiore del peso",
            ("physics", "luce", "blu"):
                "scattering Rayleigh: diffusione selettiva della luce blu",
            ("technology", "utenti", "rallenta"):
                "contesa per l'accesso al canale radio condiviso",
            ("technology", "collisioni", "banda"):
                "ritrasmissioni che consumano banda aggiuntiva",
        }

        for (d, c, e), mech in templates.items():
            if domain == d and c in cause_lower and e in effect_lower:
                return mech

        return f"{cause.lower()} porta a {effect.lower()}"
