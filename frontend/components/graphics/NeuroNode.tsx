import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { cognitiveActivity } from "../../lib/neuro/activityStream";
import { getModule, type ModuleId } from "../../lib/neuro/modules";

let glowTexture: THREE.CanvasTexture | null = null;

function getGlowTexture(): THREE.CanvasTexture | null {
  if (glowTexture) return glowTexture;
  if (typeof document === "undefined") return null;
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext("2d")!;
  const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.18, "rgba(255,255,255,0.55)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  glowTexture = new THREE.CanvasTexture(canvas);
  return glowTexture;
}

const SINGLETON_TEXTURE = getGlowTexture();

export function GlowSprite({
  position,
  color,
  scale,
}: {
  position: [number, number, number];
  color: string;
  scale: number;
}) {
  const ref = useRef<THREE.Sprite>(null);
  const material = useMemo(
    () =>
      new THREE.SpriteMaterial({
        map: SINGLETON_TEXTURE || undefined,
        color,
        blending: THREE.AdditiveBlending,
        transparent: true,
        depthWrite: false,
        opacity: 0.55,
      }),
    [color],
  );

  useFrame(({ clock }) => {
    if (!ref.current) return;
    const t = clock.getElapsedTime();
    const s = scale * (2.6 + 0.35 * Math.sin(t * 1.6 + position[0]));
    ref.current.scale.set(s, s, 1);
  });

  return <sprite ref={ref} position={position} scale={[scale * 2.6, scale * 2.6, 1]} material={material} />;
}

const tmpFrom = new THREE.Vector3();
const tmpTo = new THREE.Vector3();
const CENTER: [number, number, number] = [0, 0, 0];

/**
 * Imperative, pooled burst layer: reuses a fixed set of meshes so there are no
 * per-frame allocations and the React scene never re-renders on activity.
 * Each recent cognitive event spawns a signal that travels from its module
 * node toward a flow target (or the core) and fades out.
 */
export function NeuroBurstLayer({
  points,
  sink,
  pool = 26,
  radius = 0.11,
}: {
  points: Map<ModuleId, [number, number, number]>;
  sink?: [number, number, number];
  pool?: number;
  radius?: number;
}) {
  const group = useMemo(() => new THREE.Group(), []);
  const meshes = useMemo(() => {
    const list: THREE.Mesh[] = [];
    for (let i = 0; i < pool; i++) {
      const g = new THREE.SphereGeometry(radius, 6, 6);
      const m = new THREE.Mesh(
        g,
        new THREE.MeshBasicMaterial({
          color: "#ffffff",
          transparent: true,
          opacity: 0,
          depthWrite: false,
        }),
      );
      m.visible = false;
      group.add(m);
      list.push(m);
    }
    return list;
  }, [pool, radius, group]);

  const meta = useRef<
    {
      mesh: THREE.Mesh;
      from: [number, number, number];
      to: [number, number, number];
      progress: number;
      speed: number;
      alpha: number;
    }[]
  >([]);
  const lastSeen = useRef(Date.now());

  useFrame((_, delta) => {
    const now = Date.now();
    const bursts = cognitiveActivity.historySince(lastSeen.current);
    lastSeen.current = now;

    for (let i = 0; i < bursts.length; i++) {
      if (meta.current.length >= pool) break;
      if (i > 12) break;
      const b = bursts[i];
      const from = points.get(b.module);
      if (!from) continue;
      let mesh: THREE.Mesh | null = null;
      for (const m of meshes) {
        if (!m.visible) { mesh = m; break; }
      }
      if (!mesh) break;
      mesh.visible = true;
      mesh.position.set(from[0], from[1], from[2]);
      mesh.scale.setScalar(0.8 + b.intensity * 0.8);
      (mesh.material as THREE.MeshBasicMaterial).color.set(getModule(b.module).color);
      (mesh.material as THREE.MeshBasicMaterial).opacity = 0.9;
      const to = b.flowTo ? points.get(b.flowTo) : undefined;
      meta.current.push({
        mesh,
        from,
        to: to || sink || CENTER,
        progress: 0,
        speed: 0.6 + b.intensity * 0.8,
        alpha: 0.9,
      });
    }

    for (const it of meta.current) {
      it.progress = Math.min(1, it.progress + delta * it.speed);
      tmpFrom.fromArray(it.from);
      tmpTo.fromArray(it.to);
      it.mesh.position.lerpVectors(tmpFrom, tmpTo, it.progress);
      const mat = it.mesh.material as THREE.MeshBasicMaterial;
      mat.opacity = it.alpha * (1 - it.progress);
      it.alpha = Math.max(0, it.alpha - delta * 0.5);
      if (it.progress >= 1 || it.alpha <= 0) it.mesh.visible = false;
    }
    meta.current = meta.current.filter((it) => it.mesh.visible);
  });

  return <primitive object={group} />;
}