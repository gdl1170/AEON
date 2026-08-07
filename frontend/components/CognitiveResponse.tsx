import { useState } from "react";
import { useLanguage } from "../contexts/LanguageContext";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export interface CognitiveResponseData {
  response_id: string;
  question: string;
  answer: string;
  executive_summary: string;
  confidence_score: number;
  confidence_level: string;
  confidence_motivation: string;
  knowledge_state: { status: string; label: string; description: string } | null;
  sources: { name: string; source_type: string; reliability: number; relevance: number; excerpt: string; selection_reason: string }[];
  evidence_details: { origin: string; concepts: string[]; weight: number; reliability: number }[];
  reasoning_steps: { step: number; rule: string; input: string; inference: string; assumptions: string[]; confidence: number }[];
  knowledge_used: { num_concepts: number; num_relations: number; num_sources: number; num_documents: number; num_inferences: number };
  knowledge_produced: { new_entities: number; new_concepts: number; new_relations: number; new_rules: number; new_hypotheses: number; new_capabilities: number; memory_updated: boolean };
  knowledge_evolution: { memory_changed: boolean; ontology_changed: boolean; world_model_changed: boolean; capabilities_changed: boolean; identity_changed: boolean; before: string; after: string } | null;
  missing_information: string[];
  contradictions: { source_a: string; conclusion_a: string; source_b: string; conclusion_b: string }[];
  cognitive_version: { state_id: string; knowledge_version: string; ontology_version: string; memory_version: string; timestamp: number };
  cer: { reliability: string; num_sources: number; num_evidence: number; num_concepts: number; num_relations: number; num_inferences: number; quality: number; coverage: number; uncertainty_areas: string[] };
}

const KNOWLEDGE_ICONS: Record<string, string> = {
  confirmed: "\u2714", hypothesis: "\u26A0", incomplete: "\u2753", evolving: "\uD83D\uDD04", contradictory: "\u26D4",
};

const KNOWLEDGE_COLORS: Record<string, string> = {
  confirmed: "text-green-400 border-green-500/30 bg-green-500/10",
  hypothesis: "text-yellow-400 border-yellow-500/30 bg-yellow-500/10",
  incomplete: "text-blue-400 border-blue-500/30 bg-blue-500/10",
  evolving: "text-purple-400 border-purple-500/30 bg-purple-500/10",
  contradictory: "text-red-400 border-red-500/30 bg-red-500/10",
};

function Panel({ title, icon, open, onToggle, children }: { title: string; icon: string; open: boolean; onToggle: () => void; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-white/10 overflow-hidden transition-all">
      <button onClick={onToggle} className="w-full flex items-center gap-2.5 px-4 py-2.5 text-left hover:bg-white/[0.02] transition-colors">
        <span className="text-sm">{icon}</span>
        <span className="text-[12px] font-semibold text-gray-200 flex-1">{title}</span>
        <span className={`text-[10px] text-gray-600 transition-transform ${open ? "rotate-180" : ""}`}>\u25BC</span>
      </button>
      {open && <div className="px-4 pb-3 pt-1 border-t border-white/5">{children}</div>}
    </div>
  );
}

function ConfidenceStars({ level }: { level: string }) {
  const stars = level.includes("\u2605\u2605\u2605\u2605\u2605") ? 5
    : level.includes("\u2605\u2605\u2605\u2605") ? 4
    : level.includes("\u2605\u2605\u2605") ? 3
    : level.includes("\u2605\u2605") ? 2
    : level.includes("\u2605") ? 1 : 0;
  return (
    <span className="text-yellow-400 text-xs tracking-wider">
      {"\u2605".repeat(stars)}{"\u2606".repeat(5 - stars)}
    </span>
  );
}

