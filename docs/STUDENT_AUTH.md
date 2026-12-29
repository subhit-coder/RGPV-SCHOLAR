# Student authentication · Module 18

## Purpose

Students use the existing Supabase identity system from the React application. FastAPI handles the provider exchange, refresh cookie and database session checks. The browser shows the signed-in account and its server-assigned roles. Choose **Open dashboard** to browse the [published catalog](DASHBOARD.md).

## Local setup

Use the existing [backend environment](../README.md#run-locally-on-windows), [protected development login](SUPABASE.md), [email confirmation setup](AUTH.md#development-setup) and [Node installation](FRONTEND.md#run-on-windows). No new package, provider key, migration or template change is required. Start from the repository root in two PowerShell terminals. Use only one server per port.

```powershell
# Terminal 1. AuthCheck makes read-only checks and sends no email.
.\scripts\supabase-dev.ps1 -Action AuthCheck
.\scripts\supabase-dev.ps1 -Action Serve
```

```powershell
# Terminal 2. Install once on a fresh checkout.
Set-Location frontend
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

Use [127.0.0.1:5173](http://127.0.0.1:5173/) with the backend on `127.0.0.1:8000`. The optional `VITE_API_ORIGIN` is a public origin. `WEB_ORIGIN` is the allowed UI origin on FastAPI. Use the same hostname on both ports. Hosted environments require HTTPS and a same-site cookie design. Do not place Supabase credentials in frontend settings. See [the configuration example](../frontend/.env.example) and [the origin validator](../frontend/src/origin.ts).

## Screens and API contracts

| Local route | Action and result |
| --- | --- |
| [Register](http://127.0.0.1:5173/register) | Enter an email and confirm a new 12–256 character password. POST `/v1/auth/register` returns 202 for an accepted request. Continue to verification. |
| [Verify email](http://127.0.0.1:5173/verify-email) | Supply the original unused confirmation link or a numeric code and email. POST `/v1/auth/verify` returns an access grant. |
| [Sign in](http://127.0.0.1:5173/login) | POST `/v1/auth/login` with email and password. Verify the returned session with GET `/v1/auth/me`. |
| [Account](http://127.0.0.1:5173/account) | Show only a validated account. **Sign out** calls POST `/v1/auth/logout`. The other tabs in the same browser origin clear their in-memory state on the sign-out notification. |
| [Forgot password](http://127.0.0.1:5173/forgot-password) | POST `/v1/auth/forgot-password` returns 202. A neutral response protects account privacy. Check the inbox and spam folder. |
| [Reset password](http://127.0.0.1:5173/reset-password) | Confirm the new password locally. With a valid recovery proof, POST `/v1/auth/reset-password` updates the password and requests global sign-out. A 204 returns the student to sign-in. |

Each write includes `X-Scholar-Client: web` and the browser includes credentials. Protected requests supply an in-memory bearer token. The [HTTP contract](API_DOCUMENTATION.md#authentication) documents the payloads. The server controls the proof type, caller identity and permissions. The form cannot assign a role.

## Email links and codes

**For a standard Supabase email, copy the original link address without opening it.** Paste it into the masked **Email link or code** field. Only use an email you requested. Do not paste a redirected browser URL, an access token or another person's message. Keep all proofs out of chats, logs and screenshots.

- The client obtains the exact public verification URL from [FastAPI](../backend/app/api/auth.py) at `GET /v1/auth/email-link`. `parseLink` checks the HTTPS origin, path, action type and single token parameter. A signup link must specify `signup`. A reset link must specify `recovery`. The browser extracts `token_hash` and discards the redirect target. It never visits the submitted URL. The link determines the account. An email field cannot override it.
- If an email contains a numeric code, enter the matching email and 6–10 digits. `emailProof` keeps leading zeros and submits `email` plus `token`. See [Supabase email template variables](https://supabase.com/docs/guides/auth/auth-email-templates). The client has no implicit-flow callback or custom redirect setting.
- A 202 response does not prove delivery. If a signup link has already confirmed the account, try normal sign-in. For an already opened recovery link, see the [development callback guide](AUTH.md#recovery-email-opened-in-the-browser) or request a fresh recovery email after the provider cooldown. Avoid repeated submissions.

### If signup mail does not arrive

See [the development sender setup and code templates](../emails/README.md) for an inbox outside the project organization.

1. Verify the precise project in the [SMTP settings](https://supabase.com/dashboard/project/_/auth/smtp). If custom SMTP is off, the [Supabase default sender](https://supabase.com/docs/guides/auth/auth-smtp) limits email to addresses belonging to the project's organization team. Compare the exact address in [Organization → Team](https://supabase.com/dashboard/org/_/team). An application user under Authentication → Users has a different purpose. Never grant project access just to enable delivery.
2. Check [the provider limits](https://supabase.com/docs/guides/auth/rate-limits) and spam folder before requesting another email. If custom SMTP is on, check the sender's verification and delivery event for the attempt. Do not share recipient details, links, logs containing secrets or SMTP credentials.
3. Known signup failures now keep the student on the form. The [provider adapter](../backend/app/auth/provider.py) maps a limited set of [Supabase error codes](https://supabase.com/docs/guides/auth/debugging/error-codes) without forwarding private messages. An existing account or an unclassified rejection can still produce a neutral response. Do not infer account existence from a screen transition.

## Code and design

1. [App.tsx](../frontend/src/App.tsx) creates one `Session` per mounted application. The header links to registration, sign-in or account. The previous tool search now lives below the study cards. Screen strings come from [strings.ts](../frontend/src/auth/strings.ts). The [form stylesheet](../frontend/src/auth/auth.css) uses the existing design tokens and local illustration.
2. [AuthScreen.tsx](../frontend/src/auth/AuthScreen.tsx) validates fields, rejects mismatched passwords, moves focus to errors and blocks duplicate submission. Entered passwords remain in the current form. The next confirmation screen can prefill the email from React state. No credentials are written to navigation history.
3. [api.ts](../frontend/src/auth/api.ts) limits calls to named auth operations, rejects redirects, sets timeouts, checks status and response shape, and maps errors to translated messages. The browser receives no refresh token in the JSON body. Backend details stay out of the error UI.
4. [session.ts](../frontend/src/auth/session.ts) calls `grant` and then `account`. Only the second successful response transitions to an active view. A missing or revoked session removes access. Other failures hide private content and allow retry or sign-out. The backend checks each protected request independently.
5. An in-memory timer requests POST `/v1/auth/refresh` shortly before expiry. A shared promise prevents duplicate refresh calls in a tab. [Web Locks](https://developer.mozilla.org/en-US/docs/Web/API/Web_Locks_API) serialize cookie operations in supporting browsers. A generation counter prevents stale completions from restoring a cleared session. Cross-tab notifications carry only the login or logout event. See [Supabase session rotation](https://supabase.com/docs/guides/auth/sessions).
6. A non-sensitive `scholar-session-active` flag tells the app to try restoring a session after a reload. Opening `/account` also tries restoration directly. Editing this flag cannot grant access. The access token stays in memory. FastAPI sets the refresh token in an [HttpOnly cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) scoped to `/v1/auth`. This avoids persistent JavaScript-readable credentials, a risk described in [OWASP browser storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html). A compromised same-origin script could still act as the user.

Sending passwords directly from React to Supabase would require a separate browser session lifecycle. Reusing FastAPI keeps provider errors, cookie policy, session validation and roles in one place. Before release, verify real delivery, cross-browser behavior, provider limits and the hosted cookie and redirect configuration.

## Verification and debugging

```powershell
# Repository root
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_auth.py
Pop-Location
Push-Location frontend
npm.cmd run check
npm.cmd run build
npm.cmd test
npm.cmd run test:e2e
Pop-Location
```

- [Provider and API tests](../backend/tests/test_auth.py) cover token checks, public configuration, permissions and cookie behavior. [Browser client tests](../frontend/tests/auth.test.ts) cover conflicting links, proof extraction, invalid responses, expiry and concurrent refresh.
- [Chrome tests](../frontend/tests/auth.spec.ts) intercept auth requests and use synthetic identities in isolated browser contexts. They verify signup and reset navigation, validation, safe errors, the HttpOnly cookie, reload, two-tab logout, retry and selected accessibility rules. The [development log](DEVELOPMENT_LOG.md) separates the automated results from live configuration probes.
- For a manual check without sending anything, visit registration and submit an empty form. Focus should move to the email. Try a mismatched confirmation and check that no request leaves the page. Toggle language and theme. Navigate to the sign-in screen and inspect the recovery links.
- Real signup can create an identity. Recovery changes a password and signs out sessions. Only perform those checks with consent and a dedicated development identity. [Email setup](../emails/README.md) describes the sender and separate student inbox. The automated signup test covers code entry and navigation. Real inbox delivery is still pending.

| Symptom | Diagnostic |
| --- | --- |
| 401 | Check confirmation, the proof's purpose or expiry. A protected route requires a current session. |
| 403 | Check the allowed origin, client header and server-granted access. |
| 422 | Check field lengths and confirmation. A rejected reset may consume a proof. |
| 429 | Wait for the local or provider rate limit window. Do not repeatedly request emails. |
| 503 or a connection error | Verify the configured launcher is running. A bare FastAPI process can answer liveness without Auth configured. |
| Signed out after reload | Check the hostname, browser cookie policy, local storage availability and presence of the restricted cookie. Never copy its value. |

## Interview practice

1. Why must a successful login grant be followed by a server-side profile check?
2. What does an HttpOnly refresh cookie protect, and what risk remains if an attacker can execute a script on the same origin?
3. What can happen if two tabs rotate a refresh token at once, and how do a shared promise and a browser lock solve different parts of the problem?

**Exercise** — Add a browser test that starts with a session hint but no refresh cookie. Verify that the account screen never reveals a profile and that the user ends up at sign-in. Explain why a browser flag cannot authorize access.
