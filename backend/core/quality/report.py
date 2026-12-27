"""COSA HO APPRESO, in words a person can check.

Every number comes from the census of ``CognitiveQualityEngine`` and carries
what it is counted on. A relation is shown whole, with the sentence it was read
in, or it is not shown.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping

from core.quality import lifecycle as lc
from core.quality.conflicts import KINDS, OPEN
from core.quality.engine import ANOMALIES, SEVERITIES, STATUS_GROUPS, CognitiveQualityEngine
from core.quality.evidence import INDEPENDENT
from core.relation_verbalizer import phrase_for, verb_from_evidence

TITLE = "# COSA HO APPRESO"
_SEVERITY = {"CRITICAL": "gravi", "HIGH": "importanti", "MEDIUM": "medie", "LOW": "lievi"}


def share(part: Any, whole: Any) -> str:
    """"552 su 1928 (28,6%)"; without a whole there is no percentage."""
    if not whole:
        return f"{part or 0} su 0 (non misurabile)"
    return f"{part} su {whole} ({100 * part / whole:.1f}%)".replace(".", ",")


def _source(label: str) -> str:
    name = label.split(":", 1)[-1]
    return name if len(name) <= 48 else name[:45] + "…"


def _sentence(text: str, limit: int = 150) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def in_words(r: Mapping[str, Any]) -> str:
    """The whole relation: subject, verb and object."""
    relation = {"relation_type": r["predicate"], "direction": "out", "target": r["object"], "evidence": r["evidence"]}
    verb = verb_from_evidence(relation, r["subject"]) or phrase_for(r["predicate"], "out")
    return f"{r['subject']} → {'è' if r['predicate'] == 'is_a' else verb} → {r['object']}"


def learning_report(engine: CognitiveQualityEngine, examples: int = 8) -> str:
    census = engine.census()
    counts, anomalies = census["counts"], census["anomalies"]
    nodes, relations = counts["nodes"], counts["relations"]
    states, kinds = relations["by_state"], relations["evidence"]
    documents = len(set(engine.sources().groups.values()))
    lines: List[str] = [TITLE, ""]
    if not nodes["total"]:
        return "\n".join([*lines, "Non ho ancora appreso nulla: nel grafo non c'è alcun concetto."])
    lines += [
        f"Ho letto {documents} documenti diversi. Nel grafo ci sono {nodes['total']} concetti e "
        f"{relations['total']} relazioni: sono cose diverse e non si sommano. Trovarsi nel grafo non vuol dire "
        "essere vero.", "",
        "## Relazioni", "",
        f"• Reggono a tutti i controlli: {share(relations['valid'], relations['checked'])}, tra quelle lette in una "
        "frase di una fonte",
        f"• Consolidate, cioè confermate da una seconda fonte o da una persona: {states[lc.CONSOLIDATED]}",
        f"• Acquisite, con una sola fonte: {states[lc.ACQUIRED]}",
        f"• Fermate perché la frase della fonte sembra dire altro: {states[lc.DISPUTED]}",
        f"• Incomplete o dubbie, da rivedere: {relations['by_verdict']['incomplete'] + relations['by_verdict']['review']}",
        f"• Senza una frase della fonte: {kinds.get('generated', 0) + kinds.get('missing', 0)}, di cui "
        f"{kinds.get('generated', 0)} con una descrizione scritta da me, che non è una prova",
    ]
    if states[lc.DEPRECATED]:
        lines.append(f"• Superate o respinte, conservate: {states[lc.DEPRECATED]}")
    good = [r for r in census["relations"].values() if r["state"] in (lc.CONSOLIDATED, lc.ACQUIRED)]
    good.sort(key=lambda r: (r["state"] != lc.CONSOLIDATED, -r["created_at"], r["id"]))
    if good:
        lines += ["", f"## Esempi che reggono ai controlli ({min(examples, len(good))} di {len(good)})", ""]
        for r in good[:examples]:
            mark = "due fonti" if r["state"] == lc.CONSOLIDATED else "una fonte"
            lines.append(f"• {in_words(r)} ({mark})")
            lines.append(f"  «{_sentence(r['evidence'])}» — {_source(r['source'])}")
    cards = [c for c in census["concepts"].values() if c["definition"] and not c["problems"]]
    known = nodes["total"] - nodes["by_type"].get("OTHER", 0)
    lines += [
        "", "## Concetti", "",
        f"• Con una definizione controllata: {share(sum(bool(c['definition']) for c in census['concepts'].values()), nodes['total'])}",
        f"• Con una frase propria nelle fonti: {share(nodes['own_evidence'], nodes['total'])}",
        f"• Citati solo dentro relazioni: {nodes['relation_evidence_only']}; senza alcuna frase: {nodes['no_evidence']}",
        f"• Di cui conosco il tipo: {share(known, nodes['total'])}, ma per "
        f"{nodes['by_certainty'].get('provisional', 0)} è provvisorio (dedotto dal nome)",
        f"• Consolidati: {share(nodes['by_state'][lc.CONSOLIDATED], nodes['total'])}",
    ]
    for c in sorted(cards, key=lambda c: (c["state"] != lc.CONSOLIDATED, c["label"].casefold()))[:5]:
        lines.append(f"• {c['label']} ({c['type_label']}): «{_sentence(c['definition'])}»")
    todo = [a for a in anomalies if a["status"] in STATUS_GROUPS["open"]]
    if todo:
        found = [(s, sum(a["severity"] == s for a in todo)) for s in SEVERITIES]
        lines += ["", "## Da rivedere", "",
                  "• " + ", ".join(f"{n} {_SEVERITY[s]}" for s, n in found if n) + " (una voce per ogni problema trovato)"]
        by: Dict[str, int] = {}
        for a in todo:
            by[a["category"]] = by.get(a["category"], 0) + 1
        for category, n in sorted(by.items(), key=lambda x: (SEVERITIES.index(ANOMALIES[x[0]][0]), -x[1]))[:5]:
            lines.append(f"• {ANOMALIES[category][1][:1].upper()}{ANOMALIES[category][1][1:]}: {n}")
        lines.append("• Nulla viene corretto o cancellato da solo: decide una persona")
    clashes = [c for c in census["conflicts"] if c["state"] in OPEN]
    lines += ["", "## Contraddizioni e ripetizioni", ""]
    lines.append(f"• Conflitti aperti: {len(clashes)}" + (
        "" if clashes else " (trovo solo le contraddizioni dimostrabili con le regole)"))
    for c in clashes[:3]:
        lines.append(f"  – {KINDS[c['kind']]} («{c['subject']}»): {c['reason']}")
    seen = census["observations"]
    lines.append(f"• Conferme da fonti indipendenti: {seen['by_class'][INDEPENDENT]}. Rileggere la stessa frase o lo "
                 f"stesso libro non conferma nulla ({seen['candidates_met_again']} affermazioni rilette)")
    lines += ["", "## Misure", ""]
    for m in census["metrics"]:
        value = share(m["numerator"], m["denominator"]) if m["denominator"] else "non misurabile"
        lines.append(f"• {m['name']}: {value}")
    abilities = [a for a in engine.abilities() if a["measured"]]
    if abilities:
        lines += ["", "## Capacità misurate, ognuna per conto suo", ""]
        for a in abilities:
            low, high = a["range"]
            lines.append(f"• {a['name']}: {share(a['right'], a['total'])}, tra {low:.0f}% e {high:.0f}% tenendo conto "
                         f"dei pochi casi ({a['kind_label']})" if a["total"] < 200 else
                         f"• {a['name']}: {share(a['right'], a['total'])} ({a['kind_label']})")
    hand = next((a for a in abilities if a["id"] == "relation_accuracy"), None)
    lines += ["", "## Limiti", ""]
    if hand:
        lines.append(f"• Superare i controlli non basta a essere vero: {hand['how']}")
    lines += [
        "• I controlli guardano la forma della frase: possono fermare una relazione giusta e lasciarne passare una "
        "incompleta",
        "• Il tipo «altro» vuol dire che nessuna fonte lo dice, non che il concetto sia sbagliato"]
    return "\n".join(lines)
