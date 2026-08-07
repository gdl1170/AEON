import { useState, useEffect } from "react";
import { useDCFStore } from "../../stores/dcfStore";
import { ArtifactDTO } from "../../services/dcfService";

const TYPE_COLORS: Record<string, string> = {
  knowledge: "text-blue-400 bg-blue-500/10 border-blue-500/20",
  experience: "text-purple-400 bg-purple-500/10 border-purple-500/20",
  strategy: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
  hypothesis: "text-yellow-400 bg-yellow-500/10 border-yellow-500/20",
  belief: "text-orange-400 bg-orange-500/10 border-orange-500/20",
  concept: "text-cyan-400 bg-cyan-500/10 border-cyan-500/20",
  reasoning: "text-pink-400 bg-pink-500/10 border-pink-500/20",
  simulation: "text-indigo-400 bg-indigo-500/10 border-indigo-500/20",
  reflection: "text-violet-400 bg-violet-500/10 border-violet-500/20",
  learning: "text-teal-400 bg-teal-500/10 border-teal-500/20",
};

function ArtifactCard({ artifact }: { artifact: ArtifactDTO }) {
  const colorClass = TYPE_COLORS[artifact.artifact_type] || "text-gray-400 bg-gray-500/10 border-gray-500/20";

  return (
    <div className="glass rounded-lg p-3 animate-[fadeIn_0.3s_ease-in]">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono border ${colorClass}`}>
            {artifact.artifact_type}
          </span>
          <span className="text-[10px] font-mono text-gray-500">{artifact.artifact_id.slice(0, 8)}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[10px] text-gray-500">v{artifact.version}</span>
          <span className={`text-[10px] font-mono ${
            artifact.confidence * artifact.trust_weight > 0.5 ? "text-green-400" : "text-yellow-400"
          }`}>
            {(artifact.confidence * artifact.trust_weight * 100).toFixed(0)}%
          </span>
        </div>
      </div>

      <div className="text-[10px] font-mono text-gray-400 space-y-0.5 mb-2">
        <div className="flex justify-between">
          <span>From: {artifact.source_id.slice(0, 16)}</span>
          <span>Domain: {artifact.domain}</span>
        </div>
        <div className="flex justify-between">
          <span>Confidence: {(artifact.confidence * 100).toFixed(0)}%</span>
          <span>Trust Weight: {(artifact.trust_weight * 100).toFixed(0)}%</span>
        </div>
      </div>

      <div className="text-[10px] text-gray-500 font-mono bg-black/20 rounded p-2 max-h-20 overflow-y-auto">
        {JSON.stringify(artifact.data).slice(0, 200)}
      </div>

      <div className="flex items-center gap-1.5 mt-2">
        {(artifact.metadata.rejection_reasons as string[] | undefined) && (
          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono bg-red-500/10 text-red-400 border border-red-500/20">
            Rejected: {(artifact.metadata.rejection_reasons as string[]).join(", ")}
          </span>
        )}
      </div>
    </div>
  );
}

export default function ArtifactExplorerPage() {
  const { artifacts, fetchArtifacts } = useDCFStore();
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [domainFilter, setDomainFilter] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("newest");

  useEffect(() => { fetchArtifacts(); }, []);

  const filtered = artifacts
    .filter(a => typeFilter === "all" || a.artifact_type === typeFilter)
    .filter(a => !domainFilter || a.domain === domainFilter)
    .sort((a, b) => {
      if (sortBy === "newest") return b.created_at - a.created_at;
      if (sortBy === "oldest") return a.created_at - b.created_at;
      if (sortBy === "confidence") return b.confidence - a.confidence;
      return 0;
    });

  const types = Array.from(new Set(artifacts.map(a => a.artifact_type)));
  const domains = Array.from(new Set(artifacts.map(a => a.domain)));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <select
          value={typeFilter}
          onChange={e => setTypeFilter(e.target.value)}
          className="px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30"
        >
          <option value="all">All Types ({artifacts.length})</option>
          {types.map(t => (
            <option key={t} value={t}>{t} ({artifacts.filter(a => a.artifact_type === t).length})</option>
          ))}
        </select>

        <select
          value={domainFilter}
          onChange={e => setDomainFilter(e.target.value)}
          className="px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30"
        >
          <option value="">All Domains</option>
          {domains.map(d => (
            <option key={d} value={d}>{d}</option>
          ))}
        </select>

        <select
          value={sortBy}
          onChange={e => setSortBy(e.target.value)}
          className="px-2 py-1.5 rounded-lg text-xs bg-gray-900 border border-white/10 text-gray-300 focus:outline-none focus:border-primary/30"
        >
          <option value="newest">Newest</option>
          <option value="oldest">Oldest</option>
          <option value="confidence">Highest Confidence</option>
        </select>

        <button onClick={() => fetchArtifacts()} className="px-2 py-1.5 rounded-lg text-xs font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all ml-auto">
          ↻
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {filtered.map(a => (
          <ArtifactCard key={a.artifact_id} artifact={a} />
        ))}
      </div>

      {filtered.length === 0 && (
        <div className="flex flex-col items-center justify-center py-12 text-gray-500">
          <div className="text-3xl mb-2">▣</div>
          <p className="text-xs">No artifacts found</p>
          <p className="text-[10px] text-gray-600">Sync with peers to receive artifacts</p>
        </div>
      )}
    </div>
  );
}
