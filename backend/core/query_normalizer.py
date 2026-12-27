from __future__ import annotations

import logging
from typing import Any, Dict, List

from models.query_intent import IntentResult, IntentType, NormalizedQuery, SemanticQueryPlan

log = logging.getLogger("aeon")

# ── Conversational verbs to exclude from cognitive search ──
_LINGUISTIC_OPERATORS = {
    "parlami", "dimmi", "spiegami", "raccontami", "descrivi",
    "illustrami", "fammi", "sapere",
    "tell", "explain", "describe", "show", "tell me",
    # Italian question / operator words never to treat as entities or search terms
    "quali", "quale", "qual", "come", "quanti", "quanto", "quanta",
    "cos", "cos'", "cos'è", "chi", "che", "cosa", "dove", "quando",
    "perché", "perche", "elenca", "elenco", "lista",
    # English question words
    "what", "which", "how", "why", "list", "count",
}

# ── Stop words ──
_STOP_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
    "dei", "degli", "delle", "un", "uno", "una", "con", "su",
    "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
    "perche", "perché", "quale", "quali", "the", "a", "an", "is",
    "are", "was", "were", "do", "does", "did", "what", "which",
    "how", "where", "when", "why", "di", "a", "da", "in", "e",
    "è", "non", "se", "mi", "ti", "si", "ci", "vi", "ha", "hai",
    "ho", "hanno", "ha", "sono", "sia", "fosse", "era", "stato",
    "può", "puoi", "possiamo", "possono",
}

# ── Recognized compound entities (multi-word concepts) ──
_COMPOUND_ENTITIES: Dict[str, List[str]] = {
    "sistema solare": ["sistema", "solare"],
    "via lattea": ["via", "lattea"],
    "buco nero": ["buco", "nero"],
    "materia oscura": ["materia", "oscura"],
    "energia oscura": ["energia", "oscura"],
    "cambiamento climatico": ["cambiamento", "climatico"],
    "riscaldamento globale": ["riscaldamento", "globale"],
    "intelligenza artificiale": ["intelligenza", "artificiale"],
    "big bang": ["big", "bang"],
    "sole": ["sole"],
}

# ── Relation patterns for query planning ──
_LIST_RELATIONS = {
    "pianeti": {"relation": "contains", "target": "pianeta"},
    "pianeta": {"relation": "contains", "target": "pianeta"},
    "planets": {"relation": "contains", "target": "pianeta"},
    "planet": {"relation": "contains", "target": "pianeta"},
    "moon": {"relation": "has_member", "target": "luna"},
    "moons": {"relation": "has_member", "target": "luna"},
    "satelliti": {"relation": "has_member", "target": "satellite"},
    "satellite": {"relation": "has_member", "target": "satellite"},
    "satellites": {"relation": "has_member", "target": "satellite"},
    "lune": {"relation": "has_member", "target": "luna"},
    "luna": {"relation": "has_member", "target": "luna"},
    "stelle": {"relation": "contains", "target": "stella"},
    "stella": {"relation": "contains", "target": "stella"},
    "stars": {"relation": "contains", "target": "stella"},
    "star": {"relation": "contains", "target": "stella"},
    "membri": {"relation": "has_member", "target": "member"},
    "members": {"relation": "has_member", "target": "member"},
    "componenti": {"relation": "part_of", "target": "component"},
    "components": {"relation": "part_of", "target": "component"},
    "oggetti": {"relation": "contains", "target": "object"},
    "objects": {"relation": "contains", "target": "object"},
    "pianeti nani": {"relation": "contains", "target": "pianeta_nano"},
    "dwarf planets": {"relation": "contains", "target": "pianeta_nano"},
    "asteroidi": {"relation": "contains", "target": "asteroide"},
    "asteroids": {"relation": "contains", "target": "asteroide"},
    "anelli": {"relation": "has_member", "target": "anello"},
    "rings": {"relation": "has_member", "target": "anello"},
    "atmosfera": {"relation": "has_property", "target": "atmosfera"},
    "atmosphere": {"relation": "has_property", "target": "atmosfera"},
    "liquidi": {"relation": "contains", "target": "liquido"},
    "liquids": {"relation": "contains", "target": "liquido"},
    "oceani": {"relation": "contains", "target": "oceano"},
    "oceans": {"relation": "contains", "target": "oceano"},
    "continenti": {"relation": "contains", "target": "continente"},
    "continents": {"relation": "contains", "target": "continente"},
}

