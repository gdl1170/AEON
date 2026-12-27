# M5 — EVIDENCE LOG

**Start date:** 2026-08-16

## REGOLA ASSOLUTA 0 — Baseline check (start)

| Item | Value |
| ---- | ----- |
| Backend process | STOPPED (ps: none) |
| Frontend process | STOPPED |
| Ports 8000/3000 | free |
| `backend/state.json` sha256 | `28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e` |
| `backend/state.json.manifest` sha256 | `11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206` |
| Expected pre-M4 | `28a4dc2eadffd6f0...` / `11de6092fdaa89e7...` |
| Baseline M4 | `28a4dc2eadffd6f0` / `11de6092fdaa89e7` (byte-identical) |
| Result | PASS — baselines match certified values |

## Invariants (design I-R1..I-R6)

- I-R1: runtime state never versioned.
- I-R2: pre-M4 baseline immutable, versioned as historical reference.
- I-R3: M4 baseline versioned.
- I-R4: no secret enters repo.
- I-R5: clean checkout reproducible.
- I-R6: commit by category, never `git add -A`.

## Safety events

- No secret found → no STOP.
- No baseline change → no STOP.
- No runtime found → no STOP.