# MASTER AUDIT post-F4 — DESIGN

Sistema: AEON · Fase: **MASTER AUDIT post-F4** · Stato: **VERIFICA — nessuna implementazione**

## Nome
MASTER AUDIT post-F4: verifica integrale del sistema F1→F4 contro gli invarianti
e produzione della **baseline architetturale definitiva**, prerequisito per la
formulazione del prompt F5.

## Scopo
NON implementare nulla. Verificare su codice reale che l'intera catena
cognitiva costruita in F1→F4 rispetti il contratto INV-01..18, che non esista
alcun percorso di bypass, che la baseline di autorità (fase516/fase518) sia
integro, e produrre un unico documento di **baseline architetturale** a cui
agganciare la prossima fase (F5 — Memory Maturation).

## Input
- Baseline chiuso: `backend/state.json` sha256 `28a4dc2eadffd6f0`, manifest
  `11de6092fdaa89e7` (PHASE 4 baseline, unica sorgente di restore).
- Codice reale: `backend/core/*.py`, `backend/api/routes/*.py`, `backend/main.py`.
- Report F1→F4: `recovery/development/01_F1_*.md`, `F2/`, `F3/`, `F4/`.
- Autorità: `core/fase516.py` (FinalAuthorityGate), `core/fase518.py`
  (PROTECTED_FILES_BASELINE + RepositoryIntegrityAudit).
- Invarianti: INV-01..10 (`tests/test_phase3_invariants.py`), INV-11..18
  (`tests/test_phase4_invariants.py`), `test_core_layers_invariants.py`,
  `test_write_invariant.py`, `test_no_silent_except.py`.

## Output
- `recovery/development/AUDIT/MASTER_AUDIT.md` — report A..X.
- `recovery/development/AUDIT/evidence/` — output dei comandi di verifica.
- Verdict: **AUDIT PASS** oppure **AUDIT BLOCKED** (con azioni correttive).
- Baseline architetturale definitiva (sezione dedicata del report).

## Metodo (read-only, nessuna mutazione)
1. Stato repo: git status (worktree conforme), baseline sha256 verificato.
2. **Catena cognitiva** F1→F4: mappare ogni anello
   (Information → Candidate → Validation → Contradiction → Confidence/Evidence →
   KAE → Knowledge → Consolidation/Obsolescence → KnowledgeState → Evolution →
   AEON(t+1)) ai moduli reali e ai test che lo coprono. Verificare assenza di
   percorsi paralleli.
3. **Invarianti**: eseguire le suite dedicate INV-01..18 + cross-layer +
   write-invariant + no-silent-except.
4. **Autorità**: `build_final_authority_report` (fase516: unsafe=0, unknown=0,
   chain complete) + `RepositoryIntegrityAudit().run()` (fase518: protected
   files unmodified, feature flags OFF, no rollout/pilot/shadow, no direct
   writes) + hashes PROTECTED_FILES_BASELINE.
5. **Anti-pattern F5**: verifica statica che memoria/confidence/processi
   automatici NON siano (né possano diventare) fonte autonoma di conoscenza
   (INV-02/09/13/15/17). Questo è il rischio chiave di F5: l'audit certifica il
   confine memoria→conoscenza come prerequisito.
6. **Baseline architetturale definitiva**: consolidare in un unico documento i
   componenti autoritativi, i file protetti, le policy, la catena canonica, i
   test e gli hash — riferimento per F5.
7. Verdict + stato finale (baseline restored, nessun server, nessuna F5).

## Verifiche obbligatorie (checklist)
- [ ] git status worktree conforme (modifiche F1→F4 attese, nessun file corrotto).
- [ ] state.json sha256 `28a4dc2eadffd6f0` / manifest `11de6092fdaa89e7`.
- [ ] Catena cognitiva mappata a moduli reali + test (nessun gap, nessun parallelo).
- [ ] INV-01..18: suite dedicate PASS.
- [ ] Cross-layer invariants PASS (test_core_layers_invariants).
- [ ] write_invariant PASS.
- [ ] no_silent_except PASS (nessun `except Exception: pass` in core/*.py).
- [ ] fase516: FinalAuthorityGate VERIFIED (unsafe=0, unknown=0, chain complete).
- [ ] fase518: RepositoryIntegrityAudit integrity_pass=True,
      protected_files_modified=[].
- [ ] Hashes PROTECTED_FILES_BASELINE coincidono con i file correnti.
- [ ] Anti-pattern F5: nessun percorso memoria→conoscenza implicito (statico).
- [ ] F1→F4 suite: test_f1_contradiction, test_f2_confidence_semantics,
      test_f3_consolidation_obsolescence, test_f4_evolution_state_transition PASS.
- [ ] Suite completa: 2609 passed (o valore riportato), 0 regressioni.
- [ ] Nessun server in esecuzione; baseline restored; STOP (no F5).

## Esito atteso
**AUDIT PASS** con baseline architetturale definitiva consolidata. In assenza di
PASS: **AUDIT BLOCKED** e azioni correttive prima di F5.

## Deliverable
- `recovery/development/AUDIT/MASTER_AUDIT.md`
- `recovery/development/AUDIT/evidence/*.log`
- Nessuna modifica a codice, test, state.json, hashes.
