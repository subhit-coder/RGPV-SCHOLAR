# Containers and release checks

These files package the current application; they do not publish it or turn unreviewed catalog material into student-visible data. Docker Engine or Docker Desktop with a recent Compose v2 plugin is required. The image build requires access to selected base image and package registries. Base images are pinned by digest. Record and verify the resulting application image digests before an approved rollout; local tags are not immutable release identifiers.

## Local packaging smoke test (no credentials)

From the repository root:

```bash
docker compose -f compose.yml config --quiet
docker compose -f compose.yml up --build --wait --wait-timeout 120
curl -fsS http://127.0.0.1:8080/health/live
curl -i http://127.0.0.1:8080/health/ready
docker compose -f compose.yml down
```

Open `http://127.0.0.1:8080/` while the stack is up. `/health/live` should return 200 and `/health/ready` should return 503 **until** the database is configured. The frontend and its SPA deep links are served by nginx. The browser uses the same origin for `/v1/` and the two health endpoints; it receives neither a Supabase credential nor a private provider URL. FastAPI has no published host port. Both containers run as non-root with a read-only root filesystem, no capabilities, and bounded temporary storage. The browser endpoint is bound to loopback only.

Do not expose the default development profile to the internet. For an approved staging run keep the loopback binding and add a separately approved HTTPS reverse proxy. Its externally visible origin must match `SCHOLAR_WEB_ORIGIN`; set `SCHOLAR_APP_ENV=staging`. The proxy must bound request size and time, preserve the browser Origin header, avoid logging credentials or bodies and prevent access to internal FastAPI routes. Test this on the staging host before release.

## Optional Supabase and workers

Use separate external env files outside this checkout, shared directories and OneDrive. Limit permissions on them. The API env file uses `scholar_api` with the URL host and the full login name (including the project suffix if using its Session pooler), its database password, the matching publishable Auth key and, when approved, a server-only Storage key. Never use a database owner login or include secrets in a frontend build, repository file, image, URL, or support message. Set the Compose inputs in the calling shell:

- `SCHOLAR_API_ENV_FILE`: external env-file path for the API.
- `SCHOLAR_CA_FILE`: exact target project's CA certificate, readable by the backend container.
- `SCHOLAR_ASSETS_DIR`: directory with `tessdata`, `embeddings` and `rag` subdirectories, installed and verified using the existing backend model tooling. Mount only these reviewed model assets. No data or credentials belong under that directory.
- `SCHOLAR_WEB_ORIGIN`: browser origin without a trailing slash. Use `http://127.0.0.1:8080` for this local example; use HTTPS in staging.
- `SCHOLAR_EXTRACTION_ENV_FILE` and `SCHOLAR_INDEX_ENV_FILE`: external worker-specific env-file paths. Both use the existing restricted `scholar_worker` database role. Only extraction requires the applicable Storage key; indexing should not receive it. Neither requires the API database password.

After approved migrations and private bucket setup, start the API and web without workers:

```bash
docker compose -f compose.yml -f compose.supabase.yml up --build --wait
curl -fsS http://127.0.0.1:8080/health/ready
```

Readiness checks for the application’s required database views, not just TCP or SQL connectivity. A reachable database on an older schema may still return HTTP 503. Check the migration and restricted role grants before treating that as a networking issue.

Then explicitly verify the extraction and indexing workers with the `--check` commands; these do not claim jobs:

```bash
docker compose -f compose.yml -f compose.supabase.yml -f compose.workers.yml --profile workers run --rm extraction python -m app.extraction.worker --check
docker compose -f compose.yml -f compose.supabase.yml -f compose.workers.yml --profile workers run --rm indexing python -m app.indexing.worker --check
```

Use the same file list and `--profile workers up -d` to process approved work after reviewing the results. The usual no-credentials configuration does not start either worker and never runs migrations. See [database migration](DATABASE_SCHEMA.md), [Storage](STORAGE.md), [extraction](EXTRACTION.md), [indexing](INDEXING.md) and [answers](ANSWERS.md) for their separate checks. Do not copy real PDFs or any credentials into the image build context.

## CI and approval gates

The GitHub workflow has read-only repository permission and no deploy credentials. Pull requests exercise locked backend checks without cloud tests, frontend lint/unit/build and Chromium tests, and a no-credentials Docker Compose smoke run. Configure branch rules to require the three job checks before merging; committed workflows do not create branch rules.

For the manual evidence-only gate, configure the `release-approval` GitHub Environment with required reviewers, self-approval disabled where available, and a default-branch-only deployment policy **before using the gate**. Without that configuration, the workflow is not an independent human-approval control. Dispatch on the default branch with the exact reviewed commit SHA. The gate depends on all three checks and records the commit and test outcome. It does not publish registry artifacts, deploy to hosting, run database migrations, activate accounts, or verify production readiness. GitHub may display an Environment deployment record for the approval job; that record is not a deployed application.

Staging validation with real environment-specific secrets, external signup delivery, an authorized source pilot, content review, monitoring, an approved rollback target and signed-off UAT remain separate checks. Production deployment still requires separate owner approval and is not triggered by merge or this workflow.
