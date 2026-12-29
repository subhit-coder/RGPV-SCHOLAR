# Supabase authentication and authorization

Module 4 provides the backend for email and password sign-in. Supabase handles password storage, verification messages, password recovery, refresh and revocation. FastAPI verifies project access tokens and loads application permissions from PostgreSQL. The [Module 18 browser guide](STUDENT_AUTH.md) covers registration, verification, sign-in, recovery and logout through React.

## Development setup

Run these from the repository root on Windows with the [development database configuration](SUPABASE.md). The approved development project has `0002_auth` and subsequent revisions through `0012_chat`. A fresh project must have the reviewed schema and restricted login before Serve can run.

| PowerShell command | Purpose |
| --- | --- |
| `.\scripts\supabase-dev.ps1 -Action AuthSetup` | Prompt for the same project's publishable key, validate the email provider and save the key locally. |
| `.\scripts\supabase-dev.ps1 -Action AuthCheck` | Check the restricted connection, anonymous denial, ES256 signing keys, project key and email confirmation settings. No email sent. |
| `.\scripts\supabase-dev.ps1 -Action VerifyAuth` | Run rollback-only database isolation checks as the development migration owner. |
| `.\scripts\supabase-dev.ps1 -Action TestEmail` | Start an interactive sign-up and password recovery exercise with a real test account. |
| `.\scripts\supabase-dev.ps1 -Action TestLogin` | Sign in with an already confirmed account. Skips signup, the mode selection and the email-link prompt. |
| `.\scripts\supabase-dev.ps1 -Action RecoveryPage` | Serve the optional localhost recovery callback for up to 75 minutes to allow for an hourly email limit. |
| `.\scripts\supabase-dev.ps1 -Action Serve` | Run FastAPI locally with the restricted login. |

Under Project Settings → API Keys, select the current publishable key beginning with `sb_publishable_`. Never use a secret key, legacy service-role token, personal access token or database password here. AuthSetup checks that email signup and confirmation are enabled. The issuer is derived from the saved database project reference, never from untrusted JWT headers.

Windows stores three files under `%LOCALAPPDATA%\RGPV-Scholar-AI`. The migration owner is in `development.clixml`, the dedicated application login is in `development-api.clixml`, and the project key is in `development-publishable.clixml`. The password and key fields are Windows-protected for the same account and machine. The launcher restores terminal variables on exit. Treat the runtime and migration credentials as separate secrets. Do not copy these files to another environment.

## Interactive exercise

A new signup creates a real test identity. It persists after the exercise. Only use an inbox you control and a new test password, never the database password. Password recovery changes the test password and signs the account out globally. Run this only on the designated development project with consent.

1. Choose **N** for a new account. Type the test email, then a new password of at least 12 characters twice. Hidden input echoes no characters.
2. In the confirmation email, copy the original link address without opening it and paste it into the masked local prompt. A numeric OTP is also accepted if the email template provides one. The helper checks the host and purpose, extracts the token locally and never follows pasted links.
3. The helper verifies the email, logs in again, rotates the refresh cookie, checks the student profile and admin denial, then tests logout and rejects reuse of the old token.
4. Type **YES** only to send a password reset message to that account. Copy the recovery link in the same way. Supply a new, different test password twice. The helper attempts a fresh login and logout.
5. Status codes and completed checkpoints are written to the ignored `.tools/auth-smoke.log`. The report excludes email addresses, links and credentials. A 202 response alone does not prove email delivery.

| Resume option | When to use |
| --- | --- |
| V | Signup was submitted and the confirmation message is available but unused. |
| L | Email already confirmed, including if the confirmation link was opened in a browser. |
| R | A recovery email was requested and its original link or code is still unused. |

If the confirmation link was opened in a browser, the local helper may still be waiting for its token. The browser and PowerShell are separate clients. Once the account is confirmed, exit the old prompt with Ctrl+C and use `-Action TestLogin`. Enter the account email and existing signup password. This path writes only status markers to the separate ignored `.tools/auth-login.log` file and sends no additional email unless you opt into recovery. A 403 for the admin check and 401 for reuse after logout are expected.

### Recovery email opened in the browser

