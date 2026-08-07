import React, { useEffect, useState, useCallback } from 'react';
import { api } from '../../lib/api';

interface LineageNode {
  snapshot_id: string;
  name: string;
  snap_type: string;
  parent: string | null;
  children: string[];
  creation_reason: string;
  knowledge_growth: number;
  understanding_growth: number;
  experience_count: number;
  avg_understanding: number;
  timestamp: number;
  fitness: number;
}

interface TimelineEntry {
  snapshot_id: string;
  name: string;
  snap_type: string;
  version: string;
  creation_date: number;
  birth_reason: string;
  knowledge_growth: number;
  understanding_growth: number;
  fitness: number;
  experience_count: number;
  parent: string | null;
  children: string[];
}

interface SnapshotDetail {
  snapshot_id: string;
  name: string;
  snap_type: string;
  version: string;
  creation_date: number;
  lineage_id: string;
  description: string;
  knowledge_state: Record<string, any>;
  belief_state: Record<string, any>;
  understanding_state: Record<string, any>;
  identity_state: Record<string, any>;
  world_model: Record<string, any>;
  cognitive_fitness: Record<string, number>;
  genome: string[];
  metadata: Record<string, any>;
}

const typeColor = (t: string) => {
  const map: Record<string, string> = {
    empty: 'bg-gray-700 text-gray-300',
    foundation: 'bg-blue-900/50 text-blue-300',
    scholar: 'bg-violet-900/50 text-violet-300',
    domain_expert: 'bg-amber-900/50 text-amber-300',
    enterprise: 'bg-emerald-900/50 text-emerald-300',
    personal: 'bg-cyan-900/50 text-cyan-300',
  };
  return map[t] || 'bg-gray-700 text-gray-400';
};

