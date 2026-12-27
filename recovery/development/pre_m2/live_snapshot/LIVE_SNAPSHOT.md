# LIVE SNAPSHOT — PRE-MILESTONE 2

**Gate:** BASELINE RESTORATION GATE (pre-M2)
**Data/ora cattura:** 2026-08-15 16:51 local
**Scopo:** conservare copia verificabile dello stato live PRIMA di stop server e restore baseline.

---

## A. Processi live rilevati

| PID | Command | Porta |
|---|---|---|
| 91648 | `uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1` | 8000 (LISTEN) |
| 91666 | `npm exec next dev --port 3000` | — |
| 91686 | `node .../next dev --port 3000` | 3000 (LISTEN) |

## B. Stato live catturato (al momento della copia)

| Artefatto | SHA-256 (primi 16) | Byte | Note |
|---|---|---|---|
| `state.live.json` | `1dba7f7072ead504` | 10.570.727 | catturato da `backend/state.json` |
| `state.live.manifest` | `11de6092fdaa89e7` | 29.912 | **coincide con manifest baseline certificato** |
| `state.live.manifest.json` | `717fe97db3ce81c4` | 55.491 | journal attivo (100+ write) |
| `state.live.recovery_artifacts.json` | `21bf2da8bad5693e` | 955 | protected artifacts |

> **NOTA di stabilità**: durante la verifica la `state_version` è avanzata
> (58 → 139) perché il server era ancora in esecuzione e `_save_incremental`
> continuava a scrivere. Il file snapshot è uno stato **consistente al
> momento della copia atomica**; non è una baseline, è evidenza del drift.

## C. Metadata live (dallo snapshot)

```json
{
  "schema_version": 2,
  "state_version": 139,
  "written_at": 1786805475.553195
}
```

| Metrica | Valore |
|---|---|
| KG nodes | 258 |
| KG edges | 124 |
| Candidates | 122 |
| Memoria consolidata | 340 |
| Memoria ephemeral | 0 |
| schema_version | **2** |
| state_version | **139** (NON baseline) |

## D. Interpretazione

Questo stato NON è la baseline certificata. È il risultato del boot del
server (uvicorn PID 91648) avviato prima di questa sessione. La baseline
certificata (state_version 10, hash `28a4dc2eadffd6f0`) resta intatta in
`recovery/phase4/baseline/`.

## E. Backup disponibili (protected artifacts)

Verificati da `state.live.recovery_artifacts.json` (3 hashes registrati):
`4e28b41a…`, `062ec462…`, `0d75b4e9…` — corrispondenti ai file
`state.json.bak.1786541308`, `state.json.bak.1783707990`,
`state.json.bak.1783715491`.

---

FINE LIVE SNAPSHOT
