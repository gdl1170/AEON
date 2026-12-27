import { useState } from "react";
import ReactMarkdown from "react-markdown";
import ConfidenceBadge from "./ConfidenceBadge";
import EvidenceAccordion from "./EvidenceAccordion";
import UncertaintyPanel from "./UncertaintyPanel";

interface EvidenceItem {
  source_type: string;
  content: string;
  confidence: number;
  reason: string;
  source_name: string;
}

interface StructuredAnswer {
  answer: string;
  evidence: EvidenceItem[];
  confidence_score: number;
  doubt_reasons: string[];
  knowledge_gaps: string[];
  processing_path: string;
}

interface EvaluatorOutput {
  confidence: number;
  doubt: number;
  consistency: number;
  verdict: string;
  confidence_label: string;
  doubt_explanation: string;
  improvement_suggestion: string;
}

interface ResponseCardProps {
  content: string;
  confidence: number;
  doubt: number;
  verdict?: string;
  learningEvent?: boolean;
  numNeuronsActivated?: number;
  structuredAnswer?: StructuredAnswer | null;
  evaluatorOutput?: EvaluatorOutput | null;
}

const PATH_LABELS: Record<string, string> = {
  memory_only: "Solo memoria",
  "web+memory": "Web + Memoria",
  "file+memory": "File + Memoria",
  all: "Tutte le fonti",
  neural_only: "Solo rete neurale",
  knowledge_graph: "Knowledge Graph",
  conversational_turn: "Turno di conversazione",
};

const VERDICT_CONFIG: Record<string, { label: string; color: string; icon: string }> = {
  certain: { label: "CERTAIN", color: "text-green-400", icon: "✓" },
  probable: { label: "PROBABLE", color: "text-blue-400", icon: "~" },
  doubtful: { label: "DOUBTFUL", color: "text-yellow-400", icon: "?" },
  needs_verification: { label: "VERIFY", color: "text-red-400", icon: "!" },
};

