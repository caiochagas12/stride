# Architecture

Stride keeps workout recording independent of model availability. The frontend
collects structured data. Python validates and persists it, then processes agent
work separately.

```mermaid
flowchart LR
    UI[React interface] -->|Structured commands| API[FastAPI]
    UI -->|Draft and outbox| Browser[Browser storage]
    API --> Store[SQLite]
    Store --> Worker[Analysis worker]
    Worker -->|Bounded requests| Model[Local Ollama]
    Model --> Validate[Python validation]
    Validate --> Proposals[Pending proposals]
    Proposals -->|Explicit approval| API
    Worker --> Events[Persisted events]
    Events -->|SSE| UI
```

## Transport and persistence

[`api.py`](../../fitness_agent/api.py) owns HTTP routes and application lifecycle.
[`api_service.py`](../../fitness_agent/api_service.py) coordinates application
operations. [`tracker_storage.py`](../../fitness_agent/tracker_storage.py)
persists routines and sessions in the same SQLite database that the agent reads.
[`storage.py`](../../fitness_agent/storage.py) owns the original workout schema,
validation, and explicit imports.

Completed sessions and planned targets remain different data. Approval updates
planning rather than rewriting performed sets. The `/api/state` models live in
[`tracker_contract.py`](../../fitness_agent/tracker_contract.py). A generator
produces TypeScript types, limits, and a response schema. API results and the
offline cache share a frontend parser. This does not cover every agent endpoint.

## Recording without a connection

The browser stores unfinished workouts and a submission outbox. A queued workout
retains its request identity during retries. The server checks repeated requests,
and the outbox removes an entry only after a valid response confirms its identity.

The service worker caches interface files. API responses and writes bypass that
cache. An initial online visit prepares the offline interface. Synchronization
runs while the app is open or when reopened. The cache does not run Python or
the model offline.

## Queries and analysis

[`tools.py`](../../fitness_agent/tools.py) and
[`progression.py`](../../fitness_agent/progression.py) query and compare records.
Code enforces origin and date bounds. Different load conventions remain separate.

[`agent.py`](../../fitness_agent/agent.py) coordinates model requests and read-only
tools. [`verified_answer.py`](../../fitness_agent/verified_answer.py) builds the
verified conversation's final facts instead of presenting arbitrary model prose.

Each query reads the latest confirmed profile once. Its goal and profile version
stay fixed throughout the query. The next query observes newly confirmed data.
This is not an atomic snapshot of every database read. Simulated queries do not
read the personal profile.

[`analysis.py`](../../fitness_agent/analysis.py) handles durable analysis jobs.
[`coach_review.py`](../../fitness_agent/coach_review.py) validates broader changes.
[`review_protocol.py`](../../fitness_agent/review_protocol.py) limits reason and
uncertainty codes to supplied evidence. Validation errors can be returned for a
bounded correction attempt. Repeated failure requires attention.

Automatic weekly reviews start once the saved sessions cover the active plan
within a Monday-to-Sunday week in UTC-3. The schedule supplies required routine
occurrences; without a schedule, each saved routine is required once. Repeating
one routine does not replace another. Future and simulated sessions do not count.
The worker checks once a minute while running and catches up after a restart.
It does not wake a powered-off computer. Saving a session is the completion
signal; it does not prove that every prescribed set was performed.

## Approval and observability

Analyses retain the profile version and source evidence used for a proposal.
Approval checks its source and plan. Stale proposals are not applied. Reversal
uses stored before-and-after planning and preserves execution history.

[`analysis_events.py`](../../fitness_agent/analysis_events.py) stores bounded
execution events and streams them through SSE. The browser reconnects using a
cursor and refreshes confirmed state. Events describe executed stages, not
invented percentages or private model reasoning.

## Local access boundary

The backend binds to loopback, validates the allowed host, and requires an
instance token for writes. An explicitly configured private-network hostname can
support another device. Personal network settings do not belong in the repository.

These boundaries support a local application. They are not multi-user
authentication or tenant isolation. See the [roadmap](ROADMAP.md) before a public
deployment.
