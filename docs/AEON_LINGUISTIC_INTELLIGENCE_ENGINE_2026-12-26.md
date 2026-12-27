# AEON Linguistic Intelligence Engine (ALIE)

Rapporto del 26 dicembre 2026. Le misure sono fatte su una copia dello stato reale (3.452 concetti, 2.081 relazioni, 32 documenti). `backend/state.json` non è stato modificato.

## In breve

- **Prima** AEON riconosceva relazioni con schemi di parole. **Ora** analizza la frase: parole, grammatica, significati, chi fa che cosa e come lo si dice (fatto, negazione, possibilità, ipotesi…).
- **Una relazione entra nel grafo solo se la sua frase la dice**, intera e come un fatto. Altrimenti aspetta, con il motivo.
- **Sui libri**, da 17.900 frasi mai usate prima: 575 relazioni invece di 187, giuste il 67% invece del 60%, sbagliate il 9% invece dell'11%. Le altre sono incomplete.
- **Resta un limite netto**: circa una relazione su tre tra quelle accettate è ancora incompleta o sbagliata. ALIE interpreta; non certifica.
- **Funziona senza rete e senza librerie nuove.** Il dizionario è scritto a mano: 7.563 forme base italiane, 4.149 inglesi, 396 significati. Le parole che non conosce le segnala.
- **Per tornare indietro**: `AEON_LINGUISTIC_ENGINE=0`. Con l'interruttore spento il benchmark dà risposte e grafo identici a prima.

## 1. Mappa dell'architettura trovata

| Che cosa | Dove |
|---|---|
| Linguaggi e tecnologie | Python 3.14 e FastAPI, interfaccia Next.js 14 e TypeScript. Nessun database: `backend/state.json` e file governati |
| Librerie linguistiche | Nessuna. Ci sono numpy, scikit-learn, sentence-transformers, torch, transformers, regex, PyMuPDF |
| Entrata dei testi | `source_continuum.py`, `file_knowledge_pipeline.py`, `web_ingestion.py`, `semantic_learning_layer.py`, `file_import_integration.py` |
| Estrazione dei concetti e delle relazioni | `knowledge_extraction.py`, a schemi di frase; `concept_learning_engine.py`, per concetti ricorrenti |
| Normalizzazione | Etichette e predicati: `relation_validator.py`, `quality/taxonomy.py`. Domande: `question_wordings.py`, `semantic_query_understanding.py` |
| Candidati | `candidate_knowledge.py` (CandidateStore), protetto |
| Punti in cui nascono nodi e relazioni | Solo `knowledge_acquisition_engine.py` (KAE), dopo `validation_pipeline.py`. Entrambi protetti |
| Verifica della conoscenza | `core/quality/`: CognitiveQualityEngine |
| Memoria evolutiva | `evolutionary_memory.py`, protetto; riceve dal KAE ciò che è stato validato |

Tutte le strade passano da un solo punto, `submit_extracted_knowledge()`. ALIE si collega lì: nessuna strada resta fuori e nessuna va modificata.

**Duplicazioni già presenti.** Dieci moduli più vecchi parlano di lingua (`grammar_engine.py`, `language_acquisition_engine.py`, `semantic_language_engine.py`, `symbol_memory.py`, `language_cognition.py`, `language_learning.py`, `language_evolution_engine.py`, `multilingual_mapper.py`, `language/morphology.py`, `semantic_query_understanding.py`). Contano parole e forme per i pannelli o per le domande; nessuno analizza una frase. Non sono stati toccati né sostituiti.

## 2. Architettura di ALIE

