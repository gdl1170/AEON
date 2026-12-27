from __future__ import annotations

import logging
import re
from typing import List

from models.query_intent import IntentResult, IntentType

log = logging.getLogger("aeon")

# ── Keyword patterns for intent detection ──

_KNOWLEDGE_EXPLANATION_PATTERNS: List[str] = [
    r"parlami\s+(di|del|della|dell')",
    r"cos'[èe]\s+(il|la|lo|l'|un|una)",
    r"che\s+cos'[èe]\s+(il|la|lo|l')",
    r"mi\s+parli\s+(di|del|della|dell')",
    r"raccontami\s+(di|del|della|dell')",
    r"descrivi\s+(il|la|lo|l'|un|una)",
    r"spiegami\s+(il|la|lo|l'|cos'|che)",
    r"come\s+[èe]\s+composto",
    r"informedescribe",
    r"tell\s+me\s+(about|what)",
    r"what\s+is\s+(a|an|the)",
    r"can\s+you\s+tell\s+me\s+(about|what)",
]

_KNOWLEDGE_LIST_PATTERNS: List[str] = [
    r"quali\s+sono\s+(i|le|gli)",
    r"elenca",
    r"lista\s+(di|dei|delle)",
    r"list\s+(of|the)",
    r"what\s+are\s+(the|all)",
]

_KNOWLEDGE_COUNT_PATTERNS: List[str] = [
    r"quanti\s+\w+\s+(ha|contiene|ci\s+sono)",
    r"quante\s+\w+\s+(ha|contiene|ci\s+sono)",
    r"how\s+many\s+\w+\s+(does|are|is)",
]

_FACT_LOOKUP_PATTERNS: List[str] = [
    r"qual\s+[èe]\s+(la|il|l')",
    r"quanto\s+[èe]",
    r"dov'[èe]",
    r"when\s+(is|was|did)",
    r"where\s+(is|was|are)",
    r"what\s+is\s+the\s+(distance|size|mass|speed|population)",
    r"how\s+(far|big|large|small|long|many|much)\s+is",
]

_COMPARISON_PATTERNS: List[str] = [
    r"confronta",
    r"differenza\s+(tra|fra)",
    r"simile\s+(tra|fra|a)",
    r"compare",
    r"difference\s+between",
    r"similarities?\s+between",
    r"vs\.?\s",
    r"versus",
]

_CAUSAL_REASONING_PATTERNS: List[str] = [
    r"perch[èée]",
    r"cosa\s+causa",
    r"qual\s+[èe]\s+la\s+causa",
    r"che\s+effetto",
    r"why\s+(does|is|are|do|did)",
    r"what\s+causes",
    r"what\s+is\s+the\s+(reason|cause|effect)",
    r"how\s+does\s+\w+\s+(affect|influence|cause)",
]

_DEDUCTION_PATTERNS: List[str] = [
    r"se\s+.*\s+allora",
    r"tutti\s+i\s+\w+\s+\w+,\s+.*\s+[èe]\s+un",
    r"deduci",
    r"therefore",
    r"all\s+\w+\s+\w+,\s+so",
    r"if\s+.*\s+then",
]

_SIMULATION_PATTERNS: List[str] = [
    r"cosa\s+succederebbe\s+se",
    r"cosa\s+accadrebbe\s+se",
    r"immagina\s+che",
    r"se\s+.*\s+cosa\s+succederebbe",
    r"what\s+would\s+happen\s+if",
    r"imagine\s+that",
    r"what\s+if",
]

_HYPOTHESIS_PATTERNS: List[str] = [
    r"quali\s+possibili\s+spiegazioni",
    r"ipotizza",
    r"formula\s+un'ipotesi",
    r"generate\s+(a\s+)?hypothesis",
    r"what\s+are\s+possible\s+explanations",
    r"hypothesize",
]

_LEARNING_REQUEST_PATTERNS: List[str] = [
    r"impara\s+quest",
    r"memorizza",
    r"impara\s+che",
    r"learn\s+(this|that|these)",
    r"save\s+this",
    r"remember\s+that",
]

_KNOWLEDGE_INVENTORY_PATTERNS: List[str] = [
    r"che\s+cosa\s+conosci",
    r"cosa\s+sai",
    r"che\s+conoscenze\s+hai",
    r"cosa\s+conosci",
    r"what\s+do\s+you\s+know",
    r"what\s+knowledge\s+do\s+you\s+have",
    r"what\s+can\s+you\s+tell\s+me",
    r"dimmi\s+cosa\s+sai",
    r"parlami\s+di\s+te",
    r"inventario\s+conoscenze",
    r"knowledge\s+inventory",
]

