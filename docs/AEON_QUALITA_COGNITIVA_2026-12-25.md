# AEON: qualità della conoscenza

Rapporto del 25 dicembre 2026. Le misure sono fatte su una copia dello stato reale (3.452 concetti, 2.081 relazioni, 31 documenti). `backend/state.json` non è stato modificato.

## In breve

- **Prima** AEON dichiarava "consolidamento 100%": contava i concetti presenti nel grafo.
- **Ora** ogni relazione è controllata contro la frase e il documento da cui viene. Reggono 550 relazioni su 1.928 (28,5%) e solo 2 sono confermate da un secondo documento.
- **Superare i controlli non basta a essere vero.** Su 50 relazioni mai viste, lette a mano, 25 sono giuste e complete, 23 incomplete e 2 sbagliate. Senza controlli ne era giusta circa una su cinque.
- **Il controllo costa.** Sui libri, circa una relazione giusta su quattro viene fermata e aspetta una persona. Su frasi semplici molto meno: 6 su 250 nel benchmark.
- **Nulla è stato cancellato o corretto da solo.** Le correzioni sono proposte; decide una persona dal pannello "Qualità della conoscenza".

## 1. Architettura originale rilevata

```text
file, web, API → SourceContinuum → estrazione → CandidateStore → ValidationPipeline → KAE → Knowledge Graph
                                                                                      └→ memoria evolutiva, semantica, neuroni
```

- Lo stato vive in `backend/state.json`, in file separati governati da `core/state_artifacts.py` e nei testi conservati dal lettore dei file. Non c'è un database esterno.
- Nel grafo scrive solo il motore di acquisizione (KAE), dopo nove validatori.
- I validatori guardavano forma, fonte, duplicati e conflitti. Nessuno confrontava la relazione con il significato della sua frase.

## 2–5. Criticità

| Criticità | Stato iniziale | Intervento | Stato finale |
|---|---|---|---|
| "Consolidamento 100%" | Confermata: 3.228 concetti `verified` su 3.234 | Sette metriche con numeratore, denominatore, regola, esclusi e limiti | Risolta: 9 su 3.452 (0,3%) e 9 su 194 (4,6%), mostrate separate |
| Relazioni trovate nel testo ma sbagliate | Confermata | Dieci controlli separati per relazione | Intercettate: 814 fermate. Di 194 lette a mano, 16 erano giuste |
| Relazioni incomplete | Confermata | Restano in attesa con il motivo, non entrano nel grafo | Risolta per le nuove; 373 già presenti sono in revisione |
| "Access, software per fogli elettronici" | Confermata: era la voce falsa di un esercizio vero/falso | Gli esercizi del libro sono riconosciuti e non affermano nulla | Risolta nei report e per le nuove; 104 relazioni già presenti sono segnate gravi |
| "Excel → è" | Confermata: il report perdeva l'oggetto della relazione | Il report scrive sempre soggetto, verbo e oggetto | Risolta |
| Microsoft confusa con i suoi prodotti, frammenti di titoli | Confermata | Il nome più lungo nella frase e i pezzi di titolo fermano la relazione | Intercettate: 671 nomi di concetto segnati come frammenti |
| Descrizioni scritte da AEON usate come prova | Confermata: 145 relazioni | Non sono mai un'evidenza ammessa | Risolta: restano "osservate", non acquisibili |
| Timbro di ammissione scambiato per evidenza | Non riprodotta: il censimento di ottobre li distingueva già | Otto ruoli distinti, con classe della fonte | Mantenuta la distinzione |
| Riletture contate come conferme | Confermata: 4 candidati con "fonti indipendenti", tutte dallo stesso testo | Conta solo un altro documento che lo dice con parole sue | Risolta con l'interruttore acceso; un punto resta (sezione 14) |
| Tutti i concetti di tipo `concept` | Confermata: 3.452 su 3.452 | Tassonomia con tipi, categorie superiori, dominio e sottocategoria | Migliorata: tipo noto per 1.171 (33,9%), di cui 1.036 provvisori |
| Punteggio euristico chiamato accuratezza | Confermata nell'Osservatorio | Rinominato "Heuristic Answer Score" | Risolta |
| Contraddizioni senza storia | Confermata | Cinque tipi di conflitto, cinque stati, cronologia | Risolta: 2 aperti, entrambi informazioni legate a una data |
| Relazioni rotte o ripetute, identificativi doppi | Non riprodotta: 0 | Controllo di integrità aggiunto al censimento | Sorvegliata |
| **Aggiuntiva**: archivio dei candidati quasi pieno (1.964 validati su 2.000) | A 2.000 validati ogni candidato nuovo veniva scartato all'arrivo: AEON avrebbe smesso di imparare | Il limite vale solo per ciò che si può scartare | Risolta con l'interruttore acceso; spento, il limite resta |
| **Aggiuntiva**: stesso libro caricato con due nomi | Contava come due fonti | I documenti con lo stesso testo contano una volta | Risolta: 1 copia riconosciuta |
| **Aggiuntiva**: relazioni il cui candidato non è più conservato | 134, più 6 senza regola di validazione | Segnalate con il motivo | In revisione |
| **Aggiuntiva**: lo stesso concetto scritto in due modi | 11 | Segnalati, mai uniti da soli | In revisione |

