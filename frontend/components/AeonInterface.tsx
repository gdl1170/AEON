import { useState, useRef, useEffect } from "react";
import { api } from "../lib/api";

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
  evidenceCount?: number;
  knowledgeGaps?: string[];
  reasoningStatus?: string;
  entities?: string[];
  composition?: CognitiveComposition;
  responseMode?: string;
  domainKnowledge?: Record<string, unknown>;
  knowledgeArtifact?: Record<string, unknown>;
  knowledgeLevel?: string;
}

const MODE_HINTS: Record<string, { icon: string; label: string; description: string; placeholder: string; hint: string }> = {
  conversation: {
    icon: "\uD83D\uDCAC", label: "Chat",
    description: "General conversation and Q&A",
    placeholder: "Ask me anything...",
    hint: "Chat mode: ask questions, get answers",
  },
  collaboration: {
    icon: "\uD83E\uDD1D", label: "Collaborate",
    description: "Work together on problems",
    placeholder: "Let's work on this together...",
    hint: "Collaboration mode: I'll help you solve problems step by step",
  },
  research: {
    icon: "\uD83D\uDD0D", label: "Research",
    description: "Deep research and exploration",
    placeholder: "Research question...",
    hint: "Research mode: I'll provide detailed analysis with sources",
  },
  supervision: {
    icon: "\uD83D\uDC40", label: "Supervise",
    description: "Oversee AEON's cognitive state",
    placeholder: "Supervision command...",
    hint: "Supervision mode: monitor and guide AEON's cognition",
  },
};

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
    <span className={`px-2 py-0.5 rounded text-[10px] font-mono border ${style}`}>
      {intent} {(confidence * 100).toFixed(0)}%
    </span>
  );
}

