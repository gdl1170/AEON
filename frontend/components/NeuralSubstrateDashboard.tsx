import { useEffect, useState } from "react";
import { api } from "../lib/api";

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
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, []);

  const eng = data?.engine_substrate;
  const plast = data?.plasticity?.metrics;
  const spec = data?.specialization;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-blue-600 flex items-center justify-center text-sm font-bold">S</div>
          <div>
            <h1 className="text-xl font-bold">Neural Substrate</h1>
            <p className="text-xs text-gray-400">Neural Layer Substrate</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? 'Connected' : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-4 gap-4">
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
          <div key={m.label} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
            <div className="text-2xl font-bold text-primary">{m.value}{m.unit ?? ""}</div>
            <div className="text-[10px] text-gray-500 mt-1">{m.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">
            Functional Networks ({spec?.functional_networks?.length ?? 0})
          </h3>
          <div className="space-y-1 max-h-60 overflow-auto">
            {(spec?.functional_networks ?? []).length === 0 && (
              <div className="text-[10px] text-gray-500">No functional networks yet</div>
            )}
            {(spec?.functional_networks ?? []).map((fn) => (
              <div key={fn.name} className="bg-white/5 rounded-lg p-2">
                <div className="flex justify-between">
                  <span className="text-xs text-white">{fn.name}</span>
                  <span className="text-[9px] text-primary">{fn.specialization}</span>
                </div>
                <div className="text-[9px] text-gray-500 mt-1">
                  {fn.neuron_count} neurons · coherence: {fn.coherence} ·
                  utility: {fn.avg_utility}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Neuron Specializations</h3>
          <div className="space-y-1 max-h-60 overflow-auto">
            {eng?.specializations &&
              Object.entries(eng.specializations).map(([spec, count]) => (
                <div key={spec} className="bg-white/5 rounded-lg p-2 flex justify-between">
                  <span className="text-xs text-white">{spec}</span>
                  <span className="text-[9px] text-gray-500">{count as number} neurons</span>
                </div>
              ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-2">Plasticity Metrics</h3>
          <div className="space-y-1 text-[10px]">
            <div className="flex justify-between"><span className="text-gray-400">Connection Density</span><span>{((plast?.connection_density ?? 0) * 100).toFixed(1)}%</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Avg Synaptic Weight</span><span>{(plast?.avg_synaptic_weight ?? 0).toFixed(3)}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Pruning Rate</span><span>{((plast as any)?.pruning_rate ?? 0).toFixed(3)}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">Creation Rate</span><span>{((plast as any)?.creation_rate ?? 0).toFixed(3)}</span></div>
          </div>
        </div>
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-2">Specialization Metrics</h3>
          <div className="space-y-1 text-[10px]">
            {spec?.metrics?.specializations &&
              Object.entries(spec.metrics.specializations).map(([s, c]) => (
                <div key={s} className="flex justify-between">
                  <span className="text-gray-400">{s}</span>
                  <span>{c as number}</span>
                </div>
              ))}
          </div>
        </div>
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-2">Substrate State</h3>
          <div className="space-y-1 text-[10px]">
            <div className="flex justify-between"><span className="text-gray-400">Networks</span><span>{spec?.metrics?.total_networks ?? 0}</span></div>
            <div className="flex justify-between"><span className="text-gray-400">State Norm</span><span>{((eng as any)?.mean_state_norm ?? 0).toFixed(2)}</span></div>
          </div>
        </div>
      </div>

      {data && (
        <details className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <summary className="text-sm font-semibold text-gray-300 cursor-pointer">Raw State</summary>
          <pre className="text-[10px] text-gray-400 mt-2 overflow-auto max-h-60">
            {JSON.stringify(data, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}
