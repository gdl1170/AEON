import React, { memo, useState, useEffect, useCallback } from "react";
import { readable } from "../lib/color";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

interface TransparencyReport {
  interaction_id: string;
  what_was_learned: string[];
  what_was_updated: string[];
  what_changed: string[];
  what_remains_uncertain: string[];
  new_concepts_emerged: string[];
  knowledge_gaps_identified: string[];
  confidence_delta: number;
  memory_consolidated: number;
  exploration_triggered: boolean;
  latency_ms: number;
}

interface TransparencyData {
  reports: TransparencyReport[];
  total: number;
}

function MiniSection({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`glass rounded-lg p-1.5 border border-white/5 relative overflow-hidden ${className}`}>
      <div className="grid-bg opacity-10 absolute inset-0 pointer-events-none" />
      <div className="relative">
        <div className="flex items-center gap-1 mb-1.5">
          <div className="h-[1px] flex-1 bg-gradient-to-r from-primary/40 to-transparent" />
          <span className="text-2xs font-semibold text-primary uppercase tracking-[0.2em]">{title}</span>
          <div className="h-[1px] flex-1 bg-gradient-to-l from-primary/40 to-transparent" />
        </div>
        {children}
      </div>
    </div>
  );
}

function Pill({ label, color }: { label: string; color: string }) {
  return (
    <span className="inline-block text-2xs font-mono px-1.5 py-[1px] rounded-full border bg-white/[0.03]" style={{ borderColor: color + "44", color: readable(color) }}>
      {label}
    </span>
  );
}

const TransparencyPanel: React.FC = () => {
  const [data, setData] = useState<TransparencyData | null>(null);
  const [expanded, setExpanded] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const res = await api("/api/v1/cognitive/transparency?limit=3");
      if (res.ok) {
        const d = await res.json();
        setData(d);
      }
    } catch {}
  }, []);

  useEffect(() => {
    fetchData();
    const iv = visibleInterval(fetchData, 10000);
    return () => clearInterval(iv);
  }, [fetchData]);

  const latest = data?.reports?.[0];

  if (!latest) {
    return (
      <MiniSection title="Cognitive Transparency · 0">
        <div className="text-2xs text-gray-600 font-mono text-center py-2">
          In attesa di interazioni...
        </div>
      </MiniSection>
    );
  }

  const hasLearning = latest.what_was_learned.length > 0;
  const hasChanges = latest.what_changed.length > 0;
  const hasUncertainties = latest.what_remains_uncertain.length > 0;

  return (
    <MiniSection title={`Transparency · ${data?.total ?? 0} reports`}>
      <div className="space-y-1">
        {hasLearning && (
          <div className="space-y-[1px]">
            <div className="text-2xs text-green-400 font-mono uppercase tracking-wider">Appreso</div>
            {latest.what_was_learned.slice(0, expanded ? 5 : 2).map((item, i) => (
              <div key={i} className="text-2xs text-gray-300 font-mono flex items-start gap-1">
                <span className="text-green-400 mt-[2px]">+</span>
                <span className="truncate">{item}</span>
              </div>
            ))}
          </div>
        )}
        {hasChanges && (
          <div className="space-y-[1px]">
            <div className="text-2xs text-blue-400 font-mono uppercase tracking-wider">Cambiato</div>
            {latest.what_changed.slice(0, expanded ? 3 : 1).map((item, i) => (
              <div key={i} className="text-2xs text-gray-300 font-mono flex items-start gap-1">
                <span className="text-blue-400 mt-[2px]">~</span>
                <span className="truncate">{item}</span>
              </div>
            ))}
          </div>
        )}
        {hasUncertainties && (
          <div className="space-y-[1px]">
            <div className="text-2xs text-yellow-400 font-mono uppercase tracking-wider">Incertezze</div>
            {latest.what_remains_uncertain.slice(0, expanded ? 3 : 1).map((item, i) => (
              <div key={i} className="text-2xs text-gray-300 font-mono flex items-start gap-1">
                <span className="text-yellow-400 mt-[2px]">?</span>
                <span className="truncate">{item}</span>
              </div>
            ))}
          </div>
        )}
        <div className="flex flex-wrap gap-1 pt-0.5">
          {latest.confidence_delta !== 0 && (
            <Pill
              label={`Conf ${latest.confidence_delta > 0 ? "+" : ""}${(latest.confidence_delta * 100).toFixed(0)}%`}
              color={latest.confidence_delta > 0 ? "#22c55e" : "#ef4444"}
            />
          )}
          {latest.memory_consolidated > 0 && (
            <Pill label={`+${latest.memory_consolidated} mem`} color="#3b82f6" />
          )}
          {latest.new_concepts_emerged.length > 0 && (
            <Pill label={`+${latest.new_concepts_emerged.length} conc`} color="#a855f7" />
          )}
          {latest.knowledge_gaps_identified.length > 0 && (
            <Pill label={`${latest.knowledge_gaps_identified.length} gap`} color="#f59e0b" />
          )}
          {latest.exploration_triggered && (
            <Pill label="exploring" color="#14b8a6" />
          )}
          <Pill label={`${latest.latency_ms.toFixed(0)}ms`} color="#6b7280" />
        </div>
        {(hasLearning || hasChanges || hasUncertainties) && (
          <button
            onClick={() => setExpanded(!expanded)}
            className="text-2xs text-gray-600 font-mono hover:text-gray-400 transition-colors"
          >
            {expanded ? "mostra meno" : `mostra tutto (${data?.total ?? 0})`}
          </button>
        )}
      </div>
    </MiniSection>
  );
};

export default memo(TransparencyPanel);
