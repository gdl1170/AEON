import { useState } from "react";
import { api } from "../lib/api";
import { useLanguage } from "../contexts/LanguageContext";

interface ProvenanceConcept {
  name: string;
  type: string;
  confidence: number;
}

interface ProvenanceRelation {
  type: string;
  source: string;
  target?: string;
  confidence: number;
  category?: string;
}

interface ProvenanceData {
  query: string;
  concepts_activated: ProvenanceConcept[];
  relations_used: ProvenanceRelation[];
  reasoning_path: string[];
  sources: { label: string; type: string; confidence: number }[];
  confidence: number;
}

export default function KnowledgeProvenance() {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  const [data, setData] = useState<ProvenanceData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchProvenance = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setData(null);
    try {
      const res = await api("/api/v1/observatory/provenance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: query.trim() }),
      });
      if (res.ok) setData(await res.json());
      else setError("Failed to fetch provenance");
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && fetchProvenance()}
          placeholder={t.observatory.tracePlaceholder}
          className="flex-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-xs text-white placeholder-gray-600 focus:outline-none focus:border-primary/50"
        />
        <button onClick={fetchProvenance} disabled={loading || !query.trim()}
          className="px-3 py-2 rounded-lg bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 text-xs font-semibold disabled:opacity-40 transition-all">
          {loading ? t.observatory.tracing : t.observatory.trace}
        </button>
      </div>

      {error && <div className="text-[11px] text-red-400">{error}</div>}

      {data && (
        <div className="space-y-3">
          <div className="flex items-center gap-3">
            <div className="text-[10px] text-gray-500">{t.observatory.confidence}</div>
            <div className="flex-1 h-1.5 bg-gray-800 rounded-full overflow-hidden">
              <div className="h-full bg-gradient-to-r from-purple-500 to-pink-500 rounded-full transition-all"
                style={{ width: `${data.confidence * 100}%` }} />
            </div>
            <span className="text-[10px] font-mono text-gray-400">{(data.confidence * 100).toFixed(0)}%</span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className="text-[10px] text-gray-500 mb-1 uppercase tracking-wider">{t.observatory.conceptsActivated}</div>
              {data.concepts_activated.length > 0 ? (
                <div className="space-y-1">
                  {data.concepts_activated.map((c, i) => (
                    <div key={i} className="flex items-center justify-between bg-white/[0.03] rounded px-2 py-1">
                      <div className="flex items-center gap-2">
                        <div className="w-1.5 h-1.5 rounded-full bg-purple-500" />
                        <span className="text-[11px] text-gray-300">{c.name}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-[9px] text-gray-500">{c.type}</span>
                        <span className="text-[9px] font-mono text-gray-600">{(c.confidence * 100).toFixed(0)}%</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-[10px] text-gray-600">{t.observatory.noConcepts}</div>
              )}
            </div>

            <div>
              <div className="text-[10px] text-gray-500 mb-1 uppercase tracking-wider">{t.observatory.sources}</div>
              {data.sources.length > 0 ? (
                <div className="space-y-1">
                  {data.sources.map((s, i) => (
                    <div key={i} className="flex items-center justify-between bg-white/[0.03] rounded px-2 py-1">
                      <div className="flex items-center gap-2">
                        <div className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                        <span className="text-[11px] text-gray-300 truncate max-w-[100px]">{s.label}</span>
                      </div>
                      <span className="text-[9px] text-gray-500">{(s.confidence * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-[10px] text-gray-600">{t.observatory.noSources}</div>
              )}
            </div>
          </div>

          <div>
            <div className="text-[10px] text-gray-500 mb-1 uppercase tracking-wider">{t.observatory.relationsUsed}</div>
            {data.relations_used.length > 0 ? (
              <div className="flex flex-wrap gap-1">
                {data.relations_used.map((r, i) => (
                  <span key={i} className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] text-gray-400 border border-white/5">
                    {r.type}
                    <span className="text-gray-600 ml-1">{(r.confidence * 100).toFixed(0)}%</span>
                  </span>
                ))}
              </div>
            ) : (
              <div className="text-[10px] text-gray-600">{t.observatory.noRelations}</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
