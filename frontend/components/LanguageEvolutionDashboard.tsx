import { useEffect, useState } from "react";
import { authedFetch } from "../lib/api";
import { visibleInterval } from "../lib/polling";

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
  const [semanticTab, setSemanticTab] = useState<"state" | "understand" | "generate" | "substrate">("state");
  const [substrateState, setSubstrateState] = useState<any>(null);

  const fetchAll = async () => {
    try {
      const [stateRes, vocabRes, semRes] = await Promise.all([
        authedFetch(`${API}/language/acquisition-state`).then((r) => r.json()),
        authedFetch(`${API}/language/vocabulary?language=it&sort_by=confidence`).then((r) => r.json()),
        authedFetch(`${API}/semantic-language/state`).then((r) => r.json()).catch(() => null),
      ]);
      setAcqState(stateRes.state ?? stateRes);
      setVocabulary(vocabRes.vocabulary ?? []);
      setNewTerms(stateRes.new_terms ?? []);
      if (semRes) setSemanticState(semRes);
      const subRes = await authedFetch(`${API}/language/substrate`).then((r) => r.json()).catch(() => null);
      if (subRes) setSubstrateState(subRes);
    } catch {
      /* offline */
    }
  };

  useEffect(() => {
    fetchAll();
    const interval = visibleInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleAnalyze = async () => {
    if (!input.trim()) return;
    try {
      const res = await authedFetch(`${API}/language/analyze`, {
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
      const res = await authedFetch(`${API}/language/generate`, {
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
      const res = await authedFetch(`${API}/language/translate`, {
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
      const res = await authedFetch(`${API}/language/meaning?word=${encodeURIComponent(meaningWord)}&language=it`);
      setMeaningResult(await res.json());
    } catch {
      setMeaningResult(null);
    }
  };

  const a = acqState;
  const sortedByFreq = [...vocabulary].sort((a, b) => b.frequency - a.frequency).slice(0, 20);

  return (
    <div className="p-4 sm:p-6 space-y-6">
      <h2 className="text-lg font-semibold tracking-tight text-white">Language Acquisition Dashboard</h2>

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
          <div key={m.label} className="glass p-3 rounded-xl text-center">
            <div className="text-xl font-bold text-primary">
              {m.unit ? `${Math.round(m.value)}${m.unit}` : m.value}
            </div>
            <div className="text-2xs text-gray-500 mt-1">{m.label}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Language Tools</h3>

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
                    const res = await authedFetch(`${API}/language/vocabulary/upload`, { method: "POST", body: form });
                    const data = await res.json();
                    alert(`Added ${data.added} words (${data.skipped} skipped)`);
                    fetchAll();
                  } catch {
                    alert("Upload failed");
                  }
                  e.target.value = "";
                }}
                className="text-2xs text-gray-400 file:mr-2 file:py-1 file:px-3 file:rounded file:border-0 file:text-2xs file:font-medium file:bg-primary/20 file:text-primary hover:file:bg-primary/30"
              />
              <span className="text-2xs text-gray-500">JSON/CSV/TXT</span>
            </div>
          </div>

          <div className="flex gap-1 mb-3">
            {(["analyze", "generate", "translate", "learn"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setActiveTab(t)}
                className={`px-2 py-1 rounded text-2xs font-medium transition-colors ${
                  activeTab === t
                    ? "bg-primary/20 text-primary border border-primary/30"
                    : "text-gray-400 border border-transparent hover:border-white/10"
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
            <div className="text-2xs text-gray-300 bg-black/20 rounded-lg p-3 max-h-60 overflow-auto">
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
            <pre className="text-2xs text-green-400 bg-black/20 rounded-lg p-3 max-h-40 overflow-auto">
              {generated}
            </pre>
          )}

          {activeTab === "translate" && translateResult && (
            <div className="text-xs bg-black/20 rounded-lg p-3">
              <div className="text-gray-500">Original: <span className="text-white">{translateResult.original}</span></div>
              <div className="text-gray-500 mt-1">Translation: <span className="text-primary">{translateResult.translated}</span></div>
              <div className="text-2xs text-gray-600 mt-1">Confidence: {(translateResult.confidence * 100).toFixed(0)}%</div>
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

        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Most Frequent Words</h3>
          <div className="space-y-1 max-h-80 overflow-auto">
            {sortedByFreq.map((v) => (
              <div key={v.symbol} className="flex items-center justify-between bg-white/5 rounded-lg px-2 py-1">
                <div className="text-xs text-white font-medium">{v.symbol}</div>
                <div className="flex items-center gap-2">
                  <span className="text-2xs text-gray-500">{v.pos}</span>
                  <div className="w-12 h-1.5 bg-dark-light rounded-full overflow-hidden">
                    <div className="h-full rounded-full bg-primary" style={{ width: `${v.confidence * 100}%` }} />
                  </div>
                  <span className="text-2xs text-gray-600 w-6 text-right">{v.frequency}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">New Terms Pending</h3>
          {newTerms.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {newTerms.map((w, i) => (
                <span key={i} className="px-2 py-0.5 rounded bg-yellow-500/10 text-yellow-400 text-2xs border border-yellow-500/20">
                  {w}
                </span>
              ))}
            </div>
          ) : (
            <p className="text-2xs text-gray-500">No new terms pending</p>
          )}
        </div>

        <div className="glass p-4 rounded-xl">
          <h3 className="text-sm font-semibold text-white mb-3">Languages</h3>
          <div className="space-y-2">
            {a?.active_languages?.map((lang) => (
              <div key={lang} className="flex items-center justify-between">
                <span className="text-xs text-white uppercase font-mono">{lang}</span>
                <div className="flex items-center gap-2">
                  <div className="w-24 h-1.5 bg-dark-light rounded-full overflow-hidden">
                    <div className="h-full rounded-full bg-secondary" style={{ width: `${(a?.language_confidence?.[lang] ?? 0) * 100}%` }} />
                  </div>
                  <span className="text-2xs text-gray-500">{(a?.language_confidence?.[lang] ?? 0) * 100}%</span>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-3 text-2xs text-gray-500 flex gap-3">
            <span>Growth rate: {((a?.vocabulary_growth_rate ?? 0) * 100).toFixed(1)}%</span>
            <span>Coherence: {((a?.semantic_coherence ?? 0) * 100).toFixed(0)}%</span>
            <span>POS types: {a?.grammar_rules ?? 0}</span>
          </div>
        </div>
      </div>

      <div className="glass p-4 rounded-xl">
        <h3 className="text-sm font-semibold text-white mb-3">Italian Vocabulary ({vocabulary.length} words)</h3>
        <div className="max-h-60 overflow-auto">
          <table className="w-full text-2xs">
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
      <div className="glass p-4 rounded-xl">
        <h2 className="text-sm font-bold text-white mb-3">Semantic Language Evolution</h2>

        {/* Semantic metrics cards */}
        {semanticState && (
          <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 mb-4">
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-primary">{semanticState.semantic_engine.vocabulary_size}</div>
              <div className="text-2xs text-gray-500">Semantic Vocab</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-secondary">{(semanticState.semantic_engine.state.semantic_confidence * 100).toFixed(0)}%</div>
              <div className="text-2xs text-gray-500">Confidence</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-green-400">{(semanticState.semantic_engine.state.comprehension * 100).toFixed(0)}%</div>
              <div className="text-2xs text-gray-500">Comprehension</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-yellow-400">{semanticState.concept_space.nodes.length}</div>
              <div className="text-2xs text-gray-500">Concepts</div>
            </div>
            <div className="bg-white/5 rounded-lg p-2 text-center">
              <div className="text-lg font-bold text-purple-400">{semanticState.internal_symbols.total_symbols}</div>
              <div className="text-2xs text-gray-500">Internal Syms</div>
            </div>
          </div>
        )}

        {/* Concept space graph (compact) */}
        {semanticState && semanticState.concept_space.nodes.length > 0 && (
          <div className="mb-4">
            <h3 className="text-xs font-semibold text-gray-400 mb-2">Concept Space ({semanticState.concept_space.nodes.length} concepts, {semanticState.concept_space.edges.length} relations)</h3>
            <div className="grid grid-cols-6 gap-1 max-h-32 overflow-auto">
              {semanticState.concept_space.nodes.slice(0, 30).map((n) => (
                <div key={n.id} className="bg-white/5 rounded px-1.5 py-0.5 text-2xs flex items-center gap-1">
                  <span className="text-white truncate">{n.label}</span>
                  {n.internal && <span className="text-purple-400 text-2xs">*</span>}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Semantic tools */}
        <div className="flex gap-1 mb-3">
          {(["state", "understand", "generate", "substrate"] as const).map((t) => (
            <button
              key={t}
              onClick={() => setSemanticTab(t)}
              className={`px-2 py-1 rounded text-2xs font-medium transition-colors ${
                semanticTab === t
                  ? "bg-primary/20 text-primary border border-primary/30"
                  : "text-gray-400 border border-transparent hover:border-white/10"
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
                  const res = await authedFetch(`${API}/semantic-language/understand`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ text: semanticInput, language: "it" }),
                  });
                  setSemanticResult(await res.json());
                } else if (semanticTab === "generate") {
                  const res = await authedFetch(`${API}/semantic-language/generate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ concept: semanticInput, language: "it", intention: "statement" }),
                  });
                  setSemanticResult(await res.json());
                } else if (semanticTab === "substrate") {
                  const res = await authedFetch(`${API}/language/substrate`);
                  setSemanticResult(await res.json());
                } else {
                  const res = await authedFetch(`${API}/semantic-language/state`);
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
          <pre className="text-2xs text-gray-300 bg-black/20 rounded-lg p-3 max-h-60 overflow-auto whitespace-pre-wrap">
            {JSON.stringify(semanticResult, null, 2)}
          </pre>
        )}

        {semanticState && semanticState.multilingual.total_mappings > 0 && (
          <div className="mt-3 text-2xs text-gray-500">
            <span className="text-gray-400 font-medium">Multilingual:</span>{" "}
            {semanticState.multilingual.languages.join(", ")} |{" "}
            {semanticState.multilingual.total_mappings} mappings across {semanticState.multilingual.concept_count} concepts
          </div>
        )}

        {substrateState && (
          <div className="mt-4 border-t border-white/10 pt-3">
            <div className="flex items-center justify-between mb-2">
              <div className="text-2xs font-medium text-gray-300 uppercase tracking-wider">
                Neural Language Substrate
              </div>
              <button
                onClick={async () => {
                  try {
                    const res = await authedFetch(`${API}/language/substrate/train?language=it`, { method: "POST" });
                    const tr = await res.json();
                    setSemanticResult({ self_train: tr });
                    fetchAll();
                  } catch {
                    setSemanticResult({ self_train: { error: "Request failed" } });
                  }
                }}
                className="px-2 py-1 rounded text-2xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30"
              >
                Self-train
              </button>
            </div>
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 mb-3">
              {[
                ["SC", (substrateState.metrics?.semantic_comprehension ?? 0) * 100, "%"],
                ["LC", (substrateState.metrics?.language_coherence ?? 0) * 100, "%"],
                ["CG", (substrateState.metrics?.concept_growth ?? 0) * 100, "%"],
                ["LE", (substrateState.metrics?.linguistic_evolution ?? 0) * 100, "%"],
                ["SL", (substrateState.metrics?.symbol_link ?? 0) * 100, "%"],
                ["Symbols", substrateState.symbols_count ?? 0, ""],
              ].map(([label, value, unit]) => (
                <div key={label as string} className="bg-white/5 border border-white/10 rounded-lg p-2 text-center">
                  <div className="text-sm font-semibold text-primary">{Math.round(Number(value))}{unit}</div>
                  <div className="text-2xs text-gray-500">{label}</div>
                </div>
              ))}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-3">
              {[
                ["Patterns", substrateState.metrics?.patterns ?? 0],
                ["Sequences", substrateState.metrics?.sequences ?? 0],
                ["Experiences", substrateState.metrics?.experiences ?? 0],
                ["Self-updates", substrateState.metrics?.self_updates ?? 0],
                ["Utility", Number(substrateState.metrics?.mean_utility ?? 0).toFixed(2)],
                ["Activation", Number(substrateState.metrics?.mean_activation ?? 0).toFixed(2)],
                ["Doubt", Number(substrateState.metrics?.doubt ?? 0).toFixed(2)],
                ["Plasticity", Number(substrateState.metrics?.plasticity ?? 0).toFixed(2)],
              ].map(([label, value]) => (
                <div key={label as string} className="bg-black/20 rounded-lg p-1.5 text-center">
                  <div className="text-2xs font-semibold text-secondary">{value}</div>
                  <div className="text-2xs text-gray-500">{label}</div>
                </div>
              ))}
            </div>
            {substrateState.metrics && (
              <div className="text-2xs text-gray-400 mb-2">
                prediction_error={Number(substrateState.metrics.language_prediction_error ?? 0).toFixed(3)} |{" "}
                prediction_accuracy={Number(substrateState.metrics.prediction_accuracy ?? 0).toFixed(3)} |{" "}
                transitions={substrateState.metrics.transitions ?? 0}
              </div>
            )}
            {Array.isArray(substrateState.symbols) && substrateState.symbols.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {substrateState.symbols.slice(0, 40).map((s: any) => (
                  <span
                    key={s.symbol}
                    className="px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-2xs text-gray-300"
                    title={`${s.language}:${s.symbol} · conf ${s.confidence.toFixed(2)} · freq ${s.frequency}`}
                  >
                    {s.symbol}
                    <span className="text-gray-500 ml-1">{Object.entries(s.grammatical_roles ?? {})[0]?.[0] ?? "?"}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}