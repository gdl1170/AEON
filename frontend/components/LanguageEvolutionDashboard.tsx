import { useEffect, useState } from "react";

const API = `${process.env.NEXT_PUBLIC_API_URL || ''}/api/v1`;

interface VocabEntry {
  symbol: string;
  pos: string;
  lemma: string;
  definition: string;
  confidence: number;
  frequency: number;
  categories: string[];
}

interface AcqState {
  dictionary_size: number;
  grammar_rules: number;
  active_languages: string[];
  language_confidence: Record<string, number>;
  learned_terms: number;
  total_utterances_processed: number;
  total_words_learned: number;
  grammar_evolution_count: number;
  semantic_evolution_count: number;
  multilingual_mappings: number;
  composite_language_score: number;
  vocabulary_growth_rate: number;
  grammar_accuracy: number;
  semantic_coherence: number;
  current_language: string;
  semantic_links: number;
}

interface AnalysisResult {
  text: string;
  language: string;
  tokens: { symbol: string; pos: string; lemma: string; confidence: number }[];
  word_count: number;
  known_words: number;
  unknown_words: string[];
  sentence_type: string;
  structure: { pattern: string; subject: string | null; verb: string | null; object: string | null };
}

interface TranslateResult {
  original: string;
  translated: string;
  from: string;
  to: string;
  confidence: number;
}

interface SemanticState {
  semantic_engine: {
    state: {
      concepts: number;
      evolutions: number;
      semantic_confidence: number;
      comprehension: number;
      growth_rate: number;
      meanings_evolved: number;
    };
    vocabulary_size: number;
  };
  concept_space: {
    nodes: { id: string; label: string; confidence: number; symbols: Record<string, string>; internal: string | null }[];
    edges: { source: string; target: string; type: string; weight: number }[];
  };
  internal_symbols: {
    total_symbols: number;
    avg_compression: number;
    total_activations: number;
    symbols: { code: string; concept: string; compression: number; translation: string }[];
  };
  multilingual: { languages: string[]; total_mappings: number; concept_count: number };
  language_evolution: { languages: string[]; vocabulary_size: number; concept_count: number; internal_symbols: number; language_growth: number; semantic_confidence: number };
}

