"""M8 — Artifact isolation gate.

La suite non deve poter modificare gli artifact runtime persistenti reali del
repository (principio AD-10 esteso da M8). Verifica i redirect installati da
``tests/conftest.py``:

- TD-011  USERS_FILE            → tempdir (users.json)
- M8-N1   FileParser.upload_dir → tempdir (uploads)
- M8-N2   KnowledgeGapStore     → tempdir (knowledge_gaps.json)
- M8-N3   MetricsCollector      → tempdir (telemetry_cache.json)

Ogni test mutante dimostra: REAL PATH SHA BEFORE == REAL PATH SHA AFTER mentre
l'artifact temporaneo viene mutato.
"""

import hashlib
import json
import os
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

import core.auth as auth
import core.error_handling as err
import core.file_parser as file_parser_mod
import core.knowledge_gap_store as kgs
from main import app

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_USERS = os.path.join(_BACKEND_ROOT, "data", "users.json")
REAL_UPLOADS = os.path.join(_BACKEND_ROOT, "uploads")
REAL_GAPS = os.path.join(_BACKEND_ROOT, "data", "knowledge_gaps.json")
REAL_TELEMETRY = os.path.join(_BACKEND_ROOT, "data", "telemetry_cache.json")
STATE = os.path.join(_BACKEND_ROOT, "state.json")
MANIFEST = os.path.join(_BACKEND_ROOT, "state.json.manifest")
REGISTRY = os.path.join(os.path.dirname(_BACKEND_ROOT), ".audit_p0_hashes.json")

