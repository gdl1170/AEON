import { useEffect, useState } from "react";
import {
  useCognitiveGraphStore,
  type BehaviorChangeEntry,
  type BehaviorAdaptationOverview,
  type MetaDecision,
  type WhatChangedData,
} from "../../stores/cognitiveGraphStore";

const LEVEL_LABELS: Record<number, string> = {
  0: "stored",
  1: "reused",
  2: "utility learned",
  3: "policy adapted",
  4: "behavioral change",
};

const MODE_COLORS: Record<string, string> = {
  NO_CHANGE: "text-gray-400",
  MINOR_ADAPTATION: "text-sky-300",
  REINFORCEMENT: "text-emerald-300",
  RESTRUCTURING: "text-amber-300",
  REPROCESSING: "text-rose-300",
};

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(3);
}

function changedMarker(v: unknown): string {
  return v ? "●" : "○";
}

export default function BehaviorChangePanel() {
  const overview = useCognitiveGraphStore((s) => s.behaviorOverview);
  const overviewLoading = useCognitiveGraphStore((s) => s.behaviorOverviewLoading);
  const ticker = useCognitiveGraphStore((s) => s.behaviorTicker);
  const whatChanged = useCognitiveGraphStore((s) => s.whatChanged);
  const whatChangedLoading = useCognitiveGraphStore((s) => s.whatChangedLoading);
  const levels = useCognitiveGraphStore((s) => s.behaviorLevels);
  const levelsLoading = useCognitiveGraphStore((s) => s.behaviorLevelsLoading);
  const fetchOverview = useCognitiveGraphStore((s) => s.fetchBehaviorOverview);
  const fetchWhatChanged = useCognitiveGraphStore((s) => s.fetchWhatChanged);
  const fetchLevels = useCognitiveGraphStore((s) => s.fetchBehaviorLevels);
  const [selected, setSelected] = useState<string>("");

  useEffect(() => {
    fetchOverview();
    fetchLevels();
  }, [fetchOverview, fetchLevels]);

  const engine = overview?.engine;
  const concepts = Object.keys(levels || {}).length
    ? Object.entries(levels as Record<number, string[]>)
        .sort(([a], [b]) => Number(a) - Number(b))
        .flatMap(([level, list]) =>
          list.map((c) => ({ concept: c, level: Number(level) })),
        )
    : [];

  const renderDimension = (key: string, dim: unknown) => {
    if (!dim || typeof dim !== "object") return null;
    const d = dim as Record<string, unknown>;
    const changed = Boolean(d.changed);
    return (
      <div
        key={key}
        className={`rounded-md border px-2 py-1.5 text-2xs ${
          changed ? "border-emerald-500/40 bg-emerald-500/5" : "border-white/10 bg-white/[0.02]"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className={`uppercase tracking-wider ${changed ? "text-emerald-300" : "text-gray-500"}`}>
            {key}
          </span>
          <span className="text-gray-500">{changedMarker(changed)}</span>
        </div>
        {"before" in d && "after" in d && (
          <div className="mt-1 text-gray-400">
            <span className="text-gray-600">{fmt(Number(d.before) || undefined)}</span>
            {" → "}
            <span className={changed ? "text-emerald-300" : ""}>
              {Array.isArray(d.after) ? d.after.slice(0, 3).join(" · ") : fmt(Number(d.after) || undefined)}
            </span>
          </div>
        )}
        {typeof d.note === "string" && d.note ? (
          <div className="mt-1 text-gray-600">{d.note}</div>
        ) : null}
      </div>
    );
  };

  return (
    <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-amber-300">
          Behavioral Change · WHAT CHANGED?
        </div>
        <button
          onClick={() => {
            fetchOverview();
            fetchLevels();
          }}
          className="text-gray-500 hover:text-white text-xs"
        >
          ↻
        </button>
      </div>

      {/* meta-network overview (Ch(t) decisions) */}
      {overviewLoading ? (
        <div className="text-2xs text-gray-500">computing meta decisions…</div>
      ) : engine ? (
        <div className="grid grid-cols-3 gap-2 text-2xs">
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">behavior changed</div>
            <div className="text-amber-300 text-lg">{engine.behavior_changed_concepts}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">meta decisions</div>
            <div className="text-sky-300 text-lg">{engine.meta_decisions}</div>
          </div>
          <div className="rounded-md bg-white/[0.02] border border-white/10 p-2">
            <div className="text-gray-600 uppercase tracking-wider">LEVEL 4</div>
            <div className="text-emerald-300 text-lg">
              {(engine.levels?.[4] || []).length}
            </div>
          </div>
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no meta decisions recorded yet.</div>
      )}

      {/* behavior.changed ticker (REAL decision differences only) */}
      {ticker.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            behavior.changed · real decision differences
          </div>
          {ticker.slice(0, 4).map((e: BehaviorChangeEntry) => (
            <div
              key={e.event_id}
              className="text-2xs px-2 py-1.5 rounded-md border border-amber-500/30 bg-amber-500/5"
            >
              <div className="flex items-center justify-between">
                <span className="text-amber-300 truncate">{e.concept}</span>
                <span className="text-emerald-300">{e.strategy} first</span>
              </div>
              <div className="text-gray-400 mt-0.5 truncate">{e.why}</div>
              <div className="text-gray-600 mt-0.5 truncate">
                {e.default_order[0]} → {e.chosen_order[0]} · {e.chosen_order.length} strategies
              </div>
            </div>
          ))}
        </div>
      )}

      {/* LEVEL 0..4 per concept */}
      {levelsLoading ? (
        <div className="text-2xs text-gray-500">classifying levels…</div>
      ) : concepts.length > 0 ? (
        <div className="space-y-1.5">
          <div className="text-2xs uppercase tracking-wider text-gray-500">
            LEVEL per knowledge (0 → 4)
          </div>
          {concepts.map(({ concept, level }) => (
            <button
              key={concept}
              onClick={() => {
                setSelected(concept);
                fetchWhatChanged(concept);
              }}
              className={`w-full text-left rounded-md border px-2.5 py-2 space-y-1 hover:border-amber-500/40 ${
                selected === concept
                  ? "border-amber-500/40 bg-amber-500/5"
                  : "border-white/10 bg-white/[0.02]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-2xs text-amber-200 truncate">{concept}</span>
                <span
                  className={`text-2xs px-1.5 py-0.5 rounded ${
                    level >= 4
                      ? "bg-emerald-500/20 text-emerald-300"
                      : level >= 2
                        ? "bg-sky-500/20 text-sky-300"
                        : "bg-gray-600/30 text-gray-400"
                  }`}
                >
                  LEVEL {level} · {LEVEL_LABELS[level]}
                </span>
              </div>
            </button>
          ))}
        </div>
      ) : (
        <div className="text-2xs text-gray-500">no knowledge tracked yet.</div>
      )}

      {/* WHAT CHANGED? per-dimension before/after (honest) */}
      {whatChanged && (
        <div className="pt-1 border-t border-white/10 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-gray-500">
              What changed? · {whatChanged.concept}
            </div>
            <button
              onClick={() => setSelected("")}
              className="text-gray-500 hover:text-white text-xs"
            >
              ✕
            </button>
          </div>
          <div className="text-2xs rounded-md border border-amber-500/30 bg-amber-500/5 text-amber-200 px-2.5 py-2">
            {whatChanged.statement}
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {Object.entries(whatChanged.dimensions || {}).map(([k, v]) =>
              renderDimension(k, v),
            )}
          </div>
          {whatChanged.why &&
          (whatChanged.why.reason ||
            (Array.isArray(whatChanged.why.evidence) && whatChanged.why.evidence.length > 0)) ? (
            <div className="text-2xs text-gray-600">
              {String(whatChanged.why.reason || "")}
            </div>
          ) : null}
        </div>
      )}

      {whatChangedLoading && (
        <div className="text-2xs text-gray-500">resolving real before/after…</div>
      )}

      <div className="pt-1 border-t border-white/10">
        <button
          onClick={() => {
            fetchOverview();
            fetchLevels();
          }}
          className="w-full px-2.5 py-1.5 rounded-md text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/30 hover:bg-amber-500/20"
        >
          SYNC BEHAVIORAL LEDGER
        </button>
      </div>
    </div>
  );
}

export type { BehaviorAdaptationOverview, MetaDecision, WhatChangedData };