Start `RecoveryPage` before opening a reset link. This project uses Supabase's [default local Site URL](https://supabase.com/docs/guides/auth/redirect-urls). If localhost refused the connection and the original error tab still has a recovery fragment, keep that tab open. Never copy the address into chat, logs or a screenshot. Start the helper from the project root and reload the original error tab once. Once the page loads, refreshing it loses the recovery session.

1. If you see **Test account email**, the page has no usable recovery session. Enter the registered test address and select **Send new reset link** once. The browser sends a request directly to Supabase. Opening the page alone sends no email.
2. On **Check your email**, open the newest reset link once on the same computer. Continue in the tab that opens. If **Email limit reached (429)** appears, pause before selecting **Try again**. The [built-in sender allows two emails per hour](https://supabase.com/docs/guides/auth/rate-limits) across the project. Signup and recovery emails both count. Restart the helper if it has closed before you retry.
3. On **New password**, verify the displayed account, fill both fields and select **Update password**. Wait for **New login verified**. If the password changed but login verification failed, use `TestLogin` with the new password and decline another recovery email.

The development helper binds only to IPv4 loopback port 3000, accepts the localhost host name and serves a static form using the project reference and publishable key. Browser JavaScript removes the fragment from the address bar, checks the session against the configured project and displays the account email. Check that it belongs to your test account. Choose a different password of at least 12 characters. Submission requests sign-out across sessions and tests one new password login followed by logout. The browser communicates directly with Supabase over HTTPS. No session tokens or passwords are posted to the local helper. This path exercises Supabase's [implicit flow](https://supabase.com/docs/guides/auth/sessions/implicit-flow) separately from the FastAPI token-hash endpoint.

Close the tab after success and cancel any waiting CLI prompt with Ctrl+C. Each link can be used once, either in the CLI or the browser. The localhost helper is for development only. Configure the eventual frontend callback and explicit HTTPS redirect allowlist before deployment.

A 401 can mean an invalid password, an expired or consumed verification token, an unconfirmed address or a revoked session. A 403 on the admin check is expected for students. For 422, check input lengths and ensure the recovery password differs. For 429, wait for the provider window instead of repeating requests. The default sender has [email restrictions](https://supabase.com/docs/guides/auth/auth-smtp) and [rate limits](https://supabase.com/docs/guides/auth/rate-limits). Use a project team inbox while testing. Custom SMTP and production redirect URLs need separate configuration.

## Verified identity flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant S as Supabase Auth
    participant P as Private PostgreSQL
    C->>A: Login, origin and client header
    A->>S: Password grant with publishable key
    S-->>A: Access and refresh tokens
    A->>A: Verify ES256 with project signing keys
    A-->>C: Access token and HttpOnly refresh cookie
    C->>A: Bearer token on protected request
    A->>A: Verify signature and required claims
    A->>P: Begin transaction and validate subject plus session
    P->>P: Bind transaction identity and apply owner policies
    P-->>A: Profile and database roles
    A-->>C: Own data or permission error
```

- [Provider adapter](../backend/app/auth/provider.py) uses Supabase Auth REST calls with timeouts and no redirects. PyJWT verifies ES256 signatures, project issuer, audience, timestamps, authenticated role, user ID and session ID. Anonymous identities are rejected. The JWKS cache expires after five minutes. See [Supabase JWT guidance](https://supabase.com/docs/guides/auth/jwts).
- [Account repository](../backend/app/auth/repository.py) calls `scholar.start_request` inside one transaction. The database verifies the session belongs to the signed subject, has not expired and maps to an eligible, confirmed account. The first successful profile request provisions only the student role. Revoked session IDs cannot authorize protected operations. See [Supabase sessions](https://supabase.com/docs/guides/auth/sessions).
- [API dependencies](../backend/app/api/auth.py) enforce role guards from the database. The client cannot choose another profile or submit role fields. Only display name and language can be edited.
- [Authorization migration](../backend/alembic/versions/0002_auth.py) restricts access to the owner's profile, roles, conversations, messages and feedback. No client role can assign roles. Use a separately reviewed administrative process for privileged assignments. No staff accounts have been granted here.

## Interview practice

1. Why can a signed access token still be unacceptable after logout?
2. Why must a pooled connection forget the previous request's identity?
3. How do a database login, an Auth user and an application role differ?

**Exercise** — Run AuthCheck, then request `GET /v1/auth/me` without credentials. Explain why the 401 is correct even while database readiness returns 200.
