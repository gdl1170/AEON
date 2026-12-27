"""Abstention topic selection — pure helpers extracted from cognitive_router.

These functions decide which words an abstention may name back to the user:
question operators and verb forms are not topics, a retrieved memory sentence
is not the topic of a different question, and a multi-word name must be one
span of the query. They are pure (no router state) and
``core.cognitive_router`` imports them, so existing callers keep working.
"""

from __future__ import annotations

import re
from typing import List

from core.concept_validation_layer import (
    is_verb_form,
    verb_imperative_or_third_person_of,
)

_STOP_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
    "dei", "degli", "delle", "un", "uno", "una", "con", "su",
    "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
    "perche", "perché", "quale", "quali", "the", "a", "an", "is",
    "are", "was", "were", "do", "does", "did", "what", "which",
    "how", "where", "when", "why", "di", "a", "da", "in", "e",
    "è", "non", "se", "mi", "ti", "si", "ci", "vi",
}

_LINGUISTIC_OPERATORS = {
    "parlami", "dimmi", "spiegami", "raccontami", "descrivi",
    "illustrami", "fammi", "sapere",
    "tell", "explain", "describe", "show", "tell me",
    "quali", "quale", "qual", "come", "quanti", "quanto", "quanta",
    "cos", "cos'", "cos'è", "chi", "che", "cosa", "dove", "quando",
    "perché", "perche", "elenca", "elenco", "lista",
    "what", "which", "how", "why", "list", "count",
    # question verbs: "come funziona X?" asks about X, never about "funziona"
    "funziona", "funzionano", "funzionare", "serve", "servono", "significa",
    "significano", "succede", "succederebbe", "accade", "accadrebbe",
    "works", "work", "mean", "means",
}


_REFLEXIVE_CLITICS = {"si", "mi", "ti", "ci", "vi"}


_ELIDED_ARTICLE = re.compile(
    r"^(?:l|un|dell|all|dall|nell|sull|coll|quell|quest|d)['’]", re.IGNORECASE)

# Sentence/clause boundary: the two sentences of "…ordini. Analizza la …"
# are different requests and a topic must never be a span across them.
_CLAUSE_BOUNDARY = re.compile(r"[.?!;,\n]+")


# The word after an auxiliary is a participle ("Chi ha dipinto la Gioconda?"):
# a verb, never the topic an abstention names.
_AUXILIARIES = frozenset({"ha", "hanno", "ho", "hai", "abbiamo", "avete", "aveva", "avevano"})


def _topic_words(term: str) -> List[str]:
    """Lower-case words of a term with an elided article removed ("l'empire" -> "empire")."""
    return [w for w in (_ELIDED_ARTICLE.sub("", x) for x in str(term).lower().split()) if w]


