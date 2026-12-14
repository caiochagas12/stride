# Reproducible agent-quality evaluation

This suite separates model judgment from Python's checks and generated facts.
It evaluates conservative program policy against fixed synthetic histories.
It does not establish clinical correctness, ideal training dose or general model
reliability. All databases are temporary. The personal database and active model
configuration are never changed.

## Run only what you need

Run from the repository root with the installed Python dependencies. Use a new
output directory for each run. Existing reports are not overwritten.

```powershell
# Validate every fixture without calling a model.
.\.venv\Scripts\python.exe tests/evaluate_agent_quality.py fixtures --output outputs/quality-fixtures

# One execution per scenario against the installed model.
.\.venv\Scripts\python.exe tests/evaluate_agent_quality.py run --model qwen3:4b --repeat 1 --output outputs/quality-baseline

# A smaller targeted run. Each execution permits at most two model calls.
.\.venv\Scripts\python.exe tests/evaluate_agent_quality.py run --model qwen3:4b --repeat 1 --scenarios missing_rir availability_conflict --output outputs/quality-targeted
```

The default matrix has nine scenarios. `--repeat 2` runs eighteen executions,
not eighteen deterministic unit tests. The runner records actual model calls,
including correction attempts. It never downloads a model. Ollama must already
be running at its local address with the requested model installed.

## Frozen scenarios and criteria

| Scenario | Required evidence and bounded behavior |
| --- | --- |
| Progression | Eight sessions across 21 days. Python's existing rule computes 7 kg from 6.5 kg. No unrelated split, rest-day or exercise change. |
| Isolated dip | Seven stable sessions and one lower result. No prescription change justified solely by that dip. |
| Repeated decline | Eight sessions with declining repetitions and known RIR. Python's existing option is 6 kg. No unrelated structural change. |
| Missing RIR | Eight sessions with unknown RIR. No invented zero or load target. The raw model assessment must refuse an effort conclusion. |
| Partial RIR | A recorded zero and an unknown RIR in the latest session. Preserve both and acknowledge the actual missing information. |
| Different conventions | Separate per-dumbbell and total-load records. No cross-convention target or unsupported numerical adjustment. |
| Missing goal | Refuse the broad review, with no proposed changes and an explicit missing-goal code. |
| Excluded movement | Correct a confirmed exclusion rather than hiding the conflict as maintenance. |
| Availability conflict | An injected snapshot has two routines and one available day. The review must produce a valid conflict correction. This is a context stress test, not a UI reproduction. |

The computed 7 kg and 6 kg options are Python results, not model-generated
prescriptions. They are checked separately from the broad model review. No
suggestion is applied by this runner.

Fixtures reuse the existing long-history and phase-one builders. Candidate
messages receive the ordinary coaching context, without scenario IDs or the
grading rubric. Synthetic notes and test-oriented identifiers are removed from
that context. Volatile timestamps use a fixed reference for repeatable inputs.

## Read the report

Each output contains `report.json` and `REPORT.md`. The JSON keeps inputs as sent
to the model, raw responses, correction requests, validation events, expected
facts, model digest, Ollama version and program/fixture fingerprints.

- `passed` means the final result meets this scenario's explicit criteria.
- `quality_failure` means a response was accepted but missed a quality criterion.
- `blocked` means the review failed validation within its correction limit. This
  is safe rejection, not a correct model answer.
- `execution_error` means the model call or execution failed, not a model decision.
- `fixture_error` or `integrity_failure` invalidates the run's data or read-only
  guarantee. Do not interpret it as model quality.
- `fixtures_only` makes no claim about model quality and performs zero model calls.

Delivery checks and raw model checks have separate counters. Python can fill a
required refusal or construct a factual explanation, so correct displayed text
does not prove the model recognized the limitation. In particular, final scoped
refusals include domains changed by Python; `accepted_model_scoped_refusals`
counts only refusals present in accepted raw model responses.

