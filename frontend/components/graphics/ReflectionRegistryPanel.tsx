import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { visibleInterval } from "../../lib/polling";
import { useLanguage } from "../../contexts/LanguageContext";
import { useAuthStore } from "../../stores/authStore";

interface Registry {
  enabled: boolean;
  entry_count: number;
  entries: { id: string; gate: string; remedy_status: string; provenance: string }[];
  counters: { declared_remedies: Record<string, number>; executed_remedies: number };
  digest: string;
  persisted: boolean;
  matches_live: boolean;
  persisted_at: number | null;
  durable: boolean;
  persistence_policy: string;
}

interface RunResult {
  written: boolean;
  reason: string;
  refusals_for_reason: number;
}

export default function ReflectionRegistryPanel() {
  const { t } = useLanguage();
  const s = t.reflectionRegistry;
  const isPoweruser = useAuthStore((state) => state.user?.role === "poweruser");
  const [data, setData] = useState<Registry | null>(null);
  const [failed, setFailed] = useState(false);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<RunResult | null>(null);

  const load = useCallback(async () => {
    try {
      const response = await api("/api/v1/reflection/registry");
      if (!response.ok) {
        setFailed(true);
        return;
      }
      setData(await response.json());
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    load();
    const id = visibleInterval(load, 15000);
    return () => clearInterval(id);
  }, [load]);

  const run = async () => {
    setRunning(true);
    try {
      const response = await api("/api/v1/reflection/registry/run", { method: "POST" });
      if (response.ok) {
        const body = await response.json();
        setResult({ written: body.written, reason: body.reason, refusals_for_reason: body.refusals_for_reason });
        setData(body);
      } else {
        setResult({ written: false, reason: `HTTP ${response.status}`, refusals_for_reason: 0 });
      }
    } catch {
      setResult({ written: false, reason: "network", refusals_for_reason: 0 });
    } finally {
      setRunning(false);
    }
  };

  if (failed && !data) {
    return <div className="glass rounded-xl p-4 border border-white/10 text-xs text-gray-500">{s.unavailable}</div>;
  }
  if (!data) return <div className="glass rounded-xl p-4 border border-white/10 text-xs text-gray-500">{s.loading}</div>;

  const gateLabels: Record<string, string> = {
    declare_conflict: s.gateConflict,
    subject_not_in_graph: s.gateSubject,
    reflective_cycle_open: s.gateCycle,
  };
  const diskState = !data.persisted ? s.notPersisted : data.matches_live ? s.persistedCurrent : s.persistedStale;

  return (
    <section className="glass rounded-xl p-4 border border-white/10 space-y-3" aria-label={s.title}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-white">{s.title}</h3>
          <p className="text-2xs text-gray-500">{s.subtitle}</p>
        </div>
        {isPoweruser && (
          <button
            onClick={run}
            disabled={running}
            className="px-3 py-1.5 rounded-lg text-2xs bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 disabled:opacity-50 shrink-0"
          >
            {running ? s.running : s.run}
          </button>
        )}
      </div>

      <ul className="grid grid-cols-1 md:grid-cols-3 gap-2">
        {data.entries.map((entry) => (
          <li key={entry.id} className="rounded-lg border border-white/10 px-3 py-2">
            <div className="text-2xs text-gray-300">{gateLabels[entry.gate] || entry.gate}</div>
            <div className="text-xl font-bold font-mono text-white">
              {data.counters.declared_remedies[entry.gate] ?? 0}
            </div>
            <div className="text-2xs text-amber-300">{s.declared}</div>
          </li>
        ))}
      </ul>

      <dl className="grid grid-cols-2 md:grid-cols-4 gap-x-4 gap-y-1 text-2xs">
        <dt className="text-gray-500">{s.executed}</dt>
        <dd className="text-gray-200 font-mono">{data.counters.executed_remedies}</dd>
        <dt className="text-gray-500">{s.flag}</dt>
        <dd className="text-gray-200">{data.enabled ? s.flagOn : s.flagOff}</dd>
        <dt className="text-gray-500">{s.disk}</dt>
        <dd className="text-gray-200">{diskState}</dd>
        <dt className="text-gray-500">{s.policy}</dt>
        <dd className="text-gray-200 font-mono">{data.persistence_policy}</dd>
      </dl>

      {result && (
        <p className={`text-2xs ${result.written ? "text-emerald-300" : "text-amber-300"}`} role="status">
          {result.written
            ? s.written
            : s.refused.replace("{reason}", result.reason).replace("{n}", String(result.refusals_for_reason))}
        </p>
      )}
    </section>
  );
}
