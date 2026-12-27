# API_CONTRACT_MATRIX — Frontend ↔ Backend

**Data:** 2026-08-16  **Metodo:** extract frontend (api/fetch/EventSource/WS) → match backend OpenAPI (`/openapi.json`, esclude legacy shadowed).

- Frontend calls reali analizzate: **211** (127 GET, 78 POST, 3 DELETE, 3 SSE).
- Backend OpenAPI: **672** path (418 GET, 264 POST, 7 DELETE).
- **MATCH: 211/211 (100%)** — 0 MISS.
- `OK*` = path dinamico frontend che risolve a route concrete: `fabric/module/{mid}/{pause|resume|restart}`; `evolution/controller/{simulate|evaluate|apply|revert}`.

| # | METODO | PATH FRONTEND | CALLER FRONTEND | ESITO |
|---|--------|---------------|-----------------|-------|
| 1 | GET | `/api/v1/auth/me` | stores/authStore.ts:99 | OK |
| 2 | GET | `/api/v1/aeon/cognitive_state` | components/CognitiveStateDashboard.tsx:79 | OK |
| 3 | GET | `/api/v1/aeon/evolution` | components/CognitiveStateDashboard.tsx:80 | OK |
| 4 | GET | `/api/v1/evolution/cei` | components/EvolutionHeaderIndicator.tsx:43 | OK |
| 5 | GET | `/api/v1/progression/state` | components/EvolutionHeaderIndicator.tsx:44 | OK |
| 6 | GET | `/api/v1/evolution/meta-learning` | components/CognitiveEvolutionDashboard.tsx:131 | OK |
| 7 | GET | `/api/v1/evolution/controller` | components/CognitiveEvolutionDashboard.tsx:132 | OK |
| 8 | GET | `/api/v1/evolution/concept-emergence` | components/CognitiveEvolutionDashboard.tsx:133 | OK |
| 9 | GET | `/api/v1/evolution/concept-space` | components/CognitiveEvolutionDashboard.tsx:134 | OK |
| 10 | GET | `/api/v1/evolution/knowledge-generation` | components/CognitiveEvolutionDashboard.tsx:135 | OK |
| 11 | GET | `/api/v1/evolution` | components/SystemMonitor.tsx:233 | OK |
| 12 | GET | `/api/v1/system/process-info` | components/SystemMonitor.tsx:266 | OK |
| 13 | GET | `/api/v1/network` | components/NetworkGraph.tsx:191 | OK |
| 14 | GET | `/api/v1/network/activation` | components/NetworkGraph.tsx:193 | OK |
| 15 | GET | `/api/v1/concept/graph` | components/NetworkGraph.tsx:192 | OK |
| 16 | GET | `/api/v1/neurons/activity` | components/NeuralNetwork3D.tsx:1060 | OK |
| 17 | GET | `/api/v1/network/dynamics` | components/NeuralNetwork3D.tsx:1061 | OK |
| 18 | GET | `/api/v1/lineage/tree` | components/lineage/LineageDashboard.tsx:18 | OK |
| 19 | GET | `/api/v1/lineage/snapshots` | components/lineage/LineageDashboard.tsx:202 | OK |
| 20 | GET | `/api/v1/lineage/timeline` | components/lineage/LineageExplorer.tsx:77 | OK |
| 21 | GET | `/api/v1/lineage/snapshots/{snapshot_id}` | components/lineage/LineageExplorer.tsx:98 | OK |
| 22 | GET | `/api/v1/lineage/compare/{a}/{b}` | components/lineage/SnapshotComparison.tsx:67 | OK |
| 23 | GET | `/api/v1/lineage/birth-options` | components/lineage/CognitiveBirth.tsx:42 | OK |
| 24 | GET | `/api/v1/algebra/state` | components/algebra/CognitiveAlgebraTab.tsx:60 | OK |
| 25 | GET | `/api/v1/algebra/operators` | components/algebra/CognitiveAlgebraTab.tsx:61 | OK |
| 26 | GET | `/api/v1/algebra/events` | components/algebra/CognitiveAlgebraTab.tsx:62 | OK |
| 27 | GET | `/api/v1/algebra/distance/{snapA}/{snapB}` | components/algebra/SnapshotComparisonPanel.tsx:28 | OK |
| 28 | GET | `/api/v1/snapshots/categories` | components/CognitiveBirthScreen.tsx:82 | OK |
| 29 | GET | `/api/v1/snapshots` | components/CognitiveBirthScreen.tsx:97 | OK |
| 30 | GET | `/api/v1/snapshots/{snapshot_id}/preview` | components/CognitiveBirthScreen.tsx:109 | OK |
| 31 | GET | `/api/v1/kacf/status` | components/KACFDashboard.tsx:194 | OK |
| 32 | GET | `/api/v1/kacf/items` | components/KACFDashboard.tsx:201 | OK |
| 33 | GET | `/api/v1/kacf/concepts` | components/KACFDashboard.tsx:213 | OK |
| 34 | GET | `/api/v1/kacf/experiences` | components/KACFDashboard.tsx:223 | OK |
| 35 | GET | `/api/v1/kacf/reflections` | components/KACFDashboard.tsx:230 | OK |
| 36 | GET | `/api/v1/kacf/capabilities` | components/KACFDashboard.tsx:237 | OK |
| 37 | GET | `/api/v1/fabric/status` | components/FabricDashboard.tsx:89 | OK |
| 38 | GET | `/api/v1/fabric/modules` | components/FabricDashboard.tsx:90 | OK |
| 39 | GET | `/api/v1/fabric/events` | components/FabricDashboard.tsx:91 | OK |
| 40 | GET | `/api/v1/fabric/scheduler` | components/FabricDashboard.tsx:92 | OK |
| 41 | GET | `/api/v1/fabric/snapshots` | components/FabricDashboard.tsx:93 | OK |
| 42 | GET | `/api/v1/fabric/conflicts` | components/FabricDashboard.tsx:94 | OK |
| 43 | GET | `/api/v1/fabric/state` | components/FabricDashboard.tsx:95 | OK |
| 44 | GET | `/api/v1/files` | components/FileUploader.tsx:142 | OK |
| 45 | GET | `/api/v1/files/work-dir` | components/FileUploader.tsx:162 | OK |
| 46 | GET | `/api/v1/files/sources/stats` | components/ExternalSourcesCounter.tsx:17 | OK |
| 47 | GET | `/api/v1/cognitive/transparency` | components/TransparencyDashboard.tsx:166 | OK |
| 48 | GET | `/api/v1/cognitive/transparency/stats` | components/TransparencyDashboard.tsx:167 | OK |
| 49 | GET | `/api/v1/concept/state` | components/ConceptEvolutionDashboard.tsx:86 | OK |
| 50 | GET | `/api/v1/concept/emergent` | components/ConceptEvolutionDashboard.tsx:88 | OK |
| 51 | GET | `/api/v1/concept/history` | components/ConceptEvolutionDashboard.tsx:89 | OK |
| 52 | GET | `/api/v1/memory` | components/KnowledgeAcquisitionDashboard.tsx:118 | OK |
| 53 | GET | `/api/v1/memory/state` | components/KnowledgeAcquisitionDashboard.tsx:119 | OK |
| 54 | GET | `/api/v1/learning/events` | components/KnowledgeAcquisitionDashboard.tsx:120 | OK |
| 55 | GET | `/api/v1/learning/stats` | components/KnowledgeAcquisitionDashboard.tsx:121 | OK |
| 56 | GET | `/api/v1/ontology/summary` | components/KnowledgeAcquisitionDashboard.tsx:122 | OK |
| 57 | GET | `/api/v1/knowledge-graph/summary` | components/KnowledgeAcquisitionDashboard.tsx:123 | OK |
| 58 | GET | `/api/v1/procedures/summary` | components/KnowledgeAcquisitionDashboard.tsx:124 | OK |
| 59 | GET | `/api/v1/adaptations/summary` | components/KnowledgeAcquisitionDashboard.tsx:125 | OK |
| 60 | GET | `/api/v1/cognitive/vocabulary` | components/KnowledgeAcquisitionDashboard.tsx:126 | OK |
| 61 | GET | `/api/v1/observatory/state` | components/EvolutionObservatoryDashboard.tsx:115 | OK |
| 62 | GET | `/api/v1/observatory/timeline` | components/EvolutionObservatoryDashboard.tsx:116 | OK |
| 63 | GET | `/api/v1/observatory/cei/history` | components/EvolutionObservatoryDashboard.tsx:117 | OK |
| 64 | GET | `/api/v1/observatory/metrics` | components/EvolutionObservatoryDashboard.tsx:118 | OK |
| 65 | GET | `/api/v1/evolution/summary` | components/EvolutionLensDashboard.tsx:116 | OK |
| 66 | GET | `/api/v1/evolution/timeline` | components/EvolutionLensDashboard.tsx:117 | OK |
| 67 | GET | `/api/v1/evolution/concepts` | components/EvolutionLensDashboard.tsx:118 | OK |
| 68 | GET | `/api/v1/cognitive/explorer/self-dashboard` | components/EvolutionLensDashboard.tsx:126 | OK |
| 69 | GET | `/api/v1/evolution/explain/{name}` | components/EvolutionLensDashboard.tsx:144 | OK |
| 70 | GET | `/api/v1/runtime/state` | components/CognitiveLifeDashboard.tsx:119 | OK |
| 71 | GET | `/api/v1/internal/thoughts` | components/CognitiveLifeDashboard.tsx:121 | OK |
| 72 | GET | `/api/v1/validation/state` | components/ValidationDashboard.tsx:128 | OK |
| 73 | GET | `/api/v1/validation/report` | components/ValidationDashboard.tsx:135 | OK |
| 74 | GET | `/api/v1/validation/history` | components/ValidationDashboard.tsx:145 | OK |
| 75 | GET | `/api/v1/reality/state` | components/RealityAlignmentDashboard.tsx:63 | OK |
| 76 | GET | `/api/v1/reality/alignment` | components/graphics/replay/WorldModelMonitor.tsx:94 | OK |
| 77 | GET | `/api/v1/knowledge/confidence` | components/graphics/replay/KnowledgeEvolutionMonitor.tsx:80 | OK |
| 78 | GET | `/api/v1/observatory/replay/{responseId}` | components/CognitiveReplay.tsx:69 | OK |
| 79 | GET | `/api/v1/web/status` | components/WebScanner.tsx:84 | OK |
| 80 | GET | `/api/v1/web/countries` | components/WebScanner.tsx:85 | OK |
| 81 | GET | `/api/v1/web/sources` | components/WebScanner.tsx:86 | OK |
| 82 | GET | `/api/v1/web/history` | components/WebScanner.tsx:114 | OK |
| 83 | GET | `/api/v1/substrate/state` | components/NeuralSubstrateDashboard.tsx:47 | OK |
| 84 | GET | `/api/v1/dcf/status` | services/dcfService.ts:77 | OK |
| 85 | GET | `/api/v1/dcf/peers` | services/dcfService.ts:83 | OK |
| 86 | GET | `/api/v1/dcf/trust` | services/dcfService.ts:118 | OK |
| 87 | GET | `/api/v1/dcf/artifacts` | services/dcfService.ts:124 | OK |
| 88 | GET | `/api/v1/dcf/statistics` | services/dcfService.ts:129 | OK |
| 89 | GET | `/api/v1/dcf/history` | services/dcfService.ts:134 | OK |
| 90 | GET | `/api/v1/dcf/config` | services/dcfService.ts:153 | OK |
| 91 | GET | `/api/v1/accf/thinking/live` | services/accfService.ts:112 | OK |
| 92 | GET | `/api/v1/accf/thinking/workspaces` | services/accfService.ts:128 | OK |
| 93 | GET | `/api/v1/accf/thinking/experiments` | services/accfService.ts:132 | OK |
| 94 | GET | `/api/v1/accf/thinking/reflections` | services/accfService.ts:136 | OK |
| 95 | GET | `/api/v1/accf/telling/feed` | services/accfService.ts:153 | OK |
| 96 | GET | `/api/v1/accf/telling/discoveries` | services/accfService.ts:157 | OK |
| 97 | GET | `/api/v1/accf/telling/evolution` | services/accfService.ts:161 | OK |
| 98 | GET | `/api/v1/accf/telling/story` | services/accfService.ts:169 | OK |
| 99 | GET | `/api/v1/accf/telling/search` | services/accfService.ts:175 | OK |
| 100 | GET | `/api/v1/dcf/aeml/status` | components/aeml/AeonEvolutionAPI.ts:86 | OK |
| 101 | GET | `/api/v1/dcf/aeml/evolution/status` | components/aeml/AeonEvolutionAPI.ts:88 | OK |
| 102 | GET | `/api/v1/dcf/aeml/export/list` | components/aeml/AeonEvolutionAPI.ts:101 | OK |
| 103 | GET | `/api/v1/dcf/aeml/export/read` | components/aeml/AeonEvolutionAPI.ts:104 | OK |
| 104 | GET | `/api/v1/dcf/aeml/export/history` | components/aeml/AeonEvolutionAPI.ts:119 | OK |
| 105 | GET | `/api/v1/dcf/aeml/vault` | components/aeml/AeonEvolutionAPI.ts:145 | OK |
| 106 | POST | `/api/v1/auth/login` | stores/authStore.ts:37 | OK |
| 107 | POST | `/api/v1/auth/register` | stores/authStore.ts:64 | OK |
| 108 | POST | `/api/v1/auth/logout` | stores/authStore.ts:90 | OK |
| 109 | POST | `/api/v1/user/mode` | components/AeonInterface.tsx:786 | OK |
| 110 | POST | `/api/v1/ask` | components/AeonInterface.tsx:804 | OK |
| 111 | POST | `/api/v1/feedback` | components/AeonInterface.tsx:881 | OK |
| 112 | POST | `/api/v1/evolution/auto-train` | components/AeonInterface.tsx:910 | OK |
| 113 | POST | `/api/v1/kacf/acquire` | components/KACFDashboard.tsx:265 | OK |
| 114 | POST | `/api/v1/kacf/reflect` | components/KACFDashboard.tsx:282 | OK |
| 115 | POST | `/api/v1/kacf/forget` | components/KACFDashboard.tsx:293 | OK |
| 116 | POST | `/api/v1/kacf/cycle` | components/KACFDashboard.tsx:305 | OK |
| 117 | POST | `/api/v1/kacf/learn` | components/KACFDashboard.tsx:318 | OK |
| 118 | POST | `/api/v1/kacf/implement-capability` | components/KACFDashboard.tsx:325 | OK |
| 119 | POST | `/api/v1/kacf/propose-capabilities` | components/KACFDashboard.tsx:641 | OK |
| 120 | POST | `/api/v1/fabric/module/{mid}/{action}` | components/FabricDashboard.tsx:118 | OK* |
| 121 | POST | `/api/v1/evolution/concept-emergence/cycle` | components/CognitiveEvolutionDashboard.tsx:198 | OK |
| 122 | POST | `/api/v1/evolution/concept-space/evolve` | components/CognitiveEvolutionDashboard.tsx:202 | OK |
| 123 | POST | `/api/v1/evolution/controller/{action}` | components/CognitiveEvolutionDashboard.tsx:208 | OK* |
| 124 | POST | `/api/v1/evolution/knowledge-generation/generate` | components/CognitiveEvolutionDashboard.tsx:225 | OK |
| 125 | POST | `/api/v1/evolution/self-train` | components/EvolutionDashboard.tsx:139 | OK |
| 126 | POST | `/api/v1/files/upload-batch` | components/FileUploader.tsx:246 | OK |
| 127 | DELETE | `/api/v1/files/{id}` | components/FileUploader.tsx:296 | OK |
| 128 | POST | `/api/v1/files/work-dir` | components/FileUploader.tsx:337 | OK |
| 129 | POST | `/api/v1/algebra/integrate` | components/algebra/AlgebraActions.tsx:97 | OK |
| 130 | POST | `/api/v1/algebra/revise` | components/algebra/AlgebraActions.tsx:109 | OK |
| 131 | POST | `/api/v1/algebra/understand` | components/algebra/AlgebraActions.tsx:122 | OK |
| 132 | POST | `/api/v1/algebra/simulate` | components/algebra/AlgebraActions.tsx:130 | OK |
| 133 | POST | `/api/v1/algebra/evolve` | components/algebra/AlgebraActions.tsx:142 | OK |
| 134 | POST | `/api/v1/algebra/metacognition` | components/algebra/AlgebraActions.tsx:151 | OK |
| 135 | POST | `/api/v1/algebra/fitness` | components/algebra/AlgebraActions.tsx:157 | OK |
| 136 | POST | `/api/v1/algebra/reset` | components/algebra/AlgebraActions.tsx:161 | OK |
| 137 | POST | `/api/v1/snapshots/load` | components/CognitiveBirthScreen.tsx:122 | OK |
| 138 | POST | `/api/v1/lineage/birth` | components/lineage/CognitiveBirth.tsx:66 | OK |
| 139 | POST | `/api/v1/lineage/snapshots/create` | components/lineage/LineageDashboard.tsx:211 | OK |
| 140 | POST | `/api/v1/lineage/export/{id}` | components/lineage/LineageDashboard.tsx:227 | OK |
| 141 | POST | `/api/v1/concept/create` | components/ConceptEvolutionDashboard.tsx:120 | OK |
| 142 | POST | `/api/v1/memory/consolidate` | components/MemoryView.tsx:105 | OK |
| 143 | POST | `/api/v1/validation/start` | components/ValidationDashboard.tsx:158 | OK |
| 144 | POST | `/api/v1/validation/stop` | components/ValidationDashboard.tsx:175 | OK |
| 145 | POST | `/api/v1/runtime/sleep-mode` | components/CognitiveLifeDashboard.tsx:153 | OK |
| 146 | POST | `/api/v1/reality/observe` | components/RealityAlignmentDashboard.tsx:87 | OK |
| 147 | POST | `/api/v1/hypothesis/create` | components/RealityAlignmentDashboard.tsx:96 | OK |
| 148 | POST | `/api/v1/hypothesis/test` | components/RealityAlignmentDashboard.tsx:109 | OK |
| 149 | POST | `/api/v1/hypothesis/evidence` | components/RealityAlignmentDashboard.tsx:129 | OK |
| 150 | POST | `/api/v1/observatory/provenance` | components/KnowledgeProvenance.tsx:41 | OK |
| 151 | POST | `/api/v1/reasoning/execute` | components/CognitiveDashboard.tsx:197 | OK |
| 152 | POST | `/api/v1/simulation/execute` | components/CognitiveDashboard.tsx:216 | OK |
| 153 | POST | `/api/v1/web/scan` | components/WebScanner.tsx:140 | OK |
| 154 | POST | `/api/v1/web/sources` | components/WebScanner.tsx:171 | OK |
| 155 | DELETE | `/api/v1/web/sources` | components/WebScanner.tsx:187 | OK |
| 156 | POST | `/api/v1/web/schedule` | components/WebScanner.tsx:198 | OK |
| 157 | POST | `/api/v1/web/stop` | components/WebScanner.tsx:217 | OK |
| 158 | POST | `/api/v1/dcf/connect` | services/dcfService.ts:90 | OK |
| 159 | POST | `/api/v1/dcf/disconnect` | services/dcfService.ts:95 | OK |
| 160 | POST | `/api/v1/dcf/sync` | services/dcfService.ts:139 | OK |
| 161 | POST | `/api/v1/dcf/discovery` | services/dcfService.ts:148 | OK |
| 162 | POST | `/api/v1/dcf/share` | services/dcfService.ts:101 | OK |
| 163 | POST | `/api/v1/dcf/request` | services/dcfService.ts:113 | OK |
| 164 | POST | `/api/v1/dcf/config` | services/dcfService.ts:158 | OK |
| 165 | POST | `/api/v1/dcf/config/profile` | services/dcfService.ts:167 | OK |
| 166 | POST | `/api/v1/dcf/start` | services/dcfService.ts:172 | OK |
| 167 | POST | `/api/v1/dcf/stop` | services/dcfService.ts:177 | OK |
| 168 | POST | `/api/v1/accf/thinking/create-note` | services/accfService.ts:143 | OK |
| 169 | POST | `/api/v1/accf/telling/publish` | services/accfService.ts:183 | OK |
| 170 | POST | `/api/v1/dcf/aeml/export/create` | components/aeml/AeonEvolutionAPI.ts:94 | OK |
| 171 | DELETE | `/api/v1/dcf/aeml/export/delete` | components/aeml/AeonEvolutionAPI.ts:110 | OK |
| 172 | POST | `/api/v1/dcf/aeml/export/verify` | components/aeml/AeonEvolutionAPI.ts:113 | OK |
| 173 | POST | `/api/v1/dcf/aeml/export/duplicate` | components/aeml/AeonEvolutionAPI.ts:116 | OK |
| 174 | POST | `/api/v1/dcf/aeml/parameters/update` | components/aeml/AeonEvolutionAPI.ts:138 | OK |
| 175 | POST | `/api/v1/stream/inject` | services/aeonStream.ts:110 | OK |
| 176 | GET | `/health` | pages/index.tsx:102 | OK |
| 177 | POST | `/api/v1/reset` | pages/index.tsx:133 | OK |
| 178 | GET | `/api/v1/bootstrap/status` | components/bootstrap/BootstrapDashboard.tsx:61 | OK |
| 179 | POST | `/api/v1/bootstrap/run` | components/bootstrap/BootstrapDashboard.tsx:72 | OK |
| 180 | GET | `/api/v1/bootstrap/snapshots` | components/bootstrap/BootstrapDashboard.tsx:255 | OK |
| 181 | POST | `/api/v1/bootstrap/create-snapshot` | components/bootstrap/BootstrapDashboard.tsx:282 | OK |
| 182 | GET | `/api/v1/identity/state` | components/identity/IdentityDashboard.tsx:58 | OK |
| 183 | GET | `/api/v1/identity/report` | components/identity/IdentityDashboard.tsx:59 | OK |
| 184 | GET | `/api/v1/identity/events` | components/identity/IdentityDashboard.tsx:60 | OK |
| 185 | GET | `/api/v1/identity/autobiography` | components/identity/IdentityDashboard.tsx:265 | OK |
| 186 | GET | `/api/v1/knowledge/self-memory` | components/observatory/SelfMemoryExplorer.tsx:75 | OK |
| 187 | GET | `/api/v1/knowledge/concepts/{name}` | components/observatory/SelfMemoryExplorer.tsx:98 | OK |
| 188 | GET | `/api/v1/observatory/v2/state` | components/observatory/CognitiveObservatory.tsx:32 | OK |
| 189 | GET | `/api/v1/observatory/v2/beliefs` | components/observatory/BeliefMonitor.tsx:20 | OK |
| 190 | GET | `/api/v1/observatory/v2/knowledge` | components/observatory/KnowledgeExplorer.tsx:23 | OK |
| 191 | GET | `/api/v1/observatory/v2/simulations` | components/observatory/SimulationViewer.tsx:19 | OK |
| 192 | GET | `/api/v1/observatory/v2/timeline` | components/observatory/CognitiveTimeline.tsx:38 | OK |
| 193 | GET | `/api/v1/capabilities/dashboard` | components/observatory/CognitiveCapabilities.tsx:31 | OK |
| 194 | GET | `/api/v1/capabilities/history` | components/observatory/CognitiveCapabilities.tsx:32 | OK |
| 195 | GET | `/api/v1/language/acquisition-state` | components/LanguageEvolutionDashboard.tsx:98 | OK |
| 196 | GET | `/api/v1/language/vocabulary` | components/LanguageEvolutionDashboard.tsx:99 | OK |
| 197 | GET | `/api/v1/semantic-language/state` | components/LanguageEvolutionDashboard.tsx:100 | OK |
| 198 | POST | `/api/v1/language/analyze` | components/LanguageEvolutionDashboard.tsx:120 | OK |
| 199 | POST | `/api/v1/language/generate` | components/LanguageEvolutionDashboard.tsx:134 | OK |
| 200 | POST | `/api/v1/language/translate` | components/LanguageEvolutionDashboard.tsx:149 | OK |
| 201 | GET | `/api/v1/language/meaning` | components/LanguageEvolutionDashboard.tsx:163 | OK |
| 202 | POST | `/api/v1/language/vocabulary/upload` | components/LanguageEvolutionDashboard.tsx:212 | OK |
| 203 | POST | `/api/v1/semantic-language/understand` | components/LanguageEvolutionDashboard.tsx:511 | OK |
| 204 | POST | `/api/v1/semantic-language/generate` | components/LanguageEvolutionDashboard.tsx:518 | OK |
| 205 | GET | `/metrics` | components/SystemMonitor.tsx:267 | OK |
| 206 | GET | `/api/v1/aeon/cognitive_state` | services/aeonWebSocket.ts:114 | OK |
| 207 | POST | `/api/v1/dcf/aeml/import/validate` | components/aeml/AeonEvolutionAPI.ts:124 | OK |
| 208 | POST | `/api/v1/dcf/aeml/import/load` | components/aeml/AeonEvolutionAPI.ts:132 | OK |
| 209 | EventSource | `/api/v1/stream/cognitive` | services/aeonStream.ts:29 | OK |
| 210 | EventSource | `/api/v1/observatory/stream` | stores/neuralStore.ts:206 | OK |
| 211 | EventSource | `/api/v1/observatory/metrics/stream` | stores/neuralStore.ts:243 | OK |

