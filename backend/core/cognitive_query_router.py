"""Cognitive Query Router — livello preliminare di classificazione della richiesta.

Determina quale sistema cognitivo deve gestire l'input PRIMA che il
Knowledge Explanation Layer venga attivato. Operazioni deterministiche
(calcoli, conversioni) non devono MAI generare mancanza di conoscenza,
confidence epistemica o ricerca nel Knowledge Graph.

Categorie minime:
  1. Computational Query   → esecuzione diretta (Calculator).
  2. Knowledge Query       → Knowledge Layer.
  3. Reasoning Query       → Reasoning Engine.
  4. Transformation Query  → Language Processing.
  5. Action Query          → Execution Layer.

Regola fondamentale: il Knowledge Explanation Layer viene attivato SOLO per
le Knowledge Query (knowledge_required=True).

Il router è INDIPENDENTE da Knowledge Acquisition Engine, Knowledge Graph,
Reasoning Engine e MCRL: agisce come livello precedente di selezione
cognitiva, senza modificarli.
"""
from __future__ import annotations

import ast
import logging
import math
import operator
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

from core.linguistic.gate import enabled as linguistic_on
from core.math_functions import math_function_answer

log = logging.getLogger("aeon")


class QueryCategory(str, Enum):
    COMPUTATIONAL = "Computational Query"
    KNOWLEDGE = "Knowledge Query"
    REASONING = "Reasoning Query"
    TRANSFORMATION = "Transformation Query"
    ACTION = "Action Query"
    GENERATION = "Generation Query"


_HANDLERS: Dict[QueryCategory, str] = {
    QueryCategory.COMPUTATIONAL: "Calculator",
    QueryCategory.KNOWLEDGE: "KnowledgeLayer",
    QueryCategory.REASONING: "ReasoningEngine",
    QueryCategory.TRANSFORMATION: "LanguageProcessing",
    QueryCategory.ACTION: "ExecutionLayer",
    QueryCategory.GENERATION: "GenerationLayer",
}


@dataclass
class CognitiveQueryRoute:
    """Classificazione preliminare della richiesta."""
    query: str
    category: QueryCategory
    handler: str
    knowledge_required: bool
    confidence: float
    matched_pattern: str = ""
    reason: str = ""
    answer: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "classification": self.category.value,
            "handler": self.handler,
            "knowledge_required": self.knowledge_required,
            "confidence": round(self.confidence, 3),
            "matched_pattern": self.matched_pattern,
            "reason": self.reason,
            "answer": self.answer,
        }


# ── pattern di classificazione ────────────────────────────────────────────

# "5*9", "12 + 7", "quanto fa 5 per 9", "5^2", "20/4"
_ARITHMETIC_OPERATOR = r"[+*\-×x÷/^%]"
_ARITHMETIC_OPERAND = r"\(*\s*[-+]?\d+(?:[.,]\d+)?\s*\)*"
_ARITHMETIC_EXPR = re.compile(
    _ARITHMETIC_OPERAND + r"(?:\s*" + _ARITHMETIC_OPERATOR + r"\s*" + _ARITHMETIC_OPERAND + r")+"
)

# "5 km in miglia", "converti 20 °C in Fahrenheit"
_UNIT_TOKENS = (
    "chilometri", "kilometri", "chilometro", "kilometro", "centimetri",
    "centimetro", "millimetri", "millimetro", "chilogrammi", "chilogrammo",
    "kilogrammi", "kilogrammo", "fahrenheit", "secondi", "minuti", "giorni",
    "giorno", "miglia", "pollici", "piedi", "libbre", "once", "celsius",
    "metri", "grammi", "miles", "inches", "feet", "pounds",
    "km", "cm", "mm", "kg", "min", "ore", "ora", "oz", "lb",
    "m", "g", "s", "h", "f", "c",
)
_UNIT_PATTERN = "(" + "|".join(
    re.escape(u) + r"(?![a-z])" for u in sorted(_UNIT_TOKENS, key=len, reverse=True)
) + ")"
_CONVERSION_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*" + _UNIT_PATTERN +
    r"\s+(?:in|to)\s+" + _UNIT_PATTERN,
    re.IGNORECASE,
)
_MATHS_REQUEST = re.compile(
    r"\b(?:converti|conversione|convert|conversion|quanto fa|quanto fanno|calcola|risolvi|semplifica|solve)\b"
    r"|^[\dx+\-*/^().,\s]*x[\dx+\-*/^().,\s]*=[\dx+\-*/^().,\s]+$")
