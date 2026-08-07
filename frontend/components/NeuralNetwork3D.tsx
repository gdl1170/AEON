import { useEffect, useRef, useState, useCallback, useMemo } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls, Html } from "@react-three/drei";
import * as THREE from "three";
import { api } from "../lib/api";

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

interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

interface ConceptNode {
  id: string;
  label: string;
  confidence: number;
  stability: number;
  is_emergent: boolean;
  experience_count: number;
}

interface ConceptLink {
  source: string;
  target: string;
  type: string;
  strength: number;
}

interface ConceptGraphData {
  nodes: ConceptNode[];
  links: ConceptLink[];
}

interface SimConceptNode3D {
  id: string;
  x: number; y: number; z: number;
  vx: number; vy: number; vz: number;
  radius: number;
  data: ConceptNode;
  color: THREE.Color;
}

interface ActNode {
  id: string;
  confidence: number;
  weight: number;
  utility: number;
}

interface ActivationData {
  activation_path: ActNode[];
}

interface SimNode3D {
  id: string;
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  radius: number;
  data: GraphNode;
  color: THREE.Color;
}

interface SimEdge3D {
  source: SimNode3D;
  target: SimNode3D;
  weight: number;
  strength: number;
  bidirectional: boolean;
}

interface NeuronActivity {
  id: string;
  sleep_mode: string;
  activity_level: number;
  energy_state: number;
  local_attention: number;
  confidence: number;
  internal_goal: string;
  connections: number;
  last_update: number;
}

interface ConnectionDyn {
  source: string;
  target: string;
  weight: number;
  strength: number;
  reliability: number;
  utilization: number;
  age: number;
}

interface NetworkDynamics {
  connections: ConnectionDyn[];
  total: number;
  avg_weight: number;
  avg_strength: number;
  scheduler: Record<string, unknown>;
}

type PanelView = "3d" | "stats" | "neurons" | "connections";

const SPECIALIZATION_COLORS: Record<string, string> = {
  general: "#818cf8",
  memory: "#f59e0b",
  concept: "#c084fc",
  language: "#fb7185",
  reasoning: "#38bdf8",
  attention: "#2dd4bf",
  simulation: "#e879f9",
  self: "#4ade80",
  motor: "#f97316",
};

const SPECIALIZATION_LABELS: Record<string, string> = {
  general: "General",
  memory: "Memory",
  concept: "Concept",
  language: "Language",
  reasoning: "Reasoning",
  attention: "Attention",
  simulation: "Simulation",
  self: "Self",
  motor: "Motor",
};

const SPEC_REGIONS: Record<string, [number, number, number]> = {
  general: [0, 0, 0],
  memory: [6, 1.5, 0],
  concept: [-6, -1.5, 0],
  language: [0, 6, 1.5],
  reasoning: [0, -6, -1.5],
  attention: [1.5, 0, 6],
  simulation: [-1.5, 3, -5],
  self: [1.5, -3, 5],
  motor: [-4, 4, -3],
};

const NODE_MIN_R = 0.35;
const NODE_MAX_R = 0.9;

function compute3DLayout(data: GraphData): [Map<string, [number, number, number]>, SimNode3D[], SimEdge3D[]] {
  const maxW = Math.max(...data.nodes.map((n) => n.weight), 0.1);
  const nf = (w: number) => NODE_MIN_R + (w / maxW) * (NODE_MAX_R - NODE_MIN_R);

  const nodeMap = new Map<string, SimNode3D>();
  const nodes: SimNode3D[] = data.nodes.map((nd) => {
    const spec = nd.specialization || "general";
    const color = new THREE.Color(SPECIALIZATION_COLORS[spec] || SPECIALIZATION_COLORS.general);
    const region = SPEC_REGIONS[spec] || [0, 0, 0];
    const n: SimNode3D = {
      id: nd.id,
      x: region[0] + (Math.random() - 0.5) * 3,
      y: region[1] + (Math.random() - 0.5) * 3,
      z: region[2] + (Math.random() - 0.5) * 3,
      vx: 0, vy: 0, vz: 0,
      radius: nf(nd.weight),
      data: nd,
      color,
    };
    nodeMap.set(nd.id, n);
    return n;
  });

  const edges: SimEdge3D[] = [];
  for (const e of data.edges) {
    const s = nodeMap.get(e.source);
    const t = nodeMap.get(e.target);
    if (s && t) {
      edges.push({ source: s, target: t, weight: e.weight, strength: e.strength, bidirectional: e.bidirectional });
    }
  }

  const repel = 20;
  const attract = 0.004;
  const regionAttract = 0.03;
  const damp = 0.8;

  const maxIter = nodes.length > 100 ? 40 : 120;
  for (let iter = 0; iter < maxIter; iter++) {
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dz = a.z - b.z;
        const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        const f = repel / (dist * dist);
        a.vx += (dx / dist) * f;
        a.vy += (dy / dist) * f;
        a.vz += (dz / dist) * f;
        b.vx -= (dx / dist) * f;
        b.vy -= (dy / dist) * f;
        b.vz -= (dz / dist) * f;
      }
    }
    for (const e of edges) {
      const dx = e.target.x - e.source.x;
      const dy = e.target.y - e.source.y;
      const dz = e.target.z - e.source.z;
      const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
      const f = Math.min(dist * attract * e.weight, 0.5);
      e.source.vx += (dx / dist) * f;
      e.source.vy += (dy / dist) * f;
      e.source.vz += (dz / dist) * f;
      e.target.vx -= (dx / dist) * f;
      e.target.vy -= (dy / dist) * f;
      e.target.vz -= (dz / dist) * f;
    }
    for (const n of nodes) {
      const region = SPEC_REGIONS[n.data.specialization] || [0, 0, 0];
      n.vx += (region[0] - n.x) * regionAttract;
      n.vy += (region[1] - n.y) * regionAttract;
      n.vz += (region[2] - n.z) * regionAttract;
      n.vx *= damp;
      n.vy *= damp;
      n.vz *= damp;
      n.x += n.vx;
      n.y += n.vy;
      n.z += n.vz;
    }
  }

  const positions = new Map<string, [number, number, number]>();
  for (const n of nodes) {
    positions.set(n.id, [n.x, n.y, n.z]);
  }
  return [positions, nodes, edges];
}