# ── Entity extraction patterns — exclude conversational verbs ──

_CONVERSATIONAL_VERBS = {
    "parlami", "dimmi", "spiegami", "raccontami", "descrivi",
    "illustrami", "fammi", "sapere",
    "tell", "explain", "describe", "show",
    "Parlami", "Dimmi", "Spiegami", "Raccontami", "Descrivi",
    "Illustrami",
}

_ENTITY_EXTRACTION = re.compile(
    r"(?:il|la|lo|l'|un|una|del|della|dell'|di|al|alla|allo|all')?"
    r"\s*([A-Z][a-zèàùìò]+)"
)


class QueryIntentClassifier:
    """Classifies user queries into cognitive intent categories.

    Determines which cognitive module should handle the query
    (memory retrieval, reasoning, simulation, learning, etc.)
    """

    def __init__(self, ontology=None, concept_space=None):
        self._ontology = ontology
        self._concept_space = concept_space

    def analyze(self, query: str) -> IntentResult:
        """Analyze a query and return the classified intent."""
        query_lower = query.lower().strip()

        # Check list/count FIRST so they take priority over explanation
        if self._check_knowledge_list(query_lower):
            entities = self._extract_entities(query)
            concepts = list(dict.fromkeys(entities + self._extract_concepts(query)))
            return IntentResult(
                intent=IntentType.KNOWLEDGE_LIST,
                entities=entities,
                concepts=concepts,
                operation="list_members",
                requires_reasoning=False,
                requires_simulation=False,
                requires_learning=False,
                requires_memory=True,
                confidence=0.85,
                complexity=self._compute_complexity(intent_type=IntentType.KNOWLEDGE_LIST, entities=entities, concepts=concepts),
                raw_query=query,
            )

        if self._check_knowledge_count(query_lower):
            entities = self._extract_entities(query)
            concepts = list(dict.fromkeys(entities + self._extract_concepts(query)))
            return IntentResult(
                intent=IntentType.KNOWLEDGE_COUNT,
                entities=entities,
                concepts=concepts,
                operation="count",
                requires_reasoning=False,
                requires_simulation=False,
                requires_learning=False,
                requires_memory=True,
                confidence=0.85,
                complexity=self._compute_complexity(intent_type=IntentType.KNOWLEDGE_COUNT, entities=entities, concepts=concepts),
                raw_query=query,
            )

        # Check KNOWLEDGE_INVENTORY before KNOWLEDGE_EXPLANATION
        if self._check_knowledge_inventory(query_lower):
            return IntentResult(
                intent=IntentType.KNOWLEDGE_INVENTORY,
                entities=[],
                concepts=[],
                operation="inventory",
                requires_reasoning=False,
                requires_simulation=False,
                requires_learning=False,
                requires_memory=True,
                confidence=0.85,
                complexity=0.15,
                raw_query=query,
            )

        intent_checkers = [
            (self._check_knowledge_explanation, IntentType.KNOWLEDGE_EXPLANATION, False, False, False),
            (self._check_fact_lookup, IntentType.FACT_LOOKUP, False, False, False),
            (self._check_comparison, IntentType.COMPARISON, True, False, False),
            (self._check_causal_reasoning, IntentType.CAUSAL_REASONING, True, False, False),
            (self._check_deduction, IntentType.DEDUCTION, True, False, False),
            (self._check_simulation, IntentType.SIMULATION, False, True, False),
            (self._check_hypothesis, IntentType.HYPOTHESIS_GENERATION, True, False, False),
            (self._check_learning, IntentType.LEARNING_REQUEST, False, False, True),
        ]

        entities = self._extract_entities(query)
        concepts = list(dict.fromkeys(
            entities + self._extract_concepts(query)
        ))

        for checker, intent_type, needs_reasoning, needs_simulation, needs_learning in intent_checkers:
            if checker(query_lower):
                confidence = self._compute_confidence(query_lower, intent_type)
                return IntentResult(
                    intent=intent_type,
                    entities=entities,
                    concepts=concepts,
                    operation=intent_type.value.lower(),
                    requires_reasoning=needs_reasoning,
                    requires_simulation=needs_simulation,
                    requires_learning=needs_learning,
                    requires_memory=not (needs_simulation or needs_learning),
                    confidence=confidence,
                    complexity=self._compute_complexity(intent_type=intent_type, entities=entities, concepts=concepts),
                    raw_query=query,
                )

        # Fallback: nessun pattern trovato → GENERAL
        return IntentResult(
            intent=IntentType.GENERAL,
            entities=entities,
            concepts=concepts,
            operation="general",
            requires_reasoning=False,
            requires_simulation=False,
            requires_learning=False,
            requires_memory=True,
            confidence=0.3,
            complexity=self._compute_complexity(intent_type=IntentType.GENERAL, entities=entities, concepts=concepts),
            raw_query=query,
        )

    def _check_knowledge_explanation(self, q: str) -> bool:
        return any(re.search(p, q) for p in _KNOWLEDGE_EXPLANATION_PATTERNS)

    def _check_knowledge_list(self, q: str) -> bool:
        return any(re.search(p, q) for p in _KNOWLEDGE_LIST_PATTERNS)

    def _check_knowledge_count(self, q: str) -> bool:
        return any(re.search(p, q) for p in _KNOWLEDGE_COUNT_PATTERNS)

    def _check_fact_lookup(self, q: str) -> bool:
        return any(re.search(p, q) for p in _FACT_LOOKUP_PATTERNS)

    def _check_comparison(self, q: str) -> bool:
        return any(re.search(p, q) for p in _COMPARISON_PATTERNS)

    def _check_causal_reasoning(self, q: str) -> bool:
        return any(re.search(p, q) for p in _CAUSAL_REASONING_PATTERNS)

    def _check_deduction(self, q: str) -> bool:
        return any(re.search(p, q) for p in _DEDUCTION_PATTERNS)

    def _check_simulation(self, q: str) -> bool:
        return any(re.search(p, q) for p in _SIMULATION_PATTERNS)

    def _check_hypothesis(self, q: str) -> bool:
        return any(re.search(p, q) for p in _HYPOTHESIS_PATTERNS)

    def _check_learning(self, q: str) -> bool:
        return any(re.search(p, q) for p in _LEARNING_REQUEST_PATTERNS)

    def _check_knowledge_inventory(self, q: str) -> bool:
        return any(re.search(p, q) for p in _KNOWLEDGE_INVENTORY_PATTERNS)

    def _extract_entities(self, query: str) -> List[str]:
        entities: List[str] = []
        matches = _ENTITY_EXTRACTION.findall(query)
        for m in matches:
            clean = m.strip(".,!?;:()[]{}\"'")
            if clean and len(clean) > 2 and clean not in _CONVERSATIONAL_VERBS:
                entities.append(clean)
        return entities

    def _extract_concepts(self, query: str) -> List[str]:
        stop_words = {"il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
                      "dei", "degli", "delle", "un", "uno", "una", "con", "su",
                      "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
                      "perche", "perché", "quale", "quali", "the", "a", "an", "is",
                      "are", "was", "were", "do", "does", "did", "what", "which",
                      "how", "where", "when", "why", "di", "a", "da", "in", "e",
                      "è", "non", "se", "mi", "ti", "si", "ci", "vi"}
        concepts: List[str] = []
        for word in query.lower().split():
            clean = word.strip(".,!?;:()[]{}\"'")
            if len(clean) > 2 and clean not in stop_words:
                concepts.append(clean)
        for i in range(len(query.lower().split()) - 1):
            bg = f"{query.lower().split()[i]} {query.lower().split()[i+1]}"
            cw = [w.strip(".,!?;:()[]{}\"'") for w in bg.split()]
            if all(len(w) > 2 and w not in stop_words for w in cw):
                concepts.append(bg)
        return list(dict.fromkeys(concepts))

    def _compute_confidence(self, query: str, intent_type: IntentType) -> float:
        """Compute classification confidence based on pattern match quality."""
        return 0.85

    def _compute_complexity(self, intent_type: IntentType, entities: List[str], concepts: List[str]) -> float:
        """Compute query complexity score 0.0–1.0.

        0.0–0.3: simple query (single entity/concept)
        0.3–0.6: multi-concept
        0.6–0.8: reasoning required
        0.8–1.0: multi-hop reasoning
        """
        if intent_type in (IntentType.KNOWLEDGE_INVENTORY, IntentType.KNOWLEDGE_LIST, IntentType.KNOWLEDGE_COUNT):
            return 0.15
        if intent_type == IntentType.FACT_LOOKUP:
            return 0.2
        if intent_type == IntentType.KNOWLEDGE_EXPLANATION:
            return 0.3
        if intent_type == IntentType.COMPARISON:
            return 0.5
        if intent_type in (IntentType.CAUSAL_REASONING, IntentType.HYPOTHESIS_GENERATION):
            return 0.65
        if intent_type == IntentType.DEDUCTION:
            return 0.7
        if intent_type == IntentType.SIMULATION:
            return 0.8
        # GENERAL fallback based on entity/concept count
        total = len(entities) + len(concepts)
        if total <= 1:
            return 0.15
        if total <= 3:
            return 0.3
        return 0.5

    def get_state(self) -> dict:
        return {"ready": True}
