import { useEffect, useState, useCallback, useRef } from "react";
import { api } from "../lib/api";

interface Hypothesis {
  id: string; statement: string; confidence: number; status: string;
  supporting: number; contradicting: number;
  prediction_error: number; alternative_group: string | null;
}

interface Revision {
  type: string; hypothesis_id?: string; concept_id?: string;
  similarity?: number; error?: number; time: number;
}

interface AltGroup {
  group_id: string;
  alternatives: { id: string; statement: string; confidence: number }[];
}

interface RealityState {
  state: {
    total_observations: number; active_hypotheses: number;
    alignment_score: number; world_model_confidence: number;
    epistemic_index: number; concept_revisions: number;
    predictive_errors: number; stability_plasticity: number;
  };
  active_hypotheses: Hypothesis[];
  recent_revisions: Revision[];
  alternative_groups: AltGroup[];
}

function SectionCard({ title, children, className = "" }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={`bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 ${className}`}>
      <h3 className="text-sm font-semibold text-gray-300 mb-3">{title}</h3>
      {children}
    </div>
  );
}

function Badge({ children, className = "text-gray-400 bg-gray-400/10" }: { children: React.ReactNode; className?: string }) {
  return <span className={`text-[9px] px-1.5 py-0.5 rounded ${className}`}>{children}</span>;
}

