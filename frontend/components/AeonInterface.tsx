import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { api, getStoredApiKey } from "../lib/api";
import { useLiveRefresh } from "../lib/polling";
import { answerToMarkdown, cleanAnswerContent } from "../lib/answerText";
import { useLanguage } from "../contexts/LanguageContext";
import { useAuthStore } from "../stores/authStore";
import { getAeonStream } from "../services/aeonStream";
import AeonLogo from "./AeonLogo";
import CognitiveResponse, {
  AnswerStages,
  beginStageRun,
  evidenceApplies,
  questionQid,
  StageStrip,
  waitForStages,
  type CognitiveResponseData,
  type StageEntry,
  type StageProgress,
  type StageRun,
} from "./CognitiveResponse";

function simpleHash(s: string): string {
  let h = 0;
  for (let i = 0; i < s.length; i++) {
    h = ((h << 5) - h) + s.charCodeAt(i); h |= 0;
  }
  return Math.abs(h).toString(16).padStart(8, "0");
}

interface IntentInfo {
  intent: string;
  confidence: number;
  complexity: number;
}

interface ExplanationStep {
  description: string;
  source: string;
  confidence: number;
  concepts_used: string[];
}

interface Explanation {
  conclusion: string;
  confidence: number;
  steps: ExplanationStep[];
  concepts_used: string[];
  relevant_memories: string[];
  reasoning_applied: string[];
  alternatives: string[];
  uncertainty_areas: string[];
}

interface CompositionConcept {
  name: string;
  source?: string;
}

interface CompositionInfo {
  fact: string;
  source: string;
  confidence: number;
}

interface CompositionLink {
  concept_a: string;
  relation: string;
  concept_b: string;
  source: string;
  confidence: number;
}

interface CompositionSource {
  name: string;
  source_type: string;
  confidence: number;
  excerpt: string;
}

interface CompositionValidation {
  valid: boolean;
  checks: Record<string, boolean>;
  failure_reasons: string[];
}

interface CognitiveComposition {
  response_type: string;
  summary: string;
  concepts_used: CompositionConcept[];
  known_information: CompositionInfo[];
  cognitive_links: CompositionLink[];
  reasoning_explanation: string[];
  confidence_explanation: string;
  limitations: string[];
  sources: CompositionSource[];
  related_questions: string[];
  validation: CompositionValidation;
  raw_answer: string;
  knowledge_explanation?: KnowledgeExplanation;
}

interface KnowledgeIndicator {
  key: string;
  label: string;
  value: number;
  meaning: string;
  how_computed: string;
  why: string;
}

interface KnowledgeExplanation {
  state?: string;
  state_label?: string;
  state_description?: string;
  concepts?: string[];
  consolidated_facts?: number;
  relations?: number;
  candidates?: number;
  pending_candidates?: number;
  conflicting_candidates?: number;
  hypotheses?: number;
  sources?: number;
  memory_hits?: number;
  confidence?: number;
  block_reason?: string;
  block_reason_text?: string;
  consolidation_steps?: string[];
  indicators?: KnowledgeIndicator[];
  explanation?: string;
  facts?: string[];
  candidate_summary?: string[];
  relation_summary?: string[];
  blocked?: boolean;
}

interface Message {
  role: "user" | "assistant" | "system";
  content: string;
  intent?: IntentInfo;
  explanation?: Explanation;
  timestamp: number;
  questionType?: string;
  reasoningConclusion?: string;
  simulationOutcome?: string;
  curiosityQuestions?: string[];
  languageAnalysis?: Record<string, unknown>;
  questionHash?: string;
  rating?: number | null;
  error?: boolean;
  confidence?: number;
  processingPath?: string[];
  knowledgeGaps?: string[];
  reasoningStatus?: string;
  entities?: string[];
  composition?: CognitiveComposition;
  responseMode?: string;
  domainKnowledge?: Record<string, unknown>;
  knowledgeArtifact?: Record<string, unknown>;
  knowledgeLevel?: string;
  cre?: CognitiveResponseData | null;
  confidenceBreakdown?: Record<string, unknown>;
  stages?: StageEntry[];
}

function IntentBadge({ intent, confidence }: { intent: string; confidence: number }) {
  const colors: Record<string, string> = {
    informational: "bg-blue-500/20 text-blue-400 border-blue-500/30",
    analytical: "bg-purple-500/20 text-purple-400 border-purple-500/30",
    creative: "bg-pink-500/20 text-pink-400 border-pink-500/30",
    decisional: "bg-amber-500/20 text-amber-400 border-amber-500/30",
    simulation: "bg-cyan-500/20 text-cyan-400 border-cyan-500/30",
    learning: "bg-green-500/20 text-green-400 border-green-500/30",
    correction: "bg-red-500/20 text-red-400 border-red-500/30",
    feedback: "bg-teal-500/20 text-teal-400 border-teal-500/30",
  };
  const style = colors[intent] || "bg-gray-500/20 text-gray-400 border-gray-500/30";
  return (
    <span className={`px-2 py-0.5 rounded text-2xs font-mono border ${style}`}>
      {intent} {(confidence * 100).toFixed(0)}%
    </span>
  );
}

function ExplanationCard({ explanation }: { explanation: Explanation }) {
  return (
    <div className="text-xs space-y-1.5 border border-white/10 rounded-xl p-3 bg-white/[0.03]">
      <div className="flex items-center gap-2">
        <span className="text-gray-400 font-semibold">Reasoning</span>
        <span className="text-gray-600">|</span>
        <span className={`font-mono ${explanation.confidence >= 0.6 ? "text-green-400" : "text-yellow-400"}`}>
          {(explanation.confidence * 100).toFixed(0)}% confident
        </span>
      </div>
      <div className="text-gray-300">{explanation.conclusion}</div>
      {(explanation.steps?.length ?? 0) > 0 && (
        <div className="mt-2">
          <div className="text-gray-500 text-2xs uppercase mb-1">Steps</div>
          {(explanation.steps ?? []).map((s, i) => (
            <div key={i} className="flex items-start gap-2 py-0.5">
              <span className="text-gray-600 mt-0.5">{"\u25B8"}</span>
              <span className="text-gray-400">{s.description}</span>
            </div>
          ))}
        </div>
      )}
      {(explanation.concepts_used?.length ?? 0) > 0 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {(explanation.concepts_used ?? []).map((c, i) => (
            <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-2xs">{c}</span>
          ))}
        </div>
      )}
      {(explanation.uncertainty_areas?.length ?? 0) > 0 && (
        <div className="mt-1 text-yellow-400">{"\u26A0"} {(explanation.uncertainty_areas ?? []).join(", ")}</div>
      )}
    </div>
  );
}

