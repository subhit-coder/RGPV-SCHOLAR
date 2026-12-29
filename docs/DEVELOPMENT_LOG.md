# Development log

## 2026-12-29 · Module 20

**Status** — [AI Tutor and source viewer](CHAT_UI.md) implemented and tested. Awaiting acceptance before Module 21.

Frontend 0.20.0 connects the student dashboard to the existing 0.18.0 backend. A student can create a conversation for a published syllabus, filter by unit and topic, ask follow-ups, view verified records, recheck original excerpts, page through history, rename and confirm deletion. No schema, Auth, Storage, email or publication change was made.

### Verification

- Final frontend checks passed Biome, TypeScript, Vite, 83 unit and component tests and 29 Chrome tests. Seven Chrome cases cover chat, including the two different source references in a mixed answer, a Hindi dark layout at 320 px, selected accessibility rules, replay after a lost receipt, revision conflicts and revocation before opening a source.
- The offline backend run passed all 630 tests with three opt-in cloud tests deselected. Ruff and format checks passed across 146 files. The separate development `VerifyChat` run used synthetic users, local inference and rollback. It checked a verified quotation on page 6, replay, stale revision rejection, owner isolation, follow-up context, two history pages, changed evidence, session revocation, withdrawal and deletion. The fixture confirmed cleanup.
- With the real local API, anonymous history returned 401 with no-store. The CORS preflight returned 200. Fresh browser profiles for development and locally routed build assets redirected from chat to sign-in before accessing history.
- Production dependency audit initially reported a nested older KaTeX. The override and corrected lockfile resolved both paths to 0.19.4. The subsequent npm audit reported zero known vulnerabilities. No installation scripts ran.

The first source test counted reads and failed when development issued two. The test now verifies that the specific turn cursor was requested and the original content was shown. The first append completes before opening its new history. Conflict handling refreshes the thread before prompting for a reload. Separate tests for 409 and 401 prevent simulated revocation from interrupting the conflict check.

The browser used isolated fixtures for authenticated requests. The [pilot](CATALOG.md) remains private. A real student conversation with published material and new-inbox delivery have not been verified. A full PDF is outside the current student response contract. The walkthrough under the ignored `.tools/ai-tutor.pdf` contains only synthetic test screens.

## 2026-12-29 · Module 19

**Status** — The [student dashboard](DASHBOARD.md) is implemented and verified with isolated browser tests and separate development database checks. The user requested progression to Module 20.

Frontend 0.19.0 adds a protected catalog reader to the existing account and Syllabus Guide flows. Branch, semester, subject and version choices determine the published outline. Search keeps original topic positions and source metadata. The API remains at 0.18.0. No new dependencies, credentials, schema changes or publications were needed.

### Verification

- Rechecked Module 18 before integration. All 43 existing frontend unit and component tests and seven Chrome auth cases passed. The backend passed Ruff, format checks across 146 files and 630 offline tests. Three opt-in cloud tests were deselected.
- The final frontend passed Biome, TypeScript, the Vite production build, 62 unit and component tests and 22 Chrome tests. Browser coverage includes synthetic registration with a leading-zero code, profile verification, dashboard navigation, cookie restoration, withdrawal, retry, delayed responses, logout across tabs and accessibility checks on desktop and a 320 px Hindi dark layout.
- Development AuthCheck verified the restricted login, denial of anonymous access, signing keys and email confirmation settings. API liveness and database readiness returned 200. A real browser preflight for catalog authorization returned 200 and an anonymous catalog GET returned 401 with no-store.
- The separate development VerifyCatalog run confirmed two private pilot references without files or units. Session-bound PostgreSQL checks passed for pagination, version isolation, source gates, ordered units, 401, 404 and rollback. The synthetic session bypasses real sign-in only inside the transaction test.
- Fresh Chrome visits to the development dashboard and locally routed build each returned to sign-in after a 401 refresh without requesting the catalog. The first preview harness rewrote an origin directly and reached account recovery. Forwarding the request through a same-origin test proxy resolved the routing error. No deployment was performed.

The first withdrawal test matched both the introductory sentence and the heading. It now targets the heading. A test-only promise helper was adjusted to the existing ES2023 TypeScript target. No private records or email requests were used in the new browser checks. Live registration, inbox delivery and a real authenticated dashboard session remain outstanding.

## 2026-12-29 · Module 18

**Status** — [Student authentication screens](STUDENT_AUTH.md) implemented and tested automatically. The user requested progression to Module 19 while inbox testing remains open.

Both packages are at 0.18.0. Added English and Hindi screens for registration, verification, login, recovery, reset and a protected account view with sign-out. The new FastAPI `GET /v1/auth/email-link` operation supplies the public verification URL for matching pasted links. The application requires no new dependency, email template, database migration or new key.

