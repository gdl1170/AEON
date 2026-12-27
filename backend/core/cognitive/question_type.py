"""Question-type classification for the /ask pipeline.

Extracted verbatim from ``api.routes.ask`` (module-level table plus
``_detect_question_type``). Pure string matching, no state, no I/O: the
classification feeds memory augmentation, module selection and the router.
"""

from __future__ import annotations

from typing import Dict


def detect_question_type(question: str) -> str:
    q = question.lower().strip()
    scores: Dict[str, float] = {}
    for qtype, patterns in QUESTION_TYPES.items():
        score = sum(2.0 if p in q else 0.0 for p in patterns)
        if score > 0:
            scores[qtype] = score
    if not scores:
        return "knowledge"
    return max(scores, key=scores.get)


QUESTION_TYPES = {
    "knowledge": [
        "what is",
        "what are",
        "who is",
        "where is",
        "when did",
        "explain",
        "define",
        "describe",
        "tell me about",
        "what does",
        "meaning of",
        "definition",
        "capitale",
        "significa",
        "cos'è",
        "che cos'è",
    ],
    "reasoning": [
        "why",
        "how does",
        "how can",
        "if",
        "then",
        "therefore",
        "explain why",
        "what if",
        "logical",
        "reason",
        "prove",
        "perché",
        "quindi",
        "se",
        "allora",
        "dimostra",
    ],
    "language": [
        "translate",
        "meaning",
        "word",
        "language",
        "say in",
        "grammar",
        "sentence",
        "traduci",
        "lingua",
        "parola",
        "francese",
        "italiano",
        "inglese",
        "haiku",
        "poem",
        "poesia",
        "etimologia",
    ],
    "creativity": [
        "create",
        "imagine",
        "invent",
        "write a story",
        "design",
        "what if",
        "futuristic",
        "dream",
        "inventa",
        "immagina",
        "racconto",
        "crea",
        "colore",
        "futuristica",
    ],
    "identity": [
        "who are you",
        "your name",
        "describe yourself",
        "your purpose",
        "what are you",
        "your identity",
        "chi sei",
        "esistenza",
        "valori",
        "ti definisci",
        "yourself",
        "your values",
    ],
    "autonomy": [
        "what should i",
        "plan",
        "goal",
        "next step",
        "improve",
        "what to do",
        "suggerisci",
        "piano",
        "obiettivo",
        "migliorare",
    ],
    "stability": [
        "consistent",
        "change your mind",
        "same as before",
        "yesterday",
        "coerente",
        "cambiare idea",
        "cambiato",
        "stesso",
    ],
}
