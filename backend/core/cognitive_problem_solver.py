"""Cognitive Problem Solver (CPS) — orchestratore cognitivo del problem solving.

Il CPS NON è un nuovo Knowledge Engine e NON sostituisce il Reasoning Engine:
è un orchestratore che coordina i moduli esistenti per affrontare problemi
complessi:

    Problem Input
            ↓
    Problem Understanding
            ↓
    Abstract Reasoning Layer
            ↓
    Hypothesis Generator
            ↓
    World Model Simulation
            ↓
    Reasoning Engine
            ↓
    Executive Decision
            ↓
    Validation
            ↓
    Learning

Regola fondamentale: il CPS non scrive MAI direttamente nel Knowledge Graph.
Ogni soluzione segue il ciclo cognitivo:

    Ipotesi → Candidate Solution → Validazione → Conoscenza consolidata

Solo soluzioni validate possono alimentare: Knowledge Graph (via CKS),
memoria episodica, reasoning memory e plasticità neurale.

Il CPS coordina (mai duplica) i seguenti moduli:
  - Abstract Reasoning Layer  (pattern, principi, analogie, strutture)
  - World Model               (simulazione degli esiti)
  - Reasoning Engine          (verifica di coerenza logica)
  - Executive Decision        (selezione della strategia migliore)
  - Candidate Knowledge Store (candidati in attesa di validazione)
  - Episodic / Reasoning Memory e Neural Plasticity (apprendimento validato)

Ogni modulo dipendenza è opzionale: senza di esso il CPS opera in modalità
euristica autonoma, ma l'orchestrazione completa avviene quando i moduli sono
forniti (wiring in StateManager).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")


# ── Problem Understanding Layer (in modulo dedicato) ─────────────────────────
from core.problem_understanding import (  # noqa: E402  (after logging setup)
    ProblemRepresentation,
    ProblemType,
    ProblemUnderstandingLayer,
    classify_problem_type,  # noqa: F401  (re-export per alias ProblemProfile/type)
)

# alias retro-compatibile (il CPS usava storicamente "ProblemProfile")
ProblemProfile = ProblemRepresentation


# ── Risultato di simulazione (World Model) ──────────────────────────────────
@dataclass
class SimulationResult:
    hypothesis_id: str
    expected_effects: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    benefits: List[str] = field(default_factory=list)
    secondary_consequences: List[str] = field(default_factory=list)
    success_probability: float = 0.5
    risk_score: float = 0.0
    benefit_score: float = 0.0
    model_entities: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.success_probability = max(0.0, min(1.0, float(self.success_probability)))
        self.risk_score = max(0.0, min(1.0, float(self.risk_score)))
        self.benefit_score = max(0.0, min(1.0, float(self.benefit_score)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "effetti_previsti": self.expected_effects[:10],
            "rischi": self.risks[:10],
            "benefici": self.benefits[:10],
            "conseguenze_secondarie": self.secondary_consequences[:10],
            "probabilita_successo": round(self.success_probability, 3),
            "punteggio_rischio": round(self.risk_score, 3),
            "punteggio_beneficio": round(self.benefit_score, 3),
            "rapporto_rischio_beneficio": self.risk_benefit_ratio(),
            "entita_modello": self.model_entities[:10],
        }

    def risk_benefit_ratio(self) -> float:
        """Rapporto rischio/beneficio: <1 favorevole, >1 sfavorevole."""
        benefit = max(self.benefit_score, 1e-3)
        return round(max(0.0, min(5.0, self.risk_score / benefit)), 3)

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "SimulationResult | None":
        if not isinstance(data, dict) or not data.get("hypothesis_id"):
            return None
        try:
            return cls(
                hypothesis_id=str(data["hypothesis_id"]),
                expected_effects=[str(e) for e in (data.get("effetti_previsti") or [])][:10],
                risks=[str(r) for r in (data.get("rischi") or [])][:10],
                benefits=[str(b) for b in (data.get("benefici") or [])][:10],
                secondary_consequences=[str(c) for c in (data.get("conseguenze_secondarie") or [])][:10],
                success_probability=float(data.get("probabilita_successo", 0.5)),
                risk_score=float(data.get("punteggio_rischio", 0.0)),
                benefit_score=float(data.get("punteggio_beneficio", 0.0)),
                model_entities=[str(e) for e in (data.get("entita_modello") or [])][:10],
            )
        except (TypeError, ValueError):
            return None


# ── Registro di apprendimento per problema (Prompt 6) ────────────────────────
@dataclass
class ProblemRecord:
    """Registro strutturato di un problema risolto (o fallito).

    Cattura la rappresentazione iniziale, le ipotesi generate, le simulazioni,
    la soluzione scelta, l'esito, gli errori, la motivazione del successo o del
    fallimento e i miglioramenti individuati. Viene creato SOLO al momento della
    validazione di un esito: non esiste apprendimento pre-validazione.
    """
    problem_id: str
    rappresentazione_iniziale: Dict[str, Any] = field(default_factory=dict)
    ipotesi_generate: List[Dict[str, Any]] = field(default_factory=list)
    simulazioni: List[Dict[str, Any]] = field(default_factory=list)
    soluzione_scelta: Dict[str, Any] = field(default_factory=dict)
    esito: Optional[float] = None
    validated: bool = False
    errori: List[str] = field(default_factory=list)
    motivazione: str = ""
    miglioramenti: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "problem_id": self.problem_id,
            "rappresentazione_iniziale": self.rappresentazione_iniziale,
            "ipotesi_generate": self.ipotesi_generate[:20],
            "simulazioni": self.simulazioni[:20],
            "soluzione_scelta": self.soluzione_scelta,
            "esito": round(self.esito, 3) if self.esito is not None else None,
            "validated": self.validated,
            "errori": self.errori[:10],
            "motivazione": self.motivazione,
            "miglioramenti": self.miglioramenti[:10],
            "timestamp": round(self.timestamp, 3),
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ProblemRecord | None":
        if not isinstance(data, dict) or not data.get("problem_id"):
            return None
        try:
            return cls(
                problem_id=str(data["problem_id"]),
                rappresentazione_iniziale=dict(data.get("rappresentazione_iniziale") or {}),
                ipotesi_generate=[dict(h) for h in (data.get("ipotesi_generate") or []) if isinstance(h, dict)],
                simulazioni=[dict(s) for s in (data.get("simulazioni") or []) if isinstance(s, dict)],
                soluzione_scelta=dict(data.get("soluzione_scelta") or {}),
                esito=float(data["esito"]) if data.get("esito") is not None else None,
                validated=bool(data.get("validated", False)),
                errori=[str(e) for e in (data.get("errori") or [])][:10],
                motivazione=str(data.get("motivazione", "")),
                miglioramenti=[str(m) for m in (data.get("miglioramenti") or [])][:10],
                timestamp=float(data.get("timestamp", time.time())),
            )
        except (TypeError, ValueError):
            return None


# ── Ipotesi di soluzione (candidate solution) ────────────────────────────────
@dataclass
class SolutionHypothesis:
    hypothesis: str
    origin: str
    confidence: float
    problem_id: str
    strategy: str = ""
    status: str = "candidate"           # candidate | validated | rejected
    requires_validation: bool = True
    principles: List[str] = field(default_factory=list)
    analogies: List[str] = field(default_factory=list)
    simulation: Optional[Dict[str, Any]] = None
    reasoning_confidence: float = 0.0
    outcome: Optional[float] = None
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    benefit_score: float = 0.0
    risk_score: float = 0.0
    utility_score: float = 0.0
    rank: Optional[int] = None

    def __post_init__(self) -> None:
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.reasoning_confidence = max(0.0, min(1.0, float(self.reasoning_confidence)))
        self.benefit_score = max(0.0, min(1.0, float(self.benefit_score)))
        self.risk_score = max(0.0, min(1.0, float(self.risk_score)))
        self.utility_score = max(0.0, min(1.0, float(self.utility_score)))

    def to_dict(self) -> Dict[str, Any]:
        """Rappresentazione richiesta (spec §generazione ipotesi)."""
        return {
            "hypothesis": self.hypothesis,
            "origin": self.origin,
            "confidence": round(self.confidence, 3),
            "status": self.status,
            "requires_validation": self.requires_validation,
            "id": self.id,
            "strategy": self.strategy,
            "problem_id": self.problem_id,
            "principles": self.principles[:8],
            "analogies": self.analogies[:8],
            "simulation": self.simulation,
            "reasoning_confidence": round(self.reasoning_confidence, 3),
            "outcome": round(self.outcome, 3) if self.outcome is not None else None,
            "benefit_score": round(self.benefit_score, 3),
            "risk_score": round(self.risk_score, 3),
            "utility_score": round(self.utility_score, 3),
            "rank": self.rank,
            "created_at": round(self.created_at, 3),
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "SolutionHypothesis | None":
        if not isinstance(data, dict) or not data.get("hypothesis"):
            return None
        try:
            return cls(
                hypothesis=str(data["hypothesis"])[:500],
                origin=str(data.get("origin", "pattern abstraction"))[:100],
                confidence=float(data.get("confidence", 0.5)),
                problem_id=str(data.get("problem_id", ""))[:50],
                strategy=str(data.get("strategy", ""))[:300],
                status=str(data.get("status", "candidate")),
                requires_validation=bool(data.get("requires_validation", True)),
                principles=[str(p) for p in (data.get("principles") or [])][:8],
                analogies=[str(a) for a in (data.get("analogies") or [])][:8],
                simulation=data.get("simulation") if isinstance(data.get("simulation"), dict) else None,
                reasoning_confidence=float(data.get("reasoning_confidence", 0.0)),
                outcome=float(data["outcome"]) if data.get("outcome") is not None else None,
                created_at=float(data.get("created_at", time.time())),
                id=str(data.get("id", uuid.uuid4().hex[:12])),
                benefit_score=float(data.get("benefit_score", 0.0)),
                risk_score=float(data.get("risk_score", 0.0)),
                utility_score=float(data.get("utility_score", 0.0)),
                rank=int(data["rank"]) if data.get("rank") is not None else None,
            )
        except (TypeError, ValueError):
            return None


# ── Hypothesis Generator ─────────────────────────────────────────────────────
class HypothesisGenerator:
    """Genera più strategie di soluzione alternative (candidate solutions).

    Ogni soluzione resta una Candidate Solution fino alla validazione.
    Combina: principi e analogie dell'ARL + template per tipologia di problema.
    """

    # template di strategia per tipologia di problema
    STRATEGY_TEMPLATES: Dict[str, List[Dict[str, str]]] = {
        ProblemType.LOGICAL.value: [
            {"strategy": "deduzione per casi",
             "desc": "Costruire una tavola di verità e valutare i casi possibili."},
            {"strategy": "inferenza modus tollens",
             "desc": "Verificare la negazione della conclusione per invalidare l'ipotesi."},
            {"strategy": "riduzione all'assurdo",
             "desc": "Assumere il falso e mostrare una contraddizione."},
        ],
        ProblemType.MATHEMATICAL.value: [
            {"strategy": "modellizzazione algebrica",
             "desc": "Tradurre il problema in equazioni e risolverle."},
            {"strategy": "scomposizione incrementale",
             "desc": "Ridurre il problema in sottocasi più semplici."},
            {"strategy": "stima e verifica",
             "desc": "Stimare una soluzione approssimata e verificarla per iterazione."},
        ],
        ProblemType.PLANNING.value: [
            {"strategy": "decomposizione in sotto-obiettivi",
             "desc": "Scomporre l'obiettivo finale in passi ordinati."},
            {"strategy": "ricerca in profondità",
             "desc": "Esplorare sistematicamente le sequenze di azioni possibili."},
            {"strategy": "pianificazione inversa",
             "desc": "Partire dall'obiettivo e determinare i prerequisiti a ritroso."},
        ],
        ProblemType.DEBUGGING.value: [
            {"strategy": "isolamento del componente",
             "desc": "Restringere il campo del difetto escludendo i sotto-sistemi sani."},
            {"strategy": "tracciamento causale",
             "desc": "Seguire il flusso dei dati fino all'origine dell'errore."},
            {"strategy": "riproduzione minima",
             "desc": "Costruire un caso minimo che riproduce il difetto."},
        ],
        ProblemType.DECISION.value: [
            {"strategy": "matrice di decisione",
             "desc": "Valutare ogni alternativa su criteri ponderati."},
            {"strategy": "analisi costi-benefici",
             "desc": "Confrontare vantaggi e svantaggi attesi di ciascuna opzione."},
            {"strategy": "analisi del rischio",
             "desc": "Preferire la strategia con miglior rapporto rischio/beneficio."},
        ],
        ProblemType.OPTIMIZATION.value: [
            {"strategy": "ricerca locale",
             "desc": "Partire da una soluzione e migliorarla iterativamente."},
            {"strategy": "approccio greedy",
             "desc": "Scegliere ad ogni passo la mossa localmente migliore."},
            {"strategy": "trade-off parametrico",
             "desc": "Identificare il punto di equilibrio tra i parametri in gioco."},
        ],
        ProblemType.COMPLEX_SYSTEM.value: [
            {"strategy": "analisi dei feedback",
             "desc": "Individuare i cicli di retroazione che dominano il sistema."},
            {"strategy": "scomposizione modulare",
             "desc": "Studiare le componenti e le loro interazioni."},
            {"strategy": "pensiero sistemico",
             "desc": "Valutare gli effetti emergenti dell'intero sistema."},
        ],
        ProblemType.CAUSAL.value: [
            {"strategy": "ricerca della causa radice",
             "desc": "Risalire la catena causale fino alla causa originaria."},
            {"strategy": "esperimento di controllo",
             "desc": "Variare un fattore alla volta e osservare gli effetti."},
            {"strategy": "correlazione e controdimensioni",
             "desc": "Valutare se la relazione osservata regge a fattori confondenti."},
        ],
        ProblemType.ABSTRACTION.value: [
            {"strategy": "generalizzazione",
             "desc": "Astrarre il caso specifico in un principio più generale."},
            {"strategy": "trasferimento analogico",
             "desc": "Applicare un pattern noto a un nuovo dominio."},
            {"strategy": "modellizzazione strutturale",
             "desc": "Catturare la struttura invariante dietro i dettagli."},
        ],
        ProblemType.INTERDISCIPLINARY.value: [
            {"strategy": "trasferimento cross-dominio",
             "desc": "Applicare metodi di un dominio a un altro."},
            {"strategy": "sintesi concettuale",
             "desc": "Unire i principi dei diversi domini in un modello unico."},
            {"strategy": "analogia strutturale",
             "desc": "Mappare le strutture comuni tra i domini."},
        ],
        ProblemType.GENERAL.value: [
            {"strategy": "analisi bottom-up",
             "desc": "Partire dai dettagli e costruire la comprensione."},
            {"strategy": "approccio incrementale",
             "desc": "Risolvere per piccoli passi verificabili."},
            {"strategy": "ricerca euristica",
             "desc": "Esplorare più strade e selezionare la più promettente."},
        ],
    }

    def __init__(self, embed_fn: Optional[Callable] = None) -> None:
        self.embed_fn = embed_fn

    def generate(self, profile: ProblemProfile,
                 principles: Optional[List[str]] = None,
                 analogies: Optional[List[str]] = None) -> List[SolutionHypothesis]:
        """Genera le ipotesi di soluzione combinate con principi/analogie ARL."""
        principles = [str(p) for p in (principles or [])][:8]
        analogies = [str(a) for a in (analogies or [])][:8]
        templates = self.STRATEGY_TEMPLATES.get(
            profile.problem_type, self.STRATEGY_TEMPLATES[ProblemType.GENERAL.value])
        hypotheses: List[SolutionHypothesis] = []

        # ipotesi da template di strategia
        base_conf = 0.4 + min(0.15, len(profile.constraints) * 0.03)
        for i, tpl in enumerate(templates):
            hypotheses.append(SolutionHypothesis(
                hypothesis=f"{tpl['desc']}",
                origin="template_strategy",
                confidence=min(0.9, base_conf + i * 0.02),
                problem_id=profile.id,
                strategy=tpl["strategy"],
                principles=principles[:3],
                analogies=analogies[:2],
                requires_validation=True,
            ))

        # ipotesi guidate da principi astratti (ARL)
        for j, principle in enumerate(principles):
            if len(hypotheses) >= 8:
                break
            hypotheses.append(SolutionHypothesis(
                hypothesis=f"Applicare il principio '{principle}' al problema.",
                origin="pattern abstraction",
                confidence=min(0.9, base_conf + 0.1 + j * 0.02),
                problem_id=profile.id,
                strategy=f"applicazione principio: {principle}",
                principles=[principle],
                analogies=analogies[:2],
                requires_validation=True,
            ))

        # ipotesi guidate da analogie (ARL)
        for k, analogy in enumerate(analogies):
            if len(hypotheses) >= 8:
                break
            hypotheses.append(SolutionHypothesis(
                hypothesis=f"Trasferire l'analogia '{analogy}' alla soluzione.",
                origin="analogy transfer",
                confidence=min(0.85, base_conf + 0.05 + k * 0.02),
                problem_id=profile.id,
                strategy=f"trasferimento analogico: {analogy}",
                principles=principles[:2],
                analogies=[analogy],
                requires_validation=True,
            ))
        return hypotheses[:8]


# ── World Model Simulation ───────────────────────────────────────────────────
class WorldModelSimulator:
    """Simula gli effetti delle soluzioni candidate.

    Input concettuale: "cosa succede se applico questa soluzione?"
    Output: effetti previsti, rischi, conseguenze secondarie, probabilità di
    successo. Interroga il World Model per entità note e li integra con
    euristiche per tipologia di problema.
    """

    RISK_TEMPLATES: Dict[str, List[str]] = {
        ProblemType.DEBUGGING.value: [
            "la modifica può introdurre una regressione",
            "la diagnosi può non coprire tutti i punti di guasto",
            "il contesto reale può differire dal caso riprodotto",
        ],
        ProblemType.PLANNING.value: [
            "una dipendenza imprevista può bloccare un passo",
            "l'ordine delle azioni può essere incompatibile",
            "le risorse possono non essere sufficienti",
        ],
        ProblemType.OPTIMIZATION.value: [
            "il massimo locale può non essere il globale",
            "il trade-off può penalizzare un altro criterio",
            "la soluzione può degradare in condizioni limite",
        ],
        ProblemType.DECISION.value: [
            "le alternative non considerate possono risultare migliori",
            "i criteri di valutazione possono essere incompleti",
            "l'incertezza sui dati può falsare la scelta",
        ],
    }

    BENEFIT_TEMPLATES: Dict[str, List[str]] = {
        ProblemType.DEBUGGING.value: [
            "elimina il difetto alla radice",
            "riduce il numero di punti di guasto restanti",
            "migliora la robustezza del sistema",
        ],
        ProblemType.PLANNING.value: [
            "produce una sequenza di azioni chiara ed ordinata",
            "aumenta il controllo sui passi intermedi",
            "riduce lo spreco di risorse",
        ],
        ProblemType.OPTIMIZATION.value: [
            "migliora il valore della funzione obiettivo",
            "riduce costi o tempi rispetto allo stato iniziale",
            "offre un punto di riferimento misurabile",
        ],
        ProblemType.DECISION.value: [
            "esplicita il confronto tra le alternative",
            "fornisce una scelta motivata e riproducibile",
            "aiuta a concentrare le risorse sull'opzione migliore",
        ],
        ProblemType.LOGICAL.value: [
            "riduce l'incertezza sulla validità della conclusione",
            "esplicita le assunzioni sottostanti",
            "permette di scartare casi incoerenti",
        ],
        ProblemType.MATHEMATICAL.value: [
            "produce una soluzione quantitativa verificabile",
            "permette di stimare l'errore della soluzione",
            "generalizza a casi simili",
        ],
        ProblemType.COMPLEX_SYSTEM.value: [
            "coglie gli effetti emergenti del sistema",
            "identifica i feedback dominanti",
            "permette una visione d'insieme stabile",
        ],
        ProblemType.CAUSAL.value: [
            "isola la causa radice del fenomeno",
            "riduce l'incertezza sulla catena causale",
            "permette interventi mirati",
        ],
        ProblemType.ABSTRACTION.value: [
            "estende la soluzione a un principio generale",
            "facilita il trasferimento ad altri domini",
            "semplifica la complessità del caso specifico",
        ],
        ProblemType.INTERDISCIPLINARY.value: [
            "integra metodi di più domini",
            "favorisce soluzioni innovative",
            "arricchisce il modello concettuale",
        ],
        ProblemType.GENERAL.value: [
            "offre una prima risposta esplorabile",
            "riduce lo spazio di ricerca per la soluzione",
            "fornisce un riferimento per l'iterazione",
        ],
    }

    def __init__(self, world_model: Optional[Any] = None) -> None:
        self.world_model = world_model

    def simulate(self, hypothesis: SolutionHypothesis,
                 profile: ProblemProfile) -> SimulationResult:
        effects: List[str] = []
        risks: List[str] = list(self.RISK_TEMPLATES.get(profile.problem_type, []))
        benefits: List[str] = list(self.BENEFIT_TEMPLATES.get(profile.problem_type, []))
        consequences: List[str] = []
        entities: List[str] = []
        success = 0.5 + hypothesis.confidence * 0.25
        extra_risk = 0.0

        # interroga il World Model per le entità note
        if self.world_model is not None:
            try:
                for entity in self._entity_hints(profile):
                    info = self.world_model.query(entity)
                    if info is not None:
                        entities.append(entity)
                        effects.append(
                            f"l'entità '{entity}' nel modello ha "
                            f"confirmation {info.get('confirmation_level', 0):.2f}")
                        if info.get("reliability", 0) < 0.4:
                            risks.append(f"l'entità '{entity}' ha affidabilità bassa")
                            extra_risk += 0.1
                        if info.get("confirmation_level", 0) >= 0.6:
                            benefits.append(
                                f"l'entità '{entity}' è ben confermata nel modello")
            except Exception as exc:
                log.warning("WorldModel.simulate query failed: %s", exc)

        # effetti per tipologia
        if not effects:
            effects.append(
                f"l'applicazione della strategia '{hypothesis.strategy or 'proposta'}' "
                f"produce il risultato atteso con probabilità {success:.2f}")

        # conseguenze secondarie per tipologia
        consequences.append(
            "il processo di risoluzione può richiedere più iterazioni")
        if profile.constraints:
            consequences.append(
                "i vincoli rilevati potrebbero richiedere una revisione della strategia")
        if profile.missing_information:
            consequences.append(
                "le informazioni mancanti possono obbligare a stime intermedie")

        benefit_score = max(0.0, min(1.0, 0.3 + success * 0.4 + hypothesis.confidence * 0.3))
        risk_score = max(0.0, min(1.0, 0.15 + len(risks) * 0.08 + extra_risk))

        return SimulationResult(
            hypothesis_id=hypothesis.id,
            expected_effects=effects[:10],
            risks=risks[:10],
            benefits=benefits[:10],
            secondary_consequences=consequences[:10],
            success_probability=round(max(0.1, min(0.95, success)), 3),
            risk_score=round(risk_score, 3),
            benefit_score=round(benefit_score, 3),
            model_entities=entities[:10],
        )

    def _entity_hints(self, profile: ProblemProfile) -> List[str]:
        hints: List[str] = []
        lowered = profile.description.lower()
        words = profile.description.split()
        for w in words:
            clean = w.strip(" ,.;:()[]{}\"'!?").lower()
            if (len(clean) > 3 and clean.isalpha() and clean not in (
                    "che", "come", "cosa", "perché", "perche", "quando",
                    "dove", "questo", "questa", "essere", "avere", "della",
                    "delle", "degli", "delle", "per", "con", "una", "una")):
                if clean not in hints:
                    hints.append(clean)
        if not hints and lowered:
            hints = profile.description.split()[:3]
        return hints[:6]


# ── Reasoning / Decision / Validation / Learning ─────────────────────────────
class CognitiveProblemSolver:
    """Orchestratore cognitivo del problem solving.

    Coordina (mai duplica) i moduli esistenti lungo la pipeline:

        Understanding → ARL → Hypothesis Generator → World Model Simulation
            → Reasoning Engine → Executive Decision → Validation → Learning

    Il CPS non scrive mai direttamente nel Knowledge Graph: ogni soluzione
    validata viene sottoposta al CandidateKnowledgeStore via l'API pubblica
    della Knowledge Acquisition Engine (submit_candidate), restando pending.
    Solo i risultati validati alimentano episodica, reasoning memory e
    plasticità neurale.
    """

    def __init__(
        self,
        embed_fn: Optional[Callable] = None,
        arl: Optional[Any] = None,
        world_model: Optional[Any] = None,
        reasoning_engine: Optional[Any] = None,
        decision_engine: Optional[Any] = None,
        acquisition: Optional[Any] = None,
        reasoning_memory: Optional[Any] = None,
        episodic_memory: Optional[Any] = None,
        neural_plasticity: Optional[Any] = None,
        understanding: Optional[Any] = None,
        generator: Optional[Any] = None,
        simulator: Optional[Any] = None,
    ) -> None:
        self.embed_fn = embed_fn
        self.arl = arl
        self.world_model = world_model
        self.reasoning_engine = reasoning_engine
        self.decision_engine = decision_engine
        self.acquisition = acquisition
        self.reasoning_memory = reasoning_memory
        self.episodic_memory = episodic_memory
        self.neural_plasticity = neural_plasticity

        self.understanding = understanding or ProblemUnderstandingLayer()
        self.generator = generator or HypothesisGenerator(embed_fn=embed_fn)
        self.simulator = simulator or WorldModelSimulator(world_model=world_model)

        self.problems: List[ProblemProfile] = []
        self.hypotheses: List[SolutionHypothesis] = []
        self.decisions: List[Dict[str, Any]] = []
        self.learning_log: List[Dict[str, Any]] = []
        self.problem_records: List[ProblemRecord] = []
        self.max_history = 500
        self.total_problems = 0
        self.total_hypotheses = 0
        self.total_validated = 0
        self.total_rejected = 0
        self.total_submitted = 0

    # ── pipeline principale ──

    def solve(self, problem_text: str,
              source: str = "cps",
              submit: bool = False,
              knowledge: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Esegue l'intera pipeline di problem solving.

        Ritorna sempre un dizionario strutturato (mai solleva eccezioni):
        problema compreso, concetti astratti, ipotesi generate, simulazioni,
        verifica di coerenza e strategia selezionata.
        """
        profile = self.understanding.understand(problem_text)
        self._record_problem(profile)

        concepts = self._abstract(profile, source, knowledge)
        principles = [c.get("label") or "" for c in concepts]
        analogies = [a for c in concepts for a in (c.get("analogies") or [])]

        hypotheses = self.generator.generate(profile, principles, analogies)
        self._record_hypotheses(hypotheses)

        for h in hypotheses:
            sim = self.simulator.simulate(h, profile)
            h.simulation = sim.to_dict()
            h.benefit_score = sim.benefit_score
            h.risk_score = sim.risk_score
            h.reasoning_confidence = self._verify_coherence(h, profile, knowledge)

        ranked = self.rank_strategies(hypotheses)
        decision = self._decide(profile, hypotheses)
        if decision is not None:
            self.decisions.append(decision)

        submission = {}
        if submit:
            submission = self._submit_hypotheses(hypotheses, source)

        return {
            "problem": profile.to_dict(),
            "concepts": concepts,
            "hypotheses": [h.to_dict() for h in hypotheses],
            "ranked_strategies": [h.to_dict() for h in ranked],
            "selected_strategy": decision,
            "submission": submission,
        }

    def _abstract(self, profile: ProblemProfile, source: str,
                  knowledge: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        if self.arl is None:
            return []
        try:
            items = [
                {"label": profile.description, "source": "problem"},
                *({"label": c, "source": "constraint"} for c in profile.constraints[:3]),
            ]
            concepts = self.arl.abstract(items, source=f"cps:{source}", knowledge=knowledge)
            return [c.to_dict() for c in concepts]
        except Exception as exc:
            log.warning("CPS abstract step failed: %s", exc)
            return []

    def _verify_coherence(self, hypothesis: SolutionHypothesis,
                          profile: ProblemProfile,
                          knowledge: Optional[List[Dict[str, Any]]]) -> float:
        """Verifica la coerenza logica dell'ipotesi tramite il Reasoning Engine.

        Se il Reasoning Engine non è disponibile, usa una stima euristica basata
        su vincoli e principio/analogie.
        """
        if self.reasoning_engine is None:
            score = 0.5 + hypothesis.confidence * 0.3
            if profile.constraints:
                score -= min(0.1, len(profile.constraints) * 0.02)
            return round(max(0.1, min(0.9, score)), 3)
        try:
            trace = self.reasoning_engine.reason(
                hypothesis.hypothesis,
                context={"problem": profile.description[:200],
                         "type": profile.problem_type,
                         "constraints": profile.constraints[:5]},
                knowledge_graph=getattr(self.reasoning_engine, "knowledge_graph", None)
                or getattr(self, "knowledge_graph", None),
            )
            conf = getattr(trace, "overall_confidence", 0.5) or 0.5
            if not getattr(trace, "inference_available", False):
                conf = conf * 0.6
            return round(max(0.1, min(0.95, float(conf))), 3)
        except Exception as exc:
            log.warning("CPS coherence check failed: %s", exc)
            return round(max(0.1, min(0.8, hypothesis.confidence * 0.7)), 3)

    # ── ordinamento delle strategie ──

    def utility(self, hypothesis: SolutionHypothesis) -> float:
        """Utilità complessiva della strategia (confidenza + benefici − rischi).

        Combina confidenza di generazione e di verifica con la simulazione:
        benefici e probabilità di successo alzano la posizione, i rischi la
        abbassano. Sempre nell'intervallo [0, 1].
        """
        base = 0.5 * (hypothesis.confidence + hypothesis.reasoning_confidence)
        benefit = hypothesis.benefit_score
        risk = hypothesis.risk_score
        success = (hypothesis.simulation or {}).get("probabilita_successo", 0.5) or 0.5
        score = base * 0.5 + benefit * 0.3 + float(success) * 0.1 - risk * 0.3
        return round(max(0.0, min(1.0, score)), 3)

    def rank_strategies(self, hypotheses: List[SolutionHypothesis],
                        ) -> List[SolutionHypothesis]:
        """Ordina le strategie per utilità decrescente e assegna il rank.

        Le soluzioni restano candidate: il ranking non valida nulla.
        """
        for h in hypotheses:
            h.utility_score = self.utility(h)
            h.rank = None
        ranked = sorted(hypotheses, key=lambda h: h.utility_score, reverse=True)
        for pos, h in enumerate(ranked, start=1):
            h.rank = pos
        return ranked

    def _decide(self, profile: ProblemProfile,
                hypotheses: List[SolutionHypothesis]) -> Optional[Dict[str, Any]]:
        if not hypotheses:
            return None
        ranked = sorted(
            hypotheses,
            key=lambda h: h.utility_score
            if h.utility_score else (h.confidence + h.reasoning_confidence) * 0.5,
            reverse=True,
        )
        best = ranked[0]
        if self.decision_engine is not None:
            try:
                options = [
                    {
                        "description": h.hypothesis[:80],
                        "base_utility": float(h.confidence),
                        "confidence": float(h.reasoning_confidence or h.confidence),
                        "risks": [r for r in
                                  (h.simulation or {}).get("rischi", [])][:3],
                        "efficacia": float(h.benefit_score),
                        "rischio": float(h.risk_score),
                        "costo": float(getattr(h, "cost", 0.0)) if hasattr(h, "cost") else 0.0,
                        "affidabilita": float(h.reasoning_confidence or h.confidence),
                        "probabilita_successo": float(
                            (h.simulation or {}).get("probabilita_successo", 0.5) or 0.5),
                    }
                    for h in hypotheses
                ]
                evaluated = self.decision_engine.evaluate_options(
                    context=profile.description[:120], options=options)
                decision = self.decision_engine.decide(
                    context=profile.description[:120], options=evaluated,
                    rationale=f"CPS per problema {profile.problem_type}")
                best = ranked[0]
                selected = next(
                    (h for h in hypotheses
                     if h.hypothesis[:80] == decision.selected_option
                     or decision.selected_option in h.strategy),
                    best)
                best = selected
            except Exception as exc:
                log.warning("CPS decision step failed: %s", exc)
        return {
            "strategy": best.strategy,
            "hypothesis": best.hypothesis,
            "hypothesis_id": best.id,
            "confidence": round((best.confidence + best.reasoning_confidence) * 0.5, 3),
            "utility_score": best.utility_score,
            "benefit_score": round(best.benefit_score, 3),
            "risk_score": round(best.risk_score, 3),
            "rank": best.rank,
            "problem_id": profile.id,
        }

    def _submit_hypotheses(self, hypotheses: List[SolutionHypothesis],
                           source: str) -> Dict[str, Any]:
        """Sottopone le soluzioni candidate al CandidateKnowledgeStore.

        Ogni ipotesi diventa un candidato pending in attesa di validazione.
        Non scrive mai direttamente nel Knowledge Graph.
        """
        summary = {"submitted": 0, "skipped": 0, "candidate_ids": []}
        if self.acquisition is None:
            for h in hypotheses:
                if h.requires_validation:
                    summary["skipped"] += 1
            return summary
        from core.knowledge_extraction import build_provenance
        for h in hypotheses:
            if not h.requires_validation:
                continue
            try:
                metadata = {
                    "origin": h.origin,
                    "strategy": h.strategy,
                    "principles": h.principles,
                    "analogies": h.analogies,
                    "problem_type": self._problem_type_of(h.problem_id),
                    "role": "soluzione candidata",
                    "state": "candidate",
                    "requires_validation": True,
                }
                provenance = build_provenance(
                    source=f"cps:{source}",
                    excerpt=h.hypothesis[:120],
                )
                candidate = self.acquisition.submit_candidate(
                    subject=(h.strategy or h.hypothesis)[:120],
                    predicate="is_a",
                    object="concetto astratto",
                    source=f"cps:{source}",
                    extraction_confidence=h.confidence,
                    evidence=[f"ipotesi CPS: {h.hypothesis[:80]}",
                              *(h.analogies[:3])],
                    context=json.dumps(metadata, ensure_ascii=False)[:600],
                    independent_sources=max(1, 1 + len(h.principles)),
                    provenance=[provenance],
                )
                if candidate is None:
                    summary["skipped"] += 1
                    continue
                summary["submitted"] += 1
                summary["candidate_ids"].append(getattr(candidate, "id", None))
            except Exception as exc:
                log.warning("CPS submit failed for '%s': %s",
                            h.hypothesis[:60], exc)
                summary["skipped"] += 1
        self.total_submitted += summary["submitted"]
        return summary

    def _problem_type_of(self, problem_id: str) -> str:
        for p in self.problems:
            if p.id == problem_id:
                return p.problem_type
        return ProblemType.GENERAL.value

    # ── validazione e apprendimento ──

    def validate(self, hypothesis_id: str, outcome: float,
                 source: str = "cps",
                 submit_validated: bool = False) -> Dict[str, Any]:
        """Valida una ipotesi con l'esito ottenuto.

        Regola fondamentale: solo esiti verificati (outcome ≥ soglia)
        alimentano memoria episodica, reasoning memory e plasticità neurale,
        e possono avanzare verso la conoscenza consolidata.
        """
        hypothesis = self._find_hypothesis(hypothesis_id)
        if hypothesis is None:
            return {"found": False}
        outcome = max(-1.0, min(1.0, float(outcome)))
        hypothesis.outcome = outcome
        validated = outcome >= 0.5
        hypothesis.status = "validated" if validated else "rejected"
        if validated:
            self.total_validated += 1
        else:
            self.total_rejected += 1

        learning = self._learn(hypothesis, outcome, validated, source)
        self.problem_records.append(
            self._build_problem_record(hypothesis.problem_id,
                                       hypothesis, outcome, validated))
        self._trim()
        submission = {}
        if validated and submit_validated:
            submission = self._submit_hypotheses([hypothesis], source)

        return {
            "found": True,
            "hypothesis": hypothesis.to_dict(),
            "validated": validated,
            "learning": learning,
            "problem_record": self.problem_records[-1].to_dict(),
            "submission": submission,
        }

    def _diagnose(self, hypothesis: SolutionHypothesis,
                  outcome: float, validated: bool) -> Tuple[List[str], str, List[str]]:
        """Errore, motivazione del successo/fallimento e miglioramenti.

        Diagnosi euristica basata su simulazione, rischio, beneficio e
        confidenze. Non modifica alcuno stato: è solo descrittiva.
        """
        sim = hypothesis.simulation or {}
        success_prob = float(sim.get("probabilita_successo", 0.5) or 0.5)
        reasoning = hypothesis.reasoning_confidence or hypothesis.confidence
        errori: List[str] = []
        miglioramenti: List[str] = []

        if validated:
            motivazione = "La soluzione scelta era allineata al profilo del problema"
            motivazione += f" e ha superato la validazione (esito {outcome:.2f})"
            if reasoning:
                motivazione += f"; verifica di coerenza affidabile ({reasoning:.2f})"
            if hypothesis.benefit_score:
                motivazione += f"; beneficio atteso ({hypothesis.benefit_score:.2f})"
            motivazione += "."
            if success_prob < 0.4:
                errori.append("successo ottenuto nonostante una bassa probabilità attesa")
                miglioramenti.append("calibrare la probabilità di successo nella simulazione")
            if hypothesis.risk_score > 0.6:
                errori.append("successo ottenuto nonostante un rischio elevato")
                miglioramenti.append("ridurre i rischi associati alla strategia")
            if not errori:
                errori.append("nessun errore critico rilevato")
            if not miglioramenti:
                miglioramenti.append(
                    "mantenere la strategia: risorse concentrate sulla soluzione validata")
        else:
            motivazione = ("La soluzione selezionata NON ha superato la validazione"
                           f" (esito {outcome:.2f})")
            if hypothesis.confidence < 0.5:
                errori.append(f"confidenza iniziale insufficiente ({hypothesis.confidence:.2f})")
            if reasoning < 0.5:
                errori.append(f"verifica di coerenza debole ({reasoning:.2f})")
            if hypothesis.risk_score > 0.6:
                errori.append(f"rischio elevato ({hypothesis.risk_score:.2f})")
            if success_prob < 0.4:
                errori.append(f"probabilità di successo attesa bassa ({success_prob:.2f})")
            if not errori:
                errori.append("l'esito atteso dalla simulazione non si è verificato")
            motivazione += ": " + " ".join(errori) + "."
            for err in errori:
                if "confidenza" in err:
                    miglioramenti.append("raccogliere più evidenze prima di generare le ipotesi")
                elif "coerenza" in err:
                    miglioramenti.append("rafforzare la verifica di coerenza con più conoscenza")
                elif "rischio" in err:
                    miglioramenti.append("esplorare strategie alternative a minor rischio")
                elif "probabilità" in err or "simulazione" in err:
                    miglioramenti.append("affinare la simulazione del World Model")
            if not miglioramenti:
                miglioramenti.append("rivedere la strategia con più iterazioni e più ipotesi")
        return errori, motivazione, miglioramenti

    def _build_problem_record(self, problem_id: str,
                              hypothesis: SolutionHypothesis,
                              outcome: float,
                              validated: bool) -> ProblemRecord:
        """Costruisce il registro di apprendimento per il problema validato."""
        profile = next((p for p in self.problems if p.id == problem_id), None)
        hyps = [h for h in self.hypotheses if h.problem_id == problem_id]
        selection = next(
            (d for d in reversed(self.decisions)
             if d.get("hypothesis_id") == hypothesis.id), {})
        errori, motivazione, miglioramenti = self._diagnose(
            hypothesis, outcome, validated)
        return ProblemRecord(
            problem_id=problem_id,
            rappresentazione_iniziale=profile.to_dict() if profile else {},
            ipotesi_generate=[h.to_dict() for h in hyps],
            simulazioni=[h.simulation for h in hyps if h.simulation is not None],
            soluzione_scelta=selection,
            esito=outcome,
            validated=validated,
            errori=errori,
            motivazione=motivazione,
            miglioramenti=miglioramenti,
        )

    def _learn(self, hypothesis: SolutionHypothesis, outcome: float,
               validated: bool, source: str) -> Dict[str, Any]:
        """Apprendimento ESCLUSIVAMENTE da risultati validati."""
        record = {
            "hypothesis_id": hypothesis.id,
            "validated": validated,
            "outcome": round(outcome, 3),
            "memoria_episodica": False,
            "reasoning_memory": False,
            "plasticita_neurale": False,
            "timestamp": round(time.time(), 3),
        }
        if not validated:
            self.learning_log.append(record)
            return record

        try:
            if self.episodic_memory is not None:
                self.episodic_memory.record(
                    event_type="problem_solution_validated",
                    content=(f"Strategia validata: {hypothesis.strategy} "
                             f"— esito {outcome:.2f}"),
                    actor="aeon_cps",
                    confidence=hypothesis.confidence,
                    context={
                        "hypothesis": hypothesis.hypothesis[:200],
                        "problem_id": hypothesis.problem_id,
                        "origin": hypothesis.origin,
                    },
                )
                record["memoria_episodica"] = True
        except Exception as exc:
            log.warning("CPS learning → episodic failed: %s", exc)

        try:
            if self.reasoning_memory is not None:
                self.reasoning_memory.record(
                    concept=(hypothesis.strategy or hypothesis.hypothesis)[:80],
                    content=hypothesis.hypothesis[:200],
                    kind="problem_solving",
                    confidence=hypothesis.confidence,
                    source=f"cps:{source}",
                    verified=True,
                    conclusion=f"esito {outcome:.2f}",
                    rules=hypothesis.principles[:5],
                )
                record["reasoning_memory"] = True
        except Exception as exc:
            log.warning("CPS learning → reasoning memory failed: %s", exc)

        try:
            if self.neural_plasticity is not None and self.embed_fn is not None:
                emb = self.embed_fn(hypothesis.hypothesis[:200])
                self.neural_plasticity.adapt_synapses(
                    {hypothesis.id: _SimpleNeuron(emb)})
                record["plasticita_neurale"] = True
        except Exception as exc:
            log.warning("CPS learning → neural plasticity failed: %s", exc)

        self.learning_log.append(record)
        return record

    # ── stato / persistenza ──

    def _record_problem(self, profile: ProblemProfile) -> None:
        self.problems.append(profile)
        self.total_problems += 1
        self._trim()

    def _record_hypotheses(self, hypotheses: List[SolutionHypothesis]) -> None:
        for h in hypotheses:
            self.hypotheses.append(h)
            self.total_hypotheses += 1
        self._trim()

    def _find_hypothesis(self, hypothesis_id: str) -> Optional[SolutionHypothesis]:
        for h in reversed(self.hypotheses):
            if h.id == hypothesis_id:
                return h
        return None

    def _trim(self) -> None:
        if len(self.problems) > self.max_history:
            self.problems = self.problems[-self.max_history:]
        if len(self.hypotheses) > self.max_history:
            self.hypotheses = self.hypotheses[-self.max_history:]
        if len(self.decisions) > self.max_history:
            self.decisions = self.decisions[-self.max_history:]
        if len(self.learning_log) > self.max_history:
            self.learning_log = self.learning_log[-self.max_history:]
        if len(self.problem_records) > self.max_history:
            self.problem_records = self.problem_records[-self.max_history:]

    def recent_problems(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [p.to_dict() for p in self.problems[-limit:]]

    def recent_hypotheses(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [h.to_dict() for h in self.hypotheses[-limit:]]

    def stats(self) -> Dict[str, Any]:
        by_status: Dict[str, int] = {}
        for h in self.hypotheses:
            by_status[h.status] = by_status.get(h.status, 0) + 1
        return {
            "total_problems": self.total_problems,
            "total_hypotheses": self.total_hypotheses,
            "total_validated": self.total_validated,
            "total_rejected": self.total_rejected,
            "total_submitted": self.total_submitted,
            "hypotheses_by_status": dict(sorted(by_status.items())),
            "recent_learning": self.learning_log[-5:],
            "total_problem_records": len(self.problem_records),
            "validated_records": sum(1 for r in self.problem_records if r.validated),
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "stats": self.stats(),
            "recent_problems": self.recent_problems(limit=10),
            "recent_hypotheses": self.recent_hypotheses(limit=10),
            "recent_decisions": self.decisions[-10:],
            "recent_problem_records": [r.to_dict() for r in self.problem_records[-10:]],
        }

    def recent_problem_records(self, limit: int = 20) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.problem_records[-limit:]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "problems": [p.to_dict() for p in self.problems],
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "decisions": self.decisions[-100:],
            "learning_log": self.learning_log[-100:],
            "problem_records": [r.to_dict() for r in self.problem_records[-100:]],
            "max_history": self.max_history,
            "total_problems": self.total_problems,
            "total_hypotheses": self.total_hypotheses,
            "total_validated": self.total_validated,
            "total_rejected": self.total_rejected,
            "total_submitted": self.total_submitted,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> bool:
        if not isinstance(data, dict):
            return False
        try:
            self.problems = []
            for p in data.get("problems") or []:
                profile = ProblemProfile.from_dict(p)
                if profile is not None:
                    self.problems.append(profile)
            self.hypotheses = []
            for h in data.get("hypotheses") or []:
                hyp = SolutionHypothesis.from_dict(h)
                if hyp is not None:
                    self.hypotheses.append(hyp)
            self.decisions = list(data.get("decisions") or [])[-100:]
            self.learning_log = list(data.get("learning_log") or [])[-100:]
            self.problem_records = []
            for r in data.get("problem_records") or []:
                record = ProblemRecord.from_dict(r)
                if record is not None:
                    self.problem_records.append(record)
            self.problem_records = self.problem_records[-100:]
            self.max_history = max(10, int(data.get("max_history", 500)))
            self.total_problems = int(data.get("total_problems", 0))
            self.total_hypotheses = int(data.get("total_hypotheses", 0))
            self.total_validated = int(data.get("total_validated", 0))
            self.total_rejected = int(data.get("total_rejected", 0))
            self.total_submitted = int(data.get("total_submitted", 0))
            return True
        except Exception:
            return False


class _SimpleNeuron:
    """Adattatore minimo per il segnale di plasticità neurale del CPS.

    Permette di emettere un segnale di apprendimento validato verso la
    NeuralPlasticityEngine (adapt_synapses) senza accedere agli interni
    dell'architettura neurale completa.
    """

    def __init__(self, internal_state) -> None:
        self.internal_state = internal_state
        self.connections: List[Any] = []
        self.last_activation = time.time()
        self.activation_count = 1
