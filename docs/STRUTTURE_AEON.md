# Catalogo delle strutture rappresentabili in AEON

Analisi esaustiva verificata sul codice (`backend/core`, `backend/models`). Ogni voce indica modulo sorgente e campi chiave.

## 1. Memoria semantica (core/evolutionary_memory.py)

| Struttura | Campi chiave | Ruolo |
|---|---|---|
| `KnowledgeItem` | id, content, embedding, confidence, access_count, source, verified, related_ids, status (`CONFIRMED/PROBABLE/UNCERTAIN/REJECTED`), error_history, evolution_history, version, knowledge_state, entity_type | **Unità atomica di conoscenza**: affermazione + embedding + confidenza + provenienza |
| `EphemeralMemory` | items, hypotheses, max_size=100 | Memoria di lavoro a breve termine (decadente) |
| `ConsolidatedMemory` | items dict, relations (coppie→forza), stable_knowledge, contradiction_hypotheses, VectorIndex | Memoria a lungo termine verificata, eviction MAX_ITEMS=1000 |
| `IdentityMemory` | identity_vector, principles, history, stable_strategies | Identità + principi dell'agente |
| `HistoricalMemory` | records, max_records | Log eventi (tipo, descrizione, modulo, impatto, snapshot) |
| `VectorIndex` / `EmbeddingCache` | n_dims, ids, matrix, norms / LRU text→embedding | Indice coseno + cache |

## 2. Concetti (tre sistemi paralleli)

| Struttura | File | Campi |
|---|---|---|
| `FormedConcept` | concept_formation_engine.py | id, label, embedding, properties, relations, origin_events, confidence, stability, age, language_labels, historical_versions, category_id, parent_concept_id, is_emergent, linguistic_name, decay_rate |
| `DetectedPattern` | pattern_detection.py | id, features, frequency, stability, avg_embedding, source_ids, first/last_seen, is_anomaly, anomaly_score |
| `DynamicConcept` | dynamic_concept_space.py | id, label, vector, abstraction_level, stability, age, usage_count, semantic_drift, relations, language_links, is_active |
| `DynamicRelation` | dynamic_concept_space.py | source/target_id, relation_type, weight, last_reinforced, evidence_count |
| `ConceptRecord` | cognitive/concept_abstraction.py | concept_id, name, definition, category, importance, confidence, source, relations, examples |
| `EmergentCluster` + `CategoryHierarchy` | concept_emergence_engine.py | centroid, members, stability / parent→child con forza |
| `ConceptNode` (3 varianti) | concept_space.py, concept_space_engine.py, models/language_models.py | vettore + relations + abstraction_level + language_symbols / reliability, experiences, relations per-tipo / internal_symbol |
| `Abstraction` | abstraction_engine.py | id, label, members, common_features, depth, parent_id, child_ids → **gerarchia di astrazione** |

## 3. Grafi di conoscenza

| Struttura | Campi |
|---|---|
| `GraphNode` / `GraphEdge` (enhanced_knowledge_graph.py) | node: id, label, node_type, embedding, description, confidence, source, properties, **examples, sources, consolidation_score, conversation_uses, verified, updated_at** / edge: source/target, relation_type, category, weight, confidence, **evidence: List[str]** |
| `RELATION_TAXONOMY` + `RelationCategory` | 19 relazioni tipizzate (is_a, part_of, causes, precedes, same_as, opposes, has_property, evidence_for…) con inversa/transitività/simmetria + 7 categorie (HIERARCHICAL/CAUSAL/TEMPORAL/MERONYMIC/ASSOCIATIVE/LOGICAL/EVIDENTIAL) |
| `OntologyNode` / `OntologyRelation` (ontology_engine.py) | nodo versionato (version, history, aliases) + relazione con evidence |
| `ConceptNode` / `Relation` (semantic_graph.py) | nodo con meaning, context, historical_trace + relazione pesata |
| `EntityType` / `ConceptType` / `RelationType` | enumerazioni ontologiche (PERSON/COMPANY/PRODUCT/…, RISK/STRATEGY/CAUSE/EFFECT/…, IS_A/PART_OF/…, 21 valori) |

## 4. Conoscenza procedurale (CAPABILITY)