### Verification

- 621 offline backend tests passed. Three opt-in cloud tests were deselected. The lock check and Ruff checks passed. The frontend passed Biome, the TypeScript and Vite build, 38 unit and component tests and 12 Playwright tests in Chrome.
- A separate development AuthCheck verified the restricted login, anonymous denial, project signing keys and email confirmation settings. With the saved development configuration, a fresh Chrome profile received HTTP 200 for liveness, database readiness and the email link configuration. Anonymous profile and cookieless refresh both returned 401.
- Browser auth tests intercepted the API using isolated synthetic data. They checked link rejection, OTP submission, form validation, an HttpOnly cookie on reload, two-tab logout, rate limiting, profile failure and failed sign-out. The five guest forms fit a 320 px viewport and passed the selected axe checks.

### Findings and limits

The router could commit the navigation after the form updated its state. An effect cleared the pending email too soon. Cleanup now runs on screen changes and retains the email only on the matching confirmation screen. Both browser regression cases passed on the final run. A pasted link supplies its own proof. A numeric code requires the account email.

The initial automated run sent no real email and did not sign in to, create or change a real account. The subsequent live check is recorded separately below.

### Live check and signup error handling

The local React page, FastAPI liveness and PostgreSQL readiness checks passed. The public verification endpoint matched the saved development project. The initial sign-in returned 401. A later registration attempt returned a neutral 202, while the user also reported seeing a delivery restriction. A read-only count over the preceding 15 minutes showed no new signup or confirmation send timestamp when checked. A verification attempt returned 401. The operator confirmed that custom SMTP was off. These checks establish neither successful delivery nor the cause of every request failure.

The original provider adapter treated all 400 and 422 signup responses as neutral. The revised adapter maps recognized restrictions and password or email validation failures to fixed messages. Unknown and duplicate-account responses stay neutral. Regression checks passed with 630 offline backend tests, 43 frontend unit and component tests and 13 Chrome tests, including a synthetic delivery restriction. Biome, Ruff and the production build also passed.

