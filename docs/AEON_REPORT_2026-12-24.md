# AEON: abstract e report della piattaforma

Adaptive Evolutionary Ontological Network · 24 dicembre 2026

## Abstract

AEON è una piattaforma che legge documenti, ne ricava concetti e relazioni e risponde alle domande usando soltanto ciò che ha letto. A differenza di un chatbot basato su un modello linguistico, non genera testo in modo statistico: applica regole esplicite a un grafo di conoscenza, cita la frase e il documento da cui proviene la risposta e, quando non trova evidenze, dichiara "Non lo so". Ogni nuova relazione passa da una sequenza unica: estrazione, candidatura, validazione e registrazione nel grafo con la propria fonte. Lo stato attuale contiene 3.452 concetti e 2.079 relazioni attive; le fonti lette sono 30. Su un insieme di controllo di 75 domande AEON ne supera 73; sui testi dello stesso insieme il 91% delle relazioni estratte è corretto e il 65% dei fatti presenti viene colto. I limiti principali sono la copertura, perché AEON spesso non riconosce una risposta scritta con parole diverse dalla domanda, e la qualità delle relazioni lette dai libri reali, più bassa che nei testi di controllo. AEON è quindi adatto a consultare in modo verificabile una raccolta di documenti, non a sostituire un assistente generico.

## 1. Che cos'è

AEON è composto da un backend in Python (FastAPI) e da un'interfaccia web (Next.js). Funziona su un singolo computer e, con l'avvio predefinito, accetta connessioni solo da quel computer.

Tre principi lo distinguono:

- **Solo ciò che è documentato.** Una risposta di contenuto cita ciò che una fonte dice, oppure deriva da un calcolo o da una deduzione con le premesse indicate.
- **Memoria e conoscenza sono separate.** Un testo letto resta in memoria. Diventa conoscenza solo se una frase afferma una relazione e la relazione supera la validazione.
- **Nessun modello generativo.** AEON usa un piccolo modello neurale solo per misurare la somiglianza tra testi, mai per scrivere le risposte.

## 2. Come funziona

| Fase | Che cosa succede |
|---|---|
| Lettura | I documenti vengono divisi in brani e letti in sottofondo |
| Estrazione | Le regole cercano frasi che affermano una relazione, come "X è Y" o "X usa Y" |
| Validazione | Ogni relazione candidata è accettata, respinta o segnata in conflitto |
| Registrazione | Quella accettata entra nel grafo con la frase e la fonte |
| Risposta | AEON cerca nel grafo e nelle fonti, poi cita, deduce, calcola oppure dice "Non lo so" |

Altre capacità: calcoli aritmetici, percentuali ed equazioni di primo grado; sillogismi e deduzioni con premesse citate; confronto tra due concetti; dichiarazione delle fonti in conflitto; rifiuto delle richieste dannose, basato su parole chiave.

## 3. Stato misurato

### Contenuto

| Voce | Valore |
|---|---|
| Concetti | 3.452 |
| Relazioni attive | 2.079 |
| Fonti lette | 30 |
| Relazioni con prova di validazione registrata | 2.073 su 2.079 |

Di queste relazioni, 145 hanno come prova un testo generato in passato dal sistema e non una frase del documento. AEON le riconosce e non le presenta come fatti.

### Esattezza sull'insieme di controllo

| Misura | Risultato |
|---|---|
| Domande superate | 73 su 75 |
| Domande a cui è giusto non rispondere | 11 su 11 |
| Conflitti tra fonti dichiarati | 3 su 3 |
| Relazioni estratte corrette | 91% (227 su 250) |
| Fatti dei testi colti da AEON | 65% (226 su 346) |
| Gli stessi fatti, nella parte tenuta da parte | 58% (76 su 132) |

Le domande di controllo sono semplici e verificano che la risposta contenga i termini attesi. Il risultato non equivale quindi a un'esattezza del 97% su qualsiasi domanda.

### Qualità sui libri reali

- In un campione di 34 relazioni controllate a mano, circa 4 su 10 sono imprecise o senza senso. Raramente compaiono nelle risposte, che di solito citano la frase intera.
- Il 90% dei concetti ha un solo collegamento e il grafo è diviso in 1.378 gruppi separati. Questo limita i ragionamenti a più passaggi.

### Funzionamento

| Verifica | Esito |
|---|---|
| Tempo tipico di risposta | circa 0,4 secondi |
| Pagine interne controllate | 382, nessun errore imprevisto |
| Test automatici, ultima esecuzione completa | 7.615 passati, 5 falliti, 35 saltati |

I 5 test falliti sono noti: dipendono dallo stato reale, che è cresciuto. L'esecuzione si riferisce alla versione `e943c525`.

## 4. Limiti e rischi

1. **Copertura.** AEON risponde spesso "Non lo so" anche quando un libro contiene la risposta con altre parole. Esempio: chi ha inventato il Web.
2. **Relazioni deboli.** Vedi "Qualità sui libri reali" nella sezione 3.
3. **Matematica limitata.** Equazioni di secondo grado, proporzioni e problemi a parole non sono risolti.
4. **Lingua.** Le fonti in inglese vengono citate in inglese.
5. **Pannelli senza dati.** Realtà, Validazione, DCF e AEML restano a zero, perché nulla li alimenta.
6. **Sicurezza dell'interfaccia.** Restano due vulnerabilità note, una critica e una alta, che richiedono il passaggio da Next.js 14 a 16. L'esposizione è ridotta finché AEON resta accessibile solo dal computer locale.
7. **Copie di sicurezza.** Le modifiche più recenti e le copie dello stato stanno sullo stesso disco del computer. Il 24 dicembre 2026 il disco di Time Machine non era raggiungibile.

## 5. Priorità consigliate

1. Creare una copia del progetto e dello stato su un altro disco.
2. Aggiornare Next.js, passaggio necessario prima di aprire AEON ad altri computer.
3. Riconoscere i sinonimi nelle domande, per ridurre i "Non lo so" evitabili.
4. Migliorare l'estrazione dai libri e unire i concetti doppi.
5. Nascondere i pannelli senza dati.

## 6. Come sono stati ottenuti i dati

- **Contenuto:** lettura dello stato salvato, senza modificarlo.
- **Esattezza:** insieme di controllo fisso del progetto, con 75 domande, 202 brani di testo e una tabella, eseguito due volte il 24 dicembre 2026 con risultato identico.
- **Qualità sui libri:** campione casuale valutato da Claude, una sola volta. Il dato è indicativo.
- **Tempi e pagine:** misurati su una copia isolata; i tempi, a computer scarico.

L'interfaccia non è stata ricontrollata nel browser per questo report.
