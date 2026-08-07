import { useState, useEffect, useCallback, useRef } from "react";
import { api } from "../lib/api";

interface NeuronActivity {
  id: string; sleep_mode: string; activity_level: number; energy_state: number;
  local_attention: number; confidence: number; internal_goal: string | null;
  connections: number; last_update: number;
}

interface RuntimeLanguage {
  vocab_size: number; concepts: number; last_thought: string | { content?: string; category?: string; confidence?: number; timestamp?: number } | null;
}
interface RuntimeConcepts {
  total: number; evolved: number; emergent: number;
}
interface RuntimeReality {
  alignment: number; epistemic_index: number; hypotheses: number;
  observations: number; revisions: number;
}
interface RuntimeSubstrate {
  functional_networks: number; plasticity: number; coherence: number;
  specialization_index: number; connection_density: number;
}
interface RuntimeData {
  phase: string; cycle: number; sleep_mode: string; uptime_seconds: number;
  neurons: { total: number; active: number; sleeping: number; learning: number };
  network: { connections: number; created: number; pruned: number };
  internal_thoughts: number; broadcasts: number; last_cycle_ms: number;
  workers: number; pending_messages: number;
  language: RuntimeLanguage | null;
  concepts: RuntimeConcepts | null;
  reality: RuntimeReality | null;
  substrate: RuntimeSubstrate | null;
}

interface ThoughtItem {
  thought_id: string; content: string; source: string; confidence: number;
  category: string; timestamp: number; resolved: boolean;
}
interface ThoughtsData {
  total_generated: number; active_thoughts: number;
  cooldown_remaining: number;
  recent_thoughts: ThoughtItem[];
}

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

const categoryColors: Record<string, string> = {
  knowledge_gap: "text-red-400 bg-red-400/10",
  curiosity: "text-purple-400 bg-purple-400/10",
  hypothesis: "text-green-400 bg-green-400/10",
  self_evaluation: "text-cyan-400 bg-cyan-400/10",
  connection_discovery: "text-orange-400 bg-orange-400/10",
  planning: "text-blue-400 bg-blue-400/10",
};

const sourceColors: Record<string, string> = {
  curiosity: "text-pink-400",
  reflection: "text-indigo-400",
  internal: "text-gray-400",
  hypothesis: "text-green-400",
};

function sectionCard(title: string, children: React.ReactNode, className = "") {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function MetricCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50">
      <p className="text-[10px] text-gray-500 uppercase tracking-wider">{label}</p>
      <p className={`text-sm font-semibold font-mono mt-0.5 ${color || "text-white"}`}>{value}</p>
    </div>
  );
}

function Badge({ children, className }: { children: React.ReactNode; className?: string }) {
  return <span className={`text-[10px] px-1.5 py-0.5 rounded ${className || ""}`}>{children}</span>;
}

function SleepDot({ mode }: { mode: string }) {
  const color = mode === "ACTIVE" ? "bg-green-500" : mode === "SLEEP" ? "bg-blue-500" : "bg-yellow-500";
  return <div className={`w-1.5 h-1.5 rounded-full ${color} shrink-0`} />;
}

function MiniGauge({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <div className="bg-white/5 rounded p-2 text-center">
      <div className={`text-sm font-bold font-mono ${color}`}>{value}</div>
      <div className="text-[9px] text-gray-500">{label}</div>
    </div>
  );
}

