"""Problem Understanding Layer (PUL) — comprensione e rappresentazione del problema.

Il modulo è il primo stadio del Cognitive Problem Solver: trasforma il testo
di un problema in una rappresentazione interna strutturata PRIMA dell'avvio
del ragionamento.

     Problem Input
            ↓
    Problem Understanding Layer   ← questo modulo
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

Responsabilità (spec §funzioni):
  - classificare il tipo di problema;
  - identificare il dominio;
  - individuare gli obiettivi;
  - individuare i vincoli;
  - rilevare le informazioni mancanti;
  - stimare la complessità;
  - costruire la rappresentazione interna del problema.

Output per ogni problema (spec §output):

    {
      "problem_type": "",
      "domain": "",
      "goal": "",
      "constraints": [],
      "known_information": [],
      "missing_information": [],
      "complexity": ""
    }

Vincolo architetturale: il modulo NON produce soluzioni. Non genera ipotesi,
non simula, non decide: produce esclusivamente la comprensione del problema.
Il Problem Understanding Layer non scrive mai nel Knowledge Graph né in
qualsiasi memoria di apprendimento.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


# ── Tipologia dei problemi ───────────────────────────────────────────────────
class ProblemType(str, Enum):
    LOGICAL = "logico"                  # problemi logici / deduttivi
    MATHEMATICAL = "matematico"         # calcoli, algebra, modelli
    PLANNING = "pianificazione"         # sequenze di azioni, obiettivi
    DEBUGGING = "debugging"             # ricerca di difetti in sistemi
    DECISION = "decisione"              # scelta tra alternative
    OPTIMIZATION = "ottimizzazione"     # massimizzare/minimizzare
    COMPLEX_SYSTEM = "sistema_complesso"  # analisi di sistemi
    CAUSAL = "causale"                  # ragionamento causa-effetto
    ABSTRACTION = "astrazione"          # generalizzazione concettuale
    INTERDISCIPLINARY = "interdisciplinare"  # più domini
    GENERAL = "generico"                # tipo non riconosciuto


def classify_problem_type(description: str) -> ProblemType:
    """Classificazione euristica del tipo di problema dal testo.

    Preferenza per keyword corte (≤3 char) solo in match esatto di token,
    per evitare falsi positivi (es. "se" dentro "senza"). Ritorna il tipo
    con il maggior numero di keyword rilevate, altrimenti GENERAL.
    """
    text = (description or "").lower()
    tokens = text.split()
    checks: List[tuple] = [
        (ProblemType.MATHEMATICAL, ["calcola", "somma", "equazione",
                                    "derivata", "integrale", "algebra",
                                    "moltiplica", "probabilita", "statistica"]),
        (ProblemType.PLANNING, ["pianifica", "piano", "obiettivo",
                                "sequenza", "passi", "programma", "flusso"]),
        (ProblemType.DEBUGGING, ["bug", "errore", "crash", "malfunziona",
                                 "eccezione", "difetto", "fallisce",
                                 "memory leak"]),
        (ProblemType.OPTIMIZATION, ["ottimizza", "massimizza", "minimizza",
                                    "velocizza", "efficiente", "riduci",
                                    "migliore prestazione"]),
        (ProblemType.CAUSAL, ["perche", "causa", "effetto", "innesca",
                              "dipende da", "provoca"]),
        (ProblemType.DECISION, ["scegli", "quale", "decisione", "alternativa",
                                "confronta", "optare", "meglio tra"]),
        (ProblemType.ABSTRACTION, ["astrai", "generalizza", "concetto",
                                   "principio", "analogia", "modello"]),
        (ProblemType.COMPLEX_SYSTEM, ["sistema", "componenti", "feedback",
                                      "dinamica", "emergente", "rete"]),
        (ProblemType.INTERDISCIPLINARY, ["fisica", "chimica", "biologia",
                                         "economia", "filosofia", "domini"]),
        (ProblemType.LOGICAL, ["logico", "deduzione", "sillogismo",
                               "se", "allora", "inferenza", "validita"]),
    ]
    best = ProblemType.GENERAL
    best_score = 0
    for ptype, keywords in checks:
        score = 0
        for k in keywords:
            if len(k) <= 3:
                # keyword corte: solo match esatto di token (es. "se")
                if k in tokens:
                    score += 1
            elif k in text:
                score += 1
        if score > best_score:
            best, best_score = ptype, score
    return best


# ── Rappresentazione interna del problema ────────────────────────────────────
@dataclass
class ProblemRepresentation:
    """Rappresentazione interna del problema (spec §output).

    Contiene esclusivamente la comprensione del problema: tipo, dominio,
    obiettivo, vincoli, informazioni note e mancanti, complessità stimata.
    Non contiene alcuna soluzione o ipotesi.
    """

    description: str
    problem_type: str = ProblemType.GENERAL.value
    domain: str = ""
    goal: str = ""
    constraints: List[str] = field(default_factory=list)
    known_information: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)
    complexity: str = "bassa"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Rappresentazione spec §output + metadati interni di persistenza."""
        return {
            "problem_type": self.problem_type,
            "domain": self.domain,
            "goal": self.goal,
            "constraints": self.constraints[:12],
            "known_information": self.known_information[:12],
            "missing_information": self.missing_information[:12],
            "complexity": self.complexity,
            "description": self.description[:500],
            "id": self.id,
            "created_at": round(self.created_at, 3),
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ProblemRepresentation | None":
        if not isinstance(data, dict) or not data.get("description"):
            return None
        try:
            return cls(
                description=str(data["description"])[:500],
                problem_type=str(data.get("problem_type", ProblemType.GENERAL.value)),
                domain=str(data.get("domain", ""))[:100],
                goal=str(data.get("goal", ""))[:200],
                constraints=[str(c) for c in (data.get("constraints") or [])][:12],
                known_information=[str(k) for k in (data.get("known_information") or [])][:12],
                missing_information=[str(m) for m in (data.get("missing_information") or [])][:12],
                complexity=str(data.get("complexity", "bassa")),
                id=str(data.get("id", uuid.uuid4().hex[:12])),
                created_at=float(data.get("created_at", time.time())),
            )
        except (TypeError, ValueError):
            return None


# ── Livelli di complessità ───────────────────────────────────────────────────
class ComplexityLevel(str, Enum):
    LOW = "bassa"
    MEDIUM = "media"
    HIGH = "elevata"


def estimate_complexity(description: str, constraints: List[str],
                        missing: List[str],
                        problem_type: str = ProblemType.GENERAL.value) -> str:
    """Stima euristica della complessità del problema.

    Fattori: lunghezza del testo, numero di vincoli, numero di informazioni
    mancanti e tipologia (sistemi complessi / interdisciplinari / causali /
    ottimizzazione tendono a essere più complessi).
    """
    text_len = len(description or "")
    score = 1.0
    if text_len > 150:
        score += 1.0
    if text_len > 350:
        score += 0.5
    score += len(constraints) * 0.5
    score += len(missing) * 0.75
    if problem_type in (ProblemType.COMPLEX_SYSTEM.value,
                        ProblemType.INTERDISCIPLINARY.value):
        score += 2.5
    elif problem_type in (ProblemType.CAUSAL.value,
                          ProblemType.OPTIMIZATION.value):
        score += 0.5

    if score <= 1.5:
        return ComplexityLevel.LOW.value
    if score <= 3.0:
        return ComplexityLevel.MEDIUM.value
    return ComplexityLevel.HIGH.value


# ── Problem Understanding Layer ──────────────────────────────────────────────
class ProblemUnderstandingLayer:
    """Comprende e rappresenta un problema prima del ragionamento.

    Pipeline interna del modulo:
      1. classificazione del tipo;
      2. identificazione del dominio;
      3. estrazione dell'obiettivo;
      4. estrazione dei vincoli;
      5. estrazione delle informazioni note;
      6. rilevazione delle informazioni mancanti;
      7. stima della complessità;
      8. costruzione della rappresentazione interna (ProblemRepresentation).

    Il modulo NON produce soluzioni: nessuna ipotesi, nessuna simulazione,
    nessuna decisione. È puramente descrittivo.
    """

    # marcatori semantici per l'estrazione
    CONSTRAINT_MARKERS = [
        "vincolo", "limite", "deve", "non può", "non deve", "max",
        "min", "entro", "senza superare", "obbligo", "obbligatorio",
        "solo", "al più", "al massimo", "costo massimo", "tempo massimo",
        "non eccedere", "limitatamente",
    ]
    GOAL_MARKERS = [
        "obiettivo", "scopo", "deve ottenere", "vogliamo", "risultato",
        "target", "meta", "scopo finale", "risolvere", "trovare",
        "determinare", "calcolare",
    ]
    MISSING_MARKERS = [
        "mancano", "non è noto", "sconosciuto", "ignoto", "non abbiamo",
        "informazioni mancanti", "non sono disponibili", "dati mancanti",
        "non è disponibile", "non noto", "assente",
    ]
    KNOWN_MARKERS = [
        "sappiamo", "è noto", "disponibile", "dati:", "conosciamo",
        "dato che", "considerando", "dati noti", "è disponibile",
    ]

    def __init__(self) -> None:
        # piccola cronologia delle rappresentazioni prodotte (sola lettura)
        self.history: List[ProblemRepresentation] = []
        self.max_history = 200
        self.total_understood = 0

    def understand(self, description: str) -> ProblemRepresentation:
        """Comprende il problema e costruisce la rappresentazione interna.

        Non solleva mai eccezioni: con input vuoto produce una
        rappresentazione del problema "non specificato".
        """
        text = (description or "").strip()
        if not text:
            text = "problema non specificato"

        sentences = self._sentences(text)
        problem_type = classify_problem_type(text).value
        goal = self._extract_goal(text, sentences)
        constraints = self._extract_constraints(sentences)
        known = self._extract_known(sentences, constraints)
        missing = self._extract_missing(sentences)
        domain = self._extract_domain(text)

        representation = ProblemRepresentation(
            description=text,
            problem_type=problem_type,
            domain=domain,
            goal=goal,
            constraints=constraints,
            known_information=known,
            missing_information=missing,
            complexity=estimate_complexity(text, constraints, missing, problem_type),
        )
        self._record(representation)
        return representation

    def _record(self, representation: ProblemRepresentation) -> None:
        self.history.append(representation)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        self.total_understood += 1

    def _sentences(self, text: str) -> List[str]:
        return [s.strip() for s in text.replace("\n", " ").split(".") if s.strip()]

    def _extract_goal(self, text: str, sentences: List[str]) -> str:
        lowered = text.lower()
        for marker in self.GOAL_MARKERS:
            idx = lowered.find(marker)
            if idx >= 0:
                tail = text[idx + len(marker):]
                return tail.strip(" .,;:")[:200]
        # fallback: la frase più lunga come indicazione dell'obiettivo
        if sentences:
            return max(sentences, key=len)[:200]
        return text[:200]

    def _extract_constraints(self, sentences: List[str]) -> List[str]:
        out: List[str] = []
        for sent in sentences:
            if any(m in sent.lower() for m in self.CONSTRAINT_MARKERS):
                out.append(sent[:200])
        return out[:12]

    def _extract_known(self, sentences: List[str],
                       constraints: List[str]) -> List[str]:
        out: List[str] = []
        constraint_set = {c[:60] for c in constraints}
        for sent in sentences:
            if any(m in sent.lower() for m in self.KNOWN_MARKERS):
                out.append(sent[:200])
                continue
            if sent[:60] in constraint_set:
                continue
            # frasi dichiarative (senza marcatori di vincolo/obiettivo/mancanza)
            low = sent.lower()
            if not any(m in low for m in self.CONSTRAINT_MARKERS) \
                    and not any(m in low for m in self.GOAL_MARKERS) \
                    and not any(m in low for m in self.MISSING_MARKERS):
                out.append(sent[:200])
        return out[:12]

    def _extract_missing(self, sentences: List[str]) -> List[str]:
        out: List[str] = []
        for sent in sentences:
            if any(m in sent.lower() for m in self.MISSING_MARKERS):
                out.append(sent[:200])
        return out[:12]

    def _extract_domain(self, text: str) -> str:
        domain_map = {
            "software": ["software", "codice", "programma", "applicazione",
                         "memoria", "processo", "funzione", "bug", "debug"],
            "matematica": ["matematica", "equazione", "algebra", "calcolo",
                           "derivata", "integrale", "somma", "numeri"],
            "fisica": ["fisica", "forza", "energia", "massa", "velocita",
                       "meccanica"],
            "sistema": ["sistema", "architettura", "infrastruttura", "rete"],
            "decisione": ["decisione", "strategia", "alternativa", "scelta"],
            "conoscenza": ["conoscenza", "concetto", "principio", "teoria"],
        }
        lowered = text.lower()
        for domain, keywords in domain_map.items():
            if any(k in lowered for k in keywords):
                return domain
        return ""

    # ── stato / persistenza ──

    def recent(self, limit: int = 20) -> List[ProblemRepresentation]:
        return list(self.history[-limit:])

    def stats(self) -> Dict[str, Any]:
        by_type: Dict[str, int] = {}
        by_complexity: Dict[str, int] = {}
        for r in self.history:
            by_type[r.problem_type] = by_type.get(r.problem_type, 0) + 1
            by_complexity[r.complexity] = by_complexity.get(r.complexity, 0) + 1
        return {
            "total_understood": self.total_understood,
            "history_size": len(self.history),
            "by_problem_type": dict(sorted(by_type.items())),
            "by_complexity": dict(sorted(by_complexity.items())),
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "stats": self.stats(),
            "recent": [r.to_dict() for r in self.recent(limit=10)],
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "history": [r.to_dict() for r in self.history],
            "max_history": self.max_history,
            "total_understood": self.total_understood,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> bool:
        if not isinstance(data, dict):
            return False
        try:
            self.history = []
            for r in data.get("history") or []:
                rep = ProblemRepresentation.from_dict(r)
                if rep is not None:
                    self.history.append(rep)
            self.max_history = max(10, int(data.get("max_history", 200)))
            self.total_understood = int(data.get("total_understood", 0))
            return True
        except Exception:
            return False