function computeConceptLayout(data: ConceptGraphData): [Map<string, [number, number, number]>, SimConceptNode3D[], ConceptLink[]] {
  const maxExp = Math.max(...data.nodes.map((n) => n.experience_count), 1);
  const nodeMap = new Map<string, SimConceptNode3D>();

  const nodes: SimConceptNode3D[] = data.nodes.map((nd) => {
    const c = nd.confidence;
    const color = new THREE.Color().setHSL(0.35 - c * 0.35, 0.75, 0.35 + c * 0.3);
    const radius = 0.5 + (nd.experience_count / maxExp) * 0.8;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    const r = 5 + Math.random() * 3;
    const n: SimConceptNode3D = {
      id: nd.id,
      x: r * Math.sin(phi) * Math.cos(theta),
      y: 9 + r * Math.cos(phi),
      z: r * Math.sin(phi) * Math.sin(theta),
      vx: 0, vy: 0, vz: 0,
      radius,
      data: nd,
      color,
    };
    nodeMap.set(nd.id, n);
    return n;
  });

  const simEdges: ConceptLink[] = data.links;

  const repel = 18;
  const attract = 0.003;
  const damp = 0.8;

  for (let iter = 0; iter < 80; iter++) {
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dz = a.z - b.z;
        const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        const f = repel / (dist * dist);
        a.vx += (dx / dist) * f;
        a.vy += (dy / dist) * f;
        a.vz += (dz / dist) * f;
        b.vx -= (dx / dist) * f;
        b.vy -= (dy / dist) * f;
        b.vz -= (dz / dist) * f;
      }
    }
    for (const e of simEdges) {
      const s = nodeMap.get(e.source);
      const t = nodeMap.get(e.target);
      if (!s || !t) continue;
      const dx = t.x - s.x;
      const dy = t.y - s.y;
      const dz = t.z - s.z;
      const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
      const f = Math.min(dist * attract * e.strength, 0.5);
      s.vx += (dx / dist) * f;
      s.vy += (dy / dist) * f;
      s.vz += (dz / dist) * f;
      t.vx -= (dx / dist) * f;
      t.vy -= (dy / dist) * f;
      t.vz -= (dz / dist) * f;
    }
    const centerY = 9;
    for (const n of nodes) {
      n.vx *= damp;
      n.vy *= damp;
      n.vz *= damp;
      n.x += n.vx;
      n.y += n.vy;
      n.z += n.vz;
      n.vy += (centerY - n.y) * 0.01;
    }
  }

  const positions = new Map<string, [number, number, number]>();
  for (const n of nodes) {
    positions.set(n.id, [n.x, n.y, n.z]);
  }
  return [positions, nodes, simEdges];
}

function buildSignalPath(nodes: SimNode3D[], edges: SimEdge3D[], activationPath: string[]): [number, number, number][] {
  if (activationPath.length >= 2) {
    const path: [number, number, number][] = [];
    for (const id of activationPath) {
      const n = nodes.find((x) => x.id === id);
      if (n) path.push([n.x, n.y, n.z]);
    }
    if (path.length >= 2) return path;
  }

  const sorted = [...nodes].sort((a, b) => a.data.utility - b.data.utility);
  const start = sorted[0];
  const end = sorted[sorted.length - 1];
  const visited = new Set<string>();
  const path: [number, number, number][] = [[start.x, start.y, start.z]];
  visited.add(start.id);

  let current = start;
  for (let i = 0; i < 20; i++) {
    const connected = edges
      .filter((e) => (e.source.id === current.id || e.target.id === current.id) && !visited.has(e.source.id === current.id ? e.target.id : e.source.id))
      .map((e) => (e.source.id === current.id ? e.target : e.source));
    if (connected.length === 0) break;
    const next = connected.reduce((a, b) => (a.data.utility > b.data.utility ? a : b));
    visited.add(next.id);
    path.push([next.x, next.y, next.z]);
    current = next;
    if (current.id === end.id) break;
  }

  return path.length >= 2 ? path : [[start.x, start.y, start.z], [start.x + 0.5, start.y + 0.5, start.z]];
}

function GlowSprite({ pos, color, radius }: { pos: [number, number, number]; color: THREE.Color; radius: number }) {
  const ref = useRef<THREE.Sprite>(null);
  const textureRef = useRef<THREE.CanvasTexture | null>(null);

  useEffect(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 64;
    canvas.height = 64;
    const ctx = canvas.getContext("2d")!;
    const gradient = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    gradient.addColorStop(0, "rgba(255,255,255,1)");
    gradient.addColorStop(0.15, `rgba(255,255,255,${0.5})`);
    gradient.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 64, 64);
    textureRef.current = new THREE.CanvasTexture(canvas);
  }, []);

  useFrame(({ clock }) => {
    if (!ref.current) return;
    const t = clock.getElapsedTime();
    const pulse = 0.7 + 0.3 * Math.sin(t * 0.6 + pos[0] * 0.3);
    ref.current.scale.setScalar(radius * 6 * pulse);
    const mat = ref.current.material as THREE.SpriteMaterial;
    mat.color.copy(color);
    mat.opacity = 0.35 * pulse;
  });

  if (!textureRef.current) return null;

  return (
    <sprite ref={ref} position={pos} scale={[radius * 5, radius * 5, 1]}>
      <spriteMaterial
        map={textureRef.current}
        blending={THREE.AdditiveBlending}
        transparent
        depthWrite={false}
        color={color}
        opacity={0.35}
      />
    </sprite>
  );
}

function NeuronSphere({
  pos,
  radius,
  color,
  isActivated,
  isHovered,
  isSelected,
  specLabel,
  onHover,
  onClick,
  nodeId,
}: {
  pos: [number, number, number];
  radius: number;
  color: THREE.Color;
  isActivated: boolean;
  isHovered: boolean;
  isSelected: boolean;
  specLabel: string;
  onHover: (id: string | null) => void;
  onClick: (id: string) => void;
  nodeId: string;
}) {
  const meshRef = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    const t = clock.getElapsedTime();
    if (isActivated) {
      const pulse = 1 + 0.2 * Math.sin(t * 4 + pos[0]);
      meshRef.current.scale.setScalar(pulse);
      const mat = meshRef.current.material as THREE.MeshPhysicalMaterial;
      mat.emissiveIntensity = 0.3 + 0.5 * (0.5 + 0.5 * Math.sin(t * 2.5 + pos[0]));
    }
  });

  const hex = `#${color.getHexString()}`;
  const isHighlighted = hover || isHovered || isSelected;

  return (
    <group>
      <GlowSprite pos={pos} color={color} radius={radius} />
      <mesh
        ref={meshRef}
        position={pos}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); onHover(nodeId); }}
        onPointerOut={() => { setHover(false); onHover(null); }}
        onClick={() => onClick(nodeId)}
      >
        <sphereGeometry args={[radius, 28, 28]} />
        <meshPhysicalMaterial
          color={hex}
          emissive={isActivated ? hex : color.clone().multiplyScalar(0.3).getHex()}
          emissiveIntensity={isActivated ? 0.6 : 0.15}
          metalness={0.1}
          roughness={0.25}
          transparent
          opacity={isHighlighted ? 1 : 0.9}
        />
      </mesh>
      {(hover || isHovered) && (
        <Html distanceFactor={3} center>
          <div className="glass rounded-lg px-2.5 py-1.5 text-[10px] whitespace-nowrap pointer-events-none shadow-lg border border-white/10">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: hex }} />
              <span className="text-primary font-semibold">{nodeId.slice(0, 8)}</span>
            </div>
            <div className="text-gray-400">
              <span className={isActivated ? "text-primary" : ""}>{specLabel}</span>
              {" · "}utility {((radius - NODE_MIN_R) / (NODE_MAX_R - NODE_MIN_R) * 100 >> 0)}%
            </div>
          </div>
        </Html>
      )}
    </group>
  );
}

