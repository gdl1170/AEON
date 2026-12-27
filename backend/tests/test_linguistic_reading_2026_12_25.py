"""ALIE reads a sentence: grammar, basic forms, who does what to whom, and how it is said."""
import threading

import pytest

from core.linguistic.contracts import ASSERTED
from core.linguistic.engine import ALIE


@pytest.fixture(scope="module")
def alie():
    return ALIE()


def said(alie, text, **more):
    """(subject, predicate, object, status) of every relation."""
    return [(r.subject, r.predicate, r.object, r.status) for r in alie.process(text, **more).relations]


def facts(alie, text):
    """What may go on as knowledge."""
    a = alie.process(text)
    return [(v["subject"], v["predicate"], v["object"]) for v in a.for_validation if v["decision"] == "READY"]


# ── the same fact in different words ──────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Microsoft ha sviluppato Excel.", "Excel è stato sviluppato da Microsoft.", "Excel, sviluppato da Microsoft, è un programma.",
    "Microsoft è l'azienda che ha sviluppato Excel.", "Excel was developed by Microsoft.", "Microsoft developed Excel.",
])
def test_active_and_passive_give_one_relation(alie, text):
    assert ("Excel", "DEVELOPED_BY", "Microsoft") in facts(alie, text)


@pytest.mark.parametrize("text,status", [
    ("Windows supporta questo software.", "FACT"), ("Windows non supporta questo software.", "NEGATED"),
    ("Windows potrebbe supportare questo software.", "POSSIBILITY"), ("Windows supportava questo software.", "PAST"),
    ("Si ipotizza che Windows supporti questo software.", "HYPOTHESIS"), ("Windows deve supportare questo software.", "OBLIGATION"),
    ("Windows vuole supportare questo software.", "INTENTION"), ("Windows supporta questo software?", "QUESTION"),
    ("Windows does not support this software.", "NEGATED"), ("Windows might support this software.", "POSSIBILITY"),
    ("Does Windows support this software?", "QUESTION"), ("Windows will support this software.", "FUTURE"),
])
def test_how_it_is_said_changes_the_result(alie, text, status):
    found = said(alie, text)
    assert [f[3] for f in found] == [status], found
    assert bool(facts(alie, text)) is False or status in ASSERTED


def test_only_a_plain_fact_is_ready(alie):
    assert not facts(alie, "Microsoft non ha sviluppato questo software.")
    assert not facts(alie, "Se il server è acceso, il router usa la rete.")
    assert not facts(alie, "Secondo Mario, Python usa Java.")
    assert not facts(alie, "Quale programma gestisce la posta elettronica?")
    assert facts(alie, "Il kernel gestisce la memoria del computer.")


def test_who_says_it_and_when_it_holds(alie):
    r = alie.process("Se il router è acceso, il server usa la rete locale.").relations[0]
    assert r.condition and not r.asserted
    r = next(r for r in alie.process("Maria sostiene che Python supporta Windows.").relations if r.predicate == "SUPPORTS")
    assert r.attributed_to == "Maria" and r.status == "OPINION"


# ── the regression cases of the specification ──────────────────────────────────────

def test_1_access_is_not_a_spreadsheet(alie):
    v = alie.check("Access", "is_a", "programma di foglio elettronico", "Access è un programma di foglio elettronico.")
    assert v.verdict == "refuted" and v.problems[0]["code"] == "CLASSIFICATION_ERROR"


def test_2_excel_can_be_a_spreadsheet_program(alie):
    assert alie.check("Excel", "is_a", "programma di foglio elettronico", "Excel è un programma di foglio elettronico.").verdict == "confirmed"


def test_3_microsoft_is_not_microsoft_designer(alie):
    how = alie.synonyms.relation("Microsoft", "Microsoft Designer")
    assert not how["same_meaning"] and "in modo simile" in how["reason"]
    v = alie.check("Microsoft", "same_as", "Microsoft Designer", "Microsoft Designer è un programma di grafica.")
    assert v.verdict != "confirmed"


def test_4_a_cpu_is_not_a_computer(alie):
    assert alie.synonyms.relation("CPU", "computer")["relation"] == "PART_OF"
    v = alie.check("CPU", "is_a", "computer", "La CPU è un computer.")
    assert v.verdict == "refuted" and v.problems[0]["code"] == "PART_WHOLE_CONFUSION"


def test_5_the_kernel_is_not_a_processor_core(alie):
    kernel, core = {m.sense.id for m in alie.lexicon.find("kernel")}, {m.sense.id for m in alie.lexicon.find("nucleo del processore")}
    assert kernel and core and not kernel & core


def test_6_and_7_a_program_and_a_plain_word_are_two_meanings(alie):
    def meant(text, word):
        return next(r.selected for r in alie.process(text).senses if r.term == word)

    assert meant("Il testo si scrive con Writer, il programma di LibreOffice.", "Writer") == "writer.software"
    assert meant("She is a writer of books.", "writer") != "writer.software"
    assert meant("Il totale si ottiene con Calc, il foglio elettronico di LibreOffice.", "Calc") == "calc.software"
    assert alie.lexicon.find("calc")[0].sense.id != "calc.software"


def test_8_a_negated_relation_is_not_positive(alie):
    v = alie.check("Windows", "supports", "questo software", "Windows non supporta questo software.")
    assert v.verdict == "refuted" and v.problems[0]["code"] == "NEGATION_IGNORED"


def test_9_a_conditional_is_not_a_fact(alie):
    v = alie.check("Windows", "supports", "questo software", "Windows potrebbe supportare questo software.")
    assert v.verdict == "refuted" and v.problems[0]["code"] == "NOT_A_FACT"


