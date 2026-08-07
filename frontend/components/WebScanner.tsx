import { useState, useEffect, useCallback } from "react";
import { api } from "../lib/api";

interface Country {
  name: string;
  lang: string;
}

interface ScanResult {
  scan_id: string;
  query: string;
  country: string;
  sources: string[];
  articles: { title: string; snippet: string; source: string; url?: string }[];
  confidence: number;
  error: number;
  memory_items_created: number;
  duration_ms: number;
  timestamp: number;
}

interface ScanHistoryArticle {
  title: string;
  source: string;
  url: string;
}

interface ScanHistoryItem {
  id: string;
  query: string;
  country: string;
  sources: string[];
  articles: ScanHistoryArticle[];
  article_count: number;
  confidence: number;
  memory_items: number;
  duration_ms: number;
  timestamp: number;
}

interface ScheduleInfo {
  active: boolean;
  interval_seconds: number;
  countries: string[];
  custom_urls: string[];
  total_scans_scheduled?: number;
}

interface ScannerStatus {
  total_scans: number;
  custom_urls: string[];
  recent_scans: any[];
  schedule: ScheduleInfo | null;
  available_countries: Record<string, string>;
  available_intervals: Record<string, number>;
}

interface CountriesData {
  countries: Record<string, Country>;
  intervals: Record<string, number>;
}

