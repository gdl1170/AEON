# M2 — 02_SEMANTIC_MODEL.md

## MODELLO SEMANTICO CANONICO DI AEON

> STEP 3 del Master Prompt M2. Definisce la semantica dei concetti
> fondamentali VERIFICATA contro il codice reale (01_AUDIT.md).
> Il codice reale è l'autorità; ogni concetto è ancorato a una
> rappresentazione esistente o a un gap formalmente registrato.

---

## 0. Principio

> La domanda per ogni struttura è: "Che cosa rappresenta realmente?"
> La domanda per ogni scrittura è: "Chi è autorizzato a crearla?"
> La domanda per ogni conoscenza è: "Qual è la catena verificabile che
> l'ha prodotta?"

Il modello NON introduce nuove authority. Aggiunge **semantica esplicita e
verificabile** sopra le rappresentazioni esistenti, ancorandosi a
`core/cognitive/typing.py` (classificazione cognitiva additiva già presente).

---

## 1. INFORMATION

**Definizione**: materiale acquisito da una fonte, prima di qualsiasi
elaborazione cognitiva.

```
INFORMATION ≠ KNOWLEDGE
```

**Proprietà minime** (presenti nel codice reale):
- source (es. `web:IT:...`, `file:...`, `user_statement`);
- acquisition metadata (timestamp, extractor_version);
- content/data (testo, snippet, payload);
- provenance (origine, url, documento).

**Rappresentazioni reali** (nessuna classe unica — accettato come PARTIAL):
`ExtractionResult`, `ExtractedConcept/Entity/Relation`, `ScanResult`,
`EpisodicEvent`, `Observation`, `ConversationTurn`.

**Regola**: l'acquisizione non consolida automaticamente conoscenza.
L'ingresso nella catena avviene SOLO trasformando informazione in
CANDIDATE via `submit_extracted_knowledge()` / `submit_statement()`.

---

## 2. COGNITIVE OBJECT

**Definizione**: unità strutturata di informazione **elaborata**.
Non è automaticamente un candidato.

```
INFORMATION → REPRESENTATION → COGNITIVE OBJECT
```

**Stato reale**: DUPLICATED/AMBIGUOUS. Esistono 6+ rappresentazioni
(`GraphNode`, `KnowledgeObject`, `KnowledgeNode`, `KnowledgeFact`,
due `CognitiveObject` incompatibili in aeon_core/, `InternalSymbol`).

**Decisione M2**: NON si definisce una nuova classe. Il gap è registrato
formalmente (05_GAP_ANALYSIS). La semantica canonica è:
- nel backend, il **Cognitive Object operativo** è il **CANDIDATE**
  (unica unità strutturata che attraversa la pipeline);
- nel KG, il **Knowledge Object** è `GraphNode`/`GraphEdge`;
- le varianti `aeon_core.CognitiveObject` sono classificabili come
  modelli concettuali non wired nella pipeline cognitiva backend.

**Regola**: un Cognitive Object NON diventa Candidate automaticamente.
La trasformazione richiede un atto esplicito di submission (KAE o
pipeline di estrazione).

---

## 3. CANDIDATE

**Definizione**: possibile conoscenza, proposta, non consolidata.

```
CANDIDATE ≠ KNOWLEDGE
```

**Proprietà** (tutte presenti in `CandidateKnowledge`):
- identity: `id` (uuid hex12) + `fingerprint` (dedup);
- content/claim: `subject/predicate/object`;
- provenance: `provenance: List[Provenance]`;
- evidence: `evidence: List[str]`;
- confidence semantics: `confidence`, `extraction_confidence`,
  `source_reliability`, `independent_sources`;
- contradiction state: `contradictions` (F1);
- validation state: `state` (PENDING/VALIDATED/REJECTED/CONFLICTING/
  OBSOLETE) + `state_reason`;
- lifecycle: `created_at`, `updated_at`, `validated_at`, `access_count`,
  `source_hits`, `last_seen`.