# Re-certified after S6-S10 (state shift + versioned surfaces): baseline was
# 28a4dc2e… (m5 era); canonical on-disk state.json is now b1231d7c… .
# state.json.manifest unchanged (11de6092…).
# 2026-09-08 (3rd re-cert, REGENERATION): the batch-drifted state (ec744b97…,
# g39 isolation gap) proved load-incompatible (KG restore failed) and was
# replaced with a freshly REGENERATED canonical from an isolated cold boot
# (probes + force persist; loads clean, health/ask 200). Prior drifted bytes
# preserved as state.json.broken_drift_20260908_*.bak for audit.
# 2026-09-08 (4th re-cert, ambient drift e7867b9f…): the runtime continuity
# clusters (acv/self-correction tests run in-process vs the shared _sm
# singleton) grew the canonical again — audited benign: full restore OK
# (AEONState.restore True), 76 keys, KG 0, garbage-free (121 UR corpus ledger
# hits, no "is_a" probe residue), diffs confined to runtime modules
# (cognitive_bootstrap/observatory/_meta/reasoning_engine). Re-certified.
# 2026-09-11 (5th re-cert, final canonical certification 000eceb7…): live
# uvicorn PID 107 stopped (SIGTERM drain autosaves ~6.5min, forced SIGKILL
# 01:33:02); real process death pgrep-verified; port 8000 free; no other AEON/
# Python writer (remaining processes are node frontend + unrelated ailab).
# Frozen blob stable over 90s (state.json/self_correction.json/strategy/
# reasoning_policy) and over 60s for the full 12-artifact canonical set.
# Restore-verified in isolated copy: health alive/KG healthy, /ask
# "cos'è il python?" -> domain_knowledge conf 0.411, KG 329 nodes/233 edges,
# "_Conoscenza su python ... in relazione con Ultimate Raspberry".
# state.json.manifest.json journal (01:32:35 drain write) content_hash covers
# the frozen state. Manifest sha matches: state.json.manifest unchanged.
# Subprocess gate: purely environmental (PYTHONPATH must carry repo root for
# aeon_core); passes with PYTHONPATH=/Users/g_dl/AEON:backend.
# 2026-09-11 (6th re-cert, governed closure 903781e5…): live uvicorn PID 39975
# stopped (SIGTERM -> ~240s drain -> SIGKILL, pgrep-verified death); port 8000
# free; no other uvicorn. Frozen blob 903781e5ea6adaff… (18.5MB, 22:52 drain
# autosave) stable over 90s; validated=201 candidates (post hotfix migration),
# KG 309 nodes/215 edges. Note: state.json.manifest (the tracked journal) is
# UNCHANGED at 11de6092…; the drain autosave rewrote only state.json plus the
# secondary state.json.manifest.json journal file.
# 2026-09-15 (7th re-cert, post bypass-cleanup + stabilizzazione relation_validator):
# live uvicorn PID 41005 stopped (SIGTERM -> drain -> SIGKILL, pgrep-verified
# death before freezing); port 8000 free. Frozen blob 3fca7586… (25.1MB)
# stable over 95s. LEGITIMATE canonical change: cleanup A removed the 38
# Alfabit bypass-noise nodes (271 nodes / 203 edges post-cleanup; the old
# CERTIFIED_STATE 903781e5… still contained 309 nodes / 215 edges incl. the
# bypass nodes), then approved runtime smoke-tests grew the canonical again
# (282 nodes / 204 edges, incl. the 26 still-present file_import_pipeline
# nodes which STEP 3/PARTE 4 removes next). Manifest journal unchanged
# (state.json.manifest 11de6092…); only the secondary .manifest.json journal
# was rewritten by the drain. Restore-verified in isolated copy: restore True,
# KG 282 nodes / 204 edges, no garbage.
# 8th re-cert (STEP 3 / PARTE 4): 25 file_import_pipeline nodes + 10 FIP edges
# removed (Alfabit batch 1789036632 + Flask/applicazioni web smoke 09-15),
# Python node preserved, b2729196 kept; manifest unchanged.
# 10th re-cert (2026-09-16): canonical froze at 891353a5… after the 00:18 run.sh
# stack restart re-drove drift (bc054232 superseded). Restore-verified isolated:
# health 200, "cos'è il python?" -> domain_knowledge conf 0.411, ext_sources 1.
# 11th re-cert (2026-09-16, b): probe-induced benign drift (role-gate FASE 1
# diagnostic); _meta-only delta, restore-verified. f7041498 supersedes 891353a5.
# 13th re-cert (2026-09-18): canonical drifted again by always-on dev uvicorn
# (periodic_save_loop ~30s); stack stopped (SIGTERM run.sh, real death via
# ps/pgrep), frozen 868d7f57… (35,229,768 B) stable 6 samples. Restore-verified
# isolated: health 200, "cos'è il python?" -> domain_knowledge conf 0.411,
# processing_path knowledge_graph, external_sources 1. Strategy_comparisons
# byte-identical. 868d7f57 supersedes f7041498.
# 14th re-cert (2026-09-19): bugfix cleanup over pre-existing drift from
# 868d7f57. Shared-window description bug (knowledge_summarizer._enrich_concepts
# -> fixed _local_sentence): removed 10 polluted episodic events + 2 fabricated
# QA consolidated items (exp_1789302284/85); KG 257 nodes kept, legit PDF
# passage item kept. Pre-cleanup blob preserved as
# state.json.prebugfix_1789762345_8550342fb6671094.bak. Restore-verified
# isolated cold-boot: health 200, "cos'è il python?" -> domain_knowledge
# conf 0.411, external_sources 1, no garbage. 634dc7d4 supersedes 868d7f57.
# 15th (2026-09-19_b): drift from always-on uvicorn without maintenance gate;
# SIGTERM + pgrep-death check; frozen blob 5a123328 (37,336,248 B, manifest
# invariato 11de6092) restore-verified isolato + stabile 8/8 sotto traffico
# reale + pytest. 5a123328 supersedes 634dc7d4 (commit 7ca05a6d CogBootstrap
# W1+W2 wiring).
# 16th (2026-09-21): drift from always-on uvicorn (manuale da Terminal 05:45,
# senza AEON_MAINTENANCE_MODE) che ha ri-stampato _meta live e fatto crescere
# il blob 33.7MB->41.2MB. SIGTERM + pgrep-death check (morte reale, porte
# 8000/3000 libere); blob frozen a87e9168 stabile su 3 campioni. Restore-
# verified isolato (probe _TMP, restore esplicito + TestClient lifespan):
# health 200, "cos'è il python?" -> domain_knowledge conf 0.421,
# external_sources 1, processing_path knowledge_graph, KG 257 nodes
# (python presente), manifest invariato 11de6092. 16th re-cert marker
# _recert_2026-09-21 in .audit_p0_hashes.json. a87e9168 supersedes 5a123328.
# ── 17ª RI-CERT (2026-09-22, R12) ───────────────────────────────────────────
# Baseline storica conservata: a87e9168 (16ª) resta la riferenza documentata
# sopra; NON è stata cancellata. Il canonical corrente è
# 88a0bf8a6ff52f9ee635a6b553f4a6f251fd4dfe8526d2709ab7b80f1ec3a0ef
# (40.390.529 B). Stack REAL-DEAD (pgrep uvicorn/run.sh vuoto, porte 8000/3000
# libere); freeze stabile su 3 campioni (t=30/60/90). Restore-verificato in
# copia isolata (_TMP, SAVE_PATH re-pointed sulla copia, canonical intatto
# SHA-identico prima/dopo): RESTORE_OK True, KG 257 nodi / 194 edge, nodo
# Python presente, /health 200, maintenance_mode True. R12 post-restore probe
# sul KG restaurato: "cos'è il Python?" -> status VERIFIED, answer_mode
# direct, conf 0.7098 HIGH_CONFIDENCE, 1 claim (claim:fe887f41) con
# provenance KG; "Python supporta la programmazione orientata agli oggetti?"
# -> VERIFIED, conf 0.7678, 3 claim content-addressed (claim:node:4e6e4c53:0,
# claim:node:0c57fc11:0, claim:node:de20a56a:0). Gate D determinism
# cross-subprocess VERIFIED: sha256(to_dict() completo, claim_id incluso)
# = 3192f5ef0dce… identico su 6 subprocess con 5 PYTHONHASHSEED distinti
# (0/1/42/0/7/123). Marker: _recert_2026-09-21_r12 in .audit_p0_hashes.json.
# 88a0bf8a supersedes a87e9168.
# ── 18ª RI-CERT (2026-09-25, R1–R10 finalization) ───────────────────────────
# Causa del drift: stack always-on avviato da run.sh (PID 24202 -> uvicorn
# 24209, ~27 min di uptime) SENZA AEON_MAINTENANCE_MODE; /health riportava
# maintenance_mode=false, active_for=0.0. periodic_save_loop ha quindi
# continuato a sostituire _meta.written_at: 88a0bf8a -> e6b011bd -> ed8848d7
# -> e1b3e9f6 (crescita 40.390.529 -> 40.728.995 B, +338.466 B di ledger
# runtime). Questa deriva ambientale e' anche la causa del P1 isolation guard
# che faceva fallire test_fase518_release_candidate::test_run_integrity_pass_real_repo
# (guard "canonical persistence was written during the suite").
# Stack fermato con SIGTERM a run.sh: morte REALE verificata via pgrep
# (nessun uvicorn/run.sh/next, porta 8000 libera). Il drain ha concluso con
# un'ultima scrittura alle 14:24:49; freeze stabile su 3 campioni (t=30/60/90,
# hash e mtime identici).
# Blob congelato e1b3e9f6cff3f26be776336148350e1b2569e53fede501e3f6f264ef37997a63
# (40.728.995 B). Manifest INVARIATO 11de6092 (journal tracciato non toccato).
# Restore-verificato in copia isolata (/tmp/r18_restore, SAVE_PATH e _ASSET_DIR
# re-pointati, canonical SHA-identico prima/dopo — CANONICAL_INTACT True):
# RESTORE_OK True, KG 257 nodi / 194 edge (identici alla 17ª: nessuna
# perdita semantica nel drift), /health 200, maintenance_mode True,
# "cos'e' il python?" -> 200 domain_knowledge conf 0.421, external_sources 1,
# processing_path knowledge_graph, answer_intelligence conf 0.7098 (R12
# riprende a leggere il KG restaurato). Baseline storiche conservate:
# 88a0bf8a (17ª) e a87e9168 (16ª) restano referenziate sopra e nel registro.
# Marker: _recert_2026-09-25_r1r10 in .audit_p0_hashes.json.
# e1b3e9f6 supersedes 88a0bf8a.
#
# ── CORREZIONE 18ª: freeze post-drain (2026-09-25) ──────────────────────────
# e1b3e9f6 era stato congelato mentre il processo uvicorn era ANCORA VIVO ma
# gia' draining: il SIGTERM a run.sh aveva chiuso il listener ma il drain
# persist(force=True) scriveva ancora il blob accumulato in memoria. Il freeze
# quindi precedeva l'ultima scrittura. Quando la morte REALE e' stata verificata
# (pgrep vuoto, porte 8000/3000 libere) il canonical era gia' 336d702f.
# 336d702f e' il blob VERO post-drain e diventa il certificato: non e' una
# deriva silenziosa ma il completamento della procedura (prima: freeze
# pre-drain errato; ora: stack morto + freeze stabile + restore verificato).
# Delta osservato: 40.728.995 -> 41.357.617 B (+628.622 B di ledger runtime
# continuity/evolution gia' in memoria, mai persistiti in maintenance mode).
# NESSUNA perdita semantica: KG 257 nodi / 194 edge invariati, 76 chiavi
# top-level invariate, manifest 11de6092 invariato.
# Restore-verificato sul blob 336d702f in copia isolata (/tmp/r18_restore,
# SAVE_PATH e _ASSET_DIR re-pointati, canonical SHA-identico prima/dopo):
# RESTORE_OK True, KG 257/194, nodo Python presente, /health 200,
# maintenance_mode True, "cos'e' il python?" -> 200 domain_knowledge conf 0.441,
# external_sources 1, processing_path knowledge_graph.
# Il 401 intermedio del probe e' il gate FASE-1 auth dev-parity che agisce
# correttamente (senza AEON_ALLOW_DEV_BYPASS il loopback non ottiene la parity);
# con il flag di dev il probe ottiene 200. Nessun cambio di sicurezza.
# Storico conservato: e1b3e9f6 resta referenziato come freeze pre-drain
# soperseduto, insieme a 88a0bf8a (17ª) e a87e9168 (16ª).
#
# 18ª-bis (2026-09-25, g39): 336d702fe9d0c7a8 resta il freeze certificato 18ª.
# Il riavvio dello stack per caricare il fix g39 (ACOS.write_state attraverso il
# gate di maintenance) ha prodotto un SIGTERM -> drain -> force=True flush, cioe'
# il path di shutdown governato e NON una scrittura arbitraria. Audit del blob
# ffbce5f9ab36068f (18a ricert 2026-09-26): il blob 700c21cc18b05d11 era stato
# riscritto dal dev uvicorn avviato senza AEON_MAINTENANCE_MODE. Causa radice:
# due stack AEON concorrenti, di cui quello sulla :8000 non era gated.
# Tutti fermati, blob congelato stabile 4/4, restore verificato in isolamento
# (POST /ask -> domain_knowledge conf 0.421, KG 257/194, Python presente).
# Storico in _p0_state_superseded_2026-09-26_sidecar_epic.
# top-level, _meta con il solo written_at, restore verificato (POST /ask
# "cos'e' il Python?" -> domain_knowledge conf 0.411, external_sources 1).
# 31a ricert 2026-12-17 (F-09 D3, GO esplicito utente "go"): stack fermato e
# drenato, blob congelato stabile 3/3 (63072139 B), pre-image + MANIFEST in
# ~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131, manifest 11de6092
# invariato; pin di contenuto ri-misurati sul nuovo blob. 99b2f6a9 kept as
# history in _p0_state_superseded_2026-12-17_f09_recert.
# 30a ricert 2026-11-07 (historical source recovery, GO esplicito utente):
# Alfabit + 13 core/*.py re-processed through SourceContinuum (KAE) on an
# isolated copy of 1105ec3d; restore verified isolated. 1105ec3d kept as
# history in _p0_state_superseded_2026-11-07_source_recovery.
# 32a ricert 2026-12-19 (owner GO "fix all problem"): the external live
# ./run.sh --persist stacks (PID 60938, then restarts PID 2411 and PID 2706)
# had rewritten the canonical after the 31a re-cert; each was stopped and
# drained, then the stack was relaunched READ-ONLY (run.sh PID 2852, uvicorn
# 2859; canonical_write_capability=false) so the blob stays byte-stable while
# the service serves. Final blob frozen stable 3/3 over 62s (63,100,546 B);
# pre-image + MANIFEST in ~/AEON_quarantine/state_e46a674c_recert_20261219_074848,
# manifest 11de6092 unchanged; content pins re-measured identical (KG 730/466).
# Void intermediates listed in _recert_2026-12-19_recert; 6d73bc9c kept as
# history in _p0_state_superseded_2026-12-19_recert.
CERTIFIED_STATE = "e46a674cbafa41fc1e8c6953d0f844f5a8166beea9876122e7419470847150a5"
# 29a ricert 2026-10-28 (FASE G / O3 requeue + O6 retire, GO esplicito utente).
# SUPERSEDE 7bb55c35 (27a, 2026-10-27, O1-declare): working copy O3+O6 scambiata
# atomicamente sul canonical (os.replace) a stack REAL-DEAD (pgrep 0, porte
# 8000/3000 libere). Contenuto: gli 11 candidati conflicting stale (verdetto
# pre-R6/R7, tutti compatible sotto assess_pair, O1-stamped) ri-accodati state=
# pending con stamp del record originale (O3); i 2 archi orfani (regole
# 3bbe66c13f07 / d7e39afe5ee8, referenziano candidati non piu' validated) marcati
# e["obsolete"]=True + metadata retired (O6). Partizione candidati ora
# {validated 203, pending 17, rejected 31, conflicting 0} = 251; archi
# persistiti 194 (192 visibili al live-census: la property edges filtra le 2
# obsolete). Blob: 1105ec3d… (6.405.687 B, mtime 1793143869), stabile.
# Pre-image 7bb55c35 congelata in
# ~/AEON_quarantine/fase_g_o3_preimage_20261028_001527/ (MANIFEST.sha256,
# rollback = os.replace del pre-image, primitiva provata byte-identica).
# Manifest probe ri-eseguito sul live post-swap: MANIFEST_SHA256
# 8dd29a07cf775ce1ad1f6f015c38b3085f7f97ed650397aa5951c2c42bbf5ee4
# (bae80ee6 / 7e2030ba / 401061ee superati additivamente). Storico in
# _p0_state_superseded_2026-10-28_o3_o6.
# O7 BLOCKED per cleanup plan (gap D5 aperto: concept_learning_engine scrive
# fuori da submit_extracted_knowledge) — dichiarato, mai tentato.
# 27a ricert 2026-10-27 (FASE G / O1-declare). SUPERSEDE b32c9a2d (26a, 2026-10-06):
# il live driftato b32c9a2d -> 935ae940 (restore filter: KG 257/195 -> 255/194,
# generated 153 -> 152, rumore QCL AEON_JWT_SECRET/AEON_ENV scartato) e poi
# l'O1-declare stamp ha mutato SOLO i metadata dei 152 archi generati
# (metadata.evidence_class=generated, classifier_rule=template:…), mai rules,
# edge-set o nodi. Blob stampato: 7bb55c35 (6.402.480 B, mtime 1793141709),
# stabile su campioni a stack fermo. Pre-image 935ae940 congelata in
# ~/AEON_quarantine/fase_g_preimage_20261027_233548/ (444+MANIFEST, rollback
# provato). Boot-restore probe sulla copia stampata PASSED (STAMPED_GENERATED
# 152, /health 200); manifest probe ri-eseguito sul live:
# MANIFEST_SHA256 7e2030bae4bb5c6d4a715b0d28770cdb3a79480c509b7efbbd3aa895c15b54ec
# (source_sha256 b32c9a2d -> 935ae940 registrati nel probe; digest storici
# 401061ee / bae80ee6 / d4117085 superati additivamente). Storico in
# _p0_state_superseded_2026-10-27_o1_stamp.
# 26a ricert 2026-10-06 (Domain F). SUPERSEDE 527ea309... (22a, 2026-09-28):
# dal freeze della RUNTIME LAUNCH GOVERNANCE (2026-09-30) il canonical live e'
# b32c9a2d (6.469.977 B, mtime 1780804770), in drift mai ricertificato rispetto
# all'authority 527ea309. Stack run.sh 35712 -> uvicorn 35718 fermato (SIGTERM,
# morte REALE: pgrep 0, porte 8000/3000 libere); blob stabile 3/3 campioni a
# stack fermo; copia in ~/AEON_quarantine/state_b32c9a2d_20261006_recertF/.
# Restore isolato (probe_recertF_restore.py: SAVE_PATH re-puntato sulla copia
# PRIMA dell'import di main, AEON_ALLOW_DEV_BYPASS=1): /health 200
# maintenance_mode true policy read_only; POST /ask "cos'e' il Python?" -> 200
# conf 0.411 processing_path knowledge_graph external_sources 1; KG 257/195,
# Python presente; GATE1 canonical byte-identico prima/dopo.
# Storico in _p0_state_superseded_2026-10-06_recertF.
# 22a ricert 2026-09-28 (task P0 "COSA HO APPRESO -> abstention nonostante KG
# valido", verdetto READ PATH ERRATO). Certifica 527ea309..., il blob ottenuto
# dopo il fermo dello stack avviato alle 20:58:41 (run.sh 20103 -> uvicorn 20110)
# e del successivo stack 22243/22250 che lo aveva ri-scritto alle 05:01:09.
# Stack REAL-DEAD e canonical stabile 3/3 campioni identici (mtime 05:01:46,
# 6.445.815 B). Il blob intermedio 70df2b6e (00:09:11) e' un freeze sorpassato
# dal riavvio utente: conservato in quarantine, NON certificato.
# Copia in ~/AEON_quarantine/state_527ea309_20260928_050146/ (444 + MANIFEST).
# Restore isolato (probe_gate1.py: SAVE_PATH re-puntato sulla COPIA PRIMA
# dell'import di main, _ASSET_DIR ricalcolato in pari — segue solo explicitamente,
# mai desincronizzare —, stesso interprete runtime backend/.venv/bin/python3,
# AEON_ALLOW_DEV_BYPASS=1 per /ask):
#   /health 200 maintenance_mode true; POST /ask "cos'e' il Python?" -> 200
#   domain_knowledge conf 0.421, processing_path knowledge_graph, ext_sources 1,
#   KG 257/195, nodo Python presente.
#   what-i-learned: candidati_validati 203 / candidati_totali 251 / relazioni 195 /
#   acquisizioni 257 == node_count (popolazione KG, NON asse epistemico) / quality 0.37.
#   state_axes: signal 245, candidate 251, validated 203, acquired 9, consolidated 3:
#   gli assi KG partizionano esattamente la popolazione (245+9+3=257); labels
#   (245/237/203/9/3) subset of counts confermato su tutti gli assi.
#   GATE1: hash canonical live identico prima/dopo (byte-for-byte).
# Incapsula il sintomo P0: /ask "cosa hai appreso?" -> self_reflection conf 0.2,
# abstention nonostante state_axes reali (early-return su EvolutionaryMemory
# strutturalmente vuota). d8186f68 (21a) conservato come
# _p0_state_superseded_2026-09-28_22nd in .audit_p0_hashes.json.
# Lineage manifest (le voci storiche sono anche in AGENTS.md + .audit_p0_hashes.json):
#   b12262bf (19a, 2026-09-27) -> f24a5b66 (20a, IRRECOVERABLE: blob riscritto lo
#   stesso giorno, 2 cause non separabili) -> d8186f68 (21a, certificato dopo il
#   drain del SIGTERM, quarantena state_d8186f68_20260927_1306) -> 527ea309 (22a).
CERTIFIED_MANIFEST = "11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206"


