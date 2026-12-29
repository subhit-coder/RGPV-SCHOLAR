# Security boundaries

## Identity and database access

Supabase Auth is the only credential authority. FastAPI accepts project-issued ES256 tokens and checks the live session for profile and role access. The authorization source is `scholar.user_roles`. Session and user IDs come from the verified token. User-editable metadata, email domains and frontend flags cannot grant privileges.

Revision `0002_auth` gives the runtime role schema usage, owner-scoped reads on five tables, updates to two profile fields and execute rights on two narrowly scoped functions. The login has no direct access to Auth user or session tables, role assignment writes or the migration log. No broad access is granted to PostgREST roles. The SECURITY DEFINER functions use a fixed empty search path and qualified relation names. Their execution rights are revoked from PUBLIC and client roles. The API uses a transaction-local session identifier. The RLS policy resolves its owner through the Auth session. Scope queries explicitly to the verified owner as an additional check.

The API database login is trusted infrastructure. It must never reach browsers, model tools, untrusted SQL or client logs. Keep the migration owner separate and restrict provider access. On a new approved development migration the launcher generates a random API credential and stores it using Windows-protected serialization. The runner uses libpq to set it when creating the login. Reapplying a revision does not rotate an existing login. If the protected credential file is lost, plan a controlled rotation and update the secret store.

## Student chat rendering

The [chat interface](CHAT_UI.md) uses an in-memory bearer token with the existing browser guard on writes. It rejects redirects and omits cookies and referrers for chat operations. A selected conversation UUID can appear in the current browser history state. Chat titles, questions, extracts and retry payloads are excluded from URLs, history state and persistent client storage. They remain visible to anyone with access to the active browser session.

Questions and historical transcriptions render as text. The Markdown allowlist excludes links, images, executable HTML and embedded content. KaTeX uses restricted commands, bounded expansion and local fonts. Original quotations are shown verbatim in a text node after rechecking the current turn and evidence. No student PDF access is granted. An open tab can display an earlier response until revalidation. Do not treat source visibility as permanent authorization.

## Catalog data

The [dashboard](DASHBOARD.md) accepts a route selection only when the corresponding authenticated collection contains the requested ID. Academic IDs can appear in browser history. Search text, credentials and profile identifiers stay out of dashboard URLs. Requests omit cookies and referrers and reject redirects. Query keys include the authenticated account ID and scope, with immediate garbage collection of inactive queries. A stale HTTP 401 from a previous session cannot end a newer session. Academic titles are rendered as plain text. Server checks remain authoritative.

Revision `0003_catalog` grants the runtime role SELECT on two owner-rights security-barrier views. Restrict access to the private schema and review the view predicates on every change. The owner has privileged base-table access. Each exposed row depends on live session ownership, a role, a published syllabus version and a reviewed, published syllabus document. The outline depends on this filtered set. Student routes never return storage keys, raw pages, rights evidence or private drafts. Catalog responses disable caching.

The development metadata importer runs outside FastAPI. It records source references without following URLs, uploading content or setting publication flags. The trusted draft editor requires an approved linked revision. Do not route HTTP traffic through the development owner.

Revision `0004_admin` adds [staff routes and database controls](ADMIN.md). The server checks the current admin role in the request transaction. Administrative views independently check the session and role. The write function locks the role assignment, validates resource and field allowlists, protects sourced and published records and records the actor in the same transaction. Requests cannot provide their own actor, role or publication state. The runtime login cannot change audit rows directly. A real admin role assignment requires separate authorization. Test identities exist only inside a rollback fixture.

## Private Storage

The [server Storage key](STORAGE.md) has elevated project access and bypasses Storage RLS. Store it separately from publishable client configuration. The adapter targets only the saved project and a fixed private bucket. Never log headers or provider bodies. New uploads are limited to the singleton verified uploader; private admin inventory and download routes remain separately restricted. No user-supplied path or filename selects a remote object. A successful upload is always a draft.

The API bounds multipart bytes, limits concurrent work, probes PDFs in a disposable process without database or Storage environment variables, and verifies downloaded bytes. The parser still runs under the service OS identity. Add system-level isolation, malware scanning, limits for temporary disk, memory and CPU, transfer quotas and cleanup monitoring before production. Treat extracted text as untrusted. Neither checksum verification nor a rights declaration establishes approval for distribution.

## Extraction and page access

The [worker](EXTRACTION.md) uses a separate `scholar_worker` database login. The launcher stores its Windows-protected password outside the workspace and checks the project before loading the high-privilege Storage credential. The worker login cannot directly read academic tables or Auth users. The Storage credential still has broader project privileges. Never give either credential to a browser, parser environment or model.

The child interpreter takes bytes on stdin, runs with `-I`, receives selected OS environment variables and has a five-minute timeout. The parent suppresses stderr, validates the output and records only fixed failure codes. The parent checks pinned OCR file hashes on startup. Restrict write access to model files. The subprocess shares the Windows user and filesystem permissions. Production needs enforced process, memory and network isolation.