**Regola**: solo il KAE (`submit_candidate`) crea candidati canonici.
La memoria può rientrare come CANDIDATE (`MEMORY → REACTIVATION →
CANDIDATE`), mai come Knowledge.

---

## 4. EVIDENCE

**Definizione**: supporto osservabile per un'affermazione.

```
EVIDENCE ≠ CANDIDATE
EVIDENCE ≠ KNOWLEDGE
EVIDENCE ≠ CONFIDENCE
```

**Distinzioni** (separate nel codice):
- **source**: chi fornisce (`SOURCE_RELIABILITY`: document 0.9, KG 0.9,
  user_statement 0.7, reasoning 0.6, llm_answer 0.5, feedback 0.6);
- **evidence**: contenuto osservabile (`EvidenceItem`, `evidence:List[str]`);
- **confidence**: valore numerico derivato (F2 `confidence_model.py`).

**Rappresentazioni reali**: `EvidenceItem`, `EvidenceNode/Edge/Graph`
(in-memory), `TruthValue.evidence`, `ShadowEvidenceRecord`.

**Gap**: evidence graph non persistito in state.json (futuro work).

---

## 5. VALIDATION

**Definizione**: processo/risultato di verifica di un candidato.

```
VALIDATION ≠ KNOWLEDGE
```

**Regole**:
- una validazione positiva **autorizza** il passaggio attraverso il KAE;
- la validazione NON scrive direttamente il KG;
- i validatori sono read-only (`ValidatorResult`, mai mutazione del
  candidato);
- il KAE (`validate_candidate`) è l'unico punto che mappa
  `ValidationResult` → stato candidato e, su validated, consolida nel KG.

**Stato reale**: `ValidationResult/Context` (9 validatori), pipeline
`run()` (conflicting > rejected > pending). `validation_history` del
candidato è in-memory (gap: non persistito).

---

## 6. KNOWLEDGE

**Definizione**: risultato consolidato della catena canonica.

```
CANDIDATE → VALIDATION → KAE → KNOWLEDGE (KG)
```

**Regole**:
- conoscenza consolidata = `GraphNode`/`GraphEdge` nel KG con
  `provenance`, `rules=[validated:id]`;
- la conoscenza è distinta da: raw information, candidate, memory,
  confidence, embedding, document, record;
- il KG NON è source of truth per l'intero stato cognitivo (I-07).

**Stato reale**: CANONICAL. `mark_verified` non ha callers di produzione
(il consolidamento avviene via `_consolidate` con `kind="fact"`).

---

## 7. KNOWLEDGE STATE

**Definizione**: stato verificato/consolidato della conoscenza, derivato
in sola lettura.

**Regola**: `KnowledgeStateBuilder` è un adapter read-only; NON diventa
una nuova authority. `consolidation_write_allowed()` restituisce un
booleano consultivo, non scrive.

**Stato reale**: PARTIAL — `KnowledgeState` (`knowledge_state.py:42`)
usato dall'endpoint `/knowledge/evolution/state` (F4) e da
`fase515`, `self_knowledge`, `memory_maturation`.

**Gap**: KnowledgeState non è persistito (by design: è derivato).
La semantica "stato verificato della conoscenza" è coperta; la
distinzione da Memory e CognitiveState va esplicitata (vedi §9).

---

## 8. MEMORY

**Definizione**: stato mnestico evolutivo. SEPARATA dalla conoscenza.

```
MEMORY ≠ KNOWLEDGE
MEMORY MATURATION ≠ KNOWLEDGE CONSOLIDATION
MEMORY REACTIVATION → CANDIDATE   (mai → KNOWLEDGE)
```

**Capacità** (F5): conservare, rinforzare, decadere, riattivare.

**Divieti** (F5): consolidare direttamente, scrivere nel KG, impostare
`verified`, creare KnowledgeState.

**Stato reale**: CANONICAL. Tre livelli (dinamica / stato cognitivo /
secondaria), lifecycle a 4 stati + stati osservazionali F5.

---