_DATE = re.compile(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}([/-])\d{1,2}\1\d{4})\b")
# The only words that may surround an expression without changing its meaning.
_AROUND_AN_EXPRESSION = frozenset(
    "fa fanno è e' il risultato valore di del della qual quale mi puoi calcoli calcolare calcolami dimmi "
    "per favore operazione espressione somma how much what is the result of please =".split())
_TRANSFORMATION_REQUEST = re.compile(
    r"^\W*(?:(?:puoi|potresti|mi|fammi|scrivi|un|una)\s+)*(?:riassu|sintetizz|traduc|tradur|traduzione|riscriv|riformul|parafras"
    r"|translate|summari[sz]e|rewrite)", re.I)

_ACTION_PATTERNS = [
    "crea file", "crea un file", "crea il file", "crea file",
    "crea cartella", "crea una cartella",
    "modifica file", "modifica configurazione", "modifica impostazioni",
    "cambia configurazione", "cambia impostazioni", "aggiorna configurazione",
    "salva file", "salva il file", "rimuovi file", "elimina file", "cancella file",
    "esegui comando", "run command", "execute command",
    "create file", "create a file", "modify config", "change configuration",
    "delete file", "remove file", "save file", "install software",
]

_TRANSFORMATION_PATTERNS = [
    "traduci", "traduzione", "translate", "translation",
    "riassumere", "tradurre", "riassumi", "riassunto", "summarize", "summary",
    "sintetizza", "synthetize", "riscrivi", "rewrite",
    "riformula", "parafrasi", "paraphrase",
    "in inglese", "in francese", "in tedesco", "in spagnolo",
    "in italiano", "in english", "in french",
]

# GENERATION: l'utente chiede di produrre un artefatto (codice, programma,
# testo). È un atto operativo, non una domanda su un argomento: va riconosciuto
# come tale o "scrivi un prototipo Python" diventa "conoscenza su Python".
_GENERATION_PATTERNS = [
    "scrivi un", "scrivi una", "scrivimi", "scrivi il codice", "scrivi del codice",
    "genera un", "genera una", "genera il codice", "genera del codice",
    "implementa", "implementare", "implementami",
    "crea un prototipo", "crea una funzione", "crea un programma",
    "crea uno script", "crea una classe", "crea un'app", "crea un app",
    "sviluppa un", "sviluppa una", "sviluppa il",
    "write a", "write the code", "generate a", "generate code", "implement a",
    "prototipo", "prototype", "boilerplate", "snippet",
]

_ASKS = re.compile(r"\W*(?:che|chi|cos[ae']|qual[ie']?|quant[oaie]|dove|quando|come|perch[eéè]|what|who|which|where|when|why|how|is|are|does|do)\b")

_REASONING_PATTERNS = [
    "perché", "perche", "why", "quali conseguenze", "che conseguenze",
    "cosa succede se", "cosa accadrebbe", "what happens if", "what if",
    "conseguenze", "consequences", "implicazioni", "implications",
    "causa", "causale", "effect of", "effetto di", "impatto di",
    "se ", "then ", "allora ", "dimostra", "prove",
]

_KNOWLEDGE_PATTERNS = [
    "cos'è", "cos'é", "che cos", "what is", "chi è", "chi e", "who is",
    "dove", "where is", "quando", "when did", "definition", "definizione",
    "significa", "meaning of", "spiega", "explain", "descrivi", "describe",
    "parlami di", "tell me about", "cosa sono", "what are",
]

