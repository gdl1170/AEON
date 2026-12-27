# RECOVERY REPORT — AEON Phase 1

## Original (preservato byte-for-byte)

Tutti gli artefatti di stato originali sono copiati byte-for-byte in
`recovery/phase1/original/` e hashati in `recovery/phase1/hashes/original_manifest.sha256`.

| Artefatto | Size (bytes) | SHA-256 |
|---|---|---|
| `state.json` | 1,169,443 | `599aca626e2e1b25da710d5c2ef67e4351dbe32def51df6bca661124d8e656dc` |
| `state.json.bak.1783707990` | 26,068,997 | `062ec4625bbe313ee7964ad9225b828bea6d1b96e6d900d36d2f03a58951f8d8` |
| `state.json.bak.1783715491` | 1,448,543 | `0d75b4e90e1c6e97711e297be41f3ef422541e780eb5c46f4ab75fd116b45fc7` |
| `state.json.bak.1786541308` | 25,185,134 | `4e28b41a65e0f7ab2327eacdeabfe610800efc0576e01240fb9563b2355c3c34` |
| `rate_limit.db`, `observatory.db` | — | in manifest |
| `data/acos_state.json`, `data/users.json`, `data/telemetry_cache.json`, `data/knowledge_gaps.json` | — | in manifest |
| `state_assets/*.json` + `.tmp` orfani | — | in manifest |

La copia preservata di `state.json` ha hash **identico** all'originale corrente
(verificato: `599aca…` = `599aca…`). Nessun originale è stato sovrascritto.

---

## Backup

Analizzati tutti e tre i backup `.bak.*` (FACT):

| Backup | Validità JSON | Contiene KG/candidate/consolidated? | Esito recovery |
|---|---|---|---|
| `.bak.1783707990` | VALIDO | NO KG, NO candidate, consolidated=1000 (era 07-10, 37 chiavi) | Candidato fallback |
| `.bak.1783715491` | VALIDO | NO KG, NO candidate, consolidated=0 (era 07-10, 37 chiavi) | **Selezionato da `_find_latest_backup()`** |
| `.bak.1786541308` | **INVALIDO** (Extra data) | **SÌ: 1352/1306/2000/817** | **SKIPPATO** (pur contenendo tutta la conoscenza) |

---

## Recoverable Data

`state.json.bak.1786541308`:

- **VALID JSON RANGE**: byte `[0, 24,750,564)` — prefisso che parse correttamente.
  Termina con `}` pulito alla fine del documento (ultimo byte = `}`).
- **INVALID RANGE**: byte `[24,750,564, 25,185,134)` = 434,570 byte di garbage,
  100% stampabile, preservato separatamente e **non modificato in-place**.

Contenuto del garbage (analisi forense, FACT):
1. ~830 byte di **testo news grezzo non scappato** (es. `via Mariani - Gordini - Gardini…`),
   che corrisponde a contenuto web scansionato (`web:custom:https://www.comune.ravenna.it`).
2. Frammenti serializzati di item memoria/candidate (chiavi `access_count`, `last_seen`,
   `source_hits`, `subject`, `predicate`, `object`).
3. Una **seconda serializzazione parziale dell'intero stato**, troncata a metà documento:
   termina con la coda `…"total_submitted":0}}` — lo **stesso** tail del documento valido
   (chiave `cognitive_problem_solver`).

Interpretazione: il file = [documento JSON completo e valido] + [garbage appeso dopo la
chiusura]. Il garbage contiene una seconda scrittura serializzata dell'*intero* stato,
troncata: signature di **scrittura concorrente** sullo stesso `state.json.tmp` (path fisso,
riga 903) o di appende accidentale dopo un save completo.

---

## Corrupted Data

`recovery/phase1/corrupted/garbage_after_valid_end.bin` (434,570 bytes)
SHA-256: `cd268df0830e9c135c1cadbcc6e76209b321370c5351a91520fb4ef0436483f6`

Preservato integralmente, NON corretto in-place, NON cancellato.

---

## Recovered Counts

`recovery/phase1/recovered/state_recovered.json` (normalizzato, indented)
e `recovery/phase1/recovered/state_prefix_raw.json` (prefisso grezzo byte-identico
al range valido dell'originale).

| Metrica | Atteso (audit) | Verificato sul contenuto reale |
|---|---|---|
| KG nodes | ≈ 1352 | **1352** (id unici: 1352, duplicati: 0) |
| KG edges | ≈ 1306 | **1306** (id unici: 1306, duplicati: 0) |
| Candidate | ≈ 2000 | **2000** (id unici: 2000, duplicati: 0) |
| Memoria consolidata | ≈ 817 | **817** (chiavi uniche: 817, duplicati: 0) |
| Ephemeral memory | — | 50 |

I numeri sono stati **verificati sul contenuto reale**, non assunti.

---

## Integrity Results

| Controllo | Risultato |
|---|---|
| Duplicati id nodi | 0 (1352/1352 unici) |
| Duplicati id edge | 0 (1306/1306 unici) |
| Edge con refs a nodi mancanti | 0 (source_id e target_id sempre risolti) |
| Duplicati id candidate | 0 (2000/2000 unici) |
| Candidate senza fingerprint | 0 |
| Candidate con fingerprint duplicata | 2000 fingerprint, 976 uniche (stessa fact da sorgenti diverse → atteso) |
| Duplicati chiavi memoria consolidata | 0 (817/817 unici) |
| Contenuti consolidati duplicati | 196 (stesso contenuto con id diversi → atteso, da sorgenti/web diverse) |
| Embedding numpy (marcatore `__numpy__`) | 1352/1352 nodi |
| Timestamp | nodi creati tra 08-12 09:54 e 08-12 15:17 (coerenti col backup 15:28) |
| Provenance | presente su nodi e candidate (es. `web:custom:https://www.regione.puglia.it`, ecc.) |
| Candidate state | validated=779, rejected=1171, conflicting=50 |
| Candidate validation_status | assente (None) su tutti → il campo `state` è la SSOT (vedi inconsistency matrix I-07/I-08) |

### Reporting REQUESTED in §7

```
RECOVERED   : 1352 nodi, 1306 edge, 2000 candidate, 817 consolidated, 50 ephemeral
CORRUPTED   : 434,570 byte (garbage) preservati separatamente, nessun dato utile perso
MISSING     : nessun dato mancante rispetto al prefisso valido
DUPLICATED  : 0 id duplicati; 196 contenuti consolidati identici con id diversi (attesi)
ORPHANED    : 0 edge orfani; 0 candidate orfane
UNRESOLVED  : nessuno nel prefisso valido
```

Il recovery è completamente auditabile: ogni trasformazione è `original → operazione → output
→ validazione`, con hash registrati in `recovery/phase1/hashes/`.