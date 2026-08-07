import { useLanguage } from "../contexts/LanguageContext";

export default function HowTo() {
  const { t } = useLanguage();
  const s = t.howto.sections;
  const c = t.howto.contents;

  const sections = [
    { title: s.idea, content: c.idea },
    { title: s.sistemaMatematico, content: "", system: true },
    { title: s.modelloMatematico, content: "", formula: true },
    { title: s.neuroni, content: c.neuroni },
    { title: s.embedding, content: c.embedding },
    { title: s.cicloRisposta, content: c.cicloRisposta },
    { title: s.apprendimento, content: c.apprendimento },
    { title: s.pruning, content: c.pruning },
    { title: s.metaNetwork, content: c.metaNetwork },
    { title: s.memoria, content: c.memoria },
    { title: s.identita, content: c.identita },
    { title: s.selfTraining, content: c.selfTraining },
    { title: s.neuralLM, content: c.neuralLM },
    { title: s.scannerWeb, content: c.scannerWeb },
    { title: s.fileParser, content: c.fileParser },
    { title: s.hci, content: c.hci },
    { title: s.comandi, content: c.comandi },
    { title: s.cogstate, content: c.cogstate },
    { title: s.cei, content: c.cei },
    { title: s.level9, content: c.level9 },
    { title: s.kacf, content: c.kacf },
    { title: s.dcf, content: c.dcf },
    { title: s.ccsf, content: c.ccsf },
    { title: s.aeml, content: c.aeml },
    { title: s.stack, content: "", stack: [
      { label: t.howto.stack.backend, value: t.howto.stack.backendVal },
      { label: t.howto.stack.frontend, value: t.howto.stack.frontendVal },
      { label: t.howto.stack.apiDocs, value: t.howto.stack.apiDocsVal },
      { label: t.howto.stack.persistenza, value: t.howto.stack.persistenzaVal },
      { label: t.howto.stack.container, value: t.howto.stack.containerVal },
      { label: t.howto.stack.cicd, value: t.howto.stack.cicdVal },
    ] },
    { title: s.semanticLanguage, content: "", semantic: true },
    { title: s.piattaforma, content: "", platform: true },
    { title: s.fileStruttura, content: "", filestructure: true },
  ];

  return (
    <>
      <style>{`
        @media print {
          body { background: white !important; color: black !important; }
          .howto-container { overflow: visible !important; height: auto !important; background: white !important; }
          .glass, .bg-gray-800\\/40, .bg-gray-800\\/60 { background: #f5f5f5 !important; border: 1px solid #ddd !important; border-radius: 8px !important; }
          .bg-dark-light { background: #eee !important; }
          .text-primary { color: #2563eb !important; }
          .text-secondary { color: #7c3aed !important; }
          .text-gray-300, .text-gray-400, .text-gray-500 { color: #333 !important; }
          .text-gray-500 { color: #666 !important; }
          .border-white\\/5, .border-gray-700\\/50 { border-color: #ddd !important; }
          .border-primary\\/20 { border-color: #2563eb40 !important; }
          .border-secondary\\/20 { border-color: #7c3aed40 !important; }
          .bg-primary\\/5 { background: #2563eb10 !important; }
          .bg-secondary\\/5 { background: #7c3aed10 !important; }
          ::-webkit-scrollbar { display: none !important; }
          * { overflow: visible !important; }
          @page { margin: 1.5cm; }
        }
      `}</style>
    <div className="min-h-screen bg-gray-900 text-white p-4 md:p-6 howto-container">
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-slate-500 to-gray-600 flex items-center justify-center text-sm font-bold">?</div>
          <div>
            <h1 className="text-xl font-bold">How To</h1>
            <p className="text-xs text-gray-400">Usage Guide</p>
          </div>
          <button
            onClick={() => window.print()}
            className="ml-auto px-3 py-1.5 rounded text-xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors print:hidden"
          >
            {t.howto.exportPdf}
          </button>
        </div>
      </div>

      {sections.map((s, i) => (
        <div key={i} className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50">
          <h3 className="text-sm font-semibold text-primary mb-2">{s.title}</h3>
          {s.system && (
            <div className="space-y-3 text-xs text-gray-300 leading-relaxed font-mono">
              <p className="text-gray-400">{t.howto.system}</p>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">1. Evoluzione dello stato globale</p>
                <p>S(t+1) = F( S(t), X(t), E(t), D(t), σ(t), C<sub>h</sub>(t), B(t) )</p>
                <p className="text-gray-500">Lo stato del sistema al tempo t+1 è funzione dello stato corrente, dell'input, dell'errore, del dubbio, dello stress, della decisione di cambiamento e del budget.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">2. Dinamica della rete neurale</p>
                <p>G(t) = ( N(t), C(t) ) &nbsp;→&nbsp; G(t+1) ≠ G(t)</p>
                <p>N(t+1) = N(t) + Nascite(Errore, Dubbio) − Morti(Utilità)</p>
                <p className="text-gray-500">La rete cambia struttura: nascono nuovi neuroni quando errore o dubbio sono alti, muoiono quando la loro utilità scende sotto soglia.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">3. Plasticità sinaptica</p>
                <p>C(t+1) = F<sub>C</sub>( C(t), Errore, Dubbio, Esperienza )</p>
                <p>U<sub>ij</sub> &gt; τ → rafforzamento &nbsp;|&nbsp; U<sub>ij</sub> &lt; τ → eliminazione</p>
                <p className="text-gray-500">Le connessioni si creano, rafforzano o eliminano in base alla loro utilità, guidate da errore ed esperienza.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">4. Decisione di cambiamento (Meta-Rete)</p>
                <p>C<sub>h</sub>(t) = F<sub>MRE</sub>( E, D, σ, P, B )</p>
                <p>C<sub>h</sub>(t) = E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1</p>
                <p className="text-gray-500">La Meta-Rete non risponde alle domande: decide se, quanto e con che risorse evolvere.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">5. Budget computazionale adattivo</p>
                <p>B<sub>e</sub>(t) = C<sub>h</sub>(t) · B(t)</p>
                <p>ΔJ = J<sub>vecchio</sub> − J<sub>nuovo</sub> &nbsp;|&nbsp; ΔJ &gt; Costo → cambiamento</p>
                <p className="text-gray-500">Il sistema alloca risorse proporzionalmente al cambiamento necessario e lo esegue solo se il beneficio supera il costo.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">6. Identità temporale</p>
                <p>I(t+1) = (1 − μ) · I(t) + μ · Z(t)</p>
                <p>μ(t) = μ<sub>0</sub> + k · σ(t) &nbsp;|&nbsp; μ ≪ 1 normalmente, μ → μ<sub>critico</sub> se E &gt; 0.6</p>
                <p className="text-gray-500">L'identità evolve lentamente di default; accelera solo in condizioni critiche, mantenendo coerenza temporale.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">7. Apprendimento per esperienza</p>
                <p>Esperienza(t) = ( Percezione, Azione, Conseguenza, Errore, Dubbio, Adattamento )</p>
                <p>S(t+1) = F( S(t), Q(t), E(t) ) &nbsp;|&nbsp; Q(t) = (contenuto, novità, complessità, intenzione)</p>
                <p className="text-gray-500">Ogni interazione è un'esperienza completa che aggiorna memoria, rete e identità.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">8. Stress evolutivo e resilienza</p>
                <p>σ(t) = |E(t) − E(t−1)| · 2.0 + tasso_domande · 0.1</p>
                <p>Esplorazione ∝ D(t) &nbsp;|&nbsp; Intelligenza = F(Relazioni, Memoria, Adattamento)</p>
                <p className="text-gray-500">Lo stress aumenta la plasticità. L'intelligenza del sistema dipende dall'organizzazione, non dal numero di neuroni.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">9. Linguaggio semantico evolutivo</p>
                <p>L: C → S &nbsp;&nbsp;(dallo spazio concettuale ai simboli linguistici)</p>
                <p>Meaning(t+1) = Meaning(t) + Experience &nbsp;|&nbsp; Parola ≠ Significato</p>
                <p className="text-gray-500">Il significato emerge dall'esperienza, non da un dizionario statico. Ogni parola è collegata a un concetto nello spazio K=(C,R).</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">10. Spazio concettuale K=(C,R)</p>
                <p>K = (C, R) &nbsp;|&nbsp; C = concetti con vettore, R = relazioni binarie</p>
                <p>NewConcept = Cluster(Experience, threshold) &nbsp;|&nbsp; sim(c₁,c₂) = cos(v₁,v₂) × confidenza</p>
                <p className="text-gray-500">Ogni concetto ha posizione vettoriale, collegamenti semantici, esperienza associata e livello di astrazione.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">11. Compressione cognitiva (simboli interni)</p>
                <p>InternalSymbol ↔ HumanLanguage &nbsp;|&nbsp; Compressione = Info / Simbolo</p>
                <p>Pensiero ≠ Linguaggio: AEON elabora concetti senza parole, traduce su richiesta.</p>
                <p className="text-gray-500">Un simbolo interno AEON:X può rappresentare molte esperienze, relazioni e proprietà in forma compatta.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">12. Multilinguismo concettuale</p>
                <p>Concept → {'{'}Symbol₁, Symbol₂, ..., Symbolₙ{'}'} &nbsp;|&nbsp; concetto indipendente dalla lingua</p>
                <p className="text-gray-500">Uno stesso concetto ha rappresentazioni linguistiche diverse (cane, dog, chien) senza duplicare il significato.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">13. Pipeline comprensione semantica</p>
                <p>Frase → Analisi grammaticale → Estrazione concetti → Attivazione rete neurale → Recupero memoria → Costruzione significato</p>
                <p className="text-gray-500">La comprensione dipende da Context + Memory + Experience, non solo dal dizionario.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">14. Metriche linguistiche</p>
                <p>SC = semantic_comprehension &nbsp;|&nbsp; LC = language_coherence &nbsp;|&nbsp; CG = concept_growth</p>
                <p>LE = linguistic_evolution &nbsp;|&nbsp; SL = symbol_link (mappatura concetti a simboli linguistici)</p>
                <p className="text-gray-500">Cinque metriche monitorano l'evoluzione linguistica complessiva del sistema.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">15. Cognitive State globale S(t)</p>
                <p>S(t) = {'{'}N, M, C, L, W, I, G, A, E{'}'}</p>
                <p>S(t+1) = F( S(t), Experience )</p>
                <p className="text-gray-500">Stato unificato: N=rete neurale, M=memoria, C=concetti, L=linguaggio, W=world model, I=identità, G=obiettivi, A=autonomia, E=esperienza. Aggiornato ad ogni ciclo cognitivo.</p>
              </div>

              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 space-y-2">
                <p className="text-primary font-semibold">16. Cognitive Evolution Index (CEI)</p>
                <p>CEI = w₁K + w₂R + w₃A + w₄L + w₅I + w₆C + w₇S</p>
                <p>K=conoscenza, R=ragionamento, A=autonomia, L=linguaggio</p>
                <p>I=identità, C=creatività, S=stabilità &nbsp;|&nbsp; wᵢ pesi normalizzati</p>
                <p className="text-gray-500">Indice composito che misura l'evoluzione cognitiva globale. Calcolato nel CognitiveValidationFramework e integrato in tutti i report.</p>
              </div>

              <p className="text-center text-primary font-semibold text-sm py-2 border border-primary/20 rounded-lg bg-primary/5 mt-2">
                Perceive → Understand → Conceptualize → Reason → Act → Reflect → Evolve
              </p>
            </div>
          )}
          {s.formula && (
            <div className="space-y-3 text-xs text-gray-300 leading-relaxed font-mono">
              <p className="text-center text-primary font-semibold text-sm py-2 border border-primary/20 rounded-lg bg-primary/5">
                S(t+1) = F( S(t), X(t), E(t), D(t), σ(t), C_h(t), B(t) )
              </p>
              <div className="grid grid-cols-2 gap-2">
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">S(t)</span> = {t.howto.formulaVars.S}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">X(t)</span> = {t.howto.formulaVars.X}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">E(t)</span> = {t.howto.formulaVars.E}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">D(t)</span> = {t.howto.formulaVars.D}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">σ(t)</span> = {t.howto.formulaVars.sigma}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2">
                  <span className="text-primary">C_h(t)</span> = {t.howto.formulaVars.Ch}
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2 col-span-2">
                  <span className="text-primary">B(t)</span> = {t.howto.formulaVars.B}
                </div>
              </div>
              <p className="text-gray-400 pt-1">Calcolo di C_h(t) nella Meta-Rete:</p>
              <p className="text-center text-secondary font-semibold text-sm py-2 border border-secondary/20 rounded-lg bg-secondary/5">
                C_h(t) = E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1
              </p>
              <p className="text-gray-400">Se C_h(t) &gt; 0.15 si attiva l'evoluzione. Il budget allocato è Bₑ(t) = C_h(t)·B(t). L'identità si aggiorna come I(t+1) = (1−μ)·I(t) + μ·Z(t).</p>
            </div>
          )}
          {s.content && <p className="text-xs text-gray-300 leading-relaxed">{s.content}</p>}
          {s.stack && (
            <div className="grid grid-cols-2 gap-2 mt-2">
              {s.stack.map((item, j) => (
                <div key={j} className="flex gap-2 text-xs">
                  <span className="text-gray-500 shrink-0">{item.label}:</span>
                  <span className="text-gray-300">{item.value}</span>
                </div>
              ))}
            </div>
          )}
          {s.semantic && (
            <div className="space-y-3 text-xs text-gray-300 leading-relaxed">
              <p>{t.howto.contents.semantic}</p>
              <p className="text-center text-sm text-primary font-mono py-2 border border-primary/20 rounded-lg bg-primary/5">
                Esperienza → Concetto → Significato → Simbolo
              </p>
              <p className="text-gray-400">Parola ≠ Significato — il linguaggio è manifestazione della cognizione, non il motore. L: C → S (dallo spazio concettuale ai simboli linguistici).</p>

              <div className="grid grid-cols-1 gap-2 mt-2">
                <div className="bg-gray-800/60 rounded-lg p-2 border border-gray-700/50">
                  <span className="text-primary font-semibold">SemanticLanguageEngine</span>
                  <p className="text-gray-500">Apprendimento significato, comprensione, generazione, evoluzione semantica. <code className="text-[10px]">understand_sentence()</code>, <code className="text-[10px]">learn_semantic_meaning()</code>, <code className="text-[10px]">generate_sentence()</code>.</p>
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2 border border-gray-700/50">
                  <span className="text-primary font-semibold">ConceptSpace K=(C,R)</span>
                  <p className="text-gray-500">Spazio concettuale interno: concetti con posizione vettoriale, relazioni, ricerca semantica, clustering esperienze, creazione simboli interni.</p>
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2 border border-gray-700/50">
                  <span className="text-primary font-semibold">InternalRepresentation</span>
                  <p className="text-gray-500">Simboli interni AEON per compressione cognitiva. Pensiero ≠ Linguaggio: AEON elabora concetti senza parole, traduce in linguaggio umano su richiesta.</p>
                </div>
                <div className="bg-gray-800/60 rounded-lg p-2 border border-gray-700/50">
                  <span className="text-primary font-semibold">MultilingualMapper</span>
                  <p className="text-gray-500">Multilinguismo concettuale: concetto centrale indipendente dalla lingua, parole come rappresentazioni linguistiche (cane / dog / chien → stesso concetto).</p>
                </div>
              </div>

              <div className="mt-2">
                <p className="text-gray-400 font-semibold mb-1">Metriche linguistiche:</p>
                <div className="grid grid-cols-5 gap-1">
                  {[
                    { label: "SC", desc: "Semantic Comprehension" },
                    { label: "LC", desc: "Language Coherence" },
                    { label: "CG", desc: "Concept Growth" },
                    { label: "LE", desc: "Linguistic Evolution" },
                    { label: "SL", desc: "Symbol Link" },
                  ].map((m) => (
                    <div key={m.label} className="bg-gray-800/60 rounded p-1 text-center">
                      <span className="text-primary font-mono text-sm">{m.label}</span>
                      <p className="text-[9px] text-gray-500">{m.desc}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="mt-2">
                <p className="text-gray-400 font-semibold mb-2">Endpoint API:</p>
                <div className="flex flex-wrap gap-1">
                  {[
                    "understand", "generate", "learn", "state", "evolution",
                    "concept-space", "create-internal-symbol", "internal-symbols",
                    "translate-concept", "reflection", "metrics",
                    "neural-activate", "reason", "reflect",
                  ].map((ep) => (
                    <span key={ep} className="px-2 py-0.5 rounded bg-primary/10 text-primary text-[9px] border border-primary/20">
                      /semantic-language/{ep}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}
          {s.platform && (
            <div className="space-y-2 text-xs text-gray-300 leading-relaxed font-mono">
              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 whitespace-pre overflow-x-auto text-[10px] leading-5">
{`┌──────────────────────────────────────────────────────────────────┐
│                        UTENTE (Browser)                          │
│            Chat · Dashboard · Web Scanner · Files                │
└─────────────────────────────┬───────────────────────────────────┘
                              │  HTTP/WS (localhost:8000)
┌─────────────────────────────▼───────────────────────────────────┐
│                     FASTAPI BACKEND (Python 3.14)                 │
│                                                                   │
│  ┌───────────┐  ┌───────────┐  ┌───────────┐  ┌───────────────┐ │
│  │  Routes    │  │  Engine    │  │  Memory    │  │  Persistence  │ │
│  │  (API)     │  │ (Neurale)  │  │(Evolutiva) │  │ (JSON + vault)│ │
│  └───────────┘  └───────────┘  └───────────┘  └───────────────┘ │
│                                                                   │
│  ┌───────────────────────────────────────────────────────────┐   │
│  │               MODULI COGNITIVI                               │   │
│  │  Linguaggio · Concetti · Ragionamento · World Model         │   │
│  │  Curiosità · Simulazione · Autonomia · Identità              │   │
│  │  Riflessione · Allineamento · Coerenza · Substrate           │   │
│  │  Semantic Language · Concept Space · Internal Symbols        │   │
│  │  Multilingual Mapper · Language Evolution · KACF (11 fasi)   │   │
│  ├───────────────────────────────────────────────────────────┤   │
│  │               LIVELLO 9 — EVOLUTION COGNITIVA                │   │
│  │  NeuralPopulation · ConceptSpaceEngine · LangEvolution       │   │
│  │  SelfOrganization · CollectiveIntelligence · CognitiveState   │   │
│  ├───────────────────────────────────────────────────────────┤   │
│  │               HCI — INTERFACCIA UMANA                         │   │
│  │  UserModel · UserCognitiveInterface · ExplanationEngine       │   │
│  │  Intent Understanding · Context Manager · Feedback            │   │
│  ├───────────────────────────────────────────────────────────┤   │
│  │               DCF — DISTRIBUTED COGNITIVE FABRIC              │   │
│  │  PeerRegistry · Discovery · TrustEngine · NetworkManager      │   │
│  │  KnowledgeExchange · EventBus · Sync · Metrics · Security     │   │
│  │               ┌──────────────────────────────┐               │   │
│  │               │  CCSF — CYBERSECURITY         │               │   │
│  │               │  PKI · IDS · ThreatDetect     │               │   │
│  │               │  Sandbox · Audit · Policy     │               │   │
│  │               └──────────────────────────────┘               │   │
│  │               ┌──────────────────────────────┐               │   │
│  │               │  AEML — EVOLUTION MANAGEMENT  │               │   │
│  │               │  AERI · Certificate · Export   │               │   │
│  │               │  Vault · Compatibility · Audit │               │   │
│  │               └──────────────────────────────┘               │   │
│  ├───────────────────────────────────────────────────────────┤   │
│  │               RUNTIME                                        │   │
│  │  CognitiveRuntime · NeuralScheduler · NeuralMessageBus       │   │
│  │  InternalThoughtEngine · Evolution Cycle (60s)               │   │
│  └───────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘`}
              </div>
              <div className="grid grid-cols-3 gap-2 mt-2">
                {[
                  { label: "Frontend", value: "Next.js 14, React 18, TypeScript, TailwindCSS, Recharts, Three.js (R3F)" },
                  { label: "Backend", value: "Python 3.14, FastAPI, NumPy, httpx, PyNaCl" },
                  { label: "Persistenza", value: "JSON (state.json) + vault AEML (.aeon) + DCF peer data" },
                ].map((item) => (
                  <div key={item.label} className="bg-gray-800/60 rounded-lg p-2 text-center">
                    <span className="text-primary font-semibold">{item.label}</span>
                    <p className="text-gray-500 mt-1">{item.value}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
          {s.filestructure && (
            <div className="space-y-2 text-xs text-gray-300 leading-relaxed font-mono">
              <div className="bg-gray-800/40 rounded-lg p-4 border border-gray-700/50 whitespace-pre-wrap overflow-x-auto text-[10px] leading-5">
{`AEON/
├── backend/
│   ├── api/
│   │   ├── routes/                      — Moduli route per dominio
│   │   │   ├── aeml.py                  — AEML API (16 endpoints)
│   │   │   ├── ccsf.py                  — CCSF security API
│   │   │   ├── kacf.py                  — KACF knowledge pipeline API
│   │   │   └── auth.py                  — Auth endpoints
│   │   └── routes.py                    (legacy, 151 routes)
│   ├── core/
│   │   ├── cognitive_engine.py          — Rete neurale principale
│   │   ├── cognitive_runtime.py         (409 r) — Ciclo continuo
│   │   ├── state_manager.py             (594 r) — AEONState, init, persist
│   │   ├── persistence.py               (1031 r) — save/load JSON
│   │   ├── semantic_language_engine.py  (580 r) — Motore semantico evolutivo
│   │   ├── kacf_engine.py               — Pipeline conoscenza 11 fasi
│   │   ├── auth.py                      — JWT auth, registrazione, login
│   │   ├── dcf/                         — Distributed Cognitive Fabric
│   │   │   ├── distributed_cognition_engine.py  — Orchestratore DCF
│   │   │   ├── peer_registry.py         — Registro peer
│   │   │   ├── peer_discovery.py        — Scoperta peer
│   │   │   ├── trust_engine.py          — Trust scoring
│   │   │   ├── network_manager.py       — Trasporto HTTP/WS
│   │   │   ├── knowledge_exchange_engine.py  — Scambio artefatti
│   │   │   ├── distributed_event_bus.py — Bus eventi pub/sub
│   │   │   ├── distributed_sync_scheduler.py — Sincronizzazione
│   │   │   ├── distributed_metrics.py   — Metriche
│   │   │   ├── distributed_configuration.py  — Profili runtime
│   │   │   ├── remote_state_manager.py  — Stato remoto peer
│   │   │   ├── security.py              — Firma HMAC messaggi
│   │   │   ├── network_security.py      — Rate limiter, ACL
│   │   │   ├── artifact_serializer.py   — Serializzazione JSON/gzip
│   │   │   ├── artifact_validator.py    — Validazione artefatti
│   │   │   ├── persistence.py           — Salvataggio DCF
│   │   │   ├── ccsf/                    — Cognitive Cyber-Security
│   │   │   │   ├── engine.py, identity.py, signing.py
│   │   │   │   ├── anti_replay.py, artifact_security.py
│   │   │   │   ├── trust.py, sandbox.py, threat.py
│   │   │   │   ├── ids.py, audit.py, policy.py
│   │   │   └── aeml/                    — Evolution Management
│   │   │       ├── engine.py, aeri.py, certificate.py
│   │   │       ├── export_manager.py, vault_manager.py
│   │   │       ├── audit.py, compatibility.py, adapter.py
│   │   └── ... (60+ moduli cognitivi)
│   ├── models/                          — Modelli dati
│   ├── tests/
│   │   ├── test_aeml.py                 (57 test) — AEML
│   │   ├── test_ccsf.py                 (75 test) — CCSF
│   │   ├── test_language_engine.py      — Language
│   │   ├── test_semantic_language_engine.py  (20 test)
│   │   ├── test_hci.py                  (31 test)
│   │   ├── test_convergence.py          (45 test)
│   │   └── test_kacf.py, test_fabric.py, test_cmc.py, ...
│   ├── services/                        — Interfacce servizio
│   └── requirements.txt
├── frontend/
│   ├── pages/
│   │   ├── index.tsx                    — Home (tab switcher)
│   │   ├── login.tsx                    — Pagina login
│   │   └── dcf/                         — Pagine DCF
│   ├── components/
│   │   ├── aeml/                        — Evolution Center (7 componenti)
│   │   │   ├── EvolutionCenter.tsx, EvolutionMeter.tsx
│   │   │   ├── CognitiveParameters.tsx, ExportStatus.tsx
│   │   │   ├── AeonVault.tsx, AeonFileExplorer.tsx
│   │   │   └── AeonEvolutionAPI.ts
│   │   ├── dcf/                         — DCF dashboard
│   │   ├── kacf/                        — (in locale)
│   │   ├── CognitiveEvolutionDashboard.tsx — Level 9
│   │   ├── AeonInterface.tsx            — UI cognitiva
│   │   ├── NeuralNetwork3D.tsx          — Rete 3D (Three.js)
│   │   ├── HowTo.tsx                    — Questa guida
│   │   └── ... (20+ componenti)
│   └── styles/globals.css
├── docker-compose.yml
└── .github/workflows/                   — CI/CD (pytest + ruff + coverage)`}
              </div>
              <p className="text-gray-500 mt-1">
                Totale backend: ~58.000 righe · Frontend: ~40+ componenti · <span className="text-green-400">157+ test passanti</span>
              </p>
            </div>
          )}
        </div>
      ))}
    </div>
    </>
  );
}
