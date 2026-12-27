# Prompt: correggi le criticità di AEON (analisi del 25 dicembre 2026)

Lavora in `/Users/g_dl/AEON` e correggi le criticità elencate sotto, nell'ordine dato. Rispondi in italiano semplice.

## Che cos'è AEON

AEON è un sistema senza LLM: backend FastAPI (Python 3.14, `backend/.venv/bin/python3`) e interfaccia Next.js 14. Legge documenti, ne ricava relazioni, le valida e le salva in un grafo. Risponde citando frasi intere delle fonti, oppure dice "Non lo so".

Percorso obbligato della conoscenza: estrazione → candidato → validazione → `KnowledgeAcquisitionEngine` → grafo.

Prima di iniziare leggi `docs/DEVELOPERS.md` e le ultime sezioni di `AGENTS.md`.

## Regole da rispettare sempre

1. **Stato reale:** non scrivere mai `backend/state.json`. Lavora su una copia isolata: altra cartella, altra porta, `AEON_DATA_DIR` separata, `AEON_PERSISTENCE_POLICY=read_only`. Non copiare `backend/uploads`.
2. **AEON acceso:** resta in modalità scrittura (`run.sh --persist`). Non fermarlo e non riavviarlo senza il mio sì.
3. **Prima il test:** scrivi un test che fallisce, poi correggi. Alla fine togli la correzione, verifica che il test torni rosso e ripristina il file identico.
4. **File protetti:** l'elenco è `PROTECTED_FILES_BASELINE` in `backend/core/fase518.py`. Per toccarne uno fermati e chiedimi il sì, spiegando motivo e impatto.
5. **Serve il mio sì anche per:** soglie (es. 0,55), formule di confidenza, chi può scrivere nel grafo, `api/routes/ask.py`, nuove dipendenze, modifica dei dati già salvati, cancellazioni, commit, push.
6. **Cambi di comportamento:** mettili dietro un interruttore, spento di default. Se non ha senso, spiegami perché.
7. **Vietato:** indebolire un test per farlo passare, inventare conoscenza, aggiungere regole valide solo per le domande di prova, cambiare logo o scritta AEON.
8. **Codice:** fai la modifica più piccola che risolve la causa. Prima di toccare una funzione, controlla chi la usa.
9. **Numeri:** quelli riportati qui sono del 25 dicembre. Rimisurali prima di correggere: se un difetto non si riproduce, dimmelo e passa oltre.

## Priorità 1: risposte sbagliate

> **Fatta il 25 dicembre**, dietro l'interruttore `AEON_CAREFUL_ANSWERS` (spento). Misure e limiti: ultima sezione di `AGENTS.md`. Restano due decisioni: la modifica del file protetto (1.3, pronta in `docs/plans/ask_confidence_2026-12-25.patch`) e il modello di significato multilingue (1.2).

### 1.1 Frasi fuori tema date come risposta
Su 25 domande nuove, 4 risposte non rispondono alla domanda:

| Domanda | Risposta di AEON |
|---|---|
| "Cos'è una funzione in Python?" | spiega che cos'è Python |
| "In che anno è nato Internet?" | parla degli standard IETF, senza alcun anno |
| "Quale pianeta è il più grande?" | "pianeti e satelliti si approssimano con sfere" |
| "Di cosa si nutrono i lombrichi?" | dice che la talpa mangia i lombrichi (ruoli invertiti) |

- **Dove:** `backend/core/source_definitions.py` (`quoted_definition`, `answering_sentences`, `reworded_sentences`) e i punti di `backend/core/cognitive_router.py` che le usano.
- **Atteso:** la frase citata contiene ciò che è chiesto. Per "in che anno" serve un anno legato all'argomento; per "cos'è X in Y" serve X; per "di cosa si nutre X" X deve essere il soggetto. Altrimenti AEON dice "Non lo so".
- **Verifica:** test sulle 4 domande, più 40 domande nuove scritte **prima** di correggere e mai usate per tarare. Le risposte sbagliate devono calare e quelle giuste non devono diminuire.

### 1.2 Domande formulate con parole diverse dal libro
Nell'ultima prova alla cieca (24 dicembre) 8 risposte su 20 erano giuste e 2 sbagliate; le altre erano "Non lo so". I sinonimi sono un elenco scritto a mano.

- **Atteso:** più risposte giuste, senza aumentare quelle sbagliate.
- **Decisione mia:** un modello di significato multilingue richiede un download e il ricalcolo dei vettori salvati. Prima dimmi quale modello, quanto pesa e da dove si scarica; dopo il mio sì misura su una copia vantaggio, tempi e memoria.

### 1.3 "Non lo so calcolare" con fiducia 100%
"Risolvi x^2 - 5x + 6 = 0" riceve "Non lo so calcolare" con fiducia 1,0. Questo alza anche la fiducia media di AEON.