def _sha(path: str):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _uploads_listing():
    if not os.path.isdir(REAL_UPLOADS):
        return None
    return sorted(os.listdir(REAL_UPLOADS))


# ── F — baseline immutability ─────────────────────────────────────────────

@pytest.mark.live_canonical
def test_f_baseline_immutable():
    assert _sha(STATE) == CERTIFIED_STATE
    assert _sha(MANIFEST) == CERTIFIED_MANIFEST


def test_f_certification_registry_is_consistent():
    """F-09 steady-state check: manifest + audit registry agree.

    The live state.json hash is verified only by the opt-in live_canonical
    test above (``AEON_VERIFY_LIVE_CANONICAL=1`` with the stack stopped).
    """
    with open(REGISTRY, encoding="utf-8") as fh:
        registry = json.load(fh)
    assert _sha(MANIFEST) == CERTIFIED_MANIFEST
    assert registry["_p0_state"] == CERTIFIED_STATE
    assert registry["backend/state.json"] == CERTIFIED_STATE


# ── A — TD-011 USERS_FILE isolation ───────────────────────────────────────

def test_a_users_file_isolated_from_repo_path():
    assert "data/users.json" not in auth.USERS_FILE
    temp_users = auth.USERS_FILE
    before_real = _sha(REAL_USERS)

    client = TestClient(app)
    username = f"m8iso_{int(time.time() * 1000)}"
    r = client.post("/api/v1/auth/register",
                    json={"username": username, "password": "IsoPass1!"})
    assert r.status_code == 200

    assert os.path.exists(temp_users)
    with open(temp_users, encoding="utf-8") as f:
        assert username in json.load(f)
    assert _sha(REAL_USERS) == before_real