export default function CognitiveLifeDashboard() {
  const [runtime, setRuntime] = useState<RuntimeData | null>(null);
  const [neurons, setNeurons] = useState<NeuronActivity[]>([]);
  const [thoughts, setThoughts] = useState<ThoughtsData | null>(null);
  const [errors, setErrors] = useState<Record<string, boolean>>({});
  const [searchNeuron, setSearchNeuron] = useState("");
  const [sleepModeOpen, setSleepModeOpen] = useState(false);
  const prevCycle = useRef(0);
  const prevNeurons = useRef(0);

  const fetchData = useCallback(async () => {
    const results = await Promise.allSettled([
      api("/api/v1/runtime/state"),
      api("/api/v1/neurons/activity"),
      api("/api/v1/internal/thoughts"),
    ]);
    const keys = ["runtime", "neurons", "thoughts"];
    results.forEach((r, i) => {
      const key = keys[i];
      if (r.status === "fulfilled" && r.value.ok) {
        r.value.json().then(data => {
          setErrors(e => ({ ...e, [key]: false }));
          if (key === "runtime") {
            prevCycle.current = runtime?.cycle ?? 0;
            setRuntime(data);
          } else if (key === "neurons") {
            prevNeurons.current = neurons.length;
            setNeurons(data.neurons || []);
          } else if (key === "thoughts") {
            setThoughts(data);
          }
        }).catch(() => setErrors(e => ({ ...e, [key]: true })));
      } else {
        setErrors(e => ({ ...e, [key]: true }));
      }
    });
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const setSleepMode = async (mode: string) => {
    try {
      const res = await api(`/api/v1/runtime/sleep-mode?mode=${mode}`, { method: "POST" });
      if (res.ok) fetchData();
    } catch {}
    setSleepModeOpen(false);
  };

  if (!runtime && !errors["runtime"]) {
    return <div className="p-6"><p className="text-gray-500 text-sm">Loading AEON Life dashboard...</p></div>;
  }

  const rd = runtime;
  const active = neurons.filter(n => n.sleep_mode === "ACTIVE");
  const sleeping = neurons.filter(n => n.sleep_mode === "SLEEP");
  const learning = neurons.filter(n => n.sleep_mode === "LEARNING");
  const filteredNeurons = neurons.filter(n =>
    !searchNeuron || n.id.toLowerCase().includes(searchNeuron.toLowerCase())
  );

  const buckets = [0, 0, 0, 0, 0];
  for (const n of neurons) {
    const idx = Math.min(4, Math.floor(n.energy_state * 5));
    buckets[idx]++;
  }
  const maxBucket = Math.max(...buckets, 1);

  const sleepModes = ["ACTIVE", "LEARNING", "REFLECTION", "CONSOLIDATION", "SLEEP"];

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center text-sm font-bold">L</div>
          <div>
            <h1 className="text-xl font-bold">Cognitive Life</h1>
            <p className="text-xs text-gray-400">Lifecycle & Self-Regulation</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${rd ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{rd ? 'Live — AEON lifecycle' : 'Disconnected'}</span>
        <Badge className="text-primary bg-primary/10">{rd?.phase || "---"}</Badge>
        <div className="relative">
          <button onClick={() => setSleepModeOpen(!sleepModeOpen)}
            className={`text-[10px] font-mono px-2 py-0.5 rounded cursor-pointer ${
              rd?.sleep_mode === "ACTIVE" ? "text-green-400 bg-green-400/10" :
              rd?.sleep_mode === "SLEEP" ? "text-blue-400 bg-blue-400/10" :
              "text-yellow-400 bg-yellow-400/10"
            }`}>
            {rd?.sleep_mode || "---"} ▾
          </button>
          {sleepModeOpen && (
            <div className="absolute right-0 top-full mt-1 bg-gray-900 border border-white/10 rounded-lg shadow-xl z-10 py-1 min-w-[120px]">
              {sleepModes.map(m => (
                <button key={m} onClick={() => setSleepMode(m)}
                  className={`block w-full text-left px-3 py-1 text-[11px] hover:bg-white/5 ${
                    rd?.sleep_mode === m ? "text-white bg-white/5" : "text-gray-400"
                  }`}>
                  {m}
                </button>
              ))}
            </div>
          )}
        </div>
        <button onClick={fetchData} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      {errors["runtime"] && !rd && (
        <div className="text-xs text-red-400 bg-red-400/10 rounded-lg p-3">Failed to load runtime state</div>
      )}

      {rd && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <MetricCard label="Uptime" value={formatUptime(rd.uptime_seconds)} />
            <MetricCard label="Cycles" value={String(rd.cycle)} />
            <MetricCard label="Last Cycle" value={`${rd.last_cycle_ms.toFixed(1)}ms`} />
            <MetricCard label="Workers" value={String(rd.workers)} />
            <MetricCard label="Neurons" value={String(rd.neurons.total)} />
            <MetricCard label="Active" value={String(rd.neurons.active)} color="text-green-400" />
            <MetricCard label="Sleeping" value={String(rd.neurons.sleeping)} color="text-blue-400" />
            <MetricCard label="Learning" value={String(rd.neurons.learning)} color="text-yellow-400" />
            <MetricCard label="Connections" value={String(rd.network.connections)} />
            <MetricCard label="Messages" value={String(rd.pending_messages)} />
            <MetricCard label="Thoughts" value={String(rd.internal_thoughts)} />
            <MetricCard label="Broadcasts" value={String(rd.broadcasts)} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {sectionCard("Neuron States",
              <>
                <input value={searchNeuron} onChange={e => setSearchNeuron(e.target.value)}
                  placeholder="Filter neurons..." readOnly={neurons.length === 0}
                  className="mb-2 w-full bg-white/5 border border-white/10 rounded px-2 py-1 text-xs text-white placeholder-gray-500" />
                <div className="text-[10px] text-gray-500 mb-2">
                  {filteredNeurons.length} / {neurons.length} neurons
                </div>
                <div className="space-y-0.5 max-h-64 overflow-y-auto">
                  {filteredNeurons.slice(0, 40).map((n) => (
                    <div key={n.id} className="flex items-center justify-between text-[11px] font-mono hover:bg-white/5 rounded px-1">
                      <div className="flex items-center gap-2 min-w-0">
                        <SleepDot mode={n.sleep_mode} />
                        <span className="text-gray-300 truncate max-w-[80px]">{n.id}</span>
                        {n.internal_goal && <span className="text-[9px] text-purple-400">goal</span>}
                      </div>
                      <div className="flex gap-2 text-gray-500 shrink-0">
                        <span title={`Energy: ${n.energy_state}`} className="text-green-400/70">{n.energy_state.toFixed(2)}</span>
                        <span title={`Activity: ${n.activity_level}`}>{n.activity_level.toFixed(2)}</span>
                        <span title={`Confidence: ${n.confidence}`} className="text-blue-400/70">{n.confidence.toFixed(2)}</span>
                        <span title={`Connections: ${n.connections}`} className="text-gray-600">{n.connections}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}

            {sectionCard("Internal Thoughts",
              thoughts ? (
                <>
                  <div className="flex gap-3 text-[10px] text-gray-500 mb-2">
                    <span>Active: {thoughts.active_thoughts}</span>
                    <span>Total: {thoughts.total_generated}</span>
                    <span>Cooldown: {thoughts.cooldown_remaining.toFixed(0)}s</span>
                  </div>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {thoughts.recent_thoughts.slice(0, 10).map((t) => (
                      <div key={t.thought_id} className="text-[11px] font-mono border-l-2 pl-2"
                        style={{ borderColor: t.resolved ? "#ffffff20" : "#22c55e40" }}>
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <Badge className={categoryColors[t.category] || "text-gray-400 bg-gray-400/10"}>
                            {t.category}
                          </Badge>
                          <span className={`text-[9px] ${sourceColors[t.source] || "text-gray-500"}`}>
                            {t.source}
                          </span>
                          <span className="text-gray-600 text-[9px]">
                            {new Date(t.timestamp * 1000).toLocaleTimeString()}
                          </span>
                          <span className={`text-[9px] ${t.resolved ? "text-gray-600" : "text-green-400"}`}>
                            {t.resolved ? "done" : "active"}
                          </span>
                          <span className="text-gray-600 text-[9px] ml-auto">c:{t.confidence.toFixed(2)}</span>
                        </div>
                        <p className="text-gray-300 mt-0.5 text-[10px]">{t.content}</p>
                      </div>
                    ))}
                    {thoughts.recent_thoughts.length === 0 && (
                      <p className="text-gray-500 text-xs">No active thoughts</p>
                    )}
                  </div>
                </>
              ) : <p className="text-xs text-gray-500">{errors["thoughts"] ? "Error" : "Loading..."}</p>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {sectionCard("Neuron Energy Distribution",
              <div className="grid grid-cols-5 gap-1 h-20 items-end">
                {buckets.map((count, i) => (
                  <div key={i} className="flex flex-col items-center gap-1">
                    <div className="w-full bg-green-500/30 rounded-t transition-all"
                      style={{ height: `${(count / maxBucket) * 100}%`, minHeight: count > 0 ? "4px" : "0px" }} />
                    <span className="text-[9px] text-gray-500">{i * 0.2}-{(i + 1) * 0.2}</span>
                    <span className="text-[8px] text-gray-600">{count}</span>
                  </div>
                ))}
              </div>
            )}

            {sectionCard("Recent Activity",
              <div className="text-[11px] font-mono text-gray-400 space-y-1">
                <div>Active neurons: {active.length} / {neurons.length}</div>
                <div>Sleeping neurons: {sleeping.length}</div>
                <div>Learning neurons: {learning.length}</div>
                <div>Cycles completed: {rd.cycle} {rd.cycle > prevCycle.current ? <span className="text-green-400">+{rd.cycle - prevCycle.current}</span> : ""}</div>
                <div>Network connections: {rd.network.connections}</div>
                <div>Connections pruned: {rd.network.pruned}</div>
                <div>Connections created: {rd.network.created}</div>
                <div>Messages pending: {rd.pending_messages}</div>
                <div>Thoughts total: {rd.internal_thoughts}</div>
                <div>Broadcasts: {rd.broadcasts}</div>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {rd.language && sectionCard("Language",
              <div className="text-xs space-y-1">
                <div className="flex justify-between"><span className="text-gray-400">Vocabulary</span><span className="text-white">{rd.language.vocab_size}</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Concepts</span><span className="text-white">{rd.language.concepts}</span></div>
                {rd.language.last_thought && (
                  <div className="pt-2 border-t border-white/5">
                    <div className="text-gray-500 text-[10px] mb-0.5">Last thought:</div>
                    <div className="text-gray-300 text-[10px] font-mono">{typeof rd.language.last_thought === "string" ? rd.language.last_thought.substring(0, 80) : (rd.language.last_thought.content || "").substring(0, 80)}</div>
                  </div>
                )}
              </div>
            )}
            {rd.concepts && sectionCard("Concepts",
              <div className="text-xs space-y-1">
                <div className="flex justify-between"><span className="text-gray-400">Total</span><span className="text-white">{rd.concepts.total}</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Evolved</span><span className="text-green-400">{rd.concepts.evolved}</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Emergent</span><span className="text-purple-400">{rd.concepts.emergent}</span></div>
              </div>
            )}
            {rd.reality && sectionCard("Reality Alignment",
              <div className="text-xs space-y-1">
                <div className="flex justify-between"><span className="text-gray-400">Alignment</span><span className="text-cyan-400">{(rd.reality.alignment * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Epistemic</span><span className="text-cyan-400">{(rd.reality.epistemic_index * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Hypotheses</span><span className="text-white">{rd.reality.hypotheses}</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Observations</span><span className="text-white">{rd.reality.observations}</span></div>
                <div className="flex justify-between"><span className="text-gray-400">Revisions</span><span className="text-yellow-400">{rd.reality.revisions}</span></div>
              </div>
            )}
          </div>

          {rd.substrate && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {sectionCard("Neural Substrate",
                <div className="text-xs space-y-2">
                  <div className="flex justify-between"><span className="text-gray-400">Functional Networks</span><span className="text-white">{rd.substrate.functional_networks}</span></div>
                  <div className="grid grid-cols-4 gap-2">
                    <MiniGauge label="Plasticity" value={(rd.substrate.plasticity * 100).toFixed(0) + "%"} color="text-orange-400" />
                    <MiniGauge label="Coherence" value={(rd.substrate.coherence * 100).toFixed(0) + "%"} color="text-blue-400" />
                    <MiniGauge label="Specialization" value={(rd.substrate.specialization_index * 100).toFixed(0) + "%"} color="text-purple-400" />
                    <MiniGauge label="Conn. Density" value={(rd.substrate.connection_density * 100).toFixed(0) + "%"} color="text-green-400" />
                  </div>
                </div>
              )}
              {sectionCard("Neuron Summary",
                <div className="text-xs space-y-2">
                  <div className="flex justify-between"><span className="text-gray-400">Total neurons (API)</span><span className="text-white">{neurons.length}</span></div>
                  <div className="flex justify-between"><span className="text-gray-400">Active</span><span className="text-green-400">{active.length}</span></div>
                  <div className="flex justify-between"><span className="text-gray-400">Sleeping</span><span className="text-blue-400">{sleeping.length}</span></div>
                  <div className="flex justify-between"><span className="text-gray-400">Learning</span><span className="text-yellow-400">{learning.length}</span></div>
                  {neurons.length > 0 && (
                    <div className="mt-2">
                      <div className="flex justify-between text-[10px] text-gray-500 mb-0.5">
                        <span>Avg Energy</span>
                        <span>{(neurons.reduce((s, n) => s + n.energy_state, 0) / neurons.length * 100).toFixed(0)}%</span>
                      </div>
                      <div className="w-full h-1.5 bg-white/10 rounded-full overflow-hidden">
                        <div className="h-full bg-green-500 rounded-full" style={{
                          width: `${neurons.reduce((s, n) => s + n.energy_state, 0) / neurons.length * 100}%`
                        }} />
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
