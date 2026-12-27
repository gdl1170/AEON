"""Deterministic maths the Cognitive Query Router answers directly.

Percentages, fractions, roots, factorial, gcd/lcm, primality and linear
equations in one unknown; with ``AEON_CAREFUL_ANSWERS`` also second-degree
equations, proportions and the areas of common shapes. Each recogniser is
anchored on its own words and numbers, so a knowledge question ("cos'è un numero
primo?") is never taken. ``math_function_answer`` returns "" when nothing applies.
"""
from __future__ import annotations

import math
import re
from typing import Callable, Dict, List, Tuple

from core.source_definitions import careful

_NUM = r"(-?\d+(?:[.,]\d+)?)"
_INT = r"(\d+)"
_OF = r"\s+(?:di|del|della|dello|dei|delle|degli|of)\s+"

_NUMERATORS = {
    "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5,
    "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
}
_DENOMINATORS = {
    "mezzo": 2, "mezzi": 2, "terzo": 3, "terzi": 3, "quarto": 4, "quarti": 4,
    "quinto": 5, "quinti": 5, "sesto": 6, "sesti": 6, "settimo": 7, "settimi": 7,
    "ottavo": 8, "ottavi": 8, "nono": 9, "noni": 9, "decimo": 10, "decimi": 10,
}
FACTORIAL_LIMIT = 170
PRIME_LIMIT = 10 ** 12


def _num(text: str) -> float:
    return float(text.replace(",", "."))


def _fmt(value: float) -> str:
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return str(int(round(value)))
    return f"{value:.6g}"


def _percentage(t: str) -> str:
    m = re.search(_NUM + r"\s*(?:%|per\s*cento)" + _OF + _NUM, t)
    if not m:
        return ""
    p, base = _num(m.group(1)), _num(m.group(2))
    return f"Il {_fmt(p)}% di {_fmt(base)} è {_fmt(p * base / 100)}."


def _fraction(t: str) -> str:
    m = re.search(r"\bmet[àa]" + _OF + _NUM, t)
    if m:
        return f"La metà di {_fmt(_num(m.group(1)))} è {_fmt(_num(m.group(1)) / 2)}."
    words = "|".join(_NUMERATORS)
    dens = "|".join(_DENOMINATORS)
    m = re.search(rf"\b({words})\s+({dens})" + _OF + _NUM, t)
    if not m:
        return ""
    n, d, base = _NUMERATORS[m.group(1)], _DENOMINATORS[m.group(2)], _num(m.group(3))
    return f"{m.group(1)} {m.group(2)} di {_fmt(base)} = {n}/{d} × {_fmt(base)} = {_fmt(base * n / d)}."


def _root(t: str) -> str:
    m = re.search(r"\bradice\s+(quadrata|cubica)" + _OF + _NUM, t)
    if not m:
        return ""
    kind, x = m.group(1), _num(m.group(2))
    if kind == "quadrata":
        if x < 0:
            return f"La radice quadrata di {_fmt(x)} non esiste nei numeri reali."
        return f"La radice quadrata di {_fmt(x)} è {_fmt(math.sqrt(x))}."
    root = math.copysign(abs(x) ** (1 / 3), x)
    if abs(round(root) ** 3 - x) < 1e-9:
        root = round(root)
    return f"La radice cubica di {_fmt(x)} è {_fmt(root)}."


def _factorial(t: str) -> str:
    m = re.search(r"\bfattoriale" + _OF + _INT, t) or re.search(r"(?<![\d.])" + _INT + r"\s*!", t)
    if not m:
        return ""
    n = int(m.group(1))
    if n > FACTORIAL_LIMIT:
        return f"Il fattoriale di {n} è troppo grande per essere scritto qui (limite {FACTORIAL_LIMIT})."
    return f"{n}! = {math.factorial(n)}"


