# Recording techniques and cardio

## Use in Stride

Open a workout. Before the working sets of each exercise, Warm-up and Preparation sets each offer Not recorded, Done and Not done. They are self-reported signals, without load, repetitions or a new strength set. A missing answer is unknown, never false. Starting a new workout never copies a previous completion signal.

Previous detailed warm-up and drop records remain intact and visible in history. The new-session UI no longer asks users to classify individual set rows as warm-ups or drops. Different working loads remain ordinary recorded sets unless a historical explicit classification already exists.

Choose + Superset, then select the partner exercise by name. The interface shows the partner names instead of internal group identifiers. Remove superset unlinks the exercise and clears any resulting single-member group. Combinations can also be saved in a routine. Complete the component exercises in the order actually performed. The timer waits for the corresponding work round across the group. Warm-ups do not start it. Consecutive drop stages share one work round, with rest after the chain is completed.

At the end of the workout, choose Add cardio. Enter activity and duration in minutes. Distance in km, speed in km/h and incline in percent are optional. Decimal inputs accept comma or point. Unknown fields stay absent. Cardio is attached to the workout; a standalone cardio-only workout is not included in this increment.

Classification, grouping and cardio survive local draft recovery, offline submission, synchronization, history and editing. Saving an old session keeps its metadata. Copy workout includes the new fields.

## Calculation boundaries

Warm-ups are preserved but excluded from strength work totals and progression. Drop stages count as recorded work entries, not equivalent normal sets. Charts distinguish special technique contexts. The agent treats drop sets and supersets as unsuitable for ordinary automatic numeric progression and marks target follow-up inconclusive rather than inventing equivalence. Technique classifications and cardio are included in the review context.

Cardio is excluded from strength set/repetition/load totals. No calories, recovery or health effects are inferred. AI plan changes still require explicit approval.

## Persistence

SQLite stores legacy detailed set classifications and supersets, structured cardio, and nullable warmup_done/preparation_done columns on each performed exercise. Explicit false remains distinct from null (unknown). Initialization performs the additive migration transactionally and can repeat safely. Legacy JSON omits default classifications and empty cardio. Existing records are not reclassified from notes.

## Verification

The Python suite covers migration, CLI/API persistence, edits, invalid requests and calculation boundaries with disposable databases. Frontend tests cover draft/cache/outbox preservation, totals, exports and timer rounds. The existing browser runner additionally records done/not-done/unknown preparation signals, a superset and cardio through the actual form, reloads the draft, submits offline, synchronizes once and checks SQLite after reload.

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run from frontend with Node on PATH:

```powershell
node scripts/test-training.mjs
node scripts/test-e2e.mjs
```

Browser checks use installed Chrome and synthetic model responses in an isolated instance. They do not verify a physical iPhone or real Ollama interpretation.

## Last-session load reference

When no approved target exists, a workout displays the highest working-set load
and date from the latest real session of the same recognized exercise, across
all routines. Load conventions must match; unknown or incompatible conventions
are excluded. A different planned set count does not prevent this reference.
The label is `Last session`, not `Approved target`, and execution fields remain
empty. Approved targets always take precedence. This derived reference does not
rewrite stored routines or history. Ambiguous exercise matches and special
techniques remain excluded from this fallback.

## Agent context

Recorded preparation signals are available through history queries and the saved analysis context, identified by exercise. They do not change totals or authorize a progression. They do not establish readiness, fatigue or a safe load. Missing signals are not evidence that preparation was skipped. This increment supplies context; it does not implement automatic warm-up prescriptions or change a routine without approval.
