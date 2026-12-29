# Database schema and migration runbook

**Development revision** `0012_chat` builds on `0011_pyq`, `0010_answers`, `0009_retrieval`, `0008_indexing`, `0007_review`, `0006_extraction`, `0005_storage`, `0004_admin`, `0003_catalog`, `0002_auth` and `0001_scholar` on Supabase PostgreSQL 17.12 with pgvector 0.8.2 in `extensions`. The private schema contains 30 application tables, `scholar.alembic_version`, two student catalog views, one student exam view, five review views and fifteen admin views. Production and staging have no verified deployment.

[ORM mappings](../backend/app/models/) · [Frozen table and index SQL](../backend/alembic/versions/0001_scholar.sql) · [Revision and security statements](../backend/alembic/versions/0001_scholar.py) · [Transactional runner](../backend/app/db/migrate.py)

## Boundaries

The API needs a precise syllabus scope, verified exam text, page references, vector storage and private conversations. PostgreSQL constraints protect relationships even when more than one worker writes concurrently. The migration adds no HTTP routes. Neither API startup nor a health probe applies migrations.

Migrations seed only three application role names. A separate approved [pilot import](CATALOG.md) added private subject references in development. The migration references the existing Supabase identity key. Application metadata excludes Supabase-owned tables.

### Identity, private history and operations

```mermaid
erDiagram
  AUTH_USERS ||--o| PROFILES : identifies
  PROFILES ||--o{ USER_ROLES : receives
  ROLES ||--o{ USER_ROLES : defines
  PROFILES ||--o{ CONVERSATIONS : owns
  SYLLABUS_VERSIONS ||--o{ CONVERSATIONS : scopes
  CONVERSATIONS ||--o{ MESSAGES : contains
  MESSAGES ||--o| FEEDBACK : receives
  PROFILES o|--o{ USAGE_LOGS : accounts
  PROFILES o|--o{ AUDIT_LOGS : acts
```

| Tables | Ownership and constraints |
| --- | --- |
| `profiles` | Primary key references `auth.users.id`. No passwords or duplicated login email. Language is en, hi or hinglish. |
| `roles`, `user_roles` | Student, reviewer and admin role names. A user can hold several roles. The composite key prevents duplicate assignments. First-time profile creation assigns student access. |
| `conversations`, `messages` | A thread belongs to one profile and syllabus version. Each successful edit increments `revision`. Paired messages share a `turn_id` and `turn_revision`. JSONB `details` holds compact metadata and `source_refs` holds references. |
| `feedback` | One 1–5 rating per message, with optional comment. Ownership follows the message and conversation. The future API must restrict ratings to the owner's assistant replies. |
| `usage_logs`, `audit_logs` | Unique usage request ID, latency, token counters and optional USD estimate. Audit events retain target type, target ID and JSONB details. Keep prompts, credentials and raw images out of logs. |

Deleting an Auth identity cascades to its application profile, role assignments, history and feedback. Usage, audit and reviewer references can become null. Plan retention, backups and deletion requests before the first pilot.

The [conversation migration](../backend/alembic/versions/0012_chat.py) adds three columns, the unique `ix_message_turn` index and [two restricted functions](../backend/alembic/versions/0012_chat.sql). The six existing API policies stay unchanged. The API receives no direct table write grants. `write_chat` locks an owned row before comparing the revision. `chat_quote_visible` checks an owned message against a live published source. The upgrade from `0011_pyq` runs schema, CRUD, chat and session-isolation checks before committing. Older starting revisions also run previous academic fixture checks. Downgrade refuses populated turn revisions or edited threads. No live downgrade was performed. See [private conversation history](CONVERSATIONS.md).

### Catalog, source provenance and embeddings