@pytest.mark.parametrize("text", ["Microsoft Excel e i fogli", "Il sistema operativo di", "Excel, il programma per", "Introduzione ai fogli elettronici"])
def test_10_an_incomplete_sentence_gives_no_relation(alie, text):
    assert not facts(alie, text)
    assert {p["code"] for p in alie.process(text).problems} & {"INCOMPLETE_TITLE"}


# ── errors of the first measure on sentences never seen ──────────────────────────────

@pytest.mark.parametrize("text", ["Non tutti i dispositivi supportano il Bluetooth.", "Not all devices support Bluetooth.", "Some devices may not support Bluetooth.",
                                  "Se la batteria è scarica, collega il caricatore alla presa.", "The software was created by Michael Widenius."])
def test_none_of_these_is_a_fact_about_everything(alie, text):
    assert not facts(alie, text)


def test_a_date_before_the_subject_is_not_part_of_it(alie):
    p = alie.process("Nel 1991 Linus Torvalds pubblicò la prima versione di Linux.").propositions[0]
    assert p.subject.label == "Linus Torvalds" and p.object.label == "prima versione di Linux"


@pytest.mark.parametrize("text", ["Dante scrisse la Divina Commedia.", "Il file system organizza i file in cartelle.", "Il Tevere attraversa Roma."])
def test_a_short_sentence_on_its_own_has_a_language(alie, text):
    assert alie.process(text).language == "it"


@pytest.mark.parametrize("text,language", [("Il British Museum è a Londra.", "it"), ("Linux usa Python.", "it"), ("Il deterministic encoder produce vettori.", "it"),
                                           ("Il parle français.", "und"), ("Le chat est noir.", "fr"), ("Der Hund ist groß.", "de"), ("El niño come carne.", "es"), ("xkcd zzz", "und")])
def test_a_name_has_no_language_and_small_words_do(alie, text, language):
    assert alie.process(text).language == language


def test_the_usual_language_settles_a_tie_and_nothing_else():
    alie = ALIE()
    assert alie.process("Giacomo Puccini compose la Turandot.").segments[0].language == "und", "it could be French"
    alie.usual = "it"
    assert alie.process("Giacomo Puccini compose la Turandot.").segments[0].language == "it"
    assert alie.process("The kernel manages the memory.").segments[0].language == "en"
    assert alie.process("Le chat est noir et le chien est blanc.").language == "fr"


def test_a_tag_that_is_part_of_the_sentence_stays(alie):
    assert not [r for r in alie.process("Il tag <p> contiene un paragrafo.").relations if r.subject == "tag"], "it is the tag p, not any tag"


def test_a_verb_is_a_verb(alie):
    def tag(text, word):
        return next((t.pos, t.lemma, t.mood) for t in alie.process(text).tokens if t.norm == word)

    assert tag("La memoria perde i dati quando il computer viene spento.", "spento") == ("VERB", "spegnere", "part")
    assert tag("Hikers have found mushrooms in meadows.", "found") == ("VERB", "find", "part")
    assert tag("Some devices may not support Bluetooth.", "support")[0] == "VERB"
    assert tag("Is Firefox available for Linux?", "Is")[0] == "AUX"


def test_the_whole_name_is_kept(alie):
    def objects(text):
        return [r.object for r in alie.process(text).relations]

    assert objects("Ogni vasca ha una capacità di carico massima pari a 7,5 litri.") == ["capacità di carico massima pari a 7,5 litri"]
    assert objects("Il magazzino ha un numero di posti massimo.") == ["posti"]
    assert objects("Il forno ha un sistema di ventole nuovo e silenzioso.") == ["sistema di ventole nuovo e silenzioso"]
    assert objects("Il forno ha un sistema di ventole nuovo e lampade gialle.") == ["sistema di ventole nuovo", "lampade gialle"]
    assert objects("Drawers have a label which allows finding a specific tool.") == ["label"]
    assert objects("Il pulsante permette di accendere una o più lampade.") == ["accendere una o più lampade"]
    assert facts(alie, "L’Islanda è una grande isola.") == [("Islanda", "INSTANCE_OF", "grande isola")]
    assert not facts(alie, "The driver uses the memory that the kernel gives."), "with an article it is that one only"
    assert objects("Ogni sala ha un cartello di uscita e un cartello di entrata.") == ["cartello di uscita", "cartello di entrata"]
    assert objects("Block painting is a painting technique that uses wooden stamps or other shapes to repeat the pattern of a fabric.")[0] == "painting technique"


# ── the two readers of AEON speak the same language ─────────────────────────────────────

#: Where ALIE means to say something else than the extractor: "previene" is not "protegge", "peggiora" is not "migliora".
OTHERWISE = {"determina": "AFFECTS", "determinano": "AFFECTS", "previene": "PREVENTS", "prevengono": "PREVENTS", "peggiora": "AFFECTS", "peggiorano": "AFFECTS", "corregge": "AFFECTS", "correggono": "AFFECTS",
             "pubblica": "PRODUCES", "pubblicano": "PRODUCES",
             **dict.fromkeys(("osserva", "osservano", "analizza", "analizzano", "esamina", "esaminano"), "ANALYZES")}
#: Verbs with more than one use: without a relation of their own, they are not forced into one.
LEFT_OUT = {"mantiene", "mantengono", "firma", "firmano", "indicizza", "indicizzano"}      # to index a page is not to write it


