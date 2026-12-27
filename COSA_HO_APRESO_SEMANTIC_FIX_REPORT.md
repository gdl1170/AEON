# COSA HO APPRESO — Semantic Repair (2026-10-02)

Audit RCA: `COSA_HO_APRESO_SEMANTIC_AUDIT.md` (read-only, 2026-09-29).
Questo documento registra il **fix** autorizzato esplicitamente (GO limitato a
code+tests; commit NON eseguito).

## Perimetro e cosa NON è stato toccato

- 4 file production, 4 file test, 1 documento di governance.
- Nessuna soglia abbassata. Nessun writer KG. Nessun accesso a
  `persistence.py`, `state.json`, `users.json`, M8, `_p0_state`, `fase518`.
- Nessuna asserzione indebolita: i due test che verificavano `33%` e lo
  zeroing di `consolidated` sono stati riscritti per verificare **proprietà**
  (mai degenere, mai fuori `[0,1]`, mai inventare la partizione), non per
  accettare il nuovo numero.

## Gli 8 difetti e la loro correzione

| # | Difetto | Tipo | Correzione |
|---|---------|------|------------|
| 1 | `Concetti non ancora consolidati` | **label falso** | Il producer conta `confidence<0.5` della memoria episodica, non lo stato di consolidamento → label `Concetti estratti a bassa confidenza (<50%, memoria episodica)`. Producer invariato. |
| 2 | `Duplicati: N` senza popolazione | **conflitto di popolazione** | Due righe distinte: `Duplicati fra candidati (CandidateStore)` (`source_hits>1`) e `Duplicati in memoria episodica (dedupe dei contenuti)`. |
| 3 | `coherence_guard` azzerava `consolidated` | **difetto produttivo** | Rimosso. La guardia di **presentazione** resta nel summarizer (labels senza conteggio = coerenza rotta → warning). |
| 4 | `consolidation_level` poteva superare 1.0 | **formula errata** | `round(consolidated/(acquired+consolidated))`, `0.0` a denominatore nullo → in `[0,1]` per costruzione. |
| 5 | `Error rate at 0.57` emesso come `Thought` | **misura ≠ conoscenza** | Il ramo non produce più Thought. `error_rate` resta parametro per compatibilità call-site. |
| 6 | `internal_consistency` senza producer | **metrica richiesta, mai emessa** | Derivata da `cognitive_runtime.error_history[-5:]` = `1 − mean`, window 5, assente → `None` → non renderizzata. Wiring in `cognitive_router`. |
| 7 | `Categorie: N` presentato come delta | **presentazione** | Ora `Categorie presenti nel grafo (census dei tipi, non un delta)`. |
| 8 | `Scartati: 0` | **numero inventato** | Rimosso dal rendering. **Finding lasciato OPEN** (vedi sotto). |

### Difetto 3 — il più importante

`knowledge_query_service.py:353` azzerava `consolidated` se `validated==0` **O**
`acquired==0`. La partizione KG valeva quindi **solo per accidente**. Rimossa:
`consolidated` è un conteggio reale, e la partizione ora è un invariante
globale verificato su stato reale:

- `signal 245 + acquired 9 + consolidated 3 = 257 = nodi KG`
- `validated 203 + pending 6 + rejected 31 + conflicting 11 = 251 = candidati`
- `consolidation_level` reale: `3/(9+3) = 0.25 → 25%` (prima `3/9 = 0.333 → 33%`)

Il difetto 6 è l'unico che il render non poteva mostrare: la metrica era
richiesta dal renderer ma nessun producer la emetteva, quindi si leggeva sempre
`None`. Ora è cablata e su stato reale vale `0.66166` (= `1 − 0.33834`), resa
`66%` — misura, non conoscenza: non entra tra le ipotesi.

## Verifica misurata

- **17/17** nuovi test RED → GREEN (`test_cosa_ho_appreso_semantic_contract.py`).
- **2×2 esplicita** sul file untracked `test_diagnosis_fixes.py`:
  codice originale + miei test → `2 failed`; codice fixato + miei test → `3 passed`.
