# Application architecture

## Web client

The [React client](FRONTEND.md) serves a public overview at `/`, a service check at `/status` and a fallback for unknown paths. Vite and Tailwind build static assets from `frontend/`. React Router owns page navigation. The page keeps tool descriptions, language selection, section navigation and dialogs local. Descriptions explain workflows and contain no sample academic records or generated answers.

TanStack Query starts a cancellable, unauthenticated `GET /health/live` when the status page opens. An explicit user action retries the check. Production defaults to the same origin. A separate static host must route page requests to `index.html`, preserve API paths and configure the public HTTPS API origin.

The [student authentication screens](STUDENT_AUTH.md) use a per-tab session store outside the query cache. The browser calls FastAPI and receives an in-memory access token and a path-scoped HttpOnly refresh cookie. Only a successful `GET /v1/auth/me` can reveal the account view. API endpoints continue to check the live session and database roles independently. A public verification URL lets the browser recognize the project's email links without accessing any project keys.

The [dashboard](DASHBOARD.md) mounts only after profile verification. React Router keeps the chosen academic IDs in the URL. TanStack Query loads each collection after validating its parent selection. The catalog API reads the session-filtered views from Module 5. The client checks the returned scope before rendering the outline, then filters topic titles locally. Changing the subject cancels requests for its previous version.

The [AI Tutor](CHAT_UI.md) uses the existing conversation API. The protected page loads history in reverse chronological pages and renders it oldest first. A new chat starts from the selected syllabus version. Optional unit and topic selectors come from its validated outline. Each new question has a UUID. The browser retains the same payload for retries until resolution or navigation. A separate checked history read supplies the original excerpt to the source viewer. Markdown and math rendering load on demand.

## Current request flow

```text
PowerShell environment + optional root .env
    -> Settings validation
    -> create_app() registers health, auth, catalog, admin, document, extraction, review, index and search routes
    -> Uvicorn serves HTTP on loopback
    -> GET /health/live -> Liveness -> JSON
    -> GET /health/ready -> worker thread -> SQLAlchemy -> Psycopg -> Supabase
    -> GET /v1/catalog/* -> verified identity -> session transaction -> published views -> response models
    -> /v1/admin/* -> active admin role -> filtered views or audited command -> response models
    -> POST /v1/admin/documents -> PDF validation -> ticket -> private Storage -> verified draft + queued job
    -> /v1/review/documents -> verified staff role -> page decisions and academic approval
    -> /v1/admin/documents/{version_id}/publish -> current outline and scope -> atomic release
    -> POST /v1/retrieval/search -> check catalog -> local query embedding -> recheck session
        -> current published chunks -> exact pgvector ranking -> usage and cited results
    -> POST /v1/answers -> reuse scoped search -> budget whole passages -> LangChain and Qwen3
        -> match the quotation -> recheck evidence and session -> cited answer or empty result
    -> GET /v1/pyq/* -> live catalog scope -> verified exam view -> filtered records or session counts
    -> /v1/review/question-families -> staff decision -> update memberships and audit atomically

Separate worker process
    -> PostgreSQL job lease -> verified private download -> disposable PDF parser
    -> digital text or local OCR -> clean text -> atomic page save -> review_required

Separate indexing process
    -> admin-selected approved spans -> scoped worker lease -> local CPU embeddings
    -> recheck approval and scope -> atomic chunks, spans, vectors and usage record
```

| File | Responsibility |
| --- | --- |
| `backend/app/main.py` | Build an independent FastAPI instance, select local documentation availability and register routes. |
| `backend/app/core/config.py` | Resolve the optional environment file relative to the repository and validate immutable settings. |
| `backend/app/core/logging.py` | Configure the application logger once, independently of Uvicorn loggers. |
| `backend/app/api/health.py` | Separate liveness from the SQL readiness probe. |
| `backend/app/db/session.py` | Construct the lazy pool and run a read-only database check. |
| `backend/app/db/check.py` | Run the same probe from a command line with sanitized diagnostics. |
| `scripts/supabase-dev.ps1` | Configure and verify Windows development credentials outside the repository. |
| `backend/tests/test_config.py` | Check defaults, the example file, process overrides and validation failures. |
| `backend/tests/test_health.py` | Check the response, allowed method, OpenAPI and restricted documentation. |

The factory accepts settings explicitly so tests can exercise multiple environments in one process. Uvicorn invokes the same factory without arguments. Settings are evaluated at startup. The application logs only the validated environment name during initialization. Browser origins are explicitly configured.

## Service boundaries

