import { useEffect, useMemo, useRef, useState } from "react";
import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type Simulation,
  type SimulationNodeDatum,
} from "d3-force";
import {
  useCognitiveGraphStore,
  type GraphNode,
  type GraphEdge,
  type NodeType,
} from "../../stores/cognitiveGraphStore";
import { getCognitiveGraphStream } from "../../services/cognitiveGraphStream";
import SourceEvolutionPanel from "./SourceEvolutionPanel";
import ReuseAdaptationPanel from "./ReuseAdaptationPanel";
import CognitiveAdaptationPanel from "./CognitiveAdaptationPanel";
import BehaviorChangePanel from "./BehaviorChangePanel";
import EvolutionContinuumPanel from "./EvolutionContinuumPanel";
import SelfCorrectionPanel from "./SelfCorrectionPanel";
import CognitiveContinuityPanel from "./CognitiveContinuityPanel";

const TYPE_META: Record<NodeType, { color: string; label: string }> = {
  SOURCE: { color: "#38bdf8", label: "Source" },
  CHUNK: { color: "#94a3b8", label: "Segment" },
  CANDIDATE: { color: "#facc15", label: "Candidate" },
  CONCEPT: { color: "#4ade80", label: "Concept" },
  RELATION: { color: "#e879f9", label: "Relation" },
  INFERENCE: { color: "#fb923c", label: "Inference" },
};

const TYPE_ORDER: NodeType[] = ["SOURCE", "CHUNK", "CANDIDATE", "CONCEPT", "RELATION", "INFERENCE"];

function typeOf(n: GraphNode): NodeType {
  return n.type;
}

