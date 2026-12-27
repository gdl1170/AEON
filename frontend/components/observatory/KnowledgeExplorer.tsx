import React, { useEffect, useState } from 'react';
import { authedFetch } from "../../lib/api";
import { useLiveRefresh } from "../../lib/polling";

interface KnowledgeNode {
  name: string;
  knowledge_level: string;
  confidence: number;
  relations: { target: string; type: string }[];
  understanding_level: number;
}

interface Props {
  baseUrl: string;
}

const KnowledgeExplorer: React.FC<Props> = ({ baseUrl }) => {
  const [items, setItems] = useState<KnowledgeNode[]>([]);
  const [selected, setSelected] = useState<KnowledgeNode | null>(null);
  const [loading, setLoading] = useState(false);

  const fetchKnowledge = async () => {
    setLoading(true);
    try {
      const res = await authedFetch(`${baseUrl}/observatory/v2/knowledge`);
      const data = await res.json();
      if (data.objects) setItems(data.objects.slice(0, 50));
    } catch { /* ignore */ }
    setLoading(false);
  };

  useLiveRefresh(fetchKnowledge, 8000, [baseUrl]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-lg font-bold text-white">Knowledge Explorer</h3>
        <button onClick={fetchKnowledge} className="px-3 py-1 bg-blue-600 rounded text-xs hover:bg-blue-700">
          {loading ? '...' : 'Refresh'}
        </button>
      </div>
      {items.length === 0 && !loading && (
        <div className="text-center text-gray-500 py-8">
          <p>Nessun oggetto di conoscenza disponibile.</p>
          <p className="text-xs mt-2">Le conoscenze appaiono qui dopo essere state processate.</p>
        </div>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {items.map((item, i) => (
          <div
            key={i}
            onClick={() => setSelected(item)}
            className="bg-gray-800/40 rounded-xl p-4 border border-gray-700/50 cursor-pointer hover:border-blue-500/50 transition-colors"
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm font-medium text-white truncate">{item.name}</span>
              <span className={`text-xs px-2 py-0.5 rounded-full ${
                item.knowledge_level === 'validated' ? 'bg-emerald-900/60 text-emerald-300' : 'bg-amber-900/60 text-amber-300'
              }`}>{item.knowledge_level}</span>
            </div>
            <div className="flex gap-4 text-xs text-gray-400">
              <span>Confidence: <span className="text-white">{(item.confidence * 100).toFixed(0)}%</span></span>
              <span>Understanding: <span className="text-white">{(item.understanding_level * 100).toFixed(0)}%</span></span>
            </div>
            {item.relations.length > 0 && (
              <div className="mt-2 text-xs text-gray-500">
                {item.relations.length} relazioni
              </div>
            )}
          </div>
        ))}
      </div>
      {selected && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50" onClick={() => setSelected(null)}>
          <div className="bg-gray-800 rounded-2xl p-6 max-w-lg w-full mx-4 border border-gray-700" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-white mb-4">{selected.name}</h3>
            <div className="space-y-3 text-sm">
              <div className="flex justify-between"><span className="text-gray-400">Level</span><span className="text-white">{selected.knowledge_level}</span></div>
              <div><span className="text-gray-400">Confidence</span>
                <div className="h-2 bg-gray-700 rounded-full mt-1"><div className="h-full bg-emerald-500 rounded-full" style={{ width: `${selected.confidence * 100}%` }} /></div>
              </div>
              <div><span className="text-gray-400">Understanding</span>
                <div className="h-2 bg-gray-700 rounded-full mt-1"><div className="h-full bg-violet-500 rounded-full" style={{ width: `${selected.understanding_level * 100}%` }} /></div>
              </div>
              {selected.relations.length > 0 && (
                <div>
                  <span className="text-gray-400">Relations ({selected.relations.length})</span>
                  <div className="mt-1 max-h-32 overflow-y-auto space-y-1">
                    {selected.relations.map((r, j) => (
                      <div key={j} className="text-xs text-gray-300 bg-gray-700/50 rounded px-2 py-1">
                        {r.type} → {r.target}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <button onClick={() => setSelected(null)} className="mt-4 w-full py-2 bg-gray-700 rounded-lg text-sm hover:bg-gray-600">Close</button>
          </div>
        </div>
      )}
    </div>
  );
};

export default KnowledgeExplorer;
