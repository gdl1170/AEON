import { useState, useEffect, useRef } from "react"
import { api } from "../lib/api"

interface CEIData {
  cei: number
  components: Record<string, number>
}

interface ProgressionData {
  current: {
    composite: number
    knowledge_growth: number
    problem_solving: number
    adaptation_rate: number
    efficiency: number
    strategy_creation: number
  }
  growth_rate: number
}

const COMPONENT_LABELS: Record<string, string> = {
  knowledge: "K",
  reasoning: "R",
  autonomy: "A",
  language: "L",
  identity: "I",
  creativity: "C",
  stability: "S",
}

const COMPONENT_COLORS: Record<string, string> = {
  knowledge: "#3b82f6",
  reasoning: "#22c55e",
  autonomy: "#f59e0b",
  language: "#a855f7",
  identity: "#ec4899",
  creativity: "#06b6d4",
  stability: "#14b8a6",
}

async function fetchConcurrently(signal: AbortSignal): Promise<{ cei: CEIData | null; progression: ProgressionData | null }> {
  const [ceiRes, progRes] = await Promise.all([
    api("/api/v1/evolution/cei", { signal }),
    api("/api/v1/progression/state", { signal }),
  ])
  const [cei, progression] = await Promise.all([
    ceiRes.ok ? ceiRes.json() : null,
    progRes.ok ? progRes.json() : null,
  ])
  return { cei, progression }
}

export default function EvolutionHeaderIndicator() {
  const [cei, setCei] = useState<CEIData | null>(null)
  const [progression, setProgression] = useState<ProgressionData | null>(null)

  const aborterRef = useRef<AbortController | null>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    let active = true

    const tick = async () => {
      aborterRef.current?.abort()
      const aborter = new AbortController()
      aborterRef.current = aborter

      try {
        const data = await fetchConcurrently(aborter.signal)
        if (!active) return
        if (data.cei) setCei(data.cei)
        if (data.progression) setProgression(data.progression)
      } catch {
        if (!active) return
      }

      if (active) {
        timerRef.current = setTimeout(tick, 1000)
      }
    }

    tick()

    return () => {
      active = false
      aborterRef.current?.abort()
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  if (!cei) return null

  const comps = cei.components
  const totalBars = Object.entries(COMPONENT_LABELS).filter(([k]) => k in comps)

  return (
    <div className="flex items-center gap-2 shrink-0">
      <div className="flex items-center gap-1">
        {totalBars.map(([key, label]) => {
          const val = (comps[key] ?? 0) * 100
          return (
            <div
              key={key}
              className="group relative flex flex-col items-center"
            >
              <div className="w-4 h-12 bg-white/5 rounded-sm overflow-hidden relative">
                <div
                  className="absolute bottom-0 w-full transition-all duration-1000 rounded-sm"
                  style={{
                    height: `${Math.min(100, val)}%`,
                    backgroundColor: COMPONENT_COLORS[key] ?? "#6b7280",
                  }}
                />
              </div>
              <span className="text-[7px] text-gray-500 mt-0.5 font-mono">{label}</span>
              <div className="absolute bottom-full mb-1 hidden group-hover:block z-50">
                <div className="glass rounded px-1.5 py-0.5 text-[9px] font-mono text-gray-300 whitespace-nowrap shadow-lg">
                  {key}: {val.toFixed(1)}%
                </div>
              </div>
            </div>
          )
        })}
      </div>

      <div className="flex items-center gap-1.5 pl-2 border-l border-white/10">
        <div className="text-center">
          <div className={`text-xs font-bold font-mono ${(cei.cei ?? 0) >= 0.5 ? "text-green-400" : "text-yellow-400"}`}>
            {((cei.cei ?? 0) * 100).toFixed(1)}%
          </div>
          <div className="text-[7px] text-gray-600 font-mono">CEI</div>
        </div>
        {progression && (
          <div className="text-center ml-1">
            <div className="text-xs font-bold font-mono text-primary">
              {((progression.current.composite ?? 0) * 100).toFixed(1)}%
            </div>
            <div className="text-[7px] text-gray-600 font-mono">PROG</div>
          </div>
        )}
      </div>
    </div>
  )
}
