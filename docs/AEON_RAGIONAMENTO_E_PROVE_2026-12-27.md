# AEON: ragionamento e prove (27 dicembre 2026)

Richiesta: «AEON — Knowledge Reasoning & Evidence Integrity Correction». Python è il caso di prova; le correzioni valgono per ogni concetto.
Le prove sono state fatte su copie. `state.json` non è stato scritto da questo lavoro e nessuna relazione o nodo esistente è cambiato.

## In breve

- **Ogni risposta viene controllata prima di essere mostrata.** AEON la divide in affermazioni e confronta ciascuna con la frase da cui viene. Quello che nessuna frase sostiene viene tolto, e la risposta lo dice.
- **«Solo affermazioni con una prova» ora è una misura.** Prima era sempre vera, qualunque cosa ci fosse nella risposta.
- **I pezzi di pagina non entrano più nel ragionamento**: file di Q, titoli, esercizi, indici, numeri di pagina.
- **Python non «è» più Ultimate Raspberry.** La fonte dice che serve per programmarlo, e AEON adesso dice questo.
- **L'interruttore è `AEON_ANSWER_GATE`**: spento nel codice, acceso da `run.sh`. Spento, le risposte sono identiche a prima (stessa impronta del benchmark).

## Le cause trovate

| Errore visto | Causa | Correzione |
|---|---|---|
| `supported_only` sempre positivo | `response_composer._build_validation` lo scriveva fisso a `True` | dieci controlli veri in `core/integrity/gate.py` |
| Conclusioni con «QQQQ» ed esercizi | `reasoning_module.deduce` univa pagine intere della memoria | solo frasi intere, sull'argomento, una volta sola |
| Fonti diverse fra una sezione e l'altra | la risposta, la memoria e la scheda del concetto elencavano ciascuna le proprie | una sola lista: le frasi che sostengono la risposta, con lo stesso identificativo in ogni sezione |
| «Python è in relazione con Ultimate Raspberry» | mancava una relazione per «linguaggio per programmare X» | nuove relazioni `USED_TO_PROGRAM`, `DEVELOPED_FOR`, `HAS_EXECUTION_MODEL` (ora sono 52) |
| «una via di mezzo tra i due» senza dire quali | la frase veniva letta da sola | si leggono le due frasi prima; «i due» sono i linguaggi compilati e interpretati, scritto come nota e non dentro la citazione |
| Confidenza media di cose diverse | media delle confidenze delle fonti | nove misure separate, ciascuna con il suo totale; quella della risposta è limitata dal controllo peggiore |
| «Cosa so» con pagine grezze | la scheda mostrava i brani della memoria | mostra solo le frasi usate, le relazioni che la loro frase dice e ciò che manca |

## Come funziona

```
risposta pronta
  → affermazioni, una per una            core/integrity/claims.py
  → frase ritrovata nel documento        (posizione in caratteri, sezione; la pagina non è conservata)
  → rumore?                              core/integrity/noise.py
  → rimandi ad altre frasi?              core/integrity/context.py
  → dieci controlli                      core/integrity/gate.py
  → si toglie ciò che non regge, si ricontrolla tutto
  → esito + rapporto                     core/integrity/service.py
```

**Che tipo di affermazione**: detta dalla fonte, detta con il contesto, dedotta, solo ipotizzata, senza prova, contestata.
**Che tipo di prova**: citazione esatta, prova diretta (una riga di tabella), prova con contesto, contesto non chiarito.

**I controlli.** Ognuno ha esito, motivo, prove, affermazioni coinvolte, ora e versione. Gli esiti sono: superato, non superato, con riserva, non valutato, prove insufficienti.

| Controllo | Blocca la risposta? |
|---|---|
| Risponde alla domanda | no |
| Usa i concetti giusti | no |
| Ogni affermazione ha una prova | sì |
| Relazioni corrette | sì |
| Le conclusioni seguono dalle premesse | sì |
| Fonti pertinenti | sì |
| Confidenza coerente | no, la abbassa |
| Senza frammenti estranei | sì |
| Senza contraddizioni | no: vengono dichiarate e la confidenza scende |
| Completa | no |

**Esiti**: verificata, con limiti dichiarati, non sostenuta (AEON dice che non lo sa). Saluti e dati su AEON stesso non affermano nulla sul mondo: i controlli non si applicano, e non vengono mostrati come superati.

