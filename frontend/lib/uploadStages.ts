/**
 * Stages of a file upload, derived only from what the server answered.
 *
 * `/api/v1/files/upload` does all its work inside one request, so while it runs
 * the client knows nothing beyond "the source is being sent". Later stages stay
 * pending until a response reports them.
 */

export const STAGE_IDS = ["fonte", "estrazione", "candidato", "validazione", "kae", "grafo"] as const;
export type StageId = (typeof STAGE_IDS)[number];
export type StageStatus = "pending" | "active" | "done" | "empty" | "failed";
export type UploadPhase = "uploading" | "finished";
export type UploadOutcome = "learned" | "no_relations" | "duplicates_only" | "failed";

export interface UploadTotals {
  files: number;
  duplicates: number;
  failed: number;
  chunks: number;
  chars: number;
  extractedRelations: number;
  extractedConcepts: number;
  extractedEntities: number;
  submitted: number;
  deduplicated: number;
  validated: number;
  /** The four below come from the registry delta; `null` means not measured. */
  rejected: number | null;
  conflicting: number | null;
  kgNodes: number | null;
  kgEdges: number | null;
  consolidatedRelations: number | null;
}

export function emptyTotals(): UploadTotals {
  return {
    files: 0, duplicates: 0, failed: 0, chunks: 0, chars: 0,
    extractedRelations: 0, extractedConcepts: 0, extractedEntities: 0,
    submitted: 0, deduplicated: 0, validated: 0,
    rejected: null, conflicting: null, kgNodes: null, kgEdges: null, consolidatedRelations: null,
  };
}

function count(source: Record<string, unknown> | undefined, key: string): number {
  const value = source?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

/**
 * Adds one `/api/v1/files/upload` answer. The semantic channel and the knowledge
 * pipeline submit through the same deduplicating store, so their submissions are
 * disjoint and add up. The pipeline's own duplicates are mostly the semantic
 * channel's candidates seen again, so they count only when it is the sole channel.
 */
export function addFileResponse(totals: UploadTotals, response: Record<string, unknown>): UploadTotals {
  if (response.status === "duplicate") return { ...totals, duplicates: totals.duplicates + 1 };
  const semantic = response.semantic as Record<string, unknown> | undefined;
  const pipeline = response.knowledge_pipeline as Record<string, unknown> | undefined;
  const hasSemantic = !!semantic && Object.keys(semantic).length > 0;
  return {
    ...totals,
    files: totals.files + 1,
    chunks: totals.chunks + count(response, "chunks"),
    chars: totals.chars + count(response, "char_count"),
    extractedRelations: totals.extractedRelations + count(semantic, "extracted_relations"),
    extractedConcepts: totals.extractedConcepts
      + (hasSemantic ? count(semantic, "extracted_concepts") : count(pipeline, "concepts_extracted")),
    extractedEntities: totals.extractedEntities
      + (hasSemantic ? count(semantic, "extracted_entities") : count(pipeline, "entities_extracted")),
    submitted: totals.submitted + count(semantic, "candidates_submitted") + count(pipeline, "candidates_submitted"),
    deduplicated: totals.deduplicated
      + (hasSemantic ? count(semantic, "candidates_duplicated") : count(pipeline, "candidates_duplicated")),
    validated: totals.validated + count(semantic, "candidates_validated") + count(pipeline, "candidates_validated"),
  };
}

/** Measured change of the knowledge registry across the upload. */
export function applyRegistryDelta(
  totals: UploadTotals,
  before: Record<string, unknown> | null,
  after: Record<string, unknown> | null,
): UploadTotals {
  if (!before || !after) return totals;
  const delta = (key: string) => count(after, key) - count(before, key);
  return {
    ...totals,
    rejected: Math.max(0, delta("candidati_rifiutati")),
    conflicting: Math.max(0, delta("candidati_conflitti")),
    kgNodes: Math.max(0, delta("nodi_kg")),
    kgEdges: Math.max(0, delta("archi_kg")),
    consolidatedRelations: Math.max(0, delta("archi_consolidati")),
  };
}

export function relationsLearned(totals: UploadTotals): number {
  return totals.consolidatedRelations ?? totals.validated;
}

export function uploadOutcome(totals: UploadTotals): UploadOutcome {
  if (relationsLearned(totals) > 0) return "learned";
  if (totals.files > 0) return "no_relations";
  if (totals.duplicates > 0) return "duplicates_only";
  return "failed";
}

export function stageStatuses(totals: UploadTotals, phase: UploadPhase): Record<StageId, StageStatus> {
  const answered = totals.files > 0;
  const resolved = (hasOutput: boolean): StageStatus =>
    answered ? (hasOutput ? "done" : "empty") : phase === "finished" ? "empty" : "pending";
  const nothingArrived = phase === "finished" && !answered;
  return {
    fonte: phase === "uploading"
      ? "active"
      : nothingArrived && totals.duplicates === 0 ? "failed" : answered ? "done" : "empty",
    estrazione: resolved(totals.extractedRelations + totals.extractedConcepts + totals.extractedEntities > 0),
    candidato: resolved(totals.submitted + totals.deduplicated > 0),
    validazione: resolved(totals.validated + (totals.rejected ?? 0) + (totals.conflicting ?? 0) > 0),
    kae: resolved(relationsLearned(totals) > 0),
    grafo: resolved((totals.kgNodes ?? 0) + (totals.kgEdges ?? 0) > 0),
  };
}
