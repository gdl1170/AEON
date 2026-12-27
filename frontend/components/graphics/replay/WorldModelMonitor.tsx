import { useEffect, useState } from "react";
import { api } from "../../../lib/api";
import { useNeuralStore } from "../../../stores/neuralStore";
import { visibleInterval } from "../../../lib/polling";

interface RealityState {
  state?: {
    total_observations?: number;
    active_hypotheses?: number;
    alignment_score?: number;
    world_model_confidence?: number;
    epistemic_index?: number;
    predictive_errors?: number;
    stability_plasticity?: number;
    concept_revisions?: number;
  };
  active_hypotheses?: { statement?: string; confidence?: number }[];
  recent_revisions?: unknown[];
}

interface Alignment {
  alignment_score?: number;
  epistemic_index?: number;
  world_model_confidence?: number;
  total_observations?: number;
  concept_revisions?: number;
}

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0));
}

function Gauge({ value, label, color, sub }: { value: number; label: string; color: string; sub?: string }) {
  const v = clamp01(value);
  const r = 42;
  const cx = 60;
  const cy = 58;
  // Semi-circular gauge. pathLength=100 makes strokeDasharray units match the
  // percentage directly; the arc fills from the left end over the top.
  const dash = `${(v * 100).toFixed(1)} 100`;
  return (
    <div className="glass rounded-xl px-4 py-3 border border-white/10 flex flex-col items-center">
      <svg width={120} height={80} viewBox="0 0 120 80">
        <path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
          fill="none"
          stroke="rgba(255,255,255,0.08)"
          strokeWidth={7}
          strokeLinecap="round"
          pathLength={100}
        />
        <path
          d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
          fill="none"
          stroke={color}
          strokeWidth={7}
          strokeLinecap="round"
          strokeDasharray={dash}
          pathLength={100}
          opacity={0.85}
        />
        <text x={cx} y={cy + 4} textAnchor="middle" fill={`${color}`} fontSize={20} fontWeight={700} fontFamily="JetBrains Mono, monospace">
          {(v * 100).toFixed(0)}%
        </text>
      </svg>
      <div className="text-2xs text-gray-300">{label}</div>
      {sub && <div className="text-2xs text-gray-600 mt-0.5">{sub}</div>}
    </div>
  );
}

function Stat({ label, value, color }: { label: string; value: string | number; color?: string }) {
  return (
    <div className="glass rounded-xl px-4 py-3 border border-white/10">
      <div className="text-2xs text-gray-500 uppercase tracking-wider">{label}</div>
      <div className={`text-xl font-bold font-mono mt-1 ${color || "text-onglass"}`}>{value}</div>
    </div>
  );
}

export default function WorldModelMonitor() {
  const [state, setState] = useState<RealityState>({});
  const [align, setAlign] = useState<Alignment>({});
  const [error, setError] = useState<string | null>(null);

  const simulations = useNeuralStore((s) => s.metrics.reasoning.simulations || 0);
  const validations = useNeuralStore((s) => s.metrics.reasoning.validations || 0);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const [a, b] = await Promise.all([
          api("/api/v1/reality/state"),
          api("/api/v1/reality/alignment"),
        ]);
        if (!alive) return;
        if (a.ok) setState(await a.json());
        if (b.ok) setAlign(await b.json());
      } catch {
        if (alive) setError("world model endpoints unavailable");
      }
    };
    load();
    const id = visibleInterval(load, 2500);
    return () => { alive = false; clearInterval(id); };
  }, []);

  const st = state.state || {};
  const confidence = st.world_model_confidence ?? align.world_model_confidence ?? 0.5;
  const alignment = st.alignment_score ?? align.alignment_score ?? 0.5;
  const prediction = clamp01(1 - (st.predictive_errors ?? 0)) * 0.5 + confidence * 0.5;
  const epistemic = st.epistemic_index ?? align.epistemic_index ?? 0.5;
  const stability = st.stability_plasticity ?? 0.5;
  const hyps = state.active_hypotheses || [];

  return (
    <div className="absolute inset-0 p-4 overflow-y-auto scrollbar-thin">
      {error && (
        <div className="mb-2 text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
          {error} — using live SSE metrics only.
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-3 md:grid-cols-2">
        <Gauge value={confidence} label="World Model Confidence" color="#38bdf8" sub="internal world-model" />
        <Gauge value={alignment} label="Reality Alignment" color="#34d399" sub="prediction vs observation" />
        <Gauge value={prediction} label="Prediction Score" color="#e879f9" sub="1 − error · blend confidence" />
        <Gauge value={epistemic} label="Epistemic Index" color="#fbbf24" sub="uncertainty calibration" />
        <Gauge value={stability} label="Stability / Plasticity" color="#a78bfa" sub="balance" />
        <Stat label="Total Observations" value={st.total_observations ?? align.total_observations ?? 0} color="text-cyan-400" />
        <Stat label="Concept Revisions" value={st.concept_revisions ?? align.concept_revisions ?? 0} color="text-orange-400" />
        <Stat label="Simulations (live)" value={simulations} color="text-violet-400" />
        <Stat label="Validations (live)" value={validations} color="text-emerald-400" />
      </div>

      <div className="mt-4 glass rounded-xl px-4 py-3 border border-white/10">
        <div className="text-2xs uppercase tracking-wider text-gray-500 mb-2">
          Active Hypotheses ({st.active_hypotheses ?? hyps.length})
        </div>
        {hyps.length === 0 ? (
          <div className="text-2xs text-gray-600">no hypotheses tested yet</div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {hyps.slice(0, 12).map((h, i) => (
              <span key={i} className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 text-2xs">
                <span className="text-gray-300 max-w-[220px] truncate">{h.statement || `hypothesis ${i + 1}`}</span>
                <span className={`font-mono ${(h.confidence ?? 0) > 0.7 ? "text-emerald-400" : "text-amber-400"}`}>
                  {((h.confidence ?? 0) * 100).toFixed(0)}%
                </span>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}