import { useState } from "react";

interface EvidenceItem {
  source_type: string;
  content: string;
  confidence: number;
  reason: string;
  source_name: string;
}

interface EvidenceAccordionProps {
  evidence: EvidenceItem[];
}

const SOURCE_ICONS: Record<string, string> = {
  memory_ephemeral: "🧠",
  memory_consolidated: "💎",
  web: "🌐",
  file: "📄",
  neural: "⚡",
};

const SOURCE_LABELS: Record<string, string> = {
  memory_ephemeral: "Memoria Breve",
  memory_consolidated: "Memoria Lunga",
  web: "Scansione Web",
  file: "Documento",
  neural: "Rete Neurale",
};

export default function EvidenceAccordion({ evidence }: EvidenceAccordionProps) {
  const [open, setOpen] = useState(false);

  if (!evidence || evidence.length === 0) return null;

  const topEvidence = evidence.slice(0, 3);

  return (
    <div className="mt-3 border-t border-white/5 pt-3">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 text-[10px] text-gray-500 hover:text-gray-300 transition-colors w-full"
      >
        <span className="font-mono">{open ? "▼" : "▶"}</span>
        <span>Fonti consultate ({evidence.length})</span>
        <div className="flex gap-1 ml-auto">
          {topEvidence.map((e, i) => (
            <span key={i} className="text-[9px] opacity-60" title={e.source_name}>
              {SOURCE_ICONS[e.source_type] || "📌"}
            </span>
          ))}
        </div>
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          {evidence.map((item, i) => (
            <div key={i} className="bg-white/5 rounded-lg p-2.5 text-[11px]">
              <div className="flex items-center gap-1.5 mb-1">
                <span>{SOURCE_ICONS[item.source_type] || "📌"}</span>
                <span className="text-gray-400 font-medium text-[10px] uppercase tracking-wide">
                  {SOURCE_LABELS[item.source_type] || item.source_type}
                </span>
                <span
                  className={`ml-auto text-[9px] font-mono ${
                    item.confidence > 0.6 ? "text-green-400" : item.confidence > 0.3 ? "text-yellow-400" : "text-red-400"
                  }`}
                >
                  {Math.round(item.confidence * 100)}%
                </span>
              </div>
              <p className="text-gray-300 leading-relaxed mb-1">{item.content.slice(0, 200)}</p>
              <div className="flex items-center gap-2 text-[9px] text-gray-500">
                <span>Fonte: {item.source_name}</span>
                <span>·</span>
                <span>{item.reason}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
