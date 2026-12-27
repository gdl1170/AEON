"""Read the reference sentences annotated by hand (format in ``dev_it.txt``)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
SETS = {"dev": ("dev_it.txt", "dev_en.txt"), "blind": ("blind_it.txt", "blind_en.txt")}


@dataclass
class Case:
    id: str
    language: str
    domain: str
    text: str
    tokens: List[Tuple[str, str, str]] = field(default_factory=list)      # form, pos, lemma
    propositions: List[Tuple[str, ...]] = field(default_factory=list)     # subject, verb, object, status, relation
    entities: Dict[str, str] = field(default_factory=dict)
    senses: Dict[str, str] = field(default_factory=dict)
    references: List[Tuple[str, str]] = field(default_factory=list)


def _tokens(line: str) -> List[Tuple[str, str, str]]:
    out = []
    for item in line.split():
        form, pos, *lemma = re.split(r"(?<!^)/", item) if item != "//PUNCT" else ("/", "PUNCT")
        out.append((form, pos, lemma[0] if lemma else form if pos == "PROPN" else form.lower()))
    return out


def load(name: str) -> List[Case]:
    cases: List[Case] = []
    for file_name in SETS[name]:
        language = file_name[-6:-4]
        with open(os.path.join(HERE, file_name), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                kind, _, rest = line.partition(" ")
                if kind == "T":
                    cases[-1].tokens += _tokens(rest)
                elif kind == "P":
                    cases[-1].propositions.append(tuple(x.strip() for x in rest.split("|")))
                elif kind == "E":
                    for m in re.finditer(r"(\S.*?)=([A-Z_]+)(?:\s|$)", rest):
                        cases[-1].entities[m.group(1)] = m.group(2)
                elif kind == "S":
                    for m in re.finditer(r"(\S+)=(\S+)", rest):
                        cases[-1].senses[m.group(1)] = m.group(2)
                elif kind == "R":
                    said, meant = rest.split("->")
                    cases[-1].references.append((said.strip(), meant.strip()))
                else:
                    ident, domain, text = (x.strip() for x in line.split("|", 2))
                    cases.append(Case(ident, language, domain, text))
    return cases
