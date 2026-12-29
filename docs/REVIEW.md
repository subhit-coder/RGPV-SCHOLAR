# Academic review and publication · Module 9

## Objective

A successful extraction can still contain a wrong symbol, merged words or a question mapped to the wrong unit. Staff compare each page with the permitted source before students can see a syllabus. Corrections, review decisions and release history stay private.

The [AIML pilot](CATALOG.md) contains only two metadata drafts. Permission evidence, the applicable cohort and a designated reviewer are still pending. The verification exercise creates its own synthetic records. No real PDF or production account is needed.

## Responsibilities

| Operation | Student | Reviewer | Admin |
| --- | --- | --- | --- |
| Read effective, published syllabus outlines | Yes | Yes | Yes |
| Inspect eligible private PDFs, pages, history and verified exam questions | No | Yes | Yes |
| Check a page, correct text, reject, reopen or approve a document | No | Yes | Yes |
| Edit the catalog or preview an outline for release | No | No | Yes |
| Publish or withdraw a revision | No | No | Yes |

Only the separately designated uploader may upload new files; that account cannot review or release them. A staff role covers all eligible documents in this pilot. Admins can perform both review and release. No real account received either role during development. Use separate people when the institution requires independent review. Rights verification remains a human decision. Keep supporting material in a restricted inventory and enter only its reference.

## Staff workspace

Sign in with a verified reviewer or release administrator account, then use **Account → Academic review**. Select a private document to download the verified PDF, check extracted or corrected pages, record the permission evidence reference, and approve or reject. Reviewers cannot access the release controls. An administrator can attach an approved syllabus source to an existing draft, add the ordered units and topics, and explicitly confirm publication against a fresh preview. The uploader account has no access to this workspace. Course and scheme metadata creation, question-family management, and advanced corrections continue through the existing role-checked APIs.

## From upload to student visibility

1. Verify permission for the intended use. Upload through [private Storage](STORAGE.md). The [worker](EXTRACTION.md) verifies the bytes, extracts pages and leaves an unpublished draft with a `review_required` job.
2. Open the document's source attachment and review pages. Inspect formulas, page breaks, Hindi spacing, marks and question numbers. Record a decision for every page, including blank pages. Compare raw, cleaned and effective text before submitting corrections.
3. Use the latest `review_revision` for each write. Supply the **full corrected page** to replace the effective wording. Omitting the correction confirms the extracted text again, which can revert a previous correction. The original extraction and prior decisions are retained.
4. Reject uncertain sources with a reason. Reopen a rejected source with a reason before editing it again. Checked pages remain recorded, so examine the rejection history and revisit affected pages.
5. Approve only after the final text and permission evidence have been verified. The database checks every page and requires at least one nonblank effective page. Approval records the actor, timestamp and evidence reference, locks the text and completes the extraction job. The source remains unpublished.
6. For a syllabus, an admin links the approved revision to the correct draft using [catalog administration](ADMIN.md). Enter the complete ordered units and topics. The release preview includes the subject, scheme, effective date and outline. Check all of these against the source. The structural check requires at least one unit and a topic in each unit. A human must determine whether the syllabus is complete.
7. Publish using the latest review revision, the selected syllabus version and the current preview token. The database verifies the approving person's current role and updates the source and selected draft together. An effective date in the future delays student visibility. A shared PDF requires a separate publication decision for each linked syllabus.
8. Withdrawing a published source requires a reason and hides every published syllabus linked directly to that PDF revision. The terminal withdrawal preserves private evidence and original publication timestamps. For corrected content after approval, prepare a new source revision and a new catalog version as applicable. Existing approvals cannot be edited in place.

