import { useMemo, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { COGNITIVE_MODULES, fibonacciSphere, type ModuleId } from "../../lib/neuro/modules";
import { cognitiveActivity } from "../../lib/neuro/activityStream";
import { GlowSprite, NeuroBurstLayer } from "./NeuroNode";
import { WebGLGuard } from "./WebGLGuard";

const SHELL_RADIUS = 6.4;
const CORE_COLOR = "#20d5b0";

function LobeNode({ pos, color, moduleId }: { pos: [number, number, number]; color: string; moduleId: ModuleId }) {
  const ref = useRef<THREE.Mesh>(null);
  const matRef = useRef<THREE.MeshStandardMaterial>(null);

  useFrame(({ clock }) => {
    const mesh = ref.current;
    const mat = matRef.current;
    if (!mesh || !mat) return;
    const t = clock.getElapsedTime();
    const v = cognitiveActivity.getValue(moduleId, Date.now());
    const s = 0.85 + 0.12 * Math.sin(t * 1.3 + pos[0] * 0.5) + v.energy * 0.15;
    mesh.scale.setScalar(s);
    mat.emissiveIntensity = 0.25 + v.energy * 1.4;
  });

  return (
    <group>
      <GlowSprite position={pos} color={color} scale={0.7} />
      <mesh ref={ref} position={pos}>
        <icosahedronGeometry args={[0.55, 1]} />
        <meshStandardMaterial
          ref={matRef}
          color={color}
          emissive={color}
          emissiveIntensity={0.3}
          metalness={0.2}
          roughness={0.35}
        />
      </mesh>
    </group>
  );
}

function BrainCore({ coreRef }: { coreRef: React.MutableRefObject<THREE.Mesh | null> }) {
  return (
    <mesh ref={coreRef} position={[0, 0, 0]}>
      <icosahedronGeometry args={[1.35, 1]} />
      <meshBasicMaterial
        color={CORE_COLOR}
        transparent
        opacity={0.7}
        blending={THREE.AdditiveBlending}
        depthWrite={false}
      />
    </mesh>
  );
}

function CortexShell({ color }: { color: string }) {
  return (
    <mesh scale={[1.32, 0.94, 1.0]}>
      <icosahedronGeometry args={[SHELL_RADIUS, 2]} />
      <meshPhysicalMaterial
        color={color}
        transparent
        opacity={0.06}
        wireframe={false}
        roughness={0.4}
        metalness={0.0}
        side={THREE.DoubleSide}
        depthWrite={false}
      />
    </mesh>
  );
}

function CortexWire({ color }: { color: string }) {
  return (
    <mesh scale={[1.32, 0.94, 1.0]}>
      <icosahedronGeometry args={[SHELL_RADIUS + 0.15, 1]} />
      <meshBasicMaterial color={color} wireframe transparent opacity={0.12} />
    </mesh>
  );
}

function BrainScene() {
  const coreRef = useRef<THREE.Mesh>(null);
  const lobes = useMemo(() => {
    const pts = fibonacciSphere(COGNITIVE_MODULES.length, SHELL_RADIUS * 0.82);
    return COGNITIVE_MODULES.map((m, i) => ({ id: m.id, pos: pts[i], color: m.color }));
  }, []);

  const lobeMap = useMemo(() => {
    const map = new Map<ModuleId, [number, number, number]>();
    for (const l of lobes) map.set(l.id, l.pos);
    return map;
  }, [lobes]);

  useFrame(({ clock }) => {
    const now = Date.now();
    const core = coreRef.current;
    if (core) {
      let energy = 0;
      for (const m of COGNITIVE_MODULES) energy += cognitiveActivity.getValue(m.id, now).energy;
      energy /= COGNITIVE_MODULES.length;
      core.scale.setScalar(1 + energy * 0.6 + 0.06 * Math.sin(clock.getElapsedTime() * 1.1));
      const mat = core.material as THREE.MeshBasicMaterial;
      mat.opacity = 0.45 + energy * 0.5;
    }
  });

  return (
    <group>
      <CortexShell color="#1e3a5f" />
      <CortexWire color="#2b6cb0" />
      <BrainCore coreRef={coreRef} />
      <NeuroBurstLayer points={lobeMap} sink={[0, 0, 0]} pool={20} />
      {lobes.map((l) => (
        <LobeNode key={l.id} pos={l.pos} color={l.color} moduleId={l.id} />
      ))}
      <StarField />
    </group>
  );
}

function StarField() {
  const positions = useMemo(() => {
    const arr = new Float32Array(420 * 3);
    for (let i = 0; i < arr.length; i++) {
      arr[i] = (Math.random() - 0.5) * 40;
    }
    return arr;
  }, []);
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    return g;
  }, [positions]);
  return (
    <points geometry={geometry}>
      <pointsMaterial color="#334155" size={0.06} transparent opacity={0.6} sizeAttenuation depthWrite={false} />
    </points>
  );
}

function BrainLights() {
  return (
    <>
      <ambientLight intensity={0.4} />
      <hemisphereLight args={["#1e3a8a", "#05060f", 0.7]} />
      <directionalLight position={[10, 12, 10]} intensity={0.8} color="#67e8f9" />
      <directionalLight position={[-10, -6, -12]} intensity={0.4} color="#818cf8" />
    </>
  );
}

export default function BrainModelView() {
  return (
    <div className="absolute inset-0">
      <WebGLGuard>
        <Canvas
          dpr={[1, 1.5]}
          camera={{ position: [0, 2, 18], fov: 45 }}
          gl={{ alpha: true, antialias: false, powerPreference: "high-performance" }}
          onCreated={({ gl }) => gl.setClearColor(0x000000, 0)}
        >
          <BrainLights />
          <OrbitControls
            enableDamping
            dampingFactor={0.08}
            autoRotate
            autoRotateSpeed={0.5}
            minDistance={5}
            maxDistance={40}
          />
          <BrainScene />
        </Canvas>
      </WebGLGuard>
    </div>
  );
}