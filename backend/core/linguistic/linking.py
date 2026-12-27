"""EntityLinkingEngine: is this the thing the Knowledge Graph already knows?

Three answers only: ``MATCH_EXISTING_ENTITY``, ``CREATE_NEW_ENTITY`` and
``REVIEW_ENTITY_MATCH``, each with its reason. Two names that look alike are never
joined: "Microsoft" and "Microsoft Designer" share a word, not an identity. The
engine reads the graph and proposes; it writes nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from core.linguistic.lexicon import CONTEXTUAL_SYNONYM, RELATION_TEXTS, SemanticLexicon
from core.quality.taxonomy import disjoint

LINKING_VERSION = "linking/1"
MATCH, CREATE, REVIEW = "MATCH_EXISTING_ENTITY", "CREATE_NEW_ENTITY", "REVIEW_ENTITY_MATCH"
_PLAIN = re.compile(r"[\W_]+")


@dataclass
class EntityLink:
    mention: str
    result: str
    reason: str
    node: str = ""                       # label of the node in the graph
    node_id: str = ""
    method: str = ""                     # name, alias, synonym, spelling, none
    candidates: List[str] = field(default_factory=list)
    confidence: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


def plain(label: str) -> str:
    """The label without case, spaces and signs: only to notice a different spelling."""
    return _PLAIN.sub("", label.lower())


class EntityLinkingEngine:
    """``find(label)`` returns the node with that name or alias; ``labels()`` every label."""

    def __init__(self, lexicon: SemanticLexicon, find: Optional[Callable[[str], Any]] = None,
                 labels: Optional[Callable[[], Sequence[str]]] = None, type_of: Optional[Callable[[str], Tuple[str, str]]] = None) -> None:
        self.lexicon = lexicon
        self._find = find or (lambda label: None)
        self._labels = labels or (lambda: ())
        self._type_of = type_of or lexicon.type_of
        self._spellings: Tuple[int, Dict[str, List[str]]] = (-1, {})

    def link(self, mention: str, sense: str = "", kind: Tuple[str, str] = ("OTHER", "unknown"), ambiguous: Sequence[str] = ()) -> EntityLink:
        """``sense`` is the meaning chosen in context, ``ambiguous`` the ones still possible."""
        node = self._find(mention) or self._find(mention.replace("'", "’"))
        if node is not None:
            label, ident = str(node.label), str(getattr(node, "id", ""))
            by = "name" if label.lower().replace("’", "'") == mention.lower().replace("’", "'") else "alias"
            if ambiguous:
                return EntityLink(mention, REVIEW, "il nome coincide, ma nel testo può avere più significati: " + ", ".join(ambiguous), label, ident, by, [label])
            theirs, sure = self._type_of(label)
            if kind[1] in ("stated", "named") and sure in ("stated", "named") and disjoint(kind[0], theirs):
                return EntityLink(mention, REVIEW, f"stesso nome, ma qui è di tipo {kind[0]} e nel grafo {theirs}", label, ident, by, [label])
            return EntityLink(mention, MATCH, "stesso nome" if by == "name" else "è un altro nome registrato del nodo", label, ident, by, [label])
        meant = self.lexicon.senses.get(sense)
        if meant is not None:
            said = next((m.kind for m in self.lexicon.find(mention) if m.sense.id == sense), "")
            for terms in meant.terms.values():
                for term, how in terms:
                    if term.lower() == mention.lower():
                        continue
                    other = self._find(term)
                    if other is None:
                        continue
                    label, ident = str(other.label), str(getattr(other, "id", ""))
                    if CONTEXTUAL_SYNONYM in (how, said):
                        return EntityLink(mention, REVIEW, f"«{mention}» e «{term}» possono indicare la stessa cosa, ma non sempre", label, ident, "synonym", [label])
                    if len(self.lexicon.find(label)) > 1:          # the node "Calc" is a program, not the verb
                        return EntityLink(mention, REVIEW, f"il nodo «{label}» può avere più significati", label, ident, "synonym", [label])
                    return EntityLink(mention, MATCH, f"nel lessico «{term}» e «{mention}» sono la stessa voce ({RELATION_TEXTS[how]})", label, ident, "synonym", [label])
        name = self.lexicon.name_in(mention)
        node = self._find(name) if name else None
        if node is not None:
            return EntityLink(mention, MATCH, f"«{mention}» è «{name}», con il nome di che cosa è", str(node.label), str(getattr(node, "id", "")), "name", [str(node.label)])
        alike = [x for x in self._spelled(plain(mention)) if x.lower() != mention.lower()]
        if alike:
            return EntityLink(mention, REVIEW, "scrittura quasi uguale: può essere la stessa cosa, decide una persona", alike[0], "", "spelling", alike[:5])
        return EntityLink(mention, CREATE, "il grafo non ha un nodo con questo nome né con un suo sinonimo")

    def _spelled(self, key: str) -> List[str]:
        labels = self._labels()
        if self._spellings[0] != len(labels):
            index: Dict[str, List[str]] = {}
            for label in labels:
                index.setdefault(plain(str(label)), []).append(str(label))
            self._spellings = (len(labels), index)
        return self._spellings[1].get(key, []) if key else []