def test_every_verb_the_extractor_knows_is_in_the_vocabulary(alie):
    from core.knowledge_extraction import _ACTION_VERB_FAMILIES
    from core.linguistic.errors import _family
    from core.quality.taxonomy import CANONICAL

    missing, other = [], []
    for graph, forms in _ACTION_VERB_FAMILIES:
        for form in forms:
            if graph == "operates_on" or form in LEFT_OUT:
                continue
            lemma = next(r.lemma for r in alie.morphology.readings(form, "it") if r.pos == "VERB")
            said = {e.predicate for e in alie.predicates.expressions(lemma)}
            if not said:
                missing.append(form)
            elif OTHERWISE.get(form) in said:
                continue
            elif not any(_family(CANONICAL[graph][0], p) or {CANONICAL[graph][0], p} in ({"PART_OF", "CONTAINS"}, {"PART_OF", "HOSTS"}) for p in said):
                other.append((form, graph, said))
    assert not missing and not other


@pytest.mark.parametrize("text,relation", [
    ("Il museo di Siena ospita una mostra.", ("museo di Siena", "HOSTS", "mostra")),
    ("La gara si svolge a Siena.", ("gara", "HELD_IN", "Siena")),
    ("La Olivetti ha sede a Ivrea.", ("Olivetti", "LOCATED_IN", "Ivrea")),
    ("Il Duomo di Siena è in Toscana.", ("Duomo di Siena", "LOCATED_IN", "Toscana")),
    ("Il vaccino previene la malattia.", ("vaccino", "PREVENTS", "malattia")),
    ("Il servizio registra gli errori.", ("servizio", "WRITES", "errori")),
    ("Il lettore ottico legge i dati del sensore.", ("lettore ottico", "READS", "dati del sensore")),
    ("Il computer esegue Linux.", ("Linux", "RUNS_ON", "computer")),
    ("Alessandro Volta inventò la pila.", ("pila", "DEVELOPED_BY", "Alessandro Volta")),
    ("Il Po attraversa Torino.", ("Po", "CROSSES", "Torino")),
    ("Il Lattux è lo stesso prodotto del Brillux.", ("Lattux", "SAME_AS", "Brillux")),
    ("Nessun numero pari è dispari.", ("numero pari", "DISJOINT_WITH", "dispari")),
    ("The museum hosts an exhibition.", ("museum", "HOSTS", "exhibition")),
    ("Dante nacque a Firenze.", ("Dante", "BORN_IN", "Firenze")),
    ("Dante morì a Ravenna.", ("Dante", "DIED_IN", "Ravenna")),
    ("Galileo Galilei was born in Pisa.", ("Galileo Galilei", "BORN_IN", "Pisa")),
    ("Il laboratorio si trova vicino a Siena.", ("laboratorio", "NEAR", "Siena")),      # near is not in
    ("Il vulcano Alfa è vicino a Napoli.", ("vulcano Alfa", "NEAR", "Napoli")),
    ("Il Po nasce in Piemonte.", ("Po", "LOCATED_IN", "Piemonte")),
    ("La Gioconda fu dipinta da Leonardo da Vinci.", ("Gioconda", "DEVELOPED_BY", "Leonardo da Vinci")),
    ("Il sleep mode attiva la modalità notturna.", ("sleep mode", "ENABLES", "modalità notturna")),
    ("Venezia è una città dell'Italia nord-orientale.", ("Venezia", "INSTANCE_OF", "città dell'Italia nord-orientale")),
    ("<html><body><p>Il <b>kernel</b> gestisce la memoria.</p></body></html>", ("kernel", "MANAGES", "memoria")),
])
def test_plain_sentences_have_their_relation(alie, text, relation):
    assert relation in facts(alie, text)


@pytest.mark.parametrize("text", ["Il programma è in fase di prova.", "La Terra gira intorno al proprio asse.", "L'utente esegue il programma.", "Dante nacque nel 1265.", "Il cane è morto in strada.",
                                  "Le biciclette elettriche sono circa tre volte più pesanti delle altre.", "La mensola è tutta inclinata verso il muro."])
def test_what_only_looks_like_a_relation_is_not_one(alie, text):
    assert not facts(alie, text)


def test_what_is_only_implied_says_so(alie):
    a = alie.process("La Toscana è una regione dell'Italia centrale.")
    assert [(r.subject, r.predicate, r.object, r.status, r.explicit) for r in a.relations] == [
        ("Toscana", "INSTANCE_OF", "regione dell'Italia centrale", "FACT", True), ("Toscana", "PART_OF", "Italia", "IMPLICIT", False)]


def test_a_relation_told_from_the_other_side_is_the_same_and_an_inverted_one_is_not(alie):
    text = "Il file contiene i dati."
    assert alie.check("file", "contains", "dati", text).verdict == "confirmed"
    assert alie.check("dati", "part_of", "file", text).verdict == "confirmed"
    assert alie.check("dati", "contains", "file", text).verdict == "refuted"
    assert alie.check("file", "part_of", "dati", text).verdict == "refuted"


@pytest.mark.parametrize("sentence,maker,thing", [
    ("Marta Zeni crea un messaggio cifrato.", "Marta Zeni", "messaggio cifrato"),            # read as "made by"
    ("Marta Zeni ha pubblicato una guida illustrata.", "Marta Zeni", "guida illustrata"),    # read as "produces"
    ("L'azienda Norvik produce stampanti.", "Norvik", "stampanti"),
])
@pytest.mark.parametrize("predicate", ["created", "produces"])
def test_who_makes_and_what_is_made_are_never_taken_for_reversed(alie, sentence, maker, thing, predicate):
    """"X crea Y" is kept as "Y made by X": the same fact, not the opposite one."""
    assert alie.check(maker, predicate, thing, sentence).verdict == "confirmed"
    assert alie.check(thing, predicate, maker, sentence).verdict == "refuted"