## 6. Moduli creati

Pacchetto `backend/core/quality/`. Legge il grafo e non lo scrive mai.

| Modulo | Che cosa fa |
|---|---|
| `engine.py` | `CognitiveQualityEngine`: censimento, anomalie, schede dei concetti, decisioni |
| `relations.py` | `RelationValidationEngine`: i dieci controlli su una relazione |
| `evidence.py`, `sources.py` | Ruoli delle evidenze, posizione nel testo, impronta del documento, conferme |
| `taxonomy.py` | Tipi, categorie, vocabolario dei predicati; entrambi estensibili |
| `lifecycle.py` | I dieci stati e le loro transizioni |
| `conflicts.py` | `ConflictDetectionEngine` |
| `metrics.py` | Metriche A–G e `CognitiveMetricsEngine` |
| `ledger.py` | Registro di stati, decisioni, conflitti e andamento |
| `gate.py` | Tiene in attesa le relazioni dubbie |
| `report.py` | Risposta a "cosa hai appreso?" |

Inoltre: `backend/api/routes/quality.py` (API) e `frontend/components/QualityDashboard.tsx` (pannello).

### Gli stati

| Stato | Quando |
|---|---|
| OBSERVED | Nessuna frase della fonte a sostegno |
| EXTRACTED | Letta in una frase |
| CONTEXTUALIZED | La frase lo afferma davvero, oppure si sa di che cosa si tratta |
| EVIDENCE_VERIFIED | La frase è stata ritrovata nel documento |
| SEMANTICALLY_VALIDATED | Nessun controllo sul significato è fallito |
| INDEPENDENTLY_CORROBORATED | Un secondo documento lo dice con parole sue |
| ACQUIRED | Supera i controlli, con una sola fonte |
| CONSOLIDATED | In più, la conferma di una seconda fonte o di una persona |
| DISPUTED | In conflitto, o la sua stessa frase sembra dire altro |
| DEPRECATED | Superata o respinta, conservata nella cronologia |

### Il pannello

Menu "Conoscenza" → "Qualità della conoscenza" (solo per gli utenti con pieni poteri). Le sezioni A–L mostrano ogni valore con il suo totale e la sua regola. In "Da rivedere":

- **È giusta**: conferma la voce. Se era una relazione in attesa, entra nel grafo passando dal motore di acquisizione.
- **È sbagliata**: la voce è respinta e resta nella cronologia.
- **In revisione**: resta da decidere.
- **Applica la correzione**: invia la versione completata con le parole della frase; la vecchia resta, segnata come superata.

### Transizioni

Ogni passaggio registra stato precedente e successivo, data, motivo, modulo, evidenza, fonte e versione della regola. Nessun punteggio porta a CONSOLIDATED.

## 7. Moduli modificati

- `knowledge_extraction.py`: una rilettura passa dal controllo delle conferme.
- `state_manager.py`, `main.py`: collegano il motore, fanno posto nell'archivio dei candidati e ripetono il censimento ogni dieci minuti.
- `self_knowledge.py`, `cognitive_router.py`, `knowledge_summarizer.py`: nuovo report; il vecchio mostra l'oggetto e salta gli esercizi.
- `state_artifacts.py`, `commit_gate.py`: dichiarano il nuovo registro e lo tengono fuori dai commit.
- `live_metrics.py` e `CognitiveDashboard.tsx`: il punteggio euristico è dichiarato tale.
- `run.sh`: accende `AEON_KNOWLEDGE_QUALITY`.

## 8. Moduli mantenuti

Nessun file protetto è stato toccato: validatori, KAE, CandidateStore, semantica dei conflitti, persistenza, risposte. Soglie, formule di confidenza e scrittori del grafo sono invariati. `evidence_census.py` resta l'unico classificatore delle prove.

## 9–10. Dati e migrazioni

- Nessuna modifica a `state.json` e nessuna migrazione.
- Un file nuovo, `backend/data/cognitive_quality.json`, creato al primo censimento quando AEON può scrivere. Contiene solo registri: stati, decisioni, conflitti, andamento.
- **Per tornare indietro**: `AEON_KNOWLEDGE_QUALITY=0`. Il file si può togliere senza toccare la conoscenza.
- Un registro illeggibile viene segnalato e mai sovrascritto. Ripetere il censimento non scrive nulla se nulla è cambiato.

## 11–13. Test