```mermaid
erDiagram
  BRANCHES ||--o{ SYLLABUS_VERSIONS : offers
  SEMESTERS ||--o{ SYLLABUS_VERSIONS : groups
  SUBJECTS ||--o{ SYLLABUS_VERSIONS : defines
  DOCUMENT_VERSIONS o|--o{ SYLLABUS_VERSIONS : substantiates
  SYLLABUS_VERSIONS ||--o{ UNITS : contains
  UNITS ||--o{ TOPICS : contains
  DOCUMENTS ||--o{ DOCUMENT_VERSIONS : revises
  UPLOAD_TICKETS o|--o| DOCUMENT_VERSIONS : registers
  PROFILES o|--o{ UPLOAD_TICKETS : reserves
  DOCUMENT_VERSIONS ||--o{ DOCUMENT_PAGES : contains
  DOCUMENT_VERSIONS ||--o{ REVIEW_EVENTS : records
  DOCUMENT_PAGES o|--o{ REVIEW_EVENTS : checks
  PROFILES o|--o{ REVIEW_EVENTS : decides
  SYLLABUS_VERSIONS o|--o{ REVIEW_EVENTS : scopes
  DOCUMENT_VERSIONS ||--o{ INGESTION_JOBS : schedules
  INGESTION_JOBS ||--o| INDEX_PLANS : specifies
  SYLLABUS_VERSIONS ||--o{ INDEX_PLANS : scopes
  EMBEDDING_MODELS ||--o{ INDEX_PLANS : encodes
  INDEX_PLANS ||--o{ CHUNK_SPANS : produces
  DOCUMENT_CHUNKS ||--o| CHUNK_SPANS : locates
  SYLLABUS_VERSIONS ||--o{ DOCUMENT_CHUNKS : scopes
  UNITS o|--o{ DOCUMENT_CHUNKS : narrows
  TOPICS o|--o{ DOCUMENT_CHUNKS : classifies
  DOCUMENT_PAGES ||--o{ DOCUMENT_CHUNKS : bounds
  DOCUMENT_CHUNKS ||--o{ EMBEDDINGS : represents
  EMBEDDING_MODELS ||--o{ EMBEDDINGS : generates
```

| Tables | Keys and guarantees |
| --- | --- |
| `branches`, `semesters`, `subjects` | Unique catalog codes and semester numbers 1–8 for the B.Tech pilot. |
| `syllabus_versions`, `units`, `topics` | Unique branch, semester, subject and scheme combination. Publication requires a document version. Unit numbers are unique per version and topic positions per unit. |
| `documents`, `document_versions` | A logical syllabus, exam or notes document has numbered revisions. Each revision has a unique SHA-256 digest, source URL or private storage key, rights record, review fields and separate publication state. Identical files reuse their existing revision. Publishing requires approval and timestamps. |
| `document_pages`, `ingestion_jobs` | One page per revision and positive page number, with raw and cleaned text and OCR indicator. Jobs have a unique idempotency key, state, attempts, lease and safe error code. |
| `document_chunks` | Ordinal is unique within revision and syllabus. Both ends of a citation range reference real pages of the same revision. Composite keys prevent a unit from a different syllabus or a topic from another unit. |
| `embedding_models`, `embeddings` | A model is identified by provider, name, revision and dimension. One vector per chunk and model. A composite foreign key ties dimensions to the model, and `extensions.vector_dims` checks actual vector length. |

The pilot uses the [pinned local E5 adapter](INDEXING.md). The first accepted indexing request registers the model with its artifact and processing revision. Restrict every comparison to one compatible model and dimension. Retrieval remains a separate module.

### Examination records

```mermaid
erDiagram
  DOCUMENT_VERSIONS ||--o| EXAM_PAPERS : records
  SUBJECTS ||--o{ EXAM_PAPERS : covers
  EXAM_PAPERS ||--o{ EXAM_QUESTIONS : includes
  DOCUMENT_PAGES ||--o{ EXAM_QUESTIONS : locates
  EXAM_QUESTIONS ||--o{ QUESTION_UNIT_MAPPINGS : maps
  UNITS ||--o{ QUESTION_UNIT_MAPPINGS : references
  SUBJECTS ||--o{ QUESTION_FAMILIES : scopes
  QUESTION_FAMILIES ||--o{ QUESTION_FAMILY_MEMBERS : groups
  EXAM_QUESTIONS ||--o{ QUESTION_FAMILY_MEMBERS : joins
```

- `exam_papers` shares its primary key with one document revision. Exam type and session label are required. Unknown dates stay null.
- `exam_questions` stores the question number, raw extraction and separately approved wording. Marks are optional and nonnegative. A composite foreign key binds each question to a page of its paper.
- `question_unit_mappings` supports multiple units and schemes. Confidence, when known, is between zero and one. `question_families` and `question_family_members` represent reviewed equivalence groups.
- Approval records a verified paper, question text and unit mappings together. Publication checks the approved paper subject, reviewer, question approvals and a reviewed mapping for each question in the selected syllabus. [PYQ retrieval](PYQ.md) rechecks publication, source wording, current approvals, mappings and the selected syllabus. Family grouping remains a separate staff decision.

## Access and indexes