function ConceptNode3D({
  pos,
  radius,
  color,
  label,
  confidence,
  experienceCount,
  isHovered,
  onHover,
  onClick,
  nodeId,
}: {
  pos: [number, number, number];
  radius: number;
  color: THREE.Color;
  label: string;
  confidence: number;
  experienceCount: number;
  isHovered: boolean;
  onHover: (id: string | null) => void;
  onClick: (id: string) => void;
  nodeId: string;
}) {
  const meshRef = useRef<THREE.Mesh>(null);
  const [hover, setHover] = useState(false);

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    const t = clock.getElapsedTime();
    const pulse = 1 + 0.08 * Math.sin(t * 0.8 + pos[0] * 0.5);
    meshRef.current.scale.setScalar(pulse);
  });

  const hex = `#${color.getHexString()}`;
  const isHighlighted = hover || isHovered;

  return (
    <group>
      <GlowSprite pos={pos} color={color} radius={radius} />
      <mesh
        ref={meshRef}
        position={pos}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); onHover(nodeId); }}
        onPointerOut={() => { setHover(false); onHover(null); }}
        onClick={() => onClick(nodeId)}
      >
        <octahedronGeometry args={[radius, 0]} />
        <meshPhysicalMaterial
          color={hex}
          emissive={hex}
          emissiveIntensity={0.2}
          metalness={0.05}
          roughness={0.3}
          transparent
          opacity={isHighlighted ? 0.95 : 0.75}
          wireframe={false}
        />
      </mesh>
      {(hover || isHovered) && (
        <Html distanceFactor={3} center>
          <div className="glass rounded-lg px-2.5 py-1.5 text-[10px] whitespace-nowrap pointer-events-none shadow-lg border border-white/10">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: hex }} />
              <span className="text-emerald-300 font-semibold">{label}</span>
            </div>
            <div className="text-gray-400">
              confidence {(confidence * 100).toFixed(0)}% · {experienceCount} exp
            </div>
          </div>
        </Html>
      )}
    </group>
  );
}

function ConnectionLine({
  from,
  to,
  weight,
  isActivated,
  isHighlighted,
}: {
  from: [number, number, number];
  to: [number, number, number];
  weight: number;
  isActivated: boolean;
  isHighlighted: boolean;
}) {
  const points = useMemo(() => {
    const mid: [number, number, number] = [
      (from[0] + to[0]) / 2,
      (from[1] + to[1]) / 2,
      (from[2] + to[2]) / 2,
    ];
    const dx = to[0] - from[0];
    const dy = to[1] - from[1];
    const dz = to[2] - from[2];
    const len = Math.sqrt(dx * dx + dy * dy + dz * dz);
    const bulge = Math.min(len * 0.15, 1.0);
    const perpX = -dy * 0.3;
    const perpY = dx * 0.3;
    const perpZ = (dx + dy) * 0.15;
    mid[0] += perpX * bulge;
    mid[1] += perpY * bulge;
    mid[2] += perpZ * bulge;

    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(from[0], from[1], from[2]),
      new THREE.Vector3(mid[0], mid[1], mid[2]),
      new THREE.Vector3(to[0], to[1], to[2])
    );
    return curve.getPoints(12);
  }, [from, to]);

  const color = isActivated
    ? new THREE.Color("#00d4aa")
    : isHighlighted
    ? new THREE.Color("#6366f1")
    : new THREE.Color(0.15, 0.15, 0.35);

  const opacity = isHighlighted ? 0.8 : isActivated ? 0.7 : Math.max(0.08, weight * 0.4);

  return (
    <line>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          count={points.length}
          array={new Float32Array(points.flatMap((p) => [p.x, p.y, p.z]))}
          itemSize={3}
        />
      </bufferGeometry>
      <lineBasicMaterial color={color} transparent opacity={opacity} />
    </line>
  );
}