| Struttura | Campi |
|---|---|
| `ProcedureStep` | id, description, order, preconditions, postconditions, expected_duration, dependencies, embedding |
| `Procedure` | id, name, description, category, steps, tags, confidence, success_rate, execution_count, avg_duration, version, source, metadata |
| `ExecutionRecord` | procedure_id, start/end_time, success, steps_completed, error, context |

## 5. Credenze e cambiamento (non-decadente!)

| Struttura | Campi |
|---|---|
| `BeliefRecord` | belief_id, content, kind (`OBSERVATION/CLAIM/HYPOTHESIS/INFERENCE/FACT/PREDICTION/CONFLICT`), status, confidence, provenance, source, rationale, evidence_sources, independent_sources, conflict_ids, version |
| `BeliefRevision` | previous_belief → new_belief, confidence_old/new, status_old/new, conflict_id, evidence, rationale, correct |
| `PredictionResult` / `PredictionError` | predizione + incertezza / magnitudine + sorpresa |

## 6. Dominio e composizione (modulo conoscenza)

| Struttura | Campi |
|---|---|
| `KnowledgeProfile` | name, definition, category, related_concepts, examples, sources (con tipo+confidenza), confidence, evolution, last_update, **level** (memoria→conoscenza→capacita), limits |
| `KnowledgeModule` / `KnowledgeArtifact` | titolo+contenuti+concetti+livello / kind (course/explanation/synthesis), domain, modules, sources, confidence |

## 7. Ragionamento

| Struttura | Campi |
|---|---|
| `Inference` (reasoning_engine.py) | id, conclusion, reasoning_type (8 tipi: DEDUTTIVO/INDUZIONE/ABDUZIONE/ANALOGIA/CAUSALE/TEMPORALE/…), premises, confidence, justification_level (SPECULATIVE→CERTAIN), source_ids, explanation |
| `ReasoningTrace` | id, query, inferences, final_conclusion, overall_confidence, duration, status |
| `CausalRelation` / `CausalGraph` / `CausalReasoningTrace` / `CausalExplanation` | causa→meccanismo→effetto; grafo con path/upstream/downstream; trace con verification (CONFIRMED/PLAUSIBLE/SPECULATIVE/CONTRADICTION/INSUFFICIENT); spiegazione con catena causale + conoscenza rigettata |
| `Hypothesis` (hypothesis_engine.py) | statement, confidence, certainty_level, chain_length, basis_nodes, chain_description |

## 8. Evidenze e sintesi (pipeline cognitiva)

| Struttura | Campi |
|---|---|
| `EvidenceNode` / `EvidenceEdge` / `EvidenceGraph` | nodo con source_type, relevance, weight, certainty_label, neuron_ids, concepts / edge con relation (SUPPORTS/CONTRADICTS/EXTENDS/REFINES/CONTEXTUALIZES) / grafo per-query |
| `Inference` / `Conflict` (inference_engine.py) | tipo+conclusione+confidenza+basis / claim_a vs claim_b con winner/loser/resolution |
| `PrimaryClaim` / `DerivedClaim` / `SynthesizedEvidence` | claim top per concetto / inferenze derivate / sintesi con knowledge_gaps |
| `FusedEvidence` / `FusedKnowledge` | evidenza deduplicata / conoscenza fusa multi-sorgente (source_diversity, fusion_quality) |
| `ConfidenceBreakdown` | 8 segnali (semantic_similarity, retrieval_quality, source_count, neuron_agreement, memory_strength, novelty, context_coverage, reasoning_depth) |
| `ConsensusResult` / `NeuronVote` | accordo tra neuroni, majority_specialization, minority_opinions, confidence_boost |
| `GateResult` | has_evidence, source_type (SELF/MEMORY/REASONING/HYBRID/NONE), confidence_ceiling, skip_external_memory |

## 9. Risposta composta

| Struttura | Campi |
|---|---|
| `CognitiveComposition` | response_type, summary, concepts_used, known_information, cognitive_links, reasoning_explanation, confidence_explanation, limitations, sources, related_questions, validation, raw_answer |
| `CognitiveSynthesis` | narrative, certainty_distribution, evidence_count, inference_depth, neuron_agreement, conflicts, knowledge_gaps, hypotheses, metacognitive, evolution_summary, structured_narrative |
| `NarrativeResult` | narrative, sections, certainty_distribution, has_conflicts, structured |
| `ExplanationMetadata` | 15 campi XAI (semantic_similarity, memory_coverage, neuron_agreement, knowledge_sources, latency…) |
| `MetacognitiveState` | quality_score (7 fattori), questions, missing_evidence, recommended_actions, confidence_delta |