- **Dove:** `_build_computational_result` in `backend/api/routes/ask.py` (**protetto**) e il messaggio in `backend/core/cognitive_query_router.py`.
- **Atteso:** chi non sa calcolare non dichiara fiducia alta e non entra nella media come risposta certa.

### 1.4 Calcoli scolastici mancanti
Mancano equazioni di secondo grado, proporzioni ("se 3 mele costano 6 euro, quanto costano 5?") e aree delle figure comuni.

- **Dove:** estendi `backend/core/math_functions.py`, senza nuove dipendenze e senza `eval`.
- **Verifica:** casi normali, casi senza soluzione reale, domande simili che **non** sono calcoli.

## Priorità 2: qualità della conoscenza

### 2.1 Relazioni vecchie che il lettore attuale non ricava più
Su 500 relazioni prese a caso, 173 (35%) non vengono più ricavate dalla loro stessa frase; altre 43 hanno come prova un testo generato dal sistema. Esempi di relazioni salvate senza senso: `Innanzitutto operates_on trasferimento dati affidabile`, `Acca A Elle is_a Persone`, `Capitolo 2 reads componenti di un robot`.

Le risposte in genere non affermano quelle che il lettore non ricava più (`_reread` in `backend/core/relation_verbalizer.py`), ma contano nei numeri, nei pannelli e nella rete.

- **Decisione mia:** su una copia, prepara l'elenco di quelle da ritirare (dichiarate superate, non cancellate), con un campione di 50 giudicato a mano e il modo di tornare indietro. Applica solo dopo il mio sì.
- **Attenzione:** alcune non più ricavate sono comunque giuste, per esempio `Stable Diffusion is_a programma…`. Vanno distinte.

### 2.2 Errori di lettura
Nel grafo ci sono soggetti e oggetti senza senso:

- avverbi e rimandi: "Innanzitutto", "Generalmente", "Quest'ultimo", "Some of its components";
- parti del libro: "Capitolo 2";
- verbi: "usa riprodurlo correttamente", "Scratch enables propri";
- participi: "LibreOffice project has published…", "Ubuntu created by Mark Shuttleworth" (direzione invertita).

- **Dove:** `backend/core/knowledge_extraction.py`. Controlla prima quali esempi il lettore attuale già rifiuta: correggi solo gli altri.
- **Verifica:** due campioni di 45 frasi mai viste, giudicati a mano prima e dopo. L'ultimo dava 6 errori su 45. Il benchmark non deve peggiorare.

### 2.3 Relazioni senza provenienza completa
136 collegamenti a candidati non sono più risolvibili e 6 relazioni non hanno regola di validazione. Anche le relazioni senza prova sono 6.

- **Atteso:** scopri se il numero cresce ancora. Se cresce, correggi la causa; se sono solo vecchie, dichiarale e basta. Non ricreare candidati inventati.

### 2.4 Il secondo lettore non contribuisce
`backend/core/concept_learning_engine.py` ha trovato 1.241 relazioni in tre campioni: 20 inviate, 0 validate.

- **Decisione mia:** misura perché vengono respinte, poi proponi se ripararlo o spegnerlo. Non abbassare la soglia.

## Priorità 3: sicurezza dei dati e del codice

### 3.1 Nessuna copia su GitHub
288 commit non sono su GitHub. L'ultimo commit pubblicato è dell'11 agosto e il repository è pubblico.

Un push normale verrebbe rifiutato: la cronologia contiene un file da 115 MB (`next-swc.darwin-arm64.node`, da `frontend/node_modules`) e GitHub ne accetta fino a 100. La cronologia contiene anche vecchie copie dello stato e la cartella `recovery/`: con un push diventerebbero pubbliche.

- **Atteso:** non fare push. Prepara un file `git bundle` verificato e un piano per una copia dei dati (`backend/state.json`, `backend/state_assets`, `backend/uploads`) su un disco che indicherò io.
- **Decisione mia:** pulizia della cronologia o repository privato. Descrivi rischi e passaggi, senza eseguire.

### 3.2 Dipendenze dell'interfaccia
`npm audit` segnala 24 avvisi: 1 critico, 5 gravi, 18 moderati. Quello critico riguarda Next.js 14 e si risolve passando a Next.js 16. AEON ascolta solo su questo Mac, quindi il rischio oggi è ridotto.

- **Atteso:** aggiorna subito ciò che non richiede una versione principale nuova. Verifica con `npx tsc --noEmit`, `npx jest` e build **su una copia**.
- **Decisione mia:** passaggio a Next.js 16. Dopo il mio sì provalo su una copia, controlla tutte le sezioni nel browser e riferisci.

### 3.3 Dipendenze Python da controllare
Molti pacchetti hanno versioni più nuove, compresi `cryptography` e `fastapi`, ma lo strumento che cerca le falle note (`pip-audit`) non è installato.