```text
testo
  → lingua di ogni frase          LanguageDetectionEngine
  → frasi e parole, con la posizione nell'originale   TextPreprocessingEngine
  → forma base e categoria        MorphologyEngine + tagging
  → gruppi, verbi, proposizioni   GrammarEngine
  → significati                   SemanticLexicon + ContextDisambiguationEngine
  → pronomi e "il software"       CoreferenceResolutionEngine
  → chi fa che cosa, e come       SemanticParsingEngine
  → relazione del vocabolario     PredicateNormalizationEngine
  → nodo del grafo                EntityLinkingEngine
  → errori e dubbi                SemanticErrorDetectionEngine, LinguisticQualityController
  → proposta                      mai un fatto
```

Pacchetto `backend/core/linguistic/`. Legge il grafo e non lo scrive mai.

| Componente richiesto | File | Che cosa decide |
|---|---|---|
| LanguageDetectionEngine | `languages.py` | La lingua di ogni frase; "incerta" se non basta |
| TextPreprocessingEngine | `text.py` | Dove comincia e finisce una frase; titoli, elenchi, codice, esercizi |
| MorphologyEngine | `morphology.py`, `italian.py`, `english.py` | Tutte le letture possibili di una parola |
| GrammarEngine | `tagging.py`, `grammar.py` | Quale lettura vale nella frase; gruppi, verbi, attivo e passivo |
| LexicalNormalizationEngine, SynonymEngine, SemanticLexicon | `lexicon.py` | Varianti, sinonimi e legami fra significati |
| ContextDisambiguationEngine | `context.py` | Il significato di una parola in quel punto |
| CoreferenceResolutionEngine | `references.py` | A che cosa rimanda un pronome |
| SemanticParsingEngine | `parsing.py` | Le proposizioni: soggetto, verbo, oggetto, negazione, tempo, condizione, chi lo dice |
| PredicateNormalizationEngine | `predicates.py` | La relazione del vocabolario controllato |
| EntityLinkingEngine | `linking.py` | Nodo esistente, nuovo o da rivedere |
| LinguisticConfidenceEngine | `confidence.py` | Quante volte è giusta ogni lettura, come misurato |
| LinguisticQualityController | `control.py` | Se una lettura è chiara o va rivista |
| SemanticErrorDetectionEngine | `errors.py` | Che cosa non torna in una relazione |

