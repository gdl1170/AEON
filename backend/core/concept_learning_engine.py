from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple, Callable

import numpy as np

from core.concept_formation_engine import ConceptFormationEngine, FormedConcept
from core.concept_emergence_engine import ConceptEmergenceEngine
from core.concept_merger import ConceptMerger
from core.concept_validator import ConceptValidator, ConceptValidationResult
from core.ontology_engine import OntologyEngine, EntityType, RelationType
from core.grammar_engine import GrammarEngine

log = logging.getLogger("aeon.concept_learning")


class ConceptLearningPipelineResult:
    def __init__(
        self,
        success: bool = False,
        concepts_extracted: int = 0,
        relations_extracted: int = 0,
        concepts_merged: int = 0,
        concepts_to_ontology: int = 0,
        kg_nodes: int = 0,
        kg_edges: int = 0,
        concepts_formed: int = 0,
        validation_results: Optional[Dict[str, ConceptValidationResult]] = None,
        coherence: float = 1.0,
        error: Optional[str] = None,
    ):
        self.success = success
        self.concepts_extracted = concepts_extracted
        self.relations_extracted = relations_extracted
        self.concepts_merged = concepts_merged
        self.concepts_to_ontology = concepts_to_ontology
        self.kg_nodes = kg_nodes
        self.kg_edges = kg_edges
        self.concepts_formed = concepts_formed
        self.validation_results = validation_results or {}
        self.coherence = coherence
        self.error = error

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "concepts_extracted": self.concepts_extracted,
            "relations_extracted": self.relations_extracted,
            "concepts_merged": self.concepts_merged,
            "concepts_to_ontology": self.concepts_to_ontology,
            "kg_nodes": self.kg_nodes,
            "kg_edges": self.kg_edges,
            "concepts_formed": self.concepts_formed,
            "validation_count": len(self.validation_results),
            "coherence": round(self.coherence, 3),
            "error": self.error,
        }


