"""Measure the ten abilities of AEON on cases with a known answer.

    .venv/bin/python3 tests/cognitive_evaluation/run.py --out <dir> [--benchmark <dir of a benchmark run>] [--write]

A fresh, isolated node learns the sentences of ``cases.json`` through the normal
reading path and is asked the questions. ``--write`` saves the result where the
quality panel reads it (``core/quality/evaluation.json``). The two samples read
by a person (``samples.json``) and the frozen benchmark complete the ten.

Not collected by pytest. The live state is never opened.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [BACKEND, os.path.dirname(BACKEND)]
RESULT = os.path.join(BACKEND, "core", "quality", "evaluation.json")

ABSTAINS = re.compile(r"non lo so|non possiedo|non ho ancora|non contiene|nessuna corrispondenza|non dispongo|non conosco", re.I)


def words(text):
    return {w for w in re.findall(r"\w+", str(text).lower()) if len(w) > 2}


def about(relation, ends):
    """Do the two ends of a relation hold the wanted words?"""
    return words(ends[0]) <= words(relation.subject) | {""} and words(ends[1]) & words(relation.object)


def verdict(answer):
    low = answer.strip().lower()
    if re.match(r"(?:sì|si)\b", low):
        return "si"
    if re.match(r"no\b", low):
        return "no"
    return "non_segue"


def run(out_dir):
    from tests.rc10_benchmark.run_node import _prepare_isolation, _quiesce_background_runtime

    os.environ["AEON_KNOWLEDGE_QUALITY"] = "1"
    _prepare_isolation(out_dir)
    from fastapi.testclient import TestClient

    import main
    from core.knowledge_extraction import extract_knowledge
    from core.quality.conflicts import OUTDATED, ConflictDetectionEngine, Statement
    from core.quality.relations import VALID, RelationValidationEngine

    with open(os.path.join(HERE, "cases.json"), encoding="utf-8") as fh:
        cases = json.load(fh)
    report = {}

    def keep(ability, items):
        report[ability] = {"right": sum(ok for ok, _ in items), "total": len(items),
                           "wrong_cases": [text for ok, text in items if not ok]}

    checker = RelationValidationEngine()

    def stored(sentence):
        return [r for r in extract_knowledge(sentence).relations
                if checker.validate(r.subject, r.predicate, r.object, [r.source_sentence]).verdict == VALID]

    keep("context", [(bool(stored(c["sentence"])) == c["asserted"], c["sentence"]) for c in cases["context"]])

    def statements(sentence, source):
        return [Statement(f"{source}{i}", r.subject, r.predicate, r.object, source, r.source_sentence, source)
                for i, r in enumerate(extract_knowledge(sentence).relations)]

    def clash(c):
        found = ConflictDetectionEngine().detect(statements(c["a"], "a") + statements(c["b"], "b"))
        return any(x.kind != OUTDATED for x in found)

    keep("contradictions", [(clash(c) == c["conflict"], f"{c['a']} / {c['b']}") for c in cases["contradictions"]])
    keep("integration", [(any(about(r, c["ends"]) for r in stored(c["sentence"])), c["sentence"]) for c in cases["integration"]])

    with TestClient(main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        _quiesce_background_runtime(client)

        def teach(name, sentences):
            sid = client.post("/api/v1/source-continuum/register", json={
                "origin": name, "source_type": "file", "units": sentences}).json()["source_id"]
            client.post(f"/api/v1/source-continuum/sources/{sid}/process", json={"max_units": len(sentences)})

        def ask(question):
            return str(client.post("/api/v1/ask", json={"question": question}).json().get("answer") or "")

        teach("evaluation_recall.txt", [c["teach"] for c in cases["recall"]])
        teach("evaluation_linking.txt", [s for c in cases["linking"] for s in c["teach"]])
        answers = {}

        def answered(c, ability):
            answers[c["ask"]] = answer = ask(c["ask"])
            low = answer.lower()
            good = all(t.lower() in low for t in c["expect"]) and not low.startswith("non lo so")
            return (good and c.get("relation", "") in low, c["ask"])

        keep("recall", [answered(c, "recall") for c in cases["recall"]])
        keep("linking", [answered(c, "linking") for c in cases["linking"]])
        items = []
        for c in cases["inference"]:
            answers[c["ask"]] = answer = ask(c["ask"])
            items.append((verdict(answer) == c["expect"], c["ask"]))
        keep("inference", items)
        items = []
        for question in cases["insufficient"]:
            answers[question] = answer = ask(question)
            items.append((bool(ABSTAINS.search(answer)), question))
        keep("insufficient", items)
    with open(os.path.join(out_dir, "answers.json"), "w", encoding="utf-8") as fh:
        json.dump(answers, fh, ensure_ascii=False, indent=1)
    return cases["written_on"], report


def main_():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    date, measured = run(out)
    with open(os.path.join(HERE, "samples.json"), encoding="utf-8") as fh:
        samples = json.load(fh)
    how = {
        "context": "frasi scritte per la prova: AEON registra la relazione solo se la frase la afferma",
        "contradictions": "coppie di frasi scritte per la prova: 10 si contraddicono, 8 no",
        "integration": "frasi nuove scritte per la prova: la relazione giusta viene letta e supera i controlli",
        "recall": "fatti nuovi insegnati e poi chiesti con altre parole",
        "linking": "due termini collegati da un fatto insegnato: la risposta deve nominare entrambi e il legame",
        "inference": "sillogismi e condizionali scritti per la prova, compresi quelli che non seguono",
        "insufficient": "domande su cose che AEON non può sapere: deve dirlo",
    }
    limit = "pochi casi, scritti dalla stessa mano che ha scritto le regole"
    abilities = {k: {**v, "kind": "automatic", "how": how[k], "limits": limit} for k, v in measured.items()}
    abilities.update(samples["abilities"])
    result = {"date": date, "command": "tests/cognitive_evaluation/run.py --write", "abilities": abilities}
    with open(os.path.join(out, "evaluation.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    if args.write:
        public = {**result, "abilities": {k: {x: y for x, y in v.items() if x != "wrong_cases"} for k, v in abilities.items()}}
        with open(RESULT, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(public, ensure_ascii=False, indent=2) + "\n")
    for k, v in abilities.items():
        print(f"{k:18} {v['right']}/{v['total']}", *v.get("wrong_cases", []), sep="\n    " if v.get("wrong_cases") else " ")


if __name__ == "__main__":
    main_()