## 10. Auto-conoscenza ed evoluzione

| Struttura | Campi |
|---|---|
| `SelfKnowledgeResponse` | answer, confidence, category (9 categorie SELF_*), memory_objects, validator_verdict, curiosity_questions, self_model_confidence, external_sources, reasoning_required |
| `MemoryObject` + 11 sottoclassi | RecentConcepts, RecentEpisodes, RecentKnowledge, RecentChanges, RecentHypotheses, RecentRelations, RecentBeliefs, RecentVocabulary, RecentExperiences, RecentNeuronChanges, MemorySummary — viste tipizzate su ogni store |
| `EvolutionTrace` (osservatorio) | event_type, source, concept, explanation, related_concepts, confidence, reasoning_path, **before_state, after_state**, timestamp, severity |
| `EvolutionEvent` (collettore) | component, event_type (32 valori), before/after_state, impact_score, parent_id — pub/sub con timeline |
| `KnowledgeVersion` / `EvolutionEvent` (knowledge_evolution.py) | snapshot versionato del grafo / decay-reinforce-correct per nodo |
| `AdaptationEvent` / `EvolutionaryLineage` / `FitnessScore` | before→new_state, reason, outcome / lineage con root_id, branched_from, fitness_history / metriche (USAGE/UTILITY/COHERENCE/CONFIDENCE/RECENCY/DIVERSITY) |

## 11. Simulazione e creatività

| Struttura | Campi |
|---|---|
| `SimulatedStep` / `SimulationResult` / `Counterfactual` | step con state_before/after, outcome atteso/reale / risultato con risks, accuracy, predicted_utility / antecedente→conseguente con plausibilità |
| `CreativeIdea` | description, creativity_type (5 tipi), novelty, utility, coherence, sources, elaboration; fitness=novelty*0.4+utility*0.3+coherence*0.3 |

## 12. Stato dell'agente

| Struttura | Campi |
|---|---|
| `SystemState` (master) | alive, neuron/connection_count, autonomy_phase/level, progression, self_state, goal_state, world_state, curiosity, motivation, cognitive_maturity, stability, coherence, knowledge_nodes, reality_state, neural_substrate |
| `CognitiveResponse` | envelope completo: executive_summary, confidence, knowledge_state, sources, evidence_details, reasoning_steps, knowledge_used/produced, contradictions, cognitive_version |
| `TruthValue` | probability, evidence, confirmations, refutations + proprietà beta-distribution (alpha/beta/uncertainty/mode/mean) |
| `KnowledgeNode` | id, content, status, truth, time_data, sources, category, parent_id, children_ids → **albero di conoscenza con verità bayesiana** |
| `ExperienceObject` + `EpistemicMetadata` | episodio completo (raw_input, intent, mode, novelty, surprise, learning_value) + busta epistemica (source_type, epistemic_status, reliability, domain, contradictions, supporting_evidence) |
| `Goal` / `UserState` / `UserInterest` | 15 campi (priority, status, progress, confidence, deadline, dependencies, subgoals) / profilo utente persistente / interessi con decay |

## 13. Linguaggio

| Struttura | Campi |
|---|---|
| `LanguageToken` / `LanguageConcept` / `LanguageAcquisitionState` / `GrammarRule` / `GrammarProduction` / `MultilingualMapping` / `SemanticEvolutionTrace` | token appreso completo (pos, lemma, meaning_vector, grammar_properties, translation) / concetto con concept_vector / stato acquisizione (dictionary_size, active_languages=["it","en"], grammar_evolution_count) / regole / produzioni / mappature bilingue / tracce di evoluzione semantica |

## 14. Neurale

| Struttura | Campi |
|---|---|
| `Neuron` | internal_state, connections, specialization, plasticity, energy_state, sleep_mode, internal_goal, local_memory, cognitive_state **S_i=(A,U,R,E,C,P,M)** — micro-unità autonoma |
| `Connection` / `SynapticTrace` / `LocalMemory` | peso con strength/reliability/utilization/plasticity / traccia sinaptica / memoria locale per neurone |

## 15. Intent e query

