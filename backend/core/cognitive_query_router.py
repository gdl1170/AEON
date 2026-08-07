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
import operator
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

log = logging.getLogger("aeon")


class QueryCategory(str, Enum):
    COMPUTATIONAL = "Computational Query"
    KNOWLEDGE = "Knowledge Query"
    REASONING = "Reasoning Query"
    TRANSFORMATION = "Transformation Query"
    ACTION = "Action Query"


_HANDLERS: Dict[QueryCategory, str] = {
    QueryCategory.COMPUTATIONAL: "Calculator",
    QueryCategory.KNOWLEDGE: "KnowledgeLayer",
    QueryCategory.REASONING: "ReasoningEngine",
    QueryCategory.TRANSFORMATION: "LanguageProcessing",
    QueryCategory.ACTION: "ExecutionLayer",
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
_ARITHMETIC_EXPR = re.compile(
    r"[-+]?\d+(?:[.,]\d+)?(?:\s*" + _ARITHMETIC_OPERATOR +
    r"\s*[-+]?\d+(?:[.,]\d+)?)+"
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
_CONVERSION_WORDS = ("converti", "conversione", "convert", "conversion", "quanto fa")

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
    "riassumi", "riassunto", "summarize", "summary",
    "sintetizza", "synthetize", "riscrivi", "rewrite",
    "riformula", "parafrasi", "paraphrase",
    "in inglese", "in francese", "in tedesco", "in spagnolo",
    "in italiano", "in english", "in french",
]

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

        # 1. Computational Query: operazioni deterministiche
        arithmetic = _ARITHMETIC_EXPR.search(_normalize_expression_text(q))
        if arithmetic:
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
        if any(w in lowered for w in _CONVERSION_WORDS) and re.search(r"\d", q):
            return self._build_route(
                q, QueryCategory.COMPUTATIONAL, 0.95,
                "conversion_keyword", "Richiesta di calcolo/conversione.",
                answer=self._run_calculator(q),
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
                )

        # 4. Reasoning Query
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
        expression = expr.group(0).replace(" ", "").replace("^", "**")
        try:
            value = _safe_eval(expression)
            return f"{expression} = {_format_number(value)}"
        except (ValueError, ZeroDivisionError, ArithmeticError, OverflowError):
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
    t = re.sub(r"(\d)\s+per\s+(\d)", r"\1*\2", t)
    t = re.sub(r"(\d)\s+x\s+(\d)", r"\1*\2", t)
    t = t.replace("**", "^").replace("×", "*").replace("÷", "/").replace(",", ".")
    t = re.sub(r"\bquanto fa\b", " ", t)
    t = re.sub(r"\bquanto è\b|\bquanto e\b", " ", t)
    t = re.sub(r"\bquanto\b", " ", t)
    t = re.sub(r"\bcalcola\b|\bcalculate\b|\bconverti\b|\bconvert\b", " ", t)
    t = re.sub(r"[\?\.!:]", " ", t)
    return t


def _safe_eval(expr: str) -> float:
    """Valuta espressioni aritmetiche semplici senza `eval` non sicuro."""

    _bin = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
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