# ── Probabilità: problemi Bayesiani con tutti i parametri dichiarati ──────
# Un problema che dichiara prevalenza, sensibilità e falsi positivi è un
# calcolo, non una domanda di conoscenza: la soglia di pertinenza non deve
# sostituire l'aritmetica (Test 3 del protocollo di valutazione).
_LABEL_BOUNDARY = r"(?<![0-9a-zàèéìòù])"
_LABEL_VALUE = r"(?![0-9a-zàèéìòù])[^0-9%]{0,40}?(\d+(?:[.,]\d+)?)\s*%"

_PRIOR_LABELS = ("prevalenza", "probabilità iniziale", "prior", "tasso di base")
_SENSITIVITY_LABELS = ("sensibilità", "sensitivity")
_FALSE_POSITIVE_LABELS = (
    "falsi positivi", "falso positivo", "false positives", "false positive",
)


def _labelled_percentage(labels: tuple, text_lower: str) -> Optional[float]:
    """Return the percentage written after the first matching label."""
    for label in labels:
        match = re.search(
            _LABEL_BOUNDARY + re.escape(label) + _LABEL_VALUE, text_lower
        )
        if match:
            try:
                return float(match.group(1).replace(",", ".")) / 100.0
            except ValueError:
                return None
    return None


def _bayes_posterior(text_lower: str) -> Optional[str]:
    """P(H|+) from prevalence, sensitivity and false-positive rate.

    Returns None when any of the three parameters is missing: an absent input
    is never assumed.
    """
    prior = _labelled_percentage(_PRIOR_LABELS, text_lower)
    sensitivity = _labelled_percentage(_SENSITIVITY_LABELS, text_lower)
    false_positive = _labelled_percentage(_FALSE_POSITIVE_LABELS, text_lower)
    if prior is None or sensitivity is None or false_positive is None:
        return None

    true_positive_mass = sensitivity * prior
    false_positive_mass = false_positive * (1.0 - prior)
    evidence = true_positive_mass + false_positive_mass
    if evidence <= 0.0:
        return None
    posterior = true_positive_mass / evidence
    return (
        "Probabilità a posteriori dopo un allarme positivo (teorema di Bayes):\n"
        "P(H|+) = P(+|H)·P(H) / [P(+|H)·P(H) + P(+|¬H)·P(¬H)]\n"
        f"= ({sensitivity:.2f} × {prior:.2f}) / "
        f"({sensitivity:.2f} × {prior:.2f} + "
        f"{false_positive:.2f} × {1.0 - prior:.2f})\n"
        f"= {true_positive_mass:.4f} / {evidence:.4f} ≈ {posterior * 100:.2f}%"
    )


def _clamp_text(text: str, length: int = 80) -> str:
    text = " ".join(text.split())
    return text[:length] + ("..." if len(text) > length else "")


