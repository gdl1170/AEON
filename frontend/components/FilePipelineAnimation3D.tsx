import { useEffect, useRef, useMemo, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html } from "@react-three/drei";
import * as THREE from "three";

interface Props {
  active: boolean;
  duration: number;
  onComplete?: () => void;
}

const STAGES = [
  { id: "upload",   label: "UPLOAD",   desc: "Acquisizione file",           color: "#22d3ee" },
  { id: "parse",    label: "PARSE",    desc: "Estrazione & parsing",        color: "#a78bfa" },
  { id: "language", label: "LANG",     desc: "Analisi linguistica",         color: "#fb7185" },
  { id: "concepts", label: "CONCEPT",  desc: "Estrazione concetti",         color: "#f59e0b" },
  { id: "ethics",   label: "ETHICS",   desc: "Valutazione etica",           color: "#34d399" },
  { id: "infer",    label: "INFER",    desc: "Inferenza & deduzioni",       color: "#38bdf8" },
  { id: "store",    label: "STORE",    desc: "Memoria & KnowledgeGraph",    color: "#e879f9" },
  { id: "learn",    label: "LEARN",    desc: "Neuroplasticità",             color: "#fbbf24" },
];

function Starfield({ count = 400 }) {
  const positions = useMemo(() => {
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count * 3; i++) pos[i] = (Math.random() - 0.5) * 80;
    return pos;
  }, [count]);
  return (
    <points>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial size={0.08} color="#22d3ee" transparent opacity={0.6} sizeAttenuation />
    </points>
  );
}

interface StageNodeProps {
  position: [number, number, number];
  color: string;
  label: string;
  desc: string;
  index: number;
  currentStage: number;
  isDone: boolean;
}

function StageNode({ position, color, label, desc, index, currentStage, isDone }: StageNodeProps) {
  const meshRef = useRef<THREE.Mesh>(null);
  const glowRef = useRef<THREE.Mesh>(null);
  const ringRef = useRef<THREE.Mesh>(null);

  const active = index === currentStage && !isDone;
  const done = index < currentStage || isDone;
  const pending = index > currentStage && !isDone;

  useFrame((state) => {
    if (!meshRef.current || !glowRef.current || !ringRef.current) return;
    const t = state.clock.elapsedTime;

    if (active || done) {
      meshRef.current.rotation.x += 0.008;
      meshRef.current.rotation.y += 0.015;
    }

    if (active) {
      const pulse = 1 + Math.sin(t * 4) * 0.1;
      meshRef.current.scale.setScalar(pulse);
      glowRef.current.scale.setScalar(1 + Math.sin(t * 3) * 0.15);
      ringRef.current.rotation.z = t * 0.5;
    }

    if (done) {
      glowRef.current.scale.setScalar(1.0);
    }
  });

  return (
    <group position={position}>
      <mesh ref={meshRef}>
        <icosahedronGeometry args={[0.5, 1]} />
        <meshStandardMaterial
          color={done ? color : active ? color : "#1f2937"}
          emissive={done || active ? color : "#000000"}
          emissiveIntensity={done ? 0.3 : active ? 0.6 : 0}
          transparent
          opacity={pending ? 0.25 : 1}
          metalness={0.3}
          roughness={0.4}
        />
      </mesh>

      <mesh ref={glowRef}>
        <sphereGeometry args={[0.7, 16, 16]} />
        <meshBasicMaterial
          color={color}
          transparent
          opacity={active ? 0.2 : done ? 0.1 : 0}
          depthWrite={false}
        />
      </mesh>

      <mesh ref={ringRef} rotation-x={Math.PI / 2}>
        <ringGeometry args={[0.65, 0.75, 32]} />
        <meshBasicMaterial
          color={color}
          transparent
          opacity={active ? 0.4 : 0}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>

      <Html center position={[0, -1.0, 0]} distanceFactor={8}>
        <div className="select-none pointer-events-none" style={{ opacity: pending ? 0.3 : 1 }}>
          <div className={`text-center transition-all duration-500 ${
            done ? "text-cyan-300" : active ? "text-cyan-200" : "text-gray-600"
          }`}>
            <div className="text-[10px] font-bold font-mono tracking-wider">{label}</div>
          </div>
          {active && (
            <div className="text-center mt-1 transition-opacity duration-300">
              <div className="text-[8px] font-mono text-cyan-400/80 whitespace-nowrap">{desc}</div>
            </div>
          )}
        </div>
      </Html>
    </group>
  );
}

