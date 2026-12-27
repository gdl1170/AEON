"""RelationValidationEngine: does a stored relation say what its sentence says?

Word-for-word agreement with a source proves that the words are there, not that
the relation is right: "Skipping breakfast is a very bad morning habit" was
stored as "Skipping breakfast is_a morning habit". Every relation is
therefore checked on ten separate points, each with its own outcome and reason.
No score replaces them.

A relation passes only when its sentence has the plain shape "subject, verb that
states the relation, object". Everything else waits for a person: listing the
ways a reading can go wrong let too many through (2026-12-25, measured on 120
relations never seen while writing the rules).

Read-only and deterministic: nothing here writes the graph. The rules describe
how phrases break in Italian and English; none names a document or a concept.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.enhanced_knowledge_graph import RELATION_TAXONOMY
from core.knowledge_extraction import (
    _ACTION_VERB_PREDICATES,
    _HEDGED_CLAIM,
    _HTML_RE,
    _OPENING_WORDS,
    _match_creation_frames,
    _match_fact_frames,
    _match_meronymy_frames,
    is_noise_label,
)
from core.quality.taxonomy import class_of_phrase, incompatible
from core.relation_verbalizer import _name_key

RULES_VERSION = "relations/2"

#: The ten points, in the order they are reported.
CHECKS = ("subject", "object", "predicate", "direction", "types",
          "context", "evidence", "source", "coherence", "contradictions")

VALID, REVIEW, INCOMPLETE, WRONG = "valid", "review", "incomplete", "wrong"
_WORSE = {VALID: 0, REVIEW: 1, INCOMPLETE: 2, WRONG: 3}


@dataclass(frozen=True)
class Finding:
    """One thing that is not right, on one of the ten points."""

    check: str
    code: str
    verdict: str
    reason: str


@dataclass(frozen=True)
class RelationReport:
    subject: str
    predicate: str
    object: str
    verdict: str
    findings: Tuple[Finding, ...] = ()
    unknown: Tuple[str, ...] = ()
    """Checks that could not be made, e.g. no source text to compare with."""
    proposal: Optional[Dict[str, str]] = None
    """A correction the sentence itself proves; never applied on its own."""

    def checks(self) -> Dict[str, str]:
        failed = {f.check for f in self.findings}
        return {c: "failed" if c in failed else "not_checked" if c in self.unknown else "passed"
                for c in CHECKS}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject": self.subject, "predicate": self.predicate, "object": self.object,
            "verdict": self.verdict, "checks": self.checks(),
            "findings": [{"check": f.check, "code": f.code, "verdict": f.verdict,
                          "reason": f.reason} for f in self.findings],
            "proposal": dict(self.proposal) if self.proposal else None,
            "rules_version": RULES_VERSION,
        }


# ── words ────────────────────────────────────────────────────────────────────

def _words(text: str) -> frozenset:
    return frozenset(text.split())


_IT_ARTICLES = _words("il lo la i gli le un uno una")
_EN_ARTICLES = _words("the a an")
_ARTICLES = _IT_ARTICLES | _EN_ARTICLES
_IT_PREPOSITIONS = _words(
    "di a da in con su per tra fra del dello della dei degli delle dell al allo alla ai agli alle all "
    "dal dallo dalla dai dagli dalle dall nel nello nella nei negli nelle nell sul sullo sulla sui sugli "
    "sulle sull col coi verso senza tramite mediante durante attraverso presso entro oltre")
_EN_PREPOSITIONS = _words(
    "of to in on at by for with from into onto over under between among through during without within "
    "across against about as per via upon toward towards")
_CONJUNCTIONS = _words("e ed o od oppure ma and or but nor né che cui which that who whose where mentre "
                       "while whereas se if quando when perché because poiché since quindi so thus then")
_FUNCTION = _ARTICLES | _IT_PREPOSITIONS | _EN_PREPOSITIONS | _CONJUNCTIONS
#: After these the noun phrase before them is finished, so nothing was cut.
_PHRASE_END = (_FUNCTION | _words(
    "is are was were be been can could will would may might must should has have had does do did not "
    "è sono era erano può possono deve devono viene vengono ha hanno non anche inoltre poi ecc etc "
    "using used based called known named located such when whenever even only also just both "
    "usato usata usati usate basato basata basati basate chiamato chiamata chiamati chiamate detto detta "
    "detti dette disponibile disponibili it they we you he she there here this these those"))
#: These always open a complement: a phrase that stops on them was cut.
_NEEDS_MORE = (_FUNCTION | _words(
    "circa causa quasi solo soltanto molto più meno based paired related due according composed made "
    "consisting able capable basato basata basati basate dovuto dovuta relativo relativa relativi relative "
    "capace capaci grado termini base seguito luogo parte its their his her very more less such each every "
    "several certain different various multiple other cannot not non same specific particular"))
_DETERMINERS_BEFORE = _ARTICLES | _words(
    "l ogni ciascun ciascuna ciascuno ciascuno questo questa questi queste tali tale each every this these "
    "any all most some tutti tutte alcuni alcune molti molte many")
#: Name what is said elsewhere on the page, not a thing one can know about.
_DEICTIC = re.compile(
    r"^(?:quest[oaie]|quell[oaie]|quest['’]|quell['’]|tal[ei]|this|that|these|those|such|it|they|he|she|"
    r"mi[oa]|miei|mie|tu[oa]|tuoi|tue|su[oa]|suoi|sue|loro|nostr[oaie]|vostr[oaie]|my|your|our|their|its|his|her)\b"
    r"|\b(?:seguent[ei]|successiv[oaie]|precedent[ei]|suddett[oaie]|predett[oaie]|"
    r"following|previous|latter|former|above|below|aforementioned)\b"
    r"|\b(?:mi[oa]|miei|mie|nostr[oaie]|vostr[oaie]|tuoi|tue|my|our|your)\b"
    r"|^(?:later|earlier|other|others|altr[oaie]|another|next|last)\b"
    r"|^(?:first|second|third|last|prim[oa]|second[oa]|terz[oa]|ultim[oa])\s+(?:column|row|line|field|argument|"
    r"parameter|step|colonna|riga|campo|argomento|parametro|passo|fase|elemento)\b"
    r"|^(?:prim[ei]|second[ei]|ultim[ei]|first|last)\s+(?:\d+|due|tre|quattro|two|three|four)\b"
    r"|^[a-z]+(?:er|est)\s+of\s+(?:the|two|three)\b|\b(?:anni|years?\s+old)$", re.IGNORECASE)
#: "il dispositivo più integrato": of which group, the phrase does not say.
_BARE_SUPERLATIVE = re.compile(r"\b(?:più|meno)\s+[a-zà-ü]+$|^(?:most|least|best|worst|biggest|largest)\b", re.IGNORECASE)
#: Words that only announce what follows: "ha un difetto: …".
_VACUOUS = re.compile(
    r"(?:^|\s)(?:caratteristic(?:a|he)|peculiarità|difett[oi]|(?:s)?vantaggi[o]?|problem[ai]|aspett[oi]|mod[oi]|"
    r"elementi|elements?|items?|parti|role|ruolo|ways?|things?|features?|(?:dis)?advantages?|characteristics?|problems?|aspects?|cos[ae])$",
    re.IGNORECASE)
_CONNECTIVE = re.compile(
    r"^(?:e|ed|o|od|and|or|but|ma|pertanto|infatti|inoltre|quindi|dunque|invece|però|cioè|ossia|"
    r"innanzitutto|then|thus|therefore|also|indeed|however|dicendo|saying)\s", re.IGNORECASE)
#: A second main verb: the capture ran into the next clause.
_SECOND_VERB = re.compile(
    r"(?:^|\s)(?:è|ha|hanno|va|vanno|viene|vengono|"
    r"può|possono|deve|devono|fa|fanno|dà|sta|stanno|is|are|was|were|has|have|can|cannot|will|must)(?:\s|$)",
    re.IGNORECASE)
#: "libreria di classi che agiscono": the relative clause was cut after its verb.
_OPEN_RELATIVE = re.compile(
    r"\b(?:che|which|that|who)\s+(?:(?:si|non|ne|vi|is|are|can|may)\s+)?[a-zà-ü]+$", re.IGNORECASE)
_PARTICIPLE_FIRST = re.compile(
    r"^(?!stat[oi]\b)[a-zà-ü]{3,}(?:at|it|ut)[oaie]\s+(?:da|dal|dalla|dai|in|nel|nella|con|su|per|a|al)\b"
    r"|^[a-z-]+ed\s+(?:by|in|on|with|for|to|autonomously)\b", re.IGNORECASE)
#: Nouns that name the class of the proper name after them.
_CLASSIFIER = _words(
    "sistema linguaggio protocollo software programma applicazione città regione stato isola fiume lago "
    "azienda società compagnia comune museo università istituto progetto framework libreria comando "
    "operativo programmazione famiglia paese borgo villaggio system language protocol program application city river company "
    "university project framework library command operating programming")
_LY_NOUNS = _words("assembly family supply reply anomaly monopoly italy sicily mente semente clemente")
_ADVERBIAL = _words("volte oggi realtà pratica particolare seguito esempio generale genere parte fact general "
                    "practice addition particular short other words example")
_DIRECT_OBJECT = _words("operates_on causes produces reads writes controls uses contains has requires "
                        "affects improves protects supports")
#: Parts of a document or of an example, never the topic of knowledge.
_PAGE_THINGS = re.compile(
    r"^(?:figur[ae]|tabell[ae]\s+\d|capitol[oi]|paragraf[oi]|lezion[ei]|esercizi[o]?|esempi[o]?|listat[oi]|"
    r"(?:correct\s+)?answers?|rispost[ae]|libro|test[oi]\s+seguent[ei]|pagin[ae]\s+\d|storia\s+\d+|figures?|tables?\s+\d|chapters?|examples?|"
    r"exercises?|lessons?|listings?|sections?\s+\d|outcomes?|codice|script|autor[ei]|authors?|book)\b"
    r"(?!\s+(?:di|del|della|dei|degli|delle|dell|of|fiscale|binario|sorgente|macchina|penale|civile)\b)"
    r"|\b(?:figur[ae]|figures?|tabell[ae]|tables?)\s+\d"
    r"|\b(?:del|di\s+questo|of\s+(?:the|this))\s+(?:libro|testo|capitolo|book|chapter)\b", re.IGNORECASE)
#: A file of an example: "pagina oggi.jsp".
_FILE_NAME = re.compile(r"\b\w+\.(?:jsp|html?|php|py|txt|js|css|sh|jpe?g|png|docx?|xlsx?|csv|java|c|cpp|json|xml)\b")
#: Sentence openers that are not a subject.
_NOT_A_SUBJECT = re.compile(
    r"^(?:just|imagine|whilst|whereas|innanzitutto|inoltre|infatti|oggigiorno|oggi|volt[ae]|spesso|"
    r"molteplic[ei]|numeros[ei]|divers[ei]|var[ie]e?|possibil[ei]|possible|several|many|few|certain|some|"
    r"grandi|great|maggior\s+parte|majority|resto|rest|it\s|there|one|due|tre|two|three|"
    r"everyone|everybody|anyone|someone|nobody|ognuno|chiunque|qualcuno|"
    r"fai|fate|usando|using|by|when|if|to)\b", re.IGNORECASE)
_NEGATED = re.compile(
    r"\b(?:non|né|nessun[oa]?|mai|not|never|cannot|no\s+longer|nor)\b|n['’]t\b", re.IGNORECASE)
#: Judgements that turn a class into its opposite when they are left out.
_JUDGEMENT = re.compile(
    r"\b(?:bad|poor|wrong|false|worst|unsafe|dangerous|incorrect|insecure|terrible|"
    r"cattiv[oaie]|pessim[oaie]|sbagliat[oaie]|errat[oaie]|fals[oaie]|scorrett[oaie]|pericolos[oaie]|"
    r"impossibil[ei]|inutil[ei])\b", re.IGNORECASE)
_COPULAS = _words("è sono era erano fu furono e' is are was were")
#: "Microsoft Designer" is a product, not the company.
_LONGER_NAME = re.compile(r"^ (?!(?:The|Il|La|Lo|Un|Una|A|An|In|Per|If|This|It|Il)\b)[A-ZÀ-Ü][a-zà-ü]{2,}\b")
#: "L'antropologia è la scienza che studia…": the relative clause is about the subject.
_SAME_THING_THAT = re.compile(
    r"^\W*(?:è|sono|era|is|are|was)\s+(?:(?:un|uno|una|il|lo|la|i|gli|le|the|a|an)\s+|(?:un|l)')?"
    r"[a-zà-ü-]+(?:\s+[a-zà-ü-]+)?\s+(?:che|which|that|who)\s")
#: "X costituisce Y" says what X is; it does not operate on Y.
_EQUATIVE = re.compile(
    r"\b(?:costituisc(?:e|ono)|rappresenta(?:no)?|significa(?:no)?|divent(?:a|ano)|constitutes?|represents?|"
    r"means?|becomes?)\b", re.IGNORECASE)
_PASSIVE_PURPOSE = re.compile(
    r"\b(?:used|employed|utili[sz]ed|usat[oaie]|utilizzat[oaie]|impiegat[oaie]|adoperat[oaie])\s+"
    r"(?:for|as|by|in|to|per|come|da|dal|dalla|dai|dagli|dalle|in|nel|nella)\b", re.IGNORECASE)
#: Verbs whose object is an agent plus what it does: "allows the browser to verify".
_CONTROL = _words("enables requires causes supports affects")
_INFINITIVE_NEXT = re.compile(r"^\s+(?:to|di|a)\s+[a-zà-ü]{3,}", re.IGNORECASE)
#: "porta a", "leads to": here the preposition belongs to the verb.
_LEADS_TO = re.compile(r"\b(?:port\w+|condu\w+)\s+(?:a|ad|al|allo|alla|ai|agli|alle|all)\b|\bleads?\s+to\b|"
                       r"\bresults?\s+in\b")
_UNACCENTED = str.maketrans("àèéìòù", "aeeiou")
#: Nouns that mean nothing until both sides are named: "la differenza [tra A e B]".
_OF_TWO = re.compile(r"\b(?:differenz|relazion|rapport|confront|convergenz|collegament|connession|comunicazion|scambi|"
                     r"distanz|equilibri|conflitt|interazion|compromess|corrispondenz|legam|separazion|transizion|"
                     r"passaggi|contrast|somiglianz|differen|relation|connect|communicat|balance|link|gap|boundar|"
                     r"transition|exchange|distinct|interact|compar)\w*", re.IGNORECASE)
_BETWEEN_NEXT = re.compile(r"^\s+(?:tra|fra|between|among)\s", re.IGNORECASE)
_VERB_ENDINGS = re.compile(
    r"^[a-zà-ü]{3,}(?:avano|evano|ivano|arono|erono|irono|isce|iscono|ando|endo|eranno|iranno|erebbe)$",
    re.IGNORECASE)
_NOT_A_VERB = _words("azienda agenda leggenda merenda tenda benda vivanda bevanda domanda banda lavanda "
                     "comando telecomando mondo fondo tondo sfondo secondo orlando fernando reverendo "
                     "faccendo stipendio")


def _verbs(text: str) -> "re.Pattern[str]":
    return re.compile(rf"\b(?:{text})\b", re.IGNORECASE)


_BE = r"è|sono|era|erano|fu|furono|e'|is|are|was|were"
#: The verbs that state each relation. A predicate without an entry is not
#: checked on its verb.
_STATING: Dict[str, "re.Pattern[str]"] = {
    **dict.fromkeys(("is_a", "same_as", "subset_of", "specializes"), _verbs(
        _BE + r"|equivale|equivalgono|coincide|coincidono|costituisc(?:e|ono)|rappresenta(?:no)?|represents?")),
    "has": _verbs(r"ha|hanno|aveva|avevano|possied(?:e|ono)|dispon\w+|has|have|had|owns?|possess(?:es)?"),
    "contains": _verbs(r"contien\w+|conteng\w+|inclu[ds]\w+|comprend\w+|racchiud\w+|ospita\w*|contains?|"
                       r"includes?|compris\w+|encompass\w*"),
    "composed_of": _verbs(r"compost[oaie]|costituit[oaie]|format[oaie]|dotat[oaie]|consist\w*|composed|made|comprises?"),
    "uses": _verbs(r"us(?:a|ano)|utilizza(?:no)?|impiega(?:no)?|sfrutta(?:no)?|adopera(?:no)?|uses?|"
                   r"utili[sz]es?|employs?|si\s+serv(?:e|ono)|fa(?:nno)?\s+uso|makes?\s+use"),
    "used_for": _verbs(r"serv(?:e|ono)|usat[oaie]|utilizzat[oaie]|impiegat[oaie]|used"),
    "produces": _verbs(r"produc\w+|produss\w+|genera\w*|crea(?:no)?|emett\w+|rilascia(?:no)?|fabbrica(?:no)?|"
                       r"fornisc\w+|offr(?:e|ono)|garantisc\w+|costruisc\w+|produces?|creates?|generates?|offers?|provides?"),
    "causes": _verbs(r"causa(?:no)?|provoca(?:no)?|determina(?:no)?|comporta(?:no)?|induc\w+|innesca\w*|"
                     r"origina(?:no)?|genera(?:no)?|port(?:a|ano|ò|arono)|causes?|leads?|results?|triggers?|drives?"),
    "requires": _verbs(r"richied\w+|necessita(?:no)?|esig\w+|serv(?:e|ono)|occorr\w+|requires?|needs?|demands?"),
    "enables": _verbs(r"permett\w+|consent\w+|abilita(?:no)?|attiva(?:no)?|facilita(?:no)?|sblocca(?:no)?|"
                      r"enables?|allows?|lets?|permits?|empowers?"),
    "supports": _verbs(r"supporta(?:no)?|sostien\w+|sosteng\w+|promuov\w+|supports?|promotes?|fosters?|cultivates?"),
    "improves": _verbs(r"migliora(?:no)?|favorisc\w+|potenzia(?:no)?|ottimizza(?:no)?|corregg\w+|aiuta(?:no)?|"
                       r"peggiora(?:no)?|improves?|enhances?|strengthens?|boosts?|increases?"),
    "affects": _verbs(r"influenza(?:no)?|modifica(?:no)?|altera(?:no)?|riduc\w+|aumenta(?:no)?|accelera(?:no)?|"
                      r"rallenta(?:no)?|attenua(?:no)?|rafforza(?:no)?|indebolisc\w+|danneggia(?:no)?|"
                      r"trasforma(?:no)?|convert\w+|determina(?:no)?|determinat[oaie]|diminuisc\w+|"
                      r"affects?|influences?|reduces?|increases?|decreases?|changes?"),
    "based_on": _verbs(r"basa(?:no)?|basat[oaie]|fonda(?:no)?|based|built"),
    "depends_on": _verbs(r"dipend\w+|depends?|relies|rely"),
    "derived_from": _verbs(r"deriva(?:no)?|derivat[oaie]|derived|comes?"),
    "written_in": _verbs(r"scritt[oaie]|written"),
    "implemented_in": _verbs(r"implementat[oaie]|realizzat[oaie]|implemented"),
    "part_of": _verbs(r"parte|ramo|branca|settore|appart\w+|component[ei]|element[oi]|part|belongs?|branch|member|components?|elements?"),
    "located_in": _verbs(_BE + r"|trova(?:no)?|situat[oaie]|sorg\w+|located|lies"),
    "held_in": _verbs(r"svolg\w+|svols\w+|svolt[oaie]|tenut[oaie]|tien\w+|teng\w+|tenn\w+|avv\w+|held|takes?"),
    "participates_in": _verbs(r"partecip\w+|prend\w+\s+parte|prese(?:ro)?\s+parte|participat\w+|took\s+part"),
    "hosts": _verbs(r"ospita\w*|hosts?"),
    "reads": _verbs(r"legg\w+|lesse|osserva(?:no)?|analizza(?:no)?|esamina(?:no)?|scansiona(?:no)?|"
                    r"recupera(?:no)?|consulta(?:no)?|interpreta(?:no)?|decodifica(?:no)?|rilegg\w+|reads?"),
    "writes": _verbs(r"scriv\w+|scriss\w+|firma(?:no)?|registra(?:no)?|memorizza(?:no)?|salva(?:no)?|"
                     r"archivia(?:no)?|pubblica(?:no)?|stampa(?:no)?|serializza(?:no)?|codifica(?:no)?|"
                     r"indicizza(?:no)?|writes?|stores?|records?|saves?"),
    "controls": _verbs(r"controlla(?:no)?|governa(?:no)?|gestisc\w+|guida(?:no)?|regola(?:no)?|coordina(?:no)?|"
                       r"dirig\w+|supervisiona(?:no)?|amministra(?:no)?|controls?|manages?"),
    "manages": _verbs(r"gestisc\w+|amministra(?:no)?|coordina(?:no)?|manages?|administers?|coordinates?|handles?"),
    "implements": _verbs(r"implementa(?:no)?|implements?"),
    "analyzes": _verbs(r"analizza(?:no)?|osserva(?:no)?|esamina(?:no)?|studia(?:no)?|ispeziona(?:no)?|analy[sz]es?|observes?|examines?|inspects?|stud(?:y|ies)"),
    "used_to_program": _verbs(_BE + r"|usat[oaie]|utilizzat[oaie]|used"),
    "developed_for": _verbs(r"sviluppat[oaie]|progettat[oaie]|realizzat[oaie]|developed|designed|built"),
    "has_execution_model": _verbs(_BE),
    "near": _verbs(_BE + r"|trova(?:no)?|situat[oaie]|located|lies|vicin\w+|accanto|near|close|next"),
    "born_in": _verbs(r"nacqu\w+|nat[oaie]|nasc\w+|born"),
    "died_in": _verbs(r"mor[iìt]\w*|muor\w+|died|dies|death"),
    "runs_on": _verbs(r"funziona(?:no)?|gira(?:no)?|esegu\w+|runs?|works?|operates?|executed"),
    "prevents": _verbs(r"previen\w+|preveng\w+|impedisc\w+|evita(?:no)?|scongiura(?:no)?|prevents?|avoids?"),
    "connects_to": _verbs(r"colleg\w+|connett\w+|conness[oaie]|allacci\w+|connect\w*|link\w*|attach\w*"),
    # The neutral action: any verb the extractor files under it.
    "operates_on": _verbs("|".join(v for v, p in _ACTION_VERB_PREDICATES.items() if p == "operates_on")
                          + r"|[a-zà-ü]{3,}isc(?:e|ono)|costituiscono|rappresentano"),
    "protects": _verbs(r"protegg\w+|difend\w+|mantien\w+|manteng\w+|conserva(?:no)?|previen\w+|preveng\w+|"
                       r"protects?|prevents?"),
}
#: Between the subject and its verb: adverbs, particles and nothing else.
_BEFORE_VERB = _words(
    "anche inoltre quindi pertanto infatti oggi ora attualmente spesso sempre solitamente poi così invece "
    "però si ci ne lo li la le gli vi li also often usually now then still always thus therefore however "
    "hence too himself itself themselves")
_MODAL = _words("può possono potrebbe potrebbero deve devono dovrebbe dovrebbero vuole vogliono can could may "
                "might must should would will")
#: Between the verb and its object, on top of articles and prepositions.
_BEFORE_OBJECT = _words(
    "anche solo soltanto spesso sempre molto più meno quasi circa uno due tre quattro cinque sei sette otto "
    "nove dieci alcuni alcune molti molte diversi diverse vari varie numerosi numerose tutti tutte tutto "
    "tutta ogni ciascun ciascuna proprio propria propri proprie quindi pertanto inoltre infatti invece also "
    "only often usually very more most one two three four five six many several various all each any some its "
    "their")
_LIST_PREDICATES = _words("contains composed_of uses has requires supports produces improves based_on "
                          "enables protects reads writes controls")
#: One thing of the page at hand more often than the whole kind.
_ROLE_NOUNS = _words("messaggio message grafico chart output input risultato result server client utente user "
                     "oggetto object elemento element finestra window schermata menu controller sistema system "
                     "codice code funzione function valore value fauna flora")
#: "è un tipo di sorgente": the class is what follows.
_KIND_OF = re.compile(r"\b(?:tip[oi]|specie|form[ae]|gener[ei]|variet[àa]|types?|kinds?|sorts?|forms?|variety|varieties)\s+(?:di|d['’]|of)\s*$", re.I)
_PARTICIPLE_PREDICATES = _words("based_on written_in implemented_in derived_from used_for composed_of located_in")
_NEEDS_COMPLEMENT = _words(
    "way ways mechanism mechanisms ability abilities capacity method methods means right opportunity "
    "capacità modo modi possibilità diritto compito scopo obiettivo")
#: An Italian adjective right after a noun belongs to it: "elaborazione | vocale".
_ADJECTIVE = re.compile(r"^[a-zà-ü]{2,}(?:ale|ali|ari|ica|ico|ici|iche|iva|ivo|ivi|ive|osa|oso|osi|ose|ile|ili)$")
_COLLECTIVE = re.compile(r"^(?:combination|combinazione|mix|insieme|coppia|pair|serie|series|variety|varietà)\b",
                         re.IGNORECASE)
_PARTICIPLE_LAST = re.compile(
    r"^(?:[a-zà-ü]{2,}(?:at|it|ut|ott|ess|ost|int|unt|ert|ett)[oaie]|[a-z]{3,}ed|built|made|written|known|given|"
    r"shown|seen|taken|sent|held)$", re.IGNORECASE)
_COMPLEMENT_NEXT = _words(
    "per da dal dallo dalla dai dagli dalle dall in nel nella nei nelle nell a al alla ai alle all con su sul "
    "sulla by for to with on from as at of between into")
_FIRST_PLURAL = re.compile(r"^(?!siamo$|richiamo$|ramo$)[a-zà-ü]{3,}(?:iamo|eremo|iremo)$", re.IGNORECASE)
_POINTS_AWAY = re.compile(
    r"\b(?:quest[oaie]|quell[oaie]|stess[oaie]|suddett[oaie]|this|these|those|itself|"
    r"mostrat[oaie]\s+(?:in|nell?|nella)|shown\s+(?:in|above|below))\b|^tutto\s+ciò|"
    r"\b(?:now|since\s+\S*\s*\S+|attualmente)$", re.IGNORECASE)


def _plain(text: Any) -> str:
    """One line, straight quotes, words broken at the end of a line joined."""
    text = " ".join(str(text or "").replace("’", "'").replace("‘", "'").replace("´", "'").split())
    return re.sub(r"(?<=[a-zà-ü])- (?:• )?(?!(?:e|ed|o|and|or)\b)(?=[a-zà-ü])", "", text)


def _tokens(text: str) -> List[str]:
    return [t.lower() for t in re.findall(r"[^\W_][\w.+#&/-]*", text)]


def _spans(label: str, text: str) -> List[Tuple[int, int]]:
    """Where the whole words of ``label`` stand in ``text``."""
    words = _plain(label).split()
    if not words:
        return []
    pattern = r"(?<![\w.])" + r"\W{1,3}".join(re.escape(w.strip("'")) for w in words) + r"(?![\w])"
    return [m.span() for m in re.finditer(pattern, text, re.IGNORECASE)]


def _framed(subject: str, predicate: str, obj: str, sentence: str) -> bool:
    """Does a frame that takes in the whole sentence read exactly this relation?

    Not for a list ("è composto da…"): a long one is often split in the wrong place.
    """
    wanted = (_name_key(subject), predicate, _name_key(obj))
    return predicate != "composed_of" and any((_name_key(s), p, _name_key(o)) == wanted
               for read in (_match_fact_frames, _match_creation_frames, _match_meronymy_frames)
               for s, p, o in read(sentence))


def _is_verb(token: str) -> bool:
    low = token.lower()
    return bool(_VERB_ENDINGS.match(low)) and low not in _NOT_A_VERB


def _english(text: str) -> bool:
    low = _tokens(text)
    return (sum(w in _words("the of and to is are for with that by from which can it as or") for w in low)
            > sum(w in _words("il lo la i gli le di del della che è per un una con sono dei nel si") for w in low))


# ── the ten points ───────────────────────────────────────────────────────────

#: What these checks guess from where the words stand, and the grammar knows: two
#: verbs of one subject, one or two words before the subject ("While Tor…"). On 61
#: relations of the books read one by one (2026-12-26) they stopped 35 right and 6
#: wrong. Not "other_clause": of what a relative clause says, 13 in 50 were wrong.
_GRAMMAR_DECIDES = frozenset(("verb_of_another", "short_opening"))


class RelationValidationEngine:
    """Checks one relation at a time; holds no state of its own.

    ``type_of`` maps a label to its ``NodeClass``, ``is_exercise`` recognises the
    sentences a book prints only to be marked true or false, ``is_name`` tells
    whether the sources write a word as a name, ``is_read`` whether the current
    extractor still reads the relation in its sentences, ``is_plain`` whether the
    grammar reads that very relation in a sentence. All are optional: a
    check that cannot be made is reported as not made. The comparison with the
    document and with the other relations needs the whole graph: the engine that
    calls this one makes it.
    """

    def __init__(self, type_of: Any = None, is_exercise: Any = None, is_name: Any = None,
                 is_read: Any = None, is_plain: Any = None) -> None:
        self._type_of = type_of
        self._is_exercise = is_exercise
        self._is_name = is_name
        self._is_read = is_read
        self._is_plain = is_plain

    def validate(self, subject: str, predicate: str, obj: str, evidence: Sequence[Any] = (), *,
                 generated: bool = False) -> RelationReport:
        subject, obj = str(subject or "").strip(), str(obj or "").strip()
        predicate = str(predicate or "").strip().lower()
        sentences = [_plain(_HTML_RE.sub(" ", str(e))) for e in evidence if str(e or "").strip()]
        record = any(s.startswith("[record:") for s in sentences)
        found: List[Finding] = []
        unknown = ["source", "contradictions"]
        proposal: Optional[Dict[str, str]] = None

        found += self._labels(subject, obj)
        if predicate not in RELATION_TAXONOMY:
            found.append(Finding("predicate", "outside_vocabulary", REVIEW if predicate else INCOMPLETE,
                                 "il predicato non appartiene al vocabolario controllato"
                                 if predicate else "manca il predicato"))
        if not sentences:
            found.append(Finding("evidence", "missing", REVIEW, "nessuna frase della fonte a sostegno"))
        elif generated:
            found.append(Finding("evidence", "generated", REVIEW,
                                 "l'unico sostegno è una descrizione generata dal sistema"))
        elif not record:
            # One sentence that states the relation is enough.
            readings = [self._sentence(subject, predicate, obj, s) for s in sentences]
            best, proposal = min(readings, key=lambda r: max(
                (_WORSE[f.verdict] for f in r[0]), default=0))
            if best and self._is_plain is not None and {f.code for f in best} <= _GRAMMAR_DECIDES and any(
                    self._is_plain(subject, predicate, obj, s) for s in sentences):
                best = []
            found += best
            if not best and self._is_read is not None and not self._is_read(subject, predicate, obj, sentences):
                found.append(Finding("predicate", "not_read_again", REVIEW,
                                     "rileggendo la frase con le regole attuali la relazione non risulta"))
        if self._type_of is None:
            unknown.append("types")
        else:
            reason = incompatible(predicate, self._type_of(subject), self._type_of(obj))
            if reason:
                found.append(Finding("types", "incompatible_types", WRONG, reason))
        verdict = max((f.verdict for f in found), key=_WORSE.__getitem__, default=VALID)
        return RelationReport(subject, predicate, obj, verdict, tuple(found), tuple(unknown),
                              proposal if verdict != VALID else None)

    def label(self, label: str) -> List[Finding]:
        """What is wrong with a name on its own, whatever is said about it."""
        return [f for f in self._labels(label, label) if f.check == "subject"]

    # subject and object on their own -------------------------------------------------

    def _labels(self, subject: str, obj: str) -> List[Finding]:
        out: List[Finding] = []
        for check, label, name in (("subject", subject, "soggetto"), ("object", obj, "oggetto")):
            tokens = _tokens(_plain(label))
            if not tokens:
                out.append(Finding(check, "missing", INCOMPLETE, f"manca il {name}" if check == "subject"
                                   else "manca l'oggetto"))
                continue
            if len("".join(tokens)) < 2 or not re.search(r"[^\W\d_]{2}", label):
                out.append(Finding(check, "not_a_name", INCOMPLETE, f"«{label}» non nomina nulla"))
            elif re.match(r"(?!(?:se|de|cle|vee)mente)\w{3,}mente\b", _plain(label), re.IGNORECASE):
                out.append(Finding(check, "not_a_name", INCOMPLETE, f"«{label}» comincia con un avverbio"))
            elif is_noise_label(label):
                out.append(Finding(check, "noise", WRONG, f"«{label}» è un residuo di pagina o di codice"))
            if _DEICTIC.search(label):
                out.append(Finding(check, "context_bound", INCOMPLETE,
                                   f"«{label}» rimanda ad altro nella pagina: da solo non dice di che cosa si parla"))
            if tokens[-1] in _NEEDS_MORE:
                out.append(Finding(check, "cut", INCOMPLETE, f"«{label}» si interrompe a metà"))
            if any(a in _words("un uno una il lo la gli le an the") and tokens[i - 1] not in _FUNCTION
                   and not tokens[i - 1].endswith(("are", "ere", "ire", "rre")) and tokens[i - 2] != "to"
                   and not {"che", "which", "that", "who"} & set(tokens[:i])
                   for i, a in enumerate(tokens) if i):
                out.append(Finding(check, "glued", WRONG, f"«{label}» unisce due parti diverse della frase"))
            if any(_is_verb(t) for t in (tokens[:2] if {"che", "cui"} & set(tokens) else tokens)):
                out.append(Finding(check, "verb", WRONG, f"«{label}» contiene il verbo della frase"))
            if re.search(r"\w- \w|^[A-ZÀ-Ü]{3,}(?:\s+[A-ZÀ-Ü]{2,})+\s+[A-ZÀ-Ü]?[a-zà-ü]", label):
                out.append(Finding(check, "glued", INCOMPLETE, f"«{label}» unisce un titolo o una parola spezzata"))
            if _FILE_NAME.search(label):
                out.append(Finding(check, "part_of_an_example", INCOMPLETE, f"«{label}» è il file di un esempio"))
            if re.search(r"\w{2,}(?:ar|er|ir)(?:lo|la|li|le|ne|gli)$", label):
                out.append(Finding(check, "context_bound", INCOMPLETE, f"«{label}» rimanda ad altro nella pagina"))
            if re.search(r"\bboth\b(?!.*\band\b)|\bsia\b(?!.*\b(?:che|sia)\b.*\S)", label):
                out.append(Finding(check, "cut", INCOMPLETE, f"«{label}» si interrompe a metà"))
            if len(tokens) != len(set(tokens)) and len(set(tokens) - _FUNCTION) < len(
                    [t for t in tokens if t not in _FUNCTION]):
                out.append(Finding(check, "repeated", INCOMPLETE, f"«{label}» ripete la stessa parola"))
        if obj:
            if _CONNECTIVE.match(obj):
                out.append(Finding("object", "starts_with_connective", WRONG,
                                   f"«{obj}» comincia da una congiunzione, non da ciò che la frase nomina"))
            if _SECOND_VERB.search(re.split(r"\b(?:che|cui|which|that|who)\b", obj, maxsplit=1)[0]):
                out.append(Finding("object", "second_clause", WRONG, f"«{obj}» contiene un'altra frase"))
            if _OPEN_RELATIVE.search(obj):
                out.append(Finding("object", "cut", INCOMPLETE, f"«{obj}» si interrompe a metà"))
            if _VACUOUS.search(obj) and len([t for t in _tokens(obj) if t not in _FUNCTION]) <= 3:
                out.append(Finding("object", "says_nothing", INCOMPLETE,
                                   f"«{obj}» annuncia qualcosa senza dirlo"))
            if _POINTS_AWAY.search(re.sub(r"^stess[oaie]\b", "", obj)):
                out.append(Finding("object", "context_bound", INCOMPLETE,
                                   f"«{obj}» rimanda ad altro nella pagina"))
        if subject:
            words = _tokens(_plain(subject))
            if _SECOND_VERB.search(subject) or any(_FIRST_PLURAL.match(w) for w in words) or (
                    set(words[1:]) & _words("quando se perché poiché mentre when if because while")):
                out.append(Finding("subject", "clause", WRONG, f"«{subject}» è una frase, non un nome"))
            if _POINTS_AWAY.search(subject) or re.match(r"(?:almost|quasi)\s", subject, re.IGNORECASE):
                out.append(Finding("subject", "context_bound", INCOMPLETE,
                                   f"«{subject}» rimanda ad altro nella pagina"))
            if re.search(r"[“”\"«»]", subject):
                out.append(Finding("subject", "not_a_name", INCOMPLETE,
                                   f"«{subject}» contiene un titolo o una citazione"))
            last = _tokens(subject)[-1:] or [""]
            if " " in subject and (re.search(r"(?:mente|[^n]ly)$", last[0]) and last[0] not in _LY_NOUNS
                                   or re.search(r"\s(?:di\s+solito|spesso|sempre|often|always|also|anche)$", subject)):
                out.append(Finding("subject", "cut", INCOMPLETE, f"«{subject}» finisce con un avverbio"))
            if _NEGATED.search(_plain(subject)):
                out.append(Finding("subject", "negated", WRONG, f"«{subject}» contiene una negazione"))
            if _PAGE_THINGS.search(subject):
                out.append(Finding("subject", "part_of_a_page", INCOMPLETE,
                                   f"«{subject}» indica una parte del libro o dell'esempio, non un concetto"))
            if _NOT_A_SUBJECT.match(subject):
                out.append(Finding("subject", "not_a_subject", WRONG,
                                   f"«{subject}» apre la frase ma non ne è il soggetto"))
        return out

    # the relation against one sentence -----------------------------------------------

    def _sentence(self, subject: str, predicate: str, obj: str,
                  sentence: str) -> Tuple[List[Finding], Optional[Dict[str, str]]]:
        out: List[Finding] = []
        proposal: Optional[Dict[str, str]] = None
        if sentence.rstrip().endswith("?"):
            out.append(Finding("context", "question", WRONG, "la frase è una domanda"))
        if _HEDGED_CLAIM.search(sentence):
            out.append(Finding("context", "hedged", REVIEW, "la frase è un'ipotesi, non un'affermazione"))
        if self._is_exercise is not None and self._is_exercise(sentence):
            out.append(Finding("context", "exercise", WRONG,
                               "la frase è un esercizio del libro e può essere falsa di proposito"))
        subjects, objects = _spans(subject, sentence), _spans(obj, sentence)
        if not subjects:
            out.append(Finding("subject", "not_in_sentence", INCOMPLETE,
                               f"«{subject}» non compare così nella frase"))
        if not objects:
            out.append(Finding("object", "not_in_sentence", INCOMPLETE, f"«{obj}» non compare così nella frase"))
        if not subjects or not objects:
            return out, None
        s, o = min(((a, b) for a in subjects for b in objects if a != b),
                   key=lambda p: (p[1][0] < p[0][1], abs(p[1][0] - p[0][1])), default=(None, None))
        if s is None:
            return out, None
        forward = o[0] >= s[1]
        gap = sentence[s[1]:o[0]] if forward else sentence[o[1]:s[0]]
        out += self._gap(predicate, gap, forward, _english(sentence))
        if forward and not out:
            out += self._shape(predicate, sentence, s, gap, _framed(subject, predicate, obj, sentence))
        after = sentence[o[1]:]
        if after.lstrip().startswith(":") and predicate in ("has", "contains", "is_a", "composed_of"):
            out.append(Finding("object", "announces", INCOMPLETE, "il contenuto è dopo i due punti"))
        if _BARE_SUPERLATIVE.search(obj) and not re.match(r"\s+(?:di|del|della|dei|delle|of|in|al)\b", after):
            out.append(Finding("object", "bare_superlative", INCOMPLETE,
                               f"«{obj}»: la frase non dice rispetto a che cosa"))
        if predicate in ("is_a", "same_as") and _PARTICIPLE_FIRST.match(obj):
            out.append(Finding("object", "not_a_class", WRONG, f"«{obj}» descrive il soggetto, non ne è la classe"))
        cut = self._cut_after(predicate, obj, after, _english(sentence))
        if cut:
            whole = (obj + " " + cut).strip()
            out.append(Finding("object", "cut_in_sentence", INCOMPLETE,
                               f"la frase continua: «{whole}»"))
            proposal = {"subject": subject, "predicate": predicate, "object": whole,
                        "rule": "oggetto completato con le parole che seguono nella frase"}
        for span, label, check in ((s, subject, "subject"), (o, obj, "object")):
            longer = _LONGER_NAME.match(sentence[span[1]:]) if label[:1].isupper() and " " not in label else None
            if longer and not label.isupper():
                out.append(Finding(check, "longer_name", WRONG,
                                   f"la frase parla di «{label}{longer.group(0)}», non di «{label}»"))
        if forward and self._bare_opening(subject, sentence, s):
            out.append(Finding("subject", "not_a_subject", WRONG,
                               f"«{subject}» apre la frase senza articolo e la fonte non lo usa come nome"))
        if forward and self._inside_complement(sentence, s[0], subject):
            out.append(Finding("subject", "inside_complement", WRONG,
                               f"«{subject}» è dentro un complemento: la frase parla d'altro"))
        if predicate == "operates_on" and _EQUATIVE.search(gap):
            out.append(Finding("predicate", "equative", WRONG,
                               "la frase dice che cosa è il soggetto, non su che cosa agisce"))
            proposal = {"subject": subject, "predicate": "is_a", "object": obj,
                        "rule": "«costituisce/rappresenta» dice che cosa è il soggetto"}
        return out, proposal

    @staticmethod
    def _shape(predicate: str, sentence: str, s: Tuple[int, int], gap: str, framed: bool = False) -> List[Finding]:
        """The sentence opens with the subject, then the verb, then the object."""
        out: List[Finding] = []
        opening = re.split(r"[.;:!?•➜●«“\"]\s*|\)\s", sentence[:s[0]])[-1]
        words = _tokens(opening)
        rest = [w for w in words if w not in _OPENING_WORDS and w not in _DETERMINERS_BEFORE]
        adverbial = opening.rstrip().endswith(",") and len(words) <= 6
        # "La scrittura del codice e la preparazione…": the second of two subjects.
        second = bool(set(words[-2:]) & _words("e ed and")) and len([w for w in rest if w not in _FUNCTION]) <= 5
        named = len(rest) <= 3 and (set(rest) & _CLASSIFIER or class_of_phrase(" ".join(rest))[0])
        if rest and not adverbial and not second and not named:
            out.append(Finding("subject", "short_opening" if len(rest) <= 2 and "," not in opening else "mid_sentence", REVIEW,
                               "il soggetto non apre la frase"))
        subject = sentence[s[0]:s[1]]
        if (predicate not in ("is_a", "same_as") and " " not in subject and re.search(
                r"(?:\b(?:il|lo|la|the)\s+|\bl')$", opening, re.IGNORECASE)
                and (subject.lower() in _ROLE_NOUNS or class_of_phrase(subject)[1] == subject.lower())):
            out.append(Finding("subject", "which_one", REVIEW,
                               f"«{subject}» può essere quello dell'esempio, non ogni {subject.lower()}"))
        verb = _STATING.get(predicate)
        if verb is None or framed:
            return out
        gap = re.sub(r"^\s*(?:\([^)]*\)|,[^,]{1,90},)", " ", gap)
        gap = _KIND_OF.sub(" ", gap) if predicate == "is_a" else gap
        found = verb.search(gap) or verb.search(gap.translate(_UNACCENTED))
        if found is None:
            out.append(Finding("predicate", "verb_not_found", WRONG,
                               "la frase non usa un verbo che dica questa relazione"))
            return out
        before = [t for t in _tokens(gap[:found.start()]) if t not in _BEFORE_VERB
                  and not t.endswith(("mente", "ly"))]
        if set(before) & _MODAL:
            out.append(Finding("context", "possibility", REVIEW, "la frase dice che è possibile, non che è così"))
            before = [t for t in before if t not in _MODAL]
        # "Proxies and high anonymity proxies provide": a second subject of the same verb.
        if before and before[0] in _words("e ed o and or") and len(before) <= 5 and not any(
                _is_verb(t) or t in _words("ciò questo questa this that it lo esso") for t in before):
            before = []
        # "è un parser basato su…": said of the class, so true of the subject.
        if before and before[0] in _COPULAS and predicate in _PARTICIPLE_PREDICATES and len(before) <= 6:
            before = []
        if [t for t in before if t not in _COPULAS and t not in _words("ha hanno has have been stato stata stati state")]:
            out.append(Finding("coherence", "verb_of_another", WRONG, "il verbo non è quello del soggetto"))
        after = gap[found.end():]
        between = [t for t in _tokens(after) if t not in _FUNCTION and t not in _BEFORE_OBJECT
                   and not t.endswith(("mente", "ly"))]
        listed = bool(re.search(r",|\b(?:e|ed|o|and|or)\b", after))
        chunks = [_tokens(c) for c in re.split(r",|\b(?:e|ed|o|and|or)\b", after)] if listed else []
        broken_list = any(sum(t not in _FUNCTION for t in c) > 3 or any(_is_verb(t) for t in c)
                          or set(c[1:] if i == 0 else c) & ((_IT_PREPOSITIONS | _EN_PREPOSITIONS) - _words("di del della dei delle of"))
                          for i, c in enumerate(chunks))
        if predicate == "is_a" and set(_tokens(after)) & (
                (_IT_PREPOSITIONS | _EN_PREPOSITIONS) - _words("a dei degli delle of del della")):
            out.append(Finding("coherence", "not_the_class", WRONG,
                               "l'oggetto non è ciò che la frase dice del soggetto"))
        elif listed and (predicate not in _LIST_PREDICATES or broken_list):
            out.append(Finding("coherence", "not_the_object", WRONG, "l'oggetto appartiene a un'altra parte della frase"))
        elif not listed and len(between) > 2:
            out.append(Finding("coherence", "far_apart", REVIEW, "i due termini sono lontani nella frase"))
        if re.search(r"\b(?:un[oa]?\s+(?:dei|degli|delle)|one\s+of)\b", after, re.IGNORECASE):
            out.append(Finding("object", "one_of_many", REVIEW, "la frase dice «uno dei», l'oggetto è al plurale"))
        if predicate == "is_a" and re.search(r"\b(?:è|is)\b", found.group(0), re.IGNORECASE) and not (
                set(_tokens(after)) & (_ARTICLES | _words("un one l another any every"))):
            out.append(Finding("object", "not_a_class", WRONG, "la frase descrive il soggetto, non dice che cosa è"))
        return out

    def _bare_opening(self, subject: str, sentence: str, span: Tuple[int, int]) -> bool:
        """"Pesa solo qualche chilo": a verb opens the sentence, not a noun."""
        if (self._is_name is None or not re.fullmatch(r"[A-ZÀ-Ü]?[a-zà-ü]+[aeiouàèéìòù]", subject)
                or re.search(r"[^\W\d_]", re.split(r"[.;:!?]\s", sentence[:span[0]])[-1]) or _english(sentence)):
            return False
        return self._is_name(subject) is False

    @staticmethod
    def _gap(predicate: str, gap: str, forward: bool, english: bool) -> List[Finding]:
        """The words between the two ends: they must hold one verb, nothing else."""
        out: List[Finding] = []
        gap = _KIND_OF.sub(" ", gap) if predicate == "is_a" else gap
        low = gap.lower()
        tokens = _tokens(low)
        content = [t for t in tokens if t not in _FUNCTION and t not in _COPULAS]
        if _NEGATED.search(gap):
            out.append(Finding("context", "negated", WRONG, "la frase nega la relazione"))
        if _JUDGEMENT.search(gap):
            out.append(Finding("object", "judgement_lost", WRONG,
                               "manca un giudizio che cambia il significato: "
                               f"«{_JUDGEMENT.search(gap).group(0)}»"))
        if re.search(r"[.;:!?]\s|\s[–—]\s", gap):
            out.append(Finding("coherence", "two_sentences", WRONG, "i due termini stanno in frasi diverse"))
        elif re.search(r"\b(?:che|which|that|who|mentre|while|whereas|affinché|so that)\b",
                       _SAME_THING_THAT.sub(" ", low)):
            out.append(Finding("coherence", "other_clause", WRONG,
                               "tra i due termini c'è un'altra proposizione"))
        if forward and re.match(r"\s+(?:to\s+[a-z]{3,}|per\s+\w+(?:are|ere|ire|rre)\b)", low):
            out.append(Finding("subject", "clause", WRONG, "il soggetto contiene già la frase principale"))
        if forward and predicate in _DIRECT_OBJECT and tokens:
            before_object = tokens[-2] if tokens[-1] in _ARTICLES and len(tokens) > 1 else tokens[-1]
            if before_object in (_IT_PREPOSITIONS | _EN_PREPOSITIONS) - {"di", "of", "del", "dei"} and (
                    len(tokens) > 1 and not (before_object == "a" and english) and not _LEADS_TO.search(low)):
                out.append(Finding("coherence", "not_the_object", WRONG,
                                   f"«{before_object}» introduce un complemento, non ciò che il verbo regge"))
        if predicate == "uses" and _PASSIVE_PURPOSE.search(gap):
            out.append(Finding("direction", "reversed", WRONG,
                               "la frase dice a che cosa serve il soggetto, non che cosa usa"))
        if predicate in ("is_a", "same_as") and forward and len(content) > 2:
            out.append(Finding("coherence", "not_the_class", WRONG,
                               "l'oggetto non è ciò che la frase dice del soggetto"))
        return out

    @staticmethod
    def _cut_after(predicate: str, obj: str, after: str, english: bool) -> str:
        """The words that finish the object, when the sentence goes on."""
        if after.startswith("-"):
            return "-"
        if not after[:1].isspace():
            return ""
        broad = predicate in ("is_a", "same_as")  # "un processo [di sistema]": a wider class is still true
        wider_place = predicate in ("part_of", "located_in") and obj[:1].isupper()  # "Italia [centrale]"
        if (_BETWEEN_NEXT.match(after) and not broad and (_OF_TWO.search(obj) or re.match(r"\s+[a-z]+\s+loro\b", after))) or (
                predicate in _CONTROL and _INFINITIVE_NEXT.match(after)):
            return re.split(r"[.;:,!?()]", after, maxsplit=1)[0].strip()[:80]
        nxt = re.match(r"\s+([^\W\d_][\w'-]*)(?=[\s.,;:!?)]|$)", after)
        if not nxt:
            return ""
        word = nxt.group(1).lower()
        last = (_tokens(obj) or [""])[-1]
        rest_of_clause = re.split(r"[.;:,!?()]", after, maxsplit=1)[0].strip()[:80]
        if ((_PARTICIPLE_LAST.match(last) and word.rstrip("'") in _COMPLEMENT_NEXT)
                or (set(_tokens(obj)[-2:]) & _NEEDS_COMPLEMENT and word in _words("to di per of for"))
                or (not english and not broad and not wider_place and _ADJECTIVE.search(word) and word not in _PHRASE_END)
                or (_COLLECTIVE.match(obj) and word in _words("e ed and"))
                or (broad and english and len(_tokens(obj)) == 1 and word in _words("and or"))):
            return rest_of_clause
        if english:
            # "for element | placement": an English noun phrase ends with its noun.
            if (word in _PHRASE_END or word.endswith(("ly", "ing", "ed")) or word in _COPULAS
                    or obj[-1:].isdigit() or obj.isupper()):
                return ""
            return nxt.group(1)
        # "meccanismi per mantenere costante | la temperatura"
        if re.search(r"\bper\s+\w+(?:are|ere|ire|arre|orre|urre)\b", obj.lower()) and word in _IT_ARTICLES:
            return re.split(r"[.;:,!?()]", after, maxsplit=1)[0].strip()[:80]
        empty_head = last in _words("insieme tipo parte serie gruppo sorta forma specie genere quantità")
        if (word in _words("di del dello della dei degli delle") and last not in _PHRASE_END
                and (empty_head or not broad)):
            # A genitive belongs to the noun before it.
            tail = re.match(r"\s+(?:di|dell'|del|dello|della|dei|degli|delle)\s*"
                            r"(?:(?:un|uno|una)\s+)?[^\W\d_][\w'-]*", after)
            return tail.group(0).strip() if tail else ""
        return ""

    @staticmethod
    def _inside_complement(sentence: str, start: int, subject: str) -> bool:
        head = re.split(r"[.;:!?]\s", sentence[:start])[-1].rstrip()
        words = _tokens(head)
        if not words or (len(words) == 1 and words[0] in _ARTICLES):
            return False
        last = words[-1]
        if last in _ARTICLES and len(words) > 1:
            last = words[-2]
        prepositions = _EN_PREPOSITIONS if _english(sentence) else _IT_PREPOSITIONS
        if last not in prepositions and len(words) > 1 and words[-2] in prepositions:
            # "nell'odierna Internet": only an adjective in between.
            if last.isdigit() or last in _ADVERBIAL or re.search(rf"\b{re.escape(last)}\s*,?$", head) and (
                    head.endswith(",") or re.search(r"\b[A-ZÀ-Ü]\w*$", head)):
                return False
            last = words[-2]
        if last not in prepositions:
            return False
        # "Il sistema operativo di X": a name after its own class.
        return not (subject[:1].isupper() and len(words) <= 5 and set(words) & _CLASSIFIER)
