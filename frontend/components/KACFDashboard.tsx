import { useState, useEffect, useCallback } from "react";
import { api } from "../lib/api";
import { useLanguage } from "../contexts/LanguageContext";

interface KACFMetrics {
  total_items_acquired: number;
  total_items_analyzed: number;
  total_concepts_formed: number;
  total_relations_created: number;
  total_validated: number;
  total_consolidated: number;
  total_integrated: number;
  total_experiences: number;
  total_reflections: number;
  total_forgotten: number;
  total_learned: number;
  total_capabilities_proposed: number;
  pipeline_cycles: number;
  avg_confidence: number;
  avg_importance: number;
  knowledge_coverage: number;
  ontological_density: number;
  learning_rate: number;
  forgetting_rate: number;
}

interface KACFQuality {
  knowledge_coverage: number;
  source_quality: number;
  ontological_density: number;
  accuracy: number;
  coherence: number;
  learning_rate: number;
  forgetting_rate: number;
  emergent_capabilities: number;
  total_concepts: number;
  total_relations: number;
  total_items: number;
  validated_ratio: number;
  consolidated_ratio: number;
}

interface PipelineStatus {
  metrics: KACFMetrics;
  quality: KACFQuality;
  items_total: number;
  concepts_total: number;
  experiences_total: number;
  reflections_total: number;
  capability_proposals: any[];
  cycle_count: number;
  active: boolean;
  cycle_interval: number;
}

interface KACFItem {
  item_id: string;
  content: string;
  phase: string;
  validation_status: string;
  confidence: number;
  importance: number;
  frequency: number;
  utility: number;
  entity_count: number;
  concept_count: number;
  relation_count: number;
  pattern_count: number;
  cluster_count: number;
  decay_score: number;
  access_count: number;
  created_at: number;
}

interface KACFConcept {
  concept_id: string;
  label: string;
  definition: string;
  abstraction_level: number;
  context: string;
  confidence: number;
  importance: number;
  created_at: number;
  access_count: number;
}

interface ExperienceEntry {
  experience_id: string;
  question: string;
  outcome: number;
  feedback: number | null;
  confidence_delta: number;
  learning_effect: number;
}

interface ReflectionEntry {
  timestamp: number;
  inconsistencies: number;
  duplicates: number;
  gaps: number;
  new_connections: number;
  structural_improvements: number;
}

interface CapabilityEntry {
  proposal_id: string;
  capability_type: string;
  name: string;
  description: string;
  priority: number;
  implemented: boolean;
}

type DashboardTab = "overview" | "items" | "concepts" | "acquire" | "experiences" | "reflections" | "capabilities" | "forgetting" | "cycle";

function phaseColor(phase: string): string {
  const colors: Record<string, string> = {
    acquired: "text-blue-400",
    analyzed: "text-cyan-400",
    conceptualized: "text-teal-400",
    ontologized: "text-emerald-400",
    validated: "text-green-400",
    consolidated: "text-yellow-400",
    integrated: "text-orange-400",
    experienced: "text-pink-400",
    reflected: "text-purple-400",
    forgotten: "text-red-400",
    learned: "text-indigo-400",
    capabilitized: "text-violet-400",
  };
  return colors[phase] || "text-gray-400";
}

function validationColor(status: string): string {
  switch (status) {
    case "known": return "text-green-400 bg-green-500/10";
    case "hypothesis": return "text-yellow-400 bg-yellow-500/10";
    case "unverified": return "text-gray-400 bg-gray-500/10";
    case "deprecated": return "text-red-400 bg-red-500/10";
    case "contradicted": return "text-orange-400 bg-orange-500/10";
    default: return "text-gray-500";
  }
}

function MetricCard({ label, value, sub, color }: { label: string; value: string | number; sub?: string; color?: string }) {
  return (
    <div className="glass rounded-lg p-3 border border-white/5">
      <div className="text-[10px] text-gray-500 uppercase tracking-wider">{label}</div>
      <div className={`text-lg font-semibold ${color || "text-white"} mt-0.5`}>{value}</div>
      {sub && <div className="text-[9px] text-gray-600 mt-0.5">{sub}</div>}
    </div>
  );
}

function PhaseBadge({ phase }: { phase: string }) {
  return (
    <span className={`text-[9px] font-mono ${phaseColor(phase)}`}>
      {phase}
    </span>
  );
}

