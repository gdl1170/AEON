"""The last check of an answer, and what it may say.

With ``AEON_ANSWER_GATE`` on, every answer is taken apart into claims and each claim is held against its
evidence. What is not supported is taken out or qualified, then everything is checked again: the result
shown is that of the second check. Same input and same rules, same result. Off by default; ``run.sh`` turns it on.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core.integrity import context as ctx
from core.integrity import noise
from core.integrity.claims import (
    CITED,
    CONTEXTUAL_FACT,
    DEDUCED_FACT,
    DISPUTED,
    EXPLICIT_FACT,
    QUOTE,
    RECORD,
    Claim,
    Evidence,
    Library,
    Reading,
    read,
    split_sources,
    words,
)

FLAG = "AEON_ANSWER_GATE"
VERSION = "answer-gate/1"
PASS, FAIL, WARNING, NOT_EVALUATED, INSUFFICIENT_EVIDENCE = "PASS", "FAIL", "WARNING", "NOT_EVALUATED", "INSUFFICIENT_EVIDENCE"
VERIFIED, QUALIFIED, BLOCKED, NOT_APPLICABLE = "VERIFIED_RESPONSE", "QUALIFIED_RESPONSE", "RESPONSE_BLOCKED", "NOT_APPLICABLE"

#: check -> (the name the interface already uses, does its failure stop the answer?)
CHECKS: Dict[str, Tuple[str, bool]] = {
    "QUERY_ALIGNMENT": ("query_alignment", False), "CONCEPT_RELEVANCE": ("concept_relevance", False), "EVIDENCE_SUPPORT": ("supported_only", True),
    "RELATION_CORRECTNESS": ("relations_correct", True), "REASONING_JUSTIFICATION": ("reasoning_justifies", True), "SOURCE_CONSISTENCY": ("source_relevance", True),
    "CONFIDENCE_COHERENCE": ("confidence_coherent", False), "NOISE_CONTAMINATION": ("noise_free", True), "CONTRADICTION_CHECK": ("no_contradiction", True),
    "COMPLETENESS": ("complete", False)}
#: Answers that state nothing about the world: greetings, reports on AEON itself, declared limits of the program.
_NO_KNOWLEDGE_CLAIMS = frozenset(("conversational", "self_reflection", "self_evolution", "source_evolution", "capability_unavailable", "refusal", "ethical_refusal", "pipeline_error"))
_ABSTAINS = frozenset(("no_knowledge", "low_confidence"))
#: No answer with these results may show more than this.
CAP_QUALIFIED, CAP_BLOCKED = 0.6, 0.39
_ASKS_WHAT = re.compile(r"^\W*(?:che\s+)?cos(?:a|['’])\s*(?:è|e['’]?|sono)\b|^\W*what\s+(?:is|are)\b", re.IGNORECASE)
_YES_NO = re.compile(r"^\W*(?!chi\b|cos|che\b|qual|quant|dove|quando|come\b|perch|parla|spieg|descriv|dimmi|what|who|where|when|why|how|which)(?P<a>[^?]{2,60}?)\s+(?:è|sono|is|are)\s+(?P<b>[^?]{2,80})\?", re.IGNORECASE)


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Check:
    check_id: str
    result: str
    reason: str
    evidence_ids: List[str] = field(default_factory=list)
    affected_claims: List[str] = field(default_factory=list)
    critical: bool = False
    timestamp: float = 0.0
    validator_version: str = VERSION


@dataclass
class Material:
    """All the gate looks at. Nothing else decides."""

    query: str
    answer: str
    mode: str
    confidence: float
    library: Library
    topic: str = ""
    concepts: Sequence[str] = ()
    relations: Sequence[Mapping[str, Any]] = ()
    conflicts: Sequence[Tuple[str, str]] = ()
    exercise: Callable[[str], bool] = lambda s: False
    says: Callable[[Mapping[str, Any]], bool] = lambda r: True


@dataclass
class Report:
    outcome: str
    answer: str
    confidence: float
    checks: List[Check]
    first_checks: List[Check]
    claims: List[Claim]
    removed: List[Claim]
    evidence: List[Evidence]
    sources: List[Dict[str, Any]]
    notes: List[str]
    dimensions: Dict[str, Any]
    trace: List[Dict[str, Any]]
    query: str = ""
    at: float = 0.0
    version: str = VERSION

    def result(self, check: str) -> str:
        return next((c.result for c in self.checks if c.check_id == check), NOT_EVALUATED)

    def shown(self) -> Dict[str, bool]:
        """The checks as the interface lists them; one that was not made is left out, not passed."""
        return {CHECKS[c.check_id][0]: c.result in (PASS, WARNING) for c in self.checks if c.result != NOT_EVALUATED}

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["counts"] = {"claims": len(self.claims), "supported": sum(c.supported for c in self.claims), "removed": len(self.removed),
                         "sources": len(self.sources), "documents": len({s["source_id"] for s in self.sources})}
        return out


# ── the ten checks ────────────────────────────────────────────────────────────────
def examine(m: Material, r: Reading, answer: str, confidence: float, now: float) -> List[Check]:
    out: List[Check] = []
    facts = r.claims
    silent = not facts and (m.mode in _ABSTAINS or bool(re.match(r"\W*non lo so\b", answer, re.IGNORECASE)))

    def result_of(name: str, result: str, reason: str, claims: Sequence[Claim] = ()) -> None:
        out.append(Check(name, result, reason, sorted({e for c in claims for e in c.evidence_ids}), [c.id for c in claims], CHECKS[name][1], now))

    if m.mode in _NO_KNOWLEDGE_CLAIMS:
        for name in CHECKS:
            result_of(name, NOT_EVALUATED, "la risposta non afferma conoscenza sul mondo")
        return out
    asked, said = set(words(m.query)), set(words(answer))
    close = {a for a in asked for b in said if a[:5] == b[:5]}
    result_of("QUERY_ALIGNMENT", PASS if close or m.mode == "computational" else WARNING, "la risposta riprende: " + ", ".join(sorted(close)[:5]) if close else
        "è il risultato del calcolo chiesto" if m.mode == "computational" else "la risposta non riprende nessuna parola della domanda")
    named = [c for c in m.concepts if set(words(c)) & (asked | said)]
    result_of("CONCEPT_RELEVANCE", PASS if named else NOT_EVALUATED if not m.concepts or m.mode == "computational" else WARNING, "concetti usati: " + ", ".join(named[:4]) if named else "nessun concetto del grafo usato" if not m.concepts
        else "i concetti attivati non compaiono né nella domanda né nella risposta")
    bare = [c for c in facts if not c.supported]
    result_of("EVIDENCE_SUPPORT", FAIL if bare else INSUFFICIENT_EVIDENCE if silent else PASS if facts else NOT_EVALUATED,
        f"{len(bare)} affermazioni su {len(facts)} non sostenute: {bare[0].reason}" if bare else "AEON dichiara di non sapere: non c'è nulla da sostenere" if silent
        else f"{len(facts)} affermazioni su {len(facts)} sostenute" if facts else "nessuna affermazione da sostenere", bare or facts)
    wrong, linked = [c for c in facts if c.relation_ok is False], [c for c in facts if c.relation_ok is not None]
    result_of("RELATION_CORRECTNESS", FAIL if wrong else PASS if linked else NOT_EVALUATED, f"«{wrong[0].text}»: la frase della fonte non dice questa relazione" if wrong else
        f"{len(linked)} relazioni rilette nella loro frase" if linked else "la risposta non riformula relazioni: cita le frasi", wrong or linked)
    deduced = [c for c in facts if c.kind == DEDUCED_FACT]
    loose = [c for c in deduced if not c.supported]
    result_of("REASONING_JUSTIFICATION", FAIL if loose else PASS if deduced else NOT_EVALUATED, "una conclusione non segue dalle premesse" if loose else
        "la conclusione segue dalle premesse citate" if deduced else "la risposta non trae conclusioni", loose or deduced)
    used = {e.source_id for c in facts for i in c.evidence_ids for e in [r.evidence[i]] if e.source_id}
    stray = [s for s in r.cited if m.library.id_of(s) not in used] if not any(c.kind == DISPUTED for c in facts) else []
    missing = [c for c in facts if c.supported and c.kind in (EXPLICIT_FACT, CONTEXTUAL_FACT) and c.evidence_ids and not any(r.evidence[i].source for i in c.evidence_ids)]
    result_of("SOURCE_CONSISTENCY", FAIL if stray or missing else PASS if used else NOT_EVALUATED, f"citata una fonte che non sostiene nulla: {stray[0]}" if stray else "manca la fonte di un'affermazione" if missing
        else f"{len(used)} documenti, tutti usati" if used else "nessuna fonte da controllare", missing)
    dirty = [c for c in facts if any(r.evidence[i].noise in (noise.EXERCISE, noise.POTENTIAL_NOISE, noise.TABLE_CONTENT, noise.PAGE_NUMBER) for i in c.evidence_ids)]
    result_of("NOISE_CONTAMINATION", FAIL if dirty else PASS if facts else NOT_EVALUATED, f"«{dirty[0].text[:60]}»: {dirty[0].reason}" if dirty else "nessun frammento estraneo" if facts else "nessun testo citato", dirty)
    split = [c for c in facts if c.kind == DISPUTED]
    result_of("CONTRADICTION_CHECK", FAIL if m.conflicts or split else PASS if facts else NOT_EVALUATED, f"le fonti sono in conflitto: {' / '.join(x for x in m.conflicts[0] if x)}" if m.conflicts else "la risposta riporta un conflitto fra le fonti" if split else
        "nessun conflitto registrato su questo concetto" if facts else "nessuna affermazione da confrontare")
    open_ = [c for c in facts if any(r.evidence[i].support == ctx.UNRESOLVED_CONTEXT for i in c.evidence_ids)]
    defines = not _ASKS_WHAT.search(m.query) or any(_says_what(c, m.topic) for c in facts)
    result_of("COMPLETENESS", INSUFFICIENT_EVIDENCE if silent else NOT_EVALUATED if not facts else WARNING if open_ or not defines else PASS, "manca l'informazione chiesta" if silent else
        "una frase rimanda a qualcosa che non si riesce a stabilire" if open_ else "nessuna frase dice che cos'è" if facts and not defines else "la domanda ha una risposta", open_)
    critical = any(c.result == FAIL and c.critical for c in out)
    limit = CAP_BLOCKED if critical or silent else CAP_QUALIFIED if any(c.result in (FAIL, WARNING, INSUFFICIENT_EVIDENCE) for c in out) else 1.0
    result_of("CONFIDENCE_COHERENCE", PASS if confidence <= limit + 0.005 else FAIL, f"confidenza {confidence:.2f}, limite {limit:.2f} dati i risultati degli altri controlli")
    order = list(CHECKS)
    return sorted(out, key=lambda c: order.index(c.check_id))


def _says_what(c: Claim, topic: str) -> bool:
    return bool(re.search(r"(?<!\w)(?:è|sono|e['’]|is|are|indica|si intende|means)(?!\w)", c.text)) and (not topic or bool(set(words(topic)) & set(words(c.text))))


def outcome_of(m: Material, checks: Sequence[Check], removed: Sequence[Claim]) -> str:
    if m.mode in _NO_KNOWLEDGE_CLAIMS:
        return NOT_APPLICABLE
    results = {c.check_id: c for c in checks}
    if any(c.result == FAIL and c.critical and c.check_id != "CONTRADICTION_CHECK" for c in checks):
        return BLOCKED
    if results["EVIDENCE_SUPPORT"].result == INSUFFICIENT_EVIDENCE:
        return BLOCKED
    if removed or any(c.result in (FAIL, WARNING) for c in checks):
        return QUALIFIED
    return VERIFIED


# ── correcting the answer ────────────────────────────────────────────────────────
def repair(m: Material, r: Reading) -> Tuple[str, List[Claim]]:
    """The answer without what nothing supports, and with only the sources its sentences come from."""
    answer, by_id = m.answer, {c.id: c for c in r.claims}
    removed = [c for c in r.claims if not c.supported]
    said: List[str] = []
    for (start, end), ids in reversed(r.sentences):                   # from the end, so that the places before stay right
        bad = [by_id[i] for i in ids if not by_id[i].supported]
        if bad:
            answer = answer[:start] + answer[end:]
            said += [r.evidence[e].sentence for i in ids for e in by_id[i].evidence_ids if r.evidence[e].in_document and (by_id[i].supported or _opens_with(r.evidence[e], m.topic))]
    for c in removed:
        answer = answer.replace(f"«{c.text}»", "")
    quoted = {ctx.plain(q) for q in QUOTE.findall(answer)}
    extra = [s for s in dict.fromkeys(said) if ctx.plain(s) not in quoted][:3]
    if extra:
        answer = answer.rstrip() + "\n\nEcco cosa dicono le fonti che ho letto: " + " ".join(f"«{s}»" for s in extra) + " (fonti: ?)."
    answer = _cite(answer, r, m.library)
    answer = re.sub(r"(?:Una fonte che ho letto lo spiega così|Ho letto anche|Ecco cosa dicono le fonti che ho letto):\s*(?=$|\n|Ho letto anche|Ecco cosa|\.)\.?", "", answer)
    answer = re.sub(r"[ \t]{2,}", " ", re.sub(r" +([.,;])(?=\s|$)", r"\1", answer))
    answer = re.sub(r"(?m)^[ \t]*(?:Inoltre|Registra però che)\s+(\w)", lambda x: x.group(1).upper(), answer)
    answer = re.sub(r"(?m)^\s*[.,;]\s*", "", re.sub(r"\.\s*\.(?!\.)", ".", answer))
    return re.sub(r"\n{3,}", "\n\n", answer).strip(), removed


def _opens_with(e: Evidence, topic: str) -> bool:
    """A whole sentence on the topic: it can be quoted even when the relation drawn from it was wrong."""
    return e.noise == noise.VALID_TEXT and not RECORD.search(e.sentence) and bool(topic) and words(e.sentence)[:len(words(topic))] == words(topic)


def _cite(answer: str, r: Reading, library: Library) -> str:
    """Every "(fonti: …)" names the documents of the quotes before it, and no other."""
    where = {ctx.plain(e.sentence): e for e in r.evidence.values()}
    out, at = [], 0
    for m in CITED.finditer(answer):
        found = [where[q] for q in (ctx.plain(x) for x in QUOTE.findall(answer[at:m.start()])) if q in where]
        written = names = split_sources(m.group(1))
        if found:
            said = {library.id_of(n): n for n in reversed(written)}
            names = list(dict.fromkeys(said.get(e.source_id) or ("web:" if e.source.startswith("http") else "file:") + e.source for e in found if e.source))
        else:                                                         # sources of a sentence put into words: only those its relations have
            used = {r.evidence[i].source_id for c in r.claims if c.supported for i in c.evidence_ids}
            names = names if any(c.kind == DISPUTED for c in r.claims) else [n for n in names if library.id_of(n) in used] if words(re.sub(r"(?m)^\s*#.*$", "", answer[at:m.start()])) else []
        if names == written:
            out.append(answer[at:m.end()])
            at = m.end()
            continue
        out.append(answer[at:m.start()] + (f" ({'fonte' if len(names) == 1 else 'fonti'}: {', '.join(names)})" if names else ""))
        at = m.end()
    return "".join(out) + answer[at:]


def _notes(m: Material, r: Reading, removed: Sequence[Claim]) -> List[str]:
    """What the reader must know to weigh the answer."""
    out: List[str] = []
    for e in r.evidence.values():
        for ref in e.references:
            if ref["kind"] == ctx.CONTEXTUAL_EVIDENCE:
                things = " e ".join(f"«{x}»" for x in ref["stands_for"])
                out.append(f"Nota: «{ref['expression']}» indica {things}. Lo ricavo dalla frase prima nel documento, non è parte della citazione.")
            else:
                out.append(f"Nota: «{ref['expression']}» rimanda a qualcosa che precede nel testo e non riesco a stabilire che cosa.")
    asked = _YES_NO.search(m.query)
    if asked:
        for c in r.claims:
            told = _other_relation(c, asked.group("a"), asked.group("b"))
            if told and not re.match(r"\W*(?:#.*\n+)?\W*(?:sì|no)\b", m.answer, re.IGNORECASE):
                out.append(f"La fonte non dice che {asked.group('a').strip()} è {asked.group('b').strip()}: dice che {told}.")
                break
    if removed:
        out.append(f"Ho tolto {len(removed)} affermazion{'e' if len(removed) == 1 else 'i'} che le fonti non sostengono.")
    return list(dict.fromkeys(out))[:4]


def _other_relation(c: Claim, a: str, b: str) -> str:
    """"Python è Ultimate Raspberry?" against a sentence that says what Python is used for."""
    from core.relation_verbalizer import phrase_for

    left, right = set(words(a)), set(words(b))
    for x in noise.reader().process(c.text).relations:
        if left <= set(words(x.subject)) and right <= set(words(x.object)) and x.graph_predicate and x.predicate not in ("IS_A", "INSTANCE_OF", "SAME_AS", "DEVELOPED_BY"):
            return f"{x.subject} {phrase_for(x.graph_predicate, 'out')} {x.object}"
    return ""


def _blocked(m: Material, first: Sequence[Check], removed: Sequence[Claim]) -> str:
    why = next((c for c in first if c.result == FAIL and c.critical), None)
    reason = removed[0].reason if removed else why.reason if why else "manca una fonte che la sostenga"
    return f"Non lo so. Non ho evidenze sufficienti per rispondere, e non invento. Avevo trovato qualcosa, ma non regge ai controlli: {reason.partition(' la sostiene: ')[0]}{' la sostiene' if ' la sostiene: ' in reason else ''}."


def _unnecessary(answer: str) -> bool:
    left = CITED.sub("", re.sub(r"(?m)^\s*#.*$", "", answer))
    return not words(re.sub(r"Una fonte che ho letto lo spiega così|Ho letto anche|Ecco cosa dicono le fonti che ho letto", "", left))


# ── confidence by dimension ─────────────────────────────────────────────────────
def confidences(m: Material, r: Reading, confidence: float) -> Dict[str, Any]:
    """Each measure on its own. They are shares or limits of different things and are never averaged."""
    evidence, facts = list(r.evidence.values()), r.claims
    share = lambda some, of: {"value": round(some / of, 3) if of else None, "over": of}      # noqa: E731
    refs = [x for e in evidence for x in e.references]
    return {
        "source_reliability": {"value": None, "over": 0, "note": "non misurata: nessuno ha valutato i documenti uno per uno"},
        "extraction_quality": {**share(sum(e.in_document for e in evidence), len(evidence)), "note": "frasi ritrovate nel documento conservato"},
        "linguistic": {**_measured("relation"), "note": "relazioni lette bene da ALIE sulle frasi annotate a mano"},
        "disambiguation": {**_measured("disambiguation"), "note": "significati scelti bene da ALIE sulle frasi annotate a mano"},
        "relation": {**share(sum(bool(c.relation_ok) for c in facts if c.relation_ok is not None), sum(c.relation_ok is not None for c in facts)), "note": "relazioni che la loro frase dice"},
        "evidence_quality": {**share(sum(e.noise == noise.VALID_TEXT for e in evidence), len(evidence)), "note": "frasi intere, senza frammenti né esercizi"},
        "inference": {**share(sum(c.supported for c in facts if c.kind == DEDUCED_FACT), sum(c.kind == DEDUCED_FACT for c in facts)), "note": "conclusioni che seguono dalle premesse"},
        "context_completeness": {**share(sum(x["kind"] == ctx.CONTEXTUAL_EVIDENCE for x in refs), len(refs)), "note": "rimandi ad altre frasi chiariti"},
        "answer": {"value": round(confidence, 3), "over": None, "note": "indice interno, limitato dal controllo peggiore: non è una probabilità di essere vera"},
    }


def _measured(component: str) -> Dict[str, Any]:
    from core.linguistic.confidence import LinguisticConfidenceEngine

    ways = LinguisticConfidenceEngine().data["components"].get({"relation": "predicate"}.get(component, component), {}).get("ways", {})
    right, cases = sum(x[0] for x in ways.values()), sum(x[1] for x in ways.values())
    return {"value": round(right / cases, 3) if cases else None, "over": cases}


# ── the whole gate ──────────────────────────────────────────────────────────────
def judge(m: Material, now: Optional[float] = None) -> Report:
    at = time.time() if now is None else now
    own = m.mode == "computational"
    reading = Reading([], {}, [], []) if m.mode in _NO_KNOWLEDGE_CLAIMS else read(m.answer, m.relations, m.library, m.exercise, m.says, own)
    if own and not any(c.kind == DEDUCED_FACT for c in reading.claims):      # an exact result, or "non lo so calcolare"
        known = not re.match(r"\W*non lo so\b", m.answer, re.IGNORECASE)
        reading = Reading([Claim("c1", " ".join(m.answer.split()), DEDUCED_FACT, True, [], "calcolato su ciò che dice la domanda")] if known else [], {}, [], [])
    first = examine(m, reading, m.answer, m.confidence, at)
    answer, removed, final = m.answer, [], reading
    if m.mode not in _NO_KNOWLEDGE_CLAIMS and not own:
        answer, removed = repair(m, reading)
        if removed or answer != m.answer:
            final = read(answer, m.relations, m.library, m.exercise, m.says)
            if removed and (not final.claims or _unnecessary(answer)):
                answer = _blocked(m, first, removed)
                final = Reading([], {}, [], [])
            elif (cited := _cite(answer, final, m.library)) != answer:         # what is left needs fewer sources
                answer, final = cited, read(cited, m.relations, m.library, m.exercise, m.says)
        if final.claims and any(c.result == FAIL and c.critical and c.check_id != "CONTRADICTION_CHECK" for c in examine(m, final, answer, 0.0, at)):
            answer, removed, final = _blocked(m, first, removed), removed or final.claims, Reading([], {}, [], [])
    notes = _notes(m, final, removed) if final.claims else []
    blocked = bool(removed) and not final.claims
    mode = "no_knowledge" if blocked else m.mode
    seen = Material(**{**m.__dict__, "mode": mode, "conflicts": m.conflicts if final.claims else ()})
    limit = 1.0
    for _ in range(2):                                                # the limit depends on the other checks, and they do not depend on it
        checks = examine(seen, final, answer, min(m.confidence, limit), at)
        limited = next((c for c in checks if c.check_id == "CONFIDENCE_COHERENCE" and c.result == FAIL), None)
        if limited is None:
            break
        limit = float(re.search(r"limite ([\d.]+)", limited.reason).group(1))      # type: ignore[union-attr]
    confidence = min(m.confidence, limit)
    if any(c.check_id == "CONTRADICTION_CHECK" and c.result == FAIL for c in checks) and not any(c.kind == DISPUTED for c in final.claims):
        notes.insert(0, "Le fonti che ho letto si contraddicono su questo punto.")
    if notes:
        answer = answer.rstrip() + "\n\n" + "\n".join(notes)
    sources = _sources(final)
    outcome = outcome_of(seen, checks, removed)
    return Report(outcome, answer, round(confidence, 4), checks, first, final.claims, list(removed), list(final.evidence.values()), sources, notes,
                  confidences(m, final, confidence), _trace(m, final, removed, checks, outcome), m.query, at)


def _sources(r: Reading) -> List[Dict[str, Any]]:
    """One entry per sentence used: the document, where it stands in it, and the claims it holds up."""
    out = []
    for e in r.evidence.values():
        held = [c.id for c in r.claims if c.supported and e.id in c.evidence_ids]
        if held:
            out.append({"source_id": e.source_id, "evidence_id": e.id, "name": e.source, "excerpt": e.sentence, "position": e.position, "section": e.section, "page": e.page, "support": e.support,
                        "claims": held, "author": "", "date": "", "reliability": None})
    return out


def _trace(m: Material, r: Reading, removed: Sequence[Claim], checks: Sequence[Check], outcome: str) -> List[Dict[str, Any]]:
    """What was done for this answer, a step at a time. Only sentences that mean something, never raw pages."""
    steps: List[Dict[str, Any]] = []

    def step(kind: str, premise: str, operation: str, result: str, evidence: Sequence[str] = (), status: str = PASS) -> None:
        steps.append({"n": len(steps) + 1, "type": kind, "premise": premise, "operation": operation, "result": result, "evidence_ids": list(evidence), "status": status})

    if m.mode in _NO_KNOWLEDGE_CLAIMS:
        return steps
    step("OBSERVATION", m.query, "ho letto la domanda", f"la domanda è su «{m.topic}»" if m.topic else "non ho riconosciuto un concetto preciso")
    if m.mode == "computational":
        step("DEDUCTION", m.query, "ho calcolato su ciò che dice la domanda", " ".join(m.answer.split())[:200])
        return steps
    for e in r.evidence.values():
        step("RETRIEVAL", e.source or "documento non indicato", "ho cercato la frase nel documento", f"«{e.sentence[:220]}»", [e.id], PASS if e.in_document else WARNING)
        for ref in e.references:
            solved = ref["kind"] == ctx.CONTEXTUAL_EVIDENCE
            step("INTERPRETATION", ref["context"] or e.sentence[:160], f"ho cercato a che cosa rimanda «{ref['expression']}»", " e ".join(ref["stands_for"]) if solved else "non si riesce a stabilire",
                [e.id], PASS if solved else WARNING)
    for c in r.claims:
        if c.relation_ok is not None:
            step("EXTRACTION", next((r.evidence[i].sentence[:200] for i in c.evidence_ids), ""), "ho riletto la relazione nella sua frase", c.text, c.evidence_ids, PASS if c.supported else FAIL)
        elif c.kind == DEDUCED_FACT:
            step("DEDUCTION", "; ".join(x.text for x in r.claims if x.kind != DEDUCED_FACT)[:300], "ho collegato le premesse", c.text, c.evidence_ids, PASS if c.supported else FAIL)
    for c in removed:
        step("VERIFICATION", c.text[:160], "ho controllato se una fonte la sostiene", f"tolta: {c.reason}", c.evidence_ids, FAIL)
    step("CONTRADICTION_CHECK", m.topic or m.query, "ho cercato conflitti fra le fonti", next((c.reason for c in checks if c.check_id == "CONTRADICTION_CHECK"), ""), (),
        next((c.result for c in checks if c.check_id == "CONTRADICTION_CHECK"), NOT_EVALUATED))
    good = sum(c.supported for c in r.claims)
    step("VERIFICATION", f"{len(r.claims)} affermazioni", "ho confrontato ogni affermazione con la sua prova", f"{good} su {len(r.claims)} sostenute" if r.claims else "nessuna affermazione da sostenere", (),
        PASS if outcome == VERIFIED else WARNING if outcome == QUALIFIED else INSUFFICIENT_EVIDENCE)
    return steps
