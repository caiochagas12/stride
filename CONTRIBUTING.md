# Contributing to Stride

Keep changes small enough that another developer can explain and verify them.
Preserve completed workout records, existing CLI commands, and the distinction
between real and simulated data.

## Make a focused change

1. Read the affected code and its callers.
2. State the intended behavior and the check that proves it.
3. Create a descriptive branch, such as `fix/progress-control-overflow`.
4. Implement the smallest complete change, with related tests and documentation.
5. Review the diff and verify the affected behavior.
6. Open a pull request describing the problem, resulting behavior, and validation.

Use temporary databases and synthetic fixtures. Do not test by editing personal
workouts or applying proposals to an active personal plan.

## Choose checks by impact

| Change | Verification |
|---|---|
| Colors, spacing, borders, or typography | Build and inspect the affected interface. Do not run Python tests solely for CSS. |
| Forms, navigation, or React state | TypeScript, relevant frontend tests, and the affected user flow. |
| Backend behavior or persistence | Tests for changed modules and consumers with disposable SQLite. |
| Shared date, origin, storage, or validation rules | Complete suite and relevant integration behavior. |
| Documentation | Commands, links, and consistency with source. |

The [README](README.md#verify-a-change) lists the commands. Simulated backend
tests do not establish real-model quality. Desktop emulation does not prove
behavior on a physical iPhone.

After changing tracker transport models, regenerate
`frontend/src/generated/tracker-contract.ts` with
`scripts/generate_tracker_contract.py`. Never edit generated types manually.

## Write useful commits

Use `<type>(<scope>): <description>` for subjects. Describe the observable change
in the imperative mood. Common types are `feat`, `fix`, `test`, `docs`,
`refactor`, and `chore`.

```text
feat(agent): include the confirmed goal in every query
fix(progress): contain horizontal overflow in form controls
test(agent): reject unsupported availability changes
docs(readme): document local setup and verification
```

Keep unrelated work in separate commits. A baseline import describes the existing
project honestly. Do not fabricate earlier commits, backdate work, or create
artificial activity.

Before committing, inspect the staged files:

```powershell
git diff --cached --stat
git diff --cached --check
git status --short
.\.venv\Scripts\python.exe scripts/check_repository_content.py
```

Do not stage credentials, personal databases, backups, private network settings,
personal training exports, or diagnostic artifacts containing user information.
Review individual files instead of assuming ignore rules catch every sensitive
value. Preserve third-party attribution when changing assets.
The repository check examines the Git index and blocks known local-data paths
and credential patterns. It is a guardrail, not a universal secret detector.

## Explain a pull request

Lead with the problem and resulting behavior. Include checks and their limits.
Link evidence with synthetic records only. If a check could not run, say so.
A build or successful HTTP status does not prove persistence, model quality,
or deployment.