The [PYQ migration](../backend/alembic/versions/0011_pyq.py) adds nullable `exam_papers.exam_year` with a date consistency constraint. The internal exam approval wrapper calls the original private helper, now `record_exam_v7`, then records an explicitly verified year. The staff view `review_questions` reports a verified year or the year of a known date. The [SQL](../backend/alembic/versions/0011_pyq.sql) adds `pyq_questions`, `review_pyq_families` and an audited `review_pyq_family` command. The latter uses existing family and membership tables. An optimistic revision derived from the current PostgreSQL row version prevents stale replacement. The downgrade refuses any explicitly populated exam year, restores the old internal helper and staff projection, and retains family data and audit records. Only the offline downgrade preview has been exercised.

The [answer migration](../backend/alembic/versions/0010_answers.py) grants only `scholar_api` among runtime logins permission to execute [`scholar.finish_answer`](../backend/alembic/versions/0010_answers.sql). It links the session to a retrieval usage entry, validates the selection and verifies all supplied context references. It checks the current generation, source and publication events, range metadata, reviewed body, title and model. The final check and usage insert share a transaction. The answer usage row records a separate request UUID, user, model, status, elapsed time, input and output counts and zero hosted model charge. The two related UUIDs appear in the API response. The database keeps no new conversation content. The downgrade removes only this function. Coordinate an API rollback before a downgrade. No live downgrade was executed.

The [retrieval revision](../backend/alembic/versions/0009_retrieval.py) adds one [restricted SQL function](../backend/alembic/versions/0009_retrieval.sql) and no tables. Only `scholar_api` among the runtime roles receives EXECUTE. `retrieve_chunks` requires a live session and published catalog selection. It checks the current approval, publication, model, generation and precise citation before ranking by cosine similarity. The function records completed search metadata in `usage_logs`. A downgrade removes only the function. Coordinate an API rollback first. See [retrieval evaluation and manual checks](RETRIEVAL.md).

The [indexing revision](../backend/alembic/versions/0008_indexing.py) adds RLS-protected `index_plans` and `chunk_spans`. A plan belongs to one `index:<document revision>:<syllabus version>` job. Ordered selections, a content signature and a model ID identify the job input. Each replacement gets a fresh generation UUID. Each span references a chunk and stores its generation, section number, offsets and token count. An index on the scope and model supports inventory checks. Another index supports replacement by job.

The [SQL](../backend/alembic/versions/0008_indexing.sql) grants the API role two admin views and `request_index`. The worker role can only claim, save or fail an indexing job through the new commands. Selection and signature helpers are private. Saving reconstructs passage text in PostgreSQL, validates coverage and vector shape and writes audit and usage rows. A successful replacement removes previous chunks owned by the same job within this transaction. Its dependent embeddings and spans cascade. The downgrade refuses populated plans. No live downgrade was performed.

The [review revision](../backend/alembic/versions/0007_review.py) adds `review_events` with RLS, two document-based indexes and a composite page reference. The API can select four staff views and the admin publication preview. It can execute `can_review` and `review_document`. The internal `record_verified_exam` helper has no direct runtime grant. Neither the worker nor the API has direct table access to review history. See the [SQL](../backend/alembic/versions/0007_review.sql).

