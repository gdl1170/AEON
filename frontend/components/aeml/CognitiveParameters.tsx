import { EvolutionStatus } from "./AeonEvolutionAPI";

interface Props {
  status: EvolutionStatus | null;
}

const PARAM_LABELS: Record<string, string> = {
  reasoning: "Reasoning",
  learning: "Learning",
  memory: "Memory",
  knowledge: "Knowledge",
  adaptation: "Adaptation",
  self_reflection: "Self Reflection",
  autonomy: "Autonomy",
  social_intelligence: "Social Intelligence",
  decision_reliability: "Decision Reliability",
  security_maturity: "Security Maturity",
};

export default function CognitiveParameters({ status }: Props) {
  const params = status?.parameters ?? {};
  const entries = Object.entries(PARAM_LABELS);

  return (
    <div className="glass border border-white/10 rounded-xl p-4">
      <h2 className="text-sm font-semibold text-white mb-3">Cognitive Parameters</h2>
      <div className="space-y-1.5">
        {entries.map(([key, label]) => {
          const val = params[key] ?? 0;
          const color = val >= 85 ? "bg-green-500" : val >= 70 ? "bg-yellow-500" : "bg-red-500";
          return (
            <div key={key}>
              <div className="flex justify-between text-[10px] mb-0.5">
                <span className="text-gray-400">{label}</span>
                <span className={`font-mono ${val >= 70 ? "text-gray-300" : "text-red-400"}`}>
                  {val.toFixed(0)}%
                </span>
              </div>
              <div className="w-full bg-gray-800 rounded-full h-2 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${color}`}
                  style={{ width: `${Math.min(100, Math.max(0, val))}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