## 9. COGNITIVE STATE

**Definizione**: lo stato cognitivo complessivo dell'entità — distinto da:

```
memory state ≠ knowledge state ≠ cognitive state ≠ evolution state
```

**Regola**: NON usare un unico oggetto "state" se semanticamente
rappresenta concetti differenti.

**Stato reale**: PARTIAL/AMBIGUOUS. Rappresentazioni multiple:
`CognitiveKnowledgeState` (models/state.py), `KnowledgeLevel` +
`ConfidenceVector` (`cognitive_state_model.py`), `SystemState`
(models/state.py), `cognitive_engine.state`.

**Decisione M2**: formalizzare semanticamente la distinzione senza
nuove classi:
- `SystemState` (state.json `system_state`) = stato operativo/sistemico
  (metriche runtime: budget, autonomia, confidence media, ecc.);
- `CognitiveKnowledgeState` = livello di conoscenza (KnowledgeLevel);
- `ConfidenceVector` = vettore di confidence F2.

---

## 10. EVOLUTION STATE

**Definizione**: rappresenta `AEON(t) → AEON(t+1)`.

```
transition + lineage + history + delta + provenance (dove applicabile)
```

**Regole**:
- `StateTransitionLedger` (F4) è il ledger append-only;
- `cognitive_version` = SHA256 deterministico del contenuto cognitivo;
- `state_version` = contatore monotono persistente;
- evolution state ≠ knowledge state.

**Stato reale**: CANONICAL (F4). **Gap**: la persistenza del ledger è
condizionata al full-save (nessun `mark_dirty("evolution_history")`
esplicito); nel baseline v10 la chiave è assente.

---

## 11. PROVENANCE

**Definizione**: catena di origine di una conoscenza.

```
SOURCE → INFORMATION → COGNITIVE OBJECT → CANDIDATE → VALIDATION
→ KAE → KNOWLEDGE → KG → EVOLUTION
```

**Regola (I-08)**: la provenance deve sopravvivere alla conoscenza.
L'obsolescenza marca `obsolete`, non cancella provenance.

**Stato reale**: CANONICAL (`DocumentProvenance`, `provenance` su
candidate e edge KG, `Provenance` su KnowledgeFact).

---

## 12. LINEAGE

**Definizione**: cronologia evolutiva dell'entità e delle sue
rappresentazioni.

**Regola (I-09)**: il lineage deve sopravvivere al restart.

**Stato reale**: CANONICAL (`cognitive_lineage` in state.json).

---

## 13. SINOSSI SEMANTICA

| Concetto | Status | Rappresentazione canonica | Autorizzato a scrivere KG? |
|---|---|---|---|
| INFORMATION | PARTIAL | ExtractionResult / EpisodicEvent / ScanResult | NO |
| COGNITIVE OBJECT | DUPLICATED | (candidate operativo; GraphNode nel KG) | NO |
| CANDIDATE | CANONICAL | `CandidateKnowledge` | NO |
| EVIDENCE | PARTIAL | `EvidenceItem` / `evidence:List[str]` | NO |
| VALIDATION | CANONICAL | `ValidationResult` | NO (autorizza via KAE) |
| KNOWLEDGE | CANONICAL | `GraphNode`/`GraphEdge` (KG) | via KAE SOLO |
| KNOWLEDGE STATE | PARTIAL | `KnowledgeState` (read-only) | NO |
| MEMORY | CANONICAL | `EvolutionaryMemory`/CMC | NO |
| COGNITIVE STATE | PARTIAL | `SystemState`/`KnowledgeLevel`/`ConfidenceVector` | NO |
| EVOLUTION STATE | CANONICAL | `StateTransitionLedger` | NO |
| PROVENANCE | CANONICAL | `DocumentProvenance`/`Provenance` | — |
| LINEAGE | CANONICAL | `cognitive_lineage` | — |

Tutte le scritture KG transitano esclusivamente per
`Candidate → Validation → KAE → Knowledge Graph` (INV-11).
