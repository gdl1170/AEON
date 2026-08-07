import { useState } from "react";
import { api } from "../lib/api";
import { useLanguage } from "../contexts/LanguageContext";

interface ReplayEvent {
  id: string;
  timestamp: number;
  component: string;
  event_type: string;
  impact_score: number;
  age: number;
  summary: string;
}

interface ReplayStep {
  step: string;
  label: string;
  icon: string;
  count: number;
  events_data: ReplayEvent[];
}

interface ReplayData {
  response_id: string;
  steps: ReplayStep[];
  total_events: number;
}

const STEP_ICONS: Record<string, string> = {
  question: "?",
  language: "A",
  concept: "●",
  knowledge: "K",
  ontology: "◈",
  reasoning: "→",
  verify: "✓",
  response: "R",
  memory: "M",
  cognitive: "◆",
};

const STEP_COLORS: Record<string, string> = {
  question: "border-l-blue-500",
  language: "border-l-emerald-500",
  concept: "border-l-purple-500",
  knowledge: "border-l-amber-500",
  ontology: "border-l-cyan-500",
  reasoning: "border-l-orange-500",
  verify: "border-l-green-500",
  response: "border-l-pink-500",
  memory: "border-l-indigo-500",
  cognitive: "border-l-violet-500",
};

export default function CognitiveReplay({ onClose }: { onClose?: () => void }) {
  const { t } = useLanguage();
  const [responseId, setResponseId] = useState("");
  const [replay, setReplay] = useState<ReplayData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [expandedStep, setExpandedStep] = useState<string | null>(null);

  const fetchReplay = async () => {
    if (!responseId.trim()) return;
    setLoading(true);
    setError("");
    setReplay(null);
    try {
      const res = await api(`/api/v1/observatory/replay/${responseId.trim()}`);
      if (res.ok) setReplay(await res.json());
      else setError(t.observatory.responseNotFound);
    } catch {
      setError(t.observatory.fetchFailed);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <input
          value={responseId}
          onChange={(e) => setResponseId(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && fetchReplay()}
          placeholder={t.observatory.replayPlaceholder}
          className="flex-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-primary/50"
        />
        <button onClick={fetchReplay} disabled={loading || !responseId.trim()}
          className="px-3 py-2 rounded-lg bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 text-xs font-semibold disabled:opacity-40 transition-all">
          {loading ? t.observatory.loading : t.observatory.replay}
        </button>
      </div>

      {error && <div className="text-[11px] text-red-400">{error}</div>}

      {replay && (
        <div className="space-y-1">
          <div className="text-[10px] text-gray-500 mb-2">
            {t.observatory.response} <span className="text-gray-300 font-mono">{replay.response_id}</span>
            {" · "}{replay.total_events} {t.observatory.events}
          </div>
          <div className="relative">
            <div className="absolute left-[11px] top-2 bottom-2 w-0.5 bg-white/10" />
            {replay.steps.filter(s => s.count > 0 || s.step === "question").map((step) => (
              <div key={step.step} className="relative pl-8 pb-2">
                <div className={`absolute left-1 w-5 h-5 rounded-full flex items-center justify-center text-[9px] font-bold border border-white/10 bg-gray-900 ${STEP_COLORS[step.icon]?.replace("border-l-", "border-") || "border-gray-600"} ${step.count === 0 ? "opacity-40" : ""}`}>
                  {STEP_ICONS[step.icon] || "·"}
                </div>
                <div
                  className={`border-l-2 pl-3 py-1.5 rounded-r-lg bg-white/[0.02] cursor-pointer hover:bg-white/[0.05] transition-all ${STEP_COLORS[step.icon] || "border-l-gray-600"} ${step.count === 0 ? "opacity-40" : ""}`}
                  onClick={() => setExpandedStep(expandedStep === step.step ? null : step.step)}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] text-gray-200 font-medium">{step.label}</span>
                    <span className="text-[9px] text-gray-500 font-mono">{step.count} {t.observatory.events}</span>
                  </div>
                  {step.count > 0 && (
                    <div className="text-[10px] text-gray-500 mt-0.5">
                      {step.events_data.slice(0, 2).map(e => e.summary).join(", ")}
                    </div>
                  )}
                  {expandedStep === step.step && step.events_data.length > 0 && (
                    <div className="mt-2 space-y-1 pt-2 border-t border-white/5">
                      {step.events_data.map((e) => (
                        <div key={e.id} className="text-[9px] text-gray-400 flex items-start gap-2">
                          <span className="text-gray-600 font-mono shrink-0">{e.event_type.split("_").pop()}</span>
                          <span className="flex-1">{e.summary}</span>
                          <span className="text-gray-600 shrink-0">{(e.age / 60).toFixed(0)}m</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
