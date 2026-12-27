# M3 — 05_GAP_ANALYSIS.md

## GAP ANALYSIS (STEP 5 del ciclo M3)

> Classificazione: CRITICAL / HIGH / MEDIUM / LOW.
> Ogni gap: evidenza, impatto sulle 9 domande, decisione M3.

---

## G1 — CRITICAL: perdita multi-source alla consolidazione

| Campo | Valore |
|---|---|
| Evidenza | `_consolidate` usa `provenance=candidate.provenance[0]` (KAE:764); candidate merge con 2+ Provenance → solo la prima arriva sull'edge |
| Impatto | "DA QUALE informazione / CON QUALE evidenza" incompleto per conoscenze multi-fonte |
| Decisione M3 | **FIX**: propagare TUTTE le provenance sull'edge (`sources` completa), preservando anche il segno che sono multiple |
| Test | multi-provenance: candidate con 2 fonti → edge.sources len 2 |

## G2 — CRITICAL: `submit_statement` senza provenance

| Campo | Valore |
|---|---|
| Evidenza | `submit_statement` (KAE:423-482) non accetta provenance; usato da `/user/teach` (state.py:887) e web_ingestion.py:146 → edge con `sources=None` |
| Impatto | "CHI / DA QUALE" irrisolvibile per il percorso statement |
| Decisione M3 | **FIX**: accettare `source`/`evidence` opzionali e costruire una provenance minimale (con author=utente se disponibile) |
| Test | statement con source → candidate con provenance → edge con sources |

## G3 — CRITICAL: `DocumentProvenanceRegistry` morto

| Campo | Valore |
|---|---|
| Evidenza | `record()` mai chiamato (grep: 0 caller); 0 record in state.json; `knowledge_explanation.py:407-410` legge ma trova vuoto |
| Impatto | "DA QUALE informazione" per file/documenti mai registrata |
| Decisione M3 | **FIX**: chiamare `registry.record()` nei punti di acquisizione documentale (file_knowledge_pipeline / submit_extracted_knowledge) |
| Test | caricamento doc → registry con record; persistito in state.json |

## G4 — CRITICAL: `author` sempre vuoto

| Campo | Valore |
|---|---|
| Evidenza | `build_provenance` (knowledge_extraction.py:1344-1359) non setta author; `Provenance.author` resta `""` |
| Impatto | "CHI l'ha originata" irrisolvibile |
| Decisione M3 | **FIX**: accettare e popolare `author` (dove disponibile: user_id di `/user/teach`, extractor id, o "unknown") |
| Test | provenance con author popolato; edge sources[0].author |

## G5 — CRITICAL: lineage cognitiva disconnessa dalla conoscenza

| Campo | Valore |
|---|---|
| Evidenza | KAE mai chiama `record_learning_event`; snapshot creati solo via API; `knowledge_state` dello snapshot = foundation domains, non KG |
| Impatto | "STORIA EVOLUTIVA" non knowledge-scoped; impossibile "cosa sapevo al tempo T" |
| Decisione M3 | **FIX (wiring)**: dopo consolidamento/obsolescenza, registrare un learning event con ref al KG reale (counts + edge_ids). NON ridefinire il formato snapshot |
| Test | consolidazione → learning event presente; snapshot riflette counts KG |

## G6 — CRITICAL: `provenance_refs`/`lineage_refs` non risolvibili

| Campo | Valore |
|---|---|
| Evidenza | KAE:236-240 `str(p)` (repr Python) e :249-251 `str(x)` di dict → non JSON, non queryable |
| Impatto | "CON QUALE validazione / quale lineage" non risolvibile a ritroso |
| Decisione M3 | **FIX**: serializzare `provenance_refs` come dict JSON strutturati (source, url, author, excerpt, candidate_id), `lineage_refs` come dict (event, edge_id) |
| Test | ledger transition con provenance_refs JSON risolvibili |

## G7 — HIGH: `/knowledge/lineage` espone solo `provenance_count`

| Campo | Valore |
|---|---|
| Evidenza | knowledge.py:528-562 restituisce count, non sources/rules/evidence |
| Impatto | API non permette "DA QUALE/ CON QUALE" |
| Decisione M3 | **FIX**: estendere la risposta con `sources`, `evidence`, `rules` (read-only) |
| Test | GET /knowledge/lineage → campi sources/rules/evidence |

## G8 — HIGH: nessun reverse endpoint edge→candidate→storia

| Campo | Valore |
|---|---|
| Evidenza | rules tag `validated:<cid>` esiste ma nessuna funzione lo estrae; ledger solo `history()` lineare |
| Impatto | "STORIA EVOLUTIVA di una singola conoscenza" impossibile via API |
| Decisione M3 | **FIX**: aggiungere query read-only `edge_id → {sources, rules, candidate_id, transizioni F4 che lo citano, edge_lineage}` (nuovo endpoint o estensione di knowledge/lineage) |
| Test | per edge: candidate_id risolto, transizioni filtrate per edge_id |

