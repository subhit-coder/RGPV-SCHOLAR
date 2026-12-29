# PYQ Explorer and Photo Solver · Module 21

From the student dashboard, select a published syllabus, then open **PYQ Explorer** or **Photo Solver**. Both screens require sign-in and the selected syllabus version. The current AIML pilot references are private, so a student cannot select them yet. This is expected, not an API connection failure.

## Verify without touching Supabase

Install the locked backend and frontend dependencies as described in the [README](../README.md). For a frontend-only browser check, do not install model assets or set cloud credentials. Playwright starts the local frontend and FastAPI liveness server. The tests replace sign-in, catalog, PYQ, and photo requests with synthetic responses. On Windows, the test configuration uses installed Chrome; on Linux, install the Playwright Chromium binary first with `npx playwright install chromium`.

From `frontend`, run:

```sh
npm run check
npm run build
npm test
npm run test:e2e -- tests/study.spec.ts tests/chat.spec.ts
```

| Screen | What to verify with the test fixtures |
| --- | --- |
| PYQ Explorer | Filter by syllabus version, unit and session; clear a paper filter; verify that an empty result does not turn into a guessed question. Latest verified records do not prove which exam was held most recently. |
| Photo Solver | Select a generated sample image. No upload starts until **Read question**. Confirm the recognized text before solving. Editing the recognition or changing its scope requires confirming again. Remove the image and verify the result clears. |
| AI Tutor | Fetch earlier messages after another tab adds a turn. A mixed-revision history must not appear. Reload to recover without sending another message. |

## What remains for the student pilot

The browser fixtures do not prove real paper coverage, OCR accuracy against phone photos, inbox delivery, or a live student session. For a real PYQ smoke test, use one authorized original paper and its applicable syllabus. Follow the [review and publication guide](REVIEW.md), then sign in and filter by the verified course code, session and unit. Compare the in-app question text and page number with the original. Do not release private drafts, guess a session, or label a transcription as verified. Use synthetic images until permission and data handling for real samples are confirmed.
