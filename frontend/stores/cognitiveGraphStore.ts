import { create } from "zustand";
import { api } from "../lib/api";

export type NodeType =
  | "SOURCE"
  | "CHUNK"
  | "CANDIDATE"
  | "CONCEPT"
  | "RELATION"
  | "INFERENCE";

export interface GraphNode {
  id: string;
  type: NodeType;
  label: string;
  sourceId: string;
  entityId: string;
  lifecycleState: string;
  confidence: number;
  timestamp: number;
  provenance: unknown;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  weight: number;
  confidence: number;
  timestamp: number;
  provenance: unknown;
}

// The browser lays out every node it receives: the whole graph (12,000 nodes,
// 10 MB) froze the page. The server sends the most recent ones and the totals.
const MAX_GRAPH_NODES = 300;

export interface GraphSummary {
  node_count: number;
  edge_count: number;
  by_type?: Record<string, number>;
  by_lifecycle?: Record<string, number>;
  [key: string]: unknown;
}

export interface LineageResult {
  found: boolean;
  entity_id?: string;
  path: { type: string; label: string; entity_id: string }[];
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
}

/** Real longitudinal SOURCE_STATE snapshot returned by
 * `/api/v1/source-evolution/sources/{id}/longitudinal`. */
export interface LongitudinalSnapshot {
  source_id: string;
  origin: string;
  source_type: string;
  content_hash: string;
  source_size: number;
  chunks: number;
  lifecycle: string;
  timestamp: number;
  acquisition_timestamp: number;
  units: Record<string, number>;
  extracted: number;
  candidate: number;
  validated: number;
  rejected: number;
  pending: number;
  conflicting: number;
  consolidated: number;
  unprocessed: number;
  candidates_total: number;
  concepts: number;
  relations: number;
  inferences: number;
  processing_coverage: number;
  knowledge_coverage: number;
  semantic_coverage: number;
  recovery_rate: number;
  knowledge_yield: number;
  reprocessing_count: number;
  processing_version: number;
  revisit_count: number;
  utilization: number;
  confidence: number;
  unresolved_units: number;
}

export interface LongitudinalMetrics {
  source_id: string;
  knowledge: number;
  concepts: number;
  relations: number;
  inferences: number;
  consolidated: number;
  unprocessed: number;
  coverage: number;
  utilization: number;
  reprocessing_count: number;
  KnowledgeGrowth: number;
  ConceptGrowth: number;
  RelationGrowth: number;
  InferenceGrowth: number;
  ConsolidationGrowth: number;
  CoverageGrowth: number;
  UnprocessedDelta: number;
  SourceUtilization: number;
  SourceCoverage: number;
}

export interface TimelineEvent {
  stage: string;
  label: string;
  event: string;
  timestamp: number;
  lifecycle?: string;
  units?: number;
  validated?: number;
  consolidated?: number;
  unresolved_units?: number;
  reason?: string;
  new_concepts?: number;
  new_knowledge?: number;
  delta?: number;
  inferences?: number;
  reprocessing_count?: number;
}

export interface LongitudinalData {
  source_id: string;
  snapshot: LongitudinalSnapshot;
  metrics: LongitudinalMetrics;
  timeline: { source_id: string; found: boolean; events: TimelineEvent[] };
}

export interface SourceSummaryLite {
  source_id: string;
  origin: string;
  source_type: string;
  lifecycle: string;
  processing_coverage: number;
  knowledge_coverage: number;
  total_units: number;
  unresolved_units: number;
  reprocess_count: number;
  utility: number;
}

/** Canonical event projected from the SSE stream (real backend events). */
export interface GraphEvent {
  id: string;
  event_type: string;
  timestamp: number;
  source_id: string;
  entity_id: string;
  entity_type: string;
  previous_state: string;
  new_state: string;
  confidence: number | null;
  provenance: unknown;
  extra: Record<string, unknown>;
}

/** A single step of the QUESTION → RETRIEVAL → CONCEPT → SOURCE →
 * REASONING → RESPONSE chain, derived from a real knowledge.used event. */
export interface ReusePathStep {
  step: string;
  label: string;
  detail: string;
}

export interface ReuseTickerEntry {
  event_id: string;
  concept_label: string;
  stage: string;
  query: string;
  timestamp: number;
}

export interface WhyChangedData {
  event_id: string;
  concept_label: string;
  trigger: { type: string; [k: string]: unknown };
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  effective: Record<string, unknown>;
}

/** A real cognitive adaptation from the cognitive_adaptation source:
 * learning_delta is the measured before/after change (None when no evidence,
 * i.e. REUSE ≠ LEARNING). */
export interface LearningEntry {
  event_id: string;
  concept_label: string;
  learning: string;
  learned: boolean;
  learning_delta: number | null;
  confidence_before: number | null;
  confidence_after: number | null;
  utility_before: number | null;
  utility_after: number | null;
  reuse_count: number;
  status: string;
  source_id: string;
  timestamp: number;
}

export interface AdaptationConceptView {
  concept: string;
  reuse_count: number;
  status: string;
  confidence: number;
  utility: number | null;
  retrieval_priority: number | null;
  revalidation_required: boolean;
  last_learning: number | null;
}

export interface AdaptationOverview {
  adapted_concepts: number;
  learned_concepts: number;
  negative_learning_concepts: number;
  learning_deltas: number;
  adaptation_events: number;
  concepts: AdaptationConceptView[];
}

export interface WhyAdaptationData {
  concept: string;
  learned: boolean;
  statement: string;
  reason?: string;
  trigger?: unknown;
  previous_confidence?: number | null;
  new_confidence?: number | null;
  previous_utility?: number | null;
  new_utility?: number | null;
  learning_delta?: number | null;
  reuse_count?: number;
  successful_uses?: number;
  failed_uses?: number;
  contradictions?: number;
  source?: string;
  evidence?: unknown[];
  affected_concepts?: string[];
  affected_relations?: string[];
  affected_neural_structures?: string[];
  [k: string]: unknown;
}

/** A real `behavior.changed` event: emitted by the backend ONLY when a
 * reasoning decision actually differed from the default because of learned
 * evidence — never automatically after knowledge.adapted. */
export interface BehaviorChangeEntry {
  event_id: string;
  concept: string;
  strategy: string;
  default_order: string[];
  chosen_order: string[];
  why: string;
  evidence: unknown[];
  timestamp: number;
}

export interface MetaDecision {
  event_id: string;
  timestamp: number;
  concept: string;
  mode: string;
  ch: number;
  components: Record<string, number>;
  dominant_driver: string;
  trigger: string;
  reason: string;
}

export interface BehaviorAdaptationOverview {
  engine: {
    behavior_changed_concepts: number;
    meta_decisions: number;
    levels: Record<number, string[]>;
    events: number;
  };
  policy: {
    contexts: string[];
    strategies: string[];
    decisions: number;
    events: number;
    policies: Record<string, unknown>;
  };
}

export interface WhatChangedData {
  concept: string;
  changed_dimensions: string[];
  dimensions: Record<string, unknown>;
  statement: string;
  why: Record<string, unknown>;
}

/** A real `evolution.*` event emitted by the EvolutionContinuityStore. LEVEL
 * is computed from longitudinal evidence only — never fabricated. */
export interface EvolutionEntry {
  event_id: string;
  event_type: string;
  concept: string;
  level: number;
  label: string;
  uses: number;
  successes: number;
  failures: number;
  success_rate: number | null;
  contexts_seen: number;
  sessions_seen: number;
  identity_delta: number;
  structural_delta: number;
  cause: string;
  timestamp: number;
}

export interface EvolutionMetrics {
  ER: number | null;
  LP: number | null;
  BG: number | null;
  SC: number;
  IC: number | null;
  concepts: number;
  consolidated: number;
  evolved: number;
  note: string;
}

export interface EvolutionOverview {
  levels: Record<number, string[]>;
  metrics: EvolutionMetrics;
  ledger_concepts: number;
  ledger_events: number;
  structural_changes: number;
  sessions_seen: Record<string, number>;
  reloaded_from_disk: boolean;
}

export interface EvolutionGateInfo {
  have: number | null;
  need?: number;
  ok: boolean;
}

export interface EvolutionGateEvidence {
  uses: EvolutionGateInfo;
  success_rate: EvolutionGateInfo;
  contexts_seen: EvolutionGateInfo;
  sessions_seen: EvolutionGateInfo;
  ok: boolean;
}

export interface EvolutionLevelView {
  concept: string;
  level: number;
  label: string;
  historical_level: number;
  active: boolean;
  evidence: Record<string, unknown>;
  structural_change: boolean;
  structural_persisted: boolean;
  identity_delta: number;
  identity_ok: boolean;
  gates: { consolidated?: { ok: boolean }; evolved?: { ok: boolean } };
  why_not: Record<string, string>;
}

export interface EvolutionLineageStep {
  step: string;
  detail: string;
}

export interface EvolutionLineage {
  concept: string;
  chain: EvolutionLineageStep[];
}