Se il controllo si rompe, la risposta arriva lo stesso ma segnata come **non controllata**.

**Che cosa AEON sa di un argomento** è diviso in sette tipi: concettuale, teorica, strutturale, applicativa, procedurale, operativa, esperienziale. Le ultime tre sono dichiarate assenti: AEON ha solo letto.

## Dove si vede

- Pannello **Conoscenza → Ragionamento e prove** (poweruser): esiti, controlli con numeratore e totale, ultime risposte con prove e passaggi, esame della conoscenza già acquisita.
- Chat: sotto «Dettagli», i controlli con nomi italiani, i passaggi e le fonti usate.
- API: `GET /api/v1/integrity/overview`, `/answers/{id}`, `/census`. I rapporti sono in memoria: solo gli ultimi 200, da quando AEON è acceso.

## Risultati

**Python, prima e dopo** (copia dello stato vivo)

| Domanda | Prima | Dopo |
|---|---|---|
| cos'è il python? | 6 fonti, di cui 3 usate; conclusione con pezzi di esercizi | 3 fonti, tutte usate; nota su «i due»; nessun frammento |
| Python è Ultimate Raspberry? | cita la frase e basta | aggiunge: la fonte non dice che lo è, dice che serve per programmarlo |
| Access è un foglio elettronico? | citava la voce di un vero/falso | «Non lo so»: è un esercizio, può essere falsa apposta |

**110 domande su concetti presi a caso dal grafo**: 59 verificate, 13 con limiti dichiarati, 38 «non lo so». Tolte 5 affermazioni su 111; le ho lette tutte: 2 relazioni senza senso, 1 loro ripetizione, 1 tagliata, 1 presa da un esercizio. Nessun controllo si è rotto.

**Benchmark congelato**: risposte giuste 52 su 53 con e senza controllo, nessuna inventata. Spento: impronta `4f326371`, invariata. Acceso: `98c994e8`; su una versione precedente dello stesso giorno due semi diversi davano la stessa impronta.

**Relazioni lette dai libri** (un terzo dei brani): da 1.959 a 1.975. Entrano 40 relazioni, quasi tutte «progettato per»; ne escono 24, soprattutto le stesse di prima con dentro un giudizio («popolare», «potente»), che ora ne resta fuori.

**Test**: 118 nuovi nel backend e 4 nell'interfaccia. 37 protezioni rotte una alla volta su copie: per 3 all'inizio nessun test se ne accorgeva, ora sono coperte tutte. Suite completa di 533 moduli: 8.782 prove superate; restano solo le 5 già note, che leggono lo stato vivo. Le altre 19 fallite nel primo giro (il nome di una mia funzione e un caso del controllo) sono state corrette e quei moduli rifatti. Interfaccia: 272 su 272.

## La conoscenza già acquisita (solo letta)

2.073 relazioni con una frase, 32 documenti. Da rivedere: 298.

| Problema | Quante | Proposta |
|---|---|---|
| La prova è un esercizio | 156 | non usarla finché una persona non la conferma |
| La frase rimanda a qualcosa di non detto | 125 | tenerla come da verificare |
| La prova è un frammento di pagina o codice | 15 | rileggere la frase nel documento |
| Il contesto si può mostrare | 2 | mostrarlo accanto alla frase |

Nulla viene corretto da solo. L'elenco si ottiene dal pannello, con «Esamina ora» (circa 15 secondi).

## Limiti

- **Superare i controlli non vuol dire essere vero.** Vuol dire che una fonte letta lo dice. Se il libro sbaglia, AEON ripete l'errore.
- **I rimandi si risolvono di rado.** «Quest'ultimo», «la prima» e simili restano aperti quasi sempre: letti a mano, i primi tentativi erano spesso sbagliati, quindi ho preferito non indovinare.
- **Le pagine non ci sono**: AEON conserva il testo senza numeri di pagina. Autore, data e affidabilità della fonte non sono misurati, e lo dice.
- **I giudizi a mano sono di Claude**, che ha anche scritto il controllo. Nessuna persona li ha rifatti.
- **Una risposta può essere vera ma poco centrata**: «a cosa serve Python?» comincia ancora con una definizione.
- **Una frase intera ma sciocca passa**: «Python ha un trucco per espandere una tupla» è detta dal libro.
- **Induzione e ipotesi non vengono usate nelle risposte**: i passaggi mostrati sono solo quelli davvero fatti.
