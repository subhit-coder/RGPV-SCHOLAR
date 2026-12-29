# Private academic PDFs · Module 7

## Development scope

Only the designated uploader account can add new authorized syllabus, exam and notes PDFs. Admins can inspect and download registered files, but the admin role alone cannot upload. Each successful upload creates a draft revision with a rights reference, an audit event and a queued extraction job. The [Module 8 worker](EXTRACTION.md) processes this queue before [academic review and publication](REVIEW.md). The two AIML semester 5 pilot references remain metadata only. Permission evidence and a reviewer are still pending.

The private `scholar-academic` bucket accepts `application/pdf` up to 6 MiB (6,291,456 bytes). This is a project limit for small [standard uploads](https://supabase.com/docs/guides/storage/uploads/standard-uploads). Larger scanned papers may need resumable uploads later. The backend currently accepts 1–500 pages. Larger or complex files can be rejected during validation.

## Development setup

1. Install the locked dependencies from the project root. The existing Windows checkout is already configured. Use the [database and Auth setup](AUTH.md) on a fresh project.
2. In the same Supabase project, create a dedicated development [secret API key](https://supabase.com/docs/guides/api/api-keys). This is a high-privilege key that can bypass RLS. A separate key makes rotation easier. It still has project-wide privileges. Never prefix it with VITE, put it in a browser, commit it, or paste it into support chats.
3. Run the local masked prompt below. It checks Storage access and saves a Windows-protected credential outside the repository under `%LOCALAPPDATA%\RGPV-Scholar-AI\development-storage.clixml`. The launcher loads that key for StorageBucket, VerifyStorage, Serve, WorkerCheck, ExtractOnce, Worker and VerifyExtraction. For a hosted backend use a server-only secret manager and `SUPABASE_STORAGE_KEY`. Use distinct projects and credentials per environment.
4. After reviewing the target and obtaining migration and bucket approval, use the provisioning commands below. The existing development project already has the bucket and revisions through `0008_indexing`. An existing bucket with differing settings causes a failure. The command does not change its settings.

```powershell
.\.tools\bin\uv.exe sync --project backend --locked --no-build --link-mode copy
.\scripts\supabase-dev.ps1 -Action StorageSetup
.\scripts\supabase-dev.ps1 -Action StorageBucket
.\scripts\supabase-dev.ps1 -Action Migrate
```

The backend uses a [server-only Storage adapter](../backend/app/storage/client.py) pinned to the configured project's HTTPS origin. It follows no redirects, uses a fixed bucket and derives each object path from a generated UUID. There are no public links or signed URLs in API responses. The database login remains restricted. The Storage key is separate from the login and the publishable Auth key. If compromised, revoke the key in Supabase, replace the saved credential, restart the service and review access.

## Lifecycle and recovery

```mermaid
sequenceDiagram
    participant A as Admin
    participant F as FastAPI
    participant P as PostgreSQL
    participant S as Private Storage
    A->>F: Multipart PDF, title, kind and rights reference
    F->>P: Verify session and admin role
    F->>F: Bound request, inspect PDF and compute SHA-256
    F->>S: Verify privacy, MIME and bucket limits
    F->>P: Reserve the digest and metadata fingerprint
    P-->>F: New or resumable ticket UUID
    F->>S: Upload with overwrite disabled
    S-->>F: Read back object bytes for size and checksum verification
    F->>P: Confirm object metadata, register draft, queue job and audit
    P-->>F: Committed revision
    F-->>A: 201 with document and version IDs
```

- [Routes](../backend/app/api/documents.py) check authorization before consuming the file. The multipart parser accepts one file, at most five text fields, a 45-second body deadline, and 64 KiB of total overhead beyond the file cap. Actual streamed bytes are counted even when Content-Length is absent. Two upload slots per process bound concurrent work. The parser can spool large parts to temporary disk and closes them on exit.
- [Validation](../backend/app/storage/validation.py) checks filename, MIME type, PDF header and EOF marker. [The probe](../backend/app/storage/pdf_probe.py) runs PyMuPDF in a short-lived interpreter with a 15-second timeout and a minimal environment. It rejects protected or repaired documents, attachments, certain active features, excessive object counts and invalid page geometry. It does not extract text. See [PyMuPDF process guidance](https://pymupdf.readthedocs.io/en/latest/recipes-multiprocessing.html).
- [The service](../backend/app/storage/service.py) performs the Storage transfer between short database transactions. PostgreSQL and object storage cannot share a single atomic commit. A pending ticket allows a retry using the same bytes and metadata without overwriting an object. If the transfer already completed, the server verifies the existing bytes. A completed digest, or a pending digest supplied with conflicting metadata, returns 409. A SHA-256 match detects byte-identical copies. A rescan or re-encoding may have a different digest.
- [The repository](../backend/app/storage/repository.py) binds input to fixed commands. The [migration](../backend/alembic/versions/0005_storage.py) and [SQL](../backend/alembic/versions/0005_storage.sql) check the admin role at reservation and completion. The database reads provider metadata and verifies the private bucket, key, size and MIME. All provider object changes go through the [Storage API](https://supabase.com/docs/guides/storage/schema/design).
- Completion locks the ticket and an existing document when adding a revision. The revision, audit event, job and ticket completion commit together. A partial upload stays private. Retry with the identical input. If the result was lost after commit, inspect the document inventory before retrying. Abandoned tickets and objects require reconciliation. There is no automated sweeper or user-facing delete operation.
- Admin downloads resolve a registered version ID, fetch the private object, compare the size and SHA-256, and return a non-cacheable attachment. A changed or unavailable object fails closed. The file is never sent to a model here.

## Test and troubleshoot

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_storage.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0004_admin:0005_storage --sql
Pop-Location
.\scripts\supabase-dev.ps1 -Action VerifyStorage
```

The opt-in [development verifier](../backend/app/db/verify_storage.py) uses temporary identities and a real synthetic PDF. It first reserves the file, then sends a retry through TestClient. It exercises the actual private bucket and PostgreSQL with the signed identity dependency replaced for the test. It rolls back fixture rows, deletes only the generated test key through Storage, and checks that the object metadata is gone. Never run this verifier on production. If cleanup fails, inspect the development bucket and reconcile only the confirmed test object. Never empty a shared bucket.

For manual inspection, run `.\scripts\supabase-dev.ps1 -Action Serve` and open [Swagger UI](http://127.0.0.1:8000/docs). See [private document contracts](API_DOCUMENTATION.md#private-documents). Without a valid session expect 401. A student or reviewer receives 403. No permanent admin account was assigned by this module.

- For 413, reduce the PDF size. For 415, verify the file extension, MIME type and multipart body.
- For 422, check the rights reference, file structure, page limits and optional source URL. Use a public HTTPS citation without private credentials. The server never fetches that URL.
- For 503, check the server key, bucket configuration and database readiness. Do not change the bucket to public to diagnose access.
- Before production, add OS-level isolation and resource limits for untrusted parsing, malware scanning, distributed quotas, monitoring, backup and orphan reconciliation. The subprocess provides a timeout and credential separation, not a system sandbox. Review the [PyMuPDF licensing options](https://pypi.org/project/pymupdf/) before release. An entered rights reference still needs human verification.

## Interview practice

1. Why does an extension or MIME check alone fail to establish that a file is a usable PDF?
2. What happens if the database becomes unavailable after the file reaches Storage?
3. Why do we check the admin role before both reservation and completion?

**Exercise** — Trace the two requests for identical bytes in VerifyStorage. Explain why the pending ticket can resume, the completed upload returns 409 and only one extraction job exists before rollback.