## Deferred / Dead code frontend (definite ma senza consumer attivi)

| Path | Servizio | Nota |
|------|----------|------|
| `POST /api/v1/dcf/share` | dcfService.shareArtifact | nessun caller |
| `POST /api/v1/dcf/request` | dcfService.requestKnowledge | nessun caller |
| `POST /api/v1/dcf/discovery` | dcfService.discoverPeer | nessun caller |
| `POST /api/v1/dcf/sync` | dcfStore.syncPeers | nessuna pagina/componente |
| `POST /api/v1/accf/thinking/create-note` | accfService | nessun caller |
| `POST /api/v1/accf/telling/publish` | accfService | nessun caller |
| `GET /api/v1/dcf/aeml/audit` | AeonEvolutionAPI.getAuditLog | nessun caller |
| `POST /api/v1/dcf/aeml/parameters/update` | AeonEvolutionAPI.updateParameters | nessun caller |
| WebSocket `NEXT_PUBLIC_AEON_WS_URL` | services/aeonWebSocket.ts | default vuoto → fallback polling; servizio senza consumer |

## Osservazioni
- Tutti i path frontend risolvono a route modulari documentate (nessuno a legacy shadowed).
- SSE: 3 stream (`stream/cognitive`, `observatory/stream`, `observatory/metrics/stream`); WebSocket non nel contratto reale.
- **FASE M7.1: nessuna correzione necessaria — contratto API pienamente soddisfatto.**