class ConceptLearningEngine:
    def __init__(
        self,
        concept_formation: ConceptFormationEngine,
        ontology_engine: OntologyEngine,
        grammar_engine: GrammarEngine,
        concept_emergence: ConceptEmergenceEngine,
        embed_fn: Callable = lambda x: np.zeros(64),
        merger: Optional[ConceptMerger] = None,
        validator: Optional[ConceptValidator] = None,
        acquisition: Any = None,
    ):
        self.concept_formation = concept_formation
        self.ontology = ontology_engine
        self.grammar = grammar_engine
        self.emergence = concept_emergence
        self.embed_fn = embed_fn
        self.merger = merger or ConceptMerger(embed_fn=embed_fn)
        self.validator = validator or ConceptValidator()
        self._acquisition = acquisition

        self._pipeline_count: int = 0
        self._total_concepts_extracted: int = 0
        self._total_relations_extracted: int = 0
        self._total_merges: int = 0

    def process_text(
        self,
        text: str,
        source_id: str = "",
        language: str = "it",
        knowledge_graph: Any = None,
        memory: Any = None,
    ) -> ConceptLearningPipelineResult:
        start = time.time()
        self._pipeline_count += 1

        sentences = self._split_sentences(text)
        if not sentences:
            return ConceptLearningPipelineResult(
                success=True, error="No sentences found"
            )

        tokens = self._tokenize(text)
        lemmatized = self._lemmatize(tokens, language)

        parse_result = self._parse_syntax(text, language)

        entities = self._extract_entities(text, lemmatized, parse_result)

        raw_concepts, raw_relations = self._extract_concepts_and_relations(
            text, sentences, entities, tokens
        )

        t0 = time.time()
        formed = self._form_concepts(raw_concepts, source_id)
        t_fc = time.time() - t0

        self._add_relations_to_concepts(formed, raw_relations)

        pre_merge_count = len(formed)
        t0 = time.time()
        merged = self.merger.merge_candidates(formed)
        post_merge_count = len(merged)
        merges = pre_merge_count - post_merge_count
        t_m = time.time() - t0

        t0 = time.time()
        onto_added, kg_nodes, kg_edges = self._feed_to_infrastructure(
            merged, raw_relations, knowledge_graph
        )
        t_fi = time.time() - t0

        t0 = time.time()
        emerged_count = self._feed_to_emergence(formed, source_id)
        t_fe = time.time() - t0

        t0 = time.time()
        validation_results = {}
        for c in merged:
            vr = self.validator.validate(c, self.concept_formation.concepts)
            validation_results[c.id] = vr
        t_v = time.time() - t0

        if memory:
            self._update_memory_state(memory, merged, validation_results)

        elapsed = time.time() - start
        log.info(
            "Pipeline #%d: %d concepts, %d relations, %d merges, "
            "%d onto, %d kg_nodes, %d kg_edges, %.2fs "
            "(fc=%.2fs m=%.2fs fi=%.2fs fe=%.2fs v=%.2fs)",
            self._pipeline_count, len(merged), len(raw_relations),
            merges, onto_added, kg_nodes, kg_edges, elapsed,
            t_fc, t_m, t_fi, t_fe, t_v,
        )

        self._total_concepts_extracted += len(raw_concepts)
        self._total_relations_extracted += len(raw_relations)
        self._total_merges += merges

        return ConceptLearningPipelineResult(
            success=True,
            concepts_extracted=len(raw_concepts),
            relations_extracted=len(raw_relations),
            concepts_merged=merges,
            concepts_to_ontology=onto_added,
            kg_nodes=kg_nodes,
            kg_edges=kg_edges,
            concepts_formed=emerged_count,
            validation_results=validation_results,
            coherence=min(1.0, 0.8 + merges * 0.01),
        )

    def _split_sentences(self, text: str) -> List[str]:
        import re
        raw = re.split(r"(?<=[.!?])\s+", text.strip())
        return [s.strip() for s in raw if len(s.strip()) > 5]

    def _tokenize(self, text: str) -> List[str]:
        import re
        return re.findall(r"\b\w+\b", text.lower())

    def _lemmatize(self, tokens: List[str], language: str) -> List[Dict[str, str]]:
        result: List[Dict[str, str]] = []
        for t in tokens:
            lemma = t.rstrip("s") if language == "it" and t.endswith("s") else t
            result.append({"token": t, "lemma": lemma})
        return result

    def _parse_syntax(self, text: str, language: str) -> Dict[str, Any]:
        import re
        try:
            tokens = []
            for word in re.findall(r"\b\w+\b", text):
                token = {"text": word, "lemma": word.rstrip("s") if language == "it" and word.endswith("s") else word}
                tokens.append(token)
            return {"tokens": tokens, "tree": None}
        except Exception as e:
            log.debug("Simple syntax parse failed: %s", e)
            return {"tokens": [], "tree": None}

    def _extract_entities(
        self,
        text: str,
        lemmatized: List[Dict[str, str]],
        parse_result: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        import re
        entities: List[Dict[str, Any]] = []
        seen: set = set()

        capitalized = re.findall(
            r"\b[A-Z][a-zà-ú]+(?:\s+[A-Z][a-zà-ú]+)*\b", text
        )
        for phrase in capitalized:
            key = phrase.lower()
            if key not in seen and len(phrase) > 2:
                seen.add(key)
                entities.append({"text": phrase, "confidence": 0.7, "type": "entity"})

        tree_tokens = parse_result.get("tokens", [])
        for tok in tree_tokens:
            if isinstance(tok, dict):
                label = tok.get("text", tok.get("lemma", "")).strip()
                if label and label.lower() not in seen and len(label) > 2:
                    seen.add(label.lower())
                    entities.append({
                        "text": label,
                        "confidence": tok.get("confidence", 0.5),
                        "type": "token",
                        "pos": tok.get("pos", ""),
                    })

        return entities[:100]

    def _extract_concepts_and_relations(
        self,
        text: str,
        sentences: List[str],
        entities: List[Dict[str, Any]],
        tokens: List[str],
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        import re

        raw_concepts: Dict[str, Dict[str, Any]] = {}

        for entity in entities:
            label = entity["text"]
            key = label.lower()
            if key not in raw_concepts:
                raw_concepts[key] = {
                    "label": label,
                    "confidence": entity["confidence"],
                    "frequency": 0,
                    "sentences": [],
                }
            raw_concepts[key]["frequency"] += 1

        bigrams = re.findall(r"\b([A-Za-zà-ú]+)\s+([A-Za-zà-ú]+)\b", text)
        for w1, w2 in bigrams:
            phrase = f"{w1} {w2}"
            key = phrase.lower()
            if len(w1) <= 2 or len(w2) <= 2:
                continue
            if key not in raw_concepts:
                raw_concepts[key] = {
                    "label": phrase,
                    "confidence": 0.5,
                    "frequency": 1,
                    "sentences": [],
                }
            else:
                raw_concepts[key]["frequency"] += 1

        for info in raw_concepts.values():
            info["confidence"] = min(
                0.95, 0.3 + 0.1 * info["frequency"]
            )
            related = [
                s for s in sentences
                if info["label"].lower() in s.lower()
            ]
            info["sentences"] = related[:3]

        concepts_list = sorted(
            raw_concepts.values(),
            key=lambda x: x["frequency"],
            reverse=True,
        )[:80]

        raw_relations = self._extract_relations_from_sentences(
            sentences, concepts_list
        )

        return concepts_list, raw_relations

    def _extract_relations_from_sentences(
        self,
        sentences: List[str],
        concepts: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        import re

        concept_labels = set(c["label"].lower() for c in concepts)
        relations: List[Dict[str, Any]] = []

        patterns = [
            (r"\b(.+?)\s+(?:è|sono|siamo|e\s+un|e\s+una)\s+(.+?)\b", "is_a"),
            (r"\b(.+?)\s+(?:ha|hanno|possiede|contiene)\s+(.+?)\b", "has"),
            (r"\b(.+?)\s+(?:usa|utilizza|impiega)\s+(.+?)\b", "uses"),
            (r"\b(.+?)\s+(?:produce|genera|crea)\s+(.+?)\b", "produces"),
            (r"\b(.+?)\s+(?:causa|provoca|porta\s+a)\s+(.+?)\b", "causes"),
            (r"\b(.+?)\s+(?:trasforma|converte|modifica)\s+(.+?)\b", "transforms"),
            (r"\b(.+?)\s+(?:fa\s+parte\s+di|appartiene\s+a)\s+(.+?)\b", "part_of"),
            (r"\b(.+?)\s+(?:dipende\s+da)\s+(.+?)\b", "depends_on"),
            (r"\b(.+?)\s+(?:è\s+composto\s+da|consiste\s+in)\s+(.+?)\b", "composed_of"),
            (r"\b(.+?)\s+(?:lavora|opera|agisce)\s+(?:come|in|su)\s+(.+?)\b", "associated_with"),
        ]

        for sentence in sentences:
            for pattern, predicate in patterns:
                matches = re.findall(pattern, sentence, re.IGNORECASE)
                for subj, obj in matches:
                    subj = subj.strip()
                    obj = obj.strip()
                    if len(subj) > 2 and len(obj) > 2:
                        relations.append({
                            "subject": subj,
                            "predicate": predicate,
                            "object": obj,
                            "confidence": 0.6,
                            "source_sentence": sentence,
                        })

        verb_pattern = re.compile(
            r"\b(.+?)\s+(?:è|era|sono|erano|viene|vengono|può|possono)\s+"
            r"(.+?)\s+(?:da|con|per|in|di)\s+(.+?)\b",
            re.IGNORECASE,
        )
        for sentence in sentences:
            m = verb_pattern.search(sentence)
            if m:
                subj, verb, obj = (
                    m.group(1).strip(),
                    m.group(2).strip(),
                    m.group(3).strip(),
                )
                if len(subj) > 2 and len(obj) > 2:
                    relations.append({
                        "subject": subj,
                        "predicate": verb.upper(),
                        "object": obj,
                        "confidence": 0.4,
                        "source_sentence": sentence,
                    })

        seen: set = set()
        unique: List[Dict[str, Any]] = []
        for r in relations:
            key = (r["subject"].lower(), r["predicate"], r["object"].lower())
            if key not in seen:
                seen.add(key)
                unique.append(r)
        return unique[:40]

    def _form_concepts(
        self,
        raw_concepts: List[Dict[str, Any]],
        source_id: str,
    ) -> List[FormedConcept]:
        import time

        skip_pattern_detection = len(self.concept_formation.pattern_detector.patterns) > 500

        label_to_concept: Dict[str, FormedConcept] = {}
        for c in self.concept_formation.concepts.values():
            label_to_concept[c.label.lower()] = c

        formed: List[FormedConcept] = []
        added: set[str] = set()
        for rc in raw_concepts:
            label = rc["label"]
            key = label.lower()
            if key in added:
                continue
            added.add(key)
            emb = self.embed_fn(label)

            if key in label_to_concept:
                formed.append(label_to_concept[key])
                continue

            if not skip_pattern_detection:
                cid = self.concept_formation.observe_experience(
                    embedding=emb,
                    source_id=source_id or "concept_learning_pipeline",
                    context=label[:200],
                    metadata={
                        "source": "concept_learning_engine",
                        "confidence": rc["confidence"],
                        "frequency": rc.get("frequency", 1),
                        "sentences": rc.get("sentences", [])[:2],
                    },
                )
                if cid and cid in self.concept_formation.concepts:
                    formed.append(self.concept_formation.concepts[cid])
                    label_to_concept[key] = self.concept_formation.concepts[cid]
                    continue

            cid = f"cle_{len(self.concept_formation.concepts)}_{int(time.time() * 1000000) % 1000000}"
            c = FormedConcept(
                id=cid,
                label=label,
                embedding=emb,
                properties={
                    "domain": "general",
                    "source": "concept_learning_engine",
                    "frequency": rc.get("frequency", 1),
                },
                relations=[],
                origin_events=[{
                    "type": "concept_learning_extraction",
                    "time": time.time(),
                    "source_id": source_id or "concept_learning_pipeline",
                    "context": label[:200],
                }],
                confidence=rc["confidence"],
                stability=0.3 + rc["confidence"] * 0.3,
                age=0.0,
                language_labels={"it": label},
                historical_versions=[],
                formed_at=time.time(),
                last_updated=time.time(),
            )
            self.concept_formation.concepts[cid] = c
            label_to_concept[key] = c
            formed.append(c)
        return formed

    def _add_relations_to_concepts(
        self,
        formed: List[FormedConcept],
        relations: List[Dict[str, Any]],
    ) -> None:
        label_to_concept: Dict[str, FormedConcept] = {}
        for c in formed:
            label_to_concept[c.label.lower()] = c

        for r in relations:
            subj_label = r.get("subject", "").strip()
            obj_label = r.get("object", "").strip()
            pred = r.get("predicate", "related").lower()
            conf = r.get("confidence", 0.5)

            for c in formed:
                if c.label.lower() == subj_label.lower():
                    rel_entry = {
                        "type": pred,
                        "target": obj_label,
                        "value": obj_label,
                        "confidence": conf,
                    }
                    if rel_entry not in c.relations:
                        c.relations.append(rel_entry)

    def _feed_to_infrastructure(
        self,
        concepts: List[FormedConcept],
        relations: List[Dict[str, Any]],
        knowledge_graph: Any,
    ) -> Tuple[int, int, int]:
        onto_added = 0
        for c in concepts:
            domain = c.properties.get("domain", "general")
            entity_type_str = self._detect_entity_type(domain)
            try:
                et = EntityType(entity_type_str)
            except ValueError:
                et = EntityType.CUSTOM
            self.ontology.add_entity(
                name=c.label,
                entity_type=et,
                embedding=c.embedding,
                description=f"Concept: {c.label}",
                confidence=c.confidence,
                source="concept_learning_engine",
                properties={
                    "domain": domain,
                    "stability": c.stability,
                    "experience_count": c.experience_count,
                },
            )
            onto_added += 1

        kg_nodes = 0
        kg_edges = 0
        if knowledge_graph is not None:
            from core.graph_ingestion import safe_add_edge, safe_add_node
            from core.knowledge_facts import make_provenance

            node_map: Dict[str, str] = {}
            for c in concepts:
                if self._acquisition is not None:
                    nid = self._acquisition.ingest_node(
                        label=c.label,
                        node_type="concept",
                        confidence=c.confidence,
                        source="concept_learning_engine",
                        description=f"Concept: {c.label}",
                        properties={
                            "domain": c.properties.get("domain", "general"),
                            "stability": c.stability,
                            "experience_count": c.experience_count,
                        },
                    )
                else:
                    from core.knowledge_acquisition_engine import authorized_write

                    with authorized_write():
                        nid = safe_add_node(
                            knowledge_graph,
                            label=c.label,
                            embed_fn=self.embed_fn,
                            node_type="concept",
                            confidence=c.confidence,
                            source="concept_learning_engine",
                            description=f"Concept: {c.label}",
                            properties={
                                "domain": c.properties.get("domain", "general"),
                                "stability": c.stability,
                                "experience_count": c.experience_count,
                            },
                        )
                if nid is not None:
                    node_map[c.label.lower()] = nid
                    kg_nodes += 1
            for r in relations:
                subj = r.get("subject", "").strip()
                obj = r.get("object", "").strip()
                pred = r.get("predicate", "related")
                conf = r.get("confidence", 0.5)
                prov = make_provenance(
                    source="concept_learning_engine",
                    excerpt=r.get("evidence", r.get("source_sentence", ""))[:300],
                )
                if self._acquisition is not None:
                    eid = self._acquisition.ingest_edge(
                        subj, pred, obj,
                        confidence=conf,
                        source="concept_learning_engine",
                        evidence=[str(r.get("evidence", ""))[:300]] if r.get("evidence") else None,
                        provenance=prov,
                    )
                else:
                    from core.knowledge_acquisition_engine import authorized_write

                    with authorized_write():
                        eid = safe_add_edge(
                            knowledge_graph,
                            source_label=subj,
                            target_label=obj,
                            predicate=pred,
                            embed_fn=self.embed_fn,
                            confidence=conf,
                            source="concept_learning_engine",
                            evidence=[str(r.get("evidence", ""))[:300]] if r.get("evidence") else None,
                            provenance=prov,
                        )
                if eid is not None:
                    kg_edges += 1

        return onto_added, kg_nodes, kg_edges

    def _feed_to_emergence(
        self,
        concepts: List[FormedConcept],
        source_id: str,
    ) -> int:
        count = 0
        for c in concepts:
            cid = self.emergence.observe(
                embedding=c.embedding,
                source=source_id or c.id,
                context=c.label,
            )
            if cid:
                count += 1
        return count

    def _update_memory_state(
        self,
        memory: Any,
        concepts: List[FormedConcept],
        validation_results: Dict[str, ConceptValidationResult],
    ) -> None:
        try:
            if hasattr(memory, 'working_memory'):
                for c in concepts:
                    vr = validation_results.get(c.id)
                    confidence = vr.overall_confidence if vr else c.confidence
                    memory.working_memory.update(
                        f"concept:{c.label}",
                        {
                            "label": c.label,
                            "confidence": confidence,
                            "stability": c.stability,
                            "relations": len(c.relations),
                        },
                    )
        except Exception as e:
            log.debug("Memory update failed: %s", e)

    def _detect_entity_type(self, domain: str) -> str:
        dl = domain.lower().strip()
        if dl in ("person", "people", "persona", "nome"):
            return "person"
        if dl in ("company", "azienda", "organization", "organizzazione"):
            return "organization"
        if dl in ("location", "luogo", "place", "città", "paese"):
            return "location"
        if dl in ("product", "prodotto", "tool", "strumento"):
            return "product"
        if dl in ("event", "evento"):
            return "event"
        if dl in ("system", "sistema"):
            return "system"
        if dl in ("document", "documento"):
            return "document"
        if dl in ("data", "dato"):
            return "data"
        return "custom"

    def get_stats(self) -> Dict[str, Any]:
        return {
            "pipeline_runs": self._pipeline_count,
            "total_concepts_extracted": self._total_concepts_extracted,
            "total_relations_extracted": self._total_relations_extracted,
            "total_merges": self._total_merges,
            "concepts_in_formation": len(self.concept_formation.concepts) if self.concept_formation else 0,
            "clusters_in_emergence": len(self.emergence.clusters) if self.emergence else 0,
            "entities_in_ontology": len(self.ontology.entities) if hasattr(self.ontology, 'entities') else 0,
        }
