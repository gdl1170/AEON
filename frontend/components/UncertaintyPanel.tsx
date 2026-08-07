import { useState } from "react";

interface UncertaintyPanelProps {
  doubtReasons: string[];
  knowledgeGaps: string[];
  doubtScore: number;
  improvementSuggestion?: string;
}

export default function UncertaintyPanel({
  doubtReasons,
  knowledgeGaps,
  doubtScore,
  improvementSuggestion,
}: UncertaintyPanelProps) {
  const [open, setOpen] = useState(false);

  const hasContent =
    (doubtReasons && doubtReasons.length > 0) ||
    (knowledgeGaps && knowledgeGaps.length > 0) ||
    improvementSuggestion;

  if (!hasContent || doubtScore < 0.3) return null;

  return (
    <div className="mt-2 border-t border-white/5 pt-2">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 text-[10px] text-yellow-400/70 hover:text-yellow-400 transition-colors w-full"
      >
        <span className="font-mono">{open ? "▼" : "▶"}</span>
        <span>Esplorazione attiva (capacità: {Math.round((1 - doubtScore) * 100)}%)</span>
      </button>
      {open && (
        <div className="mt-2 space-y-2 pl-3">
          {doubtReasons && doubtReasons.length > 0 && (
            <div>
              <div className="text-[9px] text-gray-500 uppercase tracking-wide mb-1">Perché non sono sicuro</div>
              <ul className="space-y-1">
                {doubtReasons.map((reason, i) => (
                  <li key={i} className="text-[11px] text-gray-400 flex items-start gap-1.5">
                    <span className="text-yellow-400/60 mt-0.5">•</span>
                    {reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {knowledgeGaps && knowledgeGaps.length > 0 && (
            <div>
              <div className="text-[9px] text-gray-500 uppercase tracking-wide mb-1">Lacune di conoscenza</div>
              <ul className="space-y-1">
                {knowledgeGaps.map((gap, i) => (
                  <li key={i} className="text-[11px] text-gray-400 flex items-start gap-1.5">
                    <span className="text-red-400/60 mt-0.5">•</span>
                    {gap}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {improvementSuggestion && (
            <div className="bg-blue-500/10 border border-blue-500/20 rounded-lg p-2">
              <div className="text-[9px] text-blue-400 uppercase tracking-wide mb-0.5">Suggerimento</div>
              <p className="text-[11px] text-gray-300">{improvementSuggestion}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