function ExplanationCard({ explanation }: { explanation: Explanation }) {
  return (
    <div className="mt-2 text-xs space-y-1.5 border border-white/10 rounded-lg p-3 bg-white/5">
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
          <div className="text-gray-500 text-[10px] uppercase mb-1">Steps</div>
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
            <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-[10px]">{c}</span>
          ))}
        </div>
      )}
      {(explanation.uncertainty_areas?.length ?? 0) > 0 && (
        <div className="mt-1 text-yellow-400/70">{"\u26A0"} {(explanation.uncertainty_areas ?? []).join(", ")}</div>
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
    <div className="border border-white/10 rounded-lg bg-white/5">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-2 text-[10px] font-mono text-gray-400 hover:text-gray-200 transition-colors"
      >
        <span className="flex items-center gap-1.5">
          <span className="text-cyan-400/80">{icon}</span> {title}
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
          <span className={`px-2 py-0.5 rounded text-[10px] font-mono border ${stateStyle}`}>
            {(knowledge.state_label || state).toUpperCase()}
          </span>
          {knowledge.blocked && (
            <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-red-500/20 text-red-300 border-red-500/30">
              blocked
            </span>
          )}
          <span className="text-gray-500 text-[10px]">
            conf {(knowledge.confidence ?? 0) * 100 >= 0 ? ((knowledge.confidence ?? 0) * 100).toFixed(0) : "0"}%
          </span>
        </div>
        {knowledge.state_description && (
          <div className="text-[11px] text-gray-400 leading-snug">{knowledge.state_description}</div>
        )}
        <div className="grid grid-cols-3 gap-1.5 text-[10px] font-mono">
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
          <div className="rounded bg-red-500/10 border border-red-500/30 px-2 py-1.5 text-[10px] text-red-300/90 leading-snug">
            {"\u26A0"} {knowledge.block_reason_text}
          </div>
        )}
        {consolidation_steps.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-1">To consolidate</div>
            {consolidation_steps.map((s, i) => (
              <div key={i} className="text-[10px] text-gray-400 leading-snug">{"\u2022"} {s}</div>
            ))}
          </div>
        )}
        {facts.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-1">Consolidated facts</div>
            {facts.map((f, i) => (
              <div key={i} className="text-[10px] text-green-300/80 leading-snug">{"\u2022"} {f}</div>
            ))}
          </div>
        )}
        {candidate_summary.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-1">Candidates</div>
            {candidate_summary.map((c, i) => (
              <div key={i} className="text-[10px] text-amber-300/80 leading-snug">{"\u2022"} {c}</div>
            ))}
          </div>
        )}
        {relation_summary.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-1">Relations</div>
            {relation_summary.map((r, i) => (
              <div key={i} className="text-[10px] text-cyan-300/80 leading-snug">{"\u2022"} {r}</div>
            ))}
          </div>
        )}
        {indicators.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-1">Confidence indicators</div>
            {indicators.map((ind, i) => (
              <div key={i} className="rounded bg-white/5 border border-white/10 px-2 py-1.5 mb-1">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono text-gray-300">{ind.label}</span>
                  <span className="text-[10px] font-mono text-gray-200">{(ind.value * 100).toFixed(0)}%</span>
                </div>
                <div className="text-[10px] text-gray-400 leading-snug">{ind.meaning}</div>
                <div className="text-[9px] text-gray-500 leading-snug">{ind.why}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </CollapsibleSection>
  );
}

function CognitiveCompositionCard({ composition }: { composition: CognitiveComposition }) {
  const valid = composition.validation?.valid ?? false;
  return (
    <div className="mt-2 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">Cognizione</span>
        <span className="flex items-center gap-2">
          <span className={`px-2 py-0.5 rounded text-[9px] font-mono border ${
            valid
              ? "bg-green-500/20 text-green-400 border-green-500/30"
              : "bg-amber-500/20 text-amber-400 border-amber-500/30"
          }`}>
            {valid ? "validated" : "reviewed"}
          </span>
          {composition.response_type && (
            <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-purple-500/20 text-purple-400 border-purple-500/30">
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
              <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-[10px]">{c.name}</span>
            ))}
          </div>
        </CollapsibleSection>
      )}

      {(composition.known_information?.length ?? 0) > 0 && (
        <CollapsibleSection title="Knowledge Used" icon={"\u270E"} defaultOpen>
          {composition.known_information.map((k, i) => (
            <div key={i} className="text-[11px] text-gray-400 leading-snug">
              <span className="text-gray-500">{k.fact}</span>
              <span className="text-gray-600">{" \u2014 "}{k.source}{" \u00B7 "}{(k.confidence * 100).toFixed(0)}%</span>
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.cognitive_links?.length ?? 0) > 0 && (
        <CollapsibleSection title="Cognitive Links" icon={"\u21C4"}>
          {composition.cognitive_links.map((l, i) => (
            <div key={i} className="text-[11px] font-mono text-cyan-300/80">
              {l.concept_a}{" \u2014"}{l.relation}{"\u2192 "}{l.concept_b}
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.reasoning_explanation?.length ?? 0) > 0 && (
        <CollapsibleSection title="Reasoning" icon={"\u2295"}>
          {composition.reasoning_explanation.map((r, i) => (
            <div key={i} className="text-[11px] text-violet-300/80">{"\u25B8"} {r}</div>
          ))}
        </CollapsibleSection>
      )}

      {composition.confidence_explanation && (
        <CollapsibleSection title="Confidence" icon={"\u25D4"}>
          <div className="text-[11px] text-gray-400 leading-snug">{composition.confidence_explanation}</div>
        </CollapsibleSection>
      )}

      {(composition.sources?.length ?? 0) > 0 && (
        <CollapsibleSection title="Sources" icon={"\u00A7"}>
          {composition.sources.map((s, i) => (
            <div key={i} className="text-[11px]">
              <span className="text-gray-300">{s.name}</span>
              <span className="text-gray-600">{" \u00B7 "}{s.source_type}{" \u00B7 "}{(s.confidence * 100).toFixed(0)}%</span>
              {s.excerpt && <div className="text-gray-500 text-[10px] mt-0.5">{s.excerpt}</div>}
            </div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.related_questions?.length ?? 0) > 0 && (
        <CollapsibleSection title="Curiosity" icon={"\u003F"}>
          {composition.related_questions.map((q, i) => (
            <div key={i} className="text-[11px] text-green-300/80">{"\u2022"} {q}</div>
          ))}
        </CollapsibleSection>
      )}

      {(composition.limitations?.length ?? 0) > 0 && (
        <CollapsibleSection title="Limits" icon={"\u26A0"}>
          {composition.limitations.map((l, i) => (
            <div key={i} className="text-[10px] text-amber-400/80">{"\u2022"} {l}</div>
          ))}
        </CollapsibleSection>
      )}

      {composition.knowledge_explanation && (
        <KnowledgeExplanationPanel knowledge={composition.knowledge_explanation} />
      )}

      {composition.validation && (
        <CollapsibleSection title="Validation" icon={valid ? "\u2713" : "\u2717"}>
          <div className="text-[10px] font-mono text-gray-500 flex flex-wrap gap-x-3 gap-y-1">
            {Object.entries(composition.validation.checks || {}).map(([k, v]) => (
              <span key={k} className={v ? "text-green-400/80" : "text-red-400/80"}>
                {v ? "\u2713" : "\u2717"} {k}
              </span>
            ))}
          </div>
          {(composition.validation.failure_reasons?.length ?? 0) > 0 && (
            <div className="text-[10px] text-red-400/80">
              Blocked: {composition.validation.failure_reasons.join(", ")}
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
        <span className="text-[10px] font-mono uppercase tracking-wider text-cyan-400">
          {"\u2694"} {profile ? "Conoscenza di dominio" : "Composizione conoscenza"}
        </span>
        {domain && (
          <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-violet-500/20 text-violet-400 border-violet-500/30">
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
              <div key={i} className="text-[11px] text-gray-300 leading-snug">
                {"\u2022"} {s.content}
                <span className="text-gray-600">
                  {" \u2014 "}{s.type}{" \u00B7 "}{((s.confidence ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
            ))}
            {(profile.sources ?? []).length === 0 && (
              <div className="text-[11px] text-gray-400">Nessuna conoscenza memorizzata su questo dominio.</div>
            )}
          </CollapsibleSection>

          {(profile.related_concepts?.length ?? 0) > 0 && (
            <CollapsibleSection title="Come è collegata" icon={"\u21C4"}>
              <div className="flex flex-wrap gap-1">
                {profile.related_concepts!.map((c, i) => (
                  <span key={i} className="px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-300 text-[10px]">{c}</span>
                ))}
              </div>
            </CollapsibleSection>
          )}

          <CollapsibleSection title="Da dove deriva" icon={"\u00A7"}>
            <div className="text-[11px] text-gray-400 leading-snug">
              {"\u2022"} Fonti: {(profile.sources ?? []).length} elementi
              {" \u00B7 "}Livello: {profile.level ?? "sconosciuto"}
              {" \u00B7 "}Confidenza: {((profile.confidence ?? 0) * 100).toFixed(1)}%
            </div>
          </CollapsibleSection>

          <CollapsibleSection title="Cosa non so ancora" icon={"\u26A0"}>
            {(profile.limits ?? []).map((l, i) => (
              <div key={i} className="text-[11px] text-amber-400/80">{"\u2022"} {l}</div>
            ))}
            {(profile.limits ?? []).length === 0 && (
              <div className="text-[11px] text-gray-400">Nessun limite dichiarato.</div>
            )}
          </CollapsibleSection>
        </>
      )}

      {artifact && (
        <CollapsibleSection title={"Struttura (" + (artifact.kind ?? "corso") + ")"} icon={"\u2630"} defaultOpen>
          {(artifact.modules ?? []).map((m, i) => (
            <div key={i} className="text-[11px]">
              <div className="text-cyan-300/90 font-mono">{m.title}</div>
              {(m.content ?? []).map((line, j) => (
                <div key={j} className="text-gray-400 text-[10px] leading-snug pl-2">
                  {line}
                </div>
              ))}
            </div>
          ))}
          {(artifact.modules ?? []).length === 0 && (
            <div className="text-[11px] text-gray-400">Nessun modulo composto: conoscenza insufficiente.</div>
          )}
        </CollapsibleSection>
      )}
    </div>
  );
}

function cleanAnswerContent(text: string): string {
  if (!text) return text;
  let cleaned = text
    .split("\n")
    .map((line) => (line.trimStart().startsWith("New pattern from:") ? "" : line))
    .filter((line) => line.trim().length > 0 || line === "")
    .join("\n")
    .replace(/concept_[a-z0-9]{6,}/gi, (m) => "\u2026")
    .trim();
  return cleaned;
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

function ModeSelector({ current, onChange }: { current: string; onChange: (m: string) => void }) {
  const modes = ["conversation", "collaboration", "research", "supervision"];
  return (
    <div className="flex gap-1">
      {modes.map((id) => {
        const info = MODE_HINTS[id];
        return (
          <button key={id} onClick={() => onChange(id)}
            className={`px-3 py-1.5 rounded text-[10px] font-medium transition-all ${
              current === id
                ? "bg-primary/20 text-primary border border-primary/30"
                : "text-gray-500 border border-transparent hover:border-white/10"
            }`} title={info.description}>
            {info.icon} {info.label}
          </button>
        );
      })}
    </div>
  );
}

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
        className="flex items-center justify-between w-full text-[10px] font-semibold text-gray-400 uppercase tracking-wider mb-1 hover:text-white transition-colors">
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
      <span className="text-[10px] text-gray-500">{label}</span>
      <span className={`text-[10px] font-mono ${color || 'text-gray-300'}`}>{value}</span>
    </div>
  );
}

function ApiKeyRow() {
  const [showInput, setShowInput] = useState(false);
  const [inputVal, setInputVal] = useState("");
  const hasKey = typeof window !== "undefined" && !!localStorage.getItem("aeon_api_key");
  return (
    <div className="flex items-center gap-1 py-0.5">
      <span className="text-[10px] text-gray-500 shrink-0">API Key</span>
      <div className="flex-1 flex justify-end">
        {showInput ? (
          <div className="flex items-center gap-1">
            <input type="password" value={inputVal} onChange={e => setInputVal(e.target.value)}
              placeholder="Enter API key"
              className="w-24 bg-white/10 border border-white/20 rounded px-1.5 py-0.5 text-[9px] font-mono text-white placeholder-gray-600 focus:outline-none focus:border-primary/50" autoFocus
              onKeyDown={e => { if (e.key === 'Enter') { import('../lib/api').then(m => m.setApiKey(inputVal.trim())); setShowInput(false); } if (e.key === 'Escape') setShowInput(false); }} />
            <button onClick={() => { import('../lib/api').then(m => { m.setApiKey(inputVal.trim()); setShowInput(false); }); }}
              className="text-[9px] text-primary hover:text-primary/80">Set</button>
            <button onClick={() => setShowInput(false)} className="text-[9px] text-gray-500 hover:text-white">X</button>
          </div>
        ) : (
          <div className="flex items-center gap-1">
            <span className={`text-[10px] font-mono ${hasKey ? 'text-green-400' : 'text-gray-600'}`}>
              {hasKey ? '••••••••' : 'not set'}
            </span>
            <button onClick={() => setShowInput(true)}
              className="text-[9px] text-gray-500 hover:text-primary/80">{hasKey ? 'Change' : 'Set'}</button>
            {hasKey && (
              <button onClick={() => { import('../lib/api').then(m => m.clearApiKey()); setInputVal(''); }}
                className="text-[9px] text-gray-500 hover:text-red-400">X</button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

const THINKING_STAGES = [
  { stage: 'analyzing', label: 'Analyzing query', icon: '🔍' },
  { stage: 'memory', label: 'Searching memory', icon: '📖' },
  { stage: 'reasoning', label: 'Reasoning', icon: '🧠' },
  { stage: 'generating', label: 'Generating response', icon: '✍️' },
];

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
  const [thinkingStage, setThinkingStage] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);
  const [hydrated, setHydrated] = useState(false);
  const thinkingTimer = useRef<ReturnType<typeof setInterval> | null>(null);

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
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ messages, mode }));
    }
  }, [messages, mode, hydrated]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    if (loading) {
      thinkingTimer.current = setInterval(() => {
        setThinkingStage(prev => (prev + 1) % THINKING_STAGES.length);
      }, 2000);
    } else {
      if (thinkingTimer.current) clearInterval(thinkingTimer.current);
      setThinkingStage(0);
    }
    return () => { if (thinkingTimer.current) clearInterval(thinkingTimer.current); };
  }, [loading]);

  useEffect(() => {
    api("/api/v1/aeon/cognitive_state")
      .then((r) => r.ok && r.json())
      .then((d) => d && setCognitiveState(d))
      .catch(() => {});
  }, []);

  const changeMode = async (m: string) => {
    setMode(m);
    try {
      await api(`/api/v1/user/mode?mode=${m}`, { method: "POST" });
    } catch {}
  };

  const sendMessage = async (retryContent?: string) => {
    const text = retryContent ?? input;
    if (!text.trim() || loading) return;

    const qHash = simpleHash(text);
    const userMsg: Message = { role: "user", content: text, timestamp: Date.now(), questionHash: qHash };

    if (!retryContent) {
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
    }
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
          explanation: data.structured_answer ? { ...data.structured_answer, confidence: data.structured_answer.confidence_score ?? data.structured_answer.confidence ?? 0 } : data.explanation,
          timestamp: Date.now(),
          questionHash: qHash,
          questionType: data.question_type,
          reasoningConclusion: data.reasoning_conclusion,
          simulationOutcome: data.simulation_outcome,
          curiosityQuestions: data.curiosity_questions,
          languageAnalysis: data.language_analysis,
          confidence: data.confidence,
          processingPath: data.structured_answer?.processing_path,
          evidenceCount: data.structured_answer?.evidence?.length,
          knowledgeGaps: data.structured_answer?.knowledge_gaps,
          reasoningStatus: data.reasoning_status,
          entities: data.entities,
          composition: data.composition || undefined,
          responseMode: data.response_mode,
          domainKnowledge: data.domain_knowledge || undefined,
          knowledgeArtifact: data.knowledge_artifact || undefined,
          knowledgeLevel: data.knowledge_level || undefined,
        };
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
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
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

  const modeInfo = MODE_HINTS[mode] || MODE_HINTS.conversation;

  const formatTime = (ts: number) => {
    if (!ts) return "";
    const d = new Date(ts);
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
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

  const cs = cognitiveState;
  const csActive = Object.keys(cs).length > 0;

  return (
    <div className="flex h-full">
      <div className="flex-1 flex flex-col">
        <div className="flex items-center justify-between px-6 py-3 border-b border-white/5">
          <div className="flex items-center gap-3">
            <h2 className="text-sm font-semibold text-white">{aeonName || 'AEON'} Cognitive Interface</h2>
            <span className={`text-[10px] px-2 py-0.5 rounded ${modeInfo.icon} ${
              mode === 'conversation' ? 'bg-blue-500/10 text-blue-400' :
              mode === 'collaboration' ? 'bg-green-500/10 text-green-400' :
              mode === 'research' ? 'bg-purple-500/10 text-purple-400' :
              'bg-amber-500/10 text-amber-400'
            }`}>
              {modeInfo.icon} {mode}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <ModeSelector current={mode} onChange={changeMode} />
            <button onClick={() => setShowState(!showState)}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-white/20 transition-colors">
              {showState ? "Hide" : "State"}
            </button>
            <button onClick={clearChat}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-red-400/30 hover:text-red-400 transition-colors" title="Clear chat">
              Clear
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {messages.map((msg, i) => (
            <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[80%]`}>
                {msg.role === "system" ? (
                  <div className="text-xs text-gray-500 italic text-center">{msg.content}</div>
                ) : (
                  <div className={`rounded-xl px-4 py-3 ${
                    msg.role === "user"
                      ? "bg-primary/20 text-white border border-primary/30"
                      : msg.error
                      ? "bg-red-900/20 text-red-200 border border-red-500/30"
                      : "bg-white/5 text-gray-200 border border-white/10"
                  }`}>
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        {msg.intent && (
                          <IntentBadge intent={msg.intent.intent} confidence={msg.intent.confidence} />
                        )}
                        {msg.confidence !== undefined && msg.confidence > 0 && (
                          <span className={`text-[10px] font-mono ${msg.confidence >= 0.7 ? 'text-green-400' : msg.confidence >= 0.4 ? 'text-amber-400' : 'text-red-400'}`}>
                            {(msg.confidence * 100).toFixed(0)}%
                          </span>
                        )}
                        {msg.questionType && (
                          <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-blue-500/20 text-blue-400 border-blue-500/30">
                            {msg.questionType}
                          </span>
                        )}
                        {msg.reasoningStatus && (() => {
                          const info = reasoningStatusInfo(msg.reasoningStatus);
                          return (
                            <span className={`px-2 py-0.5 rounded text-[9px] font-mono border ${info.cls}`}>
                              {info.label}
                            </span>
                          );
                        })()}
                        {msg.error && (
                          <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-red-500/20 text-red-400 border-red-500/30">
                            error
                          </span>
                        )}
                        {msg.evidenceCount !== undefined && msg.evidenceCount > 0 && (
                          <span className="px-2 py-0.5 rounded text-[9px] font-mono border bg-cyan-500/20 text-cyan-400 border-cyan-500/30">
                            {msg.evidenceCount} sources
                          </span>
                        )}
                      </div>
                      <span className="text-[9px] text-gray-600 shrink-0">{formatTime(msg.timestamp)}</span>
                    </div>
                    <div className="text-sm leading-relaxed whitespace-pre-wrap">{msg.content}</div>

                    {Array.isArray(msg.processingPath) && msg.processingPath.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-1">
                        {msg.processingPath.map((p, i) => (
                          <span key={i} className="text-[9px] text-gray-500 px-1 py-0.5 rounded bg-white/5">{p}</span>
                        ))}
                      </div>
                    )}

                    {msg.explanation && <ExplanationCard explanation={msg.explanation} />}

                    {(msg.responseMode === "domain_knowledge" || msg.responseMode === "knowledge_composition") && (
                      <DomainKnowledgeCard msg={msg} />
                    )}

                    {msg.composition && <CognitiveCompositionCard composition={msg.composition} />}

                    {msg.knowledgeGaps && msg.knowledgeGaps.length > 0 && (
                      <div className="mt-1 text-[10px] text-amber-400/70">
                        Knowledge gaps: {msg.knowledgeGaps.join(", ")}
                      </div>
                    )}

                    {msg.entities && msg.entities.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-1">
                        {msg.entities.map((e, i) => (
                          <span key={i} className="text-[9px] text-gray-500 px-1 py-0.5 rounded bg-white/5">{e}</span>
                        ))}
                      </div>
                    )}

                    {msg.curiosityQuestions && msg.curiosityQuestions.length > 0 && (
                      <div className="mt-1 text-[10px] text-green-400/70">
                        Curious about: {msg.curiosityQuestions.slice(0, 3).join(", ")}
                      </div>
                    )}

                    {msg.error && (
                      <div className="flex items-center gap-2 mt-2 pt-2 border-t border-red-500/20">
                        <span className="text-[10px] text-red-400">Request failed</span>
                        <button onClick={() => sendMessage(msg.content)}
                          className="text-[10px] px-2 py-0.5 rounded bg-red-500/20 text-red-300 border border-red-500/30 hover:bg-red-500/30 transition-colors">
                          Retry
                        </button>
                      </div>
                    )}

                    {!msg.error && msg.role === "assistant" && msg.questionHash && (
                      <div className="flex items-center gap-2 mt-2 pt-2 border-t border-white/5">
                        <button onClick={() => copyToClipboard(i, msg.content)}
                          className={`text-[10px] px-2 py-0.5 rounded font-mono border transition-colors ${
                            copiedMsgIdx === i
                              ? "bg-green-500/30 text-green-300 border-green-500/40"
                              : "text-gray-500 border-white/10 hover:text-gray-300 hover:border-white/25"
                          }`}
                          title="Copia la risposta negli appunti">
                          {copiedMsgIdx === i ? "✓ COPIATO" : "⧉ COPIA"}
                        </button>
                        <span className="text-[10px] text-gray-600">Utile?</span>
                        <button onClick={() => sendFeedback(msg, msg.questionHash!, 5)}
                          className={`text-xs px-2 py-0.5 rounded transition-all ${
                            msg.rating === 5
                              ? "bg-green-500/30 text-green-300 border border-green-500/40"
                              : "text-gray-500 border border-white/10 hover:border-green-500/30 hover:text-green-400"
                          }`}>👍</button>
                        <button onClick={() => sendFeedback(msg, msg.questionHash!, 1)}
                          className={`text-xs px-2 py-0.5 rounded transition-all ${
                            msg.rating === 1
                              ? "bg-red-500/30 text-red-300 border border-red-500/40"
                              : "text-gray-500 border border-white/10 hover:border-red-500/30 hover:text-red-400"
                          }`}>👎</button>
                        {msg.rating !== undefined && msg.rating !== null && (
                          <span className="text-[10px] text-gray-600 ml-auto">
                            {msg.rating === 5 ? "approvata" : "respinta"}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex justify-start">
              <div className="bg-white/5 border border-white/10 rounded-xl px-4 py-3">
                <div className="flex items-center gap-3">
                  <div className="flex gap-1.5">
                    <div className="w-2 h-2 rounded-full bg-gray-500 animate-bounce" />
                    <div className="w-2 h-2 rounded-full bg-gray-500 animate-bounce" style={{ animationDelay: "0.1s" }} />
                    <div className="w-2 h-2 rounded-full bg-gray-500 animate-bounce" style={{ animationDelay: "0.2s" }} />
                  </div>
                  <span className="text-[10px] text-gray-500">
                    {THINKING_STAGES[thinkingStage].icon} {THINKING_STAGES[thinkingStage].label}
                  </span>
                </div>
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <div className="border-t border-white/5 px-6 py-4">
          <div className="text-[10px] text-gray-600 mb-2">{modeInfo.hint}</div>
          <div className="flex gap-3">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={modeInfo.placeholder}
              className="flex-1 bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm text-white placeholder-gray-600 focus:outline-none focus:border-primary/50"
            />
            <button onClick={() => sendMessage()} disabled={loading || !input.trim()}
              className="px-5 py-3 rounded-xl bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 text-sm font-semibold disabled:opacity-40 transition-all">
              Send
            </button>
            <button onClick={startTraining} disabled={training}
              className="px-5 py-3 rounded-xl bg-green-500/20 text-green-400 border border-green-500/30 hover:bg-green-500/30 text-sm font-semibold disabled:opacity-40 transition-all whitespace-nowrap"
              title="Train AEON on 700 questions across 7 cognitive dimensions (100 per dimension: knowledge, reasoning, autonomy, language, identity, creativity, stability)">
              {training ? "Training..." : "Train 700"}
            </button>
          </div>
          {training && (
            <div className="mt-2 text-[10px] text-gray-500 animate-pulse">
              Training in progress across 7 cognitive dimensions (100 questions each)...
            </div>
          )}
          {trainingResult && !training && (
            <div className="mt-2 text-[10px] text-primary">{trainingResult}</div>
          )}
          <div className="flex gap-3 mt-2">
            <button onClick={() => setInput("/explain")}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-white/20 transition-colors">/explain</button>
            <button onClick={() => setInput("/teach")}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-white/20 transition-colors">/teach</button>
            <button onClick={() => setInput("/reflect")}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-white/20 transition-colors">/reflect</button>
            <button onClick={() => setShowHelp(true)}
              className="px-2 py-1 rounded text-[10px] text-gray-500 border border-white/10 hover:border-white/20 transition-colors ml-auto">Aiuto</button>
          </div>
          {showHelp && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60" onClick={() => setShowHelp(false)}>
              <div className="glass rounded-2xl p-6 max-w-2xl w-full max-h-[80vh] overflow-y-auto border border-white/10 shadow-2xl" onClick={(e) => e.stopPropagation()}>
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-bold text-white">Domande di esempio</h2>
                  <button onClick={() => setShowHelp(false)} className="text-gray-500 hover:text-white text-xl">&times;</button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {Object.entries(SAMPLE_QUESTIONS).map(([dim, questions]) => (
                    <div key={dim} className="glass rounded-xl p-3 border border-white/5">
                      <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-2">{dim}</div>
                      <div className="space-y-1.5">
                        {questions.map((q, i) => (
                          <button key={i} onClick={() => { setInput(q); setShowHelp(false); }}
                            className="block w-full text-left text-xs text-gray-300 hover:text-white bg-white/5 hover:bg-white/10 rounded-lg px-3 py-2 transition-colors">
                            {q}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 text-[10px] text-gray-600 text-center">Clicca una domanda per riempire l'input, poi premi Send</div>
                <div className="mt-4 border-t border-white/5 pt-4">
                  <div className="text-[10px] uppercase tracking-wider text-gray-500 mb-2">Knowledge Pipeline</div>
                  <div className="text-[11px] text-gray-400 space-y-1">
                    <p><span className="text-gray-300">Memoria ≠ Conoscenza.</span> La conoscenza passa da
                    Candidate → Validation → Acquisition → Knowledge Graph → KnowledgeState.</p>
                    <p><span className="text-gray-300">Candidate:</span> fatto proposto, non ancora confermato.</p>
                    <p><span className="text-gray-300">Validation:</span> verifica con provenance e idempotenza.</p>
                    <p><span className="text-gray-300">Provenance:</span> origine di ogni fatto, sempre tracciata.</p>
                    <p><span className="text-gray-300">KnowledgeState:</span> unica autorità del consolidamento.
                    <span className="text-gray-500"> Consolidated ≠ high confidence.</span></p>
                    <p className="text-gray-500">Modalità: <span className="text-gray-300">Legacy</span> (default),
                    <span className="text-gray-300">Shadow</span> (senza effetti), <span className="text-gray-300">Pilot</span>
                    (domini in allowlist). Admin: feature flag default OFF, rollback = cambio modalità senza perdita dati.</p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {showState && (
        <div className="w-72 border-l border-white/5 p-4 overflow-y-auto bg-black/20 shrink-0">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold text-white uppercase tracking-wider">Cognitive State</h3>
            <button onClick={refreshState}
              className="text-[10px] text-gray-500 hover:text-gray-300 transition-colors">refresh</button>
          </div>

          {!csActive ? (
            <p className="text-xs text-gray-500">Loading...</p>
          ) : (
            <div className="space-y-1 text-xs">
              <PanelSection title="System">
                <StateRow label="Neurons" value={String(cs.total_neurons ?? 0)} color="text-purple-400" />
                <StateRow label="Connections" value={String(cs.total_connections ?? 0)} color="text-blue-400" />
                <StateRow label="Concepts" value={String(cs.total_concepts ?? 0)} color="text-emerald-400" />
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
                    <StateRow key={k} label={k.replace(/_/g, ' ')}
                      value={typeof v === 'number' ? (v as number).toFixed(2) : String(v).slice(0, 24)}
                      color="text-pink-400" />
                  ))}
                </PanelSection>
              )}

              <div className="mt-4 pt-2 border-t border-white/5">
                <button onClick={refreshState}
                  className="w-full py-1.5 rounded text-[10px] bg-white/5 text-gray-500 hover:bg-white/10 hover:text-white transition-colors">
                  Refresh
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