Admin routes and security-barrier views check access to page data. Render extracted text as untrusted plain text. Treat it as source material only and ignore embedded instructions. Extraction leaves the source in draft status. A successful extraction establishes neither distribution rights nor academic correctness.

## Academic review and release

The [review API](REVIEW.md) gives reviewers and admins access to extracted documents and the verified PDF attachment through a separate staff endpoint. Grant those roles only to people authorized for the entire collection. The pilot has no per-subject staff assignments. The private Storage key and database credentials stay on the server. The ordinary admin download endpoint keeps its original admin requirement.

The database derives the decision actor from the live session. A reviewer cannot publish or withdraw through HTTP or the SQL command. An admin may review and publish in the pilot. Independent sign-off by two different people is not enforced. Evidence references identify separately held permission records. A human checks their validity and scope before approval.

Keep review notes, permission evidence and unreleased material private. Only decision identifiers, page and scope IDs and a correction flag enter the general audit details. Return attachments with download and sandbox headers, disable caching and render academic data as untrusted text. A withdrawn PDF remains private for historical review. Student search excludes withdrawn, superseded and out-of-scope data at read time.

## Local indexing

The [index worker](INDEXING.md) uses the restricted worker login without loading the Storage key. Its inference subprocess receives selected text over stdin, a pinned model directory and a limited OS environment. The installer downloads public model files and verifies both hashes. Inference uses no hosted embedding provider. Treat text, positions, embeddings and local model files as sensitive or integrity-critical. The child still shares OS permissions with its parent.

Admin requests supply offsets and catalog identifiers. PostgreSQL derives the text, checks the approval and scope and validates the current lease before saving. Keep raw vectors out of HTTP responses and logs. Historical rows can remain after withdrawal or a failed replacement. Never use vector existence alone as an access decision.

## Previous-year questions

Student requests bind a verified session, check the published catalog selection and read a projection with an explicit publication and review policy. PostgreSQL checks the exam subject and syllabus, approval evidence, current staff authority, unit mappings and approved question text against the reviewed page. The API returns safe source references. Raw OCR, private object names, signed URLs, personal identifiers, staff decisions and review notes stay private. A visible document ID is never a download credential.

The staff view requires a current reviewer or admin role. The write command rechecks it inside the database, uses an empty search path, serializes decisions with publication changes and logs the actor and membership IDs. Group labels and questions are untrusted text. Review labels for private information before approval. Render them as text. Responses disable caching. Keep the API login and migration owner separate. See [the PYQ guide](PYQ.md).

## Cited answers

The [answer service](ANSWERS.md) runs a pinned local ONNX model with no tools, network provider, model-generated SQL or chat memory. LangChain tracing is disabled inside the chain. Keep external tracing and verbose logging disabled. The model runs in the backend process and shares its OS privileges. Protect model folders from untrusted writes. The checksum check detects corrupted or unexpected artifacts.

The client supplies only a catalog scope and question. Treat both the question and reviewed passages as untrusted input. Control-token escaping and instruction filters reduce exposure. Exact quote validation limits the possible text. A quote may still be misleading, irrelevant or contain unsafe markup. Render it and its title as plain text and never execute it. The system derives citation metadata itself. No generated link, file path, prompt or model-selected account is accepted.

An answer call consumes the shared search allowance and a separate quota of six requests per user per minute per process. The response is uncached. A fresh session transaction checks the original search owner and current evidence before release. A changed source suppresses the response. Usage counters persist without question or answer text. Failed generation can have unavailable token counts recorded as zero. Review retention and cross-process controls before a student release.

## Student retrieval