export default function ResponseCard({
  content,
  confidence,
  doubt,
  verdict,
  learningEvent,
  numNeuronsActivated,
  structuredAnswer,
  evaluatorOutput,
}: ResponseCardProps) {
  const [copied, setCopied] = useState(false);
  const evidence = structuredAnswer?.evidence || [];
  const doubtReasons = structuredAnswer?.doubt_reasons || [];
  const knowledgeGaps = structuredAnswer?.knowledge_gaps || [];
  const improvementSuggestion = evaluatorOutput?.improvement_suggestion;
  const verdictCfg = verdict ? VERDICT_CONFIG[verdict] : null;

  const copyAnswer = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="glass rounded-2xl p-4 group">
      {/* Header row */}
      <div className="flex items-center gap-2 mb-3">
        <div className="relative w-5 h-5 shrink-0">
          <div className="absolute inset-0 rounded-full border border-primary/40 animate-ping opacity-30" />
          <div className="absolute inset-1 rounded-full bg-primary/20 border border-primary/50 flex items-center justify-center">
            <div className="w-1.5 h-1.5 rounded-full bg-primary" />
          </div>
        </div>
        <span className="text-2xs text-primary/60 font-mono">AEON</span>
        {learningEvent && (
          <span className="text-2xs text-secondary animate-pulse font-mono flex items-center gap-0.5">
            <span className="inline-block w-1 h-1 bg-secondary rounded-full" />
            LEARNING
          </span>
        )}
        {verdictCfg && (
          <span className={`text-2xs font-mono ${verdictCfg.color}`}>
            {verdictCfg.icon} {verdictCfg.label}
          </span>
        )}
        <ConfidenceBadge confidence={confidence} />
        {numNeuronsActivated != null && numNeuronsActivated > 0 && (
          <span className="text-2xs text-purple-400 font-mono" title="Neuroni attivati">
            ⚡{numNeuronsActivated}
          </span>
        )}
        {structuredAnswer?.processing_path && (
          <span className="text-2xs text-gray-600 font-mono ml-auto">
            {PATH_LABELS[structuredAnswer.processing_path] || structuredAnswer.processing_path}
          </span>
        )}
        <button
          onClick={copyAnswer}
          title="Copia la risposta"
          className={`ml-2 px-2 py-0.5 rounded text-2xs font-mono border transition-colors ${
            copied
              ? "bg-green-500/20 text-green-400 border-green-500/40"
              : "text-gray-500 border-white/10 hover:text-gray-300 hover:border-white/25"
          }`}
        >
          {copied ? "✓ COPIATO" : "⧉ COPIA"}
        </button>
      </div>

      {/* Main content — rendered as markdown */}
      <div className="response-markdown text-sm leading-relaxed">
        <ReactMarkdown
          components={{
            h1: ({ children }) => (
              <h3 className="text-base font-semibold text-gray-100 mt-3 mb-1.5">{children}</h3>
            ),
            h2: ({ children }) => (
              <h3 className="text-base font-semibold text-gray-100 mt-3 mb-1.5">{children}</h3>
            ),
            h3: ({ children }) => (
              <h4 className="text-sm font-semibold text-gray-200 mt-2 mb-1">{children}</h4>
            ),
            p: ({ children }) => (
              <p className="text-gray-300 mb-2 last:mb-0 leading-relaxed">{children}</p>
            ),
            strong: ({ children }) => (
              <strong className="text-primary font-semibold">{children}</strong>
            ),
            em: ({ children }) => (
              <em className="text-gray-400 italic">{children}</em>
            ),
            ul: ({ children }) => (
              <ul className="space-y-1 my-2 ml-1">{children}</ul>
            ),
            ol: ({ children }) => (
              <ol className="space-y-1 my-2 ml-4 list-decimal">{children}</ol>
            ),
            li: ({ children }) => (
              <li className="text-gray-300 flex items-start gap-1.5">
                <span className="text-primary/60 mt-0.5 shrink-0">•</span>
                <span>{children}</span>
              </li>
            ),
            code: ({ children, className }) => {
              const isBlock = className?.includes("language-");
              if (isBlock) {
                return (
                  <pre className="bg-dark-light rounded-lg p-3 my-2 overflow-x-auto border border-white/5">
                    <code className="text-xs font-mono text-gray-300">{children}</code>
                  </pre>
                );
              }
              return (
                <code className="bg-dark-light px-1.5 py-0.5 rounded text-xs font-mono text-primary/80 border border-white/5">
                  {children}
                </code>
              );
            },
            blockquote: ({ children }) => (
              <blockquote className="border-l-2 border-yellow-400/40 pl-3 my-2 text-gray-400 italic text-[13px]">
                {children}
              </blockquote>
            ),
            hr: () => (
              <hr className="border-white/5 my-3" />
            ),
            a: ({ href, children }) => (
              <a href={href} className="text-primary hover:text-primary/80 underline underline-offset-2" target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ),
          }}
        >
          {content}
        </ReactMarkdown>
      </div>

      {/* Signal bar */}
      <div className="mt-3 pt-3 border-t border-white/5 space-y-2">
        <div className="flex items-center gap-2">
          <div className="flex-1 h-1.5 bg-dark-light rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${(confidence * 100).toFixed(0)}%`,
                background: confidence > 0.6
                  ? "linear-gradient(90deg, #00d4aa, #00a88a)"
                  : confidence > 0.3
                  ? "linear-gradient(90deg, #f59e0b, #d97706)"
                  : "linear-gradient(90deg, #ef4444, #dc2626)",
              }}
            />
          </div>
          <span className="text-2xs font-mono text-gray-500 min-w-[3rem] text-right">
            {(confidence * 100).toFixed(0)}%
          </span>
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          <span className="text-2xs font-mono text-primary">
            signal: <span className="text-gray-300">{(confidence * 100).toFixed(0)}%</span>
          </span>
          <span className="text-2xs font-mono text-purple-400">
            explore: <span className="text-gray-300">{((1 - (doubt ?? 0)) * 100).toFixed(0)}%</span>
          </span>
          {numNeuronsActivated != null && numNeuronsActivated > 0 && (
            <span className="text-2xs font-mono text-purple-400">
              neurons: <span className="text-gray-300">{numNeuronsActivated}</span>
            </span>
          )}
        </div>
      </div>

      <EvidenceAccordion evidence={evidence} />

      <UncertaintyPanel
        doubtReasons={doubtReasons}
        knowledgeGaps={knowledgeGaps}
        doubtScore={doubt}
        improvementSuggestion={improvementSuggestion}
      />
    </div>
  );
}
