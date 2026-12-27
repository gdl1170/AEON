import React, { useEffect, useState } from 'react';
import { useLiveRefresh } from "../../lib/polling";
import { authedFetch } from "../../lib/api";

const API_BASE = `${process.env.NEXT_PUBLIC_API_URL || ''}/api/v1`;

interface CapabilityItem {
  name: string;
  value: number;
}

const CapabilityBar: React.FC<{ name: string; value: number; color: string }> = ({ name, value, color }) => (
  <div className="mb-3">
    <div className="flex justify-between text-xs mb-1">
      <span className="text-gray-300 font-medium">{name}</span>
      <span className="text-gray-500 font-mono">{(value * 100).toFixed(0)}%</span>
    </div>
    <div className="h-2 bg-gray-700 rounded-full overflow-hidden">
      <div className={`h-full rounded-full ${color} transition-all duration-700`} style={{ width: `${value * 100}%` }} />
    </div>
  </div>
);

interface MetricDescriptor {
  valore: number | null;
  unita: string;
  popolazione: string;
  fonte: string;
  deprecata?: boolean;
  stato?: string;
}

const MetricRow: React.FC<{
  label: string;
  metric?: MetricDescriptor | null;
  accent?: string;
}> = ({ label, metric, accent = 'text-gray-300' }) => {
  // A zero with no producer must never be shown as a measured "0": the API
  // declares `stato: "non_misurato"` and the card renders that, not a number.
  const nonMisurato =
    !metric || metric.stato === 'non_misurato' || metric.valore === null || metric.valore === undefined;
  return (
    <div
      className="flex items-baseline justify-between gap-2 text-xs"
      title={metric ? `${metric.popolazione} · fonte: ${metric.fonte}` : undefined}
    >
      <span className="text-gray-500">
        {label}
        {metric?.deprecata ? (
          <span className="ml-1 text-2xs text-amber-400 uppercase">deprecata</span>
        ) : null}
      </span>
      <span className={`font-mono ${nonMisurato ? 'text-gray-600 italic' : accent}`}>
        {nonMisurato ? 'non misurato' : `${metric!.valore!.toLocaleString()} ${metric!.unita}`}
      </span>
    </div>
  );
};

