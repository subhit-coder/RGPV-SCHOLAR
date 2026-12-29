# PDF extraction and OCR · Module 8

## Goal and scope

Turn a validated private upload into page-level evidence that an administrator can inspect. A scan can look complete on screen while returning no selectable text. A PDF can also contain both kinds of pages. The worker chooses a method per page, keeps the original page positions and leaves the document unpublished.

**Input** — a completed [upload ticket](STORAGE.md), matching private PDF, draft version and queued extraction job. The two AIML pilot references contain metadata only and have no PDFs to process.

**Output** — raw text, cleaned text and an OCR flag for every page keyed by revision UUID and one-based page number. The job reports the uploaded page count. The audit event includes the attempt, job ID, page count and number of OCR pages. Supplied titles and rights references stay attached to the original record. Embedded PDF tags do not establish academic metadata.

## Setup and manual checks

Use the [locked installation](../README.md#run-locally-on-windows) and a provisioned [development database](SUPABASE.md) with [Storage](STORAGE.md). The current Windows checkout is configured. The worker requires `0006_extraction`. The [review workflow](REVIEW.md) added by `0007_review` marks the extraction job `completed` upon document approval. Serving the API and running the worker use different database credentials.

From the repository root, run the following checks in PowerShell. The first command inside `backend` downloads missing language packs. Omit `--install` to verify existing files offline.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.extraction.languages --install
.\.venv\Scripts\python.exe -m pytest -q tests/test_extraction.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0005_storage:0006_extraction --sql
Pop-Location
.\scripts\supabase-dev.ps1 -Action WorkerCheck
```

Expect both models to verify, all targeted tests to pass, an offline SQL preview and a successful worker login and bucket check. Without the packs, the three tests that run the actual OCR engine skip. CI installs them before running the suite.

[Language setup](../backend/app/extraction/languages.py) pins [Tesseract fast model data](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd) for English and Hindi by commit and SHA-256. Files live under `.tools/tessdata`. Set the optional process variable `SCHOLAR_TESSDATA` to an absolute directory to override it before installation and worker startup. A mismatched existing file stops verification. Check the source and isolate the damaged file before reinstalling. See [PyMuPDF language data setup](https://pymupdf.readthedocs.io/en/latest/installation.html#tesseract).

The [Windows launcher](../scripts/supabase-dev.ps1) uses `%LOCALAPPDATA%\RGPV-Scholar-AI\development-worker.clixml` with a DPAPI-protected password. The migration runner provisions the login once. Reapplying the revision does not rotate a missing credential. For direct execution from `backend`, inject the four database process variables in [the example](../.env.example) using `scholar_worker` or `scholar_worker.<project-ref>` for the pooler, plus the same project's server-only `SUPABASE_STORAGE_KEY`. Use `python -m app.extraction.worker --check`. Never enter credentials in a URL or command line.

| Action from the repository root | Effect |
| --- | --- |
| `.\scripts\supabase-dev.ps1 -Action WorkerCheck` | Check login, private bucket and models without claiming a job. |
| `.\scripts\supabase-dev.ps1 -Action ExtractOnce` | Take at most one ready job. An empty queue returns `idle`. This can write real draft pages. |
| `.\scripts\supabase-dev.ps1 -Action Worker` | Poll every five seconds while idle, in a dedicated terminal. Stop with Ctrl+C. |
| `.\scripts\supabase-dev.ps1 -Action VerifyExtraction` | Development integration exercise with one temporary generated PDF, targeted job and rolled-back test identities. |

For the integration exercise, expect a successful upload, private download, duplicate conflict, lease checks, retry, digital and scanned text, access denial, removal and rollback confirmations. The [verifier](../backend/app/db/verify_extraction.py) uses [the Storage fixture](../backend/app/db/verify_storage.py), overrides the HTTP identity dependency and switches database roles inside a transaction. The separate WorkerCheck uses the real worker login. If cleanup reports an error, reconcile only the confirmed test UUID. Never clear the bucket.

To inspect the [API](API_DOCUMENTATION.md#document-processing), run `.\scripts\supabase-dev.ps1 -Action Serve` and open [Swagger UI](http://127.0.0.1:8000/docs). Try GET `/v1/admin/ingestion-jobs`. Expect 401 without a session and 403 as a student. With an authorized admin and an approved test upload, filter by the version ID, run ExtractOnce, then check the pages and compare against the original. A successful job reaches `review_required`. A retry at that point returns 409. No permanent admin was assigned during verification.

## How it works

1. [The worker](../backend/app/extraction/worker.py) calls `claim` in a short transaction. It obtains an expiring lease, expected checksum, size, page count and server-selected ticket ID. The client cannot select a bucket path.
2. `process_one` checks the bucket and [downloads the verified bytes](../backend/app/storage/client.py). These network and OCR operations run outside the job transactions. A separate process lets the API return after upload while the queue survives a restart.
3. `extract` sends bytes through stdin to [parse_pdf.py](../backend/app/extraction/parse_pdf.py). Its child environment excludes database and Storage variables. No page bytes are sent to an OCR provider. The parser rejects repaired, encrypted, oversized or unreadable input.
4. `read_page` tries selectable text first. The worker requests [PyMuPDF OCR](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_textpage_ocr) for an image or drawing without legible text, excessive replacement characters, or a bitmap covering at least 20% of the page. Full OCR handles scans. Partial OCR preserves selectable text alongside a large image. Small graphics, broken font mappings and unusual layouts may escape detection.
5. `clean` normalizes Unicode to NFC, line endings, trailing spaces and repeated blank lines. The raw copy retains extracted formatting except NUL characters. A blank page stays in position if another page is readable. Raw and cleaned results may contain OCR mistakes.
6. The parent checks the output structure and page sequence. [The database functions](../backend/alembic/versions/0006_extraction.sql) recheck eligibility, the attempt and the full batch before insertion. A single transaction saves all pages, updates the job and appends the audit record. [Admin routes](../backend/app/api/extraction.py) expose paginated results with no caching.

## Leases and retries

| Transition | Rule |
| --- | --- |
| `queued` → `running` | Claim the oldest eligible draft, skipping locked rows. Increment the attempt and set a ten-minute lease. |
| `running` → `queued` | Delay a transient failure by 30 seconds after attempt 1 or 60 seconds after attempt 2. |
| `running` → `running` | Reclaim an expired lease with a new attempt number if attempts remain. A late response from the previous process is stale. |
| `running` → `failed` | Stop on an invalid input, an exhausted failure or an expired final attempt found by a later poll. |
| `failed` → `queued` | An authenticated admin can retry an unpublished draft with no saved pages. Record the actor and keep the attempt counter. |
| `running` → `review_required` | Save the complete result. Further extraction cannot overwrite these pages. |

[PostgreSQL row locking](https://www.postgresql.org/docs/17/sql-select.html#SQL-FOR-UPDATE-SHARE) lets competing workers skip a locked candidate. The lease covers work after the claim transaction ends. The attempt number prevents an old process from writing after another takes over. Up to three attempts run automatically. A later manual retry after exhaustion grants one additional attempt per admin action. Database outages can leave a running lease until expiry.

## Troubleshooting and limits

| Status or code | Check |
| --- | --- |
| `idle` | Check the upload completed, its version is a draft and the next retry time has passed. |
| `storage_error` | Check private bucket settings, project, key, MIME, size and digest. Do not disable verification. |
| `ocr_unavailable`, `ocr_error` | Check language files, run WorkerCheck and test a generated image before retrying. |
| `worker_error`, `parser_timeout`, `lease_expired` | Check interpreter, resources, process interruptions and database health. The parser timeout is 300 seconds. |
| `invalid_pdf`, `no_text`, `invalid_pages` | Inspect the permitted source, page count, scan quality and password protection. Corrected bytes require a new upload. |
| `render_limit`, `text_limit` | The OCR render target is at most 12 megapixels and 10,000 pixels on either axis, at 90–240 DPI. The worker limits each text field to 200,000 characters and total serialized output to 8 MiB. |
| `stale` | Another attempt owns the job or its lease expired. Check the latest state before taking action. |

Only Storage failures, OCR engine errors, parser timeouts and worker errors receive automatic delayed retries. Never print raw page data or credentials to investigate failures. The 6 MiB input limit and 500-page ceiling do not guarantee every PDF finishes within the time budget. A disposable interpreter still needs production OS isolation and resource enforcement. See [security boundaries](SECURITY.md#extraction-and-page-access).

## What the tests establish

The [offline tests](../backend/tests/test_extraction.py) include generated digital, blank, mixed, Hindi and English pages. The Hindi test compares characters after removing spaces. The observed OCR output merged words. The live temporary PDF used a selectable English first page and an image-only English second page. Tests covered simulated expiry and a second claim on an active job. No representative academic dataset or sustained concurrency benchmark was used. Equations, tables, handwriting, diagrams, multi-column order and mixed scripts require human comparison with the source.

A dedicated external queue could be evaluated as volume grows. The existing PostgreSQL queue lets upload completion and job creation commit together. Running OCR on every page would increase processing time and risk changing correct selectable text. Neither extraction nor a high-quality scan establishes publication rights.

## Interview practice

1. Why does a page reference need both a version ID and a page number?
2. What could go wrong if a worker checked only the job ID after its lease expired?
3. Why should the database transaction end before downloading the PDF and running OCR?

**Exercise** — Extend the generated two-page fixture locally with a blank middle page. Assert that the scan is now on page 3, page 2 still exists and only page 3 used OCR. Explain how dropping page 2 would affect a citation. Use only generated content and run the offline tests.