In più: `learning.py` e `registry.py` (dizionario dinamico), `migration.py` (rapporto sui dati esistenti), `service.py` e `gate.py` (collegamento con AEON), `engine.py` (l'interfaccia).

### Interfaccia

```python
from core.linguistic.engine import ALIE

a = ALIE().process("Excel è stato sviluppato da Microsoft.", {"title": "", "domain": ""}, language=None)
a.relations[0]     # Excel · DEVELOPED_BY · Microsoft · FACT, con la frase e la posizione
a.to_dict()        # tutto: lingua, parole, forme base, strutture, significati, dubbi, confidenze
```

Ogni parola e ogni relazione conserva la posizione nel testo originale. Una proposizione ha uno stato: `FACT` (fatto), `PAST` (valido nel passato), `IMPLICIT` (detto con un inciso, senza verbo), `NEGATED`, `POSSIBILITY`, `HYPOTHESIS`, `OBLIGATION`, `INTENTION`, `QUESTION`, `OPINION`, `CONDITION`, `INSTRUCTION` o `FUTURE`. Solo `FACT` e `IMPLICIT` possono essere proposti come conoscenza.

### Che cosa succede a un testo

1. L'estrattore di sempre legge le relazioni. ALIE rilegge le stesse frasi: completa i termini tagliati e scarta i doppioni.
2. ALIE propone le relazioni che legge con chiarezza e che l'estrattore non vede, se superano i controlli di qualità.
3. Ogni candidato passa dai validatori di sempre, poi dalla lettura grammaticale, poi dal CognitiveQualityEngine. Se uno dei due ha un dubbio, il candidato resta in attesa con il motivo e, quando c'è, la versione che la frase dice davvero.
4. Le parole nuove finiscono nel registro del dizionario, in attesa di una persona.

Con l'interruttore acceso cambiano anche tre cose nelle risposte: la frase di una relazione viene riletta allo stesso modo; "Dov'è X?" è letto come "Dove è X?"; "Cos'è un prototipo?" non è più preso per la richiesta di generare codice.

## 3. Scelte tecniche

**Un motore a regole, scritto per AEON.** Le risorse esterne sono state verificate prima di decidere:

| Risorsa | Licenza | Peso | Perché non è stata inclusa |
|---|---|---|---|
| [spaCy](https://pypi.org/project/spaCy/), [modello italiano](https://huggingface.co/spacy/it_core_news_sm) | MIT; modello **CC BY-NC-SA 3.0** | 67 MB più il modello | Il modello italiano vieta l'uso commerciale: incompatibile con la licenza AGPLv3 di AEON |
| [spaCy, modello inglese](https://huggingface.co/spacy/en_core_web_sm) | MIT | 67 MB più il modello | Da solo non copre l'italiano |
| [Stanza](https://huggingface.co/stanfordnlp/stanza-it) | Apache 2.0 | modelli da scaricare | I modelli vanno scaricati a parte: candidato per il futuro |
| [Morph-it!](https://www.aclweb.org/aclwiki/Resources_for_Italian) | CC BY-SA 2.0 / LGPL | 504.906 forme | La via più utile per ampliare il dizionario italiano |
| [MultiWordNet](https://nlplab.fbk.eu/tools-and-resources/lexical-resources-and-corpora/multiwordnet) | CC BY 3.0 | 34.728 gruppi di sinonimi italiani | Utile per i sinonimi, con una scelta dei significati |

Aggiungere una di queste risorse è una decisione del proprietario: va scaricata e, per i dizionari, serve un programma di importazione che **non è stato scritto**. La struttura è pronta: ogni voce ha una fonte e una versione, e un'importazione si può annullare senza toccare le voci imparate da AEON.

**Nessuna soglia inventata.** Una confidenza è una quota misurata su frasi annotate a mano: "giusta 97 volte su 100". Con meno di 5 casi il valore è "non misurato". Le otto confidenze restano separate. Sono state calibrate il 25 dicembre sulla prima versione del motore. Le relazioni dette con un nome ("è un componente di", "è un esempio di") erano troppo poche in quelle frasi: sono state misurate il 26 dicembre su 94 letture dei documenti, 76 giuste, 13 incomplete e 5 sbagliate.

**Nel dubbio, ci si ferma.** Un significato incerto resta `AMBIGUOUS_MEANING`, un pronome incerto `UNRESOLVED_REFERENCE`, un nome quasi uguale `REVIEW_ENTITY_MATCH`. Una relazione con il soggetto sottinteso è segnata come tale e aspetta una persona.

## 4. Dizionario e dati

Tre strati separati: i dati sulle parole, le interpretazioni delle frasi, la conoscenza documentale (che resta nel grafo).

| Record | Dove si trova |
|---|---|
| `LEXICAL_SENSE`, `SEMANTIC_RELATION`, `LEXICAL_SOURCE` | `data/lexicon.json`, con fonte, versione e data |
| `LEMMA`, `GRAMMATICAL_RULE`, `LANGUAGE_PROFILE` | `data/words_it.txt`, `data/words_en.txt`, `italian.py`, `english.py`, `grammar.py`, `languages.py`: fanno parte del programma |
| `PREDICATE_DEFINITION` | `data/predicates.json`: 52 relazioni con definizione, verso, inversa, espressioni, tipi ammessi, esempi giusti e sbagliati |
| `LEXICAL_ENTRY`, `LEXICAL_SENSE`, `SYNONYM_RELATION`, `LEXICAL_VARIANT`, `ENTITY_ALIAS`, `PREDICATE_DEFINITION` imparati | `backend/data/linguistic_registry.json` |
| `LINGUISTIC_OBSERVATION`, `LINGUISTIC_ANALYSIS`, `DISAMBIGUATION_RESULT`, `LEXICON_VERSION` | Stesso registro: parole incontrate, come è stata letta ogni relazione e con quali significati, versioni del dizionario |

Ogni voce imparata ha identificativo, lingua, fonte, date, versione, stato, dominio, nodo collegato, esempi e cronologia completa. L'identificativo dipende dal contenuto: la stessa voce non nasce due volte.

| Stato | Quando |
|---|---|
| `LEXICAL_CANDIDATE` | Trovata nei testi; non cambia ancora nessuna lettura |
| `LEXICAL_VERIFIED` | Accettata da una persona: da qui in poi viene usata |
| `LEXICAL_DISPUTED` | In contrasto con il dizionario |
| `LEXICAL_DEPRECATED` | Ritirata, conservata nella cronologia |

La specifica scrive `LESSICAL_…`: è stata usata la grafia inglese corretta.

- **Decide solo una persona.** Un contesto simile non crea mai un sinonimo. Serve che il testo lo dica, per esempio "Central Processing Unit (CPU)".
- **Si torna indietro.** Ogni decisione crea una versione; tornare a una versione precedente ne crea un'altra e non cancella nulla. Un documento si può ritirare in blocco.
- **Vincoli**: una voce senza definizione, un sinonimo che non lega due termini equivalenti o un significato inesistente non entrano. Un registro illeggibile viene segnalato e mai sovrascritto.
- **Nessuna migrazione**: il registro nasce vuoto e si può togliere senza toccare la conoscenza.

## 5. Collegamento con gli altri motori

| Motore | Collegamento |
|---|---|
| CandidateStore | Un candidato dubbio resta `pending` con il motivo. Nessun file protetto è cambiato |
| CognitiveQualityEngine | Ha l'ultima parola: controlla anche ciò che ALIE propone. Chiede alla grammatica solo quando la posizione delle parole non basta |
| Knowledge Graph | Solo lettura. Tre esiti: `MATCH_EXISTING_ENTITY`, `CREATE_NEW_ENTITY`, `REVIEW_ENTITY_MATCH`. Mai un'unione automatica |
| ConceptLearningEngine | I suoi candidati passano dagli stessi controlli |
| EvolutionaryMemory | Se una relazione viene letta in modo diverso, restano entrambe le letture con il motivo |
| Risposte | Rileggono la frase con la stessa grammatica. Nove relazioni nuove hanno domanda e risposta: gestire, implementare, girare su, collegarsi, prevenire, analizzare, vicinanza, nascita, morte |

Alcune correzioni ai controlli di qualità valgono anche con ALIE spento: "è un tipo di X" indica la classe X, "il paese Y" nomina Y, e i controlli riconoscono qualche verbo in più (disporre di, determinare, essere dotato di).

## 6. Misure

### Frasi annotate a mano

90 frasi (50 italiane, 40 inglesi) scritte e annotate prima della misura e lette una sola volta, il 25 dicembre. Precisione = quanto di ciò che legge è giusto. Richiamo = quanto di ciò che c'è viene letto.

| | Precisione | Richiamo | F1 | F1 italiano | F1 inglese |
|---|---|---|---|---|---|
| Lingua | 0,98 | 0,98 | 0,98 | 0,96 | 1,00 |
| Categoria grammaticale | 0,96 | 0,96 | 0,96 | 0,95 | 0,97 |
| Forma base | 0,98 | 0,98 | 0,98 | 0,98 | 0,99 |
| Proposizioni | 0,81 | 0,80 | 0,80 | 0,77 | 0,85 |
| Relazioni | 0,82 | 0,81 | 0,82 | 0,90 | 0,71 |
| Relazione normalizzata | 0,88 | 0,90 | 0,89 | 0,98 | 0,77 |
| Riferimenti (7 casi) | 0,80 | 0,57 | 0,67 | 0,80 | 0,57 |
| Significato (24 casi) | 1,00 | 0,88 | 0,93 | 0,93 | 0,93 |

I risultati per dominio sono nel pannello. Fuori dall'informatica i casi sono pochi: valgono come indizio.

**Collegamento ai nodi del grafo**, misurato a parte su pagine dei documenti: con lo stesso nome 40 giusti su 40; per sinonimo 58 su 60. Due campioni precedenti avevano dato 34 su 40 e 56 su 60, e hanno portato alle correzioni. Un collegamento non unisce mai due nodi.

### Sui libri

Quattro campioni di frasi mai usate, 17.900 in tutto. È contato ciò che entrerebbe davvero nel grafo, dopo tutti i controlli.

| | Relazioni | Giuste e complete | Incomplete | Sbagliate |
|---|---|---|---|---|
| Senza ALIE | 187 | 112 (60%) | 55 (29%) | 20 (11%) |
| Con ALIE | 575 | 384 (67%) | 139 (24%) | 52 (9%) |

- **Chi ha giudicato**: un solo lettore, Claude, che ha scritto anche il motore. Nessuna persona ha ricontrollato.
- **Quando**: i campioni sono stati letti uno dopo l'altro, mentre il motore veniva corretto. L'ultimo, quasi con il codice definitivo: 89 relazioni contro 34, giuste il 65% contro il 56%.
- **Dopo la misura** è stata fatta una rilettura per tipo di relazione su tutti i 32 documenti. Ha corretto undici errori che si ripetevano, per esempio "a piece of software" letto come parte di qualcosa e nomi tagliati subito dopo "che". Su 5.960 relazioni lette con chiarezza ne ha tolte 110 e ne ha rimesse 53 in forma giusta. Le percentuali qui sopra sono precedenti.
- **Ai controlli di qualità mancavano alcuni verbi** che ALIE legge bene: disporre di, determinare, essere dotato di, essere un componente di. Aggiunti, lasciano entrare 59 relazioni in più dai documenti. Lette una per una: 46 giuste, 12 incomplete, 1 sbagliata.
- **Una prova dal vivo su una copia ha scoperto un difetto che i test nascondevano.** Una frase come "Il pistone è un componente del motore" veniva letta bene ma non entrava mai, perché la sua forma non era stata misurata. I test usavano una misura finta. Ora usano quella vera, la forma è misurata e la relazione entra.

### Sul benchmark congelato

202 testi brevi e 75 domande, sempre gli stessi. Le risposte non cambiano: 52 giuste su 53, nessuna inventata.

| | Coppie trovate su 346 | Precisione delle coppie |
|---|---|---|
| Senza ALIE | 226 | 0,91 |
| Con i soli controlli di qualità | 220 | 0,91 |
| Con ALIE | 216 | 0,89 |

Qui ALIE trova qualcosa in meno. Nella metà del benchmark che si può guardare perde 9 coppie e ne guadagna 5. Sei delle 9 erano salvate con una relazione che la frase non dice: "Il re Giovanni firmò la Magna Carta" diventava "ha creato". Il benchmark controlla solo la coppia, non la relazione, e le contava giuste.

### Prestazioni

Misurate su questo Mac mini, un processo solo.

| | Senza ALIE | Con ALIE |
|---|---|---|
| Leggere i 202 testi del benchmark | 3,0 s | 3,7 s |
| Rispondere a una domanda, in media | 0,16 s | 0,16 s |

- ALIE da solo legge circa 15.700 parole al secondo. Un brano di 1.000 caratteri richiede 10,2 ms, 12,3 ms nei casi più lenti (uno su venti).
- Si carica in 0,15 s e occupa circa 50 MB, circa 165 quando conserva il massimo di letture (512). Un testo già letto non viene riletto.
- Il primo controllo della conoscenza dopo un riavvio, fatto in sottofondo, richiede 10,5 s invece di 7,3. Quelli successivi restano sotto il secondo.

## 7. La conoscenza già presente

ALIE ha riletto le 1.928 relazioni che hanno una frase, su una copia. **Nulla è stato applicato.**

| Che cosa trova | Quante | Che cosa propone |
|---|---|---|
| Relazioni confermate dalla frase | 906 | Niente |
| La frase dice altro | 132 | Da rivedere |
| Termini tagliati | 196 | La versione completa, come candidata nuova |
| Legame giusto ma generico | 104 | Niente |
| Non ritrovate nella frase, o frase non leggibile | 590 | Da rivedere |
| Due nodi per la stessa cosa | 22 | Collegarli, non unirli |
| Nomi con più significati | 50 | Dire quale |

Il rapporto si legge nel pannello, con "Rileggi il grafo". Nessun nodo è stato unito, nessuna evidenza modificata, nessuna relazione vecchia convalidata di nuovo.

## 8. Il pannello

Menu "Conoscenza" → "Intelligenza linguistica", solo per gli utenti con pieni poteri.

- **Leggi una frase**: i passaggi dal testo alla relazione proposta. Ogni relazione riporta alle parole da cui viene. Provare non insegna nulla ad AEON.
- **Sezioni A–N**: lingue, grammatica, forme base, sinonimi, termini nuovi, significati, collegamenti, relazioni, ambiguità, errori, voci da decidere, evoluzione del dizionario, qualità, tempi. Ogni numero ha la sua definizione.
- **Leggi i documenti**: studia le parole dei documenti conservati. Non tocca il grafo.
- **Voci da decidere**: accettare, contestare o ritirare una voce; tornare a una versione precedente.

## 9. API

Tutte sotto `/api/v1/linguistic/`. Le scritture richiedono pieni poteri.

| Rotta | Uso |
|---|---|
| `POST analyze` | Legge un testo, passo per passo |
| `GET overview` | I numeri del pannello |
| `GET records`, `POST records/{id}/review` | Voci imparate e decisioni |
| `POST rollback` | Torna a una versione del dizionario |
| `GET terms/{termine}?other=` | Significati di un termine e legame con un altro |
| `GET predicates` | Il vocabolario controllato |
| `GET readings` | Relazioni lette in più modi |
| `GET report` | Rapporto sulla conoscenza già presente |
| `POST study` | Legge i documenti conservati |

## 10. Test

| Prova | Esito |
|---|---|
| Test nuovi | 434 nel motore, nel collegamento con AEON e nelle API; 8 nel pannello |
| Suite completa del backend, 529 file | 8.684 superati, 5 falliti, 47 saltati. I 5 leggono lo stato vivo, che cresce: fallivano già prima |
| Interfaccia | 266 superati; controllo dei tipi e compilazione riusciti |
| Controprove | 69 protezioni tolte una alla volta: 68 fanno fallire un test. L'altra, chi può decidere, è garantita anche dal controllo degli accessi |
| Benchmark | Identico a prima con ALIE spento, sia senza sia con i controlli di qualità |
| Tutti i 32 documenti | 2.872 parti lette, nessun errore del programma |
| Esempi della specifica | Provati uno per uno |

Stato, utenti e dati di AEON sono identici prima e dopo le prove.

**Non provato**: più persone insieme, Linux e Windows, Docker, un secondo lettore per i giudizi, un corpus esterno annotato da linguisti.

## 11. Limiti

- **Un terzo di ciò che entra dai libri è incompleto o sbagliato.** Il motore riduce gli errori, non li elimina.
- **L'inglese è più debole dell'italiano**, soprattutto nelle relazioni.
- **Francese, spagnolo e tedesco** sono riconosciuti ma non analizzati: quelle frasi non producono relazioni.
- **Il vocabolario ha 52 relazioni.** Un verbo che non ne esprime nessuna, come firmare, indicizzare o sovrastare, viene letto ma non diventa una relazione.
- **I pronomi sono un punto debole.** ALIE ne collega circa uno su quattro, solo quando nella frase un solo nome concorda; su 50 letti a mano, 34 erano giusti. Per questo una relazione detta con un pronome aspetta sempre una persona.
- **Il dizionario è scritto da Claude**, senza una fonte esterna e senza il controllo di un linguista.
- **Una negazione non è conservata nel grafo**: "X non supporta Y" non entra, quindi a "X supporta Y?" AEON risponde "Non lo so".
- **La calibrazione viene quasi tutta dalla prima versione del motore** e da 90 frasi: va rifatta con frasi nuove.
- **Le vecchie relazioni restano** com'erano finché una persona non le rivede.

## 12. Come si amplia

- **Una parola**: `data/words_it.txt` o `data/words_en.txt`, nella sua categoria. Oppure dal pannello, quando AEON la trova in un testo.
- **Un significato**: una voce in `data/lexicon.json`, con definizione, tipo, dominio, termini e legami.
- **Una relazione**: una voce in `data/predicates.json`, con esempi giusti e sbagliati: i test li provano tutti.
- **Una lingua**: un profilo in `languages.py`, le parole grammaticali e le flessioni in un modulo come `english.py`, un file di parole, le frasi annotate in `tests/linguistic_reference/`.
- **Una misura nuova**, da `backend/`:

```bash
.venv/bin/python3 tests/linguistic_reference/evaluate.py dev
```

Le frasi `blind` vanno lette solo con il codice definitivo: chi le guarda mentre corregge non misura più nulla.

## 13. Criteri di accettazione

| # | Criterio | Stato | Prova |
|---|---|---|---|
| 1 | Riconosce italiano e inglese | Sì | 90 frasi su 92 alla prima lettura |
| 2 | Lemmi e strutture grammaticali | Sì | Forma base 0,98; proposizioni 0,81 e 0,80 |
| 3 | Varianti morfologiche | Sì | Test su plurali, irregolari, participi, gerundi, varianti |
| 4 | Sinonimi distinti dai termini correlati | Sì | CPU è parte del computer, Linux è un tipo di sistema operativo, Excel e Access non sono sinonimi |
| 5 | Sinonimi contestuali | Sì | Un sinonimo che vale solo a volte aspetta una persona |
| 6 | Disambiguazione | Sì | 21 su 24 giusti, 3 lasciati aperti, nessuno sbagliato |
| 7 | Predicati normalizzati | Sì | 52 relazioni; 0,88 e 0,90 |
| 8 | Forma attiva e passiva | Sì | "Microsoft ha sviluppato Excel" ed "Excel è stato sviluppato da Microsoft" danno la stessa relazione |
| 9 | Negazioni e modalità | Sì | Le cinque frasi "Windows supporta…" danno cinque letture diverse |
| 10 | Riferimenti nei casi supportati | In parte | Bene i relativi e "il software"; deboli i pronomi |
| 11 | Entità collegate senza fusioni improprie | Sì | 58 su 60 per sinonimo; nessun nodo viene mai unito |
| 12 | Strutture verificabili | Sì | Ogni proposizione ha ruoli, stato, tempo e posizione |
| 13 | Collegamento alla fonte | Sì | Dalla relazione si torna alla frase e alle parole |
| 14 | Interpretazione distinta dall'evidenza | Sì | L'evidenza resta la frase originale; le letture stanno in un registro a parte |
| 15 | Integrazione con CognitiveQualityEngine | Sì | Ha l'ultima parola anche su ciò che ALIE propone |
| 16 | Il grafo non cambia arbitrariamente | Sì | ALIE lo legge soltanto; le relazioni nuove passano dai controlli di sempre |
| 17 | Lessico che si arricchisce | Sì | Voci candidate con fonte e cronologia; decide una persona |
| 18 | Test automatici | Sì | Sezione 10 |
| 19 | Retrocompatibilità | Sì | A interruttore spento il benchmark è identico a prima |
| 20 | Documentazione | Sì | Questo rapporto, `docs/DEVELOPERS.md`, `docs/feature_flags.md` |