def _clean_topic_terms(terms: List[str], query: str = "") -> List[str]:
    """Terms an abstention may name, each once, in query form.

    Strips edge punctuation ("nervoso?" -> "nervoso") and a leading elided
    article ("l'elio" -> "elio"), drops question operators and terms of two
    letters or fewer, merges terms made of the same words ("sole"/"Sole",
    "due più"/"più due"), drops a term every word of which is inside a longer
    kept term ("nervoso" inside "sistema nervoso", "Empire" inside "l'Empire
    State Building"), and drops any term containing a word that follows a
    reflexive clitic in the query ("il Sole si spegne": "spegne" is the verb).
    A kept term is written as the query spells it.
    """
    q = str(query or "")
    words = [_ELIDED_ARTICLE.sub("", w) for w in re.findall(r"[\wÀ-ÿ'’]+", q.lower())]
    verbs = {words[i + 1] for i in range(len(words) - 1)
             if words[i] in _REFLEXIVE_CLITICS or words[i] in _AUXILIARIES}
    instruction = _instruction_verbs(q)
    query_words = set(words)
    kept: List[tuple] = []
    seen = set()
    for t in terms or []:
        t = str(t or "").strip().strip("?!.,;:\"'«»()[] ").strip()
        t = _ELIDED_ARTICLE.sub("", t).strip()
        # Question words at the edges of a term are not part of the topic
        # ("cos'è ZzqxwvPlugh" -> "ZzqxwvPlugh").
        parts = t.split()
        while parts and parts[0].lower().strip("?!.,;:") in _LINGUISTIC_OPERATORS:
            parts.pop(0)
        while parts and parts[-1].lower().strip("?!.,;:") in _LINGUISTIC_OPERATORS:
            parts.pop()
        t = " ".join(parts).strip("?!.,;:\"'«»()[] ").strip()
        # A span across a sentence boundary ("ordini. analizza") is a
        # malformed concept, never a topic.
        if _CLAUSE_BOUNDARY.search(t):
            continue
        tw = _topic_words(t)
        key = frozenset(tw)
        if (len(t) <= 2 or not tw or t.lower() in _LINGUISTIC_OPERATORS
                or any(w in verbs or w in instruction for w in tw)
                or key in seen):
            continue
        # An abstention names what it does not know: a verb form the query
        # happened to carry ("mancano", "progettati") is not a topic, and
        # naming it would put the fragment back in the answer. Same closed
        # class as the concept gate; "dati"/"stati" stay (allow-list).
        if len(tw) == 1 and is_verb_form(tw[0]):
            continue
        # With a query, an abstention names only what the user named: a
        # retrieved memory sentence ("Abbiamo appena appreso che un router")
        # is not the topic of "Cos'è un router?".
        if q and not set(w.strip("?!.,;:\"'«»()[]") for w in tw) <= query_words:
            continue
        seen.add(key)
        kept.append((t, key))
    spans: List[list] = []  # [start, end] in the query, or [-1, term]
    for t, key in kept:
        if any(key < other for _, other in kept):
            continue
        at = q.lower().find(t.lower()) if q else -1
        if q and at < 0:
            # The words are in the query but not as one span ("ordini
            # analizza" across a full stop): not something the user named.
            continue
        if at < 0:
            spans.append([-1, t])
            continue
        # terms overlapping in the query are one name: "Empire State" +
        # "State Building" -> "Empire State Building"
        for sp in spans:
            if sp[0] >= 0 and at < sp[1] and sp[0] < at + len(t):
                sp[0], sp[1] = min(sp[0], at), max(sp[1], at + len(t))
                break
        else:
            spans.append([at, at + len(t)])
    out: List[str] = []
    for a, b in spans:
        term = b if a < 0 else q[a:b]
        if term not in out:
            out.append(term)
    return out


_ARTICLES = {"il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "del", "dello",
             "della", "dei", "degli", "delle", "al", "allo", "alla", "ai", "agli", "alle",
             "nel", "nello", "nella", "nei", "negli", "nelle", "sul", "sullo", "sulla",
             "sui", "sugli", "sulle", "dal", "dallo", "dalla", "dai", "dagli", "dalle",
             "the", "a", "an"}
_OF_LINKS = {"di", "del", "dello", "della", "dei", "degli", "delle", "of"}


def _instruction_verbs(query: str) -> set:
    """Imperative verbs that tell AEON what to do ("Analizza la ...").

    Closed class and question-shaped: a clause-initial word that is an
    imperative / 3rd-singular form of a lexicon verb ("Analizza il modello",
    "Analizza startup"). The general concept gate never uses these forms
    because -a also makes nouns ("domanda", "ricerca"); an abstention only
    applies it to a verb that opens a clause of the question.
    """
    out = set()
    for clause in _CLAUSE_BOUNDARY.split(str(query or "")):
        toks = re.findall(r"[\wÀ-ÿ'’]+", clause)
        if len(toks) < 2:
            continue
        first = toks[0]
        if verb_imperative_or_third_person_of(first) is not None:
            out.add(first.lower())
    return out