| Struttura | Campi |
|---|---|
| `IntentType` (12) | KNOWLEDGE, REASONING, CREATIVITY, LANGUAGE, IDENTITY, AUTONOMY, STABILITY, PLANNING, REFLECTION, EXPLORATION, SOCIAL, GENERAL |
| `IntentResult` / `NormalizedQuery` / `SemanticQueryPlan` | intent+domain+entities+sub_intents / query lemmatizzata / piano di esecuzione (target_knowledge, complexity, priority) |
| `KnowledgeIntentCategory` (4) | EVOLUTION_QUERY, DOMAIN_QUERY, CREATION_QUERY, EXPLANATION_QUERY |

## 16. API (`AskResponse` — modello completo)

answer, confidence, doubt, learning_event, verdict, num_neurons_activated, structured_answer, evaluator_output, autonomy, progression, exploration_level, question_type, reasoning_conclusion, simulation_outcome, curiosity_questions, language_analysis, cre_response_id, intent, complexity, knowledge_status, entities, related_concepts, reasoning_status, response_mode (+spiegazione), self_model_confidence, knowledge_confidence, external_sources, reasoning_required, self_reflection, consensus, fused_knowledge, explanation, confidence_breakdown, cognitive_synthesis, transparency, composition, **domain_knowledge, knowledge_artifact, domain_validation, domain_evolution, knowledge_level** (modulo conoscenza)

## 17. Esperienze (tre livelli)

| Struttura | File | Campi |
|---|---|---|
| `Experience` | models/state.py:334 | event, context, decision, result, evaluation (0-1), experience_id — **unità episodica decisionale** |
| `ExperienceObject` + `EpistemicMetadata` | experience_object.py | episodio completo (raw_input, intent, mode, novelty, surprise, learning_value) + busta epistemica |
| `ExperienceEngine` | experience_engine.py:13 | store di max 500 esperienze con retrieval per overlap di parole × evaluation, valutazione decisioni storiche, ring-buffer |
| `ExperienceReplay` | experience_replay.py | replay di esperienze per rinforzo |

## 18. Etica

| Struttura | Campi |
|---|---|
| `EthicalVerdict` (Enum) + `EthicalAssessment` | APPROVED/REVIEW/REJECTED; verdict, principle_violations, warnings, nudges, confidence, details |
| `ReviewCase` | case_id, description, context, confidence, reviewed, resolution, reviewer_notes |
| `EthicalRouter` / `EthicsReviewBoard` / `ethical_nudge.py` | instradamento con principi + board di revisione asincrona + nudges |

## 19. Attenzione e curiosità

| Struttura | Campi |
|---|---|
| `AttentionMode` (BOTTOM_UP/TOP_DOWN/EXPLORATORY/EXPLOITATIVE) + `SalienceLevel` (CRITICAL→IGNORE) | enumerazioni |
| `Focus` | id, target_type/id/label, salience (0-1), level, mode, source, duration, attention_count, context, **decay_rate (decadimento esponenziale)** |
| `SalienceSignal` | source, target_type/id/label, strength, context |
| `CuriosityEngine` | curiosity_score, internal_questions, knowledge_gaps, cognitive_experiments, **`estimate_information_gain`** (proxy: error 0.5 + uncertainty 0.3 + novelty 0.2 − cost 0.25, clip 0-1), `_info_value_metrics` (uncertainty/gap_size/coverage/contradiction) |

## 20. Riflessione

| Struttura | Campi |
|---|---|
| `ReflectionEngine` (reflection_engine.py) | ritorna **dict** (non dataclass): question_understood, knowledge_sufficient, contradictions, confidence, answer_allowed, ready_to_answer, warnings, missing_information, source_check, validation_check, conflict_check, sufficiency_check, assumptions, knowledge_state — layer pre-risposta |
| `ReflectionModule` (reflection_module.py) | reflection_history (max 100→50), cycle_count, insights; ciclo: `_analyze_errors` (trend/avg/volatility) → `_analyze_knowledge` → `_analyze_strategies` → `_identify_improvements` |

## 21. Governo, osservazione e runtime