function SignalParticle({ path, active }: { path: [number, number, number][]; active: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  const trailRef = useRef<THREE.Points>(null);
  const progressRef = useRef(0);

  const totalLen = useMemo(() => {
    let len = 0;
    for (let i = 1; i < path.length; i++) {
      len += new THREE.Vector3(...path[i]).distanceTo(new THREE.Vector3(...path[i - 1]));
    }
    return len;
  }, [path]);

  const trailHistory = useRef<[number, number, number][]>([]);

  useFrame((_, delta) => {
    if (!active) {
      if (ref.current) ref.current.visible = false;
      if (trailRef.current) trailRef.current.visible = false;
      return;
    }
    if (ref.current) ref.current.visible = true;
    if (trailRef.current) trailRef.current.visible = true;

    progressRef.current += delta * 0.6;
    if (progressRef.current > 1) progressRef.current = 0;

    const total = progressRef.current * totalLen;
    let accumulated = 0;
    let pos: [number, number, number] = path[0];
    for (let i = 1; i < path.length; i++) {
      const segLen = new THREE.Vector3(...path[i]).distanceTo(new THREE.Vector3(...path[i - 1]));
      if (accumulated + segLen >= total) {
        const t = (total - accumulated) / segLen;
        pos = [
          path[i - 1][0] + (path[i][0] - path[i - 1][0]) * t,
          path[i - 1][1] + (path[i][1] - path[i - 1][1]) * t,
          path[i - 1][2] + (path[i][2] - path[i - 1][2]) * t,
        ];
        break;
      }
      accumulated += segLen;
      pos = path[i];
    }

    if (ref.current) {
      ref.current.position.set(pos[0], pos[1], pos[2]);
    }

    trailHistory.current.push(pos);
    if (trailHistory.current.length > 25) trailHistory.current.shift();

    if (trailRef.current) {
      const positions = trailHistory.current.flat();
      const geom = trailRef.current.geometry as THREE.BufferGeometry;
      geom.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      geom.setDrawRange(0, trailHistory.current.length);
    }
  });

  return (
    <group>
      <mesh ref={ref}>
        <sphereGeometry args={[0.2, 12, 12]} />
        <meshBasicMaterial color="#00d4aa" transparent opacity={1} />
      </mesh>
      <points ref={trailRef}>
        <bufferGeometry>
          <bufferAttribute
            attach="attributes-position"
            count={0}
            array={new Float32Array(0)}
            itemSize={3}
          />
        </bufferGeometry>
        <pointsMaterial color="#00d4aa" size={0.12} transparent opacity={0.5} sizeAttenuation />
      </points>
    </group>
  );
}

function SpecRegionLabel({ pos, label, color }: { pos: [number, number, number]; label: string; color: string }) {
  return (
    <Html position={pos} center distanceFactor={6}>
      <div className="pointer-events-none select-none text-center">
        <div className="text-[11px] font-bold tracking-wider uppercase" style={{ color, textShadow: "0 0 12px rgba(0,0,0,0.8)" }}>
          {label}
        </div>
      </div>
    </Html>
  );
}

function SpecRing({ center, color }: { center: [number, number, number]; color: string }) {
  const points = useMemo(() => {
    const pts: [number, number, number][] = [];
    for (let i = 0; i <= 48; i++) {
      const theta = (i / 48) * Math.PI * 2;
      pts.push([
        center[0] + Math.cos(theta) * 2.8,
        center[1] + Math.sin(theta) * 2.8 * 0.6,
        center[2] + Math.sin(theta) * 2.8 * 0.3,
      ]);
    }
    return pts;
  }, [center]);

  const c = new THREE.Color(color).multiplyScalar(0.4);

  return (
    <line>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          count={points.length}
          array={new Float32Array(points.flatMap((p) => p))}
          itemSize={3}
        />
      </bufferGeometry>
      <lineBasicMaterial color={c} transparent opacity={0.15} />
    </line>
  );
}

function NetworkScene({
  nodes,
  edges,
  positions,
  activationPath,
  showSignal,
  hoveredId,
  selectedId,
  onHover,
  onClick,
  conceptNodes,
  conceptPositions,
  conceptLinks,
  conceptHoveredId,
  onConceptHover,
  onConceptClick,
}: {
  nodes: SimNode3D[];
  edges: SimEdge3D[];
  positions: Map<string, [number, number, number]>;
  activationPath: string[];
  showSignal: boolean;
  hoveredId: string | null;
  selectedId: string | null;
  onHover: (id: string | null) => void;
  onClick: (id: string) => void;
  conceptNodes: SimConceptNode3D[];
  conceptPositions: Map<string, [number, number, number]>;
  conceptLinks: ConceptLink[];
  conceptHoveredId: string | null;
  onConceptHover: (id: string | null) => void;
  onConceptClick: (id: string) => void;
}) {
  const signalPath = useMemo(
    () => buildSignalPath(nodes, edges, activationPath),
    [nodes, edges, activationPath],
  );

  const activatedSet = useMemo(() => new Set(activationPath), [activationPath]);

  const connectedToSelected = useMemo(() => {
    if (!selectedId) return new Set<string>();
    const set = new Set<string>([selectedId]);
    for (const e of edges) {
      if (e.source.id === selectedId) set.add(e.target.id);
      if (e.target.id === selectedId) set.add(e.source.id);
    }
    return set;
  }, [selectedId, edges]);

  const regionLabels = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const n of nodes) {
      const s = n.data.specialization || "general";
      counts[s] = (counts[s] || 0) + 1;
    }
    return Object.entries(SPEC_REGIONS)
      .filter(([key]) => (counts[key] || 0) > 0)
      .map(([key, pos]) => ({ key, pos, label: SPECIALIZATION_LABELS[key] || key, color: SPECIALIZATION_COLORS[key] }));
  }, [nodes]);

  return (
    <group>
      {regionLabels.map((r) => (
        <SpecRing key={r.key} center={r.pos} color={r.color} />
      ))}
      {regionLabels.map((r) => (
        <SpecRegionLabel key={r.key} pos={[r.pos[0], r.pos[1] + 3.8, r.pos[2]]} label={r.label} color={r.color} />
      ))}
      {edges.map((e, i) => {
        const from = positions.get(e.source.id);
        const to = positions.get(e.target.id);
        if (!from || !to) return null;
        const isActivated = activatedSet.has(e.source.id) && activatedSet.has(e.target.id);
        const isHighlighted = selectedId !== null && connectedToSelected.has(e.source.id) && connectedToSelected.has(e.target.id);
        return <ConnectionLine key={`edge-${i}`} from={from} to={to} weight={e.weight} isActivated={isActivated} isHighlighted={isHighlighted} />;
      })}
      {nodes.map((n) => {
        const pos = positions.get(n.id);
        if (!pos) return null;
        const specLabel = SPECIALIZATION_LABELS[n.data.specialization] || n.data.specialization;
        return (
          <NeuronSphere
            key={n.id}
            pos={pos}
            radius={n.radius}
            color={n.color}
            isActivated={activatedSet.has(n.id)}
            isHovered={hoveredId === n.id}
            isSelected={selectedId === n.id}
            specLabel={specLabel}
            onHover={onHover}
            onClick={onClick}
            nodeId={n.id}
          />
        );
      })}
      {conceptLinks.map((e, i) => {
        const from = conceptPositions.get(e.source);
        const to = conceptPositions.get(e.target);
        if (!from || !to) return null;
        const isHighlighted = conceptHoveredId !== null && (conceptHoveredId === e.source || conceptHoveredId === e.target);
        const c = new THREE.Color("#34d399");
        return (
          <line key={`cedge-${i}`}>
            <bufferGeometry>
              <bufferAttribute
                attach="attributes-position"
                count={2}
                array={new Float32Array([from[0], from[1], from[2], to[0], to[1], to[2]])}
                itemSize={3}
              />
            </bufferGeometry>
            <lineBasicMaterial color={c} transparent opacity={isHighlighted ? 0.7 : 0.15} />
          </line>
        );
      })}
      {conceptNodes.map((n) => {
        const pos = conceptPositions.get(n.id);
        if (!pos) return null;
        return (
          <ConceptNode3D
            key={n.id}
            pos={pos}
            radius={n.radius}
            color={n.color}
            label={n.data.label}
            confidence={n.data.confidence}
            experienceCount={n.data.experience_count}
            isHovered={conceptHoveredId === n.id}
            onHover={onConceptHover}
            onClick={onConceptClick}
            nodeId={n.id}
          />
        );
      })}
      {showSignal && signalPath.length >= 2 && <SignalParticle path={signalPath} active={showSignal} />}
    </group>
  );
}

