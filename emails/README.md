# Development email delivery

## New student signup

The sender account belongs to the development project. The recipient is a separate inbox controlled by the student. Register through [the local app](http://127.0.0.1:5173/register), never through the Supabase organization team. Team membership grants project privileges.

The [built-in sender](https://supabase.com/docs/guides/auth/auth-smtp) limits delivery to the project organization. The operator confirmed that the new test address is outside this team. A separate delivery provider is required for this test.

## Dedicated Gmail sender for a development test

1. Use a dedicated development mailbox. In [Google App Passwords](https://myaccount.google.com/apppasswords), confirm the selected sender account. [Google requires 2-Step Verification](https://support.google.com/accounts/answer/185833?hl=en). If the account allows an app password, create one named `RGPV Scholar AI Dev`. Treat it as a private credential with mailbox access. Leave existing security protections enabled.
2. In the correct development project's [SMTP settings](https://supabase.com/dashboard/project/_/auth/smtp), enable custom SMTP. Use the same full sender address for both **Sender email** and **Username**. Use `RGPV Scholar AI` as **Sender name**. The [Gmail SMTP endpoint](https://developers.google.com/workspace/gmail/imap/imap-smtp) is `smtp.gmail.com` on port `465` with implicit TLS. Enter the generated app password directly into the dashboard password field. Use the existing per-user interval. Save once.
3. Close the credential popup after saving. Never paste the app password into chat, local project files, issue reports or web client configuration. If exposed, revoke it and replace it. When retiring this sender, switch or disable the SMTP integration before revoking the corresponding app password.
4. Keep this setup limited to development. Before a public launch, review delivery reliability, sender identity, domain authentication, abuse controls, [rate limits](https://supabase.com/docs/guides/auth/rate-limits), monitoring and cost with a transactional mail provider.

## Optional numeric verification codes

The app already accepts a numeric code or the original unvisited confirmation link. Changing SMTP alone changes the sending service. The [email template](https://supabase.com/docs/guides/auth/auth-email-templates) controls the content. The files in this folder are local drafts. They do not automatically update Supabase.

For code-based verification, open [Email Templates](https://supabase.com/dashboard/project/_/auth/templates) after configuring SMTP. Preserve the original template privately before changing it. For **Confirm signup**, copy the raw HTML from [confirm-signup.html](confirm-signup.html) into the message body. Use **Verify your RGPV Scholar AI email** as the subject. The body must contain exactly one `{{ .Token }}` variable. Keep codes out of subject lines. The [password reset draft](reset-password.html) is separate and does not need to be installed for signup.

## End-to-end check

1. Start both [development servers](../docs/STUDENT_AUTH.md#local-setup). Use an unused test inbox you control. Enter a unique test password of 12–256 characters twice and submit **Create account** once.
2. A neutral acknowledgement cannot establish delivery. Open the latest message. For a numeric code, use the matching account email and the digits exactly as received. For a standard Supabase link, copy the original link without visiting it. Paste the proof into **Email link or code** in the app only.
3. Select **Verify and sign in**. A valid proof should result in a live account and the student role. Reload once, check the account again, sign out and confirm that re-opening the account page leads to sign-in.
4. If mail is missing, stop repeated attempts. Check provider delivery and Auth logs locally, the exact project, SMTP toggle, sender match, spam folder and the provider cooldown. Share only sanitized error categories. Never disclose the recipient, OTP, verification link, credentials or private logs.
