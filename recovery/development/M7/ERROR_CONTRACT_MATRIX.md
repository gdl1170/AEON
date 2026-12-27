# ERROR_CONTRACT_MATRIX — M7 FASE M7.3

**Data:** 2026-08-16
**Metodo:** input invalidi su endpoint critici via TestClient. Regola I-R4: input invalido → 4xx deterministico, MAI 500. Un 500 da input invalido = FAIL.

**Risultato: 24/24 test PASS. Nessun 500 da input invalido rilevato. Nessun FAIL.**

## Finding

| ID | Endpoint | Input | Codice reale | Atteso | Severità | Classificazione |
|----|----------|-------|--------------|--------|----------|-----------------|
| E-CONTRACT-001 | `POST /files/work-dir` | `{path:""}` (reset) | 400 "Path cannot be empty" | 4xx | Low | **FORMALIZZATO in M9**: `{path:""}`/whitespace → `200 {"status":"reset","path":<DEFAULT_UPLOAD_DIR>}` (contratto design M9 §7, Opzione A); il reset non cancella/sposta file né metadata; frontend `handleUnlinkDir` senza catch vuoto. Aggiornato con il nuovo contratto. |
| E-CONTRACT-002 | `POST /ask` | `{question:""}` | 200 (risposta gap-aware "Nessun dato disponibile") | — | Info | Lenient input acceptance: input vuoto gestito con risposta cognitiva, non errore. Nessun FAIL. |
| E-CONTRACT-002 | `POST /lineage/birth` | `{}` | 200 (default) | — | Info | Lenient: campi con default. Nessun 500. |
| E-CONTRACT-002 | `POST /algebra/integrate` | `{}` | 200 (delta-zero, inerte) | — | Info | Lenient: nessun effetto. Nessun 500. |

## Matrice

| Endpoint | Input invalido testato | Codice | Contratto |
|----------|------------------------|--------|-----------|
| `POST /api/v1/ask` | question=42 | 422 | OK |
| `POST /api/v1/ask` | question mancante | 422 | OK |
| `POST /api/v1/ask` | neural_lm="si" | 422 | OK |
| `POST /api/v1/auth/login` | body `{}` | 4xx | OK |
| `POST /api/v1/auth/login` | type errati | 4xx | OK |
| `POST /api/v1/files/upload-batch` | senza files | 4xx | OK |
| `POST /api/v1/files/work-dir` | path relativo | 400 | OK |
| `DELETE /api/v1/web/sources` | url mancante | 422 | OK |
| `DELETE /api/v1/web/sources` | url sconosciuto | 404 | OK |
| `POST /api/v1/web/schedule` | interval invalido | 4xx | OK |
| `POST /api/v1/lineage/export/{id}` | id inesistente | 404 | OK |
| `GET /api/v1/snapshots/{id}/preview` | id inesistente | 4xx | OK |
| `POST /api/v1/kacf/acquire` | body `{}` | 4xx | OK |
| `POST /api/v1/kacf/implement-capability` | body `{}` | 4xx | OK |
| `POST /api/v1/feedback` | rating=99 | 4xx | OK |
| `POST /api/v1/hypothesis/test` | body `{}` | 4xx | OK |
| `POST /api/v1/concept/create` | body `{}` | 4xx | OK |
| `GET /api/v1/dcf/aeml/export/read` | export_id mancante | 4xx | OK |
| `GET /api/v1/...` (route inesistente) | — | 404 | OK |
| Error body | — | `{"detail": ...}` | OK |

## Verdetto M7.3
- **G2 (Error contract): PASS.** Nessun 500 da input invalido; 4xx deterministici; error body uniforme `{"detail": ...}`.
- **Findings E-CONTRACT-001/002:** severità Low/Info, nessuna correzione critica richiesta. E-CONTRACT-001 documentato come behavioral gap frontend↔backend (intent reset non supportato) → future backlog (non bloccante).