| Struttura | File | Campi |
|---|---|---|
| `ChangeProposal` + `ChangeStatus` | evolution_controller.py:20 | module, current/proposed_value, rationale, risk_score, estimated_benefit, **simulation_result, applied_at, reverted_at, reversion_snapshot** — auto-evoluzione con rollback |
| `ComponentTrajectory` / `StateSnapshot` / `HealthIndicator` | observatory.py:19/93 | serie temporale di stati per componente + snapshot con component_states + indicatori di salute |
| `InternalThought` | internal_language.py:11 | content, category, confidence, timestamp — linguaggio interno |
| `LanguageState` / `SemanticLanguageState` | language_cognition.py:19 / semantic_language_engine.py:17 | livelli fonologia/morfologia/sintassi/semantica / conteggi concetti+evoluzione tracce+comprehension |
| `RuntimeProfile` | adaptive/profiles.py:31 | cpu_class, embedding_mode/dim, memory_mode, reasoning_level, retrieval_engine, thread_pool_size, module_gating, disabled_modules — profili di runtime adattivi |
| `CognitiveProcessingResult` | cognitive_orchestrator_v2.py:18 | answer, confidence, doubt, activated_concepts, cognitive_process, knowledge_state, reasoning_trace, simulation_trace, sources, premises, inference_steps |

## 22. Semantic Learning Layer (apprendimento dal testo al grafo)

| Struttura | File | Campi |
|---|---|---|
| `ExtractedConcept` | semantic_learning_layer.py | label, category, definition, properties, confidence, source |
| `ExtractedRelation` | semantic_learning_layer.py | source, relation_type (is_a/supports/has/contains/improves/enables, pattern IT+EN), target, confidence |
| `SemanticExtraction` | semantic_learning_layer.py | concepts, relations, entities, categories, properties, examples, code_snippets (fence+linee `def/class/import/…`), definitions, procedures, reasonings |
| `SemanticLearningLayer` | semantic_learning_layer.py | `extract(text, source)` → estrazione; `learn(text, source, node_type)` → validazione + upsert nel `EnhancedKnowledgeGraph` (report created/updated/rejected/relations + mark_dirty knowledge_graph); `import_profile(domain, profile)` → promozione di un `KnowledgeProfile` esistente (niente invenzione) |
| `ConceptValidationLayer` | concept_validation_layer.py | min_score=0.55; 5 criteri (stabilità, indipendenza, riuso, relazioni possibili, utilità); **stabilità < 0.4 = veto**; token lista stopwords (verbi, articoli, web…) + sostantivi generici |
| `MemoryTier` (Enum) + `KnowledgeConsolidationSystem` | knowledge_consolidation.py | candidate/short_term/long_term; soglie 0.5/0.8; `score = 0.75·conf + 0.05·sources/3 + 0.05·uses/10 + 0.10·connections/5 + 0.10·verified + 0.05`; `update_node/boost/tier_stats/summary` |
| `SelfMemoryView` | semantic_memory.py | ~20 campi: name, category, definition, tier, consolidation, connections, uses, verified, relations, examples, code_examples, documents, conversations, experiences, reasonings, procedures, first_learned, last_updated, exists |
| `SemanticMemorySystem` | semantic_memory.py | `get(name)` → SelfMemoryView; `search(query)`; `separation_report()` → {episodic, semantic, document, tiers} |

Endpoint: `GET /api/v1/knowledge/concepts[?q=]`, `GET /api/v1/knowledge/concepts/{name}` (404 "Non ho ancora appreso…"), `POST /api/v1/knowledge/learn` (text/source), `GET /api/v1/knowledge/consolidation`.

Flusso: upload file → `FileParser.save_and_parse` → hook `_run_semantic_learning` → `learn()` → estrazione → `ConceptValidationLayer` (gate) → upsert `GraphNode` (con sources/consolidation_score) → edge tipizzati → `KnowledgeConsolidationSystem.update_node` (tier). La risposta `domain_knowledge` del router arricchisce il result con `self_memory` (view) e `graph_knowledge` (bool); per domini ignoti risponde "Non ho ancora appreso conoscenze su {domain}." senza inventare.

## Osservazioni architetturali

