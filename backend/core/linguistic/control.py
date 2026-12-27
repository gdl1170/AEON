"""LinguisticQualityController: is this reading good enough to be judged?

ALIE interprets and proposes; ``core.quality`` verifies. Between the two, this
controller tells which proposals can go on as they are and which a person must
see first, and why. "Ready" means "the sentence says it plainly": it is not a
statement about the world and never makes anything true.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

from core.linguistic.confidence import GRAMMAR, PREDICATE, LinguisticConfidenceEngine, grammar_way
from core.linguistic.contracts import ASSERTED, LOW_CONFIDENCE, STATUSES, ProposedRelation, Token

CONTROL_VERSION = "control/2"
READY, REVIEW = "READY", "REVIEW"
#: Words over which a label is a sentence, not a name.
LONGEST = 16
#: Words that send back to something said elsewhere: such a name means nothing on its own.
_POINTING = frozenset("""quei quegli quelli quelle quel quell'
questo questa questi queste quest'altra quest'altro quello quella tale tali loro suo sua suoi sue nostro nostra nostri nostre vostro vostra mio mia tuo tua
seguente seguenti precedente precedenti successivo successiva stesso stessa stessi stesse altro altra altri altre suddetto suddetta entrambi
this that these those such its their his her our your my following previous same other others another former latter above below both
attuale attuali corrente correnti current present""".split())
#: Names for the document that is being read.
_THIS_BOOK = re.compile(r"\b(?:di questo|del|nel|dal|of this|of the|in this)\s+(?:libro|testo|volume|corso|capitolo|manuale|paragrafo|book|chapter|course|lesson)$", re.I)
#: "l'Equazione 2.2", "Figure 3": a piece of the document that is being read.
_NUMBERED_PIECE = re.compile(r"^(?:equazione|figura|tabella|capitolo|paragrafo|sezione|esercizio|esempio|listato|lezione|unità|equation|figure|table|chapter|section|exercise|example|listing|lesson)\s+\d", re.I)
#: A place in a picture that is not there: "il sistema a sinistra", "the box on the right".
_IN_THE_PICTURE = re.compile(r"\b(?:a (?:sinistra|destra|lato|fianco)|in (?:alto|basso|figura|tabella)|(?:on|at|to) the (?:left|right|top|bottom)|in the (?:figure|picture|table))\b", re.I)
#: Given names: alone, in the present, they are the people of an example.
_GIVEN = frozenset("""alice bob carol dave eve trudy mallory john mary peter paul tom jane jack mike sarah emma henry frank anna marco maria luca giulia paolo francesca andrea chiara matteo sara
davide laura simone martina alessandro elena stefano silvia giovanni lucia antonio giuseppe roberto carlo ugo pietro giorgio franco piero gianni mario luigi sofia aurora tommaso lorenzo riccardo""".split())
#: Nouns that, alone, usually mean a piece of the document that is being read.
_IN_THIS_TEXT = frozenset("""figura capitolo paragrafo esempio esercizio codice listato grafico tabella schermata immagine pagina libro sezione riga messaggio output risultato test testo
volume appendice lezione unità attività domanda risposta frase parola elenco diagramma nota
elemento oggetto livello metodo funzione strumento parte valore tipo caso gruppo insieme serie cosa problema soluzione opzione scelta passo fase punto lato zona area posizione
dimensione sistema modulo programma comando istruzione operazione processo campo carattere numero segno simbolo linea risorsa schema struttura modello indirizzo
figure chapter paragraph example exercise code listing chart table screenshot image picture page book section line message result text lesson question answer sentence word list note output
fenomeno contenuto argomento tema dato risorsa phenomenon content topic data designation
element object level method function tool part value type case group set thing problem solution option choice step phase point side area position size item one kind sort way number
system module program command instruction operation process field character symbol resource scheme structure model address""".split())


class LinguisticQualityController:
    def __init__(self, confidence: LinguisticConfidenceEngine) -> None:
        self.confidence = confidence

    def judge(self, r: ProposedRelation, words: Sequence[Token], ambiguous: Dict[str, List[str]]) -> Dict[str, Any]:
        """``words`` are the tokens of the two terms; ``ambiguous`` the terms without a sure meaning."""
        reasons: List[str] = []
        if r.status not in ASSERTED:
            reasons.append(STATUSES[r.status])
        if r.condition:
            reasons.append(f"vale solo a una condizione: «{r.condition}»")
        if r.attributed_to:
            reasons.append(f"lo dice «{r.attributed_to}», non il testo")
        reasons += [i["message"] for i in r.issues]
        if not r.explicit and r.status == "FACT":
            reasons.append("il soggetto è sottinteso")
        for label in (r.subject, r.object):
            names = [w for w in label.split() if w[:1].isupper()]
            if names and names[-1].lower() in _GIVEN and (len(names) == 1 or label.split()[-1] == names[-1] and names[-1] != label.split()[-2:][0] and not label.split()[-2][:1].isupper()):
                reasons.append(f"«{names[-1]}» sembra il personaggio di un esempio")
            if _IN_THE_PICTURE.search(label):
                reasons.append(f"«{label}» rimanda a una figura")
            if _THIS_BOOK.search(label) or _NUMBERED_PIECE.match(label):
                reasons.append(f"«{label}» parla del documento stesso")
            opening = label.lower().split()[:3]
            verb = next((t for t in words if t.norm.lower() == opening[0] and t.mood == "inf"), None)
            pointing = _POINTING & {w for n, w in enumerate(opening) if n == 0 or w != "that"} if len(label.split()) > 1 or label.lower() not in ("corrente", "correnti", "current") else ()
            if pointing or verb is not None and verb.language == "it" and opening[0] != verb.lemma and not opening[0].endswith("si"):
                reasons.append(f"«{label}» rimanda a qualcosa detto altrove nel testo")
            elif label == r.subject and next((t.lemma for t in words if t.norm == label), label).lower() in _IN_THIS_TEXT and (
                    r.predicate not in ("IS_A", "INSTANCE_OF") or r.subject_determiner in ("il", "the") or not r.subject_determiner and (r.object_determiner in ("il", "the", "uno", "a"))):
                reasons.append(f"«{label}» da solo è generico: può indicare qualcosa di quel documento")
            if len(label.split()) > LONGEST:
                reasons.append(f"«{' '.join(label.split()[:6])}…» è troppo lungo per essere un nome")
            if label in ambiguous:
                reasons.append(f"«{label}» può voler dire: {', '.join(ambiguous[label])}")
        unsure = [t.norm for t in words if self.confidence.state(GRAMMAR, grammar_way(t)) == LOW_CONFIDENCE]
        if unsure:
            reasons.append("parole lette con poca sicurezza: " + ", ".join(dict.fromkeys(unsure)))
        if self.confidence.state(PREDICATE, r.way) == LOW_CONFIDENCE:
            reasons.append("questo modo di ricavare la relazione sbaglia più degli altri")
        return {"decision": REVIEW if reasons else READY, "reasons": reasons}

    def assess(self, analysis: Any) -> Dict[str, Any]:
        """Counts on the whole text, each with what it counts."""
        words = [t for t in analysis.tokens if t.pos not in ("PUNCT", "SYM")]
        known = [t for t in words if t.source != "guess" or t.pos == "PROPN"]
        sentences = [s for s in analysis.segments if s.kind in ("sentence", "question", "list_item")]
        read = {p.segment for p in analysis.propositions}
        ready = sum(v["decision"] == READY for v in analysis.for_validation)
        return {
            "words": len(words), "words_known": len(known), "words_known_share": round(len(known) / len(words), 3) if words else None,
            "sentences": len(sentences), "sentences_read": sum(s.i in read for s in sentences),
            "sentences_read_share": round(sum(s.i in read for s in sentences) / len(sentences), 3) if sentences else None,
            "titles_and_fragments": sum(s.kind in ("heading", "fragment") for s in analysis.segments),
            "code": sum(s.kind == "code" for s in analysis.segments),
            "not_analysed": sum(s.language not in ("it", "en") for s in analysis.segments),
            "ambiguous_meanings": sum(r.state != "CLEAR" for r in analysis.senses),
            "unresolved_references": sum(r.state != "CLEAR" for r in analysis.references),
            "relations": len(analysis.relations), "relations_ready": ready, "relations_to_review": len(analysis.relations) - ready,
        }
