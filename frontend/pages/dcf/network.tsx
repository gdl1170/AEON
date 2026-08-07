import { useEffect, useRef, useState } from "react";
import { useDCFStore } from "../../stores/dcfStore";

interface Node {
  id: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  trust: number;
  status: string;
  radius: number;
}

interface Edge {
  source: string;
  target: string;
  trust: number;
  traffic: number;
}

export default function NetworkGraphPage() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const { peers, status, refreshAll } = useDCFStore();
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const animationRef = useRef<number>(0);

  const nodesRef = useRef<Node[]>([]);
  const edgesRef = useRef<Edge[]>([]);

  useEffect(() => {
    const centerX = 400;
    const centerY = 300;
    const radius = 200;
    const onlinePeers = peers.filter(p => p.status === "online");

    const ownNode: Node = {
      id: status?.aeon_id || "self",
      x: centerX,
      y: centerY,
      vx: 0,
      vy: 0,
      trust: 1.0,
      status: "online",
      radius: 20,
    };

    nodesRef.current = [ownNode];
    edgesRef.current = [];

    onlinePeers.forEach((p, i) => {
      const angle = (2 * Math.PI * i) / onlinePeers.length - Math.PI / 2;
      nodesRef.current.push({
        id: p.aeon_id,
        x: centerX + radius * Math.cos(angle),
        y: centerY + radius * Math.sin(angle),
        vx: 0,
        vy: 0,
        trust: p.trust_score,
        status: p.status,
        radius: 10 + p.trust_score * 10,
      });
      edgesRef.current.push({
        source: "self",
        target: p.aeon_id,
        trust: p.trust_score,
        traffic: p.latency > 0 ? Math.max(1, Math.floor(1 / p.latency)) : 1,
      });
    });
  }, [peers, status]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = canvas.offsetWidth * dpr;
    canvas.height = canvas.offsetHeight * dpr;
    ctx.scale(dpr, dpr);

    const width = canvas.offsetWidth;
    const height = canvas.offsetHeight;

    const animate = () => {
      ctx.clearRect(0, 0, width, height);

      const nodes = nodesRef.current;
      const edges = edgesRef.current;

      edges.forEach(edge => {
        const source = nodes.find(n => n.id === edge.source);
        const target = nodes.find(n => n.id === edge.target);
        if (!source || !target) return;

        const alpha = Math.max(0.1, edge.trust);
        ctx.strokeStyle = `rgba(0, 212, 170, ${alpha})`;
        ctx.lineWidth = Math.max(0.5, edge.traffic * 0.5);
        ctx.beginPath();
        ctx.moveTo(source.x, source.y);
        ctx.lineTo(target.x, target.y);
        ctx.stroke();

        const pulseAlpha = 0.3 + 0.3 * Math.sin(Date.now() / 1000 + edges.indexOf(edge));
        ctx.strokeStyle = `rgba(0, 212, 170, ${pulseAlpha * alpha})`;
        ctx.lineWidth = ctx.lineWidth * 0.5;
        ctx.stroke();
      });

      nodes.forEach(node => {
        const gradient = ctx.createRadialGradient(node.x, node.y, 0, node.x, node.y, node.radius);
        if (node.id === (status?.aeon_id || "self")) {
          gradient.addColorStop(0, "rgba(124, 58, 237, 0.9)");
          gradient.addColorStop(1, "rgba(124, 58, 237, 0.2)");
        } else if (node.status === "online") {
          const g = Math.floor(node.trust * 200);
          gradient.addColorStop(0, `rgba(0, ${g}, 170, 0.8)`);
          gradient.addColorStop(1, `rgba(0, ${g}, 170, 0.1)`);
        } else {
          gradient.addColorStop(0, "rgba(100, 100, 100, 0.5)");
          gradient.addColorStop(1, "rgba(100, 100, 100, 0.1)");
        }

        ctx.beginPath();
        ctx.arc(node.x, node.y, node.radius, 0, Math.PI * 2);
        ctx.fillStyle = gradient;
        ctx.fill();

        ctx.strokeStyle = node.id === selectedNode ? "rgba(0, 212, 170, 0.8)" : "rgba(255,255,255,0.1)";
        ctx.lineWidth = node.id === selectedNode ? 2 : 1;
        ctx.stroke();

        ctx.fillStyle = "rgba(255,255,255,0.8)";
        ctx.font = "10px monospace";
        ctx.textAlign = "center";
        const label = node.id.length > 16 ? node.id.slice(0, 14) + "…" : node.id;
        ctx.fillText(label, node.x, node.y + node.radius + 14);
      });

      animationRef.current = requestAnimationFrame(animate);
    };

    animate();
    return () => cancelAnimationFrame(animationRef.current);
  }, [selectedNode, status]);

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const clicked = nodesRef.current.find(n => {
      const dx = x - n.x;
      const dy = y - n.y;
      return Math.sqrt(dx * dx + dy * dy) <= n.radius + 5;
    });
    setSelectedNode(clicked?.id || null);
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <p className="text-[10px] text-gray-500">
          {peers.filter(p => p.status === "online").length} online · {peers.length} total
        </p>
        <button onClick={refreshAll} className="px-2 py-1 rounded text-[10px] font-mono text-gray-500 border border-white/10 hover:border-white/20 hover:text-gray-300 transition-all">
          ↻ Refresh
        </button>
      </div>

      <div className="glass rounded-lg p-4">
        <canvas
          ref={canvasRef}
          className="w-full h-[500px] rounded-lg cursor-pointer"
          onClick={handleCanvasClick}
        />
      </div>

      {selectedNode && (
        <div className="glass rounded-lg p-3 text-xs animate-[fadeIn_0.2s_ease-in]">
          <div className="flex items-center gap-2 mb-1">
            <div className="w-2 h-2 rounded-full bg-green-500" />
            <span className="font-medium text-white">{selectedNode}</span>
          </div>
          {peers.filter(p => p.aeon_id === selectedNode).map(p => (
            <div key={p.aeon_id} className="grid grid-cols-3 gap-1 text-[10px] font-mono text-gray-400">
              <span>Trust: {(p.trust_score * 100).toFixed(0)}%</span>
              <span>Latency: {p.latency ? `${(p.latency * 1000).toFixed(0)}ms` : "—"}</span>
              <span>Level: {p.cognitive_level.toFixed(2)}</span>
              <span>IP: {p.ip_address}</span>
              <span>Port: {p.port}</span>
              <span>Version: {p.version}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