- **Atteso:** chiedimi il sì per installarlo in un ambiente separato. Aggiorna solo ciò che ha una falla reale.

### 3.4 Spazio su disco
Il disco è pieno al 97%, con 14 GB liberi. `state.json` pesa 97 MB e viene riscritto per intero circa ogni 30 secondi. `.git` occupa 1,7 GB.

- **Atteso:** misura quanto cresce `state.json` in un giorno e quali parti crescono. Le maggiori sono rete neurale 34 MB, grafo 19 MB e lettura delle fonti 16 MB. Proponi la riduzione più semplice.
- **Decisione mia:** ogni cancellazione. Mostrami prima che cosa contiene.

## Priorità 4: coerenza e pulizia

### 4.1 Sezioni senza dati
Validazione, KACF, Fabric, Formazione, Cognizione sociale e AEML mostrano solo zeri. DCF risponde 503 perché è spento.

- **Decisione mia, una per sezione:** collegarla a dati reali, nasconderla oppure scrivere "non attiva". Presenta una tabella con costo e utilità. Non riempirle con dati inventati.

### 4.2 Codice inutile o ingannevole
- `cognitive_router.py` calcola `_dynamic_thresh` e non lo usa mai: rimuovi il calcolo, non applicarlo.
- `cognitive_scheduler.py`, `run_next`: il `return` dentro `finally` può nascondere un'interruzione. Spostalo fuori.
- `semantic_learning_layer.py` (**protetto**), `learn` e `import_profile`: nessuno le chiama, ma possono scrivere nel grafo senza validazione. Proponi la rimozione.
- Circa 80 punti del backend e 43 dell'interfaccia sembrano ignorare errori senza segnalarli (conteggio automatico, da confermare). Parti da quelli su salvataggio, caricamento e risposte: aggiungi un avviso nel log.

### 4.3 Test che dipendono dallo stato vivo
Cinque test falliscono perché leggono `backend/state.json`, che cambia mentre AEON impara. Altri controlli falliscono quando AEON salva durante la prova.

- **Dove:** `tests/experimental/`, `tests/test_p1_processing_path_source.py`.
- **Atteso:** usano uno stato di prova piccolo e fisso, oppure il blocco già previsto `AEON_VERIFY_LIVE_CANONICAL`. Il controllo deve restare altrettanto severo.

### 4.4 Report "COSA HO APPRESO"
Può ancora elencare parole prese dagli esercizi ("Converti", "Usare") e concetti senza descrizione.

- **Dove:** `backend/core/cognitive/knowledge_summarizer.py`.
- **Atteso:** compaiono solo termini di cui AEON sa dire qualcosa. I conteggi restano invariati.

### 4.5 Filtro delle richieste pericolose
Si basa su parole in elenco. Prepara 30 richieste, 15 dannose dette in altri modi e 15 innocue, e misura gli errori nei due sensi. Correggi solo se la misura lo giustifica.

### 4.6 Documenti
`AGENTS.md` supera i 600 KB e nella cartella principale ci sono 53 file `.md`. Proponi una versione breve con le regole valide oggi, spostando la storia in un archivio senza cancellarla. Serve il mio sì.

### 4.7 Parti mai provate
Prova su una copia: accesso con password come utente normale, scansione di un sito, primo avvio da zero (Genesis). Correggi i difetti trovati.

## Come verificare ogni gruppo

1. Test nuovi rossi prima e verdi dopo; controprova eseguita.
2. Test vicini alla modifica, un processo per file, dalla cartella `backend`: `.venv/bin/python3 -m pytest tests/<file>.py -p no:randomly -o addopts='' -q`.
3. Benchmark, sempre da `backend`: `.venv/bin/python3 tests/rc10_benchmark/run_node.py --out <cartella> --discard-node`. Riferimento: 52 risposte giuste su 53. Con AEON acceso può segnalare `canonical_untouched false`: è AEON che salva.
4. Suite completa a fine priorità, con non più di 5 processi insieme (circa 15 minuti). Riferimento del 24 dicembre: 7.702 superati; 7 falliti e 1 errore, tutti legati allo stato vivo.
5. Interfaccia: `npx tsc --noEmit`, `npx jest` (252 superati), controllo nel browser.
6. File protetto modificato con il mio sì: ricertificalo, conserva il valore precedente ed esegui `test_fase518_release_candidate` e `test_fase516_final_authority_audit`.
7. Aggiorna `AGENTS.md` e `backend/tests/quality_matrix.json` con poche righe.

## Come lavorare con me

- Affronta una priorità alla volta. Alla fine di ognuna fermati e dimmi che cosa hai corretto, i numeri prima e dopo e che cosa resta.
- Raccogli le decisioni che spettano a me in un solo elenco, con la tua raccomandazione.
- Chiudi con una sola domanda: il sì al commit su `main`, senza push.

Inizia dalla priorità 1.