# ── B — M8-N1 upload_dir isolation ────────────────────────────────────────

def test_b_upload_dir_isolated_from_repo_uploads():
    from api.routes.web_files import file_parser

    assert file_parser.upload_dir != os.path.join(_BACKEND_ROOT, "uploads")
    before_real = _uploads_listing()

    client = TestClient(app)
    r = client.post("/api/v1/files/upload",
                    files={"file": ("m8iso.txt", b"m8-isolation")})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"

    file_id = body["file_id"]
    saved = os.path.join(file_parser.upload_dir, f"{file_id}.txt")
    assert os.path.exists(saved)

    assert _uploads_listing() == before_real


# ── C — M8-N2 knowledge_gaps.json isolation ───────────────────────────────

def test_c_knowledge_gaps_isolated_from_repo_path():
    # The contract is "the store never writes into the repo's backend/data".
    # Assert it on the path the store ACTUALLY resolved: kgs.DEFAULT_DATA_DIR is
    # an import-time legacy snapshot, kept only for readers of the name, so it
    # is no longer the destination the store writes to.
    assert kgs.DEFAULT_DATA_DIR != os.path.join(_BACKEND_ROOT, "data")
    before_real = _sha(REAL_GAPS)

    store = kgs.KnowledgeGapStore()
    topic = f"m8 isolated topic {int(time.time() * 1000)}"
    assert store.register(topic) is not None

    resolved = os.path.abspath(store._file)
    assert not resolved.startswith(os.path.join(_BACKEND_ROOT, "data")), resolved
    assert os.path.exists(resolved)
    with open(resolved, encoding="utf-8") as f:
        assert any(topic in str(g) for g in json.load(f))
    assert _sha(REAL_GAPS) == before_real


