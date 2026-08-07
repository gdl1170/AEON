export type ModuleId =
  | "perception"
  | "language"
  | "memory"
  | "reasoning"
  | "simulation"
  | "decision"
  | "validation"
  | "learning"
  | "meta"
  | "identity"
  | "evolution";

export interface CognitiveModule {
  id: ModuleId;
  label: string;
  color: string;
  baseRadius: number;
}

export const COGNITIVE_MODULES: CognitiveModule[] = [
  { id: "perception", label: "Perception", color: "#38bdf8", baseRadius: 1.0 },
  { id: "language", label: "Language", color: "#fb7185", baseRadius: 1.0 },
  { id: "memory", label: "Memory", color: "#f59e0b", baseRadius: 1.0 },
  { id: "reasoning", label: "Reasoning", color: "#a78bfa", baseRadius: 1.0 },
  { id: "simulation", label: "Simulation", color: "#e879f9", baseRadius: 0.95 },
  { id: "decision", label: "Decision", color: "#2dd4bf", baseRadius: 0.95 },
  { id: "validation", label: "Validation", color: "#34d399", baseRadius: 0.9 },
  { id: "learning", label: "Learning", color: "#fbbf24", baseRadius: 0.9 },
  { id: "meta", label: "Meta Cognition", color: "#c084fc", baseRadius: 0.85 },
  { id: "identity", label: "Identity", color: "#4ade80", baseRadius: 0.85 },
  { id: "evolution", label: "Evolution", color: "#fb923c", baseRadius: 0.85 },
];

const MODULE_BY_ID = new Map<string, CognitiveModule>(
  COGNITIVE_MODULES.map((m) => [m.id, m]),
);

export function getModule(id: ModuleId): CognitiveModule {
  return MODULE_BY_ID.get(id) || COGNITIVE_MODULES[0];
}

export interface ObservableEvent {
  module_name?: string;
  cognitive_region?: string;
  event_type?: string;
}

/**
 * Best-effort mapping from observatory telemetry (module / region / event
 * type) onto the 11 canonical cognitive modules of the AEON model. Purely
 * cosmetic: unknown or observability-internal events are dropped.
 */
export function mapEventToModule(e: ObservableEvent): ModuleId | null {
  const s = [
    e.module_name || "",
    e.cognitive_region || "",
    e.event_type || "",
  ]
    .join(" ")
    .toLowerCase();
  if (!s) return null;

  // Drop observability-internal noise (Neural Observatory / metrics engine).
  if (/\bobserv\b|cognitiv.{0,20}(observ|metric)|neuro.?observ|metric/.test(s)) {
    return null;
  }

  // Runtime liveness heartbeat: the system monitoring itself is meta-cognition,
  // so keep it visible on the graphs (subtle periodic pulse) instead of dropping it.
  if (/system\.tick|runtime_heartbeat|system\.heartbeat/.test(s)) return "meta";

  // Real backend regions / engine modules whose names differ from the
  // canonical modules. Resolved first so genuine activity is not dropped and
  // goal/generation modules don't fall through to the language catch-all.
  if (/goal|autonom|decis|evaluat|select|choice|router|route|priorit/.test(s)) return "decision";
  if (/experience|concept.?(form|creat|updat)|knowledge_extraction|entity.?recogn|knowledge.?generat/.test(s)) return "learning";
  if (/attention|global.?workspace/.test(s)) return "meta";

  // Canonical module mapping.
  if (/\bidentity\b|self_model|self.?image|narrative/.test(s)) return "identity";
  if (/meta.?cogn|metacogn|introspect|self.?monitor|reflection/.test(s)) return "meta";
  if (/evolut|lineage|adapt|emergen/.test(s)) return "evolution";
  if (/learn|acquisit|knowledge|hebbian|curios/.test(s)) return "learning";
  if (/validat|correct|critic|verif|refut|confirm|inconsisten/.test(s)) return "validation";
  if (/simulat|world.?model|counterfactual|imag(in|e)|mental.?model|predict/.test(s)) return "simulation";
  if (/thought|conclu|reason|infer|deduc|logic|abduc|analog|entail|proof/.test(s)) return "reasoning";
  if (/memor|retriev|recall|store|episodic|hippocamp|consolidat|replay|semantic/.test(s)) return "memory";
  if (/percept|sensor|scanner|input|aud|vis(ion|ual)?|cognitiv.{0,8}engin|file_parser/.test(s)) return "perception";
  if (/lingu|language|nlp|lexic|phonem|morph|utter|text|respond|composer|response.?gener/.test(s)) return "language";
  return null;
}

/** Fibonacci-sphere point distribution: stable, deterministic layout. */
export function fibonacciSphere(count: number, radius: number): [number, number, number][] {
  const points: [number, number, number][] = [];
  if (count === 1) return [[0, 0, radius]];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < count; i++) {
    const y = 1 - (i / (count - 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i;
    points.push([
      Math.cos(theta) * r * radius,
      y * radius,
      Math.sin(theta) * r * radius,
    ]);
  }
  return points;
}