function ConnectionCurve({ start, end, color, isActive }: {
  start: [number, number, number];
  end: [number, number, number];
  color: string;
  isActive: boolean;
}) {
  const points = useMemo(() => {
    const mid: [number, number, number] = [
      (start[0] + end[0]) / 2,
      (start[1] + end[1]) / 2 + 1.5,
      (start[2] + end[2]) / 2,
    ];
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(...start),
      new THREE.Vector3(...mid),
      new THREE.Vector3(...end),
    );
    return curve.getPoints(20);
  }, [start, end]);

  const positions = useMemo(() => {
    const arr = new Float32Array(points.length * 3);
    points.forEach((p, i) => { arr[i * 3] = p.x; arr[i * 3 + 1] = p.y; arr[i * 3 + 2] = p.z; });
    return arr;
  }, [points]);

  return (
    <line>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <lineBasicMaterial
        color={color}
        transparent
        opacity={isActive ? 0.5 : 0.12}
        linewidth={1}
      />
    </line>
  );
}

function DataParticle({ start, end, color, isActive }: {
  start: [number, number, number];
  end: [number, number, number];
  color: string;
  isActive: boolean;
}) {
  const ref = useRef<THREE.Mesh>(null!);
  const progressRef = useRef(Math.random());

  const curve = useMemo(() => {
    const mid: [number, number, number] = [
      (start[0] + end[0]) / 2,
      (start[1] + end[1]) / 2 + 1.5,
      (start[2] + end[2]) / 2,
    ];
    return new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(...start),
      new THREE.Vector3(...mid),
      new THREE.Vector3(...end),
    );
  }, [start, end]);

  useFrame((state) => {
    if (!ref.current || !isActive) return;
    progressRef.current = (progressRef.current + state.clock.getDelta() * 0.25) % 1;
    const pos = curve.getPoint(progressRef.current);
    ref.current.position.copy(pos);
    const s = 0.8 + Math.sin(state.clock.elapsedTime * 6 + progressRef.current * 20) * 0.25;
    ref.current.scale.setScalar(s);
  });

  if (!isActive) return null;

  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.08, 8, 8]} />
      <meshBasicMaterial color={color} transparent opacity={0.9} />
    </mesh>
  );
}

function PipelineScene({ currentStage, progress, isDone }: {
  currentStage: number;
  progress: number;
  isDone: boolean;
}) {
  const positions = useMemo(() => {
    const n = STAGES.length;
    const pos: [number, number, number][] = [];
    const radius = 4.5;
    for (let i = 0; i < n; i++) {
      const angle = (i / (n - 1)) * Math.PI - Math.PI / 2;
      const x = Math.cos(angle) * radius;
      const y = Math.sin(angle) * 0.8 + 0.5;
      const z = Math.sin(angle) * 1.5;
      pos.push([x, y, z]);
    }
    return pos;
  }, []);

  return (
    <>
      <ambientLight intensity={0.3} />
      <pointLight position={[0, 6, 4]} intensity={0.8} color="#22d3ee" />
      <pointLight position={[-3, -2, 5]} intensity={0.4} color="#a78bfa" />
      <directionalLight position={[2, 4, 3]} intensity={0.5} />

      <Starfield />

      {STAGES.map((stage, i) => (
        <StageNode
          key={stage.id}
          position={positions[i]}
          color={stage.color}
          label={stage.label}
          desc={stage.desc}
          index={i}
          currentStage={currentStage}
          isDone={isDone}
        />
      ))}

      {positions.map((pos, i) => {
        if (i === 0) return null;
        const isActive = i === currentStage && !isDone;
        return (
          <ConnectionCurve
            key={`conn-${i}`}
            start={positions[i - 1]}
            end={pos}
            color={STAGES[i].color}
            isActive={isActive}
          />
        );
      })}

      {positions.map((pos, i) => {
        if (i === 0) return null;
        return (
          <DataParticle
            key={`particle-${i}`}
            start={positions[i - 1]}
            end={pos}
            color={STAGES[i].color}
            isActive={i <= currentStage && !isDone}
          />
        );
      })}

      {isDone && (
        <group>
          <mesh position={[0, 0.5, 0]}>
            <sphereGeometry args={[3.5, 32, 32]} />
            <meshBasicMaterial color="#22d3ee" transparent opacity={0.05} depthWrite={false} />
          </mesh>
          <Html center position={[0, -2.5, 0]} distanceFactor={10}>
            <div className="text-[11px] font-mono font-bold text-cyan-300 tracking-[0.3em] animate-pulse select-none">
              PIPELINE COMPLETA
            </div>
          </Html>
        </group>
      )}

      <OrbitControls
        enableZoom={false}
        enablePan={false}
        enableRotate={false}
        autoRotate={isDone}
        autoRotateSpeed={1}
        maxPolarAngle={Math.PI / 2.5}
        minPolarAngle={Math.PI / 3}
      />
    </>
  );
}

