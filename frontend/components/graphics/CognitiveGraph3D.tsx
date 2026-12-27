import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html } from "@react-three/drei";
import * as THREE from "three";
import {
  COGNITIVE_MODULES,
  fibonacciSphere,
  getModule,
  mapEventToModule,
  type ModuleId,
} from "../../lib/neuro/modules";
import { cognitiveActivity } from "../../lib/neuro/activityStream";
import { useNeuralStore } from "../../stores/neuralStore";
import { GlowSprite, NeuroBurstLayer } from "./NeuroNode";
import { WebGLGuard } from "./WebGLGuard";

const GRAPH_RADIUS = 7.2;
const CORE: [number, number, number] = [0, 0, 0];

function nodeRadius(id: ModuleId, size: number, pulse: number): number {
  const mod = getModule(id);
  return mod.baseRadius * (0.55 + size * 1.9) * pulse;
}

function FlowLine({
  from,
  to,
  opacity,
  color,
}: {
  from: [number, number, number];
  to: [number, number, number];
  opacity: number;
  color: string;
}) {
  const line = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute(
      "position",
      new THREE.Float32BufferAttribute([...from, ...to], 3),
    );
    const mat = new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity,
    });
    return new THREE.Line(g, mat);
  }, [from, to, opacity, color]);

  return <primitive object={line} />;
}

function GraphNode({
  id,
  pos,
  selected,
  onSelect,
  onHover,
}: {
  id: ModuleId;
  pos: [number, number, number];
  selected: boolean;
  onSelect: (id: ModuleId) => void;
  onHover: (id: ModuleId | null) => void;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const mod = getModule(id);

  useFrame(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const v = cognitiveActivity.getValue(id, Date.now());
    const r = nodeRadius(id, v.size, v.pulse);
    mesh.scale.setScalar(r);
    const mat = mesh.material as THREE.MeshStandardMaterial;
    mat.emissiveIntensity = 0.18 + v.energy * 1.6 + (v.hot ? 0.4 : 0);
    mat.opacity = selected ? 1 : 0.85 + v.energy * 0.15;
    const c = mat.emissive as THREE.Color;
    c.set(getModule(id).color);
    // Dynamic tint: drift toward white as activity rises.
    const mix = Math.min(0.55, v.energy * 0.75);
    c.lerp(WHITE, mix).addScalar(mix * 0.2);
  });

  return (
    <group>
      <GlowSprite position={pos} color={mod.color} scale={nodeRadius(id, 0, 1) * 0.75} />
      <mesh
        ref={ref}
        position={pos}
        onPointerOver={(e) => { e.stopPropagation(); onHover(id); }}
        onPointerOut={() => onHover(null)}
        onClick={(e) => { e.stopPropagation(); onSelect(id); }}
      >
        <sphereGeometry args={[1, 20, 16]} />
        <meshStandardMaterial
          color={mod.color}
          emissive={mod.color}
          emissiveIntensity={0.2}
          metalness={0.15}
          roughness={0.3}
          transparent
          opacity={0.9}
        />
      </mesh>
      <Html position={pos} center distanceFactor={9} zIndexRange={[10, 0]} className="pointer-events-none">
        <div className="select-none whitespace-nowrap text-2xs font-semibold tracking-wide"
          style={{ color: "rgb(var(--ink))", textShadow: "0 0 3px var(--bg), 0 0 6px var(--bg), 0 0 10px var(--bg)" }}>
          {mod.label}
        </div>
      </Html>
    </group>
  );
}

const WHITE = new THREE.Color("#ffffff");

