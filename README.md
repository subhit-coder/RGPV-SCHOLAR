# RGPV Scholar AI

Independent academic project for RGPV students. No university endorsement is implied.

**Module 20** adds the [AI Tutor and source viewer](docs/CHAT_UI.md). After [sign-in](docs/STUDENT_AUTH.md), choose a published syllabus from the [dashboard](docs/DASHBOARD.md) and select **Ask AI Tutor**. Open [AI Tutor](http://127.0.0.1:5173/chat) to resume a saved chat. The [AIML semester 5 pilot](docs/CATALOG.md) has two private references. New chats require a published syllabus, so the current pilot will show an empty catalog.

The checkout also includes the **PYQ Explorer** and **Photo Solver** screens. See the [Module 21 verification guide](docs/STUDY_UI.md) to try them with synthetic data without publishing a syllabus or connecting to Supabase.

New student email delivery remains unverified. See [development email setup](emails/README.md) before testing delivery outside the Supabase organization.

## Open the frontend on Windows

From the project root, use Node.js 24.15+ in the 24.x line or Node.js 26.x. The first install requires npm registry access.

```powershell
Set-Location frontend
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

Open [RGPV Scholar AI](http://127.0.0.1:5173/). The public overview needs no credentials. For [sign-in](http://127.0.0.1:5173/login), use `.\scripts\supabase-dev.ps1 -Action Serve` from another terminal in the repository root after [development Auth setup](docs/AUTH.md#development-setup). The [service status page](http://127.0.0.1:5173/status) reports FastAPI liveness and database readiness separately. Neither check verifies that student content has been published. Stop each process with Ctrl+C.

## Connect a development database

Follow [Supabase development setup](docs/SUPABASE.md) to create the project and download its CA certificate. With the backend installed, run these commands from the repository root in Windows PowerShell.

```powershell
.\scripts\supabase-dev.ps1 -Action Check
.\scripts\supabase-dev.ps1 -Action AuthCheck
.\scripts\supabase-dev.ps1 -Action Serve
```

Setup checks a real SQL query before saving the migration credentials. On a new development project complete the approved migrations and AuthSetup **before Serve**. The current development project already has the restricted database login. Use `-Action Check` for readiness and `-Action AuthCheck` for the Auth configuration. A regular Uvicorn invocation does not load the Windows credential files.

## Run locally on Windows

Use PowerShell from the repository root. The tested interpreter is CPython 3.14.6 x64. The project accepts Python 3.14 patch releases. The local liveness endpoint and offline tests run without cloud credentials.

The current workspace already has the local tools and virtual environment. For a **fresh checkout**, install the pinned uv tool into the ignored tools directory and use the lockfile to create `backend/.venv`.

```powershell
python -VV
python -m pip install --only-binary=:all: --target .tools "uv==0.14.0"
.\.tools\bin\uv.exe sync --project backend --locked --no-build --link-mode copy
Push-Location backend
.\.venv\Scripts\python.exe -m app.extraction.languages --install
.\.venv\Scripts\python.exe -m app.indexing.assets --install
.\.venv\Scripts\python.exe -m app.rag.assets --install
Pop-Location
```

The last three Python commands install checksum-verified OCR data, the embedding model (about 135 MB) and the answer model (about 413 MB). Install them before the full development migration checks. No hosted model API key is required. On OneDrive, consider setting `SCHOLAR_RAG_DIR` to a local folder outside sync before installing and serving.

After development provisioning, use `.\scripts\supabase-dev.ps1 -Action WorkerCheck` for extraction and `.\scripts\supabase-dev.ps1 -Action IndexCheck` for indexing. Neither command claims a job. To process approved work, run `-Action Worker` and `-Action IndexWorker` in separate terminals. The API does not start workers automatically.

To run without the Windows credential helper, start from the repository root. The command keeps the current terminal occupied. Stop it with Ctrl+C. With no database settings, `/health/ready` returns HTTP 503 by design.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second PowerShell window, check the process and its API description.

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health/live
Invoke-RestMethod -Uri http://127.0.0.1:8000/openapi.json
```

Expect HTTP 200 and `{"status":"ok"}` for the first request. [Swagger UI](http://127.0.0.1:8000/docs) and [ReDoc](http://127.0.0.1:8000/redoc) are enabled for development and test. Rendering these pages in a browser may require access to external assets.

## Configuration

The default environment is `development`. An optional `.env` belongs beside this README. Process variables override file values. `APP_ENV` accepts `development`, `test`, `staging` or `production`. Database settings in `.env.example` form an optional group. Partial settings stop startup. Staging and production disable interactive documentation and OpenAPI. These flags alone do not prepare a deployment.

This directory may be synced by OneDrive. Git exclusions have no effect on cloud sync. Keep credentials and private academic documents outside synced folders. Use the Windows helper for development or inject process variables from a secret manager.

## Verify from the repository root

```powershell
Set-Location backend
..\.tools\bin\uv.exe sync --locked --no-build
..\.tools\bin\uv.exe run --locked ruff check .
..\.tools\bin\uv.exe run --locked ruff format --check .
..\.tools\bin\uv.exe run --locked python -m pytest -q
```

To test a new environment from a populated local wheel cache, run this from `backend`.

```powershell
..\.tools\bin\uv.exe run --locked --offline --isolated --no-build --link-mode copy python -m pytest -q
```

## Dependency maintenance

`backend/pyproject.toml` defines direct runtime and development dependencies. `backend/uv.lock` records resolved versions and package hashes. Keep both in Git. Use `--locked` for normal installation so a stale lock causes an error. For an intentional upgrade, review the package release notes, run `uv lock --upgrade-package <name>` from `backend` with the project-local uv executable, inspect the diff, sync and rerun the checks. The CI workflow has read-only repository permissions and no deployment step.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Cannot import `app` | Start inside `backend` with its own Python executable and the `--factory` flag. |
| Port 8000 is busy | Choose another loopback port and use it in both requests. |
| Unexpected documentation 404 | Check the process value of `APP_ENV`, then the root `.env`. |
| Settings validation error | Check spelling and allowed values against the example. Keep credentials out of screenshots and logs. |
| Locked sync fails | Verify Python 3.14, the tool version and the manifest/lock pair. Investigate differences before regenerating the lock. |

## Project records

- [Architecture and scope](docs/ARCHITECTURE.md)
- [Schema and migration runbook](docs/DATABASE_SCHEMA.md)
- [Authentication setup](docs/AUTH.md)
- [Academic catalog and AIML pilot](docs/CATALOG.md)
- [Admin uploads, API setup and verification](docs/ADMIN.md)
- [Official RGPV program inventory and coverage boundaries](docs/PROGRAM_COVERAGE.md)
- [Release runbook: staging, sign-off and pilot](docs/RELEASE_RUNBOOK.md)
- [Docker and CI verification](docs/CONTAINERS_CI.md)
- [Release evaluation and evidence gate](docs/RELEASE_EVALUATION.md)
- [Private document setup and verification](docs/STORAGE.md)
- [PDF extraction, OCR and retry guide](docs/EXTRACTION.md)
- [Review, exam verification and publication guide](docs/REVIEW.md)
- [Indexing setup, source selection and reindexing](docs/INDEXING.md)
- [Student search, reproducible evaluation and limitations](docs/RETRIEVAL.md)
- [Cited answers, local generation and evaluation](docs/ANSWERS.md)
- [Previous-year questions, session coverage and repeated questions](docs/PYQ.md)
- [Academic query routing](docs/ROUTING.md)
- [Private conversations](docs/CONVERSATIONS.md)
- [Image questions and confirmation](docs/VISION.md)
- [React setup, design system and browser tests](docs/FRONTEND.md)
- [Student sign-in, registration, recovery and session tests](docs/STUDENT_AUTH.md)
- [Development recovery callback](docs/AUTH.md#recovery-email-opened-in-the-browser)
- [Security boundaries](docs/SECURITY.md)
- [HTTP contract](docs/API_DOCUMENTATION.md)
- [Development log](docs/DEVELOPMENT_LOG.md)
- [Implementation checklist](TASKS.md)
- [Change history](CHANGELOG.md)