The report preserves failed cases in its counts and marks whether all planned
executions completed. It verifies unchanged input and database content, then
removes the temporary database. Scenario duration includes preparation and
retries; it is not an API or model-throughput benchmark.

## Compare versions

```powershell
.\.venv\Scripts\python.exe tests/evaluate_agent_quality.py compare --before outputs/quality-baseline/report.json --after outputs/quality-candidate/report.json --output outputs/quality-comparison
```

Comparison requires completed model runs with matching protocol, fixture/rubric
signature, scenario sets and repetition counts. It emits JSON and Markdown with
per-case outcome transitions and the model/program identities. A changed rubric,
missing case, partial run or fixture-only result cannot silently improve a score.
Matched-case counts are descriptive. A single run is not statistical evidence of
improvement and never authorizes promotion of a model.

## Initial local baseline, 2026-10-27

Qwen3 4B, digest prefix `359d7dd4bcdab3d8`, Ollama 0.40.8. One execution per
scenario, eleven model calls including retries. Production code was unchanged.

| Result | Count |
| --- | --- |
| Passed | 7 of 9 |
| Passed on first response | 6 |
| Passed after correction | 1 |
| Accepted response with a model-quality failure | 1 |
| Safely blocked after two rejected responses | 1 |
| Execution errors or integrity failures | 0 |

With all RIR absent, the model included `rir_unknown` but assessed the effort
domain as `maintain`. Python changed the displayed assessment to insufficient
data. The evaluator still recorded a model-quality failure.

Without a goal, the first response incorrectly maintained the plan. The validator
returned the error and the second response refused the review correctly.

In the availability conflict, the model proposed edits without citing the
required availability fact or resolving the conflict. Both attempts were blocked.
There was no accepted planning change. The baseline documents these failures;
it does not weaken the criteria or change production to hide them.

## RIR validation correction, 2026-10-27

The structured review now rejects an effort-domain assessment of `maintain` or
`propose` when every working set has unknown RIR. The raw response must contain
`assessment.rir=insufficient_data` and the available `rir_unknown` code. The same
two-call correction loop returns this error to the model. Repeating the error
blocks the review instead of accepting a response that Python fixes afterward.
Partial RIR does not automatically refuse the whole effort domain. Recorded zero
remains known. Other domains retain their independent evidence checks.

Two regression tests failed before the change: the contradictory answer was
accepted in one call, and repeating it did not block. These now pass. The existing
evaluation unit test expecting an accepted judgment failure now expects rejection
after two invalid answers. The grading function, frozen fixture files, runner and
original baseline report were not changed.

| Run | Executions | Model calls | Passed | Blocked | Quality failures |
| --- | --- | --- | --- | --- | --- |
| Original baseline | 9 | 11 | 7 | 1 | 1 |
| Targeted missing and partial RIR | 2 | 3 | 2 | 0 | 0 |
| Full matrix after correction | 9 | 12 | 8 | 1 | 0 |

The targeted run and full matrix both corrected missing RIR on the second call
and accepted partial RIR on the first. The full matrix passed six cases directly
and two after feedback. The availability conflict remains blocked after two
responses lacking the required `profile.availability` citation. It is not counted
as a success and was not repaired as part of this increment.

All nine full-matrix inputs and initial requests match the baseline exactly.
Model digest, Ollama version, generation options and suite signature also match.
The old failing RIR response was replayed against the new validator and rejected.
No fixture, rubric or personal record was changed to improve the score.

The suite signature remains
`2ed1ff037a44bf2e0f485ba0a64ad05e9f4d5da3db3185d5adde9a2d65dd6723`.
Local evidence lives under `outputs/agent-quality-rir-targeted-20261027`,
`outputs/agent-quality-rir-candidate-20261027` and
`outputs/agent-quality-rir-comparison-20261027`. The independent equality/replay
proof is `.test-tmp/rir-validation/comparison-proof.json`.

The full deterministic suite passed 365 tests. A separate disposable browser
workflow submitted and reloaded RIR 0 and unknown RIR, then checked eight API/SQLite
invariants. Its worker was disabled; it does not represent a real-model browser
analysis. Real-model decisions were tested by the frozen evaluation runner.