export default function RealityAlignmentDashboard() {
  const [data, setData] = useState<RealityState | null>(null);
  const [obsInput, setObsInput] = useState("");
  const [hypInput, setHypInput] = useState("");
  const [testHypId, setTestHypId] = useState("");
  const [testPred, setTestPred] = useState("");
  const [testObs, setTestObs] = useState("");
  const [evidHypId, setEvidHypId] = useState("");
  const [evidText, setEvidText] = useState("");
  const [evidSupports, setEvidSupports] = useState(true);
  const [createdId, setCreatedId] = useState("");
  const [testResult, setTestResult] = useState("");
  const [errors, setErrors] = useState(false);
  const prevAlign = useRef<number | undefined>();
  const prevEpi = useRef<number | undefined>();

  const fetchAll = useCallback(async () => {
    try {
      const res = await api("/api/v1/reality/state");
      if (res.ok) {
        const d = await res.json();
        prevAlign.current = data?.state.alignment_score;
        prevEpi.current = data?.state.epistemic_index;
        setData(d);
        setErrors(false);
      } else {
        setErrors(true);
      }
    } catch {
      setErrors(true);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  const recordObservation = async () => {
    if (!obsInput.trim()) return;
    try {
      await api(`/api/v1/reality/observe?source=manual&data=${encodeURIComponent(obsInput)}&confidence=0.5`, { method: "POST" });
      setObsInput("");
      fetchAll();
    } catch {}
  };

  const createHypothesis = async () => {
    if (!hypInput.trim()) return;
    try {
      const res = await api(`/api/v1/hypothesis/create?statement=${encodeURIComponent(hypInput)}`, { method: "POST" });
      if (res.ok) {
        const d = await res.json();
        setCreatedId(d.hypothesis_id ?? "");
        setHypInput("");
        fetchAll();
      }
    } catch {}
  };

  const testHypothesis = async () => {
    if (!testHypId.trim() || !testPred.trim() || !testObs.trim()) return;
    try {
      const res = await api("/api/v1/hypothesis/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          hypothesis_id: testHypId,
          prediction: parseFloat(testPred),
          observation: parseFloat(testObs),
        }),
      });
      if (res.ok) {
        const d = await res.json();
        setTestResult(`Prediction error: ${(d.prediction_error * 100).toFixed(1)}%`);
        fetchAll();
      }
    } catch {}
  };

  const addEvidence = async () => {
    if (!evidHypId.trim() || !evidText.trim()) return;
    try {
      const res = await api(
        `/api/v1/hypothesis/evidence?hypothesis_id=${encodeURIComponent(evidHypId)}&evidence=${encodeURIComponent(evidText)}&supports=${evidSupports}`,
        { method: "POST" }
      );
      if (res.ok) {
        setEvidHypId("");
        setEvidText("");
        fetchAll();
      }
    } catch {}
  };

  const st = data?.state;
  const hypList = data?.active_hypotheses ?? [];
  const revs = data?.recent_revisions ?? [];
  const groups = data?.alternative_groups ?? [];

  const statusColor = (s: string) =>
    s === "active" ? "text-green-400 bg-green-400/10" : "text-gray-500 bg-gray-500/10";

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-teal-500 to-emerald-600 flex items-center justify-center text-sm font-bold">R</div>
          <div>
            <h1 className="text-xl font-bold">Reality Alignment</h1>
            <p className="text-xs text-gray-400">World Model — Grounding — Alignment</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${data ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{data ? `Alignment: ${((st?.alignment_score ?? 0) * 100).toFixed(0)}%` : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      {errors && !data && (
        <div className="text-xs text-red-400 bg-red-400/10 rounded-lg p-3">Failed to load reality state</div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-4 gap-4">
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className={`text-2xl font-bold ${(st?.alignment_score ?? 0) > 0.6 ? "text-green-400" : (st?.alignment_score ?? 0) < 0.3 ? "text-red-400" : "text-primary"}`}>
                {((st?.alignment_score ?? 0) * 100).toFixed(0)}%
              </div>
              <div className="text-[10px] text-gray-500 mt-1">Alignment</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-cyan-400">{((st?.epistemic_index ?? 0) * 100).toFixed(0)}%</div>
              <div className="text-[10px] text-gray-500 mt-1">Epistemic Index</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className={`text-2xl font-bold ${(st?.stability_plasticity ?? 0) > 0.5 ? "text-blue-400" : "text-orange-400"}`}>
                {((st?.stability_plasticity ?? 0) * 100).toFixed(0)}%
              </div>
              <div className="text-[10px] text-gray-500 mt-1">Stability/Plasticity</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-purple-400">{((st?.world_model_confidence ?? 0) * 100).toFixed(0)}%</div>
              <div className="text-[10px] text-gray-500 mt-1">World Model Confidence</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-yellow-400">{st?.active_hypotheses ?? 0}</div>
              <div className="text-[10px] text-gray-500 mt-1">Active Hypotheses</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-white">{st?.total_observations ?? 0}</div>
              <div className="text-[10px] text-gray-500 mt-1">Total Observations</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-red-400">{(st?.predictive_errors ?? 0).toFixed(2)}</div>
              <div className="text-[10px] text-gray-500 mt-1">Predictive Errors</div>
            </div>
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 text-center">
              <div className="text-2xl font-bold text-white">{st?.concept_revisions ?? 0}</div>
              <div className="text-[10px] text-gray-500 mt-1">Concept Revisions</div>
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <SectionCard title="Record Observation">
              <div className="flex gap-2">
                <input className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-xs"
                  placeholder="What did you observe?" value={obsInput}
                  onChange={e => setObsInput(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && recordObservation()} />
                <button onClick={recordObservation}
                  className="px-3 py-2 rounded-lg bg-primary/20 text-primary text-xs border border-primary/30 hover:bg-primary/30">
                  Record
                </button>
              </div>
            </SectionCard>

            <SectionCard title="Create Hypothesis">
              <div className="flex gap-2">
                <input className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-xs"
                  placeholder="Hypothesis statement..." value={hypInput}
                  onChange={e => setHypInput(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && createHypothesis()} />
                <button onClick={createHypothesis}
                  className="px-3 py-2 rounded-lg bg-purple-500/20 text-purple-300 text-xs border border-purple-500/30 hover:bg-purple-500/30">
                  Create
                </button>
              </div>
              {createdId && <div className="mt-1 text-[10px] text-purple-400">Created: {createdId}</div>}
            </SectionCard>

            <SectionCard title="Test Hypothesis">
              <div className="flex gap-1 mb-1">
                <input className="flex-1 px-2 py-1 rounded bg-white/5 border border-white/10 text-white text-[10px]"
                  placeholder="Hypothesis ID" value={testHypId}
                  onChange={e => setTestHypId(e.target.value)} />
              </div>
              <div className="flex gap-1 mb-1">
                <input className="w-16 px-2 py-1 rounded bg-white/5 border border-white/10 text-white text-[10px]"
                  placeholder="Pred" value={testPred} onChange={e => setTestPred(e.target.value)} />
                <input className="w-16 px-2 py-1 rounded bg-white/5 border border-white/10 text-white text-[10px]"
                  placeholder="Obs" value={testObs} onChange={e => setTestObs(e.target.value)} />
                <button onClick={testHypothesis}
                  className="px-2 py-1 rounded bg-cyan-500/20 text-cyan-300 text-[10px] border border-cyan-500/30">
                  Test
                </button>
              </div>
              {testResult && <div className="text-[10px] text-cyan-400">{testResult}</div>}
            </SectionCard>

            <SectionCard title="Add Evidence">
              <div className="flex gap-1 mb-1">
                <input className="flex-1 px-2 py-1 rounded bg-white/5 border border-white/10 text-white text-[10px]"
                  placeholder="Hypothesis ID" value={evidHypId}
                  onChange={e => setEvidHypId(e.target.value)} />
              </div>
              <div className="flex gap-1">
                <input className="flex-1 px-2 py-1 rounded bg-white/5 border border-white/10 text-white text-[10px]"
                  placeholder="Evidence text" value={evidText}
                  onChange={e => setEvidText(e.target.value)} />
                <button onClick={() => setEvidSupports(!evidSupports)}
                  className={`px-1.5 py-1 rounded text-[10px] ${evidSupports ? "bg-green-500/20 text-green-300" : "bg-red-500/20 text-red-300"}`}>
                  {evidSupports ? "+" : "-"}
                </button>
                <button onClick={addEvidence}
                  className="px-2 py-1 rounded bg-green-500/20 text-green-300 text-[10px] border border-green-500/30">
                  Add
                </button>
              </div>
            </SectionCard>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <SectionCard title={`Active Hypotheses (${hypList.length})`}>
              {hypList.length === 0
                ? <div className="text-xs text-gray-500">No hypotheses yet</div>
                : <div className="space-y-1 max-h-72 overflow-auto">
                  {hypList.map(h => (
                    <div key={h.id} className="bg-white/5 rounded-lg p-2">
                      <div className="flex justify-between items-start">
                        <span className="text-xs text-white flex-1 mr-2">{h.statement}</span>
                        <div className="flex gap-1 shrink-0">
                          <Badge className={statusColor(h.status)}>{h.status}</Badge>
                          <span className="text-[9px] text-gray-500">{(h.confidence * 100).toFixed(0)}%</span>
                        </div>
                      </div>
                      <div className="flex gap-2 text-[9px] text-gray-500 mt-1">
                        <span className="text-green-400">+{h.supporting}</span>
                        <span className="text-red-400">-{h.contradicting}</span>
                        {h.prediction_error > 0 && <span className="text-red-400">err:{(h.prediction_error * 100).toFixed(0)}%</span>}
                        <span className="text-gray-600">{h.id.substring(0, 8)}</span>
                        {h.alternative_group && <Badge className="text-purple-400 bg-purple-400/10">alt:{h.alternative_group.substring(0, 8)}</Badge>}
                      </div>
                    </div>
                  ))}
                </div>}
            </SectionCard>

            <SectionCard title={`Alternative Groups (${groups.length})`}>
              {groups.length === 0
                ? <div className="text-xs text-gray-500">No alternative groups</div>
                : <div className="space-y-2 max-h-72 overflow-auto">
                  {groups.map(g => (
                    <div key={g.group_id} className="bg-white/5 rounded-lg p-2">
                      <div className="text-[10px] text-primary font-medium mb-1">Group: {g.group_id.substring(0, 12)}</div>
                      {g.alternatives.map(a => (
                        <div key={a.id} className="flex justify-between text-[10px] ml-2 py-0.5 border-b border-white/5 last:border-0">
                          <span className="text-gray-300 truncate mr-2">{a.statement}</span>
                          <span className={`shrink-0 ${a.confidence > 0.5 ? "text-green-400" : "text-yellow-400"}`}>
                            {(a.confidence * 100).toFixed(0)}%
                          </span>
                        </div>
                      ))}
                    </div>
                  ))}
                </div>}
            </SectionCard>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <SectionCard title={`Recent Concept Revisions (${revs.length})`}>
              {revs.length === 0
                ? <div className="text-xs text-gray-500">No revisions yet</div>
                : <div className="space-y-1 max-h-40 overflow-auto">
                  {revs.map((r, i) => (
                    <div key={i} className="bg-yellow-500/10 rounded-lg p-2 text-[10px]">
                      <div className="flex items-center gap-2">
                        <Badge className="text-yellow-300 bg-yellow-500/20">{r.type}</Badge>
                        {r.concept_id && <span className="text-gray-400">{r.concept_id}</span>}
                        <span className="text-gray-600 ml-auto">{new Date(r.time * 1000).toLocaleTimeString()}</span>
                      </div>
                      {r.error !== undefined && <div className="text-[9px] text-red-400 mt-0.5">error: {(r.error * 100).toFixed(1)}%</div>}
                      {r.similarity !== undefined && <div className="text-[9px] text-blue-400 mt-0.5">similarity: {(r.similarity * 100).toFixed(1)}%</div>}
                    </div>
                  ))}
                </div>}
            </SectionCard>

            <SectionCard title="Knowledge Confidence">
              <div className="text-xs space-y-2">
                <div className="flex justify-between">
                  <span className="text-gray-400">World Model Confidence</span>
                  <span className="text-purple-400">{(st?.world_model_confidence ?? 0) * 100}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">Alignment Score</span>
                  <span className="text-green-400">{(st?.alignment_score ?? 0) * 100}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">Predictive Errors</span>
                  <span className="text-red-400">{(st?.predictive_errors ?? 0).toFixed(3)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-400">Total Observations</span>
                  <span className="text-white">{st?.total_observations ?? 0}</span>
                </div>
                <div className="mt-3 pt-2 border-t border-white/5">
                  <div className="text-gray-400 mb-1">Stability vs Plasticity</div>
                  <div className="w-full h-2 bg-white/10 rounded-full overflow-hidden relative">
                    <div className="h-full bg-blue-500 rounded-full transition-all"
                      style={{ width: `${((st?.stability_plasticity ?? 0.5)) * 100}%` }} />
                  </div>
                  <div className="flex justify-between text-[9px] text-gray-500 mt-0.5">
                    <span>Plastic</span>
                    <span>{(st?.stability_plasticity ?? 0).toFixed(2)}</span>
                    <span>Stable</span>
                  </div>
                </div>
              </div>
            </SectionCard>
          </div>
        </>
      )}
    </div>
  );
}
