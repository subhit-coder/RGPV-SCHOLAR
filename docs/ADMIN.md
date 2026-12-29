# Catalog administration · Module 6

## What an administrator can do

A verified admin can browse the private inventory, add or correct catalog metadata, attach an approved syllabus source, edit units and topics on eligible drafts, and inspect catalog audit events. The student selector continues to show published material only.

The development pilot has two private references. AL-502 Database Management Systems prioritizes Unit II. AL-501 Operating Systems is the second subject. Neither draft has an approved document revision attached. See [file operations](STORAGE.md) and the [review and publication guide](REVIEW.md). Module 22 covers [signed-in PDF intake](#upload-from-the-website) and [staff review and publication](REVIEW.md#staff-workspace). Published outlines are unchanged unless a separate release administrator explicitly approves publication. Advanced catalog and review operations remain available through the documented APIs.

## Upload from the website

An intake account has **uploader**, not **admin**. The singleton database binding pins the verified login UUID and normalized email. The application checks both on every upload. The uploader has no private list, download, replacement, review, publish, catalog edit or role management access. A separate staff account may review or publish, but the legacy admin role alone cannot upload. If the designated login changes its email, the upload check fails closed.

1. Deploy the compatible frontend/backend and apply the reviewed Alembic migration `0013_uploader` before assigning live access. Have the owner identify the one verified Scholar AI login. The operator must confirm exactly one active, email-verified Auth user with an existing profile, and no admin or reviewer grant on the account. Assign the uploader role and its singleton binding together in one privileged, verified transaction. Do not grant these writes to the app, replace a binding, store a password in SQL, or hard-code the owner's address in Git.
2. Sign in and choose **Account → Admin uploads**. Select the document type, title, reuse permission reference, optional official HTTPS source and one authorized PDF up to 6 MiB.
3. Choose **Save private draft**. A receipt confirms a new document was registered and extraction queued. It does not replace an existing syllabus, attach the record to a course, or publish anything. A separate reviewer verifies the source and the applicable program and scheme before the separate [review and publication workflow](REVIEW.md).

Browser contract tests use synthetic fixtures and intercept the API at the browser boundary: `npm run test:e2e -- admin.spec.ts`. To validate real private Storage, use a dedicated unbound development project and follow the [Storage runbook](STORAGE.md). The verifier refuses to run against a project that already has a designated uploader.

## Request lifecycle

```mermaid
sequenceDiagram
    participant A as Admin client
    participant F as FastAPI
    participant P as Supabase PostgreSQL
    A->>F: Bearer token and validated input
    F->>F: Verify signed identity and browser write guard
    F->>P: Start transaction and check active session
    F->>P: Read current database role
    alt Admin access
        F->>P: Select restricted view or call write_catalog
        P->>P: Check role, revision, draft and source
        P->>P: Save change and audit event atomically
        P-->>F: Read back current record
        F-->>A: Commit and return validated response
    else Access denied
        F-->>A: Reject and roll back
    end
```

| File | Responsibility |
| --- | --- |
| [Admin routes](../backend/app/api/admin.py) | Bind the live session to a single transaction, check the admin role and handle GET, POST and PATCH. |
| [Request and response schemas](../backend/app/admin/schemas.py) | Reject extra fields, malicious role overrides, invalid ranges and empty updates. |
| [Repository](../backend/app/admin/repository.py) | Select fixed projections with bound filters and invoke a single typed command. |
| [Command service](../backend/app/admin/service.py) | Pass only explicitly requested edits, read back the record and translate database failures. |
| [Migration](../backend/alembic/versions/0004_admin.py) and [command SQL](../backend/alembic/versions/0004_admin.sql) | Gate eight views and six types of writes by database role. Record actor, action, target and submitted field names. |
| [Offline tests](../backend/tests/test_admin.py) and [development verifier](../backend/app/db/verify_admin.py) | Test contracts, denial, stale revisions, source restrictions, audit attribution and cleanup. |

## Why these boundaries matter

The request body cannot establish authority. [The session helper](../backend/app/auth/repository.py) binds a verified session for the duration of the transaction. The endpoint reads the owner's current role. PostgreSQL repeats authorization in both the read and write paths. Permissions on the underlying academic tables stay private. A staff panel hiding an edit button would provide no protection against a direct HTTP request.

The migration uses static SQL, schema-qualified objects, a fixed empty search path and explicit function permissions. See [PostgreSQL guidance on security-definer functions](https://www.postgresql.org/docs/17/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY). The migration owner has privileged access, so each administrative view checks the session explicitly. Actor IDs come from the current session. The API has no direct write grant on the audit table.

The command serializes small pilot writes with the same transaction-level advisory lock as the importer. Changes wait at most three seconds on locks. A high-volume catalog could move to per-parent locks after testing concurrency and lock ordering. Each PATCH takes a revision from the latest record. The revision derives from the PostgreSQL [row version identifier xmin](https://www.postgresql.org/docs/17/ddl-system-columns.html) and should be treated as a short-lived equality check. Transaction IDs can wrap. Use a dedicated row version if clients will queue long-lived edits. A source revision number is a separate field on a source record.

The audit list shows actor, action, target, field names and time. It omits request bodies, source files, secrets and historical text. Older operator-created references can have a null actor or null field list. To preserve history, sourced selectors and published versions cannot be renamed through these commands. Use the [review workflow](REVIEW.md) to withdraw a published syllabus and to inspect its decision history.

## Run and inspect

The development project includes revisions through `0008_indexing`. See [extraction operations](API_DOCUMENTATION.md#document-processing) and [indexing operations](API_DOCUMENTATION.md#academic-indexing) for job progress, page and chunk access and retries. Catalog administration needs no additional server secret. For another checkout, follow the [locked setup](../README.md#run-locally-on-windows). Never launch FastAPI using the owner credential.

From the repository root in PowerShell, run the local contract checks and inspect the migration without applying it.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_admin.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0003_catalog:0004_admin --sql
Pop-Location
```

The [development helper](../scripts/supabase-dev.ps1) has an opt-in test for an approved development project. It creates temporary users, role assignments, records and sources inside a savepoint. FastAPI TestClient uses synthetic identities in place of real bearer tokens. The actual session lookup, role checks, SQL, audit writes and HTTP handlers run against PostgreSQL. Only test identities receive temporary roles. The savepoint is rolled back even on failure.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyAdmin
.\scripts\supabase-dev.ps1 -Action Serve
```

Open [Swagger UI](http://127.0.0.1:8000/docs) and expand **Catalog administration**. A request to GET /v1/admin/branches without credentials should return 401. A signed-in student or reviewer should receive 403. No permanent admin has been provisioned. A real staff login requires a separate, explicitly authorized role assignment. The development API should never expose such an assignment to a client.

See the [HTTP contract](API_DOCUMENTATION.md#catalog-administration) for query fields and errors. When an edit returns 409, read the current revision and compare it with the proposed edit. Check the source's review state and the version's publication state. Never automatically retry with a newer revision, which could overwrite another administrator's edits.

## Interview practice

1. Why does a valid student JWT still produce a 403 from the administrative API?
2. How does checking the revision in the UPDATE statement prevent two admins from overwriting one another?
3. What could go wrong if an audit event were committed separately from the edit?

**Exercise** — Trace the branch creation, duplicate creation and stale rename in the rollback verifier. Predict which calls produce audit events and explain why the branch disappears at the end of the test.