function SceneLights() {
  return (
    <>
      <ambientLight intensity={0.2} />
      <hemisphereLight args={["#2d1b69", "#0a0a1a", 0.6]} />
      <directionalLight position={[12, 12, 12]} intensity={0.7} color="#818cf8" />
      <directionalLight position={[-10, -6, -12]} intensity={0.3} color="#c084fc" />
      <pointLight position={[0, 8, 0]} intensity={0.2} color="#38bdf8" />
      <pointLight position={[0, -8, 0]} intensity={0.15} color="#fb7185" />
    </>
  );
}

function FogEffect() {
  const { scene } = useThree();
  useEffect(() => {
    const readBg = () => {
      const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#0a0a1a";
      scene.fog = new THREE.FogExp2(new THREE.Color(bg), 0.015);
    };
    readBg();
    const observer = new MutationObserver(readBg);
    observer.observe(document.documentElement, { attributes: true });
    return () => { observer.disconnect(); scene.fog = null; };
  }, [scene]);
  return null;
}

function CameraController({ controlsRef }: { controlsRef: React.MutableRefObject<any> }) {
  const { camera } = useThree();
  useEffect(() => {
    if (controlsRef.current) {
      controlsRef.current.target.set(0, 0, 0);
    }
  }, []);
  return null;
}

function ControlButton({ onClick, icon, label, active }: { onClick: () => void; icon: string; label: string; active?: boolean }) {
  return (
    <button
      onClick={onClick}
      className={`w-8 h-8 flex items-center justify-center rounded-lg text-xs transition-all border ${
        active
          ? "bg-primary/20 text-primary border-primary/40"
          : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10 hover:text-white"
      }`}
      title={label}
    >
      {icon}
    </button>
  );
}

function MetricCard({ label, value, sub, color }: { label: string; value: string; sub?: string; color?: string }) {
  return (
    <div className="glass rounded-xl p-3 border border-white/5">
      <div className="text-[10px] text-gray-500 uppercase tracking-wider">{label}</div>
      <div className={`text-lg font-bold ${color || 'text-white'}`}>{value}</div>
      {sub && <div className="text-[10px] text-gray-500 mt-0.5">{sub}</div>}
    </div>
  );
}

function FilterInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <input type="text" value={value} onChange={e => onChange(e.target.value)}
      placeholder={placeholder || 'Search...'}
      className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-1.5 text-xs text-white placeholder-gray-500 focus:outline-none focus:border-primary/50" />
  );
}

function SpecBadge({ spec, count }: { spec: string; count: number }) {
  const c = SPECIALIZATION_COLORS[spec] || '#6b7280';
  return (
    <span className="flex items-center gap-1.5 px-2 py-1 rounded-lg bg-white/5 border border-white/10 text-[10px]">
      <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: c }} />
      <span className="text-gray-300">{SPECIALIZATION_LABELS[spec] || spec}</span>
      <span className="text-white font-bold">{count}</span>
    </span>
  );
}

