# Roadmap and limitations

This roadmap separates implemented behavior from pending validation. It does
not promise a delivery date.

## Implemented

- Local nutrition reporting with audited daily corrections, seven-day coverage,
  comparable waist locations, resting-energy estimates and JSON export. No calorie
  prescriptions or generative numerical calculations. See [scope](NUTRITION.md).

- Structured routines and per-set recording through React and FastAPI.
- SQLite persistence with archived revisions and preserved completed sessions.
- Local drafts, an offline outbox, idempotent submission, and a cached interface.
- Body-measurement and exercise-progression charts.
- Verified record queries with a persistent confirmed goal and profile version.
- Background analysis, bounded correction attempts, recovery, and SSE events.
- Weekly review proposals with explicit approval or rejection.
- Generated tracker transport types and disposable browser, API, and SQLite tests.
- A web app manifest and installation assets.
- A clean-clone installation, build, automated checks and isolated
  browser/API/SQLite workflow were verified on 2026-10-27 for the then-current
  checkout. That historical result does not validate this portfolio export; see
  [current validation scope](VALIDATION.md).
- Earlier project notes referenced a 2:31 synthetic portfolio recording. The
  file was not present in this export, so no current video is included or claimed.

- A reproducible nine-scenario agent-quality runner with fixture-only, local-model
  and matched-report comparison modes. The first Qwen3 4B baseline passed seven
  cases, recorded one judgment failure and safely blocked one review. See
  [criteria and limits](AGENT_QUALITY.md).

- A six-scenario, four-week PPL-UL evaluation with 120 synthetic workouts, 30 real-model reviews and preserved disposable-data evidence. See [scope and findings](PPL_UL_EVALUATION.md).

## Validation still required

- Confirm SSE reconnection and safe-area placement on a physical iPhone. These
  checks were not explicitly included in the user's confirmation of workout flows.
- Evaluate real-model decisions and explanations against difficult histories.
  Passing deterministic checks does not establish good model judgment.

- Evaluate approved volume/rest interventions and investigate multieweek stagnation. Technical acceptance and numeric progression do not establish coaching efficacy.

## Future engineering work

- Extend typed contracts to remaining agent endpoints when consumers need them.
- Add PostgreSQL and data-preserving migrations when deployment requires them.
- Docker local com imagem reproduzível, banco persistente, backup e restauração.
  A instalação pessoal foi movida para o volume Docker em 29/10/2026, com cópias
  de segurança e comparação das tabelas antes e depois da mudança.
- Add authentication and user isolation before public multi-user access.
- Expand operational monitoring and delivery checks as deployment needs grow.

## Boundaries

The agent provides no clinical correctness guarantee. It cannot infer sleep,
pain, recovery, or execution technique from sets alone. Missing RIR is unknown,
and a single poor session does not establish a plateau.

Apple Health and Apple Watch integrations are not implemented. Offline logging
does not run the model on the phone. The backend and Ollama remain separate
processes on the host computer.

## Verified intervention alternatives

Observed stagnation, bounded volume/rest alternatives, program-bound evidence and
post-approval monitoring criteria are implemented. See
[intervention alternatives](INTERVENTION_OPTIONS.md) for eligibility and evidence.
Directed model checks demonstrate selection/refusal, not spontaneous clinical
judgment or causal efficacy. Human follow-up and competing-option evaluations remain pending.

## Product direction: JHONY for personal trainers

JHONY prepares evidence-backed training reviews for a professional to approve,
adjust or reject. Stride remains the recording and review interface.
See the [proposed trainer workflow](TRAINER_WORKFLOW.md).
This is a product proposal, not implemented multi-user functionality. Identity,
trainer/student permissions and data isolation precede a real multi-student pilot.
