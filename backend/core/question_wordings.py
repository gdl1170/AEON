"""More ways in which a book may say what a question asks. Read-only.

Half of the books are in English and the questions in Italian; the same question
can also be put in several ways. Used only with ``AEON_CAREFUL_ANSWERS``.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Dict, List, Tuple

#: Beginnings of Italian words = the English words that say the same. A final dot
#: means that whole word. Only pairs that hold in any subject.
_PAIRS = """
comand = command | cartell = folder directory | utent = user | rete. reti. = network
indirizz = address | messagg = message | elettronic = electronic email mail | posta. = mail email
chiave. chiavi. = key | crittogra cifra = encrypt encryption cryptography | decifr decritt = decrypt decryption
attacc = attack attacker | minacc = threat | vulnerabil = vulnerability | sicurezz = security | sicur. sicuro. sicura. sicuri. sicure. = secure safe
autenticaz = authentication | autorizzaz = authorization permission | permess = permission | process = process
nucleo. nuclei. = kernel core | sistem = system | operativ = operating | programm = program | linguagg = language
codic = code | sorgent = source | licenz = license | distribuzion = distribution | pacchett = package packet
version = version | variabil = variable | funzion = function | element = element | attribut = attribute
immagin = image picture | collegament = link connection | pagina. pagine. = page | sito. siti. = site website
foglio. fogli. = sheet | stile. stili. = style | tabell = table | riga. righe. = line row | colonn = column
stringa. stringhe. = string | numer = number | elenc = list | condizion = condition | dispositiv = device
disco. dischi. = disk drive | memori = memory storage | scherm = screen display monitor | tastier = keyboard
stampant = printer | schede. scheda. = card board motherboard | processor = processor | partizion = partition
ambient = environment | dato. dati. = data | informazion = information | progett = project | aziend = company
contratt = contract | diritt = right | autore. autori. = author | brevett = patent | risch = risk
vantagg = advantage benefit | svantagg = disadvantage drawback | strument = tool instrument | metod = method
protocoll = protocol | porta. porte. = port | serviz = service | nuvol = cloud | contenitor = container
client = client customer | person = person people user | lavor = work | regol = rule | errore. errori. = error
crea. creano. creare. = create make | cancell elimin rimuov = delete remove erase | copia. copiano. copiare. = copy
spost = move | rinomin = rename | mostra. mostrano. mostrare. visualizz = show display list print
cerca. cercano. cercare. = search find | trova. trovano. trovare. = find | cambia. cambiano. cambiare. modific = change modify edit
apre. aprono. aprire. = open | chiud = close | esegu = run execute perform | avvia. avviano. avviare. = start boot launch
ferma. fermano. fermare. termin = stop terminate end | install = install | aggiorn = update upgrade
scaric = download | caric = upload load | invia. inviano. inviare. manda. mandano. trasmett = send transmit
ricev = receive | legge. leggono. leggere. = read | scriv = write | salva. salvano. salvare. memorizz = save store
protegg = protect secure | controll = control check | verific = verify check | gestisc gestire. = manage handle
mantien manten = maintain keep | assegn = assign | contien conten = contain include hold | usa. usano. usare. utilizz = use
permett consent = allow enable let | imped blocc = prevent block stop | colleg connett = connect link | confront = compare
divid suddivid = split divide | unisc unire. = join merge combine | convert = convert | ordin = sort order
calcol = compute calculate | defin = define | descriv = describe | indica. indicano. = indicate specify | rappresent = represent
richied = require request | rispond = respond answer reply | produc = produce generate | ruba. rubano. rubare. = steal
infett = infect | diffond = spread | condivid = share | acced = access | registr = record register log
pubblic = public publish | privat = private | local = local | remot = remote | passiv = passive | attiv = active activate
anonim = anonymous | illegal = illegal | simmetric = symmetric | asimmetric = asymmetric | predefinit = default
directory. = directory | associat = associate associated | attività. = activity | principal = main primary | grande. grandi. = large big | piccol = small | nuovo. nuova. nuovi. nuove. = new
liber = free | gratuit = free | veloc = fast quick | virtual = virtual | digital = digital | inserisc inseri = insert add embed
"""
#: As ``source_definitions._SAME``: words that ask and state the same thing.
MORE_OF_THE_SAME = tuple(tuple(group.split()) for group in (
    "studi occup analizz esamin", "utilizz impieg", "domand chied", "rispo replic", "cammin march",
    "lung estens", "peric risch", "sold denar monet", "lett legg", "scelt selezion", "elenc list",
    "event fatt accad", "caus provoc determin", "raccogl raccolt riun", "cost prezz", "manc assen priv",
    # the participles no ending gives
    "produ prodo", "scriv scritt scriss", "dipin", "compo", "legg lett", "mort morì morir muor", "elegg elett eless", "sconfi", "chiud chius", "scegli scelt", "perd pers", "divid divis suddivi",
    "decid decis", "uccid uccis", "diffond diffus", "tradu tradott", "ridu ridott", "introdu introdott", "condu condott",
    "protegg protett", "difend difes", "dirig dirett", "prend preso presa presi", "mett mess", "romp rott", "vinc vint vins", "distrugg distrutt distruss",
    "spegn spent", "chied chiest", "rispond rispost", "cresc cresciut", "propon propost", "raggiun", "conosc"))
#: Forms no rule gives.
_IRREGULAR: Dict[str, str] = {
    "send": "sent", "make": "made|making", "find": "found", "hold": "held", "write": "wrote|written|writing", "run": "ran|running",
    "steal": "stole|stolen", "keep": "kept", "let": "letting", "split": "splitting", "stop": "stopped|stopping", "log": "logged|logging",
    "person": "people", "bring": "brought",
}


def _entries() -> List[Tuple[List[str], List[str]]]:
    lines = (entry.split("=") for entry in re.split(r"[|\n]", _PAIRS) if "=" in entry)
    return [(left.split(), right.split()) for left, right in lines]


_ENTRIES = _entries()


def _english_forms(word: str) -> str:
    """"directory" and "directories", "delete", "deletes", "deleted", "deleting"."""
    if word.endswith("y"):
        forms = re.escape(word[:-1]) + "(?:y|ies|ied|ying)"
    elif word.endswith("e"):
        forms = re.escape(word[:-1]) + "(?:es|ed|e|ing)"
    else:
        forms = re.escape(word) + "(?:es|s|ed|ing)?"
    return forms + ("|" + _IRREGULAR[word] if word in _IRREGULAR else "")


@lru_cache(maxsize=2048)
def in_english(word: str) -> str:
    """The English words for ``word`` as alternatives of a pattern; "" when none is known."""
    word = word.lower()
    found = [e for italian, english in _ENTRIES for e in english
             if any(word == i[:-1] if i.endswith(".") else word.startswith(i) and len(word) - len(i) <= 6 for i in italian)]
    return "|".join(_english_forms(e) for e in dict.fromkeys(found))


_THE = r"(?:il\s+|lo\s+|la\s+|l['’]\s*)"
#: The same question, put plainly.
_PLAINLY = (
    (re.compile(r"^\W*come\s+si\s+chiama(?:no)?\s+chi\s+", re.I), "chi "),
    (re.compile(r"^\W*come\s+si\s+chiama\s+" + _THE + r"([^\W\d_]+)\s+che\s+", re.I), r"quale \1 "),
    (re.compile(r"^\W*per\s+(?:che\s+)?cosa\s+si\s+(?:usa|utilizza|impiega)(?:no)?\s+", re.I), "a cosa serve "),
    (re.compile(r"^\W*(?:con|di)\s+(?:che\s+)?cosa\s+(?:si\s+fa(?:nno|ceva|cevano)?|era\s+fatt[oa]|erano\s+fatt[ie])\s+", re.I),
     "di cosa sono fatti "),
    (re.compile(r"^\W*chi\s+(?:erano|furono)\s+", re.I), "chi sono "),
    (re.compile(r"^\W*chi\s+(?:era|fu)\s+", re.I), "chi è "),
    (re.compile(r"^\W*((?:che\s+)?cos)(?:a\s+erano|a\s+era|['’]\s*era)\s+", re.I), r"\1a sono "),
)


def restated(query: str) -> str:
    """"come si chiama chi studia i fossili?" asks "chi studia i fossili?"."""
    for pattern, plain in _PLAINLY:
        if pattern.match(query):
            return pattern.sub(plain, query, count=1)
    return query


#: More ways to say what a thing is, after its name. ``{rest}``: to the end of the sentence.
_NOT_ITSELF = r"(?!(?:stess|prim|second|terz|ultim|nostr|vostr|sol|solit|seguent|unic|miglior|peggior|cosa|parte|causa)\w*\b)"
_MORE = (
    # "La siccità è la mancanza prolungata di pioggia", "La botanica è la scienza che …"
    r"\s+(?P<verb>è)\s+(?:(?:il|lo|la)\s+|l['’])" + _NOT_ITSELF + r"[a-zà-ù]\w+\s+(?:[a-zà-ù]\w+\s+)?(?:di\s|del\w*\s|dell['’]|dei\s|degli\s|delle\s|che\s|d['’])\s*{rest}",
    # "Gli erbivori sono animali che si nutrono di erba"
    r"\s+(?P<verb>sono)\s+(?!stat|molt|pi[uù]\b|tutt|anche|sempre|spesso)[a-zà-ù]\w+[ie]\s+(?:[a-zà-ù]\w+[ie]\s+)?(?:che\s|di\s|con\s|in\s+grado\s|dotat|format|compost|usat|utilizzat)\s*{rest}",
    # "Gli alberi sempreverdi sono quelli che tengono le foglie d'inverno"
    r"\s+(?P<verb>sono)\s+(?:quell[ie]|coloro)\s+che\s+{rest}",
    # "The House Rules (HR) for a hotel, also known as …, is a short list"
    r"(?:\s*\([^()]{2,60}\))?(?:\s+(?:for|of|di|per)\s+\w+(?:\s+\w+)?)?,\s+(?:also|anche|dett[oaie]|chiamat[oaie]|not[oaie]|conosciut[oaie]|o|or|ossia|known)\s"
    r"[^.]{3,110}?,\s+(?P<verb>è|sono|is|are)\s+(?:un[oa]?|an?|il|lo|la|the)\s+{rest}",
    # "A passive attack happens when an attacker eavesdrops …"
    r"(?:\s+or\s+[\w ]{3,40}?)?\s+(?P<verb>happens|occurs|avviene|si\s+verifica)\s+(?:when|quando)\s+{rest}",
)
#: "la sua viralità, cioè la capacità di contagiare …" explains the word right before it.
_THAT_IS = r"[A-ZÀ-Ü][^.!?:;]{0,200}?"
_CIOE = (r"\s*(?:\([^()]{2,60}\))?,?\s+(?P<verb>cioè|ossia|ovvero|vale\s+a\s+dire)\s+"
         r"(?!(?:in|nel|nello|nella|nei|negli|nelle|a|al|allo|alla|ai|agli|alle|da|dal|dalla|dai|con|per|su|sul|sulla|di|del|della|quando|se|solo|proprio|non)\b"
         r"|(?:nell|all|dall|sull|dell)['’]){rest}")


_THINGS = r"comando|tag|file|programma|funzione|metodo|istruzione|opzione|direttiva|elemento|attributo"
_AS_THINGS = r"command|tag|file|program|utility|function|method|statement|option|directive|element|attribute"
#: "comando ls", "tag img": the name is what follows.
_NAMED_THING = re.compile(r"^(?:" + _THINGS + r")\s+(?P<name>\S{2,30})$", re.I)


def named_thing(term: str) -> str:
    """"ls" for "comando ls"; empty when ``term`` is not a kind and a name."""
    m = _NAMED_THING.match(term)
    return m["name"].strip("<>") if m else ""


def names_of_thing(name: str) -> str:
    """"il comando ls" or "the ls command"."""
    return rf"(?:(?:{_THINGS})\s+)?<?{re.escape(name)}>?(?:\s+(?:{_AS_THINGS})s?)?"


def in_a_table(name: str) -> str:
    """A row of a table of commands: "ls List the contents of a directory."."""
    return (r"(?:^|\s)" + re.escape(name) + r"\s+((?P<verb>(?-i:[A-Z][a-z]{2,}))\s+(?:the|an?|all|one|new|current|your|files?|which|where|"
            r"information|il|lo|la|i|gli|le|un|una)\s[^.?$|<>]{4,140}\.)")


def names(term: str) -> str:
    """``term`` in the singular or in the plural, or its English name."""
    from core.quote_fit import number_forms

    words = term.split()
    printed = r"\s+".join("(?:" + "|".join(sorted(map(re.escape, number_forms(w)), key=lambda f: (-len(f), f))) + ")"
                          if len(w) > 3 and w.islower() else re.escape(w) for w in words)
    english = [in_english(w) for w in words]
    if all(english):  # "attacco passivo" is a "passive attack"
        printed += "|" + r"\s+".join(f"(?:{e})" for e in reversed(english))
    return f"(?:{printed})"


def more_definitions(term: str, rest: str, article: str) -> List[str]:
    """Patterns, without the start of the sentence, for a definition of ``term``."""
    name = names(term)
    kind = r"(?:[Ii]n\s\w+,?\s)?" + article + r"(?:animali\s+|piante\s+|persone\s+)?"
    return [kind + name + r"\b" + more.replace("{rest}", rest) for more in _MORE] + [
        _THAT_IS + r"\b" + name + _CIOE.replace("{rest}", rest)]
