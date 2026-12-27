import { useEffect, useRef, useState, useCallback, useMemo } from "react";
import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCenter,
  forceCollide,
  forceX,
  forceY,
  Simulation,
  SimulationNodeDatum,
  SimulationLinkDatum,
} from "d3-force";
import { api } from "../lib/api";
import { visibleInterval } from "../lib/polling";

/* ── Types ─────────────────────────────────────────────────────── */

interface GraphNode {
  id: string;
  weight: number;
  confidence: number;
  activation_count: number;
  age: number;
  connections: number;
  utility: number;
  specialization: string;
}

interface GraphEdge {
  source: string;
  target: string;
  weight: number;
  strength: number;
  bidirectional: boolean;
}

interface ConceptNode {
  object_id: string;
  label: string;
  object_type: string;
  confidence: number;
  vector: number[];
}

interface ConceptLink {
  source: string;
  target: string;
  relation_type: string;
  confidence: number;
}

interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

interface ConceptGraphData {
  nodes: ConceptNode[];
  links: ConceptLink[];
}

interface SimNode extends SimulationNodeDatum {
  id: string;
  radius: number;
  data: GraphNode;
  color: string;
  type: "neuron";
}

interface SimConcept extends SimulationNodeDatum {
  id: string;
  radius: number;
  label: string;
  data: ConceptNode;
  color: string;
  type: "concept";
}

interface SimEdge extends SimulationLinkDatum<SimNode> {
  weight: number;
  strength: number;
  bidirectional: boolean;
}

interface SimConceptEdge extends SimulationLinkDatum<SimConcept> {
  relation_type: string;
  confidence: number;
}

/* ── Constants ─────────────────────────────────────────────────── */

const SPEC_COLORS: Record<string, string> = {
  general: "#6366f1",
  memory: "#00d4aa",
  concept: "#f59e0b",
  language: "#a78bfa",
  reasoning: "#f472b6",
  attention: "#fb923c",
  simulation: "#38bdf8",
  self: "#34d399",
};

const SPEC_LABELS: Record<string, string> = {
  general: "General",
  memory: "Memory",
  concept: "Concept",
  language: "Language",
  reasoning: "Reasoning",
  attention: "Attention",
  simulation: "Simulation",
  self: "Self",
};

const CONCEPT_TYPE_COLORS: Record<string, string> = {
  entity: "#fbbf24",
  event: "#f87171",
  relation: "#60a5fa",
  property: "#c084fc",
  procedure: "#34d399",
  unknown: "#9ca3af",
};

/* ── D3-force layout helper ────────────────────────────────────── */

function createSimulation(
  nodes: SimNode[],
  concepts: SimConcept[],
  edges: SimEdge[],
  conceptEdges: SimConceptEdge[],
  width: number,
  height: number,
): Simulation<SimNode | SimConcept, SimEdge | SimConceptEdge> {
  const allNodes = [...nodes, ...concepts] as (SimNode | SimConcept)[];
  const allEdges = [...edges, ...conceptEdges] as (SimEdge | SimConceptEdge)[];

  const sim = forceSimulation(allNodes)
    .force(
      "link",
      forceLink(allEdges)
        .id((d: any) => d.id)
        .distance((d: any) => {
          const w = d.weight ?? 0.5;
          return 60 + (1 - w) * 80;
        })
        .strength((d: any) => (d.weight ?? 0.5) * 0.4),
    )
    .force("charge", forceManyBody().strength(-180).distanceMax(400))
    .force("center", forceCenter(width / 2, height / 2).strength(0.05))
    .force("collision", forceCollide<SimNode | SimConcept>().radius((d) => d.radius + 3))
    .force(
      "x",
      forceX(width / 2).strength(0.02),
    )
    .force(
      "y",
      forceY(height / 2).strength(0.02),
    )
    .velocityDecay(0.35)
    .alphaDecay(0.015);

  return sim;
}

/* ── Main Component ────────────────────────────────────────────── */

