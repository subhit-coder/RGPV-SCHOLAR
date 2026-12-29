# AI Tutor and source viewer · Module 20

## Purpose and limits

Students can ask a question about a published syllabus, continue a private conversation and check the original text behind an answer. One chat stays bound to one syllabus version. Questions can be in English, Hindi or Hinglish. Reviewed passages and exam transcriptions keep their original wording. The interface labels support English and Hindi.

The MVP uses the [conversation API](API_DOCUMENTATION.md#conversations), [routing service](ROUTING.md) and [catalog](DASHBOARD.md). A question can request a concept, historical records or both. The answer service returns a supported quotation. The viewer shows that original excerpt or the verified question, its document title, page and revision. The student API provides no full PDF download or page image. There is no new storage permission, migration, paid service or provider credential.

The current pilot has two private references and no published syllabus. A signed-in student can open the history screen. Starting a new chat needs a published syllabus. A grounded concept answer additionally needs approved, indexed evidence. The app contains no substitute academic records.

## Run on Windows

Use the existing [backend setup](../README.md#run-locally-on-windows), configured [development account](STUDENT_AUTH.md#local-setup) and [Node installation](FRONTEND.md#run-on-windows). Run each server once from the repository root.

```powershell
# Terminal 1
.\scripts\supabase-dev.ps1 -Action Serve

# Terminal 2. Install when setting up this revision.
Set-Location frontend
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

Use the optional public `VITE_API_ORIGIN` only for a separate API host. Development defaults to `http://127.0.0.1:8000`. A same-origin production host must route `/v1/*` to FastAPI. Keep the existing backend settings and local embedding and answer models. No credentials belong in Vite configuration.

## How it works

1. [App.tsx](../frontend/src/App.tsx) restores a session before mounting the lazy chat screen. [Dashboard.tsx](../frontend/src/catalog/Dashboard.tsx) passes the selected published version to `/chat?version=…`. Direct entry at [AI Tutor](http://127.0.0.1:5173/chat) offers saved threads and a link to choose a subject.
2. [useChat.ts](../frontend/src/chat/useChat.ts) obtains current unit and topic options using [readOutline](../frontend/src/catalog/api.ts). Changing the unit clears the topic. A topic is submitted only when it belongs to the selected unit. The server resolves the academic scope.
3. The first submission creates a thread using up to 80 characters of the question as a title. Each new turn receives a random UUID. The client sends the current revision, question and optional unit and topic. The server decides what context to use. See [conversation management](CONVERSATIONS.md).
4. [session.ts](../frontend/src/auth/session.ts) keeps the bearer token in memory. It sends the web client header on writes, disables caching and rejects redirects. A late response from a previous session cannot log out a new account.
5. [api.ts](../frontend/src/chat/api.ts) validates response shape, thread and version identity, question references, page order and citation length. Character offsets count Unicode code points. The UI converts a zero-based, end-exclusive range into one-based inclusive positions.
6. [ChatPage.tsx](../frontend/src/chat/ChatPage.tsx) displays 20 thread titles per page. It reverses the newest-first pages of five complete turns for reading. Older pages use the server cursor. If page revisions disagree the UI requests a reload. The active thread ID is kept in browser history state. The draft, source text and retry payload are held in memory only. Titles and messages persist in the private database.
7. [Replies.tsx](../frontend/src/chat/Replies.tsx) separates verified exam records from answer citations. The latest verified results have a coverage warning. Repeated groups count verified sessions. No prediction is made. A null or withdrawn response is hidden. Before displaying the original text, the viewer reads the turn again and compares its ID, reference, page and text. This extra read protects against changes between the initial answer and opening the source. An already displayed result can remain visible until the next check.
8. [strings.ts](../frontend/src/chat/strings.ts) and [chat.css](../frontend/src/chat/chat.css) provide translated labels, desktop history, a compact mobile menu, light and dark modes and loading, empty and error states.

### API operations

| Action | Request | Expected result |
| --- | --- | --- |
| List chats | GET `/v1/conversations?limit=20&offset=…` | Owner's thread summaries |
| Create | POST `/v1/conversations` | 201 with thread ID and revision 0 |
| Ask | POST `/v1/chat` | Conversation, turn and replay flag |
| Read history or recheck a source | GET `/v1/conversations/{id}/messages?limit=5&before=…` | Thread and paired turns. Omit the cursor for the newest page. |
| Rename | PATCH `/v1/conversations/{id}` | Updated title and revision |
| Delete after confirmation | DELETE `/v1/conversations/{id}?revision=…` | 204 and removal of associated messages and feedback |

### Rendering and security

[Markdown.tsx](../frontend/src/chat/Markdown.tsx) loads only when a quotation needs rendering. [react-markdown](https://github.com/remarkjs/react-markdown) 10.1.0 and [remark-math](https://github.com/remarkjs/remark-math) 6.0.0 handle formatting. An allowlist keeps lists, emphasis, blockquotes, code and related text elements. Raw HTML is skipped. Links and remote images cannot load. Questions, paper text, titles and the source viewer use plain text.

[KaTeX](https://katex.org/docs/options) 0.19.4 renders into a dedicated element with local fonts, trust disabled, strict parsing, a formula length limit and bounded macro expansion and size. Invalid formulas fall back to text. See [KaTeX security guidance](https://katex.org/docs/security). The [npm manifest](../frontend/package.json) pins the nested math dependency to the same patched KaTeX version. Recheck the [advisory](https://github.com/advisories/GHSA-238p-pmpm-9mq7), dependency tree and math tests before removing the override.

The rendered answer can interpret Markdown punctuation. The source modal preserves the exact original text for comparison. Rendering an arbitrary HTML string would give untrusted content more control over the page. Using a separate source download endpoint would require additional publication and redistribution checks.

[Vite's license report](https://vite.dev/config/build-options#build-license) is enabled in [vite.config.ts](../frontend/vite.config.ts). Check `dist/licenses/dependencies.md` alongside the existing font notices when preparing a release.

### Failure handling

| Situation | Response |
| --- | --- |
| First create response lost | Check the refreshed chat list. Creation has no idempotency key, so a thread may exist without messages. |
| Turn receipt lost | **Retry same message** reuses the same UUID, revision, question and filters. Changing the question starts a new attempt. Check history after navigation or a page reload. |
| 401 or 403 | A current 401 clears the session. A denied operation shows a fixed access message. |
| 404 or changed source | Recheck availability. An unavailable syllabus blocks new turns. An existing owner can still manage a withdrawn thread. |
| 409 | Reload before sending. No automatic write replay occurs. |
| 422 or 429 | Check question length and scope, or wait for quota recovery. |
| Missing evidence | Display the router's explanation. Do not replace missing evidence with a model guess. |

## Verification

From the repository root, run the following checks. The [unit tests](../frontend/tests/chat.test.tsx) cover response validation, Unicode ranges, untrusted markup, math and code. The [browser suite](../frontend/tests/chat.spec.ts) uses [isolated data](../frontend/tests/chatFixture.ts) and intercepts the Auth, catalog and chat calls. A live student login is separate.

```powershell
Push-Location frontend
npm.cmd run check
npm.cmd run build
npm.cmd test
npm.cmd run test:e2e
npm.cmd ls katex
npm.cmd audit --omit=dev
Pop-Location

Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q -m "not cloud"
Pop-Location
```

The approved development check `.\scripts\supabase-dev.ps1 -Action VerifyChat` runs a local model with synthetic identities under a rollback-only database fixture. Results are recorded in the [development log](DEVELOPMENT_LOG.md).

### Manual walkthrough

1. Visit [AI Tutor](http://127.0.0.1:5173/chat) in a fresh browser. Expect sign-in. A verified account can see its own history. Select **New chat** to choose a published course.
2. When approved material is available, choose **Ask AI Tutor** on the dashboard, select a unit and ask a related question. Press Enter to submit or Shift + Enter for a new line.
3. Open **View source** on a supported answer. Compare the original quotation, page and revision with the authorized reference. Close with Escape. Ask a follow-up and reload the thread.
4. Rename the test chat. Cancel deletion once. Confirm only for a disposable thread you intend to remove. Check a second browser tab after signing out.

## Interview practice

1. Why does reusing a turn UUID matter when the database committed a reply but the browser lost its response?
2. Why does the viewer verify the turn again before revealing the original quotation?
3. How can UTF-16 string indexing break a citation that uses Unicode code points?

**Practical exercise** — Add a mock history page whose revision changes while older turns load. Assert that no inconsistent answer is displayed and that reloading restores the newest coherent page.

