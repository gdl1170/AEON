import { useEffect, useMemo, useRef, useState } from "react";
import { useNeuralStore } from "../../../stores/neuralStore";
import {
  useReplayStore,
  currentEventAt,
} from "../../../lib/neuro/replayStore";
import {
  COGNITIVE_MODULES,
  getModule,
  type ModuleId,
} from "../../../lib/neuro/modules";
import { buildSeries } from "../../../lib/neuro/series";

const BUCKETS = 120;
const SPEEDS = [0.25, 0.5, 1, 2, 4];

function fmt(ts: number): string {
  const d = new Date(ts);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

export default function CognitiveReplay() {
  const connected = useNeuralStore((s) => s.connected);
  const connect = useNeuralStore((s) => s.connect);
  const disconnect = useNeuralStore((s) => s.disconnect);

  const items = useReplayStore((s) => s.items);
  const recording = useReplayStore((s) => s.recording);
  const playing = useReplayStore((s) => s.playing);
  const speed = useReplayStore((s) => s.speed);
  const t0 = useReplayStore((s) => s.t0);
  const t1 = useReplayStore((s) => s.t1);
  const playhead = useReplayStore((s) => s.playhead);

  const setRecording = useReplayStore((s) => s.setRecording);
  const togglePlay = useReplayStore((s) => s.togglePlay);
  const setSpeed = useReplayStore((s) => s.setSpeed);
  const seek = useReplayStore((s) => s.seek);
  const clear = useReplayStore((s) => s.clear);
  const resetWindow = useReplayStore((s) => s.resetWindow);

  const chartRef = useRef<HTMLDivElement>(null);
  const [scrubbing, setScrubbing] = useState(false);

  useEffect(() => {
    connect();
    useReplayStore.getState().connect();
    return () => {
      useReplayStore.getState().disconnect();
      disconnect();
    };
  }, [connect, disconnect]);

  const series = useMemo(
    () =>
      buildSeries(
        items.map((it) => ({ ts: it.ts, module: it.module, intensity: it.intensity })),
        COGNITIVE_MODULES.map((m) => m.id),
        t0,
        t1,
        BUCKETS,
      ),
    [items, t0, t1],
  );

  const maxBucket = useMemo(() => {
    let mx = 0;
    for (const m in series.data) {
      for (const v of series.data[m as ModuleId]) if (v > mx) mx = v;
    }
    return Math.max(0.01, mx);
  }, [series]);

  const current = useMemo(() => currentEventAt(items, playhead), [items, playhead]);

  const seekFromEvent = (clientX: number) => {
    const el = chartRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const f = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    seek(t0 + f * (t1 - t0));
  };

  const playheadFrac = (playhead - t0) / Math.max(1, t1 - t0);

  return (
    <div className="absolute inset-0 flex flex-col p-4 gap-3 overflow-hidden">
      {/* Transport */}
      <div className="flex flex-wrap items-center gap-2 glass rounded-xl px-3 py-2 border border-white/10">
        <button
          onClick={() => setRecording(!recording)}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-all ${
            recording
              ? "bg-rose-500/20 text-rose-300 border-rose-500/40 animate-pulse"
              : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
          }`}
          title="Record incoming activity"
        >
          <span className={`w-2 h-2 rounded-full ${recording ? "bg-rose-400" : "bg-gray-600"}`} />
          {recording ? "Recording" : "Paused"}
        </button>

        <button
          onClick={togglePlay}
          disabled={!items.length}
          className={`flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
            playing
              ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
              : "bg-primary/20 text-primary border-primary/40 hover:bg-primary/30"
          }`}
        >
          {playing ? "❚❚ Pause" : "▶ Play"}
        </button>

        <div className="flex items-center gap-1">
          {SPEEDS.map((s) => (
            <button
              key={s}
              onClick={() => setSpeed(s)}
              className={`px-2 py-1 rounded text-[11px] font-mono border transition-all ${
                speed === s
                  ? "bg-primary/20 text-primary border-primary/40"
                  : "bg-white/5 text-gray-400 border-white/10 hover:bg-white/10"
              }`}
            >
              {s}×
            </button>
          ))}
        </div>

        <button
          onClick={resetWindow}
          className="px-2.5 py-1.5 rounded-lg text-[11px] bg-white/5 text-gray-300 border border-white/10 hover:bg-white/10"
        >
          ↺ window
        </button>
        <button
          onClick={clear}
          className="px-2.5 py-1.5 rounded-lg text-[11px] bg-white/5 text-gray-400 border border-white/10 hover:bg-white/10"
        >
          clear
        </button>

        <div className="ml-auto flex items-center gap-3 text-xs font-mono">
          <span className={connected ? "text-emerald-400" : "text-rose-400"}>
            {connected ? "● live" : "○ offline"}
          </span>
          <span className="text-gray-500">{items.length} events</span>
          <span className="text-primary">{fmt(playhead)}</span>
        </div>
      </div>

      {/* Timeline */}
      <div
        ref={chartRef}
        className="relative flex-1 min-h-0 glass rounded-xl border border-white/10 overflow-hidden cursor-crosshair touch-none select-none"
        onPointerDown={(e) => { setScrubbing(true); seekFromEvent(e.clientX); }}
        onPointerMove={(e) => { if (scrubbing) seekFromEvent(e.clientX); }}
        onPointerUp={() => setScrubbing(false)}
        onPointerLeave={() => setScrubbing(false)}
      >
        <svg className="absolute inset-0 w-full h-full" preserveAspectRatio="none" viewBox={`0 0 ${BUCKETS} 100`}>
          {/* grid */}
          {[25, 50, 75].map((y) => (
            <line key={y} x1={0} x2={BUCKETS} y1={y} y2={y} stroke="rgba(255,255,255,0.05)" strokeWidth={0.2} />
          ))}
          {/* stacked bars */}
          {Array.from({ length: BUCKETS }, (_, b) => {
            let acc = 100;
            return (
              <g key={b}>
                {COGNITIVE_MODULES.map((m) => {
                  const v = series.data[m.id][b] / maxBucket;
                  if (v <= 0) return null;
                  const y2 = acc;
                  const y1 = acc - v * 92;
                  acc = y1;
                  return (
                    <rect
                      key={m.id}
                      x={b + 0.08}
                      y={y1}
                      width={0.84}
                      height={Math.max(0, y2 - y1)}
                      fill={m.color}
                      opacity={0.75}
                    />
                  );
                })}
              </g>
            );
          })}
          {/* playhead */}
          <line x1={playheadFrac * BUCKETS} x2={playheadFrac * BUCKETS} y1={0} y2={100} stroke="#00d4aa" strokeWidth={0.9} />
          <circle cx={playheadFrac * BUCKETS} cy={8} r={1.4} fill="#00d4aa" />
        </svg>
        <div className="absolute top-2 left-2 text-[10px] text-gray-500 uppercase tracking-wider">Cognitive Replay · {fmt(t0)} → {fmt(t1)}</div>
      </div>

      {/* Now playing */}
      <div className="glass rounded-xl px-4 py-3 border border-white/10 flex flex-wrap items-center gap-4">
        <div className="text-[10px] uppercase tracking-wider text-gray-500 w-16">Now</div>
        {current ? (
          <>
            <div className="flex items-center gap-2">
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: getModule(current.module).color }} />
              <span className="text-sm font-semibold text-onglass">{getModule(current.module).label}</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-gray-500">intensity</span>
              <div className="w-32 h-2 rounded-full bg-white/5 overflow-hidden">
                <div className="h-full rounded-full" style={{ width: `${current.intensity * 100}%`, backgroundColor: getModule(current.module).color }} />
              </div>
              <span className="font-mono text-xs text-gray-400">{(current.intensity * 100).toFixed(0)}%</span>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <span className="text-[10px] text-gray-500">flow</span>
              {current.flowTo ? (
                <>
                  <span style={{ color: getModule(current.module).color }}>{getModule(current.module).label}</span>
                  <span className="text-gray-500">⟶</span>
                  <span style={{ color: getModule(current.flowTo).color }}>{getModule(current.flowTo).label}</span>
                </>
              ) : (
                <span className="text-gray-600">→ core</span>
              )}
            </div>
            <span className="ml-auto font-mono text-[11px] text-gray-500">{fmt(current.ts)}</span>
          </>
        ) : (
          <span className="text-gray-600 text-xs">no events recorded — start a live session, then press Play</span>
        )}
      </div>
    </div>
  );
}