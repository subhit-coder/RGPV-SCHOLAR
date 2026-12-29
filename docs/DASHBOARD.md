# Student dashboard and academic navigation · Module 19

## Goal and scope

A student needs the right course and scheme before studying a unit. Subject codes alone can recur across branches or versions. The [dashboard](http://127.0.0.1:5173/dashboard) resolves a complete selection through authenticated requests. A valid empty catalog is a normal state while material is under review.

Inputs are a verified [student session](STUDENT_AUTH.md), academic choices and an optional search string. Outputs are the published outline, ordered topic titles and the source title, revision and optional effective date. Search matches the text as published. Changing the interface language preserves the academic wording.

This MVP reuses the [catalog API](API_DOCUMENTATION.md#academic-catalog) and the existing [publication process](REVIEW.md). It adds no dependency, database migration, cloud setting or academic content. The two [AIML pilot references](CATALOG.md) remain private drafts. The API does not supply PDF pages in this response. **Ask AI Tutor** opens [a new conversation](CHAT_UI.md) for the current published version. Each supported answer links to its excerpt and page reference.

## Local setup

Use the installed [Windows backend and Node environment](../README.md#open-the-frontend-on-windows) and [development Auth configuration](STUDENT_AUTH.md#local-setup). Start in the repository root. Skip a server that is already running.

```powershell
# Terminal 1. Uses the saved development configuration.
.\scripts\supabase-dev.ps1 -Action Serve

# Terminal 2. Install from the lockfile only on a fresh checkout.
Set-Location frontend
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

Open [sign-in](http://127.0.0.1:5173/login) and use an existing verified development identity. Choose **Open dashboard** on the account screen. The header and the **Syllabus Guide** also link to this page. Use the same hostname throughout. Keep passwords, links and codes out of logs and chat.

The only frontend configuration is the optional public `VITE_API_ORIGIN`. Development uses `http://127.0.0.1:8000` by default. A production build expects a same-origin API unless a public HTTPS origin was configured before building. Serve `/v1/*` through the API and reserve SPA fallback for browser routes. A static preview without API routing cannot restore a session.

## Design and data flow

1. [App.tsx](../frontend/src/App.tsx) starts session restoration on direct entry to `/dashboard`. The protected view mounts after the profile check. Anonymous users go to sign-in. A transient profile failure opens the recovery controls on the account screen.
2. [useCatalog.ts](../frontend/src/catalog/useCatalog.ts) reads `branch`, `semester`, `subject` and `version` through [React Router search parameters](https://reactrouter.com/api/hooks/useSearchParams). Only IDs found in the current options can enable the next request. Choosing a parent clears its descendants. These selections can appear in history. The search text stays in React state.
3. [Session.catalog](../frontend/src/auth/session.ts) sends a bearer token from memory to FastAPI. Catalog GETs omit cookies, disable caching, omit the referrer and reject redirects. A current 401 ends the local session. A generation check discards late responses after session replacement.
4. [readChoices and readOutline](../frontend/src/catalog/api.ts) validate the envelope, IDs, selected scope, source metadata and ordering. Each list follows `has_more` at 100 items per page within one 20-second deadline. A sole valid option can be selected automatically. If a requested ID is missing, the student must reset or choose again.
5. [Dashboard.tsx](../frontend/src/catalog/Dashboard.tsx) displays course controls, a version selector, expandable units and topic search. [strings.ts](../frontend/src/catalog/strings.ts) and [dashboard.css](../frontend/src/catalog/dashboard.css) cover English, Hindi, light and dark themes and responsive layouts. The reader treats catalog strings as plain text.
6. The [FastAPI routes](../backend/app/api/catalog.py) read the authenticated database views. Server checks decide what can be returned. The browser has no database login or storage key.

| Request under `GET /v1/catalog` | Required input | Result |
| --- | --- | --- |
| `/branches` | Session | Published branch choices |
| `/semesters` | Branch ID | Semester numbers |
| `/subjects` | Branch and semester | Subject codes and names |
| `/versions` | Branch, semester and subject ID | Syllabus schemes |
| `/versions/{version_id}` | Validated version ID | One complete ordered outline |

### Why use this approach?

[TanStack dependent queries](https://tanstack.com/query/latest/docs/framework/react/guides/dependent-queries) follow the existing selectors. Separate keys include the user and course scope. [Cancellation](https://tanstack.com/query/latest/docs/framework/react/guides/query-cancellation) propagates to fetch and inactive entries have zero retention time. This prevents a slow response from replacing a later selection. A failed recheck hides outdated results. A page already on screen can remain visible until revalidation.

A combined catalog endpoint could reduce round trips on slower connections. It would need a new response contract and pagination strategy. The current design loads only the selected course outline. Local filtering is suitable for a bounded syllabus and avoids sending search terms on every keystroke. A unit match preserves all its topics. A topic match keeps the original position in the unit. Very large catalogs may eventually need server-side filtering.

## Verification

Run these commands from the repository root. The Chrome suite uses isolated synthetic accounts and catalog responses. It never needs a real inbox. The status test uses the local API.

```powershell
Push-Location frontend
npm.cmd run check
npm.cmd run build
npm.cmd test
npm.cmd run test:e2e
Pop-Location

Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q -m "not cloud"
Pop-Location
```

To watch registration through the dashboard interactively, run the following from `frontend`.

```powershell
npm.cmd run test:e2e -- tests/dashboard.spec.ts --headed -g "a new student"
```

The [catalog unit tests](../frontend/tests/catalog.test.ts) cover paging, validation, filtering and stale responses. [Chrome tests](../frontend/tests/dashboard.spec.ts) exercise the full UI with [auth interception](../frontend/tests/authFixture.ts) and [isolated catalog data](../frontend/tests/catalogFixture.ts). Set `SCHOLAR_CAPTURE=1` for that test run to capture synthetic screenshots under the ignored `.tools` directory. Keep real user sessions out of screenshots.

The approved development check `.\scripts\supabase-dev.ps1 -Action VerifyCatalog` compares the two private references, tests isolated records under a synthetic database session and rolls back the test records. It does not authenticate a student in Chrome. Recorded results and limits are in the [development log](DEVELOPMENT_LOG.md).

### Manual checks and common mistakes

- In a fresh browser, visit the dashboard. Expect sign-in. Using an existing verified test account, sign in and open the dashboard. With the current pilot, expect **No syllabuses published yet**. Refresh and sign out. Back must not reveal the catalog.
- In an environment with published content, select a subject, choose a version, expand a unit and search for a topic. Change the semester. Confirm the previous version and topic results disappear. Try keyboard navigation, Hindi and dark mode on a narrow screen.
- To test a new address, first verify [email delivery configuration](../emails/README.md). Use **Create account** once, enter the code or original link from that request, then open the dashboard. A neutral signup response alone does not establish delivery. Avoid repeated attempts after a 429.

| Symptom | Check |
| --- | --- |
| Empty list with HTTP 200 | Check review and publication status. Drafts stay private. |
| Unexpected version or unavailable selection | Reset the selection and recheck the branch and semester. A 404 may indicate withdrawal. |
| 401 or 403 | Check the active session, allowed origin and server authorization. |
| 429 or 503 | Wait for the rate limit or check the configured API and readiness before retrying. |
| Build opens account recovery | Check the refresh request status and API routing. A response containing SPA HTML is invalid. |

## Interview practice

1. Why must a version ID in the address bar be validated against the current published selections?
2. How do query cancellation and a session generation counter protect against different races?
3. When would an aggregated endpoint be worth adding in place of multiple sequential selectors?

**Practical exercise** — Add a synthetic browser case for a source withdrawn during a tab switch. Return 404 when the tab regains focus. Assert that the old topic disappears and the student can select another published version.