class CognitiveQueryRouter:
    """Classifica ogni richiesta e, per le categorie eseguibili, produce
    direttamente una risposta deterministica senza toccare la conoscenza."""

    def __init__(self) -> None:
        self._conversion_aliases = _build_conversion_aliases()

    # ── API pubblica ─────────────────────────────────────────────────────

    def route(self, query: str) -> CognitiveQueryRoute:
        q = query.strip()
        lowered = q.lower()

        # 0. Probabilità: problema bayesiano con i tre parametri dichiarati.
        # Il calcolo è deterministico e non richiede conoscenza del mondo.
        posterior = _bayes_posterior(lowered)
        if posterior:
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 0.98,
                "probability:bayes",
                "Problema probabilistico con prevalenza, sensibilità e falsi "
                "positivi: risolto con il teorema di Bayes.",
                answer=posterior,
            )

        # Deduction from premises written in the question: logic over stated
        # data, no graph. Only when the premises decide or are all understood.
        from core.premise_reasoning import premise_answer  # lazy: pulls the extractor
        deduced = premise_answer(q)
        if deduced:
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 0.98,
                "logic:stated_premises",
                "Deduzione dalle sole premesse scritte nella domanda.",
                answer=deduced,
            )
        computed = math_function_answer(lowered)
        if computed:
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 1.0,
                "math_function", "Funzione matematica rilevata.",
                answer=computed,
            )

        # 1. Computational Query: operazioni deterministiche
        if _is_a_whole_calculation(q):
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 1.0,
                "arithmetic_expression", "Espressione aritmetica rilevata.",
                answer=self._run_calculator(q),
            )
        if _CONVERSION_RE.search(lowered):
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 1.0,
                "unit_conversion", "Conversione di unità rilevata.",
                answer=self._run_conversion(q),
            )
        if _MATHS_REQUEST.search(lowered) and re.search(r"\d", q):
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 0.95,
                "conversion_keyword", "Richiesta di calcolo/conversione.",
                answer="Nessuna operazione aritmetica riconosciuta. Non lo so calcolare.",
            )

        # 2. Action Query: esecuzione su file/configurazione
        for pat in _ACTION_PATTERNS:
            if pat in lowered:
                return self._build_route(
                    q, QueryCategory.ACTION, 0.95,
                    f"action:{pat}",
                    "Richiesta di azione sul sistema.",
                    answer=(
                        "Richiesta di azione rilevata (Action Query, handler "
                        "ExecutionLayer): l'esecuzione automatica di azioni sul "
                        "sistema non è abilitata in questa configurazione."
                    ),
                )

        # 3. Transformation Query: elaborazione del testo
        for pat in _TRANSFORMATION_PATTERNS:
            if pat in lowered:
                return self._build_route(
                    q, QueryCategory.TRANSFORMATION, 0.9,
                    f"transformation:{pat}",
                    "Richiesta di trasformazione del testo.",
                    answer=(
                        "Non lo so fare: non riassumo, non traduco e non riscrivo testi. "
                        "Posso citare ciò che le fonti che ho letto dicono su un argomento."
                    ) if _TRANSFORMATION_REQUEST.search(q) else "",
                )

        # 4. Generation Query: produrre un artefatto (codice, programma, testo)
        asked = linguistic_on() and _ASKS.match(lowered)      # "cos'è un prototipo?" asks, "scrivi un prototipo" orders
        for pat in _GENERATION_PATTERNS:
            if pat in lowered and not asked:
                return self._build_route(
                    q, QueryCategory.GENERATION, 0.9,
                    f"generation:{pat}",
                    "Richiesta di generazione di un artefatto, non di conoscenza.",
                    answer=(
                        "Richiesta di generazione rilevata (Generation Query, "
                        "handler GenerationLayer): l'utente chiede di produrre un "
                        "artefatto (codice, programma, testo). AEON non dispone di "
                        "un motore di generazione: non scrive codice, non compila "
                        "e non esegue programmi. Può spiegare concetti, recuperare "
                        "la propria conoscenza e ragionare su dati forniti."
                    ),
                )

        # 5. Reasoning Query
        for pat in _REASONING_PATTERNS:
            if pat in lowered:
                return self._build_route(
                    q, QueryCategory.REASONING, 0.85,
                    f"reasoning:{pat}",
                    "Richiesta di ragionamento causale/logico.",
                )

        # 5. Knowledge Query (default + marcatori espliciti)
        for pat in _KNOWLEDGE_PATTERNS:
            if pat in lowered:
                return self._build_route(
                    q, QueryCategory.KNOWLEDGE, 0.9,
                    f"knowledge:{pat}",
                    "Richiesta di conoscenza del mondo.",
                )
        return self._build_route(
            q, QueryCategory.KNOWLEDGE, 0.7,
            "knowledge:default",
            "Nessuna categoria specifica rilevata: trattata come conoscenza.",
        )

    def execute(self, route: CognitiveQueryRoute) -> str:
        """Esegue la categoria quando possibile (Calculator / messaggi dedicati)."""
        if route.answer:
            return route.answer
        return ""

    def diagnostic(self, route: CognitiveQueryRoute) -> str:
        return (
            f"Input:\n{route.query}\n\n"
            f"Classification:\n{route.category.value}\n\n"
            f"Handler:\n{route.handler}\n\n"
            f"Knowledge Required:\n{'true' if route.knowledge_required else 'false'}\n\n"
            f"Confidence:\n{route.confidence:.0%}"
        )

    # ── helper ───────────────────────────────────────────────────────────

    @staticmethod
    def _build_route(
        query: str,
        category: QueryCategory,
        confidence: float,
        matched_pattern: str,
        reason: str,
        answer: str = "",
    ) -> CognitiveQueryRoute:
        return CognitiveQueryRoute(
            query=query,
            category=category,
            handler=_HANDLERS[category],
            knowledge_required=(category == QueryCategory.KNOWLEDGE),
            confidence=confidence,
            matched_pattern=matched_pattern,
            reason=reason,
            answer=answer,
        )

    # ── Calculator: esecuzione aritmetica deterministica ─────────────────

    def _run_calculator(self, query: str) -> str:
        text = _normalize_expression_text(query)
        expr = _ARITHMETIC_EXPR.search(text)
        if not expr:
            return "Nessuna operazione aritmetica riconosciuta."
        shown = _balanced(expr.group(0).replace(" ", "")).replace("^", "**")
        try:
            value = _safe_eval(shown)
            return f"{shown} = {_format_number(value)}"
        except (ValueError, ZeroDivisionError, ArithmeticError, OverflowError, RecursionError):
            return "Operazione non esprimibile in questo dominio."

    # ── Conversioni unità ────────────────────────────────────────────────

    def _run_conversion(self, query: str) -> str:
        lowered = query.lower()
        m = _CONVERSION_RE.search(lowered)
        if not m:
            return self._run_calculator(query)
        try:
            value = float(m.group(1).replace(",", "."))
        except ValueError:
            return "Valore numerico non riconosciuto."
        from_unit = self._canonical_unit(m.group(2))
        to_unit = self._canonical_unit(m.group(3))
        if from_unit is None or to_unit is None:
            return "Conversione tra unità non supportata."

        converted = _convert_unit(value, from_unit, to_unit)
        if converted is None:
            return "Conversione tra categorie diverse non possibile."
        return f"{_format_number(value)} {m.group(2).strip()} = {_format_number(converted)} {m.group(3).strip()}"

    def _canonical_unit(self, raw: str) -> Optional[str]:
        return self._conversion_aliases.get(raw.strip().lower())