function ValidationBadge({ status }: { status: string }) {
  return (
    <span className={`text-[9px] font-mono px-1.5 py-0.5 rounded ${validationColor(status)}`}>
      {status}
    </span>
  );
}

export default function KACFDashboard() {
  const { t } = useLanguage();
  const [tab, setTab] = useState<DashboardTab>("overview");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [items, setItems] = useState<KACFItem[]>([]);
  const [concepts, setConcepts] = useState<KACFConcept[]>([]);
  const [experiences, setExperiences] = useState<ExperienceEntry[]>([]);
  const [reflections, setReflections] = useState<ReflectionEntry[]>([]);
  const [capabilities, setCapabilities] = useState<CapabilityEntry[]>([]);
  const [loading, setLoading] = useState(true);

  const [acquireContent, setAcquireContent] = useState("");
  const [acquireType, setAcquireType] = useState("document");
  const [acquireResult, setAcquireResult] = useState<any>(null);
  const [forgetThreshold, setForgetThreshold] = useState(0.15);
  const [forgetResult, setForgetResult] = useState<any>(null);
  const [cycleResult, setCycleResult] = useState<any>(null);

  const [itemFilter, setItemFilter] = useState<string>("");
  const [conceptSort, setConceptSort] = useState("importance");

  const fetchStatus = useCallback(async () => {
    try {
      const res = await api("/api/v1/kacf/status");
      if (res.ok) setStatus(await res.json());
    } catch {}
  }, []);

  const fetchItems = useCallback(async (phase?: string) => {
    try {
      let path = "/api/v1/kacf/items?limit=30";
      if (phase) path += `&phase=${phase}`;
      const res = await api(path);
      if (res.ok) {
        const data = await res.json();
        setItems(data.items || []);
      }
    } catch {}
  }, []);

  const fetchConcepts = useCallback(async () => {
    try {
      const res = await api("/api/v1/kacf/concepts?limit=30");
      if (res.ok) {
        const data = await res.json();
        setConcepts(data.concepts || []);
      }
    } catch {}
  }, []);

  const fetchExperiences = useCallback(async () => {
    try {
      const res = await api("/api/v1/kacf/experiences?limit=10");
      if (res.ok) setExperiences((await res.json()).experiences || []);
    } catch {}
  }, []);

  const fetchReflections = useCallback(async () => {
    try {
      const res = await api("/api/v1/kacf/reflections?limit=5");
      if (res.ok) setReflections((await res.json()).reflections || []);
    } catch {}
  }, []);

  const fetchCapabilities = useCallback(async () => {
    try {
      const res = await api("/api/v1/kacf/capabilities");
      if (res.ok) setCapabilities((await res.json()).proposals || []);
    } catch {}
  }, []);

  useEffect(() => {
    fetchStatus();
    fetchItems();
    fetchConcepts();
    fetchExperiences();
    fetchReflections();
    fetchCapabilities();
    setLoading(false);
    const interval = setInterval(() => {
      fetchStatus();
      if (tab === "items") fetchItems(itemFilter);
      if (tab === "concepts") fetchConcepts();
      if (tab === "experiences") fetchExperiences();
      if (tab === "reflections") fetchReflections();
      if (tab === "capabilities") fetchCapabilities();
    }, 5000);
    return () => clearInterval(interval);
  }, [tab, itemFilter, fetchStatus, fetchItems, fetchConcepts, fetchExperiences, fetchReflections, fetchCapabilities]);

  const handleAcquire = async () => {
    if (!acquireContent.trim()) return;
    setAcquireResult(null);
    try {
      const res = await api("/api/v1/kacf/acquire", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: acquireContent, source_type: acquireType, source_location: "manual" }),
      });
      if (res.ok) {
        setAcquireResult(await res.json());
        setAcquireContent("");
        fetchItems();
        fetchConcepts();
        fetchStatus();
      }
    } catch {}
  };

  const handleReflect = async () => {
    try {
      const res = await api("/api/v1/kacf/reflect", { method: "POST" });
      if (res.ok) {
        fetchReflections();
        fetchStatus();
      }
    } catch {}
  };

  const handleForget = async () => {
    setForgetResult(null);
    try {
      const res = await api(`/api/v1/kacf/forget?threshold=${forgetThreshold}`, { method: "POST" });
      if (res.ok) {
        setForgetResult(await res.json());
        fetchItems();
        fetchStatus();
      }
    } catch {}
  };

  const handleCycle = async () => {
    setCycleResult(null);
    try {
      const res = await api("/api/v1/kacf/cycle", { method: "POST" });
      if (res.ok) {
        setCycleResult(await res.json());
        fetchStatus();
        fetchItems();
        fetchConcepts();
        fetchReflections();
      }
    } catch {}
  };

  const handleLearn = async () => {
    try {
      await api("/api/v1/kacf/learn", { method: "POST" });
      fetchStatus();
    } catch {}
  };

  const handleImplement = async (proposalId: string) => {
    try {
      await api("/api/v1/kacf/implement-capability", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ proposal_id: proposalId }),
      });
      fetchCapabilities();
    } catch {}
  };

  const m = status?.metrics;
  const q = status?.quality;

  const tabs: { key: DashboardTab; label: string }[] = [
    { key: "overview", label: t.kacf?.overview || "Overview" },
    { key: "items", label: t.kacf?.items || "Items" },
    { key: "concepts", label: t.kacf?.concepts || "Concepts" },
    { key: "acquire", label: t.kacf?.acquire || "Acquire" },
    { key: "experiences", label: t.kacf?.experiences || "Experiences" },
    { key: "reflections", label: t.kacf?.reflections || "Reflections" },
    { key: "capabilities", label: t.kacf?.capabilities || "Capabilities" },
    { key: "forgetting", label: t.kacf?.forgetting || "Forgetting" },
    { key: "cycle", label: t.kacf?.cycle || "Cycle" },
  ];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <div className="text-primary animate-pulse">{t.kacf?.loading || "Loading KACF..."}</div>
      </div>
    );
  }

  return (
    <div className="p-4 space-y-4 h-full overflow-y-auto scrollbar-thin">
      <div className="flex items-center gap-3 mb-2">
        <h2 className="text-lg font-semibold">{t.kacf?.title || "KACF — Knowledge Acquisition & Cognitive Formation"}</h2>
        <span className={`text-[10px] px-2 py-0.5 rounded-full ${status?.active ? "bg-green-500/20 text-green-400" : "bg-gray-500/20 text-gray-400"}`}>
          {status?.active ? t.kacf?.active || "Active" : t.kacf?.inactive || "Inactive"}
        </span>
        {status && (
          <span className="text-[10px] text-gray-500 font-mono">
            {t.kacf?.cycles || "Cycles"}: {status.cycle_count}
          </span>
        )}
      </div>

      <div className="flex gap-1 overflow-x-auto scrollbar-thin pb-1">
        {tabs.map((tb) => (
          <button
            key={tb.key}
            onClick={() => setTab(tb.key)}
            className={`px-3 py-1.5 rounded-lg text-[11px] font-medium whitespace-nowrap transition-all ${
              tab === tb.key
                ? "bg-primary/20 text-primary border border-primary/30"
                : "text-gray-500 border border-transparent hover:border-white/10 hover:text-gray-300"
            }`}
          >
            {tb.label}
          </button>
        ))}
      </div>

      {/* ── Overview ── */}
      {tab === "overview" && (
        <div className="space-y-4">
          {m && (
            <div>
              <div className="text-xs text-gray-500 mb-2 font-medium">{t.kacf?.pipelineMetrics || "Pipeline Metrics"}</div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2">
                <MetricCard label="Acquired" value={m.total_items_acquired} color="text-blue-400" />
                <MetricCard label="Analyzed" value={m.total_items_analyzed} color="text-cyan-400" />
                <MetricCard label="Concepts" value={m.total_concepts_formed} color="text-teal-400" sub={`${status?.concepts_total} active`} />
                <MetricCard label="Relations" value={m.total_relations_created} color="text-emerald-400" />
                <MetricCard label="Validated" value={m.total_validated} color="text-green-400" />
                <MetricCard label="Consolidated" value={m.total_consolidated} color="text-yellow-400" />
                <MetricCard label="Integrated" value={m.total_integrated} color="text-orange-400" />
                <MetricCard label="Experiences" value={m.total_experiences} color="text-pink-400" />
                <MetricCard label="Reflections" value={m.total_reflections} color="text-purple-400" />
                <MetricCard label="Forgotten" value={m.total_forgotten} color="text-red-400" />
                <MetricCard label="Learned" value={m.total_learned} color="text-indigo-400" />
                <MetricCard label="Capabilities" value={m.total_capabilities_proposed} color="text-violet-400" />
              </div>
            </div>
          )}

          {q && (
            <div>
              <div className="text-xs text-gray-500 mb-2 mt-4 font-medium">{t.kacf?.qualityMetrics || "Quality Metrics"}</div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
                <MetricCard label="Knowledge Coverage" value={`${(q.knowledge_coverage * 100).toFixed(1)}%`} color="text-cyan-400" />
                <MetricCard label="Source Quality" value={`${(q.source_quality * 100).toFixed(1)}%`} color="text-emerald-400" />
                <MetricCard label="Ontological Density" value={q.ontological_density.toFixed(3)} color="text-teal-400" />
                <MetricCard label="Accuracy" value={`${(q.accuracy * 100).toFixed(1)}%`} color="text-green-400" />
                <MetricCard label="Coherence" value={`${(q.coherence * 100).toFixed(1)}%`} color="text-blue-400" />
                <MetricCard label="Learning Rate" value={`${(q.learning_rate * 100).toFixed(1)}%`} color="text-indigo-400" />
                <MetricCard label="Forgetting Rate" value={`${(q.forgetting_rate * 100).toFixed(1)}%`} color="text-orange-400" />
                <MetricCard label="Validated Ratio" value={`${(q.validated_ratio * 100).toFixed(1)}%`} color="text-purple-400" />
                <MetricCard label="Consolidated" value={`${(q.consolidated_ratio * 100).toFixed(1)}%`} color="text-yellow-400" />
                <MetricCard label="Emergent Cap." value={q.emergent_capabilities} color="text-violet-400" />
              </div>
            </div>
          )}

          <div className="flex gap-2">
            <MetricCard label="Avg Confidence" value={m ? `${(m.avg_confidence * 100).toFixed(1)}%` : "—"} color="text-primary" />
            <MetricCard label="Avg Importance" value={m ? m.avg_importance.toFixed(4) : "—"} color="text-yellow-400" />
            <MetricCard label="Total Items" value={status?.items_total || 0} color="text-white" />
            <MetricCard label="Total Concepts" value={status?.concepts_total || 0} color="text-teal-400" />
            <MetricCard label="Experiences" value={status?.experiences_total || 0} color="text-pink-400" />
          </div>
        </div>
      )}

      {/* ── Items ── */}
      {tab === "items" && (
        <div className="space-y-3">
          <div className="flex gap-2 items-center">
            <span className="text-[10px] text-gray-500">{t.kacf?.filter || "Filter"}:</span>
            <select
              value={itemFilter}
              onChange={(e) => { setItemFilter(e.target.value); fetchItems(e.target.value); }}
              className="bg-black/30 border border-white/10 rounded px-2 py-1 text-[11px] text-gray-300"
            >
              <option value="">{t.kacf?.allPhases || "All phases"}</option>
              <option value="acquired">Acquired</option>
              <option value="analyzed">Analyzed</option>
              <option value="conceptualized">Conceptualized</option>
              <option value="ontologized">Ontologized</option>
              <option value="validated">Validated</option>
              <option value="consolidated">Consolidated</option>
              <option value="integrated">Integrated</option>
              <option value="experienced">Experienced</option>
            </select>
            <span className="text-[10px] text-gray-600 font-mono">{items.length} items</span>
          </div>
          <div className="space-y-1">
            {items.length === 0 && (
              <div className="text-xs text-gray-500 text-center py-8">{t.kacf?.noItems || "No knowledge items yet"}</div>
            )}
            {items.map((item) => (
              <div key={item.item_id} className="glass rounded-lg p-3 border border-white/5 hover:border-white/10 transition-all">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[9px] font-mono text-gray-600">{item.item_id}</span>
                  <PhaseBadge phase={item.phase} />
                  <ValidationBadge status={item.validation_status} />
                </div>
                <div className="text-xs text-gray-300 line-clamp-2">{item.content}</div>
                <div className="flex gap-3 mt-1.5 text-[9px] text-gray-600 font-mono">
                  <span>conf: {item.confidence.toFixed(2)}</span>
                  <span>imp: {item.importance.toFixed(3)}</span>
                  <span>freq: {item.frequency}</span>
                  <span>util: {item.utility.toFixed(2)}</span>
                  <span>decay: {item.decay_score.toFixed(3)}</span>
                  <span>ents: {item.entity_count}</span>
                  <span>cons: {item.concept_count}</span>
                  <span>rels: {item.relation_count}</span>
                  <span>access: {item.access_count}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Concepts ── */}
      {tab === "concepts" && (
        <div className="space-y-3">
          <div className="flex gap-2 items-center">
            <span className="text-[10px] text-gray-500">{t.kacf?.sortBy || "Sort"}:</span>
            <select
              value={conceptSort}
              onChange={(e) => setConceptSort(e.target.value)}
              className="bg-black/30 border border-white/10 rounded px-2 py-1 text-[11px] text-gray-300"
            >
              <option value="importance">{t.kacf?.importance || "Importance"}</option>
              <option value="confidence">Confidence</option>
              <option value="abstraction">Abstraction</option>
              <option value="access">Access Count</option>
            </select>
            <span className="text-[10px] text-gray-600 font-mono">{concepts.length} concepts</span>
          </div>
          {concepts.length === 0 && (
            <div className="text-xs text-gray-500 text-center py-8">{t.kacf?.noConcepts || "No concepts formed yet"}</div>
          )}
          {concepts.map((c) => (
            <div key={c.concept_id} className="glass rounded-lg p-3 border border-white/5 hover:border-white/10 transition-all">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-xs font-medium text-primary">{c.label}</span>
                <span className="text-[9px] font-mono text-gray-600">{c.concept_id}</span>
              </div>
              {c.definition && <div className="text-[10px] text-gray-400 mb-1">{c.definition}</div>}
              <div className="flex gap-3 text-[9px] text-gray-600 font-mono">
                <span>conf: {c.confidence.toFixed(2)}</span>
                <span>imp: {c.importance.toFixed(3)}</span>
                <span>abst: {c.abstraction_level.toFixed(2)}</span>
                <span>access: {c.access_count}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Acquire ── */}
      {tab === "acquire" && (
        <div className="space-y-4">
          <div className="glass rounded-lg p-4 border border-white/5">
            <h3 className="text-sm font-medium mb-3">{t.kacf?.acquireNew || "Acquire New Knowledge"}</h3>
            <div className="space-y-3">
              <textarea
                value={acquireContent}
                onChange={(e) => setAcquireContent(e.target.value)}
                placeholder={t.kacf?.acquirePlaceholder || "Enter text content to acquire..."}
                className="w-full bg-black/30 border border-white/10 rounded-lg p-3 text-xs text-gray-300 placeholder-gray-600 resize-none h-24"
              />
              <div className="flex gap-3 items-center">
                <select
                  value={acquireType}
                  onChange={(e) => setAcquireType(e.target.value)}
                  className="bg-black/30 border border-white/10 rounded px-3 py-1.5 text-[11px] text-gray-300"
                >
                  <option value="document">Document</option>
                  <option value="web">Web</option>
                  <option value="structured">Structured</option>
                  <option value="enterprise">Enterprise</option>
                  <option value="experience">Experience</option>
                  <option value="simulation">Simulation</option>
                </select>
                <button
                  onClick={handleAcquire}
                  disabled={!acquireContent.trim()}
                  className="px-4 py-1.5 rounded-lg text-[11px] font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-all disabled:opacity-30"
                >
                  {t.kacf?.acquireBtn || "Acquire & Pipeline"}
                </button>
              </div>
            </div>
            {acquireResult && (
              <div className="mt-3 glass rounded p-3 border border-primary/20">
                <div className="text-[10px] text-gray-500 mb-1">{t.kacf?.result || "Result"}:</div>
                <div className="text-xs text-gray-300 space-y-1">
                  <div>ID: <span className="font-mono text-primary">{acquireResult.item_id}</span></div>
                  <div>Phase: <PhaseBadge phase={acquireResult.phase} /></div>
                  <div>Validation: <ValidationBadge status={acquireResult.validation_status} /></div>
                  <div>Confidence: {(acquireResult.confidence * 100).toFixed(1)}%</div>
                  <div>Importance: {acquireResult.importance.toFixed(4)}</div>
                  <div>Entities: {acquireResult.entities}, Concepts: {acquireResult.concepts}, Relations: {acquireResult.relations}</div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Experiences ── */}
      {tab === "experiences" && (
        <div className="space-y-3">
          <div className="text-xs text-gray-500">{experiences.length} {t.kacf?.experiences || "experiences"}</div>
          {experiences.length === 0 && (
            <div className="text-xs text-gray-500 text-center py-8">{t.kacf?.noExperiences || "No experiences recorded yet"}</div>
          )}
          {experiences.map((e) => (
            <div key={e.experience_id} className="glass rounded-lg p-3 border border-white/5">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-[9px] font-mono text-gray-600">{e.experience_id}</span>
                <span className={`text-[9px] px-1.5 py-0.5 rounded ${e.outcome > 0.6 ? "bg-green-500/10 text-green-400" : e.outcome > 0.3 ? "bg-yellow-500/10 text-yellow-400" : "bg-red-500/10 text-red-400"}`}>
                  outcome: {e.outcome.toFixed(2)}
                </span>
              </div>
              <div className="text-xs text-gray-300 line-clamp-1">{e.question}</div>
              <div className="flex gap-3 text-[9px] text-gray-600 font-mono mt-1">
                {e.feedback !== null && <span>feedback: {e.feedback.toFixed(2)}</span>}
                <span>delta: {e.confidence_delta.toFixed(3)}</span>
                <span>learning: {e.learning_effect.toFixed(3)}</span>
              </div>
            </div>
          ))}
          <div className="flex gap-2">
            <button onClick={handleLearn} className="px-3 py-1.5 rounded-lg text-[11px] font-medium bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 hover:bg-indigo-500/30 transition-all">
              {t.kacf?.runLearning || "Run Learning (Fase 11)"}
            </button>
          </div>
        </div>
      )}

      {/* ── Reflections ── */}
      {tab === "reflections" && (
        <div className="space-y-3">
          <div className="flex gap-2 items-center">
            <button onClick={handleReflect} className="px-4 py-1.5 rounded-lg text-[11px] font-medium bg-purple-500/20 text-purple-400 border border-purple-500/30 hover:bg-purple-500/30 transition-all">
              {t.kacf?.runReflection || "Run Reflection (Fase 9)"}
            </button>
            <span className="text-[10px] text-gray-600 font-mono">{reflections.length} reports</span>
          </div>
          {reflections.length === 0 && (
            <div className="text-xs text-gray-500 text-center py-8">{t.kacf?.noReflections || "No reflections yet. Click to run."}</div>
          )}
          {reflections.map((r, i) => (
            <div key={i} className="glass rounded-lg p-3 border border-white/5">
              <div className="flex gap-3 text-xs">
                <span className="text-purple-400 font-mono">{r.inconsistencies} inc</span>
                <span className="text-yellow-400 font-mono">{r.duplicates} dup</span>
                <span className="text-blue-400 font-mono">{r.gaps} gaps</span>
                <span className="text-emerald-400 font-mono">{r.new_connections} conn</span>
                <span className="text-orange-400 font-mono">{r.structural_improvements} struct</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Capabilities ── */}
      {tab === "capabilities" && (
        <div className="space-y-3">
          <div className="flex gap-2 items-center">
            <button
              onClick={async () => {
                await api("/api/v1/kacf/propose-capabilities", { method: "POST" });
                fetchCapabilities();
                fetchStatus();
              }}
              className="px-4 py-1.5 rounded-lg text-[11px] font-medium bg-violet-500/20 text-violet-400 border border-violet-500/30 hover:bg-violet-500/30 transition-all"
            >
              {t.kacf?.proposeCapabilities || "Propose Capabilities (Fase 12)"}
            </button>
            <span className="text-[10px] text-gray-600 font-mono">{capabilities.length} proposals</span>
          </div>
          {capabilities.length === 0 && (
            <div className="text-xs text-gray-500 text-center py-8">{t.kacf?.noCapabilities || "No capability proposals yet"}</div>
          )}
          {capabilities.map((c) => (
            <div key={c.proposal_id} className="glass rounded-lg p-3 border border-white/5">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-xs font-medium text-violet-400">{c.name}</span>
                <span className={`text-[9px] px-1.5 py-0.5 rounded ${c.implemented ? "bg-green-500/10 text-green-400" : "bg-yellow-500/10 text-yellow-400"}`}>
                  {c.implemented ? "implemented" : "proposed"}
                </span>
                <span className="text-[9px] text-gray-500 font-mono">{c.capability_type}</span>
              </div>
              <div className="text-[10px] text-gray-400">{c.description}</div>
              <div className="flex gap-2 mt-1.5 items-center">
                <span className="text-[9px] text-gray-600 font-mono">priority: {c.priority.toFixed(2)}</span>
                {!c.implemented && (
                  <button
                    onClick={() => handleImplement(c.proposal_id)}
                    className="text-[9px] px-2 py-0.5 rounded bg-green-500/10 text-green-400 hover:bg-green-500/20 transition-all"
                  >
                    {t.kacf?.implement || "Implement"}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* ── Forgetting ── */}
      {tab === "forgetting" && (
        <div className="space-y-4">
          <div className="glass rounded-lg p-4 border border-white/5">
            <h3 className="text-sm font-medium mb-3">{t.kacf?.activeForgetting || "Active Forgetting (Fase 10)"}</h3>
            <div className="flex gap-3 items-center">
              <span className="text-[10px] text-gray-500">{t.kacf?.threshold || "Threshold"}:</span>
              <input
                type="number"
                min="0.01"
                max="0.99"
                step="0.01"
                value={forgetThreshold}
                onChange={(e) => setForgetThreshold(parseFloat(e.target.value))}
                className="bg-black/30 border border-white/10 rounded px-2 py-1 text-[11px] text-gray-300 w-20"
              />
              <button onClick={handleForget} className="px-4 py-1.5 rounded-lg text-[11px] font-medium bg-red-500/20 text-red-400 border border-red-500/30 hover:bg-red-500/30 transition-all">
                {t.kacf?.runForgetting || "Run Forgetting"}
              </button>
            </div>
            {forgetResult && (
              <div className="mt-3 text-xs text-gray-300 space-y-1">
                <div className="text-green-400">Forgotten: {forgetResult.forgotten}</div>
                <div className="text-yellow-400">Archived: {forgetResult.archived}</div>
                <div className="text-red-400">Deprecated: {forgetResult.deprecated}</div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── Cycle ── */}
      {tab === "cycle" && (
        <div className="space-y-4">
          <div className="glass rounded-lg p-4 border border-white/5">
            <h3 className="text-sm font-medium mb-3">{t.kacf?.periodicCycle || "Periodic Maintenance Cycle"}</h3>
            <div className="flex gap-3 items-center">
              <button onClick={handleCycle} className="px-4 py-1.5 rounded-lg text-[11px] font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-all">
                {t.kacf?.runCycle || "Run Full Cycle (Fase 9+10+11+12)"}
              </button>
            </div>
            {cycleResult && (
              <div className="mt-3 space-y-2">
                <div className="glass rounded p-2 border border-white/5">
                  <div className="text-[10px] text-gray-400 mb-1">Forgetting:</div>
                  <div className="flex gap-3 text-[10px]">
                    <span className="text-green-400">Forgotten: {cycleResult.forgetting?.forgotten}</span>
                    <span className="text-yellow-400">Archived: {cycleResult.forgetting?.archived}</span>
                    <span className="text-red-400">Deprecated: {cycleResult.forgetting?.deprecated}</span>
                  </div>
                </div>
                <div className="glass rounded p-2 border border-white/5">
                  <div className="text-[10px] text-gray-400 mb-1">Reflection:</div>
                  <div className="flex gap-3 text-[10px]">
                    <span className="text-purple-400">Inc: {cycleResult.reflection?.inconsistencies}</span>
                    <span className="text-yellow-400">Dup: {cycleResult.reflection?.duplicates}</span>
                    <span className="text-blue-400">Gaps: {cycleResult.reflection?.gaps}</span>
                    <span className="text-emerald-400">Conn: {cycleResult.reflection?.new_connections}</span>
                  </div>
                </div>
                <div className="glass rounded p-2 border border-white/5">
                  <div className="text-[10px] text-gray-400 mb-1">Learning:</div>
                  <div className="flex gap-3 text-[10px]">
                    <span className="text-green-400">Successes: {cycleResult.learning?.successes}</span>
                    <span className="text-red-400">Errors: {cycleResult.learning?.errors}</span>
                    <span className="text-blue-400">Feedback: {cycleResult.learning?.feedback_incorporated}</span>
                  </div>
                </div>
                <div className="glass rounded p-2 border border-white/5">
                  <div className="text-[10px] text-gray-400 mb-1">Quality:</div>
                  {cycleResult.quality_metrics && (
                    <div className="flex gap-3 text-[10px]">
                      <span>Coverage: {(cycleResult.quality_metrics.knowledge_coverage * 100).toFixed(1)}%</span>
                      <span>Accuracy: {(cycleResult.quality_metrics.accuracy * 100).toFixed(1)}%</span>
                      <span>Coherence: {(cycleResult.quality_metrics.coherence * 100).toFixed(1)}%</span>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
