# AEON Core Layers

La tassonomia completa e i riferimenti al codice sono in [aeon_core_architecture.md](aeon_core_architecture.md). I layer non sono microservizi indipendenti: molti condividono runtime, store e percorsi legacy.

```text
1 Source/Input
2 Ingestion/Routing
3 Parsing/Understanding
4 Extraction
5 Knowledge Acquisition
6 Candidate Store
7 Validation
8 KAE/Authority
9 Knowledge Graph
10 Provenance
11 KnowledgeState
12 Memory
13 Reasoning/Inference
14 Metacognition
15 Contradiction/Consistency
16 Event/Experience
17 Evolution/Learning
18 Audit/Safety/Rollout
```

La regola verificata è che i layer 4 e 12 non possono da soli produrre lo stato semantico dei layer 7, 9 o 11.