export default function CognitiveResponse({ data, onClose }: { data: CognitiveResponseData; onClose?: () => void }) {
  const { t } = useLanguage();
  const [panels, setPanels] = useState<Record<string, boolean>>({
    summary: true, sources: false, evidence: false, reasoning: false,
    knowledge: false, evolution: false, missing: false, contradictions: false,
    version: false, cer: false,
  });
  const toggle = (key: string) => setPanels(p => ({ ...p, [key]: !p[key] }));

  const kstate = data.knowledge_state;
  const kv = data.cognitive_version || {};
  const cer = data.cer;

  return (
    <div className="space-y-2 text-sm text-gray-300">
      {/* Header: question + version badge */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <h3 className="text-sm font-bold text-white mb-1">{data.question}</h3>
          <p className="text-[12px] text-gray-400 leading-relaxed">{data.answer}</p>
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0">
          {data.response_id && (
            <button onClick={onClose} className="text-[9px] font-mono text-gray-600 hover:text-gray-300 px-1.5 py-0.5 rounded border border-white/10 hover:border-white/20 transition-all">
              #{data.response_id.slice(0, 8)}
            </button>
          )}
        </div>
      </div>

      {/* Confidence bar */}
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1.5 rounded-full bg-white/5 overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{
              width: `${data.confidence_score * 100}%`,
              backgroundColor: data.confidence_score > 0.7 ? "#22c55e" : data.confidence_score > 0.4 ? "#eab308" : "#ef4444",
            }}
          />
        </div>
        <span className="text-[10px] font-mono text-gray-500">{Math.round(data.confidence_score * 100)}%</span>
      </div>

      {/* Knowledge state badge */}
      {kstate && (
        <div className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-lg border text-[10px] font-medium ${KNOWLEDGE_COLORS[kstate.status] || "text-gray-400 border-white/10"}`}>
          <span>{KNOWLEDGE_ICONS[kstate.status] || "\u2753"}</span>
          <span>{kstate.label}</span>
        </div>
      )}

      {/* Panels */}
      <div className="space-y-1.5 mt-3">
        <Panel title={t.cre.executiveSummary} icon={"\uD83D\uDCCB"} open={panels.summary} onToggle={() => toggle("summary")}>
          <p className="text-[12px] text-gray-400 leading-relaxed">{data.executive_summary}</p>
          {data.confidence_motivation && (
            <p className="text-[10px] text-gray-500 mt-2 italic">{data.confidence_motivation}</p>
          )}
        </Panel>

        <Panel title={`${t.cre.sources} (${data.sources.length})`} icon={"\uD83D\uDCC4"} open={panels.sources} onToggle={() => toggle("sources")}>
          {data.sources.length === 0 ? (
            <p className="text-[11px] text-gray-500">{t.cre.noSources}</p>
          ) : (
            <div className="space-y-2">
              {data.sources.map((s, i) => (
                <div key={i} className="p-2.5 rounded-lg border border-white/5 bg-white/[0.015]">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-[12px] font-semibold text-gray-200">{s.name}</span>
                    <span className="text-[9px] font-mono text-gray-600 uppercase">{s.source_type}</span>
                  </div>
                  {s.excerpt && <p className="text-[11px] text-gray-500 mb-1.5 leading-relaxed">{s.excerpt}</p>}
                  <div className="flex items-center gap-3 text-[10px] text-gray-600">
                    <span>{t.cre.reliability}: <span className="text-gray-400">{Math.round(s.reliability * 100)}%</span></span>
                    <span>{t.cre.relevance}: <span className="text-gray-400">{Math.round(s.relevance * 100)}%</span></span>
                  </div>
                  {s.selection_reason && <p className="text-[10px] text-gray-600 mt-1 italic">{s.selection_reason}</p>}
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title={`${t.cre.evidence} (${data.evidence_details.length})`} icon={"\uD83D\uDD0D"} open={panels.evidence} onToggle={() => toggle("evidence")}>
          {data.evidence_details.length === 0 ? (
            <p className="text-[11px] text-gray-500">{t.cre.noEvidence}</p>
          ) : (
            <div className="space-y-1.5">
              {data.evidence_details.map((e, i) => (
                <div key={i} className="flex items-center justify-between p-2 rounded-lg border border-white/5">
                  <div className="flex-1 min-w-0">
                    <span className="text-[11px] text-gray-300">{e.origin}</span>
                    {e.concepts.length > 0 && (
                      <div className="flex gap-1 mt-0.5 flex-wrap">
                        {e.concepts.map((c, ci) => <span key={ci} className="text-[9px] px-1.5 py-0.5 rounded bg-white/5 text-gray-500">{c}</span>)}
                      </div>
                    )}
                  </div>
                  <div className="text-right shrink-0 ml-2">
                    <div className="text-[10px] font-mono text-gray-500">{Math.round(e.weight * 100)}%</div>
                    <div className="text-[9px] text-gray-600">{t.cre.weight}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title={`${t.cre.reasoning} (${data.reasoning_steps.length} steps)`} icon={"\uD83E\uDDE0"} open={panels.reasoning} onToggle={() => toggle("reasoning")}>
          {data.reasoning_steps.length === 0 ? (
            <p className="text-[11px] text-gray-500">{t.cre.noReasoning}</p>
          ) : (
            <div className="space-y-2">
              {data.reasoning_steps.map((s, i) => (
                <div key={i} className="relative pl-5 border-l-2 border-primary/30 pb-2 last:pb-0">
                  <div className="absolute -left-[5px] top-0 w-2 h-2 rounded-full bg-primary/50" />
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-[10px] font-bold text-primary uppercase">{s.rule}</span>
                    <span className="text-[9px] text-gray-600">step {s.step}</span>
                    <span className="text-[9px] text-gray-600 ml-auto">{Math.round(s.confidence * 100)}%</span>
                  </div>
                  <p className="text-[11px] text-gray-400 leading-relaxed">{s.inference}</p>
                  {s.assumptions.length > 0 && (
                    <div className="flex gap-1 mt-1 flex-wrap">
                      {s.assumptions.map((a, ai) => <span key={ai} className="text-[9px] px-1.5 py-0.5 rounded bg-yellow-500/10 text-yellow-500/70">{a}</span>)}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title={t.cre.knowledgeUsed} icon={"\uD83D\uDCDA"} open={panels.knowledge} onToggle={() => toggle("knowledge")}>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <h4 className="text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-2">{t.cre.used}</h4>
              <div className="space-y-1 text-[11px] text-gray-400">
                <div className="flex justify-between"><span>Concepts</span><span className="font-mono text-gray-300">{data.knowledge_used?.num_concepts ?? 0}</span></div>
                <div className="flex justify-between"><span>Relations</span><span className="font-mono text-gray-300">{data.knowledge_used?.num_relations ?? 0}</span></div>
                <div className="flex justify-between"><span>Sources</span><span className="font-mono text-gray-300">{data.knowledge_used?.num_sources ?? 0}</span></div>
                <div className="flex justify-between"><span>Inferences</span><span className="font-mono text-gray-300">{data.knowledge_used?.num_inferences ?? 0}</span></div>
              </div>
            </div>
            <div>
              <h4 className="text-[10px] font-bold text-gray-500 uppercase tracking-wider mb-2">{t.cre.produced}</h4>
              <div className="space-y-1 text-[11px] text-gray-400">
                <div className="flex justify-between"><span>New entities</span><span className="font-mono text-gray-300">{data.knowledge_produced?.new_entities ?? 0}</span></div>
                <div className="flex justify-between"><span>New concepts</span><span className="font-mono text-gray-300">{data.knowledge_produced?.new_concepts ?? 0}</span></div>
                <div className="flex justify-between"><span>New hypotheses</span><span className="font-mono text-gray-300">{data.knowledge_produced?.new_hypotheses ?? 0}</span></div>
                <div className="flex items-center gap-1.5">
                  <span className={`w-1.5 h-1.5 rounded-full ${data.knowledge_produced?.memory_updated ? "bg-green-500" : "bg-gray-600"}`} />
                  <span className="text-[10px] text-gray-500">Memory {data.knowledge_produced?.memory_updated ? "updated" : "unchanged"}</span>
                </div>
              </div>
            </div>
          </div>
        </Panel>

        <Panel title={t.cre.knowledgeEvolution} icon={"\uD83D\uDD04"} open={panels.evolution} onToggle={() => toggle("evolution")}>
          {data.knowledge_evolution ? (
            <div>
              <div className="grid grid-cols-2 gap-2 mb-3">
                {[
                  { key: "memory_changed", label: "Memory" },
                  { key: "ontology_changed", label: "Ontology" },
                  { key: "world_model_changed", label: "World Model" },
                  { key: "identity_changed", label: "Identity" },
                ].map(item => (
                  <div key={item.key} className="flex items-center gap-2 p-1.5 rounded-lg border border-white/5">
                    <span className={`w-2 h-2 rounded-full ${(data.knowledge_evolution as any)[item.key] ? "bg-green-500" : "bg-gray-600"}`} />
                    <span className="text-[11px] text-gray-400">{item.label}</span>
                    <span className="text-[9px] text-gray-600 ml-auto">{(data.knowledge_evolution as any)[item.key] ? "changed" : "unchanged"}</span>
                  </div>
                ))}
              </div>
              <div className="flex items-center gap-3 text-[10px] text-gray-600">
                <span>{t.cre.before}: <span className="text-gray-500">{data.knowledge_evolution.before}</span></span>
                <span>{t.cre.after}: <span className="text-gray-500">{data.knowledge_evolution.after}</span></span>
              </div>
            </div>
          ) : (
            <p className="text-[11px] text-gray-500">{t.cre.noEvolution}</p>
          )}
        </Panel>

        <Panel title={`${t.cre.missingInfo} (${data.missing_information.length})`} icon={"\u2753"} open={panels.missing} onToggle={() => toggle("missing")}>
          {data.missing_information.length === 0 ? (
            <p className="text-[11px] text-gray-500">{t.cre.noMissingInfo}</p>
          ) : (
            <ul className="space-y-1">
              {data.missing_information.map((m, i) => (
                <li key={i} className="flex items-start gap-2 text-[11px] text-gray-400">
                  <span className="text-yellow-500 mt-0.5">\u26A0</span>
                  <span>{m}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title={`${t.cre.contradictions} (${data.contradictions.length})`} icon={"\u26D4"} open={panels.contradictions} onToggle={() => toggle("contradictions")}>
          {data.contradictions.length === 0 ? (
            <p className="text-[11px] text-gray-500">{t.cre.noContradictions}</p>
          ) : (
            <div className="space-y-2">
              {data.contradictions.map((c, i) => (
                <div key={i} className="p-2.5 rounded-lg border border-red-500/20 bg-red-500/5">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <div className="text-[10px] font-semibold text-gray-300 mb-0.5">{c.source_a}</div>
                      <div className="text-[11px] text-gray-500">{c.conclusion_a}</div>
                    </div>
                    <div>
                      <div className="text-[10px] font-semibold text-gray-300 mb-0.5">{c.source_b}</div>
                      <div className="text-[11px] text-gray-500">{c.conclusion_b}</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title={t.cre.cognitiveVersion} icon={"\uD83D\uDD22"} open={panels.version} onToggle={() => toggle("version")}>
          <div className="grid grid-cols-2 gap-2">
            {[
              { label: t.cre.state, value: kv.state_id },
              { label: t.cre.knowledge, value: kv.knowledge_version },
              { label: t.cre.ontology, value: kv.ontology_version },
              { label: t.cre.memory, value: kv.memory_version },
            ].map(item => (
              <div key={item.label} className="flex items-center justify-between p-2 rounded-lg border border-white/5">
                <span className="text-[10px] text-gray-500">{item.label}</span>
                <span className="text-[11px] font-mono text-gray-300">{item.value || "-"}</span>
              </div>
            ))}
          </div>
          {kv.timestamp > 0 && (
            <p className="text-[10px] text-gray-600 mt-2">{new Date(kv.timestamp * 1000).toLocaleString()}</p>
          )}
        </Panel>

        <Panel title={t.cre.cer} icon={"\uD83D\uDCCA"} open={panels.cer} onToggle={() => toggle("cer")}>
          {cer ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-[10px] text-gray-500">{t.cre.reliability}:</span>
                <span className="text-[11px] font-semibold text-gray-200">{cer.reliability || "-"}</span>
                <ConfidenceStars level={cer.reliability || ""} />
              </div>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { label: "Sources", value: cer.num_sources },
                  { label: "Evidence", value: cer.num_evidence },
                  { label: "Concepts", value: cer.num_concepts },
                  { label: "Relations", value: cer.num_relations },
                  { label: "Inferences", value: cer.num_inferences },
                  { label: "Quality", value: cer.quality ? `${Math.round(cer.quality * 100)}%` : "-" },
                ].map(item => (
                  <div key={item.label} className="text-center p-2 rounded-lg border border-white/5">
                    <div className="text-[13px] font-bold font-mono text-gray-200">{item.value}</div>
                    <div className="text-[9px] text-gray-600">{item.label}</div>
                  </div>
                ))}
              </div>
              {cer.uncertainty_areas?.length > 0 && (
                <div>
                  <div className="text-[10px] font-semibold text-gray-500 mb-1">{t.cre.uncertainty}</div>
                  <ul className="space-y-0.5">
                    {cer.uncertainty_areas.map((u, i) => (
                      <li key={i} className="text-[10px] text-gray-500 flex items-start gap-1.5">
                        <span className="text-yellow-500">\u2022</span>
                        {u}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <p className="text-[11px] text-gray-500">{t.cre.noCer}</p>
          )}
        </Panel>
      </div>

      {/* Actions */}
      <div className="flex flex-wrap gap-1.5 pt-2">
        <ActionButton label={t.cre.viewGraph} onClick={() => {}} />
        <ActionButton label={t.cre.exportJson} onClick={() => {
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a"); a.href = url; a.download = `cre-${data.response_id}.json`; a.click();
          URL.revokeObjectURL(url);
        }} />
        <ActionButton label={t.cre.copyCitations} onClick={() => {
          const text = data.sources.map(s => `${s.name} (${Math.round(s.reliability * 100)}%): ${s.excerpt}`).join("\n\n");
          navigator.clipboard.writeText(text || "No citations available");
        }} />
      </div>
    </div>
  );
}

function ActionButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button onClick={onClick} className="text-[10px] px-2.5 py-1.5 rounded-lg border border-white/10 text-gray-500 hover:text-gray-300 hover:border-white/20 transition-all">
      {label}
    </button>
  );
}
