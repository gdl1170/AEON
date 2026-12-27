import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { visibleInterval } from "../../lib/polling";

interface WhatILearned {
  nodi_kg?: number;
  nodi_verificati?: number;
  archi_kg?: number;
  archi_consolidati?: number;
  candidati_totali?: number;
  candidati_validati?: number;
  candidati_pending?: number;
  candidati_rifiutati?: number;
  candidati_conflitti?: number;
  candidati_obsoleti?: number;
  candidati_validati_con_relazione?: number;
  candidati_validati_senza_relazione?: number;
  archi_riferenti_candidati_non_validati?: number;
}

const CAND_ORDER: { key: keyof WhatILearned; label: string; color: string }[] = [
  { key: "candidati_validati", label: "Validati", color: "#34d399" },
  { key: "candidati_pending", label: "Pending", color: "#fbbf24" },
  { key: "candidati_rifiutati", label: "Rifiutati", color: "#f87171" },
  { key: "candidati_conflitti", label: "In conflitto", color: "#fb923c" },
  { key: "candidati_obsoleti", label: "Obsoleti", color: "#94a3b8" },
];

function Kpi({ label, value, color, unit }: { label: string; value: number; color: string; unit: string }) {
  return (
    <div className="glass rounded-xl px-4 py-3 border border-white/10">
      <div className="text-2xs text-gray-500 uppercase tracking-wider">{label}</div>
      <div className={`text-2xl font-bold font-mono mt-1 ${color}`}>
        {value.toLocaleString()} <span className="text-2xs font-normal text-gray-600">{unit}</span>
      </div>
    </div>
  );
}

export default function KnowledgeOverviewPanel() {
  const [data, setData] = useState<WhatILearned | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const r = await api("/api/v1/knowledge/what-i-learned");
        if (!alive) return;
        if (r.ok) {
          setData(await r.json());
          setError(null);
        } else {
          setError(`endpoint ha risposto ${r.status}`);
        }
      } catch {
        if (alive) setError("dati reali non disponibili (backend non raggiungibile)");
      }
      if (alive) setLoading(false);
    };
    load();
    const id = visibleInterval(load, 5000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  const candTotal = useMemo(() => {
    if (!data) return 0;
    if (typeof data.candidati_totali === "number") return data.candidati_totali;
    return CAND_ORDER.reduce((a, o) => a + (Number(data[o.key]) || 0), 0);
  }, [data]);

  if (loading && !data) {
    return (
      <div className="flex items-center justify-center py-8">
        <span className="text-2xs text-gray-500">caricamento dati reali…</span>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="flex items-center justify-center py-8">
        <div className="text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
          {error || "dati reali non disponibili"}
        </div>
      </div>
    );
  }

  const nodi = Number(data.nodi_kg) || 0;
  const verificati = Number(data.nodi_verificati) || 0;
  const archi = Number(data.archi_kg) || 0;
  const archiCons = Number(data.archi_consolidati) || 0;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <div className="text-sm font-semibold text-onglass">Knowledge Overview</div>
          <div className="text-2xs text-gray-500">
            Popolazioni distinte — nodi KG vs dichiarazioni (candidate). Mai sommate tra loro.
          </div>
        </div>
        <div className="text-2xs text-gray-600 font-mono">/api/v1/knowledge/what-i-learned</div>
      </div>

      {error && (
        <div className="mb-3 text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
          {error} — ultimo dato reale mostrato.
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Kpi label="Nodi KG" value={nodi} color="text-cyan-400" unit="nodi" />
        <Kpi label="Nodi verificati" value={verificati} color="text-emerald-400" unit="nodi" />
        <Kpi label="Archi KG" value={archi} color="text-violet-400" unit="archi" />
        <Kpi label="Archi consolidati" value={archiCons} color="text-sky-400" unit="archi" />
      </div>

      <div className="mt-4 glass rounded-xl px-4 py-3 border border-white/10">
        <div className="flex items-center justify-between mb-2">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            Candidate per stato — popolazione totale {candTotal.toLocaleString()}
          </div>
          <div className="text-2xs text-gray-600 font-mono">CandidateStore · by_state</div>
        </div>
        <div className="space-y-2">
          {CAND_ORDER.map((o) => {
            const v = Number(data[o.key]) || 0;
            const pct = candTotal > 0 ? (v / candTotal) * 100 : 0;
            return (
              <div key={o.key} className="flex items-center gap-2">
                <span className="w-24 shrink-0 text-2xs text-gray-400">{o.label}</span>
                <div className="flex-1 h-2 rounded-full bg-white/5 overflow-hidden">
                  <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, backgroundColor: o.color }} />
                </div>
                <span className="w-24 shrink-0 text-right text-2xs font-mono text-gray-300">
                  {v.toLocaleString()} · {pct.toFixed(1)}%
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="glass rounded-xl px-4 py-3 border border-white/10">
          <div className="text-2xs text-gray-500 uppercase tracking-wider">Validati con relazione consolidata</div>
          <div className="text-xl font-bold font-mono mt-1 text-emerald-400">
            {(Number(data.candidati_validati_con_relazione) || 0).toLocaleString()}
          </div>
        </div>
        <div className="glass rounded-xl px-4 py-3 border border-white/10">
          <div className="text-2xs text-gray-500 uppercase tracking-wider">Validati senza relazione</div>
          <div className="text-xl font-bold font-mono mt-1 text-amber-400">
            {(Number(data.candidati_validati_senza_relazione) || 0).toLocaleString()}
          </div>
        </div>
        <div className="glass rounded-xl px-4 py-3 border border-white/10">
          <div className="text-2xs text-gray-500 uppercase tracking-wider">Archi riferenti candidati non validati</div>
          <div className="text-xl font-bold font-mono mt-1 text-orange-400">
            {(Number(data.archi_riferenti_candidati_non_validati) || 0).toLocaleString()}
          </div>
        </div>
      </div>

      <div className="mt-3 text-2xs text-gray-600">
        Nodi KG e archi provengono dal Knowledge Graph; i candidati dal CandidateStore. Le due
        popolazioni sono contate separatamente e non riconciliate in un unico numero.
      </div>
    </div>
  );
}
