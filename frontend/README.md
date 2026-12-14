# Stride frontend

React, TypeScript and Vite interface for the local Fitness Agent.
The backend serves the production build at `http://127.0.0.1:8766/`.
See the [project README](../README.md) for setup, architecture and limitations.

## Development

Run these commands in this directory with the backend on port 8766:

```powershell
pnpm install
pnpm dev
pnpm typecheck
pnpm test
pnpm build
```

Vite uses port 5174 and proxies `/api` to the Python backend. The browser keeps
drafts, pending submissions and an offline cache; SQLite stores confirmed records.
Do not clear browser data while submissions are pending.

`src/generated/tracker-contract.ts` is generated from Python. Update it with
`scripts/generate_tracker_contract.py` from the project root, rather than editing it.