export default function WebScanner() {
  const [query, setQuery] = useState("");
  const [country, setCountry] = useState("IT");
  const [scanInterval, setScanInterval] = useState("manual");
  const [useCustom, setUseCustom] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [status, setStatus] = useState<ScannerStatus | null>(null);
  const [countriesData, setCountriesData] = useState<CountriesData | null>(null);
  const [loading, setLoading] = useState(true);

  const [urlInput, setUrlInput] = useState("");
  const [customUrls, setCustomUrls] = useState<string[]>([]);

  const [scanHistory, setScanHistory] = useState<ScanHistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyExpanded, setHistoryExpanded] = useState<Record<string, boolean>>({});

  const fetchStatus = useCallback(async () => {
    try {
      const [statusRes, countriesRes, sourcesRes] = await Promise.all([
        api("/api/v1/web/status"),
        api("/api/v1/web/countries"),
        api("/api/v1/web/sources"),
      ]);
      if (statusRes.ok) {
        const data: ScannerStatus = await statusRes.json();
        setStatus(data);
        // Sync scanInterval from backend schedule
        if (data.schedule && data.schedule.active) {
          const intervalKey = Object.entries(data.available_intervals || {}).find(
            ([_, sec]) => sec === data.schedule!.interval_seconds
          )?.[0];
          if (intervalKey) setScanInterval(intervalKey);
        }
      }
      if (countriesRes.ok) setCountriesData(await countriesRes.json());
      if (sourcesRes.ok) {
        const srcData = await sourcesRes.json();
        setCustomUrls(srcData.urls || []);
      }
    } catch {
      console.error("Failed to fetch web scanner status");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const res = await api("/api/v1/web/history");
      if (res.ok) {
        const data = await res.json();
        setScanHistory(data.scans || []);
      }
    } catch {
      console.error("Failed to fetch scan history");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    fetchHistory();
    const id = window.setInterval(() => {
      fetchStatus();
      fetchHistory();
    }, 3000);
    return () => window.clearInterval(id);
  }, [fetchStatus, fetchHistory]);

  const doScan = async () => {
    setScanning(true);
    setResult(null);
    try {
      const res = await api("/api/v1/web/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: query || "",
          country: country,
          max_results: 5,
          use_custom_urls: useCustom,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setResult(data);
      }
    } catch {
      console.error("Scan failed");
    } finally {
      setScanning(false);
      fetchStatus();
      fetchHistory();
    }
  };

  const addUrls = async () => {
    const urls = urlInput
      .split("\n")
      .map((u) => u.trim())
      .filter((u) => u.length > 0);
    if (urls.length === 0) return;

    try {
      const res = await api("/api/v1/web/sources", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls }),
      });
      if (res.ok) {
        setUrlInput("");
        fetchStatus();
      }
    } catch {
      console.error("Failed to add URLs");
    }
  };

  const removeUrl = async (url: string) => {
    try {
      await api(`/api/v1/web/sources?url=${encodeURIComponent(url)}`, {
        method: "DELETE",
      });
      fetchStatus();
    } catch {
      console.error("Failed to remove URL");
    }
  };

  const setSchedule = async () => {
    try {
      const res = await api("/api/v1/web/schedule", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          interval: scanInterval,
          countries: [country],
          use_custom_urls: useCustom,
        }),
      });
      if (res.ok) {
        fetchStatus();
      }
    } catch {
      console.error("Failed to set schedule");
    }
  };

  const stopSchedule = async () => {
    try {
      await api("/api/v1/web/stop", { method: "POST" });
      fetchStatus();
    } catch {
      console.error("Failed to stop schedule");
    }
  };

  const toggleHistoryItem = (id: string) => {
    setHistoryExpanded((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <div className="text-primary animate-pulse">Loading web scanner...</div>
      </div>
    );
  }

  const scheduleInfo = status?.schedule;
  const intervalSeconds = scanInterval !== "manual" && countriesData
    ? countriesData.intervals[scanInterval] || 0
    : 0;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center text-sm font-bold">W</div>
          <div>
            <h1 className="text-xl font-bold">Web Scanner</h1>
            <p className="text-xs text-gray-400">Web Knowledge Acquisition &mdash; Scanner</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${status ? "bg-emerald-400" : "bg-rose-400"}`} />
        <span className="text-gray-400">{status ? `Connected &mdash; ${status.total_scans} scans` : "Disconnected"}</span>
        {loading && <span className="text-gray-500 ml-2">loading...</span>}
        <button onClick={() => { fetchStatus(); fetchHistory(); }} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Custom URLs */}
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-4">
          <h3 className="text-sm font-semibold">Custom URLs</h3>
          <p className="text-[10px] text-gray-500">
            Permanent URL list — add individual URLs or paste multiple (one per line).
            The schedule will scan these URLs at the configured interval.
          </p>
          <textarea
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder={`https://example.com/article1\nhttps://example.com/article2`}
            rows={4}
            className="w-full bg-dark-light border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50 resize-none font-mono text-xs"
          />
          <button
            onClick={addUrls}
            disabled={!urlInput.trim()}
            className="px-4 py-2 bg-primary/20 border border-primary/30 rounded-lg text-primary text-sm font-medium hover:bg-primary/30 transition-colors disabled:opacity-40"
          >
            Add URLs
          </button>

          {customUrls.length > 0 && (
            <div className="max-h-40 overflow-y-auto scrollbar-thin space-y-1">
              <div className="flex items-center justify-between text-[10px] text-gray-500 mb-1">
                <span>{customUrls.length} URL{customUrls.length !== 1 ? "s" : ""}</span>
              </div>
              {customUrls.map((url) => (
                <div
                  key={url}
                  className="flex items-center justify-between bg-gray-800/40 rounded px-2 py-1 border border-gray-700/50 group"
                >
                  <span className="text-xs text-gray-300 truncate flex-1">{url}</span>
                  <button
                    onClick={() => removeUrl(url)}
                    className="text-red-400 opacity-0 group-hover:opacity-100 transition-opacity text-xs shrink-0 ml-2"
                  >
                    x
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Scan Control */}
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-4">
          <h3 className="text-sm font-semibold">Scan Control</h3>
          <div className="space-y-3">
            <div>
              <label className="text-xs text-gray-400 block mb-1">Topic / Query (any text)</label>
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Anything you want to search — AI, space, news, your custom topic..."
                className="w-full bg-dark-light border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50"
              />
            </div>
            <div className="flex gap-2">
              <div className="flex-1">
                <label className="text-xs text-gray-400 block mb-1">Country / Source</label>
                <select
                  value={country}
                  onChange={(e) => setCountry(e.target.value)}
                  className="w-full bg-dark-light border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50"
                >
                  {countriesData && Object.entries(countriesData.countries).map(([code, info]) => (
                    <option key={code} value={code}>
                      {info.name} ({code})
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end pb-1">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={useCustom}
                    onChange={(e) => setUseCustom(e.target.checked)}
                    className="accent-primary"
                  />
                  <span className="text-xs text-gray-400">Custom URLs</span>
                </label>
              </div>
            </div>
            <button
              onClick={doScan}
              disabled={scanning}
              className="w-full px-6 py-2 bg-primary/20 border border-primary/30 rounded-lg text-primary text-sm font-medium hover:bg-primary/30 transition-colors disabled:opacity-40"
            >
              {scanning ? "Scanning..." : useCustom && customUrls.length > 0
                ? `Scan ${customUrls.length} URL${customUrls.length !== 1 ? "s" : ""}`
                : "Scan"}
            </button>
          </div>

          {result && (
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-primary">{result.query || "auto"}</span>
                <span className="text-gray-500">{result.sources.length} sources | {(result.duration_ms).toFixed(0)}ms</span>
              </div>
              <div className="flex gap-3 text-xs">
                <span className="text-gray-400">Confidence: <span className="text-primary">{(result.confidence * 100).toFixed(0)}%</span></span>
                <span className="text-gray-400">Stored: <span className="text-secondary">{result.memory_items_created}</span></span>
              </div>
              <div className="space-y-1 max-h-32 overflow-y-auto scrollbar-thin">
                {result.articles.map((a, i) => (
                  <div key={i} className="text-xs text-gray-300 py-1 border-t border-white/5">
                    <span className="text-primary/80">{a.source}:</span> {a.title.length > 80 ? a.title.slice(0, 80) + "..." : a.title}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Schedule */}
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-4">
          <h3 className="text-sm font-semibold">Automatic Scan Schedule</h3>
          <p className="text-[10px] text-gray-500">
            The schedule scans all custom URLs at the configured interval. Add URLs in the Custom URLs section above.
          </p>
          <div className="space-y-3">
            <div>
              <label className="text-xs text-gray-400 block mb-1">Scan interval</label>
              <select
                value={scanInterval}
                onChange={(e) => setScanInterval(e.target.value)}
                className="w-full bg-dark-light border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary/50"
              >
                {countriesData && Object.entries(countriesData.intervals).map(([key, sec]) => (
                  <option key={key} value={key}>
                    {key === "manual"
                      ? "Manual only"
                      : `Every ${key.replace("every_", "").replace(/_/g, " ")}`}
                  </option>
                ))}
              </select>
            </div>
            {intervalSeconds > 0 && (
              <div className="text-[10px] text-gray-500">
                Next scan in ~{intervalSeconds}s — poll every {Math.max(1, Math.floor(intervalSeconds / 3))}s
              </div>
            )}
            <div className="flex gap-2">
              <button
                onClick={setSchedule}
                disabled={scanInterval === "manual" || (useCustom && customUrls.length === 0)}
                className="flex-1 px-4 py-2 bg-secondary/20 border border-secondary/30 rounded-lg text-secondary text-sm font-medium hover:bg-secondary/30 transition-colors disabled:opacity-40"
              >
                {scheduleInfo?.active ? "Update Schedule" : "Start Schedule"}
              </button>
              {scheduleInfo?.active && (
                <button
                  onClick={stopSchedule}
                  className="px-4 py-2 bg-red-400/10 border border-red-400/30 rounded-lg text-red-400 text-sm font-medium hover:bg-red-400/20 transition-colors"
                >
                  Stop
                </button>
              )}
            </div>
            {scanInterval !== "manual" && useCustom && customUrls.length === 0 && !loading && (
              <p className="text-[10px] text-yellow-400">Add at least one Custom URL to enable scheduling.</p>
            )}
          </div>

          {scheduleInfo && (
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-xs space-y-1">
              <div className="flex items-center gap-2">
                <div className={`w-2 h-2 rounded-full ${scheduleInfo.active ? "bg-green-400 animate-pulse" : "bg-gray-500"}`} />
                <span>{scheduleInfo.active ? "Active" : "Inactive"}</span>
              </div>
              <div className="text-gray-400">
                Interval: {scheduleInfo.interval_seconds}s | Country: {scheduleInfo.countries.join(", ")}
              </div>
              <div className="text-gray-400">
                Custom URLs targeted: <span className="text-secondary">{customUrls.length} URL{customUrls.length !== 1 ? "s" : ""}</span>
              </div>
              <div className="text-gray-400">
                Total scheduled scans: {status?.schedule?.total_scans_scheduled ?? 0}
              </div>
            </div>
          )}
        </div>

        {/* Scan History */}
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Scan History</h3>
            <span className="text-[10px] text-gray-500">
              {scanHistory.length} scan{scanHistory.length !== 1 ? "s" : ""}
            </span>
          </div>
          {scanHistory.length > 0 ? (
            <div className="space-y-2 max-h-96 overflow-y-auto scrollbar-thin">
              {[...scanHistory].reverse().map((s) => (
                <div
                  key={s.id}
                  className="bg-gray-800/40 rounded-lg border border-gray-700/50 overflow-hidden"
                  title={`Confidence: ${(s.confidence * 100).toFixed(0)}%\nMemory items: ${s.memory_items}\nDuration: ${s.duration_ms.toFixed(0)}ms\nSources: ${s.sources?.length ?? 0}\nArticles: ${s.article_count}\nCountry: ${s.country}\n${new Date(s.timestamp * 1000).toLocaleString()}`}
                >
                  <button
                    onClick={() => toggleHistoryItem(s.id)}
                    className="w-full flex items-center justify-between text-xs p-3 hover:bg-white/5 transition-colors text-left"
                  >
                    <div className="flex items-center gap-2 truncate min-w-0">
                      <span className="text-primary truncate">{s.query || "auto"}</span>
                      <span className="text-gray-500 shrink-0">({s.country})</span>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 ml-2">
                      <span className="text-gray-400">{s.article_count} URL{s.article_count !== 1 ? "s" : ""}</span>
                      <span className="text-gray-500">{(s.confidence * 100).toFixed(0)}%</span>
                      <span className="text-secondary">{s.memory_items} mem</span>
                      <span className="text-[10px] text-gray-600">{s.duration_ms.toFixed(0)}ms</span>
                      <span className="text-gray-600">{historyExpanded[s.id] ? "▲" : "▼"}</span>
                    </div>
                  </button>
                  {historyExpanded[s.id] && (
                    <div className="px-3 pb-3 space-y-1 border-t border-white/5 pt-2">
                      <div className="text-[10px] text-gray-500 mb-1">Scanned URLs:</div>
                      {(s.articles || []).map((a, i) => (
                        <div key={i} className="flex items-start gap-2 text-[10px] text-gray-400">
                          <span className="text-primary/60 shrink-0">•</span>
                          <span className="truncate">{a.source || a.url || a.title}</span>
                          {a.url && a.url !== a.source && (
                            <a
                              href={a.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-secondary hover:text-secondary/80 underline shrink-0 ml-auto"
                            >
                              open
                            </a>
                          )}
                        </div>
                      ))}
                      <div className="text-[10px] text-gray-600 mt-1">
                        {new Date(s.timestamp * 1000).toLocaleString()}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center text-gray-500 text-sm py-8">
              No scans yet. Add URLs and run a scan.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}