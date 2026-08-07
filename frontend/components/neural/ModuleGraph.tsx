import { useMemo } from "react";
import { useNeuralStore } from "../../stores/neuralStore";
import { EmptyHint } from "./NeuralPanel";

interface NodePos { x: number; y: number }

const W = 620;
const H = 340;
const MAJOR = 12;

export default function ModuleGraph() {
  const activation = useNeuralStore((s) => s.metrics?.activation);

  const graph = useMemo(() => {
    const flows = activation?.module_flows || [];
    const counts = activation?.module_activation || {};
    const nodes = Object.keys(counts)
      .sort((a, b) => (counts[b] || 0) - (counts[a] || 0))
      .slice(0, MAJOR);

    if (!nodes.length) return null;

    const maxCount = Math.max(1, ...nodes.map((n) => counts[n] || 1));
    // Position nodes distributed around the canvas center by index.
    const positions: Record<string, NodePos> = {};
    const n = nodes.length;
    const padX = 80;
    const padY = 42;
    nodes.forEach((node, i) => {
      const angle = (i / n) * Math.PI * 2 - Math.PI / 2;
      const rx = (W - padX * 2) / 2;
      const ry = (H - padY * 2) / 2;
      positions[node] = {
        x: W / 2 + Math.cos(angle) * rx,
        y: H / 2 + Math.sin(angle) * ry,
      };
    });

    // Normalize flow counts (source->target) for edge opacity/thickness.
    const maxFlow = Math.max(1, ...flows.map((f) => f.count));
    const edges = flows
      .filter((f) => positions[f.source] && positions[f.target] && f.source !== f.target)
      .sort((a, b) => b.count - a.count)
      .slice(0, 40);

    return { nodes, positions, edges, counts, maxCount, maxFlow };
  }, [activation]);

  if (!graph) return <EmptyHint text="No module graph yet." />;

  const { nodes, positions, edges, counts, maxCount, maxFlow } = graph;

  return (
    <div className="space-y-2">
      <div className="text-[10px] text-gray-400 uppercase tracking-wider">
        Module flow graph · top {nodes.length} modules
      </div>
      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[420px]" role="img" aria-label="module flow graph">
          <defs>
            <marker id="arrowNeural" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
              <path d="M0,0 L0,6 L7,3 z" fill="rgba(0,212,170,0.6)" />
            </marker>
          </defs>

          {/* edges */}
          {edges.map((e, i) => {
            const a = positions[e.source];
            const b = positions[e.target];
            const w = Math.max(1, (e.count / maxFlow) * 4);
            return (
              <line
                key={`e${i}`}
                x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke="rgba(0,212,170,0.35)"
                strokeOpacity={Math.max(0.08, e.count / maxFlow)}
                strokeWidth={w}
                markerEnd="url(#arrowNeural)"
              />
            );
          })}

          {/* nodes */}
          {nodes.map((node) => {
            const p = positions[node];
            const r = 14 + ((counts[node] || 0) / maxCount) * 18;
            return (
              <g key={node}>
                <circle cx={p.x} cy={p.y} r={r} fill="rgba(22,33,62,0.9)" stroke="rgba(0,212,170,0.6)" strokeWidth={1.5} />
                <text x={p.x} y={p.y} textAnchor="middle" dominantBaseline="central"
                  className="fill-white" fontSize={9}>
                  {(counts[node] || 0)}
                </text>
                <text x={p.x} y={p.y + r + 10} textAnchor="middle" className="fill-[var(--text-secondary)]" fontSize={9}>
                  {node.length > 16 ? node.slice(0, 15) + "…" : node}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <div className="text-[10px] text-gray-400">
        Node size = activation count · arrows = module flows
      </div>
    </div>
  );
}