"""What kind of thing a node is, and which relations its kind allows.

Every node of the graph used to be a plain ``concept``. The type is now read,
in order, from what the sources state: a checked "X is a Y", then a class noun
placed next to the name ("il linguaggio Python", "database come Access"), then
the head of the label itself. When none of these applies the type is ``OTHER``
and marked as not known: a guess is never presented as a fact.

Types are derived on demand and stored nowhere, so nothing has to be migrated
and a new sentence can change them.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core.knowledge_extraction import _KNOWN_BRANDS, _KNOWN_PLACES

TAXONOMY_VERSION = "taxonomy/1"

#: type -> (wider type, Italian name). Extend with ``register_type``.
NODE_TYPES: Dict[str, Tuple[Optional[str], str]] = {
    "PERSON": (None, "persona"),
    "ORGANIZATION": (None, "organizzazione"),
    "PLACE": (None, "luogo"),
    "TECHNOLOGY": (None, "tecnologia"),
    "SOFTWARE": ("TECHNOLOGY", "software"),
    "HARDWARE": ("TECHNOLOGY", "hardware"),
    "PROGRAMMING_LANGUAGE": ("TECHNOLOGY", "linguaggio di programmazione"),
    "FRAMEWORK": ("SOFTWARE", "framework o libreria"),
    "SKILL": (None, "competenza"),
    "KNOWLEDGE": (None, "disciplina o conoscenza"),
    "THEORY": ("KNOWLEDGE", "teoria"),
    "MODEL": ("KNOWLEDGE", "modello"),
    "EDUCATIONAL_CONCEPT": ("KNOWLEDGE", "concetto didattico"),
    "DOCUMENT": (None, "documento"),
    "DATASET": (None, "insieme di dati"),
    "EVENT": (None, "evento"),
    "PROCESS": (None, "processo"),
    "METHOD": ("PROCESS", "metodo"),
    "LIVING_THING": (None, "essere vivente"),
    "OTHER": (None, "altro"),
}

#: How sure a type is. Only the first two may contradict a relation.
STATED, NAMED, PROVISIONAL, UNKNOWN = "stated", "named", "provisional", "unknown"
CERTAIN = frozenset((STATED, NAMED))


def register_type(name: str, parent: Optional[str], label: str) -> None:
    """Add a type; its wider type must exist."""
    if parent is not None and parent not in NODE_TYPES:
        raise ValueError(f"unknown wider type: {parent}")
    NODE_TYPES[name] = (parent, label)


def ancestors(node_type: str) -> List[str]:
    """The type and every wider one."""
    out: List[str] = []
    current: Optional[str] = node_type
    while current and current not in out:
        out.append(current)
        current = NODE_TYPES.get(current, (None, ""))[0]
    return out


def is_kind_of(node_type: str, wider: str) -> bool:
    return wider in ancestors(node_type)


@dataclass(frozen=True)
class NodeClass:
    type: str = "OTHER"
    certainty: str = UNKNOWN
    subcategory: str = ""
    """The class as the source words it: "linguaggio di programmazione"."""
    rule: str = "no class stated by any source"
    evidence: str = ""

    @property
    def category(self) -> str:
        return ancestors(self.type)[-1]

    def to_dict(self) -> Dict[str, Any]:
        return {"type": self.type, "type_label": NODE_TYPES[self.type][1], "category": self.category,
                "subcategory": self.subcategory, "certainty": self.certainty, "rule": self.rule,
                "evidence": self.evidence, "taxonomy_version": TAXONOMY_VERSION}


# ── class nouns ──────────────────────────────────────────────────────────────

def _nouns(text: str) -> Tuple[str, ...]:
    return tuple(w.replace("_", " ") for w in text.split())


#: Nouns that name a class, longest first when read. General words only: no
#: product, company or person appears here.
_CLASS_NOUNS: Dict[str, Tuple[str, ...]] = {
    "PROGRAMMING_LANGUAGE": _nouns(
        "linguaggio_di_programmazione linguaggi_di_programmazione linguaggio_di_scripting linguaggio_di_markup "
        "linguaggio_di_marcatura linguaggio_macchina programming_language programming_languages "
        "scripting_language markup_language query_language linguaggio linguaggi language languages"),
    "FRAMEWORK": _nouns("framework frameworks libreria librerie library libraries toolkit sdk"),
    "SOFTWARE": _nouns(
        "software programma_per_computer programma programmi program programs applicazione applicazioni "
        "applicativo applicativi application applications app sistema_operativo sistemi_operativi "
        "operating_system operating_systems foglio_elettronico fogli_elettronici foglio_di_calcolo "
        "fogli_di_calcolo spreadsheet spreadsheets database basi_di_dati base_di_dati dbms word_processor "
        "elaboratore_di_testi editor browser compilatore compilatori interprete interpreti compiler "
        "interpreter ambiente_di_sviluppo ambiente_di_programmazione motore_di_ricerca search_engine "
        "piattaforma piattaforme platform platforms suite server_web web_server gestore_di_pacchetti "
        "package_manager package_managers comando comandi command commands plugin estensione distribuzione "
        "distribuzioni distribution distributions firewall antivirus tool tools utility utilities "
        "social_network sito siti website websites shell kernel driver servlet daemon"),
    "HARDWARE": _nouns(
        "hardware dispositivo dispositivi device devices scheda schede board boards sensore sensori sensor "
        "sensors processore processori microprocessore microprocessori processor processors cpu gpu chip chips "
        "microcontrollore microcontrollori microcontroller circuito circuiti circuit computer calcolatore "
        "calcolatori elaboratore elaboratori stampante stampanti printer router switch modem monitor schermo "
        "tastiera mouse memoria_ram disco dischi disk disks unità_a_disco robot motore_elettrico servomotore "
        "attuatore attuatori batteria batterie cavo cavi antenna antenne smartphone tablet notebook "
        "componente_elettronico componenti_elettronici led display periferica periferiche peripheral"),
    "TECHNOLOGY": _nouns(
        "tecnologia tecnologie technology technologies protocollo protocolli protocol protocols standard "
        "standards formato formati format formats architettura architetture architecture rete reti network "
        "networks algoritmo algoritmi algorithm algorithms interfaccia interfacce interface interfaces api "
        "tag etichetta_html servizio_web web_service crittografia cryptography"),
    "PERSON": _nouns(
        "persona persone person people scrittore scrittrice writer author autore autrice scienziato scienziata "
        "scientist matematico matematica_e_filosofa mathematician informatico programmatore programmatrice "
        "programmer sviluppatore sviluppatrice developer inventore inventrice inventor filosofo filosofa "
        "philosopher poeta poetessa poet pittore pittrice painter scultore scultrice musicista compositore "
        "re regina imperatore king queen emperor presidente ministro linguista linguist ingegnere engineer "
        "fisico physicist giornalista journalist professore professoressa professor insegnante teacher"),
    "ORGANIZATION": _nouns(
        "azienda aziende company companies società corporation organizzazione organizzazioni organization "
        "organizations istituto istituti institute università university universities fondazione foundation "
        "associazione associazioni association agenzia agenzie agency consorzio consortium ente enti "
        "multinazionale impresa imprese startup ministero ministry banca bank partito"),
    "PLACE": _nouns(
        "luogo luoghi place places città city cities capitale capitali capital paese paesi country countries "
        "nazione nazioni nation regione regioni region provincia comune stato stati_europei continente "
        "continenti continent isola isole island islands fiume fiumi river rivers lago laghi lake lakes mare "
        "mari sea oceano ocean monte monti montagna montagne mountain mountains vulcano vulcani volcano "
        "catena_montuosa collina colline pianura pianure valle valli deserto deserti foresta penisola golfo "
        "porto aeroporto museo musei museum monumento edificio"),
    "EVENT": _nouns(
        "evento eventi event events guerra guerre war wars battaglia battaglie battle festa feste festival "
        "conferenza conference competizione competition gara gare rivoluzione revolution olimpiadi congresso"),
    "DOCUMENT": _nouns(
        "documento documenti document documents libro libri book books romanzo romanzi novel manuale manuali "
        "manual articolo articoli article articles legge leggi law licenza licenze license licenses licence "
        "contratto contratti contract certificato certificati certificate certificates file files rapporto "
        "report poesia poema racconto dizionario dictionary decreto regolamento regulation"),
    "DATASET": _nouns("dataset datasets insieme_di_dati raccolta_di_dati data_set corpus tabella table tables"),
    "THEORY": _nouns("teoria teorie theory theories teorema teoremi theorem principio principi principle ipotesi "
                     "hypothesis legge_fisica"),
    "MODEL": _nouns("modello modelli model models schema schemi paradigma paradigmi paradigm"),
    "SKILL": _nouns("competenza competenze skill skills abilità ability capacità capability"),
    "EDUCATIONAL_CONCEPT": _nouns(
        "figura_geometrica poligono poligoni polygon quadrilatero numero numeri number operazione_aritmetica "
        "equazione equazioni equation frazione frazioni unità_di_misura unit_of_measurement parte_del_discorso "
        "verbo aggettivo sostantivo avverbio tempo_verbale figura_retorica concetto concetti concept linea "
        "segmento angolo triangolo rettangolo quadrato"),
    "KNOWLEDGE": _nouns(
        "disciplina discipline_scientifiche scienza scienze science sciences materia branca field_of_study "
        "matematica fisica_teorica chimica biologia linguistica"),
    "METHOD": _nouns(
        "metodo metodi method methods tecnica tecniche technique techniques metodologia metodologie "
        "methodology procedura procedure procedures strategia strategie strategy approccio approach"),
    "PROCESS": _nouns(
        "processo processi process processes operazione operazioni operation operations fase fasi phase "
        "attività activity attacco attacchi attack attacks trasformazione meccanismo mechanism"),
    "LIVING_THING": _nouns(
        "animale animali animal animals pianta piante plant plants mammifero mammiferi mammal uccello uccelli "
        "bird pesce pesci fish insetto insetti insect insects rettile rettili anfibio anfibi albero alberi tree "
        "fiore fiori flower fungo funghi batterio batteri virus_biologico specie species"),
}
_TYPE_OF_NOUN: Dict[str, str] = {n: t for t, nouns in _CLASS_NOUNS.items() for n in nouns}
#: Nouns that tell the kind of a label but are too broad to be read as the class
#: of something else: only a provisional type comes from them.
_HEAD_NOUNS: Dict[str, str] = {n: t for t, nouns in {
    "TECHNOLOGY": _nouns(
        "server servers client clients host hosts socket sockets pacchetto pacchetti packet packets datagramma "
        "datagrammi datagram frame frames filesystem file_system macchina_virtuale virtual_machine container "
        "containers firmware password autenticazione authentication connessione connessioni connection connections "
        "canale canali channel link indirizzo_ip indirizzi_ip ip_address ip_addresses indirizzo_mac mac_address "
        "segnale segnali signal signals pixel byte bytes bit bits cache buffer thread threads cloud backup"),
    "SOFTWARE": _nouns("script scripts modulo_software chatbot chatbots repository repositories malware virus worm "
                       "spyware ransomware desktop_environment word_processors app_mobile videogioco videogiochi"),
    "HARDWARE": _nouns("chassis telecamera telecamere fotocamera camera cameras telaio ruota ruote motore motori motor "
                       "motors encoder potenziometro resistenza resistore condensatore transistor diodo telefono"),
    "EDUCATIONAL_CONCEPT": _nouns(
        "funzione funzioni function functions variabile variabili variable variables stringa stringhe string strings "
        "array arrays valore valori value values espressione espressioni expression expressions istruzione istruzioni "
        "instruction instructions parametro parametri parameter parameters argomento argomenti argument arguments "
        "attributo attributi attribute attributes proprietà property properties ciclo cicli loop loops operatore "
        "operatori operator operators sequenza sequenze sequence sequences lista liste list lists dizionari tupla "
        "tuple tuples cella celle cell cells formula formule velocità lunghezza peso area perimetro volume massa "
        "indirizzo indirizzi address addresses chiave chiavi key keys grafo grafi graph graphs nodo nodi"),
    "PERSON": _nouns("utente utenti user users cliente clienti customer customers studente studenti student students "
                     "amministratore administrator administrators hacker hackers mittente destinatario storico "
                     "archeologo paleontologo"),
    "ORGANIZATION": _nouns("squadra team gruppo_di_lavoro comunità community communities provider providers"),
    "PROCESS": _nouns("comunicazione elaborazione trasmissione installazione installation configurazione "
                      "configuration esecuzione execution compilazione conversione aggiornamento update updates "
                      "routing instradamento multiplexing cifratura encryption decifratura"),
    "DOCUMENT": _nouns("messaggio messaggi message messages email e-mail testo testi lettera lettere pagina pagine "
                       "page pages documentazione documentation iscrizione iscrizioni"),
    "SKILL": _nouns("responsabilità esperienza experience"),
    "LIVING_THING": _nouns("uomo uomini mollusco molluschi crostacei crostaceo aracnidi vertebrati invertebrati "
                           "mammiferi primati cellula cellule"),
}.items() for n in nouns}
_MAX_NOUN_WORDS = max(len(n.split()) for n in _TYPE_OF_NOUN)
_WORD = re.compile(r"[^\W\d_][\w-]*")
_LEAD = frozenset("il lo la i gli le l un uno una the a an ogni each every primo prima principale nuovo nuova "
                  "grande piccolo piccola buon semplice potente popular simple small large new most more very "
                  "famoso famosa noto nota celebre particolare tipo di kind of type specie".split())
_BREAK = frozenset("di del dello della dei degli delle dell per con che da in su of for with that which to by "
                   "from on at used based".split())


def class_of_phrase(phrase: str) -> Tuple[str, str]:
    """(type, class noun) of a noun phrase, read from its head; ("", "") if unknown.

    The head opens an Italian phrase ("linguaggio di programmazione") and ends
    an English one before its complement ("general-purpose programming language
    for…").
    """
    words = [w.lower() for w in _WORD.findall(str(phrase or "").replace("’", " ").replace("'", " "))]
    while words and words[0] in _LEAD:
        words.pop(0)
    for size in range(min(_MAX_NOUN_WORDS, len(words)), 0, -1):
        noun = " ".join(words[:size])
        if noun in _TYPE_OF_NOUN:
            return _TYPE_OF_NOUN[noun], noun
    head: List[str] = []
    for word in words:
        if word in _BREAK:
            break
        head.append(word)
    for size in range(min(_MAX_NOUN_WORDS, len(head)), 0, -1):
        noun = " ".join(head[-size:])
        if noun in _TYPE_OF_NOUN:
            return _TYPE_OF_NOUN[noun], noun
    if len(head) > 1 and head[1] in _TYPE_OF_NOUN:  # "potente linguaggio …", "small computer …"
        return _TYPE_OF_NOUN[head[1]], head[1]
    return "", ""


def _head_type(label: str) -> Tuple[str, str]:
    """The kind told by the noun that opens an Italian label or ends an English one."""
    words = [w.lower() for w in _WORD.findall(label.replace("’", " ").replace("'", " "))]
    while words and words[0] in _LEAD:
        words.pop(0)
    head = words[:next((i for i, w in enumerate(words) if w in _BREAK), len(words))]
    for noun in (" ".join(words[:2]), " ".join(head[-2:]), words[0] if words else "", head[-1] if head else ""):
        if noun in _HEAD_NOUNS:
            return _HEAD_NOUNS[noun], noun
    return "", ""


def _either(nouns: Iterable[str]) -> str:
    return "|".join(sorted((re.escape(n) for n in nouns), key=len, reverse=True))


_NAME = r"[A-ZÀ-Ü][\w.+#-]*(?:\s+[A-ZÀ-Ü0-9][\w.+#-]*){0,2}"
_NOUN_ALTERNATION = _either(n for n in _TYPE_OF_NOUN if len(n) > 2)
#: Nouns that say what the name beside them is: "il linguaggio Python". Not every
#: noun does: "l'interprete Python" is the interpreter of Python, not Python.
_NAMING_IT = _nouns(
    "linguaggio linguaggio_di_programmazione protocollo protocolli sistema_operativo software programma "
    "browser database dbms foglio_elettronico fogli_elettronici framework libreria piattaforma "
    "social_network motore_di_ricerca scheda azienda società multinazionale fondazione città fiume lago isola "
    "monte regione standard algoritmo rete")
_NAMING_EN = _nouns("programming_language language protocol operating_system software framework library "
                    "company foundation browser database platform city river standard algorithm")
#: "il linguaggio Python"; "the Python language"; "database come Access o MySQL".
_BEFORE_NAME = re.compile(
    rf"\b(?:[Ii]l|[Ll]o|[Ll]a|[Ii]|[Gg]li|[Ll]e|[Uu]n|[Uu]na|[Dd]el|[Dd]ella|[Dd]ei|[Aa]l|[Aa]lla|[Nn]el|[Nn]ella|[Cc]on|"
    rf"[Dd]al|[Dd]alla|[Dd]i|[Ee]|l'|L'|un'|dell'|all'|nell')\s*(?P<noun>{_either(_NAMING_IT)})\s+(?P<name>{_NAME})")
_AFTER_NAME = re.compile(rf"\b[Tt]he\s+(?P<name>{_NAME})\s+(?P<noun>{_either(_NAMING_EN)})\b(?!\s+[a-z]+s?\s+(?:is|are)\b)")
_SUCH_AS = re.compile(
    rf"(?<![\w-])(?P<noun>{_NOUN_ALTERNATION})(?:\s+[a-zà-ü-]+){{0,2}},?\s+(?:come|quali|such\s+as|like)\s+"
    rf"(?P<names>{_NAME}(?:\s*,\s*{_NAME})*(?:\s*,?\s*(?:e|ed|o|and|or)\s+{_NAME})?)")


def types_in_text(texts: Iterable[str]) -> Dict[str, Dict[str, Tuple[int, str]]]:
    """name -> {class noun: (times, one example)} as the sources word it."""
    found: Dict[str, Dict[str, List[Any]]] = {}

    def add(name: str, noun: str, text: str, start: int, end: int) -> None:
        key = " ".join(name.split()).strip(".").lower()
        entry = found.setdefault(key, {}).setdefault(noun.lower(), [0, ""])
        entry[0] += 1
        if not entry[1]:
            entry[1] = " ".join(text[max(0, start - 40):end + 40].split())

    for text in texts:
        text = text.replace("’", "'")
        for pattern in (_BEFORE_NAME, _AFTER_NAME):
            for m in pattern.finditer(text):
                add(m.group("name"), m.group("noun"), text, *m.span())
        for m in _SUCH_AS.finditer(text):
            for name in re.split(r"\s*,\s*|\s+(?:e|ed|o|and|or)\s+", m.group("names")):
                if name[:1].isupper():
                    add(name, m.group("noun"), text, *m.span())
    return {k: {n: (c, e) for n, (c, e) in v.items()} for k, v in found.items()}


#: Names the extractor already knows; nothing is added here.
_KNOWN: Dict[str, str] = {**{n: "PLACE" for n in _KNOWN_PLACES}, **{n: "ORGANIZATION" for n in _KNOWN_BRANDS}}


def classify(label: str, stated: Sequence[Tuple[str, str]] = (),
             named: Optional[Mapping[str, Dict[str, Tuple[int, str]]]] = None,
             is_name: Any = None) -> NodeClass:
    """The type of ``label``.

    ``stated``: (class phrase, evidence sentence) of the relations "X is a Y"
    that passed every check. ``named``: the result of ``types_in_text``.
    ``is_name`` says whether the sources write the word as a name: "scheda
    Inizio" is a tab of a window, not something called Inizio.
    """
    votes: Counter = Counter()
    first: Dict[str, Tuple[str, str]] = {}
    for phrase, evidence in stated:
        node_type, _ = class_of_phrase(phrase)
        if node_type:
            votes[node_type] += 1
            first.setdefault(node_type, (phrase, evidence))
    if votes:
        node_type, _ = min(votes.items(), key=lambda kv: (-kv[1], kv[0]))
        phrase, evidence = first[node_type]
        # "English is a language": which kind of language, the sentence does not say.
        sure = class_of_phrase(phrase)[1] not in ("language", "languages", "linguaggio", "linguaggi")
        return NodeClass(node_type, STATED if sure else PROVISIONAL, phrase,
                         "stated by a checked relation «è un»", evidence)
    low = " ".join(label.split()).lower()
    if (named and label[:1].isupper() and low not in _TYPE_OF_NOUN
            and (is_name is None or " " in low or is_name(label) is not False)):
        nouns = named.get(low) or {}
        for noun, (times, _) in nouns.items():
            votes[_TYPE_OF_NOUN[noun]] += times
        if votes:
            node_type, times = min(votes.items(), key=lambda kv: (-kv[1], kv[0]))
            # One clear majority; a single mention or two that disagree prove nothing.
            if times >= 2 and times * 2 > sum(votes.values()):
                noun = min((n for n in nouns if _TYPE_OF_NOUN[n] == node_type), key=lambda n: (-nouns[n][0], n))
                return NodeClass(node_type, NAMED, noun, "class noun next to the name in the sources",
                                 nouns[noun][1])
    known = _KNOWN.get(low)
    if known and label[:1].isupper():
        return NodeClass(known, NAMED, "", "name known to the extractor")
    node_type, noun = class_of_phrase(label)
    if not node_type:
        node_type, noun = _head_type(label)
    if node_type:
        return NodeClass(node_type, PROVISIONAL, noun, "head noun of the label")
    return NodeClass()


# ── which relations a type allows ────────────────────────────────────────────

_NOT_A_PLACE = frozenset("PERSON SOFTWARE PROGRAMMING_LANGUAGE HARDWARE SKILL THEORY METHOD".split())
#: predicate -> (types the subject cannot be, types the object cannot be)
FORBIDDEN: Dict[str, Tuple[frozenset, frozenset]] = {
    "written_in": (frozenset(("PERSON", "PLACE")), frozenset(
        "PERSON PLACE ORGANIZATION HARDWARE SOFTWARE EVENT".split())),
    "implemented_in": (frozenset(("PERSON", "PLACE")), frozenset(("PERSON", "PLACE", "EVENT"))),
    "created": (frozenset("PLACE EVENT DOCUMENT PROGRAMMING_LANGUAGE".split()), frozenset()),
    "located_in": (frozenset(("SKILL", "THEORY")), _NOT_A_PLACE),
    "born_in": (frozenset(("PLACE", "SOFTWARE", "HARDWARE")), _NOT_A_PLACE),
    "died_in": (frozenset(("PLACE", "SOFTWARE", "HARDWARE")), _NOT_A_PLACE),
    "held_in": (frozenset(("PERSON", "PLACE")), _NOT_A_PLACE),
    "crosses": (frozenset(("SOFTWARE", "THEORY")), _NOT_A_PLACE),
    "flows_into": (frozenset(("PERSON", "SOFTWARE")), _NOT_A_PLACE),
    "capital_of": (_NOT_A_PLACE, _NOT_A_PLACE),
    "works_at": (frozenset(("PLACE", "SOFTWARE")), frozenset(("PERSON", "PROGRAMMING_LANGUAGE"))),
    "participates_in": (frozenset(("PLACE",)), frozenset(("DOCUMENT", "HARDWARE", "PERSON"))),
}
#: Nothing is an instance of two of these at once.
_DISJOINT = ("PERSON", "PLACE", "ORGANIZATION", "EVENT", "LIVING_THING", "TECHNOLOGY", "DOCUMENT")


def disjoint(a: str, b: str) -> bool:
    wide = [next((t for t in _DISJOINT if is_kind_of(x, t)), None) for x in (a, b)]
    return None not in wide and wide[0] != wide[1]


def incompatible(predicate: str, subject: NodeClass, obj: NodeClass) -> str:
    """Why the two types cannot hold this relation, or "" (also when unsure)."""
    wrong_subject, wrong_object = FORBIDDEN.get(predicate, (frozenset(), frozenset()))
    for node, wrong, role in ((subject, wrong_subject, "soggetto"), (obj, wrong_object, "oggetto")):
        if node.certainty in CERTAIN and node.type in wrong:
            return f"il {role} è di tipo «{NODE_TYPES[node.type][1]}», che questa relazione non ammette" \
                if role == "soggetto" else \
                f"l'{role} è di tipo «{NODE_TYPES[node.type][1]}», che questa relazione non ammette"
    return ""


def share_only_a_word(a: str, b: str) -> bool:
    """True when two different names have a word in common and nothing more.

    "Access" and "access control" belong to different fields: the same word is
    no reason to connect them.
    """
    left, right = ({w.lower() for w in _WORD.findall(x) if len(w) > 3} for x in (a, b))
    return bool(left & right) and left != right


# ── the vocabulary of relations ──────────────────────────────────────────────

#: graph predicate -> (canonical name, True when subject and object swap).
CANONICAL: Dict[str, Tuple[str, bool]] = {
    "is_a": ("IS_A", False), "specializes": ("IS_A", False), "subset_of": ("IS_A", False),
    "superset_of": ("IS_A", True), "same_as": ("SAME_AS", False), "part_of": ("PART_OF", False),
    "contains": ("PART_OF", True), "composed_of": ("PART_OF", True), "uses": ("USES", False),
    "used_by": ("USES", True), "used_for": ("USED_FOR", False), "depends_on": ("REQUIRES", False),
    "requires": ("REQUIRES", False), "based_on": ("DERIVED_FROM", False), "basis_for": ("DERIVED_FROM", True),
    "derived_from": ("DERIVED_FROM", False), "derives": ("DERIVED_FROM", True),
    "written_in": ("IMPLEMENTED_IN", False), "written_with": ("IMPLEMENTED_IN", False),
    "implemented_in": ("IMPLEMENTED_IN", False), "implemented_with": ("IMPLEMENTED_IN", False),
    "created": ("DEVELOPED_BY", True), "produced_by": ("PRODUCES", True), "produces": ("PRODUCES", False),
    "located_in": ("LOCATED_IN", False), "held_in": ("LOCATED_IN", False), "capital_of": ("CAPITAL_OF", False),
    "works_at": ("BELONGS_TO", False), "participates_in": ("PARTICIPATES_IN", False),
    "supports": ("SUPPORTS", False), "supported_by": ("SUPPORTS", True), "enables": ("ENABLES", False),
    "enabled_by": ("ENABLES", True), "causes": ("CAUSES", False), "caused_by": ("CAUSES", True),
    "affects": ("AFFECTS", False), "improves": ("IMPROVES", False), "improved_by": ("IMPROVES", True),
    "protects": ("PROTECTS", False), "controls": ("CONTROLS", False), "reads": ("READS", False),
    "writes": ("WRITES", False), "has": ("HAS_PROPERTY", False), "has_property": ("HAS_PROPERTY", False),
    "disjoint_with": ("DISJOINT_WITH", False), "opposes": ("OPPOSES", False),
    "contradicts": ("CONTRADICTS", False), "precedes": ("PRECEDES", False), "follows": ("PRECEDES", True),
    "hosts": ("LOCATED_IN", True), "crosses": ("CROSSES", False), "flows_into": ("FLOWS_INTO", False),
    "orbits": ("ORBITS", False), "pumps": ("PUMPS", False), "evidence_for": ("EVIDENCE_FOR", False),
    "evidence_against": ("EVIDENCE_AGAINST", False), "manages": ("MANAGES", False),
    "implements": ("IMPLEMENTS", False), "runs_on": ("RUNS_ON", False), "connects_to": ("CONNECTS_TO", False),
    "prevents": ("PREVENTS", False), "analyzes": ("ANALYZES", False), "near": ("NEAR", False), "born_in": ("BORN_IN", False), "died_in": ("DIED_IN", False),
    "used_to_program": ("USED_TO_PROGRAM", False), "developed_for": ("DEVELOPED_FOR", False), "has_execution_model": ("HAS_EXECUTION_MODEL", False),
    # The three below state that something links the two, not what.
    "associated_with": ("RELATED_TO", False), "related": ("RELATED_TO", False),
    "co_occurring": ("RELATED_TO", False), "operates_on": ("ACTS_ON", False),
}
GENERIC_PREDICATES = frozenset(("RELATED_TO", "ACTS_ON"))
#: Objects that turn "is a" into a more precise relation, for teaching and technology.
_REFINED: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(r"\b(?:categoria|category|famiglia|family)\b", re.IGNORECASE), "BELONGS_TO_CATEGORY"),
    (re.compile(r"^(?:prerequisit[oi]|prerequisites?)\b", re.IGNORECASE), "PREREQUISITE_OF"),
)


def register_predicate(graph_name: str, canonical: str, swapped: bool = False) -> None:
    CANONICAL[graph_name] = (canonical, swapped)


def canonical_relation(subject: str, predicate: str, obj: str,
                       subject_type: Optional[NodeClass] = None) -> Dict[str, Any]:
    """The relation in the controlled vocabulary, with its direction."""
    name, swapped = CANONICAL.get(str(predicate or "").lower(), ("", False))
    if name == "IS_A" and not swapped:
        for pattern, refined in _REFINED:
            if pattern.search(obj):
                name = refined
                break
        else:
            # A name is one member of a class; a common noun is a narrower class.
            if subject[:1].isupper() and " " not in subject.strip() and predicate == "is_a":
                name = "INSTANCE_OF"
    if name == "USES" and not swapped and obj:
        kind = class_of_phrase(obj)
        if subject_type is not None and is_kind_of(subject_type.type, "SOFTWARE") and kind[1] in (
                "sistema operativo", "operating system"):
            name = "RUNS_ON"
    left, right = (obj, subject) if swapped else (subject, obj)
    return {"subject": left, "predicate": name, "object": right,
            "generic": name in GENERIC_PREDICATES, "known": bool(name)}