def _nominal_topic(query: str, entities: List[str]) -> str:
    """The noun phrase the question is about, read from the query's shape.

    A query word is a noun when an article precedes it ("produce la
    fotosintesi" -> "fotosintesi"), it carries an elided article
    ("l'Empire"), or it is capitalised after the first word ("chi è Andrea
    Camilleri"). A following capitalised word or masculine/plural adjective
    continues the name ("sistema nervoso"), and "di"/"della" joins two names
    ("senso della vita"). The longest phrase wins, the first on a tie. Only
    words the router extracted as entities count; "" when none is a noun.
    Phrases never cross a sentence/clause boundary.
    """
    known = {w.lower() for e in entities or [] for w in _topic_words(str(e))}
    known -= _instruction_verbs(query)
    phrases: List[List[str]] = []
    for clause in _CLAUSE_BOUNDARY.split(str(query or "")):
        raw = re.findall(r"[\wÀ-ÿ'’]+", clause)
        toks = []  # (word, lower, nominal)
        for i, w in enumerate(raw):
            stripped = _ELIDED_ARTICLE.sub("", w)
            low = stripped.lower()
            prev = raw[i - 1].lower() if i else ""
            nominal = low in known and (
                stripped != w or prev in _ARTICLES or (i > 0 and stripped[:1].isupper()))
            toks.append((stripped, low, nominal))
        i = 0
        while i < len(toks):
            word, low, nominal = toks[i]
            if not nominal:
                i += 1
                continue
            run = [word]
            plural = i > 0 and raw[i - 1].lower() in {"i", "gli", "le"}
            j = i + 1
            while j < len(toks):
                w2, l2, n2 = toks[j]
                if plural and l2.endswith("no"):
                    break  # "le foglie sono", "i gatti dormono": the verb
                if l2 in known and (w2[:1].isupper() or n2 or l2[-1:] in ("o", "i")) \
                        and not (w2[:1].islower() and run[-1][:1].isupper()):
                    run.append(w2)
                    j += 1
                elif (l2 in _OF_LINKS and j + 1 < len(toks) and toks[j + 1][2]):
                    run.extend([w2, toks[j + 1][0]])
                    j += 2
                else:
                    break
            phrases.append(run)
            i = j
    if not phrases:
        return ""
    best = max(phrases, key=len)
    return " ".join(best)


def prefer_nominal_topic(terms: List[str], entities: List[str], query: str) -> List[str]:
    """Abstention terms led by the noun phrase of the question.

    The normaliser may hand over a fragment ("montagna più") or a sentence
    opener ("Secondo"); the question's own noun phrase ("montagna", "senso
    della vita") is what was asked. Other proper names the query spells with a
    capital stay ("tra il Quorbit e il Zentar"). Without a noun phrase the
    terms are returned unchanged.
    """
    if not query:
        return terms
    nominal = _nominal_topic(query, list(terms or []) + list(entities or []))
    if not nominal:
        return terms
    nw = set(_topic_words(nominal))
    rest = [t for t in terms
            if t[:1].isupper() and set(_topic_words(t)).isdisjoint(nw)
            and _nominal_topic(query, [t]) == t]
    return [nominal] + rest


def _abstention_topic(query: str, entities: List[str], concepts: List[str]) -> str:
    """The topic an abstention names: the longest query span made of known terms.

    "Perché Ultimate Raspberry usa Linux?" with entities [Ultimate, Raspberry,
    Linux] names "Ultimate Raspberry", not "Ultimate". Question verbs are never
    a topic. Falls back to the first remaining term, or "".
    """
    instruction = _instruction_verbs(query)
    terms = [str(t) for t in list(entities or []) + list(concepts or []) if str(t).strip()]
    usable: List[str] = []
    for t in terms:
        low = t.lower()
        if low in _LINGUISTIC_OPERATORS or low in instruction:
            continue
        if _CLAUSE_BOUNDARY.search(t.strip("?!.,;:\"'«»()[] ")):
            continue
        tw = _topic_words(t)
        if not tw or (len(tw) == 1 and is_verb_form(tw[0])):
            continue
        usable.append(t)
    terms = usable
    if not terms:
        return ""
    nominal = _nominal_topic(query, terms)
    if nominal:
        return nominal
    known = {w.lower() for t in terms for w in t.split()}
    words = re.findall(r"[\wÀ-ÿ'’]+", str(query or ""))
    best: List[str] = []
    run: List[str] = []
    for clause in _CLAUSE_BOUNDARY.split(str(query or "")):
        run = []
        for w in re.findall(r"[\wÀ-ÿ'’]+", clause) + [""]:
            if w and w.lower() in known:
                run.append(w)
                continue
            if len(run) > len(best):
                best = run
            run = []
    whole = {t.lower() for t in terms}
    if len(best) > 1 and " ".join(best).lower() not in whole:
        # a span of separate terms; keep it only if it is one name in the query
        return " ".join(best)
    if best and " ".join(best).lower() in whole:
        return " ".join(best)
    # Never name a term the question does not contain.
    qwords = {w.lower() for w in words}
    for t in terms:
        if set(_topic_words(t)) <= qwords:
            return t
    return ""