export default function LanguageEvolutionDashboard() {
  const [acqState, setAcqState] = useState<AcqState | null>(null);
  const [vocabulary, setVocabulary] = useState<VocabEntry[]>([]);
  const [input, setInput] = useState("");
  const [analysis, setAnalysis] = useState<any>(null);
  const [generated, setGenerated] = useState("");
  const [translateResult, setTranslateResult] = useState<TranslateResult | null>(null);
  const [newTerms, setNewTerms] = useState<string[]>([]);
  const [meaningResult, setMeaningResult] = useState<any>(null);
  const [meaningWord, setMeaningWord] = useState("");
  const [activeTab, setActiveTab] = useState<"analyze" | "generate" | "translate" | "learn">("analyze");
  const [semanticState, setSemanticState] = useState<SemanticState | null>(null);
  const [semanticInput, setSemanticInput] = useState("");
  const [semanticResult, setSemanticResult] = useState<any>(null);
  const [semanticTab, setSemanticTab] = useState<"state" | "understand" | "generate">("state");

  const fetchAll = async () => {
    try {
      const [stateRes, vocabRes, semRes] = await Promise.all([
        fetch(`${API}/language/acquisition-state`).then((r) => r.json()),
        fetch(`${API}/language/vocabulary?language=it&sort_by=confidence`).then((r) => r.json()),
        fetch(`${API}/semantic-language/state`).then((r) => r.json()).catch(() => null),
      ]);
      setAcqState(stateRes.state ?? stateRes);
      setVocabulary(vocabRes.vocabulary ?? []);
      setNewTerms(stateRes.new_terms ?? []);
      if (semRes) setSemanticState(semRes);
    } catch {
      /* offline */
    }
  };

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleAnalyze = async () => {
    if (!input.trim()) return;
    try {
      const res = await fetch(`${API}/language/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: input, language: "it" }),
      });
      setAnalysis(await res.json());
    } catch {
      setAnalysis(null);
    }
  };

  const handleGenerate = async () => {
    if (!input.trim()) return;
    try {
      const res = await fetch(`${API}/language/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ concept: input, language: "it", intention: "statement" }),
      });
      const data = await res.json();
      setGenerated(JSON.stringify(data, null, 2));
    } catch {
      setGenerated("Error");
    }
  };

  const handleTranslate = async () => {
    if (!input.trim()) return;
    try {
      const res = await fetch(`${API}/language/translate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: input, from_lang: "it", to_lang: "en" }),
      });
      setTranslateResult(await res.json());
    } catch {
      setTranslateResult(null);
    }
  };

  const handleMeaning = async () => {
    if (!meaningWord.trim()) return;
    try {
      const res = await fetch(`${API}/language/meaning?word=${encodeURIComponent(meaningWord)}&language=it`);
      setMeaningResult(await res.json());
    } catch {
      setMeaningResult(null);
    }
  };

  const a = acqState;
  const sortedByFreq = [...vocabulary].sort((a, b) => b.frequency - a.frequency).slice(0, 20);

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 space-y-6">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-600 flex items-center justify-center text-sm font-bold">A</div>
          <div>
            <h1 className="text-xl font-bold">Language Evolution</h1>
            <p className="text-xs text-gray-400">Lexicon — Semantics — Evolution</p>
          </div>
        </div>
      </div>

      <div className="mb-4 flex items-center gap-2 text-xs">
        <div className={`w-2 h-2 rounded-full ${acqState ? 'bg-emerald-400' : 'bg-rose-400'}`} />
        <span className="text-gray-400">{acqState ? `Vocabulary: ${a?.dictionary_size ?? 0} words` : 'Disconnected'}</span>
        <button onClick={fetchAll} className="ml-auto px-3 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-400">Refresh</button>
      </div>

      <div className="grid grid-cols-7 gap-3">
        {[
          { label: "Vocabulary", value: a?.dictionary_size ?? 0 },
          { label: "Grammar Rules", value: a?.grammar_rules ?? 0 },
          { label: "Languages", value: a?.active_languages?.length ?? 0 },
          { label: "Utterances", value: a?.total_utterances_processed ?? 0 },
          { label: "Composite", value: ((a?.composite_language_score ?? 0)) * 100, unit: "%" },
          { label: "Accuracy", value: (a?.grammar_accuracy ?? 0) * 100, unit: "%" },
          { label: "Semantic Links", value: a?.semantic_links ?? 0 },
        ].map((m) => (
          <div key={m.label} className="bg-gray-800/40 rounded-lg p-3 border border-gray-700/50 text-center">
            <div className="text-xl font-bold text-primary">
              {m.unit ? `${Math.round(m.value)}${m.unit}` : m.value}
            </div>
            <div className="text-[9px] text-gray-500 mt-1">{m.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Language Tools</h3>

          <div className="mb-3 p-2 bg-white/5 rounded-lg border border-white/10">
            <div className="flex items-center gap-2">
              <input
                type="file"
                accept=".json,.csv,.txt"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  const form = new FormData();
                  form.append("file", f);
                  form.append("language", "it");
                  try {
                    const res = await fetch(`${API}/language/vocabulary/upload`, { method: "POST", body: form });
                    const data = await res.json();
                    alert(`Added ${data.added} words (${data.skipped} skipped)`);
                    fetchAll();
                  } catch {
                    alert("Upload failed");
                  }
                  e.target.value = "";
                }}
                className="text-[10px] text-gray-400 file:mr-2 file:py-1 file:px-3 file:rounded file:border-0 file:text-[10px] file:font-medium file:bg-primary/20 file:text-primary hover:file:bg-primary/30"
              />
              <span className="text-[9px] text-gray-500">JSON/CSV/TXT</span>
            </div>
          </div>

          <div className="flex gap-1 mb-3 flex-wrap">
            {(["analyze", "generate", "translate", "learn"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setActiveTab(t)}
                className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
                  activeTab === t
                    ? "bg-blue-600 text-white"
                    : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
                }`}
              >
                {t.charAt(0).toUpperCase() + t.slice(1)}
              </button>
            ))}
          </div>

          <div className="flex gap-2 mb-3">
            <input
              className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-xs"
              placeholder={
                activeTab === "translate" ? "Italian text..." :
                activeTab === "learn" ? "Word to learn..." :
                "Enter text/concept..."
              }
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  if (activeTab === "analyze") handleAnalyze();
                  else if (activeTab === "generate") handleGenerate();
                  else if (activeTab === "translate") handleTranslate();
                }
              }}
            />
            <button
              onClick={activeTab === "analyze" ? handleAnalyze : activeTab === "generate" ? handleGenerate : handleTranslate}
              className="px-3 py-2 rounded-lg bg-primary/20 text-primary text-xs border border-primary/30 hover:bg-primary/30"
            >
              {activeTab === "analyze" ? "Go" : activeTab === "generate" ? "Generate" : "Translate"}
            </button>
          </div>

          {activeTab === "analyze" && analysis && (
            <div className="text-[11px] text-gray-300 bg-black/20 rounded-lg p-3 max-h-60 overflow-auto">
              <div className="text-primary font-medium mb-1">Analysis</div>
              <div>Type: <span className="text-white">{analysis.sentence_type}</span></div>
              <div>Pattern: <span className="text-white">{analysis.structure.pattern}</span></div>
              <div>Known: {analysis.known_words}/{analysis.word_count}</div>
              {analysis.unknown_words.length > 0 && (
                <div>Unknown: <span className="text-yellow-400">{analysis.unknown_words.join(", ")}</span></div>
              )}
              <div className="mt-2 font-medium text-primary">Tokens:</div>
              {analysis.tokens.map((t: any, i: number) => (
                <div key={i} className="flex gap-2 ml-2">
                  <span className="text-white">{t.symbol}</span>
                  <span className="text-gray-500">{t.pos}</span>
                  <span className="text-gray-600">({(t.confidence * 100).toFixed(0)}%)</span>
                </div>
              ))}
            </div>
          )}

          {activeTab === "generate" && generated && (
            <pre className="text-[10px] text-green-400 bg-black/20 rounded-lg p-3 max-h-40 overflow-auto">
              {generated}
            </pre>
          )}

          {activeTab === "translate" && translateResult && (
            <div className="text-xs bg-black/20 rounded-lg p-3">
              <div className="text-gray-500">Original: <span className="text-white">{translateResult.original}</span></div>
              <div className="text-gray-500 mt-1">Translation: <span className="text-primary">{translateResult.translated}</span></div>
              <div className="text-[9px] text-gray-600 mt-1">Confidence: {(translateResult.confidence * 100).toFixed(0)}%</div>
            </div>
          )}

          {activeTab === "learn" && (
            <div className="mt-2">
              <div className="flex gap-2">
                <input
                  className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-sm"
                  placeholder="Look up a word..."
                  value={meaningWord}
                  onChange={(e) => setMeaningWord(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleMeaning()}
                />
                <button onClick={handleMeaning} className="px-3 py-2 rounded-lg bg-primary/20 text-primary text-xs border border-primary/30 hover:bg-primary/30">
                  Meaning
                </button>
              </div>
              {meaningResult && (
                <div className="mt-2 text-xs bg-black/20 rounded-lg p-3">
                  {meaningResult.found ? (
                    <>
                      <div><span className="text-gray-500">Word:</span> <span className="text-white font-medium">{meaningResult.symbol}</span></div>
                      <div><span className="text-gray-500">POS:</span> {meaningResult.pos}</div>
                      <div><span className="text-gray-500">Lemma:</span> {meaningResult.lemma}</div>
                      <div><span className="text-gray-500">Definition:</span> {meaningResult.definition || "(no definition)"}</div>
                      <div><span className="text-gray-500">Confidence:</span> {(meaningResult.confidence * 100).toFixed(0)}%</div>
                      {meaningResult.translations?.length > 0 && (
                        <div className="mt-1">
                          <span className="text-gray-500">Translations:</span>
                          {meaningResult.translations.map((tr: any, i: number) => (
                            <span key={i} className="ml-1 text-primary">{tr.word}({tr.language})</span>
                          ))}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="text-yellow-400">Word not found in dictionary</div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Most Frequent Words</h3>
          <div className="space-y-1 max-h-80 overflow-auto">
            {sortedByFreq.map((v) => (
              <div key={v.symbol} className="flex items-center justify-between bg-white/5 rounded-lg px-2 py-1">
                <div className="text-xs text-white font-medium">{v.symbol}</div>
                <div className="flex items-center gap-2">
                  <span className="text-[9px] text-gray-500">{v.pos}</span>
                  <div className="w-12 h-1.5 bg-dark-light rounded-full overflow-hidden">
                    <div className="h-full rounded-full bg-primary" style={{ width: `${v.confidence * 100}%` }} />
                  </div>
                  <span className="text-[9px] text-gray-600 w-6 text-right">{v.frequency}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">New Terms Pending</h3>
          {newTerms.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {newTerms.map((w, i) => (
                <span key={i} className="px-2 py-0.5 rounded bg-yellow-500/10 text-yellow-400 text-[10px] border border-yellow-500/20">
                  {w}
                </span>
              ))}
            </div>
          ) : (
            <p className="text-[10px] text-gray-500">No new terms pending</p>
          )}
        </div>

        <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-gray-300 mb-3">Languages</h3>
          <div className="space-y-2">
            {a?.active_languages?.map((lang) => (
              <div key={lang} className="flex items-center justify-between">
                <span className="text-xs text-white uppercase font-mono">{lang}</span>
                <div className="flex items-center gap-2">
                  <div className="w-24 h-1.5 bg-dark-light rounded-full overflow-hidden">
                    <div className="h-full rounded-full bg-secondary" style={{ width: `${(a?.language_confidence?.[lang] ?? 0) * 100}%` }} />
                  </div>
                  <span className="text-[10px] text-gray-500">{(a?.language_confidence?.[lang] ?? 0) * 100}%</span>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-3 text-[10px] text-gray-500 flex gap-3">
            <span>Growth rate: {((a?.vocabulary_growth_rate ?? 0) * 100).toFixed(1)}%</span>
            <span>Coherence: {((a?.semantic_coherence ?? 0) * 100).toFixed(0)}%</span>
            <span>POS types: {a?.grammar_rules ?? 0}</span>
          </div>
        </div>
      </div>

      <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
        <h3 className="text-sm font-semibold text-gray-300 mb-3">Full Vocabulary ({vocabulary.length} words)</h3>
        <div className="max-h-60 overflow-auto">
          <table className="w-full text-[10px]">
            <thead>
              <tr className="text-gray-500 text-left">
                <th className="px-2 py-1">Word</th>
                <th className="px-2 py-1">POS</th>
                <th className="px-2 py-1">Confidence</th>
                <th className="px-2 py-1">Frequency</th>
                <th className="px-2 py-1">Categories</th>
              </tr>
            </thead>
            <tbody>
              {vocabulary.slice(0, 50).map((v) => (
                <tr key={v.symbol} className="border-t border-white/5 hover:bg-white/5">
                  <td className="px-2 py-1 text-white font-medium">{v.symbol}</td>
                  <td className="px-2 py-1 text-gray-500">{v.pos}</td>
                  <td className="px-2 py-1">
                    <div className="flex items-center gap-1">
                      <div className="w-12 h-1 bg-dark-light rounded-full overflow-hidden">
                        <div className="h-full rounded-full bg-primary" style={{ width: `${v.confidence * 100}%` }} />
                      </div>
                      <span className="text-gray-500">{(v.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </td>
                  <td className="px-2 py-1 text-gray-500">{v.frequency}</td>
                  <td className="px-2 py-1 text-gray-500">{v.categories?.slice(0, 2).join(", ") || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ---- Semantic Language Section ---- */}
      <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
        <h2 className="text-sm font-bold text-gray-300 mb-3">Semantic Language Evolution</h2>

        {/* Semantic metrics cards */}
        {semanticState && (
          <div className="grid grid-cols-5 gap-2 mb-4">
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-primary">{semanticState.semantic_engine.vocabulary_size}</div>
              <div className="text-[8px] text-gray-500">Semantic Vocab</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-secondary">{(semanticState.semantic_engine.state.semantic_confidence * 100).toFixed(0)}%</div>
              <div className="text-[8px] text-gray-500">Confidence</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-green-400">{(semanticState.semantic_engine.state.comprehension * 100).toFixed(0)}%</div>
              <div className="text-[8px] text-gray-500">Comprehension</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-yellow-400">{semanticState.concept_space.nodes.length}</div>
              <div className="text-[8px] text-gray-500">Concepts</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-purple-400">{semanticState.internal_symbols.total_symbols}</div>
              <div className="text-[8px] text-gray-500">Internal Syms</div>
            </div>
          </div>
        )}

        {/* Concept space graph (compact) */}
        {semanticState && semanticState.concept_space.nodes.length > 0 && (
          <div className="mb-4">
            <h3 className="text-xs font-semibold text-gray-400 mb-2">Concept Space ({semanticState.concept_space.nodes.length} concepts, {semanticState.concept_space.edges.length} relations)</h3>
            <div className="grid grid-cols-6 gap-1 max-h-32 overflow-auto">
              {semanticState.concept_space.nodes.slice(0, 30).map((n) => (
                <div key={n.id} className="bg-white/5 rounded px-1.5 py-0.5 text-[9px] flex items-center gap-1">
                  <span className="text-white truncate">{n.label}</span>
                  {n.internal && <span className="text-purple-400 text-[7px]">*</span>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Semantic tools */}
        <div className="flex gap-1 mb-3">
          {(["state", "understand", "generate"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setSemanticTab(t)}
              className={`px-4 py-2 rounded-lg text-sm whitespace-nowrap transition-colors ${
                semanticTab === t
                  ? "bg-blue-600 text-white"
                  : "bg-gray-800/60 text-gray-400 hover:bg-gray-700/60"
              }`}
            >
              {t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>

        <div className="flex gap-2 mb-3">
          <input
            className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-white text-xs"
            placeholder={semanticTab === "state" ? "Concept for sentence..." : "Enter text/concept..."}
            value={semanticInput}
            onChange={(e) => setSemanticInput(e.target.value)}
          />
          <button
            onClick={async () => {
              if (!semanticInput.trim()) return;
              try {
                if (semanticTab === "understand") {
                  const res = await fetch(`${API}/semantic-language/understand`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ text: semanticInput, language: "it" }),
                  });
                  setSemanticResult(await res.json());
                } else if (semanticTab === "generate") {
                  const res = await fetch(`${API}/semantic-language/generate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ concept: semanticInput, language: "it", intention: "statement" }),
                  });
                  setSemanticResult(await res.json());
                } else {
                  const res = await fetch(`${API}/semantic-language/state`);
                  setSemanticResult(await res.json());
                }
              } catch {
                setSemanticResult({ error: "Request failed" });
              }
            }}
            className="px-3 py-2 rounded-lg bg-primary/20 text-primary text-xs border border-primary/30 hover:bg-primary/30"
          >
            Go
          </button>
        </div>

        {semanticResult && (
          <pre className="text-[10px] text-gray-300 bg-black/20 rounded-lg p-3 max-h-60 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(semanticResult, null, 2)}
          </pre>
        )}

        {semanticState && semanticState.multilingual.total_mappings > 0 && (
          <div className="mt-3 text-[10px] text-gray-500">
            <span className="text-gray-400 font-medium">Multilingual:</span>{" "}
            {semanticState.multilingual.languages.join(", ")} |{" "}
            {semanticState.multilingual.total_mappings} mappings across {semanticState.multilingual.concept_count} concepts
          </div>
        )}
      </div>
    </div>
  );
}