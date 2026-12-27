import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { useLanguage } from "../contexts/LanguageContext";
import { WebGLGuard } from "./graphics/WebGLGuard";
import {
  STAGE_IDS,
  relationsLearned,
  stageStatuses,
  uploadOutcome,
  type StageId,
  type StageStatus,
  type UploadPhase,
  type UploadTotals,
} from "../lib/uploadStages";

interface Props {
  totals: UploadTotals;
  phase: UploadPhase;
  onClose?: () => void;
}

const STAGE_COLOR: Record<StageId, string> = {
  fonte: "#22d3ee",
  estrazione: "#a78bfa",
  candidato: "#f59e0b",
  validazione: "#34d399",
  kae: "#c084fc",
  grafo: "#00d4aa",
};

const MAX_FALLING = 12;

const STAGE_SPACING = 2;
const HALF_WIDTH = (STAGE_SPACING * (STAGE_IDS.length - 1)) / 2 + 1;

/** Keeps all six stages in frame at any panel width. */
function FitWidth() {
  const { camera, size } = useThree();
  useEffect(() => {
    const perspective = camera as THREE.PerspectiveCamera;
    const halfFov = THREE.MathUtils.degToRad(perspective.fov / 2);
    perspective.position.z = HALF_WIDTH / (Math.tan(halfFov) * (size.width / size.height));
    perspective.updateProjectionMatrix();
  }, [camera, size]);
  return null;
}

function StageNode({ position, color, status }: {
  position: [number, number, number];
  color: string;
  status: StageStatus;
}) {
  const meshRef = useRef<THREE.Mesh>(null);
  const lit = status === "done" || status === "active";

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    meshRef.current.rotation.y += 0.01;
    const pulse = status === "active" ? 1 + Math.sin(clock.elapsedTime * 4) * 0.12 : 1;
    meshRef.current.scale.setScalar(pulse);
  });

  const shown = status === "failed" ? "#ef4444" : status === "empty" ? "#92400e" : lit ? color : "#1f2937";
  return (
    <group position={position}>
      <mesh ref={meshRef}>
        <icosahedronGeometry args={[0.5, 1]} />
        <meshStandardMaterial
          color={shown}
          emissive={lit ? color : "#000000"}
          emissiveIntensity={status === "active" ? 0.7 : lit ? 0.3 : 0}
          transparent
          opacity={status === "pending" ? 0.3 : 1}
          metalness={0.3}
          roughness={0.4}
        />
      </mesh>
    </group>
  );
}

function Flow({ start, end, color }: {
  start: [number, number, number];
  end: [number, number, number];
  color: string;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const progress = useRef(Math.random());
  const from = useMemo(() => new THREE.Vector3(...start), [start]);
  const to = useMemo(() => new THREE.Vector3(...end), [end]);

  useFrame((_, delta) => {
    if (!ref.current) return;
    progress.current = (progress.current + delta * 0.4) % 1;
    ref.current.position.lerpVectors(from, to, progress.current);
  });

  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.07, 8, 8]} />
      <meshBasicMaterial color={color} />
    </mesh>
  );
}

/** One falling mark per rejected candidate, up to a cap: they leave the pipeline. */
function RejectedDrops({ origin, count }: { origin: [number, number, number]; count: number }) {
  const group = useRef<THREE.Group>(null);
  const shown = Math.min(count, MAX_FALLING);

  useFrame(({ clock }) => {
    group.current?.children.forEach((child, index) => {
      const cycle = (clock.elapsedTime * 0.35 + index / shown) % 1;
      child.position.set(((index % 5) - 2) * 0.16, -cycle * 2.4, 0);
      const mesh = child as THREE.Mesh;
      (mesh.material as THREE.MeshBasicMaterial).opacity = 1 - cycle;
    });
  });

  return (
    <group ref={group} position={origin}>
      {Array.from({ length: shown }, (_, index) => (
        <mesh key={index}>
          <sphereGeometry args={[0.07, 8, 8]} />
          <meshBasicMaterial color="#ef4444" transparent />
        </mesh>
      ))}
    </group>
  );
}