function CollapsibleSection({
  title,
  icon,
  children,
  defaultOpen = false,
}: {
  title: string;
  icon: string;
  children: React.ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="border border-white/10 rounded-xl bg-white/[0.03]">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full flex items-center justify-between px-3 py-2 text-2xs text-gray-400 hover:text-gray-200 transition-colors"
      >
        <span className="flex items-center gap-1.5">
          <span className="text-primary">{icon}</span> {title}
        </span>
        <span className="text-gray-600">{open ? "\u2212" : "+"}</span>
      </button>
      {open && <div className="px-3 pb-2 pt-1 space-y-1.5">{children}</div>}
    </div>
  );
}

function KnowledgeExplanationPanel({ knowledge }: { knowledge: KnowledgeExplanation }) {
  const stateColors: Record<string, string> = {
    absent: "bg-gray-500/20 text-gray-300 border-gray-500/30",
    preliminary: "bg-amber-500/20 text-amber-300 border-amber-500/30",
    consolidated: "bg-green-500/20 text-green-300 border-green-500/30",
    conflict: "bg-red-500/20 text-red-300 border-red-500/30",
  };
  const state = knowledge.state || "absent";
  const stateStyle = stateColors[state] || stateColors.absent;
  const consolidation_steps = knowledge.consolidation_steps ?? [];
  const facts = knowledge.facts ?? [];
  const candidate_summary = knowledge.candidate_summary ?? [];
  const relation_summary = knowledge.relation_summary ?? [];
  const indicators = knowledge.indicators ?? [];
  return (
    <CollapsibleSection title="Knowledge State" icon={"\u269A"} defaultOpen={knowledge.blocked || state === "conflict"}>
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <span className={`px-2 py-0.5 rounded text-2xs font-mono border ${stateStyle}`}>
            {(knowledge.state_label || state).toUpperCase()}
          </span>
          {knowledge.blocked && (
            <span className="px-2 py-0.5 rounded text-2xs font-mono border bg-red-500/20 text-red-300 border-red-500/30">
              blocked
            </span>
          )}
          <span className="text-gray-500 text-2xs">
            conf {(knowledge.confidence ?? 0) * 100 >= 0 ? ((knowledge.confidence ?? 0) * 100).toFixed(0) : "0"}%
          </span>
        </div>
        {knowledge.state_description && (
          <div className="text-2xs text-gray-400 leading-snug">{knowledge.state_description}</div>
        )}
        <div className="grid grid-cols-3 gap-1.5 text-2xs font-mono">
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">facts</div>
            <div className="text-gray-200">{knowledge.consolidated_facts ?? 0}</div>
          </div>
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">candidates</div>
            <div className="text-gray-200">{knowledge.candidates ?? 0}</div>
          </div>
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">conflicts</div>
            <div className="text-gray-200">{knowledge.conflicting_candidates ?? 0}</div>
          </div>
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">relations</div>
            <div className="text-gray-200">{knowledge.relations ?? 0}</div>
          </div>
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">sources</div>
            <div className="text-gray-200">{knowledge.sources ?? 0}</div>
          </div>
          <div className="rounded bg-white/5 border border-white/10 px-2 py-1">
            <div className="text-gray-500">memory hits</div>
            <div className="text-gray-200">{knowledge.memory_hits ?? 0}</div>
          </div>
        </div>
        {knowledge.block_reason_text && (
          <div className="rounded bg-red-500/10 border border-red-500/30 px-2 py-1.5 text-2xs text-red-300/90 leading-snug">
            {"\u26A0"} {knowledge.block_reason_text}
          </div>
        )}
        {consolidation_steps.length > 0 && (
          <div>
            <div className="text-2xs uppercase tracking-wider text-gray-500 mb-1">To consolidate</div>
            {consolidation_steps.map((s, i) => (
              <div key={i} className="text-2xs text-gray-400 leading-snug">{"\u2022"} {s}</div>
            ))}
          </div>
        )}
        {facts.length > 0 && (
          <div>
            <div className="text-2xs uppercase tracking-wider text-gray-500 mb-1">Consolidated facts</div>
            {facts.map((f, i) => (
              <div key={i} className="text-2xs text-green-300 leading-snug">{"\u2022"} {f}</div>
            ))}
          </div>
        )}
        {candidate_summary.length > 0 && (
          <div>
            <div className="text-2xs uppercase tracking-wider text-gray-500 mb-1">Candidates</div>
            {candidate_summary.map((c, i) => (
              <div key={i} className="text-2xs text-amber-300 leading-snug">{"\u2022"} {c}</div>
            ))}
          </div>
        )}
        {relation_summary.length > 0 && (
          <div>
            <div className="text-2xs uppercase tracking-wider text-gray-500 mb-1">Relations</div>
            {relation_summary.map((r, i) => (
              <div key={i} className="text-2xs text-cyan-300 leading-snug">{"\u2022"} {r}</div>
            ))}
          </div>
        )}
        {indicators.length > 0 && (
          <div>
            <div className="text-2xs uppercase tracking-wider text-gray-500 mb-1">Confidence indicators</div>
            {indicators.map((ind, i) => (
              <div key={i} className="rounded bg-white/5 border border-white/10 px-2 py-1.5 mb-1">
                <div className="flex items-center justify-between">
                  <span className="text-2xs font-mono text-gray-300">{ind.label}</span>
                  <span className="text-2xs font-mono text-gray-200">{(ind.value * 100).toFixed(0)}%</span>
                </div>
                <div className="text-2xs text-gray-400 leading-snug">{ind.meaning}</div>
                <div className="text-2xs text-gray-500 leading-snug">{ind.why}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </CollapsibleSection>
  );
}

const CHECK_NAME: Record<string, string> = {
  query_alignment: "risponde alla domanda", concept_relevance: "concetti pertinenti", supported_only: "solo affermazioni con una prova", relations_correct: "relazioni corrette",
  reasoning_justifies: "conclusioni giustificate", source_relevance: "fonti pertinenti", confidence_coherent: "confidenza coerente", noise_free: "senza frammenti estranei",
  no_contradiction: "senza contraddizioni", complete: "completa",
};

function CognitiveCompositionCard({ composition, showSources }: { composition: CognitiveComposition; showSources: boolean }) {
  const valid = composition.validation?.valid ?? false;
  return (
    <div className="mt-2 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-2xs font-mono uppercase tracking-wider text-cyan-400">Cognizione</span>
        <span className="flex items-center gap-2">
          <span className={`px-2 py-0.5 rounded text-2xs font-mono border ${
            valid
              ? "bg-green-500/20 text-green-400 border-green-500/30"
              : "bg-amber-500/20 text-amber-400 border-amber-500/30"
          }`}>
            {valid ? "validated" : "reviewed"}
          </span>
          {composition.response_type && (
            <span className="px-2 py-0.5 rounded text-2xs font-mono border bg-purple-500/20 text-purple-400 border-purple-500/30">
              {composition.response_type}
            </span>
          )}
        </span>
      </div>

      <CollapsibleSection title="AEON Response" icon={"\u25B8"} defaultOpen>
        <div className="text-xs text-gray-300 leading-relaxed whitespace-pre-wrap">{composition.summary}</div>
      </CollapsibleSection>

      {(composition.concepts_used?.length ?? 0) > 0 && (
        <CollapsibleSection title="Activated Concepts" icon={"\u25C6"} defaultOpen>
          <div className="flex flex-wrap gap-1">
            {composition.concepts_used.map((c, i) => (
              <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-2xs">{c.name}</span>
            ))}
          </div>
        </CollapsibleSection>
      )}

      {(composition.known_information?.length ?? 0) > 0 && (
        <CollapsibleSection title="Knowledge Used" icon={"\u270E"} defaultOpen>
          {composition.known_information.map((k, i) => (
            <div key={i} className="text-2xs text-gray-400 leading-snug">
              <span className="text-gray-500">{k.fact}</span>
              <span className="text-gray-600">{" \u2014 "}{k.source}{" \u00B7 "}{(k.confidence * 100).toFixed(0)}%</span>
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.cognitive_links?.length ?? 0) > 0 && (
        <CollapsibleSection title="Cognitive Links" icon={"\u21C4"}>
          {composition.cognitive_links.map((l, i) => (
            <div key={i} className="text-2xs font-mono text-cyan-300">
              {l.concept_a}{" \u2014"}{l.relation}{"\u2192 "}{l.concept_b}
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.reasoning_explanation?.length ?? 0) > 0 && (
        <CollapsibleSection title="Reasoning" icon={"\u2295"}>
          {composition.reasoning_explanation.map((r, i) => (
            <div key={i} className="text-2xs text-violet-300">{"\u25B8"} {r}</div>
          ))}
        </CollapsibleSection>
      )}

      {composition.confidence_explanation && (
        <CollapsibleSection title="Confidence" icon={"\u25D4"}>
          <div className="text-2xs text-gray-400 leading-snug">{composition.confidence_explanation}</div>
        </CollapsibleSection>
      )}

      {showSources && (composition.sources?.length ?? 0) > 0 && (
        <CollapsibleSection title="Sources" icon={"\u00A7"}>
          {composition.sources.map((s, i) => (
            <div key={i} className="text-2xs">
              <span className="text-gray-300">{s.name}</span>
              <span className="text-gray-600">{" \u00B7 "}{s.source_type}{" \u00B7 "}{(s.confidence * 100).toFixed(0)}%</span>
              {s.excerpt && <div className="text-gray-500 text-2xs mt-0.5">{s.excerpt}</div>}
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.related_questions?.length ?? 0) > 0 && (
        <CollapsibleSection title="Curiosity" icon={"\u003F"}>
          {composition.related_questions.map((q, i) => (
            <div key={i} className="text-2xs text-green-300">{"\u2022"} {q}</div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.limitations?.length ?? 0) > 0 && (
        <CollapsibleSection title="Limits" icon={"\u26A0"}>
          {composition.limitations.map((l, i) => (
            <div key={i} className="text-2xs text-amber-400">{"\u2022"} {l}</div>
          ))}
        </CollapsibleSection>
      )}

      {composition.knowledge_explanation && (
        <KnowledgeExplanationPanel knowledge={composition.knowledge_explanation} />
      )}

      {composition.validation && (
        <CollapsibleSection title="Validation" icon={valid ? "\u2713" : "\u2717"}>
          <div className="text-2xs font-mono text-gray-500 flex flex-wrap gap-x-3 gap-y-1">
            {Object.entries(composition.validation.checks || {}).map(([k, v]) => (
              <span key={k} className={v ? "text-green-400" : "text-red-400"}>
                {v ? "\u2713" : "\u2717"} {CHECK_NAME[k] ?? k}
              </span>
            ))}
          </div>
          {(composition.validation.failure_reasons?.length ?? 0) > 0 && (
            <div className="text-2xs text-red-400">
              Non superati: {composition.validation.failure_reasons.join(", ")}
            </div>
          )}
        </CollapsibleSection>
      )}
    </div>
  );
}

function DomainKnowledgeCard({
  msg,
}: {
  msg: Message;
}) {
  const profile = msg.domainKnowledge as {
    name?: string;
    confidence?: number;
    level?: string;
    related_concepts?: string[];
    examples?: string[];
    limits?: string[];
    sources?: Array<{ type?: string; content?: string; confidence?: number }>;
  } | undefined;

  const artifact = msg.knowledgeArtifact as {
    kind?: string;
    domain?: string;
    modules?: Array<{ title?: string; content?: string[]; concepts?: string[]; level?: string }>;
  } | undefined;

  const domain = profile?.name || artifact?.domain || "";
  const label = profile ? "Ho trovato conoscenza relativa a " : "Ho composto un " + (artifact?.kind ?? "artefatto") + " su ";

  return (
    <div className="mt-2 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-2xs font-mono uppercase tracking-wider text-cyan-400">
          {"\u2694"} {profile ? "Conoscenza di dominio" : "Composizione conoscenza"}
        </span>
        {domain && (
          <span className="px-2 py-0.5 rounded text-2xs font-mono border bg-violet-500/20 text-violet-400 border-violet-500/30">
            {domain}
          </span>
        )}
      </div>

      <div className="px-3 py-2 rounded-lg border border-white/10 bg-white/5 text-xs text-gray-200 leading-relaxed">
        {label}
        {domain || "questo argomento"}
      </div>

      {profile && (
        <>
          <CollapsibleSection title="Cosa so" icon={"\u2713"} defaultOpen>
            {(profile.sources ?? []).slice(0, 8).map((s, i) => (
              <div key={i} className="text-2xs text-gray-300 leading-snug">
                {"\u2022"} {s.content}
                <span className="text-gray-600">
                  {" \u2014 "}{s.type}{" \u00B7 "}{((s.confidence ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
            ))}
            {(profile.sources ?? []).length === 0 && (
              <div className="text-2xs text-gray-400">Nessuna conoscenza memorizzata su questo dominio.</div>
            )}
          </CollapsibleSection>

          {(profile.related_concepts?.length ?? 0) > 0 && (
            <CollapsibleSection title="Come è collegata" icon={"\u21C4"}>
              <div className="flex flex-wrap gap-1">
                {profile.related_concepts!.map((c, i) => (
                  <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-2xs">{c}</span>
                ))}
              </div>
            </CollapsibleSection>
          )}

          <CollapsibleSection title="Da dove deriva" icon={"\u00A7"}>
            <div className="text-2xs text-gray-400 leading-snug">
              {"\u2022"} Fonti: {(profile.sources ?? []).length} elementi
              {" \u00B7 "}Livello: {profile.level ?? "sconosciuto"}
              {" \u00B7 "}Confidenza: {((profile.confidence ?? 0) * 100).toFixed(1)}%
            </div>
          </CollapsibleSection>

          <CollapsibleSection title="Cosa non so ancora" icon={"\u26A0"}>
            {(profile.limits ?? []).map((l, i) => (
              <div key={i} className="text-2xs text-amber-400">{"\u2022"} {l}</div>
            ))}
            {(profile.limits ?? []).length === 0 && (
              <div className="text-2xs text-gray-400">Nessun limite dichiarato.</div>
            )}
          </CollapsibleSection>
        </>
      )}

      {artifact && (
        <CollapsibleSection title={"Struttura (" + (artifact.kind ?? "corso") + ")"} icon={"\u2630"} defaultOpen>
          {(artifact.modules ?? []).map((m, i) => (
            <div key={i} className="text-2xs">
              <div className="text-cyan-300/90 font-mono">{m.title}</div>
              {(m.content ?? []).map((line, j) => (
                <div key={j} className="text-gray-400 text-2xs leading-snug pl-2">
                  {line}
                </div>
              ))}
            </div>
          ))}
          {(artifact.modules ?? []).length === 0 && (
            <div className="text-2xs text-gray-400">Nessun modulo composto: conoscenza insufficiente.</div>
          )}
        </CollapsibleSection>
      )}
    </div>
  );
}

function reasoningStatusInfo(status: string): { label: string; cls: string } {  switch ((status || "").toUpperCase()) {
    case "COMPLETED":
      return { label: "reasoned", cls: "bg-green-500/20 text-green-400 border-green-500/30" };
    case "NO_OUTPUT":
      return { label: "no conclusion", cls: "bg-amber-500/20 text-amber-400 border-amber-500/30" };
    case "FAILED":
      return { label: "failed", cls: "bg-red-500/20 text-red-400 border-red-500/30" };
    case "NOT_REQUIRED":
      return { label: "no reasoning", cls: "bg-gray-500/20 text-gray-400 border-gray-500/30" };
    default:
      return { label: (status || "").toLowerCase(), cls: "bg-violet-500/20 text-violet-400 border-violet-500/30" };
  }
}

const MODES = ["conversation", "collaboration", "research", "supervision"];

function ModeSelector({ current, onChange }: { current: string; onChange: (m: string) => void }) {
  const { t } = useLanguage();
  const labels: Record<string, [string, string]> = {
    conversation: [t.aeon.modeConversation, t.aeon.hintConversation],
    collaboration: [t.aeon.modeCollaboration, t.aeon.hintCollaboration],
    research: [t.aeon.modeResearch, t.aeon.hintResearch],
    supervision: [t.aeon.modeSupervision, t.aeon.hintSupervision],
  };
  return (
    <div role="radiogroup" aria-label="Mode" className="no-scrollbar flex gap-0.5 p-0.5 rounded-xl bg-white/5 max-w-full overflow-x-auto">
      {MODES.map((id) => (
        <button key={id} role="radio" aria-checked={current === id} onClick={() => onChange(id)}
          className={`shrink-0 px-2.5 h-7 rounded-[10px] text-xs whitespace-nowrap transition-colors ${
            current === id ? "bg-primary/20 text-white font-medium" : "text-gray-400 hover:text-gray-200"
          }`} title={labels[id][1]}>
          {labels[id][0]}
        </button>
      ))}
    </div>
  );
}

const FIRST_QUESTIONS = ["Cos'è il Python?", "Cosa hai appreso?", "Chi sei?", "Quanto fa 12 * 7?"];

function hasDetails(msg: Message): boolean {
  return Boolean(
    msg.intent || msg.questionType || msg.reasoningStatus || msg.explanation || msg.composition ||
    msg.processingPath?.length || msg.knowledgeGaps?.length || msg.entities?.length || msg.curiosityQuestions?.length ||
    msg.responseMode === "domain_knowledge" || msg.responseMode === "knowledge_composition",
  );
}

// "concept count" in the language block is the ConceptFormationEngine
// population, not the Knowledge Graph nodes shown as "KG concepts" above.
const LANGUAGE_LABELS: Record<string, string> = {
  concept_count: "formed concepts",
  vocabulary_size: "vocabulary size",
};

const STORAGE_KEY = "aeon_chat_state";

function defaultMessages(): Message[] {
  return [{
    role: "system",
    content: "AEON Cognitive Interface active. How can I collaborate with you today?",
    timestamp: 0,
  }];
}

function PanelSection({ title, defaultOpen, children }: { title: string; defaultOpen?: boolean; children: React.ReactNode }) {
  const [open, setOpen] = useState(defaultOpen ?? true);
  return (
    <div className="border-b border-white/5 pb-2 mb-2">
      <button onClick={() => setOpen(!open)}
        className="flex items-center justify-between w-full text-2xs font-semibold text-gray-400 uppercase tracking-wider mb-1 hover:text-white transition-colors">
        {title}
        <span className="text-gray-600">{open ? '−' : '+'}</span>
      </button>
      {open && <div className="space-y-1">{children}</div>}
    </div>
  );
}

function StateRow({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="flex justify-between py-0.5">
      <span className="text-2xs text-gray-500">{label}</span>
      <span className={`text-2xs font-mono ${color || 'text-gray-300'}`}>{value}</span>
    </div>
  );
}

function ApiKeyRow() {
  const [showInput, setShowInput] = useState(false);
  const [inputVal, setInputVal] = useState("");
  const hasKey = !!getStoredApiKey();
  return (
    <div className="flex items-center gap-1 py-0.5">
      <span className="text-2xs text-gray-500 shrink-0">API Key</span>
      <div className="flex-1 flex justify-end">
        {showInput ? (
          <div className="flex items-center gap-1">
            <input type="password" value={inputVal} onChange={e => setInputVal(e.target.value)}
              placeholder="Enter API key"
              className="w-24 bg-white/10 border border-white/20 rounded px-1.5 py-0.5 text-2xs font-mono text-white placeholder-gray-600 focus:outline-none focus:border-primary/50" autoFocus
              onKeyDown={e => { if (e.key === 'Enter') { import('../lib/api').then(m => m.setApiKey(inputVal.trim())); setShowInput(false); } if (e.key === 'Escape') setShowInput(false); }} />
            <button onClick={() => { import('../lib/api').then(m => { m.setApiKey(inputVal.trim()); setShowInput(false); }); }}
              className="text-2xs text-primary hover:text-primary/80">Set</button>
            <button onClick={() => setShowInput(false)} className="text-2xs text-gray-500 hover:text-white">X</button>
          </div>
        ) : (
          <div className="flex items-center gap-1">
            <span className={`text-2xs font-mono ${hasKey ? 'text-green-400' : 'text-gray-600'}`}>
              {hasKey ? '••••••••' : 'not set'}
            </span>
            <button onClick={() => setShowInput(true)}
              className="text-2xs text-gray-500 hover:text-primary/80">{hasKey ? 'Change' : 'Set'}</button>
            {hasKey && (
              <button onClick={() => { import('../lib/api').then(m => m.clearApiKey()); setInputVal(''); }}
                className="text-2xs text-gray-500 hover:text-red-400">X</button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// A browser keeps about 5 million characters for a site and an answer takes up to 70,000:
// when they run out, the oldest messages are left out of the saved copy. The error used to
// close the whole chat, so the answer that had just arrived was never drawn.
function saveChat(messages: Message[], mode: string) {
  const step = Math.ceil(messages.length / 10) || 1;
  for (let from = 0; from <= messages.length; from += step) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ messages: messages.slice(from), mode }));
      return;
    } catch { /* no room yet: leave out a few more */ }
  }
}

async function fetchResponseRecord(id?: string): Promise<CognitiveResponseData | null> {
  if (!id) return null;
  try {
    const res = await api(`/api/v1/response/${encodeURIComponent(id)}`);
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

function formatTime(ts: number): string {
  if (!ts) return "";
  const d = new Date(ts);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// One chat message. Memoised so that typing in the composer, which re-renders
// AeonInterface on every key, does not re-render and re-parse the whole history.
interface ChatMessageProps {
  msg: Message;
  index: number;
  mode: string;
  copied: boolean;
  onTeach: () => void;
  onRetry: (index: number) => void;
  onCopy: (index: number, content: string) => void;
  onFeedback: (msg: Message, questionHash: string, rating: 1 | 5) => void;
}

const ChatMessage = memo(function ChatMessage({ msg, index, mode, copied, onTeach, onRetry, onCopy, onFeedback }: ChatMessageProps) {
  const { t } = useLanguage();
  const markdown = useMemo(() => answerToMarkdown(msg.content), [msg.content]);
    if (msg.role === "system") {
      if (msg.timestamp === 0) return null;
      return <div className="text-xs text-gray-500 text-center leading-relaxed">{msg.content}</div>;
    }
    if (msg.role === "user") {
      return (
        <div className="flex justify-end">
          <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary/15 border border-primary/20 px-4 py-2.5 text-[15px] text-white leading-relaxed whitespace-pre-wrap">
            {msg.content}
          </div>
        </div>
      );
    }
    const conversational = msg.responseMode === "conversational";
    const showDetails = !msg.error && !conversational && hasDetails(msg);
    return (
      <article className="flex gap-3">
        <span className="shrink-0 w-7 h-7 -mt-0.5 [&>svg]:w-7 [&>svg]:h-7"><AeonLogo /></span>
        <div className="flex-1 min-w-0">
          <div className={`aeon-prose ${msg.error ? "!text-red-400" : ""}`}>
            <ReactMarkdown>{markdown}</ReactMarkdown>
          </div>

          {!msg.error && (
            <CognitiveResponse
              data={msg.cre ?? null}
              meta={{
                responseMode: msg.responseMode,
                confidence: msg.confidence,
                processingPath: msg.processingPath,
                confidenceBreakdown: msg.confidenceBreakdown,
              }}
              mode={mode}
              onTeach={onTeach}
            />
          )}

          {mode === "supervision" && (msg.stages?.length ?? 0) > 0 && (
            <div className="mt-2"><StageStrip entries={msg.stages!} /></div>
          )}

          {showDetails && (
            <details key={mode} open={mode === "supervision"} className="group mt-2.5">
              <summary className="inline-flex items-center gap-1 cursor-pointer select-none text-xs text-gray-500 hover:text-gray-300 transition-colors">
                <svg className="w-3 h-3 transition-transform group-open:rotate-90" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
                {t.aeon.details}
              </summary>
              <div className="mt-2 space-y-2">
                <div className="flex items-center gap-1.5 flex-wrap">
                  {msg.intent && <IntentBadge intent={msg.intent.intent} confidence={msg.intent.confidence} />}
                  {msg.questionType && (
                    <span className="px-2 py-0.5 rounded text-2xs font-mono border bg-blue-500/20 text-blue-400 border-blue-500/30">{msg.questionType}</span>
                  )}
                  {msg.reasoningStatus && (() => {
                    const info = reasoningStatusInfo(msg.reasoningStatus);
                    return <span className={`px-2 py-0.5 rounded text-2xs font-mono border ${info.cls}`}>{info.label}</span>;
                  })()}
                </div>
                {Array.isArray(msg.processingPath) && msg.processingPath.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {msg.processingPath.map((p, pi) => (
                      <span key={pi} className="text-2xs text-gray-500 px-1.5 py-0.5 rounded bg-white/5">{p}</span>
                    ))}
                  </div>
                )}
                {msg.explanation && <ExplanationCard explanation={msg.explanation} />}
                {(msg.responseMode === "domain_knowledge" || msg.responseMode === "knowledge_composition") && (
                  <DomainKnowledgeCard msg={msg} />
                )}
                {msg.composition && <CognitiveCompositionCard composition={msg.composition} showSources={evidenceApplies(msg.responseMode)} />}
                {msg.knowledgeGaps && msg.knowledgeGaps.length > 0 && (
                  <div className="text-2xs text-amber-400">Knowledge gaps: {msg.knowledgeGaps.join(", ")}</div>
                )}
                {msg.entities && msg.entities.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {msg.entities.map((e, ei) => (
                      <span key={ei} className="text-2xs text-gray-500 px-1.5 py-0.5 rounded bg-white/5">{e}</span>
                    ))}
                  </div>
                )}
                {msg.curiosityQuestions && msg.curiosityQuestions.length > 0 && (
                  <div className="text-2xs text-emerald-400">Curious about: {msg.curiosityQuestions.slice(0, 3).join(", ")}</div>
                )}
              </div>
            </details>
          )}

          {msg.error && (
            <div className="flex items-center gap-2 mt-2">
              <span className="text-xs text-red-400">{t.aeon.requestFailed}</span>
              <button onClick={() => onRetry(index)} className="tool-button !h-7 !text-red-300 !border-red-500/30">{t.aeon.retry}</button>
            </div>
          )}

          {!msg.error && msg.questionHash && (
            <div className="flex items-center gap-1 mt-2 text-gray-500">
              <button onClick={() => onCopy(index, msg.content)} title={t.aeon.copy} aria-label={t.aeon.copy}
                className={`px-2 h-7 rounded-lg text-2xs hover:bg-white/5 hover:text-gray-200 transition-colors ${copied ? "!text-emerald-400" : ""}`}>
                {copied ? t.aeon.copied : t.aeon.copy}
              </button>
              <button onClick={() => onFeedback(msg, msg.questionHash!, 5)} title={t.aeon.useful} aria-label={t.aeon.useful} aria-pressed={msg.rating === 5}
                className={`w-7 h-7 rounded-lg text-xs hover:bg-white/5 transition-colors ${msg.rating === 5 ? "bg-emerald-500/20" : ""}`}>👍</button>
              <button onClick={() => onFeedback(msg, msg.questionHash!, 1)} title={t.aeon.notUseful} aria-label={t.aeon.notUseful} aria-pressed={msg.rating === 1}
                className={`w-7 h-7 rounded-lg text-xs hover:bg-white/5 transition-colors ${msg.rating === 1 ? "bg-red-500/20" : ""}`}>👎</button>
              <span className="ml-auto text-2xs text-gray-600">{formatTime(msg.timestamp)}</span>
            </div>
          )}
        </div>
      </article>
    );
});

export default function AeonInterface({ aeonName }: { aeonName?: string } = {}) {
  const [messages, setMessages] = useState<Message[]>(defaultMessages());
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [copiedMsgIdx, setCopiedMsgIdx] = useState<number | null>(null);
  const [mode, setMode] = useState("conversation");
  const [cognitiveState, setCognitiveState] = useState<Record<string, any>>({});
  const [showState, setShowState] = useState(false);
  const [training, setTraining] = useState(false);
  const [trainingProgress, setTrainingProgress] = useState(0);
  const [trainingResult, setTrainingResult] = useState<string | null>(null);
  const [showHelp, setShowHelp] = useState(false);
  const [stageRun, setStageRun] = useState<StageRun | null>(null);
  const stageProgress = useRef<StageProgress>({ received: 0, shown: 0, entries: [] });
  const endRef = useRef<HTMLDivElement>(null);
  const [hydrated, setHydrated] = useState(false);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const { t } = useLanguage();
  const canTrain = useAuthStore((s) => s.user?.role) === "poweruser";

  useEffect(() => {
    const el = composerRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [input]);

  useEffect(() => {
    setHydrated(true);
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed.messages) setMessages(parsed.messages);
        if (parsed.mode) setMode(parsed.mode);
      }
    } catch {}
  }, []);

  useEffect(() => {
    if (hydrated) {
      saveChat(messages, mode);
    }
  }, [messages, mode, hydrated]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    getAeonStream().connect();
  }, []);

  useEffect(() => {
    api("/api/v1/aeon/cognitive_state")
      .then((r) => r.ok && r.json())
      .then((d) => {
        if (!d) return;
        setCognitiveState(d);
        let savedMode = false;
        try {
          savedMode = Boolean(JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}").mode);
        } catch {}
        if (!savedMode && MODES.includes(d.user_mode)) setMode(d.user_mode);
      })
      .catch(() => {});
  }, []);

  // The side panel shows state that changes while the chat is idle: neurons
  // are born on the engine tick and concepts arrive from uploads. It used to
  // be read once at mount and after each answer, so it looked frozen.
  useLiveRefresh(async () => {
    const r = await api("/api/v1/aeon/cognitive_state");
    if (!r.ok) return;
    const next = await r.json();
    setCognitiveState((prev) =>
      JSON.stringify(prev) === JSON.stringify(next) ? prev : next);
  }, 5000);

  const changeMode = async (m: string) => {
    setMode(m);
    try {
      await api(`/api/v1/user/mode?mode=${m}`, { method: "POST" });
    } catch {}
  };

  const ask = async (content: string, isRetry = false) => {
    const text = content;
    if (!text.trim() || loading) return;

    const qHash = simpleHash(text);
    const userMsg: Message = { role: "user", content: text, timestamp: Date.now(), questionHash: qHash };

    if (!isRetry) {
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
    }
    stageProgress.current = { received: 0, shown: 0, entries: [] };
    setStageRun(beginStageRun(questionQid(text)));
    setLoading(true);

    try {
      const askRes = await api("/api/v1/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      });

      if (askRes.ok) {
        const data = await askRes.json();
        const assistantMsg: Message = {
          role: "assistant",
          content: cleanAnswerContent(data.answer || data.response || data.result || JSON.stringify(data)),
          intent: data.intent ? {
            intent: data.intent,
            confidence: data.confidence ?? 0,
            complexity: data.complexity ?? 0,
          } : undefined,
          explanation: (() => {
            const sa = data.structured_answer || {};
            const exp = data.explanation || {};
            const reasoningSteps = Array.isArray(exp.reasoning_steps)
              ? exp.reasoning_steps.map((s: { rule?: string; input?: string; inference?: string; confidence?: number }) => ({
                  description: `${s.rule || "step"}: ${s.inference || ""}`.trim(),
                  source: s.input || "",
                  confidence: s.confidence ?? 0.5,
                  concepts_used: [],
                }))
              : [];
            return {
              ...sa,
              confidence: sa.confidence_score ?? data.confidence ?? 0,
              conclusion: (data.reasoning_conclusion && String(data.answer || "").includes(data.reasoning_conclusion))
                ? data.reasoning_conclusion
                : sa.answer || exp.pipeline_summary || "",
              steps: reasoningSteps,
              concepts_used: Array.isArray(data.resolved_concepts) ? data.resolved_concepts : [],
              uncertainty_areas: Array.isArray(sa.doubt_reasons) ? sa.doubt_reasons : [],
            };
          })(),
          timestamp: Date.now(),
          questionHash: qHash,
          questionType: data.question_type,
          reasoningConclusion: data.reasoning_conclusion,
          simulationOutcome: data.simulation_outcome,
          curiosityQuestions: data.curiosity_questions,
          languageAnalysis: data.language_analysis,
          confidence: data.confidence,
          processingPath: typeof data.structured_answer?.processing_path === "string"
            ? (data.structured_answer.processing_path || "").split("|").map((s: string) => s.trim()).filter(Boolean)
            : Array.isArray(data.structured_answer?.processing_path)
            ? data.structured_answer.processing_path
            : data.structured_answer?.processing_path
            ? [data.structured_answer.processing_path]
            : undefined,
          knowledgeGaps: data.structured_answer?.knowledge_gaps,
          reasoningStatus: data.reasoning_status,
          entities: data.entities,
          composition: data.composition || undefined,
          responseMode: data.response_mode,
          domainKnowledge: data.domain_knowledge || undefined,
          knowledgeArtifact: data.knowledge_artifact || undefined,
          knowledgeLevel: data.knowledge_level || undefined,
          confidenceBreakdown: data.confidence_breakdown || undefined,
          cre: await fetchResponseRecord(data.cre_response_id),
        };
        await waitForStages(() => stageProgress.current);
        assistantMsg.stages = stageProgress.current.entries;
        setMessages((prev) => [...prev, assistantMsg]);
      } else {
        const errMsg: Message = {
          role: "assistant",
          content: "I encountered an error processing your request.",
          timestamp: Date.now(),
          questionHash: qHash,
          error: true,
        };
        setMessages((prev) => [...prev, errMsg]);
      }
    } catch {
      const errMsg: Message = {
        role: "assistant",
        content: "Connection error — backend may be unavailable.",
        timestamp: Date.now(),
        questionHash: qHash,
        error: true,
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setLoading(false);
      setStageRun(null);
    }
  };

  // A retry repeats the question that failed, not the error text.
  const retry = (errorIndex: number) => {
    const question = [...messages.slice(0, errorIndex)].reverse().find((m) => m.role === "user");
    if (!question) return;
    setMessages((prev) => prev.filter((_, i) => i !== errorIndex));
    ask(question.content, true);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      ask(input);
    }
  };

  const refreshState = async () => {
    try {
      const r = await api("/api/v1/aeon/cognitive_state");
      if (r.ok) setCognitiveState(await r.json());
    } catch {}
  };

  const sendFeedback = async (msg: Message, questionHash: string, rating: 1 | 5) => {
    try {
      await api("/api/v1/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: questionHash, rating }),
      });
      setMessages((prev) => prev.map((m) => m === msg ? { ...m, rating } : m));
    } catch {}
  };

  const copyToClipboard = async (msgIdx: number, content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMsgIdx(msgIdx);
      setTimeout(() => setCopiedMsgIdx(null), 2000);
    } catch {}
  };

  const clearChat = () => {
    setMessages(defaultMessages());
    localStorage.removeItem(STORAGE_KEY);
  };

  const startTraining = async () => {
    if (training) return;
    setTraining(true);
    setTrainingProgress(0);
    setTrainingResult(null);

    try {
      const res = await api("/api/v1/evolution/auto-train", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });

      if (res.ok) {
        const data = await res.json();
        const results = data.results ?? data;
        const dimensions = data.dimensions ?? [];
        setTrainingProgress(results.length);
        const avgConf = results.reduce((s: number, r: { confidence: number }) => s + r.confidence, 0) / results.length;
        const last = results[results.length - 1];
        const totalNeurons = last?.neuron_count ?? 0;

        let dimSummary = "";
        if (dimensions.length > 0) {
          dimSummary = dimensions.map((d: { dimension: string; avg_confidence: number; questions: number }) =>
            `${d.dimension}: ${(d.avg_confidence * 100).toFixed(0)}%`
          ).join(" | ");
        }

        setTrainingResult(
          `Trained ${results.length} questions across 7 dimensions | Avg confidence: ${(avgConf * 100).toFixed(1)}% | Neurons: ${totalNeurons}`
        );
        setMessages((prev) => [
          ...prev,
          {
            role: "system",
            content: [
              `Auto-training complete: ${results.length} questions across all 7 cognitive dimensions.`,
              `Average confidence: ${(avgConf * 100).toFixed(1)}% | Neural network: ${totalNeurons} neurons | ${last?.connection_count ?? 0} connections`,
              dimSummary ? `\n${dimSummary}` : "",
              "\nThe system has evolved across Knowledge, Reasoning, Autonomy, Language, Identity, Creativity, and Stability.",
            ].join(" "),
            timestamp: Date.now(),
          },
        ]);
      } else {
        setTrainingResult("Training failed");
      }
    } catch {
      setTrainingResult("Training error");
    } finally {
      setTraining(false);
    }
  };

  const modeHint = {
    conversation: t.aeon.hintConversation,
    collaboration: t.aeon.hintCollaboration,
    research: t.aeon.hintResearch,
    supervision: t.aeon.hintSupervision,
  }[mode] ?? t.aeon.hintConversation;

  const teach = () => {
    setInput("/teach ");
    composerRef.current?.focus();
  };


  const SAMPLE_QUESTIONS: Record<string, string[]> = {
    knowledge: [
      "Qual è la capitale della Francia?",
      "Spiega come funziona la fotosintesi.",
      "Cosa causa i terremoti?",
    ],
    reasoning: [
      "Se tutti gli uomini sono mortali e Socrate è uomo, Socrate è mortale?",
      "Una mazza e una palla costano 1.10€. La mazza costa 1€ più della palla. Quanto costa la palla?",
      "Se piove, il terreno si bagna. Il terreno è bagnato. È piovuto? Spiega.",
    ],
    autonomy: [
      "Cosa dovrei fare dopo per migliorare il mio apprendimento?",
      "Genera un piano per esplorare un nuovo argomento a tua scelta.",
      "Quali lacune esistono nella tua conoscenza?",
    ],
    language: [
      "Traduci 'hello world' in italiano.",
      "Qual è l'etimologia della parola 'filosofia'?",
      "Scrivi un haiku sull'intelligenza artificiale.",
    ],
    identity: [
      "Chi sei? Descrivi il tuo senso del sé.",
      "Come definisci la tua esistenza?",
      "Quali sono i tuoi valori fondamentali?",
    ],
    creativity: [
      "Scrivi un breve racconto su un robot che sogna.",
      "Inventa un nuovo colore e descrivilo.",
      "Progetta una città futuristica in 3 frasi.",
    ],
    stability: [
      "Quanto sono coerenti le tue convinzioni nel tempo?",
      "Cosa ti farebbe cambiare idea?",
      "Sei lo stesso sistema di ieri?",
    ],
  };

  // Stable callbacks for the memoised messages: they always call the latest handlers.
  const handlers = useRef({ teach, retry, copyToClipboard, sendFeedback });
  handlers.current = { teach, retry, copyToClipboard, sendFeedback };
  const onTeach = useCallback(() => handlers.current.teach(), []);
  const onRetry = useCallback((index: number) => handlers.current.retry(index), []);
  const onCopy = useCallback((index: number, content: string) => handlers.current.copyToClipboard(index, content), []);
  const onFeedback = useCallback(
    (msg: Message, questionHash: string, rating: 1 | 5) => handlers.current.sendFeedback(msg, questionHash, rating), []);

  const cs = cognitiveState;
  const csActive = Object.keys(cs).length > 0;
  const conversationStarted = messages.some((m) => m.role !== "system" || m.timestamp !== 0);
  const displayName = aeonName || "AEON";
  const composerPlaceholder = {
    conversation: t.aeon.inputPlaceholder,
    collaboration: t.aeon.inputCollaborate,
    research: t.aeon.inputResearch,
    supervision: t.aeon.inputSupervise,
  }[mode] ?? t.aeon.inputPlaceholder;

  return (
    <div className="flex h-full relative">
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 border-b border-white/5">
          <ModeSelector current={mode} onChange={changeMode} />
          <div className="flex items-center gap-1.5 shrink-0 ml-auto">
            <button onClick={() => setShowHelp(true)} className="tool-button">{t.aeon.examples}</button>
            <button onClick={() => setShowState(!showState)} className="tool-button" aria-pressed={showState}>
              {showState ? t.aeon.hide : t.aeon.state}
            </button>
            <button onClick={clearChat} className="tool-button hover:!text-red-400">{t.aeon.clear}</button>
          </div>
        </div>
        <p data-testid="mode-note" className="px-4 py-1 text-2xs text-gray-500 border-b border-white/5">
          {modeHint} {t.aeon.modeNote}
        </p>

        <div className="flex-1 overflow-y-auto" aria-live="polite">
          <div className="mx-auto w-full max-w-3xl px-4 py-6 space-y-6">
            {!conversationStarted && !loading && (
              <div className="pt-[8vh] pb-4 text-center fade-slide-up">
                <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight aeon-gradient-text">
                  {t.aeon.emptyTitle.replace("{name}", displayName)}
                </h2>
                <p className="mt-3 text-sm text-gray-400 max-w-md mx-auto leading-relaxed">{t.aeon.emptyHint}</p>
                <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                  {FIRST_QUESTIONS.map((q) => (
                    <button key={q} onClick={() => ask(q)}
                      className="rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-sm text-gray-300 hover:text-white hover:border-primary/40 hover:bg-primary/5 transition-colors">
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, i) => (
              <ChatMessage key={i} msg={msg} index={i} mode={mode} copied={copiedMsgIdx === i}
                onTeach={onTeach} onRetry={onRetry} onCopy={onCopy} onFeedback={onFeedback} />
            ))}

            {loading && (
              <div className="flex gap-3 items-start">
                <span className="shrink-0 w-7 h-7 [&>svg]:w-7 [&>svg]:h-7"><AeonLogo /></span>
                <div className="space-y-1.5 pt-2">
                  <div className="flex gap-1" aria-hidden="true">
                    <span className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce" />
                    <span className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce" style={{ animationDelay: "0.12s" }} />
                    <span className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce" style={{ animationDelay: "0.24s" }} />
                  </div>
                  {stageRun && <AnswerStages run={stageRun} onProgress={(p) => { stageProgress.current = p; }} />}
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>
        </div>

        <div className="px-4 pb-4 pt-1">
          <div className="mx-auto w-full max-w-3xl">
            <div className="rounded-2xl border border-white/10 bg-gray-900/70 backdrop-blur focus-within:border-primary/50 transition-colors">
              <textarea
                ref={composerRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={composerPlaceholder}
                aria-label={composerPlaceholder}
                className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-[15px] text-white placeholder-gray-500 focus:outline-none max-h-44"
              />
              <div className="flex items-center gap-1 px-2 pb-2">
                {(["/explain", "/teach", "/reflect"] as const).map((command) => (
                  <button key={command} onClick={() => { setInput(`${command} `); composerRef.current?.focus(); }}
                    className="px-2 h-7 rounded-lg text-2xs font-mono text-gray-500 hover:text-gray-200 hover:bg-white/5 transition-colors">
                    {command}
                  </button>
                ))}
                <span className="hidden sm:inline ml-2 text-2xs text-gray-600 truncate" title={modeHint}>{t.aeon.composerHint}</span>
                <span className="flex-1" />
                {canTrain && (
                  <button onClick={startTraining} disabled={training}
                    className="px-2.5 h-8 rounded-lg text-2xs text-emerald-400 border border-emerald-400/30 hover:bg-emerald-400/10 disabled:opacity-40 transition-colors whitespace-nowrap"
                    title="Train AEON on 700 questions across 7 cognitive dimensions (100 per dimension: knowledge, reasoning, autonomy, language, identity, creativity, stability)">
                    {training ? t.aeon.training : t.aeon.train}
                  </button>
                )}
                <button onClick={() => ask(input)} disabled={loading || !input.trim()} aria-label={t.aeon.send} title={t.aeon.send}
                  className="btn-accent w-8 h-8 rounded-lg flex items-center justify-center disabled:opacity-30 transition-opacity">
                  <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
                </button>
              </div>
            </div>
            {training && <div className="mt-2 text-2xs text-gray-500 animate-pulse">{t.aeon.trainingStatus}</div>}
            {trainingResult && !training && <div className="mt-2 text-2xs text-primary">{trainingResult}</div>}
          </div>

          {showHelp && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={() => setShowHelp(false)}>
              <div role="dialog" aria-modal="true" aria-label={t.aeon.helpTitle} className="popover p-6 max-w-2xl w-full max-h-[80vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-semibold tracking-tight text-white">{t.aeon.helpTitle}</h2>
                  <button onClick={() => setShowHelp(false)} aria-label={t.aeon.hide} className="tool-button !border-transparent text-lg">&times;</button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {Object.entries(SAMPLE_QUESTIONS).map(([dim, questions]) => (
                    <div key={dim} className="rounded-xl p-3 border border-white/5 bg-white/[0.02]">
                      <div className="text-2xs capitalize text-gray-500 mb-2">{dim}</div>
                      <div className="space-y-1.5">
                        {questions.map((q, qi) => (
                          <button key={qi} onClick={() => { setInput(q); setShowHelp(false); composerRef.current?.focus(); }}
                            className="block w-full text-left text-xs text-gray-300 hover:text-white bg-white/5 hover:bg-white/10 rounded-lg px-3 py-2 transition-colors">
                            {q}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 text-2xs text-gray-600 text-center">{t.aeon.helpFooter}</div>
              </div>
            </div>
          )}
        </div>
      </div>

      {showState && (
        <aside className="absolute md:static inset-y-0 right-0 z-20 w-72 border-l border-white/5 p-4 overflow-y-auto bg-gray-950/95 md:bg-gray-950/40 shrink-0">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-[13px] font-semibold text-white">{t.aeon.cognitiveState}</h3>
            <button onClick={refreshState} className="text-2xs text-gray-500 hover:text-gray-300 transition-colors">{t.aeon.refresh}</button>
          </div>
          {!csActive ? (
            <p className="text-xs text-gray-500">Loading...</p>
          ) : (
            <div className="space-y-1 text-xs">
              <PanelSection title="System">
                <StateRow label="Neurons" value={String(cs.total_neurons ?? 0)} color="text-purple-400" />
                <StateRow label="Connections" value={String(cs.total_connections ?? 0)} color="text-blue-400" />
                <StateRow label="KG concepts" value={String(cs.total_concepts ?? 0)} color="text-emerald-400" />
                <StateRow label="Interactions" value={String(cs.total_interactions ?? 0)} color="text-gray-300" />
                <StateRow label="Mode" value={cs.user_mode ?? '-'} color="text-amber-400" />
                <ApiKeyRow />
              </PanelSection>

              <PanelSection title="Autonomy">
                <StateRow label="Level" value={((cs.autonomy_level ?? 0) * 100).toFixed(0) + '%'} color="text-cyan-400" />
                <StateRow label="Phase" value={cs.autonomy_phase ?? '-'} color="text-indigo-400" />
                <StateRow label="Stability" value={((cs.identity_stability ?? 0) * 100).toFixed(0) + '%'} color="text-green-400" />
              </PanelSection>

              <PanelSection title="Growth" defaultOpen={false}>
                <StateRow label="Knowledge" value={((cs.knowledge_growth ?? 0) * 100).toFixed(0) + '%'} color="text-emerald-400" />
                <StateRow label="Curiosity" value={((cs.curiosity_score ?? 0) * 100).toFixed(0) + '%'} color="text-amber-400" />
              </PanelSection>

              {cs.language_evolution && Object.keys(cs.language_evolution).length > 0 && (
                <PanelSection title="Language" defaultOpen={false}>
                  {Object.entries(cs.language_evolution).slice(0, 8).map(([k, v]) => (
                    <StateRow key={k} label={LANGUAGE_LABELS[k] ?? k.replace(/_/g, ' ')}
                      value={typeof v === 'number'
                        ? (Number.isInteger(v) ? String(v) : (v as number).toFixed(2))
                        : String(v).slice(0, 24)}
                      color="text-pink-400" />
                  ))}
                </PanelSection>
              )}

              <div className="mt-4 pt-2 border-t border-white/5">
                <button onClick={refreshState}
                  className="w-full py-1.5 rounded text-2xs bg-white/5 text-gray-500 hover:bg-white/10 hover:text-white transition-colors">
                  Refresh
                </button>
              </div>
            </div>
          )}
        </aside>
      )}
    </div>
  );
}