The backend uses a modular FastAPI monolith and a separate worker. Student authentication screens use the existing Supabase Auth integration through FastAPI. FastAPI verifies identities and enforces permissions. SQLAlchemy repositories access Supabase PostgreSQL. Historical questions require reviewed SQL records. Grounded explanations use approved passages selected through pgvector.

Each app lifespan owns a lazy engine built from [Supabase connection settings](SUPABASE.md). Missing settings leave liveness available while readiness reports 503. A successful probe verifies connectivity only. The [private schema](DATABASE_SCHEMA.md) is managed separately through Alembic. The [authentication layer](AUTH.md) binds each verified user session to a database transaction through the restricted scholar_api login. Owner policies apply to profile, role and history reads.

## Academic pilot

[Module 16](VISION.md) separates recognition and solving. An authenticated upload passes through a bounded multipart parser and a disposable local OCR process. The server returns text candidates and a short-lived signed receipt. A new request carries the student-confirmed text and catalog selection. The solver handles supported linear equations and directed paths locally. Course questions reuse the academic router and its verification rules. There is no image table or Storage upload.

[Module 15](CONVERSATIONS.md) stores paired turns in the existing PostgreSQL history tables. An initial owner-scoped read checks the version, existing turn ID and conversation revision. Recognized follow-ups can use a compact focus from the last turn. The connection is released before model work. A second transaction checks the live session again and locks the thread before committing both messages. History reads recheck quotations and verified PYQ pages.

[Module 14](ROUTING.md) exposes one single-turn endpoint over the PYQ and answer services. A local rule set produces a typed plan. A live database session checks the published selection, subject and unit before any academic read. A mixed request retrieves original records, makes at most one answer request and checks the same historical results again before returning them. The application logs the request ID, outcome and elapsed time. A direct call to `/v1/query` creates no conversation rows.

[Module 13](PYQ.md) answers historical queries with parameterized SQL over reviewed records. The published syllabus, exam approval, release event, page text and current unit mappings must agree. The service filters before ranking sessions, counts at most one occurrence per reviewed family and session, and keeps unknown metadata explicit. The language model and vector index have no role in assembling these results.

[Module 12](ANSWERS.md) reuses the retrieval service inside FastAPI. The generation worker accepts one local request at a time. A LangChain prompt separates instructions from JSON-encoded user data. The model returns a passage number and extractive answer. The backend checks the quote against the selected text and calculates precise citation offsets. A final transaction verifies all context passages, checks the live session and records usage. No database connection is held during normal model inference.

[Module 11](RETRIEVAL.md) uses a bounded, lazy query encoder in the API process. Two short transactions check access before and after local encoding. One SQL statement validates source eligibility and ranks matching chunks in the same snapshot. Each completed search writes one usage entry. Empty evidence stays empty.

[Module 10](INDEXING.md) keeps model inference outside HTTP requests and database transactions. The admin provides offsets in the reviewed page and verified unit and topic IDs. The worker checks out a bounded selection. A short-lived interpreter uses pinned local weights. PostgreSQL validates the selection again before committing a complete generation. A model-specific query encoder shares the same weights and pooling rules. Student retrieval remains a separate read path.

[Module 5](CATALOG.md) provides a private, transactional metadata import and six authenticated catalog selectors. The AIML semester 5 pilot covers AL-502 and AL-501, with DBMS Unit II first. Document storage, review evidence, cohort confirmation, reviewer assignment and publication remain pending. There is no student write path to the academic tables.

[Module 6](ADMIN.md) adds a separate admin router to the same FastAPI process. A verified session and current database role gate the administrative views. A single PostgreSQL command checks the revision and source before changing a record and recording an audit event. The application continues to use the restricted login for all HTTP requests.

[Module 7](STORAGE.md) introduces four document operations. Uploads use a short reservation transaction, a private Storage transfer and a completion transaction. The download proxy verifies bytes before returning an attachment. The parser runs in a separate interpreter.

[Module 8](EXTRACTION.md) processes one uploaded draft at a time per worker. The claim and final save use separate transactions so a download or slow scan holds no database connection. The worker checks the private bucket and bytes, then starts a fresh parser without service credentials in its environment. A lease and increasing attempt number prevent late results from replacing newer output. A successful save records all pages and the audit event together. Admins can inspect progress and page text or retry failed drafts. Student selectors continue to require publication.

[Module 9](REVIEW.md) reads eligible uploads through staff-only views. The API binds a verified identity and sends each typed decision to `scholar.review_document`. A document lock and the latest review event ID protect against stale edits. The database preserves original extraction, appends the decision and writes a minimal audit record. Approval of an exam also records its paper, verified questions and unit mappings atomically. Publication checks the current outline and active reviewer role under the same advisory lock as catalog edits. The catalog continues to apply the source, status and effective date filters on every request.