export interface WhyNotConsolidatedData {
  concept: string;
  consolidated: boolean;
  level: number;
  label: string;
  verdict: string;
  gate_evidence: EvolutionGateEvidence;
  required: Record<string, number>;
  reason: string;
}

/** A single gate of the verified self-correction verdict (real evidence
 * counters, never fabricated). */
export interface SelfCorrectionGateInfo {
  have: number | boolean;
  need?: number | boolean;
  ok: boolean;
}

/** The REAL gate keys emitted by the backend SelfCorrectionStore._status. */
export type SelfCorrectionGateKey =
  | "outcomes"
  | "learning_measured"
  | "behavior_change"
  | "improvement_measurable"
  | "negative_outcome"
  | "negative_learning"
  | "adaptation"
  | "outcome_after_behavior"
  | "repeated_improvement"
  | "latest_outcome_improves"
  | "repeated_across_sessions";

export type SelfCorrectionGates = Partial<
  Record<SelfCorrectionGateKey, SelfCorrectionGateInfo>
> & { ok?: boolean };

/** One real post-change outcome: measured AFTER the behavior modification
 * (timestamp > behavior_change_at). outcome_after null = NOT MEASURABLE. */
export interface PostChangeOutcome {
  event_id: string;
  timestamp: number;
  outcome_before: number | null;
  outcome_after: number | null;
  confidence?: number | null;
  source_id?: string;
  [k: string]: unknown;
}

/** The full real evidence dict returned by
 * /self-correction/correction/evidence/{concept} (baseline O₀, post-change
 * outcomes, per-session improvements and the negative gates). */
export interface SelfCorrectionConceptEvidence {
  concept: string;
  outcomes: number;
  outcome_events: PostChangeOutcome[];
  learning_delta: number | null;
  learned: boolean;
  learning_event_id: string;
  adaptation_before: number | null;
  adaptation_after: number | null;
  adapted: boolean;
  behavior_changed: boolean;
  behavior_event_id: string;
  behavior_change_at: number | null;
  behavior_change_count: number;
  strategy_before: string[];
  strategy_after: string[];
  improvement: number | null;
  contradicted: boolean;
  post_change_outcomes: PostChangeOutcome[];
  baseline_before_change: number | null;
  improvements_after: number[];
  latest_improves: boolean;
  repeated_improvement: boolean;
  negative_outcome: boolean;
  negative_learning: boolean;
}

/** WHY a concept IS or IS NOT SELF-CORRECTION VERIFIED — every gate with
 * real numbers, the missing gates listed explicitly. */
export interface SelfCorrectionWhyVerified {
  concept: string;
  correction_episode_id: string;
  status: string;
  verdict: string;
  attribution: string;
  reason: string;
  gates: SelfCorrectionGates;
  missing_gates: SelfCorrectionGateKey[];
  improvement_sessions: string[];
  episodes: number;
}

export interface SelfCorrectionProvenance {
  measure: string;
  source: string;
  concept: string;
  session_id: string;
  source_id: string;
  experience_id: string;
  learning_event_id: string;
  behavior_event_id: string;
  reuse_event_id: string;
}

/** A persisted, append-only O₀ → L → A → B → O₁ → O₂ correction episode.
 * Every value references the real runtime events by id; null values are
 * NOT MEASURABLE (never 0). correction_episode_id is stable per concept
 * across sessions. */
export interface SelfCorrectionEpisode {
  episode_id: string;
  event_id: string;
  event_type?: string;
  timestamp: number;
  concept: string;
  concept_label: string;
  correction_episode_id: string;
  session_id: string;
  session_before: string;
  session_after: string;
  source_id: string;
  experience_id: string;
  trigger: string;
  outcome_before: number | null;
  outcome_after: number | null;
  confidence_before: number | null;
  confidence_after: number | null;
  outcomes: number;
  learning_signal: number | null;
  learning_event_id: string;
  adaptation_before: number | null;
  adaptation_after: number | null;
  behavior_change: boolean;
  behavior_event_id: string;
  behavior_change_at: number | null;
  behavior_change_count: number;
  behavior_before: string[];
  behavior_after: string[];
  strategy_before: string[];
  strategy_after: string[];
  post_change_outcomes: number;
  baseline_before_change: number | null;
  improvements_after: number[];
  improvement: number | null;
  improvement_metric: string;
  improvement_measurable: boolean;
  counterfactual: string;
  status: string;
  verdict: string;
  attribution: string;
  gates?: SelfCorrectionGates;
  evidence: Record<string, unknown>;
  reason: string;
  provenance: Partial<SelfCorrectionProvenance>;
}

export interface SelfCorrectionState {
  concepts: string[];
  total_episodes: number;
  episodes: SelfCorrectionEpisode[];
  verified: number;
  candidates: number;
  pending: number;
  improvement_detected: number;
  learning_observed: number;
  insufficient: number;
  sessions_seen: Record<string, number>;
  correction_ids: Record<string, string>;
  reloaded_from_disk: boolean;
  saved_at: number;
}

export interface SelfCorrectionTimelineStep {
  step: string;
  detail: string;
  ok: boolean;
}

export interface SelfCorrectionTimeline {
  concept: string;
  episodes: number;
  correction_episode_id: string;
  steps: SelfCorrectionTimelineStep[];
  status: string;
  verdict: string;
  attribution: string;
}

export interface SelfCorrectionEvidence {
  episode: SelfCorrectionEpisode;
  evidence: Record<string, unknown>;
}

export interface SelfCorrectionMetrics {
  concepts: number;
  episodes: number;
  verified: number;
  verification_rate: number | null;
  mean_improvement: number | null;
  improvement_measurable: number;
  by_attribution: Record<string, number>;
  sessions_seen: Record<string, number>;
  note: string;
}

export interface SelfCorrectionWhy {
  episode_id: string;
  concept: string;
  status: string;
  verdict: string;
  attribution: string;
  attribution_reason: string;
  reason: string;
  previous_episode: SelfCorrectionEpisode | null;
  evidence: Record<string, unknown>;
}

/** Phase 4 — AUTONOMOUS LONGITUDINAL EVOLUTION (read-only, real evidence).
 * Verdict states: EVOLUTION VERIFIED / EVOLUTION NOT VERIFIED /
 * INSUFFICIENT LONGITUDINAL EVIDENCE. Every gate carries real numbers. */
export interface LongitudinalGate {
  ok: boolean;
  have?: number | string | boolean | null;
  need?: number | string;
  detail?: string;
  sessions_seen?: number;
  structural_persisted?: boolean;
  o1?: number | null;
  o2?: number | null;
  delta_o2_minus_o1?: number | null;
  level?: number;
  identity_delta?: number;
  o2_session?: string;
}

export interface LongitudinalVerdict {
  concept: string;
  verdict: string;
  all_gates_ok: boolean;
  negative: boolean;
  weakened: boolean;
  contradictions: number;
  level: number;
  sessions_seen: number;
  verified_episode_id: string;
  gates: Record<string, LongitudinalGate>;
}

export interface LongitudinalStep {
  step: string;
  session?: string;
  episode?: string;
  event_id?: string;
  detail?: string;
  outcome_before?: number | null;
  outcome_after?: number | null;
  attribution?: string;
  o1?: number | null;
  o2?: number | null;
  delta?: number | null;
  validated?: boolean;
  behavior_active?: boolean;
  o2_before?: number | null;
  o2_after?: number | null;
}

export interface LongitudinalData {
  concept: string;
  verdict: string;
  steps: LongitudinalStep[];
  gates: Record<string, LongitudinalGate>;
}

export interface FutureReuseData {
  concept: string;
  reused: boolean;
  measurable: boolean;
  reason?: string;
  o1_session?: string;
  o2_session?: string;
  o2_event_id?: string;
  o2_before?: number | null;
  o2_after?: number | null;
  behavior_active?: boolean;
  detail?: string;
}

export interface ValidationData {
  concept: string;
  validated: boolean;
  measurable: boolean;
  o1?: number | null;
  o2?: number | null;
  delta_o2_minus_o1?: number | null;
  tolerance?: number;
  reason?: string;
}

/** AUTONOMOUS COGNITIVE CONTINUITY — read-only projection of the backend
 * CognitiveContinuityStore. CONTINUITY is only claimed when ALL nine real
 * gates hold: experience, learning, behavior change, verified
 * self-correction, persistence, restart survival, autonomous reuse,
 * improved outcome, repeated outcome. Verdicts: AUTONOMOUS CONTINUITY
 * VERIFIED / NOT VERIFIED / PARTIAL. */
export type ContinuityGateKey =
  | "experience"
  | "learning"
  | "behavior_change"
  | "self_correction"
  | "persistence"
  | "restart_survival"
  | "autonomous_reuse"
  | "improved_outcome"
  | "repeated_outcome";

export interface ContinuityGateInfo {
  have: number | boolean;
  need: number | boolean;
  ok: boolean;
  evidence?: string;
}

export type ContinuityGates = Partial<
  Record<ContinuityGateKey, ContinuityGateInfo>
>;

export interface ContinuityVerdictResponse {
  concept: string;
  verdict: string;
  all_gates_ok: boolean;
  missing_gates: ContinuityGateKey[];
  reason: string;
  gates: ContinuityGates;
  sc_status: string;
  sc_verified: boolean;
}

