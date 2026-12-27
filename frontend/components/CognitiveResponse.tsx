import { useEffect, useMemo, useRef, useState } from "react";
import { useLanguage } from "../contexts/LanguageContext";
import { useCognitiveStore } from "../stores/cognitiveStore";

export type AnswerMode = "conversation" | "collaboration" | "research" | "supervision";

export interface CognitiveResponseData {
  response_id: string;
  question: string;
  answer: string;
  executive_summary: string;
  confidence_score: number;
  confidence_level: string;
  confidence_motivation: string;
  knowledge_state: { status: string; label: string; description: string } | null;
  sources: { name: string; source_type: string; reliability: number; relevance: number; excerpt: string; selection_reason: string }[];
  evidence_details: { origin: string; concepts: string[]; weight: number; reliability: number; source: string }[];
  reasoning_steps: { step: number; rule: string; input: string; inference: string; confidence: number }[];
  missing_information: string[];
  contradictions: { statement_a: string; statement_b: string; severity: string }[];
  cognitive_version?: { state_id?: string; knowledge_version?: string; ontology_version?: string; memory_version?: string };
}

export interface AnswerMeta {
  responseMode?: string;
  confidence?: number;
  processingPath?: string[];
  confidenceBreakdown?: Record<string, unknown>;
}

const ABSTENTION_MODES = new Set(["no_knowledge", "low_confidence"]);
const NON_KNOWLEDGE_MODES = new Set(["conversational", "self_reflection"]);

export function isAbstention(responseMode?: string): boolean {
  return ABSTENTION_MODES.has(responseMode ?? "");
}

/** Excerpts retrieved for an answer that abstains or chats are not its evidence. */
export function evidenceApplies(responseMode?: string): boolean {
  return !isAbstention(responseMode) && !NON_KNOWLEDGE_MODES.has(responseMode ?? "");
}

export function starsFor(confidence: number): number {
  if (confidence >= 0.9) return 5;
  if (confidence >= 0.75) return 4;
  if (confidence >= 0.5) return 3;
  if (confidence >= 0.25) return 2;
  return 1;
}

/** Which panels a mode opens. Modes change what is shown, never the reasoning. */
export function panelDefaults(mode: string) {
  return {
    reasoning: mode === "collaboration" || mode === "supervision",
    sources: mode === "research" || mode === "supervision",
    supervision: mode === "supervision",
  };
}

const STATE_STYLES: Record<string, string> = {
  confirmed: "text-green-400 border-green-500/30 bg-green-500/10",
  hypothesis: "text-yellow-400 border-yellow-500/30 bg-yellow-500/10",
  incomplete: "text-blue-400 border-blue-500/30 bg-blue-500/10",
  contradictory: "text-red-400 border-red-500/30 bg-red-500/10",
  conversational: "text-gray-400 border-white/10 bg-white/5",
  self_report: "text-gray-400 border-white/10 bg-white/5",
};

function Panel({ title, open, onToggle, children }: { title: string; open: boolean; onToggle: () => void; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-white/10 overflow-hidden">
      <button onClick={onToggle} aria-expanded={open} className="w-full flex items-center gap-2 px-3 py-2 text-left hover:bg-white/[0.02] transition-colors">
        <span className="text-xs font-medium text-gray-300 flex-1">{title}</span>
        <span className="text-gray-600 text-xs" aria-hidden="true">{open ? "−" : "+"}</span>
      </button>
      {open && <div className="px-3 pb-3 pt-1 border-t border-white/5 space-y-2">{children}</div>}
    </div>
  );
}

function usePanel(initial: boolean): [boolean, () => void] {
  const [open, setOpen] = useState(initial);
  return [open, () => setOpen((v) => !v)];
}

function Stars({ count, label }: { count: number; label: string }) {
  return (
    <span role="img" aria-label={label} title={label} className="text-yellow-400 text-xs tracking-wider">
      {"★".repeat(count)}{"☆".repeat(5 - count)}
    </span>
  );
}

export default function CognitiveResponse({ data, meta = {}, mode, onTeach }: {
  data: CognitiveResponseData | null;
  meta?: AnswerMeta;
  mode: string;
  onTeach?: () => void;
}) {
  const defaults = panelDefaults(mode);
  return <CardBody key={mode} data={data} meta={meta} mode={mode} onTeach={onTeach} defaults={defaults} />;
}

