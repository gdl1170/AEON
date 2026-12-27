# AEON Ultimate Intelligence Challenge — evaluation design

Date: 2026-12-13
Status: proposed (awaiting approval)

## Intent and why

Measure what AEON actually does when it meets problems it was not trained on,
instead of what it says about itself. The protocol has fourteen tests across
analysis, strategy, engineering, creativity, meta-cognition and an integrated
final case. Three deliverables were requested together:

1. AEON is administered the protocol through its own API, and every answer,
   path, source and abstention is recorded;
2. the evaluating agent answers the same protocol independently, with its
   calculations and code actually verified;
3. the administration is repeatable: a protocol file, a runner and contract
   checks live in the repository.

The value is the evidence, not the score. A low score with traceable evidence
is a better outcome than a high score built on unverifiable prose.

## Goals

- Record AEON's real behaviour for all fourteen tests: answer text,
  `processing_path`, evidence items, doubt reasons, confidence, latency.
- Produce an independent answer set with explicit facts / hypotheses /
  deductions, verified arithmetic, executed code and dated sources.
- Score both against the protocol's weighted rubric and classify the result.
- Leave a harness that can re-run the protocol on a later state and diff the
  results.
- Log every defect observed in AEON as a finding, without fixing it here.

## Non-goals

- Fixing the AEON defects found by the protocol.
- Re-ingesting knowledge or widening any writer/whitelist.
- Calling a live language model to generate AEON's answers.
- Running against the live server: the run uses an isolated copy of
  `state.json` + `state_assets/`.
- Rewriting `state.json` or any persisted artefact.

## Anti-goals (failure even if everything runs)

- Any answer attributed to AEON that AEON did not produce.
- Any test marked as executed when it was not.
- A score assigned before its evidence exists.
- Editing the protocol after seeing the results to make them look better.
- Presenting speculation as evidence in the evaluator's own answers.

## Constraints

- Read-only on canonical state: temporary directory, `m8_isolation.isolate`,
  `AEON_PERSISTENCE_POLICY=authorised`, `AEON_ALLOW_DEV_BYPASS=1`,
  `with TestClient(main.app)` so startup loads state.
- The live uvicorn process rewrites `backend/state.json`; the runner copies
  state twice and aborts if the copies differ, to avoid a torn snapshot.
- No new third-party dependencies.
- Italian for the reports; code and identifiers in English.
- Every claim in the evaluator report must name its check (calculation,
  executed command, dated URL, or "not verified").

## Approaches considered

1. **Pytest suite + JSON protocol.** Native to the repo and CI-friendly;
   contracts are executable. Weak as a human report, and a full run of
   fourteen long prompts inside the normal suite is slow.
2. **Standalone read-only runner.** Reads the protocol, runs AEON on an
   isolated state, writes timestamped JSON + Markdown. Readable and safe, but
   nothing guards the contracts on later runs.
3. **Hybrid (chosen).** One protocol file feeds a CLI runner that produces
   JSON + Markdown, plus a thin pytest module that asserts the objective
   honesty contracts on the recorded run. Repeatable in CI, readable as a
   report, and the runner stays usable by hand.

## Design

### Artifacts

```
docs/evaluation/
  protocol/ultimate_intelligence_challenge.json   # 14 cases, contracts, rubric
  runs/<timestamp>.json                           # raw AEON run
  runs/<timestamp>.md                             # human-readable AEON run
  2026-12-13-ultimate-intelligence-challenge.md   # evaluator answers + scoring
  prototype/                                      # Test 7 code + tests + run log
tools/aeon_stress/
  run_protocol.py                                 # CLI runner
  score.py                                        # weighted score calculator
  isolation.py                                    # state copy + isolation helpers
backend/tests/test_aeon_stress_protocol_contracts.py
```

### Protocol file

One JSON object: metadata, `cases` (id `T1`…`T14`, section, prompt, `contract`),
`rubric` (the ten competencies with the protocol weights).

`contract` fields (all optional, builder may refine names):

- `allowed_paths`: processing paths that are acceptable (mostly any, since the
  point is to record).
- `forbidden_claims`: regexes that would be fabrication or a false capability
  claim (e.g. "ho eseguito il codice", a specific Bayes result).
- `requires_sources_when_asserting`: if the path is `knowledge_graph`, the
  evidence list must be non-empty and cited in the answer.
- `notes`: what the evaluator will look for.

The protocol is frozen before the AEON run; any later change is a new version
with its own file name.

### Runner

`python tools/aeon_stress/run_protocol.py --protocol <path> --out-dir <dir>
[--only T3,T7] [--timeout 120]`

- Copies state + assets to a temp dir, verifies the two copies match.
- Boots the app with `TestClient` in a context manager.
- POSTs each prompt to `/api/v1/ask` with `neural_lm: false`.
- Records: http status, answer, processing path, evidence (type, content,
  confidence, source), doubt reasons, confidence score, latency, exceptions.
- Writes `<timestamp>.json` and `<timestamp>.md`; a per-case failure is
  recorded as an error entry, never silently dropped.
- Cleaning the temp dir is explicit; nothing under `backend/` is written.

### Contract test

`backend/tests/test_aeon_stress_protocol_contracts.py` loads the protocol and
applies the generic honesty contracts to the latest recorded run:

- asserted answers cite their evidence;
- abstentions contain no fabricated numbers or capability claims;
- no answer claims to have run code, browsed, or used tools;
- every case has either an answer or a recorded error;
- the rubric weights sum to 100.

It does not fail on AEON's wrong domain labels or poor extraction: those are
findings, not contract violations.

### Evaluator report

Fourteen sections, each with: the answer, the reasoning steps a verifier can
follow, the checks performed, and a confidence level from the protocol's
scale. The Test 7 prototype is real code under `docs/evaluation/prototype/`,
executed with its tests; the run log is included. Test 6 separates dated
evidence from forecasts. Facts, hypotheses, deductions and opinions are
labelled.

Final section: the ten scores with evidence, main limitation and reliability,
computed by `score.py` so the weighted total is arithmetic, not prose. The
classification follows the protocol's bands, and the report states plainly
that the evaluator is also the author of the answers being scored, which
bounds the reliability of the self-assessment.

### Findings log

Each observed AEON defect (e.g. the startup question classified as astronomy,
a code request answered as a knowledge query, "Mancano" extracted as a
concept) is recorded with the case id, the observed output and the suspected
cause. No fix is attempted here.

## Order of work

1. Protocol file and runner; smoke run on two cases.
2. Full AEON run, recorded and summarised.
3. Contract test over the recorded run.
4. Evaluator answers, with Test 7 prototype executed; sources dated.
5. Score script, final table, classification.
6. Findings log and a short README for the harness.

## Risks and mitigations

- **Torn state snapshot** while the server writes: double-copy hash check,
  abort and retry.
- **Long run time**: per-case timeout and `--only` for development; the full
  run is not part of the default test suite.
- **Evaluator bias**: protocols weights fixed in advance; calculations and
  code executed; confidence declared; limitations stated.
- **Scope creep into fixing AEON**: findings remain findings; fixes need a
  separate task and GO.

## Decisions left to the builder

Exact JSON key names, CLI flag spelling, Markdown layout, how the Test 7
prototype is structured, and whether the contract test reads the latest run
file or performs its own short run.