# ── words ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,word,lemma,pos", [
    ("I programmi sono utili.", "programmi", "programma", "NOUN"), ("I programmatori sono andati via.", "andati", "andare", "VERB"),
    ("Le reti funzionano bene.", "funzionano", "funzionare", "VERB"), ("I computer sono stati costruiti.", "costruiti", "costruire", "VERB"),
    ("Children use computers.", "Children", "child", "NOUN"), ("The files were written yesterday.", "written", "write", "VERB"),
    ("Le città sono grandi.", "grandi", "grande", "ADJ"), ("Gli uomini scelgono.", "uomini", "uomo", "NOUN"),
])
def test_a_word_goes_back_to_its_basic_form(alie, text, word, lemma, pos):
    t = next(t for t in alie.process(text).tokens if t.norm == word)
    assert (t.lemma, t.pos) == (lemma, pos)


def test_every_position_points_at_the_original(alie):
    text = "Il  soft-\nware “Excel” è un programma.\nPython is a language."
    a = alie.process(text)
    for t in a.tokens:
        assert text[t.start:t.end] == t.text
    for r in a.relations:
        assert text[r.span[0]:r.span[1]]
    assert a.original == text and a.normalized != text


def test_languages_are_told_apart_sentence_by_sentence(alie):
    a = alie.process("Il computer esegue i programmi scritti dagli utenti. The kernel manages the memory of the system.")
    assert [s.language for s in a.segments] == ["it", "en"]
    assert {t.language for t in a.tokens_of(a.segments[1])} == {"en"}
    french = alie.process("Le système est dans la mémoire et les programmes sont pour les utilisateurs.")
    assert french.language == "fr" and not french.relations
    assert alie.process("xkcd zzz").language == "und"


# ── complex sentences ─────────────────────────────────────────────────────────────

def test_a_relative_clause_is_a_second_statement(alie):
    found = facts(alie, "Microsoft ha sviluppato Excel, che è un programma per fogli elettronici.")
    assert ("Excel", "DEVELOPED_BY", "Microsoft") in found
    assert ("Excel", "INSTANCE_OF", "programma per fogli elettronici") in found


def test_coordination_gives_one_relation_each(alie):
    found = {(s, o) for s, p, o in facts(alie, "Word ed Excel sono programmi.") if p == "INSTANCE_OF"}
    assert found == {("Word", "programmi"), ("Excel", "programmi")}


def test_a_pronoun_needs_one_antecedent(alie):
    sure = alie.process("Il kernel è un programma. Esso gestisce la memoria.")
    assert any(r.predicate == "MANAGES" and r.subject == "kernel" for r in sure.relations)
    unsure = alie.process("Il kernel e il driver sono programmi. Esso gestisce la memoria.")
    ref = next(r for r in unsure.references if r.kind == "pronoun")
    assert ref.state == "UNRESOLVED_REFERENCE" and len(ref.candidates) == 2 and not ref.antecedent


def test_an_ambiguous_word_is_never_forced(alie):
    r = next(r for r in alie.process("La porta è aperta.").senses if r.term == "porta")
    assert r.state == "AMBIGUOUS_MEANING" and not r.selected and len(r.alternatives) == 3 and r.reason


def test_the_context_chooses_a_meaning_and_says_why(alie):
    def meant(text, word):
        return next(r for r in alie.process(text).senses if r.term == word)

    network = meant("Il server ascolta sulla porta 80 e usa il protocollo HTTP.", "porta")
    assert network.selected == "port.network" and network.level == "frase" and network.evidence and network.reason
    program = meant("Excel è un programma.", "programma")
    assert program.selected == "program.software" and program.evidence == ["Excel"]


def test_an_exercise_teaches_nothing(alie):
    assert not facts(alie, "Linux è un browser. V F")


# ── true in that text only: the sentence is read, nobody learns from it ──────────────────

