# Verifica corrispondenza Backend ↔ Frontend

**Data:** 2026-08-12 19:01 UTC  
**Aggiornamento M6 (AD-5):** 2026-08-16  
**Metodo:** confronto delle stringhe API nei sorgenti `frontend` esclusi gli artefatti `.next` con `app.openapi()['paths']` generato dall'app FastAPI reale.

## Risultato numerico

- Endpoint backend pubblicati da OpenAPI: **652 path**.
- Path distinti trovati nel frontend sorgente: **163**.
- Path corrispondenti direttamente o dopo normalizzazione dei parametri: **150**.
- Riferimenti non corrispondenti: **13**, di cui 10 presenti solo in testi/documentazione UI e 3 riferimenti tecnici da verificare.
- Il frontend contiene anche molti artefatti `.next`; non sono stati usati per la verifica perché non sono sorgente.

## Riferimenti non corrispondenti

| Riferimento frontend | Origine | Esito |
|---|---|---|
| `/api/v1/:path*` | `next.config.js` rewrite | Configurazione proxy, non endpoint applicativo |
| `/api/v1/chat` | `locales/en.ts`, `locales/it.ts` | Testo/documentazione obsoleto: il backend pubblica `/api/v1/ask` |
| `/api/v1/dcf/aeml/aeri` | locale | Testo/documentazione obsoleto o endpoint non pubblicato |
| `/api/v1/dcf/aeml/evolution` | locale | Testo/documentazione obsoleto: esistono `/evolution/status` e `/evolution/certificate` |
| `/api/v1/identity` | locale | Testo/documentazione obsoleto: esistono `/identity/state`, `/identity/report`, ecc. |
| `/api/v1/language` | locale | Testo/documentazione obsoleto: esistono endpoint figli `/language/*` |
| `/api/v1/scan` | locale | Testo/documentazione obsoleto: il backend pubblica `/api/v1/web/scan` |
| `/api/v1/upload` | locale | Testo/documentazione obsoleto: il backend pubblica `/api/v1/files/upload` |
| `/api/v1/accf` | `services/accfService.ts` | Base URL senza operazione. Il backend pubblica solo `/accf/thinking/*`, `/accf/telling/*`, `/accf/events`, `/accf/statistics` |
| `/api/v1/dcf` | `services/dcfService.ts` | Base URL senza operazione. Il backend pubblica endpoint figli `/dcf/status`, `/dcf/peers`, ecc. |
| `/api/v1/evolution/controller/${action}` | `CognitiveEvolutionDashboard.tsx` | Costruzione dinamica. Backend accetta solo `propose`, `simulate`, `evaluate`, `apply`, `revert`, non un'azione arbitraria |
| `/api/v1/fabric/module/${mid}/${action}` | `FabricDashboard.tsx` | Costruzione dinamica. Backend accetta solo `pause`, `resume`, `restart` e usa `{module_id}` |
| `/api/v1/system/process-info` | `SystemMonitor.tsx` | Verificare: non trovato negli endpoint OpenAPI confrontati |

## Aggiornamento M6 (AD-5) — 2026-08-16

Correzioni applicate per allineare la documentazione al contratto reale:

| Voce | Azione M6 |
| --- | --- |
| `/api/v1/chat` | Locales it/en corretti → `/api/v1/ask` (esiste) |
| `/api/v1/scan` | Locales it/en corretti → `/api/v1/web/scan` |
| `/api/v1/upload` | Locales it/en corretti → `/api/v1/files/upload` |
| `/api/v1/language` | Locales it/en corretti → `/api/v1/language/state` |
| `/api/v1/identity` | Locales it/en corretti → `/api/v1/identity/summary` |
| `/api/v1/dcf/aeml/evolution` | Locales it/en corretti → `/api/v1/dcf/aeml/evolution/status` |
| `/api/v1/dcf/aeml/aeri` | Locales it/en aggiornati: AERI è esposto da `/api/v1/dcf/aeml/evolution/status` (via `engine.get_evolution_status()`), non come endpoint dedicato |
| `/api/v1/system/process-info` | **Endpoint implementato** in `backend/main.py` (era consumato da `SystemMonitor.tsx` ma non esisteva). Ritorna `cpu_percent`, `system_used_ram_pct`, `system_total_ram_mb`, `rss_mb`, `disk_percent`, `pid` via psutil con fallback |

Restano fuori scope (base URL, non errori runtime): `/api/v1/accf`, `/api/v1/dcf` (base URL in `accfService.ts`/`dcfService.ts`), costruzioni dinamiche `evolution/controller/${action}` e `fabric/module/${mid}/${action}` (azioni whitelistate lato backend).

## Verifiche concrete

### Path pubblici confermati
Sono presenti in OpenAPI e consumati dal frontend, tra gli altri:

- `/api/v1/ask`
- `/api/v1/auth/login`, `/register`, `/logout`, `/me`
- `/api/v1/files`, `/files/upload`, `/files/upload-batch`
- `/api/v1/web/scan`
- `/api/v1/knowledge/*`
- `/api/v1/evolution/*`
- `/api/v1/dcf/*`
- `/api/v1/accf/*`
- `/api/v1/identity/*`
- `/api/v1/language/*`

### Discrepanze semantiche rilevanti
1. Le traduzioni descrivono ancora alcuni endpoint storici (`chat`, `upload`, `scan`, `language`, `identity`) come se fossero endpoint singoli. Sono descrizioni UI, non chiamate runtime, ma possono guidare l'utente verso URL inesistenti.
2. `SystemMonitor.tsx` usa `/api/v1/system/process-info`, che non compare nello schema OpenAPI. Questo è il candidato più concreto a una chiamata frontend non supportata.
3. I client `accfService.ts` e `dcfService.ts` definiscono base URL, ma le chiamate effettive devono essere valutate sulle funzioni che aggiungono il suffisso. Il base URL isolato non costituisce un errore runtime.
4. Le chiamate dinamiche di evolution e fabric devono validare l'azione contro l'insieme backend. L'OpenAPI mostra azioni finite, non un dispatcher libero.

## Decisione

**PARITÀ PARZIALE, non completa.** Il contratto principale è ampiamente allineato, ma la voce `/api/v1/system/process-info` non è dimostrata dal backend e le traduzioni contengono path obsoleti. Prima di dichiarare piena corrispondenza occorre:

- ~~decidere se aggiungere un endpoint process-info o rimuovere/sostituire il consumo frontend~~ → **fatto in M6 (AD-5): endpoint implementato**;
- ~~correggere le voci locali obsolete~~ → **fatto in M6 (AD-5): locales it/en allineati**;
- aggiungere test che estraggano i path frontend sorgente e li confrontino con OpenAPI → **fatto in M6 (test AD-5)**;
- aggiungere test sulle whitelist delle azioni dinamiche → fuori scope M6;
- eseguire build frontend e smoke test HTTP dopo le correzioni → eseguito in regressione M6.

Nessuna modifica funzionale è stata applicata in questa verifica: le discrepanze sono state prima separate tra testo, base URL, path dinamici e possibile chiamata runtime non supportata.