export interface ContinuityObservation {
  observation_id: string;
  event_id: string;
  timestamp: number;
  concept: string;
  trigger: string;
  source_id: string;
  session_id: string;
  verdict: string;
  all_gates_ok: boolean;
  missing_gates: ContinuityGateKey[];
  sc_status: string;
  outcomes: number;
  learning_delta: number | null;
  behavior_changed: boolean;
  sessions_seen: number;
  improvements_after: number[];
  strategy_a_outcome: number | null;
  strategy_b_outcome: number | null;
  provenance: Record<string, unknown>;
}

export interface ContinuityState {
  concepts: string[];
  total_observations: number;
  verified: number;
  partial: number;
  not_verified: number;
  verdicts: { concept: string; verdict: string; missing_gates: ContinuityGateKey[]; sc_status: string }[];
  reloaded_from_disk: boolean;
  saved_at: number;
}

export interface ContinuityTimelineStep {
  step: string;
  detail: string;
  ok: boolean;
  status: string;
  observed: string | number | boolean | Record<string, unknown> | null;
  required: string;
  evidence: string;
  event_id: string;
  timestamp: string | number | null;
  provenance: string;
}

export interface ContinuityTimeline {
  concept: string;
  steps: ContinuityTimelineStep[];
  verdict: string;
  missing_gates: ContinuityGateKey[];
  correction_episode_id: string;
  sc_status: string;
}

export interface ContinuityOutcome {
  event_id: string;
  query_id: string;
  source_id: string;
  stage: string;
  before: number | null;
  after: number | null;
  delta: number | null;
  success: boolean;
  failure: boolean;
  timestamp: number | null;
}

export interface ContinuityOutcomes {
  concept: string;
  measured: number;
  outcomes: ContinuityOutcome[];
  strategy_a_outcome: number | null;
  strategy_b_outcome: number | null;
  counterfactual: string;
}

export interface ContinuityMetric {
  name: string;
  label: string;
  value: number | null;
  source: string;
  calculation: string;
  evidence: string;
  reason?: string;
}

export interface ContinuityMetrics {
  concepts: number;
  EC: ContinuityMetric;
  PS: ContinuityMetric;
  AR: ContinuityMetric;
  OI: ContinuityMetric;
  RS: ContinuityMetric;
  CC: ContinuityMetric;
  note: string;
}

/** One real continuity observation streamed over SSE. Every value is copied
 * from the backend event; null stays NOT MEASURABLE. */
export interface ContinuityTickerEntry {
  event_id: string;
  event_type: string;
  timestamp: number;
  concept: string;
  concept_label: string;
  trigger: string;
  verdict: string;
  missing_gates: ContinuityGateKey[];
  learning_delta: number | null;
  behavior_changed: boolean;
  improvements_after: number[];
  outcome_before: number | null;
  outcome_after: number | null;
}

/** A distinct CONTINUITY marker — appears ONLY on a real
 * `continuity.verified` backend event (never synthesized from weaker
 * events). */
export interface ContinuityMarker {
  event_id: string;
  event_type: string;
  timestamp: number;
  concept: string;
  concept_label: string;
  verdict: string;
  missing_gates: ContinuityGateKey[];
  learning_delta: number | null;
  behavior_changed: boolean;
  improvements_after: number[];
}

const NODE_TYPES: NodeType[] = ["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"];

const MAX_HISTORY = 80;

interface CognitiveGraphState {
  nodes: GraphNode[];
  edges: GraphEdge[];
  summary: GraphSummary | null;
  history: GraphEvent[];
  connected: boolean;
  live: boolean;
  activeTypes: Set<NodeType>;
  loading: boolean;
  error: string | null;
  lastUpdated: number | null;
  selectedNodeId: string | null;
  lineage: LineageResult | null;
  lineageLoading: boolean;
  sources: SourceSummaryLite[];
  selectedSourceId: string | null;
  longitudinal: LongitudinalData | null;
  sourceMode: boolean;
  longitudinalLoading: boolean;
  reusePath: ReusePathStep[] | null;
  reuseTicker: ReuseTickerEntry[];
  highlightedIds: string[];
  whyChanged: WhyChangedData | null;
  whyChangedLoading: boolean;
  learningTicker: LearningEntry[];
  learningOverview: AdaptationOverview | null;
  learningOverviewLoading: boolean;
  whyAdaptation: WhyAdaptationData | null;
  whyAdaptationLoading: boolean;
  behaviorTicker: BehaviorChangeEntry[];
  behaviorOverview: BehaviorAdaptationOverview | null;
  behaviorOverviewLoading: boolean;
  whatChanged: WhatChangedData | null;
  whatChangedLoading: boolean;
  behaviorLevels: Record<number, string[]> | null;
  behaviorLevelsLoading: boolean;
  evolutionTicker: EvolutionEntry[];
  evolutionMarkers: EvolutionEntry[];
  evolutionOverview: EvolutionOverview | null;
  evolutionOverviewLoading: boolean;
  evolutionLevelView: EvolutionLevelView | null;
  evolutionLevelViewLoading: boolean;
  evolutionLineage: EvolutionLineage | null;
  evolutionLineageLoading: boolean;
  whyNotConsolidated: WhyNotConsolidatedData | null;
  whyNotConsolidatedLoading: boolean;
  selfCorrectionOverview: SelfCorrectionState | null;
  selfCorrectionOverviewLoading: boolean;
  selfCorrectionTicker: SelfCorrectionEpisode[];
  selfCorrectionMarkers: SelfCorrectionEpisode[];
  selfCorrectionTimeline: SelfCorrectionTimeline | null;
  selfCorrectionTimelineLoading: boolean;
  selfCorrectionEvidence: SelfCorrectionEvidence | null;
  selfCorrectionEvidenceLoading: boolean;
  selfCorrectionEvidenceByConcept: SelfCorrectionConceptEvidence | null;
  selfCorrectionEvidenceByConceptLoading: boolean;
  selfCorrectionEpisodes: SelfCorrectionEpisode[];
  selfCorrectionEpisodesLoading: boolean;
  selfCorrectionWhyVerified: SelfCorrectionWhyVerified | null;
  selfCorrectionWhyVerifiedLoading: boolean;
  selfCorrectionMetrics: SelfCorrectionMetrics | null;
  selfCorrectionMetricsLoading: boolean;
  longitudinalVerdict: LongitudinalVerdict | null;
  longitudinalVerdictLoading: boolean;
  longitudinalChain: LongitudinalData | null;
  longitudinalChainLoading: boolean;
  futureReuse: FutureReuseData | null;
  futureReuseLoading: boolean;
  validation: ValidationData | null;
  validationLoading: boolean;
  continuityOverview: ContinuityState | null;
  continuityOverviewLoading: boolean;
  continuityVerdict: ContinuityVerdictResponse | null;
  continuityVerdictLoading: boolean;
  continuityWhy: ContinuityVerdictResponse | null;
  continuityWhyLoading: boolean;
  continuityTimeline: ContinuityTimeline | null;
  continuityTimelineLoading: boolean;
  continuityEvidence: Record<string, unknown> | null;
  continuityEvidenceLoading: boolean;
  continuityOutcomes: ContinuityOutcomes | null;
  continuityOutcomesLoading: boolean;
  continuityMetrics: ContinuityMetrics | null;
  continuityMetricsLoading: boolean;
  continuityTicker: ContinuityTickerEntry[];
  continuityMarkers: ContinuityMarker[];

  fetchState: (sourceId?: string) => Promise<void>;
  fetchLineage: (entityId: string) => Promise<void>;
  applyEvent: (ev: GraphEvent) => void;
  setLive: (live: boolean) => void;
  setConnected: (connected: boolean) => void;
  setActiveTypes: (types: Set<NodeType>) => void;
  toggleType: (type: NodeType) => void;
  selectNode: (id: string | null) => void;
  clearLineage: () => void;
  fetchSources: () => Promise<void>;
  setSelectedSource: (sourceId: string | null) => void;
  fetchLongitudinal: (sourceId: string) => Promise<void>;
  setSourceMode: (on: boolean) => void;
  fetchWhyChanged: (eventId: string) => Promise<void>;
  clearWhyChanged: () => void;
  clearReusePath: () => void;
  fetchAdaptationOverview: () => Promise<void>;
  fetchWhyAdaptation: (concept: string) => Promise<void>;
  clearWhyAdaptation: () => void;
  fetchBehaviorOverview: () => Promise<void>;
  fetchWhatChanged: (concept: string) => Promise<void>;
  fetchBehaviorLevels: () => Promise<void>;
  fetchEvolutionOverview: () => Promise<void>;
  fetchEvolutionLevelView: (concept: string) => Promise<void>;
  fetchEvolutionLineage: (concept: string) => Promise<void>;
  fetchWhyNotConsolidated: (concept: string) => Promise<void>;
  fetchSelfCorrectionOverview: () => Promise<void>;
  fetchSelfCorrectionTimeline: (concept: string) => Promise<void>;
  fetchSelfCorrectionEvidence: (episodeId: string) => Promise<void>;
  fetchSelfCorrectionEvidenceByConcept: (concept: string) => Promise<void>;
  fetchSelfCorrectionEpisodes: (concept: string) => Promise<void>;
  fetchWhySelfCorrectionVerified: (concept: string) => Promise<void>;
  fetchSelfCorrectionMetrics: () => Promise<void>;
  fetchLongitudinalVerdict: (concept: string) => Promise<void>;
  fetchLongitudinalChain: (concept: string) => Promise<void>;
  fetchFutureReuse: (concept: string) => Promise<void>;
  fetchValidation: (concept: string) => Promise<void>;
  fetchContinuityOverview: () => Promise<void>;
  fetchContinuityVerdict: (concept: string) => Promise<void>;
  fetchContinuityWhy: (concept: string) => Promise<void>;
  fetchContinuityTimeline: (concept: string) => Promise<void>;
  fetchContinuityEvidence: (concept: string) => Promise<void>;
  fetchContinuityOutcomes: (concept: string) => Promise<void>;
  fetchContinuityMetrics: () => Promise<void>;
  reset: () => Promise<void>;
}