@pytest.mark.parametrize("text,reason", [
    ("Buona qualità Prove frequenti migliorano il prodotto.", "titolo può essere attaccato"),
    ("Rossi Motori Mario Rossi fondò Rossi Motori.", "titolo può essere attaccato"),
    ("tag uses the name attribute to describe the page.", "può mancarne l'inizio"),
    ("-v is a parameter of the command.", "comincia prima"),
    ("In questo esempio il router contiene due porte.", "solo a una condizione"),
    ("In our example, the server uses the local network.", "solo a una condizione"),
    ("I vantaggi principali sono il costo e la velocità.", "dice qual è"),
    ("Le sole porte aperte sono la porta 80 e la porta 443.", "dice qual è"),
    ("Un'importante caratteristica del disco è la velocità.", "dice qual è"),
    ("Animali domestici sono i gatti.", "dice qual è"),
    ("Le stampanti sono esempi comuni.", "non dice di che cosa"),
    ("L'aspetto principale riguarda la velocità.", "non dice di che cosa"),
    ("Gli switch moderni sono full-duplex.", "una qualità, non una categoria"),
    ("La bottiglia contiene 2l di acqua.", "è una misura"),
    ("Il gatto attraversò la strada.", "successo una volta"),
    ("Il signor Bianchi ha un cane.", "personaggio di un esempio"),
    ("Alice crea una coppia di chiavi.", "personaggio di un esempio"),
    ("Il programma permette di usarli in ogni rete.", "detto altrove nel testo"),
    ("Il driver serve a installarlo.", "detto altrove nel testo"),
    ("Una ricetta completa del pane si trova sul sito web del libro.", "documento stesso"),
    ("Il gatto è un vero campione!", "esclamazione"),
    # errors of the measure on sentences never seen, 2026-12-26
    ("I dati del sensore, controllano il motore.", "c'è una virgola"),
    ("One of the habits of both city and country cooks is the use of fresh herbs.", "il verbo è al singolare"),
    ("Il manuale lo ricorda: “il servizio registra gli errori”.", "fra virgolette"),
    ("A fundamental kitchen tool is the knife.", "dice qual è"),
    ("Il mezzo di trasporto è il treno.", "dice qual è"),
    ("In the case of heavy rain, the driver uses a local road.", "solo a una condizione"),
    ("La consegna ha luogo tra il ponte e il mercato.", "un modo di dire"),
    ("Alcuni linguaggi supportano il ritorno multiplo.", "non dice quali"),
    ("Clay is used for various purposes.", "non dice quali"),
    ("Il motore ha un limite.", "non dice quale"),
    ("La farina è il prodotto (il ricavato) della macina.", "la frase continua"),
    ("Ogni nodo ha una tabella calcolata e distribuita da un server.", "la frase continua"),
    ("The cleaning and repair of a gate require a ticket.", "può dipendere da ciò che segue"),
    ("Il collo era largo e portava a una terrazza sostenuta da rami sottili.", "successo una volta"),
    ("Il sistema a sinistra registra la velocità.", "rimanda a una figura"),
    ("Alfa è un laboratorio dedicato alla ricerca, che ha sviluppato Beta.", "può riferirsi a"),
    ("Norvik is a music recording and mixing program.", "può avere in comune"),
    ("Every thread has a higher priority than a process.", "si interrompe a metà"),
    ("Common kitchen tools are knife, spoon and fork.", "dice qual è"),
    ("When the key is pressed, the server uses the network.", "solo a una condizione"),
    ("Quando il server è pieno, il router usa la rete di riserva.", "solo a una condizione"),
    ("Il programma offre un controllo più preciso.", "è un confronto"),
    ("Ogni riga della tabella ha una colonna in più.", "è un confronto"),
    ("Il Jam di Siena è un evento simile.", "a che cosa somiglia"),
    ("I protocolli Alfa hanno la prima proprietà.", "uno di un elenco"),
    ("L'indirizzo 1 è un indirizzo della rete.", "uno di un elenco"),
    ("Quei segnali sono indicatori della rete.", "detto altrove nel testo"),
    ("L'Equazione 7.4 fornisce un valore al peso.", "documento stesso"),
    ("3.2.1 Sentieri e Rifugi Pastori e turisti hanno mappe di carta.", "titolo può essere attaccato"),
    ("Alfa: guida pratica per tutti Alfa è un programma di grafica.", "titolo può essere attaccato"),
    ("Creazione della tabella Crea una vista dei dati.", "la frase può cominciare lì"),
    ("The tool has the option -fold to cut a sheet.", "la frase continua"),
    ("Night lighting allows visitors to continue walking.", "la frase continua"),
])
def test_what_holds_only_there_waits_and_says_why(alie, text, reason):
    read = alie.process(text).for_validation
    waiting = [v for v in read if any(reason in why for why in v["reasons"])]
    assert waiting and all(v["decision"] == "REVIEW" for v in waiting), read


@pytest.mark.parametrize("text", [
    "Rossi, “A method for the control of flows in large networks,” IEEE Transactions on Networks 4 (1999).",
    "This ribbon tells the waiter that you do not want to be served.", "La terza icona apre il documento.",
])
def test_a_reference_and_a_wish_state_nothing(alie, text):
    assert not facts(alie, text)


@pytest.mark.parametrize("text,relation", [
    ("Java e Ruby sono due linguaggi di programmazione.", ("Ruby", "INSTANCE_OF", "linguaggi di programmazione")),
    ("The file /etc/hosts is a text file.", ("file /etc/hosts", "IS_A", "text file")),
    ("The small lever is used to center the first drawer.", ("small lever", "USED_FOR", "center the first drawer")),
    ("Norvik uses an engine called Vexel.", ("Norvik", "USES", "engine called Vexel")),
    ("La differenza tra le porte del mittente e del destinatario causa un errore.", ("differenza tra le porte del mittente e del destinatario", "CAUSES", "errore")),
    ("Il monte Bianco si trova nelle Alpi.", ("monte Bianco", "LOCATED_IN", "Alpi")),
    ("Il Tevere attraversò Roma.", ("Tevere", "CROSSES", "Roma")),
    ("NOTE A firewall is a network device.", ("firewall", "IS_A", "network device")),
    ("Nel dettaglio: º TCP è un protocollo di trasporto; º IP è un protocollo di rete.", ("TCP", "INSTANCE_OF", "protocollo di trasporto")),
    ("Il router consulta una tabella, il cui contenuto cambia ogni minuto.", ("router", "READS", "tabella")),
    ("Il lago di montagna è un luogo particolarmente adatto per imparare la vela.", ("lago di montagna", "IS_A", "luogo particolarmente adatto per imparare la vela")),
    ("The Orvex tool supports a number of paper sizes.", ("Orvex tool", "SUPPORTS", "paper sizes")),
    ("Il firewall analizza il traffico della rete.", ("firewall", "ANALYZES", "traffico della rete")),
    ("I mulini idraulici e meccanici generano corrente.", ("mulini idraulici e meccanici", "CREATES", "corrente")),
    ("Rafting and Canyoning Rafting and canyoning are outdoor sports.", ("canyoning", "IS_A", "outdoor sports")),
    ("La ruota piccola serve al robot per girare.", ("ruota piccola", "USED_FOR", "girare")),
    ("Wooden spoons are one of the most useful objects of a kitchen.", ("wooden spoons", "IS_A", "one of the most useful objects of a kitchen")),
    ("The mixing tool has a gentle mode, useful when you prepare a cream.", ("mixing tool", "HAS_PROPERTY", "gentle mode")),
    ("The memory is also used for the cache.", ("memory", "USED_FOR", "cache")),
    ("La memoria conserva i dati.", ("memoria", "WRITES", "dati")),
    ("Il frigorifero conserva gli alimenti.", ("frigorifero", "PROTECTS", "alimenti")),
    ("Vantor Lamps A Vantor lamp is a portable light.", ("Vantor lamp", "IS_A", "portable light")),
    ("Il networking è un campo interdisciplinare.", ("networking", "IS_A", "campo interdisciplinare")),
    ("The gardeners have direct control over the fountain.", ("gardeners", "HAS_PROPERTY", "direct control over the fountain")),
    ("The boats are used for river fishing.", ("boats", "USED_FOR", "river fishing")),
    ("The header contains details about the client.", ("header", "CONTAINS", "details about the client")),
])
def test_the_terms_are_whole(alie, text, relation):
    assert relation in facts(alie, text)


