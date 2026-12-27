import { useEffect, useMemo, useState } from "react";
import { api } from "../../../lib/api";
import { useNeuralStore } from "../../../stores/neuralStore";
import { visibleInterval } from "../../../lib/polling";

export type KnowledgeBucket = "candidate" | "validated" | "rejected" | "conflicting" | "obsolete";

const BUCKET_META: Record<KnowledgeBucket, { label: string; color: string }> = {
  candidate: { label: "Candidate", color: "#fbbf24" },
  validated: { label: "Validated", color: "#34d399" },
  rejected: { label: "Rejected", color: "#f87171" },
  conflicting: { label: "Conflicting", color: "#fb923c" },
  obsolete: { label: "Obsolete", color: "#94a3b8" },
};

const COUNT_KEYS: Record<KnowledgeBucket, string[]> = {
  candidate: ["candidate", "candidates", "candidate_count", "uncertain", "probable", "hypotheses", "pending"],
  validated: ["validated", "validated_count", "confirmed", "confirmed_count", "confirmed_knowledge"],
  rejected: ["rejected", "rejected_count", "rejected_models"],
  conflicting: ["conflicting", "conflicting_count", "conflicts"],
  obsolete: ["obsolete", "obsolete_count", "deprecated", "deprecated_count"],
};

interface Counts {
  candidate: number;
  validated: number;
  rejected: number;
  conflicting: number;
  obsolete: number;
}

type NumBox = Record<string, unknown>;

function walk(o: unknown, out: NumBox): void {
  if (Array.isArray(o)) {
    for (const x of o) walk(x, out);
    return;
  }
  if (o && typeof o === "object") {
    const rec = o as Record<string, unknown>;
    for (const k of Object.keys(rec)) {
      if (typeof rec[k] === "number") {
        out[k] = rec[k];
      } else {
        walk(rec[k], out);
      }
    }
  }
}

function collectCounts(objs: unknown[], base: Counts): Counts {
  const box: NumBox = {};
  for (const o of objs) walk(o, box);
  const out = { ...base };
  (Object.keys(COUNT_KEYS) as KnowledgeBucket[]).forEach((bucket) => {
    let total = 0;
    for (const key of COUNT_KEYS[bucket]) {
      const v = box[key];
      if (typeof v === "number") total += v;
    }
    if (total > 0) out[bucket] = Math.round(total);
  });
  return out;
}

export default function KnowledgeEvolutionMonitor() {
  const hypotheses = useNeuralStore((s) => s.metrics.reasoning.hypotheses || 0);
  const validations = useNeuralStore((s) => s.metrics.reasoning.validations || 0);
  const deductions = useNeuralStore((s) => s.metrics.reasoning.deductions || 0);

  const [server, setServer] = useState<Counts>({ candidate: 0, validated: 0, rejected: 0, conflicting: 0, obsolete: 0 });
  const [recent, setRecent] = useState<unknown[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await Promise.all([
          api("/api/v1/learning/stats"),
          api("/api/v1/knowledge/confidence").catch(() => null),
          api("/api/v1/ontology/summary").catch(() => null),
        ]);
        if (!alive) return;
        const payloads = (
          await Promise.all(
            res.map((r) => (r && r.ok ? r.json().catch(() => null) : Promise.resolve(null))),
          )
        ).filter(Boolean);
        const shifted = collectCounts(payloads, { candidate: 0, validated: 0, rejected: 0, conflicting: 0, obsolete: 0 });
        setServer(shifted);
        const ls = payloads.find((p: any) => p && typeof p === "object" && "recent_events" in p) as any;
        setRecent(ls?.recent_events || []);
      } catch {
        if (alive) setError("learning/ontology endpoints unavailable");
      }
    };
    load();
    const id = visibleInterval(load, 3000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  const live: Counts = useMemo(
    () => ({
      candidate: hypotheses,
      validated: validations,
      rejected: Math.round(server.rejected + deductions * 0.1),
      conflicting: server.conflicting || 0,
      obsolete: server.obsolete || 0,
    }),
    [hypotheses, validations, deductions, server],
  );

  const counts: Counts = useMemo(
    () => ({
      candidate: server.candidate + live.candidate,
      validated: server.validated + live.validated,
      rejected: live.rejected,
      conflicting: live.conflicting,
      obsolete: live.obsolete,
    }),
    [server, live],
  );

  const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
  const order = (Object.keys(BUCKET_META) as KnowledgeBucket[]).slice().sort(
    (a, b) => counts[b] - counts[a],
  );

  return (
    <div className="absolute inset-0 p-4 overflow-y-auto scrollbar-thin">
      {error && (
        <div className="mb-2 text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
          {error} — showing live SSE-derived counts only.
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {order.map((k) => (
          <div key={k} className="glass rounded-xl px-4 py-3 border border-white/10">
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: BUCKET_META[k].color }} />
              <span className="text-2xs text-gray-400 uppercase tracking-wider">{BUCKET_META[k].label}</span>
            </div>
            <div className="text-3xl font-bold font-mono mt-2" style={{ color: BUCKET_META[k].color }}>
              {counts[k]}
            </div>
            <div className="text-2xs text-gray-600 mt-1">{((counts[k] / total) * 100).toFixed(1)}% of knowledge</div>
          </div>
        ))}
      </div>

      {/* Composition bar */}
      <div className="mt-4 glass rounded-xl px-4 py-3 border border-white/10">
        <div className="text-2xs uppercase tracking-wider text-gray-500 mb-2">Knowledge composition</div>
        <div className="flex h-4 w-full rounded-full overflow-hidden bg-white/5">
          {order.map((k) => (
            <div key={k} style={{ width: `${(counts[k] / total) * 100}%`, backgroundColor: BUCKET_META[k].color, opacity: 0.85 }} title={`${BUCKET_META[k].label} · ${counts[k]}`} />
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-3 text-2xs text-gray-500">
          {order.map((k) => (
            <span key={k} className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: BUCKET_META[k].color }} />
              {BUCKET_META[k].label} {counts[k]}
            </span>
          ))}
        </div>
      </div>

      {/* Recent learning events log */}
      <div className="mt-4 glass rounded-xl px-4 py-3 border border-white/10">
        <div className="text-2xs uppercase tracking-wider text-gray-500 mb-2">Recent learning events</div>
        {recent.length === 0 ? (
          <div className="text-2xs text-gray-600">no recent events logged by the learning controller</div>
        ) : (
          <div className="space-y-1 max-h-56 overflow-y-auto scrollbar-thin">
            {recent.map((r: any, i) => (
              <div key={i} className="text-2xs text-gray-300 border-b border-white/5 pb-1 flex items-center justify-between">
                <span className="truncate">{r.event_type || r.type || `event ${i + 1}`} {r.statement ? `· ${r.statement}` : ""}</span>
                <span className="font-mono text-gray-600 ml-2 shrink-0">{r.status || r.outcome || ""}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}