See the [HTTP contract](API_DOCUMENTATION.md#academic-review-and-publication) for paths and payloads.

## Exams and notes

Both need an effective published syllabus at approval and at release. An exam additionally needs its subject, session and type. Confirm each question against a single reviewed page and assign one or more units in that syllabus. The approved text must occur verbatim in the effective page. If a raw excerpt is supplied, it must occur in the raw extraction. If the raw excerpt is omitted, the question's raw field is empty and the original source page is still available. Unknown marks and dates stay null.

The database records the paper, questions, unit mappings, approval and audit in one transaction. A bad question or unit cancels the whole decision. A question spanning multiple pages requires further handling before approval. The current model records a single source page per question.

Release updates the publication state. The existing student catalog displays syllabus outlines. [Local indexing](INDEXING.md) can prepare approved selections independently of release. [Student retrieval](RETRIEVAL.md), [cited answers](ANSWERS.md) and [verified exam search](PYQ.md) check current source visibility at read time. Notes and exams keep their own status when their parent syllabus is withdrawn. The hidden parent blocks student reads.

For a paper with a known year and no exact date, submit the integer `exam_year` inside the exam approval object. If both are supplied they must agree. A reviewer or admin may group equivalent questions after publication. Check each original page, use consistent session labels and confirm at least two distinct verified sittings. See [family operations](API_DOCUMENTATION.md#staff-review-of-question-groups).

## Implementation map

| File | Responsibility |
| --- | --- |
| [Review routes](../backend/app/api/review.py) | `staff_connection` checks the active role. `review_source` resolves the server-selected object and releases the database connection before downloading it. Admin release routes reuse the existing admin dependency. |
| [Schemas](../backend/app/review/schemas.py) | Validate explicit confirmations, evidence identifiers, page and exam fields, bounded inputs, unique question numbers and unit IDs. |
| [Repository](../backend/app/review/repository.py) | `decide` binds the expected revision and operation, checks the returned event and maps failures to safe HTTP messages. |
| [Model](../backend/app/models/documents.py) | `ReviewEvent` holds the document, optional page, reviewer, reason, correction, evidence or syllabus scope. |
| [Migration](../backend/alembic/versions/0007_review.py) and [SQL](../backend/alembic/versions/0007_review.sql) | Grant restricted views and functions, serialize decisions, record exam rows, enforce publication and retain audit history. |
| [Offline tests](../backend/tests/test_review.py) and [Supabase verifier](../backend/app/db/verify_review.py) | Exercise input validation, authorization, source handling, review transitions, scope and withdrawal. |

The latest event ID gives a document-wide concurrency check. Reload after a conflict, even when another staff member edited a different page. An outline token covers the catalog snapshot, including units and topics. An edit after preview invalidates the old token. A document-only revision would miss those edits. A per-page revision could reduce conflicts at high volume but would still require a consistent final snapshot.

## Manual verification

Use the [locked setup](../README.md#run-locally-on-windows) and the [Windows development launcher](../scripts/supabase-dev.ps1). This module adds no external dependency, environment variable or credential. Development already has `0007_review`. Review the SQL offline from the repository root.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade 0006_extraction:0007_review --sql
.\.venv\Scripts\python.exe -m pytest -q tests/test_review.py tests/test_schema.py
Pop-Location
```

On a configured development project the following exercise uses synthetic identities and database records inside a rollback transaction. It skips Storage and supplies the identity dependency to FastAPI. Its database authorization, writes and catalog reads run on Supabase. It does not call an email provider. The test includes a private syllabus, an exam and notes.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyReview
```

Expect page review and conflict checks, scope and permission checks, publication and withdrawal, followed by a rollback confirmation. The synthetic student gets 404 before publication, the intended outline after release and 404 after withdrawal. Real account onboarding and a real reviewer attachment download require separate authorized verification.

For a manual access check, run `.\scripts\supabase-dev.ps1 -Action Serve`, open [local Swagger UI](http://127.0.0.1:8000/docs) and expand **Academic review and publication**. GET `/v1/review/documents` returns 401 anonymously and 403 as a student. A permitted reviewer sees an empty list when there are no eligible documents. Keep tokens, private files and permission records out of chat and screenshots.

## Debugging

- **403** — Check the live account role. For writes also check the origin and `X-Scholar-Client` header. A reviewer cannot preview, publish or withdraw.
- **409** — Fetch the latest review and compare `pages_checked` with `page_count`. Check the reason for rejection, the linked source, current syllabus state, exam excerpts, unit membership and current outline token. Never blindly retry publication.
- **422** — Check page bounds, explicit Boolean confirmations, evidence reference format and input field names. Do not submit role, status, timestamp or reviewer overrides.
- **503** — Check database readiness and private bucket configuration. Report only the action and safe status.
- **Unexpected student 404** — Check the selected syllabus ID, effective date and both publication states. Never fall back to a different scheme automatically.

## Interview practice

1. How does keeping each correction separate from raw OCR help resolve an academic dispute?
2. Why do we check both the document review revision and the syllabus outline token before publishing?
3. If question 5 points to a different subject's unit, which records should the transaction roll back and why?

**Exercise** — In the offline test suite, add a synthetic exam with two questions that share a question number. Assert that validation rejects the duplicate. Give the second question a distinct number, omit its marks and verify that the value stays unknown. Explain why zero would change the meaning.