@pytest.mark.parametrize("text,relation", [
    ("A lantern is a piece of furniture.", ("lantern", "IS_A", "furniture")),                          # one of them, not a part of them
    ("Una ventola è un componente di raffreddamento.", ("ventola", "IS_A", "componente di raffreddamento")),
    ("Il kernel è un componente di Linux.", ("kernel", "PART_OF", "Linux")),
    ("Il manico è parte di un martello.", ("manico", "PART_OF", "martello")),
    ("Le leggi di Norvik sono due teoremi della geometria.", ("leggi di Norvik", "IS_A", "teoremi della geometria")),
    ("Baking is a part of bread making.", ("baking", "PART_OF", "bread making")),
    ("Il prezzo del gelato è determinato dalla grandezza del cono.", ("grandezza del cono", "AFFECTS", "prezzo del gelato")),      # it decides it; it is not its cause
])
def test_what_it_is_and_what_it_belongs_to(alie, text, relation):
    assert relation in facts(alie, text)


@pytest.mark.parametrize("text", [
    "Lo scopo della serra è evitare il gelo.",                          # the greenhouse does it, not its purpose
    "Il ruolo di Norvik è ridurre i costi.",
    "The goal of the fence is mainly to protect the garden.",
    "Keep a spare key in case a storm causes a failure.",               # it may never happen
    "Il frullatore è un attrezzo che trita e mescola la frutta.",       # "un attrezzo che trita": what?
    "A turnstile is a gate that opens when a coin is inserted.",
    "The red lamp is the one chosen by the guests.",                    # which one?
    "The cup is 8 inches wide.",                                        # how much, not what
    "The size label is two words separated by a comma.",
    "Speed up delivery of newly designed lamps or chairs.",             # "Speed" designed nothing
])
def test_half_a_statement_is_not_a_fact(alie, text):
    assert not facts(alie, text)


def test_the_words_around_a_term_are_not_part_of_it(alie):
    def ends(text):
        return [(r.subject, r.object) for r in alie.process(text).relations]

    assert ends("Il tool genera i file a partire dal modello.") == [("tool", "file")]
    assert ends("Un documento nuovo contiene un solo foglio.") == [("documento nuovo", "foglio")]
    assert ends("Ogni motore utilizza un'interfaccia di lettura e scrittura.") == [("motore", "interfaccia di lettura e scrittura")]
    assert ("tabella", "minuto") not in ends("Il router consulta una tabella, il cui contenuto cambia ogni minuto.")


def test_a_word_with_two_readings_follows_its_neighbours(alie):
    def tag(text, word):
        return next(t.pos for t in alie.process(text).tokens if t.norm == word)

    assert tag("Molti degli attrezzi impiegati sono prodotti da Alfa.", "impiegati") == "VERB"
    assert tag("Gli impiegati usano la rete.", "impiegati") == "NOUN"
    assert tag("La zia pulisce e sistema il cassetto.", "sistema") == "VERB"
    assert tag("Il sentiero dal rifugio A verso il rifugio B è lungo.", "verso") == "ADP"
    assert ("cancello", "PRECEDES", "rifugio B") not in facts(alie, "Il sentiero dal rifugio A verso il rifugio B è preceduto da un cancello.")
    assert not said(alie, "SCM systems save space."), "space saved is not space written"
    assert not facts(alie, "La gara di nuoto si sviluppa attraverso una fila di vasche poste in salita."), "a course that develops makes nothing"
    assert not facts(alie, "Il browser richiede la pagina al server."), "to ask for is not to need"
    assert not facts(alie, "The script is triggered by independent events."), "what starts it does not cause it"


def test_a_name_that_runs_into_the_next_statement_is_not_what_the_sentence_says(alie):
    text = "Ludovica perde due guanti e Tommaso torna a casa."
    assert alie.check("Ludovica", "associated_with", "due guanti e Tommaso torna", text).verdict != "generic"
    assert alie.check("Ludovica", "associated_with", "due guanti", text).verdict == "generic"


@pytest.mark.parametrize("text,kind", [
    ("X Rome is the capital of Spain.", "exercise"),
    ("// The last drawer let drawer = first + 3; while ( open ) { let is_full = true; drawer = drawer + 3; } // The end of the row.", "code"),
])
def test_an_answer_with_its_mark_and_a_long_program_are_not_statements(alie, text, kind):
    assert [s.kind for s in alie.process(text).segments][0] == kind and not facts(alie, text)


@pytest.mark.parametrize("text,kind", [
    ("il protocollo DNS traduce i nomi in indirizzi;", "sentence"), ("int contatore;", "code"), ("float media, somma;", "code"), ("return valore;", "code"),
    ("for (int i = 0; i < n; i++) x++;", "code"),
])
def test_an_item_that_ends_with_a_semicolon_is_not_code(alie, text, kind):
    assert [s.kind for s in alie.process(text).segments] == [kind]


# ── the interface ────────────────────────────────────────────────────────────────

def test_the_result_holds_every_part_of_the_reading(alie):
    d = alie.process("Microsoft ha sviluppato Excel.", {"title": "Prova"}).to_dict()
    for name in ("language", "original_text", "normalized_text", "tokens", "structures", "propositions", "relations", "senses", "terms", "synonyms",
                 "entities", "references", "ambiguities", "problems", "for_validation", "confidence", "quality", "timings_ms", "version"):
        assert name in d
    assert set(d["confidence"]) == {"language", "lemma", "grammar", "disambiguation", "entity", "predicate", "reference"}


