import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

interface FuncNetwork {
  name: string;
  neuron_count: number;
  specialization: string;
  coherence: number;
  activation_count: number;
  avg_utility: number;
}

interface SpecData {
  functional_networks: FuncNetwork[];
  metrics: {
    total_networks: number;
    specializations: Record<string, number>;
  };
}

interface PlasticityMetrics {
  global_plasticity: number;
  global_coherence: number;
  emergence_rate: number;
  specialization_index: number;
  connection_density: number;
  avg_synaptic_weight: number;
}

interface SubstrateState {
  specialization: SpecData;
  plasticity: { metrics: PlasticityMetrics };
  engine_substrate: {
    neuron_count: number;
    connection_count: number;
    mean_activation: number;
    mean_confidence: number;
    specializations: Record<string, number>;
  };
}

export default function NeuralSubstrateDashboard() {
  const [data, setData] = useState<SubstrateState | null>(null);

  const fetchAll = async () => {
    try {
      const res = await api("/api/v1/substrate/state");
      setData(await res.json());
    } catch {
      /* offline */
    }
  };

  useEffect(() => {
    fetchAll();
    const interval = visibleInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, []);

  const eng = data?.engine_substrate;
  const plast = data?.plasticity?.metrics;
  const spec = data?.specialization;

  return (
    <div className="p-4 sm:p-6 space-y-6">
      <h2 className="text-lg font-semibold tracking-tight text-white">Neural Cognitive Substrate</h2>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Neurons", value: eng?.neuron_count ?? 0 },
          { label: "Connections", value: eng?.connection_count ?? 0 },
          { label: "Mean Activation", value: ((eng?.mean_activation ?? 0) * 100).toFixed(0), unit: "%" },
          { label: "Mean Confidence", value: ((eng?.mean_confidence ?? 0) * 100).toFixed(0), unit: "%" },
          { label: "Plasticity", value: ((plast?.global_plasticity ?? 0) * 100).toFixed(0), unit: "%" },
          { label: "Coherence", value: ((plast?.global_coherence ?? 0) * 100).toFixed(0), unit: "%" },
          { label: "Emergence", value: ((plast?.emergence_rate ?? 0) * 100).toFixed(0), unit: "%" },
          { label: "Spec. Index", value: ((plast?.specialization_index ?? 0) * 100).toFixed(0), unit: "%" },
        ].map((m) => (
          <div key={m.label} className="glass p-4 rounded-xl text-center">
            <div className="text-2xl font-bold text-primary">{m.value}{m.unit ?? ""}</div>
            <div className="text-2xs text-gray-500 mt-1">{m.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">
            Functional Networks ({spec?.functional_networks?.length ?? 0})
          </h3>
          <div className="space-y-1 max-h-60 overflow-auto">
            {(spec?.functional_networks ?? []).length === 0 && (
              <div className="text-2xs text-gray-500">No functional networks yet</div>
            )}
            {(spec?.functional_networks ?? []).map((fn) => (
              <div key={fn.name} className="bg-white/5 rounded-lg p-2">
                <div className="flex justify-between">
                  <span className="text-xs text-white">{fn.name}</span>
                  <span className="text-2xs text-primary">{fn.specialization}</span>
                </div>
                <div className="text-2xs text-gray-500 mt-1">
                  {fn.neuron_count} neurons · coherence: {fn.coherence} ·
                  utility: {fn.avg_utility}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Neuron Specializations</h3>
          <div className="space-y-1 max-h-60 overflow-auto">
            {eng?.specializations &&
              Object.entries(eng.specializations).map(([spec, count]) => (
                <div key={spec} className="bg-white/5 rounded-lg p-2 flex justify-between">
                  <span className="text-xs text-white">{spec}</span>
                  <span className="text-2xs text-gray-500">{count as number} neurons</span>
                </div>
              ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-2">Plasticity Metrics</h3>
          <div className="space-y-1 text-2xs">
            <div className="flex justify-between"><span className="text-gray-400">Connection Density</span><span>{((plast?.connection_density ?? 0) * 100).toFixed(1)}%</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Avg Synaptic Weight</span><span>{(plast?.avg_synaptic_weight ?? 0).toFixed(3)}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Pruning Rate</span><span>{((plast as any)?.pruning_rate ?? 0).toFixed(3)}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Creation Rate</span><span>{((plast as any)?.creation_rate ?? 0).toFixed(3)}</span></div>
          </div>
        </div>
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-2">Functional Networks by Type</h3>
          <div className="space-y-1 text-2xs">
            {spec?.metrics?.specializations &&
              Object.entries(spec.metrics.specializations).map(([s, c]) => (
                <div key={s} className="flex justify-between">
                  <span className="text-gray-400">{s}</span>
                  <span>{c as number}</span>
                </div>
              ))}
          </div>
        </div>
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-2">Substrate State</h3>
          <div className="space-y-1 text-2xs">
            <div className="flex justify-between"><span className="text-gray-400">Networks</span><span>{spec?.metrics?.total_networks ?? 0}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">State Norm</span><span>{((eng as any)?.mean_state_norm ?? 0).toFixed(2)}</span></div>
          </div>
        </div>
      </div>

      {data && (
        <details className="glass p-4 rounded-xl">
          <summary className="text-sm font-semibold text-white cursor-pointer">Raw State</summary>
          <pre className="text-2xs text-gray-400 mt-2 overflow-auto max-h-60">
            {JSON.stringify(data, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}