- **Scritti**: 158 test nel backend (`test_quality_knowledge`, `test_quality_gate`, `test_quality_api`, tutti con data `2026_12_25`) e 6 nel frontend. Coprono i casi segnalati: Access, Excel, titoli spezzati, evidenza propria e di relazione, riletture, metriche, persistenza, ripetibilità, compatibilità con l'interruttore spento.
- **Eseguiti**: tutta la suite, 524 moduli, un processo per modulo: 8.248 superati, 5 falliti, 1 errore, 47 saltati. I 5 falliti erano già noti: leggono lo stato vivo di AEON, che nel frattempo è cresciuto. L'errore è il controllo che si accorge di AEON acceso mentre salva. Interfaccia: 258 superati. Dopo l'ultima correzione (la risposta lenta a "cosa hai appreso?") ho ripetuto i 171 moduli che passano da lì: 3.115 superati e nessun fallimento nuovo.
- **Controprove**: 59 guasti inseriti apposta, uno per volta: i test li scoprono tutti tranne uno, che resta comunque bloccato dal controllo degli accessi.
- **Benchmark congelato** (75 domande): con l'interruttore spento il risultato è identico a prima; acceso, le risposte giuste restano 52 su 53 e si fermano 6 relazioni su 250.
- **Ripetibilità**: stesso censimento con sei semi casuali diversi.
- **Non eseguiti**: prove con più utenti insieme sul pannello, prove su Linux e Windows, avvio con Docker.

## 14. Problemi residui

- **Metà delle relazioni che superano i controlli è ancora incompleta o sbagliata.** Il limite è l'estrazione dal testo dei libri: i controlli scelgono, non migliorano ciò che viene letto.
- **Le vecchie relazioni restano nel grafo**, con il loro stato. Le risposte di AEON usano le regole di prima: questo lavoro non le cambia.
- **Correzioni proposte**: 205, di cui 67 superano i controlli. Lette a mano 45, giuste 31 (69%): troppo poco per applicarle da sole.
- **`candidate_knowledge.merge`** (protetto) aumenta ancora il contatore delle fonti per una frase ripetuta. Il motore ricalcola le conferme e segnala quelle false (3 relazioni). Correggere la causa richiede di modificare un file protetto.
- **Etichette lette da una sola persona**: non c'è una seconda annotazione indipendente.
- **La confidenza non è calibrata**: resta una stima, non una prova.
- **Contraddizioni**: si trovano solo quelle dimostrabili con le regole.

## 15. Operazioni manuali

1. Riavviare AEON: il processo in esecuzione usa ancora il codice precedente.
2. Rivedere le voci segnate dal pannello, dalle più gravi.

## 16. Nuove metriche

| | Metrica | Valore |
|---|---|---|
| A | Concetti consolidati / tutti i concetti | 9 / 3.452 = 0,3% |
| B | Consolidati / (acquisiti + consolidati) | 9 / 194 = 4,6% |
| C | Concetti con una frase propria in un documento / tutti i concetti | 486 / 3.452 = 14,1% |
| D | Relazioni con la frase ritrovata nella fonte / tutte le relazioni | 1.921 / 2.081 = 92,3% |
| E | Relazioni che superano tutti i controlli / relazioni lette in una frase | 550 / 1.928 = 28,5% |
| F | Relazioni confermate da un'altra fonte / relazioni che superano i controlli | 2 / 550 = 0,4% |
| G | Relazioni in conflitto / tutte le relazioni | 0 / 2.081 = 0,0% |

Capacità misurate una per una, con casi scritti prima di eseguire la prova e non ritoccati dopo. Con così pochi casi il valore vero sta in un intervallo ampio.

| Capacità | Risultato | Intervallo | Tipo di misura |
|---|---|---|---|
| Accuratezza dei concetti | 38 / 50 | 63–86% | campione letto a mano |
| Accuratezza delle relazioni | 25 / 50 | 37–63% | campione letto a mano |
| Comprensione del contesto | 21 / 24 | 69–96% | automatica |
| Coerenza del grafo | 1.507 / 1.928 | 76–80% | automatica, ricalcolata ogni volta |
| Trovare contraddizioni | 18 / 18 | 82–100% | automatica |
| Integrare conoscenze nuove | 16 / 16 | 81–100% | automatica |
| Recuperare conoscenze | 10 / 12 | 55–95% | automatica |
| Collegare concetti | 8 / 8 | 68–100% | automatica |
| Inferenza | 14 / 16 | 64–97% | automatica |
| Riconoscere che le informazioni non bastano | 16 / 16 | 81–100% | automatica |

Per ripetere la prova, da `backend/`:

```bash
.venv/bin/python3 tests/cognitive_evaluation/run.py --out /tmp/aeon_eval
```

## 17. Prima e dopo

| | Prima | Dopo |
|---|---|---|
| Consolidamento mostrato | 100%, senza totale | 9 su 3.452 e 9 su 194 |
| Concetti detti consolidati | 3.228 | 9 |
| Relazioni dette consolidate | 2.075 | 2 |
| Copertura delle prove | 92,9%: "nessuna descrizione generata" | 92,3%: frase ritrovata nel documento; 28,5% supera i controlli |
| Relazioni confermate da più fonti | 4 candidati, tutti dallo stesso testo | 2 relazioni, con un secondo documento |
| Relazioni giuste e complete | circa 19 su 100 | circa 50 su 100 tra quelle accettate |
| Tipi di concetto | 1 | 20 |
| Voci da rivedere, con motivo e gravità | 0 | 2.567 |

Il censimento richiede tra 7 e 15 secondi la prima volta, in sottofondo, e meno di un secondo dopo una modifica. Da quel momento "cosa hai appreso?" risponde in circa 0,1 secondi.