## G9 — HIGH: obsolescenza non strutturata

| Campo | Valore |
|---|---|
| Evidenza | `obsolete_at`/`superseded_by` non strutturati; solo metadata.lineage timestamp |
| Impatto | "QUANDO obsoleta" parziale |
| Decisione M3 | **FIX**: su `safe_mark_edge_obsolete` e supersede, registrare `obsoleted_at` + `superseded_by` in metadata (JSON) |
| Test | edge obsoleto → metadata.obsoleted_at/superseded_by |

## G10 — HIGH: knowledge_state dello snapshot non riflette il KG

| Campo | Valore |
|---|---|
| Evidenza | `_foundation_to_knowledge_state` (cognitive_lineage.py:560-571) = solo foundation domains |
| Impatto | "cosa sapevo al tempo T" impossibile |
| Decisione M3 | **NON ridefinire il formato snapshot** (breaking). Registrare nel learning event i conteggi KG reali (fix G5). |
| Test | learning event contiene kg_counts |

## G11 — HIGH: `load_snapshot` non ripristina nulla

| Campo | Valore |
|---|---|
| Evidenza | cognitive_lineage.py:238 cambia solo active_snapshot_id |
| Impatto | snapshot non ripristinabile |
| Decisione M3 | **REGISTRATO come futuro work** (fuori scope M3: ripristino completo richiede authority di restore, che è di Persistence). Documentazione. |
| Test | nessuno nuovo (conservativo) |

## G12 — MEDIUM: edge `to_dict()` tronca provenance

| Campo | Valore |
|---|---|
| Evidenza | enhanced_knowledge_graph.py:142-151 omette sources/evidence/rules/metadata |
| Impatto | API che usano to_dict non vedono provenance |
| Decisione M3 | **FIX**: non cambiare `to_dict()` (breaking, usato da compositore). Aggiungere `to_lineage_dict()` o estendere l'endpoint con lettura diretta dei campi |
| Test | endpoint lineage mostra sources/evidence/rules |

## G13 — MEDIUM: retrieval trace in-memory

| Campo | Valore |
|---|---|
| Evidenza | cognitive_router.py:135, nessuna chiave |
| Impatto | tracce perse al restart |
| Decisione M3 | **NON IMPLEMENTATO** (futuro work; non blocca le 9 domande per conoscenza consolidata) |

## G14 — MEDIUM: node facts non ereditano provenance

| Campo | Valore |
|---|---|
| Evidenza | `_consolidate` non chiama `add_fact` con provenance del candidate |
| Impatto | facts su nodo senza provenance |
| Decisione M3 | **NON IMPLEMENTATO** (futuro work; la provenance vive sugli edge, che è il livello corretto) |

## G15 — MEDIUM: eviction 2000 stale edges

| Campo | Valore |
|---|---|
| Evidenza | enhanced_knowledge_graph.py:296-300 |
| Impatto | storia distrutta oltre cap |
| Decisione M3 | **NON IMPLEMENTATO** (scala, futuro work) |

## G16 — LOW: troncamenti

| Campo | Valore |
|---|---|
| Evidenza | premises[:5], provenance_refs[:8], excerpt[:300] |
| Impatto | basso |
| Decisione M3 | documentato; nessun cambio in M3 |

---

## Riepilogo

| Gap | Classe | Decisione M3 |
|---|---|---|
| G1 | CRITICAL | FIX (multi-provenance) |
| G2 | CRITICAL | FIX (statement provenance) |
| G3 | CRITICAL | FIX (wire registry) |
| G4 | CRITICAL | FIX (author) |
| G5 | CRITICAL | FIX (KAE→lineage wiring) |
| G6 | CRITICAL | FIX (refs JSON) |
| G7 | HIGH | FIX (API lineage espone campi) |
| G8 | HIGH | FIX (reverse endpoint) |
| G9 | HIGH | FIX (obsolescenza strutturata) |
| G10 | HIGH | PARZIALE (via G5; snapshot format invariato) |
| G11 | HIGH | documento (futuro) |
| G12 | MEDIUM | FIX (nuova vista, non to_dict) |
| G13 | MEDIUM | documento (futuro) |
| G14 | MEDIUM | documento (futuro) |
| G15 | MEDIUM | documento (futuro) |
| G16 | LOW | documento |

**Scope M3**: 9 fix (G1-G9, G12). 5 registrati come futuro work.
Nessuna nuova authority. Nessun bypass.