# ── utilities del modulo ──────────────────────────────────────────────────


def _normalize_expression_text(text: str) -> str:
    t = text.lower()
    t = re.sub(r"(\d+)\s+per\s+(\d+)", r"\1*\2", t)
    t = re.sub(r"(\d+)\s+x\s+(\d+)", r"\1*\2", t)
    t = re.sub(r"\bdiviso per\b|\bdivisa per\b", " / ", t)
    t = re.sub(r"\bdiviso\b|\bdivisa\b", " / ", t)
    t = t.replace("**", "^").replace("×", "*").replace("÷", "/").replace(",", ".")
    t = re.sub(r"\bquanto fa\b", " ", t)
    t = re.sub(r"\bquanto è\b|\bquanto e\b", " ", t)
    t = re.sub(r"\bquanto\b", " ", t)
    t = re.sub(r"\bcalcola\b|\bcalculate\b|\bconverti\b|\bconvert\b", " ", t)
    t = re.sub(r"\bal\s+quadrato\b", "^2", t)
    t = re.sub(r"\bal\s+cubo\b", "^3", t)
    t = re.sub(r"(?<=[\d)])\s+(?:elevat[oa]\s+)?(?:alla|a)\s+(?:potenza\s+)?(?=\d)", "^", t)
    t = re.sub(r"(?<=[\d)])\s+(?:più|piu)\s+(?=[\d(])", "+", t)
    t = re.sub(r"(?<=[\d)])\s+meno\s+(?=[\d(])", "-", t)
    t = re.sub(r"(?<=[\d)])\s+fratto\s+(?=[\d(])", "/", t)
    # A point between digits is the decimal comma already converted.
    t = re.sub(r"[?!:]|\.(?!\d)|(?<!\d)\.", " ", t)
    return t


