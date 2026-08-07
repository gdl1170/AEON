import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface SourcesStats {
  web_scans: { total_scans: number; total_articles: number; total_memory_items: number };
  files: { total_files: number; total_chunks: number };
  total_sources: number;
  total_knowledge_items: number;
}

export default function ExternalSourcesCounter() {
  const [stats, setStats] = useState<SourcesStats | null>(null);

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const res = await api("/api/v1/files/sources/stats");
        if (res.ok) setStats(await res.json());
      } catch { /* ignore */ }
    };
    fetchStats();
    const interval = setInterval(fetchStats, 30000);
    return () => clearInterval(interval);
  }, []);

  if (!stats) {
    return (
      <span className="px-2 py-1 rounded text-[10px] font-mono text-gray-600 border border-white/5">
        ...
      </span>
    );
  }

  const articleIcon = "📰";
  const fileIcon = "📄";

  return (
    <span
      className="flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10"
      title={`${stats.web_scans.total_articles} articles from ${stats.web_scans.total_scans} scans \u00B7 ${stats.files.total_files} files`}
    >
      <span>{articleIcon}{stats.web_scans.total_articles}</span>
      <span className="text-gray-600">/</span>
      <span>{fileIcon}{stats.files.total_files}</span>
    </span>
  );
}
