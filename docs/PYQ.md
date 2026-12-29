# Previous-year questions · Module 13

## Purpose and limits

A student needs the exact wording of past questions and evidence of when they appeared. An explanation model can return plausible wording without evidence that it appeared on a paper. This module queries reviewed, published PostgreSQL records. It makes no embedding or language-model calls.

The AIML semester 5 pilot covers AL-502 and AL-501 as private references. There are no approved real papers in this deployment. The development verifier uses explicitly synthetic inputs inside a rollback-only transaction. The [development log](DEVELOPMENT_LOG.md#2026-12-28--module-13) records the checks and final inventory. Historical accuracy on real RGPV papers remains unmeasured.

## Request flow

```mermaid
flowchart TD
    A[Verified session and catalog selection] --> B[Check published syllabus and unit]
    B --> C[Read eligible exam records]
    C --> D[Apply exact filters]
    D --> E[Original questions and source pages]
    D --> F[Latest verified date or year]
    D --> G[Approved family members]
    G --> H[Count distinct matching sessions]
    H --> I[Two supporting examples and group ID]
```

**Eligibility.** The [database projection](../backend/alembic/versions/0011_pyq.sql) requires the current published syllabus and exam, an approval with evidence, correct subject and version, a verified paper and question, and an active reviewer or administrator behind each relevant review. It checks that the approved transcription still occurs on the latest reviewed page. A visible question has at least one approved unit mapping within the selected syllabus. The view combines unit IDs into an array to avoid returning a question twice. Future dates and future years are excluded.

**Provenance.** `question_text` is the approved wording from the checked page. The response includes paper code if known, document title, version UUID, revision and one-based page number. A correction can fix an OCR error. Staff keep the original extraction for comparison. The student API does not return the raw extraction, review notes or a private file URL. One question must fit on one reviewed page with the current approval workflow.

**Filtering.** The [FastAPI router](../backend/app/api/pyq.py) uses [validated query parameter models](https://fastapi.tiangolo.com/tutorial/query-param-models/). Branch, semester, subject and syllabus version are mandatory. Optional filters include unit, year, session, exam type, exact marks, family and document version. [SQLAlchemy binds values](https://docs.sqlalchemy.org/en/20/core/sqlelement.html#sqlalchemy.sql.expression.bindparam) to fixed expressions in [the repository](../backend/app/pyq/repository.py). Text filters ignore case and surrounding spaces. No free-form SQL is accepted. All selected filters apply before computing the latest session or repeat counts.

### What “last exam” means

The database has no independently verified, complete university examination calendar. An actual most recent university examination cannot be inferred from the newest uploaded document. The `latest_actual_exam` field therefore remains `unknown`. The response describes only the newest verified records matching the submitted filters.

| Evidence within the selection | Result |
| --- | --- |
| All papers in the highest known year have full dates | Return every matching question on the newest verified date, including ties. |
| Any matching paper in that year has only a year | Return that year's matching records together. Leave the latest date empty. |
| All matching papers have unknown years | Return `unknown_year` and no ranked questions. Use the questions route to inspect them. |
| No verified match | Return `unavailable` and an empty list. |

`unknown_year_papers` counts distinct matching documents with no verified year. A year filter naturally excludes them. A date supplies its calendar year. Staff may verify a year separately when a full date is missing. No year is guessed from a label, filename, upload timestamp or syllabus scheme. Unknown marks remain null. Zero means a confirmed zero.

### How repetition is counted

A reviewer or administrator compares the wording and academic intent of candidate questions. The reviewer must explicitly confirm the complete selection. The command rejects duplicate IDs, overlapping active membership, unpublished records, mixed syllabus scope and fewer than two known sessions. A group can hold 2–100 questions. A group title is unique within its subject, so use a descriptive, student-safe label. Treat revisions as opaque values and refresh them after every change.

For each approved family, the SQL query partitions matching records by verified year, trimmed case-insensitive session label and trimmed case-insensitive exam type. It keeps one example per partition before counting sessions. Two subparts in one sitting, multiple copies sharing the same session metadata and multiple unit mappings cannot inflate the count. Records without a known year do not participate in repeat counts. They remain available through ordinary question search.

For example, two synthetic subparts from one sitting and one variant from a second sitting produce a count of two. Filtering to only the first sitting removes the group from the repeat list. Withdrawing the second paper has the same effect. Use `family_id` with the original selection on the questions route to inspect all included question records. The two examples on the repeat route represent separate sessions. A count describes past coverage and cannot predict a future question.

**Data quality risk.** Consistently label sessions during review. Two aliases for the same sitting can split a count. Two distinct sittings recorded with the same year, label and type can merge. A reviewed equivalence group may contain paraphrases. It does not establish that the wording is identical. Automatic similarity matching could suggest candidates for future review, but only human decisions affect counts.

## Implementation

| File | Responsibility |
| --- | --- |
| [API schemas](../backend/app/pyq/schemas.py) | Typed question, latest, repeat, family and confirmation contracts. |
| [Response service](../backend/app/pyq/service.py) | `check_scope` rejects mismatched selections. `latest_page` keeps dates honest. `repeats_page` paginates groups and assembles two cited examples. |
| [Query repository](../backend/app/pyq/repository.py) | `filtered` builds a shared SQL query. `latest` retains ties and summary metadata. `repeat_rows` ranks before pagination. `review` invokes the audited command. |
| [Exam ORM](../backend/app/models/exams.py) and [approval schema](../backend/app/review/schemas.py) | Accept an optional verified year and enforce agreement with a full date. |
| [Alembic migration](../backend/alembic/versions/0011_pyq.py) and [SQL](../backend/alembic/versions/0011_pyq.sql) | Extend approval and staff readback, control restricted views and serialize group changes with publication and withdrawal. |
| [Offline tests](../backend/tests/test_pyq.py) and [schema checks](../backend/tests/test_schema.py) | Check input bounds, privacy, session semantics, grants and SQL parameter binding. |
| [Development verifier](../backend/app/db/verify_pyq.py) | Build temporary staff, catalog and paper fixtures, exercise HTTP and actual PostgreSQL roles and verify rollback. |

[PostgreSQL security-barrier views](https://www.postgresql.org/docs/17/sql-createview.html) expose a limited projection. The database [function permissions](https://www.postgresql.org/docs/17/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY) restrict the staff command. The API has no direct table grants for papers, questions, mappings or families. The command checks the current role again, serializes changes with the publication lock, compares the previous revision and records the actor and IDs. Withdrawal preserves source records and the review trail.

## Setup and manual testing

No new package, API key or environment variable is required. Use the [locked backend setup](../README.md#run-locally-on-windows) with the previous modules installed. Run these PowerShell commands from the project root.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m pytest -q tests/test_pyq.py tests/test_schema.py tests/test_review.py
.\.venv\Scripts\python.exe -m alembic upgrade 0010_answers:0011_pyq --sql
Pop-Location
```

For the approved development database, run the following separately. The verifier bypasses JWT decoding with synthetic identities and uses real database sessions and roles. It sends no email and touches no Storage objects. The second command starts the API for manual checks.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyPYQ
.\scripts\supabase-dev.ps1 -Action Serve
```

1. Open [Swagger UI](http://127.0.0.1:8000/docs). Try GET `/v1/pyq/questions` without a token. Expect 401. Check the [full HTTP contract](API_DOCUMENTATION.md#verified-pyqs).
2. Sign in locally and use the catalog to obtain the branch, semester, subject and published version IDs. A private version returns 404. On this pilot, the rollback verifier is the way to see positive cases until real papers and their syllabus are approved.
3. With authorized material, follow [document review](REVIEW.md). Confirm each page and unit before approval. Record only known marks, dates and years. Check publication before reading historical records.
4. Compare a question with its original page. Use the unit, session, year, type and marks filters individually and together. Compare the latest response with a question listing that includes undated papers.
5. As authorized staff, submit a reviewed similarity group using actual question IDs from two verified sessions. Refresh the returned revision after a replacement. Verify the student's repeat count, examples and single-session filter. Use a disposable fixture for withdrawal tests.

## Debugging

| Symptom | Check |
| --- | --- |
| 401, 403 or 404 | Check the live login, staff role for review, browser header, published version and unit membership. |
| Empty question list | Check the date, active reviewer, published paper, reviewed page transcription and mappings. Clear optional filters one at a time. |
| Missing repeat group | Compare the normalized session keys after filtering. Check both family approval and membership approval. |
| 409 on group review | Refresh the revision, verify at least two known sittings, check label uniqueness and review conflicting memberships. |
| 422 or 503 | Check typed fields and decimal precision, then the connection, applied revision and statement timeout. |

## Interview practice

1. How could a direct join to unit mappings inflate counts, and why is counting question IDs alone insufficient?
2. Why can a verified year be returned while the latest exam date remains unknown?
3. Which database and API checks prevent an unauthorized or stale group change from reaching students?

**Exercise** — Use the synthetic verifier to trace one family with three questions across two sessions. Predict the count after filtering to one year and after withdrawing one paper. Explain why a student should never treat the resulting frequency as a prediction.