def _is_a_whole_calculation(query: str) -> bool:
    """Whether the expression is all the request says: a piece of it is not its answer."""
    if _DATE.search(query):
        return False
    text = _normalize_expression_text(query)
    expr = _ARITHMETIC_EXPR.search(text)
    return bool(expr) and set((text[:expr.start()] + " " + text[expr.end():]).split()) <= _AROUND_AN_EXPRESSION


def _balanced(expr: str) -> str:
    """Drop unmatched parentheses at the ends of a captured expression."""
    while expr.startswith("(") and expr.count("(") > expr.count(")"):
        expr = expr[1:]
    while expr.endswith(")") and expr.count(")") > expr.count("("):
        expr = expr[:-1]
    return expr


def _safe_eval(expr: str) -> float:
    """Valuta espressioni aritmetiche semplici senza `eval` non sicuro."""

    _bin = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        # math.pow refuses at once what cannot be written: 9**9**9 froze AEON.
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: math.pow,
    }
    _un = {ast.UAdd: operator.pos, ast.USub: operator.neg}

    def _check(node: ast.AST):
        if isinstance(node, ast.Expression):
            return _check(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _bin:
            return _bin[type(node.op)](_check(node.left), _check(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _un:
            return _un[type(node.op)](_check(node.operand))
        raise ValueError("Espressione non supportata")

    return float(_check(ast.parse(expr, mode="eval")))


def _format_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return str(int(round(value)))
    return f"{value:.6g}"


def _build_conversion_aliases() -> Dict[str, str]:
    canonical = {
        "km": "km", "chilometri": "km", "kilometri": "km", "chilometro": "km", "kilometro": "km",
        "m": "m", "metri": "m",
        "cm": "cm", "centimetri": "cm", "centimetro": "cm",
        "mm": "mm", "millimetri": "mm", "millimetro": "mm",
        "miglia": "miglia", "miles": "miglia",
        "pollici": "pollici", "inches": "pollici",
        "piedi": "piedi", "feet": "piedi",
        "kg": "kg", "chilogrammi": "kg", "kilogrammi": "kg",
        "chilogrammo": "kg", "kilogrammo": "kg",
        "g": "g", "grammi": "g",
        "libbre": "libbre", "pounds": "libbre", "lb": "libbre",
        "once": "once", "ounces": "once", "oz": "once",
        "c": "c", "celsius": "c",
        "f": "f", "fahrenheit": "f",
        "s": "s", "secondi": "s",
        "min": "min", "minuti": "min",
        "h": "h", "ore": "h", "ora": "h",
        "giorni": "giorni", "giorno": "giorni",
    }
    aliases = {token: canonical.get(token, token) for token in _UNIT_TOKENS}
    aliases["ounces"] = "once"
    return aliases


# fattori di conversione: tutto verso l'unità base della categoria
_UNIT_FACTORS = {
    "km": ("length", 1000.0), "m": ("length", 1.0), "cm": ("length", 0.01),
    "mm": ("length", 0.001), "miglia": ("length", 1609.344),
    "pollici": ("length", 0.0254), "piedi": ("length", 0.3048),
    "kg": ("mass", 1.0), "g": ("mass", 0.001),
    "libbre": ("mass", 0.45359237), "once": ("mass", 0.028349523125),
    "s": ("time", 1.0), "min": ("time", 60.0), "h": ("time", 3600.0),
    "giorni": ("time", 86400.0),
}


def _convert_unit(value: float, from_unit: str, to_unit: str) -> Optional[float]:
    if from_unit == to_unit:
        return value
    if from_unit in ("c", "f") or to_unit in ("c", "f"):
        return _convert_temperature(value, from_unit, to_unit)
    src = _UNIT_FACTORS.get(from_unit)
    dst = _UNIT_FACTORS.get(to_unit)
    if src is None or dst is None or src[0] != dst[0]:
        return None
    return value * src[1] / dst[1]


def _convert_temperature(value: float, from_unit: str, to_unit: str) -> Optional[float]:
    if from_unit == to_unit:
        return value
    if from_unit == "c" and to_unit == "f":
        return value * 9.0 / 5.0 + 32.0
    if from_unit == "f" and to_unit == "c":
        return (value - 32.0) * 5.0 / 9.0
    return None
