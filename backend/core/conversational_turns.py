"""Everyday chat turns that are not questions about the world.

"ciao" reached the graph as a concept, "chi sei?" answered about the token "sei"
and the /explain, /teach and /reflect chips were looked up as concept names. A
turn is recognised only when the WHOLE message has one of these shapes, so a
question that merely contains "ciao" still goes through the knowledge pipeline.

Pure and deterministic: no model, no I/O. The replies assert nothing about the
world; the only numbers they carry are graph counts passed in by the caller.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, List, Optional

GREETING = "greeting"
THANKS = "thanks"
FAREWELL = "farewell"
ACK = "ack"
IDENTITY = "identity"
WELLBEING = "wellbeing"
CAPABILITIES = "capabilities"
HELP = "help"
EMPTY = "empty"
INTRODUCTION = "introduction"
TEACH = "teach"
REWRITE = "rewrite"
CLOCK = "clock"
INVENTORY = "inventory"

# Turns about AEON itself keep the certified self_reflection mode.
# The clock and the list of known instances change too: that mode is never cached.
SELF_KINDS = frozenset({IDENTITY, WELLBEING, CAPABILITIES, CLOCK, INVENTORY})

_SEPARATORS = re.compile(r"[\s!?.,;:…]+")

_PHRASES = {
    "it": {
        GREETING: {"ciao", "salve", "buongiorno", "buonasera", "buonanotte", "hey", "ehi"},
        THANKS: {"grazie", "grazie mille", "ti ringrazio", "molte grazie"},
        FAREWELL: {"arrivederci", "a presto", "addio", "ci vediamo"},
        ACK: {"ok", "okay", "va bene", "perfetto", "capito", "bene", "d'accordo"},
        IDENTITY: {"chi sei", "chi sei tu", "cosa sei", "come ti chiami", "qual è il tuo nome"},
        WELLBEING: {"come stai", "come va", "come stai tu", "stai bene", "tutto bene", "come ti senti"},
        CAPABILITIES: {"cosa sai fare", "cosa fai", "cosa puoi fare", "come funzioni", "come mi puoi aiutare"},
        HELP: {"aiuto", "help me", "ho bisogno di aiuto"},
        CLOCK: {"che ore sono", "che ora è", "che giorno è", "che giorno è oggi", "che data è oggi",
                "quanti ne abbiamo oggi", "in che anno siamo", "che anno è", "che mese è"},
    },
    "en": {
        GREETING: {"hello", "hi", "good morning", "good evening"},
        THANKS: {"thanks", "thank you", "thank you very much"},
        FAREWELL: {"bye", "goodbye", "see you"},
        ACK: {"all right", "got it", "fine"},
        IDENTITY: {"who are you", "what are you", "what is your name"},
        WELLBEING: {"how are you", "how are you doing"},
        CAPABILITIES: {"what can you do", "how do you work", "how can you help me"},
        HELP: {"help"},
        CLOCK: {"what time is it", "what day is it", "what day is it today", "what is the date",
                "what's the date today", "what year is it"},
    },
}

_INTRODUCTION = re.compile(
    r"^\s*(?:mi chiamo|il mio nome è|my name is)\s+([A-ZÀ-Ü][\w'’-]*(?:\s+[A-ZÀ-Ü][\w'’-]*){0,2})\s*[.!]?\s*$"
)
_COMMAND = re.compile(r"^\s*/(explain|teach|reflect|help)\b\s*(.*)$", re.IGNORECASE | re.DOTALL)
REFLECT_QUERY = "cosa hai appreso?"
_INVENTORY = re.compile(
    r"^\s*(?:quali|che)\s+(?P<cls>[\w'’ -]{3,60}?)\s+(?:conosci|sai|hai\s+imparato|hai\s+appreso)\s*\??\s*$",
    re.IGNORECASE)
#: "Quali concetti conosci?" asks for everything, which is the learning report.
_NO_CLASS = frozenset({"concetti", "cose", "argomenti", "relazioni", "nozioni", "fatti", "informazioni", "conoscenze"})


@dataclass(frozen=True)
class Turn:
    kind: str
    language: str = "it"
    argument: str = ""


def _normalise(text: str) -> str:
    return _SEPARATORS.sub(" ", (text or "").casefold()).strip()


def _lookup(normal: str) -> Optional[Turn]:
    for language, kinds in _PHRASES.items():
        for kind, phrases in kinds.items():
            if normal in phrases:
                return Turn(kind, language)
    return None


def classify_turn(text: str) -> Optional[Turn]:
    """Return the turn the whole message is, or None for anything else."""
    if not (text or "").strip():
        return Turn(EMPTY)
    command = _COMMAND.match(text)
    if command:
        name, argument = command.group(1).lower(), command.group(2).strip()
        if name == "reflect":
            return Turn(REWRITE, argument=REFLECT_QUERY)
        if name == "teach":
            return Turn(TEACH, argument=argument)
        if name == "explain" and argument:
            return Turn(REWRITE, argument=f"cos'è {argument.rstrip('?. ')}?")
        return Turn(HELP)
    introduction = _INTRODUCTION.match(text)
    if introduction:
        return Turn(INTRODUCTION, argument=introduction.group(1))
    inventory = _INVENTORY.match(text)
    if inventory and inventory.group("cls").casefold().split()[0] not in _NO_CLASS:
        return Turn(INVENTORY, argument=inventory.group("cls").strip())
    normal = _normalise(text)
    found = _lookup(normal)
    if found:
        return found
    # "Ciao, come stai?": a greeting followed by another recognised turn.
    words = normal.split(" ")
    for size in (2, 1):
        head = _lookup(" ".join(words[:size]))
        if head and head.kind == GREETING and len(words) > size:
            return _lookup(" ".join(words[size:]))
    return None


_GUIDE_IT = (
    "Puoi chiedermi di un concetto (\"cos'è il Python?\"), di una relazione "
    "(\"chi ha dipinto la Gioconda?\") o di cosa ho appreso (\"cosa hai appreso?\"). "
    "Per insegnarmi qualcosa aggiungi una fonte da File o Web."
)
_GUIDE_EN = (
    "You can ask about a concept (\"cos'è il Python?\"), a relation or what I have "
    "learned (\"cosa hai appreso?\"). To teach me something, add a source from Files or Web."
)


_DAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre")


def _clock_reply(english: bool) -> str:
    now = datetime.now()
    if english:
        return f"It is {now:%H:%M} on {now:%Y-%m-%d}, by this computer's clock."
    return (f"Sono le {now:%H:%M} di {_DAYS[now.weekday()]} {now.day} {_MONTHS[now.month - 1]} "
            f"{now.year}, secondo l'orologio di questo computer.")


def _stems(text: str) -> List[str]:
    """Words without their last letter, so "linguaggi" meets "linguaggio"."""
    return [w[:-1] if len(w) > 4 else w for w in re.findall(r"[^\W\d_]+", text.casefold())
            if len(w) > 2 and w not in {"dei", "del", "della", "delle", "degli", "the"}]


_COUNT_QUESTION = re.compile(
    r"^(?:quant[ie]\s+(?P<what>\w+)\s+(?:ha|hanno|possiede|possiedono)|"
    r"how\s+many\s+(?P<thing>\w+)\s+do(?:es)?)\s+(?P<who>.+?)(?:\s+have)?\s*\?*$",
    re.IGNORECASE)
_NUMBER_WORD = re.compile(
    r"^(?:\d+|un|uno|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici|"
    r"venti|trenta|cento|mille|one|two|three|four|five|six|seven|eight|nine|ten|twelve)$")


def stated_count(query: str, kg: Any) -> str:
    """The source sentence that states the number asked ("quante zampe hanno i ragni?")."""
    from core.evidence_census import EXTRACTED, edge_evidence_class
    from core.relation_verbalizer import _FUNCTION_TOKENS, _tokens

    asked = _COUNT_QUESTION.match(str(query or "").strip())
    if not asked or kg is None:
        return ""
    what = _tokens(asked["what"] or asked["thing"])[0][:-1]
    who = [t for t in _tokens(asked["who"]) if t not in _FUNCTION_TOKENS]
    for edge in list(kg.edges):
        if edge.relation_type not in ("has", "contains", "composed_of") or edge.obsolete:
            continue
        source, target = kg.nodes.get(edge.source_id), kg.nodes.get(edge.target_id)
        if source is None or target is None or not edge.evidence:
            continue
        subject, counted = _tokens(source.label), _tokens(target.label)
        if (who and counted and _NUMBER_WORD.match(counted[0])
                and any(t.startswith(what) for t in counted[1:])
                and all(any(s[:-1] == w[:-1] for s in subject) for w in who)
                and edge_evidence_class(edge)[0] == EXTRACTED):
            return str(edge.evidence[0]).strip()
    return ""


def known_instances(kg: Any, class_phrase: str) -> List[str]:
    """Labels the sources state to be a ``class_phrase`` ("linguaggi di programmazione")."""
    from core.evidence_census import EXTRACTED, edge_evidence_class
    from core.relation_verbalizer import CLASS_IN_ENGLISH, is_affirmed, normalize_relation

    wanted = _stems(class_phrase)
    if kg is None or not wanted:
        return []
    english = CLASS_IN_ENGLISH.get(" ".join(wanted))
    accepted = [wanted] + ([_stems(english)] if english else [])
    found = set()
    for edge in list(kg.edges):
        if edge.relation_type != "is_a" or edge.obsolete:
            continue
        source, target = kg.nodes.get(edge.source_id), kg.nodes.get(edge.target_id)
        if source is None or target is None:
            continue
        have = _stems(target.label)
        if not any(all(any(h.startswith(w) or w.startswith(h) for h in have) for w in words)
                   for words in accepted):
            continue
        if edge_evidence_class(edge)[0] != EXTRACTED:
            continue
        relation = {"relation_type": "is_a", "direction": "out", "target": target.label,
                    "evidence": edge.evidence[0] if edge.evidence else ""}
        relation = normalize_relation(relation, source.label)
        if relation["relation_type"] == "is_a" and is_affirmed(relation, source.label):
            found.add(source.label)
    return sorted(found, key=str.casefold)


def inventory_reply(kg: Any, class_phrase: str) -> str:
    names = known_instances(kg, class_phrase)
    if not names:
        return f"Non lo so: nessuna fonte che ho letto mi ha insegnato {class_phrase}."
    shown = ", ".join(names[:30]) + (f" e altri {len(names) - 30}" if len(names) > 30 else "")
    return f"Conosco questi {class_phrase}, ognuno affermato da una fonte: {shown}."


def compose_reply(turn: Turn, nodes: int = 0, edges: int = 0) -> str:
    """Reply for *turn*; `nodes` and `edges` are live graph counts."""
    english = turn.language == "en"
    guide = _GUIDE_EN if english else _GUIDE_IT
    if turn.kind == CLOCK:
        return _clock_reply(english)
    if turn.kind == GREETING:
        return f"Hello. {guide}" if english else f"Ciao. {guide}"
    if turn.kind == THANKS:
        return "You're welcome." if english else "Prego."
    if turn.kind == FAREWELL:
        return "Goodbye." if english else "A presto."
    if turn.kind == ACK:
        return "All right." if english else "Va bene."
    if turn.kind == EMPTY:
        return f"Scrivi una domanda per iniziare. {guide}"
    if turn.kind == INTRODUCTION:
        return f"Piacere, {turn.argument}. {guide}"
    if turn.kind == TEACH:
        return (
            "Non imparo dai messaggi in chat: un'affermazione qui non diventa conoscenza. "
            "Per insegnarmela aggiungi una fonte da File o Web, così viene estratta, "
            "validata e resta tracciabile."
        )
    if turn.kind == HELP:
        return (
            f"{guide} Comandi: /explain <concetto> spiega un concetto, "
            "/reflect mostra cosa ho appreso, /teach spiega come insegnarmi qualcosa."
        )
    if turn.kind == IDENTITY:
        if english:
            return (
                "I am AEON, a deterministic knowledge system. I use no generative model: I answer "
                "only from what I acquired and validated from sources, and I say so when I do not "
                f"know. My graph holds {nodes} concepts and {edges} relations."
            )
        return (
            "Sono AEON, un sistema di conoscenza deterministico. Non uso modelli generativi: "
            "rispondo solo da ciò che ho acquisito e validato dalle fonti, e dico quando non so. "
            f"Nel grafo ho {nodes} concetti e {edges} relazioni."
        )
    if turn.kind == WELLBEING:
        if english:
            return (
                "I have no feelings, but I am working. "
                f"My graph holds {nodes} concepts and {edges} relations."
            )
        return (
            "Non provo stati d'animo, ma sto funzionando. "
            f"Nel grafo ho {nodes} concetti e {edges} relazioni."
        )
    if turn.kind == CAPABILITIES:
        return guide
    return guide
