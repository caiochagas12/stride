# Release verification record

This report describes the local portfolio export prepared on 2026-12-14. The export has an independent root commit and no remote. The original private repository and operational installation were left untouched.

## Results

- Export inventory: 323 tracked paths. The repository content checker passed for these indexed files.
- Python suite: 501 tests were run from an archive extraction of the export with the existing Python 3.15 environment. The first run exposed missing frontend compiler packages in the extraction. After copying the exact locked TypeScript 5.9.3 and Node types 22.19.19 packages into ignored temporary validation files, the suite was rerun. This does not prove a clean dependency installation.
- Frontend behavior suite: all 85 tests passed when the existing Node.js runtime ran the project test script directly against the export and temporary TypeScript package. The `pnpm run` route remained blocked by the package-manager symlink restriction.
- Background image: source and CC0 1.0 terms are recorded in [asset credits](ASSETS.md). The distributed JPEG has no reported format tags or EXIF marker and matches the documented SHA-256.
- Personal environment files, local databases, and the original Git history are absent from the export.

## Blocked checks

- A fresh Git clone could not be created. Git for Windows returned `NtCreateDirectoryObject` access denied. A `git archive` extraction was used for source validation; it is not a clone.
- A clean Python dependency install could not reach PyPI because DNS resolution failed. A frozen pnpm install could not create a project symlink because Windows returned `EPERM`.
- The local Node.js runtime was 24.20.0, while the CI workflow pins 24.22.1. DNS prevented installing the CI-pinned runtime for this run.
- Typecheck, production build, E2E, PWA, and offline-shell checks were not completed against this export because the full frontend dependency installation was blocked.
- Gitleaks reports from the preceding candidate scans were empty, but Gitleaks is not installed in this session, so the final new Git history was not rescanned with that tool.
- No current browser screenshots or demonstration video were produced. The older notes referred to a 2 minute 31 second WebM, but that file was absent from the archived candidate and validation workspace.

## Limits

The Python suite used the host's existing environment and exact temporary frontend packages, not a clean install. It exercises synthetic records and controlled model behavior. It does not establish real Ollama model quality, medical correctness, or physical iPhone behavior. A successful install and all blocked gates on a machine with available package registries and permitted Git/PNPM operations remain required before publication.
