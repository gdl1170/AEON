"""Measure ALIE against the sentences annotated by hand.

    python tests/linguistic_reference/evaluate.py dev            # while building
    python tests/linguistic_reference/evaluate.py blind --write  # the final measure

The ``blind`` sentences were written and annotated before the engine and are not
to be looked at while building it: their numbers are the ones to quote.
``--write`` stores the result (``core/linguistic/data/evaluation.json``) and how
often each way of reading was right (``calibration.json``), which is where every
confidence of ALIE comes from.
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE)]

from linguistic_reference.reference import Case, load  # noqa: E402

from core.linguistic.confidence import (  # noqa: E402
    ENTITY,
    GRAMMAR,
    LANGUAGE,
    LEMMA,
    MEANING,
    PREDICATE,
    REFERENCE,
    grammar_way,
    language_way,
    lemma_way,
)
from core.linguistic.engine import ALIE  # noqa: E402

NOUNS = {"NOUN", "PROPN"}


class Tally:
    """Right, read and expected, in all and by language and domain."""

    def __init__(self) -> None:
        self.n: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0])

    def add(self, right: int, read: int, expected: int, *groups: str) -> None:
        for g in ("tutto", *groups):
            for i, v in enumerate((right, read, expected)):
                self.n[g][i] += v

    def report(self) -> Dict[str, Any]:
        out = {}
        for g, (right, read, expected) in sorted(self.n.items()):
            p, r = right / read if read else None, right / expected if expected else None
            out[g] = {"right": right, "read": read, "expected": expected, "precision": round(p, 3) if p is not None else None,
                      "recall": round(r, 3) if r is not None else None, "f1": round(2 * p * r / (p + r), 3) if p and r else None}
        return out


def _same_sense(alie: ALIE, got: str, want: str) -> bool:
    """A narrower meaning is right too: "scheda madre" is a "scheda elettronica"."""
    return got == want or any(s.id == want for s in alie.lexicon.wider(got))


def _relations(p: Tuple[str, ...]) -> List[Tuple[str, str]]:
    """What the proposition says, " ; " between two. Each is said like its proposition, unless it adds its own status: "… PART_OF … (IMPLICIT)"."""
    out = []
    for one in p[4].split(" ; ") if p[4] != "-" else ():
        text, _, own = one.partition(" (")
        out.append((text.lower(), own.rstrip(")") or p[3]))
    return out


def measure(cases: Sequence[Case], show: bool = False) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    alie = ALIE()
    t: Dict[str, Tally] = defaultdict(Tally)
    ways: Dict[str, Dict[str, List[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))

    def way(component: str, name: str, right: bool) -> None:
        ways[component][name][0] += right
        ways[component][name][1] += 1

    for c in cases:
        a = alie.process(c.text)
        groups = (f"lingua: {c.language}", f"dominio: {c.domain}")
        wrong: List[str] = []
        for s in a.segments:
            good = s.language == c.language
            t["lingua"].add(good, 1, 1, *groups)
            way(LANGUAGE, language_way(s.language_confidence), good)
        if [x.text for x in a.tokens] == [x[0] for x in c.tokens]:
            for x, (form, pos, lemma) in zip(a.tokens, c.tokens):
                if pos in ("PUNCT", "SYM"):
                    continue
                acronym = form.rstrip("s").isupper() and len(form) > 1
                ok = x.pos == pos or acronym and {x.pos, pos} <= NOUNS
                same = x.lemma == lemma or x.pos == pos == "PROPN" or acronym and x.lemma.lower() == lemma.lower()
                t["categoria grammaticale"].add(ok, 1, 1, *groups)
                t["forma base"].add(same, 1, 1, *groups)
                if x.pos != "X" or x.language == c.language:        # a sentence in no known language is an error of the language, counted there
                    way(GRAMMAR, grammar_way(x), ok)
                    way(LEMMA, lemma_way(x), same)
                if not (ok and same):
                    wrong.append(f"parola {form}: {x.pos}/{x.lemma}, attesa {pos}/{lemma}")
        else:
            t["categoria grammaticale"].add(0, 0, len(c.tokens), *groups)
            wrong.append(f"parole divise in altro modo: {[x.text for x in a.tokens]}")
        got = {((p.subject.label if p.subject and not p.subject.implicit else "-").lower(), p.verb, (p.object.label if p.object else "-").lower(), p.status) for p in a.propositions}
        want = {(p[0].lower(), p[1], p[2].lower(), p[3]) for p in c.propositions}
        t["proposizioni"].add(len(got & want), len(got), len(want), *groups)
        read = {(f"{r.subject} {r.predicate} {r.object}".lower(), r.status): r for r in a.relations}
        told = {r for p in c.propositions for r in _relations(p)}
        t["relazioni"].add(len(set(read) & told), len(read), len(told), *groups)
        for key, r in read.items():
            way(PREDICATE, r.way, key in told)
        pairs = {(p[0].lower(), p[2].lower()): _relations(p) for p in c.propositions}
        for p in a.propositions:                                # the predicate alone, on the propositions read well
            key = ((p.subject.label if p.subject else "-").lower(), (p.object.label if p.object else "-").lower())
            named = [r.predicate for r in a.relations if r.proposition == p.id]
            if key in pairs:
                expected = {word.upper() for text, _ in pairs[key] for word in text.split(" ")}
                t["predicato normalizzato"].add(sum(n in expected for n in named), len(named), len(pairs[key]), *groups)
        wrong += [f"letta {x}" for x in sorted(map(str, got - want))] + [f"attesa {x}" for x in sorted(map(str, want - got))]
        wrong += [f"relazione letta {x}" for x in sorted(map(str, set(read) - told))] + [f"relazione attesa {x}" for x in sorted(map(str, told - set(read)))]
        for word, expected in c.senses.items():
            r = next((r for r in a.senses if word in r.term.split() or word == r.term), None)
            ok = r is not None and (not r.selected if expected == "?" else _same_sense(alie, r.selected, expected))
            t["significato"].add(ok, int(r is not None and bool(r.selected)), 1, *groups)
            if r is not None and r.level:
                way(MEANING, r.level, ok)
            if not ok:
                wrong.append(f"significato di {word}: {r.selected if r else 'non trovato'}, atteso {expected}")
        found = {e["mention"]: e for e in a.entities}
        for name, kind in c.entities.items():
            e = found.get(name)
            ok = e is not None and e["type"] == kind
            t["tipo delle entità"].add(ok, int(e is not None and e["type"] != "OTHER"), 1, *groups)
            if e is not None and e["type"] != "OTHER":
                way(ENTITY, e["way"], ok)
            if not ok:
                wrong.append(f"entità {name}: {e['type'] if e else 'non trovata'}, attesa {kind}")
        expected_refs = {(x.lower(), _bare(y)) for x, y in c.references}
        refs = {(r.expression.lower(), _bare(r.antecedent)): r for r in a.references if r.antecedent and r.kind != "implicit"}
        asked = {x for x, _ in expected_refs}
        t["riferimenti"].add(len(set(refs) & expected_refs), len(refs), len(expected_refs), *groups)
        for key, r in refs.items():
            if key in expected_refs or key[0] in asked:
                way(REFERENCE, r.kind, key in expected_refs)
        wrong += [f"riferimento letto {x}" for x in sorted(set(refs) - expected_refs)] + [f"riferimento atteso {x}" for x in sorted(expected_refs - set(refs))]
        if show and wrong:
            print(f"{c.id}  {c.text}")
            for x in wrong:
                print("     ", x)
    calibration = {k: {"all": [sum(v[0] for v in w.values()), sum(v[1] for v in w.values())], "ways": {n: list(v) for n, v in sorted(w.items())}} for k, w in sorted(ways.items())}
    return {k: v.report() for k, v in t.items()}, {"version": alie.version, "components": calibration}


def _bare(label: str) -> str:
    words = label.lower().replace("l'", "").split()
    return " ".join(words[1:] if len(words) > 1 and words[0] in ("il", "lo", "la", "i", "gli", "le", "the", "a", "an", "un", "uno", "una") else words)


def main(name: str, write: bool) -> None:
    cases = load(name)
    result, calibration = measure(cases, show=name == "dev" or "--show" in sys.argv)
    print(f"\n{name}: {len(cases)} frasi")
    for step, groups in result.items():
        print(f"  {step:24}" + "   ".join(f"{g.replace('lingua: ', '')} {v['precision']}/{v['recall']} ({v['right']} di {v['expected']})" for g, v in groups.items() if not g.startswith("dominio")))
    if write:
        from core.linguistic.morphology import DATA

        about = {"set": name, "sentences": len(cases), "date": "2026-12-25", "version": calibration["version"]}
        with open(os.path.join(DATA, "evaluation.json"), "w", encoding="utf-8") as fh:
            json.dump({**about, "results": result}, fh, ensure_ascii=False, indent=1)
        path = os.path.join(DATA, "calibration.json")
        with open(path, encoding="utf-8") as fh:
            also = json.load(fh).get("also", {})                   # what was measured on other texts stays
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"measured_on": f"{len(cases)} frasi annotate a mano ({name})", **about, "components": calibration["components"], "also": also}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev", "--write" in sys.argv)