function PipelineScene({ statuses, rejected }: {
  statuses: Record<StageId, StageStatus>;
  rejected: number;
}) {
  const positions = useMemo(
    () => STAGE_IDS.map((_, index): [number, number, number] => [(index - (STAGE_IDS.length - 1) / 2) * STAGE_SPACING, 0.5, 0]),
    [],
  );
  return (
    <>
      <FitWidth />
      <ambientLight intensity={0.35} />
      <pointLight position={[0, 6, 4]} intensity={0.8} color="#22d3ee" />
      <directionalLight position={[2, 4, 3]} intensity={0.5} />
      {STAGE_IDS.map((id, index) => (
        <StageNode key={id} position={positions[index]} color={STAGE_COLOR[id]} status={statuses[id]} />
      ))}
      {STAGE_IDS.map((id, index) =>
        index > 0 && statuses[id] === "done" && statuses[STAGE_IDS[index - 1]] === "done" ? (
          <Flow key={id} start={positions[index - 1]} end={positions[index]} color={STAGE_COLOR[id]} />
        ) : null,
      )}
      {rejected > 0 && <RejectedDrops origin={positions[STAGE_IDS.indexOf("validazione")]} count={rejected} />}
    </>
  );
}

function fill(template: string, values: Record<string, string | number>): string {
  return Object.entries(values).reduce((text, [key, value]) => text.replace(`{${key}}`, String(value)), template);
}

export default function FilePipelineAnimation3D({ totals, phase, onClose }: Props) {
  const { t } = useLanguage();
  const s = t.uploadPipeline;
  const statuses = stageStatuses(totals, phase);
  const outcome = uploadOutcome(totals);
  const labels: Record<StageId, string> = {
    fonte: s.fonte, estrazione: s.estrazione, candidato: s.candidato,
    validazione: s.validazione, kae: s.kae, grafo: s.grafo,
  };
  const measured = (value: number | null) => (value === null ? s.notMeasured : value);

  const details: Record<StageId, string> = {
    fonte: fill(s.fonteDetail, { files: totals.files, chunks: totals.chunks, chars: totals.chars.toLocaleString() }),
    estrazione: fill(s.estrazioneDetail, {
      relations: totals.extractedRelations, concepts: totals.extractedConcepts, entities: totals.extractedEntities,
    }),
    candidato: fill(s.candidatoDetail, { submitted: totals.submitted, deduplicated: totals.deduplicated }),
    validazione: fill(s.validazioneDetail, {
      validated: totals.validated, rejected: measured(totals.rejected), conflicting: measured(totals.conflicting),
    }),
    kae: fill(s.kaeDetail, { relations: measured(totals.consolidatedRelations) }),
    grafo: fill(s.grafoDetail, { nodes: measured(totals.kgNodes), edges: measured(totals.kgEdges) }),
  };
  const hints: Partial<Record<StageId, string>> = { validazione: s.validazioneHint, kae: s.kaeHint };

  const banner = phase === "uploading"
    ? { tone: "text-cyan-300", text: s.inFlight }
    : outcome === "learned"
      ? { tone: "text-emerald-300", text: fill(s.learned, { n: relationsLearned(totals) }) }
      : outcome === "no_relations"
        ? { tone: "text-amber-300", text: s.noRelations }
        : outcome === "duplicates_only"
          ? { tone: "text-amber-300", text: s.duplicatesOnly }
          : { tone: "text-red-300", text: s.failed };

  return (
    <div className="rounded-xl overflow-hidden border border-cyan-500/20 bg-gray-950/90" data-testid="upload-pipeline">
      <div className="flex items-center justify-between gap-3 px-3 py-2 border-b border-white/5">
        <span className={`text-xs font-medium ${banner.tone}`} role="status">{banner.text}</span>
        {phase === "finished" && onClose && (
          <button onClick={onClose} className="text-2xs text-gray-500 hover:text-white shrink-0">{s.close}</button>
        )}
      </div>

      <div className="relative h-[160px]">
        <WebGLGuard>
          <Canvas camera={{ position: [0, 0.5, 7.5], fov: 50 }} gl={{ antialias: true, alpha: true }} dpr={[1, 2]}>
            <PipelineScene statuses={statuses} rejected={totals.rejected ?? 0} />
          </Canvas>
        </WebGLGuard>
      </div>

      <ol className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-px bg-white/5">
        {STAGE_IDS.map((id) => (
          <li key={id} data-stage={id} data-status={statuses[id]} className="bg-gray-950 px-3 py-2 min-w-0">
            <div className="flex items-center gap-1.5">
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{
                  backgroundColor: statuses[id] === "failed" ? "#ef4444"
                    : statuses[id] === "empty" ? "#d97706"
                    : statuses[id] === "pending" ? "#374151" : STAGE_COLOR[id],
                }}
              />
              <span className="text-2xs font-semibold text-gray-200">{labels[id]}</span>
            </div>
            {hints[id] && <div className="text-2xs text-gray-500">{hints[id]}</div>}
            <div className="text-2xs text-gray-400 mt-0.5 leading-snug">
              {statuses[id] === "pending" ? s.waiting : statuses[id] === "active" ? s.sending : details[id]}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