const PanelToggle: React.FC<{ view: PanelView; current: PanelView; setView: (v: PanelView) => void; icon: string; label: string }> =
  ({ view, current, setView, icon, label }) => (
    <button onClick={() => setView(current === view ? '3d' : view)}
      className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs transition-all border whitespace-nowrap ${
        current === view
          ? 'bg-primary/20 text-primary border-primary/30'
          : 'bg-white/5 text-gray-400 border-white/10 hover:bg-white/10 hover:text-white'
      }`}>
      <span>{icon}</span>
      <span>{label}</span>
    </button>
  );

export default function NeuralNetwork3D() {
  const [data, setData] = useState<GraphData | null>(null);
  const [conceptData, setConceptData] = useState<ConceptGraphData | null>(null);
  const [activation, setActivation] = useState<ActivationData | null>(null);
  const [neuronActivity, setNeuronActivity] = useState<NeuronActivity[]>([]);
  const [networkDynamics, setNetworkDynamics] = useState<NetworkDynamics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [conceptHoveredId, setConceptHoveredId] = useState<string | null>(null);
  const [selectedConceptId, setSelectedConceptId] = useState<string | null>(null);
  const [autoRotate, setAutoRotate] = useState(true);
  const [showSignal, setShowSignal] = useState(true);
  const [panelView, setPanelView] = useState<PanelView>("3d");
  const [filterText, setFilterText] = useState("");
  const [activitySort, setActivitySort] = useState<{ key: string; dir: 'asc' | 'desc' } | null>(null);
  const controlsRef = useRef<any>(null);
  const prevPositionsRef = useRef<Map<string, [number, number, number]>>(new Map());
  const prevConceptPositionsRef = useRef<Map<string, [number, number, number]>>(new Map());

  const layout = useMemo(() => {
    if (!data || data.nodes.length === 0) return null;
    const [posMap, simNodes, simEdges] = compute3DLayout(data);
    const old = prevPositionsRef.current;
    const updated = new Map<string, [number, number, number]>();
    for (const n of simNodes) {
      const prev = old.get(n.id);
      if (prev) {
        updated.set(n.id, prev);
        n.x = prev[0];
        n.y = prev[1];
        n.z = prev[2];
      } else {
        updated.set(n.id, [n.x, n.y, n.z]);
      }
    }
    prevPositionsRef.current = updated;
    return [updated, simNodes, simEdges] as [Map<string, [number, number, number]>, SimNode3D[], SimEdge3D[]];
  }, [data]);

  const conceptLayout = useMemo(() => {
    if (!conceptData || conceptData.nodes.length === 0) return null;
    const [posMap, simNodes, simLinks] = computeConceptLayout(conceptData);
    const old = prevConceptPositionsRef.current;
    const updated = new Map<string, [number, number, number]>();
    for (const n of simNodes) {
      const prev = old.get(n.id);
      if (prev) {
        updated.set(n.id, prev);
        n.x = prev[0];
        n.y = prev[1];
        n.z = prev[2];
      } else {
        updated.set(n.id, [n.x, n.y, n.z]);
      }
    }
    prevConceptPositionsRef.current = updated;
    return [updated, simNodes, simLinks] as [Map<string, [number, number, number]>, SimConceptNode3D[], ConceptLink[]];
  }, [conceptData]);

  const fetchData = useCallback(async () => {
    setError(null);
    try {
      const [graphRes, actRes, conceptRes, activityRes, dynamicsRes] = await Promise.all([
        api("/api/v1/network"),
        api("/api/v1/network/activation"),
        api("/api/v1/concept/graph"),
        api("/api/v1/neurons/activity"),
        api("/api/v1/network/dynamics"),
      ]);
      if (graphRes.ok) setData(await graphRes.json());
      if (actRes.ok) setActivation(await actRes.json());
      if (conceptRes.ok) setConceptData(await conceptRes.json());
      if (activityRes.ok) {
        const aData = await activityRes.json();
        setNeuronActivity(aData.neurons || []);
      }
      if (dynamicsRes.ok) setNetworkDynamics(await dynamicsRes.json());
    } catch (e: any) {
      setError(e.message || 'Failed to fetch network data');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 8000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const activationPath = useMemo(
    () => (activation?.activation_path || []).map((a) => a.id),
    [activation],
  );

  const nodes = useMemo(() => (layout ? layout[1] : []), [layout]);
  const edges = useMemo(() => (layout ? layout[2] : []), [layout]);
  const positions = useMemo(() => (layout ? layout[0] : new Map()), [layout]);
  const selectedNode = useMemo(() => nodes.find((n) => n.id === selectedId), [nodes, selectedId]);

  const conceptNodes = useMemo(() => (conceptLayout ? conceptLayout[1] : []), [conceptLayout]);
  const conceptLinks = useMemo(() => (conceptLayout ? conceptLayout[2] : []), [conceptLayout]);
  const conceptPositions = useMemo(() => (conceptLayout ? conceptLayout[0] : new Map()), [conceptLayout]);
  const selectedConcept = useMemo(() => conceptNodes.find((n) => n.id === selectedConceptId), [conceptNodes, selectedConceptId]);

  const filteredNodes = useMemo(() => {
    if (!filterText) return nodes;
    const lower = filterText.toLowerCase();
    return nodes.filter(n =>
      n.id.toLowerCase().includes(lower) ||
      (n.data.specialization || '').toLowerCase().includes(lower)
    );
  }, [nodes, filterText]);

  const filteredNodeIds = useMemo(() => new Set(filteredNodes.map(n => n.id)), [filteredNodes]);

  const specCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const n of nodes) {
      const s = n.data.specialization || "general";
      counts[s] = (counts[s] || 0) + 1;
    }
    return counts;
  }, [nodes]);

  const stats = useMemo(() => {
    if (!nodes.length) return null;
    const avgConf = nodes.reduce((s, n) => s + (n.data.confidence || 0), 0) / nodes.length;
    const avgUtil = nodes.reduce((s, n) => s + (n.data.utility || 0), 0) / nodes.length;
    const avgWeight = nodes.reduce((s, n) => s + n.data.weight, 0) / nodes.length;
    const totalConnections = nodes.reduce((s, n) => s + n.data.connections, 0);
    const healthScore = (avgConf * 0.3 + avgUtil * 0.3 + (totalConnections / Math.max(nodes.length, 1)) * 0.04) * 100;
    const activeCount = activationPath.length;
    return { avgConf, avgUtil, avgWeight, totalConnections, healthScore: Math.min(100, healthScore), activeCount };
  }, [nodes, activationPath]);

  const sortedActivity = useMemo(() => {
    if (!activitySort) return neuronActivity;
    return [...neuronActivity].sort((a, b) => {
      const aVal = (a as any)[activitySort.key] ?? 0;
      const bVal = (b as any)[activitySort.key] ?? 0;
      return activitySort.dir === 'asc'
        ? (aVal > bVal ? 1 : -1)
        : (aVal < bVal ? 1 : -1);
    });
  }, [neuronActivity, activitySort]);

  const resetCamera = useCallback(() => {
    if (controlsRef.current) {
      const controls = controlsRef.current;
      controls.target.set(0, 0, 0);
      controls.object.position.set(14, 8, 14);
      controls.update();
    }
  }, []);

  const deselect = useCallback(() => { setSelectedId(null); setSelectedConceptId(null); }, []);

  const filteredEdges = useMemo(() => {
    if (!filterText) return edges;
    return edges.filter(e => filteredNodeIds.has(e.source.id) && filteredNodeIds.has(e.target.id));
  }, [edges, filterText, filteredNodeIds]);

  const topConnections = useMemo(() => {
    if (!networkDynamics) return [];
    return [...networkDynamics.connections]
      .sort((a, b) => b.weight - a.weight)
      .slice(0, 20);
  }, [networkDynamics]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full text-primary animate-pulse text-sm">
        Loading 3D network...
      </div>
    );
  }

  if (!data || data.nodes.length === 0) {
    return (
      <div className="flex items-center justify-center h-full text-gray-500 text-sm">
        No neurons in the network yet.
      </div>
    );
  }

  return (
    <div className="relative w-full h-full" onClick={selectedId || selectedConceptId ? deselect : undefined}>
      <Canvas
        camera={{ position: [14, 8, 14], fov: 40 }}
        gl={{ alpha: true, antialias: true }}
        onCreated={({ gl }) => {
          gl.setClearColor(0x000000, 0);
        }}
      >
        <FogEffect />
        <SceneLights />
        <OrbitControls
          ref={controlsRef}
          enableDamping
          dampingFactor={0.1}
          autoRotate={autoRotate}
          autoRotateSpeed={0.5}
          minDistance={2}
          maxDistance={80}
        />
        <CameraController controlsRef={controlsRef} />
        <NetworkScene
          nodes={filteredNodes}
          edges={filteredEdges}
          positions={positions}
          activationPath={activationPath}
          showSignal={showSignal}
          hoveredId={hoveredId}
          selectedId={selectedId}
          onHover={setHoveredId}
          onClick={setSelectedId}
          conceptNodes={conceptNodes}
          conceptPositions={conceptPositions}
          conceptLinks={conceptLinks}
          conceptHoveredId={conceptHoveredId}
          onConceptHover={setConceptHoveredId}
          onConceptClick={setSelectedConceptId}
        />
      </Canvas>

      {/* Error toast */}
      {error && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-50 glass rounded-lg px-4 py-2 border border-red-500/30 text-xs text-red-300">
          {error}
          <button onClick={() => setError(null)} className="ml-2 text-red-400 hover:text-white">x</button>
        </div>
      )}

      {/* Top bar — view toggles + search + controls */}
      <div className="absolute top-4 left-4 right-4 flex items-start gap-2 z-20 flex-wrap">
        <div className="flex gap-1 flex-wrap">
          <PanelToggle view="3d" current={panelView} setView={setPanelView} icon="⊞" label="3D" />
          <PanelToggle view="stats" current={panelView} setView={setPanelView} icon="📊" label="Stats" />
          <PanelToggle view="neurons" current={panelView} setView={setPanelView} icon="🧠" label="Neurons" />
          <PanelToggle view="connections" current={panelView} setView={setPanelView} icon="🔗" label="Connections" />
        </div>
        <div className="flex-1 min-w-[120px] max-w-[240px]">
          <FilterInput value={filterText} onChange={setFilterText} placeholder="Filter neurons by id or spec..." />
        </div>
        <div className="flex gap-1">
          <ControlButton onClick={() => setAutoRotate(!autoRotate)} icon={autoRotate ? "\u27F3" : "\u23F8"} label="Toggle auto-rotate" active={autoRotate} />
          <ControlButton onClick={resetCamera} icon="+" label="Reset camera" />
          <ControlButton onClick={() => setShowSignal(!showSignal)} icon={showSignal ? "\u26A1" : "\u274C"} label="Toggle signal" active={showSignal} />
        </div>
      </div>

      {/* Legend — right side */}
      <div className="absolute top-4 right-4 flex flex-col items-end gap-1.5 z-10">
        {Object.entries(SPECIALIZATION_LABELS).map(([key, label]) => {
          const count = specCounts[key] || 0;
          if (count === 0) return null;
          return (
            <span key={key} className="flex items-center gap-2 px-3 py-1.5 rounded-lg glass whitespace-nowrap text-[11px]">
              <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: SPECIALIZATION_COLORS[key] }} />
              <span className="text-gray-300">{label}</span>
              <span className="text-white font-bold">{count}</span>
            </span>
          );
        })}
      </div>

      {/* Selected neuron detail */}
      {selectedNode && (
        <div className="absolute bottom-4 left-4 glass rounded-lg px-3 py-2.5 text-[11px] space-y-1.5 z-10 max-w-[340px]" onClick={(e) => e.stopPropagation()}>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: `#${selectedNode.color.getHexString()}` }} />
            <span className="text-primary font-semibold">{selectedNode.id.slice(0, 12)}</span>
            <span className="text-[9px] text-gray-500 ml-auto cursor-pointer hover:text-white" onClick={deselect}>x</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[9px] px-1.5 py-0.5 rounded border" style={{
              borderColor: `#${selectedNode.color.getHexString()}44`,
              color: `#${selectedNode.color.getHexString()}`,
              backgroundColor: `#${selectedNode.color.getHexString()}11`,
            }}>
              {SPECIALIZATION_LABELS[selectedNode.data.specialization] || selectedNode.data.specialization}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-gray-400">
            <span>weight: <span className="text-gray-200">{selectedNode.data.weight}</span></span>
            <span>conf: <span className="text-gray-200">{((selectedNode.data.confidence || 0) * 100).toFixed(0)}%</span></span>
            <span>utility: <span className="text-gray-200">{((selectedNode.data.utility || 0) * 100).toFixed(1)}%</span></span>
            <span>connections: <span className="text-gray-200">{selectedNode.data.connections}</span></span>
            <span>age: <span className="text-gray-200">{selectedNode.data.age.toFixed(0)}s</span></span>
            <span>activations: <span className="text-gray-200">{selectedNode.data.activation_count}</span></span>
          </div>
        </div>
      )}

      {/* Selected concept detail */}
      {selectedConcept && (
        <div className="absolute bottom-4 left-4 glass rounded-lg px-3 py-2.5 text-[11px] space-y-1.5 z-10 max-w-[340px]" onClick={(e) => e.stopPropagation()}>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: `#${selectedConcept.color.getHexString()}` }} />
            <span className="text-emerald-300 font-semibold">{selectedConcept.data.label}</span>
            <span className="text-[9px] text-gray-500 ml-auto cursor-pointer hover:text-white" onClick={deselect}>x</span>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-gray-400">
            <span>confidence: <span className="text-gray-200">{((selectedConcept.data.confidence || 0) * 100).toFixed(0)}%</span></span>
            <span>stability: <span className="text-gray-200">{((selectedConcept.data.stability || 0) * 100).toFixed(0)}%</span></span>
            <span>experience: <span className="text-gray-200">{selectedConcept.data.experience_count}</span></span>
            <span>id: <span className="text-gray-200">{selectedConcept.data.id.slice(0, 8)}</span></span>
          </div>
        </div>
      )}

      {/* Bottom-right info */}
      <div className="absolute bottom-4 right-4 text-[10px] text-gray-600 z-10 glass rounded-lg px-2.5 py-1">
        <span>{nodes.length} neurons / {edges.length} connections</span>
        {conceptNodes.length > 0 && <span className="ml-2">· {conceptNodes.length} concepts</span>}
        {filterText && <span className="ml-2">· filtered: {filteredNodes.length}</span>}
      </div>

      {/* Stats Panel Overlay */}
      {panelView === 'stats' && stats && (
        <div className="absolute inset-0 z-30 pointer-events-none" onClick={() => setPanelView('3d')}>
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-2xl pointer-events-auto"
            onClick={e => e.stopPropagation()}>
            <div className="glass rounded-xl p-5 border border-white/10 max-h-[70vh] overflow-auto">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-white">Network Statistics</h2>
                <button onClick={() => setPanelView('3d')} className="text-gray-500 hover:text-white text-xs">x</button>
              </div>

              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                <MetricCard label="Neurons" value={String(nodes.length)}
                  sub={`${activationPath.length} currently active`} color="text-purple-400" />
                <MetricCard label="Connections" value={String(edges.length)}
                  sub={stats.totalConnections > 0 ? `~${(stats.totalConnections / nodes.length).toFixed(1)}/neuron` : undefined}
                  color="text-blue-400" />
                <MetricCard label="Avg Confidence" value={`${(stats.avgConf * 100).toFixed(1)}%`}
                  color="text-emerald-400" />
                <MetricCard label="Avg Utility" value={`${(stats.avgUtil * 100).toFixed(1)}%`}
                  color="text-amber-400" />
              </div>

              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                <MetricCard label="Avg Weight" value={stats.avgWeight.toFixed(3)}
                  color="text-cyan-400" />
                <MetricCard label="Total Concepts" value={String(conceptNodes.length)}
                  color="text-emerald-300" />
                <MetricCard label="Network Health" value={`${stats.healthScore.toFixed(0)}%`}
                  sub="confidence + utility + density" color="text-pink-400" />
                <MetricCard label="Specializations" value={String(Object.keys(specCounts).length)}
                  color="text-indigo-400" />
              </div>

              <h3 className="text-xs font-medium text-gray-400 mb-2">Specialization Distribution</h3>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(specCounts).map(([spec, count]) => (
                  <SpecBadge key={spec} spec={spec} count={count} />
                ))}
              </div>

              {networkDynamics && (
                <div className="mt-4 pt-3 border-t border-white/5">
                  <h3 className="text-xs font-medium text-gray-400 mb-2">Connection Dynamics</h3>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <MetricCard label="Avg Weight" value={networkDynamics.avg_weight.toFixed(3)} color="text-cyan-400" />
                    <MetricCard label="Avg Strength" value={networkDynamics.avg_strength.toFixed(3)} color="text-blue-400" />
                    <MetricCard label="Total Dynamic" value={String(networkDynamics.total)} color="text-gray-300" />
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Neuron Activity Panel */}
      {panelView === 'neurons' && (
        <div className="absolute inset-0 z-30 pointer-events-none" onClick={() => setPanelView('3d')}>
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-4xl pointer-events-auto"
            onClick={e => e.stopPropagation()}>
            <div className="glass rounded-xl p-4 border border-white/10 max-h-[75vh] overflow-auto">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold text-white">
                  Neuron Activity <span className="text-gray-500 font-normal">({neuronActivity.length} total)</span>
                </h2>
                <button onClick={() => setPanelView('3d')} className="text-gray-500 hover:text-white text-xs">x</button>
              </div>

              {neuronActivity.length === 0 && (
                <div className="text-center py-8 text-gray-500 text-xs">No activity data available</div>
              )}

              {neuronActivity.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full text-[10px]">
                    <thead>
                      <tr className="text-gray-500 border-b border-white/5">
                        <th className="text-left py-2 px-2 font-medium">ID</th>
                        {['sleep_mode', 'activity_level', 'energy_state', 'local_attention', 'confidence', 'connections'].map(key => (
                          <th key={key} className="text-right py-2 px-2 font-medium cursor-pointer hover:text-white"
                            onClick={() => setActivitySort(prev =>
                              prev?.key === key
                                ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' }
                                : { key, dir: 'desc' }
                            )}>
                            {key.replace(/_/g, ' ')}
                            {activitySort?.key === key && (activitySort.dir === 'asc' ? ' ▲' : ' ▼')}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {sortedActivity.slice(0, 100).map((neuron) => {
                        const isActive = neuron.sleep_mode === "ACTIVE";
                        const confPct = (neuron.confidence * 100).toFixed(0);
                        return (
                          <tr key={neuron.id}
                            className="border-b border-white/5 hover:bg-white/5 transition-colors cursor-pointer"
                            onClick={() => { setSelectedId(neuron.id); setPanelView('3d'); }}>
                            <td className="py-2 px-2 text-left">
                              <span className="flex items-center gap-1.5">
                                <span className={`w-1.5 h-1.5 rounded-full ${isActive ? 'bg-green-400' : 'bg-gray-600'}`} />
                                <span className="text-gray-300 font-mono">{neuron.id.slice(0, 10)}</span>
                              </span>
                            </td>
                            <td className="py-2 px-2 text-right">
                              <span className={`px-1 py-0.5 rounded text-[9px] ${isActive ? 'bg-green-400/10 text-green-400' : 'bg-gray-500/10 text-gray-500'}`}>
                                {neuron.sleep_mode}
                              </span>
                            </td>
                            <td className="py-2 px-2 text-right text-gray-300">{neuron.activity_level.toFixed(3)}</td>
                            <td className="py-2 px-2 text-right">
                              <span className={`${neuron.energy_state > 0.5 ? 'text-emerald-400' : 'text-red-400'}`}>
                                {neuron.energy_state.toFixed(3)}
                              </span>
                            </td>
                            <td className="py-2 px-2 text-right text-gray-300">{neuron.local_attention.toFixed(3)}</td>
                            <td className="py-2 px-2 text-right text-gray-300">{confPct}%</td>
                            <td className="py-2 px-2 text-right text-gray-500">{neuron.connections}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Connection Dynamics Panel */}
      {panelView === 'connections' && (
        <div className="absolute inset-0 z-30 pointer-events-none" onClick={() => setPanelView('3d')}>
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-4xl pointer-events-auto"
            onClick={e => e.stopPropagation()}>
            <div className="glass rounded-xl p-4 border border-white/10 max-h-[75vh] overflow-auto">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold text-white">
                  Connection Dynamics <span className="text-gray-500 font-normal">({networkDynamics?.total ?? 0} total)</span>
                </h2>
                <button onClick={() => setPanelView('3d')} className="text-gray-500 hover:text-white text-xs">x</button>
              </div>

              {networkDynamics && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                  <MetricCard label="Avg Weight" value={networkDynamics.avg_weight.toFixed(4)} color="text-cyan-400" />
                  <MetricCard label="Avg Strength" value={networkDynamics.avg_strength.toFixed(4)} color="text-blue-400" />
                  <MetricCard label="Total Connections" value={String(networkDynamics.total)} color="text-gray-300" />
                </div>
              )}

              {topConnections.length === 0 && (
                <div className="text-center py-8 text-gray-500 text-xs">No connection dynamics available</div>
              )}

              {topConnections.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full text-[10px]">
                    <thead>
                      <tr className="text-gray-500 border-b border-white/5">
                        <th className="text-left py-2 px-2 font-medium">Source</th>
                        <th className="text-left py-2 px-2 font-medium">Target</th>
                        <th className="text-right py-2 px-2 font-medium">Weight</th>
                        <th className="text-right py-2 px-2 font-medium">Strength</th>
                        <th className="text-right py-2 px-2 font-medium">Reliability</th>
                        <th className="text-right py-2 px-2 font-medium">Utilization</th>
                        <th className="text-right py-2 px-2 font-medium">Age</th>
                      </tr>
                    </thead>
                    <tbody>
                      {topConnections.map((conn, i) => (
                        <tr key={`${conn.source}-${conn.target}-${i}`}
                          className="border-b border-white/5 hover:bg-white/5 transition-colors"
                          onClick={() => { setSelectedId(conn.source); setPanelView('3d'); }}>
                          <td className="py-2 px-2 text-left text-gray-300 font-mono">{conn.source.slice(0, 10)}</td>
                          <td className="py-2 px-2 text-left text-gray-300 font-mono">{conn.target.slice(0, 10)}</td>
                          <td className="py-2 px-2 text-right text-gray-300">{conn.weight.toFixed(3)}</td>
                          <td className="py-2 px-2 text-right text-gray-300">{conn.strength.toFixed(3)}</td>
                          <td className="py-2 px-2 text-right">
                            <span className={conn.reliability > 0.7 ? 'text-emerald-400' : conn.reliability > 0.4 ? 'text-amber-400' : 'text-red-400'}>
                              {(conn.reliability * 100).toFixed(0)}%
                            </span>
                          </td>
                          <td className="py-2 px-2 text-right">
                            <span className={conn.utilization > 0.5 ? 'text-blue-400' : 'text-gray-400'}>
                              {(conn.utilization * 100).toFixed(0)}%
                            </span>
                          </td>
                          <td className="py-2 px-2 text-right text-gray-500">{conn.age.toFixed(1)}s</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
