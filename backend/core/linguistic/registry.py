"""What AEON learns about words, kept apart from what it knows about the world.

One governed file holds three things that never mix: lexical records (a term, a
synonym, a meaning, a predicate), what was observed in the texts (counts), and how
a relation was read each time (interpretations). Documentary knowledge is not here:
it stays in the candidate archive and in the Knowledge Graph, a record only names
the node it is about.

A record is born a candidate and enters the dictionary only when a person verifies
it. Nothing is deleted: a decision adds a line to the history, and every change of
the dictionary is a version one can go back to. An unreadable file is reported and
never overwritten.
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core.linguistic.languages import PROFILES
from core.linguistic.lexicon import (
    ABBREVIATION,
    ACRONYM,
    ALIAS,
    CONTEXTUAL_SYNONYM,
    EXACT_SYNONYM,
    HYPERNYM,
    LEXICAL_VARIANT,
    RELATION_TEXTS,
    TECHNICAL_EQUIVALENT,
    SemanticLexicon,
    Sense,
)
from core.state_artifacts import state_artifact_path, write_state_artifact

ARTIFACT = "linguistic_registry.json"
SCHEMA = "linguistic-registry/1"

CANDIDATE, VERIFIED = "LEXICAL_CANDIDATE", "LEXICAL_VERIFIED"
DISPUTED, DEPRECATED = "LEXICAL_DISPUTED", "LEXICAL_DEPRECATED"
STATES = {
    CANDIDATE: "trovato nei testi, aspetta una persona", VERIFIED: "verificato: fa parte del dizionario",
    DISPUTED: "in contrasto con un'altra voce", DEPRECATED: "ritirato: resta nella storia, non si usa",
}
_NEXT = {CANDIDATE: (VERIFIED, DISPUTED, DEPRECATED), DISPUTED: (VERIFIED, DEPRECATED, CANDIDATE),
         VERIFIED: (DISPUTED, DEPRECATED), DEPRECATED: (CANDIDATE,)}

LEXICAL, INTERPRETATION = "lexical", "interpretation"
#: Every kind of record, the layer it belongs to and where it is kept.
RECORD_TYPES: Dict[str, Tuple[str, str]] = {
    "LEXICAL_ENTRY": (LEXICAL, "un termine"), "LEXICAL_SENSE": (LEXICAL, "un significato di un termine"),
    "LEMMA": (LEXICAL, "la forma base di una parola"), "SYNONYM_RELATION": (LEXICAL, "due termini con lo stesso significato"),
    "LEXICAL_VARIANT": (LEXICAL, "un altro modo di scrivere un termine"), "SEMANTIC_RELATION": (LEXICAL, "un legame fra due significati"),
    "GRAMMATICAL_RULE": (LEXICAL, "una regola di lettura"), "PREDICATE_DEFINITION": (LEXICAL, "una relazione del vocabolario controllato"),
    "ENTITY_ALIAS": (LEXICAL, "un altro nome di un nodo del grafo"), "LANGUAGE_PROFILE": (LEXICAL, "una lingua"),
    "LEXICAL_SOURCE": (LEXICAL, "da dove viene una voce"), "LEXICON_VERSION": (LEXICAL, "una versione del dizionario"),
    "LINGUISTIC_OBSERVATION": (INTERPRETATION, "una parola incontrata e quante volte"),
    "LINGUISTIC_ANALYSIS": (INTERPRETATION, "come è stata letta una frase, volta per volta"),
    "DISAMBIGUATION_RESULT": (INTERPRETATION, "il significato scelto per un termine ambiguo"),
}
#: The kinds a reader or a person may add. The others come with the program.
LEARNED = ("LEXICAL_ENTRY", "LEXICAL_SENSE", "SYNONYM_RELATION", "LEXICAL_VARIANT", "PREDICATE_DEFINITION", "ENTITY_ALIAS")
_JOINING = frozenset((EXACT_SYNONYM, CONTEXTUAL_SYNONYM, LEXICAL_VARIANT, ABBREVIATION, ACRONYM, TECHNICAL_EQUIVALENT, ALIAS))
#: Examples kept for each record; the number of times is always the true one.
EXAMPLES = 5
#: Words observed: over this number the ones met only once give way.
OBSERVED = 20000


class RegistryError(ValueError):
    """A record that would break the dictionary."""


def _empty() -> Dict[str, Any]:
    return {"schema": SCHEMA, "engine": "", "records": {}, "versions": [], "observations": {}, "interpretations": {}, "documents": {}, "totals": {}}


def record_id(kind: str, language: str, *key: str) -> str:
    return "lx_" + hashlib.sha256("\x1f".join((kind, language, *(k.casefold() for k in key))).encode()).hexdigest()[:12]


class LinguisticRegistry:
    """The governed file. Thread-safe; ``save`` writes only when something changed."""

    #: Seconds between two writes while a book is being read.
    EVERY = 30.0

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._data: Optional[Dict[str, Any]] = None
        self._path = ""
        self._dirty = False
        self._written = 0.0
        self.error = ""

    # ── the file ─────────────────────────────────────────────────────────────────
    def _load(self) -> Dict[str, Any]:
        path = state_artifact_path(ARTIFACT)
        if self._data is None or path != self._path:
            self._path, self.error, self._dirty = path, "", False
            try:
                with open(path, encoding="utf-8") as fh:
                    found = json.load(fh)
                if found.get("schema") != SCHEMA:
                    raise ValueError("scritto da un'altra versione del programma")
                self._data = {**_empty(), **found}
            except FileNotFoundError:
                self._data = _empty()
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                self.error = f"registro linguistico illeggibile: {exc}"
                self._data = _empty()
        return self._data

    def save(self, every: float = 0.0) -> Dict[str, Any]:
        """Write what changed. ``every``: not more often than that many seconds."""
        with self._lock:
            self._load()
            if self.error:
                return {"written": False, "reason": "registry_unreadable"}
            if not self._dirty or time.time() - self._written < every:
                return {"written": False, "reason": "unchanged" if not self._dirty else "waiting"}
            outcome = write_state_artifact(ARTIFACT, self._data, indent=None, operation="linguistic")
            if outcome.written:
                self._dirty, self._written = False, time.time()
            return {"written": bool(outcome.written), "reason": outcome.reason}

    # ── reading ──────────────────────────────────────────────────────────────────
    @property
    def version(self) -> int:
        with self._lock:
            versions = self._load()["versions"]
            return versions[-1]["number"] if versions else 0

    def get(self, ident: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._load()["records"].get(ident))

    def records(self, kind: str = "", state: str = "", query: str = "", language: str = "") -> List[Dict[str, Any]]:
        """The learned records, the most often met first."""
        low = query.casefold()
        with self._lock:
            found = [r for r in self._load()["records"].values()
                     if (not kind or r["type"] == kind) and (not state or r["state"] == state) and (not language or r["language"] == language)
                     and (not low or low in " ".join((r["term"], *(str(v) for v in r["data"].values()))).casefold())]
            return copy.deepcopy(sorted(found, key=lambda r: (-len(r["documents"]), -r["times"], r["term"].casefold(), r["id"])))

    def versions(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [{k: v for k, v in x.items() if k != "states"} for x in self._load()["versions"]]

    def observations(self, language: str = "", least: int = 1) -> List[Dict[str, Any]]:
        """Words the dictionary does not know, the most widespread first."""
        with self._lock:
            out = [{"word": w, "language": code, "times": n, "documents": len(d)} for code, words in self._load()["observations"].items()
                   if not language or code == language for w, (n, d) in words.items() if n >= least]
        return sorted(out, key=lambda x: (-x["documents"], -x["times"], x["word"]))

    def interpretations(self, key: str) -> List[Dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._load()["interpretations"].get(key, []))

    def reread(self) -> List[Tuple[str, List[Dict[str, Any]]]]:
        """The relations whose reading has changed at least once."""
        with self._lock:
            return copy.deepcopy([(k, v) for k, v in self._load()["interpretations"].items() if len(v) > 1])

    def documents(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._load()["documents"])

    def totals(self) -> Dict[str, Dict[str, int]]:
        with self._lock:
            return copy.deepcopy(self._load()["totals"])

    # ── what is met while reading ────────────────────────────────────────────────
    def propose(self, kind: str, term: str, language: str, data: Mapping[str, Any], *, source: str, sentence: str = "", key: Sequence[str] = (),
                domain: str = "", node: str = "", contrast: str = "", at: Optional[float] = None) -> Dict[str, Any]:
        """A candidate, or one more place where a known one was met.

        ``contrast``: why it disagrees with what the dictionary says; it is then born disputed.
        """
        if kind not in LEARNED:
            raise RegistryError(f"tipo di voce non previsto: {kind}")
        if not term.strip() or language not in PROFILES:
            raise RegistryError("una voce ha bisogno di un termine e di una lingua conosciuta")
        now = time.time() if at is None else at
        ident = record_id(kind, language, term, *key)
        with self._lock:
            records = self._load()["records"]
            r = records.get(ident)
            if r is None:
                state = DISPUTED if contrast else CANDIDATE
                r = records[ident] = {
                    "id": ident, "type": kind, "layer": RECORD_TYPES[kind][0], "term": term, "language": language, "data": dict(data), "domain": domain, "node": node,
                    "state": state, "confidence": None, "source": source, "created_at": now, "updated_at": now, "version": 1, "times": 0, "documents": [], "examples": [],
                    "history": [_step("", state, now, contrast or "trovato leggendo", "reader")]}
            r["times"] += 1
            r["updated_at"] = now
            if source not in r["documents"]:
                r["documents"].append(source)
            if sentence and len(r["examples"]) < EXAMPLES and all(x["sentence"] != sentence for x in r["examples"]):
                r["examples"].append({"source": source, "sentence": sentence[:400]})
            self._dirty = True
            return copy.deepcopy(r)

    def observe(self, language: str, words: Iterable[str], source: str) -> None:
        with self._lock:
            seen = self._load()["observations"].setdefault(language, {})
            for word in words:
                times, documents = seen.get(word, (0, []))
                if source not in documents and len(documents) < EXAMPLES:
                    documents = [*documents, source]
                seen[word] = [times + 1, documents]
                self._dirty = True
            if len(seen) > OBSERVED:
                for word in [w for w, (n, _) in seen.items() if n == 1][:len(seen) - OBSERVED]:
                    del seen[word]

    def count(self, totals: Mapping[str, Mapping[str, int]]) -> None:
        with self._lock:
            kept = self._load()["totals"]
            for group, counts in totals.items():
                into = kept.setdefault(group, {})
                for name, n in counts.items():
                    if n:
                        into[name] = into.get(name, 0) + n
                        self._dirty = True

    def begin(self, engine: str) -> None:
        """Counts belong to one version of the engines: with another one they start again. Records and decisions stay."""
        with self._lock:
            data = self._load()
            if data["engine"] == engine:
                return
            data.update(engine=engine, observations={}, documents={}, totals={})
            for r in data["records"].values():
                r.update(times=0, documents=[])
            self._dirty = True

    def read(self, document: str, words: int, at: Optional[float] = None, language: str = "") -> None:
        """Some text of a document was read."""
        with self._lock:
            d = self._load()["documents"].setdefault(document, {"words": 0, "since": time.time() if at is None else at})
            d["words"] += words
            if language:
                d.setdefault("languages", {})[language] = d.get("languages", {}).get(language, 0) + words
            self._dirty = True

    def usual_language(self) -> str:
        """The language most of the text read so far is written in."""
        with self._lock:
            total: Counter = Counter()
            for d in self._load()["documents"].values():
                total.update(d.get("languages", {}))
        return total.most_common(1)[0][0] if total else ""

    def interpret(self, key: str, reading: Mapping[str, Any], at: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """Keep how a relation was read; the previous reading when this one differs from it."""
        with self._lock:
            kept = self._load()["interpretations"].setdefault(key, [])
            before = kept[-1] if kept else None
            if before is not None and all(before.get(k) == reading.get(k) for k in ("verdict", "decision", "reading", "meanings")):
                return None
            kept.append({**reading, "at": time.time() if at is None else at})
            self._dirty = True
            return copy.deepcopy(before)

    # ── what a person decides ────────────────────────────────────────────────────
    def decide(self, ident: str, state: str, by: str, note: str = "", changes: Optional[Mapping[str, Any]] = None,
               lexicon: Optional[SemanticLexicon] = None) -> Dict[str, Any]:
        """Move a record. ``changes`` completes it (type, domain, definition, meaning…) before it enters the dictionary."""
        with self._lock:
            r = self._load()["records"].get(ident)
            if r is None:
                raise KeyError(ident)
            if state not in _NEXT.get(r["state"], ()):
                raise RegistryError(f"da «{STATES[r['state']]}» non si passa a «{STATES.get(state, state)}»")
            if not by:
                raise RegistryError("una decisione ha bisogno di chi la prende")
            data = {**r["data"], **{k: v for k, v in (changes or {}).items() if v not in ("", None)}}
            if state == VERIFIED:
                wrong = check_record({**r, "data": data}, lexicon or SemanticLexicon(extra=self.senses()))
                if wrong:
                    raise RegistryError(wrong)
            now = time.time()
            r["history"].append(_step(r["state"], state, now, note or "deciso da una persona", by, r["data"] if data != r["data"] else None))
            was = r["state"]
            r.update(state=state, data=data, updated_at=now, version=r["version"] + 1)
            if VERIFIED in (state, was):
                self._new_version(by, f"{r['term']}: {STATES[state]}", now)
            self._dirty = True
            saved = self.save()
            return {**copy.deepcopy(r), "lexicon_version": self.version, **saved}

    def withdraw(self, source: str, by: str, note: str = "") -> int:
        """Undo an import or a document: what came only from there and nobody verified is withdrawn."""
        with self._lock:
            now, n = time.time(), 0
            for r in self._load()["records"].values():
                if r["documents"] == [source] and r["state"] in (CANDIDATE, DISPUTED):
                    r["history"].append(_step(r["state"], DEPRECATED, now, note or f"ritirato tutto ciò che viene solo da «{source}»", by))
                    r.update(state=DEPRECATED, updated_at=now, version=r["version"] + 1)
                    n += 1
            self._dirty = self._dirty or bool(n)
            self.save()
            return n

    def rollback(self, number: int, by: str, note: str = "") -> Dict[str, Any]:
        """Bring the dictionary back to an earlier version. It becomes a new version: the later ones stay on record."""
        with self._lock:
            data = self._load()
            wanted = next((v for v in data["versions"] if v["number"] == number), None)
            if wanted is None and number != 0:
                raise KeyError(number)
            then = wanted["states"] if wanted else {}
            now, moved = time.time(), 0
            for ident, r in data["records"].items():
                state = then.get(ident, {}).get("state", DEPRECATED if r["state"] == VERIFIED else r["state"])
                content = then.get(ident, {}).get("data", r["data"])
                if state != r["state"] or content != r["data"]:
                    r["history"].append(_step(r["state"], state, now, note or f"ritorno alla versione {number}", by, r["data"] if content != r["data"] else None))
                    r.update(state=state, data=copy.deepcopy(content), updated_at=now, version=r["version"] + 1)
                    moved += 1
            if moved:
                self._new_version(by, f"ritorno alla versione {number}", now)
                self._dirty = True
            return {"moved": moved, "lexicon_version": self.version, **self.save()}

    def _new_version(self, by: str, what: str, at: float) -> None:
        data = self._load()
        verified = {i: {"state": VERIFIED, "data": copy.deepcopy(r["data"])} for i, r in data["records"].items() if r["state"] == VERIFIED}
        data["versions"].append({"number": self.version + 1, "at": at, "by": by, "change": what, "verified": len(verified), "states": verified})

    # ── what the dictionary gains ─────────────────────────────────────────────────
    def senses(self) -> List[Sense]:
        """The verified records as meanings: new ones, and known ones with a term more."""
        with self._lock:
            verified = [r for r in self._load()["records"].values() if r["state"] == VERIFIED]
        base = SemanticLexicon()
        out: Dict[str, Sense] = {}
        for r in sorted(verified, key=lambda r: (r["type"] not in ("LEXICAL_ENTRY", "LEXICAL_SENSE"), r["created_at"], r["id"])):
            d, language = r["data"], r["language"]
            if r["type"] in ("LEXICAL_ENTRY", "LEXICAL_SENSE"):
                out[r["id"]] = Sense(r["id"], r["term"], d.get("category") or "OTHER", r["domain"] or d.get("domain") or "generale", d.get("definition", ""),
                                     {language: ((r["term"], EXACT_SYNONYM),)}, ((HYPERNYM, d["wider"]),) if d.get("wider") else (), name=bool(d.get("name")),
                                     source=r["source"], state=VERIFIED)
            elif r["type"] in ("SYNONYM_RELATION", "LEXICAL_VARIANT", "ENTITY_ALIAS"):
                known = out.get(d.get("sense", "")) or base.senses.get(d.get("sense", ""))
                if known is None:
                    out[r["id"]] = Sense(r["id"], d["other"], d.get("category") or "OTHER", r["domain"] or "generale", d.get("definition", ""),
                                         {language: ((d["other"], EXACT_SYNONYM), (r["term"], d["relation"]))}, source=r["source"], state=VERIFIED)
                    continue
                terms = dict(known.terms)
                if not known.kind(r["term"], language):
                    terms[language] = (*terms.get(language, ()), (r["term"], d["relation"]))
                out[known.id] = Sense(known.id, known.label, known.type, known.domain, known.definition, terms, known.links, known.cues, known.name, known.source, known.state)
        return list(out.values())

    def expressions(self) -> List[Tuple[str, str, str]]:
        """(words, predicate, language) that a person linked to a relation of the vocabulary."""
        with self._lock:
            return [(r["data"]["expression"], r["data"]["predicate"], r["language"]) for r in self._load()["records"].values()
                    if r["state"] == VERIFIED and r["type"] == "PREDICATE_DEFINITION"]

    def problems(self) -> List[str]:
        """What is wrong in the file, record by record; empty when it is sound."""
        with self._lock:
            data = self._load()
            out = [self.error] if self.error else []
            lexicon = SemanticLexicon(extra=self.senses())
            for ident, r in data["records"].items():
                if r["id"] != ident or r["type"] not in LEARNED or r["state"] not in STATES or not r["history"]:
                    out.append(f"{ident}: voce incompleta")
                elif r["history"][-1]["state"] != r["state"]:
                    out.append(f"{ident}: lo stato non è quello dell'ultima decisione")
                elif r["state"] == VERIFIED:
                    wrong = check_record(r, lexicon, again=True)
                    if wrong:
                        out.append(f"{ident}: {wrong}")
            numbers = [v["number"] for v in data["versions"]]
            if numbers != list(range(1, len(numbers) + 1)):
                out.append("le versioni del dizionario non sono in sequenza")
            return out


def _step(previous: str, state: str, at: float, reason: str, by: str, was: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    out = {"previous": previous, "state": state, "at": at, "reason": reason, "by": by}
    if was is not None:
        out["was"] = copy.deepcopy(dict(was))                      # the version before the correction is kept
    return out


def check_record(r: Mapping[str, Any], lexicon: SemanticLexicon, again: bool = False) -> str:
    """Why a record cannot enter the dictionary, "" when it can. ``again``: it is already in."""
    d, term, kind = r["data"], r["term"], r["type"]
    if kind in ("LEXICAL_ENTRY", "LEXICAL_SENSE"):
        if not d.get("definition"):
            return "manca la definizione"
        if not d.get("category"):
            return "manca la categoria"
        if d.get("wider") and d["wider"] not in lexicon.senses:
            return f"il significato più ampio «{d['wider']}» non esiste"
        if kind == "LEXICAL_ENTRY" and not again and any(m.sense.id != r["id"] for m in lexicon.find(term, r["language"])):
            return "il termine è già nel dizionario: è un altro significato, non una voce nuova"
    elif kind in ("SYNONYM_RELATION", "LEXICAL_VARIANT", "ENTITY_ALIAS"):
        if d.get("relation") not in _JOINING:
            return f"«{RELATION_TEXTS.get(str(d.get('relation')), d.get('relation'))}» non rende due termini equivalenti"
        if not d.get("other"):
            return "manca l'altro termine"
        if d["other"].casefold() == term.casefold():
            return "un termine non è sinonimo di sé stesso"
        if d.get("sense") and d["sense"] not in lexicon.senses:
            return f"il significato «{d['sense']}» non esiste"
        if not d.get("sense") and len({m.sense.id for m in lexicon.find(d["other"], r["language"])} - {r["id"]}) > 1:
            return f"«{d['other']}» ha più significati: va scelto quale"
    elif kind == "PREDICATE_DEFINITION":
        from core.linguistic.predicates import vocabulary

        if d.get("predicate") not in {p["id"] for p in vocabulary()["predicates"]}:
            return "manca la relazione del vocabolario a cui corrisponde"
        if not d.get("expression"):
            return "manca l'espressione"
    return ""
