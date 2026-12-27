# REALTIME_REPORT — M7 FASE M7.5

**Data:** 2026-08-16
**Risultato:** 9/9 test PASS. Contratto realtime verificato e conforme al design.

## Contratto reale (verificato da codice + test)

| Stream | Tipo | Path | Consumer frontend | Stato |
|--------|------|------|-------------------|-------|
| `/stream/cognitive` | **SSE vero** (text/event-stream, StreamingResponse) | `/api/v1/stream/cognitive` | `services/aeonStream.ts:29` → `useAeonCognitiveState` → `pages/index.tsx:6` | **PASS** — frame `connected{client_id}` + eventi `data:` da EventBus bridge |
| `/stream/state` | **JSON puro** (fallback polling) | `/api/v1/stream/state` | `aeonStream.ts` startPolling (GET 5s) | **PASS** — `{concepts,neurons,connections,interactions,confidence,...}` |
| `/stream/statistics` | **JSON puro** (fallback polling) | `/api/v1/stream/statistics` | `aeonStream.ts` startStatsPolling (GET 3s) | **PASS** — `{total_events,subscribers,sources,event_types,...}` |
| `/stream/inject` | POST test-event | `/api/v1/stream/inject` | `aeonStream.ts:110` → `pages/index.tsx:38` | **PASS** — pubblica `concept.created` sul bus, ricevuto dal generator |
| `/observatory/stream` | **SSE vero** | `/api/v1/observatory/stream` | `stores/neuralStore.ts:206` | **PASS** — frame `connected` + eventi |
| `/observatory/metrics/stream` | **SSE vero** | `/api/v1/observatory/metrics/stream` | `stores/neuralStore.ts:243` | **PASS** — frame `metrics{data:{activation,memory,reasoning,lifetime,timestamp}}` |
| WebSocket `NEXT_PUBLIC_AEON_WS_URL` | WS (disattivo) | env var, default vuoto | `services/aeonWebSocket.ts:62` — **nessun consumer reale** | Documented out-of-contract: fallback polling |

## Meccanismo SSE
- `SSEManager` (stream.py:24) registra una bridge sull'EventBus e fa fanout
  thread-safe (`core/threadsafe_sse.py`: `bind_loop` + `call_soon_threadsafe`)
  verso code `asyncio.Queue` per-client.
- Keepalive ogni 15s (`: keepalive`); drop client full (`QueueFull`).
- `system.tick` escluso dal cognitive timeline (telemetry liveness pulse).
- `observatory_neural._stream_metrics` fa fanout sul primo frame (metrics
  snapshot) poi eventi; `_trigger_metrics_stream` wired alla subscription del
  servizio osservatorio (line 77).

## WebSocket — Documented out-of-contract
- `aeonWebSocket.ts` definisce `getAeonWebSocket()` con `WS_URL = NEXT_PUBLIC_AEON_WS_URL || ""`.
- Con URL vuoto `startPolling()` fa HTTP fallback su `/api/v1/aeon/cognitive_state` ogni 5s.
- **Nessun consumer reale** (grep vuoto nel frontend) → servizio morto/opzionale.
- Nessun endpoint WS nel backend (OpenAPI: 0 path ws/socket).
- **Decisione:** il realtime effettivo è SSE + fallback polling. Il WS non fa parte
  del contratto attivo; lasciare come dead code documentato (nessuna azione M7).

## Verdetto M7.5
- **G6 (Realtime): PASS.** SSE funzionanti (cognitive + observatory x2), JSON
  polling per state/statistics, inject funzionante, nessun path WS spurio.
- Note di test: gli stream SSE sono verificati via generator asincroni diretti
  (pattern di `test_neural_observatory.py`) perché un TestClient HTTP sincrono
  blocca su StreamingResponse non terminante; la superficie HTTP (status/JSON)
  è verificata via TestClient.