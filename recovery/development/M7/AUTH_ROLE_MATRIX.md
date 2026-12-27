# AUTH/ROLE MATRIX — M7 FASE M7.6

**Data:** 2026-08-16
**Risultato:** 9/9 test PASS (di cui 1 subprocess production). Nessun FAIL.

## Identità (5)

| # | Identità | Credenziali | Atteso |
|---|----------|-------------|--------|
| 1 | **anonymous** | nessuna | 401 su mutazioni /auth; in development middleware passa |
| 2 | **invalid token** | `Bearer invalid-token` | 401 |
| 3 | **normal user** | JWT role `user` | passa auth; 403 su route poweruser |
| 4 | **poweruser** | JWT role `poweruser` | passa auth + role gate |
| 5 | **API-key** | `X-API-Key` | passa se valida; 401 se errata |

## Matrice verificata (subprocess AEON_ENV=production + AEON_API_KEY + admin creds)

| Richiesta | Anonymous | Invalid token | API-key valida | API-key errata | JWT poweruser |
|-----------|-----------|---------------|----------------|----------------|---------------|
| `POST /api/v1/ask` (mutazione) | 401 | 401 | 200 | 401 | 200 |
| `GET /health` (NO_AUTH) | 200 | 200 | 200 | 200 | 200 |

## Matrice verificata (development, route-level)

| Endpoint | Anonymous | user | poweruser | Nota |
|----------|-----------|------|-----------|------|
| `POST /api/v1/dcf/start` | 401 | 403 | 200/503 | require_poweruser; 503 = engine non inizializzato (contratto M6) |
| `POST /api/v1/dcf/aeml/parameters/update` | 401 | 403 | 200 | require_poweruser (M6) |
| `GET /api/v1/auth/me` | 401 | 200 | 200 | route-level token check |
| `POST /api/v1/auth/register` | — | — | — | register → role `user`, token valido |
| `POST /api/v1/auth/login` | — | — | — | credenziali corrette → token; errate → 401 |
| `POST /api/v1/auth/logout` | — | — | — | revoca token; me successivo → 401 |

## Verifiche aggiuntive

- **Flusso completo register→login→me→logout→me-invalidato:** PASS. Il token
  revocato viene rifiutato da `/auth/me` (401).
- **Password policy:** 400 per password corta (`<8`), come da `_validate_password`
  (min 8, richiede upper+lower+digit).
- **Boot produzione:** senza `AEON_ADMIN_USER`/`AEON_ADMIN_PASS` il server
  rifiuta il boot (RuntimeError) — policy di sicurezza senza credenziali
  hardcoded (core.auth.ensure_admin_user, §3.5 Costituzione).
- **require_poweruser unit:** 401 senza session (starlette Request).

## Verdetto M7.6
- **G3 (Auth): PASS.** 401/403/200 corretti su tutte le identità.
- **G4 (Role): PASS.** poweruser enforcement corretto su route sensibili
  (dcf/start, AEML write) come da AD-8/M6.
- **I-R3 (Authorization): PASS.** Boundary: middleware (produzione) + route
  dependency (poweruser) funzionano come contrattualizzato.