function CardBody({ data, meta, mode, onTeach, defaults }: {
  data: CognitiveResponseData | null;
  meta: AnswerMeta;
  mode: string;
  onTeach?: () => void;
  defaults: ReturnType<typeof panelDefaults>;
}) {
  const { t } = useLanguage();
  const responseMode = meta.responseMode ?? "";
  const nonKnowledge = NON_KNOWLEDGE_MODES.has(responseMode);
  const [reasoningOpen, toggleReasoning] = usePanel(defaults.reasoning);
  const [sourcesOpen, toggleSources] = usePanel(defaults.sources);
  const [detailsOpen, toggleDetails] = usePanel(defaults.supervision);

  let status = data?.knowledge_state?.status ?? "";
  if (responseMode === "self_reflection") status = "self_report";
  if (responseMode === "conversational") status = "conversational";
  // An answer that abstains cannot be presented as confirmed knowledge.
  if (isAbstention(responseMode) && status === "confirmed") status = "incomplete";

  const stateLabels: Record<string, string> = {
    confirmed: t.cre.stateConfirmed,
    hypothesis: t.cre.stateHypothesis,
    incomplete: t.cre.stateIncomplete,
    contradictory: t.cre.stateContradictory,
    conversational: t.cre.stateConversational,
    self_report: t.cre.stateSelfReport,
  };
  const ruleLabels: Record<string, string> = {
    comprensione: t.cre.ruleUnderstanding,
    relazione: t.cre.ruleRelation,
    verifica: t.cre.ruleVerification,
    ricerca: t.cre.ruleSearch,
    recupero: t.cre.ruleRetrieval,
    inferenza: t.cre.ruleInference,
  };

  const confidence = data?.confidence_score ?? meta.confidence;
  const steps = data?.reasoning_steps ?? [];
  const sources = evidenceApplies(responseMode) ? data?.sources ?? [] : [];
  const contradictions = data?.contradictions ?? [];
  const missing = data?.missing_information ?? [];
  const breakdown = Object.entries(meta.confidenceBreakdown ?? {}).filter(([, v]) => typeof v === "number") as [string, number][];

  return (
    <div className="mt-2.5 space-y-1.5" data-testid="answer-card">
      <div className="flex flex-wrap items-center gap-2">
        {status && (
          <span data-testid="knowledge-state" className={`px-2 py-0.5 rounded-lg border text-2xs font-medium ${STATE_STYLES[status] ?? "text-gray-400 border-white/10"}`}>
            {stateLabels[status] ?? data?.knowledge_state?.label}
          </span>
        )}
        {!nonKnowledge && typeof confidence === "number" && (
          <Stars count={starsFor(confidence)} label={`${t.cre.confidence}: ${Math.round(confidence * 100)}%`} />
        )}
        {data?.response_id && (
          <span data-testid="response-id" className="text-2xs font-mono text-gray-500">#{data.response_id.slice(0, 8)}</span>
        )}
      </div>

      {!data && !nonKnowledge && <p className="text-2xs text-gray-500">{t.cre.recordUnavailable}</p>}

      {contradictions.length > 0 && (
        <div className="rounded-xl border border-red-500/20 bg-red-500/5 px-3 py-2 space-y-1.5">
          <div className="text-xs font-medium text-red-300">{t.cre.contradictions}</div>
          {contradictions.map((c, i) => (
            <div key={i} className="text-2xs text-gray-300 leading-snug">
              {c.statement_a && <div>{c.statement_a}</div>}
              {c.statement_b && <div>{c.statement_b}</div>}
            </div>
          ))}
        </div>
      )}

      {!nonKnowledge && data && steps.length > 0 && (
        <Panel title={`${t.cre.reasoning} · ${steps.length} ${t.cre.stepsWord}`} open={reasoningOpen} onToggle={toggleReasoning}>
          <ol className="space-y-1.5">
            {steps.map((s) => (
              <li key={s.step} className="flex gap-2 text-xs leading-snug">
                <span className="shrink-0 w-4 text-right font-mono text-gray-500">{s.step}.</span>
                <span className="min-w-0">
                  <span className="text-gray-200">{s.inference}</span>
                  <span className="block text-2xs text-gray-500">
                    {ruleLabels[s.rule] ?? s.rule}{s.rule === "relazione" ? ` · ${s.input}` : ""}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </Panel>
      )}

      {sources.length > 0 && (
        <Panel title={`${t.cre.sourcesTraceable} · ${sources.length}`} open={sourcesOpen} onToggle={toggleSources}>
          {sources.map((s, i) => (
            <div key={i} className="text-2xs leading-snug">
              <div className="text-gray-300 break-words">{s.name}</div>
              {s.excerpt && <div className="text-gray-500 mt-0.5">{s.excerpt}</div>}
              <div className="text-2xs text-gray-600 mt-0.5">{t.cre.reliability}: {Math.round(s.reliability * 100)}%</div>
            </div>
          ))}
        </Panel>
      )}

      {mode === "collaboration" && !nonKnowledge && onTeach && (
        <div className="flex flex-wrap items-center gap-2 text-2xs text-gray-400">
          <span>{t.cre.teachInvite}</span>
          <button onClick={onTeach} className="tool-button !h-7">/teach</button>
        </div>
      )}

      {defaults.supervision && (
        <Panel title={t.cre.supervisionDetails} open={detailsOpen} onToggle={toggleDetails}>
          <dl data-testid="supervision-details" className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-2xs">
            {data?.response_id && <><dt className="text-gray-500">{t.cre.responseId}</dt><dd className="font-mono text-gray-300 break-all">{data.response_id}</dd></>}
            {status && <><dt className="text-gray-500">{t.cre.state}</dt><dd className="text-gray-300">{status}</dd></>}
            {data?.knowledge_state?.description && <><dt className="text-gray-500">{t.cre.stateWhy}</dt><dd className="text-gray-300">{data.knowledge_state.description}</dd></>}
            {responseMode && <><dt className="text-gray-500">{t.cre.responseMode}</dt><dd className="font-mono text-gray-300">{responseMode}</dd></>}
            {(meta.processingPath?.length ?? 0) > 0 && <><dt className="text-gray-500">{t.cre.processingPath}</dt><dd className="font-mono text-gray-300">{meta.processingPath!.join(" · ")}</dd></>}
            {typeof confidence === "number" && <><dt className="text-gray-500">{t.cre.confidence}</dt><dd className="font-mono text-gray-300">{confidence.toFixed(3)}</dd></>}
            {breakdown.map(([k, v]) => <div key={k} className="contents"><dt className="text-gray-500 font-mono">{k}</dt><dd className="font-mono text-gray-300">{v.toFixed(3)}</dd></div>)}
            {missing.length > 0 && <><dt className="text-gray-500">{t.cre.missingInfo}</dt><dd className="text-gray-300">{missing.join("; ")}</dd></>}
            {data?.cognitive_version?.state_id && <><dt className="text-gray-500">{t.cre.cognitiveVersion}</dt><dd className="font-mono text-gray-300">{[data.cognitive_version.state_id, data.cognitive_version.knowledge_version, data.cognitive_version.ontology_version, data.cognitive_version.memory_version].filter(Boolean).join(" ")}</dd></>}
          </dl>
        </Panel>
      )}
    </div>
  );
}

// ── Stages of the answer, from `answer.stage` events on the cognitive stream ──

export const ANSWER_STAGES = ["comprensione", "retrieval", "multihop", "verifica", "confidenza", "composizione"] as const;
export type AnswerStage = (typeof ANSWER_STAGES)[number];
export type StageStatus = "done" | "skipped";
export interface StageEntry { stage: AnswerStage; status: StageStatus; detail?: string }
export interface StageRun { qid: string; ignore: Set<string> }
export interface StageProgress { received: number; shown: number; entries: StageEntry[] }

/** Display only: a stage stays visible at least this long, however fast it ran. */
export const STAGE_MIN_MS = 180;

/** FNV-1a 32-bit over UTF-8 bytes: the backend derives the same id from the question. */
export function questionQid(question: string): string {
  let bytes: string;
  try {
    bytes = unescape(encodeURIComponent(question.trim()));
  } catch {
    return "";
  }
  let hash = 0x811c9dc5;
  for (let i = 0; i < bytes.length; i++) {
    hash ^= bytes.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

function sameQid(a: unknown, b: string): boolean {
  return typeof a === "string" && a !== "" && parseInt(a, 16) === parseInt(b, 16);
}

/** Events already on the stream for this question belong to an earlier ask. */
export function beginStageRun(qid: string): StageRun {
  const ignore = new Set(
    useCognitiveStore.getState().events
      .filter((e) => e.type === "answer.stage" && sameQid(e.data?.qid, qid))
      .map((e) => e.id),
  );
  return { qid, ignore };
}

export function stageEntries(events: { id: string; type: string; data: Record<string, unknown> }[], run: StageRun): StageEntry[] {
  const seen = new Set<string>();
  const entries: StageEntry[] = [];
  for (const e of events) {
    if (e.type !== "answer.stage" || run.ignore.has(e.id) || !sameQid(e.data?.qid, run.qid)) continue;
    const stage = e.data.stage as AnswerStage;
    const status = e.data.status;
    if (!ANSWER_STAGES.includes(stage) || (status !== "done" && status !== "skipped") || seen.has(stage)) continue;
    seen.add(stage);
    entries.push({ stage, status, detail: typeof e.data.detail === "string" ? e.data.detail : undefined });
  }
  return entries;
}

export function StageStrip({ entries }: { entries: StageEntry[] }) {
  const { t } = useLanguage();
  const labels: Record<AnswerStage, string> = {
    comprensione: t.cre.stageUnderstanding,
    retrieval: t.cre.stageRetrieval,
    multihop: t.cre.stageMultihop,
    verifica: t.cre.stageVerification,
    confidenza: t.cre.stageConfidence,
    composizione: t.cre.stageComposition,
  };
  return (
    <ol className="flex flex-wrap gap-1" aria-label={t.cre.stagesLabel} data-testid="answer-stages">
      {ANSWER_STAGES.map((stage) => {
        const status = entries.find((e) => e.stage === stage)?.status ?? "pending";
        const style = status === "done"
          ? "bg-primary/20 border-primary/40 text-white"
          : status === "skipped"
            ? "border-white/5 text-gray-600 line-through"
            : "border-white/5 text-gray-600";
        return (
          <li key={stage} data-stage={stage} data-status={status} title={status === "skipped" ? t.cre.stageSkipped : undefined}
            className={`px-2 py-0.5 rounded-full border text-2xs transition-colors ${style}`}>
            {labels[stage]}
            {status === "skipped" && <span className="sr-only"> ({t.cre.stageSkipped})</span>}
          </li>
        );
      })}
    </ol>
  );
}

/** Live stages for one ask. Renders nothing until a real event has arrived. */
export function AnswerStages({ run, onProgress }: { run: StageRun; onProgress?: (p: StageProgress) => void }) {
  const events = useCognitiveStore((s) => s.events);
  const connected = useCognitiveStore((s) => s.connected);
  const entries = useMemo(() => stageEntries(events, run), [events, run]);
  const [shown, setShown] = useState(0);
  const progress = useRef(onProgress);
  progress.current = onProgress;

  useEffect(() => {
    if (shown >= entries.length) return;
    const timer = setTimeout(() => setShown((n) => n + 1), STAGE_MIN_MS);
    return () => clearTimeout(timer);
  }, [shown, entries.length]);

  useEffect(() => {
    progress.current?.({ received: connected ? entries.length : 0, shown, entries });
  }, [connected, entries, shown]);

  if (!connected || entries.length === 0) return null;
  return <StageStrip entries={entries.slice(0, shown)} />;
}

/** Holds the answer until the stages received so far have been displayed. Bounded. */
export async function waitForStages(read: () => StageProgress, graceMs = 150, capMs = 1600): Promise<void> {
  const start = Date.now();
  let settledSince = start;
  let last = -1;
  while (Date.now() - start < capMs) {
    const { received, shown } = read();
    if (received !== last || shown < received) {
      last = received;
      settledSince = Date.now();
    }
    if (Date.now() - settledSince >= graceMs) return;
    await new Promise((resolve) => setTimeout(resolve, 30));
  }
}