# ── D — M8-N3 telemetry_cache.json isolation ──────────────────────────────

def test_d_telemetry_isolated_from_repo_path():
    assert str(err.MetricsCollector._PERSIST_PATH) != os.path.join(
        _BACKEND_ROOT, "data", "telemetry_cache.json")
    before_real = _sha(REAL_TELEMETRY)

    mc = err.MetricsCollector()
    mc.record_request("/m8/iso", "GET", 200, 1.0)
    mc.record_error("m8", "iso")
    mc._maybe_persist(time.time() + 100)

    temp_telemetry = str(err.MetricsCollector._PERSIST_PATH)
    assert os.path.exists(temp_telemetry)
    assert _sha(REAL_TELEMETRY) == before_real


# ── E — Subprocess isolation gate ─────────────────────────────────────────

_SUBPROCESS_SCRIPT = r"""
import os, sys, json
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
tmp = iso.isolate()

from fastapi.testclient import TestClient
import main
c = TestClient(main.app)
r = c.post("/api/v1/auth/register",
           json={"username": "m8gate", "password": "GatePass1!"})
assert r.status_code == 200, r.text[:500]
u = c.post("/api/v1/files/upload", files={"file": ("g.txt", b"g")})
assert u.status_code == 200, u.text[:500]
# persiste esplicitamente lo stato sull'isolated SAVE_PATH (come M7 probe)
from core.state_manager import get_state
gs = get_state()
gs.mark_module_dirty("*")
gs.persist(force=True)
gs.flush(timeout=30)
uploads_dir = os.path.join(tmp, "uploads")
print(json.dumps({
    "tmp": tmp,
    "state": os.path.exists(os.path.join(tmp, "state.json")),
    "users": os.path.exists(os.path.join(tmp, "users.json")),
    "uploads": os.path.isdir(uploads_dir),
    "uploads_files": len(os.listdir(uploads_dir)) if os.path.isdir(uploads_dir) else 0,
}))
"""


