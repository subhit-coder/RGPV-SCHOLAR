# Private conversations · Module 15

## Objective

Students can return to a subject-specific conversation and ask a follow-up. The owner can create, list, rename and delete threads. A turn stores a user message and a structured assistant result together. Use POST `/v1/query` when no history is wanted.

Each thread is bound to a published syllabus version. The API derives the branch, semester and subject on the server. Use a separate thread for a different version. The current development pilot contains two private metadata references. Real conversations with the pilot subjects require authorized publication first.

## Request flow

```mermaid
flowchart TD
    A[Verify token and browser guard] --> B[Check session and read owner thread]
    B --> C[Replay a matching saved turn]
    B --> D[Check revision and resolve any follow-up]
    D --> E[Release connection and route query]
    E --> F[Recheck session and lock owner thread]
    F --> G[Save a user and assistant message together]
    G --> H[Revalidate the saved evidence]
    H --> I[Commit or roll back both messages]
```

1. [The HTTP router](../backend/app/api/chat.py) applies authentication, origin checks for mutations and the [request contracts](../backend/app/chat/schemas.py). The client sends the current integer revision and a fresh UUID per turn. A retry reuses the original UUID, text and options.
2. [The repository](../backend/app/chat/repository.py) queries the existing owner-filtered tables. It pairs user and assistant messages on conversation, turn and revision. The result contains only the owner's thread, even when the requester is an application reviewer or admin.
3. [The service](../backend/app/chat/service.py) checks for a committed turn before charging another inference. If a new turn uses an old revision, the service returns 409. It runs [academic routing](ROUTING.md) after releasing the connection. Existing search and answer quotas apply. A failed model call creates no half-finished chat turn.
4. [The migration](../backend/alembic/versions/0012_chat.py) installs [two restricted functions](../backend/alembic/versions/0012_chat.sql). `write_chat` checks the current session, locks the owner row, compares revisions and writes both roles with one ordered revision. Two concurrent requests can start inference before either commits. The second writer must reuse the matching committed result or refresh after a conflict. Usage accounting for work already performed can survive a chat conflict.
5. `chat_quote_visible` checks a saved quote against the current published source, revision, index generation, chunk text, page offsets and syllabus. The API reruns the original exam filters and checks a digest of the complete result page. A change in any item can hide the entire saved result. On a mismatch or withdrawal, the student sees the original question, `source_changed=true` and a null response. The database retains the private turn until deletion.

## Follow-ups and token budget

[Context preparation](../backend/app/chat/context.py) considers only the preceding complete turn, and only for recognized phrases. A fresh question does not inherit the transcript. The student can explicitly select a new unit or a particular exam. A conflicting choice or an unclear reference prompts clarification.

- “Isko dobara samjhao” reuses the previous concept as a fresh question in its cited unit and topic. “Give an example” adds the new wording. Neither case treats the old assistant answer as evidence.
- The topic summary is extractive. It keeps the original student question or its complete first sentence if the question is too long. Further follow-ups reuse that compact topic without accumulating prior prompts. A summary exceeding **128 Qwen tokens** is rejected. The normalized combined question is limited to 1,500 characters. The existing encoder and generator retain their respective 512-token search, 2,048-token prompt and 192-token output limits.
- “Doosra wala solve karo” can select the second visible question on the preceding verified page. Repeated-question examples use displayed order. A selection outside that page requires clarification. Structured exam IDs use zero historical text tokens. The selected question is retrieved again through the same published filters.
- A long discussion, a switch between unrelated topics or a reference to a much older message can require restating the question. A generated conversation summary might retain more context but could introduce unsupported facts. This implementation uses a short topic and explicit identifiers.

## Data and privacy

[Conversation and message mappings](../backend/app/models/activity.py) use the existing scholar schema. New columns track revision, turn order and bounded JSON metadata. An index enforces one row per turn revision and role. Historical rows with no turn revision are preserved by the migration and excluded from the new paired-turn feed. The pre-migration development inventory was empty.

The database stores normalized questions, private titles, assistant reply text, compact context, references and request metadata. It does not copy a whole exam results page into each message. A thread deletion cascades to its messages and feedback. Usage metadata and backup retention are separate. See [security boundaries](SECURITY.md#private-chat-history). The application has no public chat sharing or teacher access to student histories.

## Reproduction on Windows

Use the existing [locked installation](../README.md#run-locally-on-windows), development Supabase login, and [local model files](ANSWERS.md). No new package, key or environment variable is required. The incremental migration is `0011_pyq` to `0012_chat`. The SQL preview below runs offline.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m pytest -q tests/test_chat.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0011_pyq:0012_chat --sql
Pop-Location
.\scripts\supabase-dev.ps1 -Action VerifyChat
.\scripts\supabase-dev.ps1 -Action Serve
```

The [development verifier](../backend/app/db/verify_chat.py) uses synthetic identities and pages in the [retrieval fixture](../backend/app/db/verify_retrieval.py). It bypasses browser JWT decoding, checks PostgreSQL sessions and roles, runs local models and rolls back test data. The [offline tests](../backend/tests/test_chat.py) cover the context budget, selected PYQ cases, error handling and replay. See [measured results](DEVELOPMENT_LOG.md#2026-12-28--module-15).

## Manual checks

1. Open [Swagger](http://127.0.0.1:8000/docs). Try GET `/v1/conversations` without a token and expect 401. Sign in locally as a test student and authorize Swagger. Never share the token. Use `X-Scholar-Client: web` on mutations.
2. Create a thread with a title and published syllabus UUID. A private draft should return 404. Use the rollback verifier for successful cases while the pilot is private.
3. Send the returned ID, current revision, a new turn UUID and a question to POST `/v1/chat`. Repeat the exact request. Check `replayed` and verify the turn ID and quotation are unchanged. Keep the turn ID but change the question and expect 409.
4. Use a new UUID and the latest revision to ask “Isko dobara samjhao”. Compare the parent turn, historical token count and citation. Load the messages with `limit=1` and use `next_before` to request older turns.
5. Try the same thread as a second student. Reading, sending, renaming and deleting should return 404. Switch back to the owner, rename the temporary thread and delete it using the latest revision. Verify it disappears from the list.

## Debugging

| Symptom | Check |
| --- | --- |
| 401 or 403 | Check the session, origin and write header. |
| 404 | Confirm ownership and publication without exposing whether another user's thread exists. |
| 409 | Reload the latest revision. For a lost response, retry with the same ID, text and options. |
| 422 or 429 | Validate field lengths and IDs, then check the per-process browser, query, retrieval and answer limits. |
| 503 on follow-up | Check database readiness and the pinned Qwen tokenizer. The installed tokenizer must be compiled before encoding. |
| Hidden reply | Check withdrawal, reindexing, changed question text or changed exam results. Do not return the stored text directly. |

## Interview practice

1. Why does the service check ownership before inference and repeat the check when saving?
2. How do the turn UUID, conversation revision and unique index handle different kinds of retries?
3. Why can a short student-authored summary help retrieval while an old answer is unsafe as fresh evidence?

**Exercise** — Trace two clients sending different questions at revision 3. Predict the committed messages, the losing client's status and the result of retrying the successful turn ID. Then withdraw its source and describe the history response.
