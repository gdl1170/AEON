import React, { useEffect, useState, useCallback } from 'react';
import { authedFetch } from "../../lib/api";
import { useLiveRefresh } from "../../lib/polling";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || '';

interface SelfAwarenessReport {
  identity_stability: number;
  self_knowledge: number;
  known_limitations: number;
  learning_events: number;
  growth_rate: number;
  confidence_calibration: number | null;
  total_identity_events: number;
  conflicts_detected: number;
  improvements_applied: number;
}

interface KnowledgeRow {
  capability: string;
  knowledge: string;
  understanding: string;
  confidence: number;
}

interface IdentityEvent {
  event_id: string;
  time: number;
  trigger: string;
  reason: string;
  event_type: string;
  narrative: string;
  impact: Record<string, number>;
}

interface IdentityState {
  identity_id: string;
  age_seconds: number;
  current_snapshot: any;
  snapshot_count: number;
  event_count: number;
  evaluation_count: number;
  conflict_count: number;
  autobiography_entries: number;
  self_awareness_report: SelfAwarenessReport;
  knowledge_matrix: KnowledgeRow[];
}

const IdentityDashboard: React.FC = () => {
  const [state, setState] = useState<IdentityState | null>(null);
  const [report, setReport] = useState<SelfAwarenessReport | null>(null);
  const [events, setEvents] = useState<IdentityEvent[]>([]);
  const [activeTab, setActiveTab] = useState<'overview' | 'matrix' | 'events' | 'biography' | 'report'>('overview');
  const [loading, setLoading] = useState(false);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    try {
      const [stateRes, reportRes, eventsRes] = await Promise.all([
        authedFetch(`${API_BASE}/api/v1/identity/state`),
        authedFetch(`${API_BASE}/api/v1/identity/report`),
        authedFetch(`${API_BASE}/api/v1/identity/events?limit=30`),
      ]);
      if (stateRes.ok) setState(await stateRes.json());
      if (reportRes.ok) {
        const r = await reportRes.json();
        setReport(r.report);
      }
      if (eventsRes.ok) {
        const e = await eventsRes.json();
        setEvents(e.events || []);
      }
    } catch {
      // ignore
    }
    setLoading(false);
  }, []);

  useLiveRefresh(fetchAll, 5000);

  const formatTime = (ts: number) => new Date(ts * 1000).toLocaleString();

  const tabs = [
    { id: 'overview' as const, label: 'Overview' },
    { id: 'matrix' as const, label: 'Self Knowledge' },
    { id: 'events' as const, label: 'Events' },
    { id: 'biography' as const, label: 'Biography' },
    { id: 'report' as const, label: 'Report' },
  ];

  return (
    <div className="p-4 sm:p-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-sm font-bold">I</div>
          <div>
            <h1 className="text-xl font-bold">AEON Identity Evolution Engine</h1>
            <p className="text-xs text-gray-400">Self Model &bull; Identity State &bull; Cognitive Autobiography</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${state ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{state ? `ID: ${state.identity_id}` : 'Disconnected'}</span>
        {loading && <span className="text-gray-500 ml-2">updating...</span>}
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="flex gap-1 mb-6 overflow-x-auto pb-2">
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => setActiveTab(tab.id)}
            className={`tab-pill ${
              activeTab === tab.id ? "is-active" : ""
            }`}>
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'overview' && (
        <div className="space-y-6">
          {report && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <MetricCard label="Identity Stability" value={`${(report.identity_stability * 100).toFixed(0)}%`} color="text-emerald-400" />
              <MetricCard label="Self Knowledge" value={`${(report.self_knowledge * 100).toFixed(0)}%`} color="text-blue-400" />
              <MetricCard label="Growth Rate" value={`${(report.growth_rate * 100).toFixed(1)}%`} color="text-cyan-400" />
              <MetricCard label="Confidence Calibration" value={report.confidence_calibration == null ? "—" : `${(report.confidence_calibration * 100).toFixed(0)}%`} color="text-violet-400" />
              <MetricCard label="Known Limitations" value={String(report.known_limitations)} color="text-amber-400" />
              <MetricCard label="Learning Events" value={String(report.learning_events)} color="text-green-400" />
              <MetricCard label="Identity Events" value={String(report.total_identity_events)} color="text-pink-400" />
              <MetricCard label="Improvements" value={String(report.improvements_applied)} color="text-indigo-400" />
            </div>
          )}
          {state && (
            <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
              <h3 className="text-sm font-semibold text-gray-300 mb-2">Identity Stats</h3>
              <div className="grid grid-cols-3 gap-3 text-xs">
                <div><span className="text-gray-500">Snapshots:</span> <span className="text-gray-200">{state.snapshot_count}</span></div>
                <div><span className="text-gray-500">Events:</span> <span className="text-gray-200">{state.event_count}</span></div>
                <div><span className="text-gray-500">Evaluations:</span> <span className="text-gray-200">{state.evaluation_count}</span></div>
                <div><span className="text-gray-500">Conflicts:</span> <span className="text-gray-200">{state.conflict_count}</span></div>
                <div><span className="text-gray-500">Bio Entries:</span> <span className="text-gray-200">{state.autobiography_entries}</span></div>
                <div><span className="text-gray-500">Age:</span> <span className="text-gray-200">{(state.age_seconds / 3600).toFixed(1)}h</span></div>
              </div>
            </div>
          )}
          {events.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold text-gray-300 mb-2">Recent Identity Events</h3>
              <div className="space-y-2">
                {events.slice(0, 5).map(e => (
                  <div key={e.event_id} className="bg-gray-800/30 rounded p-3 border border-gray-700/30">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="text-violet-400 font-mono">{e.event_type.replace(/_/g, ' ')}</span>
                      <span className="text-gray-500">{formatTime(e.time)}</span>
                    </div>
                    <p className="text-sm text-gray-300 mt-1">{e.narrative || e.reason}</p>
                    {e.impact && Object.keys(e.impact).length > 0 && (
                      <div className="flex gap-2 mt-1 text-xs text-gray-500">
                        {Object.entries(e.impact).map(([k, v]) => (
                          <span key={k} className={v >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{k}: {v >= 0 ? '+' : ''}{v.toFixed(2)}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'matrix' && state && (
        <div className="bg-gray-800/40 rounded-lg border border-gray-700/50 overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-800/80 text-gray-400 text-xs uppercase">
                <th className="text-left p-3">Capability</th>
                <th className="text-left p-3">Knowledge</th>
                <th className="text-left p-3">Understanding</th>
                <th className="text-left p-3">Confidence</th>
              </tr>
            </thead>
            <tbody>
              {state.knowledge_matrix.map((row, i) => (
                <tr key={i} className="border-t border-gray-700/30 hover:bg-gray-700/20">
                  <td className="p-3 text-gray-200 capitalize">{row.capability.replace(/_/g, ' ')}</td>
                  <td className="p-3">
                    <span className={`px-2 py-0.5 rounded text-xs ${
                      row.knowledge === 'high' ? 'bg-emerald-900/50 text-emerald-300' :
                      row.knowledge === 'medium' ? 'bg-amber-900/50 text-amber-300' :
                      'bg-rose-900/50 text-rose-300'
                    }`}>{row.knowledge}</span>
                  </td>
                  <td className="p-3">
                    <span className={`px-2 py-0.5 rounded text-xs ${
                      row.understanding === 'high' ? 'bg-emerald-900/50 text-emerald-300' :
                      row.understanding === 'medium' ? 'bg-amber-900/50 text-amber-300' :
                      'bg-rose-900/50 text-rose-300'
                    }`}>{row.understanding}</span>
                  </td>
                  <td className="p-3">
                    <div className="flex items-center gap-2">
                      <div className="w-24 h-2 bg-gray-700 rounded-full overflow-hidden">
                        <div className="h-full bg-gradient-to-r from-violet-500 to-purple-500 rounded-full" style={{width: `${row.confidence * 100}%`}} />
                      </div>
                      <span className="text-xs text-gray-400">{(row.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === 'events' && (
        <div className="space-y-2">
          {events.length === 0 && <p className="text-gray-500 text-sm">No events recorded yet.</p>}
          {events.map(e => (
            <div key={e.event_id} className="bg-gray-800/30 rounded p-3 border border-gray-700/30">
              <div className="flex items-center gap-2 text-xs mb-1">
                <span className={`px-2 py-0.5 rounded font-mono ${
                  e.event_type.includes('created') ? 'bg-emerald-900/50 text-emerald-300' :
                  e.event_type.includes('conflict') ? 'bg-rose-900/50 text-rose-300' :
                  e.event_type.includes('improvement') ? 'bg-blue-900/50 text-blue-300' :
                  e.event_type.includes('evaluation') ? 'bg-amber-900/50 text-amber-300' :
                  'bg-gray-700/50 text-gray-400'
                }`}>{e.event_type.replace(/_/g, ' ')}</span>
                <span className="text-gray-500">{formatTime(e.time)}</span>
              </div>
              <p className="text-sm text-gray-300">{e.narrative || e.reason}</p>
              <p className="text-xs text-gray-500 mt-0.5">Trigger: {e.trigger}</p>
            </div>
          ))}
        </div>
      )}

      {activeTab === 'biography' && (
        <BiographyView apiBase={API_BASE} />
      )}

      {activeTab === 'report' && report && (
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Self Awareness Report</h3>
          <pre className="text-xs text-gray-400 font-mono whitespace-pre-wrap">
{JSON.stringify(report, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};

const MetricCard: React.FC<{ label: string; value: string; color: string }> = ({ label, value, color }) => (
  <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
    <p className="text-xs text-gray-500 mb-1">{label}</p>
    <p className={`text-2xl font-bold ${color}`}>{value}</p>
  </div>
);

const BiographyView: React.FC<{ apiBase: string }> = ({ apiBase }) => {
  const [entries, setEntries] = useState<any[]>([]);

  useEffect(() => {
    authedFetch(`${apiBase}/api/v1/identity/autobiography?max_entries=30`)
      .then(r => r.json())
      .then(d => setEntries(d.entries || []))
      .catch(() => {});
  }, [apiBase]);

  if (entries.length === 0) return <p className="text-gray-500 text-sm">No biography entries yet.</p>;

  return (
    <div className="relative">
      <div className="absolute left-4 top-0 bottom-0 w-px bg-gray-700/50" />
      <div className="space-y-4">
        {entries.map(e => (
          <div key={e.event_id} className="relative pl-10">
            <div className={`absolute left-2.5 w-3 h-3 rounded-full border-2 ${
              e.significance > 0.6 ? 'bg-violet-500 border-violet-400' :
              e.significance > 0.3 ? 'bg-blue-500 border-blue-400' :
              'bg-gray-600 border-gray-500'
            }`} style={{ top: '4px' }} />
            <div className="bg-gray-800/30 rounded p-3 border border-gray-700/30">
              <div className="flex items-center gap-2 text-xs mb-1">
                <span className="font-semibold text-gray-200">{e.title}</span>
                <span className="text-gray-500">{new Date(e.timestamp * 1000).toLocaleString()}</span>
                <span className={`ml-auto text-xs ${e.significance > 0.5 ? 'text-violet-400' : 'text-gray-500'}`}>
                  sig: {e.significance.toFixed(2)}
                </span>
              </div>
              <p className="text-sm text-gray-400">{e.description}</p>
              {e.effect && <p className="text-xs text-gray-500 mt-1">{e.effect}</p>}
              {e.change_description && <p className="text-xs text-emerald-400 mt-1">{e.change_description}</p>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default IdentityDashboard;