function CognitiveScene() {
  const positions = useMemo(() => {
    const pts = fibonacciSphere(COGNITIVE_MODULES.length, GRAPH_RADIUS);
    const map = new Map<ModuleId, [number, number, number]>();
    COGNITIVE_MODULES.forEach((m, i) => {
      map.set(m.id, [pts[i][0], pts[i][1], pts[i][2]]);
    });
    return map;
  }, []);

  const [selected, setSelected] = useState<ModuleId | null>(null);
  const [hovered, setHovered] = useState<ModuleId | null>(null);
  const coreRef = useRef<THREE.Mesh>(null);

  // Recompute communication arcs when backend metrics publish new flows.
  const rawFlows = useNeuralStore((s) => s.metrics.activation.module_flows || []);
  const flows = useMemo(() => {
    const acc = new Map<string, { from: ModuleId; to: ModuleId; count: number }>();
    for (const f of rawFlows) {
      const s = mapEventToModule({ module_name: f.source });
      const t = mapEventToModule({ module_name: f.target });
      if (!s || !t || s === t) continue;
      const k = s + "|" + t;
      const prev = acc.get(k);
      acc.set(k, { from: s, to: t, count: (prev ? prev.count : 0) + f.count });
    }
    return Array.from(acc.values());
  }, [rawFlows]);
  const maxFlow = useMemo(
    () => flows.reduce((m, f) => Math.max(m, f.count), 0) || 1,
    [flows],
  );

  useFrame(() => {
    const now = Date.now();

    // Core hub pulses with aggregate energy.
    const core = coreRef.current;
    if (core) {
      let energy = 0;
      for (const m of COGNITIVE_MODULES) energy += cognitiveActivity.getValue(m.id, now).energy;
      energy /= COGNITIVE_MODULES.length;
      const s = 0.7 + energy * 1.3;
      core.scale.setScalar(s);
      const mat = core.material as THREE.MeshBasicMaterial;
      mat.opacity = 0.25 + energy * 0.5;
    }
  });

  return (
    <group>
      {/* Hub core */}
      <mesh ref={coreRef} position={CORE}>
        <sphereGeometry args={[1, 18, 14]} />
        <meshBasicMaterial color="#20d5b0" transparent opacity={0.25} blending={THREE.AdditiveBlending} depthWrite={false} />
      </mesh>

      {/* Communication arcs: opacity ∝ intensity */}
      {flows.map((f, i) => {
        const from = positions.get(f.from);
        const to = positions.get(f.to);
        if (!from || !to) return null;
        const opacity = 0.08 + (f.count / maxFlow) * 0.55;
        const color = getModule(f.from).color;
        return <FlowLine key={`flow-${i}`} from={from} to={to} opacity={opacity} color={color} />;
      })}

      {/* Travelling event signals along arcs / to core */}
      <NeuroBurstLayer points={positions} sink={CORE} />

      {COGNITIVE_MODULES.map((m) => {
        const pos = positions.get(m.id)!;
        return (
          <GraphNode
            key={m.id}
            id={m.id}
            pos={pos}
            selected={selected === m.id}
            onSelect={setSelected}
            onHover={setHovered}
          />
        );
      })}

      {selected && (
        <NodePanel id={selected} onClose={() => setSelected(null)} pos={positions.get(selected) || CORE} />
      )}
      {hovered && !selected && (
        <Html position={[0, -2.2, 0]} center zIndexRange={[20, 0]} className="pointer-events-none">
          <div className="glass rounded-lg px-3 py-2 text-2xs pointer-events-none whitespace-nowrap">
            {getModule(hovered).label} · {cognitiveActivity.getValue(hovered, Date.now()).count} events in window
          </div>
        </Html>
      )}
    </group>
  );
}

function NodePanel({ id, pos, onClose }: { id: ModuleId; pos: [number, number, number]; onClose: () => void }) {
  const mod = getModule(id);
  const flows = cognitiveActivity.getFlowsFor(id);
  return (
    <Html center zIndexRange={[10, 0]} style={{ pointerEvents: "auto" }}
      position={[pos[0], pos[1] + 2.4, pos[2]]}>
      <div className="glass rounded-lg px-3 py-2.5 text-2xs border border-white/10 shadow-xl w-52" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 mb-1.5">
          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: mod.color }} />
          <span className="font-semibold" style={{ color: mod.color }}>{mod.label}</span>
          <button className="ml-auto text-gray-500 hover:text-white" onClick={onClose}>x</button>
        </div>
        <div className="text-gray-400">
          <div>base radius · {mod.baseRadius.toFixed(2)}</div>
          <div className="mt-1 text-2xs text-gray-500">
            {flows.length ? flows.map((f) => `${getModule(f.source).label} → ${getModule(f.target).label}`).join(", ") : "no flow edges yet"}
          </div>
        </div>
      </div>
    </Html>
  );
}

function GraphLights() {
  return (
    <>
      <ambientLight intensity={0.6} />
      <hemisphereLight args={["#2d1b69", "#0a0a16", 0.8]} />
      <directionalLight position={[12, 12, 12]} intensity={0.7} color="#818cf8" />
      <pointLight position={[0, 8, 0]} intensity={0.5} color="#38bdf8" />
    </>
  );
}

export default function CognitiveGraph3D() {
  return (
    <div className="absolute inset-0">
      <WebGLGuard>
        <Canvas
          dpr={[1, 1.5]}
          camera={{ position: [0, 3, 20], fov: 42 }}
          gl={{ alpha: true, antialias: false, powerPreference: "high-performance" }}
          onCreated={({ gl }) => gl.setClearColor(0x000000, 0)}
        >
          <GraphLights />
          <OrbitControls
            enableDamping
            dampingFactor={0.08}
            autoRotate
            autoRotateSpeed={0.6}
            minDistance={4}
            maxDistance={42}
          />
          <CognitiveScene />
        </Canvas>
      </WebGLGuard>
    </div>
  );
}