def test_the_same_text_is_read_once_and_only_with_the_same_engine():
    alie = ALIE()
    first = alie.process("Il kernel gestisce la memoria.")
    assert alie.process("Il kernel gestisce la memoria.") is first
    assert alie.performance()["cache_hits"] == 1

    class Graph:
        nodes = {"1": None}
        edges = ()

        @staticmethod
        def find_node(label):
            return None

    Graph.nodes = {}
    alie.connect(Graph, None)
    assert alie.process("Il kernel gestisce la memoria.") is not first
    batch = alie.process_batch(["Python è un linguaggio.", "Python è un linguaggio."])
    assert batch[0] is batch[1]


def test_the_cache_stays_within_its_size():
    alie = ALIE(cache=3)
    for n in range(8):
        alie.process(f"Il file {n} contiene dati.")
    assert alie.performance()["cached_now"] == 3


def test_two_requests_together_do_not_mix(alie):
    texts = [f"Il programma {c} usa il file {c}{c}." for c in "ABCDEFGH"] * 5
    alone = [[(r.subject, r.object) for r in ALIE().process(t).relations] for t in texts[:8]]
    out = {}

    def read(n, text):
        out[n] = [(r.subject, r.object) for r in alie.process(text).relations]

    threads = [threading.Thread(target=read, args=(n, t)) for n, t in enumerate(texts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(out[n] == alone[n % 8] for n in out)


def test_reading_is_fast_enough(alie):
    text = " ".join(f"Il server {n} usa la rete locale e gestisce i dati degli utenti." for n in range(300))
    a = ALIE(cache=0).process(text)
    assert a.quality["words"] > 3000
    assert a.timings["total"] < 5000


def test_the_reading_does_not_depend_on_chance():
    import json
    import subprocess
    import sys
    code = ("import json;from core.linguistic.engine import ALIE;a=ALIE().process('Microsoft ha sviluppato Excel, che è un programma. Access gestisce i dati.');"
            "d=a.to_dict();d.pop('timings_ms');print(json.dumps(d,sort_keys=True))")
    out = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={"PYTHONHASHSEED": seed, "PYTHONPATH": "."}, check=True).stdout
           for seed in ("0", "1", "42")}
    assert len(out) == 1 and json.loads(out.pop())["relations"]


def test_a_clause_that_belongs_to_the_subject_does_not_break_the_reading(alie):
    """The clause after the subject ended before the object began: the whole document was left unread."""
    a = alie.process("Il catalogo è tipo una Raccolta, i cui vari fogli sono le schede del museo come consegnate dal custode, leggibili via via tramite indice;")
    assert a.propositions and all(p.object is None or p.object.label for p in a.propositions)


def plain(alie, text):
    """The relations ALIE would let through: read plainly, with a name the graph knows."""
    a = alie.process(text)
    return {(r.subject, r.predicate, r.object) for v, r in zip(a.for_validation, a.relations) if v["decision"] == "READY" and r.graph_predicate}


@pytest.mark.parametrize("text", [
    "La superficie del pianeta è indicizzata dai motori di ricerca.",                    # to index is not to write
    "L'unico attrezzo che il pastore possiede è il bastone lungo.",
    "Norvik belongs to Orvex since last year.",                                          # belonging to somebody is not being a kind of it
    "Il gatto appartiene a Marta.",
    "Il prato è come un tappeto.",                                                          # a comparison
    "The sky is like a sea.",
    "Il peso medio del cesto è circa il doppio del peso netto.",
    "On the farm side, the most common habit is to have a spare key.",                  # what one does, not what the habit has
    "The primary function of the tool is to provide encryption.",
    "Marta Zeni promoted the benefits of the new language.",
    "All'inizio, la pedina viene messa in casella (1, 1).",
    "La funzione Velmar è accesa di serie a partire dal modello 5 di Orvex.",              # since when, not by whom
    "I framework più utilizzati sono Norvik (Java), Orvex (Node) e Tessar (Python).",      # which ones, not what they are
    "Famous examples of museums that guide young painters include the Orvex Museum.",
    "Il pastore Nino ha srotolato 40 metri di corda.",                                    # a verb the dictionary does not have
    "Lamp position check, and two small cables: the red power cable and the red signal cable.",
    "Cutting Paper with vex vex is used to cut paper.",                                    # says the same thing twice
    "La consegna dei pacchi avviene nel pomeriggio.",                                        # not a place
])
def test_what_looks_like_a_relation_and_is_not(alie, text):
    wrong = {t for t in plain(alie, text) if t[0] != "C"}
    assert not wrong


def test_a_verb_and_a_noun_written_the_same(alie):
    """"to signal that an oven uses steam": the signal is what they do, not what the oven uses."""
    found = plain(alie, "Modern kitchens offer small lamps to signal that an oven is using steam.")
    assert ("oven", "USES", "steam") in found and ("oven", "USES", "signal") not in found
    assert ("builders", "USES", "steel hook") in plain(alie, "The builders use a steel hook to join two ropes.")


def test_a_sign_of_the_page_is_not_part_of_a_name(alie):
    text = "La principale differenza tra le chiavi è il colore: º KEY_RED è praticamente la copia usata nel magazzino della scuola; º KEY_BLUE è un originale."
    assert not any("º" in x for t in plain(alie, text) for x in t)


def test_to_help_is_a_verb_and_lets_dance_a_name(alie):
    a = alie.process("The filter helps prevent errors.")
    assert [(p.subject.label, p.verb, p.object.label) for p in a.propositions] == [("filter", "help", "prevent errors")]
    assert ("well-known clubs", "CONTAINS", "Let's Dance") in plain(alie, "Well-known clubs include Let’s Dance, which provides free lessons.")


