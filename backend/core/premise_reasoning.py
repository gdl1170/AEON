"""Deduction from premises written in the question itself.

"Tutti gli uomini sono mortali. Socrate è un uomo. Socrate è mortale?" is
decided by the stated premises alone: nothing is read from or written to the
Knowledge Graph. Two modes:

* propositional, when a premise is a conditional ("se A, B"): modus ponens,
  modus tollens and their chains over the stated facts;
* syllogistic otherwise: every premise must be read by the canonical extractor
  (is_a / has / disjoint_with), then is_a chains, inherited possession and a
  stated disjointness decide.

When the premises are understood but do not decide the question the answer is
``NOT_DECIDED``; when they are not understood the answer is "" and the request
goes on to the normal path.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

NOT_DECIDED = "Dalle premesse date non segue né che sì né che no"

_SENTENCE_SPLIT = re.compile(r"(?<=[.;!])\s+")
_IF = re.compile(r"^(?:se|qualora|supponendo\s+che|assumendo\s+che)\s+", re.IGNORECASE)
_HYPOTHESIS = re.compile(
    r"^(?:se|supponendo\s+che|assumendo\s+che|dato\s+che|sapendo\s+che)\s+(.+),\s*(?:allora\s+)?(.+)$",
    re.IGNORECASE)
_NOT = re.compile(r"(?:^|\s)non\s+")
_SYLLOGISM_PREDICATES = {"is_a", "has", "disjoint_with"}


def _quote(text: str) -> str:
    return text.strip().rstrip(" .;!?,")


def _clause(text: str) -> str:
    text = re.sub(r"^(?:allora|quindi|dunque|è\s+vero\s+che)\s+", "", text.strip().lower())
    return " ".join(text.strip(" .;!?,").split())


def _literal(text: str) -> Tuple[str, bool]:
    """(positive form, truth) of an atomic clause: "non piove" -> ("piove", False)."""
    c = _clause(text)
    if _NOT.search(c):
        return " ".join(_NOT.sub(" ", c, count=1).split()), False
    return c, True


def _split(query: str) -> Optional[Tuple[List[str], str, bool]]:
    """(premises, question, hypothetical) or None when there are no premises."""
    text = str(query or "").strip()
    if not text.endswith("?"):
        return None
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(text[:-1].strip()) if p.strip()]
    if len(parts) > 1:
        return parts[:-1], parts[-1], False
    m = _HYPOTHESIS.match(parts[0]) if parts else None
    if not m:
        return None
    premises = [p for p in re.split(r"\s+e\s+", m.group(1)) if p.strip()]
    return premises, m.group(2), True


# ── propositional mode ────────────────────────────────────────────────────

def _conditional(premise: str, facts: List[str], question: str):
    """(antecedent, consequent) of "se A, B" / "se A allora B" / "se A B"."""
    body = _IF.sub("", _clause(premise), count=1)
    for sep in (", allora ", " allora ", ", "):
        if sep in body:
            a, b = body.split(sep, 1)
            return a, b
    for f in facts + [question]:
        if body.startswith(f + " "):
            return f, body[len(f) + 1:]
        if body.endswith(" " + f):
            return body[: -len(f) - 1], f
    return None


def _propositional(premises: List[str], question: str) -> str:
    raw_facts = [p for p in premises if not _IF.match(_clause(p))]
    positives = [_literal(f)[0] for f in raw_facts] + [_clause(f) for f in raw_facts]
    q_pos, q_val = _literal(question)
    rules = []
    for p in premises:
        if _IF.match(_clause(p)):
            split = _conditional(p, positives, q_pos)
            if split is None:
                return ""
            rules.append((_literal(split[0]), _literal(split[1]), p.strip()))
    known: Dict[str, Tuple[bool, List[str]]] = {}
    for f in raw_facts:
        pos, val = _literal(f)
        if pos in known and known[pos][0] != val:
            return f"Le premesse sono in contraddizione su «{pos}»."
        known[pos] = (val, [f"«{_quote(f)}»"])
    changed = True
    while changed:
        changed = False
        for (a, av), (b, bv), text in rules:
            if a in known and known[a][0] == av and b not in known:
                known[b] = (bv, known[a][1] + [f"«{_quote(text)}» (modus ponens)"])
                changed = True
            elif b in known and known[b][0] != bv and a not in known:
                known[a] = (not av, known[b][1] + [f"«{_quote(text)}» (modus tollens)"])
                changed = True
            elif a in known and known[a][0] == av and known.get(b, (bv,))[0] != bv:
                return f"Le premesse sono in contraddizione su «{b}»."
    if q_pos not in known:
        return f"{NOT_DECIDED}: nessuna premessa porta a «{q_pos}»."
    value, steps = known[q_pos]
    verdict = "Sì" if value == q_val else "No"
    rule = "modus tollens" if any("tollens" in s for s in steps) else "modus ponens"
    return f"{verdict}, per {rule}: " + "; ".join(steps) + "."


# ── syllogistic mode ──────────────────────────────────────────────────────

#: Plurals the number-ending rule cannot derive ("uomini" is not "uomi" + i).
_IRREGULAR_PLURALS = {"uomini": "uomo", "dei": "dio", "buoi": "bue", "mogli": "moglie"}


def _singular(label: str) -> str:
    return " ".join(_IRREGULAR_PLURALS.get(w, w) for w in label.lower().split())


def _same(a: str, b: str) -> bool:
    from core.causal_chain import _property_words, _same_words
    words = _property_words(_singular(b))
    return bool(words) and _same_words(_singular(a), words)


def _syllogistic(premises: List[str], question: str) -> str:
    from core.causal_chain import _LEAD_ARTICLE, _POLAR
    from core.knowledge_extraction import extract_knowledge

    m = _POLAR.match(question.strip().rstrip("?") + "?")
    if m is None or _NOT.search(" " + question.lower()):
        return ""
    subject = _LEAD_ARTICLE.sub("", m.group("subject").strip()).strip()
    obj = _LEAD_ARTICLE.sub("", m.group("object").strip()).strip()
    asked = "has" if m.group("has") else ("is_a" if m.group("copula") else "")
    if not asked or not subject or not obj:
        return ""
    edges: List[Tuple[str, str, str, str]] = []
    for p in premises:
        triples = [(r.subject, r.predicate, r.object)
                   for r in extract_knowledge(p, source="question:premise").relations
                   if r.predicate in _SYLLOGISM_PREDICATES]
        if not triples:
            return ""
        edges += [(s, pr, o, p.strip()) for s, pr, o in triples]

    def up(start: str) -> List[Tuple[str, List[Tuple[str, str, str, str]]]]:
        seen, queue = [(start, [])], [(start, [])]
        while queue:
            label, path = queue.pop(0)
            for e in edges:
                if e[1] == "is_a" and _same(e[0], label) and not any(_same(e[2], s) for s, _ in seen):
                    seen.append((e[2], path + [e]))
                    queue.append(seen[-1])
        return seen

    yes: List = []
    for label, path in up(subject):
        if asked == "is_a" and path and _same(label, obj):
            yes = path
            break
        if asked == "has":
            hit = next((e for e in edges if e[1] == "has" and _same(e[0], label) and _same(e[2], obj)), None)
            if hit:
                yes = path + [hit]
                break
    no: List = []
    if asked == "is_a":
        targets = up(obj)
        for label, path in up(subject):
            for tlabel, tpath in targets:
                hit = next((e for e in edges if e[1] == "disjoint_with" and (
                    (_same(e[0], label) and _same(e[2], tlabel))
                    or (_same(e[2], label) and _same(e[0], tlabel)))), None)
                if hit:
                    no = path + [hit] + tpath
                    break
            if no:
                break
    def cite(path: List) -> str:
        return "; ".join(dict.fromkeys(f"«{_quote(e[3])}»" for e in path))

    if yes and no:
        return f"Le premesse sono in contraddizione: {cite(yes)}; ma {cite(no)}."
    chosen, verdict = (yes, "Sì") if yes else (no, "No") if no else ([], "")
    if not chosen:
        return f"{NOT_DECIDED}: nessuna catena di premesse collega «{subject}» a «{obj}»."
    return f"{verdict}, per deduzione dalle premesse {cite(chosen)}."


def premise_answer(query: str) -> str:
    """Answer decided by premises stated in ``query``, or "" when there are none."""
    split = _split(query)
    if split is None:
        return ""
    premises, question, _hypothetical = split
    if any(_IF.match(_clause(p)) for p in premises):
        return _propositional(premises, question)
    return _syllogistic(premises, question)
