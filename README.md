# Stride Fitness Agent

A local workout tracker with a Python agent that reads training records,
checks proposed changes, and keeps approval with the user.

Stride combines React, FastAPI, SQLite, and a local Ollama model. Saving a
workout does not depend on a model response.

## Engineering case study

**Problem.** Workout records must remain available and accurate even when a local language model is unavailable, produces an invalid proposal, or loses its connection.

**Design.** React submits structured workout commands to FastAPI. Python validates and persists the records in SQLite before model-dependent analysis. An offline outbox retains stable request identities. Persisted analysis events support SSE recovery, and proposed planning changes require explicit approval against the recorded source state.

```mermaid
flowchart LR
  UI[Workout entry] --> API[Validate command]
  UI --> Q[Offline outbox]
  Q --> API
  API --> DB[(Persisted records)]
  DB --> W[Analysis worker]
  W --> M[Local model]
  M --> V[Deterministic validation]
  V --> P[Pending proposal]
  P -->|User approves| PLAN[Future planning]
```

**Verification.** The repository provides a reproducible browser/API/SQLite check covering recording, reload, simulated model failure, recovery, approval, and offline synchronization. See the [portfolio demonstration guide](docs/public/PORTFOLIO_DEMO.md) for commands and recording instructions.

**Trade-offs.** This is a local single-user application, not a public multi-tenant service. Controlled model responses exercise defined failure paths; they do not establish real-model accuracy or clinical correctness.

## Features

- Per-set load, repetitions, and optional reps in reserve (RIR).
- Local drafts and an offline submission queue with stable request identities.
- Body measurements and exercise progression grouped by load convention.
- Analysis stages, bounded correction attempts, and recovery over SSE.
- Training proposals that require approval before changing future planning.
- Verified record queries with the confirmed goal and profile version.
- An installable web interface with a service worker cache.

A fresh checkout starts with an empty database and no personal routine. The
repository contains application code and synthetic test fixtures.

## Run locally

The development environment has been checked with Python **3.15.0**, Node.js
**24.20.0**, and pnpm **11.25.0**. Dependencies are pinned in
[`requirements-lock.txt`](requirements-lock.txt) and
[`frontend/pnpm-lock.yaml`](frontend/pnpm-lock.yaml).

From the repository root on Windows PowerShell:

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
Set-Location frontend
pnpm install --frozen-lockfile
pnpm build
Set-Location ..
.\.venv\Scripts\python.exe -m fitness_agent serve --port 8766 --no-browser
```

Open `http://127.0.0.1:8766/`. FastAPI initializes the local database on startup.
API documentation is available at `http://127.0.0.1:8766/docs`.

For model-based analyses, install Ollama and prepare the current backend model:

```powershell
ollama pull qwen3:4b
ollama serve
```

If Ollama is already running, use that instance. The backend must remain running
to synchronize records. For frontend development, keep it on port 8766 and run
`pnpm dev` inside `frontend`. Vite uses port 5174 and proxies API requests.

## Verify a change

Select checks according to the behavior changed. Run frontend checks inside
`frontend`:

```powershell
pnpm typecheck
pnpm test
pnpm build
pnpm test:pwa
pnpm test:offline-shell
```

Run Python checks from the repository root. The complete suite also requires
Node.js on PATH and the installed frontend development dependencies. Its
contract test compiles and runs the actual TypeScript parser.

```powershell
New-Item -ItemType Directory -Force .test-tmp | Out-Null
$env:TEMP=(Resolve-Path .test-tmp).Path
$env:TMP=$env:TEMP
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/generate_tracker_contract.py --check
```

For isolated browser, API, and SQLite verification, install Google Chrome:

```powershell
node frontend/scripts/test-e2e.mjs
```

The command builds the frontend, opens a disposable browser profile, and checks
submission, reload, simulated model failure, recovery, and approval. It retains
evidence under `.verification-runs` and removes the disposable database. It uses
controlled model responses, not a real Ollama evaluation. Run it when nobody is
using the interface from the same checkout, because it rebuilds `frontend/dist`.

## Agent boundaries

Python calculates values and enforces origin, date, and load-convention filters.
The verified conversation formats retrieved facts in Python. Missing RIR stays
unknown; zero remains a recorded value. Without supporting records, the
verified conversation reports insufficient evidence.

The model selects validated options or proposes changes. Python checks those
proposals and can return errors for a bounded correction attempt. Approval
changes future planning and preserves executed sets. Changed source data or
profile versions can invalidate stale proposals.

These checks cover defined failure cases. They do not establish clinical
correctness, guarantee good model judgment, or recognize every natural-language
request. The legacy CLI `ask` command retains free-text behavior and does not
provide the verified conversation's factual guarantees.

## Project guide

- [Architecture and data flow](docs/public/ARCHITECTURE.md).
- [Roadmap and limitations](docs/public/ROADMAP.md).
- [Clean setup and portfolio recording](docs/public/PORTFOLIO_DEMO.md).
- [Stride engineering case study](docs/public/JHONY_PORTFOLIO.md).
- [Source provenance](docs/public/PROVENANCE.md).
- [AI use and evaluation limits](docs/public/AI_USAGE.md).
- [Asset credits](docs/public/ASSETS.md).
- [Release inventory](docs/public/RELEASE_INVENTORY.md).
- [Reproducible agent-quality evaluation](docs/public/AGENT_QUALITY.md).
- [Acompanhamento nutricional auditável](docs/public/NUTRITION.md).
- [Docker local, backup e restauração](docs/public/DOCKER.md).
- [Contributing and commit conventions](CONTRIBUTING.md).

The application and project documentation use the [MIT License](LICENSE).
Third-party files keep the notices that apply to their code and assets.

Personal databases, local access settings, backups, and historical local reports
are excluded from version control. Repository-facing documentation lives in
`docs/public`. This is a local application, not a public multi-user service.
Keep access private until authentication and user isolation exist.