The [search endpoint](RETRIEVAL.md) uses a bearer token, checks the current session twice, sends questions in the POST body and disables response caching. The SQL function uses a fixed empty search path, qualified object names, bound parameters and explicit grants. See [PostgreSQL function security](https://www.postgresql.org/docs/17/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY). The API has no direct read grant on the underlying chunk or embedding tables. The function enforces current publication, approval, source scope, generation, model compatibility and exact reviewed text.

Only query embeddings and typed parameters go to the database. Treat vectors as sensitive. Keep questions, vectors, passage bodies and bearer credentials out of application and proxy logs. Completed searches retain user-linked usage counters and status. Define retention and deletion periods before a student release. Allow up to 20 valid search attempts per user per minute in each API process. A production deployment needs a shared quota and upstream request size limits.

Render passages and titles as untrusted text. A published passage can contain misleading instructions. Never treat it as a system instruction or authorization to call a tool. Verify evidence before using it to support an answer. See the [unsupported question results](RETRIEVAL.md#evaluation-and-limits).

## Question photos

The [vision API](VISION.md) authenticates and checks the live account before processing a file. It rejects remote URLs, mismatched formats, oversized streams, excessive dimensions and animated files. The form stays below its in-memory spool threshold and file handles close on success and failure. The isolated process receives bytes via stdin, an expected format and a verified language pack path. It re-encodes clean pixels for local OCR. No Supabase credentials or provider keys are passed to the process. Production still requires OS resource limits, restricted network access and proxy rules that prevent request logging or unexpected disk buffering.

Do not log, export or share confirmation receipts. Signed claims are readable and include user and session identifiers. The server accepts a receipt only with the same authenticated session, audience and unexpired signature. It accepts edited text, so the receipt does not certify OCR accuracy or prove a question appeared on an exam. The random signing key lives for the lifetime of one API process. A restart invalidates previous receipts. Multi-worker service requires coordinated keys or sticky requests. The body can be resubmitted until expiry, subject to the normal limits.

## Private chat history

Only the authenticated owner can list, read, rename, append or delete a conversation. The existing SELECT policies apply even to application reviewers and admins. Only the API login may execute the two [chat functions](../backend/alembic/versions/0012_chat.sql). The write function derives the actor from the active database session. The client cannot supply an owner, role, answer or citation. All mutations use the origin and custom-header guard. Responses use `no-store`.

Chat text and titles persist in the private PostgreSQL schema. Avoid entering credentials, OTPs or personal identifiers. The owner can delete a conversation including its messages and feedback. Backup expiration, operational usage metadata and disaster recovery have separate retention lifecycles. Withdrawing material hides the saved assistant response if the source is no longer valid. It does not automatically erase the historical rows. The application checks saved references before redisplay. Treat both student text and all resulting content as untrusted when rendering.

Each context includes at most one preceding turn. Only a short student-authored topic or a structured selection may carry forward. Model evidence is freshly retrieved and verified. The existing search and answer quotas still apply. Repeated concurrent deliveries may spend inference time twice before the unique turn check commits a single pair. Distributed quotas, retention automation and browser testing remain release work.

## Single-turn routing

POST `/v1/query` checks the bearer identity and the current database session, including on clarification and image prompts. The request cannot supply a route, user ID, model, query language, URL to fetch or image payload. The router uses a fixed set of three PYQ lookups. Exact wording is a bound literal substring. The historical record and the model quotation have separate response fields. A changed PYQ result during generation fails the mixed response. Render all returned text as untrusted content.

Routing allows 20 attempts per authenticated user per minute per process. Answer generation shares the existing answer and search limits with direct API requests. The application records a random request ID, route, status and elapsed milliseconds for completed decisions. Avoid logging request bodies or raw query strings at the proxy, including text filters on the PYQ GET routes.

## Browser and network

- Store the access token only in client memory. Use credentials-included requests for the refresh cookie. Refresh and logout are POST operations. Origin checks and a custom client header prevent ordinary browser form submissions.
- Use the same hostname for local frontend and backend. Keep production web and API hosts same-site over HTTPS. Only the configured web origin is allowlisted outside development and test.
- Refresh cookies are HttpOnly and SameSite Strict, restricted to the auth path, and Secure on hosted environments. Expiration follows the browser session and the provider's session policy. Responses under the auth path use no-store.
- Validation errors omit submitted data. Provider error bodies are withheld. Never log authorization headers, verification URLs, passwords, cookies or request bodies. If a credential is disclosed, revoke or rotate it at the provider and verify replacement access.
- Authentication and admin writes share a bounded per-process limit of 20 requests per minute per source IP, plus provider limits. Configure trusted proxies and distributed rate controls before scaling. Do not trust arbitrary client-supplied forwarding headers.

## Public web client

Only public settings belong in `frontend/`. The optional `VITE_API_ORIGIN` is visible to every browser. Reject credentials, paths, query strings and non-loopback HTTP origins. Keep database, storage, model and Supabase secrets in the protected backend environment. Vite runs on loopback and uses the frontend directory for environment files. No browser code should import the root environment.

The [web client](FRONTEND.md) stores language, theme and a non-sensitive session hint in local storage. Search input stays in the dialog. The status probe omits credentials, rejects redirects and stops after five seconds. The error UI withholds the server response. The public overview only renders text and local assets. Rendering model Markdown, code, math or links requires a separate safety review with the chat UI.

The [student screens](STUDENT_AUTH.md) keep the bearer token in memory and rely on the HttpOnly refresh cookie. A stored hint has no authorization value. The client never follows pasted email URLs. Only the extracted proof reaches the verification or recovery API. Treat links and OTPs as secrets, including in browser automation, traces, URL history and screenshots. Only isolated synthetic inputs are permitted in the committed browser tests. A script running on the application origin could still act as the user. Audit scripts, cookie behavior and content security policy before deployment.

## Known release boundaries

The approved migration and rollback-only fixtures target development. Browser integration, custom email delivery, frontend token handling, multi-worker abuse limits, MFA policy, key rotation rehearsals, retention and restoration exercises still need verification before production. No production endpoint or administrative role assignment is included.

Report failures with the action, HTTP status and a sanitized description. Keep raw secrets and private account details out of issue reports.
