# Clean setup and portfolio recording

Use a separate clone with synthetic records. Do not copy a personal database,
virtual environment, `node_modules`, build output, or local access settings.

## Create a clean local clone

Use Python 3.15.0, Node.js 24.22.1, pnpm 11.25.0, and installed Google Chrome.
Run this command from the repository root. It creates an isolated checkout
inside the ignored `.test-tmp` directory.

```powershell
git clone --no-hardlinks . .test-tmp/stride-clean
Set-Location .test-tmp/stride-clean
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend build
```

Before starting the app, `fitness.db` must not exist. A new virtual environment
must have `include-system-site-packages = false` in `.venv/pyvenv.cfg`.
Shared runtimes and package download caches are fine. Project environments and
records must be new. This checks a clean project install on the same computer,
not a fresh operating system or a second physical machine.

## Verify the installation

Run these commands from the clone root. Node.js must be on PATH because the
Python contract tests compile and run the real frontend parser.

```powershell
New-Item -ItemType Directory -Force .test-tmp | Out-Null
$env:TEMP = (Resolve-Path .test-tmp).Path
$env:TMP = $env:TEMP
.\.venv\Scripts\python.exe scripts/check_repository_content.py
.\.venv\Scripts\python.exe scripts/generate_tracker_contract.py --check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
pnpm --dir frontend test
pnpm --dir frontend test:offline-shell
pnpm --dir frontend test:pwa
node frontend/scripts/test-e2e.mjs
```

The browser check creates its own database and browser profile. It verifies
registration, exact API/SQLite values, reload, controlled model failure and
recovery, approval, and offline synchronization. It keeps evidence under
`.verification-runs` and removes the disposable database and browser profile.
It must not create a personal `fitness.db` in the clone root.

## Record the same checked flow

Install Playwright's video encoder once, then run the existing check in recording
mode. The normal test has no caption pauses or video recording.

```powershell
node frontend/node_modules/playwright-core/cli.js install ffmpeg
node frontend/scripts/test-e2e.mjs --record-demo
```

The recording uses Chrome at a 430 × 932 mobile viewport. English captions pause
at each verified checkpoint. The output includes
`evidence/stride-portfolio-demo.webm`, screenshots, and JSON persistence reports.
A success result is printed only after the checks pass. A failed run is not a
completed demonstration.

The story follows a local draft, saved sets after reload, an unavailable model,
recovery with a checked correction, a pending proposal with supporting records,
explicit approval, and structured recording synchronized from offline storage.

The captions identify synthetic data and a controlled model. Do not present this
as a real Ollama quality evaluation, a speed benchmark, or a physical iPhone
recording. No account information or personal workout history is needed.

Review the video and screenshots locally before distribution. This command does
not upload the recording or expose the application to the public internet.

## Reviewed portfolio media

The checked synthetic run is included with this candidate:

- [Active workout](assets/portfolio-demo/active-workout-synthetic.png)
- [Workout history](assets/portfolio-demo/workout-history-synthetic.png)
- [Recorded workout details](assets/portfolio-demo/recording-detail-synthetic.png)
- [Full 2 minute 25 second demo](assets/portfolio-demo/stride-portfolio-demo.webm)

The recorded workout and screenshots are from the automated disposable fixture. They are not examples of personal workout history or a real model recommendation. Review [the validation record](VALIDATION.md) for the exact checks and limitations.

The local release candidate has no public repository URL. After its owner
creates and approves a public repository, replace the local clone command with
that repository's HTTPS clone URL.