@pytest.mark.live_canonical
def test_e_subprocess_isolation_gate():
    before_state = _sha(STATE)
    before_users = _sha(REAL_USERS)
    before_uploads = _uploads_listing()

    proc = subprocess.run([sys.executable, "-c", _SUBPROCESS_SCRIPT],
                          capture_output=True, text=True,
                          cwd=_BACKEND_ROOT, timeout=300)
    assert proc.returncode == 0, proc.stderr[-3000:]
    out = proc.stdout[proc.stdout.rfind("{"):]
    data = json.loads(out)
    assert data["state"] is True
    assert data["users"] is True
    assert data["uploads"] is True
    assert data["uploads_files"] >= 1

    assert _sha(STATE) == before_state
    assert _sha(REAL_USERS) == before_users
    assert _uploads_listing() == before_uploads


# ── Redirect verification (conftest installato) ───────────────────────────

def test_conftest_redirects_installed():
    assert "aeon_test_state_" in auth.USERS_FILE
    assert "aeon_test_state_" in str(err.MetricsCollector._PERSIST_PATH)
    assert os.path.isabs(kgs.DEFAULT_DATA_DIR) and "aeon_test_state_" in kgs.DEFAULT_DATA_DIR
    fresh = file_parser_mod.FileParser()
    assert fresh.upload_dir != os.path.join(_BACKEND_ROOT, "uploads")
    assert "aeon_test_state_" in fresh.upload_dir