# ── Intent → operation mapping ──
_INTENT_OPERATIONS = {
    IntentType.KNOWLEDGE_EXPLANATION: "DESCRIBE",
    IntentType.KNOWLEDGE_LIST: "list_members",
    IntentType.KNOWLEDGE_COUNT: "count",
    IntentType.KNOWLEDGE_INVENTORY: "inventory",
    IntentType.FACT_LOOKUP: "LOOKUP",
    IntentType.COMPARISON: "COMPARE",
    IntentType.CAUSAL_REASONING: "EXPLAIN_CAUSE",
    IntentType.DEDUCTION: "DEDUCE",
    IntentType.SIMULATION: "SIMULATE",
    IntentType.HYPOTHESIS_GENERATION: "HYPOTHESIZE",
    IntentType.LEARNING_REQUEST: "LEARN",
    IntentType.GENERAL: "DESCRIBE",
}


class QueryNormalizer:
    """Transforms natural language queries into cognitive representations.

    Resolves compound entities (e.g. "Sistema Solare" as single entity),
    strips linguistic operators, and produces a NormalizedQuery with
    a SemanticQueryPlan for relation-based retrieval.
    """

    def __init__(self, ontology=None, knowledge_graph=None, concept_space=None):
        self._ontology = ontology
        self._kg = knowledge_graph
        self._concept_space = concept_space

    def normalize(self, query: str, intent_result: IntentResult) -> NormalizedQuery:
        """Transform a raw query into a normalized cognitive representation."""
        original = query.strip()
        words = original.lower().split()
        cleaned_words = [w.strip(".,!?;:()[]{}\"'") for w in words]

        # 1. Identify and remove linguistic operators
        excluded_terms: List[str] = []
        linguistic_operators: List[str] = []
        kept_words: List[str] = []

        for w in cleaned_words:
            if w in _LINGUISTIC_OPERATORS:
                excluded_terms.append(w)
                linguistic_operators.append(w)
            else:
                kept_words.append(w)

        # 2. Resolve compound entities BEFORE building search terms
        compound_entities = self._resolve_compound_entities(kept_words, original)
        # Remove the individual words that formed compounds
        for compound_name, component_words in _COMPOUND_ENTITIES.items():
            if compound_name in compound_entities:
                kept_words = [w for w in kept_words if w not in component_words]

        # 3. Build normalized query (operator-free, compound-aware)
        normalized = " ".join(kept_words)

        # Helper: check if a term should be excluded
        def _is_excluded(term: str) -> bool:
            lower = term.lower().strip(".,!?;:()[]{}\"'")
            if not lower or len(lower) <= 2:
                return True
            if lower in _LINGUISTIC_OPERATORS:
                return True
            if lower in _STOP_WORDS:
                return True
            if lower in excluded_terms:
                return True
            return False

        # 4. Build search terms
        search_terms: List[str] = list(compound_entities)
        if intent_result:
            for e in intent_result.entities:
                if not _is_excluded(e) and e.lower() not in search_terms:
                    search_terms.append(e)
            for c in intent_result.concepts:
                if not _is_excluded(c) and c.lower() not in search_terms:
                    search_terms.append(c)

        for w in kept_words:
            if not _is_excluded(w) and w not in search_terms:
                search_terms.append(w)

        # 5. Extract entities (compounds first, then intent entities, all filtered)
        entities: List[str] = list(compound_entities)
        if intent_result:
            for e in intent_result.entities:
                if not _is_excluded(e) and e not in entities:
                    entities.append(e)

        # Help: also add kept_words that might be meaningful entities
        for w in kept_words:
            if not _is_excluded(w) and len(w) > 2 and w not in entities:
                entities.append(w)

        # Additional excluded terms from compound-aware stop words
        additional_excluded = {"quali", "sono", "del", "della", "dei", "delle", "il", "la", "le", "gli"}
        for t in kept_words:
            if t in additional_excluded and t not in excluded_terms:
                excluded_terms.append(t)

        # 6. Enrich entities via ontology + Knowledge Graph expansion
        enriched_concepts: List[str] = list(entities)
        if intent_result:
            for c in intent_result.concepts:
                if not _is_excluded(c) and c not in enriched_concepts:
                    enriched_concepts.append(c)

        for entity in entities:
            related = self._lookup_ontology(entity)
            enriched_concepts.extend(related)
            expanded = self._expand_in_knowledge_graph(entity)
            enriched_concepts.extend(expanded)

        # 7. Build SemanticQueryPlan
        query_plan = self._build_query_plan(entities, intent_result)

        # 8. Deduplicate
        search_terms = list(dict.fromkeys(search_terms))
        enriched_concepts = list(dict.fromkeys(enriched_concepts))

        operation = _INTENT_OPERATIONS.get(
            intent_result.intent if intent_result else IntentType.GENERAL,
            "DESCRIBE",
        )

        return NormalizedQuery(
            original_query=original,
            normalized_query=normalized,
            intent=intent_result.intent.value if intent_result else "GENERAL",
            operation=operation,
            entities=entities,
            concepts=enriched_concepts[:20],
            search_terms=search_terms[:10],
            excluded_terms=excluded_terms,
            linguistic_operators=linguistic_operators,
            query_plan=query_plan,
        )

    def _resolve_compound_entities(self, kept_words: List[str], original: str) -> List[str]:
        """Detect multi-word entities and merge them into single terms."""
        found: List[str] = []
        text_lower = " ".join(kept_words)

        # Sort by length descending to match longest compounds first
        for compound_name in sorted(_COMPOUND_ENTITIES, key=len, reverse=True):
            if compound_name in text_lower:
                found.append(compound_name)

        # Also check original query for capitalized compound entities
        original_lower = original.lower()
        for compound_name in sorted(_COMPOUND_ENTITIES, key=len, reverse=True):
            if compound_name in original_lower and compound_name not in found:
                found.append(compound_name)

        return found

    def _build_query_plan(
        self, entities: List[str], intent_result: IntentResult
    ) -> SemanticQueryPlan:
        """Build a structured query plan for relation-based retrieval."""
        target = entities[0] if entities else ""
        operation = ""
        relation = ""
        target_type = ""
        subject = ""

        if intent_result:
            intent = intent_result.intent
            q_lower = intent_result.raw_query.lower()

            if intent in (IntentType.KNOWLEDGE_LIST, IntentType.KNOWLEDGE_COUNT):
                if intent == IntentType.KNOWLEDGE_LIST:
                    operation = "list_members"
                else:
                    operation = "count"

                # Extract target_type from keyword in query
                for keyword, rel_info in sorted(
                    _LIST_RELATIONS.items(), key=lambda x: len(x[0]), reverse=True
                ):
                    if keyword in q_lower:
                        relation = rel_info["relation"]
                        target_type = rel_info["target"]
                        break
                if not relation:
                    relation = "contains"

                # Determine subject: the entity that is the container/source
                # It's usually the entity NOT matching target_type
                if target and target_type and target.lower() == target_type:
                    # If target entity equals target_type (e.g., "pianeta" matches both),
                    # use the compound entity if found
                    compound = self._resolve_compound_entities(
                        [w.strip(".,!?;:()[]{}\"'") for w in q_lower.split()],
                        intent_result.raw_query,
                    )
                    subject = compound[0] if compound else target
                else:
                    subject = target

                # Clean up: subject should not be the target_type
                if subject.lower() == target_type:
                    subject = ""
            elif intent == IntentType.KNOWLEDGE_EXPLANATION:
                operation = "describe"
                relation = "describes"
            else:
                operation = intent_result.operation
                relation = "related"

        return SemanticQueryPlan(
            subject=subject,
            target_entity=target,
            operation=operation,
            relation=relation,
            expected_result_type="list" if "list" in operation else "text",
            target_type=target_type,
        )

    def _expand_in_knowledge_graph(self, entity: str) -> List[str]:
        """Expand an entity via Knowledge Graph traversal to find related nodes."""
        related: List[str] = []
        if self._kg:
            try:
                if hasattr(self._kg, 'find_node'):
                    node = self._kg.find_node(entity)
                    if node:
                        node_id = getattr(node, 'id', None) or getattr(node, 'label', None)
                        if node_id and hasattr(self._kg, 'get_neighbors'):
                            neighbors = self._kg.get_neighbors(node_id)
                            if isinstance(neighbors, dict):
                                for neighbor_id, neighbor_data in neighbors.items():
                                    if isinstance(neighbor_data, dict):
                                        inner = neighbor_data.get("node", neighbor_data)
                                        label = getattr(inner, 'label', str(inner)) if not isinstance(inner, dict) else inner.get("label", str(inner))
                                        if label and str(label) not in related:
                                            related.append(str(label))
                            elif isinstance(neighbors, list):
                                for n in neighbors:
                                    label = getattr(n, 'label', str(n))
                                    if str(label) not in related:
                                        related.append(str(label))
                elif hasattr(self._kg, 'search'):
                    nodes = self._kg.search(None, top_k=10)
                    for n in nodes:
                        label = getattr(n, 'label', getattr(n, 'name', ''))
                        if label and entity.lower() in label.lower():
                            related.append(label)
            except Exception as e:
                log.debug(f"KG expansion error for '{entity}': {e}", exc_info=True)
        return related

    def _lookup_ontology(self, entity: str) -> List[str]:
        """Look up related concepts for an entity via ontology or KG."""
        related: List[str] = []
        if self._ontology:
            try:
                if hasattr(self._ontology, 'get_relations'):
                    rels = self._ontology.get_relations(entity)
                    for r in (rels or []):
                        target = getattr(r, 'target', None) or getattr(r, 'concept', None)
                        if target and str(target) not in related:
                            related.append(str(target))
                if hasattr(self._ontology, 'get_hierarchy'):
                    parent = self._ontology.get_hierarchy(entity)
                    if parent and parent not in related:
                        related.append(str(parent))
                if hasattr(self._ontology, 'find_node'):
                    node = self._ontology.find_node(entity)
                    if node and hasattr(self._ontology, 'get_neighbors'):
                        node_id = getattr(node, 'id', None)
                        if node_id:
                            neighbors = self._ontology.get_neighbors(node_id)
                            if isinstance(neighbors, dict):
                                for nid, nlist in neighbors.items():
                                    if isinstance(nlist, list):
                                        for edge in nlist:
                                            target = edge.get("target", "") if isinstance(edge, dict) else str(edge)
                                            if target and str(target) not in related:
                                                related.append(str(target))
            except Exception as e:
                log.debug(f"ontology lookup error for '{entity}': {e}", exc_info=True)
        if self._kg:
            try:
                if hasattr(self._kg, 'search'):
                    nodes = self._kg.search(None, top_k=5)
                    for n in nodes:
                        label = getattr(n, 'label', getattr(n, 'name', ''))
                        if label and entity.lower() in label.lower():
                            related.append(label)
                if hasattr(self._kg, 'get_neighbors'):
                    neighbors = self._kg.get_neighbors(entity)
                    if isinstance(neighbors, dict):
                        for nid, ndata in neighbors.items():
                            if isinstance(ndata, dict):
                                inner = ndata.get("node", ndata)
                                label = getattr(inner, 'label', str(inner)) if not isinstance(inner, dict) else inner.get("label", str(inner))
                                if str(label) not in related:
                                    related.append(str(label))
            except Exception as e:
                log.debug(f"kg lookup error for '{entity}': {e}", exc_info=True)
        return related

    def get_query_plan(self, query: str, intent_result: IntentResult) -> SemanticQueryPlan:
        """Public helper to get just the query plan for a query."""
        entities = self._resolve_compound_entities(
            [w.strip(".,!?;:()[]{}\"'") for w in query.lower().split()],
            query,
        )
        if not entities and intent_result:
            entities = intent_result.entities
        return self._build_query_plan(entities, intent_result)

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True}