def test_because_is_not_a_thing(alie):
    a = alie.process("Il forno Orvex è comodo dato che consente la cottura lenta.")
    assert all("dato" not in (p.object.label if p.object else "") for p in a.propositions)


@pytest.mark.parametrize("text,wanted", [
    ("A differenza di Java, C usa i puntatori.", ("C", "USES", "puntatori")),
    ("A differenza di Norvik, che ha una struttura completamente diversa tra giorno e notte, Orvex usa pannelli.",      # said of Norvik, not of a "differenza di Norvik"
     ("Norvik", "HAS_PROPERTY", "struttura completamente diversa tra giorno e notte")),
    ("Il Teatro alla Scala è un teatro di Milano.", ("Teatro alla Scala", "IS_A", "teatro di Milano")),
    ("Il ragno appartiene alla classe degli aracnidi.", ("ragno", "BELONGS_TO_CATEGORY", "classe degli aracnidi")),
    ("Orvex offers Linux-based virtual machines.", ("Orvex", "PROVIDES", "Linux-based virtual machines")),
])
def test_and_what_is_one_is_still_read(alie, text, wanted):
    assert wanted in plain(alie, text)


# ── "lo", "la", "li", "le" before a verb are pronouns, not articles ────────────────

@pytest.mark.parametrize("text,verb", [
    ("Microsoft ha creato Excel e lo distribuisce.", "distribuisce"), ("Il server riceve la richiesta e la elabora.", "elabora"),
    ("Il client apre la connessione e la chiude.", "chiude"), ("Il compilatore controlla il codice e lo traduce.", "traduce"),
    ("Il browser scarica la pagina e la mostra.", "mostra"), ("Il docente apre il file e lo stampa.", "stampa"),
    ("Il sensore misura la temperatura e la invia al server.", "invia"), ("La funzione riceve un valore e lo restituisce.", "restituisce"),
    ("Il programma legge i dati e li salva.", "salva"), ("Il server riceve le richieste e le ordina.", "ordina"),
])
def test_a_small_pronoun_before_a_verb_is_not_an_article(alie, text, verb):
    a = alie.process(text)
    assert next(t.pos for t in a.tokens if t.norm == verb) == "VERB"
    assert not [r for r in a.relations if verb in (r.subject + " " + r.object).split() or r.object in ("lo", "la", "li", "le")]


@pytest.mark.parametrize("text,noun", [
    ("L'inoltro dei pacchetti richiede tempo.", "inoltro"), ("Il router gestisce la rete e la verifica dei pacchetti.", "verifica"),
    ("La pagina e la mostra sono aperte.", "mostra"), ("Il sistema richiede la modifica del file.", "modifica"),
    ("Il libro descrive il file e la stampa.", "stampa"), ("La nomina del direttore spetta al consiglio.", "nomina"),
])
def test_a_noun_that_looks_like_a_verb_stays_a_noun(alie, text, noun):
    assert next(t.pos for t in alie.process(text).tokens if t.norm == noun) == "NOUN"


def test_a_name_that_stops_on_a_verb_is_cut(alie):
    """A printing error: "quando viene gli viene data"."""
    assert not facts(alie, "Un timbro è un attrezzo che copia quando viene gli viene dato un colpo.")


@pytest.mark.parametrize("text,said,name", [
    ("Il robot Vantor è veloce. Esso usa la rete locale.", ("usare", "robot Vantor", "rete locale"), "robot Vantor"),
    ("Linux is a kernel. It manages the memory.", ("manage", "Linux", "memory"), "Linux"),
    ("Il compilatore controlla il codice e lo traduce.", ("tradurre", "compilatore", "codice"), "codice"),
    ("Il server riceve le richieste e le ordina.", ("ordinare", "server", "richieste"), "richieste"),
    ("Il kernel Linux è libero. Il sistema lo usa.", ("usare", "sistema", "kernel Linux"), "kernel Linux"),
])
def test_a_pronoun_that_can_only_mean_one_thing_is_that_thing(alie, text, said, name):
    a = alie.process(text)
    p = next(p for p in a.propositions if p.verb == said[0])
    assert (p.subject.label, p.object.label) == said[1:]
    r = a.references[-1]
    assert (r.kind, r.antecedent, r.state) == ("pronoun", name, "CLEAR") and text[slice(*r.span)].lower() == r.expression.lower()
    assert [x[1] for x in p.problems if x[0] == "UNRESOLVED_REFERENCE"] == [f"«{r.expression.lower()}» è un pronome: sta per «{name}»? Lo conferma una persona"]
    assert all(v["decision"] == "REVIEW" for v, x in zip(a.for_validation, a.relations) if x.proposition == p.id), "half of such relations, read in the books, were wrong"


@pytest.mark.parametrize("text,verb", [
    ("Il router e il server sono accesi. Esso usa la porta.", "usare"),
    ("Il client apre il file sul server e lo salva.", "salvare"),          # the file or the server
    ("Il tecnico spegne la rete e lo controlla.", "controllare"),          # nothing agrees
    ("Il corpo contiene piccole quantità di acqua e di sale. Essa aiuta la digestione.", "aiutare"),      # the quantity or the water
])
def test_a_pronoun_with_two_answers_or_none_stays_open(alie, text, verb):
    a = alie.process(text)
    assert a.references[-1].state == "UNRESOLVED_REFERENCE" and not a.references[-1].antecedent
    assert not [f for f in facts(alie, text) if verb[:4] in f[1].lower()]
    assert not [r for r in a.relations if r.asserted and {r.subject, r.object} & {"lo", "esso"}]
