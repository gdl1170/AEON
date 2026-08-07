interface ConfidenceBadgeProps {
  confidence: number;
  label?: string;
}

const COLOR_MAP = {
  high: { bg: "bg-green-500/20", text: "text-green-400", border: "border-green-500/30", icon: "🟢" },
  medium: { bg: "bg-yellow-500/20", text: "text-yellow-400", border: "border-yellow-500/30", icon: "🟡" },
  low: { bg: "bg-red-500/20", text: "text-red-400", border: "border-red-500/30", icon: "🔴" },
};

function getLevel(confidence: number) {
  if (confidence > 0.8) return "high";
  if (confidence > 0.5) return "medium";
  return "low";
}

export default function ConfidenceBadge({ confidence, label }: ConfidenceBadgeProps) {
  const level = getLevel(confidence);
  const colors = COLOR_MAP[level];
  const pct = (confidence * 100).toFixed(0);
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-medium ${colors.bg} ${colors.text} ${colors.border} border`}
      title={`Confidenza: ${pct}% (${level})`}
    >
      <span>{colors.icon}</span>
      <span>{label || `${pct}%`}</span>
    </span>
  );
}