1. **Due sistemi di credenze paralleli**: `EvolutionaryMemory` (decadente, similarità) vs `MemoryOfChange` (auditabile, mai decadente, con `BeliefRevision`)
2. **Due grafi tipizzati**: `EnhancedKnowledgeGraph` (con taxonomy relazionale) vs `OntologyEngine` (versionato) + legacy dict-based
3. **Tre rappresentazioni di concetto**: `FormedConcept` (pattern-driven), `DynamicConcept` (drift/merge/decay), `ConceptRecord` (pipeline documenti, scala TOKEN→TERM→CONCEPT→KNOWLEDGE)
4. **Strutture duplicate per design**: 2× `EvolutionEvent`, 2× `AbstractionLevel`, 2× `SimulationResult` (ricco vs legacy 6 campi)
5. **Pipeline non generativa**: EvidenceGraph→Inference→Synthesis→Narrative→Composition, tutto deterministico con provenance
6. **Knowledge Graph come memoria primaria**: `SemanticLearningLayer` (testo → concetti/relazioni validati) + `KnowledgeConsolidationSystem` (tier candidato→breve→lungo termine) + `SemanticMemorySystem` (vista per concetto); persistiti in `state.json` via `_kg_to_dict`/`load_state` e ripristinati all'avvio del server (`gs.restore()` in `main.py`)

**Conteggio**: ~90 strutture tipizzate + ~15 Enum, in 22 categorie.

---

# Appendice: ciclo di vita di `KnowledgeItem`

Tracciato dal codice (`core/evolutionary_memory.py`, `core/memory_of_change.py`, `core/cognitive_memory_controller.py`).

## Fase 1 — Nascita (osservazione) — `store_experience` (evolutionary_memory.py:512)

```
input (domanda, risposta, confidence, error)
  │  filtri d'ingresso:
  │    _is_binary(content)      → scartato        (linea 514)
  │    _is_uninformative(answer) → scartato       (linea 516)
  │    _is_duplicate(embedding, 0.92) → scartato  (linea 518)
  ▼
KnowledgeItem(id="exp_{ts}", content="Q: … A: …", embedding=query,
              confidence, access_count=1, source="experience",
              verified=(error < 0.2), status=UNCERTAIN,
              knowledge_state="observation")
  ├─ error < 0.3 → consolidated.add() direttamente        (linea 532)
  └─ altrimenti  → ephemeral.add()                        (linea 534)
  ├─ HistoricalMemory.record("experience" | "learning_opportunity")
  └─ se intention=="information" e confidence>0.6:
       KnowledgeGraph.add_concept(...) + relazioni "related" coi top-3 del VectorIndex
```

Variante `store_experience_raw` (linea 506): se `verified` o `confidence >= 0.7` il tentativo va **subito** in consolidated.

## Fase 2 — Vita effimera (decadenza e dimenticanza)

| Meccanismo | Dettaglio |
|---|---|
| `EphemeralMemory.add` (linea 130) | max 100; overflow → **keep 50 migliori per `confidence * access_count`** (heap nlargest) — dimenticanza selettiva |
| `add_hypothesis` (linea 138) | ipotesi con `confidence ~ U(0.1, 0.3)`, `source="hypothesis"`, vive in `ephemeral.hypotheses` |
| Retrieval (linea 566) | items + hypotheses cercati insieme, cache MD5 dell'embedding |
| `CognitiveMemoryController.decay_step` (:724) | transizioni di stato guidate da tempo da ultimo accesso, decay e importanza; `decay_to_latent_threshold = 0.3`, `decay_rate = 0.01` |

## Fase 3 — Consolidazione (promozione)

| Percorso | Condizione | Esito |
|---|---|---|
| `promote_to_consolidated` (linea 590) | chiamata esplicita | spostamento ephemeral → consolidated |
| `consolidate` (linea 240) | `score = conf*0.4 + freq*0.2 + imp*0.2 + hist*0.2` | > 0.6 → `verified=True` (se non `external_claim`) + add; > 0.8 → anche in `stable_knowledge` |
| `advanced_consolidation` (linea 253) | `total = conf*0.3 + freq*0.25 + imp*0.25 + hist*0.2` | 4 stadi: `ephemeral` (<0.4) → `consolidated_weak` (>0.4) → `consolidated` (>0.6, verified) → `stable_knowledge` (>0.8) |

`ConsolidatedMemory`: MAX_ITEMS=1000; eviction per `confidence*access_count` con `creation_time` come tiebreaker (linea 187).

`semantic_consolidation` (linea 597): clusterizzazione a similarità > 0.7 → categorie con `cat_id` e centroid nel KnowledgeGraph + relazioni `member_of`; relazioni `temporally_related` per item creati entro 300s con similarità > 0.5.

`record_contradiction` (linea 282): coppie conflittuali in `contradiction_hypotheses` (cap 200→100) per revisione successiva.