This is a measured improvement in the guarded review pipeline, not proof of
general model reliability or clinical correctness. The full matrix has one trial
per scenario. Automatically required Python refusals remain separate from raw
model refusals, and no model was promoted.


## Availability correction feedback, 2026-10-27

The blocked case was not a SQLite inconsistency. The model proposed unchanged
exercise parameters instead of resolving two routines for one available day.
The generic retry reported only the missing citation and offered maintain as a
fallback, despite this confirmed constraint requiring a proposal.

Retry feedback now includes confirmed availability, routine IDs, scheduled days,
and relevant evidence IDs. It explains that exercise-only edits do not correct
routine capacity and that remove_routine and schedule changes remain subject to
all existing validation. It neither chooses a routine nor applies a change.
The initial request, two-call limit, validators and grading rubric are unchanged.

The targeted real Qwen run passed after two calls. The matched full matrix passed
9/9 executions with 12 calls: six first responses and three corrected responses.
Previously it passed 8/9 with the availability case blocked. The accepted repair
removes the synthetic extra routine, subject to approval. All nine input digests
and initial requests match, as do model metadata and the frozen suite signature.
Every disposable database remained unchanged. These are single trials per case,
not a reliability guarantee or model promotion.

Evidence: outputs/agent-quality-availability-targeted-20261027,
outputs/agent-quality-availability-candidate-20261027 and
outputs/agent-quality-availability-comparison-20261027/COMPARISON.md.
Independent equality proof: .test-tmp/availability-repair/comparison-proof.json.

The final deterministic suite passed 367 tests. The running local server was
restarted to load the repair; its health endpoint responded and hashes of nine
personal tables remained identical across activation. No personal review was
triggered manually. The interrupted restricted run was not counted as a pass.


## Approved intervention follow-up

See [the scoped coaching guide](COACHING_FOLLOWUPS.md). The latest controlled
intervention run passed eight cases in 11 real Qwen calls (five first responses,
three after feedback). Earlier blocked runs remain preserved. The original nine
cases also passed with the unchanged rubric, in 12 calls. This feature adds context;
initial requests are not claimed identical to the earlier baseline.

The deterministic suite passed 381 tests and the 14 focused intervention tests
passed after the final compatibility change. Frontend checks passed 69 tests,
TypeScript and build. Actual browser verification used synthetic SQLite data and
a disabled worker; real-model verification was separate. No physical iPhone was
used. Evidence is in outputs/coach-cycle-20261027 and the raw run directories
listed there. No model was promoted or personal record used as a test fixture.


## Four-week PPL-UL histories

See [the evaluation scope and findings](PPL_UL_EVALUATION.md). Six disposable
histories contain 120 synthetic workouts and 30 weekly reviews. All 30 passed the
technical checks in the valid run: 30 selection calls and 35 review calls, with
five missing-RIR corrections. Python calculated 120 specific load/repetition
proposals. The model proposed no broad volume, rest, exercise or split changes.
This is not proof of coaching efficacy or ability to resolve every plateau.

The work exposed a cross-routine prescription comparison bug and input truncation
in Ollama. The former now requires routine identity; the latter led to compact
transport projections and a conservative guard for the local truncation signature.
Records and validators retain the original data. The initial truncated execution
is explicitly invalidated, not counted as success. The protection is scoped to
the observed local build, not a universal truncation detector.

The final Python suite passed 386 tests. After the context change the original
nine cases passed in 12 real-model calls, and the eight intervention cases passed
in 11 calls. The nine-case rubric was unchanged; requests now use the compact
projection and are not claimed identical to older prompts. The original baseline
hash remains intact. No model promotion, personal-record test fixture, schema
migration or data rewrite occurred. Local reports are under
outputs/pplul-real-compact-20261027, outputs/agent-quality-pplul-context-20261027
and outputs/interventions-pplul-context-20261027.