The operator checked the organization team and confirmed the new test address was outside its active members. With [the built-in sender](https://supabase.com/docs/guides/auth/auth-smtp), this blocks verification mail to that address. No team invitations or SMTP changes were made. General student registration requires a configured delivery service and a separate delivery test.

A subsequent live signup attempt returned 429. The [development SMTP guide and optional email templates](../emails/README.md) are local. Custom SMTP saving and template installation have not been confirmed. No further messages were requested during Module 19.

## 2026-12-28 · Module 17

**Status** — [React application and design system](FRONTEND.md) verified locally. The user confirmed progression to Module 18.

Created the `frontend/` package at 0.17.0. The landing page includes an English and Hindi overview, an interactive tour, a searchable guide to four tools, FAQs and theme preferences. The status screen checks the existing `GET /health/live` route. The public guide contains no synthetic academic records. No changes were made to authentication, Supabase, database revision `0012_chat` or backend OpenAPI 0.16.0.

### Verification

- Node.js 24.18.0 and npm 11.16.0 installed the locked dependency tree. The working folder and a clean offline install both passed Biome, TypeScript, the Vite production build and all 16 Vitest checks.
- Six Playwright tests passed in headless desktop Chrome. English and Hindi were checked at 320, 360, 390, 710, 768, 800, 971, 1024, 1280 and 1440 px. The headline fit on two lines and no horizontal overflow was detected. Automated axe checks found no violations under the selected rules on the tested states.
- The network failure test blocked the API, displayed the retry state and received HTTP 200 from the real local FastAPI process after removing the block. No database or student session was required.
- A separate production bundle preview loaded the local illustration and fonts, opened a filtered guide and recovered from an unknown route. The preview made no off-site page requests. The production JS bundle measured 102.87 kB gzipped. The uncompressed-on-disk PNG file is 1,342,085 bytes.

### Findings and limits

The initial component test could see both mobile and desktop entry buttons because jsdom did not apply responsive layout rules. The menu now renders its entry only while expanded. jsdom also lacked native modal methods, so the unit test simulates them and Chrome checks real focus behavior. React development mode could cancel and restart the first status request. The network test now blocks the endpoint until the offline state is visible.

The guide is a preview. Browser sign-in, student data access, physical devices, screen reader testing, other browser engines and production hosting remain unverified.

## 2026-12-28 · Module 16

**Status** — [Image question processing](VISION.md) implemented and verified in development. The user confirmed progression to Module 17.

OpenAPI 0.16.0 includes authenticated preview and solve operations. The locked environment adds Pillow 13.0.0. Recognition uses the existing English and Hindi OCR packs. No new migration, storage bucket, provider key or hosted vision model was needed.

### Verification

- 619 offline tests passed in both the working environment and an isolated locked installation. Three opt-in database tests passed separately. The live schema matched 30 application tables, 31 RLS checks, 21 explicit indexes and 207 ORM columns. The TLS and rollback-only vector checks passed.
- [VerifyVision](../backend/app/db/verify_vision.py) exercised generated PNG, JPEG and WebP files through TestClient with synthetic identities, development PostgreSQL and local models. A printed DBMS question matched the reviewed text on synthetic page 2, including source ID and character offsets. The API blocked an unconfirmed request, a different user, a mismatched subject and a withdrawn syllabus.
- The equation `2x + 3 = 11` returned `x = 4` in four steps. The chart `START -> READ -> END` reached the correct endpoint. Two numbered questions required a choice. Selecting the missing 2001 paper returned insufficient evidence and no steps.
- The academic answer produced two temporary usage rows and no chat. After rollback, a separate read-only inventory showed revision `0012_chat`, two private AIML references and no published versions, files, chats, messages, usage rows, documents, questions, chunks or vectors.

### Findings and limits

The Hindi fixture lost spaces, and the first arrow detector rejected the generated rightward chart. The detector now checks a continuous shaft, the location of the arrowhead and narrowing at its tip. The leftward and missing-arrow fixtures still require clarification. The receipt is process-local and expires in ten minutes. Real student photos, handwriting, general diagrams and browser interaction remain untested.

## 2026-12-28 · Module 15

**Status** — [Private conversation history](CONVERSATIONS.md) implemented and verified in development. The user confirmed progression to Module 16.

The approved `0012_chat` migration added three columns, one unique index and two restricted functions to the existing private schema. No new package, credential or model was required. The API exposes six authenticated conversation operations in OpenAPI 0.15.0. POST `/v1/query` remains a separate single-turn route.

### Verification

- The offline suite reached 542 passing tests in the existing environment and in an isolated locked installation. The three opt-in cloud tests passed separately. The live inventory matched 30 application tables, 31 RLS flags, 21 explicit indexes and 207 ORM columns. TLS and pgvector checks passed.
- The [chat verifier](../backend/app/db/verify_chat.py) used synthetic identities, temporary reviewed pages, the real development database and local E5 and Qwen3. FastAPI injected the identities. PostgreSQL checked the live sessions. A Hinglish question and “Isko dobara samjhao” both cited page 6. Two completed turns produced four message rows and two answer usage rows. Retrying the first request returned the same turn. A conflicting payload and stale revision were rejected.
- A second student could neither list the thread nor access, edit, append to or delete it. Pagination returned two complete turns in order. A changed chunk hid the replies. Restoring the chunk restored the quotation. Revoking the student's session blocked reads. Withdrawing the syllabus hid responses, and deletion by the owner removed the messages.
- The final read-only inventory showed `0012_chat`, two private AIML references, no published versions and zero conversations, messages, feedback rows, document versions, Storage objects, papers, staff assignments, chunks, vectors or indexing, retrieval and answer usage rows.

### Failures and remaining limits

An initial chat creation check returned 503 without a confirmed cause. A retry exposed a separate token counting error. Both transactions rolled back to `0011_pyq`. Compiling the pinned tokenizer before encoding fixed the follow-up. An installed-tokenizer regression now covers this path. After commit, an additional history check encountered PostgreSQL cancellation `57014`. The history query now limits candidate messages before joining replies and checking quotations. The complete chat rerun passed. A single rerun cannot establish the cause or rule out intermittent timeouts.

Historical context is a bounded extract from one preceding turn or a reviewed question selection. It is not a whole-thread summary. The latest successful run measured 11,608 ms and 6,997 ms inside the router for the two questions, excluding chat persistence. No real browser login, published RGPV material, simultaneous delivery test or production capacity measurement was involved.

## 2026-12-28 · Module 14

**Status** — [Single-turn routing](ROUTING.md) implemented for development. The user confirmed progression to Module 15. No migration, third-party model call, new credential, deployment or real academic upload was needed.

The [development verifier](../backend/app/db/verify_routing.py) ran 15 routing requests on the existing Supabase project. It created two synthetic papers, grouped one question from each and used the ten synthetic teaching pages from retrieval. FastAPI injected temporary identities instead of decoding browser JWTs. PostgreSQL still verified the sessions and roles. Ten initial requests, including exact marks and session filters, literal text, repeats, last exam, clarification, missing paper and the image fallback, created zero search or answer usage rows.

| Request in the successful run | Evidence or decision | TestClient elapsed time |
| --- | --- | --- |
| Hinglish concept | Quoted the expected teaching passage on page 6 | 11,636 ms |
| Explain the synthetic 2001 question | Returned the correct original question and a separate quotation from page 2 | 10,431 ms |
| Unsupported concept | Returned insufficient evidence | 3,424 ms |

These are single measurements including network and savepoint overhead. The three requests accounted for six temporary search and answer usage rows. Withdrawing one synthetic paper removed both the 2001 match and the repeated group. The independent search regression found the relevant first passage in all nine supported cases and correctly returned no match in only one of three unsupported cases. Passage retrieval alone remains insufficient for answering.

### Run history and limits

The existing environment and an isolated locked install each passed 497 offline tests. Three live tests were deselected in those runs and verified separately. The 36 development examples matched the expected route and exam mode in 12/12 English, 12/12 Hindi and 12/12 Hinglish cases. These examples were used during development. The final offline suite includes five additional wording regressions added after the successful live run. Ruff checked 126 files. OpenAPI 0.14.0 requires bearer authentication for POST `/v1/query` and exposes the shared wording filter on all three PYQ GET paths.

The Windows sandbox blocked the asynchronous test client's local socket. The offline runs used normal local loopback. An initial development run stopped with a database error. A subsequent run passed the routing fixture and then received HTTP 503 during the existing retrieval checks. The complete rerun passed, including stale data, publication and rollback checks. The initial errors could not be attributed to a confirmed cause. The verifier now reports the failing search number and safe database diagnostics.

A final read-only inventory found revision `0011_pyq`, two private AIML references, zero published versions and no exam records, mappings, groups, review events, files, chunks, embeddings or remaining search, answer or index usage rows. The three separate cloud tests passed, including the restricted TLS connection and schema checks. No real student or real-paper accuracy claim follows from these synthetic checks. Image understanding and persistent chat history remain future modules.

## 2026-12-28 · Module 13

**Status** — [Verified previous-year questions](PYQ.md) implemented and tested on development Supabase. The user confirmed progression to Module 14.

Applied the approved `0011_pyq` migration. It adds an optional verified year, two restricted views and an audited staff command for human-reviewed question groups. The student routes use exact filters and preserve the original page and document reference. The latest result describes available verified evidence. The university's actual last examination remains unknown.

### Verification

- Both the existing and clean Python environments passed 402 offline tests each. The three opt-in database tests were excluded from each offline run and passed separately after migration. Verified TLS, schema isolation, 30 application tables, 31 RLS checks, 20 explicit indexes, 204 ORM column names and nullability flags, and pgvector 0.8.2.
- The [PYQ verifier](../backend/app/db/verify_pyq.py) exercised five synthetic exam papers and six questions through FastAPI. It injected test identities in place of browser sign-in and JWT decoding. PostgreSQL checked the actual session and role permissions. Five questions were eligible after publication. The future paper was excluded. The verifier checked the combined filters, pagination, unknown marks versus zero, an unverified year in a session label and a known year with no exact date.
- Three approved questions covering two sittings counted as two. Filtering to one sitting or withdrawing the second paper removed the repeat result. The rerun against the committed revision also excluded results after revoking a reviewer role, membership, unit mapping or paper approval, or breaking the match to the reviewed page. Separate checks covered denied student writes, conflicting membership, stale edits, three audit events and parent withdrawal.
- The transaction rolled back. A separate read-only check confirmed revision `0011_pyq`, two private AIML references, zero published versions, no staff assignments and zero documents, Storage objects, exam papers, questions, mappings, groups, memberships, PYQ audit rows or review events.

No real AL-502 or AL-501 exam material was provided. The pilot cannot yet report a historical frequency or verified latest paper for either subject. A real-paper comparison, browser workflow and independent evaluation remain pending.

## 2026-12-28 · Module 12

**Status** — [Cited answers](ANSWERS.md) verified in development. The user confirmed progression to Module 13.

Locked LangChain Core 1.9.7 and LangSmith 0.18.3. The answer chain disables tracing and runs the pinned local Qwen3 0.6B Q4 ONNX model. The [installer](../backend/app/rag/assets.py) verified the tokenizer, graph and model data. No hosted generation service, external model key or paid inference request was used. A first interrupted migration left the database at `0009_retrieval`. A read-only inspection confirmed the previous revision and no fixture data. The approved retry committed `0010_answers` after the migration checks.

### Synthetic answer evaluation

The [answer verifier](../backend/app/db/verify_answers.py) used the English ten-page teaching fixture with real local generation, the LangChain pipeline and Supabase pgvector. The 15 questions cover English, Hindi and Hinglish. Each language has three answerable questions, one unrelated question and one question about a missing detail. Student identities were injected in FastAPI for this rollback-only test. This bypasses browser login and JWT verification. Real session checks ran in PostgreSQL.

| Run | Expected page, concept and exact quote | Correct empty results | Median / maximum response time |
| --- | --- | --- | --- |
| Initial completed migration check | 8/9 | 5/6 | 5,459 / 10,725 ms |
| Committed schema with updated checks | 9/9 | 6/6 | 6,270 / 10,320 ms |

The original model returned only a source number for a B-tree question and copied a definition for a textbook pagination request. We added one bounded retry for the source-only shape and required explicit page evidence for recognized pagination requests. The final rerun used those same examples. It establishes regression coverage. It cannot estimate independent accuracy or generalization. The nine returned quotations all matched the expected reviewed page and labeled concept. There were no quotations for the other six requests. A separate test of new student questions and faculty-reviewed sources remains necessary. Timings include local TestClient processing, cold start on the first query and remote database savepoint overhead.

The rerun recorded 2,232 prompt tokens and 253 generated tokens across all 15 requests, including the retry. Five requests stopped before generation and one invalid completion was suppressed. Reusing another student's search, changing a title or body and withdrawing the source between search and finalization all blocked the response. After rollback, a read-only inventory confirmed revision `0010_answers`, the two original private references, zero published versions and no staff assignments, documents, Storage objects, index data or search and answer usage rows.

The project environment and a fresh offline isolated install each passed 352 tests. All three opt-in cloud tests passed separately. Ruff verified 111 Python files. OpenAPI 0.12.0, Windows launcher parsing and both offline migration directions passed. The CI workflow now installs the generation assets. No hosted workflow or deployment was run.

## 2026-12-28 · Module 11

**Status** — [Filtered passage search](RETRIEVAL.md) verified on development. The user confirmed progression to Module 12.

Applied the approved `0009_retrieval` revision and confirmed the committed function permissions. Both the migration transaction and a separate rollback-only verification exercised real pgvector search with temporary catalog, student, reviewer and admin data. The rerun also checked invalid vectors, incompatible model revision, cross-branch selection, out-of-range result counts and a topic without a unit directly at the database boundary.

On twelve synthetic questions, all nine answerable questions had the expected passage first. Mean precision@5 was 0.20 and recall@5 was 1.00 with one relevant page per answerable question. Of 17 returned passages, nine were relevant. Only one of three unsupported requests produced an empty set. The committed-schema run took 4,636 ms for the cold request and 1,652.5 ms median over all twelve requests. This TestClient timing includes database savepoints, uses injected identities and excludes real browser traffic and JWT verification. It is a functional check on a small fixture.

The project and fresh isolated environments each passed 297 offline tests. Three opt-in cloud tests passed separately, including TLS readiness, the 203 ORM columns and all 31 RLS checks. Ruff passed across 100 Python files. OpenAPI 0.11.0, migration preview, PowerShell parsing and local documentation links passed. A final read-only check verified two original private AIML drafts. No published syllabi, staff roles, Storage objects, academic documents, pages, jobs, index rows, retrieval usage or synthetic review records remained. No real course content or generated answer was evaluated.

## 2026-12-28 · Module 10

**Status** — [Document chunking and embeddings](INDEXING.md) verified in development. The user confirmed progression to Module 11.

Locked ONNX Runtime 1.32.0, Tokenizers 1.0.1 and NumPy 2.5.5. Verified the pinned E5 Small INT8 conversion and tokenizer hashes. A generated Hindi and English sample produced five passages with a maximum of 381 input tokens. The query and passage adapters each produced 384-dimensional vectors. The tests also encoded synthetic Hinglish text. No retrieval quality scores were measured.

Applied the approved development migration `0008_indexing`. The [integration verifier](../backend/app/db/verify_index.py) registered synthetic selections, ran a real CPU model and stored three normalized vectors in Supabase pgvector. It checked corrected text, exact offsets, topic membership, private reads, duplicate requests, lease conflicts, input token counts, invalid-vector rollback, successful replacement without duplicate rows and withdrawal during indexing. The separate restricted-login check ran synthetic inference without taking a job.

The committed schema matched 203 ORM columns, 31 RLS flags and 20 explicit indexes. The current and isolated Python environments each passed 256 offline tests. Three opt-in cloud tests passed separately. A read-only inventory matched both private pilot references. Zero indexing jobs, plans, spans, chunks, model rows, vectors, indexing usage or audit entries remained. No permanent staff assignments, academic files or publication were introduced.

## 2026-12-28 · Module 9

**Status** — [Academic verification and publication](REVIEW.md) verified on development. The user confirmed progression to Module 10.

The initial inventory showed revision `0006_extraction`. Applied the approved `0007_review` transaction with RLS on the private event table, five restricted views and database commands for academic verification and publication. The committed schema passed all 29 RLS checks, 18 explicit index checks and 187 column comparisons. The API role and TLS readiness passed. No existing credential or staff role was changed.

The [live verifier](../backend/app/db/verify_review.py) used temporary identities and synthetic records. A student could read the synthetic outline only after release and before withdrawal. Stale decisions, unchecked pages, an outdated preview, missing rights confirmation, an invalid unit and reviewer publication were rejected. Rejection, reopening, raw OCR preservation, exam approval with unknown marks and date, notes approval, publication and audit checks passed. The module used no real PDF. Private attachment handling was tested offline with an intercepted Storage call. Permanent staff login remains untested.

After rollback, a separate read-only check matched both original AIML references. There were zero published syllabi, staff assignments, Storage objects, document revisions, extracted pages, ingestion jobs, exam papers, questions, review rows or review audit events. The current and fresh isolated installations each passed 213 offline tests. All three opt-in cloud tests passed separately. Ruff passed on 81 Python files.

## 2026-12-27 · Module 8

**Status** — PDF extraction and OCR verified in development. The user confirmed progression to Module 9.

Applied approved migration `0006_extraction` with the restricted worker login. The API and worker permission checks, all 28 RLS flags, 177 column comparisons, real worker login, private bucket, pgvector and TLS readiness passed. The current and fresh isolated environments each passed 163 offline tests. Three separate opt-in cloud tests passed. Ruff checked 74 files. A fresh download of the pinned OCR data passed SHA-256 verification.

The [live verifier](../backend/app/db/verify_extraction.py) used one temporary synthetic PDF and test identities. It switched database roles inside a rollback fixture and exercised actual Storage, PostgreSQL, the API and the parser. Delayed retry, simulated expiry, stale worker rejection, invalid batch rejection, admin retry, digital text, OCR, page numbers, student denial and audit passed. Cleanup was confirmed through the Storage metadata. A separate read-only inventory found zero objects, tickets, versions, pages and jobs, with both private draft syllabus references intact.

The [local tests](../backend/tests/test_extraction.py) also checked a selectable header over a scan and a generated Hindi line. Keeping the parser's original order preserved conjuncts on this sample. Hindi spaces were unreliable. No academic OCR benchmark, sustained parallel worker test, permanent admin session or production deployment was performed. See the [worker runbook](EXTRACTION.md).

## 2026-12-27 · Module 7

**Status** — development Storage integration verified. The user confirmed progression to Module 8.

The project owner approved the private bucket, temporary PDF exercise and database migration. The masked Windows setup saved the server credential outside the workspace. Provisioned `scholar-academic` using the Storage API and verified private visibility, application/pdf and a 6 MiB limit. The lock selected PyMuPDF 2.3 and python-multipart 0.0.37. Applied `0005_storage` with 27 application tables and 28 RLS checks including Alembic.

The live [verifier](../backend/app/db/verify_storage.py) used synthetic identities, the restricted role and a real temporary PDF. It exercised reservation reuse, upload, byte-for-byte download, public and student denial, duplicate rejection, draft status, an audit event and a queued extraction job. The object was removed through the Storage API and the fixture transaction rolled back. An independent read-only inventory found one private target bucket, zero objects, zero tickets, zero document versions, zero jobs and two private syllabus drafts.

The current and isolated offline environments each passed 138 tests. Three separate opt-in cloud tests passed, with 177 ORM columns matched and TLS readiness verified. Ruff passed on 66 Python files. No real academic content, permanent admin assignment, OCR, extraction or publication was performed. See the [Storage guide](STORAGE.md) and [document API](API_DOCUMENTATION.md#private-documents).

## 2026-12-27 · Module 6

**Status** — admin APIs verified in development. The user confirmed progression to Module 7.

Applied the approved `0004_admin` migration. Executed the migration checks before commit and independently verified the committed schema and the two private pilot references. No permanent admin role, source material, publication or new credentials were created.

The [admin verifier](../backend/app/db/verify_admin.py) used synthetic student, reviewer and admin identities in a rolled-back development transaction. The HTTP client supplied synthetic identities in place of signed tokens. Live PostgreSQL enforced the session lookup, role check, scoped views and audited catalog mutations. The extended run exercised the 20 operations, including stale edits, duplicate handling, unapproved sources, publication locks, rejected access after role removal and cleanup. A permanent staff login has not been tested.

Both the project environment and a fresh offline installation passed 107 tests. Three opt-in cloud tests passed separately. The database schema, 168 ORM columns, 27 RLS flags, pgvector, TLS readiness and the existing private catalog all passed their checks. See the [operator guide](ADMIN.md) and [HTTP contract](API_DOCUMENTATION.md#catalog-administration).

## 2026-12-27 · Module 5

**Status** — development catalog verified. The user confirmed progression to Module 6.

The project owner selected third-year AIML, semester 5, DBMS Unit II and Operating Systems. Checked the course codes against the [official references](CATALOG.md#scope-and-pilot-inventory). Permission was reported and evidence is pending. Used AIML as an internal key. Left the effective date unset.

With separate approvals, applied `0003_catalog` to the development project and imported two private references. A repeat import in the transaction created no new drafts. A later read-only transaction matched both records and audit entries against the manifest. This left the document linkage empty and no unit or topic text was imported.

- Live PostgreSQL checks passed for schema privileges, the restricted API login, 168 ORM columns, RLS, pgvector and TLS readiness. The existing API credential was preserved.
- A rolled-back synthetic fixture verified source and version visibility, private drafts, idempotent imports, conflicting citations, stable IDs on edits, ordering, pagination, absent units and withdrawal. TestClient used a session-bound restricted connection to exercise the database-backed responses. No real student's token was used for these requests.
- Both existing and isolated offline runs passed 74 tests. The three opt-in database tests passed separately. Ruff lint and formatting passed on 48 Python files. The dependency lock passed offline validation.

The [catalog guide](CATALOG.md) records API use, operator commands, review requirements and interview practice.

## 2026-12-27 · Module 4

**Status** — development signup, confirmed login, access controls and browser password recovery verified. The user confirmed progression to Module 5.

The approved `0002_auth` revision introduced a dedicated API login, six policies and two session functions. An ambiguous text parameter in the initial synthetic fixture caused PostgreSQL error 42P08. Confirmed that the database was still at 0001 with no new role or policies, then made the fixture type explicit and reapplied. The migration committed after verification. No persistent synthetic users or assignments were added.

- The restricted login passed readiness. A separate rollback-only test verified two-user profile, conversation, message and feedback isolation, cross-user update denial, student role assignment, role escalation denial and session revocation.
- The committed schema and vector checks passed again. The actual Auth settings, ES256 public keys, email confirmation and publishable key were checked separately.
- Before the interactive prompt retry change, the regular and isolated offline suites each passed 44 tests and skipped three opt-in cloud tests. The initial interactive run was cancelled before signup. Nine targeted offline tests including the new prompt retry and redaction check passed after the change. Ruff checks passed on all 36 Python files.

See the [authentication guide](AUTH.md) and [API contracts](API_DOCUMENTATION.md).

The subsequent signup returned HTTP 202 and the user received the confirmation email. A read-only query matching the confirmation send time found one confirmed account. The CLI had not received the link. Added a separate TestLogin entry point for confirmed accounts. Three focused offline checks for the login shortcut, prompt retries and token extraction passed, along with lint and format checks.

The confirmed test account passed the live login, refresh and profile requests (HTTP 200). The API rejected student access to the admin endpoint (403), returned 204 on logout and rejected the old access token (401). The original verification happened outside the local POST /verify route.

The first recovery email redirected to the local Site URL before a callback was listening. Supabase had issued a session. The temporary loopback callback returned HTTP 200, but the user saw the missing-link message without password inputs. Added an email request form for missing or expired sessions. A fresh Chrome profile showed the email input and kept password entry hidden on a plain visit. Live recovery through this browser flow is separate from the FastAPI token-hash endpoint.

The browser retry reported HTTP 429 after the project sent a confirmation and a recovery email. Added visible progress, inline validation and distinct messages for rate limits, timeouts and network failures. Extended the development callback lifetime to 75 minutes. The user initiates each send. No automatic retries run. A local Chrome test with simulated responses verified invalid input, submit feedback, rate limiting and a successful retry. All nine JavaScript tests passed, including session expiry. The offline run passed 50 Python tests with three cloud checks excluded. Ruff passed on 38 Python files.

After the cooldown, a new recovery request reached Supabase and the browser displayed both new-password inputs. The user confirmed **New login verified**. The browser reached this status after updating the password, requesting global logout, verifying that the new password signed in to the same account and signing out that login. A read-only check using the signup and latest sign-in windows matched one confirmed test account with no remaining sessions. The original confirmation send time no longer matched after the reset. The FastAPI `/v1/auth/verify` and `/v1/auth/reset-password` routes still have offline coverage only for the verification step because the browser consumed the live links.

## 2026-12-27 · Module 3

**Status** — approved development baseline committed and independently verified. Waiting for user acceptance before authentication work.

The initial read-only inventory found PostgreSQL 17.12, an existing Supabase Auth identity table and pgvector 0.8.2 available for installation. Neither the scholar schema nor the extension existed. Added Alembic 1.20.1 and pgvector-python 0.5.1. After explicit approval, applied `0001_scholar` to the configured Supabase development project.

| Verification | Result |
| --- | --- |
| Migration transaction | 26 application tables, 16 explicit indexes, three role names and pgvector 0.8.2 in extensions |
| Pre-commit verification | CRUD, invalid semester rejection, savepoint rollback, RLS and vector operations passed |
| Fresh connection | 168 application column names and nullability flags matched. All 27 tables including Alembic had RLS enabled. anon, authenticated and service_role lacked schema usage. |
| Live integration | Two schema tests passed, including vector round trip, dimension rejection, publication rejection and fixture rollback. One separate readiness test passed over verified TLS. |
| Local and isolated offline runs | Each passed 24 tests and skipped three opt-in cloud tests. Ruff lint and formatting passed for 27 files. All 34 installed dependencies passed compatibility checks. |

No approved course material, student identities, role assignments or model credentials were added. The baseline has no permissive client policies. Authorization, runtime role isolation, backup restoration and staging deployment remain unverified. See the [schema guide](DATABASE_SCHEMA.md) for model relationships and recovery procedures.

## 2026-12-27 · Module 2

**Status** — local checks and real Supabase development connectivity verified.

The user created a development project and configured the Windows helper. Added SQLAlchemy 2.1.10, Psycopg 3.3.11 and its binary distribution. The helper prompts for individual fields, avoiding URI escaping and plaintext credentials in the synced repository. It requires successful SQL and HTTP checks before saving the protected development password.

| Check | Observed result |
| --- | --- |
| Dependency consistency | 30 installed packages compatible |
| Ruff lint and format | Passed, 15 Python files formatted |
| Local suite and isolated offline reinstall | Each returned 20 passed and 1 skipped |
| Live SQL probe using saved settings | SELECT 1 succeeded with verified TLS |
| FastAPI TestClient against the real database | GET /health/ready returned HTTP 200 and ready. 1 integration test passed in 5.47 seconds. |
| Real local Uvicorn without credentials | Liveness 200, readiness 503, OpenAPI and documentation pages 200. Server shut down cleanly. |
| Windows credential handling | Synthetic password serialization round trip passed. Invalid host setup failed safely and restored the terminal environment. |

The local suite skips the cloud test by default. After [development setup](SUPABASE.md), a separate read-only run of `scripts/supabase-dev.ps1 -Action Check` passed both live checks. No roles, extensions, tables or application data were changed. Schema migrations and CRUD checks remain pending Module 3 approval.

### Interview practice

1. When should a process remain live while reporting that it is unavailable for traffic?
2. How do a local SQLAlchemy connection pool and a shared Supabase session pooler differ?
3. Which server identity checks does PostgreSQL perform in verify-full mode?

**Exercise** — Compare the responses of both health endpoints before and after the approved development connection is configured. Explain what a successful probe establishes about the database and what remains untested.

## 2026-12-27 · Module 1

**Status** — implementation verified on Windows, awaiting user acceptance.

The workspace was empty. Initialized Git on `main` and kept the existing folder path. Corrected ownership of the new Git directory for the workspace user. No global Git trust exception, remote, commit or push was created.

Used CPython 3.14.6 x64 and project-local uv 0.14.0. The Windows installation used PyPI wheels. The stable lock selected FastAPI 0.168.5, Uvicorn 0.58.0, Pydantic 2.14.4, pydantic-settings 2.16.4, pytest 9.2.0, Ruff 0.17.8 and HTTPX2 2.18.2. The installed Starlette test client warned about the legacy HTTPX fallback. Switched to its preferred HTTPX2 dependency and enabled warnings as test errors.

The restricted runner stalled on local socket creation. The Windows account could run the API tests, but the first runner had created an inaccessible pytest temporary folder. Isolated that test-created folder and changed the configuration test to check the real example file and environment overrides. Final checks ran under the workspace account.

| Local check | Observed result |
| --- | --- |
| Lock validation and installed dependency check | Passed, 26 installed packages compatible |
| Ruff check and format check | Passed, 9 Python files formatted |
| Pytest in the project environment | 8 passed |
| Isolated offline install from the lock | 26 packages installed, 8 tests passed |
| Uvicorn on 127.0.0.1 port 8000 | HTTP 200 for liveness, OpenAPI, Swagger UI HTML and ReDoc HTML, then clean shutdown |
| Git exclusions | Environment files, tool binaries, virtual environment and private directory ignored. Template and lock eligible for tracking. |

Browser rendering of external documentation assets and the remote GitHub Actions runner were not tested. No database, AI, authentication, deployment or academic content work was performed. Later modules must verify compatibility again as dependencies are added.

## Foundation references

- [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [Starlette test client](https://www.starlette.io/testclient/)
- [HTTPX2 package](https://pypi.org/project/httpx2/)
- [Pydantic settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- [Uvicorn settings](https://uvicorn.dev/settings/)
- [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
- [uv in GitHub Actions](https://docs.astral.sh/uv/guides/integration/github/)
- [Ruff configuration](https://docs.astral.sh/ruff/configuration/)
- [pytest](https://docs.pytest.org/en/stable/getting-started.html)