export default function FilePipelineAnimation3D({ active, duration, onComplete }: Props) {
  const [stage, setStage] = useState(-1);
  const [progress, setProgress] = useState(0);
  const startRef = useRef(0);
  const rafRef = useRef(0);
  const onCompleteRef = useRef(onComplete);
  const activeRef = useRef(active);
  const durationRef = useRef(duration);

  onCompleteRef.current = onComplete;
  activeRef.current = active;
  durationRef.current = duration;

  useEffect(() => {
    if (!active) {
      setStage(-1);
      setProgress(0);
      return;
    }

    setStage(0);
    startRef.current = Date.now();
    const dur = durationRef.current;

    const stageDuration = dur / STAGES.length;
    const timers: ReturnType<typeof setTimeout>[] = [];

    for (let i = 1; i <= STAGES.length; i++) {
      timers.push(
        setTimeout(() => {
          setStage(i);
          if (i === STAGES.length) onCompleteRef.current?.();
        }, stageDuration * i),
      );
    }

    let running = true;
    const animate = () => {
      if (!running) return;
      const elapsed = Date.now() - startRef.current;
      const pct = Math.min(elapsed / dur, 1);
      setProgress(pct);
      if (pct < 1) rafRef.current = requestAnimationFrame(animate);
    };
    rafRef.current = requestAnimationFrame(animate);

    return () => {
      running = false;
      cancelAnimationFrame(rafRef.current);
      timers.forEach(clearTimeout);
    };
  }, [active]);

  if (stage === -1) return null;

  const isDone = stage >= STAGES.length;
  const displayStage = Math.min(stage, STAGES.length - 1);

  return (
    <div className="relative w-full h-[320px] rounded-xl overflow-hidden border border-cyan-500/20 bg-gray-950/90">
      <div className="absolute inset-0 pointer-events-none z-10"
        style={{
          background: `
            radial-gradient(ellipse at 50% 0%, rgba(34,211,238,0.06) 0%, transparent 60%),
            repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(34,211,238,0.015) 2px, rgba(34,211,238,0.015) 4px)
          `,
        }}
      />

      <div className="absolute top-2 left-3 z-20 flex items-center gap-2">
        <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse shadow-lg shadow-cyan-400/50" />
        <span className="text-[10px] font-semibold text-cyan-300 tracking-[0.2em]">
          COGNITIVE PIPELINE
        </span>
      </div>

      <div className="absolute top-2 right-3 z-20">
        <span className="text-[10px] font-mono text-cyan-500/60">
          {isDone ? "COMPLETE" : `${displayStage + 1}/${STAGES.length}`}
        </span>
      </div>

      {isDone && (
        <div className="absolute bottom-2 left-1/2 -translate-x-1/2 z-20">
          <span className="text-[9px] font-mono text-cyan-500/40">
            {STAGES.length} fasi · {Math.round(progress * 100)}%
          </span>
        </div>
      )}

      <Canvas
        camera={{ position: [0, 1, 8], fov: 45 }}
        gl={{ antialias: true, alpha: true }}
        dpr={[1, 2]}
      >
        <PipelineScene
          currentStage={displayStage}
          progress={progress}
          isDone={isDone}
        />
      </Canvas>
    </div>
  );
}