export default function NetworkGraph() {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [data, setData] = useState<GraphData | null>(null);
  const [conceptData, setConceptData] = useState<ConceptGraphData | null>(null);
  const [activationPath, setActivationPath] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [hovered, setHovered] = useState<SimNode | SimConcept | null>(null);
  const [selected, setSelected] = useState<SimNode | SimConcept | null>(null);
  const [showConcepts, setShowConcepts] = useState(true);
  const [showStats, setShowStats] = useState(false);
  const simRef = useRef<Simulation<SimNode | SimConcept, SimEdge | SimConceptEdge> | null>(null);
  const nodesRef = useRef<(SimNode | SimConcept)[]>([]);
  const edgesRef = useRef<(SimEdge | SimConceptEdge)[]>([]);
  const transformRef = useRef({ x: 0, y: 0, k: 1 });
  const dragRef = useRef<{ active: boolean; node: SimNode | SimConcept | null; startX: number; startY: number }>({
    active: false, node: null, startX: 0, startY: 0,
  });
  const [dims, setDims] = useState({ w: 700, h: 450 });

  /* ── Data fetching ── */

  const fetchData = useCallback(async () => {
    try {
      const [netRes, conceptRes, actRes] = await Promise.all([
        api("/api/v1/network"),
        api("/api/v1/concept/graph").catch(() => null),
        api("/api/v1/network/activation").catch(() => null),
      ]);
      if (netRes.ok) setData(await netRes.json());
      if (conceptRes?.ok) {
        const cd = await conceptRes.json();
        setConceptData({ nodes: cd.nodes ?? [], links: cd.links ?? cd.edges ?? [] });
      }
      if (actRes?.ok) {
        const ad = await actRes.json();
        setActivationPath(ad.activation_path ?? []);
      }
    } catch {
      console.error("Failed to fetch network data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const id = visibleInterval(fetchData, 5000);
    return () => window.clearInterval(id);
  }, [fetchData]);

  /* ── Resize observer ── */

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (width > 0 && height > 0) setDims({ w: width, h: height });
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  /* ── Build simulation when data changes ── */

  useEffect(() => {
    if (!data || !data.nodes.length) return;

    const maxW = Math.max(...data.nodes.map((n) => n.weight), 0.1);
    const nodeMap = new Map<string, SimNode>();
    const nodes: SimNode[] = data.nodes.map((nd) => {
      const r = 6 + (nd.weight / maxW) * 16;
      const spec = nd.specialization || "general";
      const n: SimNode = {
        id: nd.id,
        radius: r,
        data: nd,
        color: SPEC_COLORS[spec] || SPEC_COLORS.general,
        type: "neuron",
      };
      nodeMap.set(nd.id, n);
      return n;
    });

    const edges: SimEdge[] = [];
    for (const e of data.edges) {
      const s = nodeMap.get(e.source);
      const t = nodeMap.get(e.target);
      if (s && t) {
        edges.push({ source: s, target: t, weight: e.weight, strength: e.strength, bidirectional: e.bidirectional } as any);
      }
    }

    let concepts: SimConcept[] = [];
    let conceptEdges: SimConceptEdge[] = [];
    if (conceptData && showConcepts && conceptData.nodes.length) {
      const cNodeMap = new Map<string, SimConcept>();
      concepts = conceptData.nodes.map((cn) => {
        const c: SimConcept = {
          id: cn.object_id,
          radius: 5 + cn.confidence * 8,
          label: cn.label,
          data: cn,
          color: CONCEPT_TYPE_COLORS[cn.object_type] || CONCEPT_TYPE_COLORS.unknown,
          type: "concept",
        };
        cNodeMap.set(cn.object_id, c);
        return c;
      });
      for (const cl of conceptData.links) {
        const cs = cNodeMap.get(cl.source);
        const ct = cNodeMap.get(cl.target);
        if (cs && ct) {
          conceptEdges.push({ source: cs, target: ct, relation_type: cl.relation_type, confidence: cl.confidence } as any);
        }
      }
    }

    nodesRef.current = [...nodes, ...concepts];
    edgesRef.current = [...edges, ...conceptEdges];

    if (simRef.current) simRef.current.stop();

    const sim = createSimulation(nodes, concepts, edges, conceptEdges, dims.w, dims.h);
    simRef.current = sim;

    sim.on("tick", () => {});

    return () => { sim.stop(); };
  }, [data, conceptData, showConcepts, dims]);

  /* ── Canvas rendering loop ── */

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf: number;
    const dpr = window.devicePixelRatio || 1;

    function render() {
      if (!canvas || !ctx) return;
      const { w, h } = dims;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const { x: tx, y: ty, k } = transformRef.current;
      ctx.clearRect(0, 0, w, h);

      ctx.save();
      ctx.translate(tx, ty);
      ctx.scale(k, k);

      const nodeSet = new Set(nodesRef.current.map((n) => n.id));
      const actSet = new Set(activationPath);

      /* ── edges ── */
      for (const e of edgesRef.current) {
        const s = e.source as any;
        const t = e.target as any;
        if (!s || !t) continue;

        const isNeuronEdge = s.type === "neuron" && t.type === "neuron";
        const edgeWeight = (e as any).weight ?? 0.5;
        const edgeBidir = (e as any).bidirectional ?? false;
        const isHighlighted =
          (selected && (selected.id === s.id || selected.id === t.id)) ||
          (actSet.has(s.id) && actSet.has(t.id));
        const opacity = isHighlighted ? 0.5 : isNeuronEdge ? 0.12 : 0.06;
        const baseColor = isHighlighted
          ? "0, 212, 170"
          : isNeuronEdge
            ? edgeBidir ? "0, 212, 170" : "124, 58, 237"
            : "251, 191, 36";

        ctx.beginPath();
        ctx.moveTo(s.x, s.y);
        ctx.lineTo(t.x, t.y);
        ctx.strokeStyle = `rgba(${baseColor}, ${opacity})`;
        ctx.lineWidth = Math.max(0.3, edgeWeight * (isHighlighted ? 2.5 : 1.5));
        ctx.stroke();
      }

      /* ── activation path glow ── */
      if (activationPath.length > 1) {
        ctx.beginPath();
        const nMap = new Map(nodesRef.current.map((n) => [n.id, n]));
        for (let i = 0; i < activationPath.length - 1; i++) {
          const a = nMap.get(activationPath[i]);
          const b = nMap.get(activationPath[i + 1]);
          if (a && b && a.x != null && a.y != null && b.x != null && b.y != null) {
            if (i === 0) ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
          }
        }
        ctx.strokeStyle = "rgba(0, 212, 170, 0.25)";
        ctx.lineWidth = 3;
        ctx.stroke();
      }

      /* ── nodes ── */
      for (const n of nodesRef.current) {
        if (n.x == null || n.y == null) continue;
        const isHover = hovered?.id === n.id;
        const isSel = selected?.id === n.id;
        const isInPath = actSet.has(n.id);
        const r = n.radius;

        /* glow */
        const glowR = isHover || isSel ? r + 10 : isInPath ? r + 6 : r + 2;
        const glow = ctx.createRadialGradient(n.x, n.y, r * 0.3, n.x, n.y, glowR);
        glow.addColorStop(0, n.color + (isHover || isSel ? "44" : "22"));
        glow.addColorStop(1, n.color + "00");
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(n.x, n.y, glowR, 0, Math.PI * 2);
        ctx.fill();

        /* body */
        ctx.beginPath();
        ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
        const grad = ctx.createRadialGradient(n.x - r * 0.3, n.y - r * 0.3, 0, n.x, n.y, r);
        grad.addColorStop(0, n.color + "ee");
        grad.addColorStop(0.6, n.color + "aa");
        grad.addColorStop(1, n.color + "55");
        ctx.fillStyle = grad;
        ctx.fill();

        ctx.strokeStyle = isHover || isSel ? n.color + "ff" : n.color + "66";
        ctx.lineWidth = isHover || isSel ? 2 : 0.8;
        ctx.stroke();

        /* label */
        if (n.type === "concept") {
          ctx.fillStyle = "rgba(255,255,255,0.75)";
          ctx.font = "bold 7px monospace";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText((n as SimConcept).label.slice(0, 8), n.x, n.y);
        } else if (r > 8 || isHover || isSel) {
          ctx.fillStyle = "rgba(255,255,255,0.6)";
          ctx.font = `${Math.max(5, r * 0.38)}px monospace`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(n.id.slice(0, 4), n.x, n.y);
        }
      }

      ctx.restore();
      raf = requestAnimationFrame(render);
    }

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, [dims, hovered, selected, activationPath]);

  /* ── Mouse interactions (with zoom transform) ── */

  const screenToWorld = useCallback((sx: number, sy: number) => {
    const { x, y, k } = transformRef.current;
    return { wx: (sx - x) / k, wy: (sy - y) / k };
  }, []);

  const findNode = useCallback(
    (mx: number, my: number) => {
      const { wx, wy } = screenToWorld(mx, my);
      let best: SimNode | SimConcept | null = null;
      let bestDist = Infinity;
      for (const n of nodesRef.current) {
        if (n.x == null || n.y == null) continue;
        const dx = n.x - wx;
        const dy = n.y - wy;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < n.radius + 4 && dist < bestDist) {
          bestDist = dist;
          best = n;
        }
      }
      return best;
    },
    [screenToWorld],
  );

  const handleMouseMove = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      const rect = canvasRef.current?.getBoundingClientRect();
      if (!rect) return;
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;

      if (dragRef.current.active && dragRef.current.node) {
        const { wx, wy } = screenToWorld(mx, my);
        dragRef.current.node.fx = wx;
        dragRef.current.node.fy = wy;
        simRef.current?.alpha(0.1).restart();
        return;
      }

      setHovered(findNode(mx, my));
    },
    [findNode, screenToWorld],
  );

  const handleMouseDown = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      const rect = canvasRef.current?.getBoundingClientRect();
      if (!rect) return;
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const node = findNode(mx, my);
      if (node) {
        dragRef.current = { active: true, node, startX: mx, startY: my };
        node.fx = node.x;
        node.fy = node.y;
        simRef.current?.alphaTarget(0.1).restart();
      }
    },
    [findNode],
  );

  const handleMouseUp = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      if (dragRef.current.active && dragRef.current.node) {
        const n = dragRef.current.node;
        const rect = canvasRef.current?.getBoundingClientRect();
        if (rect) {
          const mx = e.clientX - rect.left;
          const my = e.clientY - rect.top;
          const dist = Math.sqrt((mx - dragRef.current.startX) ** 2 + (my - dragRef.current.startY) ** 2);
          if (dist < 4) {
            setSelected(selected?.id === n.id ? null : n);
          }
        }
        n.fx = null;
        n.fy = null;
        simRef.current?.alphaTarget(0);
      }
      dragRef.current = { active: false, node: null, startX: 0, startY: 0 };
    },
    [selected],
  );

  const handleWheel = useCallback((e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect) return;
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const t = transformRef.current;
    const factor = e.deltaY > 0 ? 0.92 : 1.08;
    const newK = Math.max(0.15, Math.min(5, t.k * factor));
    const ratio = newK / t.k;
    t.x = mx - (mx - t.x) * ratio;
    t.y = my - (my - t.y) * ratio;
    t.k = newK;
  }, []);

  const handleMouseLeave = useCallback(() => {
    setHovered(null);
    if (dragRef.current.active && dragRef.current.node) {
      dragRef.current.node.fx = null;
      dragRef.current.node.fy = null;
      dragRef.current = { active: false, node: null, startX: 0, startY: 0 };
      simRef.current?.alphaTarget(0);
    }
  }, []);

  const resetView = useCallback(() => {
    transformRef.current = { x: 0, y: 0, k: 1 };
  }, []);

  /* ── Stats ── */

  const stats = useMemo(() => {
    if (!data) return null;
    const specCounts: Record<string, number> = {};
    for (const n of data.nodes) {
      const s = n.specialization || "general";
      specCounts[s] = (specCounts[s] || 0) + 1;
    }
    const totalWeight = data.edges.reduce((s, e) => s + e.weight, 0);
    const avgWeight = data.edges.length ? totalWeight / data.edges.length : 0;
    const bidirCount = data.edges.filter((e) => e.bidirectional).length;
    return {
      neurons: data.nodes.length,
      edges: data.edges.length,
      concepts: conceptData?.nodes.length ?? 0,
      avgWeight: avgWeight.toFixed(3),
      bidirectional: bidirCount,
      specCounts,
    };
  }, [data, conceptData]);

  /* ── Loading / empty states ── */

  if (loading) {
    return (
      <div className="flex items-center justify-center h-[400px] text-primary animate-pulse text-sm">
        Loading network...
      </div>
    );
  }

  if (!data || !data.nodes.length) {
    return (
      <div className="flex items-center justify-center h-[400px] text-gray-500 text-sm">
        No neurons in the network yet.
      </div>
    );
  }

  return (
    <div ref={containerRef} className="relative w-full h-full min-h-[300px]">
      <canvas
        ref={canvasRef}
        onMouseMove={handleMouseMove}
        onMouseDown={handleMouseDown}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseLeave}
        onWheel={handleWheel}
        className="w-full h-full rounded-lg cursor-grab active:cursor-grabbing"
      />

      {/* ── Controls bar ── */}
      <div className="absolute top-2 left-2 flex gap-1.5 z-10">
        <button
          onClick={() => setShowConcepts(!showConcepts)}
          className={`text-2xs px-2 py-1 rounded border transition-colors ${
            showConcepts
              ? "border-yellow-500/40 bg-yellow-500/10 text-yellow-300"
              : "border-gray-700 bg-dark-light/60 text-gray-500"
          }`}
        >
          Concepts
        </button>
        <button
          onClick={() => setShowStats(!showStats)}
          className={`text-2xs px-2 py-1 rounded border transition-colors ${
            showStats
              ? "border-primary/40 bg-primary/10 text-primary"
              : "border-gray-700 bg-dark-light/60 text-gray-500"
          }`}
        >
          Stats
        </button>
        <button
          onClick={resetView}
          className="text-2xs px-2 py-1 rounded border border-gray-700 bg-dark-light/60 text-gray-500 hover:text-white transition-colors"
        >
          Reset
        </button>
      </div>

      {/* ── Legend ── */}
      <div className="absolute top-2 right-2 flex flex-wrap gap-1 text-2xs z-10 max-w-[320px]">
        {Object.entries(SPEC_LABELS).map(([key, label]) => {
          const count = stats?.specCounts[key] || 0;
          if (count === 0) return null;
          return (
            <span key={key} className="flex items-center gap-1 px-1.5 py-0.5 rounded bg-dark-light/60">
              <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: SPEC_COLORS[key] }} />
              <span className="text-gray-400">{label}</span>
              <span className="text-gray-600">{count}</span>
            </span>
          );
        })}
        {showConcepts && conceptData && conceptData.nodes.length > 0 && (
          <span className="flex items-center gap-1 px-1.5 py-0.5 rounded bg-dark-light/60">
            <span className="w-1.5 h-1.5 rounded-full bg-yellow-400" />
            <span className="text-gray-400">Concepts</span>
            <span className="text-gray-600">{conceptData.nodes.length}</span>
          </span>
        )}
      </div>

      {/* ── Hover tooltip ── */}
      {hovered && !selected && (
        <div className="absolute bottom-2 left-2 glass rounded-lg p-2.5 text-2xs space-y-1 pointer-events-none z-10 min-w-[160px]">
          <div className="flex items-center gap-1.5 mb-0.5">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: hovered.color }} />
            <span className="text-primary font-semibold">
              {hovered.type === "concept" ? (hovered as SimConcept).label : hovered.id.slice(0, 10)}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span
              className="text-2xs px-1 rounded"
              style={{ border: `1px solid ${hovered.color}44`, color: hovered.color }}
            >
              {hovered.type === "concept"
                ? (hovered.data as ConceptNode).object_type
                : SPEC_LABELS[(hovered.data as GraphNode).specialization] || (hovered.data as GraphNode).specialization}
            </span>
          </div>
          {hovered.type === "neuron" && (
            <div className="text-gray-400 grid grid-cols-2 gap-x-3 gap-y-0.5 mt-1">
              <span>weight: <span className="text-gray-300">{(hovered.data as GraphNode).weight}</span></span>
              <span>conf: <span className="text-gray-300">{((hovered.data as GraphNode).confidence * 100).toFixed(0)}%</span></span>
              <span>utility: <span className="text-gray-300">{(hovered.data as GraphNode).utility.toFixed(3)}</span></span>
              <span>conn: <span className="text-gray-300">{(hovered.data as GraphNode).connections}</span></span>
            </div>
          )}
          {hovered.type === "concept" && (
            <div className="text-gray-400 grid grid-cols-2 gap-x-3 gap-y-0.5 mt-1">
              <span>confidence: <span className="text-gray-300">{((hovered.data as ConceptNode).confidence * 100).toFixed(0)}%</span></span>
              <span>type: <span className="text-gray-300">{(hovered.data as ConceptNode).object_type}</span></span>
            </div>
          )}
        </div>
      )}

      {/* ── Selected panel ── */}
      {selected && (
        <div className="absolute bottom-2 left-2 glass rounded-lg p-2.5 text-2xs space-y-1.5 z-10 min-w-[200px]" onClick={(e) => e.stopPropagation()}>
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: selected.color }} />
              <span className="text-primary font-semibold">
                {selected.type === "concept" ? (selected as SimConcept).label : selected.id.slice(0, 10)}
              </span>
            </div>
            <button className="text-gray-500 hover:text-white text-2xs" onClick={() => setSelected(null)}>x</button>
          </div>
          <div className="flex items-center gap-2">
            <span
              className="text-2xs px-1 rounded"
              style={{ border: `1px solid ${selected.color}44`, color: selected.color, backgroundColor: `${selected.color}11` }}
            >
              {selected.type === "concept"
                ? (selected.data as ConceptNode).object_type
                : SPEC_LABELS[(selected.data as GraphNode).specialization] || (selected.data as GraphNode).specialization}
            </span>
          </div>
          {selected.type === "neuron" && (
            <div className="text-gray-400 grid grid-cols-2 gap-x-3 gap-y-0.5">
              <span>weight: <span className="text-gray-300">{(selected.data as GraphNode).weight}</span></span>
              <span>conf: <span className="text-gray-300">{((selected.data as GraphNode).confidence * 100).toFixed(0)}%</span></span>
              <span>utility: <span className="text-gray-300">{(selected.data as GraphNode).utility.toFixed(3)}</span></span>
              <span>connections: <span className="text-gray-300">{(selected.data as GraphNode).connections}</span></span>
              <span>activations: <span className="text-gray-300">{(selected.data as GraphNode).activation_count}</span></span>
              <span>age: <span className="text-gray-300">{(selected.data as GraphNode).age.toFixed(0)}s</span></span>
            </div>
          )}
          {selected.type === "concept" && (
            <div className="text-gray-400 grid grid-cols-2 gap-x-3 gap-y-0.5">
              <span>confidence: <span className="text-gray-300">{((selected.data as ConceptNode).confidence * 100).toFixed(0)}%</span></span>
              <span>type: <span className="text-gray-300">{(selected.data as ConceptNode).object_type}</span></span>
            </div>
          )}
        </div>
      )}

      {/* ── Stats panel ── */}
      {showStats && stats && (
        <div className="absolute bottom-2 right-2 glass rounded-lg p-2.5 text-2xs space-y-1 z-10 min-w-[180px]">
          <div className="text-primary font-semibold text-2xs mb-1">Network Stats</div>
          <div className="text-gray-400 grid grid-cols-2 gap-x-4 gap-y-0.5">
            <span>neurons: <span className="text-gray-300">{stats.neurons}</span></span>
            <span>edges: <span className="text-gray-300">{stats.edges}</span></span>
            <span>concepts: <span className="text-gray-300">{stats.concepts}</span></span>
            <span>avg weight: <span className="text-gray-300">{stats.avgWeight}</span></span>
            <span>bidirectional: <span className="text-gray-300">{stats.bidirectional}</span></span>
            <span>activation path: <span className="text-gray-300">{activationPath.length}</span></span>
          </div>
        </div>
      )}

      {/* ── Bottom info ── */}
      <div className="absolute bottom-2 left-1/2 -translate-x-1/2 text-2xs text-gray-600 z-10 pointer-events-none">
        {stats?.neurons} neurons · {stats?.edges} edges · {stats?.concepts} concepts · scroll to zoom · drag to move
      </div>
    </div>
  );
}
