# Local HTTP contract

The development base URL is `http://127.0.0.1:8000`. Operational health checks are unversioned. Product routes use `/v1`.

## GET /health/live

No authentication, parameters or request body. Success indicates that the application process can serve HTTP requests.

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"status":"ok"}
```

The response contains only the literal status value. POST returns 405. Liveness makes no assertion about the availability of Supabase, external models, or storage.

The [web service status page](FRONTEND.md) uses this endpoint without credentials. A failed request, timeout, non-200 status or unexpected body shows an error with a manual retry. Loading the landing page makes no health request.

## GET /health/ready

No parameters or request body. The server checks the configured PostgreSQL connection with `SELECT 1`. The response includes `Cache-Control: no-store`.

| HTTP result | Body | Meaning |
| --- | --- | --- |
| 200 | `{"status":"ready"}` | A connection was checked out and returned the expected value. |
| 503 | `{"status":"unavailable"}` | Configuration absent, pool exhausted, connection failed or unexpected query result. |

The response omits the host, user, credentials and driver errors. Partial configuration fails validation during startup. Restrict readiness checks to internal monitoring before any public deployment.

## Documentation endpoints

| GET path | Development and test | Staging and production |
| --- | --- | --- |
| `/openapi.json` | OpenAPI schema | 404 |
| `/docs` | Swagger UI page | 404 |
| `/redoc` | ReDoc page | 404 |

## Authentication

The prefix is `/v1/auth`. Send JSON over HTTPS outside loopback development. Every POST and PATCH requires `X-Scholar-Client: web`. Browser requests must come from the configured web origin and include credentials to receive and send the refresh cookie. Protected reads and profile updates require `Authorization: Bearer <access-token>`. Never send tokens, passwords or codes as API query parameters.

| Method and path | Required input | Successful response |
| --- | --- | --- |
| GET /email-link | None | 200 with `verification_url` for this project's public Supabase email verification endpoint. No key or token is returned. |
| POST /register | email, password (12–256 characters) | 202 with check_email |
| POST /verify | Signup proof | 200 with tokens |
| POST /login | email, password | 200 with tokens |
| POST /refresh | HttpOnly refresh cookie | 200 with tokens and rotated cookie |
| POST /logout | Access token | 204, local session revoked and cookie cleared |
| POST /forgot-password | email | 202 with check_email |
| POST /reset-password | Recovery proof, new_password (12–256 characters) | 204, password changed and global logout requested |
| GET /me | Access token | 200 with id, display_name, language and database roles |
| PATCH /me | Access token, display_name and/or language | 200 with updated profile |
| GET /access/reviewer | Reviewer or admin token | 200 with allowed true |
| GET /access/admin | Admin token | 200 with allowed true |

Proof is either a `token_hash` from the correct Supabase verification email or a pair of `email` and numeric `token`. The backend fixes the verification type per route. Session JSON contains `access_token`, `token_type` and `expires_in`. The refresh token is only returned via the `rgpv_refresh` cookie. A 202 response hides account existence and cannot establish delivery. Use a valid access token for logout. If expired, refresh first.

The [browser client](STUDENT_AUTH.md) checks pasted links locally using `GET /v1/auth/email-link`. A matching HTTPS link must have a single `type=signup` or `type=recovery` for the relevant operation. It must contain exactly one `token` or `token_hash`. Only the proof is sent to FastAPI. The client never navigates to the pasted URL. The endpoint uses `Cache-Control: no-store` and returns 503 when no provider is configured. The numeric OTP alternative needs an email address and 6–10 ASCII digits.

Registration maps recognized provider rejections to fixed, localized messages. HTTP 422 can report `email_delivery_restricted`, `invalid_email` or `password_requirements`. HTTP 503 can report `signup_unavailable`. Rate limiting returns 429. Duplicate-account replies and unclassified 400/422 rejections retain neutral 202 behavior. A 202 response alone is insufficient evidence of account creation or email delivery. The client never renders raw provider errors.

Profile language accepts `en`, `hi` and `hinglish`. Use a null display name to clear it. Extra fields, including caller-supplied account IDs and roles, are rejected. The first protected profile request creates a missing profile with student access after live session validation.

| Status | Meaning |
| --- | --- |
| 401 | Missing, invalid, expired or revoked credentials |
| 403 | Untrusted origin, missing client header or insufficient role |
| 422 | Invalid request shape or rejected password update |
| 429 | Local or upstream rate limit |
| 503 | Required configuration, provider or database unavailable |

See [the interactive guide](AUTH.md) for a development account test. No browser frontend has been deployed.

## Academic catalog

The [student dashboard](DASHBOARD.md) reads the four collection endpoints in sequence and requests one full outline. It sends the bearer header with cookies omitted. The source object provides `document_version_id`, `title` and `revision`. This contract exposes neither page text nor a PDF download URL.

Every route uses GET with a Supabase bearer token and checks the active session. Responses use `Cache-Control: no-store`. Lists contain `items`, `limit`, `offset` and `has_more`. The default limit is 25, accepted limits are 1–100 and offsets are 0–100000. Use UUIDs returned by preceding selectors. Semester and unit numbers are integers.

| Path | Required query parameters | Success |
| --- | --- | --- |
| `/v1/catalog/branches` | None | Distinct branch IDs, codes and names |
| `/v1/catalog/semesters` | `branch_id` | Available semester numbers |
| `/v1/catalog/subjects` | `branch_id`, `semester` (1–8) | Distinct subject IDs, codes and names |
| `/v1/catalog/versions` | `branch_id`, `semester`, `subject_id` | Version IDs, schemes, nullable effective dates, branch, semester, subject and source revision |
| `/v1/catalog/versions/{version_id}` | None | Version with all units and topics in order |
| `/v1/catalog/versions/{version_id}/units/{number}` | None | Same shape with only the requested unit, number 1–32767 |

An authenticated list request with no published matches returns HTTP 200 and the following body for default pagination.

```json
{"items":[],"limit":25,"offset":0,"has_more":false}
```

For Unit II, select the exact syllabus version returned by the subject and request `/v1/catalog/versions/{version_id}/units/2`. An unavailable, missing or withdrawn detail returns 404. Invalid query or path fields return 422. Missing or revoked authentication returns 401. Database or provider unavailability returns 503. [Pilot metadata](CATALOG.md) stays private until review and publication.

## Catalog administration

The base path is `/v1/admin`. All 20 catalog operations require an active Supabase bearer token and a current admin role. POST and PATCH also require `X-Scholar-Client: web` and enforce the configured origin for browser requests. Responses use `Cache-Control: no-store`.

GET returns a page with `items`, `limit`, `offset`, `has_more`. Supply `limit` (1–100, default 25), `offset` (0–100000, default 0) and optionally `id` on all lists except audit. For a write, POST to the listed path, or PATCH the path followed by `/{item_id}`. Each PATCH requires the current integer `revision` **and** at least one allowed change. POST returns 201 and PATCH returns 200 with the saved record and its revision. All identifier fields are UUIDs.

| Path | Additional GET filters | POST fields | PATCH changes |
| --- | --- | --- | --- |
| `/branches` | None | code, name | code or name |
| `/semesters` | None | number 1–8 | number |
| `/subjects` | None | code, name | code or name |
| `/versions` | Optional branch_id, semester_id, subject_id, status | branch_id, semester_id, subject_id, scheme, optional effective_from and document_version_id | scheme, effective_from or eligible document_version_id |
| `/units` | Required syllabus_version_id | syllabus_version_id, number, title | title |
| `/topics` | Required unit_id | unit_id, position, title | title |
| `/sources` | None | Read only | Read only |
| `/audit` | Optional target_id and actor_id | Read only | Read only |

The admin version selector uses the **semester UUID**. The student selector takes a semester number. To inspect drafts, request `GET /v1/admin/versions?status=draft&limit=10`. For the audit history of a record, request `GET /v1/admin/audit?target_id={item_id}`. Record codes use uppercase letters, digits and supported punctuation. Dates use YYYY-MM-DD. Sending null explicitly clears an effective date.

A version starts as a draft. Link an approved syllabus revision by sending the ID returned by `/sources`. A linked source cannot be removed or swapped. Once linked, the scheme and shared labels are protected. Units and topics require an approved source on a draft. Content publication, deletion and role changes are outside this API.

| Status | Handling |
| --- | --- |
| 401 | Missing, expired or revoked authentication. Sign in again. |
| 403 | Insufficient role or disallowed browser write. Check the role, origin and client header. |
| 404 | PATCH target does not exist. |
| 409 | Duplicate, stale edit, locked record, missing dependency or ineligible source. Refresh and compare before editing. |
| 422 | Invalid field, identifier, bounds or empty patch. |
| 429 | The shared write guard reached its current per-process IP limit. Respect Retry-After. |
| 503 | Provider or database unavailable. Check readiness before retrying. |

See [administrative verification](ADMIN.md#run-and-inspect) for the rollback-only development exercise.

## Private documents

These four additional routes require an active admin session. Use the same browser write guard on POST. Keep both the Supabase secret key and the database login out of client requests.

| Method and path | Input | Result |
| --- | --- | --- |
| POST `/v1/admin/documents` | Multipart form described below | 201 with draft revision metadata after verified upload |
| GET `/v1/admin/documents` | Optional document_id, limit and offset | Paginated registered revisions |
| GET `/v1/admin/uploads` | Optional limit and offset | Paginated tickets. A null completed_at means the upload is pending. |
| GET `/v1/admin/documents/{version_id}/download` | Revision UUID | 200 with a PDF attachment, no cache, nosniff and sandbox headers |

Send one `file` with a .pdf filename and application/pdf MIME type. Include `kind` (syllabus, exam or notes), `title` (1–240 characters) and `rights` (12–1000 characters describing the permission or license). The optional `source_url` is an HTTPS reference with no credentials or fragment. Query parameters are limited to the Filepath form used by RGPV. Supply the existing `document_id` with matching title and kind to append a revision. Omit this field when creating a document.

The returned `id` identifies a version. The `document_id` groups revisions. Other returned fields are title, kind, revision, review_status, publication_status, created_at, byte_size and page_count. The upload does not publish or authorize a syllabus. File paths, raw checksums and keys are withheld.

Use the [Storage runbook](STORAGE.md) if the service returns 408 (body deadline), 409 (duplicate or conflicting state), 413 (size), 415 (type), 422 (invalid fields or PDF), 429 (capacity) or 503 (provider, validation or integrity error). Retry a pending ticket with identical bytes and metadata. A completed file cannot be overwritten. Missing downloads return 404 and unauthorized requests return 401 or 403.

## Document processing

Every route requires a verified, active admin session. Responses have `Cache-Control: no-store`. GET results use `items`, `limit`, `offset` and `has_more`. Offsets are zero-based. PDF page numbers begin at 1.

| Method and path | Input | Result |
| --- | --- | --- |
| GET `/v1/admin/ingestion-jobs` | Optional `document_version_id`, `state`, `limit` (1–100, default 25), `offset` | 200 with jobs ordered by creation time and ID |
| GET `/v1/admin/documents/{version_id}/pages` | Optional `page_number` (1–500), `limit` (1–10, default 5), `offset` | 200 with pages ordered by number. Empty if no eligible page matches. |
| POST `/v1/admin/ingestion-jobs/{job_id}/retry` | No body. Use the approved origin and `X-Scholar-Client: web` | 202 with `id` and `state` set to `queued` for an eligible failed draft. Ineligible or unknown IDs return 409. |

Jobs include `id`, `document_version_id`, `page_count`, `state`, `attempts`, `error_code`, `lease_until` and `created_at`. The worker uses `queued`, `running`, `failed` and `review_required`. The schema also reserves `indexing` and `completed`. Pages include `document_version_id`, `page_number`, `raw_text`, `cleaned_text` and `used_ocr`. Always keep the version and page number together. A blank page may have empty text.

Use the [worker guide](EXTRACTION.md) to investigate failure codes. The access and validation errors from catalog administration also apply. These operations cannot approve, edit or publish a page.

## Academic review and publication

The following [review operations](REVIEW.md) require an active reviewer or admin session. Set `X-Scholar-Client: web` on POST and use an approved browser origin. Responses disable caching. The path parameter `version_id` here identifies a document revision. The `syllabus_version_id` field identifies a catalog version.

| Method and path | Contract |
| --- | --- |
| GET `/v1/review/documents` | Filter by `id`, `kind` or `review_status`. Reports source and rights metadata, page counts, `review_revision` and publication status. |
| GET `/v1/review/documents/{version_id}/source` | Private verified PDF attachment for a reviewable upload. |
| GET `/v1/review/documents/{version_id}/pages` | Optional `page_number` from 1 to 500. Includes raw, cleaned, corrected and effective text, OCR flag, reviewer and review revision. |
| GET `/v1/review/documents/{version_id}/history` | Decisions in descending event order with actor, reason, correction flag, scope and evidence reference where applicable. |
| GET `/v1/review/documents/{version_id}/questions` | Verified exam wording, source page, recorded raw excerpt, session, nullable marks and approved unit IDs. |
| POST `/v1/review/documents/{version_id}/pages/{page_number}` | Confirm with `checked=true`. Include `corrected_text` for a replacement, up to 200,000 characters. Omitting it selects extracted text, even after a previous correction. |
| POST `/v1/review/documents/{version_id}/reject` | Reject a draft with a `note` of 8–1,000 characters. |
| POST `/v1/review/documents/{version_id}/reopen` | Return a rejected document to draft with a reason in `note`. Previous page decisions remain available. |
| POST `/v1/review/documents/{version_id}/approve` | Require every page checked, `content_verified=true`, `rights_verified=true` and an `evidence_reference`. See document-specific fields below. |

Each POST requires `review_revision` from the latest read or write result. The initial value is 0. A decision returns HTTP 200 and updated document metadata. List operations return `items`, `offset`, `limit` and `has_more`. Page text defaults to 5 rows with a maximum of 10. Other lists default to 25 with a maximum of 100.

Evidence references are 6–160 characters starting with an ASCII letter or digit. Other allowed characters are letters, digits, dots, hyphens, underscores and slashes. Use an inventory identifier. Never send a private link, token or personal information.

- A syllabus needs no scope at approval. Attach the approved source to a draft through catalog administration.
- Notes require a published, effective `syllabus_version_id` at approval.
- Exams require the same scope and an `exam` object with `subject_id`, `exam_type`, `session_label` and 1–200 `questions`. Optional fields are `exam_year`, `session_date` and `paper_code`. Each question requires a unique `number`, a one-based `page_number`, an exact `approved_text` excerpt from effective text and 1–50 distinct `unit_ids` in the selected syllabus. Optional `raw_excerpt` must occur on the raw page. Optional `marks` are nonnegative with two decimal places at most. Omit unknown marks or dates. A mapping may include `rationale`.

**Admin release operations**

| Method and path | Contract |
| --- | --- |
| GET `/v1/admin/versions/{item_id}/publication` | Use the syllabus version ID. Inspect branch, semester, subject, scheme, ordered units and topics, `complete` and `outline_token`. |
| POST `/v1/admin/documents/{version_id}/publish` | Supply `review_revision`, `syllabus_version_id`, the current `outline_token` and `scope_verified=true` after checking the preview. |
| POST `/v1/admin/documents/{version_id}/withdraw` | Supply `review_revision` and a reason in `note`. Withdraws the document and all published syllabus versions directly linked to that source revision. |

Unauthorized sessions return 401, role or browser guard failures return 403, unavailable detail records return 404 and ineligible decisions or stale inputs return 409. Refresh the document and preview after a conflict. Only repeat a decision after checking the updated content. Invalid input returns 422, rate limits return 429 and dependency failures return 503.

## Academic indexing

All three operations require an active admin session and disable caching. Use `X-Scholar-Client: web` on POST with an allowed origin. The worker runs separately. See the [indexing guide](INDEXING.md).

| Method and path | Contract |
| --- | --- |
| POST `/v1/admin/documents/{version_id}/index-jobs` | Queue the selected ranges of an approved document. Returns 202 with the new or existing job, including its current state and generation. |
| GET `/v1/admin/index-jobs` | Filter by `id`, `document_version_id` or `syllabus_version_id`. Includes model identity, dimension, selections, attempts, lease, error code and current generation chunk count. |
| GET `/v1/admin/index-jobs/{job_id}/chunks` | Read completed chunks in ordinal order, with text, page number, offsets, unit, optional topic, section number and token count. No raw vectors. |

Use the document revision UUID as `version_id`. The POST fields are `syllabus_version_id`, `review_revision`, `outline_token`, `sections` and optionally `replace_generation`. Read the current revision from the review inventory and the outline token from the admin publication preview. Never send source text, embeddings, model settings or actor IDs.

Each selection requires `page_number` (1–500), `start_char` (inclusive), `end_char` (exclusive) and `unit_id`. `topic_id` is optional. Offsets count Unicode code points from zero within the reviewed `effective_text`. Convert UTF-16 offsets before submitting a JavaScript selection. Use ordered disjoint ranges, 1–500 selections and at most 300,000 selected characters in total. A missing or incorrect page, unrelated topic, changed source or incorrect exam mapping blocks indexing.

Repeat the same selection without `replace_generation` to read its existing job. To retry a failed job or rebuild a completed one, supply the current `generation` UUID in `replace_generation` and the complete selection. A different plan for the same source and syllabus without a matching generation returns 409. Reread both the job and source before replacing anything.

GET collections use `limit` (1–100, default 25) and `offset`. Status codes include 401 for inactive sessions, 403 for insufficient access, 409 for stale or ineligible input, 422 for invalid fields, 429 for write throttling and 503 for unavailable dependencies. HTTP 202 confirms job registration. Check the returned job state for completion.

## Academic retrieval

POST `/v1/retrieval/search` requires `Authorization: Bearer <access token>` and a live account. Send JSON in the body and keep the question out of URLs. Responses use `Cache-Control: no-store`. The [retrieval guide](RETRIEVAL.md) describes scoring, evaluation and test setup.

| Field | Contract |
| --- | --- |
| `question` | Required text, 1–1,500 characters, at least one letter or digit. Normalized whitespace and NFC. Maximum 512 model tokens including prefix and special tokens. |
| `branch_id`, `subject_id`, `syllabus_version_id` | Required UUIDs from one published catalog version. |
| `semester` | Required integer from 1 through 8. |
| `unit_id`, `topic_id` | Optional UUIDs. A topic requires its unit. Omit both to search the selected syllabus. |
| `source_kind` | Optional `syllabus`, `notes` or `exam`. An exam result is an approved passage. Use separate structured records for historical counts and filters. |
| `top_k` | Optional integer from 1 through 12, default 5. Fewer passages can be returned. |

For a manual request, replace the illustrative UUIDs with IDs returned by the published catalog. The example has no corresponding real course.

```json
{
  "question": "Foreign key ka use kya hai?",
  "branch_id": "10000000-0000-4000-8000-000000000001",
  "semester": 5,
  "subject_id": "10000000-0000-4000-8000-000000000002",
  "syllabus_version_id": "10000000-0000-4000-8000-000000000003",
  "unit_id": "10000000-0000-4000-8000-000000000004",
  "top_k": 5
}
```

HTTP 200 returns `request_id`, `status` and `items`. A `matched` result includes one or more items ordered by descending cosine similarity. Each item carries `chunk_id`, `document_version_id`, `document_revision`, `syllabus_version_id`, `title`, `kind`, `unit_id`, `unit_number`, nullable `topic_id`, `page_number`, `start_char`, `end_char`, `body` and `score`. Scores describe similarity. They do not predict answer correctness. The page is one-based. Unicode code point offsets are zero-based and end-exclusive within the reviewed page text.

An empty response for a visible selection has this shape.

```json
{"request_id":"20000000-0000-4000-8000-000000000001","status":"insufficient_evidence","items":[]}
```

Missing or expired credentials return 401. A private, withdrawn, unavailable or mismatched catalog selection returns 404. Invalid fields, unknown parameters in the JSON body or excessive token length return 422. A process accepts 20 valid searches per user per minute before returning 429. Unavailable database, unavailable model, saturation or timeout returns 503. Honor `Retry-After` when present.

## Academic answers

POST `/v1/answers` uses a bearer token and the same selection as [academic retrieval](#academic-retrieval). Send the JSON request example above with `top_k` between 1 and 5 (default 5). A topic requires a unit. The service only accepts the question, catalog selection and supported filters. Extra fields such as provider, conversation history, context, prompts and user IDs return 422.

HTTP 200 returns the following fields with `Cache-Control: no-store`.

| Field | Meaning |
| --- | --- |
| `request_id`, `retrieval_id` | UUIDs for the answer and the search that supplied its evidence |
| `status` | `answered` or `insufficient_evidence` |
| `answer` | Exact quotation from the reviewed source in its original language, or null |
| `citations` | One citation for the returned quotation, or an empty array |

The citation contains `chunk_id`, `document_version_id`, `document_revision`, `syllabus_version_id`, `title`, `kind`, `unit_id`, `unit_number`, nullable `topic_id`, `page_number`, `start_char` and `end_char`. Page numbers start at one. Unicode offsets refer to the quotation within the full reviewed page. The start is inclusive and the end is exclusive. Convert code-point offsets before slicing JavaScript strings. Treat the answer and title as untrusted text.

An empty response can follow missing evidence, an unsupported quotation or invalid model output.

```json
{
  "request_id": "20000000-0000-4000-8000-000000000001",
  "retrieval_id": "20000000-0000-4000-8000-000000000002",
  "status": "insufficient_evidence",
  "answer": null,
  "citations": []
}
```

Expect 401 for a missing or revoked session, 404 for an unavailable selection, 409 for a change in evidence, 422 for invalid input or no whole passage fitting the context budget, 429 for rate limiting and 503 for an unavailable dependency, busy generator or timeout. Refresh the catalog and retry a changed selection. Honor `Retry-After` when supplied. The process quota allows six answer requests per user per minute, also counted against the 20-search allowance. See the [operator guide](ANSWERS.md).

## Question images

Both requests require the same active bearer session, `X-Scholar-Client: web` and an allowed origin if supplied. Responses use `Cache-Control: no-store`. Keep the preview and receipt in memory. See [image processing and retention](VISION.md).

1. POST `/v1/uploads/images` with `multipart/form-data` containing exactly one file field named `image`. Send a single-frame JPEG (`.jpeg` or `.jpg`), PNG or WebP with matching MIME type and bytes. The file limit is 8,000,000 bytes, with 16,384 additional bytes for multipart overhead. Each edge must be 32–8,192 pixels and total area at most 16 million pixels. No URLs or extra fields.
2. A 201 response contains `status`, `message`, `candidates`, `kind`, `upload_token` and `expires_at`. For `confirm` or `choose_question`, show the proposed `text` or `flow` transcription and allow corrections. For `unreadable`, `crop_required` or `describe_diagram`, the token, expiry and kind are null. Ask for a better crop or typed question. No solution has been requested yet.
3. POST `/v1/vision/solve` with JSON containing the receipt as `upload_token`, boolean `confirmed` set to `true`, one corrected `question` (1–1,500 characters), UUIDs `branch_id`, `subject_id` and `syllabus_version_id`, and an integer `semester` (1–8). For multiple candidates, send the one-based `question_number` within the returned list (at most 10). Optional `unit_id`, `topic_id` and `exam` follow the academic query contract. Select a published syllabus even for local calculations. The receipt expires after ten minutes or a process restart.

A 200 response includes `method` (`equation`, `flow`, `academic` or `clarification`), `status` (`solved`, `answered`, `partial`, `insufficient_evidence` or `clarification`), ordered `steps`, nullable `conclusion` and nullable `result`. Preserve the nested academic result, including citations and historical records. Steps may be empty when evidence is missing or clarification is needed. Neither operation appends to chat.

Per process, the API allows two simultaneous recognitions and six upload attempts per user per minute. Browser write limits and the existing query, search and generation limits also apply. Expect 400 for invalid length, 401 or 403 for access checks, 404 for an unavailable receipt or catalog selection, 408 for a stalled upload, 409 for changed evidence, 413 for excess bytes, 415 for mismatched media, 422 for an invalid image, selection or confirmation, 429 for a quota and 503 for a busy or unavailable worker or dependency. Follow `Retry-After` when present.

## Conversations

The [AI Tutor](CHAT_UI.md) creates a thread on the first question, requests five complete turns per history page and fetches the matching turn again when a source opens. For a turn at revision `r`, the source viewer uses `before=r+1` and verifies the returned turn ID. No storage URL or additional download permission is issued.

All six operations require a bearer token and return `Cache-Control: no-store`. POST, PATCH and DELETE also require `X-Scholar-Client: web` and an allowed origin when provided. The authenticated session supplies the owner. See the [conversation guide](CONVERSATIONS.md) for follow-ups and retention.

| Method and path | Meaning |
| --- | --- |
| POST `/v1/conversations` | Supply `title` (1–200 characters after trimming, no control characters) and a published `syllabus_version_id` UUID. Returns 201 with a conversation at revision 0. |
| GET `/v1/conversations` | Owner's conversations ordered by most recently updated, then ID. Uses `limit` (1–100, default 25) and `offset` (default 0). |
| GET `/v1/conversations/{conversation_id}/messages` | Returns `conversation`, newest-first `turns` and nullable `next_before`. Send `limit` (1–10, default 5) and the preceding page's `next_before` as `before` to read older complete turns. |
| PATCH `/v1/conversations/{conversation_id}` | Supply `title` and the current integer `revision`. Returns the updated conversation. |
| DELETE `/v1/conversations/{conversation_id}` | Supply the current `revision` as a query parameter. Returns 204. This deletes the thread, paired messages and associated feedback. |
| POST `/v1/chat` | Supply `conversation_id`, a fresh UUID `turn_id`, `revision`, `question` (1–1500 characters) and optional `unit_id`, `topic_id` or `exam` from [academic routing](#academic-routing). Returns `conversation`, `turn` and `replayed`. |

Conversation fields are `id`, `syllabus_version_id`, `title`, `revision`, `created_at`, `updated_at` and `available`. Titles and messages are private. A turn includes `turn_id`, `revision`, `created_at`, `question`, the structured `response` from the router, `source_changed`, `context_turn_id` and `history_tokens`. If the original evidence is no longer available, the response is null and `source_changed` is true. `history_tokens` counts only historical prompt text, excluding structured selections, current input and newly retrieved context.

Retry a lost response with the same turn ID, question and options. The server returns an existing turn without another inference. Use the latest conversation revision for a new turn. A conflicting payload or stale edit returns 409. Other responses include 401 for invalid sessions, 403 for the browser guard, 404 for an inaccessible thread or syllabus, 422 for invalid input, 429 for quotas and 503 for infrastructure errors. A withdrawn syllabus blocks new turns. The owner can still rename or delete the thread.

## Academic routing

POST `/v1/query` accepts JSON under a live bearer session and uses `Cache-Control: no-store`. The request is independent of previous turns. See [routing decisions](ROUTING.md) for the workflow and limits.

| Field | Meaning |
| --- | --- |
| `question` | Required for text, 1–1500 characters. Input follows the same control-character and whitespace checks as student search. |
| `input_kind` | `text` by default. `image` requests a typed handoff message only. No upload, remote file or image bytes are accepted. |
| `branch_id`, `semester`, `subject_id`, `syllabus_version_id` | Send three catalog UUIDs and an integer semester 1–8 for an academic lookup. Missing selection prompts clarification. A selection outside the published catalog returns 404. |
| `unit_id`, `topic_id` | Optional catalog UUIDs. A unique unit number in the text can resolve the unit. Topics require a unit and apply to concept queries only. |
| `exam` | Optional object with at least one of `mode`, `year`, `session`, `exam_type`, `marks`, `contains`, `family_id`, `document_version_id` or `question_id`. This selects historical retrieval. The shared filters follow the [PYQ contract](#verified-pyqs). |
| `exam.mode` | `questions`, `latest` or `repeats`. If omitted, recognized wording selects the mode. The default for general historical requests is `questions`. |
| `exam.question_id` | Select one UUID from the current filtered page or a repeat example for explanation. Send the selection and filters again with the new text. This ID grants no additional access. |

An example with no catalog selected should ask for the missing selection.

```json
{"question":"Unit II ke 7 marks wale PYQ dikhao","exam":{"year":2001}}
```

Every HTTP 200 result includes `request_id`, `route`, `status` and nullable `message`, `exam_mode`, `applied_filters`, `records`, `explanation` and `explained_question_id`. Use `exam_mode` to read `records` as the corresponding PYQ page. The router returns up to 20 items from offset zero. Use the matching PYQ GET route with `applied_filters` and the next offset when `has_more` is true. Use the response from `/v1/answers` as the schema for `explanation`. Its citations refer only to the extractive answer.

| Route | Status | Client action |
| --- | --- | --- |
| `concept` | `answered` | Render the cited explanation. |
| `pyq` | `answered` | Render original text, page, exam metadata and coverage limits. |
| `mixed` | `answered` or `partial` | Render the records and any supported explanation separately. A null `explained_question_id` means a separate concept was requested. |
| `clarification` | `clarification` | Display `message` and any candidates. Submit a new complete request. |
| `image` | `clarification` | Direct the student to POST `/v1/uploads/images` or ask for the typed question. The JSON query route does not accept image bytes. |
| `missing_information` | `insufficient_evidence` | Show `message`. No supported answer or verified match was available, or the request asked for a prediction. |

Errors include 401 for a missing or expired session, 404 for unavailable catalog selections, 409 for changed evidence, 422 for invalid fields or model context overflow, 429 for rate limits and 503 for an unavailable service. Each user has 20 routing attempts per process per minute. Requests using RAG also consume the shared limits of six answer attempts and 20 search attempts. The response never treats an operational error as a missing exam.

## Verified PYQs

All routes require a live bearer session and return `Cache-Control: no-store`. The three student operations read published historical records. They use the same query parameters. See [the PYQ guide](PYQ.md) for the counting rules.

| Method and path | Result |
| --- | --- |
| GET `/v1/pyq/questions` | Paginated verified transcriptions, with `coverage` set to `verified_records_only`. |
| GET `/v1/pyq/latest` | The latest verified date or year within the filters, with matching questions and a coverage notice. |
| GET `/v1/pyq/repeats` | Reviewed similarity groups found in at least two distinct matching sessions. Each item has `family_id`, `label`, `session_count`, `first_year`, `last_year` and two cited `examples`. |

| Parameters | Validation and behavior |
| --- | --- |
| `branch_id`, `semester`, `subject_id`, `syllabus_version_id` | Required. Three UUIDs and a semester from 1 through 8. They must match one visible catalog version. |
| `unit_id` | Optional UUID belonging to that version. Returns each linked question once. |
| `year` | Optional integer from 1000 through 9999. Only a verified year or verified date can supply it. |
| `session`, `exam_type` | Optional exact text labels, trimmed and case-insensitive, 1–160 characters. Wildcards have no special meaning. |
| `marks` | Optional exact nonnegative value with at most four whole-number digits and two decimal places. Zero excludes unknown marks. |
| `contains` | Optional literal case-insensitive substring of the approved question, 1–160 characters. Percent and underscore are ordinary text. |
| `family_id`, `document_version_id` | Optional UUIDs to inspect one reviewed group or source. Use the group ID with the questions route for all its verified occurrences. |
| `limit`, `offset` | Default 20 and 0. Limit 1–50 and offset 0–100000. Repeat pagination counts groups. |

Collections return `items`, `limit`, `offset` and `has_more`. Each question has `id`, `number`, `question_text`, `marks`, `exam_year`, `session_label`, `session_date`, `exam_type`, `paper_code`, `title`, `document_version_id`, `document_revision`, `page_number`, `branch_id`, `semester`, `subject_id`, `syllabus_version_id`, `unit_ids`, `family_id` and `family_label`. The text is the verified transcription. Marks serialize as decimal strings. Missing marks, dates, years, paper codes and group references are nullable.

The latest response also includes `latest_verified_year`, `latest_verified_date`, `unknown_year_papers`, `latest_actual_exam` and `notice`. The actual most recent university examination is always marked `unknown`. A `latest_verified_date` status includes all questions tied on the newest date. A `latest_verified_year` status returns the highest known year when any matching record in that year lacks a full date. `unknown_year` means no matching paper has a verified year. `unavailable` means no verified match. Both return an empty list. Pagination can also produce an empty page.

### Staff review of question groups

The existing exam approval payload accepts optional integer `exam.exam_year` when only the year is verified. If `session_date` is supplied, both years must agree. The staff question listing includes `exam_year`. No date is manufactured from a session label.

Group operations require a reviewer or admin. For writes, supply `X-Scholar-Client: web` with an allowed origin. An explicit `confirmed: true` means a human reviewed the similarity decision. Use the revision returned by the previous operation.

| Method and path | Contract |
| --- | --- |
| GET `/v1/review/question-families` | Required `subject_id` with optional `limit` (1–100, default 25) and `offset`. Shows approved and withdrawn groups for review. |
| POST `/v1/review/question-families` | Supply `syllabus_version_id`, `label`, `question_ids` (2–100 distinct published question UUIDs) and `confirmed`. Returns 201. |
| PATCH `/v1/review/question-families/{family_id}` | Send the complete reviewed selection plus `revision` to replace membership and label. Returns 200. |
| POST `/v1/review/question-families/{family_id}/withdraw` | Send `revision` and `confirmed`. The group and memberships become rejected. Original exam records remain intact. |

Staff records include `id`, `subject_id`, `label`, `review_status`, `question_ids` and `revision`. Labels are unique per subject, including withdrawn groups. A question may appear in only one active group through this command. The group must cover at least two distinct known sessions from the same published syllabus.

Expect 401 for a missing or expired session, 403 for insufficient staff permissions or an untrusted write, 404 for an unavailable student scope, 409 for conflicting membership, invalid group scope or stale revisions, 422 for invalid fields, 429 for throttled writes and 503 for unavailable dependencies. A valid selection without matching records returns HTTP 200 and no questions.
