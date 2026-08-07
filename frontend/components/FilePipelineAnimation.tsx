import { useState, useEffect, useRef } from "react";

interface Props {
  active: boolean;
  duration: number;
  onComplete?: () => void;
}

const STAGES = [
  { id: "upload", label: "UPLOAD", icon: "\u2191", desc: "Acquisizione file" },
  { id: "parse", label: "PARSE", icon: "\u2699", desc: "Estrazione testo" },
  { id: "chunk", label: "CHUNK", icon: "\u2702", desc: "Segmentazione 2KB" },
  { id: "embed", label: "EMBED", icon: "\u25C9", desc: "Vettorizzazione 384d" },
  { id: "store", label: "STORE", icon: "\u26AC", desc: "KnowledgeItem" },
  { id: "learn", label: "LEARN", icon: "\u25B3", desc: "Neuroplasticit\u00E0" },
];

function DataParticle({ progress }: { progress: number }) {
  const x = 8 + progress * 84;
  return (
    <div
      className="absolute top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full pointer-events-none"
      style={{
        left: `${x}%`,
        background: "#22d3ee",
        boxShadow: "0 0 6px #22d3ee, 0 0 12px #22d3ee",
        transition: "left 0.1s linear",
      }}
    />
  );
}

export default function FilePipelineAnimation({ active, duration, onComplete }: Props) {
  const [stage, setStage] = useState(-1);
  const [particleProgress, setParticleProgress] = useState(0);
  const startRef = useRef(0);
  const rafRef = useRef(0);

  useEffect(() => {
    if (!active) {
      setStage(-1);
      setParticleProgress(0);
      return;
    }

    setStage(0);
    startRef.current = Date.now();

    const stageDuration = duration / STAGES.length;
    const timers: ReturnType<typeof setTimeout>[] = [];

    for (let i = 1; i <= STAGES.length; i++) {
      timers.push(
        setTimeout(() => {
          setStage(i);
          if (i === STAGES.length) {
            onComplete?.();
          }
        }, stageDuration * i)
      );
    }

    let running = true;
    const animate = () => {
      if (!running) return;
      const elapsed = Date.now() - startRef.current;
      const pct = Math.min(elapsed / duration, 1);
      setParticleProgress(pct);
      rafRef.current = requestAnimationFrame(animate);
    };
    rafRef.current = requestAnimationFrame(animate);

    return () => {
      running = false;
      cancelAnimationFrame(rafRef.current);
      timers.forEach(clearTimeout);
    };
  }, [active, duration, onComplete]);

  if (stage === -1) return null;

  const isDone = stage >= STAGES.length;

  return (
    <div className="relative overflow-hidden rounded-xl border border-cyan-500/20 bg-gray-950/80 backdrop-blur-md">
      <div className="absolute inset-0 pointer-events-none"
        style={{
          background: `
            radial-gradient(ellipse at 50% 0%, rgba(34,211,238,0.06) 0%, transparent 60%),
            repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(34,211,238,0.015) 2px, rgba(34,211,238,0.015) 4px)
          `,
        }}
      />

      <div className="absolute inset-0 pointer-events-none" style={{
        background: isDone
          ? "radial-gradient(ellipse at 50% 100%, rgba(34,211,238,0.08) 0%, transparent 50%)"
          : "radial-gradient(ellipse at 50% 50%, rgba(34,211,238,0.04) 0%, transparent 60%)",
        transition: "background 0.5s",
      }} />

      <div className="relative px-4 pt-3 pb-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse shadow-lg shadow-cyan-400/50" />
            <h3 className="text-[10px] font-semibold text-cyan-300 tracking-[0.2em]">
              SYNAPSE FLOW
            </h3>
          </div>
          <span className="text-[10px] font-mono text-cyan-500/60">
            {isDone ? "COMPLETE" : `${stage}/${STAGES.length}`}
          </span>
        </div>

        <div className="relative flex items-start gap-0">
          <svg className="absolute top-[18px] left-[4%] right-[4%] h-[2px] pointer-events-none" style={{ width: "92%" }}>
            <line x1="0" y1="1" x2="100%" y2="1" stroke="rgba(34,211,238,0.12)" strokeWidth="2" strokeDasharray="4 4" />
          </svg>

          <DataParticle progress={particleProgress} />

          {STAGES.map((s, i) => {
            const active = i === stage && !isDone;
            const done = i < stage || isDone;
            const pending = i > stage && !isDone;

            return (
              <div
                key={s.id}
                className="flex-1 flex flex-col items-center min-w-0 transition-all duration-500"
              >
                <div
                  className={`relative w-8 h-8 rounded-full flex items-center justify-center text-xs font-mono transition-all duration-500 ${
                    done
                      ? "bg-cyan-500/90 text-black shadow-lg shadow-cyan-500/30"
                      : active
                      ? "bg-gray-900 text-cyan-300 border-2 border-cyan-400 shadow-[0_0_12px_rgba(34,211,238,0.3)] animate-pulse"
                      : "bg-gray-900/50 text-gray-600 border border-white/5"
                  }`}
                >
                  {done ? "\u2713" : s.icon}
                </div>

                <span
                  className={`mt-1.5 text-[9px] font-mono font-semibold tracking-wider transition-all duration-300 ${
                    done
                      ? "text-cyan-300"
                      : active
                      ? "text-cyan-200"
                      : "text-gray-600"
                  }`}
                >
                  {s.label}
                </span>

                <span
                  className={`text-[8px] font-mono transition-all duration-300 ${
                    active ? "text-cyan-400/70" : "text-transparent"
                  }`}
                >
                  {active ? s.desc : "\u00A0"}
                </span>
              </div>
            );
          })}
        </div>

        {!isDone && (
          <div className="mt-3 h-[1px] w-full overflow-hidden rounded-full bg-gray-800">
            <div
              className="h-full rounded-full transition-all duration-200"
              style={{
                width: `${(particleProgress * 100).toFixed(1)}%`,
                background: "linear-gradient(90deg, #22d3ee, #a78bfa, #22d3ee)",
                backgroundSize: "200% 100%",
                animation: "gradientShift 1s linear infinite",
                boxShadow: "0 0 6px rgba(34,211,238,0.4)",
              }}
            />
          </div>
        )}
      </div>

      <style>{`
        @keyframes gradientShift {
          0% { background-position: 0% 50%; }
          100% { background-position: 200% 50%; }
        }
      `}</style>
    </div>
  );
}
