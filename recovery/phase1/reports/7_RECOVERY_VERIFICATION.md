# RECOVERY VERIFICATION — AEON Phase 1

Dimostrazione che il recovery produce uno stato **coerente** (§16.7).

---

## 1. Provenienza e integrità byte-for-byte

- Prefisso estratto = `recovery/phase1/recovered/state_prefix_raw.json` (24,750,564 byte),
  **sottostringa esatta** del range valido `[0, 24,750,564)` dell'originale
  `state.json.bak.1786541308` (estrazione via slicing, nessuna modifica, nessuna
  ristrutturazione).
- `state_recovered.json` = parsing del prefisso + dump normalizzato: stessi dati,
  rappresentazione ri-ordinata/indentata.
- Originale e copia preservata: hash identici (`4e28b41a…` per `.bak.1786541308`;
  `599aca…` per `state.json` attuale).

## 2. Conteggi verificati sul contenuto (non assunti)

| Entità | Conteggio | Unicità | Ref integrity |
|---|---|---|---|
| KG nodes | 1352 | 1352/1352 | — |
| KG edges | 1306 | 1306/1306 | 0 dangling (source_id/target_id risolti) |
| Candidates | 2000 | 2000/2000 | 0 senza fingerprint |
| Consolidated memory | 817 | 817/817 | — |
| Ephemeral memory | 50 | — | — |

## 3. Coerenza interna

- **Topologia KG**: ogni edge punta a nodi esistenti (0 referenze orfane).
- **Stati candidate**: 779 validated / 1171 rejected / 50 conflicting — coerenti col flusso
  Candidate→Validation (la validazione seleziona, la rejection è la maggioranza attesa).
- **Embedding**: 1352/1352 nodi con vettore numpy marcato (`__numpy__`), deserializzabile.
- **Timeline**: nodi creati tra 08-12 09:54 e 08-12 15:17; candidate fino a 15:26; edge
  fino a 15:28:20; backup scritto 15:28:22 → **sequenza monotona e consistente**.
- **Provenance**: sorgenti presenti su nodi e candidate (web istituzionali italiane,
  `web:custom:…`), coerenza con l'attività di scanning del 12 agosto.

## 4. Confronto con lo stato corrente

| Metrica | Stato attuale (`state.json`) | Stato recuperato (12 ago) |
|---|---|---|
| KG nodes / edges | 0 / 0 | 1352 / 1306 |
| Candidates | 0 | 2000 |
| Consolidated | 0 | 817 |
| Ephemeral | 0 | 50 |
| Chiavi top-level | 61 (schema worktree) | 60 (schema 12 ago) |
| `neuron_count` | 9 | 20 |

Differenze di schema (60 vs 61 chiavi) = evoluzione normale del registry (aggiunta chiavi
nuove). Il recupero è **più recente e più ricco** dello stato corrente.

## 5. Verifiche incrociate sui dati recuperati (report #2 §Integrity)

- 0 duplicati id in tutte le entità.
- 196 contenuti consolidati identici con id diversi → attesi (stesso contenuto acquisito da
  sorgenti/web multiple), NON duplicazione.
- Fingerprint candidate: 2000 fingerprint, 976 uniche → stesso fatto rilevato da più sorgenti
  (comportamento atteso del pipeline).

## 6. Determinazione della coerenza (conclusione)

**Verdetto: il recovery produce uno stato COERENTE.**
- Il prefisso valido è completo (termina con `}`) e tutte le relazioni interne si chiudono.
- Non è richiesto alcun repair: nessuna correzione in-place, nessuna promozione
  memoria→knowledge, nessuna re-validazione (§8 rispettato).
- I dati recuperati sono disponibili per una **restaurazione deliberata** in PHASE 2+
  (dopo approvazione), a fronte del rischio che il rotator dei backup
  (`_cleanup_old_backups`, cap 5) cancelli `.bak.1786541308` e `.bak.17837*`.

## 7. Raccomandazione di custodia immediata

- **NON** cancellare `/Users/g_dl/AEON/backend/state.json.bak.1786541308`.
- Copia di sicurezza già conservata in `recovery/phase1/original/` e
  `recovery/phase1/recovered/` (hash in `hashes/`).
- Prima di qualunque riavvio del server, preservare un'ulteriore copia fuori dal rotator
  (es. in `recovery/phase1/`) per evitare la cancellazione automatica al prossimo full save.

## FINE RECOVERY VERIFICATION