def _gcd_lcm(t: str) -> str:
    pair = r"\s+(?:di|tra|fra|of|between)\s+" + _INT + r"\s+(?:e|and)\s+" + _INT
    m = re.search(r"\b(?:massimo\s+comune\s+divisore|m\.?c\.?d\.?|gcd)" + pair, t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return f"Il massimo comune divisore di {a} e {b} è {math.gcd(a, b)}."
    m = re.search(r"\b(?:minimo\s+comune\s+multiplo|m\.?c\.?m\.?|lcm)" + pair, t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return f"Il minimo comune multiplo di {a} e {b} è {math.lcm(a, b)}."
    return ""


def _smallest_factor(n: int) -> int:
    if n % 2 == 0:
        return 2
    for f in range(3, math.isqrt(n) + 1, 2):
        if n % f == 0:
            return f
    return n


def _prime(t: str) -> str:
    m = (re.search(r"(?:^|\s)(?:il\s+)?(?:numero\s+)?" + _INT + r"\s+(?:è|e')\s+(?:un\s+)?(?:numero\s+)?primo\b", t)
         or re.search(r"\b(?:è|e')\s+(?:il\s+)?(?:numero\s+)?" + _INT + r"\s+(?:un\s+)?(?:numero\s+)?primo\b", t))
    if not m:
        return ""
    n = int(m.group(1))
    if n > PRIME_LIMIT:
        return ""
    if n < 2:
        return f"No: {n} non è primo (un numero primo è maggiore di 1)."
    f = _smallest_factor(n)
    if f == n:
        return f"Sì: {n} è primo (nessun divisore tra 2 e {math.isqrt(n)})."
    return f"No: {n} non è primo, {n} = {f} × {n // f}."


_EQUATION_CHARS = re.compile(r"^[\dx+\-*/^().\s=]+$")


def _is(value: float) -> str:
    """"= 3", or "≈ 1.41421" when what is written is rounded."""
    shown = _fmt(value)
    return ("= " if math.isclose(float(shown), value, rel_tol=1e-13) else "≈ ") + shown


def _second_degree(f: Callable[[float], float]) -> str:
    c = f(0.0)
    a, b = (f(1.0) + f(-1.0)) / 2 - c, (f(1.0) - f(-1.0)) / 2
    if abs(a) < 1e-12 or any(not math.isclose(f(x), a * x * x + b * x + c, rel_tol=1e-9, abs_tol=1e-9) for x in (2.0, -3.0, 0.5)):
        return ""  # of another degree
    delta = b * b - 4 * a * c
    shown = f"Δ = b² − 4ac = {delta:.15g}"
    if abs(delta) < 1e-12 * max(1.0, b * b):
        return f"Δ = b² − 4ac = 0. Una soluzione doppia: x {_is(-b / (2 * a))}."
    if delta < 0:
        return f"{shown}: nessuna soluzione nei numeri reali."
    q = -(b + math.copysign(math.sqrt(delta), b)) / 2  # no digits lost when b is large
    first, second = sorted((q / a, c / q))
    return f"{shown}. Due soluzioni: x {_is(first)} e x {_is(second)}."


#: "quali sono le soluzioni dell'equazione …", "quanto vale x se …".
_ASKS_TO_SOLVE = re.compile(
    r"^\W*(?:(?:risolvi|risolvere|trovare?|calcola|solve|quali|qual|sono|è|quanto|vale|le|la|il|soluzion[ei]|radic[ie]|di|della|per|equazione"
    r"|secondo\s+grado|x\s+(?:in|se|tale\s+che|nella))\s+|(?:nell|dell|l)['’]\s*)*:?\s*")


def _equation(t: str) -> str:
    text = (_ASKS_TO_SOLVE.sub("", t) if careful() else
            re.sub(r"^\s*(?:risolvi|risolvere|trova\s+x\s+(?:in|tale\s+che)|calcola\s+x\s+in|solve)\s*:?\s*", "", t))
    text = text.replace(",", ".").rstrip(" ?.!")
    if text.count("=") != 1 or "x" not in text or not _EQUATION_CHARS.match(text):
        return ""
    expr = re.sub(r"(?<=[\d)])\s*(?=[x(])|(?<=x)\s*(?=[\d(])", "*", text).replace("^", "**")
    left, right = (side.strip() for side in expr.split("="))
    from core.cognitive_query_router import _safe_eval

    def f(x: float) -> float:
        return (_safe_eval(left.replace("x", f"({x})"))
                - _safe_eval(right.replace("x", f"({x})")))

    try:
        b = f(0.0)
        a = f(1.0) - b
        if abs(f(2.0) - (2 * a + b)) > 1e-9:
            return _second_degree(f) if careful() else ""
    except (ValueError, ZeroDivisionError, ArithmeticError, SyntaxError):
        return ""
    if abs(a) < 1e-12:
        if abs(b) < 1e-12:
            return "L'equazione è vera per ogni valore di x."
        return "L'equazione non ha soluzioni."
    return f"x = {_fmt(-b / a)}"


_TERM = r"(x|\d+(?:[.,]\d+)?)"
_PROPORTION = re.compile(_TERM + r"\s*(?::|sta\s+a)\s*" + _TERM + r"\s*(?:=|come)\s*" + _TERM + r"\s*(?::|sta\s+a)\s*" + _TERM + r"(?![\w:])")
_AROUND_A_PROPORTION = frozenset("risolvi calcola trova x quanto vale la proporzione in nella il valore di questa se".split())


def _proportion(t: str) -> str:
    """"3 : 4 = x : 8", "3 sta a 4 come 6 sta a x"."""
    m = _PROPORTION.search(t)
    if not m or m.groups().count("x") != 1 or not set(re.findall(r"[^\W_]+", t[:m.start()] + " " + t[m.end():])) <= _AROUND_A_PROPORTION:
        return ""
    a, b, c, d = (None if term == "x" else _num(term) for term in m.groups())
    if b == 0 or d == 0:
        return "La proporzione non ha soluzione: un termine dopo «:» non può essere zero."
    one, other, under = (b, c, d) if a is None else (a, d, c) if b is None else (a, d, b) if c is None else (b, c, a)
    if not under or (b is None or d is None) and one * other == 0:
        return "La proporzione non ha soluzione."
    return f"x {_is(one * other / under)} ({_fmt(one)} × {_fmt(other)} / {_fmt(under)})."


_HOW_MUCH = r"(\d+(?:[.,]\d+)?|" + "|".join(_NUMERATORS) + r")\s+"
#: Price and weight grow with the quantity; the time taken by more workers does not.
_IN_PROPORTION = re.compile(
    r"^(?:se\s+)?" + _HOW_MUCH + r"([^\d?.,;]+?)\s+(cost|pes)(?:a|ano)\s+(\d+(?:[.,]\d+)?)\s*([€a-z]*)\s*[,.;]?\s+quanto\s+(\3(?:a|ano))\s+"
    + _HOW_MUCH.rstrip(r"\s+") + r"(?:\s+([^\d?.,;]+?))?\s*[?.]*$")


def _in_proportion(t: str) -> str:
    """"se 3 mele costano 6 euro, quanto costano 5?"; not "5 pere"."""
    m = _IN_PROPORTION.match(t)
    if not m:
        return ""
    many, thing, _, total, unit, verb, asked, other = m.groups()
    same = [w[:-1] if len(w) > 3 else w for w in (other or thing).split()]
    if same != [w[:-1] if len(w) > 3 else w for w in thing.split()]:
        return ""
    known, wanted = (float(_NUMERATORS[n]) if n in _NUMERATORS else _num(n) for n in (many, asked))
    if known <= 0:
        return ""
    value = _num(total) * wanted / known
    return (f"In proporzione, {_fmt(wanted)} {other or thing} {verb} {_is(value).removeprefix('= ')}{' ' + unit if unit else ''} "
            f"({_fmt(_num(total))} × {_fmt(wanted)} / {_fmt(known)}).")


_UNITS = {"millimetri": "mm", "centimetri": "cm", "decimetri": "dm", "metri": "m", "chilometri": "km"}
_ASKS_AN_AREA = re.compile(
    r"^\W*(?:(?:mi\s+)?(?:calcola|calcoli|trova|determina|dimmi|come\s+si\s+calcola)\s+|quanto\s+(?:è|misura|vale)\s+|quant['’]è\s+|qual\s+è\s+)?"
    r"(?:l['’]\s*|la\s+)?(?:area|superficie)\s+(?:di\s+un|del)\s+(quadrato|rettangolo|parallelogramma|triangolo|cerchio|rombo|trapezio)\b(.*)$")
_MEASURED = re.compile(r"\b(lat[oi]|bas[ei]|altezza|raggio|diametro|diagonal[ei])\b|(\d+(?:[.,]\d+)?)\s*(mm|cm|dm|m|km)?(?![\w.,]*\d|[a-zà-ù])")
_AROUND_A_MEASURE = frozenset("con di e che ha la il lo le i un una per x misura misurano lungo lunga maggiore minore pari a uguale è".split())
_SHAPES: Dict[str, Tuple[List[str], str, Callable[..., float]]] = {
    "quadrato": (["lato"], "{0} × {0}", lambda side: side * side),
    "rettangolo": (["base", "altezza"], "{0} × {1}", lambda base, height: base * height),
    "parallelogramma": (["base", "altezza"], "{0} × {1}", lambda base, height: base * height),
    "triangolo": (["base", "altezza"], "{0} × {1} / 2", lambda base, height: base * height / 2),
    "cerchio": (["raggio"], "π × {0}²", lambda radius: math.pi * radius * radius),
    "rombo": (["diagonale", "diagonale"], "{0} × {1} / 2", lambda one, other: one * other / 2),
    "trapezio": (["base", "base", "altezza"], "({0} + {1}) × {2} / 2", lambda one, other, height: (one + other) * height / 2),
}


def _area(t: str) -> str:
    """"l'area di un cerchio di raggio 5": every measure the shape needs, no other number."""
    m = _ASKS_AN_AREA.match(re.sub(r"\b(?:" + "|".join(_UNITS) + r")\b", lambda u: _UNITS[u.group()], t))
    if not m:
        return ""
    shape, rest = m.groups()
    if re.search(r"\blarg[oa]\b", rest):
        rest = re.sub(r"\blarg[oa]\b", "base", re.sub(r"\blung[oa]\b", "altezza", rest))
    if not set(re.findall(r"[^\W\d_]+", _MEASURED.sub(" ", rest))) <= _AROUND_A_MEASURE or "-" in rest:
        return ""
    name, sizes, units = "", [], set()
    for named, number, unit in _MEASURED.findall(rest):
        if named:
            name = {"i": named[:-1] + "o", "e": named}.get(named[-1], named) if named.startswith("lat") else re.sub(r"i$", "e", named)
            continue
        value = _num(number)
        sizes.append(("raggio", value / 2) if name == "diametro" else (name, value))
        units |= {unit} - {""}
    needed, formula, compute = _SHAPES[shape]
    if shape == "rettangolo" and [n for n, _ in sizes] in (["", ""], ["lato", "lato"]):
        sizes = list(zip(needed, (value for _, value in sizes)))
    sizes.sort(key=lambda size: needed.index(size[0]) if size[0] in needed else -1)
    if [n for n, _ in sizes] != needed or len(units) > 1:
        return ""
    values = [value for _, value in sizes]
    if min(values) <= 0:
        return "Una misura deve essere maggiore di zero."
    unit = f" {units.pop()}²" if units else ""
    return f"L'area del {shape} è {formula.format(*map(_fmt, values))} {_is(compute(*values))}{unit}."


_RECOGNISERS: List[Callable[[str], str]] = [
    _percentage, _fraction, _root, _factorial, _gcd_lcm, _prime, _equation,
]


def math_function_answer(text: str) -> str:
    """The computed answer for a maths request, or "" when none applies."""
    t = " ".join(str(text or "").lower().split())
    if careful():
        t = t.replace("²", "^2").replace("³", "^3").replace("−", "-")
    for recognise in _RECOGNISERS + ([_proportion, _in_proportion, _area] if careful() else []):
        try:
            answer = recognise(t)
        except OverflowError:  # a number of hundreds of digits
            answer = ""
        if answer:
            return answer
    return ""