The latest event ID for a document is its review revision, initially 0. Keep the value returned by the last successful decision. Never infer it by incrementing locally. [PostgreSQL sequence numbers](https://www.postgresql.org/docs/17/functions-sequence.html) may have gaps after rollbacks. A downgrade refuses populated review history. Preserve decisions and use a forward repair when real records exist. No live downgrade was performed.

The [extraction revision](../backend/alembic/versions/0006_extraction.py) reuses the existing queue, page key and audit log. Only `scholar_worker` may call `claim_extraction`, `save_extraction` and `fail_extraction`. The API role can read the admin-filtered `admin_extraction_jobs` and `admin_extracted_pages` views and invoke `retry_extraction` for a verified administrator. The [SQL](../backend/alembic/versions/0006_extraction.sql) checks draft eligibility and a current attempt before inserting a complete ordered batch. `lease_until` is the earliest retry time on delayed queued rows and the deadline on running rows. An accepted retry keeps the attempt counter. See the [state transitions](EXTRACTION.md#leases-and-retries).

Before reverting the extraction revision, stop workers, drain running jobs and coordinate the API rollback. The downgrade refuses running extraction jobs and removes its functions, views and dedicated login. Stored pages, jobs and audit history remain. Only the offline downgrade preview was tested.

The [storage migration](../backend/alembic/versions/0005_storage.sql) adds the RLS-protected `upload_tickets` table with unique SHA-256, metadata digest, byte and page counts, creator, timestamps and optional one-to-one revision link. `reserve_pdf` allocates or resumes an identical pending request. `complete_pdf` checks the object metadata and commits the revision, extraction job, audit row and ticket completion together. The runtime login receives two function grants and two restricted projections, `admin_uploads` and `admin_documents`. No provider-owned DDL or direct object writes occur. An offline downgrade refuses populated tickets. See the [Storage recovery guide](STORAGE.md).

The [admin revision](../backend/alembic/versions/0004_admin.py) adds eight restricted projections and two functions. `scholar.catalog_admin()` identifies an active admin. [write_catalog](../backend/alembic/versions/0004_admin.sql) accepts a fixed resource, optional item UUID, expected row revision and validated JSON fields. It performs the requested catalog mutation and inserts the actor-attributed event in the same transaction. The restricted API login gets view SELECT and function EXECUTE only for these new objects. Reverting just this revision drops the command, views and role check. Existing records and audits remain intact. Coordinate an application rollback before removing the views.

Row level security is enabled on all 31 tables. The baseline revokes schema usage and table privileges from PUBLIC, anon, authenticated and service_role. The [Auth revision](../backend/alembic/versions/0002_auth.py) uses six policies and two functions. [The catalog revision](../backend/alembic/versions/0003_catalog.py) adds SELECT on two session-filtered views for scholar_api. See [security boundaries](SECURITY.md). Keep `scholar` outside exposed Data API schemas. Schema ownership and BYPASSRLS can bypass RLS. The privileged development login is reserved for migration, verification and approved private imports. See [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html).

The baseline defines 26 application primary keys, 41 foreign keys, 20 additional unique constraints, 43 checks and 16 explicit indexes. PostgreSQL also builds indexes for primary and unique keys. The explicit indexes cover examination filters, syllabus and chunk scope, model dimensions, job claims, conversation history, usage and audit lookups. The frozen SQL lists each column and index.

## Review and operate

From the project root, using the [development configuration](SUPABASE.md), inspect metadata and run the separate integration checks.

```powershell
.\scripts\supabase-dev.ps1 -Action Inspect
.\scripts\supabase-dev.ps1 -Action VerifySchema
.\scripts\supabase-dev.ps1 -Action Check
```

Inspect and Check are read-only. VerifySchema runs a read-only inventory and temporary writes inside a rolled-back development transaction. The regular offline suite skips these opt-in tests.

Render the upgrade for review from the repository root. No database connection is required.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
Pop-Location
```

For an approved development baseline, use `.\scripts\supabase-dev.ps1 -Action Migrate`. The saved project already has this baseline. Confirm the saved target before any execution. The runner accepts only development settings, acquires a PostgreSQL transaction advisory lock, rejects an unfamiliar existing schema and pins the revision. It creates the private namespace and passes its open connection to Alembic. SQLAlchemy commits only after the metadata, access, pgvector and rollback-only ORM checks pass. A failure before commit aborts the DDL transaction. For an interrupted commit, inspect the revision first.

Treat applied migration files as immutable. Future revisions should use a new revision ID, a reviewed upgrade and rollback plan, an updated migration runner and tests against a separate Supabase test project. Do not point autogeneration at provider-owned schemas. The offline SQL preview lacks the runner's environment, lock and verification checks.

## Backup and recovery plan

1. Before any later destructive change, verify plan-specific [Supabase backup and restore coverage](https://supabase.com/docs/guides/platform/backups). Prepare an encrypted logical backup of the application schema and data outside this repository. Record the database version, extension versions, Alembic revision and backup time.
2. Include a supported recovery path for Supabase Auth identity references. Archive authorized Storage objects separately with a checksum manifest. Preserve encryption keys and deployment configuration in the secret manager.
3. For a fresh, empty baseline the downgrade preview refuses populated application tables, drops in dependency order without CASCADE and leaves shared extensions intact. No live downgrade has been executed. Prefer a forward repair for a populated project.
4. Restore first into an isolated project. Verify identity references, revision, row counts, RLS and least-privilege behavior, source checksums and vector dimensions before changing traffic. Keep the original intact until validation and approval.
5. Proposed pilot goals are daily backups, weekly recovery drills, at most 24 hours of data loss and recovery within 4 hours. No scheduled backups, point-in-time recovery or restore times have been verified.

## Learning exercise

Run Inspect and find the revision in the development dashboard under the `scholar` schema. Explain which part of the system owns each profile key and why a rolled-back test can verify real writes without leaving a synthetic branch behind.