const LineageExplorer: React.FC = () => {
  const [nodes, setNodes] = useState<LineageNode[]>([]);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [lineageId, setLineageId] = useState('');
  const [selectedNode, setSelectedNode] = useState<LineageNode | null>(null);
  const [snapshotDetail, setSnapshotDetail] = useState<SnapshotDetail | null>(null);
  const [viewMode, setViewMode] = useState<'tree' | 'timeline'>('timeline');
  const [detailLoading, setDetailLoading] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const [treeRes, tlRes] = await Promise.all([
        api('/api/v1/lineage/tree'),
        api('/api/v1/lineage/timeline'),
      ]);
      if (treeRes.ok) {
        const tree = await treeRes.json();
        setNodes(tree.nodes || []);
        setLineageId(tree.lineage_id || '');
      }
      if (tlRes.ok) {
        const tl = await tlRes.json();
        setTimeline(tl.timeline || []);
      }
    } catch {}
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  const handleSelectNode = useCallback(async (node: LineageNode) => {
    setSelectedNode(node);
    setSnapshotDetail(null);
    setDetailLoading(true);
    try {
      const res = await api(`/api/v1/lineage/snapshots/${node.snapshot_id}`);
      if (res.ok) setSnapshotDetail(await res.json());
    } catch {} finally {
      setDetailLoading(false);
    }
  }, []);

  const buildTree = (parentId: string | null, depth: number = 0): React.ReactNode => {
    const children = nodes.filter(n => n.parent === parentId);
    if (children.length === 0) return null;
    return (
      <ul className={`space-y-2 ${depth > 0 ? 'ml-6 border-l border-white/10 pl-4' : ''}`}>
        {children.map(n => (
          <li key={n.snapshot_id}>
            <div
              onClick={() => handleSelectNode(n)}
              className={`flex items-center gap-2 p-2 rounded-lg cursor-pointer text-xs transition-colors ${
                selectedNode?.snapshot_id === n.snapshot_id
                  ? 'bg-primary/20 border border-primary/30'
                  : 'hover:bg-white/5 border border-transparent'
              }`}>
              <div className={`w-2 h-2 rounded-full ${n.fitness > 0.6 ? 'bg-green-400' : n.fitness > 0.3 ? 'bg-amber-400' : 'bg-red-400'}`} />
              <span className={`px-1.5 py-0.5 rounded text-[10px] ${typeColor(n.snap_type)}`}>{n.snap_type}</span>
              <span className="text-gray-200 font-medium">{n.name}</span>
              <span className="text-gray-500 ml-auto">{new Date(n.timestamp * 1000).toLocaleDateString()}</span>
              <span className="text-amber-400 font-mono">{(n.fitness * 100).toFixed(0)}%</span>
            </div>
            {buildTree(n.snapshot_id, depth + 1)}
          </li>
        ))}
      </ul>
    );
  };

  const entries = Object.entries(snapshotDetail?.knowledge_state || {});
  const beliefCount = Object.keys(snapshotDetail?.belief_state || {}).length;
  const understandingLevel = snapshotDetail?.understanding_state?.level ?? 0;
  const fitness = snapshotDetail?.cognitive_fitness;
  const genome = snapshotDetail?.genome || [];
  const worldModelKeys = Object.keys(snapshotDetail?.world_model || {});

  return (
    <div className="space-y-4 max-w-5xl mx-auto">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-white">Cognitive Lineage</h2>
          {lineageId && <p className="text-xs text-gray-500 font-mono">Lineage: {lineageId}</p>}
        </div>
        <div className="flex gap-1">
          <button onClick={() => setViewMode('timeline')}
            className={`px-3 py-1.5 rounded-lg text-xs transition-colors ${
              viewMode === 'timeline' ? 'bg-primary/20 text-primary border border-primary/30' : 'text-gray-400 border border-transparent hover:border-white/10'
            }`}>
            Timeline
          </button>
          <button onClick={() => setViewMode('tree')}
            className={`px-3 py-1.5 rounded-lg text-xs transition-colors ${
              viewMode === 'tree' ? 'bg-primary/20 text-primary border border-primary/30' : 'text-gray-400 border border-transparent hover:border-white/10'
            }`}>
            Tree
          </button>
          <button onClick={fetchData}
            className="px-3 py-1.5 rounded-lg text-xs text-gray-400 border border-transparent hover:border-white/10 transition-colors">
            Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 glass rounded-xl p-4 border border-white/5 max-h-[500px] overflow-y-auto">
          {viewMode === 'timeline' ? (
            <div className="space-y-0">
              {timeline.length === 0 ? (
                <p className="text-sm text-gray-500 text-center py-8">No timeline data. Perform Cognitive Birth first.</p>
              ) : (
                timeline.map((entry, i) => (
                  <div key={entry.snapshot_id}
                    onClick={() => handleSelectNode({
                      snapshot_id: entry.snapshot_id, name: entry.name, snap_type: entry.snap_type,
                      parent: entry.parent, children: entry.children, creation_reason: entry.birth_reason,
                      knowledge_growth: entry.knowledge_growth, understanding_growth: entry.understanding_growth,
                      experience_count: entry.experience_count, avg_understanding: 0,
                      timestamp: entry.creation_date, fitness: entry.fitness,
                    })}
                    className={`flex items-start gap-3 pb-3 relative cursor-pointer ${
                      selectedNode?.snapshot_id === entry.snapshot_id ? 'bg-primary/10 rounded-lg p-2 -m-2' : ''
                    }`}>
                    {i < timeline.length - 1 && (
                      <div className="absolute left-[11px] top-5 bottom-0 w-0.5 bg-white/10" />
                    )}
                    <div className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5 ${
                      i === 0 ? 'bg-emerald-600 text-white' : 'glass border border-white/10 text-gray-400'
                    }`}>{i + 1}</div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-gray-200 truncate">{entry.name}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[10px] ${typeColor(entry.snap_type)}`}>{entry.snap_type}</span>
                      </div>
                      <div className="flex gap-3 text-xs text-gray-500 mt-0.5">
                        <span>v{entry.version}</span>
                        <span>{new Date(entry.creation_date * 1000).toLocaleString()}</span>
                        <span className="text-amber-400">{(entry.fitness * 100).toFixed(0)}% fit</span>
                      </div>
                      {entry.children.length > 0 && (
                        <div className="text-xs text-gray-600 mt-0.5">Branches: {entry.children.length}</div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          ) : (
            timeline.length === 0 ? (
              <p className="text-sm text-gray-500 text-center py-8">No lineage data.</p>
            ) : (
              buildTree(null)
            )
          )}
        </div>

        <div className="glass rounded-xl p-4 border border-white/5">
          <h3 className="text-sm font-semibold text-white mb-3">Node Details</h3>
          {selectedNode ? (
            <div className="space-y-3 text-xs">
              <div><span className="text-gray-500">ID:</span> <span className="text-gray-300 font-mono">{selectedNode.snapshot_id}</span></div>
              <div><span className="text-gray-500">Name:</span> <span className="text-gray-200">{selectedNode.name}</span></div>
              <div><span className="text-gray-500">Type:</span> <span className={`px-1.5 py-0.5 rounded ml-1 ${typeColor(selectedNode.snap_type)}`}>{selectedNode.snap_type}</span></div>
              <div><span className="text-gray-500">Created:</span> <span className="text-gray-300">{new Date(selectedNode.timestamp * 1000).toLocaleString()}</span></div>
              <div><span className="text-gray-500">Reason:</span> <span className="text-gray-300">{selectedNode.creation_reason}</span></div>

              <div className="border-t border-white/10 pt-2 mt-2">
                <div className="flex justify-between"><span className="text-gray-500">Knowledge Growth:</span><span className="text-emerald-400">{(selectedNode.knowledge_growth * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Understanding Growth:</span><span className="text-cyan-400">{(selectedNode.understanding_growth * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Avg Understanding:</span><span className="text-violet-400">{(selectedNode.avg_understanding * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Fitness:</span><span className="text-amber-400">{(selectedNode.fitness * 100).toFixed(1)}%</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Experiences:</span><span className="text-gray-300">{selectedNode.experience_count}</span></div>
              </div>

              <div className="border-t border-white/10 pt-2 mt-2">
                <div className="flex justify-between"><span className="text-gray-500">Parent:</span><span className="text-gray-400 font-mono text-[10px]">{selectedNode.parent || 'ROOT'}</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Children:</span><span className="text-gray-400">{selectedNode.children.length}</span></div>
              </div>

              {detailLoading && <p className="text-gray-500 text-center py-2">Loading details...</p>}

              {snapshotDetail && (
                <div className="border-t border-white/10 pt-2 mt-2 space-y-2">
                  <h4 className="text-[11px] font-medium text-gray-400 uppercase tracking-wider">Expanded State</h4>

                  {fitness && (
                    <div className="grid grid-cols-2 gap-2">
                      <div className="bg-white/5 rounded-lg p-2 text-center">
                        <div className="text-[9px] text-gray-500">Overall</div>
                        <div className="text-sm font-bold text-amber-400">{(fitness.overall * 100).toFixed(0)}%</div>
                      </div>
                      <div className="bg-white/5 rounded-lg p-2 text-center">
                        <div className="text-[9px] text-gray-500">Understanding</div>
                        <div className="text-sm font-bold text-cyan-400">{typeof understandingLevel === 'number' ? `${(understandingLevel * 100).toFixed(0)}%` : 'N/A'}</div>
                      </div>
                    </div>
                  )}

                  {genome.length > 0 && (
                    <div>
                      <div className="text-[10px] text-gray-500 mb-1">Genome ({genome.length})</div>
                      <div className="flex flex-wrap gap-1">
                        {genome.slice(0, 8).map((g: string) => (
                          <span key={g} className="px-1 py-0.5 rounded bg-white/5 text-[9px] text-gray-400">{g}</span>
                        ))}
                        {genome.length > 8 && <span className="text-[9px] text-gray-600">+{genome.length - 8}</span>}
                      </div>
                    </div>
                  )}

                  {entries.length > 0 && (
                    <div>
                      <div className="text-[10px] text-gray-500 mb-1">Knowledge State ({entries.length})</div>
                      <div className="flex flex-wrap gap-1">
                        {entries.slice(0, 6).map(([k, v]) => (
                          <span key={k} className="px-1 py-0.5 rounded bg-white/5 text-[9px] text-gray-400">
                            {k}: {typeof v === 'number' ? (v as number).toFixed(2) : String(v).slice(0, 20)}
                          </span>
                        ))}
                        {entries.length > 6 && <span className="text-[9px] text-gray-600">+{entries.length - 6}</span>}
                      </div>
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    <div className="bg-white/5 rounded p-2">
                      <div className="text-[9px] text-gray-500">Beliefs</div>
                      <div className="text-sm font-bold text-blue-400">{beliefCount}</div>
                    </div>
                    <div className="bg-white/5 rounded p-2">
                      <div className="text-[9px] text-gray-500">World Model</div>
                      <div className="text-sm font-bold text-purple-400">{worldModelKeys.length} keys</div>
                    </div>
                  </div>

                  {snapshotDetail.description && (
                    <div className="text-[10px] text-gray-500 italic">"{snapshotDetail.description}"</div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <p className="text-sm text-gray-500 text-center py-4">Select a node to view details</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default LineageExplorer;
