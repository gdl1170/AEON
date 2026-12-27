from __future__ import annotations

import logging
import time
from itertools import islice
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.concept_emergence_engine import ConceptEmergenceEngine
from core.concept_formation_engine import ConceptFormationEngine, FormedConcept
from core.concept_merger import ConceptMerger
from core.concept_validator import ConceptValidationResult, ConceptValidator
from core.grammar_engine import GrammarEngine
from core.ontology_engine import EntityType, OntologyEngine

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
            log.debug("Simple syntax parse failed: %s", e, exc_info=True)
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

        # A capital letter names something only away from the start of a
        # sentence: "Every", "Only", "Let" open a sentence and are capitalised
        # for that reason alone (measured 2026-11-07: dozens of such words were
        # promoted as concepts from uploaded files). A single capitalised word
        # is an entity when it also occurs mid-sentence; a phrase of several
        # capitalised words ("Impero Bizantino") is a name wherever it occurs.
        matches = list(re.finditer(
            r"\b[A-Z][a-zà-ú]+(?:\s+[A-Z][a-zà-ú]+)*\b", text
        ))
        mid_sentence: set = set()
        for m in matches:
            before = text[max(0, m.start() - 80):m.start()].rstrip()
            if before and before[-1] not in ".!?:;\n\"'«(#-*>":
                mid_sentence.add(m.group(0).lower())
        capitalized = [m.group(0) for m in matches]
        for phrase in capitalized:
            key = phrase.lower()
            if " " not in phrase and key not in mid_sentence:
                continue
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

        from core.knowledge_extraction import is_nonassertive_label

        raw_concepts: Dict[str, Dict[str, Any]] = {}

        for entity in entities:
            label = entity["text"]
            # A question is not a concept: the bigram miner below operates on
            # stored Q/A text and produced labels such as "What are" and
            # "How would" (report 2026-12-12). Rejected here at the producer,
            # before formation, so no question can enter the store or the KG.
            if is_nonassertive_label(label):
                continue
            key = label.lower()
            # Intrinsic linguistic signal of concept-hood, kept so the
            # promotion point can distinguish a named entity from a bare
            # token (see _feed_to_infrastructure semantic-integrity rule).
            kind = "entity" if entity.get("type") == "entity" else "token"
            if key not in raw_concepts:
                raw_concepts[key] = {
                    "label": label,
                    "confidence": entity["confidence"],
                    "frequency": 0,
                    "sentences": [],
                    "kind": kind,
                }
            elif kind == "entity":
                raw_concepts[key]["kind"] = "entity"
            raw_concepts[key]["frequency"] += 1

        bigrams = re.findall(r"\b([A-Za-zà-ú]+)\s+([A-Za-zà-ú]+)\b", text)
        for w1, w2 in bigrams:
            phrase = f"{w1} {w2}"
            key = phrase.lower()
            if len(w1) <= 2 or len(w2) <= 2:
                continue
            if is_nonassertive_label(phrase):
                continue
            if key not in raw_concepts:
                raw_concepts[key] = {
                    "label": phrase,
                    "confidence": 0.5,
                    "frequency": 1,
                    "sentences": [],
                    "kind": "phrase",
                }
            else:
                # A multi-word phrase is a stronger signal than a bare token.
                if raw_concepts[key].get("kind") == "token":
                    raw_concepts[key]["kind"] = "phrase"
                raw_concepts[key]["frequency"] += 1

        for info in raw_concepts.values():
            base = float(info["confidence"] or 0.5)
            # Confidenza ancorata al segnale linguistico intrinseco (0.7
            # named-entity capitalizzata, 0.5 token semplice) con bonus di
            # frequenza limitato e monotono. La vecchia formula pura
            # (min(0.95, 0.3 + 0.1*freq)) sovrascriveva quel segnale e
            # produceva una confidenza piatta e identica per ogni concetto
            # con la stessa frequenza, indipendentemente da tipo/pertinenza.
            info["confidence"] = max(
                base, min(0.95, base + 0.01 * (int(info["frequency"]) - 1))
            )

        concepts_list = sorted(
            raw_concepts.values(),
            key=lambda x: x["frequency"],
            reverse=True,
        )[:80]

        # Only for the concepts kept: on a book this was minutes of work, thrown away.
        lowered = [s.lower() for s in sentences]
        for info in concepts_list:
            label = info["label"].lower()
            hits = (s for s, low in zip(sentences, lowered) if label in low)
            info["sentences"] = list(islice(hits, 3))

        raw_relations = self._extract_relations_from_sentences(
            sentences, concepts_list
        )

        return concepts_list, raw_relations

    # Closed grammatical class of leading determiners/articles/prepositions.
    # Used ONLY to normalise the *boundary* of a captured span: a complement
    # that starts with "un"/"il"/"della" denotes the same concept as the bare
    # noun. This is grammatical boundary trimming, never a list of forbidden
    # concepts — no word is rejected because it belongs to this set.
    _LEADING_DETERMINERS: Tuple[str, ...] = (
        "l'", "un'",
        "il ", "lo ", "la ", "i ", "gli ", "le ",
        "un ", "uno ", "una ",
        "del ", "dello ", "della ", "dei ", "degli ", "delle ",
        "al ", "allo ", "alla ", "ai ", "agli ", "alle ",
        "dal ", "dallo ", "dalla ", "dai ", "dagli ", "dalle ",
        "nel ", "nello ", "nella ", "nei ", "negli ", "nelle ",
        "sul ", "sullo ", "sulla ", "sui ", "sugli ", "sulle ",
    )

    def _split_clauses(self, sentences: List[str]) -> List[str]:
        """Bound relation frames to a single clause.

        A ``.+?``/``.+`` capture over a whole sentence happily stitches
        unrelated clauses together (``"A è B, C è D"`` yields ``"A è B, C"``
        and ``"D"`` as a subject/object pair). Splitting on clause punctuation
        and coordinating/subordinating conjunctions first keeps every capture
        inside the clause where it actually occurs.
        """
        import re

        clauses: List[str] = []
        for sentence in sentences:
            for part in re.split(
                r"[,;:]+|\b(?:ma|però|oppure|mentre|perché|poiché|quindi|inoltre)\b",
                sentence,
                flags=re.IGNORECASE,
            ):
                part = part.strip()
                if len(part) > 5:
                    clauses.append(part)
        return clauses

    @classmethod
    def _normalize_span(cls, span: str) -> str:
        """Trim punctuation and a leading determiner from a captured span.

        Only the *boundary* is normalised; the words themselves are never
        filtered. An empty result means the frame captured no noun at all.
        """
        import re

        span = re.sub(r"^[\s\W_]+|[\s\W_]+$", "", span or "")
        low = span.lower()
        for determiner in cls._LEADING_DETERMINERS:
            if low.startswith(determiner):
                span = span[len(determiner):].strip()
                break
        return span

    def _extract_relations_from_sentences(
        self,
        sentences: List[str],
        concepts: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        import re

        # Subject = minimal span left of the verbal marker; object = the FULL
        # complement right of it. The previous LAZY object capture took only
        # the first word after the marker, so
        # "Lucenta è un framework di orchestrazione distribuita" produced the
        # bare fragment "orchestrazione" as its object. Those fragments were
        # then the only "anchor" that authorised a lexeme to be promoted as
        # knowledge (see _feed_to_infrastructure), so a malformed relation
        # silently turned a fragment into a concept.
        frames = [
            (r"\b(.+?)\s+(?:è|sono|siamo|e\s+un|e\s+una)\s+(.+)", "is_a"),
            (r"\b(.+?)\s+(?:ha|hanno|possiede|contiene)\s+(.+)", "has"),
            (r"\b(.+?)\s+(?:usa|utilizza|impiega)\s+(.+)", "uses"),
            (r"\b(.+?)\s+(?:produce|genera|crea)\s+(.+)", "produces"),
            (r"\b(.+?)\s+(?:causa|provoca|porta\s+a)\s+(.+)", "causes"),
            (r"\b(.+?)\s+(?:trasforma|converte|modifica)\s+(.+)", "transforms"),
            (r"\b(.+?)\s+(?:fa\s+parte\s+di|appartiene\s+a)\s+(.+)", "part_of"),
            (r"\b(.+?)\s+(?:dipende\s+da)\s+(.+)", "depends_on"),
            (r"\b(.+?)\s+(?:è\s+composto\s+da|consiste\s+in)\s+(.+)", "composed_of"),
            (r"\b(.+?)\s+(?:lavora|opera|agisce)\s+(?:come|in|su)\s+(.+)", "associated_with"),
        ]

        from core.knowledge_extraction import _FRAME_NEGATION, _frame_ready_text

        # Same assertion contract as the canonical producer: a question, a
        # conditional, reported speech or a hedged claim states nothing, so it
        # yields no relation ("Il Quorbit non è scritto in Java" must not make
        # Java a fact about Quorbit).
        assertive = [s for s in sentences if _frame_ready_text(s)]

        relations: List[Dict[str, Any]] = []
        for clause in self._split_clauses(assertive):
            for pattern, predicate in frames:
                for m in re.finditer(pattern, clause, re.IGNORECASE):
                    # A negation before the object governs the predicate.
                    if _FRAME_NEGATION.search(clause[: m.start(2)]):
                        continue
                    subj = self._normalize_span(m.group(1))
                    obj = self._normalize_span(m.group(2))
                    # A frame whose endpoints do not both survive
                    # normalisation captured no concept on one side: it is a
                    # malformed parse, not a fact. It is discarded — and with
                    # it its anchoring power — instead of becoming a fact.
                    if len(subj) > 2 and len(obj) > 2:
                        relations.append({
                            "subject": subj,
                            "predicate": predicate,
                            "object": obj,
                            "confidence": 0.6,
                            "source_sentence": clause,
                        })

        # The former `verb_pattern` frame is intentionally gone: it emitted
        # ``verb.upper()`` (an arbitrary captured span such as "UN FRAMEWORK")
        # as the predicate AND took a ``.+?`` fragment after a preposition as
        # the object. Its predicate is never a canonical relation type, so the
        # validator rejected every edge it produced; its only durable effect
        # was to create fragment endpoints that safe_add_edge then turned into
        # knowledge-graph nodes. Removing it loses no valid relation.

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
                if rc.get("kind") == "entity":
                    label_to_concept[key].properties["extraction_kind"] = "entity"
                elif "extraction_kind" not in label_to_concept[key].properties:
                    label_to_concept[key].properties["extraction_kind"] = rc.get("kind", "token")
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
                    cc = self.concept_formation.concepts[cid]
                    if rc.get("kind") == "entity":
                        cc.properties["extraction_kind"] = "entity"
                    elif "extraction_kind" not in cc.properties:
                        cc.properties["extraction_kind"] = rc.get("kind", "token")
                    formed.append(cc)
                    label_to_concept[key] = cc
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
                    "extraction_kind": rc.get("kind", "token"),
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
            # Semantic-integrity gate (EPIC G.1 §4, closed). Promotion of a
            # newly extracted unit into the knowledge graph requires a
            # POSITIVE concept signal:
            #   * a named entity carries its own signal (a capitalised name is
            #     identifiable on its own);
            #   * any other unit is promoted ONLY when the extraction
            #     relationally anchored it, i.e. it is the subject or object
            #     of a real relation. The anchors now come from
            #     _extract_relations_from_sentences, whose endpoints are
            #     clause-bounded, complete and boundary-normalised — so an
            #     anchor is a genuine relation endpoint, not a lexeme that
            #     merely sat next to a copula.
            # "It cleared the extractor's confidence floor" and "its words
            # co-occur" are not concepthood: an unanchored unit stays a formed
            # concept (candidate) in the concept-formation store. Nothing is
            # deleted and no existing node is reclassified — the gate decides
            # only *new* promotion.
            anchored_labels = set()
            for r in relations or []:
                for _k in ("subject", "object"):
                    _lab = str(r.get(_k, "") or "").strip().lower()
                    if _lab:
                        anchored_labels.add(_lab)

            def _promotable(concept) -> bool:
                kind = (concept.properties or {}).get("extraction_kind")
                if kind == "entity":
                    return True
                if kind in ("token", "phrase"):
                    # A bare lexeme or an unanchored n-gram is not
                    # identifiable on its own: it is promoted only when a real
                    # relation anchors it (subject or object of a frame).
                    # _form_concepts stamps this kind on every unit it forms,
                    # so a `token`/`phrase` here is a real classification, not
                    # a default.
                    return concept.label.strip().lower() in anchored_labels
                # Unknown kind: never filtered (EPIC G.1 §3, fail-open
                # conservative). Every unit the extractor forms carries an
                # explicit kind, so this branch only concerns a unit the
                # extractor did not classify — which must not be dropped.
                return True

            skipped_unanchored = 0
            pending_endpoints: Dict[str, str] = {}
            for c in concepts:
                if not _promotable(c):
                    skipped_unanchored += 1
                    continue
                if self._acquisition is not None:
                    # Evidence contract (gap D5, closed): a concept is not
                    # written as a node on its own. It is vouched for this pass
                    # and becomes knowledge only as an endpoint of a relation
                    # that the acquisition engine validates and consolidates;
                    # otherwise it stays a formed concept (memory), not KG.
                    if self._endpoint_is_vouched(c.label, {}, knowledge_graph):
                        node_map[c.label.lower()] = c.label
                    else:
                        pending_endpoints[c.label.lower()] = c.label
                    continue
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
            if skipped_unanchored:
                log.info(
                    "concept_learning: %d bare-token concept(s) kept as candidates "
                    "(no relational anchor), not promoted to the KG",
                    skipped_unanchored,
                )
            # A relation may only be materialised when BOTH of its endpoints
            # denote knowledge the engine can vouch for: a concept promoted in
            # this pass, or a node already present in the graph (acquired by
            # the ordinary validated pipeline). A regex boundary is not a
            # concept. `safe_add_edge` auto-creates a missing endpoint, so
            # materialising a relation whose subject/object exists only as a
            # captured span would mint that span as a knowledge-graph node —
            # a second acquisition path that bypasses the acquisition
            # contract. Such a relation is dropped, not repaired.
            skipped_unvouched = 0
            skipped_no_evidence = 0
            for r in relations:
                subj = r.get("subject", "").strip()
                obj = r.get("object", "").strip()
                pred = r.get("predicate", "related")
                conf = r.get("confidence", 0.5)
                vouched = {**node_map, **pending_endpoints}
                if not (
                    self._endpoint_is_vouched(subj, vouched, knowledge_graph)
                    and self._endpoint_is_vouched(obj, vouched, knowledge_graph)
                ):
                    skipped_unvouched += 1
                    continue
                prov = make_provenance(
                    source="concept_learning_engine",
                    excerpt=r.get("evidence", r.get("source_sentence", ""))[:300],
                )
                if self._acquisition is not None:
                    # Same contract as the canonical producer: a relation needs
                    # an extracted sentence and passes the validation pipeline,
                    # which is the only path that consolidates an edge.
                    sentence = str(r.get("evidence") or r.get("source_sentence") or "")[:300]
                    if not sentence.strip():
                        skipped_no_evidence += 1
                        continue
                    candidate = self._acquisition.submit_candidate(
                        subj, pred, obj,
                        source="concept_learning_engine",
                        extraction_confidence=conf,
                        evidence=[sentence],
                        context=sentence,
                        provenance=[prov],
                    )
                    consolidated = candidate is not None and (
                        self._acquisition.validate_candidate(candidate.id) == "validated")
                    eid = candidate.id if consolidated else None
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
            # Nodes created by consolidation: the vouched concepts that now
            # exist in the graph (counted once, read-only lookup).
            for key, label in pending_endpoints.items():
                try:
                    if knowledge_graph.find_node(label) is not None:
                        node_map.setdefault(key, label)
                        kg_nodes += 1
                except Exception as exc:
                    log.debug("concept_learning: node lookup failed for %r: %s", label, exc)
            if skipped_no_evidence:
                log.info(
                    "concept_learning: %d relation(s) dropped — no extracted sentence",
                    skipped_no_evidence,
                )
            if skipped_unvouched:
                log.info(
                    "concept_learning: %d relation(s) dropped — an endpoint is "
                    "not a vouched concept (promoted here or already in the "
                    "graph), so materialising it would mint a fragment node",
                    skipped_unvouched,
                )

        return onto_added, kg_nodes, kg_edges

    def _endpoint_is_vouched(
        self, label: str, node_map: Dict[str, str], knowledge_graph: Any,
    ) -> bool:
        """True when a relation endpoint denotes knowledge the engine can vouch for.

        An endpoint is vouched when it is a concept promoted by this pass
        (``node_map``) or a node already present in the graph — i.e. something
        the ordinary, validated acquisition path already admitted.  A regex
        boundary is not a concept, and ``safe_add_edge`` creates a missing
        endpoint, so materialising a relation whose subject/object exists only
        as a captured span would mint that span as a knowledge-graph node: a
        second acquisition path bypassing the acquisition contract.

        Kept as a method (not a closure) so the contract is directly testable
        and so the pre-fix behaviour can be measured in an A/B harness without
        duplicating the whole writer.
        """
        key = (label or "").strip().lower()
        if not key:
            return False
        if key in node_map:
            return True
        if knowledge_graph is None:
            return False
        try:
            return knowledge_graph.find_node(label) is not None
        except Exception:
            return False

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
            log.debug("Memory update failed: %s", e, exc_info=True)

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