function upsert<T extends { id: string }>(list: T[], item: T): T[] {
  const idx = list.findIndex((n) => n.id === item.id);
  if (idx < 0) return [...list, item];
  const next = list.slice();
  next[idx] = item;
  return next;
}

function normLabel(s: unknown): string {
  return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

export const useCognitiveGraphStore = create<CognitiveGraphState>((set, get) => ({
  nodes: [],
  edges: [],
  summary: null,
  history: [],
  connected: false,
  live: true,
  activeTypes: new Set(NODE_TYPES),
  loading: false,
  error: null,
  lastUpdated: null,
  selectedNodeId: null,
  lineage: null,
  lineageLoading: false,
  sources: [],
  selectedSourceId: null,
  longitudinal: null,
  sourceMode: false,
  longitudinalLoading: false,
  reusePath: null,
  reuseTicker: [],
  highlightedIds: [],
  whyChanged: null,
  whyChangedLoading: false,
  learningTicker: [],
  learningOverview: null,
  learningOverviewLoading: false,
  whyAdaptation: null,
  whyAdaptationLoading: false,
  behaviorTicker: [],
  behaviorOverview: null,
  behaviorOverviewLoading: false,
  whatChanged: null,
  whatChangedLoading: false,
  behaviorLevels: null,
  behaviorLevelsLoading: false,
  evolutionTicker: [],
  evolutionMarkers: [],
  evolutionOverview: null,
  evolutionOverviewLoading: false,
  evolutionLevelView: null,
  evolutionLevelViewLoading: false,
  evolutionLineage: null,
  evolutionLineageLoading: false,
  whyNotConsolidated: null,
  whyNotConsolidatedLoading: false,
  selfCorrectionOverview: null,
  selfCorrectionOverviewLoading: false,
  selfCorrectionTicker: [],
  selfCorrectionMarkers: [],
  selfCorrectionTimeline: null,
  selfCorrectionTimelineLoading: false,
  selfCorrectionEvidence: null,
  selfCorrectionEvidenceLoading: false,
  selfCorrectionEvidenceByConcept: null,
  selfCorrectionEvidenceByConceptLoading: false,
  selfCorrectionEpisodes: [],
  selfCorrectionEpisodesLoading: false,
  selfCorrectionWhyVerified: null,
  selfCorrectionWhyVerifiedLoading: false,
  selfCorrectionMetrics: null,
  selfCorrectionMetricsLoading: false,
  longitudinalVerdict: null,
  longitudinalVerdictLoading: false,
  longitudinalChain: null,
  longitudinalChainLoading: false,
  futureReuse: null,
  futureReuseLoading: false,
  validation: null,
  validationLoading: false,
  continuityOverview: null,
  continuityOverviewLoading: false,
  continuityVerdict: null,
  continuityVerdictLoading: false,
  continuityWhy: null,
  continuityWhyLoading: false,
  continuityTimeline: null,
  continuityTimelineLoading: false,
  continuityEvidence: null,
  continuityEvidenceLoading: false,
  continuityOutcomes: null,
  continuityOutcomesLoading: false,
  continuityMetrics: null,
  continuityMetricsLoading: false,
  continuityTicker: [],
  continuityMarkers: [],

  fetchState: async (sourceId?: string) => {
    try {
      set({ loading: true, error: null });
      const path = sourceId
        ? `/api/v1/cognitive-graph/state/${encodeURIComponent(sourceId)}?limit=${MAX_GRAPH_NODES}`
        : `/api/v1/cognitive-graph/state?limit=${MAX_GRAPH_NODES}`;
      const res = await api(path);
      if (!res.ok) return;
      const data = (await res.json()) as {
        nodes?: GraphNode[];
        edges?: GraphEdge[];
        summary?: GraphSummary;
      };
      set({
        nodes: data.nodes || [],
        edges: data.edges || [],
        summary: data.summary || null,
        lastUpdated: Date.now(),
      });
    } catch {
      set({ error: "cognitive graph unavailable" });
    } finally {
      set({ loading: false });
    }
  },

  fetchLineage: async (entityId: string) => {
    set({ lineageLoading: true });
    try {
      const res = await api(`/api/v1/cognitive-graph/lineage/${encodeURIComponent(entityId)}`);
      if (!res.ok) {
        set({ lineage: null });
        return;
      }
      set({ lineage: (await res.json()) as LineageResult });
    } catch {
      set({ lineage: null });
    } finally {
      set({ lineageLoading: false });
    }
  },

  applyEvent: (ev: GraphEvent) => {
    if (!get().live) return;
    const id = ev.id || `${ev.event_type}:${ev.entity_id}:${ev.timestamp}`;
    const history = [ev, ...get().history].slice(0, MAX_HISTORY);
    let nodes = get().nodes;
    let edges = get().edges;

    const entityId = ev.entity_id;
    const entityType = ev.entity_type.toUpperCase();

    // SOURCE lifecycle / reprocessing → SOURCE node
    if (
      ev.event_type.startsWith("source.") ||
      ev.event_type.startsWith("reprocessing.") ||
      ev.event_type === "source.acquired"
    ) {
      if (entityId) {
        const node: GraphNode = {
          id: `source:${entityId}`,
          type: "SOURCE",
          label: (ev.extra.origin as string) || entityId,
          sourceId: entityId,
          entityId,
          lifecycleState: ev.new_state || ev.event_type,
          confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
          timestamp: ev.timestamp,
          provenance: ev.provenance,
          metadata: {},
        };
        nodes = upsert(nodes, node);
      }
    }

    // candidate lifecycle → CANDIDATE node + SOURCE→CANDIDATE edge
    if (ev.event_type.startsWith("candidate.")) {
      if (entityId) {
        const candNode: GraphNode = {
          id: `candidate:${entityId}`,
          type: "CANDIDATE",
          label:
            [ev.extra.subject, ev.extra.predicate, ev.extra.object].filter(Boolean).join(" ") ||
            entityId,
          sourceId: ev.source_id,
          entityId,
          lifecycleState: ev.new_state || "pending",
          confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
          timestamp: ev.timestamp,
          provenance: ev.provenance,
          metadata: {
            subject: ev.extra.subject,
            predicate: ev.extra.predicate,
            object: ev.extra.object,
          },
        };
        nodes = upsert(nodes, candNode);
        if (ev.source_id) {
          edges = upsert(edges, {
            id: `SRC:${entityId}:source:${ev.source_id}`,
            source: `source:${ev.source_id}`,
            target: `candidate:${entityId}`,
            type: "YIELDS",
            weight: 1,
            confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
            timestamp: ev.timestamp,
            provenance: { candidate_id: entityId },
          });
        }
      }
    }

    // concept.created → CONCEPT node
    if (ev.event_type === "concept.created" && entityId) {
      nodes = upsert(nodes, {
        id: `concept:${entityId}`,
        type: "CONCEPT",
        label: (ev.extra.label as string) || entityId,
        sourceId: ev.source_id,
        entityId,
        lifecycleState: "concept",
        confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
        timestamp: ev.timestamp,
        provenance: ev.provenance,
        metadata: {},
      });
    }

    // consolidation / relation → RELATION hub + candidate→relation edge
    if (
      ev.event_type === "knowledge.consolidated" ||
      ev.event_type === "relation.created"
    ) {
      if (entityId) {
        const relId = `relation:${entityId}`;
        const subj = String(ev.extra.subject || "");
        const obj = String(ev.extra.object || "");
        const pred = String(ev.extra.predicate || "");
        nodes = upsert(nodes, {
          id: relId,
          type: "RELATION",
          label: `${subj || "?"} ${pred ? `-${pred}-` : "->"} ${obj || "?"}`,
          sourceId: ev.source_id,
          entityId,
          lifecycleState: "created",
          confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
          timestamp: ev.timestamp,
          provenance: ev.provenance,
          metadata: { edge_id: entityId, candidate_id: ev.extra.candidate_id },
        });
        const candId = ev.extra.candidate_id as string | undefined;
        if (candId) {
          edges = upsert(edges, {
            id: `GROUNDS:${candId}:${relId}`,
            source: `candidate:${candId}`,
            target: relId,
            type: "GROUNDS",
            weight: 1,
            confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
            timestamp: ev.timestamp,
            provenance: { candidate_id: candId, source_id: ev.source_id },
          });
        }
        // link to concept nodes matched by label (never fabricate ids)
        if (subj) {
          const match = get().nodes.find(
            (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(subj),
          );
          if (match) {
            edges = upsert(edges, {
              id: `REL:${entityId}:${match.id}`,
              source: relId,
              target: match.id,
              type: "RELATION",
              weight: 1,
              confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
              timestamp: ev.timestamp,
              provenance: { edge_id: entityId },
            });
          }
        }
        if (obj) {
          const match = get().nodes.find(
            (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(obj),
          );
          if (match) {
            edges = upsert(edges, {
              id: `REL:${entityId}:${match.id}`,
              source: relId,
              target: match.id,
              type: "RELATION",
              weight: 1,
              confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
              timestamp: ev.timestamp,
              provenance: { edge_id: entityId },
            });
          }
        }
      }
    }

    // inference.created → INFERENCE node + relation→inference edge
    if (ev.event_type === "inference.created" && entityId) {
      nodes = upsert(nodes, {
        id: `inference:${entityId}`,
        type: "INFERENCE",
        label: (ev.extra.conclusion as string) || entityId,
        sourceId: ev.source_id,
        entityId,
        lifecycleState: "inferred",
        confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
        timestamp: ev.timestamp,
        provenance: ev.provenance,
        metadata: { candidate_id: ev.extra.candidate_id },
      });
      const candId = ev.extra.candidate_id as string | undefined;
      if (candId) {
        const relNode = nodes.find((n) => n.type === "RELATION" && n.metadata.candidate_id === candId);
        const candNode = nodes.find((n) => n.type === "CANDIDATE" && n.entityId === candId);
        const anchor = relNode || candNode;
        if (anchor) {
          edges = upsert(edges, {
            id: `INFERS:${entityId}:${anchor.id}`,
            source: anchor.id,
            target: `inference:${entityId}`,
            type: "INFERS",
            weight: 1,
            confidence: typeof ev.confidence === "number" ? ev.confidence : 0,
            timestamp: ev.timestamp,
            provenance: { candidate_id: candId },
          });
        }
      }
    }

    // ── COGNITIVE ADAPTATION (LONGITUDINAL KNOWLEDGE REUSE) ──
    // knowledge.used: real read-path event → highlight the
    // QUESTION → RETRIEVAL → CONCEPT → SOURCE → REASONING → RESPONSE chain.
    if (ev.event_type === "knowledge.used") {
      const x = ev.extra as Record<string, unknown>;
      const ctx = (x.context || {}) as Record<string, unknown>;
      const conceptLabel = String(x.concept_label || x.concept || ev.entity_id || "");
      const conceptId = String(x.concept_id || "");
      const query = String(x.query || "");
      const stage = String(x.stage || "retrieved");
      const retrievalScore = Number(x.retrieval_score ?? 0);
      const confidenceBefore =
        x.confidence_before === null || x.confidence_before === undefined
          ? null
          : Number(x.confidence_before);
      const confidenceAfter = Number(x.confidence_after ?? 0);
      const errorAfter = Number(x.error_after ?? 0);
      const reasoningPath = Array.isArray(ctx.reasoning_path)
        ? (ctx.reasoning_path as string[]).map(String)
        : [];
      const path: ReusePathStep[] = [
        { step: "QUESTION", label: query.slice(0, 64) || conceptLabel, detail: ev.id },
        {
          step: "RETRIEVAL",
          label: conceptLabel,
          detail: `retrieval_score ${retrievalScore.toFixed(2)}`,
        },
        { step: "CONCEPT", label: conceptLabel, detail: conceptId },
        { step: "SOURCE", label: String(x.source_id || ""), detail: "" },
        {
          step: "REASONING",
          label: reasoningPath.length ? reasoningPath.join(" → ") : stage,
          detail: stage,
        },
        {
          step: "RESPONSE",
          label:
            confidenceBefore === null
              ? `confidence ${confidenceAfter.toFixed(2)} · error ${errorAfter.toFixed(2)}`
              : `confidence ${confidenceBefore.toFixed(2)} → ${confidenceAfter.toFixed(2)} · error ${errorAfter.toFixed(2)}`,
          detail:
            (confidenceBefore === null ? "NOT MEASURED (no before)" : "MEASURED") +
            (String(ctx.knowledge_status || "")
              ? ` · ${String(ctx.knowledge_status)}`
              : ""),
        },
      ];
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: conceptLabel,
        stage,
        query: query.slice(0, 80),
        timestamp: ev.timestamp,
      };
      const hl: string[] = [];
      if (conceptId) hl.push(`concept:${conceptId}`);
      if (ev.source_id) hl.push(`source:${ev.source_id}`);
      // match an existing concept node by label when the id is not linked
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && conceptLabel && normLabel(n.label) === normLabel(conceptLabel),
      );
      if (byLabel) hl.push(byLabel.id);
      set({
        reusePath: path,
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 6),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // contradiction.detected: real conflict surfaced (never overwritten)
    if (ev.event_type === "contradiction.detected") {
      const x = ev.extra as Record<string, unknown>;
      const conceptLabel = String(x.concept_label || ev.entity_id || "");
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: conceptLabel,
        stage: "contradiction",
        query: `evidenze differenti su ${conceptLabel}`,
        timestamp: ev.timestamp,
      };
      const hl: string[] = [];
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && conceptLabel && normLabel(n.label) === normLabel(conceptLabel),
      );
      if (byLabel) hl.push(byLabel.id);
      if (ev.source_id) hl.push(`source:${ev.source_id}`);
      set({
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 6),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // decay / reconstruction are adaptation events too (forgetting ≠ deletion)
    if (ev.event_type === "knowledge.decayed" || ev.event_type === "knowledge.reconstructed") {
      const x = ev.extra as Record<string, unknown>;
      const conceptLabel = String(x.concept_label || ev.entity_id || "");
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: conceptLabel,
        stage: ev.event_type.replace("knowledge.", ""),
        query: `conoscenza ${ev.event_type.replace("knowledge.", "")}`,
        timestamp: ev.timestamp,
      };
      set({ reuseTicker: [ticker, ...get().reuseTicker].slice(0, 6) });
    }

    // ── LONGITUDINAL COGNITIVE ADAPTATION (REUSE → LEARNING DELTA) ──
    // knowledge.adapted: real adaptation events published by the
    // cognitive_adaptation store. learned=false → "AEON DID NOT LEARN"
    // (no measured evidence); learned=true → confidence/utility/retrieval
    // moved from a measured before/after outcome.
    if (ev.event_type === "knowledge.adapted") {
      const x = ev.extra as Record<string, unknown>;
      const conceptLabel = String(x.concept_label || ev.entity_id || "");
      const learningDelta =
        typeof x.learning_delta === "number" ? Number(x.learning_delta) : null;
      const learned = Boolean(x.learned);
      const entry: LearningEntry = {
        event_id: ev.id,
        concept_label: conceptLabel,
        learning: String(x.learning || ""),
        learned,
        learning_delta: learningDelta,
        confidence_before:
          typeof x.confidence_before === "number" ? Number(x.confidence_before) : null,
        confidence_after:
          typeof x.confidence_after === "number" ? Number(x.confidence_after) : null,
        utility_before:
          typeof x.utility_before === "number" ? Number(x.utility_before) : null,
        utility_after:
          typeof x.utility_after === "number" ? Number(x.utility_after) : null,
        reuse_count: Number(x.reuse_count ?? 0),
        status: String(x.status || ""),
        source_id: String(x.source_id || ev.source_id || ""),
        timestamp: ev.timestamp,
      };
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: conceptLabel,
        stage: learned ? "learning" : "no-learning",
        query: learned
          ? `learning_delta ${learningDelta?.toFixed(4) ?? "—"}`
          : "AEON DID NOT LEARN — evidenza insufficiente",
        timestamp: ev.timestamp,
      };
      const hl: string[] = [];
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && conceptLabel && normLabel(n.label) === normLabel(conceptLabel),
      );
      if (byLabel) hl.push(byLabel.id);
      set({
        learningTicker: [entry, ...get().learningTicker].slice(0, 8),
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 8),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // knowledge.learning: lightweight published sign of the same adaptation
    if (ev.event_type === "knowledge.learning" && get().learningOverview) {
      set({
        learningTicker: get().learningTicker.map((e) =>
          e.concept_label === String(ev.extra.concept_label || "")
            ? { ...e, learned: Boolean(ev.extra.learned) }
            : e,
        ),
      });
    }

    // ── BEHAVIORAL ADAPTATION ──
    // behavior.changed: REAL decision difference only. The backend publishes
    // it ONLY when a reasoning decision actually changed because of learned
    // evidence; this handler never synthesizes it after knowledge.adapted.
    if (ev.event_type === "behavior.changed") {
      const x = ev.extra as Record<string, unknown>;
      const concept = String(x.concept || ev.entity_id || "");
      const entry: BehaviorChangeEntry = {
        event_id: ev.id,
        concept,
        strategy: String(x.strategy || ""),
        default_order: Array.isArray(x.default_order) ? x.default_order.map(String) : [],
        chosen_order: Array.isArray(x.chosen_order) ? x.chosen_order.map(String) : [],
        why: String(x.why || ""),
        evidence: Array.isArray(x.evidence) ? x.evidence : [],
        timestamp: ev.timestamp,
      };
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: concept,
        stage: "behavior.changed",
        query: `real decision difference: ${entry.strategy} first (${entry.why})`,
        timestamp: ev.timestamp,
      };
      const hl: string[] = [];
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && concept && normLabel(n.label) === normLabel(concept),
      );
      if (byLabel) hl.push(byLabel.id);
      set({
        behaviorTicker: [entry, ...get().behaviorTicker].slice(0, 8),
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 8),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // ── EVOLUTIONARY CONTINUITY (LONGITUDINAL EVIDENCE → LEVEL) ──
    // evolution.*: real evolution events published by the continuity store.
    // LEVEL is computed from longitudinal evidence; EVOLUTION NOT VERIFIED is
    // a valid, honest result. Deduped by the real backend event_id.
    if (ev.event_type.startsWith("evolution.")) {
      const x = ev.extra as Record<string, unknown>;
      const concept = String(x.concept || x.concept_label || ev.entity_id || "");
      const level = typeof x.level === "number" ? Number(x.level) : 0;
      const label = String(x.label || "");
      const eventId = String(x.event_id || ev.id || "");
      const seen = new Set(get().evolutionTicker.map((e) => e.event_id));
      const entry: EvolutionEntry = {
        event_id: eventId,
        event_type: ev.event_type,
        concept,
        level,
        label,
        uses: typeof x.uses === "number" ? Number(x.uses) : 0,
        successes: typeof x.successes === "number" ? Number(x.successes) : 0,
        failures: typeof x.failures === "number" ? Number(x.failures) : 0,
        success_rate: typeof x.success_rate === "number" ? Number(x.success_rate) : null,
        contexts_seen: typeof x.contexts_seen === "number" ? Number(x.contexts_seen) : 0,
        sessions_seen: typeof x.sessions_seen === "number" ? Number(x.sessions_seen) : 0,
        identity_delta: typeof x.identity_delta === "number" ? Number(x.identity_delta) : 0,
        structural_delta: typeof x.structural_delta === "number" ? Number(x.structural_delta) : 0,
        cause: String(x.cause || ""),
        timestamp: ev.timestamp,
      };
      const ticker = [
        ...get().evolutionTicker.filter((e) => e.event_id !== eventId),
        entry,
      ].slice(-8);
      const markers = [...get().evolutionMarkers];
      if (
        (ev.event_type === "evolution.evolved" ||
          ev.event_type === "evolution.verified") &&
        concept
      ) {
        // A distinct EVOLUTION marker appears ONLY on a real backend
        // evolution.evolved / evolution.verified event — never merely
        // because a concept exists.
        const without = markers.filter(
          (m) => m.concept !== concept || m.event_type !== "evolution.evolved",
        );
        without.push(entry);
        markers.splice(0, markers.length, ...without.slice(-8));
      }
      const hl: string[] = [];
      if (concept) {
        const byLabel = get().nodes.find(
          (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(concept),
        );
        if (byLabel) hl.push(byLabel.id);
      }
      set({
        evolutionTicker: ticker,
        evolutionMarkers: markers,
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // ── VERIFIED RUNTIME SELF-CORRECTION ──
    // self_correction.*: real verdict transitions published by the
    // SelfCorrectionStore ledger. The episode chain (O₀→L→A→B→O₁→ΔOutcome)
    // and the verdict (VERIFIED / NOT VERIFIED / INSUFFICIENT EVIDENCE) are
    // always honest — the ticker only echoes real backend events.
    if (ev.event_type.startsWith("self_correction.")) {
      const x = ev.extra as Record<string, unknown>;
      const concept = String(x.concept || x.concept_label || ev.entity_id || "");
      const status = String(x.new_state || x.status || ev.event_type);
      const eventId = String(x.event_id || ev.id || "");
      const seen = new Set(get().selfCorrectionTicker.map((e) => e.event_id));
      const episode: SelfCorrectionEpisode = {
        episode_id: String(x.episode_id || ev.id || ""),
        event_id: eventId,
        event_type: String(x.event_type || ev.event_type || ""),
        timestamp: ev.timestamp,
        concept,
        concept_label: concept,
        correction_episode_id: String(x.correction_episode_id || ""),
        session_id: String(x.session_id || ""),
        session_before: String(x.session_before || x.session_id || ""),
        session_after: String(x.session_after || x.session_id || ""),
        source_id: String(x.source_id || ev.source_id || ""),
        experience_id: String(x.experience_id || ""),
        trigger: String(x.trigger || status),
        outcome_before:
          typeof x.outcome_before === "number" ? Number(x.outcome_before) : null,
        outcome_after:
          typeof x.outcome_after === "number" ? Number(x.outcome_after) : null,
        confidence_before:
          typeof x.confidence_before === "number"
            ? Number(x.confidence_before)
            : typeof x.outcome_before === "number"
              ? Number(x.outcome_before)
              : null,
        confidence_after:
          typeof x.confidence_after === "number"
            ? Number(x.confidence_after)
            : typeof x.outcome_after === "number"
              ? Number(x.outcome_after)
              : null,
        outcomes: Number(x.outcomes ?? 0),
        learning_signal:
          typeof x.learning_delta === "number" ? Number(x.learning_delta) : null,
        learning_event_id: String(
          ((x.provenance as Record<string, unknown> | undefined)?.learning_event_id) || "",
        ),
        adaptation_before:
          typeof x.adaptation_before === "number" ? Number(x.adaptation_before) : null,
        adaptation_after:
          typeof x.adaptation_after === "number" ? Number(x.adaptation_after) : null,
        behavior_change: Boolean(x.behavior_change),
        behavior_event_id: String(
          ((x.provenance as Record<string, unknown> | undefined)?.behavior_event_id) || "",
        ),
        behavior_change_at:
          typeof x.behavior_change_at === "number" ? Number(x.behavior_change_at) : null,
        behavior_change_count: Number(x.behavior_change_count ?? 0),
        behavior_before: Array.isArray(x.behavior_before)
          ? x.behavior_before.map(String)
          : Array.isArray(x.strategy_before)
            ? x.strategy_before.map(String)
            : [],
        behavior_after: Array.isArray(x.behavior_after)
          ? x.behavior_after.map(String)
          : Array.isArray(x.strategy_after)
            ? x.strategy_after.map(String)
            : [],
        strategy_before: Array.isArray(x.strategy_before)
          ? x.strategy_before.map(String)
          : [],
        strategy_after: Array.isArray(x.strategy_after)
          ? x.strategy_after.map(String)
          : [],
        post_change_outcomes: Number(x.post_change_outcomes ?? 0),
        baseline_before_change:
          typeof x.baseline_before_change === "number"
            ? Number(x.baseline_before_change)
            : null,
        improvements_after: Array.isArray(x.improvements_after)
          ? x.improvements_after.map(Number)
          : [],
        improvement: typeof x.improvement === "number" ? Number(x.improvement) : null,
        improvement_metric: String(x.improvement_metric || "outcome_quality"),
        improvement_measurable: Boolean(x.improvement_measurable),
        counterfactual:
          typeof x.improvement === "number"
            ? "IMPROVEMENT MEASURED"
            : "NOT MEASURABLE",
        status,
        verdict: String(x.verdict || ""),
        attribution: String(x.attribution || ""),
        gates: (x.gates as SelfCorrectionGates | undefined) || undefined,
        evidence: (x.evidence as Record<string, unknown> | undefined) || {},
        reason: String(x.reason || ""),
        provenance: ((x.provenance as Record<string, unknown> | undefined) ||
          {}) as Partial<SelfCorrectionProvenance>,
      };
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: concept,
        stage: "self-correction",
        query:
          `${episode.status}` +
          (episode.improvement_measurable
            ? ` · Δ ${episode.improvement?.toFixed(4) ?? "—"}`
            : ` · ${episode.counterfactual}`),
        timestamp: ev.timestamp,
      };
      const hl: string[] = [];
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && concept && normLabel(n.label) === normLabel(concept),
      );
      if (byLabel) hl.push(byLabel.id);
      // ticker is deduped by the real backend event_id — a duplicated SSE
      // frame for the same event never duplicates the timeline
      const deduped = [
        ...get().selfCorrectionTicker.filter((e) => e.event_id !== eventId),
        episode,
      ].slice(-8);
      // a distinct VERIFIED marker appears ONLY on a real backend
      // self_correction.verified event — never synthesized from
      // behavior.changed / learning_delta or any weaker event.
      let markers = get().selfCorrectionMarkers;
      if (ev.event_type === "self_correction.verified" && concept) {
        markers = markers.filter(
          (m) => m.concept !== concept || m.event_type !== ev.event_type,
        );
        markers = [...markers, { ...episode, event_id: eventId }].slice(-8);
      }
      set({
        selfCorrectionTicker: deduped,
        selfCorrectionMarkers: markers,
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 8),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    // AUTONOMOUS COGNITIVE CONTINUITY — real backend events only. The ticker
    // is deduped by the real event_id; a CONTINUITY marker appears ONLY on a
    // real `continuity.verified` event (never synthesized from reuse,
    // learning or behavior events — continuity is a stronger claim).
    if (ev.event_type.startsWith("continuity.")) {
      const x = ev.extra as Record<string, unknown>;
      const concept = String(x.concept || x.concept_label || ev.entity_id || "");
      const eventId = String(x.event_id || ev.id || "");
      const missingGates = Array.isArray(x.missing_gates)
        ? (x.missing_gates as unknown[]).map(String) as ContinuityGateKey[]
        : [];
      const entry: ContinuityTickerEntry = {
        event_id: eventId,
        event_type: String(x.event_type || ev.event_type || ""),
        timestamp: ev.timestamp,
        concept,
        concept_label: concept,
        trigger: String(x.trigger || "self_correction"),
        verdict: String(x.verdict || ev.new_state || ev.event_type || ""),
        missing_gates: missingGates,
        learning_delta:
          typeof x.learning_delta === "number" ? Number(x.learning_delta) : null,
        behavior_changed: Boolean(x.behavior_change),
        improvements_after: Array.isArray(x.improvements_after)
          ? x.improvements_after.map(Number)
          : [],
        outcome_before:
          typeof x.outcome_before === "number" ? Number(x.outcome_before) : null,
        outcome_after:
          typeof x.outcome_after === "number" ? Number(x.outcome_after) : null,
      };
      const deduped = [
        ...get().continuityTicker.filter((e) => e.event_id !== eventId),
        entry,
      ].slice(-8);
      let markers = get().continuityMarkers;
      if (ev.event_type === "continuity.verified" && concept) {
        markers = markers.filter(
          (m) => m.concept !== concept || m.event_type !== ev.event_type,
        );
        markers = [...markers, { ...entry, event_type: "continuity.verified" }].slice(-8);
      }
      const hl: string[] = [];
      const byLabel = get().nodes.find(
        (n) => n.type === "CONCEPT" && concept && normLabel(n.label) === normLabel(concept),
      );
      if (byLabel) hl.push(byLabel.id);
      const ticker: ReuseTickerEntry = {
        event_id: ev.id,
        concept_label: concept,
        stage: "continuity",
        query: `${entry.verdict}` + (missingGates.length ? ` · missing: ${missingGates.length}` : ""),
        timestamp: ev.timestamp,
      };
      set({
        continuityTicker: deduped,
        continuityMarkers: markers,
        reuseTicker: [ticker, ...get().reuseTicker].slice(0, 8),
        highlightedIds: [...new Set([...hl, ...get().highlightedIds])].slice(-12),
      });
    }

    const summary = get().summary;
    set({
      nodes,
      edges,
      history,
      lastUpdated: Date.now(),
      summary: summary
        ? {
            ...summary,
            total_nodes: nodes.length,
            total_edges: edges.length,
          }
        : summary,
    });
  },

  setLive: (live) => set({ live }),
  setConnected: (connected) => set({ connected }),

  setActiveTypes: (types) => set({ activeTypes: types }),

  toggleType: (type) => {
    const current = get().activeTypes;
    const next = new Set(current);
    if (next.has(type)) next.delete(type);
    else next.add(type);
    set({ activeTypes: next });
  },

  selectNode: (id) => set({ selectedNodeId: id, lineage: id ? get().lineage : null }),
  clearLineage: () => set({ lineage: null }),

  fetchSources: async () => {
    try {
      const res = await api("/api/v1/source-evolution/sources");
      if (!res.ok) return;
      const data = (await res.json()) as SourceSummaryLite[];
      set({ sources: data });
    } catch {
      /* offline */
    }
  },

  setSelectedSource: (sourceId) => {
    set({ selectedSourceId: sourceId, longitudinal: null });
    if (sourceId) {
      get().fetchLongitudinal(sourceId);
      get().fetchState(sourceId);
    } else {
      get().fetchState();
    }
  },

  fetchLongitudinal: async (sourceId: string) => {
    set({ longitudinalLoading: true });
    try {
      const res = await api(`/api/v1/source-evolution/sources/${encodeURIComponent(sourceId)}/longitudinal`);
      if (!res.ok) {
        set({ longitudinal: null });
        return;
      }
      set({ longitudinal: (await res.json()) as LongitudinalData });
    } catch {
      set({ longitudinal: null });
    } finally {
      set({ longitudinalLoading: false });
    }
  },

  setSourceMode: (on) => {
    set({ sourceMode: on });
    if (on) get().fetchSources();
  },

  fetchWhyChanged: async (eventId: string) => {
    set({ whyChangedLoading: true });
    try {
      const res = await api(`/api/v1/knowledge-reuse/why-changed/${encodeURIComponent(eventId)}`);
      if (!res.ok) {
        set({ whyChanged: null });
        return;
      }
      set({ whyChanged: (await res.json()) as WhyChangedData });
    } catch {
      set({ whyChanged: null });
    } finally {
      set({ whyChangedLoading: false });
    }
  },

  clearWhyChanged: () => set({ whyChanged: null }),

  clearReusePath: () => set({ reusePath: null, highlightedIds: [] }),

  fetchAdaptationOverview: async () => {
    set({ learningOverviewLoading: true });
    try {
      const res = await api("/api/v1/cognitive-adaptation/overview");
      if (!res.ok) {
        set({ learningOverview: null });
        return;
      }
      set({ learningOverview: (await res.json()) as AdaptationOverview });
    } catch {
      set({ learningOverview: null });
    } finally {
      set({ learningOverviewLoading: false });
    }
  },

  fetchWhyAdaptation: async (concept: string) => {
    set({ whyAdaptationLoading: true });
    try {
      const res = await api(`/api/v1/cognitive-adaptation/why-changed/${encodeURIComponent(concept)}`);
      if (!res.ok) {
        set({ whyAdaptation: null });
        return;
      }
      set({ whyAdaptation: (await res.json()) as WhyAdaptationData });
    } catch {
      set({ whyAdaptation: null });
    } finally {
      set({ whyAdaptationLoading: false });
    }
  },

  clearWhyAdaptation: () => set({ whyAdaptation: null }),

  fetchBehaviorOverview: async () => {
    set({ behaviorOverviewLoading: true });
    try {
      const res = await api("/api/v1/behavioral-adaptation/overview");
      if (!res.ok) {
        set({ behaviorOverview: null });
        return;
      }
      set({ behaviorOverview: (await res.json()) as BehaviorAdaptationOverview });
    } catch {
      set({ behaviorOverview: null });
    } finally {
      set({ behaviorOverviewLoading: false });
    }
  },

  fetchWhatChanged: async (concept: string) => {
    set({ whatChangedLoading: true });
    try {
      const res = await api(`/api/v1/behavioral-adaptation/what-changed/${encodeURIComponent(concept)}`);
      if (!res.ok) {
        set({ whatChanged: null });
        return;
      }
      set({ whatChanged: (await res.json()) as WhatChangedData });
    } catch {
      set({ whatChanged: null });
    } finally {
      set({ whatChangedLoading: false });
    }
  },

  fetchBehaviorLevels: async () => {
    set({ behaviorLevelsLoading: true });
    try {
      const res = await api("/api/v1/behavioral-adaptation/levels");
      if (!res.ok) {
        set({ behaviorLevels: null });
        return;
      }
      const body = (await res.json()) as { levels: Record<number, string[]> };
      set({ behaviorLevels: body.levels });
    } catch {
      set({ behaviorLevels: null });
    } finally {
      set({ behaviorLevelsLoading: false });
    }
  },

  fetchEvolutionOverview: async () => {
    set({ evolutionOverviewLoading: true });
    try {
      const res = await api("/api/v1/evolution/continuity/state");
      if (!res.ok) {
        set({ evolutionOverview: null });
        return;
      }
      set({ evolutionOverview: (await res.json()) as EvolutionOverview });
    } catch {
      set({ evolutionOverview: null });
    } finally {
      set({ evolutionOverviewLoading: false });
    }
  },

  fetchEvolutionLevelView: async (concept: string) => {
    set({ evolutionLevelViewLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/evidence/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ evolutionLevelView: null });
        return;
      }
      const body = (await res.json()) as {
        evolution: { level: EvolutionLevelView };
      };
      set({ evolutionLevelView: body.evolution?.level || null });
    } catch {
      set({ evolutionLevelView: null });
    } finally {
      set({ evolutionLevelViewLoading: false });
    }
  },

  fetchEvolutionLineage: async (concept: string) => {
    set({ evolutionLineageLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/lineage/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ evolutionLineage: null });
        return;
      }
      set({ evolutionLineage: (await res.json()) as EvolutionLineage });
    } catch {
      set({ evolutionLineage: null });
    } finally {
      set({ evolutionLineageLoading: false });
    }
  },

  fetchWhyNotConsolidated: async (concept: string) => {
    set({ whyNotConsolidatedLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/why-not-consolidated/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ whyNotConsolidated: null });
        return;
      }
      set({ whyNotConsolidated: (await res.json()) as WhyNotConsolidatedData });
    } catch {
      set({ whyNotConsolidated: null });
    } finally {
      set({ whyNotConsolidatedLoading: false });
    }
  },

  fetchSelfCorrectionOverview: async () => {
    set({ selfCorrectionOverviewLoading: true });
    try {
      const res = await api("/api/v1/self-correction/state");
      if (!res.ok) {
        set({ selfCorrectionOverview: null });
        return;
      }
      set({ selfCorrectionOverview: (await res.json()) as SelfCorrectionState });
    } catch {
      set({ selfCorrectionOverview: null });
    } finally {
      set({ selfCorrectionOverviewLoading: false });
    }
  },

  fetchSelfCorrectionTimeline: async (concept: string) => {
    set({ selfCorrectionTimelineLoading: true });
    try {
      const res = await api(`/api/v1/self-correction/timeline/${encodeURIComponent(concept)}`);
      if (!res.ok) {
        set({ selfCorrectionTimeline: null });
        return;
      }
      set({ selfCorrectionTimeline: (await res.json()) as SelfCorrectionTimeline });
    } catch {
      set({ selfCorrectionTimeline: null });
    } finally {
      set({ selfCorrectionTimelineLoading: false });
    }
  },

  fetchSelfCorrectionEvidence: async (episodeId: string) => {
    set({ selfCorrectionEvidenceLoading: true });
    try {
      const res = await api(`/api/v1/self-correction/evidence/${encodeURIComponent(episodeId)}`);
      if (!res.ok) {
        set({ selfCorrectionEvidence: null });
        return;
      }
      set({ selfCorrectionEvidence: (await res.json()) as SelfCorrectionEvidence });
    } catch {
      set({ selfCorrectionEvidence: null });
    } finally {
      set({ selfCorrectionEvidenceLoading: false });
    }
  },

  fetchSelfCorrectionEvidenceByConcept: async (concept: string) => {
    set({ selfCorrectionEvidenceByConceptLoading: true });
    try {
      const res = await api(
        `/api/v1/self-correction/correction/evidence/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ selfCorrectionEvidenceByConcept: null });
        return;
      }
      set({
        selfCorrectionEvidenceByConcept:
          (await res.json()) as SelfCorrectionConceptEvidence,
      });
    } catch {
      set({ selfCorrectionEvidenceByConcept: null });
    } finally {
      set({ selfCorrectionEvidenceByConceptLoading: false });
    }
  },

  fetchSelfCorrectionEpisodes: async (concept: string) => {
    set({ selfCorrectionEpisodesLoading: true });
    try {
      const res = await api(
        `/api/v1/self-correction/correction/episodes/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ selfCorrectionEpisodes: [] });
        return;
      }
      const body = (await res.json()) as { episodes?: SelfCorrectionEpisode[] };
      set({ selfCorrectionEpisodes: body.episodes || [] });
    } catch {
      set({ selfCorrectionEpisodes: [] });
    } finally {
      set({ selfCorrectionEpisodesLoading: false });
    }
  },

  fetchWhySelfCorrectionVerified: async (concept: string) => {
    set({ selfCorrectionWhyVerifiedLoading: true });
    try {
      const res = await api(
        `/api/v1/self-correction/correction/why-verified/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ selfCorrectionWhyVerified: null });
        return;
      }
      set({ selfCorrectionWhyVerified: (await res.json()) as SelfCorrectionWhyVerified });
    } catch {
      set({ selfCorrectionWhyVerified: null });
    } finally {
      set({ selfCorrectionWhyVerifiedLoading: false });
    }
  },

  fetchSelfCorrectionMetrics: async () => {
    set({ selfCorrectionMetricsLoading: true });
    try {
      const res = await api("/api/v1/self-correction/metrics");
      if (!res.ok) {
        set({ selfCorrectionMetrics: null });
        return;
      }
      set({ selfCorrectionMetrics: (await res.json()) as SelfCorrectionMetrics });
    } catch {
      set({ selfCorrectionMetrics: null });
    } finally {
      set({ selfCorrectionMetricsLoading: false });
    }
  },

  fetchLongitudinalVerdict: async (concept: string) => {
    set({ longitudinalVerdictLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/verdict/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ longitudinalVerdict: null });
        return;
      }
      set({ longitudinalVerdict: (await res.json()) as LongitudinalVerdict });
    } catch {
      set({ longitudinalVerdict: null });
    } finally {
      set({ longitudinalVerdictLoading: false });
    }
  },

  fetchLongitudinalChain: async (concept: string) => {
    set({ longitudinalChainLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/longitudinal/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ longitudinalChain: null });
        return;
      }
      set({ longitudinalChain: (await res.json()) as LongitudinalData });
    } catch {
      set({ longitudinalChain: null });
    } finally {
      set({ longitudinalChainLoading: false });
    }
  },

  fetchFutureReuse: async (concept: string) => {
    set({ futureReuseLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/future-reuse/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ futureReuse: null });
        return;
      }
      set({ futureReuse: (await res.json()) as FutureReuseData });
    } catch {
      set({ futureReuse: null });
    } finally {
      set({ futureReuseLoading: false });
    }
  },

  fetchValidation: async (concept: string) => {
    set({ validationLoading: true });
    try {
      const res = await api(
        `/api/v1/evolution/continuity/validation/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ validation: null });
        return;
      }
      set({ validation: (await res.json()) as ValidationData });
    } catch {
      set({ validation: null });
    } finally {
      set({ validationLoading: false });
    }
  },

  fetchContinuityOverview: async () => {
    set({ continuityOverviewLoading: true });
    try {
      const res = await api("/api/v1/cognitive-continuity/state");
      if (!res.ok) {
        set({ continuityOverview: null });
        return;
      }
      set({ continuityOverview: (await res.json()) as ContinuityState });
    } catch {
      set({ continuityOverview: null });
    } finally {
      set({ continuityOverviewLoading: false });
    }
  },

  fetchContinuityVerdict: async (concept: string) => {
    set({ continuityVerdictLoading: true });
    try {
      const res = await api(
        `/api/v1/cognitive-continuity/verification/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ continuityVerdict: null });
        return;
      }
      set({ continuityVerdict: (await res.json()) as ContinuityVerdictResponse });
    } catch {
      set({ continuityVerdict: null });
    } finally {
      set({ continuityVerdictLoading: false });
    }
  },

  fetchContinuityWhy: async (concept: string) => {
    set({ continuityWhyLoading: true });
    try {
      const res = await api(
        `/api/v1/cognitive-continuity/why/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ continuityWhy: null });
        return;
      }
      set({ continuityWhy: (await res.json()) as ContinuityVerdictResponse });
    } catch {
      set({ continuityWhy: null });
    } finally {
      set({ continuityWhyLoading: false });
    }
  },

  fetchContinuityTimeline: async (concept: string) => {
    set({ continuityTimelineLoading: true });
    try {
      const res = await api(
        `/api/v1/cognitive-continuity/timeline/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ continuityTimeline: null });
        return;
      }
      set({ continuityTimeline: (await res.json()) as ContinuityTimeline });
    } catch {
      set({ continuityTimeline: null });
    } finally {
      set({ continuityTimelineLoading: false });
    }
  },

  fetchContinuityEvidence: async (concept: string) => {
    set({ continuityEvidenceLoading: true });
    try {
      const res = await api(
        `/api/v1/cognitive-continuity/evidence/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ continuityEvidence: null });
        return;
      }
      set({ continuityEvidence: (await res.json()) as Record<string, unknown> });
    } catch {
      set({ continuityEvidence: null });
    } finally {
      set({ continuityEvidenceLoading: false });
    }
  },

  fetchContinuityOutcomes: async (concept: string) => {
    set({ continuityOutcomesLoading: true });
    try {
      const res = await api(
        `/api/v1/cognitive-continuity/outcomes/${encodeURIComponent(concept)}`,
      );
      if (!res.ok) {
        set({ continuityOutcomes: null });
        return;
      }
      set({ continuityOutcomes: (await res.json()) as ContinuityOutcomes });
    } catch {
      set({ continuityOutcomes: null });
    } finally {
      set({ continuityOutcomesLoading: false });
    }
  },

  fetchContinuityMetrics: async () => {
    set({ continuityMetricsLoading: true });
    try {
      const res = await api("/api/v1/cognitive-continuity/metrics");
      if (!res.ok) {
        set({ continuityMetrics: null });
        return;
      }
      set({ continuityMetrics: (await res.json()) as ContinuityMetrics });
    } catch {
      set({ continuityMetrics: null });
    } finally {
      set({ continuityMetricsLoading: false });
    }
  },

  reset: async () => {
    set({ history: [], continuityTicker: [], continuityMarkers: [] });
    await get().fetchState();
  },
}));
