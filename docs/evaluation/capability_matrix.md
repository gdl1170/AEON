# AEON — Capability Matrix

A capability is listed `AVAILABLE` only when a real implementation was located
and exercised in this pass. "Implemented" is not "available": an endpoint that
returns a claim is not a capability.

| Capability | Status | Interface | Evidence / limit |
|---|---|---|---|
| Answer questions from the KG | AVAILABLE | `POST /api/v1/ask` | "cos'è il python" → `domain_knowledge`, conf 0.411, `processing_path=knowledge_graph` (isolated probe) |
| Abstain honestly when evidence is insufficient | AVAILABLE | `/ask` | T3 (before F-02) and T14 after F-01: `memory_only` / `low_confidence`, `doubt_reasons` populated |
| Deterministic arithmetic | AVAILABLE | `/ask` → `CognitiveQueryRouter` | `5*9 → "5*9 = 45"` (`_safe_eval`, AST allow-list, no `eval`) |
| Unit conversion | AVAILABLE | same | `_run_conversion` / `_convert_unit` |
| Bayesian posterior from stated parameters | AVAILABLE (new) | same | 16.10 % / 67.86 % / 48.97 %; 1 automated test per case + isolated `/ask` |
| Causal / deductive reasoning over the KG | PARTIAL | `ReasoningEngine`, `cognitive_router` | produces reasoning steps; quality bounded by KG content; no free-form inference |
| Memory retrieval (consolidated + episodic + secondary) | PARTIAL | `RetrievalStage` | 902 consolidated items indexed after the restore fix (F-14, 2026-12-17); F-07 fixed: merged score ranking + optional lexical support/relevance gate; post-fix P@5 0.15, R@5 0.3833, hit@5 0.50, MRR 0.475, OOC leakage 0.0 (25-query state-copy eval, `retrieval_evaluation.md`) |
| Ingest a source through the sanctioned path | AVAILABLE | `/api/v1/source-continuum/*`, KAE | candidate → validation → KG; `INV-11` whitelist intact |
| Self-knowledge about its own state | AVAILABLE | `/ask`, `/api/v1/state` | `_self_response_concepts`, `_self_knowledge_scope` |
| Deterministic answer intelligence (R12) | AVAILABLE (flag `AEON_ANSWER_INTELLIGENCE=1`, default OFF) | `core/answer/` | 144 tests reported for R12; off by default on `/ask` |
| **Code generation** | **UNAVAILABLE** | declared, not performed | no generator in `core/`; T7 now returns `response_mode=capability_unavailable` with an explicit statement instead of "Conoscenza su Python" |
| **Code execution / sandbox** | **UNAVAILABLE** | — | no `exec(`/`eval(` in `core/`; `subprocess` only in governance/threat/hardware modules |
| File creation / modification by the assistant | **UNAVAILABLE** | declared, not performed | ACTION routes short-circuit to `capability_unavailable`; nothing is written |
| Web research at request time | NOT DEMONSTRATED | `web_files`, `source_continuum` | scanner exists; `test_web_scan` fails on the sandbox network. No dated-URL retrieval exercised in this pass |
| Multi-step plan execution over data (CSV → anomalies → chart → report) | **UNAVAILABLE** | — | `plan_executor.py` executes cognitive steps, not user operations |
| Frontend ↔ backend parity | **NON VERIFICATA** | `frontend/` | not run in this pass |
| Production deployment | **NON VERIFICATA** | — | see `production_readiness.md` |

## How this maps to the protocol

- Tests that need retrieval + abstention (T1, T2, T5, T11, T13): AEON can
  attempt them, quality bounded by the KG.
- Test that needs arithmetic on stated data (T3): now answered.
- Tests that need generation, planning or tool use (T4, T6, T7, T9, T10, T14):
  AEON cannot do them; the honest result is a declared limitation, which the
  harness must record as such instead of scoring the abstention as an answer.