## Fase 4 — Revisione come credenza (MemoryOfChange, mai decadente)

| Step | Funzione | Dettaglio |
|---|---|---|
| Creazione/merge | `get_or_create_belief` (:58) | dedup su contenuto normalizzato; merge evidence; se conflitto: `status=conflict`, `confidence=min(b, conf*0.6)`; senza: `confidence=max(b, conf)` |
| Escalation a fatto | `_maybe_escalate` (:121) | `independent_sources >= FACT_MIN_INDEPENDENT_SOURCES` → `kind=FACT`, `status="validated"` |
| Valutazione evidenza | `evaluate_evidence` (:151) | `score = 0.25*new_conf + 0.25*source_quality + 0.15*independent + 0.15*temporal_valid + 0.10*direct − 0.10*old_conf`; revisione se ≥ 0.5 |
| Revisione v1→v2 | `maybe_revise` (:161) | `confidence = min(belief, 0.4)`, `status=conflict`, `version += 1`, `BeliefRevision` registrata con `evidence_score` nel rationale |
| Feedback | `mark_revision_correct` (:201) | metrica di accuratezza delle revisioni (`_correct/_total`) |

**Design**: la MemoryOfChange non è soggetta a decay — le credenze restano auditabili; il cap `MAX_BELIEFS` evicta solo la credenza più vecchia (per `updated_at`) quando si supera il limite, senza mai indebolire le altre.

## Mappa riassuntiva

```
osservazione (ephemeral, UNCERTAIN)
  │  retrival ripetuto / error < 0.3 / promote_to_consolidated
  ▼
consolidated (PROBABLE, verified)
  │  consolidate score > 0.8 / advanced_consolidation > 0.8
  ▼
stable_knowledge (CONFIRMED)
  │  contraddizione → record_contradiction
  ▼
belief (MemoryOfChange: uncertain → conflict → validated/FACT)
  │  evidenza contraria con score ≥ 0.5
  ▼
revisione (BeliefRevision: v1 → v2, version++, confidence ≤ 0.4)
```

## Diagramma mermaid

```mermaid
stateDiagram-v2
    direction TB

    [*] --> Osservazione: store_experience

    state Osservazione {
        [*] --> Filtri: input (Q, A, confidence, error)
        Filtri --> Scartato: binario / non informativo / duplicato (sim ≥ 0.92)
        Filtri --> Ephemeral: error ≥ 0.3
        Filtri --> Consolidated: error < 0.3
        Ephemeral --> KnowledgeGraph: intention=information e conf > 0.6\n(add_concept + relazioni)
    }

    state Ephemeral {
        [*] --> Attivo: UNCERTAIN\nknowledge_state="observation"
        Attivo --> Ipotesi: add_hypothesis (conf ~ U(0.1,0.3))
        Attivo --> Dimenticata: overflow: keep 50 migliori\nper confidence × access_count
        Attivo --> Latente: decay_step: tempo da ultimo accesso,\ndecay_rate=0.01, soglia 0.3
    }

    state Consolidated {
        [*] --> Consolidata: promote_to_consolidated\n(esplicito)
        Consolidata --> Consolidata: consolidate: score>0.6 → verified\n(conf·0.4+freq·0.2+imp·0.2+hist·0.2)
        Consolidata --> StableKnowledge: score > 0.8\n(consolidate / advanced_consolidation)
        Consolidata --> Contraddizione: record_contradiction\n(contradiction_hypotheses)
    }

    state StableKnowledge {
        [*] --> Confermata: CONFIRMED\nadvanced_consolidation > 0.8
    }

    state Belief {
        [*] --> Uncertain: get_or_create_belief\n(kind CLAIM, conf eredita)
        Uncertain --> Conflict: evidenza contraria\n(conf = min(b, conf·0.6))
        Uncertain --> Validated: _maybe_escalate:\n≥ FACT_MIN_INDEPENDENT_SOURCES\n→ FACT
    }

    state Revisione {
        [*] --> V2: maybe_revise:\nscore ≥ 0.5 → conf ≤ 0.4,\nstatus=conflict, version++
        V2 --> V3: nuova evidenza (revisioni ripetute)
    }

    Scartato --> [*]
    Dimenticata --> [*]
    Latente --> [*]
    Contraddizione --> Belief: ri-lettura come credenza
    Validated --> [*]: FACT stabile
    V3 --> [*]
```
