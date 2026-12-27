import { useCognitiveGraphStore, type ReusePathStep } from "../../stores/cognitiveGraphStore";

const STEP_COLORS: Record<string, string> = {
  QUESTION: "#facc15",
  RETRIEVAL: "#38bdf8",
  CONCEPT: "#4ade80",
  SOURCE: "#94a3b8",
  REASONING: "#fb923c",
  RESPONSE: "#e879f9",
};

export default function ReuseAdaptationPanel() {
  const reusePath = useCognitiveGraphStore((s) => s.reusePath);
  const whyChanged = useCognitiveGraphStore((s) => s.whyChanged);
  const whyChangedLoading = useCognitiveGraphStore((s) => s.whyChangedLoading);
  const clearWhyChanged = useCognitiveGraphStore((s) => s.clearWhyChanged);
  const clearReusePath = useCognitiveGraphStore((s) => s.clearReusePath);
  const fetchWhyChanged = useCognitiveGraphStore((s) => s.fetchWhyChanged);

  if (!reusePath) return null;

  const latest = reusePath.find((p) => p.step === "CONCEPT");
  const eventId = reusePath.find((p) => p.step === "QUESTION")?.detail || "";

  const renderValue = (key: string, value: unknown): string => {
    if (typeof value === "number") return Number(value).toFixed(3);
    if (value === null || value === undefined) return "—";
    return String(value);
  };

  return (
    <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-2xs uppercase tracking-wider text-emerald-300">
          Knowledge Reuse · Cognitive Adaptation
        </div>
        <button
          onClick={() => {
            clearReusePath();
            clearWhyChanged();
          }}
          className="text-gray-500 hover:text-white text-xs"
        >
          ✕
        </button>
      </div>

      {latest && (
        <div className="text-2xs text-gray-200">
          Concept <span className="text-emerald-300">{latest.label}</span> reusato — la
          conoscenza consolidata è stata recuperata e usata per rispondere.
        </div>
      )}

      {/* QUESTION → … → RESPONSE chain (from a real knowledge.used event) */}
      <div className="space-y-1.5">
        {reusePath.map((p: ReusePathStep, i: number) => (
          <div key={i} className="flex items-center gap-2 text-2xs">
            <span
              className="w-2 h-2 rounded-full shrink-0"
              style={{ backgroundColor: STEP_COLORS[p.step] || "#94a3b8" }}
            />
            <span className="text-gray-500 uppercase text-2xs w-20 shrink-0">{p.step}</span>
            <span className="text-gray-200 truncate">{p.label}</span>
            {p.detail && <span className="text-gray-600 text-2xs truncate">{p.detail}</span>}
          </div>
        ))}
      </div>

      {/* WHY DID AEON CHANGE? */}
      <div className="pt-1 border-t border-white/10">
        {whyChanged ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-2xs uppercase tracking-wider text-gray-500">
                Why did AEON change?
              </div>
              <button onClick={clearWhyChanged} className="text-gray-500 hover:text-white text-xs">
                ✕
              </button>
            </div>
            <div className="text-2xs text-gray-500">
              trigger: <span className="text-sky-300">{String(whyChanged.trigger?.type || "")}</span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-2xs">
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">Before</div>
                {Object.entries(whyChanged.before || {})
                  .filter(([, v]) => v !== null && v !== undefined)
                  .slice(0, 4)
                  .map(([k, v]) => (
                    <div key={k} className="text-gray-400">
                      {k}: <span className="text-rose-300">{renderValue(k, v)}</span>
                    </div>
                  ))}
              </div>
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">After</div>
                {Object.entries(whyChanged.after || {})
                  .filter(([, v]) => v !== null && v !== undefined)
                  .slice(0, 4)
                  .map(([k, v]) => (
                    <div key={k} className="text-gray-400">
                      {k}: <span className="text-emerald-300">{renderValue(k, v)}</span>
                    </div>
                  ))}
              </div>
              <div>
                <div className="text-gray-600 uppercase tracking-wider mb-1">Δ</div>
                {Object.entries(whyChanged.effective || {})
                  .filter(([, v]) => v !== null && v !== undefined)
                  .slice(0, 4)
                  .map(([k, v]) => (
                    <div key={k} className="text-gray-400">
                      {k}: <span className="text-amber-300">{renderValue(k, v)}</span>
                    </div>
                  ))}
              </div>
            </div>
          </div>
        ) : (
          <button
            onClick={() => fetchWhyChanged(eventId)}
            disabled={!eventId || whyChangedLoading}
            className="w-full px-2.5 py-1.5 rounded-md text-2xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 hover:bg-emerald-500/20 disabled:opacity-50"
          >
            {whyChangedLoading ? "resolving real ledger…" : "WHY DID AEON CHANGE?"}
          </button>
        )}
      </div>
    </div>
  );
}