- **A/B 55 moduli dipendenti, un processo per modulo**: baseline 30 failure,
  current 12, intersezione 12, **current-only = 0** → zero regressioni.
- **R12** `tests/answer`: **144 passed**.
- **Release candidate**: **85 passed**, 1 errore ambientale (sezione sotto).
- **Render deterministico**: 6 subprocess × 6 `PYTHONHASHSEED` → **un solo hash**
  `38046c018c66464b09b3dff459362dcdea6c70d2acc3a707df4377e40380c7bc`.
- **2 boot isolati** (canonical su copia, `SAVE_PATH` ripuntato prima
  dell'import di `main`): digest **identico** `6172bfcc3b475e03`,
  `KG_NODES 257`, `internal_consistency 0.66166`, `error_history_len 11`,
  GATE1 canonical **e** users **invarianti**.
- **Canary di re-iniezione**: ripristino di ciascun fix → RED sui test
  corrispondenti; `current-only = 0`. File ripristinati byte-identici.

## Dichiarazioni oneste (non nascoste)

1. **`/ask` su cold boot isolato → HTTP 500**, non colpa del fix:
   `ValueError: shapes (16,384) and (64,) not aligned` in
   `core/cognitive_engine.py:284` (`_select_neurons`). Riprodotto identico con i
   fix assenti via stash ⇒ preesistente/ambientale. Per questo il gate di boot
   usa la catena diretta `aggregate()` → `build_cognitive()` invece della route.
2. **Guard P1 — errore ambientale, attribuito con misura.**
   `touched=['backend/data/acos_state.json']`, `created=[]`. A **zero attività
   dei test** il file si riscrive da solo ogni 60 s esatti (t+60, t+120), quindi
   il writer è il server live, non un test. `state.json` era **invariato da
   31,5 h**. Il guard resta fail-closed e **non** è stato silenziato; resta
   però un difetto di attribuzione (non distingue il writer periodico del
   server da un leak di test) → dichiarato OPEN in `quality_matrix.json`.
3. **Test non tracciati in git.** `test_diagnosis_fixes.py` e
   `test_cosa_ho_appreso_semantic_contract.py` sono **untracked**: `git stash`
   non li ripristina. Per questo il confronto baseline per quei file è stato
   rifatto come 2×2 esplicita invece che come A/B. È parte del gap di
   governance già noto (file test non tracciati in `backend/tests/`).
4. **Finding `dead-acquisition-axis-discarded` resta OPEN.** Non è stato
   corretto: manca ancora il semantic contract di `discarded` (quale
   popolazione, quale producer autorevole, quali transizioni). La chiave
   esiste in `aggregate()` con fallback `documents_discarded` discorde. Il
   renderer non la mostra più — questo è il minimo onesto, non una soluzione.
5. **`consolidated ≤ acquired` e `acquired ≤ validated` NON sono invarianti
   globali**: sono popolazioni diverse. L'unica garanzia è la coerenza di
   presentazione labels ⊆ counts, mantenuta e testata.

## Gate di integrità

- GATE1 verificato a più riprese: `state.json` e `users.json` byte-identici.
- INV-11: nessun writer KG; i test usano fake espliciti (`_FakeQueryService`,
  `_FakeCandidateStore`), coerente col divieto di accesso diretto al KG.
- Baseline protetta: nessun file toccato è in `PROTECTED_FILES_BASELINE`.

## Follow-up 2026-10-08 — classi e popolazioni dichiarate (render-only)

Il repair del 2026-10-02 aveva corretto i valori, ma lasciava **ambigue le
classi**: nella stessa sezione convivevano un SNAPSHOT del KG (`Acquisiti`,
`Consolidati`), un DELTA della finestra episodica (`Concetti aggiunti`,
`Relazioni create`) e un CENSUS (`Categorie`), **senza popolazione/unita'
dichiarata**. Un per-run `0` sembrava cosi' contraddire lo snapshot del grafo
`9`, pur misurando una popolazione diversa.

### Determinazione (read-only, sul canonical `b32c9a2d…`)

- `acquired`/`consolidated` **non creano nodi/edge** al momento del report: sono
  **bucket di uno snapshot** del KG. **Non esiste** un producer di delta KG
  per-run. Quindi `Concetti aggiunti: 0` **non** contraddice `Acquisiti: 9`.
- Due popolazioni disgiunte, due producer:
  `KnowledgeQueryService.aggregate()` (SNAPSHOT autorevole) e
  `KnowledgeSummaryBuilder` (finestra episodica).

### Fix (solo `core/cognitive/knowledge_summarizer.py`; conteggi e producer invariati)

| campo | classe | popolazione dichiarata |
|---|---|---|
| Segnali | SNAPSHOT | nodi KG senza provenienza |
| Acquisiti | SNAPSHOT | nodi KG con provenienza |
| Consolidati | SNAPSHOT | nodi KG verificati |
| Candidati / Validati / In attesa / Rifiutati / In conflitto | SNAPSHOT | CandidateStore / candidati |
| Duplicati fra candidati | SNAPSHOT | CandidateStore (`source_hits>1`) |
| Concetti/Relazioni osservati nella finestra episodica (per-run) | DELTA | finestra episodica |
| Categorie presenti nel grafo (census dei tipi, non un delta) | CENSUS | tipi `node_type` distinti |
| Livello consolidamento | RATE | `consolidati / (acquisiti + consolidati)` |
| Coerenza interna (tasso, ...) | RATE | `1 − mean(error_history[-5:])` |

Heading espliciti: `## Assi di acquisizione (istantanea corrente, non un delta)`
e `## Evoluzione cognitiva (finestra episodica, non delta del grafo)`. Prefissi
`LABEL: NUM` mantenuti byte-compatibili (dichiarazione in coda).

### Verifica misurata

- Stato live reale (read-only, canonical byte-identico): il render post-fix
  dichiara ogni popolazione; partizioni `245+9+3 = 257` (nodi KG) e
  `203+6+31+11 = 251` (candidati) mostrate come **due popolazioni**, non una scala.
- Nuovo `tests/test_cosa_ho_appreso_axis_units.py`: **15 passed**.
- Regressione mirata (11 moduli COSA/summarizer/query): **138 passed**.
- GATE1: `backend/state.json` `b32c9a2d…` byte-identico; `knowledge_summarizer.py`
  **non** e' in `PROTECTED_FILES_BASELINE` (nessuna ri-certificazione).
- Governance: nuova chiave `cosa_ho_appreso_semantics.axis_units_2026_10_08` +
  `resolved_fixes[cosa_ho_appreso_axis_units]`; `certified_semantics`
  `consolidation_level` riallineato alla formula corrente (era `3/9=0.333`).

### Superficie sorella — `RANKING DELLA CONOSCENZA` (stessa classe, altro report)

`core/cognitive/self_knowledge.py::_rank_relations` rendeva `len(kg.edges)` —
uno **SNAPSHOT** dell'intero set di edge del KG — sotto il label
**`Relazioni create`**, rivendicando creazione per un totale di stato corrente.
Fix render-only: `Relazioni nel grafo (istantanea): N connessioni` (la lista
`recenti` resta la finestra episodica reale); ramo vuoto
`Relazioni nel grafo (istantanea): nessuna ancora`. Conteggio e producer
invariati. Test: `test_self_knowledge_ranking.py` +1
(`test_relations_line_declares_snapshot_not_delta`) → **11 passed**;
`Relazioni create` assente dal render. `self_knowledge.py` **non** in
`PROTECTED_FILES_BASELINE`. Governance:
`cosa_ho_appreso_semantics.ranking_relations_2026_10_08` +
`resolved_fixes[self_knowledge_ranking_relations_snapshot]`.

## Stato

**READY FOR GO — COMMIT** (follow-up 2026-10-08 incluso)
(nessun commit eseguito; in attesa di GO esplicito per il commit)