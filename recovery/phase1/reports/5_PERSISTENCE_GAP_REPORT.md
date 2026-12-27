# PERSISTENCE GAP REPORT — AEON Phase 1

Analisi dei 9 moduli registrati in `_ALL_MODULE_KEYS` ma **mai serializzati** (FACT, verificato
su `core/persistence.py` worktree).

---

## Metodologia

- `_ALL_MODULE_KEYS` (persistence.py:210-220) elenca **70** chiavi.
- `extractors = { … }` (worktree, righe ~527-855) mappa le chiavi a funzioni di estrazione.
- **9 chiavi presenti nel registry ma senza estrattore** → `_extract_module_data` restituisce
  `None` (riga 857-859) → `data is None` → **mai aggiunte a `_module_json_cache`** (riga 887) →
  **mai scritte in `state.json`**.

## I 9 moduli: stato per stato (§10)

| Modulo | registered | initialized | mutated | serialized | persisted | restored |
|---|---|---|---|---|---|---|
| `cognitive_lineage` | ✓ (registry) | ✓ (`SnapshotLineageEngine`) | ✓ (snapshots, learning events) | **✗** | **✗** | ✗ (loader riga 2139 legge, ma mai salvato → sempre vuoto) |
| `cognitive_bootstrap` | ✓ | ✓ (`CognitiveBootstrapEngine`) | ✓ (genome, domain packs, `bootstrap_complete`) | **✗** | **✗** | ✗ |
| `cognitive_capability` | ✓ | ✓ (`CognitiveCapabilityEngine`) | ✓ (capabilities, `load_state` esiste) | **✗** | **✗** | ✗ |
| `language_acquisition` | ✓ | ✓ (`LanguageAcquisitionEngine`) | ✓ (tokens, productions, rules, multilingual_mappings) | **✗** (estrattore **rimosso** nel worktree; presente nel commit `HEAD` riga 656) | **✗** | ✗ (loader riga 1796-1798 è `pass` — **no-op**!) |
| `language_state` | ✓ | ✓ | ✓ | **✗** (rimosso nel worktree; presente in HEAD riga 657) | **✗** | ✓ parziale (righe 1800-1804 setattr) — ma mai salvato |
| `concept_space` | ✓ | ✓ | ✓ | **✗** (rimosso nel worktree; presente in HEAD riga 658) | **✗** | ✓ parziale (setattr) — ma mai salvato |
| `internal_representation` | ✓ | ✓ | ✓ | **✗** (rimosso nel worktree; presente in HEAD riga 659) | **✗** | ✓ parziale — mai salvato |
| `multilingual_mapper` | ✓ | ✓ | ✓ | **✗** (rimosso nel worktree; presente in HEAD riga 660) | **✗** | ✗ (non gestito nel loader) |
| `semantic_language_engine` | ✓ | ✓ | ✓ | **✗** (rimosso nel worktree; presente in HEAD riga 661) | **✗** | ✗ |

**Legenda**: `✓` = sì, `✗` = no. "serialized" = presente nella mappa extractor; "persisted" =
effettivamente scritto in `state.json`; "restored" = ricaricato dal loader.

---

## Stato in memoria vs. stato persistito (§10)

**Quale stato esiste in memoria ma non è rappresentato nello storage persistente** (FACT):

1. **Storia evolutiva non ricostruibile**: `cognitive_lineage` (snapshots, nodes, major
   learning events, identity change log), `cognitive_bootstrap` (genome, maturity, domain
   packs) e `cognitive_capability` non sono MAI stati serializzati in nessun commit: la
   **storia evolutiva di AEON è andata persa a ogni riavvio** sin dall'inizio.
2. **Stato linguistico/concettuale**: i 6 moduli language/concept (language_acquisition,
   language_state, concept_space, internal_representation, multilingual_mapper,
   semantic_language_engine) **erano serializzati nel commit `HEAD` (d371416b righe 656-661)**,
   ma gli estrattori sono stati **rimossi nel worktree non committato**
   (diff `persistence.py`: 1020 inserzioni / 361 rimozioni). Conseguenza: lingue apprese,
   concetti formati, simboli interni, mapping multilingue e concetti semantici evoluti
   esistono in memoria e vengono **azzerati a ogni riavvio** dalla versione worktree.
3. **Fallback caricato**: i 2 backup legacy (07-10) contengono ancora questi 6 moduli con dati
   reali (es. `language_acquisition` = 155,920 byte di token/productions/rules nel backup
   26MB) → prova che **prima funzionava** e che il regressione è stato introdotto nel worktree.

---

## Causa (FACT)

- Registry `_ALL_MODULE_KEYS` elenca i 9 moduli (righe 218-219: `cognitive_lineage`,
  `cognitive_bootstrap`, `cognitive_capability`).
- La mappa `extractors` non li contiene (i 6 language/concept rimossi nel worktree; i 3
  cognitive_* mai presenti).
- Il loader (`load_state`) ha ancora codice per `cognitive_lineage/bootstrap/capability`
  (righe 2139-2149) e per `language_acquisition` (riga 1796 — **no-op `pass`**): legge chiavi
  che non vengono mai scritte → sempre default vuoti.

---

## Impatto

| Impatto | Gravità |
|---|---|
| Storia evolutiva (lineage/bootstrap/capability) mai persistita → irrecuperabile | **CRITICAL** |
| Lingue/concept state (6 moduli) persi a ogni riavvio da quando è attivo il worktree | **HIGH** |
| `sync_language_evolution_state()` (state_manager.py:1058) deriva metriche da sottosistemi in memoria che poi non vengono salvati → metriche incoerenti dopo riavvio | **MEDIUM** |

---

## Raccomandazione (NON implementata in PHASE 1, conforme §17)

Reintrodurre gli estrattori per i 6 moduli language/concept (ripristino del comportamento del
commit `HEAD`) e aggiungere estrattori per i 3 moduli cognitive_* — **solo in PHASE 2+**, dopo
l'approvazione, con test di round-trip serializzazione/deserializzazione. In PHASE 1 non è
stata modificata alcuna serializzazione.