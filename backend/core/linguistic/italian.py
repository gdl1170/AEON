"""Italian: closed classes, verb conjugation, inflection of nouns and adjectives.

Written by hand. The open word list (``data/words_it.txt``) says which nouns,
adjectives and verbs exist; what is here says how they change. Nothing cuts a
suffix without knowing the paradigm it belongs to.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Dict, Iterator, List, Tuple

from core.linguistic.contracts import Reading

# ── closed classes: "form[,form] lemma POS features" ─────────────────────────
_CLOSED = """
il,lo il DET ms|la il DET fs|l' il DET s|i,gli il DET mp|le il DET fp|cos',cosa cosa PRON|qualcun qualcuno PRON s|colui colui PRON ms|colei colui PRON fs|coloro colui PRON p
gran grande ADJ s|buon buono ADJ ms|bel bello ADJ ms|tal tale ADJ s|miglior migliore ADJ s|maggior maggiore ADJ s|peggior peggiore ADJ s
pur pure ADV|ancor ancora ADV|fin fino ADV|ove dove SCONJ|fintanto finché SCONJ|nonché,nonchè nonché CCONJ|accanto accanto ADV|assieme insieme ADV|giù giù ADV|su su ADV
addirittura addirittura ADV|peraltro peraltro ADV|oggigiorno oggigiorno ADV|sovente sovente ADV|innanzi innanzi ADV|intanto intanto ADV|quantomeno quantomeno ADV|pressoché,pressochè pressoché ADV|perlopiù perlopiù ADV|dapprima dapprima ADV|dapprincipio dapprincipio ADV|grazie grazie ADV|gratis gratis ADV|super super ADV
un,uno uno DET ms|una,un' uno DET fs
questo questo DET,PRON ms|questa questo DET,PRON fs|quest' questo DET s|questi questo DET,PRON mp|queste questo DET,PRON fp
quel quello DET ms|quello quello DET,PRON ms|quella quello DET,PRON fs|quell' quello DET s|quei,quegli quello DET mp|quelli quello PRON mp|quelle quello DET,PRON fp
mio mio DET ms|mia mio DET fs|miei mio DET mp|mie mio DET fp|tuo tuo DET ms|tua tuo DET fs|tuoi tuo DET mp|tue tuo DET fp
suo suo DET ms|sua suo DET fs|suoi suo DET mp|sue suo DET fp|nostro nostro DET ms|nostra nostro DET fs|nostri nostro DET mp|nostre nostro DET fp
vostro vostro DET ms|vostra vostro DET fs|vostri vostro DET mp|vostre vostro DET fp|loro loro DET,PRON p
ogni ogni DET s|qualche qualche DET s|qualsiasi qualsiasi DET s|qualunque qualunque DET s|entrambi entrambi DET,PRON mp|entrambe entrambi DET,PRON fp|ambedue ambedue DET p
alcun alcuno DET ms|alcuno alcuno DET,PRON ms|alcuna alcuno DET,PRON fs|alcuni alcuno DET,PRON mp|alcune alcuno DET,PRON fp
nessun nessuno DET ms|nessuno nessuno DET,PRON ms|nessuna nessuno DET,PRON fs|nessun' nessuno DET fs
ciascun ciascuno DET ms|ciascuno ciascuno DET,PRON ms|ciascuna ciascuno DET,PRON fs|ognuno ognuno PRON ms|ognuna ognuno PRON fs
molto molto ADV,DET,PRON ms|molta molto DET fs|molti molto DET,PRON mp|molte molto DET,PRON fp|poco poco ADV,DET ms|po' poco ADV|poca poco DET fs|pochi poco DET,PRON mp|poche poco DET,PRON fp
tanto tanto ADV,DET ms|tanta tanto DET fs|tanti tanto DET,PRON mp|tante tanto DET,PRON fp|troppo troppo ADV,DET ms|troppa troppo DET fs|troppi troppo DET,PRON mp|troppe troppo DET,PRON fp
tutto tutto DET,PRON ms|tutta tutto DET fs|tutti tutto DET,PRON mp|tutte tutto DET,PRON fp|tutt' tutto DET s|parecchi parecchio DET,PRON mp|parecchie parecchio DET,PRON fp|parecchio parecchio ADV,DET ms
quanto quanto ADV,DET,PRON ms|quanta quanto DET fs|quanti quanto DET,PRON mp|quante quanto DET,PRON fp|tale tale DET s|tali tale DET p
quale quale DET,PRON s|qual quale DET,PRON s|quali quale DET,PRON p|che che PRON,SCONJ,DET|cui cui PRON|chi chi PRON s|chiunque chiunque PRON s
certi certo DET mp|certe certo DET fp|diversi diverso DET,ADJ mp|diverse diverso DET,ADJ fp|vari vario DET,ADJ mp|varie vario DET,ADJ fp
io io PRON s1|tu tu PRON s2|lui,egli lui PRON ms3|lei,ella lei PRON fs3|esso esso PRON ms3|essa esso PRON fs3|noi noi PRON p1|voi voi PRON p2|essi esso PRON mp3|esse esso PRON fp3
mi,me mi PRON s1|ti,te ti PRON s2|ci,ce ci PRON p1|vi,ve vi PRON p2|si,sé,s' si PRON 3|ne,n' ne PRON|m' mi PRON s1|t' ti PRON s2|c' ci PRON|v' vi PRON
lo lo PRON ms3|la lo PRON fs3|li lo PRON mp3|le lo PRON fp3|gli gli PRON ms3|l' lo PRON s3|glielo,gliela,glieli,gliele,gliene gli PRON 3
ciò ciò PRON ms|qualcosa qualcosa PRON ms|qualcuno qualcuno PRON ms|qualcuna qualcuno PRON fs|nulla,niente niente PRON ms|altro altro ADJ,PRON ms|altra altro ADJ,PRON fs|altri altro ADJ,PRON mp|altre altro ADJ,PRON fp|uno uno PRON ms|una uno PRON fs
di,d' di ADP|a,ad a ADP|da da ADP|in in ADP|con con ADP|su su ADP,ADV|per per ADP|tra,fra tra ADP|col con ADP ms|coi con ADP mp
senza senza ADP|verso verso ADP|durante durante ADP|mediante mediante ADP|tramite tramite ADP|attraverso attraverso ADP|secondo secondo ADP|contro contro ADP|entro entro ADP|oltre oltre ADP,ADV|presso presso ADP|lungo lungo ADP|eccetto eccetto ADP|salvo salvo ADP|tranne tranne ADP|nonostante nonostante ADP,SCONJ|sotto sotto ADP,ADV|sopra sopra ADP,ADV|dopo dopo ADP,ADV|dentro dentro ADP,ADV|dietro dietro ADP,ADV|fino,sino fino ADP|circa circa ADV
e,ed e CCONJ|o,od o CCONJ|oppure oppure CCONJ|ovvero ovvero CCONJ|ossia ossia CCONJ|cioè cioè CCONJ|ma ma CCONJ|però però CCONJ|bensì bensì CCONJ|né né CCONJ|sia sia CCONJ|eppure eppure CCONJ
se se SCONJ|perché perché SCONJ,ADV|poiché poiché SCONJ|quando quando SCONJ,ADV|mentre mentre SCONJ|affinché affinché SCONJ|sebbene sebbene SCONJ|benché benché SCONJ|qualora qualora SCONJ|finché finché SCONJ|giacché giacché SCONJ|siccome siccome SCONJ|purché purché SCONJ|come come ADP,SCONJ,ADV|dove,dov' dove ADV,PRON|anziché anziché SCONJ|laddove laddove SCONJ|com' come ADV|affinchè affinché SCONJ|perchè perché SCONJ|poichè poiché SCONJ
non non ADV|più più ADV|meno meno ADV|già già ADV|ancora ancora ADV|sempre sempre ADV|mai mai ADV|spesso spesso ADV|talvolta talvolta ADV|ora ora ADV|adesso adesso ADV|oggi oggi ADV|ieri ieri ADV|domani domani ADV|poi poi ADV|prima prima ADV|subito subito ADV|presto presto ADV|tardi tardi ADV|qui,qua qui ADV|là,lì là ADV|ovunque ovunque ADV|anche,anch' anche ADV|pure pure ADV|perfino,persino persino ADV|solo solo ADV|soltanto soltanto ADV|proprio proprio ADV,DET ms|quasi quasi ADV|bene,ben bene ADV|male male ADV|meglio meglio ADV|peggio peggio ADV|così così ADV|invece invece ADV|inoltre inoltre ADV|infatti infatti ADV|quindi quindi ADV|dunque dunque ADV|pertanto pertanto ADV|perciò perciò ADV|tuttavia tuttavia ADV|infine infine ADV|insomma insomma ADV|forse forse ADV|magari magari ADV|almeno almeno ADV|davvero davvero ADV|piuttosto piuttosto ADV|insieme insieme ADV|via via ADV|fuori fuori ADV|avanti avanti ADV|davanti davanti ADV|indietro indietro ADV|intorno,attorno intorno ADV|vicino vicino ADV|lontano lontano ADV|altrove altrove ADV|altrimenti altrimenti ADV|ecco ecco ADV|nemmeno,neppure,neanche nemmeno ADV|innanzitutto innanzitutto ADV|dapprima dapprima ADV|finora finora ADV|tuttora tuttora ADV|allora allora ADV|anzi anzi ADV|comunque comunque ADV|ormai ormai ADV|appena appena ADV|sì sì ADV|no no ADV|assai assai ADV|abbastanza abbastanza ADV|purtroppo purtroppo ADV|soprattutto soprattutto ADV|oltretutto oltretutto ADV|nondimeno nondimeno ADV|altresì altresì ADV|dappertutto dappertutto ADV|ecc,ecc. eccetera ADV|eccetera eccetera ADV|ovviamente ovviamente ADV|apposta apposta ADV|affatto affatto ADV|cioè cioè CCONJ|po' poco ADV
due due NUM p|tre tre NUM p|quattro quattro NUM p|cinque cinque NUM p|sei sei NUM p|sette sette NUM p|otto otto NUM p|nove nove NUM p|dieci dieci NUM p|undici undici NUM p|dodici dodici NUM p|tredici tredici NUM p|quattordici quattordici NUM p|quindici quindici NUM p|sedici sedici NUM p|venti venti NUM p|trenta trenta NUM p|quaranta quaranta NUM p|cinquanta cinquanta NUM p|sessanta sessanta NUM p|settanta settanta NUM p|ottanta ottanta NUM p|novanta novanta NUM p|cento cento NUM p|mille mille NUM p|mila mila NUM p|duemila duemila NUM p|zero zero NUM s
primo primo ADJ ms|prima primo ADJ fs|primi primo ADJ mp|prime primo ADJ fp|secondo secondo ADJ ms|seconda secondo ADJ fs|secondi secondo ADJ mp|seconde secondo ADJ fp|terzo terzo ADJ ms|terza terzo ADJ fs|quarto quarto ADJ ms|quarta quarto ADJ fs|quinto quinto ADJ ms|quinta quinto ADJ fs|ultimo ultimo ADJ ms|ultima ultimo ADJ fs|ultimi ultimo ADJ mp|ultime ultimo ADJ fp|solo solo ADJ ms|sola solo ADJ fs|soli solo ADJ mp|sole solo ADJ fp
oh,ah,eh,ehi,beh,boh oh INTJ|ciao ciao INTJ
"""
#: Prepositions fused with the article.
_FUSED = {"di": "de", "a": "a", "da": "da", "in": "ne", "su": "su"}
_FUSED_ENDINGS = (("l", "ms"), ("llo", "ms"), ("lla", "fs"), ("i", "mp"), ("gli", "mp"), ("lle", "fp"), ("ll'", "s"))

# ── verbs ────────────────────────────────────────────────────────────────────
_ENDINGS = {
    # present 1s 2s 3s 1p 2p 3p; subjunctive s, 3p; participle; thematic vowel
    "are": (("o", "i", "a", "iamo", "ate", "ano"), "i", "ino", "at", "a", "er"),
    "ere": (("o", "i", "e", "iamo", "ete", "ono"), "a", "ano", "ut", "e", "er"),
    "ire": (("o", "i", "e", "iamo", "ite", "ono"), "a", "ano", "it", "i", "ir"),
}
#: Verbs in -ire that do not take -isc-.
_PLAIN_IRE = frozenset("""aprire coprire scoprire ricoprire riscoprire offrire soffrire dormire sentire consentire
acconsentire dissentire risentire partire ripartire servire asservire seguire eseguire inseguire perseguire proseguire
conseguire susseguire vestire rivestire investire travestire avvertire divertire convertire invertire pervertire
sovvertire bollire fuggire sfuggire rifuggire pentire mentire cucire nutrire tossire inghiottire assorbire applaudire
salire risalire assalire morire udire uscire riuscire venire empire riempire compiere""".split())
#: Intransitive verbs whose compound tenses use "essere": "è nato" is not a passive.
WITH_ESSERE = frozenset("""nascere rinascere andare venire arrivare partire ripartire entrare rientrare uscire riuscire salire risalire
scendere cadere scadere decadere accadere morire diventare divenire rimanere restare stare essere crescere accrescere sparire
scomparire apparire comparire succedere avvenire intervenire pervenire provenire sopravvenire tornare ritornare costare
piacere dispiacere bastare durare esistere sembrare parere risultare dipendere derivare emergere sorgere insorgere passare
trascorrere evolvere fuggire sfuggire scappare giungere sopraggiungere affluire confluire fallire aumentare diminuire
migliorare peggiorare cambiare scoppiare esplodere scaturire affiorare svanire guarire invecchiare ammontare equivalere
occorrere convenire capitare toccare mancare servire valere prevalere sopravvivere vivere correre accorrere ricorrere
incorrere subentrare svenire finire terminare cominciare iniziare proseguire continuare atterrare decollare sbarcare
approdare annegare affondare ingrassare dimagrire impazzire arrossire bruciare gelare sfociare sboccare""".split())
#: irregular verb: exceptions to the regular paradigm. io = stem of "io"/"loro" and
#: of the subjunctive, tu/lui = whole forms, rem = strong stem of the past, pp =
#: participle, fut = stem of future and conditional, stem = stem of the other forms.
_IRREGULAR = """
porre stem=pon io=pong rem=pos pp=posto fut=porr
trarre stem=tra io=tragg tu=trai lui=trae rem=trass pp=tratto fut=trarr ger=traendo impf=trae
durre stem=duc rem=duss pp=dotto fut=durr
tenere io=teng tu=tieni lui=tiene rem=tenn pp=tenuto fut=terr
venire io=veng tu=vieni lui=viene rem=venn pp=venuto fut=verr
rimanere io=rimang rem=rimas pp=rimasto fut=rimarr
valere io=valg rem=vals pp=valso fut=varr
salire io=salg
cogliere io=colg rem=cols pp=colto
togliere io=tolg rem=tols pp=tolto
sciogliere io=sciolg rem=sciols pp=sciolto
scegliere io=scelg rem=scels pp=scelto
spegnere io=speng rem=spens pp=spento
prendere rem=pres pp=preso
rendere rem=res pp=reso
tendere rem=tes pp=teso
scendere rem=sces pp=sceso
spendere rem=spes pp=speso
pendere rem=pes pp=peso
fendere rem=fes pp=feso
accendere rem=acces pp=acceso
fondere rem=fus pp=fuso
nascondere rem=nascos pp=nascosto
rispondere rem=rispos pp=risposto
chiedere rem=chies pp=chiesto
chiudere rem=chius pp=chiuso
cludere rem=clus pp=cluso
ludere rem=lus pp=luso
ridere rem=ris pp=riso
dividere rem=divis pp=diviso
cidere rem=cis pp=ciso
vadere rem=vas pp=vaso
suadere rem=suas pp=suaso
plodere rem=plos pp=ploso
rodere rem=ros pp=roso
perdere rem=pers pp=perso
correre rem=cors pp=corso
mordere rem=mors pp=morso
spargere rem=spars pp=sparso
mergere rem=mers pp=merso
porgere rem=pors pp=porto
sorgere rem=sors pp=sorto
accorgere rem=accors pp=accorto
volgere rem=vols pp=volto
solvere rem=sols pp=solto
evolvere pp=evoluto
vincere rem=vins pp=vinto
spingere rem=spins pp=spinto
stringere rem=strins pp=stretto
pingere rem=pins pp=pinto
tingere rem=tins pp=tinto
fingere rem=fins pp=finto
cingere rem=cins pp=cinto
piangere rem=pians pp=pianto
giungere rem=giuns pp=giunto
ungere rem=uns pp=unto
pungere rem=puns pp=punto
stinguere rem=stins pp=stinto
dirigere rem=diress pp=diretto
redigere rem=redass pp=redatto
esigere pp=esatto
leggere rem=less pp=letto
reggere rem=ress pp=retto
correggere rem=corress pp=corretto
proteggere rem=protess pp=protetto
friggere rem=friss pp=fritto
figgere rem=fiss pp=fitto
struggere rem=struss pp=strutto
primere rem=press pp=presso
scuotere rem=scoss pp=scosso
muovere rem=moss pp=mosso
cuocere rem=coss pp=cotto
cutere rem=cuss pp=cusso
mettere rem=mis pp=messo
nettere pp=nesso
flettere pp=flesso
rompere rem=rupp pp=rotto
cedere+con rem=concess pp=concesso inf=concedere
succedere rem=success pp=successo
scrivere rem=scriss pp=scritto
vivere rem=viss pp=vissuto fut=vivr
cadere rem=cadd fut=cadr
vedere rem=vid pp=visto pp2=veduto fut=vedr
provvedere rem=provvid pp=provveduto
sedere io=sied tu=siedi lui=siede loro=siedono
possedere io=possied tu=possiedi lui=possiede loro=possiedono
piacere io=piacci rem=piacqu pp=piaciuto
tacere io=tacci rem=tacqu pp=taciuto
giacere io=giacci rem=giacqu pp=giaciuto
nascere rem=nacqu pp=nato
conoscere rem=conobb pp=conosciuto
crescere rem=crebb pp=cresciuto
sistere pp=sistito
sumere rem=suns pp=sunto
stituire+x pp=stituito
aprire pp=aperto
coprire pp=coperto
offrire pp=offerto
soffrire pp=sofferto
parire io=pai rem=parv pp=parso
morire io=muoi tu=muori lui=muore loro=muoiono pp=morto
udire io=od tu=odi lui=ode loro=odono
uscire io=esc tu=esci lui=esce loro=escono
riuscire io=riesc tu=riesci lui=riesce loro=riescono
riempire io=riempi tu=riempi lui=riempie loro=riempiono
compiere io=compi tu=compi lui=compie loro=compiono pp=compiuto
bere stem=bev rem=bevv pp=bevuto fut=berr
ledere rem=les pp=leso
"""
#: Whole paradigms that follow no pattern: person forms 1s 2s 3s 1p 2p 3p.
_FULL = """
essere ind.pres sono sei è siamo siete sono
essere ind.impf ero eri era eravamo eravate erano
essere ind.past fui fosti fu fummo foste furono
essere ind.fut sarò sarai sarà saremo sarete saranno
essere cnd.pres sarei saresti sarebbe saremmo sareste sarebbero
essere sub.pres sia sia sia siamo siate siano
essere sub.impf fossi fossi fosse fossimo foste fossero
essere other essere essendo stato,stata,stati,state
avere ind.pres ho hai ha abbiamo avete hanno
avere ind.impf avevo avevi aveva avevamo avevate avevano
avere ind.past ebbi avesti ebbe avemmo aveste ebbero
avere ind.fut avrò avrai avrà avremo avrete avranno
avere cnd.pres avrei avresti avrebbe avremmo avreste avrebbero
avere sub.pres abbia abbia abbia abbiamo abbiate abbiano
avere sub.impf avessi avessi avesse avessimo aveste avessero
avere other avere avendo avuto,avuta,avuti,avute
potere ind.pres posso puoi può possiamo potete possono
potere ind.impf potevo potevi poteva potevamo potevate potevano
potere ind.past potei potesti poté potemmo poteste poterono
potere ind.fut potrò potrai potrà potremo potrete potranno
potere cnd.pres potrei potresti potrebbe potremmo potreste potrebbero
potere sub.pres possa possa possa possiamo possiate possano
potere sub.impf potessi potessi potesse potessimo poteste potessero
potere other potere potendo potuto,potuta,potuti,potute
dovere ind.pres devo devi deve dobbiamo dovete devono
dovere ind.impf dovevo dovevi doveva dovevamo dovevate dovevano
dovere ind.past dovetti dovesti dovette dovemmo doveste dovettero
dovere ind.fut dovrò dovrai dovrà dovremo dovrete dovranno
dovere cnd.pres dovrei dovresti dovrebbe dovremmo dovreste dovrebbero
dovere sub.pres debba debba debba dobbiamo dobbiate debbano
dovere sub.impf dovessi dovessi dovesse dovessimo doveste dovessero
dovere other dovere dovendo dovuto,dovuta,dovuti,dovute
volere ind.pres voglio vuoi vuole vogliamo volete vogliono
volere ind.impf volevo volevi voleva volevamo volevate volevano
volere ind.past volli volesti volle volemmo voleste vollero
volere ind.fut vorrò vorrai vorrà vorremo vorrete vorranno
volere cnd.pres vorrei vorresti vorrebbe vorremmo vorreste vorrebbero
volere sub.pres voglia voglia voglia vogliamo vogliate vogliano
volere sub.impf volessi volessi volesse volessimo voleste volessero
volere other volere volendo voluto,voluta,voluti,volute
sapere ind.pres so sai sa sappiamo sapete sanno
sapere ind.impf sapevo sapevi sapeva sapevamo sapevate sapevano
sapere ind.past seppi sapesti seppe sapemmo sapeste seppero
sapere ind.fut saprò saprai saprà sapremo saprete sapranno
sapere cnd.pres saprei sapresti saprebbe sapremmo sapreste saprebbero
sapere sub.pres sappia sappia sappia sappiamo sappiate sappiano
sapere sub.impf sapessi sapessi sapesse sapessimo sapeste sapessero
sapere other sapere sapendo saputo,saputa,saputi,sapute
dare ind.pres do dai dà diamo date danno
dare ind.impf davo davi dava davamo davate davano
dare ind.past diedi desti diede demmo deste diedero
dare ind.fut darò darai darà daremo darete daranno
dare cnd.pres darei daresti darebbe daremmo dareste darebbero
dare sub.pres dia dia dia diamo diate diano
dare sub.impf dessi dessi desse dessimo deste dessero
dare other dare dando dato,data,dati,date
stare ind.pres sto stai sta stiamo state stanno
stare ind.impf stavo stavi stava stavamo stavate stavano
stare ind.past stetti stesti stette stemmo steste stettero
stare ind.fut starò starai starà staremo starete staranno
stare cnd.pres starei staresti starebbe staremmo stareste starebbero
stare sub.pres stia stia stia stiamo stiate stiano
stare sub.impf stessi stessi stesse stessimo steste stessero
stare other stare stando stato,stata,stati,state
andare ind.pres vado vai va andiamo andate vanno
andare ind.impf andavo andavi andava andavamo andavate andavano
andare ind.past andai andasti andò andammo andaste andarono
andare ind.fut andrò andrai andrà andremo andrete andranno
andare cnd.pres andrei andresti andrebbe andremmo andreste andrebbero
andare sub.pres vada vada vada andiamo andiate vadano
andare sub.impf andassi andassi andasse andassimo andaste andassero
andare other andare andando andato,andata,andati,andate
fare ind.pres faccio fai fa facciamo fate fanno
fare ind.impf facevo facevi faceva facevamo facevate facevano
fare ind.past feci facesti fece facemmo faceste fecero
fare ind.fut farò farai farà faremo farete faranno
fare cnd.pres farei faresti farebbe faremmo fareste farebbero
fare sub.pres faccia faccia faccia facciamo facciate facciano
fare sub.impf facessi facessi facesse facessimo faceste facessero
fare other fare facendo fatto,fatta,fatti,fatte
dire ind.pres dico dici dice diciamo dite dicono
dire ind.impf dicevo dicevi diceva dicevamo dicevate dicevano
dire ind.past dissi dicesti disse dicemmo diceste dissero
dire ind.fut dirò dirai dirà diremo direte diranno
dire cnd.pres direi diresti direbbe diremmo direste direbbero
dire sub.pres dica dica dica diciamo diciate dicano
dire sub.impf dicessi dicessi dicesse dicessimo diceste dicessero
dire other dire dicendo detto,detta,detti,dette
"""
#: Compounds of the full paradigms: prefix before the simple verb.
_FULL_COMPOUNDS = {"fare": ("soddis", "dis", "ri", "contraf", "sopraf", "lique", "stupe", "assue"),
                   "dire": ("contrad", "pre", "dis", "male", "bene", "inter", "ri"),
                   "avere": ("ri",), "dare": ("ri",)}
#: Auxiliaries and modals of Italian.
AUXILIARIES = frozenset(("essere", "avere"))
MODALS = {"potere": "POSSIBILITY", "dovere": "OBLIGATION", "volere": "INTENTION"}
_ENCLITICS = ("gliele", "glielo", "gliela", "glieli", "gliene", "sene", "selo", "sela", "cene", "melo", "mela", "telo",
              "tela", "velo", "lo", "la", "li", "le", "ne", "ci", "vi", "mi", "ti", "si", "gli")
PERSONS = (("1", "s"), ("2", "s"), ("3", "s"), ("1", "p"), ("2", "p"), ("3", "p"))
Form = Tuple[str, str, str, str, str, str]  # form, mood, tense, person, gender, number


def _table() -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    for line in _IRREGULAR.strip().splitlines():
        name, *parts = line.split()
        out[name] = dict(p.split("=", 1) for p in parts)
    return out


_IRREGULAR_TABLE = _table()
_STRESSED_I = frozenset("inviare rinviare avviare riavviare deviare sviare spiare sciare ampliare".split())


def _exceptions(infinitive: str) -> Dict[str, str]:
    """The irregular model a verb follows: "comporre" follows "porre"."""
    if infinitive == "concedere":
        return _IRREGULAR_TABLE["cedere+con"]
    found = ""
    for model in _IRREGULAR_TABLE:
        if infinitive.endswith(model) and len(model) > len(found) and "+" not in model:
            found = model
    if not found:
        return {}
    prefix = infinitive[: len(infinitive) - len(found)]
    parts = _IRREGULAR_TABLE[found]
    return {k: ",".join(prefix + x for x in v.split(",")) for k, v in parts.items()}


def _join(stem: str, ending: str, conjugation: str) -> str:
    """Spelling of Italian: cercare, cerchi; mangiare, mangi; studiare, studi."""
    if conjugation == "are" and ending[:1] in "ie":
        if stem.endswith(("c", "g")):
            return stem + "h" + ending
        if stem.endswith(("ci", "gi", "sci", "gli")):
            return stem[:-1] + ending
    if stem.endswith("i") and ending.startswith("i"):
        return stem + ending[1:]
    return stem + ending


def _participle(base: str) -> Iterator[Form]:
    root = base[:-1]
    for ending, gender, number in (("o", "m", "s"), ("a", "f", "s"), ("i", "m", "p"), ("e", "f", "p")):
        form = root + ending
        if ending == "i" and root.endswith("i"):
            form = root
        yield form, "part", "past", "", gender, number


def conjugate(infinitive: str) -> List[Form]:
    """Every form of a verb, with what each one says."""
    if infinitive in _FULL_TABLE:
        return _FULL_TABLE[infinitive]
    x = _exceptions(infinitive)
    conjugation = "ere" if infinitive.endswith(("rre", "ere")) or infinitive == "bere" else infinitive[-3:]
    if conjugation not in _ENDINGS:
        return []
    present, sub, sub3p, part, vowel, future = _ENDINGS[conjugation]
    stem = x.get("stem") or infinitive[:-3]
    if infinitive.endswith("durre"):
        stem = infinitive[:-5] + "duc"
    isc = conjugation == "ire" and infinitive not in _PLAIN_IRE and "io" not in x and not infinitive.endswith(
        ("venire", "salire", "seguire", "sentire", "vertire", "vestire", "coprire", "parire"))
    j = lambda e, s=stem: _join(s, e, conjugation)  # noqa: E731
    out: List[Form] = []

    def add(form: str, mood: str, tense: str, person: str = "", number: str = "") -> None:
        out.append((form, mood, tense, person, "", number))

    io = x.get("io", "").split(",")[0]
    first = (io + "o") if io else (stem + "isco" if isc else j(present[0]))
    forms = [first,
             x.get("tu") or (stem + "isci" if isc else j(present[1])),
             x.get("lui") or (stem + "isce" if isc else j(present[2])),
             j(present[3]), j(present[4]),
             x.get("loro") or ((io + "ono") if io and conjugation != "are" else
                               stem + "iscono" if isc else j(present[5]))]
    if infinitive.endswith(("piacere", "tacere", "giacere")):
        forms[3] = stem + "ciamo"
    if x.get("stem") and infinitive.endswith("trarre"):
        forms[3:5] = [stem + "iamo", stem + "ete"]
    for (person, number), form in zip(PERSONS, forms):
        add(form, "ind", "pres", person, number)
    stem_sub = io or (stem + "isc" if isc else stem)
    single = _join(stem_sub, sub, conjugation)
    for person in "123":
        add(single, "sub", "pres", person, "s")
    add(j("iamo"), "sub", "pres", "1", "p")
    add(j("iate"), "sub", "pres", "2", "p")
    add(_join(stem_sub, sub3p, conjugation), "sub", "pres", "3", "p")
    add(forms[2] if conjugation == "are" else forms[1], "imp", "pres", "2", "s")
    add(forms[4], "imp", "pres", "2", "p")
    past = x.get("impf") or stem + vowel
    for (person, number), e in zip(PERSONS, ("vo", "vi", "va", "vamo", "vate", "vano")):
        add(past + e, "ind", "impf", person, number)
    for (person, number), e in zip(PERSONS, ("ssi", "ssi", "sse", "ssimo", "ste", "ssero")):
        add(past + e, "sub", "impf", person, number)
    strong = x.get("rem", "")
    if strong:
        remote = [strong + "i", past + "sti", strong + "e", past + "mmo", past + "ste", strong + "ero"]
    elif conjugation == "are":
        remote = [stem + e for e in ("ai", "asti", "ò", "ammo", "aste", "arono")]
    elif conjugation == "ere":
        remote = [stem + e for e in ("ei", "esti", "é", "emmo", "este", "erono")]
        for form, person, number in ((stem + "etti", "1", "s"), (stem + "ette", "3", "s"), (stem + "ettero", "3", "p")):
            add(form, "ind", "past", person, number)
    else:
        remote = [stem + e for e in ("ii", "isti", "ì", "immo", "iste", "irono")]
    for (person, number), form in zip(PERSONS, remote):
        add(form, "ind", "past", person, number)
    fut = x.get("fut") or j(future)
    for (person, number), e in zip(PERSONS, ("ò", "ai", "à", "emo", "ete", "anno")):
        add(fut + e, "ind", "fut", person, number)
    for (person, number), e in zip(PERSONS, ("ei", "esti", "ebbe", "emmo", "este", "ebbero")):
        add(fut + e, "cnd", "pres", person, number)
    if infinitive in _STRESSED_I:  # "tu invii", not "invi"
        add(stem + "i", "ind", "pres", "2", "s")
        for person in "123":
            add(stem + "i", "sub", "pres", person, "s")
        add(stem + "ino", "sub", "pres", "3", "p")
    add(infinitive, "inf", "pres")
    add(x.get("ger") or stem + ("ando" if conjugation == "are" else "endo"), "ger", "pres")
    participles = [x[k] for k in ("pp", "pp2") if k in x] or [stem + part + "o"]
    if not x.get("pp") and infinitive.endswith(("scere", "cere")) and conjugation == "ere":
        participles = [stem + "iuto"]
    for base in participles:
        out.extend(_participle(base))
    return out


def _full_table() -> Dict[str, List[Form]]:
    out: Dict[str, List[Form]] = {}
    for line in _FULL.strip().splitlines():
        verb, kind, *forms = line.split()
        entry = out.setdefault(verb, [])
        if kind == "other":
            entry.append((forms[0], "inf", "pres", "", "", ""))
            entry.append((forms[1], "ger", "pres", "", "", ""))
            entry.extend((f, "part", "past", "", g, n) for f, (g, n) in zip(
                forms[2].split(","), (("m", "s"), ("f", "s"), ("m", "p"), ("f", "p"))))
            continue
        mood, tense = kind.split(".")
        entry.extend((f, mood, tense, p, "", n) for f, (p, n) in zip(forms, PERSONS))
    for f, verb in (("sii", "essere"), ("siate", "essere"), ("abbi", "avere"), ("abbiate", "avere"),
                    ("fa'", "fare"), ("di'", "dire"), ("da'", "dare"), ("va'", "andare"), ("sta'", "stare")):
        out[verb].append((f, "imp", "pres", "2", "", "p" if f.endswith("te") else "s"))
    for f, verb, person, number in (("vuol", "volere", "3", "s"), ("han", "avere", "3", "p"), ("dan", "dare", "3", "p"),
                                    ("dì", "dire", "2", "s"), ("fa", "fare", "3", "s")):
        out[verb].append((f, "ind", "pres", person, "", number))
    for simple, prefixes in _FULL_COMPOUNDS.items():
        for prefix in prefixes:
            out[prefix + simple] = [(prefix + f, *rest) for f, *rest in out[simple]]
    out["soddisfare"] += [("soddisf" + e, "ind", "pres", p, "", n) for e, (p, n) in zip(("o", "i", "a", "", "", "ano"), PERSONS) if e]
    return out


_FULL_TABLE: Dict[str, List[Form]] = _full_table()


#: Infinitives that lose their last vowel: "aver fatto", "poter usare".
TRUNCATED = {v[:-1]: v for v in ("avere", "essere", "fare", "potere", "dovere", "volere", "sapere", "dare", "stare", "dire",
                                 "venire", "andare", "tenere", "mettere", "prendere", "vedere")}


def with_enclitic(form: str) -> Iterator[Tuple[str, str]]:
    """"usarlo" -> ("usare", "lo"), "facendone" -> ("facendo", "ne"), "ricordatevi" -> ("ricordate", "vi")."""
    for clitic in _ENCLITICS:
        rest = form[: -len(clitic)]
        if not form.endswith(clitic) or len(rest) < 3:
            continue
        if rest.endswith(("ar", "er", "ir")):
            yield rest + "e", clitic
        elif rest.endswith(("por", "dur", "trar")):
            yield rest + "re", clitic
        elif len(rest) > 4 and rest.endswith(("ando", "endo", "iamo", "ate", "ete", "ite", "ato", "uto", "ito")):
            yield rest, clitic


@lru_cache(maxsize=1)
def closed_words() -> Dict[str, Tuple[Reading, ...]]:
    out: Dict[str, List[Reading]] = {}

    def keep(form: str, lemma: str, pos: str, feats: str) -> None:
        reading = Reading(lemma, pos, next((c for c in feats if c in "mf"), ""), next((c for c in feats if c in "sp"), ""),
                          next((c for c in feats if c in "123"), ""), source="closed")
        if reading not in out.setdefault(form, []):
            out[form].append(reading)

    for entry in _CLOSED.replace("\n", "|").split("|"):
        if entry.strip():
            forms, lemma, tags, *feats = entry.split()
            for form in forms.split(","):
                for pos in tags.split(","):
                    keep(form, lemma, pos, feats[0] if feats else "")
    for preposition, root in _FUSED.items():
        for ending, feats in _FUSED_ENDINGS:
            keep(root + ending, preposition, "ADP", feats)
            if preposition == "di" and ending != "ll'":
                keep(root + ending, "di", "DET", feats)   # partitive: "dei programmi"
    return {form: tuple(readings) for form, readings in out.items()}


# ── nouns and adjectives ─────────────────────────────────────────────────────
_INVARIABLE_ENDINGS = ("à", "ù", "ò", "é", "è", "ì", "si", "ie")


def plural_of(lemma: str, gender: str) -> str:
    """The regular plural of a singular form."""
    if lemma.endswith(_INVARIABLE_ENDINGS) and not lemma.endswith(("moglie",)) or lemma[-1:] not in "aeio":
        return lemma
    if lemma.endswith("ista") and gender == "f":
        return lemma[:-1] + "e"
    if lemma.endswith("a"):
        if gender == "m":
            return lemma[:-1] + ("hi" if lemma.endswith(("ca", "ga")) else "i")
        if lemma.endswith(("ca", "ga")):
            return lemma[:-1] + "he"
        if lemma.endswith(("cia", "gia")) and lemma[-4:-3] not in "aeiou":
            return lemma[:-2] + "e"
        return lemma[:-1] + "e"
    if lemma.endswith("o"):
        if lemma.endswith("io"):
            return lemma[:-1]
        if lemma.endswith(("co", "go")):
            soft = (lemma.endswith("co") and lemma[-3:-2] in "aeiou" and len(lemma) > 4 and
                    lemma[-3:-2] == "i") or lemma.endswith(("amico", "ologo"))
            return lemma[:-1] + ("i" if soft else "hi")
        return lemma[:-1] + "i"
    if lemma.endswith("e"):
        return lemma[:-1] + "i"
    return lemma


def adjective_forms(lemma: str, plural: str = "") -> Iterator[Tuple[str, str, str]]:
    """(form, gender, number) of an adjective. ``plural``: the masculine one, when no rule gives it."""
    if lemma.endswith("o"):
        yield lemma, "m", "s"
        yield lemma[:-1] + "a", "f", "s"
        yield plural or plural_of(lemma, "m"), "m", "p"
        yield plural_of(lemma[:-1] + "a", "f"), "f", "p"
    elif lemma.endswith("ista"):
        yield lemma, "", "s"
        yield lemma[:-1] + "i", "m", "p"
        yield lemma[:-1] + "e", "f", "p"
    elif lemma.endswith("e"):
        yield lemma, "", "s"
        yield lemma[:-1] + "i", "", "p"
    else:
        yield lemma, "", ""


def singulars_of(form: str) -> Iterator[Tuple[str, str]]:
    """(possible singular, gender) of a form that looks like a plural."""
    if form.endswith("chi"):
        yield form[:-2] + "o", "m"
        yield form[:-2] + "a", "m"
    elif form.endswith("ghi"):
        yield form[:-2] + "o", "m"
    elif form.endswith(("che", "ghe")):
        yield form[:-2] + "a", "f"
    elif form.endswith("i"):
        yield form[:-1] + "o", "m"
        yield form[:-1] + "e", ""
        yield form + "o", "m"
        yield form[:-1] + "a", "m"
    elif form.endswith("e"):
        yield form[:-1] + "a", "f"
        if form.endswith(("ce", "ge")):
            yield form[:-1] + "ia", "f"


#: ending -> (part of speech, gender) of words nobody has listed.
SUFFIXES: Tuple[Tuple[str, str, str], ...] = (
    ("zione", "NOUN", "f"), ("sione", "NOUN", "f"), ("gione", "NOUN", "f"), ("tà", "NOUN", "f"), ("tù", "NOUN", "f"),
    ("mento", "NOUN", "m"), ("ismo", "NOUN", "m"), ("tore", "NOUN", "m"), ("trice", "NOUN", "f"), ("tura", "NOUN", "f"),
    ("anza", "NOUN", "f"), ("enza", "NOUN", "f"), ("ezza", "NOUN", "f"), ("aggio", "NOUN", "m"), ("gramma", "NOUN", "m"),
    ("ema", "NOUN", "m"), ("logia", "NOUN", "f"), ("grafia", "NOUN", "f"), ("ista", "NOUN", ""), ("iera", "NOUN", "f"),
    ("mente", "ADV", ""), ("abile", "ADJ", ""), ("ibile", "ADJ", ""), ("ale", "ADJ", ""), ("are", "ADJ", ""),
    ("ico", "ADJ", "m"), ("ivo", "ADJ", "m"), ("oso", "ADJ", "m"), ("ario", "ADJ", "m"), ("ante", "ADJ", ""), ("ente", "ADJ", ""),
)