function normLabel(s: unknown): string {
  return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

export default function CognitiveEvolutionGraph() {
  const nodes = useCognitiveGraphStore((s) => s.nodes);
  const edges = useCognitiveGraphStore((s) => s.edges);
  const summary = useCognitiveGraphStore((s) => s.summary);
  const history = useCognitiveGraphStore((s) => s.history);
  const connected = useCognitiveGraphStore((s) => s.connected);
  const live = useCognitiveGraphStore((s) => s.live);
  const activeTypes = useCognitiveGraphStore((s) => s.activeTypes);
  const loading = useCognitiveGraphStore((s) => s.loading);
  const error = useCognitiveGraphStore((s) => s.error);
  const selectedNodeId = useCognitiveGraphStore((s) => s.selectedNodeId);
  const lineage = useCognitiveGraphStore((s) => s.lineage);
  const lineageLoading = useCognitiveGraphStore((s) => s.lineageLoading);

  const fetchState = useCognitiveGraphStore((s) => s.fetchState);
  const fetchLineage = useCognitiveGraphStore((s) => s.fetchLineage);
  const setLive = useCognitiveGraphStore((s) => s.setLive);
  const toggleType = useCognitiveGraphStore((s) => s.toggleType);
  const selectNode = useCognitiveGraphStore((s) => s.selectNode);
  const clearLineage = useCognitiveGraphStore((s) => s.clearLineage);
  const reset = useCognitiveGraphStore((s) => s.reset);
  const sourceMode = useCognitiveGraphStore((s) => s.sourceMode);
  const setSourceMode = useCognitiveGraphStore((s) => s.setSourceMode);
  const selectedSourceId = useCognitiveGraphStore((s) => s.selectedSourceId);
  const fetchSources = useCognitiveGraphStore((s) => s.fetchSources);
  const highlightedIds = useCognitiveGraphStore((s) => s.highlightedIds);
  const reusePath = useCognitiveGraphStore((s) => s.reusePath);
  const reuseTicker = useCognitiveGraphStore((s) => s.reuseTicker);
  const clearReusePath = useCognitiveGraphStore((s) => s.clearReusePath);
  const learningTicker = useCognitiveGraphStore((s) => s.learningTicker);
  const learningOverview = useCognitiveGraphStore((s) => s.learningOverview);
  const fetchAdaptationOverview = useCognitiveGraphStore((s) => s.fetchAdaptationOverview);
  const behaviorTicker = useCognitiveGraphStore((s) => s.behaviorTicker);
  const fetchBehaviorOverview = useCognitiveGraphStore((s) => s.fetchBehaviorOverview);
  const evolutionTicker = useCognitiveGraphStore((s) => s.evolutionTicker);
  const evolutionMarkers = useCognitiveGraphStore((s) => s.evolutionMarkers);
  const fetchEvolutionOverview = useCognitiveGraphStore((s) => s.fetchEvolutionOverview);
  const selfCorrectionTicker = useCognitiveGraphStore((s) => s.selfCorrectionTicker);
  const selfCorrectionMarkers = useCognitiveGraphStore((s) => s.selfCorrectionMarkers);
  const selfCorrectionOverview = useCognitiveGraphStore((s) => s.selfCorrectionOverview);
  const fetchSelfCorrectionOverview = useCognitiveGraphStore(
    (s) => s.fetchSelfCorrectionOverview,
  );
  const continuityTicker = useCognitiveGraphStore((s) => s.continuityTicker);
  const continuityMarkers = useCognitiveGraphStore((s) => s.continuityMarkers);
  const fetchContinuityOverview = useCognitiveGraphStore(
    (s) => s.fetchContinuityOverview,
  );
  const [adaptationPanelOpen, setAdaptationPanelOpen] = useState(false);
  const [behaviorPanelOpen, setBehaviorPanelOpen] = useState(false);
  const [evolutionPanelOpen, setEvolutionPanelOpen] = useState(false);
  const [selfCorrectionPanelOpen, setSelfCorrectionPanelOpen] = useState(false);
  const [selfCorrectionConcept, setSelfCorrectionConcept] = useState<string>("");
  const [continuityPanelOpen, setContinuityPanelOpen] = useState(false);
  const [continuityConcept, setContinuityConcept] = useState<string>("");

  const [size, setSize] = useState({ w: 0, h: 0 });
  const svgRef = useRef<SVGSVGElement>(null);

  // wire the live stream + initial state once
  useEffect(() => {
    getCognitiveGraphStream().acquire();
    fetchState();
    fetchSources();
    return () => {
      getCognitiveGraphStream().release();
    };
  }, [fetchState, fetchSources]);

  // keep longitudinal data fresh on real KG-mutation events (SSE-driven)
  useEffect(() => {
    if (!sourceMode || !selectedSourceId) return;
    const kgTypes = new Set([
      "reprocessing.requested",
      "reprocessing.started",
      "reprocessing.completed",
      "knowledge.consolidated",
      "relation.created",
      "concept.created",
      "inference.created",
      "reflection.completed",
    ]);
    if (!history.some((h) => kgTypes.has(h.event_type) && h.source_id === selectedSourceId)) return;
    const t = setTimeout(() => {
      if (useCognitiveGraphStore.getState().live) {
        useCognitiveGraphStore.getState().fetchLongitudinal(selectedSourceId);
        useCognitiveGraphStore.getState().fetchState(selectedSourceId);
      }
    }, 450);
    return () => clearTimeout(t);
  }, [history, sourceMode, selectedSourceId]);

  // measure container
  useEffect(() => {
    const el = svgRef.current?.parentElement;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // reuse/adaptation highlight ring fades after a few seconds (SSE-driven)
  useEffect(() => {
    if (!reusePath) return;
    const t = setTimeout(() => {
      useCognitiveGraphStore.setState({ highlightedIds: [] });
    }, 9000);
    return () => clearTimeout(t);
  }, [reusePath]);

  // debounce: pull authoritative state after KG mutations (SSE + refetch keep
  // the graph consistent with the real backend without a page refresh)
  useEffect(() => {
    if (!history.length) return;
    const kgTypes = new Set(["knowledge.consolidated", "relation.created", "concept.created", "inference.created"]);
    // Only the events that just arrived: one old event used to reload the graph
    // at every later tick.
    if (!history.slice(0, 5).some((h) => kgTypes.has(h.event_type))) return;
    const t = setTimeout(() => {
      if (useCognitiveGraphStore.getState().live) fetchState();
    }, 450);
    return () => clearTimeout(t);
  }, [history, fetchState]);

  const visibleNodes = useMemo(() => {
    let list = nodes.filter((n) => activeTypes.has(typeOf(n)));
    if (sourceMode && selectedSourceId) {
      list = list.filter((n) => n.sourceId === selectedSourceId);
    }
    return list;
  }, [nodes, activeTypes, sourceMode, selectedSourceId]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);
  const visibleEdges = useMemo(
    () => edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target)),
    [edges, visibleIds],
  );

  // force simulation
  const layout = useMemo(() => {
    if (!size.w || !size.h) return new Map<string, { x: number; y: number }>();
    const simNodes = visibleNodes.map((n, i) => ({
      id: n.id,
      index: i,
      x: size.w / 2 + Math.cos((i / Math.max(1, visibleNodes.length)) * Math.PI * 2) * 60,
      y: size.h / 2 + Math.sin((i / Math.max(1, visibleNodes.length)) * Math.PI * 2) * 60,
      vx: 0,
      vy: 0,
    }));
    const simLinks = visibleEdges.map((e) => ({ source: e.source, target: e.target }));
    const nodeMap = new Map(simNodes.map((n) => [n.id, n]));

    const simulation: Simulation<typeof simNodes[number], typeof simLinks[number]> = forceSimulation(simNodes)
      .force("charge", forceManyBody().strength(-180))
      .force("center", forceCenter(size.w / 2, size.h / 2))
      .force("x", forceX(size.w / 2).strength(0.03))
      .force("y", forceY(size.h / 2).strength(0.03))
      .force(
        "link",
        forceLink(simLinks)
          .id((node: SimulationNodeDatum) => String((node as { id: string }).id || ""))
          .distance(90)
          .strength(0.2),
      )
      .force("collide", forceCollide(14))
      .stop();

    for (let i = 0; i < 160; i++) simulation.tick();
    const out = new Map<string, { x: number; y: number }>();
    for (const n of simNodes) {
      out.set(n.id, { x: n.x, y: n.y });
    }
    return out;
  }, [visibleNodes, visibleEdges, size]);

  const lastEvent = history[0];

  const handleNodeClick = (id: string, entityId: string) => {
    selectNode(id);
    fetchLineage(entityId);
  };

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const n of nodes) c[n.type] = (c[n.type] || 0) + 1;
    return c;
  }, [nodes]);

  return (
    <div className="absolute inset-0 flex">
      {/* main graph */}
      <div className="relative flex-1">
        <svg
          ref={svgRef}
          className="w-full h-full"
          viewBox={`0 0 ${size.w || 1} ${size.h || 1}`}
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            {TYPE_ORDER.map((t) => (
              <marker
                key={t}
                id={`arrow-${t}`}
                markerWidth="7"
                markerHeight="7"
                refX="6"
                refY="3.5"
                orient="auto"
              >
                <polygon points="0 0, 7 3.5, 0 7" fill={TYPE_META[t].color} opacity="0.6" />
              </marker>
            ))}
          </defs>
          {/* edges */}
          {visibleEdges.map((e) => {
            const s = layout.get(e.source);
            const t = layout.get(e.target);
            if (!s || !t) return null;
            const color = TYPE_META.RELATION.color;
            const dimmed = selectedNodeId && selectedNodeId !== e.source && selectedNodeId !== e.target;
            return (
              <line
                key={e.id}
                x1={s.x}
                y1={s.y}
                x2={t.x}
                y2={t.y}
                stroke={color}
                strokeOpacity={dimmed ? 0.08 : 0.35}
                strokeWidth={0.6 + (e.confidence ?? 0.5) * 1.4}
                markerEnd={`url(#arrow-RELATION)`}
              />
            );
          })}
          {/* nodes */}
          {visibleNodes.map((n) => {
            const pos = layout.get(n.id);
            if (!pos) return null;
            const meta = TYPE_META[typeOf(n)];
            const selected = selectedNodeId === n.id;
            const dimmed = selectedNodeId && !selected;
            const reused = highlightedIds.includes(n.id);
            const r = n.type === "SOURCE" ? 12 : n.type === "CONCEPT" ? 9 : n.type === "RELATION" ? 5 : 7;
            const opacity = dimmed ? 0.25 : 0.92;
            return (
              <g
                key={n.id}
                transform={`translate(${pos.x},${pos.y})`}
                opacity={opacity}
                className="cursor-pointer"
                onClick={() => handleNodeClick(n.id, n.entityId)}
              >
                {reused && (
                  <circle
                    r={r + 6}
                    fill="none"
                    stroke="#f0abfc"
                    strokeWidth={1.6}
                    strokeDasharray="4 3"
                    className="animate-[spin_6s_linear_infinite]"
                    style={{ transformOrigin: "center" }}
                  >
                    <animate attributeName="opacity" values="1;0.35;1" dur="1.4s" repeatCount="indefinite" />
                  </circle>
                )}
                <circle r={r + 3} fill="none" stroke={meta.color} strokeOpacity={0.35} strokeWidth={1} />
                <circle
                  r={r}
                  fill={meta.color}
                  fillOpacity={0.18 + (n.confidence || 0) * 0.7}
                  stroke={reused ? "#f0abfc" : selected ? "#ffffff" : meta.color}
                  strokeWidth={reused ? 2.4 : selected ? 2 : 1.2}
                />
                {reused && (
                  <text
                    y={-r - 4}
                    textAnchor="middle"
                    className="fill-fuchsia-300"
                    style={{ fontSize: 8, pointerEvents: "none" }}
                  >
                    {n.type === "CONCEPT" ? "REUSED" : "ADAPTED"}
                  </text>
                )}
                {(n.type === "SOURCE" || n.type === "CONCEPT") && (
                  <text
                    y={r + 11}
                    textAnchor="middle"
                    className="fill-gray-300"
                    style={{ fontSize: 9, pointerEvents: "none" }}
                  >
                    {String(n.label).slice(0, 26)}
                  </text>
                )}
              </g>
            );
          })}
          {/* EVOLUTION markers — a distinct node that appears ONLY on a real
              backend evolution.evolved event (never merely for a concept) */}
          {evolutionMarkers.map((m) => {
            const conceptNode = visibleNodes.find(
              (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(m.concept),
            );
            const pos = conceptNode ? layout.get(conceptNode.id) : null;
            if (!pos) return null;
            const ox = pos.x + 22;
            const oy = pos.y - 22;
            return (
              <g
                key={`evo-${m.event_id}`}
                transform={`translate(${ox},${oy})`}
                className="cursor-pointer"
                onClick={() => {
                  if (!conceptNode) return;
                  handleNodeClick(conceptNode.id, conceptNode.entityId);
                }}
              >
                <circle r={12} fill="#f0abfc" fillOpacity={0.16} stroke="#e879f9" strokeWidth={1.4} />
                <polygon
                  points="0,-4 3.5,3 -3.5,3"
                  fill="#e879f9"
                  opacity={0.95}
                  transform="rotate(180)"
                />
                <text y={26} textAnchor="middle" className="fill-fuchsia-300" style={{ fontSize: 8, pointerEvents: "none" }}>
                  EVOLUTION
                </text>
              </g>
            );
          })}
          {/* SELF-CORRECTION markers — a distinct marker that appears ONLY on
              a real backend self_correction.verified event. It is NEVER
              synthesized from behavior.changed, learning_delta or any weaker
              event, and it does NOT claim EVOLUTION VERIFIED. */}
          {selfCorrectionMarkers.map((m) => {
            const conceptNode = visibleNodes.find(
              (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(m.concept),
            );
            const pos = conceptNode ? layout.get(conceptNode.id) : null;
            if (!pos) return null;
            const ox = pos.x - 22;
            const oy = pos.y - 22;
            return (
              <g
                key={`sc-${m.event_id}`}
                transform={`translate(${ox},${oy})`}
                className="cursor-pointer"
                onClick={() => {
                  if (!conceptNode) return;
                  handleNodeClick(conceptNode.id, conceptNode.entityId);
                }}
              >
                <circle r={12} fill="#22d3ee" fillOpacity={0.16} stroke="#22d3ee" strokeWidth={1.4} />
                <path
                  d="M -3.5,-4 L 3.5,-4 L 0,3.5 Z"
                  fill="#22d3ee"
                  opacity={0.95}
                />
                <text y={26} textAnchor="middle" className="fill-cyan-300" style={{ fontSize: 8, pointerEvents: "none" }}>
                  SELF-CORRECTION
                </text>
              </g>
            );
          })}
          {/* CONTINUITY markers — a distinct marker that appears ONLY on a
              real backend continuity.verified event. It is NEVER synthesized
              from self-correction, reuse, learning or behavior events:
              autonomous continuity is the strongest, most demanding claim. */}
          {continuityMarkers.map((m) => {
            const conceptNode = visibleNodes.find(
              (n) => n.type === "CONCEPT" && normLabel(n.label) === normLabel(m.concept),
            );
            const pos = conceptNode ? layout.get(conceptNode.id) : null;
            if (!pos) return null;
            const ox = pos.x;
            const oy = pos.y + 26;
            return (
              <g
                key={`cc-${m.event_id}`}
                transform={`translate(${ox},${oy})`}
                className="cursor-pointer"
                onClick={() => {
                  if (!conceptNode) return;
                  handleNodeClick(conceptNode.id, conceptNode.entityId);
                }}
              >
                <circle r={12} fill="#fbbf24" fillOpacity={0.16} stroke="#fbbf24" strokeWidth={1.4} />
                <path
                  d="M -3.5,-3 L 3.5,-3 L 0,3.5 Z"
                  fill="#fbbf24"
                  opacity={0.95}
                />
                <text y={26} textAnchor="middle" className="fill-amber-300" style={{ fontSize: 8, pointerEvents: "none" }}>
                  CONTINUITY
                </text>
              </g>
            );
          })}
        </svg>

        {/* toolbar */}
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-20 flex items-center gap-1 rounded-xl glass px-2 py-1 border border-white/10">
          <button
            onClick={() => setLive(!live)}
            className={`px-2.5 py-1 rounded-md text-2xs font-medium transition-colors border ${
              live
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                : "bg-white/5 text-gray-400 border-white/10"
            }`}
          >
            {live ? "● LIVE" : "❚❚ PAUSED"}
          </button>
          <button
            onClick={() => reset()}
            className="px-2.5 py-1 rounded-md text-2xs text-gray-300 bg-white/5 border border-white/10 hover:bg-white/10"
          >
            RESET
          </button>
          <button
            onClick={() => setSourceMode(!sourceMode)}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              sourceMode
                ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            SOURCE EVOLUTION
          </button>
          <button
            onClick={() => {
              const next = !adaptationPanelOpen;
              setAdaptationPanelOpen(next);
              if (next && !learningOverview) fetchAdaptationOverview();
            }}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              adaptationPanelOpen || learningTicker.length > 0
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            COGNITIVE ADAPTATION
            {learningTicker.length > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-emerald-500/25 text-emerald-200 text-2xs">
                {learningTicker.length}
              </span>
            )}
          </button>
          <button
            onClick={() => {
              const next = !behaviorPanelOpen;
              setBehaviorPanelOpen(next);
              if (next) fetchBehaviorOverview();
            }}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              behaviorPanelOpen || behaviorTicker.length > 0
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            BEHAVIORAL CHANGE
            {behaviorTicker.length > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-amber-500/25 text-amber-200 text-2xs">
                {behaviorTicker.length}
              </span>
            )}
          </button>
          <button
            onClick={() => {
              const next = !evolutionPanelOpen;
              setEvolutionPanelOpen(next);
              if (next) fetchEvolutionOverview();
            }}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              evolutionPanelOpen || evolutionTicker.length > 0
                ? "bg-fuchsia-500/15 text-fuchsia-300 border-fuchsia-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            EVOLUTION CONTINUITY
            {evolutionTicker.length > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-fuchsia-500/25 text-fuchsia-200 text-2xs">
                {evolutionTicker.length}
              </span>
            )}
          </button>
          <button
            onClick={() => {
              const next = !selfCorrectionPanelOpen;
              setSelfCorrectionPanelOpen(next);
              if (next) {
                fetchSelfCorrectionOverview();
                setSelfCorrectionConcept(
                  selfCorrectionTicker[0]?.concept ||
                    selfCorrectionOverview?.concepts[0] ||
                    "",
                );
              }
            }}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              selfCorrectionPanelOpen || selfCorrectionMarkers.length > 0
                ? "bg-cyan-500/15 text-cyan-300 border-cyan-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            SELF-CORRECTION
            {selfCorrectionMarkers.length > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-cyan-500/25 text-cyan-200 text-2xs">
                {selfCorrectionMarkers.length}
              </span>
            )}
          </button>
          <button
            onClick={() => {
              const next = !continuityPanelOpen;
              setContinuityPanelOpen(next);
              if (next) {
                fetchContinuityOverview();
                setContinuityConcept(
                  continuityTicker[0]?.concept ||
                    useCognitiveGraphStore.getState().continuityOverview?.concepts[0] ||
                    "",
                );
              }
            }}
            className={`px-2.5 py-1 rounded-md text-2xs border transition-colors ${
              continuityPanelOpen || continuityMarkers.length > 0
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
            }`}
          >
            AUTONOMOUS CONTINUITY
            {continuityMarkers.length > 0 && (
              <span className="ml-1.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-amber-500/25 text-amber-200 text-2xs">
                {continuityMarkers.length}
              </span>
            )}
          </button>
          <div className="mx-1 h-4 w-px bg-white/10" />
          {TYPE_ORDER.map((t) => (
            <button
              key={t}
              onClick={() => toggleType(t)}
              className={`px-2 py-1 rounded-md text-2xs border transition-colors ${
                activeTypes.has(t)
                  ? "bg-white/10 text-gray-200 border-white/20"
                  : "bg-transparent text-gray-600 border-transparent"
              }`}
              style={activeTypes.has(t) ? { boxShadow: `inset 0 0 0 1px ${TYPE_META[t].color}44` } : undefined}
            >
              <span className="inline-block w-1.5 h-1.5 rounded-full mr-1" style={{ backgroundColor: TYPE_META[t].color }} />
              {TYPE_META[t].label}
            </button>
          ))}
          <div className="mx-1 h-4 w-px bg-white/10" />
          <span className="flex items-center gap-1.5 text-2xs text-gray-400 px-1">
            <span className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"} animate-pulse`} />
            {connected ? "Streaming" : "Offline"} · {nodes.length}{summary && summary.node_count > nodes.length ? ` / ${summary.node_count}` : ""} nodes · {edges.length}{summary && summary.edge_count > edges.length ? ` / ${summary.edge_count}` : ""} edges
          </span>
        </div>

        {/* live event ticker */}
        <div className="absolute bottom-3 left-3 right-3 z-20 pointer-events-none">
          <div className="glass rounded-lg px-3 py-2 border border-white/10 flex items-center gap-3">
            <span className="text-2xs uppercase tracking-wider text-gray-500 whitespace-nowrap">Live stream</span>
            {lastEvent ? (
              <span className="text-2xs text-gray-300 truncate font-mono">
                {new Date(lastEvent.timestamp * 1000).toLocaleTimeString()} ·{" "}
                <span className="text-primary">{lastEvent.event_type}</span>{" "}
                {lastEvent.entity_id ? `· ${lastEvent.entity_type} ${lastEvent.entity_id}` : ""}
              </span>
            ) : (
              <span className="text-2xs text-gray-600 truncate">
                waiting for real pipeline events — sources, candidates, consolidations…
              </span>
            )}
            {reuseTicker.length > 0 && (
              <span className="text-2xs text-fuchsia-300 truncate">
                ↻ {reuseTicker[0].concept_label} · {reuseTicker[0].stage}
              </span>
            )}
            {loading && <span className="text-2xs text-amber-300 whitespace-nowrap">re-syncing…</span>}
          </div>
        </div>

        {error && (
          <div className="absolute top-14 left-1/2 -translate-x-1/2 z-20 text-2xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-1.5">
            {error}
          </div>
        )}
      </div>

      {/* lineage / reuse-adaptation panel */}
      {sourceMode ? (
        <SourceEvolutionPanel />
      ) : selfCorrectionPanelOpen ? (
        <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-cyan-300">
              Verified self-correction
            </div>
            <button
              onClick={() => setSelfCorrectionPanelOpen(false)}
              className="text-gray-500 hover:text-white text-xs"
            >
              ✕
            </button>
          </div>
          <SelfCorrectionPanel concept={selfCorrectionConcept} />
        </div>
      ) : evolutionPanelOpen ? (
        <EvolutionContinuumPanel />
      ) : behaviorPanelOpen ? (
        <BehaviorChangePanel />
      ) : adaptationPanelOpen || (learningTicker.length > 0 && !reusePath) ? (
        <CognitiveAdaptationPanel />
      ) : reusePath ? (
        <ReuseAdaptationPanel />
      ) : continuityPanelOpen ? (
        <div className="w-80 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-amber-300">
              Autonomous cognitive continuity
            </div>
            <button
              onClick={() => setContinuityPanelOpen(false)}
              className="text-gray-500 hover:text-white text-xs"
            >
              ✕
            </button>
          </div>
          <CognitiveContinuityPanel concept={continuityConcept} />
        </div>
      ) : (
        (selectedNodeId || lineageLoading || lineage) && (
          <div className="w-72 border-l border-white/10 bg-black/40 backdrop-blur-sm overflow-y-auto p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-2xs uppercase tracking-wider text-gray-500">Lineage</div>
            <button onClick={() => { selectNode(null); clearLineage(); }} className="text-gray-500 hover:text-white text-xs">
              ✕
            </button>
          </div>
          {lineageLoading ? (
            <div className="text-2xs text-gray-500">resolving real lineage…</div>
          ) : lineage?.found ? (
            <>
              <div className="space-y-1.5">
                {lineage.path.map((p, i) => (
                  <div key={i} className="flex items-center gap-2 text-2xs">
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{ backgroundColor: TYPE_META[p.type as NodeType]?.color || "#94a3b8" }}
                    />
                    <span className="text-gray-500 uppercase text-2xs w-16 shrink-0">{p.type}</span>
                    <span className="text-gray-200 truncate">{p.label}</span>
                  </div>
                ))}
              </div>
              <div className="text-2xs text-gray-600">
                {lineage.graph.nodes.length} nodes · {lineage.graph.edges.length} edges reachable
              </div>
            </>
          ) : (
            <div className="text-2xs text-gray-500">
              no lineage chain found for this entity.
            </div>
          )}
          </div>
        )
      )}
    </div>
  );
}