const CognitiveCapabilities: React.FC = () => {
  const [dashboard, setDashboard] = useState<CapabilityItem[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [knowledge, setKnowledge] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  // Capabilities and the "what I learned" counts move as AEON learns.
  useLiveRefresh(async () => {
    try {
      const [dRes, hRes, kRes] = await Promise.all([
        authedFetch(`${API_BASE}/capabilities/dashboard`),
        authedFetch(`${API_BASE}/capabilities/history`),
        authedFetch(`${API_BASE}/knowledge/what-i-learned`),
      ]);
      if (dRes.ok) {
        const d = await dRes.json();
        setDashboard(d.dashboard || []);
      }
      if (hRes.ok) {
        const h = await hRes.json();
        setHistory(h.history || []);
      }
      if (kRes.ok) {
        setKnowledge(await kRes.json());
      }
    } catch { /* offline */ }
    setLoading(false);
  }, 8000);

  const capColors: Record<string, string> = {
    Reasoning: 'bg-violet-500',
    Simulation: 'bg-blue-500',
    Planning: 'bg-amber-500',
    Prediction: 'bg-cyan-500',
    Metacognition: 'bg-purple-500',
    Curiosity: 'bg-pink-500',
    'Transfer Learning': 'bg-teal-500',
    Explanation: 'bg-indigo-500',
    Creativity: 'bg-rose-500',
    Autonomy: 'bg-emerald-500',
    'Ethical Maturity': 'bg-orange-500',
  };

  if (loading) {
    return <div className="text-sm text-gray-500 text-center py-8">Loading capabilities...</div>;
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
        <h3 className="text-sm font-semibold text-white mb-4">Cognitive Capabilities</h3>
        <p className="text-2xs text-gray-500 mb-4 uppercase tracking-wider">How AEON thinks</p>
        {dashboard.map(item => (
          <CapabilityBar
            key={item.name}
            name={item.name}
            value={item.value}
            color={capColors[item.name] || 'bg-gray-500'}
          />
        ))}
      </div>

      <div className="space-y-4">
        <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
          <h3 className="text-sm font-semibold text-white mb-1">Knowledge Coverage</h3>
          <p className="text-2xs text-gray-500 mb-3 uppercase tracking-wider">What AEON knows</p>
          {knowledge ? (
            (() => {
              const m = (knowledge.metriche || {}) as Record<string, MetricDescriptor>;
              const mem = knowledge.memorie || {};
              return (
                <div className="space-y-3">
                  <div className="flex items-center gap-3">
                    <div className="text-3xl font-bold text-cyan-400">
                      {(knowledge.nodi_kg ?? 0).toLocaleString()}
                    </div>
                    <div className="text-xs text-gray-500 leading-relaxed">
                      nodi nel Knowledge Graph
                      <br />
                      <span className="text-green-400">
                        {(knowledge.nodi_verificati ?? 0).toLocaleString()}
                      </span>{' '}
                      verificati
                    </div>
                  </div>

                  {/* Population 1 — Knowledge Graph (nodi + archi) */}
                  <div className="border-t border-gray-700/40 pt-2 space-y-1">
                    <div className="text-2xs text-gray-600 uppercase tracking-wider mb-1">
                      Knowledge Graph
                    </div>
                    <MetricRow label="Nodi (totali)" metric={m.nodi_kg} accent="text-cyan-300" />
                    <MetricRow label="Nodi verificati" metric={m.nodi_verificati} accent="text-green-300" />
                    <MetricRow label="Archi (totali)" metric={m.archi_kg} />
                    <MetricRow label="Archi consolidati" metric={m.archi_consolidati} accent="text-green-300" />
                  </div>

                  {/* Population 2 — CandidateStore (distinct from nodes) */}
                  <div className="border-t border-gray-700/40 pt-2 space-y-1">
                    <div className="text-2xs text-gray-600 uppercase tracking-wider mb-1">
                      Candidati (CandidateStore)
                    </div>
                    <MetricRow label="Candidati totali" metric={m.candidati_totali} />
                    <MetricRow label="Validati" metric={m.candidati_validati} accent="text-green-300" />
                    <MetricRow
                      label="Validati con relazione"
                      metric={m.candidati_validati_con_relazione}
                    />
                    <MetricRow
                      label="Validati senza relazione"
                      metric={m.candidati_validati_senza_relazione}
                    />
                    <MetricRow
                      label="Archi con candidato non piu validato"
                      metric={m.archi_riferenti_candidati_non_validati}
                    />
                    <MetricRow label="Duplicati fra candidati" metric={m.duplicati_fra_candidati} />
                  </div>

                  {/* Population 3 — memory stores (named explicitly) */}
                  <div className="border-t border-gray-700/40 pt-2 space-y-1">
                    <div className="text-2xs text-gray-600 uppercase tracking-wider mb-1">
                      Memorie
                    </div>
                    <MetricRow label="Eventi episodici (EpisodicMemory)" metric={m.eventi_episodici} />
                    <MetricRow
                      label="Finestra evolutiva (EvolutionaryMemory)"
                      metric={m.elementi_finestra_evolutiva}
                    />
                    <MetricRow label="Nuove osservazioni" metric={m.osservazioni_nuove} />
                    <MetricRow label="Inferenze" metric={m.inferenze} />
                    {mem.episodica?.store ? (
                      <div className="text-2xs text-gray-600 leading-snug">
                        {mem.episodica.store} = eventi osservati ·{' '}
                        {mem.evolutiva?.store} = popolazione della finestra evolutiva (
                        {(mem.evolutiva?.elementi_finestra ?? 0).toLocaleString()})
                      </div>
                    ) : null}
                  </div>

                  <div className="border-t border-gray-700/40 pt-2">
                    <MetricRow
                      label="Duplicati collassati (legacy)"
                      metric={m.duplicati_collassati}
                    />
                  </div>
                </div>
              );
            })()
          ) : (
            <div className="flex items-center gap-3">
              <div className="text-3xl font-bold text-cyan-400">--</div>
              <div className="text-xs text-gray-500">Dati reali non disponibili</div>
            </div>
          )}
        </div>

        {history.length > 0 && (
          <div className="bg-gray-800/40 rounded-xl border border-gray-700/50 p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Capability Evolution</h3>
            <div className="text-xs text-gray-500 space-y-1">
              {history.slice(-5).reverse().map((h: any, i: number) => (
                <div key={i} className="flex justify-between">
                  <span>{new Date(h.timestamp * 1000).toLocaleString()}</span>
                  <span className="font-mono text-gray-400">
                    {h.capabilities ? Object.values(h.capabilities).reduce((a: number, b: any) => a + (b as number), 0) / Object.keys(h.capabilities).length : 0}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default CognitiveCapabilities;
